import os
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.getenv("DEBUG", "0") == "1"
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,web,testserver").split(",")
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "django.contrib.gis", "rest_framework", "core"]
MIDDLEWARE = ["core.middleware.ApiEnvelopeMiddleware", "django.middleware.security.SecurityMiddleware", "django.contrib.sessions.middleware.SessionMiddleware", "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware"]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.contrib.gis.db.backends.postgis", "NAME": os.getenv("POSTGRES_DB", "diploma"), "USER": os.getenv("POSTGRES_USER", "diploma"), "PASSWORD": os.environ["POSTGRES_PASSWORD"], "HOST": os.getenv("DB_HOST", "db"), "PORT": os.getenv("DB_PORT", "5432"), "OPTIONS": {"connect_timeout": 3}}}
AUTH_USER_MODEL = "core.User"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [{"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 15}}, {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"}, {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"}]
SESSION_COOKIE_AGE = 28800
SESSION_SAVE_EVERY_REQUEST = False
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0") == "1"
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_FAILURE_VIEW = "core.api.csrf_failure"
CSRF_TRUSTED_ORIGINS = os.getenv("CSRF_TRUSTED_ORIGINS", "http://localhost:8080,http://127.0.0.1:8080,http://localhost:5173,http://127.0.0.1:5173").split(",")
LANGUAGE_CODE = "uk"
LANGUAGES = [("uk", "Українська")]
USE_I18N = True
USE_TZ = True
TIME_ZONE = "UTC"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
REST_FRAMEWORK = {"DEFAULT_AUTHENTICATION_CLASSES": ["core.api.SessionAuth"], "DEFAULT_PERMISSION_CLASSES": ["core.api.FullSession"], "EXCEPTION_HANDLER": "core.api.exception_handler", "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"], "DEFAULT_PAGINATION_CLASS": "core.api.Pagination", "PAGE_SIZE": 10}
CELERY_BROKER_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
DEFAULT_PLANT_CODE = os.getenv("DEFAULT_PLANT_CODE", "")

TRUST_PROXY = os.getenv("TRUST_PROXY", "0") == "1"
CELERY_BEAT_SCHEDULE = {"cleanup-auth-daily": {"task": "core.tasks.cleanup_auth", "schedule": 86400.0}}
CELERY_BEAT_SCHEDULE["dispatch-campaign-jobs"] = {"task": "core.planning.dispatch_pending", "schedule": 15.0}
CELERY_BROKER_CONNECTION_TIMEOUT = 2
CELERY_BROKER_TRANSPORT_OPTIONS = {"socket_connect_timeout": 2, "socket_timeout": 2}
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
GEOCODER_URL = os.getenv("GEOCODER_URL", "https://photon.komoot.io/api/")
CELERY_TASK_PUBLISH_RETRY = False
