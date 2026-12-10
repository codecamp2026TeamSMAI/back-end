from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from django.utils import timezone as django_timezone
from rest_framework.test import APIClient

from access.models import AccessCode
from accounts.models import User
from bookings.models import Reservation
from facilities.models import Facility, School

START = datetime(2027, 2, 1, 10, 0, tzinfo=timezone.utc)
WARSAW = ZoneInfo("Europe/Warsaw")


@pytest.fixture
def reservation_context(db: None) -> tuple[User, User, Facility]:
    owner = User.objects.create_user(username="owner", password="secure-password")
    other_user = User.objects.create_user(
        username="other",
        password="secure-password",
    )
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
    return owner, other_user, facility


def create_reservation(
    user: User,
    facility: Facility,
    *,
    hour: int,
    status: str = Reservation.Status.PENDING,
) -> Reservation:
    start = START + timedelta(hours=hour - 10)
    return Reservation.objects.create(
        user=user,
        facility=facility,
        start=start,
        end=start + timedelta(hours=1),
        status=status,
        price=Decimal("80.00"),
    )


def test_list_reservations_returns_only_users_rows_newest_first(
    reservation_context: tuple[User, User, Facility],
) -> None:
    owner, other_user, facility = reservation_context
    older = create_reservation(owner, facility, hour=10)
    newer = create_reservation(owner, facility, hour=11)
    create_reservation(other_user, facility, hour=12)
    created_at = django_timezone.now()
    Reservation.objects.filter(pk=older.pk).update(
        created_at=created_at - timedelta(days=1)
    )
    Reservation.objects.filter(pk=newer.pk).update(created_at=created_at)
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.get(reverse("reservation-mine"))

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [newer.pk, older.pk]


def test_list_reservations_requires_resident(
    db: None,
) -> None:
    admin = User.objects.create_user(
        username="school-admin",
        password="secure-password",
        role=User.Role.SCHOOL_ADMIN,
    )
    client = APIClient()
    client.force_authenticate(user=admin)

    response = client.get(reverse("reservation-mine"))

    assert response.status_code == 403


def test_reservation_endpoints_require_authentication(
    reservation_context: tuple[User, User, Facility],
) -> None:
    owner, _, facility = reservation_context
    reservation = create_reservation(
        owner,
        facility,
        hour=10,
        status=Reservation.Status.PAID,
    )
    AccessCode.objects.create(
        reservation=reservation,
        code="ABCD2345",
        valid_from=START,
        valid_until=START + timedelta(hours=1),
    )
    client = APIClient()

    responses = (
        client.get(reverse("reservation-mine")),
        client.get(reverse("reservation-ticket", kwargs={"pk": reservation.pk})),
        client.delete(reverse("reservation-cancel", kwargs={"pk": reservation.pk})),
    )

    assert [response.status_code for response in responses] == [401, 401, 401]


def test_ticket_returns_code_and_facility_for_owner_of_paid_reservation(
    reservation_context: tuple[User, User, Facility],
) -> None:
    owner, _, facility = reservation_context
    reservation = create_reservation(
        owner,
        facility,
        hour=10,
        status=Reservation.Status.PAID,
    )
    access_code = AccessCode.objects.create(
        reservation=reservation,
        code="ABCD2345",
        valid_from=START - timedelta(minutes=15),
        valid_until=START + timedelta(hours=1),
    )
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.get(
        reverse("reservation-ticket", kwargs={"pk": reservation.pk}),
    )

    assert response.status_code == 200
    assert response.json() == {
        "code": access_code.code,
        "valid_from": access_code.valid_from.astimezone(WARSAW).isoformat(),
        "valid_until": access_code.valid_until.astimezone(WARSAW).isoformat(),
        "facility_name": facility.name,
        "qr_payload": access_code.code,
    }


def test_ticket_is_forbidden_for_another_user(
    reservation_context: tuple[User, User, Facility],
) -> None:
    owner, other_user, facility = reservation_context
    reservation = create_reservation(
        owner,
        facility,
        hour=10,
        status=Reservation.Status.PAID,
    )
    AccessCode.objects.create(
        reservation=reservation,
        code="ABCD2345",
        valid_from=START,
        valid_until=START + timedelta(hours=1),
    )
    client = APIClient()
    client.force_authenticate(user=other_user)

    response = client.get(
        reverse("reservation-ticket", kwargs={"pk": reservation.pk}),
    )

    assert response.status_code == 403


def test_ticket_is_unavailable_for_unpaid_reservation(
    reservation_context: tuple[User, User, Facility],
) -> None:
    owner, _, facility = reservation_context
    reservation = create_reservation(owner, facility, hour=10)
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.get(
        reverse("reservation-ticket", kwargs={"pk": reservation.pk}),
    )

    assert response.status_code == 409


def test_cancel_is_forbidden_for_another_user(
    reservation_context: tuple[User, User, Facility],
) -> None:
    owner, other_user, facility = reservation_context
    reservation = create_reservation(
        owner,
        facility,
        hour=10,
        status=Reservation.Status.PAID,
    )
    access_code = AccessCode.objects.create(
        reservation=reservation,
        code="ABCD2345",
        valid_from=START,
        valid_until=START + timedelta(hours=1),
    )
    client = APIClient()
    client.force_authenticate(user=other_user)

    response = client.delete(
        reverse("reservation-cancel", kwargs={"pk": reservation.pk}),
    )

    reservation.refresh_from_db()
    access_code.refresh_from_db()
    assert response.status_code == 403
    assert reservation.status == Reservation.Status.PAID
    assert access_code.status == AccessCode.Status.ACTIVE


def test_cancel_sets_status_and_revokes_access_code(
    reservation_context: tuple[User, User, Facility],
) -> None:
    owner, _, facility = reservation_context
    reservation = create_reservation(
        owner,
        facility,
        hour=10,
        status=Reservation.Status.PAID,
    )
    access_code = AccessCode.objects.create(
        reservation=reservation,
        code="ABCD2345",
        valid_from=START,
        valid_until=START + timedelta(hours=1),
    )
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.delete(
        reverse("reservation-cancel", kwargs={"pk": reservation.pk}),
    )

    reservation.refresh_from_db()
    access_code.refresh_from_db()
    assert response.status_code == 204
    assert reservation.status == Reservation.Status.CANCELLED
    assert access_code.status == AccessCode.Status.REVOKED
