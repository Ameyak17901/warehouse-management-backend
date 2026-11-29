from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health_check, name="health-check"),
    path("auth/login/", views.login_view, name="auth-login"),
    path("auth/logout/", views.logout_view, name="auth-logout"),
    path("auth/me/", views.me_view, name="auth-me"),
    path("warehouse/map/", views.warehouse_map_view, name="warehouse-map"),
    path("warehouse/load/", views.load_pallet_view, name="warehouse-load"),
    path("warehouse/unload/", views.unload_pallet_view, name="warehouse-unload"),
    path("shuttle/", views.shuttle_status_view, name="shuttle-status"),
    path("auditor/dashboard/", views.auditor_dashboard_view, name="auditor-dashboard"),
    path("admin/users/", views.AdminUserListCreateView.as_view(), name="admin-users"),
    path(
        "admin/users/<int:pk>/",
        views.AdminUserDetailView.as_view(),
        name="admin-user-detail",
    ),
]
