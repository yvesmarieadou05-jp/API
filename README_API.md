# FoloPay — Récapitulatif des API

## Structure du projet
```
folopay_api/
├── comptes/         (Utilisateur custom, JWT, rôles)
├── tontines/        (Tontines, membres, tours)
├── finance/         (Cotisations, paiements, pénalités)
├── notifications/   (Notifications utilisateur)
├── paiements/       (Transactions mobile money)
├── pays/            (Référentiel pays/langues/devises)
├── securite/        (Sessions, logs, reset mot de passe, paramètres)
├── urls.py          (urls principales du projet)
└── settings_extrait.py (config à fusionner dans ton settings.py)
```

## Liste complète des endpoints

### 🔐 Comptes / Authentification (`/api/comptes/`)
| Méthode | URL | Description |
|---|---|---|
| POST | `/api/comptes/inscription/` | Créer un compte (public) |
| POST | `/api/comptes/connexion/` | Connexion → renvoie access + refresh JWT |
| POST | `/api/comptes/connexion/rafraichir/` | Rafraîchir le token d'accès |
| GET/PUT/PATCH | `/api/comptes/profil/` | Voir/modifier son propre profil |
| POST | `/api/comptes/changer-mot-de-passe/` | Changer son mot de passe (connecté) |
| GET | `/api/comptes/roles/` | Liste des rôles disponibles |
| GET | `/api/comptes/utilisateurs/` | Liste des utilisateurs (admin) |

### 🤝 Tontines (`/api/tontines/`)
| Méthode | URL | Description |
|---|---|---|
| GET/POST | `/api/tontines/` | Liste / créer une tontine |
| GET/PUT/DELETE | `/api/tontines/{id}/` | Détail (avec membres+tours) / modifier / supprimer |
| GET/POST | `/api/tontines/{id}/membres/` | Lister / ajouter un membre |
| GET | `/api/tontines/{id}/tour-actuel/` | Qui doit recevoir le versement en cours |
| POST | `/api/tontines/{id}/tour-suivant/` | Valider le tour actuel, passer au suivant |
| GET/POST/PUT/DELETE | `/api/membres-tontines/` | Gestion globale (filtre `?tontine=` `?utilisateur=`) |
| GET/POST/PUT/DELETE | `/api/tours/` | Gestion globale des tours (filtre `?tontine=`) |

### 💰 Finance (`/api/`)
| Méthode | URL | Description |
|---|---|---|
| GET/POST | `/api/cotisations/` | Liste / créer (filtre `?membre=` `?statut=`) |
| POST | `/api/cotisations/{id}/enregistrer-paiement/` | Enregistrer un paiement sur cette cotisation |
| GET | `/api/paiements/` | Historique des paiements (lecture) |
| GET/POST/PUT/DELETE | `/api/penalites/` | Gestion des pénalités (filtre `?membre=`) |

### 🔔 Notifications (`/api/notifications/`)
| Méthode | URL | Description |
|---|---|---|
| GET | `/api/notifications/` | Mes notifications uniquement |
| POST | `/api/notifications/{id}/marquer-lu/` | Marquer une notif comme lue |
| POST | `/api/notifications/tout-marquer-lu/` | Tout marquer comme lu |

### 📱 Paiements mobiles (`/api/transactions/`)
| Méthode | URL | Description |
|---|---|---|
| GET/POST | `/api/transactions/` | Mes transactions (référence générée auto) |

### 🌍 Pays (`/api/pays/`)
| Méthode | URL | Description |
|---|---|---|
| GET | `/api/pays/` | Liste des pays (public, pour menus déroulants) |
| GET | `/api/pays/?zone_mobile_money=true` | Filtrer les pays éligibles mobile money |

### 🛡️ Sécurité (`/api/securite/`)
| Méthode | URL | Description |
|---|---|---|
| POST | `/api/securite/mot-de-passe/demande/` | Demander un code de reset (par téléphone) |
| POST | `/api/securite/mot-de-passe/confirmer/` | Confirmer avec le code + nouveau mot de passe |
| GET | `/api/securite/sessions/` | Mes sessions actives |
| GET | `/api/securite/logs/` | Logs d'audit (admin uniquement) |
| GET/POST/PUT/DELETE | `/api/securite/parametres/` | Paramètres système (admin uniquement) |

## Installation rapide

```bash
pip install -r requirements.txt
```

Puis dans ton `settings.py`, fusionne le contenu de `settings_extrait.py`
(INSTALLED_APPS, AUTH_USER_MODEL, MIDDLEWARE, REST_FRAMEWORK, SIMPLE_JWT, CORS).

```bash
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser   # demandera telephone, nom, prenom, mot de passe
python manage.py runserver
```

## Points importants à retenir

1. **Authentification = téléphone**, pas username/email. Le login se fait via
   `POST /api/comptes/connexion/` avec `{"telephone": "...", "password": "..."}`.
2. **Chaque requête protégée** doit inclure le header :
   `Authorization: Bearer <access_token>`
3. **Les notifications, transactions et sessions sont automatiquement filtrées**
   par utilisateur connecté — personne ne peut voir les données d'un autre.
4. **La logique "tour suivant"** est volontairement simple pour l'instant (pas de
   vérification que toutes les cotisations du cycle sont payées avant de débloquer
   le tour suivant) — à renforcer plus tard si besoin.
5. **L'envoi réel de SMS** pour le reset de mot de passe n'est pas branché
   (juste un `TODO` dans le code) — il faudra choisir un fournisseur SMS plus tard.
