"""Shorten eleven task titles that carried an explanation (v1.13).

The rule itself (hold point, deadline, closed list of causes) is applied by the platform: the title only says what is
to be done. Only a title still worded exactly as delivered is changed, so a port's own wording stays; the calls that
are over keep the titles they were worked with, and nothing is written in the journal."""
from django.db import migrations

# French title kept, French explanation dropped, English title kept, English explanation dropped
TITLES = [
    ("Fournir les certificats statutaires et d'assurance", " — validité contrôlée à la date de départ prévue",
     "Provide statutory and insurance certificates", " — validity checked against the planned departure date"),
    ("Décider l'acceptation du navire, avec durée de validité et conditions", " — motif de refus en N3",
     "Decide vessel acceptance, with validity and conditions", " — refusal reason is N3"),
    ("Enregistrer la preuve de dépôt des formulaires FAL au guichet unique", " — le dépôt lui-même reste hors plateforme",
     "Record proof of filing of the FAL forms with the single window", " — the filing itself stays outside the platform"),
    ("Enregistrer l'arrivée à la limite du port", " — corroboration AIS",
     "Record arrival at the port limit", " — AIS corroboration"),
    ("Remettre la NOR aux destinataires désignés par la charte-partie", " — visibilité N1",
     "Tender the NOR to the recipients named in the charter party", " — N1 visibility"),
    ("Clôturer l'escale", " — refusé si contestation ouverte non tracée",
     "Close the call", " — refused while a dispute is open"),
    ("Déclarer chaque interruption : début, fin et cause", " en liste fermée",
     "Declare every interruption: start, end and cause", " from the closed list"),
    ("Émettre le connaissement", " — verrou : impossible sans la tâche 2.16 et sans accord sur la quantité",
     "Issue the bill of lading", " — lock: impossible without task 2.16 and an agreed quantity"),
    ("Notifier l'opération à l'État côtier", " — 48 heures",
     "Notify the coastal State of the operation", " — 48 hours"),
    ("Autoriser le nettoyage ou le dégazage à quai", " — interdit par défaut",
     "Authorize cleaning or gas-freeing alongside", " — forbidden by default"),
    ("Publier les seuils météo spécifiques à la configuration", " — plus restrictifs qu'en configuration simple",
     "Publish the configuration-specific weather limits", " — stricter than single berthing"),
]
OVER = ["CLOSED", "ARCHIVED", "REJECTED", "CANCELLED", "EXPIRED"]


def shorten(apps, schema_editor):
    lines = apps.get_model("registry", "TemplateTask").objects
    tasks = apps.get_model("registry", "Task").objects.exclude(call__status__in=OVER)
    for fr, fr_more, en, en_more in TITLES:
        for rows in (lines, tasks):
            rows.filter(title_fr=fr + fr_more).update(title_fr=fr)
            rows.filter(title_en=en + en_more).update(title_en=en)


class Migration(migrations.Migration):

    dependencies = [
        ("registry", "0027_form_entries_before_1_10"),
    ]

    operations = [
        migrations.RunPython(shorten, migrations.RunPython.noop),  # the shorter wording is valid either way
    ]
