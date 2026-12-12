"""Background tasks of payments (django-tasks): queued in Postgres in production and run by the
`worker` service (`manage.py db_worker`)."""
from django_tasks import task

from . import services


@task
def send_payment_received(order_id: int, look: int = 0) -> None:
    services.payment_received(order_id, look)


@task
def credit_refunded_order(order_id: int, restock: bool) -> None:
    services.credit_order(order_id, restock=restock)
