from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView


class ConnexionSerializer(TokenObtainPairSerializer):
    """
    Connexion par téléphone + mot de passe (au lieu de username + mot de passe).
    USERNAME_FIELD = 'telephone' est déjà défini dans le modèle Utilisateur,
    donc simplejwt l'utilise automatiquement.
    """

    def validate(self, attrs):
        data = super().validate(attrs)
        data['utilisateur'] = {
            'id': self.user.id,
            'nom': self.user.nom,
            'prenom': self.user.prenom,
            'telephone': self.user.telephone,
            'statut_compte': self.user.statut_compte,
        }
        return data


class ConnexionView(TokenObtainPairView):
    """POST /api/comptes/connexion/  -> {telephone, password} -> {access, refresh, utilisateur}"""
    serializer_class = ConnexionSerializer
