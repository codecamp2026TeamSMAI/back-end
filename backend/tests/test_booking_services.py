from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.conf import settings
from django.db import connection
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from bookings.models import Reservation
from bookings.services import (
    ClosedDateConflictError,
    ReservationValidationError,
    SchoolBlockConflictError,
    SlotTakenError,
    create_hold,
)
from facilities.models import ClosedDate, Facility, School, SchoolBlock

WARSAW = ZoneInfo("Europe/Warsaw")
UTC = timezone.utc
NOW = datetime(2027, 1, 1, 0, 0, tzinfo=UTC)
START = datetime(2027, 2, 1, 10, 0, tzinfo=WARSAW)


@pytest.fixture
def reservation_context(db: None) -> tuple[User, Facility]:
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
    return user, facility


@pytest.fixture
def fixed_now(monkeypatch: pytest.MonkeyPatch) -> datetime:
    monkeypatch.setattr("bookings.services.timezone.now", lambda: NOW)
    return NOW


def test_create_hold_sets_expiry_and_total_price(
    reservation_context: tuple[User, Facility],
    fixed_now: datetime,
) -> None:
    user, facility = reservation_context

    reservation = create_hold(user, facility, START, START + timedelta(hours=2))

    assert reservation.user_id == user.id
    assert reservation.facility_id == facility.id
    assert reservation.start == START.astimezone(UTC)
    assert reservation.end == (START + timedelta(hours=2)).astimezone(UTC)
    assert reservation.status == Reservation.Status.PENDING
    assert reservation.expires_at == NOW + timedelta(minutes=settings.HOLD_MINUTES)
    assert reservation.price == Decimal("160.00")


@pytest.mark.parametrize(
    ("start", "end", "message"),
    [
        (
            START + timedelta(minutes=30),
            START + timedelta(hours=1),
            "whole-hour",
        ),
        (START, START, "later than start"),
        (NOW, NOW + timedelta(hours=1), "future"),
        (START, START + timedelta(hours=4), "3 hours"),
    ],
)
def test_create_hold_rejects_invalid_times(
    reservation_context: tuple[User, Facility],
    fixed_now: datetime,
    start: datetime,
    end: datetime,
    message: str,
) -> None:
    user, facility = reservation_context

    with pytest.raises(ReservationValidationError, match=message):
        create_hold(user, facility, start, end)


def test_create_hold_rejects_school_block_overlap(
    reservation_context: tuple[User, Facility],
    fixed_now: datetime,
) -> None:
    user, facility = reservation_context
    local_start = START.astimezone(WARSAW)
    SchoolBlock.objects.create(
        facility=facility,
        weekday=local_start.weekday(),
        start_time=local_start.time(),
        end_time=(local_start + timedelta(hours=1)).time(),
    )

    with pytest.raises(SchoolBlockConflictError, match="school booking"):
        create_hold(user, facility, START, START + timedelta(hours=1))


def test_create_hold_rejects_closed_date(
    reservation_context: tuple[User, Facility],
    fixed_now: datetime,
) -> None:
    user, facility = reservation_context
    ClosedDate.objects.create(
        facility=facility,
        date=START.astimezone(WARSAW).date(),
        reason="Public event",
        source=ClosedDate.Source.MOSIR,
    )

    with pytest.raises(ClosedDateConflictError, match="closed"):
        create_hold(user, facility, START, START + timedelta(hours=1))


def test_create_hold_expires_stale_holds_before_inserting(
    reservation_context: tuple[User, Facility],
    fixed_now: datetime,
) -> None:
    user, facility = reservation_context
    stale = Reservation.objects.create(
        user=user,
        facility=facility,
        start=START,
        end=START + timedelta(hours=1),
        status=Reservation.Status.PENDING,
        expires_at=NOW - timedelta(seconds=1),
        price=Decimal("80.00"),
    )

    reservation = create_hold(user, facility, START, START + timedelta(hours=1))

    stale.refresh_from_db()
    assert stale.status == Reservation.Status.EXPIRED
    assert reservation.status == Reservation.Status.PENDING


@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="Overlapping reservations are enforced by PostgreSQL exclusion constraints.",
)
def test_create_hold_rejects_overlapping_paid_reservation(
    reservation_context: tuple[User, Facility],
    fixed_now: datetime,
) -> None:
    user, facility = reservation_context
    Reservation.objects.create(
        user=user,
        facility=facility,
        start=START,
        end=START + timedelta(hours=1),
        status=Reservation.Status.PAID,
        price=Decimal("80.00"),
    )

    with pytest.raises(SlotTakenError):
        create_hold(user, facility, START, START + timedelta(hours=1))


def test_resident_can_create_reservation(
    reservation_context: tuple[User, Facility],
    fixed_now: datetime,
) -> None:
    user, facility = reservation_context
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.post(
        reverse("reservation-create"),
        {
            "facility_id": facility.id,
            "start": START.isoformat(),
            "end": (START + timedelta(hours=1)).isoformat(),
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.json()["facility"] == facility.id
    assert response.json()["status"] == Reservation.Status.PENDING


def test_create_reservation_endpoint_maps_validation_and_conflict_statuses(
    reservation_context: tuple[User, Facility],
    fixed_now: datetime,
) -> None:
    user, facility = reservation_context
    client = APIClient()
    client.force_authenticate(user=user)
    url = reverse("reservation-create")
    payload = {
        "facility_id": facility.id,
        "start": (START + timedelta(minutes=30)).isoformat(),
        "end": (START + timedelta(hours=1)).isoformat(),
    }

    invalid_response = client.post(url, payload, format="json")

    assert invalid_response.status_code == 400

    ClosedDate.objects.create(
        facility=facility,
        date=START.astimezone(WARSAW).date(),
        reason="Public event",
        source=ClosedDate.Source.MOSIR,
    )
    payload["start"] = START.isoformat()

    conflict_response = client.post(url, payload, format="json")

    assert conflict_response.status_code == 409


def test_non_resident_cannot_create_reservation(
    reservation_context: tuple[User, Facility],
) -> None:
    _, facility = reservation_context
    admin = User.objects.create_user(
        username="school-admin",
        password="secure-password",
        role=User.Role.SCHOOL_ADMIN,
    )
    client = APIClient()
    client.force_authenticate(user=admin)

    response = client.post(
        reverse("reservation-create"),
        {
            "facility_id": facility.id,
            "start": START.isoformat(),
            "end": (START + timedelta(hours=1)).isoformat(),
        },
        format="json",
    )

    assert response.status_code == 403
