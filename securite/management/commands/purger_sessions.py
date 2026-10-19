"""Supprime les sessions expirées (une ligne est créée à chaque connexion).

À planifier une fois par jour :
    python manage.py purger_sessions
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from securite.models import Session


class Command(BaseCommand):
    help = "Supprime les sessions dont la date d'expiration est dépassée."

    def handle(self, *args, **options):
        supprimees, _ = Session.objects.filter(date_expiration__lte=timezone.now()).delete()
        self.stdout.write(f"{supprimees} session(s) expirée(s) supprimée(s).")
