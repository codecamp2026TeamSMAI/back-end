from django.urls import reverse
from rest_framework.test import APIClient


def test_health_endpoint_is_public_and_returns_ok() -> None:
    response = APIClient().get(reverse("health"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
