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


class AccessEvent(models.Model):
    class Result(models.TextChoices):
        GRANTED = "granted", "Granted"
        DENIED = "denied", "Denied"

    class Reason(models.TextChoices):
        OK = "ok", "OK"
        UNKNOWN_CODE = "unknown_code", "Unknown code"
        WRONG_FACILITY = "wrong_facility", "Wrong facility"
        NOT_YET_VALID = "not_yet_valid", "Not yet valid"
        EXPIRED = "expired", "Expired"
        REVOKED = "revoked", "Revoked"
        RESERVATION_NOT_PAID = "reservation_not_paid", "Reservation not paid"

    facility = models.ForeignKey(
        "facilities.Facility",
        on_delete=models.CASCADE,
        related_name="access_events",
    )
    code_entered = models.CharField(max_length=255)
    result = models.CharField(max_length=7, choices=Result.choices)
    reason = models.CharField(max_length=32, choices=Reason.choices)
    timestamp = models.DateTimeField(auto_now_add=True)
    ip = models.GenericIPAddressField(null=True, blank=True)


class Alert(models.Model):
    class Type(models.TextChoices):
        WRONG_ATTEMPTS = "wrong_attempts", "Wrong attempts"

    facility = models.ForeignKey(
        "facilities.Facility",
        on_delete=models.CASCADE,
        related_name="alerts",
    )
    type = models.CharField(max_length=32, choices=Type.choices)
    message = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved = models.BooleanField(default=False)
