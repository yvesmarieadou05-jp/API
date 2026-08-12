"""Durcissement des tables de sécurité.

- `sessions.token` (jeton en clair)   -> `sessions.token_hash` (SHA-256)
- `reinitialisation_motdepasse.code`  -> `code_hash` (HMAC-SHA256) + compteur de
  tentatives + date de création

Les lignes existantes sont purgées : un jeton de session et un code de
réinitialisation sont des artefacts éphémères et, surtout, potentiellement
compromis puisqu'ils étaient stockés en clair. Les conserver reviendrait à
prolonger la fenêtre d'exploitation que cette migration ferme. Les utilisateurs
devront se reconnecter et redemander un code — comportement attendu après une
remédiation de ce type.
"""
import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


def purger_artefacts_compromis(apps, schema_editor):
    apps.get_model('securite', 'Session').objects.all().delete()
    apps.get_model('securite', 'ReinitialisationMotdepasse').objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('securite', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(purger_artefacts_compromis, migrations.RunPython.noop),

        # --- Sessions -------------------------------------------------------
        migrations.AlterModelOptions(
            name='session',
            options={'ordering': ['-date_connexion']},
        ),
        migrations.RemoveField(model_name='session', name='token'),
        migrations.AddField(
            model_name='session',
            name='token_hash',
            field=models.CharField(default='', max_length=64, unique=True),
            preserve_default=False,
        ),

        # --- Codes de réinitialisation --------------------------------------
        migrations.AlterModelOptions(
            name='reinitialisationmotdepasse',
            options={'ordering': ['-id']},
        ),
        migrations.RemoveField(model_name='reinitialisationmotdepasse', name='code'),
        migrations.AddField(
            model_name='reinitialisationmotdepasse',
            name='code_hash',
            field=models.CharField(default='', max_length=64),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='reinitialisationmotdepasse',
            name='tentatives',
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='reinitialisationmotdepasse',
            name='date_creation',
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddIndex(
            model_name='reinitialisationmotdepasse',
            index=models.Index(
                fields=['utilisateur', 'utilise', '-id'],
                name='reinit_util_utilise_idx',
            ),
        ),

        # --- Piste d'audit ---------------------------------------------------
        migrations.AlterField(
            model_name='logaudit',
            name='action',
            field=models.CharField(db_index=True, max_length=100),
        ),
        migrations.AddIndex(
            model_name='logaudit',
            index=models.Index(fields=['-date_action', 'action'], name='logaudit_date_action_idx'),
        ),

        # --- Paramètres système ---------------------------------------------
        migrations.AlterModelOptions(
            name='parametresysteme',
            options={'ordering': ['cle']},
        ),
    ]
