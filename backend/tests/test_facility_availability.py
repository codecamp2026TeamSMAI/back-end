from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import User
from bookings.models import Reservation
from facilities.models import ClosedDate, Facility, School, SchoolBlock
from facilities.services import AvailabilitySlot, get_availability

WARSAW = ZoneInfo("Europe/Warsaw")
UTC = timezone.utc
TARGET_DATE = date(2027, 2, 1)
FIXED_NOW = datetime(2027, 2, 1, 0, 0, tzinfo=UTC)


@pytest.fixture
def facility(db: None) -> Facility:
    school = School.objects.create(name="Central School", address="1 Main Street")
    return Facility.objects.create(
        school=school,
        name="Sports Hall",
        type=Facility.FacilityType.GYM,
        address="2 Main Street",
        lat=Decimal("52.229700"),
        lng=Decimal("21.012200"),
        price_per_hour=Decimal("80.00"),
    )


@pytest.fixture
def reservation_user(db: None) -> User:
    return User.objects.create_user(
        username="resident",
        password="secure-password",
    )


@pytest.fixture
def fixed_now(monkeypatch: pytest.MonkeyPatch) -> datetime:
    monkeypatch.setattr("facilities.services.django_timezone.now", lambda: FIXED_NOW)
    return FIXED_NOW


def _slot_at_local_hour(
    slots: list[AvailabilitySlot],
    hour: int,
) -> AvailabilitySlot:
    return next(slot for slot in slots if slot["start"].astimezone(WARSAW).hour == hour)


def _local_datetime(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=WARSAW)


def test_availability_defaults_to_fifteen_free_slots(
    facility: Facility,
    fixed_now: datetime,
) -> None:
    slots = get_availability(facility, TARGET_DATE)

    assert len(slots) == 15
    assert all(slot["state"] == "free" for slot in slots)
    assert slots[0]["start"] == datetime(2027, 2, 1, 6, tzinfo=UTC)
    assert slots[0]["end"] == datetime(2027, 2, 1, 7, tzinfo=UTC)


def test_school_block_marks_all_overlapping_local_slots(
    facility: Facility,
    fixed_now: datetime,
) -> None:
    SchoolBlock.objects.create(
        facility=facility,
        weekday=TARGET_DATE.weekday(),
        start_time=time(9, 30),
        end_time=time(10, 30),
    )

    slots = get_availability(facility, TARGET_DATE)

    assert _slot_at_local_hour(slots, 9)["state"] == "school"
    assert _slot_at_local_hour(slots, 10)["state"] == "school"
    assert _slot_at_local_hour(slots, 11)["state"] == "free"


def test_closed_date_marks_all_slots_closed(
    facility: Facility,
    fixed_now: datetime,
) -> None:
    ClosedDate.objects.create(
        facility=facility,
        date=TARGET_DATE,
        reason="School event",
        source=ClosedDate.Source.SCHOOL,
    )

    slots = get_availability(facility, TARGET_DATE)

    assert all(slot["state"] == "closed" for slot in slots)


def test_paid_reservation_marks_overlapping_slots_booked(
    facility: Facility,
    reservation_user: User,
    fixed_now: datetime,
) -> None:
    Reservation.objects.create(
        user=reservation_user,
        facility=facility,
        start=_local_datetime(TARGET_DATE, 9, 30),
        end=_local_datetime(TARGET_DATE, 10, 30),
        status=Reservation.Status.PAID,
        price=Decimal("80.00"),
    )

    slots = get_availability(facility, TARGET_DATE)

    assert _slot_at_local_hour(slots, 9)["state"] == "booked"
    assert _slot_at_local_hour(slots, 10)["state"] == "booked"
    assert _slot_at_local_hour(slots, 11)["state"] == "free"


def test_unexpired_pending_reservation_marks_overlapping_slots_pending(
    facility: Facility,
    reservation_user: User,
    fixed_now: datetime,
) -> None:
    Reservation.objects.create(
        user=reservation_user,
        facility=facility,
        start=_local_datetime(TARGET_DATE, 9),
        end=_local_datetime(TARGET_DATE, 10),
        status=Reservation.Status.PENDING,
        expires_at=fixed_now + timedelta(minutes=1),
        price=Decimal("80.00"),
    )

    slots = get_availability(facility, TARGET_DATE)

    assert _slot_at_local_hour(slots, 9)["state"] == "pending"


def test_expired_pending_reservation_does_not_block_a_slot(
    facility: Facility,
    reservation_user: User,
    fixed_now: datetime,
) -> None:
    Reservation.objects.create(
        user=reservation_user,
        facility=facility,
        start=_local_datetime(TARGET_DATE, 9),
        end=_local_datetime(TARGET_DATE, 10),
        status=Reservation.Status.PENDING,
        expires_at=fixed_now,
        price=Decimal("80.00"),
    )

    slots = get_availability(facility, TARGET_DATE)

    assert _slot_at_local_hour(slots, 9)["state"] == "free"


def test_closed_state_takes_precedence_over_school_and_reservations(
    facility: Facility,
    reservation_user: User,
    fixed_now: datetime,
) -> None:
    SchoolBlock.objects.create(
        facility=facility,
        weekday=TARGET_DATE.weekday(),
        start_time=time(9),
        end_time=time(10),
    )
    ClosedDate.objects.create(
        facility=facility,
        date=TARGET_DATE,
        reason="Full closure",
        source=ClosedDate.Source.MOSIR,
    )
    Reservation.objects.create(
        user=reservation_user,
        facility=facility,
        start=_local_datetime(TARGET_DATE, 9),
        end=_local_datetime(TARGET_DATE, 10),
        status=Reservation.Status.PAID,
        price=Decimal("80.00"),
    )

    slots = get_availability(facility, TARGET_DATE)

    assert _slot_at_local_hour(slots, 9)["state"] == "closed"


def test_availability_uses_three_queries(
    facility: Facility,
    fixed_now: datetime,
) -> None:
    with CaptureQueriesContext(connection) as queries:
        get_availability(facility, TARGET_DATE)

    assert len(queries) == 3


def test_dst_sunday_slots_use_warsaw_daylight_time(
    facility: Facility,
    fixed_now: datetime,
) -> None:
    dst_sunday = date(2027, 3, 28)

    slots = get_availability(facility, dst_sunday)

    assert len(slots) == 15
    assert slots[0]["start"] == datetime(2027, 3, 28, 5, tzinfo=UTC)
    assert slots[0]["end"] == datetime(2027, 3, 28, 6, tzinfo=UTC)
    assert slots[-1]["start"] == datetime(2027, 3, 28, 19, tzinfo=UTC)
    assert slots[-1]["end"] == datetime(2027, 3, 28, 20, tzinfo=UTC)
