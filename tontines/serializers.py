from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from .models import MembreTontine, TourBeneficiaire, Tontine


class MembreTontineSerializer(serializers.ModelSerializer):
    """Sérialiseur du point d'entrée global /api/membres-tontines/.

    `tontine` était déclaré en lecture seule ici alors que ce point d'entrée est
    le seul moyen de créer une adhésion : le champ était silencieusement ignoré
    et l'insertion échouait en `IntegrityError` (HTTP 500). Il est désormais
    obligatoire, et l'appartenance est contrôlée côté vue.
    """

    utilisateur_nom = serializers.SerializerMethodField()

    class Meta:
        model = MembreTontine
        fields = ['id', 'utilisateur', 'utilisateur_nom', 'tontine', 'statut']

    @extend_schema_field(serializers.CharField())
    def get_utilisateur_nom(self, obj) -> str:
        return f"{obj.utilisateur.prenom} {obj.utilisateur.nom}"

    def validate(self, attrs):
        utilisateur = attrs.get('utilisateur', getattr(self.instance, 'utilisateur', None))
        tontine = attrs.get('tontine', getattr(self.instance, 'tontine', None))
        doublon = MembreTontine.objects.filter(utilisateur=utilisateur, tontine=tontine)
        if self.instance is not None:
            doublon = doublon.exclude(pk=self.instance.pk)
        if doublon.exists():
            raise serializers.ValidationError(
                {"utilisateur": "Cet utilisateur est déjà membre de cette tontine."}
            )
        return attrs


class MembreTontineImbriqueSerializer(MembreTontineSerializer):
    """Variante utilisée sous /api/tontines/{id}/membres/ où la tontine vient de l'URL."""

    class Meta(MembreTontineSerializer.Meta):
        read_only_fields = ['tontine']

    def validate(self, attrs):
        attrs = dict(attrs)
        tontine = self.context.get('tontine')
        if tontine is not None:
            attrs['tontine'] = tontine
        return super().validate(attrs)


class TourBeneficiaireSerializer(serializers.ModelSerializer):
    """Même correction que pour les membres : `tontine` doit être renseignable."""

    membre_nom = serializers.SerializerMethodField()

    class Meta:
        model = TourBeneficiaire
        fields = ['id', 'tontine', 'membre', 'membre_nom', 'ordre', 'date_prevue', 'date_effective']
        # La date effective matérialise le versement réel : elle est posée par
        # l'action métier `tour-suivant`, jamais par le client, sous peine de
        # pouvoir déclarer un tour payé sans qu'aucun fonds n'ait circulé.
        read_only_fields = ['date_effective']

    @extend_schema_field(serializers.CharField())
    def get_membre_nom(self, obj) -> str:
        u = obj.membre.utilisateur
        return f"{u.prenom} {u.nom}"

    def validate(self, attrs):
        tontine = attrs.get('tontine', getattr(self.instance, 'tontine', None))
        membre = attrs.get('membre', getattr(self.instance, 'membre', None))
        if tontine and membre and membre.tontine_id != tontine.id:
            raise serializers.ValidationError(
                {"membre": "Ce membre n'appartient pas à la tontine indiquée."}
            )
        return attrs


class TontineSerializer(serializers.ModelSerializer):
    # Alimenté par une annotation SQL côté vue : un COUNT global au lieu d'une
    # requête par tontine (N+1).
    nombre_membres = serializers.IntegerField(read_only=True)

    class Meta:
        model = Tontine
        fields = [
            'id', 'nom', 'description', 'frequence', 'date_debut', 'date_fin',
            'statut', 'createur', 'nombre_membres',
        ]
        read_only_fields = ['createur']

    def validate(self, attrs):
        date_debut = attrs.get('date_debut', getattr(self.instance, 'date_debut', None))
        date_fin = attrs.get('date_fin', getattr(self.instance, 'date_fin', None))
        if date_debut and date_fin and date_fin < date_debut:
            raise serializers.ValidationError(
                {"date_fin": "La date de fin ne peut pas précéder la date de début."}
            )
        return attrs


class TontineDetailSerializer(TontineSerializer):
    """Version détaillée avec membres et tours imbriqués (GET /tontines/{id}/)."""

    membres = MembreTontineSerializer(many=True, read_only=True)
    tours = TourBeneficiaireSerializer(many=True, read_only=True)

    class Meta(TontineSerializer.Meta):
        fields = TontineSerializer.Meta.fields + ['membres', 'tours']
