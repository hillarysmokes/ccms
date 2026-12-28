"""
Django settings for CCMS 2.0 (Clyix Computer College Management System).

This configuration supports both development and production environments.
Environment variables should be set via .env file.
"""

import os
from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

# Build paths inside the project
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env file
env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, []),
    DB_ENGINE=(str, 'django.db.backends.sqlite3'),
    DB_HOST=(str, ''),
    DB_PORT=(str, ''),
)

# If .env file exists, read it; otherwise use environment variables
env_file = BASE_DIR / '.env'
if env_file.exists():
    environ.Env.read_env(env_file)

# SECURITY WARNING: keep the secret key used in production secret!
DEBUG = env('DEBUG')
SECRET_KEY = env('SECRET_KEY', default='')
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'django-insecure-local-development-only'
    else:
        raise ImproperlyConfigured('SECRET_KEY must be configured outside development.')
if not DEBUG and (
    SECRET_KEY.startswith('django-insecure')
    or SECRET_KEY == 'your-secret-key-change-this-in-production'
):
    raise ImproperlyConfigured('Replace the example SECRET_KEY before production use.')

ALLOWED_HOSTS = env(
    'ALLOWED_HOSTS',
    default=['localhost', '127.0.0.1'] if DEBUG else [],
)
if not DEBUG and not ALLOWED_HOSTS:
    raise ImproperlyConfigured('ALLOWED_HOSTS must be configured outside development.')

# Application definition
INSTALLED_APPS = [
    'config.apps.CollegeAdminConfig',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Third-party
    'crispy_forms',
    'crispy_bootstrap5',

    # CCMS Apps
    'apps.core.apps.CoreConfig',
    'apps.accounts.apps.AccountsConfig',
    'apps.website.apps.WebsiteConfig',
    'apps.courses.apps.CoursesConfig',
    'apps.admissions.apps.AdmissionsConfig',
    'apps.students.apps.StudentsConfig',
    'apps.academics.apps.AcademicsConfig',
    'apps.finance.apps.FinanceConfig',
    'apps.payments.apps.PaymentsConfig',
    'apps.staff.apps.StaffConfig',
    'apps.communications.apps.CommunicationsConfig',
    'apps.reports.apps.ReportsConfig',
    'apps.documents.apps.DocumentsConfig',
    'apps.audit.apps.AuditConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'apps.core.middleware.ContentSecurityPolicyMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'config.context_processors.site_settings',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# Database configuration
db_engine = env('DB_ENGINE')
databases = {
    'default': {
        'ENGINE': db_engine,
        'NAME': env('DB_NAME', default='db.sqlite3'),
    }
}

# Add MySQL-specific settings if using MySQL
if 'mysql' in db_engine:
    databases['default'].update({
        'USER': env('DB_USER', default=''),
        'PASSWORD': env('DB_PASSWORD', default=''),
        'HOST': env('DB_HOST', default='localhost'),
        'PORT': env('DB_PORT', default=3306),
        'CONN_MAX_AGE': 600,
        'OPTIONS': {
            'charset': 'utf8mb4',
            'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
        },
    })

DATABASES = databases

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {
            'min_length': 10,
        }
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
LANGUAGE_CODE = env('LANGUAGE_CODE', default='en-us')
TIME_ZONE = env('TIME_ZONE', default='Africa/Harare')
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = env('STATIC_URL', default='/static/')
STATIC_ROOT = env('STATIC_ROOT', default=BASE_DIR / 'staticfiles')
STATICFILES_DIRS = [
    BASE_DIR / 'static',
]

# Media files (User uploads)
MEDIA_URL = env('MEDIA_URL', default='/media/')
MEDIA_ROOT = Path(env('MEDIA_ROOT', default=BASE_DIR / 'media')).resolve()
PRIVATE_MEDIA_ROOT = Path(env(
    'PRIVATE_MEDIA_ROOT',
    default=BASE_DIR.parent / 'ccms-private-media',
)).resolve()
if PRIVATE_MEDIA_ROOT == MEDIA_ROOT or MEDIA_ROOT in PRIVATE_MEDIA_ROOT.parents:
    raise ImproperlyConfigured('PRIVATE_MEDIA_ROOT must be outside the public MEDIA_ROOT.')

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; base-uri 'self'; object-src 'none'; form-action 'self'; "
    "frame-ancestors 'none'; script-src 'self' https://cdn.jsdelivr.net; "
    "style-src 'self' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com "
    "https://fonts.googleapis.com; font-src 'self' data: https://cdnjs.cloudflare.com "
    "https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'"
)

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Custom User Model (defined in accounts app)
# AUTH_USER_MODEL = 'accounts.User'

# Crispy Forms Configuration
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"

# Paynow Configuration
PAYNOW_INTEGRATION_ID = env('PAYNOW_INTEGRATION_ID', default='')
PAYNOW_INTEGRATION_KEY = env('PAYNOW_INTEGRATION_KEY', default='')
PAYNOW_MODE = env('PAYNOW_MODE', default='test')
PAYNOW_CURRENCY = env('PAYNOW_CURRENCY', default='USD')
PAYNOW_RETURN_URL = env('PAYNOW_RETURN_URL', default='')
PAYNOW_RESULT_URL = env('PAYNOW_RESULT_URL', default='')
PAYNOW_DEPOSIT_ENABLED = env('PAYNOW_DEPOSIT_ENABLED', default=False)
PAYNOW_LIVE_APPROVED = env('PAYNOW_LIVE_APPROVED', default=False)

# EcoCash Instant Payments
ECOCASH_ENABLED = env('ECOCASH_ENABLED', default=False)
ECOCASH_ENV = env('ECOCASH_ENV', default='sandbox')
ECOCASH_BASE_URL = env(
    'ECOCASH_BASE_URL',
    default='https://developers.ecocash.co.zw/sandbox/payment/v1',
)
ECOCASH_USERNAME = env('ECOCASH_USERNAME', default='')
ECOCASH_PASSWORD = env('ECOCASH_PASSWORD', default='')
ECOCASH_MERCHANT_CODE = env('ECOCASH_MERCHANT_CODE', default='')
ECOCASH_MERCHANT_NUMBER = env('ECOCASH_MERCHANT_NUMBER', default='')
ECOCASH_MERCHANT_PIN = env('ECOCASH_MERCHANT_PIN', default='')
ECOCASH_MERCHANT_NAME = env('ECOCASH_MERCHANT_NAME', default='')
ECOCASH_TERMINAL_ID = env('ECOCASH_TERMINAL_ID', default='')
ECOCASH_COUNTRY_CODE = env('ECOCASH_COUNTRY_CODE', default='ZW')
ECOCASH_LOCATION = env('ECOCASH_LOCATION', default='Harare')
ECOCASH_NOTIFY_URL = env('ECOCASH_NOTIFY_URL', default='')

# College Configuration
COLLEGE_NAME = env('COLLEGE_NAME', default='Clyix Computer College')
COLLEGE_EMAIL = env('COLLEGE_EMAIL', default='info@clyix.co.zw')
COLLEGE_PHONE = env('COLLEGE_PHONE', default='')
COLLEGE_LOCATION = env('COLLEGE_LOCATION', default='')
DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default=COLLEGE_EMAIL)

# Email Configuration
EMAIL_BACKEND = env('EMAIL_BACKEND', default='django.core.mail.backends.console.EmailBackend')
EMAIL_HOST = env('EMAIL_HOST', default='')
EMAIL_PORT = env('EMAIL_PORT', default=587)
EMAIL_USE_TLS = env('EMAIL_USE_TLS', default=True)
EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', default='')

# Security Settings (Production)
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31_536_000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = 'same-origin'
    X_FRAME_OPTIONS = 'DENY'

# Logging Configuration
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
        'simple': {
            'format': '{levelname} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'level': 'DEBUG',
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
        },
        'file': {
            'level': 'INFO',
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': BASE_DIR / 'logs' / 'ccms.log',
            'maxBytes': 1024 * 1024 * 10,  # 10 MB
            'backupCount': 10,
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['console', 'file'],
            'level': 'INFO',
            'propagate': False,
        },
        'ccms': {
            'handlers': ['console', 'file'],
            'level': 'DEBUG',
            'propagate': False,
        },
    },
}

# Create logs directory if it doesn't exist
LOG_DIR = BASE_DIR / 'logs'
LOG_DIR.mkdir(exist_ok=True)

# Session Configuration
SESSION_COOKIE_AGE = 86400 * 7  # 1 week
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'

# CSRF Configuration
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = 'Lax'
CSRF_TRUSTED_ORIGINS = env('CSRF_TRUSTED_ORIGINS', default=[])
