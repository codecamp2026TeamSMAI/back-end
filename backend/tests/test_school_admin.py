from datetime import date, time
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from facilities.models import (
    ClosedDate,
    Facility,
    School,
    SchoolBlock,
    SchoolRestriction,
)


@pytest.fixture
def school_admin_context(
    db: None,
) -> tuple[User, Facility, User, Facility]:
    school_a = School.objects.create(name="School A", address="1 Main Street")
    school_b = School.objects.create(name="School B", address="2 Main Street")
    admin_a = User.objects.create_user(
        username="admin-a",
        password="secure-password",
        role=User.Role.SCHOOL_ADMIN,
        school=school_a,
    )
    admin_b = User.objects.create_user(
        username="admin-b",
        password="secure-password",
        role=User.Role.SCHOOL_ADMIN,
        school=school_b,
    )
    facility_a = Facility.objects.create(
        school=school_a,
        name="Hall A",
        type=Facility.FacilityType.GYM,
        address="3 Main Street",
        lat=Decimal("52.229700"),
        lng=Decimal("21.012200"),
        price_per_hour=Decimal("80.00"),
    )
    facility_b = Facility.objects.create(
        school=school_b,
        name="Hall B",
        type=Facility.FacilityType.GYM,
        address="4 Main Street",
        lat=Decimal("52.229701"),
        lng=Decimal("21.012201"),
        price_per_hour=Decimal("80.00"),
    )
    return admin_a, facility_a, admin_b, facility_b


def test_school_admin_lists_only_own_school_data(
    school_admin_context: tuple[User, Facility, User, Facility],
) -> None:
    admin_a, facility_a, _, facility_b = school_admin_context
    block_a = SchoolBlock.objects.create(
        facility=facility_a,
        weekday=SchoolBlock.Weekday.MONDAY,
        start_time=time(9),
        end_time=time(10),
    )
    block_b = SchoolBlock.objects.create(
        facility=facility_b,
        weekday=SchoolBlock.Weekday.MONDAY,
        start_time=time(10),
        end_time=time(11),
    )
    closed_date_a = ClosedDate.objects.create(
        facility=facility_a,
        date=date(2027, 2, 1),
        reason="A event",
        source=ClosedDate.Source.SCHOOL,
    )
    ClosedDate.objects.create(
        facility=facility_a,
        date=date(2027, 2, 3),
        reason="MOSiR event",
        source=ClosedDate.Source.MOSIR,
    )
    ClosedDate.objects.create(
        facility=facility_b,
        date=date(2027, 2, 2),
        reason="B event",
        source=ClosedDate.Source.SCHOOL,
    )
    restriction_a = SchoolRestriction.objects.create(
        facility=facility_a,
        key="age_limit",
        value="18",
    )
    SchoolRestriction.objects.create(
        facility=facility_b,
        key="age_limit",
        value="16",
    )
    client = APIClient()
    client.force_authenticate(user=admin_a)

    blocks_response = client.get(reverse("school-blocks"))
    closed_dates_response = client.get(reverse("school-closed-dates"))
    restrictions_response = client.get(reverse("school-restrictions"))

    assert [item["id"] for item in blocks_response.json()] == [block_a.pk]
    assert [item["id"] for item in closed_dates_response.json()] == [closed_date_a.pk]
    assert [item["id"] for item in restrictions_response.json()] == [restriction_a.pk]
    assert blocks_response.json()[0]["facility"] == facility_a.pk
    assert blocks_response.json()[0]["facility"] != block_b.facility_id


def test_school_admin_cannot_edit_or_delete_other_school_resources(
    school_admin_context: tuple[User, Facility, User, Facility],
) -> None:
    admin_a, _, _, facility_b = school_admin_context
    block_b = SchoolBlock.objects.create(
        facility=facility_b,
        weekday=SchoolBlock.Weekday.MONDAY,
        start_time=time(9),
        end_time=time(10),
    )
    closed_date_b = ClosedDate.objects.create(
        facility=facility_b,
        date=date(2027, 2, 1),
        reason="B event",
        source=ClosedDate.Source.SCHOOL,
    )
    client = APIClient()
    client.force_authenticate(user=admin_a)

    block_response = client.put(
        reverse("school-block-detail", kwargs={"pk": block_b.pk}),
        {
            "facility_id": facility_b.pk,
            "weekday": SchoolBlock.Weekday.TUESDAY,
            "start_time": "10:00",
            "end_time": "11:00",
        },
        format="json",
    )
    closed_date_response = client.delete(
        reverse("school-closed-date-detail", kwargs={"pk": closed_date_b.pk}),
    )

    block_b.refresh_from_db()
    assert block_response.status_code == 404
    assert closed_date_response.status_code == 404
    assert block_b.weekday == SchoolBlock.Weekday.MONDAY
    assert ClosedDate.objects.filter(pk=closed_date_b.pk).exists()


def test_school_admin_cannot_manage_other_school_facility(
    school_admin_context: tuple[User, Facility, User, Facility],
) -> None:
    admin_a, _, _, facility_b = school_admin_context
    client = APIClient()
    client.force_authenticate(user=admin_a)

    block_response = client.post(
        reverse("school-blocks"),
        {
            "facility_id": facility_b.pk,
            "weekday": 0,
            "start_time": "09:00",
            "end_time": "10:00",
        },
        format="json",
    )
    closed_date_response = client.post(
        reverse("school-closed-dates"),
        {
            "facility_id": facility_b.pk,
            "date": "2027-02-01",
            "reason": "B event",
        },
        format="json",
    )
    restrictions_response = client.put(
        reverse("school-restrictions"),
        {
            "facility_id": facility_b.pk,
            "restrictions": [{"key": "age_limit", "value": "16"}],
        },
        format="json",
    )

    assert block_response.status_code == 404
    assert closed_date_response.status_code == 404
    assert restrictions_response.status_code == 404


def test_school_admin_can_manage_scoped_records(
    school_admin_context: tuple[User, Facility, User, Facility],
) -> None:
    admin_a, facility_a, _, _ = school_admin_context
    client = APIClient()
    client.force_authenticate(user=admin_a)

    block_response = client.post(
        reverse("school-blocks"),
        {
            "facility_id": facility_a.pk,
            "weekday": 0,
            "start_time": "09:00",
            "end_time": "10:00",
        },
        format="json",
    )
    assert block_response.status_code == 201
    block_id = block_response.json()["id"]
    update_block_response = client.put(
        reverse("school-block-detail", kwargs={"pk": block_id}),
        {
            "facility_id": facility_a.pk,
            "weekday": 1,
            "start_time": "10:00",
            "end_time": "11:00",
        },
        format="json",
    )
    assert update_block_response.status_code == 200
    assert update_block_response.json()["weekday"] == 1
    assert (
        client.delete(
            reverse("school-block-detail", kwargs={"pk": block_id})
        ).status_code
        == 204
    )

    closed_date_response = client.post(
        reverse("school-closed-dates"),
        {
            "facility_id": facility_a.pk,
            "date": "2027-02-01",
            "reason": "School event",
        },
        format="json",
    )
    assert closed_date_response.status_code == 201
    closed_date_id = closed_date_response.json()["id"]
    assert closed_date_response.json()["source"] == ClosedDate.Source.SCHOOL
    assert (
        client.delete(
            reverse("school-closed-date-detail", kwargs={"pk": closed_date_id})
        ).status_code
        == 204
    )

    upsert_response = client.put(
        reverse("school-restrictions"),
        {
            "facility_id": facility_a.pk,
            "restrictions": [
                {"key": "age_limit", "value": "18"},
                {"key": "members_only", "value": "true"},
            ],
        },
        format="json",
    )
    assert upsert_response.status_code == 200
    assert len(upsert_response.json()) == 2
    update_response = client.put(
        reverse("school-restrictions"),
        {
            "facility_id": facility_a.pk,
            "restrictions": [{"key": "age_limit", "value": "16"}],
        },
        format="json",
    )
    assert update_response.status_code == 200
    assert SchoolRestriction.objects.filter(facility=facility_a).count() == 2
    assert (
        SchoolRestriction.objects.get(
            facility=facility_a,
            key="age_limit",
        ).value
        == "16"
    )


def test_non_school_admin_cannot_access_school_endpoints(
    school_admin_context: tuple[User, Facility, User, Facility],
) -> None:
    _, facility, _, _ = school_admin_context
    resident = User.objects.create_user(
        username="resident",
        password="secure-password",
        role=User.Role.RESIDENT,
        school=facility.school,
    )
    client = APIClient()
    client.force_authenticate(user=resident)

    responses = (
        client.get(reverse("school-blocks")),
        client.get(reverse("school-closed-dates")),
        client.get(reverse("school-restrictions")),
    )

    assert [response.status_code for response in responses] == [403, 403, 403]
