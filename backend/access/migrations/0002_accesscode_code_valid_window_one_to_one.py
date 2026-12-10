import django.db.models.deletion
from django.db import migrations, models


def require_empty_legacy_codes(apps, schema_editor):
    access_code_model = apps.get_model("access", "AccessCode")
    if access_code_model.objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError(
            "Existing access codes need code and validity values before this migration."
        )


class Migration(migrations.Migration):
    dependencies = [
        ("access", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            require_empty_legacy_codes,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="accesscode",
            name="reservation",
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="access_code",
                to="bookings.reservation",
            ),
        ),
        migrations.AddField(
            model_name="accesscode",
            name="code",
            field=models.CharField(db_index=True, max_length=8, unique=True),
        ),
        migrations.AddField(
            model_name="accesscode",
            name="valid_from",
            field=models.DateTimeField(),
        ),
        migrations.AddField(
            model_name="accesscode",
            name="valid_until",
            field=models.DateTimeField(),
        ),
        migrations.AlterField(
            model_name="accesscode",
            name="status",
            field=models.CharField(
                choices=[
                    ("active", "Active"),
                    ("revoked", "Revoked"),
                    ("expired", "Expired"),
                ],
                default="active",
                max_length=7,
            ),
        ),
    ]
