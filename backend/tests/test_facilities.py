from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date, datetime, time, timezone
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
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

CURRENT_STATUS_NOW = datetime(2027, 2, 1, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def facility(db: None) -> Facility:
    school = School.objects.create(
        name="Central School",
        address="1 Main Street",
    )
    return Facility.objects.create(
        school=school,
        name="Indoor Pool",
        type=Facility.FacilityType.POOL,
        address="2 Pool Street",
        lat=Decimal("52.229700"),
        lng=Decimal("21.012200"),
        price_per_hour=Decimal("80.00"),
    )


@pytest.fixture
def fixed_current_status_time(monkeypatch: pytest.MonkeyPatch) -> datetime:
    monkeypatch.setattr(
        "facilities.services.django_timezone.now",
        lambda: CURRENT_STATUS_NOW,
    )
    return CURRENT_STATUS_NOW


@pytest.mark.parametrize(
    "url_name",
    ["facility-list", "facility-detail"],
)
def test_facility_endpoints_require_authentication(
    facility: Facility,
    url_name: str,
) -> None:
    url = (
        reverse(url_name, kwargs={"pk": facility.pk})
        if url_name.endswith("detail")
        else reverse(url_name)
    )

    response = APIClient().get(url)

    assert response.status_code in {401, 403}


def test_facility_list_returns_coordinates_and_school(
    facility: Facility,
    fixed_current_status_time: datetime,
) -> None:
    client = APIClient()
    client.force_authenticate(user=User(username="resident"))

    response = client.get(reverse("facility-list"))

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": facility.id,
            "school": {
                "id": facility.school_id,
                "name": "Central School",
                "address": "1 Main Street",
            },
            "name": "Indoor Pool",
            "type": "pool",
            "address": "2 Pool Street",
            "lat": "52.229700",
            "lng": "21.012200",
            "price_per_hour": "80.00",
            "is_active": True,
            "status": "free",
        }
    ]


def test_facility_detail_returns_facility(
    facility: Facility,
    fixed_current_status_time: datetime,
) -> None:
    client = APIClient()
    client.force_authenticate(user=User(username="resident"))

    response = client.get(reverse("facility-detail", kwargs={"pk": facility.pk}))

    assert response.status_code == 200
    assert response.json()["id"] == facility.id
    assert response.json()["lat"] == "52.229700"
    assert response.json()["lng"] == "21.012200"
    assert response.json()["status"] == "free"


def test_facility_list_uses_constant_queries_for_statuses(
    facility: Facility,
    fixed_current_status_time: datetime,
    django_assert_num_queries: Callable[[int], AbstractContextManager[None]],
) -> None:
    Facility.objects.create(
        school=facility.school,
        name="Second Facility",
        type=Facility.FacilityType.GYM,
        address="3 Main Street",
        lat=Decimal("52.229700"),
        lng=Decimal("21.012200"),
        price_per_hour=Decimal("80.00"),
    )
    client = APIClient()
    client.force_authenticate(user=User(username="resident"))

    with django_assert_num_queries(4):
        response = client.get(reverse("facility-list"))

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_facility_detail_returns_404_for_missing_facility(db: None) -> None:
    client = APIClient()
    client.force_authenticate(user=User(username="resident"))

    response = client.get(reverse("facility-detail", kwargs={"pk": 999}))

    assert response.status_code == 404


@pytest.mark.parametrize(
    ("start_time", "end_time"),
    [(time(10), time(9)), (time(10), time(10))],
)
def test_school_block_requires_end_time_after_start_time(
    facility: Facility,
    start_time: time,
    end_time: time,
) -> None:
    block = SchoolBlock(
        facility=facility,
        weekday=SchoolBlock.Weekday.MONDAY,
        start_time=start_time,
        end_time=end_time,
    )

    with pytest.raises(ValidationError) as error:
        block.full_clean()

    assert "end_time" in error.value.message_dict


def test_school_block_accepts_valid_time_range(facility: Facility) -> None:
    block = SchoolBlock(
        facility=facility,
        weekday=SchoolBlock.Weekday.MONDAY,
        start_time=time(9),
        end_time=time(10),
    )

    block.full_clean()


@pytest.mark.parametrize("weekday", [-1, 7])
def test_school_block_rejects_weekdays_outside_0_to_6(
    facility: Facility,
    weekday: int,
) -> None:
    block = SchoolBlock(
        facility=facility,
        weekday=weekday,
        start_time=time(9),
        end_time=time(10),
    )

    with pytest.raises(ValidationError) as error:
        block.full_clean()

    assert "weekday" in error.value.message_dict


def test_school_restriction_requires_unique_facility_and_key(
    facility: Facility,
) -> None:
    SchoolRestriction.objects.create(
        facility=facility,
        key="age_limit",
        value="18",
    )
    duplicate = SchoolRestriction(
        facility=facility,
        key="age_limit",
        value="16",
    )

    with pytest.raises(ValidationError) as error:
        duplicate.full_clean()

    assert error.value.message_dict


def test_closed_date_accepts_supported_source(facility: Facility) -> None:
    closed_date = ClosedDate(
        facility=facility,
        date=date(2026, 1, 1),
        reason="Holiday",
        source=ClosedDate.Source.SCHOOL,
    )

    closed_date.full_clean()
