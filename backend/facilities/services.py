from datetime import date as Date
from datetime import datetime, time, timedelta
from datetime import timezone as datetime_timezone
from typing import Literal, TypedDict
from zoneinfo import ZoneInfo

from django.db.models import Q
from django.utils import timezone as django_timezone

from bookings.models import Reservation
from facilities.models import ClosedDate, Facility, SchoolBlock

LOCAL_TIMEZONE = ZoneInfo("Europe/Warsaw")
UTC = datetime_timezone.utc
OPENING_TIME = time(7, 0)
CLOSING_TIME = time(22, 0)
SLOT_DURATION = timedelta(hours=1)

AvailabilityState = Literal["free", "booked", "pending", "school", "closed"]


class AvailabilitySlot(TypedDict):
    start: datetime
    end: datetime
    state: AvailabilityState


def get_availability(facility: Facility, date: Date) -> list[AvailabilitySlot]:
    now = django_timezone.now()
    local_open = datetime.combine(date, OPENING_TIME, tzinfo=LOCAL_TIMEZONE)
    local_close = datetime.combine(date, CLOSING_TIME, tzinfo=LOCAL_TIMEZONE)
    utc_open = local_open.astimezone(UTC)
    utc_close = local_close.astimezone(UTC)

    school_blocks = list(
        SchoolBlock.objects.filter(
            facility=facility,
            weekday=date.weekday(),
        ).values_list("start_time", "end_time")
    )
    is_closed = ClosedDate.objects.filter(facility=facility, date=date).exists()
    reservations = list(
        Reservation.objects.filter(
            facility=facility,
            starts_at__lt=utc_close,
            ends_at__gt=utc_open,
        )
        .filter(
            Q(status=Reservation.Status.PAID)
            | Q(status=Reservation.Status.PENDING, expires_at__gt=now)
        )
        .values_list("starts_at", "ends_at", "status")
    )

    slots: list[AvailabilitySlot] = []
    slot_start = local_open
    while slot_start < local_close:
        slot_end = slot_start + SLOT_DURATION
        slot_start_utc = slot_start.astimezone(UTC)
        slot_end_utc = slot_end.astimezone(UTC)

        overlaps_school = any(
            block_start < slot_end.time() and block_end > slot_start.time()
            for block_start, block_end in school_blocks
        )
        overlapping_reservations = [
            status
            for reservation_start, reservation_end, status in reservations
            if reservation_start < slot_end_utc and reservation_end > slot_start_utc
        ]

        state: AvailabilityState = "free"
        if is_closed:
            state = "closed"
        elif overlaps_school:
            state = "school"
        elif Reservation.Status.PAID in overlapping_reservations:
            state = "booked"
        elif Reservation.Status.PENDING in overlapping_reservations:
            state = "pending"

        slots.append(
            {
                "start": slot_start_utc,
                "end": slot_end_utc,
                "state": state,
            }
        )
        slot_start = slot_end

    return slots
