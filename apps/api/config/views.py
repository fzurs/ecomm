import logging

from django.conf import settings
from django.core.cache import caches
from django.db import connection
from django.http import Http404, HttpResponse, JsonResponse
from django.views.decorators.http import require_GET, require_safe

logger = logging.getLogger(__name__)


@require_GET
def health(request):
    """For Docker's healthcheck and the uptime monitor (at the admin's /api/health/): the database
    and the caches (Redis in production) answer. No session nor data: anybody can ask."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        for alias in settings.CACHES:
            caches[alias].get("health")
    except Exception:
        logger.exception("Health check failed")
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})


@require_safe
def admin_spa(request, path=''):
    """The admin's page (apps/admin's build, ADMIN_DIST_DIR) for any of its routes: the browser's
    router picks the page. Its assets (/assets/...) WhiteNoise serves before this. Not cached, so
    a deploy shows up at the next load; the assets it points to have hashed names."""
    if settings.ADMIN_DIST_DIR is None:
        raise Http404
    index = settings.ADMIN_DIST_DIR / 'index.html'
    response = HttpResponse(index.read_bytes(), content_type='text/html; charset=utf-8')
    response['Cache-Control'] = 'no-cache'
    return response
