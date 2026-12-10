from typing import Any

import pytest
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User
from facilities.models import School


@pytest.fixture
def auth_user(db: None) -> User:
    school = School.objects.create(name="Central School", address="1 Main Street")
    return User.objects.create_user(
        username="resident",
        password="secure-password",
        role=User.Role.RESIDENT,
        school=school,
    )


def test_login_returns_tokens_and_user_details(auth_user: User) -> None:
    response = APIClient().post(
        reverse("auth-login"),
        {"username": auth_user.username, "password": "secure-password"},
        format="json",
    )

    assert response.status_code == 200
    data: dict[str, Any] = response.json()
    assert data["access"]
    assert data["refresh"]
    assert data["id"] == auth_user.id
    assert data["username"] == auth_user.username
    assert data["role"] == auth_user.role
    assert data["school_id"] == auth_user.school_id


def test_login_with_wrong_password_returns_401(auth_user: User) -> None:
    response = APIClient().post(
        reverse("auth-login"),
        {"username": auth_user.username, "password": "wrong-password"},
        format="json",
    )

    assert response.status_code == 401


def test_refresh_returns_new_access_token(auth_user: User) -> None:
    refresh = RefreshToken.for_user(auth_user)

    response = APIClient().post(
        reverse("auth-refresh"),
        {"refresh": str(refresh)},
        format="json",
    )

    assert response.status_code == 200
    assert response.json()["access"]
