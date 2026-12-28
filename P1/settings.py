import os
from pathlib import Path
import socket
import sys

BASE_DIR = Path(__file__).resolve().parent.parent

# ✅ .env FILE LOAD
from dotenv import load_dotenv
load_dotenv(BASE_DIR / '.env')

from django.core.exceptions import ImproperlyConfigured


def _env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ('true', '1', 'yes', 't')

# real secrets. For development put DEBUG=True (and RUNNING_IN_TERMUX=true on Termux) in your .env.
def _env_bool_blank_default(name, default=False):
    """Guest settings ke liye: env khali ho (GitHub Variable set nahi) to default; baqi _env_bool jaisa."""
    raw = (os.environ.get(name) or '').strip()
    return default if raw == '' else raw.lower() in ('true', '1', 'yes', 't')


def _env_int(name, default):
    """Env khali ya ghalat ho (jaise GitHub Variable set nahi) to default; kabhi crash nahi."""
    try:
        return int((os.environ.get(name) or '').strip() or default)
    except (TypeError, ValueError):
        return default


DEBUG = _env_bool('DEBUG', False)
IS_TERMUX = _env_bool('RUNNING_IN_TERMUX', False)
HTTPS = _env_bool('HTTPS', False)                 # true when the site is served over https
BEHIND_PROXY = _env_bool('BEHIND_PROXY', False)   # true only behind nginx/caddy/IIS that sets X-Forwarded-*

# --- KEYS & GENERAL CONFIGURATION ---
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '')
SALT_KEY = os.environ.get('DJANGO_SALT_KEY', '')
if not DEBUG:
    for _name, _value in (('DJANGO_SECRET_KEY', SECRET_KEY), ('DJANGO_SALT_KEY', SALT_KEY)):
        if not _value or 'insecure' in _value or 'fallback' in _value or 'change-me' in _value:
            raise ImproperlyConfigured(f'{_name} is missing or a placeholder. Set a long random value in the .env file '
                                       f'(see README.md).')
else:
    SECRET_KEY = SECRET_KEY or 'django-insecure-dev-only-key'
    SALT_KEY = SALT_KEY or 'dev-only-salt-key'

# Software license (see app/licensing). The PUBLIC key is not a secret, but keep it here in the code,
# Paste the key printed by:  python make_license.py keygen
LICENSE_PUBLIC_KEY = '642aed2cdc7df044a4658c69d67c2c09067f60d82c0a65dfdd852bded199fed5'

# --- ALLOWED HOSTS ---
env_allowed = os.environ.get('ALLOWED_HOSTS', '')
if env_allowed:
    ALLOWED_HOSTS = [h.strip() for h in env_allowed.split(',') if h.strip()]
elif DEBUG:
    ALLOWED_HOSTS = []
else:
    ALLOWED_HOSTS = ['localhost', '127.0.0.1', '[::1]']
    try:
        ALLOWED_HOSTS.append(socket.gethostname())
    except Exception:
        pass

# Automatic Local IP Resolution
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("8.8.8.8", 80))
    local_ip = s.getsockname()[0]
    s.close()
    
    if local_ip and local_ip not in ALLOWED_HOSTS and '*' not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(local_ip)
except Exception:
    pass

# This computer itself must always work, even when ALLOWED_HOSTS in .env lists only other addresses.
if '*' not in ALLOWED_HOSTS:
    for _loopback in ('localhost', '127.0.0.1', '[::1]'):
        if _loopback not in ALLOWED_HOSTS:
            ALLOWED_HOSTS.append(_loopback)

# --- CSRF TRUSTED ORIGINS ---
CSRF_TRUSTED_ORIGINS = []
env_csrf = os.environ.get('CSRF_TRUSTED_ORIGINS', '')
if env_csrf:
    CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in env_csrf.split(',') if origin.strip()]

# --- SITE URL (emails / links / app ka server). Domain badle to sirf .env mein SITE_URL badlein ---
SITE_URL = (os.environ.get('SITE_URL') or 'https://kwl.uqn88.store').strip().rstrip('/')
from urllib.parse import urlparse as _urlparse
SITE_DOMAIN = _urlparse(SITE_URL).netloc.lower()
if SITE_DOMAIN and not DEBUG:
    if '*' not in ALLOWED_HOSTS and SITE_DOMAIN not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(SITE_DOMAIN)
    if SITE_URL not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(SITE_URL)

if BEHIND_PROXY:
    USE_X_FORWARDED_HOST = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# --- EMAIL CONFIGURATION ---
def _env_first(*names):
    """Pehla non-empty environment variable (GitHub Secrets / .env)."""
    for n in names:
        v = os.environ.get(n, '').strip()
        if v:
            return v
    return ''

# Brevo API (GitHub Secrets se): key + sender name + sender email
# Gemini: nayi Category ko master category dene ke liye (sirf server par; app mein kabhi nahi)
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '').strip()
GEMINI_MODEL = os.environ.get('GEMINI_MODEL', 'gemini-2.5-flash').strip()
CATEGORY_AI_AUTO = os.environ.get('CATEGORY_AI_AUTO', '1').strip().lower() in ('1', 'true', 'yes')

BREVO_API_KEY = _env_first('BREVO_API_KEY', 'BREVO_KEY', 'SENDINBLUE_API_KEY')
BREVO_SENDER_NAME = _env_first('BREVO_SENDER_NAME', 'SENDER_NAME', 'EMAIL_SENDER_NAME') or 'UQN88 Store'
BREVO_SENDER_EMAIL = _env_first('BREVO_SENDER_EMAIL', 'SENDER_EMAIL', 'EMAIL_SENDER_EMAIL')

# Purana SMTP tareeqa (sirf tab jab Brevo API ki secrets maujood na hon)
# Naye order ki admin email (comma separated). Admin/staff users ki email ke ilawa yahan bhi bhej sakte hain.
# .env mein: ORDER_ALERT_EMAILS=owner@example.com,manager@example.com
ORDER_ALERT_EMAILS = [e.strip() for e in os.environ.get('ORDER_ALERT_EMAILS', '').split(',') if e.strip()]

# Traffic Analytics daily summary email: receiver GitHub secret SUMMERY_REC (comma se alag kar ke kai address bhi chalte hain)
TRAFFIC_SUMMARY_RECIPIENTS = [
    e.strip() for e in (os.environ.get('SUMMERY_REC') or os.environ.get('SUMMARY_REC') or '').split(',') if e.strip()
]

EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp-relay.brevo.com')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', 587))
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True').lower() in ('true', '1', 't')
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD')

if BREVO_API_KEY and BREVO_SENDER_EMAIL:
    EMAIL_BACKEND = 'app.utils.brevo_backend.BrevoAPIEmailBackend'
    DEFAULT_FROM_EMAIL = BREVO_SENDER_EMAIL      # sirf email (display name backend lagata hai)
else:
    EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend')
    DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'info@uqn88.store')

# --- SESSION CONFIGURATION ---
SESSION_ENGINE = 'django.contrib.sessions.backends.db'
SESSION_COOKIE_AGE = 86400
# Customer (web/PWA) login stays until the customer taps Logout (seconds). Rider / vendor / admin use SESSION_COOKIE_AGE above.
CUSTOMER_SESSION_AGE = int(os.environ.get('CUSTOMER_SESSION_AGE', str(365 * 24 * 3600)))
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_SAVE_EVERY_REQUEST = False
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_SECURE = HTTPS
CSRF_COOKIE_SECURE = HTTPS
SECURE_SSL_REDIRECT = HTTPS and not DEBUG
SECURE_HSTS_SECONDS = 31536000 if (HTTPS and not DEBUG) else 0
# Only turn on when EVERY subdomain of your domain is served over https (HSTS_INCLUDE_SUBDOMAINS=true in .env).
SECURE_HSTS_INCLUDE_SUBDOMAINS = _env_bool('HSTS_INCLUDE_SUBDOMAINS', False) and HTTPS and not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'      # order / account URLs are not leaked to other sites

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'pwa',
    'django.contrib.messages',
    'cloudinary_storage',
    'django.contrib.staticfiles',
    'cloudinary',
    'django.contrib.humanize',
    'app',
    'dbbackup',
    'import_export',
    'axes',
    'ceo_module',
]

# --- CLOUDINARY CONFIGURATION ---
CLOUDINARY_STORAGE = {
    'CLOUD_NAME': os.environ.get('CLOUDINARY_CLOUD_NAME'),
    'API_KEY': os.environ.get('CLOUDINARY_API_KEY'),
    'API_SECRET': os.environ.get('CLOUDINARY_API_SECRET'),
}

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'app.middleware.security_headers.SecurityHeadersMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'app.middleware.account_lockout.AccountLockoutMiddleware',   # kai IP se password try ho to account lock
    'app.middleware.office_access.OfficeAccessMiddleware',   # vendor / rider / customer daftar ke pages na khol sakein
    'app.module_access.ModuleAccessMiddleware',   # blocks URLs of OFF modules / roles without access
    'axes.middleware.AxesMiddleware',
    'app.middleware.SecurityMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'app.middleware.message_i18n.MessageTranslationMiddleware',
    'app.middleware.request_context.CurrentRequestMiddleware',
    'app.middleware.password_expiry.PasswordExpiryMiddleware',
    'app.middleware.audit_log.AuditLogMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'app.middleware.license_gate.LicenseMiddleware',
  #  "django.middleware.clickjacking.XFrameOptionsMiddleware",
       # XFrameOptionsMiddleware ke BAAD likhein

    # Custom Middleware
    'app.middleware.ShareholderRestrictionMiddleware',
    'app.security.security_2fa.TwoFactorMiddleware',
    'app.middleware.LiveVisitorMiddleware',
    'app.middleware.ShopTrafficMiddleware',
    'app.middleware.AdminActivityMiddleware',
]

try:                                   # serves /static/ when DEBUG is False (pip install whitenoise)
    import whitenoise  # noqa: F401
    MIDDLEWARE.insert(1, 'whitenoise.middleware.WhiteNoiseMiddleware')
except ImportError:
    pass

# app/middleware/security_headers.py
SECURITY_PERMISSIONS_POLICY = "camera=(self), microphone=(self), geolocation=(self), payment=()"   # voice search
# HSTS ek dafa browser mein jaye to wapas lena mushkil hai; HTTPS pakka hone par .env mein 31536000 likhein
SECURITY_HSTS_SECONDS = int(os.environ.get('SECURITY_HSTS_SECONDS', '0') or 0)

AUTHENTICATION_BACKENDS = [
    'axes.backends.AxesStandaloneBackend',
    'django.contrib.auth.backends.ModelBackend',
]

# --- Login lockout (django-axes) ---
# Pehle lock sirf IP par lagta tha. Cloudflare/tunnel/proxy ke peeche sab customers ki IP ek jaisi dikhti hai,
# is liye ek banda 5 baar galat password dale to SAB lock ho jate the ("Account locked: too many login attempts").
# Ab lock "IP + username" ke jore par lagta hai, aur asli customer IP proxy header se li jati hai.
from datetime import timedelta as _td
AXES_FAILURE_LIMIT = 8
AXES_COOLOFF_TIME = _td(minutes=15)
AXES_LOCKOUT_PARAMETERS = [['ip_address', 'username']]
AXES_RESET_ON_SUCCESS = True
if BEHIND_PROXY:
    AXES_IPWARE_META_PRECEDENCE_ORDER = ('HTTP_CF_CONNECTING_IP', 'HTTP_X_FORWARDED_FOR', 'REMOTE_ADDR')
    AXES_IPWARE_PROXY_COUNT = 1

ROOT_URLCONF = 'P1.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, "templates")],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'app.context_processors.system_settings',
            ],
        },
    },
]

WSGI_APPLICATION = 'P1.wsgi.application'

# ==========================================
# ✅ DATABASE - SQLite (LOCAL TERMUX)
# ==========================================
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
        'OPTIONS': {'timeout': 30},        # wait up to 30s for a lock instead of "database is locked"
    }
}

# GitHub Actions (deploy.yml DB_HOST set karta hai) -> runner-local MySQL. Termux/PC par DB_HOST na ho to SQLite hi rahega.
# Pehle yahan hamesha SQLite tha, is liye har naye run par DB khali hoti thi aur migrations 0001 se dobara lagti thin.
if os.environ.get('DB_HOST'):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.mysql',
            'NAME': os.environ.get('DB_NAME', 'local_django_db'),
            'USER': os.environ.get('DB_USER', 'root'),
            'PASSWORD': os.environ.get('DB_PASS', ''),
            'HOST': os.environ['DB_HOST'],
            'PORT': os.environ.get('DB_PORT', '3306'),
            'OPTIONS': {'charset': 'utf8mb4'},
        }
    }

if not IS_TERMUX:
    # WAL lets readers and one writer work at the same time (several cashiers). Not used on Termux/shared
    # storage where WAL files are not supported. The backup system uses SQLite's own backup API, so it is safe with WAL.
    from django.db.backends.signals import connection_created

    def _sqlite_pragmas(sender, connection, **kwargs):
        if connection.vendor == 'sqlite':
            cursor = connection.cursor()
            cursor.execute('PRAGMA journal_mode=WAL;')
            cursor.execute('PRAGMA synchronous=NORMAL;')

    connection_created.connect(_sqlite_pragmas)

# --- DB BACKUP CONFIGURATION ---
DBBACKUP_STORAGE = 'django.core.files.storage.FileSystemStorage'
DBBACKUP_STORAGE_OPTIONS = {
    'location': BASE_DIR / 'dbbackup',
    'compress': True,
}
DBBACKUP_FORMAT = 'gzip'
DBBACKUP_COMPRESS_LEVEL = 1
DBBACKUP_TMP_FILE_MAX_SIZE = 500 * 1024 * 1024
DBBACKUP_CLEANUP_KEEP = 5
DBBACKUP_HOSTNAME = 'geek'

BACKUP_DIR = str(BASE_DIR / 'dbbackup')
os.makedirs(BACKUP_DIR, exist_ok=True)
BACKUP_PROGRESS_FILE = str(BASE_DIR / 'dbbackup' / 'backup_progress.json')

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.filebased.FileBasedCache',
        'LOCATION': BASE_DIR / 'django_cache',
        'TIMEOUT': 300,
        'OPTIONS': {
            'MAX_ENTRIES': 5000,
        }
    }
}

# Tests: har test process ka apna cache, warna parallel tests ek doosre ka login-lock mita dete hain.
if sys.argv[1:2] == ['test']:
    CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Karachi'
USE_I18N = True
USE_L10N = True
USE_TZ = True

# ============================================
# STATIC FILES & MEDIA
# ============================================
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

os.makedirs(STATIC_ROOT, exist_ok=True)
os.makedirs(MEDIA_ROOT, exist_ok=True)

# ============================================
# ✅ STORAGE (Local FileSystem)
# ============================================
# Media (logo, documents) is stored on this computer unless MEDIA_STORAGE=cloudinary is set in .env
# (cloudinary needs internet and the CLOUDINARY_* keys).
if IS_TERMUX:
    DEFAULT_FILE_STORAGE_BACKEND = "app.custom_storage.TermuxFileSystemStorage"
elif os.environ.get('MEDIA_STORAGE', 'local').strip().lower() == 'cloudinary':
    DEFAULT_FILE_STORAGE_BACKEND = "cloudinary_storage.storage.MediaCloudinaryStorage"
else:
    DEFAULT_FILE_STORAGE_BACKEND = "django.core.files.storage.FileSystemStorage"
if DEBUG:
    print(f"[STORAGE] {DEFAULT_FILE_STORAGE_BACKEND}")

STORAGES = {
    "default": {
        "BACKEND": DEFAULT_FILE_STORAGE_BACKEND,
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

# Django 5.1 removed these two settings, but django-cloudinary-storage's collectstatic still reads them
# ("AttributeError: 'Settings' object has no attribute 'STATICFILES_STORAGE'"). Keep them in step with STORAGES.
STATICFILES_STORAGE = STORAGES["staticfiles"]["BACKEND"]
DEFAULT_FILE_STORAGE = STORAGES["default"]["BACKEND"]

# ============================================
# ✅ TERMUX FILE LOCKING FIX
# ============================================
if IS_TERMUX:                      # shared storage on Android has no file locks; never disable them on a real server
    try:
        import django.core.files.locks as locks_module
        locks_module.lock = lambda f, flags: True
        locks_module.unlock = lambda f: True
        locks_module.is_locked = lambda f: False
        print("✅ [TERMUX FIX] File locking disabled")
    except Exception as e:
        print(f"⚠️ [TERMUX FIX] Failed: {e}")

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGIN_URL = '/login/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/login/'

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {'format': '{levelname} {asctime} {module} {message}', 'style': '{'},
        'simple': {'format': '{levelname} {asctime} {message}', 'style': '{'},
    },
    'handlers': {
        'backup_file': {
            'level': 'INFO',
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': BASE_DIR / 'logs/backup.log',
            'maxBytes': 5 * 1024 * 1024,
            'backupCount': 5,
            'formatter': 'simple',
        },
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
        },
        'file': {
            'level': 'DEBUG',
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': BASE_DIR / 'logs/debug.log',
            'maxBytes': 10 * 1024 * 1024,
            'backupCount': 5,
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console', 'file'],
        'level': 'INFO',
    },
    'loggers': {
        'app.backup': {
            'handlers': ['backup_file', 'console'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}

# ============================================ #
# ✅ DJANGO ADMIN - FILE UPLOAD & FIELD LIMITS #
# ============================================ #
DATA_UPLOAD_MAX_NUMBER_FIELDS = 10000
DATA_UPLOAD_MAX_MEMORY_SIZE = 52428800
FILE_UPLOAD_MAX_MEMORY_SIZE = 52428800

LOGS_DIR = BASE_DIR / 'logs'
os.makedirs(LOGS_DIR, exist_ok=True)

RCLONE_ENABLED = True
RCLONE_REMOTE_NAME = 'gdrive'
RCLONE_REMOTE_DIR = 'TermuxBackups'

# ============================================ #
# ✅ PROFESSIONAL BACKUP SYSTEM (app/backup_service.py)
# ============================================ #
# Retention (GFS): 7 daily, 4 weekly, 12 monthly. Pichle 24 ghante ke sab backups rehte hain.
BACKUP_KEEP = {'daily': 7, 'weekly': 4, 'monthly': 12, 'recent_hours': 24}
BACKUP_INCLUDE_MEDIA = True       # media/ folder (logo, documents) bhi backup ho
BACKUP_MAX_AGE_HOURS = 26         # is se purana last backup = "unhealthy"
BACKUP_NOTIFY_EMAIL = []          # backup fail ho to email, e.g. ['owner@example.com']

PWA_APP_NAME = 'Khanewal Connect'
PWA_APP_SHORT_NAME = 'Khanewal Connect'
PWA_APP_DESCRIPTION = "Khanewal Connect - Delivery, Home Services, Relocation"
PWA_APP_THEME_COLOR = '#1e3a8a'
PWA_APP_BACKGROUND_COLOR = '#ffffff'
PWA_APP_DISPLAY = 'standalone'
PWA_APP_SCOPE = '/'
PWA_APP_ORIENTATION = 'any'
PWA_APP_START_URL = '/shop/'
PWA_APP_STATUS_BAR_COLOR = 'default'
PWA_APP_ICONS = [
    {'src': '/static/icons/icon-192x192.png', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any'},
    {'src': '/static/icons/icon-512x512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any'},
    {'src': '/static/icons/icon-maskable-512x512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'},
]
PWA_APP_ICONS_APPLE = [
    {'src': '/static/icons/apple-touch-icon.png', 'sizes': '180x180', 'type': 'image/png'},
]
PWA_APP_DIR = 'ltr'
PWA_APP_LANG = 'en-US'
PWA_SERVICE_WORKER_PATH = os.path.join(BASE_DIR, 'static', 'serviceworker.js')

# --- Phase V17: Vendor app API rate limit (ek vendor ke token par, ek window mein zyada se zyada itni requests) ---
# 0 = band (tests mein khud band rehta hai). Zarurat ho to .env / environment se badlein.
VENDOR_API_RATE_LIMIT = 0 if 'test' in sys.argv else int(os.environ.get('VENDOR_API_RATE_LIMIT', '240'))
VENDOR_API_RATE_WINDOW = int(os.environ.get('VENDOR_API_RATE_WINDOW', '60'))      # seconds
# Login par IP ke hisab se hadd (phone + IP wale 5-galat-koshish lockout ke ilawa; phone badal badal kar ghalat koshish rokne ke liye)
VENDOR_LOGIN_IP_LIMIT = 0 if 'test' in sys.argv else int(os.environ.get('VENDOR_LOGIN_IP_LIMIT', '60'))
VENDOR_LOGIN_IP_WINDOW = int(os.environ.get('VENDOR_LOGIN_IP_WINDOW', '300'))     # seconds

# --- Phase C17: Customer app API rate limit (login wale customer par customer ke hisab se, guest par IP ke hisab se) ---
# 0 = band (tests mein khud band rehta hai). Zarurat ho to .env / environment se badlein.
CUSTOMER_API_RATE_LIMIT = 0 if 'test' in sys.argv else int(os.environ.get('CUSTOMER_API_RATE_LIMIT', '240'))
CUSTOMER_API_RATE_WINDOW = int(os.environ.get('CUSTOMER_API_RATE_WINDOW', '60'))      # seconds
# Login par IP ke hisab se hadd (phone + IP wale 5-galat-koshish lockout ke ilawa)
CUSTOMER_LOGIN_IP_LIMIT = 0 if 'test' in sys.argv else int(os.environ.get('CUSTOMER_LOGIN_IP_LIMIT', '60'))
CUSTOMER_LOGIN_IP_WINDOW = int(os.environ.get('CUSTOMER_LOGIN_IP_WINDOW', '300'))     # seconds
CUSTOMER_REGISTER_IP_LIMIT = 0 if 'test' in sys.argv else int(os.environ.get('CUSTOMER_REGISTER_IP_LIMIT', '20'))  # ek ghante mein
# Link sent to a new customer in the WhatsApp message that the vendor app prepares when it creates an account.
# Default = the shop website (PWA: opens in the browser, can be installed from the "Install" bar). You can also set
# a Play Store / APK link through the environment. Set it to an empty value to skip the link.
CUSTOMER_APP_DOWNLOAD_URL = os.environ.get('CUSTOMER_APP_DOWNLOAD_URL', 'https://kwl.uqn88.store/shop/').strip()

# --- WhatsApp OTP (password reset code) -- Meta Cloud API ---
# app/utils/whatsapp_otp.py yeh names settings se parhta hai. Token wahi hai jo order updates (WHATSAPP_CLOUD_TOKEN) use karte hain.
# OTP template (category = Authentication) Meta mein approve hona chahiye; WHATSAPP_OTP_TEMPLATE khali ho to OTP WhatsApp par nahi jata.
WHATSAPP_PHONE_NUMBER_ID = (os.environ.get('WHATSAPP_PHONE_NUMBER_ID') or '').strip()
WHATSAPP_ACCESS_TOKEN = (os.environ.get('WHATSAPP_ACCESS_TOKEN') or os.environ.get('WHATSAPP_CLOUD_TOKEN') or '').strip()
WHATSAPP_OTP_TEMPLATE = (os.environ.get('WHATSAPP_OTP_TEMPLATE') or '').strip()
WHATSAPP_TEMPLATE_LANG = (os.environ.get('WHATSAPP_TEMPLATE_LANG') or 'en').strip()
WHATSAPP_API_VERSION = (os.environ.get('WHATSAPP_API_VERSION') or 'v21.0').strip()
WHATSAPP_NOTICE_TEMPLATE = (os.environ.get('WHATSAPP_NOTICE_TEMPLATE') or '').strip()

# --- Guest checkout (bina login order) ---
# Sab optional hain: .env / environment mein na hon to neeche ke default chalte hain.
# Rollback: GUEST_ORDER_ENABLED=False kar dein to guest order band (baqi sab chalta rahe).
# Dhyan: yahan rate limits tests mein band nahi kiye, kyunki guest tests inhi par bharosa karte hain.
GUEST_ORDER_ENABLED = _env_bool_blank_default('GUEST_ORDER_ENABLED', True)
GUEST_ORDER_IP_LIMIT = _env_int('GUEST_ORDER_IP_LIMIT', 10)        # orders / ghanta / IP
GUEST_ORDER_PHONE_LIMIT = _env_int('GUEST_ORDER_PHONE_LIMIT', 5)   # orders / ghanta / phone
GUEST_ORDER_MAX_TOTAL = _env_int('GUEST_ORDER_MAX_TOTAL', 0)       # 0 = koi hadd nahi
GUEST_TRACK_MAX_AGE_DAYS = _env_int('GUEST_TRACK_MAX_AGE_DAYS', 60)  # tracking link ki umar (din)
# OTP: 'first' = naye number par, 'always' = har order par, 'off' = band. (OTP tab hi chalta hai jab WHATSAPP_* settings hon.)
GUEST_OTP_MODE = (os.environ.get('GUEST_OTP_MODE') or 'first').strip().lower()
GUEST_OTP_TRUST_DAYS = _env_int('GUEST_OTP_TRUST_DAYS', 30)       # verify ke baad itne din dobara OTP nahi
GUEST_OTP_ABOVE = _env_int('GUEST_OTP_ABOVE', 0)                  # is raqam se bade order par hamesha OTP (0 = band)
GUEST_OTP_IP_LIMIT = _env_int('GUEST_OTP_IP_LIMIT', 10)           # OTP bhejne ki hadd / ghanta / IP
GUEST_CONFIRM_ABOVE = _env_int('GUEST_CONFIRM_ABOVE', 0)          # is raqam se bade order par "call karke confirm" nishan (0 = band)
# Step 8: abuse monitoring (admin report page orders/guest-abuse/)
GUEST_ABUSE_DAYS = _env_int('GUEST_ABUSE_DAYS', 30)                # report ki muddat (din)
GUEST_SUSPECT_ORDERS = _env_int('GUEST_SUSPECT_ORDERS', 3)         # itne cancelled + rejected par "Shak wala" badge
GUEST_OTP_SUSPECT_ALWAYS = _env_bool_blank_default('GUEST_OTP_SUSPECT_ALWAYS', False)         # shak wale phone se har order par OTP (WhatsApp OTP lagi ho tab)
# Guest ko WhatsApp order updates (Meta Utility templates ke naam; khali = wo message nahi jata).
# Template ke variable: {{1}} order number, {{2}} tracking link.
# Customer APK ka bahar wala (https) link, jaise GitHub Release. Khali ho to sirf server par rakhi shop.apk chalti hai.
# deploy.yml ise khud bharta hai jab release maujood ho. Sirf https qabool hota hai.
SHOP_APK_EXTERNAL_URL = (os.environ.get('SHOP_APK_URL') or '').strip()
WHATSAPP_GUEST_RECEIVED_TEMPLATE = (os.environ.get('WHATSAPP_GUEST_RECEIVED_TEMPLATE') or '').strip()
WHATSAPP_GUEST_ONWAY_TEMPLATE = (os.environ.get('WHATSAPP_GUEST_ONWAY_TEMPLATE') or '').strip()
WHATSAPP_GUEST_DELIVERED_TEMPLATE = (os.environ.get('WHATSAPP_GUEST_DELIVERED_TEMPLATE') or '').strip()
