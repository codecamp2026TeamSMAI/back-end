from rest_framework import serializers

from facilities.models import Facility, School


class SchoolSerializer(serializers.ModelSerializer):
    class Meta:
        model = School
        fields = ("id", "name", "address")


class FacilitySerializer(serializers.ModelSerializer):
    school = SchoolSerializer(read_only=True)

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
        )
