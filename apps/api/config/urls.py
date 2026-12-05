from urllib.parse import urlsplit

from django.contrib import admin
from django.urls import include, path, re_path
from django.conf import settings
from django.conf.urls.static import static
from django.http import Http404

from accounts.admin_site import MFAAdminSite
from config.views import admin_spa, health


def no_provider_redirect(request):
    # Google logs in with an ID token from the store's button (/api/auth/provider/token). The
    # redirect flow's callback isn't mounted: without this it fails with a 500.
    raise Http404


# The API, under /api/: the same path the frontends' browsers use (each one's /api, same origin),
# and out of the way of the admin's pages, which Django serves in production (admin_spa below).
api_urlpatterns = [
    path('health/', health, name='health'),
    path('auth/', include('accounts.urls')),
    path('_allauth/browser/v1/auth/provider/redirect', no_provider_redirect),
    path('_allauth/', include('allauth.headless.urls')),
    path('', include('store.urls')),
    path('', include('orders.urls')),
    path('', include('billing.urls')),
    path('', include('assistant.urls')),
    path('', include('checkout.urls')),
    path('', include('payments.urls')),
    path('', include('shipping.urls')),
    path('', include('revocations.urls')),
]

urlpatterns = [
    path('api/', include(api_urlpatterns)),
]

if settings.DJANGO_ADMIN_URL:
    if settings.REQUIRE_2FA:
        # Only sessions that passed the second factor in (the Django admin's own login doesn't
        # ask for it): Django's documented way to change the default site's behaviour.
        admin.site.__class__ = MFAAdminSite
    urlpatterns.append(path(settings.DJANGO_ADMIN_URL, admin.site.urls))

# Media served by Django in development only (static() is a no-op without DEBUG anyway). By the
# path of MEDIA_URL: static() serves nothing for an absolute URL.
if settings.DEBUG:
    urlpatterns += static(urlsplit(settings.MEDIA_URL).path, document_root=settings.MEDIA_ROOT)

# Last: every other path is a page of the admin (ADMIN_DIST_DIR; 404 without it, as in development).
# Not /api/ nor /static/: a missing endpoint or file stays a 404, not the admin's HTML.
urlpatterns.append(re_path(r'^(?!api/|static/)(?P<path>.*)$', admin_spa, name='admin-spa'))
