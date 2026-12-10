from django.db.models import Prefetch, Q, QuerySet
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsSchoolAdmin
from bookings.models import Reservation
from facilities.models import ClosedDate, Facility, SchoolBlock
from facilities.serializers import (
    AvailabilityQuerySerializer,
    FacilitySerializer,
    SchoolBlockSerializer,
    SchoolBlockWriteSerializer,
    SchoolClosedDateSerializer,
    SchoolClosedDateWriteSerializer,
    SchoolRestrictionBulkUpsertSerializer,
    SchoolRestrictionSerializer,
)
from facilities.services import (
    LOCAL_TIMEZONE,
    SchoolBlockValidationError,
    bulk_upsert_school_restrictions,
    create_school_closed_date,
    delete_school_block,
    delete_school_closed_date,
    get_availability,
    get_school_blocks,
    get_school_closed_dates,
    get_school_restrictions,
    save_school_block,
)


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


def _school_facility(request: Request, facility_id: int) -> Facility:
    return get_object_or_404(
        Facility,
        pk=facility_id,
        school_id=request.user.school_id,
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


class SchoolBlocksView(APIView):
    permission_classes = [IsSchoolAdmin]

    def get(self, request: Request) -> Response:
        blocks = get_school_blocks(request.user.school_id)
        return Response(SchoolBlockSerializer(blocks, many=True).data)

    def post(self, request: Request) -> Response:
        request_serializer = SchoolBlockWriteSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        data = request_serializer.validated_data
        facility = _school_facility(request, data["facility_id"])
        try:
            block = save_school_block(
                None,
                facility,
                data["weekday"],
                data["start_time"],
                data["end_time"],
            )
        except SchoolBlockValidationError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            SchoolBlockSerializer(block).data,
            status=status.HTTP_201_CREATED,
        )


class SchoolBlockDetailView(APIView):
    permission_classes = [IsSchoolAdmin]

    def put(self, request: Request, pk: int) -> Response:
        block = get_object_or_404(
            SchoolBlock.objects.filter(facility__school_id=request.user.school_id),
            pk=pk,
        )
        request_serializer = SchoolBlockWriteSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        data = request_serializer.validated_data
        facility = _school_facility(request, data["facility_id"])
        try:
            block = save_school_block(
                block,
                facility,
                data["weekday"],
                data["start_time"],
                data["end_time"],
            )
        except SchoolBlockValidationError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(SchoolBlockSerializer(block).data)

    def delete(self, request: Request, pk: int) -> Response:
        block = get_object_or_404(
            SchoolBlock.objects.filter(facility__school_id=request.user.school_id),
            pk=pk,
        )
        delete_school_block(block)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SchoolClosedDatesView(APIView):
    permission_classes = [IsSchoolAdmin]

    def get(self, request: Request) -> Response:
        closed_dates = get_school_closed_dates(request.user.school_id)
        return Response(SchoolClosedDateSerializer(closed_dates, many=True).data)

    def post(self, request: Request) -> Response:
        request_serializer = SchoolClosedDateWriteSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        data = request_serializer.validated_data
        facility = _school_facility(request, data["facility_id"])
        closed_date = create_school_closed_date(
            facility,
            data["date"],
            data["reason"],
        )
        return Response(
            SchoolClosedDateSerializer(closed_date).data,
            status=status.HTTP_201_CREATED,
        )


class SchoolClosedDateDetailView(APIView):
    permission_classes = [IsSchoolAdmin]

    def delete(self, request: Request, pk: int) -> Response:
        closed_date = get_object_or_404(
            ClosedDate.objects.filter(
                facility__school_id=request.user.school_id,
                source=ClosedDate.Source.SCHOOL,
            ),
            pk=pk,
        )
        delete_school_closed_date(closed_date)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SchoolRestrictionsView(APIView):
    permission_classes = [IsSchoolAdmin]

    def get(self, request: Request) -> Response:
        restrictions = get_school_restrictions(request.user.school_id)
        return Response(SchoolRestrictionSerializer(restrictions, many=True).data)

    def put(self, request: Request) -> Response:
        request_serializer = SchoolRestrictionBulkUpsertSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        data = request_serializer.validated_data
        facility = _school_facility(request, data["facility_id"])
        restrictions = bulk_upsert_school_restrictions(
            facility,
            data["restrictions"],
        )
        return Response(SchoolRestrictionSerializer(restrictions, many=True).data)
