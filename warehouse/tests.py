import os
from unittest.mock import patch

from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from warehouse.models import DailyOccupancySnapshot, Location, Pallet, Shuttle, User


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
        self.assertEqual(Location.objects.count(), 25)
        self.assertEqual(Shuttle.objects.count(), 1)
        self.assertEqual(DailyOccupancySnapshot.objects.count(), 7)
        self.assertEqual(Pallet.objects.count(), 8)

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


class WarehouseAPITests(APITestCase):
    def setUp(self):
        env_vars = {
            "EVAL_ADMIN_USERNAME": "demo_admin",
            "EVAL_ADMIN_PASSWORD": "admin-password-123",
            "EVAL_AUDITOR_USERNAME": "demo_auditor",
            "EVAL_AUDITOR_PASSWORD": "auditor-password-123",
            "EVAL_TECHNICIAN_USERNAME": "demo_technician",
            "EVAL_TECHNICIAN_PASSWORD": "tech-password-123",
        }
        with patch.dict(os.environ, env_vars, clear=False):
            call_command("seed_demo")

        self.admin = User.objects.get(username="demo_admin")
        self.auditor = User.objects.get(username="demo_auditor")
        self.technician = User.objects.get(username="demo_technician")

    def _auth(self, username: str, password: str) -> str:
        res = self.client.post(
            reverse("auth-login"),
            {"username": username, "password": password},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        token = res.json()["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        return token

    def test_auth_login_me_and_logout(self):
        bad = self.client.post(
            reverse("auth-login"),
            {"username": "demo_admin", "password": "wrong-password"},
            format="json",
        )
        self.assertEqual(bad.status_code, status.HTTP_401_UNAUTHORIZED)

        self._auth("demo_technician", "tech-password-123")
        me = self.client.get(reverse("auth-me"))
        self.assertEqual(me.status_code, status.HTTP_200_OK)
        self.assertEqual(me.json()["role"], User.Role.TECHNICIAN)

        logout = self.client.post(reverse("auth-logout"))
        self.assertEqual(logout.status_code, status.HTTP_200_OK)

        me_after = self.client.get(reverse("auth-me"))
        self.assertEqual(me_after.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_rbac_permissions_matrix(self):
        # Unauthenticated rejected
        self.assertEqual(
            self.client.get(reverse("warehouse-map")).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # Auditor: read-only + auditor dashboard, no load/unload/admin
        self._auth("demo_auditor", "auditor-password-123")
        self.assertEqual(self.client.get(reverse("warehouse-map")).status_code, 200)
        self.assertEqual(self.client.get(reverse("shuttle-status")).status_code, 200)
        self.assertEqual(self.client.get(reverse("auditor-dashboard")).status_code, 200)
        self.assertEqual(
            self.client.post(reverse("warehouse-load"), {}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(reverse("warehouse-unload"), {}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(self.client.get(reverse("admin-users")).status_code, 403)

        # Technician: map + shuttle + load/unload, no auditor dashboard or admin
        self._auth("demo_technician", "tech-password-123")
        self.assertEqual(self.client.get(reverse("warehouse-map")).status_code, 200)
        self.assertEqual(self.client.get(reverse("shuttle-status")).status_code, 200)
        self.assertEqual(self.client.get(reverse("auditor-dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin-users")).status_code, 403)

    def test_load_and_unload_workflow_and_validations(self):
        self._auth("demo_technician", "tech-password-123")

        # Cannot load into A1 transfer point
        res_a1 = self.client.post(
            reverse("warehouse-load"),
            {
                "pallet_number": "PLT-9001",
                "barcode": "9991",
                "item_name": "Test Box",
                "quantity": 5,
                "destination_location": "A1",
            },
            format="json",
        )
        self.assertEqual(res_a1.status_code, status.HTTP_400_BAD_REQUEST)

        # Cannot load into already occupied B1
        res_occ = self.client.post(
            reverse("warehouse-load"),
            {
                "pallet_number": "PLT-9002",
                "barcode": "9992",
                "item_name": "Test Box",
                "quantity": 5,
                "destination_location": "B1",
            },
            format="json",
        )
        self.assertEqual(res_occ.status_code, status.HTTP_400_BAD_REQUEST)

        # Load into free E5 succeeds
        res_load = self.client.post(
            reverse("warehouse-load"),
            {
                "pallet_number": "PLT-9003",
                "barcode": "9993",
                "item_name": "Precision Gearbox",
                "quantity": 12,
                "destination_location": "E5",
            },
            format="json",
        )
        self.assertEqual(res_load.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_load.json()["summary"]["occupied_count"], 9)
        self.assertEqual(res_load.json()["summary"]["free_count"], 15)

        # Unload E5 succeeds and frees location
        res_unload = self.client.post(
            reverse("warehouse-unload"),
            {"location_code": "E5"},
            format="json",
        )
        self.assertEqual(res_unload.status_code, status.HTTP_200_OK)
        self.assertEqual(res_unload.json()["summary"]["occupied_count"], 8)
        self.assertEqual(res_unload.json()["summary"]["free_count"], 16)

        # Unloading E5 again fails cleanly
        res_unload_again = self.client.post(
            reverse("warehouse-unload"),
            {"location_code": "E5"},
            format="json",
        )
        self.assertEqual(res_unload_again.status_code, status.HTTP_400_BAD_REQUEST)

    def test_auditor_dashboard_and_admin_user_management(self):
        self._auth("demo_auditor", "auditor-password-123")
        dash = self.client.get(reverse("auditor-dashboard"))
        self.assertEqual(dash.status_code, status.HTTP_200_OK)
        payload = dash.json()
        self.assertEqual(payload["summary"]["total_storage"], 24)
        self.assertEqual(len(payload["history"]), 7)
        self.assertEqual(len(payload["pallets"]), 8)

        # Admin user management
        self._auth("demo_admin", "admin-password-123")
        create_res = self.client.post(
            reverse("admin-users"),
            {
                "username": "new_tech",
                "password": "new-password-123",
                "role": User.Role.TECHNICIAN,
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        new_user_id = create_res.json()["id"]

        # Update role to AUDITOR
        patch_res = self.client.patch(
            reverse("admin-user-detail", kwargs={"pk": new_user_id}),
            {"role": User.Role.AUDITOR},
            format="json",
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.json()["role"], User.Role.AUDITOR)

        # Cannot delete self
        self_del = self.client.delete(
            reverse("admin-user-detail", kwargs={"pk": self.admin.pk})
        )
        self.assertEqual(self_del.status_code, status.HTTP_400_BAD_REQUEST)

        # Delete created user
        del_res = self.client.delete(
            reverse("admin-user-detail", kwargs={"pk": new_user_id})
        )
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)
