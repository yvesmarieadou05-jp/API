"""
Configuration Django du projet FoloPay.

Toutes les valeurs sensibles ou dépendantes de l'environnement sont lues depuis
les variables d'environnement (fichier `.env` en local, secrets managés en
production). Aucun secret n'est versionné.

Documentation : https://docs.djangoproject.com/en/5.2/ref/settings/
"""
import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(cle, defaut=None):
    valeur = os.environ.get(cle)
    return defaut if valeur is None or valeur == '' else valeur


def env_bool(cle, defaut=False):
    return str(env(cle, str(defaut))).strip().lower() in ('1', 'true', 'yes', 'on')


def env_list(cle, defaut=''):
    brut = env(cle, defaut) or ''
    return [item.strip() for item in brut.split(',') if item.strip()]


# Chargement facultatif d'un fichier .env pour le développement local.
try:  # pragma: no cover - dépend de l'environnement
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / '.env')
except ImportError:  # python-dotenv non installé : on reste sur os.environ
    pass


# --------------------------------------------------------------------------- #
# Sécurité de base
# --------------------------------------------------------------------------- #
DEBUG = env_bool('DJANGO_DEBUG', False)

# La clé de signature ne doit jamais être committée. En développement, une clé
# éphémère est générée si la variable est absente ; en production, l'absence de
# DJANGO_SECRET_KEY fait échouer le démarrage plutôt que de signer les JWT avec
# une valeur publiquement connue.
SECRET_KEY = env('DJANGO_SECRET_KEY')
if not SECRET_KEY:
    if DEBUG:
        from django.core.management.utils import get_random_secret_key

        SECRET_KEY = get_random_secret_key()
    else:
        raise RuntimeError(
            "DJANGO_SECRET_KEY est obligatoire hors mode DEBUG. "
            "Générez-la avec : python -c \"from django.core.management.utils import "
            "get_random_secret_key as g; print(g())\""
        )

ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1' if DEBUG else '')
if not DEBUG and not ALLOWED_HOSTS:
    raise RuntimeError("DJANGO_ALLOWED_HOSTS doit être renseigné hors mode DEBUG.")


# --------------------------------------------------------------------------- #
# Applications
# --------------------------------------------------------------------------- #
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Tiers
    'rest_framework',
    'rest_framework_simplejwt',
    # Indispensable pour que la révocation des refresh tokens fonctionne
    # réellement (voir SIMPLE_JWT.BLACKLIST_AFTER_ROTATION plus bas).
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',

    # Apps FoloPay
    'comptes',
    'tontines',
    'finance',
    'notifications',
    'paiements',
    'pays',
    'securite',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',  # doit rester en tête
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'
WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]


# --------------------------------------------------------------------------- #
# Base de données
# --------------------------------------------------------------------------- #
if env('DB_ENGINE') == 'mysql':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.mysql',
            'NAME': env('DB_NAME', 'folopay'),
            'USER': env('DB_USER', 'folopay'),
            'PASSWORD': env('DB_PASSWORD', ''),
            'HOST': env('DB_HOST', '127.0.0.1'),
            'PORT': env('DB_PORT', '3306'),
            'CONN_MAX_AGE': int(env('DB_CONN_MAX_AGE', '60')),
            'OPTIONS': {
                'charset': 'utf8mb4',
                # Remonte les erreurs de contrainte au lieu de tronquer
                # silencieusement les données (MySQL en mode non strict).
                'sql_mode': 'STRICT_TRANS_TABLES',
            },
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': env('DB_NAME', str(BASE_DIR / 'db.sqlite3')),
        }
    }


# --------------------------------------------------------------------------- #
# Authentification
# --------------------------------------------------------------------------- #
AUTH_USER_MODEL = 'comptes.Utilisateur'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 10},
    },
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Argon2 en tête : résistant aux attaques GPU, contrairement au PBKDF2 par défaut.
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.Argon2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
    'django.contrib.auth.hashers.ScryptPasswordHasher',
]


# --------------------------------------------------------------------------- #
# Django REST Framework
# --------------------------------------------------------------------------- #
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_PAGINATION_CLASS': 'core.pagination.PaginationStandard',
    'PAGE_SIZE': 25,
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon': '60/hour',
        'user': '1000/hour',
        'connexion': '10/hour',
        'inscription': '10/hour',
        'reset_mot_de_passe': '5/hour',
        'telephone_cible': '5/hour',
    },
    # Le navigable API browser expose un formulaire HTML et la liste des routes :
    # utile en développement, inutile et bavard en production.
    'DEFAULT_RENDERER_CLASSES': (
        ['rest_framework.renderers.JSONRenderer', 'rest_framework.renderers.BrowsableAPIRenderer']
        if DEBUG else ['rest_framework.renderers.JSONRenderer']
    ),
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': SECRET_KEY,
    'AUTH_HEADER_TYPES': ('Bearer',),
}


# --------------------------------------------------------------------------- #
# CORS
# --------------------------------------------------------------------------- #
CORS_ALLOWED_ORIGINS = env_list(
    'CORS_ALLOWED_ORIGINS',
    'http://localhost:3000,http://localhost:8081' if DEBUG else '',
)
CORS_ALLOW_CREDENTIALS = False  # l'authentification passe par un header Bearer
CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS', '')


# --------------------------------------------------------------------------- #
# En-têtes et cookies de sécurité
# --------------------------------------------------------------------------- #
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'

# Le HTTPS n'est imposé qu'en production : en local, le forcer casserait le
# serveur de développement.
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG
if not DEBUG:
    SECURE_HSTS_SECONDS = 31536000  # 1 an
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    # Nécessaire derrière un reverse proxy qui termine le TLS.
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Limite la taille des requêtes : borne haute contre l'épuisement mémoire.
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024   # 2 Mio
DATA_UPLOAD_MAX_NUMBER_FIELDS = 500


# --------------------------------------------------------------------------- #
# Internationalisation
# --------------------------------------------------------------------------- #
LANGUAGE_CODE = env('DJANGO_LANGUAGE_CODE', 'fr-fr')
TIME_ZONE = env('DJANGO_TIME_ZONE', 'Africa/Abidjan')
USE_I18N = True
USE_TZ = True


# --------------------------------------------------------------------------- #
# Fichiers statiques
# --------------------------------------------------------------------------- #
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# --------------------------------------------------------------------------- #
# Journalisation
# --------------------------------------------------------------------------- #
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'standard': {
            'format': '[{asctime}] {levelname} {name} — {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'standard',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': env('DJANGO_LOG_LEVEL', 'DEBUG' if DEBUG else 'INFO'),
    },
    'loggers': {
        'folopay.audit': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'folopay.securite': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}
