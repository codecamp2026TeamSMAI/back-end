from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command

from access.models import AccessCode
from accounts.models import User
from bookings.models import Reservation
from bookings.services import expire_stale_holds
from facilities.models import Facility, School

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def hold_reservations(db: None) -> tuple[Reservation, Reservation]:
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
    stale = Reservation.objects.create(
        user=user,
        facility=facility,
        start=NOW + timedelta(days=1),
        end=NOW + timedelta(days=1, hours=1),
        status=Reservation.Status.PENDING,
        expires_at=NOW - timedelta(seconds=1),
        price=Decimal("80.00"),
    )
    fresh = Reservation.objects.create(
        user=user,
        facility=facility,
        start=NOW + timedelta(days=1, hours=1),
        end=NOW + timedelta(days=1, hours=2),
        status=Reservation.Status.PENDING,
        expires_at=NOW + timedelta(seconds=1),
        price=Decimal("80.00"),
    )
    AccessCode.objects.create(
        reservation=stale,
        code="STALEABC",
        valid_from=stale.start - timedelta(minutes=10),
        valid_until=stale.end,
        status=AccessCode.Status.ACTIVE,
    )
    AccessCode.objects.create(
        reservation=fresh,
        code="FRESHABC",
        valid_from=fresh.start - timedelta(minutes=10),
        valid_until=fresh.end,
        status=AccessCode.Status.ACTIVE,
    )
    return stale, fresh


def test_expire_stale_holds_expires_reservations_and_revokes_codes(
    hold_reservations: tuple[Reservation, Reservation],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stale, fresh = hold_reservations
    monkeypatch.setattr("bookings.services.timezone.now", lambda: NOW)

    expired_count = expire_stale_holds()

    stale.refresh_from_db()
    fresh.refresh_from_db()
    stale_code = AccessCode.objects.get(reservation=stale)
    fresh_code = AccessCode.objects.get(reservation=fresh)
    assert expired_count == 1
    assert stale.status == Reservation.Status.EXPIRED
    assert fresh.status == Reservation.Status.PENDING
    assert stale_code.status == AccessCode.Status.REVOKED
    assert fresh_code.status == AccessCode.Status.ACTIVE


def test_expire_stale_holds_returns_zero_when_no_holds_are_stale(
    hold_reservations: tuple[Reservation, Reservation],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stale, fresh = hold_reservations
    Reservation.objects.filter(pk__in=(stale.pk, fresh.pk)).update(
        expires_at=NOW + timedelta(hours=1)
    )
    monkeypatch.setattr("bookings.services.timezone.now", lambda: NOW)

    assert expire_stale_holds() == 0


def test_expire_holds_command_prints_count(monkeypatch: pytest.MonkeyPatch) -> None:
    output = StringIO()
    monkeypatch.setattr(
        "bookings.management.commands.expire_holds.expire_stale_holds",
        lambda: 3,
    )

    call_command("expire_holds", stdout=output)

    assert output.getvalue().strip() == "Expired 3 stale holds."
