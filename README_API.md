# FoloPay — API REST

API de gestion de tontines et de paiements mobile money (Django 5.2 + Django REST
Framework + JWT).

## Structure du projet

```
API/
├── config/          Configuration Django (settings, urls, wsgi, asgi)
├── core/            Code transverse : permissions, validateurs, throttles, audit
├── comptes/         Utilisateur custom, JWT, rôles
├── tontines/        Tontines, membres, tours de bénéficiaires
├── finance/         Cotisations, paiements, pénalités
├── notifications/   Notifications utilisateur
├── paiements/       Transactions mobile money
├── pays/            Référentiel pays / langues / devises
├── securite/        Sessions, logs d'audit, reset mot de passe, paramètres
└── tests/           Suite de tests d'API (85 tests)
```

## Installation

```bash
python -m venv venv
```

```bash
venv/Scripts/pip install -r requirements.txt
```

```bash
cp .env.example .env
```

Renseignez ensuite `DJANGO_SECRET_KEY` dans `.env` :

```bash
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

```bash
python manage.py migrate
```

```bash
python manage.py seed_pays
```

```bash
python manage.py createsuperuser
```

```bash
python manage.py runserver
```

### Tests

```bash
python manage.py test tests
```

### Contrôle avant mise en production

```bash
python manage.py check --deploy
```

## Configuration par variables d'environnement

Aucun secret n'est présent dans le code. Voir `.env.example` pour la liste
complète. Hors mode `DEBUG`, l'application **refuse de démarrer** si
`DJANGO_SECRET_KEY` ou `DJANGO_ALLOWED_HOSTS` sont absents.

| Variable | Rôle |
|---|---|
| `DJANGO_SECRET_KEY` | Clé de signature (JWT, sessions). Obligatoire en production. |
| `DJANGO_DEBUG` | `False` par défaut. |
| `DJANGO_ALLOWED_HOSTS` | Hôtes autorisés, séparés par des virgules. |
| `CORS_ALLOWED_ORIGINS` | Origines navigateur autorisées. |
| `DB_ENGINE` | Vide (SQLite) ou `mysql`. |
| `DB_NAME` / `DB_USER` / `DB_PASSWORD` / `DB_HOST` / `DB_PORT` | Connexion MySQL. |

## Liste complète des endpoints

### 🔐 Comptes / Authentification (`/api/comptes/`)

| Méthode | URL | Accès | Description |
|---|---|---|---|
| POST | `/api/comptes/inscription/` | Public | Créer un compte (10/h par IP) |
| POST | `/api/comptes/connexion/` | Public | Connexion → access + refresh JWT (10/h) |
| POST | `/api/comptes/connexion/rafraichir/` | Public | Rafraîchir le token (rotation + révocation) |
| POST | `/api/comptes/deconnexion/` | Connecté | Révoquer le refresh token |
| GET/PUT/PATCH | `/api/comptes/profil/` | Connecté | Son propre profil |
| POST | `/api/comptes/changer-mot-de-passe/` | Connecté | Changer son mot de passe |
| GET | `/api/comptes/roles/` | Connecté | Liste des rôles |
| GET | `/api/comptes/utilisateurs/` | **Admin** | Annuaire des utilisateurs |

### 🤝 Tontines (`/api/`)

| Méthode | URL | Accès | Description |
|---|---|---|---|
| GET/POST | `/api/tontines/` | Connecté | Mes tontines / en créer une |
| GET | `/api/tontines/{id}/` | Membre | Détail (membres + tours) |
| PUT/PATCH/DELETE | `/api/tontines/{id}/` | **Créateur** | Modifier / supprimer |
| GET | `/api/tontines/{id}/membres/` | Membre | Lister les membres |
| POST | `/api/tontines/{id}/membres/` | **Créateur** | Ajouter un membre |
| GET | `/api/tontines/{id}/tour-actuel/` | Membre | Bénéficiaire du versement en cours |
| POST | `/api/tontines/{id}/tour-suivant/` | **Créateur** | Clôturer le tour (409 si impayés) |
| CRUD | `/api/membres-tontines/` | Membre / **Créateur** | Adhésions (`?tontine=` `?utilisateur=`) |
| CRUD | `/api/tours/` | Membre / **Créateur** | Tours (`?tontine=`) |

### 💰 Finance (`/api/`)

| Méthode | URL | Accès | Description |
|---|---|---|---|
| GET | `/api/cotisations/` | Membre | Cotisations de mes tontines (`?membre=` `?statut=`) |
| POST/PUT/DELETE | `/api/cotisations/` | **Créateur** | Gestion des cotisations |
| POST | `/api/cotisations/{id}/enregistrer-paiement/` | **Créateur** | Encaisser un paiement |
| GET | `/api/paiements/` | Membre | Historique des paiements de mes tontines |
| GET | `/api/penalites/` | Membre | Pénalités de mes tontines (`?membre=`) |
| POST/PUT/DELETE | `/api/penalites/` | **Créateur** | Gestion des pénalités |

### 🔔 Notifications (`/api/notifications/`)

| Méthode | URL | Description |
|---|---|---|
| GET/POST | `/api/notifications/` | Mes notifications (destinataire imposé par le serveur) |
| POST | `/api/notifications/{id}/marquer-lu/` | Marquer comme lue |
| POST | `/api/notifications/tout-marquer-lu/` | Tout marquer comme lu |

### 📱 Transactions mobile money (`/api/transactions/`)

| Méthode | URL | Description |
|---|---|---|
| GET/POST | `/api/transactions/` | Mes transactions. `reference` et `statut` générés par le serveur. |
| GET | `/api/transactions/{id}/` | Détail. **Aucun PUT/PATCH/DELETE** : écriture comptable immuable. |

### 🌍 Pays (`/api/pays/`)

| Méthode | URL | Description |
|---|---|---|
| GET | `/api/pays/` | Référentiel public, non paginé |
| GET | `/api/pays/?zone_mobile_money=true` | Pays éligibles mobile money |

### 🛡️ Sécurité (`/api/securite/`)

| Méthode | URL | Accès | Description |
|---|---|---|---|
| POST | `/api/securite/mot-de-passe/demande/` | Public | Demander un code (5/h par IP et par numéro) |
| POST | `/api/securite/mot-de-passe/confirmer/` | Public | Confirmer (5 tentatives max par code) |
| GET | `/api/securite/sessions/` | Connecté | Mes sessions (jeton jamais exposé) |
| GET | `/api/securite/logs/` | **Admin** | Piste d'audit |
| CRUD | `/api/securite/parametres/` | **Admin** | Paramètres système |

## Points importants

1. **Authentification par téléphone.** `POST /api/comptes/connexion/` avec
   `{"telephone": "...", "password": "..."}`. Les numéros sont normalisés
   (espaces et séparateurs retirés) et acceptés au format national ou E.164.
2. **Header requis** sur toute route protégée : `Authorization: Bearer <access>`.
3. **Cloisonnement systématique.** Chaque ressource est filtrée par propriétaire
   ou par appartenance à la tontine. L'écriture sur les données d'une tontine est
   réservée à son créateur.
4. **Rotation et révocation des JWT.** Un refresh token consommé est mis en liste
   noire ; `deconnexion/` le révoque explicitement ; une réinitialisation de mot
   de passe invalide tous les jetons de l'utilisateur.
5. **Montants.** Toujours strictement positifs, contrainte appliquée au niveau du
   sérialiseur *et* de la base (`CheckConstraint`).
6. **Statuts financiers non déclaratifs.** Le client ne peut fixer ni
   `Paiement.statut`, ni `Transaction.statut`, ni `TourBeneficiaire.date_effective`.
7. **Pagination** par défaut : 25 éléments, `?taille_page=` jusqu'à 100.
8. **Piste d'audit** alimentée pour l'authentification, les mouvements d'argent et
   les changements de configuration (`securite.LogAudit`).
9. **Envoi SMS** du code de réinitialisation : toujours à brancher sur un
   fournisseur (Orange / MTN / Wave / Twilio). En `DEBUG`, le code est affiché
   dans les logs applicatifs.
