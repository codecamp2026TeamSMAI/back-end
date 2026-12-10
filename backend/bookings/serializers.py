from rest_framework import serializers

from access.models import AccessCode
from bookings.models import Payment, Reservation
from facilities.models import Facility


class HoldRequestSerializer(serializers.Serializer):
    facility_id = serializers.PrimaryKeyRelatedField(
        queryset=Facility.objects.all(),
        source="facility",
    )
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()


class ReservationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reservation
        fields = (
            "id",
            "facility",
            "start",
            "end",
            "status",
            "expires_at",
            "price",
            "created_at",
        )
        read_only_fields = fields


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ("id", "reservation", "status", "provider", "amount", "created_at")
        read_only_fields = fields


class ReservationTicketSerializer(serializers.ModelSerializer):
    facility_name = serializers.CharField(
        source="reservation.facility.name",
        read_only=True,
    )
    qr_payload = serializers.CharField(source="code", read_only=True)

    class Meta:
        model = AccessCode
        fields = ("code", "valid_from", "valid_until", "facility_name", "qr_payload")
        read_only_fields = fields
