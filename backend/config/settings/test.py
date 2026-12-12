"""Settings for pytest.

pytest-django creates a throwaway `test_<name>` database, which needs Neon's
direct connection, not the pooler.
"""

from .base import *  # noqa: F403
from .base import database_config, env

SECRET_KEY = env("DJANGO_SECRET_KEY", default="") or "test-only-insecure-key"
DEBUG = False
DATABASES = {"default": database_config("DATABASE_URL_DIRECT")}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
# No collectstatic in tests; stop WhiteNoise warning about a missing STATIC_ROOT.
STATIC_ROOT = None

# Tests never call real Gemini or S3 (spec section 10).
TTS_PROVIDER = "fake"
AUDIO_STORAGE = "fake"
