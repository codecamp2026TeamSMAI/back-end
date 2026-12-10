from rest_framework import serializers

from facilities.models import (
    ClosedDate,
    Facility,
    School,
    SchoolBlock,
    SchoolRestriction,
)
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


class SchoolBlockSerializer(serializers.ModelSerializer):
    class Meta:
        model = SchoolBlock
        fields = ("id", "facility", "weekday", "start_time", "end_time")


class SchoolBlockWriteSerializer(serializers.Serializer):
    facility_id = serializers.IntegerField(min_value=1)
    weekday = serializers.IntegerField(min_value=0, max_value=6)
    start_time = serializers.TimeField()
    end_time = serializers.TimeField()


class SchoolClosedDateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ClosedDate
        fields = ("id", "facility", "date", "reason", "source")


class SchoolClosedDateWriteSerializer(serializers.Serializer):
    facility_id = serializers.IntegerField(min_value=1)
    date = serializers.DateField()
    reason = serializers.CharField(max_length=255)


class SchoolRestrictionSerializer(serializers.ModelSerializer):
    class Meta:
        model = SchoolRestriction
        fields = ("id", "facility", "key", "value")


class RestrictionValueSerializer(serializers.Serializer):
    key = serializers.CharField(max_length=255)
    value = serializers.CharField(max_length=255, allow_blank=True)


class SchoolRestrictionBulkUpsertSerializer(serializers.Serializer):
    facility_id = serializers.IntegerField(min_value=1)
    restrictions = RestrictionValueSerializer(many=True)

    def validate_restrictions(
        self,
        restrictions: list[dict[str, str]],
    ) -> list[dict[str, str]]:
        keys = [item["key"] for item in restrictions]
        if len(keys) != len(set(keys)):
            raise serializers.ValidationError("Restriction keys must be unique.")
        return restrictions
