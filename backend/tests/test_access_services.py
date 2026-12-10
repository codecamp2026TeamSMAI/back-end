from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from django.conf import settings

from access.models import AccessCode
from access.services import CODE_ALPHABET, generate_code
from accounts.models import User
from bookings.models import Reservation
from facilities.models import Facility, School


@pytest.fixture
def reservations(db: None) -> tuple[Reservation, Reservation]:
    user = User.objects.create_user(username="resident", password="secure-password")
    school = School.objects.create(name="Central School", address="1 Main Street")
    facility = Facility.objects.create(
        school=school,
        name="Sports Hall",
        type=Facility.FacilityType.GYM,
        address="2 Main Street",
        lat=Decimal("52.229700"),
        lng=Decimal("21.012200"),
        price_per_hour=Decimal("80.00"),
    )
    start = datetime(2027, 2, 1, 10, tzinfo=timezone.utc)
    first = Reservation.objects.create(
        user=user,
        facility=facility,
        start=start,
        end=start + timedelta(hours=1),
        status=Reservation.Status.EXPIRED,
        price=Decimal("80.00"),
    )
    second = Reservation.objects.create(
        user=user,
        facility=facility,
        start=start + timedelta(hours=1),
        end=start + timedelta(hours=2),
        status=Reservation.Status.EXPIRED,
        price=Decimal("80.00"),
    )
    return first, second


def test_generated_code_has_eight_characters_from_the_allowed_alphabet(
    reservations: tuple[Reservation, Reservation],
) -> None:
    reservation, _ = reservations

    access_code = generate_code(reservation)

    assert len(access_code.code) == 8
    assert set(access_code.code) <= set(CODE_ALPHABET)


def test_generated_code_uses_reservation_validity_window(
    reservations: tuple[Reservation, Reservation],
) -> None:
    reservation, _ = reservations

    access_code = generate_code(reservation)

    assert access_code.valid_from == reservation.start - timedelta(
        minutes=settings.CODE_GRACE_MINUTES
    )
    assert access_code.valid_until == reservation.end
    assert access_code.status == AccessCode.Status.ACTIVE


def test_generate_code_retries_when_code_already_exists(
    reservations: tuple[Reservation, Reservation],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first, second = reservations
    AccessCode.objects.create(
        reservation=first,
        code="ABCDEFGH",
        valid_from=first.start,
        valid_until=first.end,
    )
    generated_characters = iter("ABCDEFGH23456789")
    monkeypatch.setattr(
        "access.services.secrets.choice",
        lambda alphabet: next(generated_characters),
    )

    access_code = generate_code(second)

    assert access_code.code == "23456789"
    assert AccessCode.objects.filter(code=access_code.code).count() == 1
