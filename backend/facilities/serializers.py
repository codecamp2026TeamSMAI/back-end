from rest_framework import serializers

from facilities.models import Facility, School
from facilities.services import get_current_status


class AvailabilityQuerySerializer(serializers.Serializer):
    date = serializers.DateField(input_formats=["%Y-%m-%d"])


class SchoolSerializer(serializers.ModelSerializer):
    class Meta:
        model = School
        fields = ("id", "name", "address")


class FacilitySerializer(serializers.ModelSerializer):
    school = SchoolSerializer(read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = Facility
        fields = (
            "id",
            "school",
            "name",
            "type",
            "address",
            "lat",
            "lng",
            "price_per_hour",
            "is_active",
            "status",
        )

    def get_status(self, facility: Facility) -> str:
        return get_current_status(facility)
