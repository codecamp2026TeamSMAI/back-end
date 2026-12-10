from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from facilities.models import Facility, School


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
        }
    ]


def test_facility_detail_returns_facility(
    facility: Facility,
) -> None:
    client = APIClient()
    client.force_authenticate(user=User(username="resident"))

    response = client.get(reverse("facility-detail", kwargs={"pk": facility.pk}))

    assert response.status_code == 200
    assert response.json()["id"] == facility.id
    assert response.json()["lat"] == "52.229700"
    assert response.json()["lng"] == "21.012200"


def test_facility_detail_returns_404_for_missing_facility(db: None) -> None:
    client = APIClient()
    client.force_authenticate(user=User(username="resident"))

    response = client.get(reverse("facility-detail", kwargs={"pk": 999}))

    assert response.status_code == 404
