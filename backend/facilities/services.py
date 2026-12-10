from datetime import date as Date
from datetime import datetime, time, timedelta
from datetime import timezone as datetime_timezone
from decimal import Decimal
from typing import Literal, TypedDict
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone as django_timezone

from access.models import AccessEvent, Alert
from bookings.models import Reservation
from facilities.models import (
    ClosedDate,
    Facility,
    SchoolBlock,
    SchoolRestriction,
)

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


class RestrictionInput(TypedDict):
    key: str
    value: str


class SchoolBlockValidationError(Exception):
    pass


def get_school_blocks(school_id: int | None) -> QuerySet[SchoolBlock]:
    return (
        SchoolBlock.objects.filter(facility__school_id=school_id)
        .select_related("facility")
        .order_by("id")
    )


def save_school_block(
    block: SchoolBlock | None,
    facility: Facility,
    weekday: int,
    start_time: time,
    end_time: time,
) -> SchoolBlock:
    if end_time <= start_time:
        raise SchoolBlockValidationError("End time must be later than start time.")

    with transaction.atomic():
        if block is None:
            block = SchoolBlock(facility=facility)
        block.facility = facility
        block.weekday = weekday
        block.start_time = start_time
        block.end_time = end_time
        block.save()
    return block


def delete_school_block(block: SchoolBlock) -> None:
    with transaction.atomic():
        block.delete()


def get_school_closed_dates(school_id: int | None) -> QuerySet[ClosedDate]:
    return (
        ClosedDate.objects.filter(
            facility__school_id=school_id,
            source=ClosedDate.Source.SCHOOL,
        )
        .select_related("facility")
        .order_by("id")
    )


def create_school_closed_date(
    facility: Facility,
    date: Date,
    reason: str,
) -> ClosedDate:
    with transaction.atomic():
        return ClosedDate.objects.create(
            facility=facility,
            date=date,
            reason=reason,
            source=ClosedDate.Source.SCHOOL,
        )


def delete_school_closed_date(closed_date: ClosedDate) -> None:
    with transaction.atomic():
        closed_date.delete()


def get_school_restrictions(school_id: int | None) -> QuerySet[SchoolRestriction]:
    return (
        SchoolRestriction.objects.filter(facility__school_id=school_id)
        .select_related("facility")
        .order_by("facility_id", "key")
    )


def bulk_upsert_school_restrictions(
    facility: Facility,
    restrictions: list[RestrictionInput],
) -> list[SchoolRestriction]:
    with transaction.atomic():
        locked_facility = Facility.objects.select_for_update().get(pk=facility.pk)
        SchoolRestriction.objects.bulk_create(
            [
                SchoolRestriction(
                    facility=locked_facility,
                    key=restriction["key"],
                    value=restriction["value"],
                )
                for restriction in restrictions
            ],
            update_conflicts=True,
            unique_fields=("facility", "key"),
            update_fields=("value",),
        )
        if not restrictions:
            return []
        keys = [restriction["key"] for restriction in restrictions]
        return list(
            SchoolRestriction.objects.filter(
                facility=locked_facility,
                key__in=keys,
            )
            .select_related("facility")
            .order_by("key")
        )


def get_operator_reservations(
    facility_id: int | None,
    status: str | None,
    date: Date | None,
) -> QuerySet[Reservation]:
    reservations = Reservation.objects.select_related("facility", "user").order_by(
        "-created_at"
    )
    if facility_id is not None:
        reservations = reservations.filter(facility_id=facility_id)
    if status is not None:
        reservations = reservations.filter(status=status)
    if date is not None:
        local_start = datetime.combine(date, time.min, tzinfo=LOCAL_TIMEZONE)
        local_end = datetime.combine(
            date + timedelta(days=1),
            time.min,
            tzinfo=LOCAL_TIMEZONE,
        )
        reservations = reservations.filter(
            start__gte=local_start.astimezone(UTC),
            start__lt=local_end.astimezone(UTC),
        )
    return reservations


def get_operator_access_events(
    facility_id: int | None,
    result: str | None,
) -> QuerySet[AccessEvent]:
    events = AccessEvent.objects.select_related("facility").order_by("-timestamp")
    if facility_id is not None:
        events = events.filter(facility_id=facility_id)
    if result is not None:
        events = events.filter(result=result)
    return events


def get_operator_alerts() -> QuerySet[Alert]:
    return Alert.objects.select_related("facility").order_by("resolved", "-created_at")


def resolve_operator_alert(alert: Alert) -> Alert:
    with transaction.atomic():
        locked_alert = (
            Alert.objects.select_for_update()
            .select_related("facility")
            .get(pk=alert.pk)
        )
        locked_alert.resolved = True
        locked_alert.save(update_fields=["resolved"])
    return locked_alert


def patch_operator_facility(
    facility: Facility,
    updates: dict[str, Decimal | bool],
) -> Facility:
    with transaction.atomic():
        locked_facility = (
            Facility.objects.select_for_update()
            .select_related("school")
            .get(pk=facility.pk)
        )
        for field, value in updates.items():
            setattr(locked_facility, field, value)
        locked_facility.save(update_fields=list(updates))
    return locked_facility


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
