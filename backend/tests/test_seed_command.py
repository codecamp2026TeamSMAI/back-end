from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from access.models import AccessCode
from accounts.models import User
from bookings.models import Reservation
from facilities.models import Facility, School, SchoolBlock


@pytest.mark.django_db
def test_seed_command_is_idempotent_and_prints_demo_credentials() -> None:
    output = StringIO()

    call_command("seed", stdout=output)
    call_command("seed", stdout=output)

    assert School.objects.count() == 3
    assert Facility.objects.count() == 5
    assert SchoolBlock.objects.count() == 25
    assert User.objects.count() == 8
    assert Reservation.objects.count() == 4
    assert AccessCode.objects.count() == 2
    assert Facility.objects.filter(
        name="Orlik przy ul. Husarskiej",
        address__icontains="ul. Husarska",
    ).exists()

    for username in (
        "mosir_admin",
        "school_admin_1",
        "school_admin_2",
        "school_admin_3",
        "resident_1",
        "resident_2",
        "resident_3",
        "resident_4",
    ):
        user = User.objects.get(username=username)
        assert user.check_password("demo1234")
        assert f"{username}: demo1234" in output.getvalue()

    live_code = AccessCode.objects.select_related("reservation").get(code="LVEF2345")
    live_reservation = live_code.reservation
    time_until_start = live_reservation.start - timezone.now()
    assert timedelta(minutes=1) < time_until_start <= timedelta(minutes=2)
    assert live_reservation.status == Reservation.Status.PAID
