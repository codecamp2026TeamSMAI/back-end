from django.contrib import admin

from facilities.models import Facility, School


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ("name", "address")
    search_fields = ("name", "address")


@admin.register(Facility)
class FacilityAdmin(admin.ModelAdmin):
    list_display = ("name", "type", "school", "is_active")
    list_filter = ("type", "is_active", "school")
    search_fields = ("name", "address", "school__name")
