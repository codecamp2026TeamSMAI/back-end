from django.urls import path

from access.views import LockOpenView

urlpatterns = [
    path(
        "api/locks/<int:facility_id>/open",
        LockOpenView.as_view(),
        name="lock-open",
    ),
    path(
        "api/locks/<int:facility_id>/open/",
        LockOpenView.as_view(),
        name="lock-open-slash",
    ),
]
