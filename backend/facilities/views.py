from django.db.models import Prefetch, Q, QuerySet
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from bookings.models import Reservation
from facilities.models import ClosedDate, Facility, SchoolBlock
from facilities.serializers import (
    AvailabilityQuerySerializer,
    FacilitySerializer,
)
from facilities.services import LOCAL_TIMEZONE, get_availability


def _facility_queryset() -> QuerySet[Facility]:
    now = timezone.now()
    local_now = now.astimezone(LOCAL_TIMEZONE)
    active_reservations = Reservation.objects.filter(
        start__lte=now,
        end__gt=now,
    ).filter(
        Q(status=Reservation.Status.PAID)
        | Q(status=Reservation.Status.PENDING, expires_at__gt=now)
    )
    return Facility.objects.select_related("school").prefetch_related(
        Prefetch(
            "closed_dates",
            queryset=ClosedDate.objects.filter(date=local_now.date()),
            to_attr="_current_status_closed_dates",
        ),
        Prefetch(
            "school_blocks",
            queryset=SchoolBlock.objects.filter(weekday=local_now.weekday()),
            to_attr="_current_status_school_blocks",
        ),
        Prefetch(
            "reservations",
            queryset=active_reservations,
            to_attr="_current_status_reservations",
        ),
    )


class FacilityListView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = FacilitySerializer

    def get_queryset(self) -> QuerySet[Facility]:
        return _facility_queryset()


class FacilityDetailView(RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = FacilitySerializer

    def get_queryset(self) -> QuerySet[Facility]:
        return _facility_queryset()


class FacilityAvailabilityView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: int) -> Response:
        query_serializer = AvailabilityQuerySerializer(data=request.query_params)
        query_serializer.is_valid(raise_exception=True)
        facility = get_object_or_404(Facility, pk=pk)
        availability = get_availability(
            facility,
            query_serializer.validated_data["date"],
        )
        return Response(availability)
