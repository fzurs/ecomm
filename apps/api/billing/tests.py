import os
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

from arca_client import (
    WSFE,
    AccessTicket,
    Alicuota,
    CbteTipo,
    CondicionIVAReceptor,
    DocTipo,
    Environment,
    WSFEConnectionError,
    WSFEError,
    neto_por_alicuota,
)
from arca_client.wsfe import Mensaje
from auditlog.models import LogEntry
from django.conf import settings
from django.contrib.admin.sites import site as admin_site
from django.contrib.auth import get_user_model
from django.core.cache.backends.locmem import LocMemCache
from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError, IntegrityError, transaction
from django.test import RequestFactory, SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from config.testing import make_staff
from orders.models import Customer, Order
from store.models import Product, VatRate

from . import amounts, services
from .arca import DjangoTicketCache, get_wsfe
from .models import Invoice, InvoiceLine, InvoiceVat, VoucherType
from .purge import bypass_invoice_guard
from .pdf import invoice_pdf
from .rules import InvoicingError, invoice_letter, receptor_for
from .sample import SampleWSFE

User = get_user_model()

# Fictitious, with a valid check digit.
CUIT = '20123456786'
# What the PDF prints of the issuer; the homologation tests use the certificate's CUIT.
PDF_ISSUER = dict(
    ARCA_ISSUER_LEGAL_NAME='Ecomm SRL',
    ARCA_ISSUER_ADDRESS='Calle Falsa 123, CABA',
    ARCA_ISSUER_ACTIVITY_START='2020-01-01',
    ARCA_ISSUER_GROSS_INCOME='Exento',
)
ISSUER = dict(ARCA_CUIT='20111111112', **PDF_ISSUER)


class FakeWSFE(SampleWSFE):
    def __init__(self):
        super().__init__(today=date(2026, 10, 26))
        self.observations = [Mensaje(10217, 'Observación de prueba')]


def line(unit_price, quantity=1, vat_rate=VatRate.VAT_21, description='Item'):
    unit_price = Decimal(unit_price)
    return SimpleNamespace(
        description=description, quantity=quantity, unit_price=unit_price, vat_rate=vat_rate,
        subtotal=unit_price * quantity,
    )


class AmountsTests(SimpleTestCase):
    def test_net_and_vat_add_up_to_the_charged_price(self):
        result = amounts.estimate([line(16650, 2)], 'B')

        self.assertEqual(result['net_amount'], Decimal('27520.66'))
        self.assertEqual(result['vat_amount'], Decimal('5779.34'))
        self.assertEqual(result['total_amount'], Decimal('33300.00'))

    def test_rates_exempt_and_non_taxed_go_apart(self):
        lines = [
            line(1210, 3), line(1105, 2, VatRate.VAT_10_5),
            line(500, 1, VatRate.EXEMPT), line(300, 2, VatRate.NON_TAXED),
        ]

        result = amounts.voucher_amounts(lines, 'A')

        self.assertEqual(result['neto'], {Alicuota.IVA_10_5: Decimal('2000.00'), Alicuota.IVA_21: Decimal('3000.00')})
        self.assertEqual(result['exento'], Decimal('500'))
        self.assertEqual(result['no_gravado'], Decimal('600'))
        self.assertEqual(amounts.estimate(lines, 'A')['total_amount'], Decimal('6940.00'))

    def test_items_match_the_amounts_sent(self):
        # Each line rounds its net amount: the last one of the rate absorbs the difference.
        lines = [line(18500, 3), line(9800, 7), line(333, 1)]

        items = amounts.to_items(lines, 'B')

        self.assertEqual(neto_por_alicuota(items), amounts.voucher_amounts(lines, 'B')['neto'])
        self.assertEqual(amounts.estimate(lines, 'B')['total_amount'], Decimal('124433.00'))

    def test_c_has_no_iva(self):
        lines = [line(1210, 2), line(500, 1, VatRate.EXEMPT)]

        self.assertEqual(amounts.voucher_amounts(lines, 'C'), {'importe_total': Decimal('2920')})
        self.assertTrue(all(item.alicuota is None for item in amounts.to_items(lines, 'C')))


class FixturesMixin:
    def make_customer(self, name='Jerry', **kwargs) -> Customer:
        return Customer.objects.create(name=name, **kwargs)

    def make_order(self, customer=None, status=Order.Status.PAID, items=((12100, 2),)) -> Order:
        """`items` are (price, quantity) or (price, quantity, vat rate); 21% by default."""
        customer = customer or self.make_customer(document_number='')
        return Order.objects.create_with_items(customer=customer, status=status, items=[
            {'product': self.product(price, *rate), 'quantity': quantity}
            for price, quantity, *rate in items
        ])

    def product(self, price, vat_rate=VatRate.VAT_21) -> Product:
        return Product.objects.get_or_create(
            name=f'Product {price} {vat_rate}',
            defaults={'price': price, 'vat_rate': vat_rate, 'status': Product.Status.ACTIVE},
        )[0]

    def registered(self, name='Acme SA'):
        return self.make_customer(
            name, document_type=Customer.DocumentType.CUIT, document_number=CUIT,
            vat_condition=Customer.VatCondition.REGISTERED, legal_name='Acme Sociedad Anónima',
        )


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class RulesTests(FixturesMixin, TestCase):
    def test_registered_customer_gets_a(self):
        customer = self.registered()

        self.assertEqual(invoice_letter(customer), 'A')
        receptor = receptor_for(customer, 'A')
        self.assertEqual(receptor['receptor_document_number'], CUIT)
        self.assertEqual(receptor['receptor_name'], 'Acme Sociedad Anónima')

    def test_final_consumer_gets_b(self):
        customer = self.make_customer(document_type=Customer.DocumentType.DNI, document_number='30123456')

        self.assertEqual(invoice_letter(customer), 'B')
        self.assertEqual(receptor_for(customer, 'B')['receptor_document_type'], 96)

    def test_monotributo_issuer_gets_c(self):
        with self.settings(ARCA_ISSUER_VAT_CONDITION='monotributo'):
            self.assertEqual(invoice_letter(self.registered()), 'C')

    def test_unidentified_final_consumer(self):
        receptor = receptor_for(self.make_customer(document_number=None), 'B')

        self.assertEqual(receptor['receptor_document_type'], 99)
        self.assertEqual(receptor['receptor_document_number'], '')

    def test_passport_is_not_supported(self):
        customer = self.make_customer(document_type=Customer.DocumentType.PASSPORT, document_number='X1234567')

        with self.assertRaisesMessage(InvoicingError, 'Pasaporte'):
            receptor_for(customer, 'B')

    def test_invalid_cuit(self):
        customer = self.make_customer(document_type=Customer.DocumentType.CUIT, document_number='20123456780')

        with self.assertRaisesMessage(InvoicingError, 'not valid'):
            receptor_for(customer, 'B')

    def test_factura_a_needs_cuit(self):
        customer = self.make_customer(
            document_type=Customer.DocumentType.DNI, document_number='30123456',
            vat_condition=Customer.VatCondition.REGISTERED)

        with self.assertRaisesMessage(InvoicingError, 'CUIT'):
            receptor_for(customer, 'A')


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(), **ISSUER)
class InvoiceAPITests(FixturesMixin, APITestCase):
    def setUp(self):
        self.client.force_login(make_staff())
        self.wsfe = FakeWSFE()
        patcher = mock.patch('billing.services.get_wsfe', return_value=self.wsfe)
        patcher.start()
        self.addCleanup(patcher.stop)

    def create(self, order):
        return self.client.post(reverse('invoice-list'), {'order': order.pk}, format='json')

    def invoice(self, customer=None, **kwargs) -> Invoice:
        response = self.create(self.make_order(customer, **kwargs))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.json())
        return Invoice.objects.get(pk=response.json()['id'])

    def test_creates_and_emits_factura_b(self):
        response = self.create(self.make_order())

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        data = response.json()
        self.assertEqual(data['status'], 'authorized')
        self.assertEqual(data['voucher_type'], VoucherType.INVOICE_B)
        self.assertEqual(data['display_number'], '00001-00000001')
        self.assertEqual(data['total_amount'], '24200.00')
        self.assertEqual(data['vat'], [{'rate': VatRate.VAT_21, 'base': '20000.00', 'amount': '4200.00'}])
        self.assertEqual(data['observations'], [{'code': 10217, 'msg': 'Observación de prueba'}])
        self.assertEqual(data['cae_expiration_date'], '2026-11-05')
        self.assertEqual(len(data['lines']), 1)
        name, kwargs = self.wsfe.calls[0]
        self.assertEqual(name, 'create_invoice_b')
        self.assertEqual(kwargs['doc_tipo'], DocTipo.CONSUMIDOR_FINAL)
        self.assertEqual(kwargs['condicion_iva_receptor'], CondicionIVAReceptor.CONSUMIDOR_FINAL)

    def test_creates_factura_a_for_a_registered_customer(self):
        invoice = self.invoice(self.registered())

        self.assertEqual(invoice.type, VoucherType.INVOICE_A)
        name, kwargs = self.wsfe.calls[0]
        self.assertEqual(name, 'create_invoice_a')
        self.assertEqual(kwargs['doc_nro'], int(CUIT))
        self.assertEqual(kwargs['condicion_iva_receptor'], CondicionIVAReceptor.IVA_RESPONSABLE_INSCRIPTO)
        self.assertEqual(kwargs['neto'], {Alicuota.IVA_21: Decimal('20000.00')})
        self.assertNotIn('doc_tipo', kwargs)

    @override_settings(ARCA_ISSUER_VAT_CONDITION='monotributo')
    def test_creates_factura_c(self):
        invoice = self.invoice()

        self.assertEqual(invoice.type, VoucherType.INVOICE_C)
        self.assertEqual(self.wsfe.calls[0][1]['importe_total'], Decimal('24200'))
        self.assertEqual(invoice.vat_amount, 0)

    def test_order_must_be_paid(self):
        response = self.create(self.make_order(status=Order.Status.PENDING))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('paid', response.json()['detail'])

    def test_order_is_invoiced_once(self):
        invoice = self.invoice()

        response = self.create(invoice.order)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(len(self.wsfe.calls), 1)

    def test_preview_does_not_emit(self):
        order = self.make_order(self.registered())

        response = self.client.post(reverse('invoice-preview'), {'order': order.pk}, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['voucher_type'], VoucherType.INVOICE_A)
        self.assertEqual(response.json()['total_amount'], '24200.00')
        self.assertEqual(self.wsfe.calls, [])
        self.assertFalse(Invoice.objects.exists())

    def test_rejected_invoice_is_retried_in_place(self):
        self.wsfe.error = WSFEError([Mensaje(10015, 'DocNro inválido')])
        response = self.create(self.make_order())
        self.assertEqual(response.json()['status'], 'rejected')
        self.assertEqual(response.json()['arca_errors'], [{'code': 10015, 'msg': 'DocNro inválido'}])

        self.wsfe.error = None
        response = self.client.post(reverse('invoice-emit', args=[response.json()['id']]))

        self.assertEqual(response.json()['status'], 'authorized')
        self.assertEqual(response.json()['arca_errors'], [])
        self.assertEqual(Invoice.objects.count(), 1)

    def test_value_error_is_verified_before_rejecting(self):
        # arca-client also raises ValueError for what it validates before sending, but one that
        # comes out of the call doesn't prove nothing reached ARCA: it's verified first.
        self.wsfe.error = ValueError('CUIT del receptor inválido')

        data = self.create(self.make_order()).json()

        self.assertEqual(data['status'], 'unverified')
        self.assertIn('ValueError', data['error_message'])
        self.wsfe.error = None
        response = self.client.post(reverse('invoice-verify', args=[data['id']]))
        self.assertEqual(response.json()['status'], 'rejected')
        self.assertIn('no record', response.json()['error_message'])

    def test_connection_drop_safe_to_retry_rejects(self):
        self.wsfe.error = WSFEConnectionError(
            'Sin respuesta', punto_venta=1, tipo=CbteTipo.FACTURA_B, numero=1, safe_to_retry=True)

        self.assertEqual(self.create(self.make_order()).json()['status'], 'rejected')

    def test_unverified_voucher_is_only_verified(self):
        self.wsfe.error = WSFEConnectionError(
            'Sin respuesta', punto_venta=1, tipo=CbteTipo.FACTURA_B, numero=1, safe_to_retry=False)
        data = self.create(self.make_order()).json()
        self.assertEqual(data['status'], 'unverified')
        self.assertEqual(data['number'], 1)

        response = self.client.post(reverse('invoice-emit', args=[data['id']]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        # ARCA authorized it before the connection dropped.
        self.wsfe.error = None
        invoice = Invoice.objects.get(pk=data['id'])
        lines = list(invoice.lines.all())
        self.wsfe.emit(CbteTipo.FACTURA_B, 1, **amounts.voucher_amounts(lines, 'B'), doc_tipo=DocTipo.CONSUMIDOR_FINAL,
                       doc_nro=0, condicion_iva_receptor=CondicionIVAReceptor.CONSUMIDOR_FINAL,
                       fecha=invoice.issue_date)

        response = self.client.post(reverse('invoice-verify', args=[data['id']]))

        self.assertEqual(response.json()['status'], 'authorized')
        self.assertEqual(response.json()['cae'], '70001060000001')

    def test_verify_without_voucher_in_arca_rejects(self):
        self.wsfe.error = WSFEConnectionError(
            'Sin respuesta', punto_venta=1, tipo=CbteTipo.FACTURA_B, numero=1, safe_to_retry=False)
        data = self.create(self.make_order()).json()

        response = self.client.post(reverse('invoice-verify', args=[data['id']]))

        self.assertEqual(response.json()['status'], 'rejected')
        self.assertIsNone(response.json()['number'])

    def test_unverified_number_taken_by_a_later_voucher(self):
        # The connection dropped and ARCA never got it: the next B takes its number.
        self.wsfe.fail = 'unverified'
        lost = self.create(self.make_order()).json()
        self.wsfe.fail = None
        later = self.invoice(self.make_customer('Tom', document_number=''))
        self.assertEqual((lost['number'], later.number), (1, 1))

        response = self.client.post(reverse('invoice-verify', args=[lost['id']]))

        self.assertEqual(response.json()['status'], 'rejected')
        self.assertIn('with its number', response.json()['error_message'])
        response = self.client.post(reverse('invoice-emit', args=[lost['id']]))
        self.assertEqual(response.json()['display_number'], '00001-00000002')

    def test_full_credit_note(self):
        invoice = self.invoice(self.registered())

        response = self.client.post(reverse('invoice-credit-note', args=[invoice.pk]), {}, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.json())
        data = response.json()
        self.assertEqual(data['voucher_type'], VoucherType.CREDIT_NOTE_A)
        self.assertEqual(data['associated_invoice']['id'], invoice.pk)
        self.assertEqual(data['total_amount'], '24200.00')
        name, kwargs = self.wsfe.calls[1]
        self.assertEqual(name, 'create_credit_note_a')
        self.assertEqual(kwargs['asociado'].tipo, CbteTipo.FACTURA_A)
        self.assertEqual(kwargs['asociado'].numero, invoice.number)
        self.assertEqual(kwargs['asociado'].fecha, invoice.issue_date)
        detail = self.client.get(reverse('invoice-detail', args=[invoice.pk])).json()
        self.assertEqual(detail['credit_available'], '0.00')
        self.assertEqual(len(detail['notes']), 1)

    def test_shipping_is_one_more_line(self):
        order = self.make_order(self.registered())
        Order.objects.filter(pk=order.pk).update(shipping_cost=1210)
        response = self.create(Order.objects.get(pk=order.pk))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.json())
        invoice = Invoice.objects.get(pk=response.json()['id'])
        shipping = invoice.lines.get(order_item=None)
        self.assertEqual((shipping.description, shipping.unit_price, shipping.vat_rate),
                         ('Envío', Decimal('1210'), VatRate.VAT_21))
        self.assertEqual(invoice.total_amount, Decimal('25410.00'))

        # The full credit note credits it too, and then the order can be cancelled.
        response = self.client.post(reverse('invoice-credit-note', args=[invoice.pk]), {}, format='json')
        self.assertEqual(response.json()['total_amount'], '25410.00')
        detail = self.client.get(reverse('order-detail', args=[order.number])).json()
        self.assertNotIn('cancelled', [lock['status'] for lock in detail['status_locks']])

    def test_partial_credit_note_and_over_credit(self):
        invoice = self.invoice(self.registered())
        line = invoice.lines.get()
        url = reverse('invoice-credit-note', args=[invoice.pk])

        response = self.client.post(url, {'lines': [{'line': line.pk, 'quantity': 1}]}, format='json')
        self.assertEqual(response.json()['total_amount'], '12100.00')

        response = self.client.post(url, {'lines': [{'line': line.pk, 'quantity': 2}]}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('at most 1', response.json()['detail'])
        detail = self.client.get(reverse('invoice-detail', args=[invoice.pk])).json()
        self.assertEqual(detail['lines'][0]['credited_quantity'], 1)
        self.assertEqual(detail['credit_available'], '12100.00')

    def test_debit_note(self):
        invoice = self.invoice(self.registered())
        lines = [{'description': 'Intereses', 'quantity': 1, 'unit_price': '1210.00', 'vat_rate': VatRate.VAT_21}]

        response = self.client.post(reverse('invoice-debit-note', args=[invoice.pk]), {'lines': lines}, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.json())
        self.assertEqual(response.json()['voucher_type'], VoucherType.DEBIT_NOTE_A)
        self.assertEqual(response.json()['net_amount'], '1000.00')
        self.assertEqual(self.wsfe.calls[1][0], 'create_debit_note_a')

    def test_b_notes(self):
        invoice = self.invoice()
        lines = [{'description': 'Envío', 'quantity': 1, 'unit_price': '1210.00', 'vat_rate': VatRate.VAT_21}]

        detail = self.client.get(reverse('invoice-detail', args=[invoice.pk])).json()
        self.assertIsNone(detail['notes_unavailable_reason'])
        credit = self.client.post(reverse('invoice-credit-note', args=[invoice.pk]), {}, format='json')
        debit = self.client.post(reverse('invoice-debit-note', args=[invoice.pk]), {'lines': lines}, format='json')

        self.assertEqual(credit.status_code, status.HTTP_201_CREATED, credit.json())
        self.assertEqual(credit.json()['voucher_type'], VoucherType.CREDIT_NOTE_B)
        self.assertEqual(credit.json()['total_amount'], '24200.00')
        self.assertEqual(debit.status_code, status.HTTP_201_CREATED, debit.json())
        self.assertEqual(debit.json()['voucher_type'], VoucherType.DEBIT_NOTE_B)
        self.assertEqual(debit.json()['net_amount'], '1000.00')
        (credit_call, credit_kwargs), (debit_call, _) = self.wsfe.calls[1:]
        self.assertEqual((credit_call, debit_call), ('create_credit_note_b', 'create_debit_note_b'))
        self.assertEqual(credit_kwargs['asociado'].tipo, CbteTipo.FACTURA_B)
        self.assertEqual(credit_kwargs['doc_tipo'], DocTipo.CONSUMIDOR_FINAL)

    @override_settings(ARCA_ISSUER_VAT_CONDITION='monotributo')
    def test_c_notes(self):
        invoice = self.invoice()
        lines = [{'description': 'Envío', 'quantity': 1, 'unit_price': '1210.00', 'vat_rate': VatRate.VAT_21}]

        credit = self.client.post(reverse('invoice-credit-note', args=[invoice.pk]), {}, format='json')
        debit = self.client.post(reverse('invoice-debit-note', args=[invoice.pk]), {'lines': lines}, format='json')

        self.assertEqual(credit.status_code, status.HTTP_201_CREATED, credit.json())
        self.assertEqual(credit.json()['voucher_type'], VoucherType.CREDIT_NOTE_C)
        self.assertEqual(debit.status_code, status.HTTP_201_CREATED, debit.json())
        self.assertEqual(debit.json()['voucher_type'], VoucherType.DEBIT_NOTE_C)
        (credit_call, credit_kwargs), (debit_call, debit_kwargs) = self.wsfe.calls[1:]
        self.assertEqual((credit_call, debit_call), ('create_credit_note_c', 'create_debit_note_c'))
        self.assertEqual(credit_kwargs['asociado'].tipo, CbteTipo.FACTURA_C)
        self.assertEqual(credit_kwargs['importe_total'], Decimal('24200'))
        self.assertEqual(debit_kwargs['importe_total'], Decimal('1210'))

    def test_no_notes_on_a_note(self):
        note = services.create_credit_note(self.invoice())

        detail = self.client.get(reverse('invoice-detail', args=[note.pk])).json()

        self.assertEqual(detail['notes_unavailable_reason'], 'Notes are made on invoices.')

    def test_pdf(self):
        invoice = self.invoice(self.registered(), items=((12100, 2), (9999, 3)))

        response = self.client.get(reverse('invoice-pdf', args=[invoice.pk]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF'))

    def test_pdf_of_a_credit_note(self):
        invoice = self.invoice(self.registered())
        note = services.create_credit_note(invoice)

        response = self.client.get(reverse('invoice-pdf', args=[note.pk]))

        self.assertTrue(response.content.startswith(b'%PDF'))

    def test_pdf_of_b_and_c_notes(self):
        for condition in ('responsable_inscripto', 'monotributo'):
            with self.subTest(condition), self.settings(ARCA_ISSUER_VAT_CONDITION=condition):
                customer = self.make_customer(condition, document_number='')
                note = services.create_credit_note(self.invoice(customer))

                response = self.client.get(reverse('invoice-pdf', args=[note.pk]))

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertTrue(response.content.startswith(b'%PDF'))

    @override_settings(ARCA_ISSUER_LEGAL_NAME='')
    def test_pdf_needs_the_issuer(self):
        invoice = self.invoice()

        response = self.client.get(reverse('invoice-pdf', args=[invoice.pk]))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('ARCA_ISSUER_LEGAL_NAME', response.json()['detail'])

    def test_only_rejected_vouchers_are_deleted(self):
        invoice = self.invoice()
        response = self.client.delete(reverse('invoice-detail', args=[invoice.pk]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        bypass_invoice_guard()  # as if ARCA had refused it
        Invoice.objects.filter(pk=invoice.pk).update(status=Invoice.Status.REJECTED, cae='')
        response = self.client.delete(reverse('invoice-detail', args=[invoice.pk]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def assertRefused(self, change):
        with self.assertRaisesMessage(IntegrityError, 'has a CAE'), transaction.atomic():
            change()

    def test_database_refuses_deleting_a_voucher_with_cae(self):
        invoice = self.invoice()
        self.assertRefused(lambda: Invoice.objects.filter(pk=invoice.pk).delete())
        self.assertRefused(lambda: Invoice.objects.filter(pk=invoice.pk)._raw_delete(using='default'))

    def test_database_refuses_changing_what_arca_authorized(self):
        invoice = self.invoice()
        invoices = Invoice.objects.filter(pk=invoice.pk)
        self.assertRefused(lambda: invoices.update(cae='70000000000000'))
        self.assertRefused(lambda: invoices.update(total_amount=1))
        self.assertRefused(lambda: invoices.update(status=Invoice.Status.REJECTED))
        self.assertRefused(lambda: invoice.lines.update(quantity=5))
        self.assertRefused(lambda: invoice.vat.all().delete())
        self.assertRefused(lambda: InvoiceVat.objects.create(invoice=invoice, rate=VatRate.VAT_21, base=1, amount=0))
        line = invoice.lines.first()
        self.assertRefused(lambda: InvoiceLine.objects.create(
            invoice=invoice, description='x', quantity=1, unit_price=1, vat_rate=line.vat_rate))
        # What isn't ARCA's stays writable.
        invoices.update(error_message='note', observations=[])

    def test_notes_on_a_voucher_with_cae_still_work(self):
        invoice = self.invoice()
        note = services.create_credit_note(invoice)
        self.assertEqual(note.status, Invoice.Status.AUTHORIZED)

    def test_the_emission_is_audited_with_who_emitted_it(self):
        with self.assertLogs('billing', 'INFO') as logs:
            invoice = self.invoice()
        self.assertIn(f'CAE {invoice.cae}', logs.output[-1])
        entry = LogEntry.objects.get_for_object(invoice).filter(
            action=LogEntry.Action.UPDATE, changes__has_key='cae').get()
        self.assertEqual(entry.actor.username, 'admin')
        self.assertNotIn('arca_response', entry.changes_dict)

    def test_bypass_lets_the_transaction_delete_it(self):
        invoice = self.invoice()
        with transaction.atomic():
            bypass_invoice_guard()
            Invoice.objects.filter(pk=invoice.pk).delete()
        self.assertFalse(Invoice.objects.filter(pk=invoice.pk).exists())

    def test_django_admin_is_read_only(self):
        request = RequestFactory().get('/')
        request.user = User.objects.create(username='root', is_staff=True, is_superuser=True)
        invoice_admin = admin_site._registry[Invoice]
        invoice = self.invoice()
        self.assertTrue(invoice_admin.has_view_permission(request, invoice))
        self.assertFalse(invoice_admin.has_add_permission(request))
        self.assertFalse(invoice_admin.has_change_permission(request, invoice))
        self.assertFalse(invoice_admin.has_delete_permission(request, invoice))
        item_inline = next(
            inline for inline in admin_site._registry[Order].get_inline_instances(request, invoice.order))
        self.assertFalse(item_inline.has_delete_permission(request, invoice.order))
        self.assertTrue(item_inline.has_delete_permission(request, self.make_order(invoice.order.customer)))

    def test_filters(self):
        invoice = self.invoice(self.registered())
        services.create_credit_note(invoice)
        self.invoice()

        def ids(**params):
            return [row['id'] for row in self.client.get(reverse('invoice-list'), params).json()['results']]

        self.assertEqual(len(ids(kind='credit_note')), 1)
        self.assertEqual(len(ids(voucher_type=[VoucherType.INVOICE_A, VoucherType.INVOICE_B])), 2)
        self.assertEqual(ids(order=invoice.order_id, kind='invoice'), [invoice.pk])


class OrderStatusLockTests(FixturesMixin, APITestCase):
    """What an order's invoice says about the statuses it can move to (`order_status_locks`)."""

    def setUp(self):
        self.client.force_login(make_staff())
        patcher = mock.patch('billing.services.get_wsfe', return_value=FakeWSFE())
        patcher.start()
        self.addCleanup(patcher.stop)

    def set_status(self, order, new_status):
        return self.client.patch(
            reverse('order-detail', args=[order.number]), {'status': new_status}, format='json')

    def locks(self, order):
        response = self.client.get(reverse('order-detail', args=[order.number]))
        return {lock['status']: lock['reason'] for lock in response.json()['status_locks']}

    def test_an_invoiced_order_keeps_moving_forward(self):
        order = services.create_invoice(self.make_order()).order
        for new_status in ('shipped', 'delivered', 'paid'):
            with self.subTest(new_status=new_status):
                response = self.set_status(order, new_status)
                self.assertEqual(response.status_code, status.HTTP_200_OK, response.json())

    def test_an_invoiced_order_cant_go_back_to_pending_or_be_cancelled(self):
        order = services.create_invoice(self.make_order()).order
        self.assertEqual(set(self.locks(order)), {'pending', 'cancelled'})
        for new_status in ('pending', 'cancelled'):
            with self.subTest(new_status=new_status):
                response = self.set_status(order, new_status)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.json()['status'], [self.locks(order)[new_status]])
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PAID)

    def test_a_rejected_invoice_locks_nothing(self):
        order = self.make_order()
        services.reject(services.save_draft(*services.build_invoice(order)), 'Rejected')
        self.assertEqual(self.locks(order), {})
        self.assertEqual(self.set_status(order, 'cancelled').status_code, status.HTTP_200_OK)

    def test_a_fully_credited_order_can_be_cancelled_but_not_unpaid(self):
        invoice = services.create_invoice(self.make_order(self.registered(), items=((100, 2),)))
        line = invoice.lines.get()
        services.create_credit_note(invoice, [(line, 1)])
        self.assertIn('cancelled', self.locks(invoice.order))

        services.create_credit_note(invoice)
        self.assertEqual(set(self.locks(invoice.order)), {'pending'})
        response = self.set_status(invoice.order, 'cancelled')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.json())

    def test_an_invoiced_order_cant_be_deleted(self):
        invoice = services.create_invoice(self.make_order(self.registered()))
        services.create_credit_note(invoice)
        order = invoice.order
        detail = self.client.get(reverse('order-detail', args=[order.number])).json()
        self.assertIsNotNone(detail['delete_lock'])

        response = self.client.delete(reverse('order-detail', args=[order.number]))

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.json()['detail'], detail['delete_lock'])
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())

    def test_deleting_an_order_deletes_its_rejected_invoices(self):
        order = self.make_order()
        rejected = services.reject(services.save_draft(*services.build_invoice(order)), 'Rejected')
        detail = self.client.get(reverse('order-detail', args=[order.number])).json()
        self.assertIsNone(detail['delete_lock'])

        response = self.client.delete(reverse('order-detail', args=[order.number]))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Order.objects.filter(pk=order.pk).exists())
        self.assertFalse(Invoice.objects.filter(pk=rejected.pk).exists())

    def test_a_shipped_order_can_be_invoiced(self):
        order = self.make_order(status=Order.Status.SHIPPED)
        response = self.client.get(reverse('order-list'), {'invoice_status': ['to_invoice']})
        self.assertEqual([o['number'] for o in response.json()['results']], [order.number])
        self.assertEqual(services.create_invoice(order).status, Invoice.Status.AUTHORIZED)


DB_TASKS = override_settings(TASKS={'default': {'BACKEND': 'django_tasks_db.DatabaseBackend'}})


class EmissionTests(FixturesMixin, TestCase):
    """The worker's side (`services.emit`, `verify`, `watch`): each step saved before the next,
    and a voucher whose fate is unknown is found in ARCA, never emitted again."""

    def setUp(self):
        self.wsfe = FakeWSFE()
        patcher = mock.patch('billing.services.get_wsfe', return_value=self.wsfe)
        patcher.start()
        self.addCleanup(patcher.stop)

    def draft(self) -> Invoice:
        """A pending invoice, saved and not emitted yet."""
        return services.save_draft(*services.build_invoice(self.make_order()))

    def in_arca(self, invoice, **changes):
        """ARCA authorizes the invoice behind our back (its answer got lost)."""
        invoice.refresh_from_db()
        self.wsfe.emit(
            CbteTipo(invoice.voucher_type), invoice.point_of_sale,
            **amounts.voucher_amounts(list(invoice.lines.all()), invoice.letter),
            doc_tipo=DocTipo(invoice.receptor_document_type),
            doc_nro=int(invoice.receptor_document_number or 0),
            condicion_iva_receptor=CondicionIVAReceptor(invoice.receptor_vat_condition),
            **({'fecha': invoice.issue_date} | changes),
        )

    def lost(self) -> Invoice:
        """Unverified: something unexpected failed after asking ARCA for the CAE."""
        self.wsfe.error = RuntimeError('lost answer')
        with self.assertLogs('billing.services', 'ERROR'):
            invoice = services.emit(self.draft().pk)
        self.wsfe.error = None
        return invoice

    @staticmethod
    def queued(task):
        from django_tasks_db.models import DBTaskResult

        return DBTaskResult.objects.filter(task_path=f'billing.tasks.{task}')

    @DB_TASKS
    def test_the_request_queues_it_and_the_worker_emits_it(self):
        invoice = services.create_invoice(self.make_order())

        self.assertEqual(invoice.status, Invoice.Status.PENDING)
        self.assertEqual(self.wsfe.calls, [])
        task = self.queued('emit_invoice').get()
        self.assertEqual(task.args_kwargs['args'], [invoice.pk])

        invoice = services.emit(invoice.pk)

        self.assertEqual((invoice.status, invoice.number, invoice.base_number), (Invoice.Status.AUTHORIZED, 1, 0))
        self.assertEqual(self.wsfe.calls[0][1]['fecha'], invoice.issue_date)
        # Its watch was queued before asking ARCA, for later.
        watch = self.queued('watch_invoice').get()
        self.assertEqual(watch.args_kwargs['args'], [invoice.pk, 0])
        self.assertGreater(watch.run_after, invoice.sending_started_at)

    def test_a_task_delivered_twice_emits_once(self):
        invoice = self.draft()
        services.emit(invoice.pk)
        again = services.emit(invoice.pk)
        self.assertEqual(len(self.wsfe.calls), 1)
        self.assertEqual(again.status, Invoice.Status.AUTHORIZED)

    def test_an_unexpected_error_leaves_it_unverified_until_found_in_arca(self):
        invoice = self.lost()
        self.assertEqual((invoice.status, invoice.number, invoice.base_number), (Invoice.Status.UNVERIFIED, None, 0))
        with self.assertRaises(InvoicingError):
            services.retry(invoice)

        self.in_arca(invoice)
        invoice = services.verify(invoice)

        self.assertEqual((invoice.status, invoice.number), (Invoice.Status.AUTHORIZED, 1))

    def test_verify_skips_the_numbers_of_other_invoices(self):
        lost = self.lost()
        # ARCA never got it: the next invoice, identical, took number 1.
        later = services.emit(self.draft().pk)
        self.assertEqual(later.number, 1)

        lost = services.verify(lost)

        self.assertEqual(lost.status, Invoice.Status.REJECTED)
        self.assertIn('no record', lost.error_message)
        self.assertIn('RuntimeError', lost.error_message)

    def test_verify_compares_the_date(self):
        invoice = self.lost()
        self.in_arca(invoice, fecha=invoice.issue_date - timedelta(days=1))
        self.assertEqual(services.verify(invoice).status, Invoice.Status.REJECTED)

    def test_verify_concludes_nothing_while_arca_doesnt_answer(self):
        invoice = self.lost()
        with mock.patch.object(self.wsfe, 'last_voucher_number', side_effect=ConnectionError('down')), \
                self.assertRaises(InvoicingError):
            services.verify(invoice)
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, Invoice.Status.UNVERIFIED)

    def sending(self, minutes_ago) -> Invoice:
        """Taken by a worker that asked for the CAE and saved nothing more."""
        invoice = self.draft()
        Invoice.objects.filter(pk=invoice.pk).update(
            status=Invoice.Status.SENDING, base_number=0, issue_date=date(2026, 10, 26),
            sending_started_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago))
        invoice.refresh_from_db()
        return invoice

    def test_watch_settles_a_voucher_whose_worker_died(self):
        invoice = self.sending(minutes_ago=11)
        self.in_arca(invoice)

        with self.assertLogs('billing.services', 'ERROR'):
            services.watch(invoice.pk)

        invoice.refresh_from_db()
        self.assertEqual((invoice.status, invoice.number), (Invoice.Status.AUTHORIZED, 1))

    def test_watch_waits_while_the_worker_may_still_be_sending(self):
        invoice = self.sending(minutes_ago=1)
        services.watch(invoice.pk)
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, Invoice.Status.SENDING)

    @DB_TASKS
    def test_watch_looks_again_later_until_it_settles(self):
        invoice = self.lost()
        with mock.patch.object(self.wsfe, 'last_voucher_number', side_effect=ConnectionError('down')), \
                self.assertLogs('billing.services', 'WARNING'):
            services.watch(invoice.pk, attempt=3)
        # The first one, queued by its emission, and the next one.
        watch = self.queued('watch_invoice').latest('enqueued_at')
        self.assertEqual(watch.args_kwargs['args'], [invoice.pk, 4])
        self.assertGreater(watch.run_after, datetime.now(timezone.utc) + timedelta(minutes=15))

    def test_an_authorized_voucher_that_couldnt_be_saved_is_verified(self):
        with mock.patch('billing.services.authorize', side_effect=DatabaseError('disk full')), \
                self.assertLogs('billing.services', 'CRITICAL'):
            invoice = services.emit(self.draft().pk)
        self.assertEqual(invoice.status, Invoice.Status.SENDING)

        Invoice.objects.filter(pk=invoice.pk).update(sending_started_at=datetime.now(timezone.utc) - timedelta(minutes=11))
        with self.assertLogs('billing.services', 'ERROR'):
            services.watch(invoice.pk)

        invoice.refresh_from_db()
        voucher = self.wsfe.vouchers[(invoice.point_of_sale, CbteTipo.FACTURA_B, 1)]
        self.assertEqual((invoice.status, invoice.cae), (Invoice.Status.AUTHORIZED, voucher.cae))

    def test_arca_is_never_asked_inside_a_transaction(self):
        real = mock.create_autospec(WSFE, instance=True)
        invoice = self.draft()
        with self.assertRaises(RuntimeError):
            services.emit(invoice.pk, real)
        real.last_voucher_number.assert_not_called()
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, Invoice.Status.PENDING)


class DjangoTicketCacheTests(SimpleTestCase):
    def setUp(self):
        backend = LocMemCache("arca-tests", {})
        # LocMemCache shares its storage by name: a lock left by one test would block the next.
        self.addCleanup(backend.clear)
        self.cache = DjangoTicketCache(backend)

    def make_ticket(self, expires_in: timedelta) -> AccessTicket:
        now = datetime.now(timezone.utc)
        return AccessTicket(
            token="token",
            sign="sign",
            generation_time=now - timedelta(minutes=1),
            expiration_time=now + expires_in,
        )

    def test_roundtrip(self):
        ticket = self.make_ticket(timedelta(hours=12))
        self.cache.set("wsfe", ticket)

        self.assertEqual(self.cache.get("wsfe"), ticket)

    def test_missing_key(self):
        self.assertIsNone(self.cache.get("wsfe"))

    def test_expired_ticket_is_not_stored(self):
        self.cache.set("wsfe", self.make_ticket(timedelta(seconds=-1)))

        self.assertIsNone(self.cache.get("wsfe"))

    def test_lock_waits_for_the_holder(self):
        events = []

        def contender():
            with self.cache.lock("wsfe"):
                events.append("contender")

        with self.cache.lock("wsfe"):
            thread = threading.Thread(target=contender)
            thread.start()
            thread.join(timeout=0.3)
            events.append("holder")
        thread.join(timeout=1)

        self.assertEqual(events, ["holder", "contender"])

    def test_lock_is_released(self):
        with self.cache.lock("wsfe"):
            pass

        with self.cache.lock("wsfe"):  # would wait LOCK_TIMEOUT if still held
            pass

    def test_expired_lock_does_not_release_another_holder(self):
        lock_key = "arca:access_ticket:wsfe:lock"
        with self.cache.lock("wsfe"):
            # Ours expired and another worker took it.
            self.cache._cache.set(lock_key, "other")

        self.assertEqual(self.cache._cache.get(lock_key), "other")


class ARCAHomologacionGuardTests(SimpleTestCase):
    @override_settings(ARCA_ENVIRONMENT='produccion')
    def test_refuses_production(self):
        # Only setUpClass runs: no test method, so nothing is emitted even if the guard broke.
        with self.assertRaisesMessage(ImproperlyConfigured, "not in 'produccion'"):
            ARCAHomologacionTests.setUpClass()


@unittest.skipUnless(
    os.environ.get("ARCA_INTEGRATION_TESTS"), "Definir ARCA_INTEGRATION_TESTS=1 para usar ARCA"
)
@override_settings(MEDIA_ROOT=tempfile.mkdtemp(), **PDF_ISSUER)
class ARCAHomologacionTests(FixturesMixin, TransactionTestCase):
    """Emite contra el ambiente de homologación de ARCA con el certificado configurado.

    Sin la transacción de TestCase: ARCA nunca se consulta dentro de una (`services.emit`).
    Cada corrida consume numeración: 10 comprobantes (Factura B x2, Factura A y Factura C, más una
    Nota de Crédito y una de Débito de cada letra). Las consultas (`verify`) no emiten nada.
    """

    # Ficticia, con dígito verificador válido. No puede ser la del emisor: ARCA la rechaza como
    # receptor. Otra con ARCA_TEST_RECEPTOR_CUIT si homologación la rechazara.
    RECEPTOR_CUIT = os.environ.get("ARCA_TEST_RECEPTOR_CUIT", CUIT)

    @classmethod
    def setUpClass(cls):
        # Never in production: these vouchers would be real, with fiscal validity. It fails instead
        # of skipping, so a run that asked for it doesn't pass silently.
        if settings.ARCA_ENVIRONMENT != Environment.HOMOLOGACION:
            raise ImproperlyConfigured(
                'ARCAHomologacionTests emits real vouchers: it only runs in homologación, '
                f'not in {settings.ARCA_ENVIRONMENT!r}.')
        super().setUpClass()
        get_wsfe.cache_clear()

    def assertAuthorized(self, voucher: Invoice, voucher_type: VoucherType):
        self.assertEqual(voucher.status, Invoice.Status.AUTHORIZED, voucher.error_message)
        self.assertEqual(voucher.type, voucher_type)
        self.assertEqual(len(voucher.cae), 14)
        self.assertGreater(voucher.number, 0)
        self.assertGreaterEqual(voucher.cae_expiration_date, voucher.issue_date)
        # The PDF checks its items against what ARCA authorized.
        self.assertTrue(invoice_pdf(voucher).startswith(b'%PDF'))

    def test_factura_b_to_unidentified_final_consumer_with_notes(self):
        order = self.make_order(items=((16650, 2), (9800, 1, VatRate.VAT_10_5)))

        invoice = services.create_invoice(order)

        self.assertAuthorized(invoice, VoucherType.INVOICE_B)
        self.assertEqual(invoice.receptor_document_type, 99)
        self.assertEqual(invoice.total_amount, Decimal('43100.00'))
        self.assertEqual(
            sorted(invoice.vat.values_list('rate', flat=True)), [VatRate.VAT_10_5, VatRate.VAT_21])

        # Partial: one unit of the first line.
        line = invoice.lines.get(vat_rate=VatRate.VAT_21)
        credit = services.create_credit_note(invoice, [(line, 1)])

        self.assertAuthorized(credit, VoucherType.CREDIT_NOTE_B)
        self.assertEqual(credit.total_amount, Decimal('16650.00'))
        associated = credit.arca_response['asociados'][0]
        self.assertEqual((associated['tipo'], associated['numero']), (VoucherType.INVOICE_B, invoice.number))

        debit = services.create_debit_note(invoice, [{
            'description': 'Envío', 'quantity': 1,
            'unit_price': Decimal('1210.00'), 'vat_rate': VatRate.VAT_21,
        }])

        self.assertAuthorized(debit, VoucherType.DEBIT_NOTE_B)
        self.assertEqual(debit.total_amount, Decimal('1210.00'))
        self.assertEqual(debit.vat_amount, Decimal('210.00'))

    def test_factura_b_to_identified_final_consumer(self):
        customer = self.make_customer(document_type=Customer.DocumentType.DNI, document_number='30123456')

        invoice = services.create_invoice(self.make_order(customer))

        self.assertAuthorized(invoice, VoucherType.INVOICE_B)
        self.assertEqual(invoice.arca_response['doc_tipo'], DocTipo.DNI)
        self.assertEqual(invoice.arca_response['doc_nro'], 30123456)

    def test_factura_a_with_credit_and_debit_notes(self):
        customer = self.make_customer(
            'Receptor A', document_type=Customer.DocumentType.CUIT,
            document_number=self.RECEPTOR_CUIT, vat_condition=Customer.VatCondition.REGISTERED,
            address='Av. Siempre Viva 742')
        order = self.make_order(customer, items=(
            (12100, 3), (11050, 2, VatRate.VAT_10_5), (5000, 1, VatRate.EXEMPT)))

        invoice = services.create_invoice(order)

        self.assertAuthorized(invoice, VoucherType.INVOICE_A)
        self.assertEqual(invoice.net_amount, Decimal('50000.00'))
        self.assertEqual(invoice.vat_amount, Decimal('8400.00'))
        self.assertEqual(invoice.exempt_amount, Decimal('5000.00'))
        self.assertEqual(invoice.total_amount, Decimal('63400.00'))

        # Partial: one unit of the first line.
        line = invoice.lines.get(vat_rate=VatRate.VAT_21)
        credit = services.create_credit_note(invoice, [(line, 1)])

        self.assertAuthorized(credit, VoucherType.CREDIT_NOTE_A)
        self.assertEqual(credit.total_amount, Decimal('12100.00'))
        associated = credit.arca_response['asociados'][0]
        self.assertEqual((associated['tipo'], associated['numero']), (VoucherType.INVOICE_A, invoice.number))
        self.assertEqual(services.credit_available(invoice), Decimal('51300.00'))

        debit = services.create_debit_note(invoice, [{
            'description': 'Intereses por pago fuera de término', 'quantity': 1,
            'unit_price': Decimal('1210.00'), 'vat_rate': VatRate.VAT_21,
        }])

        self.assertAuthorized(debit, VoucherType.DEBIT_NOTE_A)
        self.assertEqual(debit.net_amount, Decimal('1000.00'))
        self.assertEqual(debit.vat_amount, Decimal('210.00'))

    @override_settings(ARCA_ISSUER_VAT_CONDITION='monotributo')
    def test_factura_c_with_notes(self):
        invoice = services.create_invoice(self.make_order(items=((12100, 2), (5000, 1, VatRate.EXEMPT))))

        self.assertAuthorized(invoice, VoucherType.INVOICE_C)
        self.assertEqual(invoice.total_amount, Decimal('29200.00'))
        self.assertEqual(invoice.vat_amount, 0)
        self.assertFalse(invoice.vat.exists())

        # Full: every line.
        credit = services.create_credit_note(invoice)

        self.assertAuthorized(credit, VoucherType.CREDIT_NOTE_C)
        self.assertEqual(credit.total_amount, Decimal('29200.00'))
        associated = credit.arca_response['asociados'][0]
        self.assertEqual((associated['tipo'], associated['numero']), (VoucherType.INVOICE_C, invoice.number))
        self.assertEqual(services.credit_available(invoice), 0)

        debit = services.create_debit_note(invoice, [{
            'description': 'Envío', 'quantity': 1,
            'unit_price': Decimal('1210.00'), 'vat_rate': VatRate.VAT_21,
        }])

        self.assertAuthorized(debit, VoucherType.DEBIT_NOTE_C)
        self.assertEqual(debit.total_amount, Decimal('1210.00'))
        self.assertEqual(debit.vat_amount, 0)

    def test_verify(self):
        """Asks ARCA for vouchers without emitting: the last authorized B, and one that doesn't
        exist yet."""
        wsfe = get_wsfe()
        last = wsfe.last_voucher_number(settings.ARCA_POINT_OF_SALE, CbteTipo.FACTURA_B)
        if not last:
            self.skipTest('There is no Factura B in homologación yet')
        voucher = wsfe.get_voucher(settings.ARCA_POINT_OF_SALE, CbteTipo.FACTURA_B, last)

        invoice = services.verify(self.unverified(last, voucher))

        self.assertEqual(invoice.status, Invoice.Status.AUTHORIZED)
        self.assertEqual(invoice.cae, voucher.cae)

        missing = services.verify(self.unverified(last + 1000, voucher))

        self.assertEqual(missing.status, Invoice.Status.REJECTED)
        self.assertIsNone(missing.number)

    def unverified(self, number, voucher) -> Invoice:
        """A Factura B left unverified with `number`, with the data `verify` compares."""
        customer = self.make_customer(f'Jerry {number}', document_number='')
        invoice, lines = services.build_invoice(self.make_order(customer))
        invoice.number = number
        invoice.total_amount = voucher.importe_total
        invoice.receptor_document_number = str(voucher.doc_nro or '')
        services.save_draft(invoice, lines)
        Invoice.objects.filter(pk=invoice.pk).update(status=Invoice.Status.UNVERIFIED)
        return invoice
