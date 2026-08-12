"""Champs et mixins de sérialisation partagés."""
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .validators import normaliser_telephone


class MotDePasseField(serializers.CharField):
    """Champ mot de passe soumis aux validateurs Django (longueur, robustesse).

    Le code d'origine se contentait de `min_length=6`, ce qui laissait passer
    « 123456 » — refusé désormais par `CommonPasswordValidator` et
    `NumericPasswordValidator`.
    """

    def __init__(self, **kwargs):
        kwargs.setdefault('write_only', True)
        kwargs.setdefault('style', {'input_type': 'password'})
        kwargs.setdefault('trim_whitespace', False)
        super().__init__(**kwargs)

    def run_validation(self, data=serializers.empty):
        valeur = super().run_validation(data)
        try:
            validate_password(valeur, user=self.parent.instance if self.parent else None)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return valeur


class TelephoneField(serializers.CharField):
    """Champ téléphone normalisé puis validé au format E.164 souple."""

    def to_internal_value(self, data):
        valeur = super().to_internal_value(data)
        try:
            return normaliser_telephone(valeur)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
