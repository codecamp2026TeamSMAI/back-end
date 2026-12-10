import secrets
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction

from access.models import AccessCode
from bookings.models import Reservation

CODE_LENGTH = 8
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
MAX_CODE_ATTEMPTS = 10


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
