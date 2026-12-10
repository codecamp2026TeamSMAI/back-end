from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from access.models import AccessCode, AccessEvent, Alert
from access.services import attempt_open
from accounts.models import User
from bookings.models import Reservation
from facilities.models import Facility, School

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
START = NOW + timedelta(days=1)
CLIENT_IP = "203.0.113.25"


@pytest.fixture
def access_context(db: None) -> tuple[Facility, Facility, Reservation]:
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
    other_facility = Facility.objects.create(
        school=school,
        name="Second Hall",
        type=Facility.FacilityType.GYM,
        address="3 Main Street",
        lat=Decimal("52.229701"),
        lng=Decimal("21.012201"),
        price_per_hour=Decimal("80.00"),
    )
    reservation = Reservation.objects.create(
        user=user,
        facility=facility,
        start=START,
        end=START + timedelta(hours=1),
        status=Reservation.Status.PAID,
        price=Decimal("80.00"),
    )
    return facility, other_facility, reservation


@pytest.fixture
def fixed_now(monkeypatch: pytest.MonkeyPatch) -> datetime:
    monkeypatch.setattr("access.services.timezone.now", lambda: NOW)
    return NOW


def create_access_code(
    reservation: Reservation,
    *,
    code: str = "ABCD2345",
    valid_from: datetime = NOW - timedelta(minutes=1),
    valid_until: datetime = NOW + timedelta(hours=1),
    status: str = AccessCode.Status.ACTIVE,
) -> AccessCode:
    return AccessCode.objects.create(
        reservation=reservation,
        code=code,
        valid_from=valid_from,
        valid_until=valid_until,
        status=status,
    )


def assert_attempt_logged(
    facility: Facility,
    code: str,
    expected_result: str,
    expected_reason: str,
) -> None:
    result, reason = attempt_open(facility, code, CLIENT_IP)

    assert (result, reason) == (expected_result, expected_reason)
    event = AccessEvent.objects.get()
    assert event.facility == facility
    assert event.code_entered == code.strip().upper()
    assert event.result == expected_result
    assert event.reason == expected_reason
    assert event.ip == CLIENT_IP


def submit_unknown_attempts(facility: Facility, count: int) -> None:
    for index in range(count):
        attempt_open(facility, f"MISSING{index}", CLIENT_IP)


def test_attempt_open_grants_access_and_logs_success(
    access_context: tuple[Facility, Facility, Reservation],
    fixed_now: datetime,
) -> None:
    facility, _, reservation = access_context
    create_access_code(reservation)

    assert_attempt_logged(facility, " abcd2345 ", "granted", "ok")


def test_attempt_open_logs_unknown_code(
    access_context: tuple[Facility, Facility, Reservation],
    fixed_now: datetime,
) -> None:
    facility, _, _ = access_context

    assert_attempt_logged(facility, "missing1", "denied", "unknown_code")


def test_attempt_open_logs_wrong_facility(
    access_context: tuple[Facility, Facility, Reservation],
    fixed_now: datetime,
) -> None:
    facility, other_facility, reservation = access_context
    create_access_code(reservation)

    assert_attempt_logged(other_facility, "ABCD2345", "denied", "wrong_facility")


def test_attempt_open_logs_not_yet_valid(
    access_context: tuple[Facility, Facility, Reservation],
    fixed_now: datetime,
) -> None:
    facility, _, reservation = access_context
    create_access_code(reservation, valid_from=NOW + timedelta(minutes=1))

    assert_attempt_logged(facility, "ABCD2345", "denied", "not_yet_valid")


def test_attempt_open_logs_expired_code(
    access_context: tuple[Facility, Facility, Reservation],
    fixed_now: datetime,
) -> None:
    facility, _, reservation = access_context
    create_access_code(reservation, valid_until=NOW)

    assert_attempt_logged(facility, "ABCD2345", "denied", "expired")


def test_attempt_open_logs_revoked_code(
    access_context: tuple[Facility, Facility, Reservation],
    fixed_now: datetime,
) -> None:
    facility, _, reservation = access_context
    create_access_code(reservation, status=AccessCode.Status.REVOKED)

    assert_attempt_logged(facility, "ABCD2345", "denied", "revoked")


def test_attempt_open_logs_unpaid_reservation(
    access_context: tuple[Facility, Facility, Reservation],
    fixed_now: datetime,
) -> None:
    facility, _, reservation = access_context
    reservation.status = Reservation.Status.PENDING
    reservation.save(update_fields=["status"])
    create_access_code(reservation)

    assert_attempt_logged(
        facility,
        "ABCD2345",
        "denied",
        "reservation_not_paid",
    )


def test_lock_open_endpoint_normalizes_code_and_returns_200(
    access_context: tuple[Facility, Facility, Reservation],
    fixed_now: datetime,
) -> None:
    facility, _, reservation = access_context
    create_access_code(reservation)
    client = APIClient()
    client.force_authenticate(user=reservation.user)

    response = client.post(
        reverse("lock-open", kwargs={"facility_id": facility.pk}),
        {"code": " abcd2345 "},
        format="json",
        REMOTE_ADDR=CLIENT_IP,
    )

    assert response.status_code == 200
    assert response.json() == {"result": "granted", "reason": "ok"}
    assert AccessEvent.objects.get().code_entered == "ABCD2345"


def test_lock_open_throttles_after_thirty_requests(
    access_context: tuple[Facility, Facility, Reservation],
) -> None:
    facility, _, reservation = access_context
    client = APIClient()
    client.force_authenticate(user=reservation.user)
    url = reverse("lock-open", kwargs={"facility_id": facility.pk})

    responses = [
        client.post(
            url,
            {"code": "missing1"},
            format="json",
            REMOTE_ADDR="198.51.100.77",
        )
        for _ in range(31)
    ]

    assert all(response.status_code == 200 for response in responses[:30])
    assert responses[30].status_code == 429
    assert AccessEvent.objects.count() == 30


def test_four_unknown_attempts_do_not_create_alert(
    access_context: tuple[Facility, Facility, Reservation],
) -> None:
    facility, _, _ = access_context

    submit_unknown_attempts(facility, 4)

    assert (
        AccessEvent.objects.filter(
            facility=facility,
            reason=AccessEvent.Reason.UNKNOWN_CODE,
        ).count()
        == 4
    )
    assert not Alert.objects.filter(facility=facility).exists()


def test_fifth_unknown_attempt_creates_alert(
    access_context: tuple[Facility, Facility, Reservation],
) -> None:
    facility, _, _ = access_context

    submit_unknown_attempts(facility, 5)

    alert = Alert.objects.get(facility=facility)
    assert alert.type == Alert.Type.WRONG_ATTEMPTS
    assert alert.resolved is False


def test_sixth_unknown_attempt_does_not_duplicate_alert(
    access_context: tuple[Facility, Facility, Reservation],
) -> None:
    facility, _, _ = access_context

    submit_unknown_attempts(facility, 6)

    assert (
        Alert.objects.filter(
            facility=facility,
            type=Alert.Type.WRONG_ATTEMPTS,
            resolved=False,
        ).count()
        == 1
    )
