"""Django settings. Everything that changes between machines comes from the environment."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() == "true"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set DJANGO_SECRET_KEY, or DJANGO_DEBUG=true for local use.")
    SECRET_KEY = "local-development-only"
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = ["rest_framework", "planner"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
]
# No CSRF middleware: there are no cookies, sessions or logins, so there is nothing to forge.
SILENCED_SYSTEM_CHECKS = ["security.W003"]

# Turn on when the site is reached over HTTPS, normally behind a host's proxy.
if os.environ.get("DJANGO_HTTPS", "false").lower() == "true":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r"^api/health$"]  # hosts probe this over plain HTTP
    SECURE_HSTS_SECONDS = 30 * 24 * 3600
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {}  # Nothing is stored: every plan is computed from live data.
USE_TZ = True
TIME_ZONE = "UTC"

# The built React app is served from "/" by the same process.
STATIC_URL = "static/"
WHITENOISE_INDEX_FILE = True
WHITENOISE_IMMUTABLE_FILE_TEST = r"^/assets/"  # Vite puts a content hash in these names
if FRONTEND_DIST.is_dir():
    WHITENOISE_ROOT = FRONTEND_DIST

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "planner.views.api_exception_handler",
    # How many proxies in front of the app can be trusted to report the visitor's address. With 0
    # the connection's own address is used, so a made-up X-Forwarded-For cannot dodge the limits.
    "NUM_PROXIES": int(os.environ.get("TRUSTED_PROXIES", "0")),
    # Protects the free upstream APIs from a runaway client.
    "DEFAULT_THROTTLE_RATES": {"plan": "20/min", "lookup": "120/min"},
}

# In-memory cache. It is per process, so run one worker process with threads (see Dockerfile).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 5000},
    }
}

# External services. To swap a provider, write a class with the same methods and point here.
ROUTING_CLIENT = os.environ.get("ROUTING_CLIENT", "planner.clients.osrm.OsrmClient")
WEATHER_CLIENT = os.environ.get("WEATHER_CLIENT", "planner.clients.open_meteo.OpenMeteoClient")
GEOCODING_CLIENT = os.environ.get("GEOCODING_CLIENT", "planner.clients.photon.PhotonClient")
OSRM_URL = os.environ.get("OSRM_URL", "https://router.project-osrm.org")
OPEN_METEO_URL = os.environ.get("OPEN_METEO_URL", "https://api.open-meteo.com")
PHOTON_URL = os.environ.get("PHOTON_URL", "https://photon.komoot.io")
HTTP_USER_AGENT = os.environ.get("HTTP_USER_AGENT", "weather-aware-truck-routing/1.0")

# OSRM's public server only has a car profile. Multiply its durations to model a slower truck.
TRUCK_TIME_FACTOR = float(os.environ.get("TRUCK_TIME_FACTOR", "1.0"))
# Open-Meteo's free tier allows 600 calls a minute; we count each location as one call.
MAX_WEATHER_POINTS = int(os.environ.get("MAX_WEATHER_POINTS", "500"))
