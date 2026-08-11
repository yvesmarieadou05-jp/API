"""
EXTRAIT à intégrer dans ton settings.py existant (ne remplace pas tout le fichier).
Adapte les valeurs de SECRET_KEY, DATABASES etc. à ton environnement réel.
"""
from datetime import timedelta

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

# Modèle d'authentification = notre Utilisateur custom (pas le User natif Django)
AUTH_USER_MODEL = 'comptes.Utilisateur'

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',  # à placer haut dans la liste
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(hours=1),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
}

# En développement uniquement : autoriser le front local à appeler l'API
CORS_ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:8081",  # Expo / React Native par défaut
]
