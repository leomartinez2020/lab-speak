from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import AUDIO_STORAGE, AWS_REGION, S3_BUCKET, SECRET_KEY

if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set in production.")
if AUDIO_STORAGE != "s3" or not (S3_BUCKET and AWS_REGION):
    raise ImproperlyConfigured("Production needs AUDIO_STORAGE=s3, S3_BUCKET and AWS_REGION.")

DEBUG = False

# ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS come from the environment (see base.py):
# the exact Cloud Run hosts, set by deploy/deploy.sh.

# Cloud Run terminates TLS and forwards the original scheme in this header.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
# Start short; raise (and consider subdomains/preload) once the domain setup is final.
SECURE_HSTS_SECONDS = 3600
# Deliberately off while we serve from *.run.app, whose subdomains we don't control.
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
