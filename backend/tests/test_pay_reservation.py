from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from access.models import AccessCode
from accounts.models import User
from bookings.models import Payment, Reservation
from facilities.models import Facility, School

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
START = datetime(2027, 2, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def payment_context(db: None) -> tuple[User, User, Reservation]:
    owner = User.objects.create_user(username="owner", password="secure-password")
    other_user = User.objects.create_user(
        username="other",
        password="secure-password",
    )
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
    reservation = Reservation.objects.create(
        user=owner,
        facility=facility,
        start=START,
        end=START + timedelta(hours=1),
        status=Reservation.Status.PENDING,
        expires_at=NOW + timedelta(minutes=15),
        price=Decimal("80.00"),
    )
    return owner, other_user, reservation


def test_pay_reservation_creates_payment_and_access_code(
    payment_context: tuple[User, User, Reservation],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, _, reservation = payment_context
    monkeypatch.setattr("bookings.services.timezone.now", lambda: NOW)
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.post(
        reverse("reservation-pay", kwargs={"pk": reservation.pk}),
    )

    reservation.refresh_from_db()
    payment = Payment.objects.get(reservation=reservation)
    access_code = AccessCode.objects.get(reservation=reservation)
    assert response.status_code == 201
    assert response.json()["status"] == Payment.Status.SUCCEEDED
    assert payment.provider == "mock"
    assert payment.amount == reservation.price
    assert reservation.status == Reservation.Status.PAID
    assert reservation.expires_at is None
    assert access_code.status == AccessCode.Status.ACTIVE


def test_pay_reservation_after_expiry_returns_409_without_payment_or_code(
    payment_context: tuple[User, User, Reservation],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, _, reservation = payment_context
    reservation.expires_at = NOW - timedelta(seconds=1)
    reservation.save(update_fields=["expires_at"])
    monkeypatch.setattr("bookings.services.timezone.now", lambda: NOW)
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.post(
        reverse("reservation-pay", kwargs={"pk": reservation.pk}),
    )

    reservation.refresh_from_db()
    assert response.status_code == 409
    assert reservation.status == Reservation.Status.EXPIRED
    assert not Payment.objects.filter(reservation=reservation).exists()
    assert not AccessCode.objects.filter(reservation=reservation).exists()


def test_user_cannot_pay_for_another_users_reservation(
    payment_context: tuple[User, User, Reservation],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, other_user, reservation = payment_context
    monkeypatch.setattr("bookings.services.timezone.now", lambda: NOW)
    client = APIClient()
    client.force_authenticate(user=other_user)

    response = client.post(
        reverse("reservation-pay", kwargs={"pk": reservation.pk}),
    )

    reservation.refresh_from_db()
    assert response.status_code == 403
    assert reservation.status == Reservation.Status.PENDING
    assert not Payment.objects.filter(reservation=reservation).exists()
    assert not AccessCode.objects.filter(reservation=reservation).exists()


def test_already_paid_reservation_cannot_be_paid_twice(
    payment_context: tuple[User, User, Reservation],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, _, reservation = payment_context
    reservation.status = Reservation.Status.PAID
    reservation.save(update_fields=["status"])
    monkeypatch.setattr("bookings.services.timezone.now", lambda: NOW)
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.post(
        reverse("reservation-pay", kwargs={"pk": reservation.pk}),
    )

    assert response.status_code == 409
    assert not Payment.objects.filter(reservation=reservation).exists()
    assert not AccessCode.objects.filter(reservation=reservation).exists()
