from datetime import date as Date
from datetime import datetime, time, timedelta
from datetime import timezone as datetime_timezone
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils import timezone

from access.models import AccessCode
from access.services import generate_code
from accounts.models import User
from bookings.models import Payment, Reservation
from facilities.models import ClosedDate, Facility, SchoolBlock

WARSAW_TIMEZONE = ZoneInfo("Europe/Warsaw")
UTC = datetime_timezone.utc
MAX_RESERVATION_DURATION = timedelta(hours=3)
HOUR = timedelta(hours=1)
EXCLUSION_CONSTRAINT_NAME = "reservation_active_time_excl"


class ReservationError(Exception):
    pass


class ReservationValidationError(ReservationError):
    pass


class ReservationConflictError(ReservationError):
    pass


class SchoolBlockConflictError(ReservationConflictError):
    pass


class ClosedDateConflictError(ReservationConflictError):
    pass


class SlotTakenError(ReservationConflictError):
    pass


class ReservationPermissionError(Exception):
    pass


class ReservationNotPendingError(ReservationConflictError):
    pass


class ReservationExpiredError(ReservationConflictError):
    pass


class ReservationNotPaidError(ReservationConflictError):
    pass


class ReservationTicketUnavailableError(ReservationConflictError):
    pass


def list_reservations(user: User) -> QuerySet[Reservation]:
    return (
        Reservation.objects.filter(user=user)
        .select_related("facility")
        .order_by("-created_at")
    )


def get_reservation_ticket(
    reservation: Reservation,
    user: User,
) -> AccessCode:
    with transaction.atomic():
        locked_reservation = (
            Reservation.objects.select_for_update()
            .select_related("facility")
            .get(pk=reservation.pk)
        )
        if locked_reservation.user_id != user.pk:
            raise ReservationPermissionError(
                "You cannot view another user's reservation ticket."
            )
        if locked_reservation.status != Reservation.Status.PAID:
            raise ReservationNotPaidError(
                "Tickets are available only for paid reservations."
            )
        try:
            return AccessCode.objects.select_related("reservation__facility").get(
                reservation=locked_reservation
            )
        except AccessCode.DoesNotExist as error:
            raise ReservationTicketUnavailableError(
                "The reservation ticket is unavailable."
            ) from error


def cancel_reservation(reservation: Reservation, user: User) -> Reservation:
    with transaction.atomic():
        locked_reservation = Reservation.objects.select_for_update().get(
            pk=reservation.pk
        )
        if locked_reservation.user_id != user.pk:
            raise ReservationPermissionError(
                "You cannot cancel another user's reservation."
            )

        locked_reservation.status = Reservation.Status.CANCELLED
        locked_reservation.save(update_fields=["status"])
        AccessCode.objects.filter(reservation=locked_reservation).exclude(
            status=AccessCode.Status.REVOKED
        ).update(status=AccessCode.Status.REVOKED)

    return locked_reservation


def create_hold(
    user: User,
    facility: Facility,
    start: datetime,
    end: datetime,
) -> Reservation:
    now = timezone.now()
    if timezone.is_naive(start) or timezone.is_naive(end):
        raise ReservationValidationError(
            "Start and end must include timezone information."
        )

    start_utc = start.astimezone(UTC)
    end_utc = end.astimezone(UTC)
    start_local = start_utc.astimezone(WARSAW_TIMEZONE)
    end_local = end_utc.astimezone(WARSAW_TIMEZONE)

    if not _is_whole_hour(start_local) or not _is_whole_hour(end_local):
        raise ReservationValidationError(
            "Start and end must be on whole-hour boundaries."
        )
    if end_utc <= start_utc:
        raise ReservationValidationError("End must be later than start.")
    if start_utc <= now.astimezone(UTC):
        raise ReservationValidationError("Start must be in the future.")

    duration = end_utc - start_utc
    if duration > MAX_RESERVATION_DURATION:
        raise ReservationValidationError("Reservations cannot exceed 3 hours.")

    local_dates = _reservation_local_dates(start_local, end_local)
    if ClosedDate.objects.filter(facility=facility, date__in=local_dates).exists():
        raise ClosedDateConflictError("The facility is closed on the requested date.")

    weekdays = {local_date.weekday() for local_date in local_dates}
    school_blocks = list(
        SchoolBlock.objects.filter(
            facility=facility,
            weekday__in=weekdays,
        ).values_list("weekday", "start_time", "end_time")
    )
    if _overlaps_school_block(
        start_local,
        end_local,
        local_dates,
        school_blocks,
    ):
        raise SchoolBlockConflictError("The requested time overlaps a school booking.")

    hours = duration // HOUR
    try:
        with transaction.atomic():
            Reservation.objects.filter(
                facility=facility,
                status=Reservation.Status.PENDING,
                expires_at__lt=now,
            ).update(status=Reservation.Status.EXPIRED)
            reservation = Reservation.objects.create(
                user=user,
                facility=facility,
                start=start_utc,
                end=end_utc,
                status=Reservation.Status.PENDING,
                expires_at=now + timedelta(minutes=settings.HOLD_MINUTES),
                price=facility.price_per_hour * hours,
            )
    except IntegrityError as error:
        if _is_exclusion_conflict(error):
            raise SlotTakenError("The requested time slot is already taken.") from error
        raise

    return reservation


def pay_reservation(reservation: Reservation, user: User) -> Payment:
    expired = False
    payment: Payment | None = None

    with transaction.atomic():
        locked_reservation = Reservation.objects.select_for_update().get(
            pk=reservation.pk
        )
        if locked_reservation.user_id != user.pk:
            raise ReservationPermissionError(
                "You cannot pay for another user's reservation."
            )
        if locked_reservation.status != Reservation.Status.PENDING:
            raise ReservationNotPendingError("Only pending reservations can be paid.")
        if (
            locked_reservation.expires_at is not None
            and locked_reservation.expires_at < timezone.now()
        ):
            locked_reservation.status = Reservation.Status.EXPIRED
            locked_reservation.save(update_fields=["status"])
            expired = True
        else:
            payment = Payment.objects.create(
                reservation=locked_reservation,
                status=Payment.Status.SUCCEEDED,
                amount=locked_reservation.price,
            )
            locked_reservation.status = Reservation.Status.PAID
            locked_reservation.expires_at = None
            locked_reservation.save(update_fields=["status", "expires_at"])
            generate_code(locked_reservation)

    if expired:
        raise ReservationExpiredError("The reservation hold has expired.")
    if payment is None:
        raise RuntimeError("Payment was not created.")
    return payment


def expire_stale_holds() -> int:
    now = timezone.now()
    with transaction.atomic():
        stale_ids = list(
            Reservation.objects.select_for_update()
            .filter(
                status=Reservation.Status.PENDING,
                expires_at__lt=now,
            )
            .values_list("id", flat=True)
        )
        expired_count = Reservation.objects.filter(
            id__in=stale_ids,
            status=Reservation.Status.PENDING,
            expires_at__lt=now,
        ).update(status=Reservation.Status.EXPIRED)
        AccessCode.objects.filter(reservation_id__in=stale_ids).exclude(
            status=AccessCode.Status.REVOKED
        ).update(status=AccessCode.Status.REVOKED)

    return expired_count


def _is_whole_hour(value: datetime) -> bool:
    return value.minute == 0 and value.second == 0 and value.microsecond == 0


def _reservation_local_dates(start: datetime, end: datetime) -> list[Date]:
    last_date = end.date()
    if end.time() == time.min:
        last_date -= timedelta(days=1)

    dates: list[Date] = []
    current_date = start.date()
    while current_date <= last_date:
        dates.append(current_date)
        current_date += timedelta(days=1)
    return dates


def _overlaps_school_block(
    start: datetime,
    end: datetime,
    local_dates: list[Date],
    blocks: list[tuple[int, time, time]],
) -> bool:
    for local_date in local_dates:
        segment_start = start.time() if local_date == start.date() else time.min
        segment_end = end.time() if local_date == end.date() else time.max
        for weekday, block_start, block_end in blocks:
            if (
                weekday == local_date.weekday()
                and block_start < segment_end
                and block_end > segment_start
            ):
                return True
    return False


def _is_exclusion_conflict(error: IntegrityError) -> bool:
    database_error = error.__cause__
    diagnostic = getattr(database_error, "diag", None)
    return getattr(diagnostic, "constraint_name", None) == EXCLUSION_CONSTRAINT_NAME
