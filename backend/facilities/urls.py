from django.urls import path

from facilities.views import (
    FacilityAvailabilityView,
    FacilityDetailView,
    FacilityListView,
)

urlpatterns = [
    path("api/facilities", FacilityListView.as_view(), name="facility-list"),
    path("api/facilities/", FacilityListView.as_view(), name="facility-list-slash"),
    path(
        "api/facilities/<int:pk>/availability",
        FacilityAvailabilityView.as_view(),
        name="facility-availability",
    ),
    path(
        "api/facilities/<int:pk>/availability/",
        FacilityAvailabilityView.as_view(),
        name="facility-availability-slash",
    ),
    path(
        "api/facilities/<int:pk>",
        FacilityDetailView.as_view(),
        name="facility-detail",
    ),
    path(
        "api/facilities/<int:pk>/",
        FacilityDetailView.as_view(),
        name="facility-detail-slash",
    ),
]
