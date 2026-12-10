from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsResident
from bookings.models import Reservation
from bookings.serializers import (
    HoldRequestSerializer,
    PaymentSerializer,
    ReservationSerializer,
    ReservationTicketSerializer,
)
from bookings.services import (
    ReservationConflictError,
    ReservationPermissionError,
    ReservationValidationError,
    cancel_reservation,
    create_hold,
    get_reservation_ticket,
    list_reservations,
    pay_reservation,
)


class CreateReservationView(APIView):
    permission_classes: list[type[BasePermission]] = [IsResident]

    def post(self, request: Request) -> Response:
        request_serializer = HoldRequestSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)

        try:
            reservation = create_hold(
                user=request.user,
                **request_serializer.validated_data,
            )
        except ReservationValidationError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except ReservationConflictError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_409_CONFLICT,
            )

        response_serializer = ReservationSerializer(reservation)
        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class PayReservationView(APIView):
    permission_classes: list[type[BasePermission]] = [IsResident]

    def post(self, request: Request, pk: int) -> Response:
        reservation = get_object_or_404(Reservation, pk=pk)

        try:
            payment = pay_reservation(reservation, request.user)
        except ReservationPermissionError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_403_FORBIDDEN,
            )
        except ReservationConflictError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_409_CONFLICT,
            )

        response_serializer = PaymentSerializer(payment)
        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class MyReservationsView(APIView):
    permission_classes: list[type[BasePermission]] = [IsResident]

    def get(self, request: Request) -> Response:
        reservations = list_reservations(request.user)
        response_serializer = ReservationSerializer(reservations, many=True)
        return Response(response_serializer.data)


class ReservationTicketView(APIView):
    permission_classes: list[type[BasePermission]] = [IsResident]

    def get(self, request: Request, pk: int) -> Response:
        reservation = get_object_or_404(Reservation, pk=pk)
        try:
            access_code = get_reservation_ticket(reservation, request.user)
        except ReservationPermissionError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_403_FORBIDDEN,
            )
        except ReservationConflictError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_409_CONFLICT,
            )

        response_serializer = ReservationTicketSerializer(access_code)
        return Response(response_serializer.data)


class CancelReservationView(APIView):
    permission_classes: list[type[BasePermission]] = [IsResident]

    def delete(self, request: Request, pk: int) -> Response:
        reservation = get_object_or_404(Reservation, pk=pk)
        try:
            cancel_reservation(reservation, request.user)
        except ReservationPermissionError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
