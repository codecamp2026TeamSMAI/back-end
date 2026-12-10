from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from django.utils import timezone as django_timezone
from rest_framework.test import APIClient

from access.models import AccessCode
from accounts.models import User
from bookings.models import Reservation
from bookings.services import expire_stale_holds
from facilities.models import Facility, School

UTC = timezone.utc
WARSAW = ZoneInfo("Europe/Warsaw")
S1_NOW = datetime(2027, 2, 1, 16, 55, tzinfo=UTC)
S1_START = datetime(2027, 2, 1, 17, 0, tzinfo=UTC)


@pytest.fixture
def scenario_context(db: None) -> tuple[User, Facility]:
    school = School.objects.create(name="Demo School", address="1 Main Street")
    user = User.objects.create_user(
        username="scenario-resident",
        password="secure-password",
        role=User.Role.RESIDENT,
        school=school,
    )
    facility = Facility.objects.create(
        school=school,
        name="Scenario Sports Hall",
        type=Facility.FacilityType.GYM,
        address="2 Main Street",
        lat=Decimal("51.250300"),
        lng=Decimal("22.572100"),
        price_per_hour=Decimal("80.00"),
    )
    return user, facility


def login_resident(client: APIClient, user: User) -> None:
    response = client.post(
        reverse("auth-login"),
        {"username": user.username, "password": "secure-password"},
        format="json",
    )
    assert response.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")


def create_reservation(
    client: APIClient,
    facility: Facility,
    start: datetime,
) -> dict[str, Any]:
    response = client.post(
        reverse("reservation-create"),
        {
            "facility_id": facility.pk,
            "start": start.isoformat(),
            "end": (start + timedelta(hours=1)).isoformat(),
        },
        format="json",
    )
    assert response.status_code == 201
    return response.json()


def future_opening_slot() -> datetime:
    local_date = django_timezone.now().astimezone(WARSAW).date() + timedelta(days=3)
    return datetime.combine(local_date, time(17), tzinfo=WARSAW)


@pytest.mark.django_db
def test_paid_reservation_ticket_opens_lock_within_validity_window(
    scenario_context: tuple[User, Facility],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user, facility = scenario_context
    monkeypatch.setattr("bookings.services.timezone.now", lambda: S1_NOW)
    client = APIClient()
    login_resident(client, user)

    reservation_data = create_reservation(client, facility, S1_START)
    reservation_id = reservation_data["id"]
    payment_response = client.post(
        reverse("reservation-pay", kwargs={"pk": reservation_id}),
    )
    ticket_response = client.get(
        reverse("reservation-ticket", kwargs={"pk": reservation_id}),
    )
    assert payment_response.status_code == 201
    assert ticket_response.status_code == 200

    lock_response = client.post(
        reverse("lock-open", kwargs={"facility_id": facility.pk}),
        {"code": ticket_response.json()["code"]},
        format="json",
    )

    assert lock_response.status_code == 200
    assert lock_response.json() == {"result": "granted", "reason": "ok"}


@pytest.mark.django_db
def test_expired_hold_is_free_cannot_be_paid_and_old_code_is_denied(
    scenario_context: tuple[User, Facility],
    settings: Any,
) -> None:
    user, facility = scenario_context
    settings.HOLD_MINUTES = 0
    client = APIClient()
    login_resident(client, user)
    start = future_opening_slot()
    reservation_data = create_reservation(client, facility, start)
    reservation_id = reservation_data["id"]
    reservation = Reservation.objects.get(pk=reservation_id)
    old_code = AccessCode.objects.create(
        reservation=reservation,
        code="OLD23456",
        valid_from=start - timedelta(minutes=10),
        valid_until=start + timedelta(hours=1),
    )

    assert expire_stale_holds() == 1

    availability_response = client.get(
        reverse("facility-availability", kwargs={"pk": facility.pk}),
        {"date": start.astimezone(WARSAW).date().isoformat()},
    )
    assert availability_response.status_code == 200
    start_utc = start.astimezone(UTC)
    matching_slot = next(
        slot
        for slot in availability_response.json()
        if datetime.fromisoformat(slot["start"].replace("Z", "+00:00")).astimezone(UTC)
        == start_utc
    )
    assert matching_slot["state"] == "free"

    payment_response = client.post(
        reverse("reservation-pay", kwargs={"pk": reservation_id}),
    )
    lock_response = client.post(
        reverse("lock-open", kwargs={"facility_id": facility.pk}),
        {"code": old_code.code},
        format="json",
    )

    old_code.refresh_from_db()
    assert payment_response.status_code == 409
    assert lock_response.status_code == 200
    assert lock_response.json() == {"result": "denied", "reason": "revoked"}
    assert old_code.status == AccessCode.Status.REVOKED
