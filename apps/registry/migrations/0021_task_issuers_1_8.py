"""v1.8 — a task whose role could not provide its own document: the owner provides the STS file (POAC mandate), the
harbour master the emergency unberthing plan of a double banking. Added to the document types already installed; what
a port has set up otherwise is left as it is."""
from django.db import migrations

ADD = {"STS_DOC": "COM", "DOUBLE_BANKING_DOC": "CAP"}


def forwards(apps, schema_editor):
    DocumentType = apps.get_model("registry", "DocumentType")
    for code, role in ADD.items():
        for dtype in DocumentType.objects.filter(code=code):
            roles = list(dtype.issuer_roles or [])
            if roles and role not in roles:
                dtype.issuer_roles = roles + [role]
                dtype.save(update_fields=["issuer_roles"])


class Migration(migrations.Migration):
    dependencies = [("registry", "0020_form_entries_1_8")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
