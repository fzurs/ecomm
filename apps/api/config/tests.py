import tempfile
from pathlib import Path
from unittest import mock

from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse


class HealthTests(TestCase):
    def test_it_answers_without_a_session(self):
        response = self.client.get(reverse('health'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})

    def test_a_database_down_is_a_503(self):
        with mock.patch.object(connection, 'cursor', side_effect=Exception('down')), \
                self.assertLogs('config.views', 'ERROR'):
            response = self.client.get(reverse('health'))
        self.assertEqual(response.status_code, 503)


def admin_build():
    dist = Path(tempfile.mkdtemp())
    (dist / 'index.html').write_text('<!doctype html><title>Admin</title>')
    return dist


class AdminSpaTests(TestCase):
    """Production serves the admin's build: its page for any route but the API's."""

    def test_any_route_gets_the_admin_page(self):
        with override_settings(ADMIN_DIST_DIR=admin_build()):
            for path in ('/', '/orders/ORD-000001', '/invoices/1/credit-note?x=1'):
                with self.subTest(path=path):
                    response = self.client.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertContains(response, '<title>Admin</title>')
                    # A deploy shows up at the next load.
                    self.assertEqual(response['Cache-Control'], 'no-cache')

    def test_the_api_keeps_its_404(self):
        with override_settings(ADMIN_DIST_DIR=admin_build()):
            response = self.client.get('/api/no-such-thing/')
        self.assertEqual(response.status_code, 404)
        self.assertNotIn(b'<title>Admin</title>', response.content)

    def test_without_a_build_there_is_no_admin(self):
        # Development: Vite serves it.
        with override_settings(ADMIN_DIST_DIR=None):
            self.assertEqual(self.client.get('/orders').status_code, 404)

    def test_only_reads(self):
        with override_settings(ADMIN_DIST_DIR=admin_build()):
            self.assertEqual(self.client.post('/orders').status_code, 405)
