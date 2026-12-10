from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from accounts.models import User


class BaseRolePermission(BasePermission):
    required_role: User.Role

    def has_permission(self, request: Request, view: APIView) -> bool:
        return request.user.is_authenticated and request.user.role == self.required_role


class IsResident(BaseRolePermission):
    required_role = User.Role.RESIDENT


class IsSchoolAdmin(BaseRolePermission):
    required_role = User.Role.SCHOOL_ADMIN


class IsMosirAdmin(BaseRolePermission):
    required_role = User.Role.MOSIR_ADMIN
