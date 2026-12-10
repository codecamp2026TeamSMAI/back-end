from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from zoneinfo import ZoneInfo

import pytest
from django.db import close_old_connections, connection
from django.utils import timezone

from accounts.models import User
from bookings.services import SlotTakenError, create_hold
from facilities.models import Facility, School

WARSAW = ZoneInfo("Europe/Warsaw")


@pytest.fixture
def reservation_context(db: None) -> tuple[User, Facility]:
    user = User.objects.create_user(username="resident", password="secure-password")
    school = School.objects.create(name="Central School", address="1 Main Street")
    facility = Facility.objects.create(
        school=school,
        name="Sports Hall",
        type=Facility.FacilityType.GYM,
        address="2 Main Street",
        lat=Decimal("52.229700"),
        lng=Decimal("21.012200"),
        price_per_hour=Decimal("80.00"),
    )
    return user, facility


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="The race is serialized by PostgreSQL's exclusion constraint.",
)
def test_only_one_concurrent_hold_wins(
    reservation_context: tuple[User, Facility],
) -> None:
    user, facility = reservation_context
    start = (timezone.now().astimezone(WARSAW) + timedelta(days=2)).replace(
        hour=10, minute=0, second=0, microsecond=0
    )
    barrier = Barrier(2)

    def attempt_hold() -> str:
        close_old_connections()
        try:
            worker_user = User.objects.get(pk=user.pk)
            worker_facility = Facility.objects.get(pk=facility.pk)
            barrier.wait(timeout=15)
            try:
                create_hold(
                    worker_user,
                    worker_facility,
                    start,
                    start + timedelta(hours=1),
                )
            except SlotTakenError:
                return "taken"
            return "created"
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(lambda _: attempt_hold(), range(2)))

    assert outcomes.count("created") == 1
    assert outcomes.count("taken") == 1
