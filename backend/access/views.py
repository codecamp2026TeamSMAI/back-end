from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from access.serializers import OpenLockRequestSerializer
from access.services import attempt_open
from access.throttles import LockOpenRateThrottle
from facilities.models import Facility


class LockOpenView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [LockOpenRateThrottle]

    def post(self, request: Request, facility_id: int) -> Response:
        request_serializer = OpenLockRequestSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        facility = get_object_or_404(Facility, pk=facility_id)

        result, reason = attempt_open(
            facility,
            request_serializer.validated_data["code"],
            request.META.get("REMOTE_ADDR"),
        )
        return Response(
            {"result": result, "reason": reason},
            status=status.HTTP_200_OK,
        )
