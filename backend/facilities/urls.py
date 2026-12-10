from django.urls import path

from facilities.views import FacilityDetailView, FacilityListView

urlpatterns = [
    path("api/facilities", FacilityListView.as_view(), name="facility-list"),
    path("api/facilities/", FacilityListView.as_view(), name="facility-list-slash"),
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
