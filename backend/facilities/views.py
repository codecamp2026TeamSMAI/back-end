from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.permissions import IsAuthenticated

from facilities.models import Facility
from facilities.serializers import FacilitySerializer


class FacilityListView(ListAPIView):
    permission_classes = [IsAuthenticated]
    queryset = Facility.objects.select_related("school").all()
    serializer_class = FacilitySerializer


class FacilityDetailView(RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    queryset = Facility.objects.select_related("school").all()
    serializer_class = FacilitySerializer
