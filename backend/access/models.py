from django.db import models


class AccessCode(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        REVOKED = "revoked", "Revoked"
        EXPIRED = "expired", "Expired"

    reservation = models.OneToOneField(
        "bookings.Reservation",
        on_delete=models.CASCADE,
        related_name="access_code",
    )
    code = models.CharField(max_length=8, unique=True, db_index=True)
    valid_from = models.DateTimeField()
    valid_until = models.DateTimeField()
    status = models.CharField(
        max_length=7,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
