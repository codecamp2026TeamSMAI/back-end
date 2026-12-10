import secrets
from datetime import timedelta
from typing import Literal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from access.models import AccessCode, AccessEvent, Alert
from bookings.models import Reservation
from facilities.models import Facility

CODE_LENGTH = 8
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
MAX_CODE_ATTEMPTS = 10
ALERT_THRESHOLD = 5
ALERT_WINDOW_MINUTES = 10

AccessResult = Literal["granted", "denied"]
AccessReason = Literal[
    "ok",
    "unknown_code",
    "wrong_facility",
    "not_yet_valid",
    "expired",
    "revoked",
    "reservation_not_paid",
]


class CodeGenerationError(Exception):
    pass


def generate_code(reservation: Reservation) -> AccessCode:
    valid_from = reservation.start - timedelta(minutes=settings.CODE_GRACE_MINUTES)

    for _ in range(MAX_CODE_ATTEMPTS):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if AccessCode.objects.filter(code=code).exists():
            continue

        try:
            with transaction.atomic():
                return AccessCode.objects.create(
                    reservation=reservation,
                    code=code,
                    valid_from=valid_from,
                    valid_until=reservation.end,
                    status=AccessCode.Status.ACTIVE,
                )
        except IntegrityError:
            if AccessCode.objects.filter(code=code).exists():
                continue
            raise

    raise CodeGenerationError("Unable to generate a unique access code.")


def attempt_open(
    facility: Facility,
    code_str: str,
    ip: str | None,
) -> tuple[AccessResult, AccessReason]:
    normalized_code = code_str.strip().upper()
    access_code = (
        AccessCode.objects.select_related("reservation")
        .filter(code=normalized_code)
        .first()
    )

    reason: AccessReason
    if access_code is None:
        reason = "unknown_code"
    elif access_code.reservation.facility_id != facility.pk:
        reason = "wrong_facility"
    elif access_code.status == AccessCode.Status.REVOKED:
        reason = "revoked"
    elif access_code.reservation.status != Reservation.Status.PAID:
        reason = "reservation_not_paid"
    elif access_code.status == AccessCode.Status.EXPIRED:
        reason = "expired"
    else:
        now = timezone.now()
        if now < access_code.valid_from:
            reason = "not_yet_valid"
        elif now >= access_code.valid_until:
            reason = "expired"
        else:
            reason = "ok"

    result: AccessResult = "granted" if reason == "ok" else "denied"
    with transaction.atomic():
        locked_facility = Facility.objects.select_for_update().get(pk=facility.pk)
        event = AccessEvent.objects.create(
            facility=locked_facility,
            code_entered=normalized_code,
            result=result,
            reason=reason,
            ip=ip,
        )
        if result == AccessEvent.Result.DENIED and reason == "unknown_code":
            window_start = event.timestamp - timedelta(minutes=ALERT_WINDOW_MINUTES)
            denied_count = AccessEvent.objects.filter(
                facility=locked_facility,
                result=AccessEvent.Result.DENIED,
                timestamp__gte=window_start,
                timestamp__lte=event.timestamp,
            ).count()
            unresolved_alert_exists = Alert.objects.filter(
                facility=locked_facility,
                type=Alert.Type.WRONG_ATTEMPTS,
                resolved=False,
            ).exists()
            if denied_count >= ALERT_THRESHOLD and not unresolved_alert_exists:
                Alert.objects.create(
                    facility=locked_facility,
                    type=Alert.Type.WRONG_ATTEMPTS,
                    message=(
                        f"{denied_count} denied access attempts in the last "
                        f"{ALERT_WINDOW_MINUTES} minutes."
                    ),
                )
    return result, reason
