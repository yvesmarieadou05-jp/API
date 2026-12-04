import contextlib
import logging

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from core.audit import journaliser
from core.throttles import ThrottleConnexion, ThrottleTelephone
from core.validators import normaliser_telephone
from securite.sessions import ouvrir_session, renouveler_session

logger = logging.getLogger('folopay.securite')


class ConnexionSerializer(TokenObtainPairSerializer):
    """Connexion par téléphone + mot de passe.

    `USERNAME_FIELD = 'telephone'` est déjà défini sur le modèle Utilisateur,
    simplejwt l'utilise donc automatiquement.
    """

    def validate(self, attrs):
        # Le numéro est normalisé pour que « 07 00 00 00 01 » et « 0700000001 »
        # résolvent vers le même compte, comme à l'inscription.
        champ = self.username_field
        if attrs.get(champ):
            # Numéro mal formé : on le laisse tel quel, l'authentification échouera.
            with contextlib.suppress(DjangoValidationError):
                attrs[champ] = normaliser_telephone(attrs[champ])

        data = super().validate(attrs)

        # `is_active` seul ne suffisait pas : un compte marqué « suspendu » ou
        # « inactif » au sens métier obtenait tout de même un JWT valide.
        if self.user.statut_compte != 'actif':
            journaliser(
                action='connexion_refusee_statut',
                table_concernee='utilisateurs',
                utilisateur=self.user,
                request=self.context.get('request'),
                nouvelle_valeur=self.user.statut_compte,
            )
            raise serializers.ValidationError(
                {"detail": "Ce compte n'est pas actif. Contactez le support."},
                code='compte_inactif',
            )

        data['utilisateur'] = {
            'id': self.user.id,
            'nom': self.user.nom,
            'prenom': self.user.prenom,
            'telephone': self.user.telephone,
            'statut_compte': self.user.statut_compte,
        }
        return data


class ConnexionView(TokenObtainPairView):
    """POST /api/comptes/connexion/ -> {telephone, password} -> {access, refresh, utilisateur}"""

    serializer_class = ConnexionSerializer
    # Deux limites complémentaires : par IP (ThrottleConnexion) et par numéro visé
    # (ThrottleTelephone), pour couper aussi bien le bourrinage depuis une IP
    # unique que le credential stuffing distribué sur un compte précis.
    throttle_classes = [ThrottleConnexion, ThrottleTelephone]

    def post(self, request, *args, **kwargs):
        reponse = super().post(request, *args, **kwargs)
        reussite = reponse.status_code == 200
        identifiant = (reponse.data.get('utilisateur') or {}).get('id') if reussite else None
        if reussite and identifiant:
            # Trace de la session : appareil, IP et expiration (audit R-05).
            utilisateur = get_user_model().objects.filter(pk=identifiant).first()
            if utilisateur:
                ouvrir_session(utilisateur, reponse.data['refresh'], request)
        journaliser(
            action='connexion_reussie' if reussite else 'connexion_echouee',
            table_concernee='utilisateurs',
            request=request,
            nouvelle_valeur=f"utilisateur_id={identifiant}" if reussite else None,
        )
        if not reussite:
            # Le numéro n'est pas journalisé en clair sur un échec : cela
            # transformerait la piste d'audit en liste d'identifiants valides.
            logger.warning("Échec d'authentification depuis %s", request.META.get('REMOTE_ADDR'))
        return reponse


class RafraichissementView(TokenRefreshView):
    """POST /api/comptes/connexion/rafraichir/

    Le throttling évite qu'un refresh token volé serve à générer un flux continu
    de jetons d'accès.
    """

    throttle_classes = [ThrottleConnexion]

    def post(self, request, *args, **kwargs):
        corps = request.data
        ancien = corps.get('refresh') if isinstance(corps, dict) else None
        reponse = super().post(request, *args, **kwargs)
        # Avec la rotation, la réponse contient un NOUVEAU refresh token : la
        # session suit ce changement au lieu de rester accrochée à l'ancien.
        if reponse.status_code == 200 and ancien and reponse.data.get('refresh'):
            renouveler_session(ancien, reponse.data['refresh'], request)
        return reponse
