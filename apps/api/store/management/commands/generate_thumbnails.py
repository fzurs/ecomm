from django.core.management.base import BaseCommand
from django.db.models import Q

from orders.models import Customer
from store.models import Product


class Command(BaseCommand):
    help = "Makes the thumbnails of the products' and customers' images that have none."

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true', help='Makes them all again.')

    def handle(self, *args, force=False, **options):
        for model in (Product, Customer):
            queryset = model.objects.exclude(image='').exclude(image=None)
            if not force:
                queryset = queryset.filter(Q(image_thumbnail='') | Q(image_thumbnail__isnull=True))
            made = 0
            for obj in queryset.only('pk', 'image', 'image_thumbnail'):
                if force:
                    obj._thumbnail_source = None
                if obj.update_thumbnail():
                    obj.save(update_fields=['image_thumbnail'])
                    made += bool(obj.image_thumbnail)
            self.stdout.write(f'{model.__name__}: {made} thumbnails made')
