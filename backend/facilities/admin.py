from django.contrib import admin

from facilities.models import (
    ClosedDate,
    Facility,
    School,
    SchoolBlock,
    SchoolRestriction,
)


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ("name", "address")
    search_fields = ("name", "address")


@admin.register(Facility)
class FacilityAdmin(admin.ModelAdmin):
    list_display = ("name", "type", "school", "is_active")
    list_filter = ("type", "is_active", "school")
    search_fields = ("name", "address", "school__name")


@admin.register(SchoolBlock)
class SchoolBlockAdmin(admin.ModelAdmin):
    list_display = ("facility", "weekday", "start_time", "end_time")
    list_filter = ("weekday", "facility__school")


@admin.register(ClosedDate)
class ClosedDateAdmin(admin.ModelAdmin):
    list_display = ("facility", "date", "reason", "source")
    list_filter = ("source", "date", "facility__school")
    search_fields = ("reason", "facility__name", "facility__school__name")


@admin.register(SchoolRestriction)
class SchoolRestrictionAdmin(admin.ModelAdmin):
    list_display = ("facility", "key", "value")
    list_filter = ("facility__school",)
    search_fields = ("key", "value", "facility__name")
