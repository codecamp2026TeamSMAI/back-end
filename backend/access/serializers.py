from rest_framework import serializers


class OpenLockRequestSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=255, allow_blank=True)
