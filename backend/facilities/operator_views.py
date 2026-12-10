from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from access.models import AccessEvent, Alert
from accounts.permissions import IsMosirAdmin
from bookings.models import Reservation
from facilities.models import Facility
from facilities.serializers import (
    OperatorAccessEventFilterSerializer,
    OperatorAccessEventSerializer,
    OperatorAlertSerializer,
    OperatorFacilityPatchSerializer,
    OperatorReservationFilterSerializer,
    OperatorReservationSerializer,
)
from facilities.services import (
    get_operator_access_events,
    get_operator_alerts,
    get_operator_reservations,
    patch_operator_facility,
    resolve_operator_alert,
)


class OperatorPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class OperatorReservationsView(ListAPIView):
    permission_classes: list[type[BasePermission]] = [IsMosirAdmin]
    serializer_class = OperatorReservationSerializer
    pagination_class = OperatorPagination

    def get_queryset(self) -> QuerySet[Reservation]:
        filter_serializer = OperatorReservationFilterSerializer(
            data=self.request.query_params
        )
        filter_serializer.is_valid(raise_exception=True)
        filters = filter_serializer.validated_data
        return get_operator_reservations(
            facility_id=filters.get("facility"),
            status=filters.get("status"),
            date=filters.get("date"),
        )


class OperatorAccessEventsView(ListAPIView):
    permission_classes: list[type[BasePermission]] = [IsMosirAdmin]
    serializer_class = OperatorAccessEventSerializer
    pagination_class = OperatorPagination

    def get_queryset(self) -> QuerySet[AccessEvent]:
        filter_serializer = OperatorAccessEventFilterSerializer(
            data=self.request.query_params
        )
        filter_serializer.is_valid(raise_exception=True)
        filters = filter_serializer.validated_data
        return get_operator_access_events(
            facility_id=filters.get("facility"),
            result=filters.get("result"),
        )


class OperatorAlertsView(APIView):
    permission_classes: list[type[BasePermission]] = [IsMosirAdmin]

    def get(self, request: Request) -> Response:
        alerts = get_operator_alerts()
        return Response(OperatorAlertSerializer(alerts, many=True).data)


class ResolveOperatorAlertView(APIView):
    permission_classes: list[type[BasePermission]] = [IsMosirAdmin]

    def post(self, request: Request, pk: int) -> Response:
        alert = get_object_or_404(
            Alert.objects.select_related("facility"),
            pk=pk,
        )
        alert = resolve_operator_alert(alert)
        return Response(OperatorAlertSerializer(alert).data, status=status.HTTP_200_OK)


class OperatorFacilityDetailView(APIView):
    permission_classes: list[type[BasePermission]] = [IsMosirAdmin]

    def patch(self, request: Request, pk: int) -> Response:
        facility = get_object_or_404(
            Facility.objects.select_related("school"),
            pk=pk,
        )
        request_serializer = OperatorFacilityPatchSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        facility = patch_operator_facility(
            facility,
            request_serializer.validated_data,
        )
        return Response(
            {
                "id": facility.pk,
                "price_per_hour": facility.price_per_hour,
                "is_active": facility.is_active,
            }
        )
