from django.urls import path

from bookings.views import CreateReservationView

urlpatterns = [
    path(
        "api/reservations", CreateReservationView.as_view(), name="reservation-create"
    ),
    path(
        "api/reservations/",
        CreateReservationView.as_view(),
        name="reservation-create-slash",
    ),
]
