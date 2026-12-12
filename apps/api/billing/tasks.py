"""Background tasks of the emission (django-tasks): queued in Postgres in production and run by
the `worker` service (`manage.py db_worker`). They return nothing: their result is the voucher."""
from django_tasks import task

from . import services


@task
def emit_invoice(invoice_id: int) -> None:
    services.emit(invoice_id)


@task
def watch_invoice(invoice_id: int, attempt: int = 0) -> None:
    services.watch(invoice_id, attempt)
