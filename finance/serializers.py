from rest_framework import serializers
from .models import Cotisation, Paiement, Penalite


class PaiementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Paiement
        fields = [
            'id', 'cotisation', 'montant', 'reference_transaction',
            'fournisseur_paiement', 'date_paiement', 'statut'
        ]
        read_only_fields = ['date_paiement']


class CotisationSerializer(serializers.ModelSerializer):
    paiements = PaiementSerializer(many=True, read_only=True)
    membre_nom = serializers.SerializerMethodField()

    class Meta:
        model = Cotisation
        fields = ['id', 'membre', 'membre_nom', 'montant', 'date_echeance', 'statut', 'paiements']

    def get_membre_nom(self, obj):
        u = obj.membre.utilisateur
        return f"{u.prenom} {u.nom}"


class PenaliteSerializer(serializers.ModelSerializer):
    membre_nom = serializers.SerializerMethodField()

    class Meta:
        model = Penalite
        fields = ['id', 'membre', 'membre_nom', 'montant', 'motif', 'date_penalite']
        read_only_fields = ['date_penalite']

    def get_membre_nom(self, obj):
        u = obj.membre.utilisateur
        return f"{u.prenom} {u.nom}"
