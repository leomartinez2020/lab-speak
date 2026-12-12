import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import AUDIO_STORAGE, AWS_REGION, S3_BUCKET, SECRET_KEY

if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set in production.")
if AUDIO_STORAGE != "s3" or not (S3_BUCKET and AWS_REGION):
    raise ImproperlyConfigured("Production needs AUDIO_STORAGE=s3, S3_BUCKET and AWS_REGION.")
# boto3 reads these straight from the environment. A stray "\r" or space (from a CRLF
# copy on Windows) makes every presigned URL fail with SignatureDoesNotMatch, silently.
for _name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
    _value = os.environ.get(_name)
    if _value is not None and _value != _value.strip():
        raise ImproperlyConfigured(f"{_name} has leading or trailing whitespace.")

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

# Firebase Hosting strips every cookie except `__session` before forwarding requests to
# Cloud Run, so the admin session must use that name, and the CSRF token lives in the
# session instead of its own cookie.
SESSION_COOKIE_NAME = "__session"
CSRF_USE_SESSIONS = True

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
