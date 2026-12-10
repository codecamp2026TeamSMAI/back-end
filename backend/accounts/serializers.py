from typing import Any

from rest_framework_simplejwt.serializers import TokenObtainPairSerializer


class LoginSerializer(TokenObtainPairSerializer):
    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        data = super().validate(attrs)
        data.update(
            {
                "id": self.user.id,
                "username": self.user.username,
                "role": self.user.role,
                "school_id": self.user.school_id,
            }
        )
        return data
