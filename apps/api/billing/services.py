import json
import logging
from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import requests
from arca_client import WSFE, ComprobanteAutorizado, WSAAError, WSFEConnectionError, WSFEError
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import DatabaseError, transaction
from django.db.models import Sum
from django.utils import timezone
from django_tasks import default_task_backend
from django_tasks_db import DatabaseBackend

from orders.models import Order
from store.models import VatRate

from . import amounts
from .adapter import ARCAElectronicInvoicingAdapter
from .arca import get_wsfe
from .models import (
    LIVE_STATUSES, Invoice, InvoiceLine, InvoiceVat, VoucherKind, VoucherType,
)
from .rules import InvoicingError, check_supported, invoice_letter, receptor_for

logger = logging.getLogger(__name__)

SHIPPING_DESCRIPTION = 'Envío'



# Building vouchers. Nothing here calls ARCA: `preview` shows what `create_*` would emit.

def build_invoice(order: Order, invoice: Invoice | None = None) -> tuple[Invoice, list[InvoiceLine]]:
    """The invoice of a paid order, unsaved. Pass `invoice` to rebuild a rejected one in place."""
    if order.status not in Order.PAID_STATUSES:
        raise InvoicingError('The order must be paid before invoicing it.')
    active = order.invoices.filter(associated_invoice=None).exclude(status=Invoice.Status.REJECTED)
    if active.exists():
        raise InvoicingError(f'Order {order.number} already has an invoice.')

    customer = order.customer
    letter = invoice_letter(customer)
    voucher_type = VoucherType.of(letter, VoucherKind.INVOICE)
    check_supported(voucher_type)

    invoice = invoice or Invoice(order=order)
    invoice.point_of_sale = settings.ARCA_POINT_OF_SALE
    invoice.voucher_type = voucher_type
    for field, value in receptor_for(customer, letter).items():
        setattr(invoice, field, value)

    lines = [
        InvoiceLine(
            order_item=item,
            description=item.product.name,
            quantity=item.quantity,
            unit_price=item.unit_price,
            vat_rate=item.vat_rate,
        )
        for item in order.items.select_related('product')
    ]
    if not lines:
        raise InvoicingError(f'Order {order.number} has no items.')
    if order.shipping_cost:
        # A service of the sale, at the general rate. No order item: a credit note credits it
        # as one more line of the invoice.
        lines.append(InvoiceLine(
            description=SHIPPING_DESCRIPTION, quantity=1, unit_price=order.shipping_cost,
            vat_rate=VatRate.VAT_21,
        ))
    set_amounts(invoice, lines)
    return invoice, lines


def delete_order(order: Order) -> None:
    """Deletes the order with its rejected vouchers. With a live one, the PROTECT of
    `Invoice.order` refuses it (see `rules.order_delete_lock`)."""
    with transaction.atomic():
        order.invoices.filter(status=Invoice.Status.REJECTED).delete()
        order.delete()


def credited_quantities(invoice: Invoice) -> dict[int, int]:
    """{invoice line id: quantity already credited by live credit notes}."""
    rows = InvoiceLine.objects.filter(
        credited_line__invoice=invoice, invoice__status__in=LIVE_STATUSES,
    ).values('credited_line').annotate(quantity=Sum('quantity'))
    return {row['credited_line']: row['quantity'] for row in rows}


def build_credit_note(invoice: Invoice, lines: list[tuple[InvoiceLine, int]] | None = None):
    """A credit note for `lines` ([(invoice line, quantity)]), or for all that is left."""
    note = new_note(invoice, VoucherKind.CREDIT_NOTE)
    credited = credited_quantities(invoice)
    remaining = {line.pk: line.quantity - credited.get(line.pk, 0) for line in invoice.lines.all()}
    if lines is None:
        lines = [(line, remaining[line.pk]) for line in invoice.lines.all() if remaining[line.pk] > 0]
        if not lines:
            raise InvoicingError('The invoice is fully credited.')

    note_lines = []
    for line, quantity in lines:
        if line.invoice_id != invoice.pk:
            raise InvoicingError(f'Line {line.pk} is not from invoice {invoice.pk}.')
        if not 0 < quantity <= remaining[line.pk]:
            raise InvoicingError(
                f'"{line.description}": at most {remaining[line.pk]} can be credited.')
        note_lines.append(InvoiceLine(
            order_item_id=line.order_item_id,
            credited_line=line,
            description=line.description,
            quantity=quantity,
            unit_price=line.unit_price,
            vat_rate=line.vat_rate,
        ))
    set_amounts(note, note_lines)
    return note, note_lines


def build_debit_note(invoice: Invoice, lines: list[dict]):
    """A debit note with free lines ({description, quantity, unit_price, vat_rate})."""
    note = new_note(invoice, VoucherKind.DEBIT_NOTE)
    if not lines:
        raise InvoicingError('A debit note needs at least one line.')
    note_lines = [InvoiceLine(**line) for line in lines]
    set_amounts(note, note_lines)
    return note, note_lines


def new_note(invoice: Invoice, kind: VoucherKind) -> Invoice:
    if invoice.kind != VoucherKind.INVOICE:
        raise InvoicingError('Notes are made on invoices.')
    if invoice.status != Invoice.Status.AUTHORIZED:
        raise InvoicingError('Notes can only be made on an authorized invoice.')
    voucher_type = VoucherType.of(invoice.letter, kind)
    check_supported(voucher_type)
    # The receptor of a note is the invoice's, as it was invoiced.
    return Invoice(
        order=invoice.order,
        associated_invoice=invoice,
        point_of_sale=settings.ARCA_POINT_OF_SALE,
        voucher_type=voucher_type,
        **{field: getattr(invoice, field) for field in (
            'receptor_name', 'receptor_document_type', 'receptor_document_number',
            'receptor_vat_condition', 'receptor_address',
        )},
    )


def set_amounts(invoice: Invoice, lines: list[InvoiceLine]) -> None:
    for field, value in amounts.estimate(lines, invoice.letter).items():
        setattr(invoice, field, value)
    if invoice.total_amount <= 0:
        raise InvoicingError('The voucher total must be greater than zero.')


# Creating and emitting. A request only saves the voucher and queues it (`submit`); the worker
# asks ARCA for its CAE (`emit`). That call is never inside a transaction, and each step is saved
# before the next: if the process dies or something rolls back, the voucher can't lose that its
# CAE was asked for, which would let a retry emit it twice.

ARGENTINA = ZoneInfo('America/Argentina/Buenos_Aires')
# A voucher sending this long lost its worker: the library's timeouts add up to much less.
STUCK_AFTER = timedelta(minutes=10)
# `watch` checks a voucher this long after its worker took it, then doubling, up to LAST_CHECK.
FIRST_CHECK = timedelta(minutes=2)
LAST_CHECK = timedelta(hours=1)
NOT_IN_ARCA = 'ARCA has no record of the voucher: it can be emitted again.'


@transaction.atomic
def save_draft(invoice: Invoice, lines: list[InvoiceLine]) -> Invoice:
    invoice.status = Invoice.Status.PENDING
    invoice.save()
    invoice.lines.all().delete()
    for line in lines:
        line.invoice = invoice
    InvoiceLine.objects.bulk_create(lines)
    return invoice


# `wsfe` emits right away with that fake (`billing.sample.SampleWSFE`: the seed, the tests,
# AUTO_INVOICE=sample). Without it, the voucher is queued for the worker, which uses ARCA's.

def create_invoice(order: Order, wsfe=None) -> Invoice:
    # A rejected invoice of the order is emitted again, rebuilt from the order and customer.
    rejected = order.invoices.filter(associated_invoice=None, status=Invoice.Status.REJECTED).first()
    return submit(save_draft(*build_invoice(order, rejected)), wsfe)


def create_credit_note(invoice: Invoice, lines=None, wsfe=None) -> Invoice:
    return submit(save_draft(*build_credit_note(invoice, lines)), wsfe)


def create_debit_note(invoice: Invoice, lines, wsfe=None) -> Invoice:
    return submit(save_draft(*build_debit_note(invoice, lines)), wsfe)


def retry(invoice: Invoice) -> Invoice:
    """Emits a rejected voucher again. An invoice is rebuilt, in case the customer was fixed."""
    if invoice.status != Invoice.Status.REJECTED:
        raise InvoicingError('Only a rejected voucher can be emitted again.')
    if invoice.kind == VoucherKind.INVOICE:
        return create_invoice(invoice.order)
    with transaction.atomic():
        invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
        if invoice.status != Invoice.Status.REJECTED:
            raise InvoicingError('Only a rejected voucher can be emitted again.')
        invoice.status = Invoice.Status.PENDING
        invoice.save(update_fields=['status', 'updated_at'])
    return submit(invoice)


def submit(invoice: Invoice, wsfe=None) -> Invoice:
    """Queues a pending voucher for the worker (or emits it with `wsfe`). The voucher as it is
    afterwards: still pending while the worker hasn't taken it.

    In production it's queued in the caller's transaction: the task is in the same database, so
    it's saved, or rolled back, together with the voucher."""
    if wsfe is not None:
        return emit(invoice.pk, wsfe)
    from .tasks import emit_invoice

    pk = invoice.pk
    if (not isinstance(default_task_backend, DatabaseBackend)
            and transaction.get_connection().in_atomic_block and isinstance(get_wsfe(), WSFE)):
        # The immediate backend (dev) would ask ARCA right here, inside the caller's transaction:
        # once it commits instead.
        transaction.on_commit(lambda: emit_invoice.enqueue(pk))
    else:
        emit_invoice.enqueue(pk)
    return Invoice.objects.get(pk=pk)


def emit(invoice_id: int, wsfe=None) -> Invoice:
    """Asks ARCA for the CAE of a pending voucher (task `emit_invoice`), and saves its answer.

    Only one process takes it (a conditional update), and it saves the date it sends and the last
    number ARCA had authorized before asking: `verify` finds the voucher in ARCA with them if its
    fate is unknown. What can't have reached ARCA rejects it (it can be emitted again); anything
    else leaves it unverified, never rejected."""
    wsfe = wsfe or get_wsfe()
    if isinstance(wsfe, WSFE) and transaction.get_connection().in_atomic_block:
        # A rollback would erase that its CAE was asked for (see the comment above `ARGENTINA`).
        raise RuntimeError(
            "ARCA's emission can't run inside a transaction: queue it for the worker (TASKS in "
            "settings, `manage.py db_worker`).")
    now = timezone.now()
    taken = Invoice.objects.filter(pk=invoice_id, status=Invoice.Status.PENDING).update(
        status=Invoice.Status.SENDING, sending_started_at=now, issue_date=now.astimezone(ARGENTINA).date(),
        number=None, base_number=None, error_message='', arca_errors=[], observations=[],
        updated_at=now,
    )
    invoice = Invoice.objects.get(pk=invoice_id)
    if not taken:
        # Another worker took it (a task can run twice), or it isn't pending anymore.
        return invoice
    schedule_watch(invoice.pk, 0)

    adapter = ARCAElectronicInvoicingAdapter(wsfe=wsfe)
    try:
        invoice.base_number = adapter.last_number(invoice)
        invoice.save(update_fields=['base_number', 'updated_at'])
        result = request_cae(adapter, invoice)
    except WSFEConnectionError as e:
        if e.safe_to_retry:
            return reject(invoice, str(e))
        # ARCA may have authorized it: keep the number it was emitted with, to verify it.
        return mark_unverified(invoice, str(e), number=e.numero)
    except WSFEError as e:
        return reject(invoice, str(e), errors=e.errores, observations=e.observaciones or [])
    except (WSAAError, InvoicingError, requests.RequestException) as e:
        # Nothing reached ARCA: authentication, our own checks, or no connection before sending
        # (arca-client catches the ones after FECAESolicitar and verifies the voucher itself).
        return reject(invoice, str(e))
    except Exception as e:  # noqa: BLE001 - its fate is unknown: never a rejection
        logger.exception('The emission of invoice %s failed: ARCA may have it', invoice.pk)
        return mark_unverified(
            invoice, f'The emission failed ({type(e).__name__}) and ARCA may have authorized it: '
                     'verify it before anything else.')

    try:
        with transaction.atomic():
            authorize(invoice, result)
    except DatabaseError:
        # It stays sending: `watch` verifies it and saves the CAE that ARCA has.
        logger.critical(
            'Voucher authorized but not saved. CAE %s, number %s, invoice %s',
            result.cae, result.numero, invoice.pk, exc_info=True,
        )
        return Invoice.objects.get(pk=invoice.pk)
    return invoice


def request_cae(adapter: ARCAElectronicInvoicingAdapter, invoice: Invoice) -> ComprobanteAutorizado:
    """`create_voucher`, again once if ARCA confirmed it never got the first one."""
    try:
        return adapter.create_voucher(invoice)
    except WSFEConnectionError as e:
        if not e.safe_to_retry:
            raise
        logger.warning('Invoice %s emitted again: ARCA never got it (%s)', invoice.pk, e)
        return adapter.create_voucher(invoice)


def verify(invoice: Invoice, wsfe=None) -> Invoice:
    """Asks ARCA for an unverified voucher: authorized if it has it with the same amounts,
    receptor and date, rejected (it can be emitted again) if ARCA answers it doesn't.
    InvoicingError if ARCA can't be asked: it stays unverified."""
    invoice = Invoice.objects.get(pk=invoice.pk)
    if invoice.status != Invoice.Status.UNVERIFIED:
        raise InvoicingError('Only an unverified voucher can be verified.')

    found = None
    # ARCA gave the number it was emitted with to a later voucher of ours: it never got this one.
    taken = invoice.number is not None and Invoice.objects.filter(
        point_of_sale=invoice.point_of_sale, voucher_type=invoice.voucher_type,
        number=invoice.number, status=Invoice.Status.AUTHORIZED,
    ).exclude(pk=invoice.pk).first()
    if not taken:
        adapter = ARCAElectronicInvoicingAdapter(wsfe=wsfe or get_wsfe())
        try:
            found = find_in_arca(adapter, invoice)
        except Exception as e:  # noqa: BLE001 - whatever it is, nothing can be concluded
            raise InvoicingError(f"ARCA couldn't be asked: {e}") from e

    with transaction.atomic():
        invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
        if invoice.status != Invoice.Status.UNVERIFIED:
            return invoice  # settled meanwhile (another verify)
        if taken:
            return reject(invoice, f'ARCA authorized {taken} with its number: it can be emitted again.')
        if found is None:
            before = f' What happened: {invoice.error_message}' if invoice.error_message else ''
            return reject(invoice, NOT_IN_ARCA + before)
        authorize(invoice, found)
        return invoice


def find_in_arca(adapter: ARCAElectronicInvoicingAdapter, invoice: Invoice) -> ComprobanteAutorizado | None:
    """The voucher ARCA authorized for this invoice, if any. ARCA numbers in order, so it's the
    number it was emitted with or, if that's unknown, one after `base_number` that no other
    invoice of ours has."""
    taken = set(Invoice.objects.filter(
        point_of_sale=invoice.point_of_sale, voucher_type=invoice.voucher_type,
        status=Invoice.Status.AUTHORIZED,
    ).exclude(pk=invoice.pk).values_list('number', flat=True))
    if invoice.number is not None:
        candidates = [invoice.number]
    elif invoice.base_number is not None:
        last = adapter.last_number(invoice)
        candidates = range(invoice.base_number + 1, last + 1)
    else:
        candidates = []  # it failed before asking for the last number: it never asked for a CAE
    for number in candidates:
        if number in taken:
            continue
        voucher = adapter.get_voucher(invoice, number)
        if voucher is not None and matches(invoice, voucher):
            return voucher
    return None


def matches(invoice: Invoice, voucher: ComprobanteAutorizado) -> bool:
    """Whether ARCA's voucher is this invoice: same total, IVA, net (A and B), receptor and date.
    The saved amounts are computed the way arca-client does (`amounts`), so they're exact."""
    return (
        voucher.importe_total == invoice.total_amount
        and voucher.importe_iva == invoice.vat_amount
        and (invoice.letter == 'C' or voucher.importe_neto == invoice.net_amount)
        and int(voucher.doc_tipo) == invoice.receptor_document_type
        and voucher.doc_nro == int(invoice.receptor_document_number or 0)
        # Vouchers emitted before the date was saved (`issue_date` empty) compare without it.
        and (invoice.issue_date is None or voucher.fecha == invoice.issue_date)
    )


def watch(invoice_id: int, attempt: int = 0) -> None:
    """Task `watch_invoice`, queued before asking ARCA: until the voucher settles, it moves to
    unverified one whose worker died while sending, verifies an unverified one, and queues itself
    again, each time later."""
    invoice = Invoice.objects.filter(pk=invoice_id).first()
    if invoice is None:
        return
    if (invoice.status == Invoice.Status.SENDING and invoice.sending_started_at
            and timezone.now() - invoice.sending_started_at > STUCK_AFTER):
        Invoice.objects.filter(pk=invoice.pk, status=Invoice.Status.SENDING).update(
            status=Invoice.Status.UNVERIFIED, updated_at=timezone.now(),
            error_message='The worker stopped while asking ARCA for the CAE: verify it before anything else.',
        )
        logger.error('Invoice %s was left sending: verifying it', invoice.pk)
        invoice.refresh_from_db()
    if invoice.status == Invoice.Status.UNVERIFIED:
        try:
            invoice = verify(invoice)
        except InvoicingError as e:
            logger.warning("Couldn't verify invoice %s yet: %s", invoice.pk, e)
    if invoice.status in (Invoice.Status.SENDING, Invoice.Status.UNVERIFIED):
        schedule_watch(invoice.pk, attempt + 1)


def schedule_watch(invoice_id: int, attempt: int) -> None:
    """Queues `watch` for later. Not with the immediate backend (dev, tests): there the emission
    ends before the request answers."""
    if not default_task_backend.supports_defer:
        return
    from .tasks import watch_invoice

    delay = min(FIRST_CHECK * 2 ** min(attempt, 6), LAST_CHECK)
    watch_invoice.using(run_after=timezone.now() + delay).enqueue(invoice_id, attempt)


def mark_unverified(invoice: Invoice, message: str, number: int | None = None) -> Invoice:
    invoice.status = Invoice.Status.UNVERIFIED
    invoice.number = number
    invoice.error_message = message
    invoice.save(update_fields=['status', 'number', 'error_message', 'updated_at'])
    return invoice


def reject(invoice: Invoice, message: str, errors=(), observations=()) -> Invoice:
    invoice.status = Invoice.Status.REJECTED
    invoice.number = None
    invoice.error_message = message
    invoice.arca_errors = messages(errors)
    invoice.observations = messages(observations)
    invoice.save(update_fields=[
        'number', 'status', 'error_message', 'arca_errors', 'observations', 'updated_at'])
    return invoice


def authorize(invoice: Invoice, result: ComprobanteAutorizado) -> None:
    invoice.number = result.numero
    invoice.issue_date = result.fecha
    invoice.cae = result.cae
    invoice.cae_expiration_date = result.cae_vencimiento
    invoice.total_amount = result.importe_total
    if invoice.letter == 'C':
        invoice.net_amount = result.importe_total - result.importe_tributos
    else:
        invoice.net_amount = result.importe_neto
        invoice.vat_amount = result.importe_iva
        invoice.exempt_amount = result.importe_exento
        invoice.non_taxed_amount = result.importe_no_gravado
    invoice.arca_response = json.loads(json.dumps(asdict(result), cls=DjangoJSONEncoder))
    invoice.observations = messages(result.observaciones)
    invoice.arca_errors = []
    invoice.error_message = ''
    invoice.status = Invoice.Status.AUTHORIZED
    # The IVA goes in before the CAE: once the invoice has one, the database freezes its rows
    # (migration 0011).
    invoice.vat.all().delete()
    InvoiceVat.objects.bulk_create(
        InvoiceVat(invoice=invoice, rate=int(iva.alicuota), base=iva.base_imponible, amount=iva.importe)
        for iva in result.iva
    )
    invoice.save()
    logger.info('Authorized %s, CAE %s (invoice %s, order %s)', invoice, invoice.cae, invoice.pk, invoice.order_id)


def messages(items) -> list[dict]:
    return [{'code': item.code, 'msg': item.msg} for item in items]


def credit_available(invoice: Invoice) -> Decimal:
    """What is left to credit of the invoice lines, at their price (IVA included)."""
    credited = credited_quantities(invoice)
    return sum(
        (max(line.quantity - credited.get(line.pk, 0), 0) * line.unit_price for line in invoice.lines.all()),
        Decimal(0),
    )
