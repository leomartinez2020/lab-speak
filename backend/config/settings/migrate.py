"""Settings for running migrations: use Neon's direct (non-pooled) connection."""

from .base import *  # noqa: F403
from .base import database_config

DATABASES = {"default": database_config("DATABASE_URL_DIRECT")}
