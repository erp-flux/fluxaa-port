"""1.9 — the reference text of a kind of activity in English too: an English reader found the French one ("au moins
tous les trois mois"). The kinds a port already has receive the English text of the catalogue when their reference
is still the catalogue's; a reference the port rewrote is left as written, for every reader."""

from django.db import migrations, models


def english_references(apps, schema_editor):
    from apps.safety import catalog

    ActivityType = apps.get_model("safety", "ActivityType")
    french = {row[0]: row[5] for row in catalog.ACTIVITY_TYPES}
    for kind in ActivityType.objects.filter(reference_en=""):
        text = catalog.REFERENCE_EN.get(kind.code)
        if text and kind.reference == french.get(kind.code):
            kind.reference_en = text
            kind.save(update_fields=["reference_en"])


def nothing(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("safety", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="activitytype",
            name="reference_en",
            field=models.CharField(
                blank=True,
                help_text="Empty: the text above is shown to every reader.",
                max_length=300,
                verbose_name="reference text (English)",
            ),
        ),
        migrations.RunPython(english_references, nothing),
    ]
