from types import SimpleNamespace

import pytest
from django.contrib.auth.models import AnonymousUser
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from accounts.models import User
from accounts.permissions import (
    BaseRolePermission,
    IsMosirAdmin,
    IsResident,
    IsSchoolAdmin,
)


@pytest.mark.parametrize(
    ("permission_class", "role"),
    [
        (IsResident, User.Role.RESIDENT),
        (IsSchoolAdmin, User.Role.SCHOOL_ADMIN),
        (IsMosirAdmin, User.Role.MOSIR_ADMIN),
    ],
)
def test_role_permission_only_allows_matching_role(
    permission_class: type[BaseRolePermission],
    role: User.Role,
) -> None:
    request = Request(APIRequestFactory().get("/"))
    request._user = SimpleNamespace(is_authenticated=True, role=role)

    assert permission_class().has_permission(request, None) is True


@pytest.mark.parametrize(
    ("permission_class", "role"),
    [
        (IsResident, User.Role.SCHOOL_ADMIN),
        (IsSchoolAdmin, User.Role.MOSIR_ADMIN),
        (IsMosirAdmin, User.Role.RESIDENT),
    ],
)
def test_role_permission_rejects_nonmatching_role(
    permission_class: type[BaseRolePermission],
    role: User.Role,
) -> None:
    request = Request(APIRequestFactory().get("/"))
    request._user = SimpleNamespace(is_authenticated=True, role=role)

    assert permission_class().has_permission(request, None) is False


def test_role_permissions_reject_anonymous_users() -> None:
    request = Request(APIRequestFactory().get("/"))
    request._user = AnonymousUser()

    assert IsResident().has_permission(request, None) is False


def test_user_defaults_to_resident_and_school_is_nullable() -> None:
    user = User()
    school_field = User._meta.get_field("school")

    assert user.role == User.Role.RESIDENT
    assert school_field.null is True
    assert school_field.related_model._meta.label == "facilities.School"
