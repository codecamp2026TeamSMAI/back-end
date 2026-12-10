import secrets
from datetime import timedelta
from typing import Literal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from access.models import AccessCode, AccessEvent
from bookings.models import Reservation
from facilities.models import Facility

CODE_LENGTH = 8
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
MAX_CODE_ATTEMPTS = 10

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
    AccessEvent.objects.create(
        facility=facility,
        code_entered=normalized_code,
        result=result,
        reason=reason,
        ip=ip,
    )
    return result, reason
