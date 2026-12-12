"""Production settings, checked in a subprocess so they load exactly as on Cloud Run."""

import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent

PROD_ENV = {
    "DJANGO_SETTINGS_MODULE": "config.settings.prod",
    "DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
    "DJANGO_DEBUG": "false",
    "DATABASE_URL": "postgres://u:p@db.invalid:5432/app",
    "DATABASE_URL_DIRECT": "postgres://u:p@db.invalid:5432/app",
    "ALLOWED_HOSTS": "labspeak-api-123.us-east4.run.app",
    "CSRF_TRUSTED_ORIGINS": "https://labspeak-api-123.us-east4.run.app",
    "AUDIO_STORAGE": "s3",
    "S3_BUCKET": "labspeak-audio-test",
    "AWS_REGION": "us-east-1",
}


def run(args, **env_overrides):
    env = {**os.environ, **PROD_ENV, **env_overrides}
    return subprocess.run(
        [sys.executable, *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_deploy_check_has_no_warnings():
    result = run(["manage.py", "check", "--deploy", "--fail-level", "WARNING"])
    assert result.returncode == 0, result.stdout + result.stderr


def test_prod_settings_values():
    script = (
        "import django, json; django.setup(); from django.conf import settings as s; "
        "print(json.dumps({'debug': s.DEBUG, 'middleware': s.MIDDLEWARE, "
        "'static': s.STORAGES['staticfiles']['BACKEND'], 'ssl': s.SECURE_SSL_REDIRECT, "
        "'proxy': list(s.SECURE_PROXY_SSL_HEADER), 'hsts': s.SECURE_HSTS_SECONDS, "
        "'cookies': [s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE], "
        "'hosts': s.ALLOWED_HOSTS, 'csrf': s.CSRF_TRUSTED_ORIGINS, "
        "'conn_max_age': s.DATABASES['default']['CONN_MAX_AGE'], "
        "'no_server_cursors': s.DATABASES['default']['DISABLE_SERVER_SIDE_CURSORS'], "
        "'session_cookie': s.SESSION_COOKIE_NAME, 'csrf_sessions': s.CSRF_USE_SESSIONS}))"
    )
    result = run(["-c", script])
    assert result.returncode == 0, result.stderr
    values = json.loads(result.stdout.strip().splitlines()[-1])

    assert values["debug"] is False
    middleware = values["middleware"]
    security = middleware.index("django.middleware.security.SecurityMiddleware")
    assert middleware[security + 1] == "whitenoise.middleware.WhiteNoiseMiddleware"
    assert values["static"] == "whitenoise.storage.CompressedManifestStaticFilesStorage"
    assert values["ssl"] is True
    assert values["proxy"] == ["HTTP_X_FORWARDED_PROTO", "https"]
    assert values["hsts"] > 0
    assert values["cookies"] == [True, True]
    assert values["hosts"] == ["labspeak-api-123.us-east4.run.app"]
    assert values["csrf"] == ["https://labspeak-api-123.us-east4.run.app"]
    assert values["conn_max_age"] == 0
    assert values["no_server_cursors"] is True
    # Firebase Hosting only forwards the `__session` cookie.
    assert values["session_cookie"] == "__session"
    assert values["csrf_sessions"] is True


def test_prod_refuses_to_start_without_secret_key():
    result = run(["-c", "import django; django.setup()"], DJANGO_SECRET_KEY="")
    assert result.returncode != 0
    assert "DJANGO_SECRET_KEY must be set in production" in result.stderr


def test_prod_refuses_to_start_without_s3_storage():
    result = run(["-c", "import django; django.setup()"], AUDIO_STORAGE="fake")
    assert result.returncode != 0
    assert "Production needs AUDIO_STORAGE=s3" in result.stderr


def test_aws_credentials_with_whitespace_are_refused():

    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        for bad in ("abc\r", " abc", "abc\n"):
            result = run(["manage.py", "check"], **{name: bad})
            assert result.returncode != 0, (name, repr(bad))
            assert f"{name} has leading or trailing whitespace" in result.stderr
            assert "abc" not in result.stderr.split("ImproperlyConfigured")[-1]
    clean = run(["manage.py", "check"], AWS_ACCESS_KEY_ID="abc", AWS_SECRET_ACCESS_KEY="def")
    assert clean.returncode == 0, clean.stderr
