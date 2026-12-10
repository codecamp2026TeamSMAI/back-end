from django.urls import path

from bookings.views import (
    CancelReservationView,
    CreateReservationView,
    MyReservationsView,
    PayReservationView,
    ReservationTicketView,
)

urlpatterns = [
    path(
        "api/reservations/mine",
        MyReservationsView.as_view(),
        name="reservation-mine",
    ),
    path(
        "api/reservations/mine/",
        MyReservationsView.as_view(),
        name="reservation-mine-slash",
    ),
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
    path(
        "api/reservations/<int:pk>/ticket",
        ReservationTicketView.as_view(),
        name="reservation-ticket",
    ),
    path(
        "api/reservations/<int:pk>/ticket/",
        ReservationTicketView.as_view(),
        name="reservation-ticket-slash",
    ),
    path(
        "api/reservations/<int:pk>",
        CancelReservationView.as_view(),
        name="reservation-cancel",
    ),
    path(
        "api/reservations/<int:pk>/",
        CancelReservationView.as_view(),
        name="reservation-cancel-slash",
    ),
]
