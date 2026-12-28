from datetime import timedelta
from pathlib import Path
from typing import Any

from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP

from config import env

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
env.load(REPO_DIR / ".env")

DEBUG = env.flag("KITROOM_DEBUG", False)
SECRET_KEY = env.text("KITROOM_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set KITROOM_SECRET_KEY, or KITROOM_DEBUG=1 for local work.")
    SECRET_KEY = "local-only-key-never-use-it-on-a-server"  # noqa: S105

# The address people open. It goes into e-mails and into the QR codes on labels.
PUBLIC_URL = env.text("KITROOM_PUBLIC_URL", "http://localhost:8000").rstrip("/")
ALLOWED_HOSTS = env.items("KITROOM_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env.items("KITROOM_TRUSTED_ORIGINS", PUBLIC_URL)

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "django.contrib.postgres",
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "kitroom.core",
    "kitroom.people",
    "kitroom.equipment",
    "kitroom.tickets",
    "kitroom.leaving",
    "kitroom.stocktakes",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.database(
        env.text("DATABASE_URL", "postgres://kitroom:kitroom@localhost:5432/kitroom")
    )
}

# Shared by all server processes, so that login limits hold no matter which one answers.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "core_cache",
        # Django keeps 300 entries by default and then throws away counters that still matter.
        "OPTIONS": {"MAX_ENTRIES": 100_000},
    }
}

AUTH_USER_MODEL = "people.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en"
USE_I18N = False  # The interface is translated in the browser; the API answers with codes.
USE_TZ = True
TIME_ZONE = "UTC"

# Browser sessions
HTTPS = PUBLIC_URL.startswith("https://")
SESSION_COOKIE_AGE = int(timedelta(hours=12).total_seconds())
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = HTTPS
CSRF_COOKIE_SECURE = HTTPS
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_HSTS_SECONDS = env.number("KITROOM_HSTS_SECONDS", 0)
# How many proxies of your own stand before the application, and the address of the nearest one.
# Only this address may say who the visitor is and that the connection is encrypted.
PROXIES = env.number("KITROOM_PROXIES", 0)
PROXY_ADDRESS = env.text("KITROOM_PROXY_ADDRESS", "127.0.0.1")
if PROXIES:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
X_FRAME_OPTIONS = "DENY"

SECURE_CSP = {
    "default-src": [CSP.NONE],
    "script-src": [CSP.SELF],
    # Vue writes style attributes for computed positions; no inline <style> or script is used.
    "style-src": [CSP.SELF],
    "style-src-attr": [CSP.UNSAFE_INLINE],
    "img-src": [CSP.SELF, "data:", "blob:"],
    "font-src": [CSP.SELF],
    "connect-src": [CSP.SELF],
    "media-src": [CSP.SELF, "blob:"],
    "manifest-src": [CSP.SELF],
    "form-action": [CSP.SELF],
    "base-uri": [CSP.NONE],
    "frame-ancestors": [CSP.NONE],
}

# The built interface. The server also works without it: only the API answers then.
FRONTEND_DIST = Path(env.text("KITROOM_FRONTEND_DIST", str(REPO_DIR / "frontend" / "dist")))
STATIC_URL = "/static/"
WHITENOISE_ROOT = FRONTEND_DIST if FRONTEND_DIST.is_dir() else None
WHITENOISE_INDEX_FILE = False
# Vite puts a hash of the content into these names, so browsers may keep them forever.
WHITENOISE_IMMUTABLE_FILE_TEST = r"^/assets/.+-[\w-]{8}\.\w+$"

# Attachments are never served by a web server directly, only by the API after an access check.
MEDIA_ROOT = Path(env.text("KITROOM_MEDIA_ROOT", str(REPO_DIR / ".data" / "media")))
ATTACHMENT_MAX_BYTES = 10 * 1024 * 1024
ATTACHMENT_MAX_PIXELS = 50_000_000
ATTACHMENTS_PER_TICKET = 20
FILES_PER_REQUEST = 5
IMPORT_MAX_BYTES = 2 * 1024 * 1024
IMPORT_MAX_ROWS = 5000
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_PERMISSIONS = 0o600

# E-mail. Without an SMTP server the messages only go to the log.
MAILERS: dict[str, dict[str, Any]] = {"default": {"BACKEND": "kitroom.core.mail.LogEmailBackend"}}
if env.text("KITROOM_SMTP_HOST"):
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": env.text("KITROOM_SMTP_HOST"),
                "port": env.number("KITROOM_SMTP_PORT", 587),
                "username": env.text("KITROOM_SMTP_USER"),
                "password": env.text("KITROOM_SMTP_PASSWORD"),
                "use_tls": env.flag("KITROOM_SMTP_TLS", True),
                "timeout": 15,
            },
        }
    }
DEFAULT_FROM_EMAIL = env.text("KITROOM_EMAIL_FROM", "Kitroom <kitroom@example.com>")

INVITATION_LIFETIME = timedelta(days=3)
RESOLVED_TICKET_CLOSES_AFTER = timedelta(days=5)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "kitroom.people.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["kitroom.core.access.Access"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "DEFAULT_PAGINATION_CLASS": "kitroom.core.pagination.Pages",
    "DEFAULT_SCHEMA_CLASS": "kitroom.core.schema.KitroomSchema",
    "DEFAULT_THROTTLE_RATES": {
        "login_account": "10/min",
        "login_address": "60/min",
        "password": "10/min",
        "invitation": "30/min",
        "upload": "60/hour",
    },
    "NUM_PROXIES": PROXIES,
    "EXCEPTION_HANDLER": "kitroom.core.errors.handle",
    "UNAUTHENTICATED_USER": "django.contrib.auth.models.AnonymousUser",
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Kitroom API",
    "DESCRIPTION": "Equipment, hand-overs, tickets and stocktakes for an internal IT team.",
    "VERSION": "1.0.0",
    "OAS_VERSION": "3.1.0",
    "SCHEMA_PATH_PREFIX": "/api/",
    "COMPONENT_SPLIT_REQUEST": True,
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "kitroom.core.schema.answers_are_complete",
    ],
    "ENUM_NAME_OVERRIDES": {
        "Role": "kitroom.people.models.Role",
        "Language": "kitroom.people.models.Language",
        "AssetState": "kitroom.equipment.models.AssetState",
        "MovementKind": "kitroom.equipment.models.MovementKind",
        "AssignmentStatus": "kitroom.equipment.models.AssignmentStatus",
        "ReturnCondition": "kitroom.equipment.models.ReturnCondition",
        "ImportStatus": "kitroom.equipment.models.ImportStatus",
        "TicketStatus": "kitroom.tickets.models.TicketStatus",
        "TicketKind": "kitroom.tickets.models.TicketKind",
        "Priority": "kitroom.tickets.models.Priority",
        "TicketEventKind": "kitroom.tickets.models.TicketEventKind",
        "OffboardingStatus": "kitroom.leaving.models.OffboardingStatus",
        "StocktakeStatus": "kitroom.stocktakes.models.StocktakeStatus",
        "StocktakeResult": "kitroom.stocktakes.models.StocktakeResult",
    },
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
