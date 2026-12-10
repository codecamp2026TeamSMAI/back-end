from django.contrib import admin
from django.urls import include, path
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("access.urls")),
    path("", include("bookings.urls")),
    path("", include("accounts.urls")),
    path("", include("facilities.urls")),
    path("api/health", HealthView.as_view(), name="health"),
    path("api/health/", HealthView.as_view()),
]
