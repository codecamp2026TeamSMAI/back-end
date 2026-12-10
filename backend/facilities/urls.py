from django.urls import path

from facilities.views import (
    FacilityAvailabilityView,
    FacilityDetailView,
    FacilityListView,
    SchoolBlockDetailView,
    SchoolBlocksView,
    SchoolClosedDateDetailView,
    SchoolClosedDatesView,
    SchoolRestrictionsView,
)

urlpatterns = [
    path("api/school/blocks", SchoolBlocksView.as_view(), name="school-blocks"),
    path(
        "api/school/blocks/",
        SchoolBlocksView.as_view(),
        name="school-blocks-slash",
    ),
    path(
        "api/school/blocks/<int:pk>",
        SchoolBlockDetailView.as_view(),
        name="school-block-detail",
    ),
    path(
        "api/school/blocks/<int:pk>/",
        SchoolBlockDetailView.as_view(),
        name="school-block-detail-slash",
    ),
    path(
        "api/school/closed-dates",
        SchoolClosedDatesView.as_view(),
        name="school-closed-dates",
    ),
    path(
        "api/school/closed-dates/",
        SchoolClosedDatesView.as_view(),
        name="school-closed-dates-slash",
    ),
    path(
        "api/school/closed-dates/<int:pk>",
        SchoolClosedDateDetailView.as_view(),
        name="school-closed-date-detail",
    ),
    path(
        "api/school/closed-dates/<int:pk>/",
        SchoolClosedDateDetailView.as_view(),
        name="school-closed-date-detail-slash",
    ),
    path(
        "api/school/restrictions",
        SchoolRestrictionsView.as_view(),
        name="school-restrictions",
    ),
    path(
        "api/school/restrictions/",
        SchoolRestrictionsView.as_view(),
        name="school-restrictions-slash",
    ),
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
