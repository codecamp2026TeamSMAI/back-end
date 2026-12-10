from datetime import datetime, timezone
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction

from accounts.models import User
from bookings.models import Reservation
from facilities.models import Facility, School


@pytest.fixture
def reservation_context(db: None) -> tuple[User, Facility]:
    user = User.objects.create_user(username="booker", password="secure-password")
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
    return user, facility


def test_reservation_end_must_be_after_start(
    reservation_context: tuple[User, Facility],
) -> None:
    user, facility = reservation_context
    start = datetime(2027, 2, 1, 9, tzinfo=timezone.utc)
    reservation = Reservation(
        user=user,
        facility=facility,
        start=start,
        end=start,
        status=Reservation.Status.CANCELLED,
        price=Decimal("80.00"),
    )

    with pytest.raises(ValidationError):
        reservation.full_clean()


@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="PostgreSQL exclusion constraints require PostgreSQL.",
)
def test_overlapping_paid_reservations_raise_integrity_error(
    reservation_context: tuple[User, Facility],
) -> None:
    user, facility = reservation_context
    start = datetime(2027, 2, 1, 9, tzinfo=timezone.utc)
    Reservation.objects.create(
        user=user,
        facility=facility,
        start=start,
        end=datetime(2027, 2, 1, 10, tzinfo=timezone.utc),
        status=Reservation.Status.PAID,
        price=Decimal("80.00"),
    )

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Reservation.objects.create(
                user=user,
                facility=facility,
                start=datetime(2027, 2, 1, 9, 30, tzinfo=timezone.utc),
                end=datetime(2027, 2, 1, 10, 30, tzinfo=timezone.utc),
                status=Reservation.Status.PAID,
                price=Decimal("80.00"),
            )
