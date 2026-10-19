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
├── paiements/       Transactions mobile money (PayDunya), callback, réconciliation
├── pays/            Référentiel pays / langues / devises
├── securite/        Sessions, logs d'audit, reset mot de passe, paramètres
├── tests/           Suite de tests d'API (179 tests)
└── .github/         Intégration continue (tests, check --deploy, pip-audit)
```

## Installation

Windows (PowerShell) :

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Linux / macOS :

```bash
python -m venv venv && source venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Utilisez toujours `python -m pip` : un `pip` seul peut viser un autre Python que
celui du `venv`, et `python-dotenv` n'y serait alors pas trouvé (le `.env` serait
ignoré sans message).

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

Doit afficher **0 avertissement** avec la configuration de production réelle
(dont `REDIS_URL`, voir plus bas). La CI le vérifie à chaque modification.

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
| `REDIS_URL` | Cache partagé (ex. `redis://127.0.0.1:6379/1`). **Obligatoire en production avec plusieurs workers** : sans lui, les limites de débit sont multipliées par le nombre de processus. Nécessite `python -m pip install redis`. Si Redis tombe, les routes soumises à limitation de débit répondent en erreur 500 : surveillez-le. |
| `PAIEMENT_FOURNISSEUR` | `paydunya` (défaut). |
| `PAYDUNYA_MODE` | `sandbox` (clés de test) ou `live`. Défaut `sandbox` **en DEBUG seulement** ; hors DEBUG il doit être défini explicitement (une production qui retomberait en sandbox accepterait de faux paiements). `check --deploy` avertit si `sandbox` est utilisé hors DEBUG. |
| `PAYDUNYA_MASTER_KEY` / `PAYDUNYA_PUBLIC_KEY` / `PAYDUNYA_PRIVATE_KEY` / `PAYDUNYA_TOKEN` | Clés du compte PayDunya (« Intégrer API »). Hors `DEBUG`, `MASTER_KEY`, `PRIVATE_KEY` et `TOKEN` sont obligatoires. |
| `PAIEMENT_DELAI_SESSION_MINUTES` | `30` par défaut (minimum 1). Une session de paiement plus récente bloque une nouvelle demande pour la même cotisation (évite de payer deux fois). Passé ce délai le membre peut réessayer : une facture abandonnée ne verrouille jamais une cotisation. |
| `PAYDUNYA_STORE_NAME` | Nom affiché sur la page de paiement. |
| `PAYDUNYA_RETURN_URL` / `PAYDUNYA_CANCEL_URL` | Pages où PayDunya renvoie le membre. **Obligatoires hors DEBUG** (pas de valeur locale par défaut en production). |
| `PAYDUNYA_CALLBACK_URL` | URL publique **complète** du callback : `https://<domaine>/api/callback/paydunya/`. Obligatoire hors DEBUG, en `https://`. |
| `DJANGO_EXPOSE_API_DOCS` | `False` hors `DEBUG`. Mettre `True` pour exposer `/api/docs/` volontairement. |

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

### 📱 Paiements mobile money (`/api/`)

| Méthode | URL | Accès | Description |
|---|---|---|---|
| POST | `/api/transactions/` | Connecté | Initier le paiement de **sa** cotisation : `{"cotisation": <id>, "operateur": "wave"}`. Le montant est le reste dû, calculé par le serveur. Renvoie `{"transaction": {...}, "url_paiement": "https://..."}` : ouvrir cette URL pour payer. |
| GET | `/api/transactions/` · `/api/transactions/{id}/` | Connecté | Mes transactions. **Aucun PUT/PATCH/DELETE** : écriture comptable immuable. |
| POST | `/api/callback/paydunya/` | PayDunya | Notification de paiement (IPN). Appelée par PayDunya, jamais par l'application. |
| GET | `/api/paiement/succes/` · `/api/paiement/annule/` | Public | Pages de retour : informatives, **sans effet** sur les comptes. |

Fonctionnement :

1. L'application envoie `cotisation` + `operateur`. Le serveur crée une `Transaction`
   « en_cours » et une facture chez PayDunya, puis renvoie `url_paiement`.
2. Le membre paie sur la page PayDunya (Wave, Orange Money, MTN, Moov...).
3. PayDunya appelle `/api/callback/paydunya/`. Le serveur **relit la facture chez
   PayDunya** (le contenu de la notification n'est pas cru sur parole), vérifie le
   statut, le montant et la référence, puis crée le `Paiement`, solde la cotisation
   et notifie le membre.
4. Si la notification se perd, le job `reconcilier_paiements` rattrape la transaction.

Une seule session de paiement récente par cotisation : une seconde demande dans les
30 minutes (réglable) reçoit une réponse 409. Ensuite le membre peut réessayer ; l'ancienne
facture reste « en_cours » et sera toujours créditée si elle est payée plus tard.

Cas particulier : si la cotisation est déjà soldée au moment où l'argent arrive (par
exemple encaissement manuel du créateur entre-temps), aucun `Paiement` n'est créé.
La transaction passe à « succes », une entrée `anomalie_paiement` est écrite dans la
piste d'audit (`/api/securite/logs/`) et le membre est notifié : l'argent reçu est à
**rembourser ou régulariser manuellement**. Même traitement si PayDunya confirme un
paiement sur une transaction déjà marquée « echec » (paiement tardif).

À confirmer lors du premier essai en sandbox : PayDunya doit renvoyer `custom_data`
(notre référence) dans la confirmation. Tant que ce n'est pas vérifié, une référence
absente est tracée dans les logs (`Facture sans référence de contrôle`) mais ne bloque
pas le paiement ; elle est à rendre obligatoire ensuite.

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
| GET | `/api/securite/sessions/` | Connecté | Mes appareils connectés : appareil, IP, expiration (jeton jamais exposé) |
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
   **Sessions** : chaque connexion crée une ligne `Session` (empreinte SHA-256 du
   refresh token, appareil, IP validée, expiration). Elle suit la rotation du jeton et
   disparaît à la déconnexion ou à la réinitialisation du mot de passe.
9. **Envoi SMS** du code de réinitialisation : toujours à brancher sur un
   fournisseur (Orange / MTN / Wave / Twilio). En `DEBUG`, le code est affiché
   dans les logs applicatifs.

## Tâches planifiées

À planifier sur le serveur (cron sous Linux, Planificateur de tâches sous Windows) :

| Commande | Fréquence | Rôle |
|---|---|---|
| `python manage.py reconcilier_paiements` | Toutes les 10 min | Relit chez PayDunya les transactions « en_cours » de plus de 15 min (et de moins de 7 jours, les plus récentes d'abord) et applique le résultat. Une facture encore « pending » **n'est pas** passée en échec (elle peut encore être payée). Une erreur sur une transaction n'arrête pas les suivantes. Options : `--delai-minutes` (minimum 5), `--age-max-jours`, `--limite`, `--dry-run`. |
| `python manage.py purger_sessions` | Une fois par jour | Supprime les sessions expirées. |

Linux :

```
*/10 * * * * cd /chemin/projet && venv/bin/python manage.py reconcilier_paiements
0 3 * * *    cd /chemin/projet && venv/bin/python manage.py purger_sessions
```

## Documentation interactive

Avec `DJANGO_DEBUG=True` (ou `DJANGO_EXPOSE_API_DOCS=True`) :

- `/api/docs/` : interface Swagger pour essayer l'API ;
- `/api/schema/` : schéma OpenAPI brut (utile pour générer un client mobile).

Désactivée par défaut en production : elle décrit toute la surface de l'API.

## Intégration continue

`.github/workflows/ci.yml` s'exécute à chaque push et pull request :

- la suite de tests (Python 3.12 et 3.13) et `makemigrations --check` ;
- `check --deploy --fail-level WARNING` avec une configuration de production factice ;
- `pip-audit` sur `requirements.txt` (vulnérabilités connues des dépendances).

## Tester un paiement en sandbox

PayDunya ne peut pas appeler `localhost` : exposez le serveur avec un tunnel HTTPS
(par exemple `ngrok http 8000`), mettez l'URL obtenue dans `PAYDUNYA_CALLBACK_URL`
et dans `DJANGO_ALLOWED_HOSTS`, relancez le serveur, puis payez avec un compte de test
PayDunya. Vérifiez que la transaction passe à « succes » et que la cotisation est « payée ».
