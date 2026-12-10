from django.urls import path

from bookings.views import CreateReservationView, PayReservationView

urlpatterns = [
    path(
        "api/reservations", CreateReservationView.as_view(), name="reservation-create"
    ),
    path(
        "api/reservations/",
        CreateReservationView.as_view(),
        name="reservation-create-slash",
    ),
    path(
        "api/reservations/<int:pk>/pay",
        PayReservationView.as_view(),
        name="reservation-pay",
    ),
    path(
        "api/reservations/<int:pk>/pay/",
        PayReservationView.as_view(),
        name="reservation-pay-slash",
    ),
]
