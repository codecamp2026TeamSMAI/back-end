import django.contrib.postgres.constraints
import django.contrib.postgres.fields.ranges
import django.contrib.postgres.operations
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models import F, Func, Q


def require_empty_legacy_reservations(apps, schema_editor):
    reservation_model = apps.get_model("bookings", "Reservation")
    if reservation_model.objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError(
            "Existing reservations need user and price values before this migration."
        )


class Migration(migrations.Migration):
    dependencies = [
        ("bookings", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        django.contrib.postgres.operations.BtreeGistExtension(),
        migrations.RunPython(
            require_empty_legacy_reservations,
            migrations.RunPython.noop,
        ),
        migrations.RenameField(
            model_name="reservation",
            old_name="starts_at",
            new_name="start",
        ),
        migrations.RenameField(
            model_name="reservation",
            old_name="ends_at",
            new_name="end",
        ),
        migrations.AddField(
            model_name="reservation",
            name="user",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="reservations",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="reservation",
            name="price",
            field=models.DecimalField(decimal_places=2, max_digits=10),
        ),
        migrations.AddField(
            model_name="reservation",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True),
        ),
        migrations.AlterField(
            model_name="reservation",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("paid", "Paid"),
                    ("expired", "Expired"),
                    ("cancelled", "Cancelled"),
                ],
                default="pending",
                max_length=9,
            ),
        ),
        migrations.AddConstraint(
            model_name="reservation",
            constraint=models.CheckConstraint(
                condition=Q(("end__gt", F("start"))),
                name="reservation_end_after_start",
            ),
        ),
        migrations.AddIndex(
            model_name="reservation",
            index=models.Index(
                fields=["facility", "start", "end"],
                name="res_facility_start_end_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="reservation",
            constraint=django.contrib.postgres.constraints.ExclusionConstraint(
                expressions=[
                    ("facility", "="),
                    (
                        Func(
                            F("start"),
                            F("end"),
                            function="TSTZRANGE",
                            output_field=django.contrib.postgres.fields.ranges.DateTimeRangeField(),
                        ),
                        "&&",
                    ),
                ],
                name="reservation_active_time_excl",
                condition=Q(("status__in", ("pending", "paid"))),
            ),
        ),
    ]
