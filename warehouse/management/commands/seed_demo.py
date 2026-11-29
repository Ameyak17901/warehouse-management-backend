"""Management command to idempotently seed demo accounts and warehouse data."""

import os
from datetime import timedelta
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from warehouse.models import (
    DailyOccupancySnapshot,
    Location,
    Pallet,
    PalletOperationLog,
    Shuttle,
    User,
)

SAMPLE_PALLETS = [
    ("PLT-1001", "890100100101", "Industrial Servo Motor", 12, "B1"),
    ("PLT-1002", "890100100102", "Hydraulic Valve Kit", 24, "C1"),
    ("PLT-1003", "890100100103", "Steel Fastener Crate", 150, "A2"),
    ("PLT-1004", "890100100104", "Optical Barcode Scanner", 30, "D2"),
    ("PLT-1005", "890100100105", "Lithium Battery Pack", 18, "B3"),
    ("PLT-1006", "890100100106", "PLC Control Module", 10, "E3"),
    ("PLT-1007", "890100100107", "Conveyor Roller Set", 40, "C4"),
    ("PLT-1008", "890100100108", "Safety Sensor Array", 25, "D5"),
]

# Reproducible 7-day occupancy counts (day -6 through today) out of 24 storage slots
SAMPLE_HISTORY_OCCUPIED = [10, 12, 11, 14, 13, 9, 8]


class Command(BaseCommand):
    """Create or update demo accounts and initial warehouse state idempotently."""

    help = "Idempotently seed demo users, 5x5 locations, shuttle, history, and sample pallets."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        self._seed_users()
        self._seed_locations()
        self._seed_shuttle()
        self._seed_history()
        self._seed_pallets()

    def _seed_users(self) -> None:
        demo_specs = [
            (
                os.getenv("EVAL_ADMIN_USERNAME", "demo_admin"),
                os.getenv("EVAL_ADMIN_PASSWORD", "DemoAdmin123!"),
                User.Role.ADMIN,
                True,
                True,
            ),
            (
                os.getenv("EVAL_AUDITOR_USERNAME", "demo_auditor"),
                os.getenv("EVAL_AUDITOR_PASSWORD", "DemoAuditor123!"),
                User.Role.AUDITOR,
                False,
                False,
            ),
            (
                os.getenv("EVAL_TECHNICIAN_USERNAME", "demo_technician"),
                os.getenv("EVAL_TECHNICIAN_PASSWORD", "DemoTech123!"),
                User.Role.TECHNICIAN,
                False,
                False,
            ),
        ]

        for username, password, role, is_staff, is_superuser in demo_specs:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "role": role,
                    "is_staff": is_staff,
                    "is_superuser": is_superuser,
                    "is_active": True,
                },
            )
            user.role = role
            user.is_staff = is_staff
            user.is_superuser = is_superuser
            user.is_active = True
            user.set_password(password)
            user.save()

            action = "Created" if created else "Updated"
            self.stdout.write(f"{action} demo user '{username}' ({role}).")

    def _seed_locations(self) -> None:
        for row in range(1, 6):
            for col in ("A", "B", "C", "D", "E"):
                code = f"{col}{row}"
                Location.objects.get_or_create(
                    code=code,
                    defaults={
                        "column": col,
                        "row": row,
                        "is_transfer_point": code == "A1",
                    },
                )

    def _seed_shuttle(self) -> None:
        Shuttle.objects.get_or_create(
            identifier="SHUTTLE-01",
            defaults={
                "status": "IDLE",
                "battery_percentage": 88,
            },
        )

    def _seed_history(self) -> None:
        today = timezone.localdate()
        for offset, occupied in enumerate(SAMPLE_HISTORY_OCCUPIED):
            day = today - timedelta(days=len(SAMPLE_HISTORY_OCCUPIED) - 1 - offset)
            DailyOccupancySnapshot.objects.get_or_create(
                date=day,
                defaults={
                    "occupied_count": occupied,
                    "free_count": 24 - occupied,
                    "total_capacity": 24,
                },
            )

    def _seed_pallets(self) -> None:
        if Pallet.objects.exists():
            return

        tech_username = os.getenv("EVAL_TECHNICIAN_USERNAME", "demo_technician")
        performer = User.objects.filter(username=tech_username).first()

        for pallet_number, barcode, item_name, quantity, loc_code in SAMPLE_PALLETS:
            location = Location.objects.get(code=loc_code)
            pallet = Pallet.objects.create(
                pallet_number=pallet_number,
                barcode=barcode,
                item_name=item_name,
                quantity=quantity,
                location=location,
                status=Pallet.Status.STORED,
            )
            PalletOperationLog.objects.create(
                operation_type=PalletOperationLog.OperationType.LOAD,
                pallet=pallet,
                location_code=loc_code,
                performed_by=performer,
            )
