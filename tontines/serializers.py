from rest_framework import serializers
from .models import Tontine, MembreTontine, TourBeneficiaire


class MembreTontineSerializer(serializers.ModelSerializer):
    utilisateur_nom = serializers.SerializerMethodField()

    class Meta:
        model = MembreTontine
        fields = ['id', 'utilisateur', 'utilisateur_nom', 'tontine', 'statut']
        read_only_fields = ['tontine']  # la tontine est déduite de l'URL imbriquée

    def get_utilisateur_nom(self, obj):
        return f"{obj.utilisateur.prenom} {obj.utilisateur.nom}"


class TourBeneficiaireSerializer(serializers.ModelSerializer):
    membre_nom = serializers.SerializerMethodField()

    class Meta:
        model = TourBeneficiaire
        fields = ['id', 'tontine', 'membre', 'membre_nom', 'ordre', 'date_prevue', 'date_effective']
        read_only_fields = ['tontine']

    def get_membre_nom(self, obj):
        u = obj.membre.utilisateur
        return f"{u.prenom} {u.nom}"


class TontineSerializer(serializers.ModelSerializer):
    nombre_membres = serializers.SerializerMethodField()

    class Meta:
        model = Tontine
        fields = [
            'id', 'nom', 'description', 'frequence', 'date_debut', 'date_fin',
            'statut', 'createur', 'nombre_membres'
        ]
        read_only_fields = ['createur']

    def get_nombre_membres(self, obj):
        return obj.membres.filter(statut='actif').count()


class TontineDetailSerializer(TontineSerializer):
    """Version détaillée avec membres et tours imbriqués (pour GET /tontines/{id}/)."""
    membres = MembreTontineSerializer(many=True, read_only=True)
    tours = TourBeneficiaireSerializer(many=True, read_only=True)

    class Meta(TontineSerializer.Meta):
        fields = TontineSerializer.Meta.fields + ['membres', 'tours']
