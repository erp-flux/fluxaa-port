"""Mark the form entries kept by the versions 1.8 and 1.9 (v1.10).

Those versions kept, with a draft and with a filed edition, every value of the page — what the person typed and a
copy of what the registry had filled. Once the registry had moved on (a berth assigned, a reading added), the copy
was shown and printed as a correction made by the issuer. Since 1.10 an entry keeps only what the person changed.
Nothing tells, in an entry of the earlier versions, a correction from a copy: they are marked here, and where the
registry speaks they restart from it (``fill.EARLIER``); the page says how many places that concerns, and the first
save by the person turns the page. The filed documents are not touched: they stay as they were signed."""
from django.db import migrations

EARLIER = "#earlier"


def mark(apps, schema_editor):
    FormEntry = apps.get_model("registry", "FormEntry")
    for entry in FormEntry.objects.exclude(values={}).iterator():
        if isinstance(entry.values, dict) and entry.values.get(EARLIER) != "1":
            FormEntry.objects.filter(pk=entry.pk).update(values={**entry.values, EARLIER: "1"})  # the date of the draft stays its own


def unmark(apps, schema_editor):
    FormEntry = apps.get_model("registry", "FormEntry")
    for entry in FormEntry.objects.exclude(values={}).iterator():
        if isinstance(entry.values, dict) and EARLIER in entry.values:
            FormEntry.objects.filter(pk=entry.pk).update(values={k: v for k, v in entry.values.items() if k != EARLIER})


class Migration(migrations.Migration):

    dependencies = [
        ("registry", "0026_v110_forms_made_ones_own"),
    ]

    operations = [
        migrations.RunPython(mark, unmark),
    ]
