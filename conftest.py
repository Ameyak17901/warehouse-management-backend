"""Pytest configuration for the WMS Django backend."""

import os

import django


def pytest_configure() -> None:
    """Configure Django settings before pytest collects or runs tests."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "wms_api.settings")
    django.setup()
