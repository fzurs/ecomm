import json
from pathlib import Path

from allauth.headless.spec.internal.schema import get_schema
from django.core.management.base import BaseCommand

API_PREFIX = '/api'


class Command(BaseCommand):
    help = "Writes allauth headless' OpenAPI spec (as configured here) for the frontends' client."

    def add_arguments(self, parser):
        parser.add_argument('--file', type=Path, required=True)

    def handle(self, *args, file, **options):
        schema = get_schema()
        # Mounted under /api/ (config/urls.py), the client's base URL: like drf-spectacular's
        # SCHEMA_PATH_PREFIX_TRIM, the paths go without it, so the operations keep their names.
        schema['paths'] = {
            path.removeprefix(API_PREFIX): operations for path, operations in schema['paths'].items()}
        schema['servers'] = [{'url': API_PREFIX}]
        file.write_text(json.dumps(schema, indent=2))
