import os
from unittest.mock import patch

from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from warehouse.models import User


class HealthCheckTests(APITestCase):
    def test_health_check_returns_ok_without_auth(self):
        response = self.client.get(reverse("health-check"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.json(),
            {"status": "ok", "database": "connected"},
        )


class SeedDemoAndAdminLoginTests(APITestCase):
    def test_seed_demo_is_idempotent_and_admin_can_login(self):
        env_vars = {
            "EVAL_ADMIN_USERNAME": "demo_admin",
            "EVAL_ADMIN_PASSWORD": "test-admin-password-123",
            "EVAL_AUDITOR_USERNAME": "demo_auditor",
            "EVAL_AUDITOR_PASSWORD": "test-auditor-password-123",
            "EVAL_TECHNICIAN_USERNAME": "demo_technician",
            "EVAL_TECHNICIAN_PASSWORD": "test-tech-password-123",
        }
        with patch.dict(os.environ, env_vars, clear=False):
            call_command("seed_demo")
            call_command("seed_demo")

        self.assertEqual(User.objects.count(), 3)
        admin_user = User.objects.get(username="demo_admin")
        self.assertTrue(admin_user.is_staff)
        self.assertTrue(admin_user.is_superuser)
        self.assertEqual(admin_user.role, User.Role.ADMIN)

        response = self.client.post(
            "/admin/login/?next=/admin/",
            {
                "username": "demo_admin",
                "password": "test-admin-password-123",
                "next": "/admin/",
            },
        )
        self.assertEqual(response.status_code, status.HTTP_302_FOUND)
        self.assertEqual(response["Location"], "/admin/")
