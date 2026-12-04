from decimal import Decimal
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from .models import Cotisation, Paiement, Penalite

MONTANT_MIN = Decimal('0.01')


class PaiementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Paiement
        fields = [
            'id', 'cotisation', 'montant', 'reference_transaction',
            'fournisseur_paiement', 'date_paiement', 'statut',
        ]
        # `statut` et `reference_transaction` sont désormais imposés par le
        # serveur. Auparavant, le client envoyait `statut: "succes"` et la
        # cotisation passait à « payée » sans qu'aucun encaissement réel n'ait
        # eu lieu.
        read_only_fields = ['date_paiement', 'statut', 'reference_transaction', 'cotisation']

    def validate_montant(self, value):
        if value < MONTANT_MIN:
            raise serializers.ValidationError("Le montant doit être strictement positif.")
        return value


class EnregistrementPaiementSerializer(serializers.Serializer):
    """Entrée de l'action `enregistrer-paiement` : ce que le client a le droit de fournir."""

    montant = serializers.DecimalField(max_digits=15, decimal_places=2, min_value=MONTANT_MIN)
    fournisseur_paiement = serializers.CharField(max_length=100, required=False, allow_blank=True)
    reference_transaction = serializers.CharField(max_length=100, required=False, allow_blank=True)

    def validate_reference_transaction(self, value):
        if value and Paiement.objects.filter(reference_transaction=value).exists():
            # Rejeu d'une référence déjà encaissée : signal typique de double
            # soumission ou de tentative de fraude.
            raise serializers.ValidationError("Cette référence de transaction existe déjà.")
        return value or None


class CotisationSerializer(serializers.ModelSerializer):
    paiements = PaiementSerializer(many=True, read_only=True)
    membre_nom = serializers.SerializerMethodField()
    montant_regle = serializers.SerializerMethodField()

    class Meta:
        model = Cotisation
        fields = [
            'id', 'membre', 'membre_nom', 'montant', 'date_echeance',
            'statut', 'montant_regle', 'paiements',
        ]
        # Le statut découle des paiements encaissés, il ne se déclare pas.
        read_only_fields = ['statut']

    @extend_schema_field(serializers.CharField())
    def get_membre_nom(self, obj) -> str:
        u = obj.membre.utilisateur
        return f"{u.prenom} {u.nom}"

    @extend_schema_field(serializers.CharField())
    def get_montant_regle(self, obj) -> str:
        annote = getattr(obj, 'montant_regle_annote', None)
        return str(annote if annote is not None else obj.total_regle)

    def validate_montant(self, value):
        if value < MONTANT_MIN:
            raise serializers.ValidationError("Le montant doit être strictement positif.")
        # Baisser le montant sous l'encaissé fabriquait un trop-perçu invisible et
        # une cotisation « en attente » pourtant intégralement réglée.
        if self.instance is not None and value < self.instance.total_regle:
            raise serializers.ValidationError(
                "Le montant ne peut pas être inférieur au total déjà encaissé."
            )
        return value


class PenaliteSerializer(serializers.ModelSerializer):
    membre_nom = serializers.SerializerMethodField()

    class Meta:
        model = Penalite
        fields = ['id', 'membre', 'membre_nom', 'montant', 'motif', 'date_penalite']
        read_only_fields = ['date_penalite']

    @extend_schema_field(serializers.CharField())
    def get_membre_nom(self, obj) -> str:
        u = obj.membre.utilisateur
        return f"{u.prenom} {u.nom}"

    def validate_montant(self, value):
        if value < MONTANT_MIN:
            raise serializers.ValidationError("Le montant doit être strictement positif.")
        return value
