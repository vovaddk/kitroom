"""Settings for tests: quick password hashes, no shared cache, a temporary folder for files."""

import os
import tempfile
from pathlib import Path

os.environ["KITROOM_DEBUG"] = "1"
os.environ["KITROOM_PUBLIC_URL"] = "http://testserver"

from config.settings import *  # noqa: F403

DEBUG = False
ALLOWED_HOSTS = ["testserver"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="kitroom-test-"))
