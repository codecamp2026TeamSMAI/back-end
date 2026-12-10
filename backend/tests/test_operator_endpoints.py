from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from access.models import AccessEvent, Alert
from accounts.models import User
from bookings.models import Reservation
from facilities.models import Facility, School

START = datetime(2027, 2, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def operator_context(
    db: None,
) -> tuple[User, School, Facility, Facility]:
    school = School.objects.create(name="Central School", address="1 Main Street")
    operator = User.objects.create_user(
        username="mosir-admin",
        password="secure-password",
        role=User.Role.MOSIR_ADMIN,
    )
    first_facility = Facility.objects.create(
        school=school,
        name="Sports Hall",
        type=Facility.FacilityType.GYM,
        address="2 Main Street",
        lat=Decimal("52.229700"),
        lng=Decimal("21.012200"),
        price_per_hour=Decimal("80.00"),
    )
    second_facility = Facility.objects.create(
        school=school,
        name="Swimming Pool",
        type=Facility.FacilityType.POOL,
        address="3 Main Street",
        lat=Decimal("52.229701"),
        lng=Decimal("21.012201"),
        price_per_hour=Decimal("100.00"),
    )
    return operator, school, first_facility, second_facility


def create_reservation(
    user: User,
    facility: Facility,
    *,
    start: datetime,
    status: str,
) -> Reservation:
    return Reservation.objects.create(
        user=user,
        facility=facility,
        start=start,
        end=start + timedelta(hours=1),
        status=status,
        price=facility.price_per_hour,
    )


def test_operator_reservations_filters_and_paginates(
    operator_context: tuple[User, School, Facility, Facility],
) -> None:
    operator, school, facility, other_facility = operator_context
    resident = User.objects.create_user(
        username="resident",
        password="secure-password",
        school=school,
    )
    create_reservation(
        resident,
        facility,
        start=START,
        status=Reservation.Status.PAID,
    )
    create_reservation(
        resident,
        facility,
        start=START + timedelta(hours=2),
        status=Reservation.Status.PAID,
    )
    create_reservation(
        resident,
        other_facility,
        start=START,
        status=Reservation.Status.PENDING,
    )
    client = APIClient()
    client.force_authenticate(user=operator)

    response = client.get(
        reverse("operator-reservations"),
        {
            "facility": facility.pk,
            "status": Reservation.Status.PAID,
            "date": "2027-02-01",
            "page_size": 1,
        },
    )

    assert response.status_code == 200
    assert response.json()["count"] == 2
    assert len(response.json()["results"]) == 1
    assert response.json()["next"] is not None
    assert response.json()["results"][0]["facility"] == facility.pk


def test_operator_access_events_filter_and_order_newest_first(
    operator_context: tuple[User, School, Facility, Facility],
) -> None:
    operator, _, facility, other_facility = operator_context
    older = AccessEvent.objects.create(
        facility=facility,
        code_entered="ABCD2345",
        result=AccessEvent.Result.DENIED,
        reason=AccessEvent.Reason.UNKNOWN_CODE,
    )
    newer = AccessEvent.objects.create(
        facility=facility,
        code_entered="EFGH2345",
        result=AccessEvent.Result.GRANTED,
        reason=AccessEvent.Reason.OK,
    )
    AccessEvent.objects.create(
        facility=other_facility,
        code_entered="IJKL2345",
        result=AccessEvent.Result.DENIED,
        reason=AccessEvent.Reason.UNKNOWN_CODE,
    )
    AccessEvent.objects.filter(pk=older.pk).update(timestamp=START - timedelta(days=1))
    AccessEvent.objects.filter(pk=newer.pk).update(timestamp=START)
    client = APIClient()
    client.force_authenticate(user=operator)

    response = client.get(
        reverse("operator-access-events"),
        {"facility": facility.pk, "result": AccessEvent.Result.GRANTED},
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["results"][0]["id"] == newer.pk


def test_operator_alerts_return_unresolved_first(
    operator_context: tuple[User, School, Facility, Facility],
) -> None:
    operator, _, facility, _ = operator_context
    resolved = Alert.objects.create(
        facility=facility,
        type=Alert.Type.WRONG_ATTEMPTS,
        message="Resolved",
        resolved=True,
    )
    unresolved = Alert.objects.create(
        facility=facility,
        type=Alert.Type.WRONG_ATTEMPTS,
        message="Unresolved",
    )
    Alert.objects.filter(pk=resolved.pk).update(created_at=START + timedelta(days=1))
    Alert.objects.filter(pk=unresolved.pk).update(created_at=START)
    client = APIClient()
    client.force_authenticate(user=operator)

    response = client.get(reverse("operator-alerts"))

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [
        unresolved.pk,
        resolved.pk,
    ]


def test_operator_can_resolve_alert(
    operator_context: tuple[User, School, Facility, Facility],
) -> None:
    operator, _, facility, _ = operator_context
    alert = Alert.objects.create(
        facility=facility,
        type=Alert.Type.WRONG_ATTEMPTS,
        message="Repeated failed codes",
    )
    client = APIClient()
    client.force_authenticate(user=operator)

    response = client.post(
        reverse("operator-alert-resolve", kwargs={"pk": alert.pk}),
    )

    alert.refresh_from_db()
    assert response.status_code == 200
    assert response.json()["resolved"] is True
    assert alert.resolved is True


def test_operator_can_patch_facility_fields(
    operator_context: tuple[User, School, Facility, Facility],
) -> None:
    operator, _, facility, _ = operator_context
    client = APIClient()
    client.force_authenticate(user=operator)

    response = client.patch(
        reverse("operator-facility-detail", kwargs={"pk": facility.pk}),
        {"price_per_hour": "95.50", "is_active": False},
        format="json",
    )

    facility.refresh_from_db()
    assert response.status_code == 200
    assert facility.price_per_hour == Decimal("95.50")
    assert facility.is_active is False


@pytest.mark.parametrize(
    "role",
    [User.Role.RESIDENT, User.Role.SCHOOL_ADMIN],
)
def test_non_operator_roles_receive_403(
    operator_context: tuple[User, School, Facility, Facility],
    role: User.Role,
) -> None:
    _, school, facility, _ = operator_context
    user = User.objects.create_user(
        username=f"user-{role}",
        password="secure-password",
        role=role,
        school=school,
    )
    alert = Alert.objects.create(
        facility=facility,
        type=Alert.Type.WRONG_ATTEMPTS,
        message="Repeated failed codes",
    )
    client = APIClient()
    client.force_authenticate(user=user)

    responses = (
        client.get(reverse("operator-reservations")),
        client.get(reverse("operator-access-events")),
        client.get(reverse("operator-alerts")),
        client.post(reverse("operator-alert-resolve", kwargs={"pk": alert.pk})),
        client.patch(
            reverse("operator-facility-detail", kwargs={"pk": facility.pk}),
            {"is_active": False},
            format="json",
        ),
    )

    assert [response.status_code for response in responses] == [403] * 5
