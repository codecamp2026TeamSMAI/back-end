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
CurrentFacilityStatus = Literal["free", "booked", "school", "closed"]


class AvailabilitySlot(TypedDict):
    start: datetime
    end: datetime
    state: AvailabilityState


def get_current_status(facility: Facility) -> CurrentFacilityStatus:
    now = django_timezone.now()
    local_now = now.astimezone(LOCAL_TIMEZONE)
    if local_now.time() < OPENING_TIME or local_now.time() >= CLOSING_TIME:
        return "closed"

    closed_dates = getattr(facility, "_current_status_closed_dates", None)
    if closed_dates is None:
        is_closed = ClosedDate.objects.filter(
            facility=facility,
            date=local_now.date(),
        ).exists()
    else:
        is_closed = bool(closed_dates)
    if is_closed:
        return "closed"

    school_blocks = getattr(facility, "_current_status_school_blocks", None)
    if school_blocks is None:
        school_blocks = SchoolBlock.objects.filter(
            facility=facility,
            weekday=local_now.weekday(),
        ).values_list("start_time", "end_time")
    if any(
        start_time <= local_now.time() < end_time
        for start_time, end_time in school_blocks
    ):
        return "school"

    reservations = getattr(facility, "_current_status_reservations", None)
    if reservations is None:
        reservations = Reservation.objects.filter(
            facility=facility,
            start__lte=now,
            end__gt=now,
        ).filter(
            Q(status=Reservation.Status.PAID)
            | Q(status=Reservation.Status.PENDING, expires_at__gt=now)
        )
        if reservations.exists():
            return "booked"
    elif reservations:
        return "booked"

    return "free"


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
            start__lt=utc_close,
            end__gt=utc_open,
        )
        .filter(
            Q(status=Reservation.Status.PAID)
            | Q(status=Reservation.Status.PENDING, expires_at__gt=now)
        )
        .values_list("start", "end", "status")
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
