from django.db import models


class AccessCode(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        REVOKED = "revoked", "Revoked"

    reservation = models.ForeignKey(
        "bookings.Reservation",
        on_delete=models.CASCADE,
        related_name="access_codes",
    )
    status = models.CharField(
        max_length=7,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
