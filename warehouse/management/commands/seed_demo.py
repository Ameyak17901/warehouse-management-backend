"""Management command to idempotently seed demo accounts."""

import os
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction

from warehouse.models import User


class Command(BaseCommand):
    """Create or update demo evaluation accounts idempotently."""

    help = "Idempotently seed demo Admin, Auditor, and Technician accounts."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        """Read EVAL_* env vars and ensure the three demo users exist."""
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
