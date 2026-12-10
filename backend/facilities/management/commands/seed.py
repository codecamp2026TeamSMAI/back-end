from datetime import datetime, time, timedelta, timezone
from decimal import Decimal

from django.conf import settings
from django.core.management import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone as django_timezone

from access.models import AccessCode
from accounts.models import User
from bookings.models import Reservation
from facilities.models import Facility, School, SchoolBlock

DEMO_PASSWORD = "demo1234"
LIVE_DEMO_CODE = "LVEF2345"
UTC = timezone.utc
SCHOOL_BLOCK_START = time(8)
SCHOOL_BLOCK_END = time(15)


class Command(BaseCommand):
    help = "Seed the database with Lublin demo data."

    def handle(self, *args: object, **options: object) -> None:
        schools = self._seed_schools()
        facilities = self._seed_facilities(schools)
        self._seed_school_blocks(facilities)
        users = self._seed_users(schools)
        reservations, access_codes = self._seed_reservations(users, facilities)
        self._print_credentials(users, access_codes)
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(schools)} schools, {len(facilities)} facilities, "
                f"{len(reservations)} reservations, and {len(access_codes)} "
                "access codes."
            )
        )

    def _seed_schools(self) -> dict[str, School]:
        schools = (
            (
                "sp23",
                "Szkoła Podstawowa nr 23",
                "ul. Podzamcze 9, 20-126 Lublin",
            ),
            (
                "sp50",
                "Szkoła Podstawowa nr 50",
                "ul. Roztocze 14, 20-722 Lublin",
            ),
            (
                "sp5",
                "Szkoła Podstawowa nr 5",
                "ul. Smyczkowa 3, 20-844 Lublin",
            ),
        )
        seeded: dict[str, School] = {}
        for key, name, address in schools:
            school, _ = School.objects.get_or_create(
                name=name,
                defaults={"address": address},
            )
            if school.address != address:
                school.address = address
                school.save(update_fields=["address"])
            seeded[key] = school
        return seeded

    def _seed_facilities(self, schools: dict[str, School]) -> dict[str, Facility]:
        facilities = (
            (
                "pool",
                "Basen szkolny SP nr 23",
                "sp23",
                Facility.FacilityType.POOL,
                "ul. Podzamcze 9, 20-126 Lublin",
                Decimal("51.250300"),
                Decimal("22.572100"),
                Decimal("90.00"),
            ),
            (
                "orlik_husarska",
                "Orlik przy ul. Husarskiej",
                "sp50",
                Facility.FacilityType.ORLIK,
                "ul. Husarska 1, 20-331 Lublin",
                Decimal("51.228600"),
                Decimal("22.555100"),
                Decimal("0.00"),
            ),
            (
                "orlik_smyczkowa",
                "Orlik przy ul. Smyczkowej",
                "sp5",
                Facility.FacilityType.ORLIK,
                "ul. Smyczkowa 3, 20-844 Lublin",
                Decimal("51.245600"),
                Decimal("22.541800"),
                Decimal("0.00"),
            ),
            (
                "gym_sp23",
                "Sala gimnastyczna SP nr 23",
                "sp23",
                Facility.FacilityType.GYM,
                "ul. Podzamcze 9, 20-126 Lublin",
                Decimal("51.250400"),
                Decimal("22.572200"),
                Decimal("80.00"),
            ),
            (
                "gym_sp5",
                "Sala sportowa SP nr 5",
                "sp5",
                Facility.FacilityType.GYM,
                "ul. Smyczkowa 3, 20-844 Lublin",
                Decimal("51.245700"),
                Decimal("22.541900"),
                Decimal("75.00"),
            ),
        )
        seeded: dict[str, Facility] = {}
        for (
            key,
            name,
            school_key,
            facility_type,
            address,
            latitude,
            longitude,
            price,
        ) in facilities:
            facility, _ = Facility.objects.get_or_create(
                school=schools[school_key],
                name=name,
                defaults={
                    "type": facility_type,
                    "address": address,
                    "lat": latitude,
                    "lng": longitude,
                    "price_per_hour": price,
                },
            )
            defaults = {
                "type": facility_type,
                "address": address,
                "lat": latitude,
                "lng": longitude,
                "price_per_hour": price,
            }
            if any(
                getattr(facility, field) != value for field, value in defaults.items()
            ):
                for field, value in defaults.items():
                    setattr(facility, field, value)
                facility.save(update_fields=list(defaults))
            seeded[key] = facility
        return seeded

    def _seed_school_blocks(self, facilities: dict[str, Facility]) -> None:
        for facility in facilities.values():
            for weekday in range(5):
                SchoolBlock.objects.get_or_create(
                    facility=facility,
                    weekday=weekday,
                    start_time=SCHOOL_BLOCK_START,
                    end_time=SCHOOL_BLOCK_END,
                )

    def _seed_users(self, schools: dict[str, School]) -> dict[str, User]:
        user_specs = (
            ("mosir_admin", User.Role.MOSIR_ADMIN, None),
            ("school_admin_1", User.Role.SCHOOL_ADMIN, schools["sp23"]),
            ("school_admin_2", User.Role.SCHOOL_ADMIN, schools["sp50"]),
            ("school_admin_3", User.Role.SCHOOL_ADMIN, schools["sp5"]),
            ("resident_1", User.Role.RESIDENT, schools["sp23"]),
            ("resident_2", User.Role.RESIDENT, schools["sp23"]),
            ("resident_3", User.Role.RESIDENT, schools["sp50"]),
            ("resident_4", User.Role.RESIDENT, schools["sp5"]),
        )
        users: dict[str, User] = {}
        for username, role, school in user_specs:
            user, _ = User.objects.get_or_create(
                username=username,
                defaults={
                    "email": f"{username}@example.com",
                    "role": role,
                    "school": school,
                },
            )
            update_fields: list[str] = []
            if user.role != role:
                user.role = role
                update_fields.append("role")
            if user.school_id != (school.pk if school is not None else None):
                user.school = school
                update_fields.append("school")
            if not user.check_password(DEMO_PASSWORD):
                user.set_password(DEMO_PASSWORD)
                update_fields.append("password")
            if update_fields:
                user.save(update_fields=update_fields)
            users[username] = user
        return users

    def _seed_reservations(
        self,
        users: dict[str, User],
        facilities: dict[str, Facility],
    ) -> tuple[list[Reservation], list[AccessCode]]:
        now = django_timezone.now()
        samples = (
            (
                "resident_1",
                "gym_sp23",
                datetime(2027, 1, 11, 16, tzinfo=UTC),
                Reservation.Status.PAID,
                None,
                "DEMN2345",
            ),
            (
                "resident_2",
                "gym_sp5",
                datetime(2027, 1, 12, 16, tzinfo=UTC),
                Reservation.Status.PENDING,
                now + timedelta(minutes=settings.HOLD_MINUTES),
                None,
            ),
            (
                "resident_3",
                "orlik_smyczkowa",
                datetime(2027, 1, 13, 16, tzinfo=UTC),
                Reservation.Status.EXPIRED,
                now - timedelta(minutes=1),
                None,
            ),
        )
        reservations: list[Reservation] = []
        access_codes: list[AccessCode] = []
        for (
            user_key,
            facility_key,
            start,
            reservation_status,
            expires_at,
            code,
        ) in samples:
            reservation = self._get_or_create_reservation(
                users[user_key],
                facilities[facility_key],
                start,
                reservation_status,
                expires_at,
            )
            reservations.append(reservation)
            if code is not None:
                access_codes.append(self._get_or_create_code(reservation, code))

        live_reservation, live_code = self._seed_live_reservation(
            users["resident_4"],
            facilities["pool"],
            now,
        )
        reservations.append(live_reservation)
        access_codes.append(live_code)
        return reservations, access_codes

    def _get_or_create_reservation(
        self,
        user: User,
        facility: Facility,
        start: datetime,
        reservation_status: str,
        expires_at: datetime | None,
    ) -> Reservation:
        reservation, created = Reservation.objects.get_or_create(
            user=user,
            facility=facility,
            start=start,
            defaults={
                "end": start + timedelta(hours=1),
                "status": reservation_status,
                "expires_at": expires_at,
                "price": facility.price_per_hour,
            },
        )
        if not created:
            reservation.end = start + timedelta(hours=1)
            reservation.status = reservation_status
            reservation.expires_at = expires_at
            reservation.price = facility.price_per_hour
            reservation.save(update_fields=["end", "status", "expires_at", "price"])
        return reservation

    def _get_or_create_code(
        self,
        reservation: Reservation,
        code: str,
    ) -> AccessCode:
        valid_from = reservation.start - timedelta(minutes=settings.CODE_GRACE_MINUTES)
        access_code, created = AccessCode.objects.get_or_create(
            reservation=reservation,
            defaults={
                "code": code,
                "valid_from": valid_from,
                "valid_until": reservation.end,
                "status": AccessCode.Status.ACTIVE,
            },
        )
        if not created:
            access_code.valid_from = valid_from
            access_code.valid_until = reservation.end
            access_code.status = AccessCode.Status.ACTIVE
            access_code.save(update_fields=["valid_from", "valid_until", "status"])
        return access_code

    def _seed_live_reservation(
        self,
        user: User,
        facility: Facility,
        now: datetime,
    ) -> tuple[Reservation, AccessCode]:
        start = now + timedelta(minutes=2)
        end = start + timedelta(hours=1)
        with transaction.atomic():
            live_code = (
                AccessCode.objects.select_related("reservation")
                .filter(code=LIVE_DEMO_CODE)
                .first()
            )
            if live_code is not None:
                reservation = live_code.reservation
                if (
                    reservation.user_id != user.pk
                    or reservation.facility_id != facility.pk
                ):
                    raise CommandError(
                        f"Access code {LIVE_DEMO_CODE} is already assigned."
                    )
                reservation.start = start
                reservation.end = end
                reservation.status = Reservation.Status.PAID
                reservation.expires_at = None
                reservation.price = facility.price_per_hour
                reservation.save(
                    update_fields=[
                        "start",
                        "end",
                        "status",
                        "expires_at",
                        "price",
                    ]
                )
                live_code.valid_from = start - timedelta(
                    minutes=settings.CODE_GRACE_MINUTES
                )
                live_code.valid_until = end
                live_code.status = AccessCode.Status.ACTIVE
                live_code.save(update_fields=["valid_from", "valid_until", "status"])
                return reservation, live_code

            reservation = self._get_or_create_reservation(
                user,
                facility,
                start,
                Reservation.Status.PAID,
                None,
            )
            return reservation, self._get_or_create_code(reservation, LIVE_DEMO_CODE)

    def _print_credentials(
        self,
        users: dict[str, User],
        access_codes: list[AccessCode],
    ) -> None:
        self.stdout.write("Demo login credentials:")
        for username in users:
            self.stdout.write(f"  {username}: {DEMO_PASSWORD}")
        self.stdout.write("Demo access codes:")
        for access_code in access_codes:
            self.stdout.write(
                f"  {access_code.reservation.facility.name}: {access_code.code}"
            )
