"""Écriture de la piste d'audit.

Le modèle `securite.LogAudit` existait mais n'était jamais alimenté : l'API
affichait une table de logs systématiquement vide. Ce helper centralise
l'enregistrement des actions sensibles (authentification, mouvements d'argent,
changements de mot de passe).
"""
import logging

logger = logging.getLogger('folopay.audit')


def adresse_ip_client(request):
    """Extrait l'IP réelle derrière un éventuel proxy de confiance."""
    if request is None:
        return None
    transmis = request.META.get('HTTP_X_FORWARDED_FOR')
    if transmis:
        return transmis.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def journaliser(action, table_concernee, utilisateur=None, request=None,
                ancienne_valeur=None, nouvelle_valeur=None):
    """Enregistre une entrée d'audit sans jamais faire échouer l'appelant.

    Une panne de journalisation ne doit pas annuler une opération métier déjà
    validée ; l'erreur est donc capturée et remontée dans les logs applicatifs.
    """
    from securite.models import LogAudit

    if utilisateur is not None and not getattr(utilisateur, 'is_authenticated', False):
        utilisateur = None

    try:
        return LogAudit.objects.create(
            utilisateur=utilisateur,
            action=action[:100],
            table_concernee=table_concernee[:100],
            ancienne_valeur=None if ancienne_valeur is None else str(ancienne_valeur),
            nouvelle_valeur=None if nouvelle_valeur is None else str(nouvelle_valeur),
            adresse_ip=adresse_ip_client(request),
        )
    except Exception:  # pragma: no cover - défense en profondeur
        logger.exception("Échec d'écriture du log d'audit : %s / %s", action, table_concernee)
        return None
