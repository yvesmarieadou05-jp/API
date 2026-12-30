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
    # Nombre de reverse proxies de confiance devant l'API. Sans cette valeur, DRF
    # identifie le client par l'en-tête X-Forwarded-For brut, que l'attaquant
    # choisit librement : il changeait d'« IP » à chaque essai et contournait toute
    # la limitation de débit (connexion, réinitialisation). 0 = REMOTE_ADDR seul.
    'NUM_PROXIES': int(env('DJANGO_NUM_PROXIES', '0')),
    'DEFAULT_PAGINATION_CLASS': 'core.pagination.PaginationStandard',
    'EXCEPTION_HANDLER': 'core.exceptions.gestionnaire_exceptions',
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

# --- Documentation OpenAPI (drf-spectacular) --------------------------------
# Active par défaut en DEBUG uniquement : le schéma décrit toute la surface de
# l'API, utile aux développeurs mobiles mais bavard en production. Pour l'exposer
# volontairement : DJANGO_EXPOSE_API_DOCS=True.
API_DOCS_ACTIVEES = env_bool('DJANGO_EXPOSE_API_DOCS', DEBUG)
if API_DOCS_ACTIVEES:
    INSTALLED_APPS += ['drf_spectacular']
    REST_FRAMEWORK['DEFAULT_SCHEMA_CLASS'] = 'drf_spectacular.openapi.AutoSchema'
    SPECTACULAR_SETTINGS = {
        'TITLE': 'FoloPay API',
        'DESCRIPTION': (
            "API de gestion de tontines et de paiements mobile money. "
            "Authentification : en-tête « Authorization: Bearer <access> »."
        ),
        'VERSION': '1.0.0',
        'SERVE_INCLUDE_SCHEMA': False,
        'COMPONENT_SPLIT_REQUEST': True,
        'ENUM_NAME_OVERRIDES': {
           'StatutCotisationEnum': [
              ('en_attente', 'En attente'),
              ('payee', 'Payée'),
              ('en_retard', 'En retard'),
            ],
           'StatutPaiementEnum': [
              ('succes', 'Succès'),
              ('echec', 'Échec'),
              ('en_cours', 'En cours'),
            ],
            'StatutTransactionEnum': [
               ('en_cours', 'En cours'),
              ('succes', 'Succès'),
              ('echec', 'Échec'),
              ('rembourse', 'Remboursé'),
            ],
           'StatutTontineEnum': [
             ('en_cours', 'En cours'),
             ('terminee', 'Terminée'),
             ('suspendue', 'Suspendue'),
           ],
            'StatutMembreTontineEnum': [
               ('actif', 'Actif'),
              ('inactif', 'Inactif'),
              ('exclu', 'Exclu'),
            ],
            'StatutCompteEnum': [
              ('actif', 'Actif'),
             ('inactif', 'Inactif'),
             ('suspendu', 'Suspendu'),
            ],
        },
    }

# --- Cache partagé (limitation de débit) ------------------------------------
# Les compteurs de throttling DRF vivent dans le cache. Avec le cache mémoire par
# défaut, chaque processus (worker) a ses propres compteurs : une limite de
# 10 connexions/heure devient 10 x le nombre de workers. En production, définir
# REDIS_URL (ex. redis://127.0.0.1:6379/1) pour partager les compteurs.
REDIS_URL = env('REDIS_URL', '')
if REDIS_URL:
    try:
        import redis  # noqa: F401  (pilote requis par django.core.cache.backends.redis)
    except ImportError as exc:
        raise RuntimeError(
            "REDIS_URL est défini mais le paquet « redis » n'est pas installé : "
            "python -m pip install redis"
        ) from exc
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': REDIS_URL,
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'folopay-local',
        }
    }

# --- SMS (codes de réinitialisation, core/sms.py) ---------------------------
# « console » écrit le SMS dans les logs, en DEBUG uniquement (refusé sinon).
SMS_BACKEND = env('SMS_BACKEND', 'console')
TWILIO_ACCOUNT_SID = env('TWILIO_ACCOUNT_SID', '')
TWILIO_AUTH_TOKEN = env('TWILIO_AUTH_TOKEN', '')
TWILIO_FROM = env('TWILIO_FROM', '')

# --- Paiements mobile money (agrégateur PayDunya) -------------------------
PAIEMENT_FOURNISSEUR = env('PAIEMENT_FOURNISSEUR', 'paydunya')

# Mode : « sandbox » par défaut en développement (DEBUG) seulement. Hors DEBUG il
# doit être défini explicitement : une production qui retomberait silencieusement
# en sandbox accepterait de faux paiements et solderait de vraies cotisations sans
# argent réel.
PAYDUNYA_MODE = env('PAYDUNYA_MODE', 'sandbox' if DEBUG else '')
if PAYDUNYA_MODE not in ('', 'sandbox', 'live'):
    raise RuntimeError(
        f"PAYDUNYA_MODE={PAYDUNYA_MODE!r} invalide : valeurs acceptées « sandbox » ou « live »."
    )

# Une session de paiement plus récente que ce délai bloque une nouvelle demande pour
# la même cotisation. Passé ce délai on n'empêche plus le membre de réessayer : une
# facture abandonnée ne doit jamais verrouiller une cotisation définitivement.
try:
    PAIEMENT_DELAI_SESSION_MINUTES = int(env('PAIEMENT_DELAI_SESSION_MINUTES', '30'))
except ValueError as exc:
    raise RuntimeError("PAIEMENT_DELAI_SESSION_MINUTES doit être un nombre entier.") from exc
if PAIEMENT_DELAI_SESSION_MINUTES < 1:
    raise RuntimeError(
        "PAIEMENT_DELAI_SESSION_MINUTES doit valoir au moins 1 : 0 désactiverait la "
        "protection contre le double paiement."
    )

# Clés du compte PayDunya (rubrique « Intégrer API »). Jamais dans le code.
PAYDUNYA_MASTER_KEY = env('PAYDUNYA_MASTER_KEY', '')
PAYDUNYA_PUBLIC_KEY = env('PAYDUNYA_PUBLIC_KEY', '')
PAYDUNYA_PRIVATE_KEY = env('PAYDUNYA_PRIVATE_KEY', '')
PAYDUNYA_TOKEN = env('PAYDUNYA_TOKEN', '')
PAYDUNYA_STORE_NAME = env('PAYDUNYA_STORE_NAME', 'FoloPay')

# Les URL locales ne sont des valeurs par défaut qu'en DEBUG : en production elles
# doivent être renseignées, sinon PayDunya ne pourrait jamais joindre le callback.
_LOCAL = 'http://127.0.0.1:8000' if DEBUG else ''
PAYDUNYA_RETURN_URL = env('PAYDUNYA_RETURN_URL', f'{_LOCAL}/api/paiement/succes/' if DEBUG else '')
PAYDUNYA_CANCEL_URL = env('PAYDUNYA_CANCEL_URL', f'{_LOCAL}/api/paiement/annule/' if DEBUG else '')
PAYDUNYA_CALLBACK_URL = env(
    'PAYDUNYA_CALLBACK_URL', f'{_LOCAL}/api/callback/paydunya/' if DEBUG else ''
)

# Hors DEBUG, un paiement sans configuration complète n'a aucun sens : on refuse de
# démarrer plutôt que d'échouer au premier paiement d'un utilisateur.
if not DEBUG and PAIEMENT_FOURNISSEUR == 'paydunya':
    _manquantes = [
        nom for nom, valeur in (
            ('PAYDUNYA_MODE', PAYDUNYA_MODE),
            ('PAYDUNYA_MASTER_KEY', PAYDUNYA_MASTER_KEY),
            ('PAYDUNYA_PRIVATE_KEY', PAYDUNYA_PRIVATE_KEY),
            ('PAYDUNYA_TOKEN', PAYDUNYA_TOKEN),
            ('PAYDUNYA_RETURN_URL', PAYDUNYA_RETURN_URL),
            ('PAYDUNYA_CANCEL_URL', PAYDUNYA_CANCEL_URL),
            ('PAYDUNYA_CALLBACK_URL', PAYDUNYA_CALLBACK_URL),
        ) if not valeur
    ]
    if _manquantes:
        raise RuntimeError(
            "Variables PayDunya obligatoires hors mode DEBUG : " + ", ".join(_manquantes)
        )
    if not PAYDUNYA_CALLBACK_URL.startswith('https://'):
        raise RuntimeError("PAYDUNYA_CALLBACK_URL doit commencer par https:// hors mode DEBUG.")

# --- Prise en charge de PostgreSQL ---
import os

if os.environ.get("DB_ENGINE") == "postgresql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ["DB_NAME"],
            "USER": os.environ["DB_USER"],
            "PASSWORD": os.environ["DB_PASSWORD"],
            "HOST": os.environ.get("DB_HOST", "127.0.0.1"),
            "PORT": os.environ.get("DB_PORT", "5432"),
        }
    }
