"""Repair columns from 0003 when the migration was recorded prematurely.

Some deployments recorded 0003_dos_1_7 in django_migrations before the
schema change was actually applied.  Keep this migration idempotent so it is
safe on both affected and healthy databases.
"""

from django.db import migrations


def repair_secure_item_columns(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return

    columns = {
        "closed_at": "timestamp with time zone",
        "signed_facility_at": "timestamp with time zone",
        "signed_facility_by": "varchar(200) NOT NULL DEFAULT ''",
        "signed_ship_at": "timestamp with time zone",
        "signed_ship_by": "varchar(200) NOT NULL DEFAULT ''",
        "valid_from": "timestamp with time zone",
        "valid_until": "timestamp with time zone",
    }
    with schema_editor.connection.cursor() as cursor:
        for name, definition in columns.items():
            cursor.execute(
                f'ALTER TABLE "secure_secureitem" ADD COLUMN IF NOT EXISTS "{name}" {definition}'
            )


class Migration(migrations.Migration):
    dependencies = [("secure", "0003_dos_1_7")]

    operations = [migrations.RunPython(repair_secure_item_columns, migrations.RunPython.noop)]
