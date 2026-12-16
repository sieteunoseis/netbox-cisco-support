"""
URL patterns for NetBox Cisco Support Plugin.
"""

from django.urls import path

from .views import (
    CiscoSupportSettingsView,
    DeviceCiscoSupportContentView,
    DeviceSyncNowView,
    RunSyncNowView,
    SyncView,
    TestConnectionView,
)

urlpatterns = [
    path("settings/", CiscoSupportSettingsView.as_view(), name="settings"),
    path("test-connection/", TestConnectionView.as_view(), name="test_connection"),
    path("sync/", SyncView.as_view(), name="sync"),
    path("sync/run/", RunSyncNowView.as_view(), name="sync_run"),
    path("device/<int:pk>/sync/", DeviceSyncNowView.as_view(), name="device_sync"),
    path(
        "device/<int:pk>/content/",
        DeviceCiscoSupportContentView.as_view(),
        name="device_content",
    ),
]
