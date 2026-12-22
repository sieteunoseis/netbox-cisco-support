"""
Views for NetBox Cisco Support Plugin.
"""

import logging
import re
from datetime import timedelta

from dcim.models import Device
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views import View
from netbox.views.generic import ObjectView
from utilities.views import ViewTab, register_model_view

from . import __version__
from .cisco_client import get_client
from .forms import CiscoSupportSettingsForm
from .models import SerialSupportData
from .serials import device_serials, get_stack_serials, parse_serials  # noqa: F401
from .sync import is_fresh, run_sync

logger = logging.getLogger(__name__)

# Tab order on object pages; override with PLUGINS_CONFIG["netbox_cisco_support"]["tab_weight"]
TAB_WEIGHT = settings.PLUGINS_CONFIG.get("netbox_cisco_support", {}).get("tab_weight", 9003)


def should_show_cisco_support_tab(device):
    """
    Determine if the Cisco Support tab should be shown for a device.

    Requirements:
    1. Device must have a serial number
    2. Device must have a manufacturer matching the configured pattern (default: 'cisco')
    """
    config = settings.PLUGINS_CONFIG.get("netbox_cisco_support", {})
    pattern = config.get("manufacturer_pattern", r"cisco")

    # Must have a serial number
    if not device.serial:
        return False

    # Must have manufacturer matching pattern
    if not device.device_type or not device.device_type.manufacturer:
        return False

    manufacturer_name = device.device_type.manufacturer.name
    return bool(re.search(pattern, manufacturer_name, re.IGNORECASE))


def get_software_version(device):
    """
    Get software version from device custom fields or platform.

    Checks for:
    1. Custom field 'software_version' or 'sw_version'
    2. Device platform description
    """
    # Check custom fields
    if hasattr(device, "custom_field_data") and device.custom_field_data:
        for field in ["software_version", "sw_version", "ios_version", "version"]:
            if field in device.custom_field_data and device.custom_field_data[field]:
                return str(device.custom_field_data[field])

    # Check platform (sometimes includes version info)
    if device.platform and device.platform.name:
        # Try to extract version from platform name if it looks like a version
        match = re.search(r"(\d+\.\d+(?:\.\d+)?)", device.platform.name)
        if match:
            return match.group(1)

    return None


@register_model_view(Device, "cisco_support", path="cisco-support")
class DeviceCiscoSupportView(ObjectView):
    """Display Cisco Support information for a device with async loading."""

    queryset = Device.objects.all()
    template_name = "netbox_cisco_support/device_tab.html"
    tab = ViewTab(
        label="Cisco Support",
        weight=TAB_WEIGHT,
        permission="dcim.view_device",
        hide_if_empty=False,
        visible=should_show_cisco_support_tab,
    )

    def get(self, request, pk):
        """Render initial tab with loading spinner - content loads via htmx."""
        device = Device.objects.select_related("device_type__manufacturer", "platform").get(pk=pk)

        # Check if tab should be shown
        if not should_show_cisco_support_tab(device):
            return render(
                request,
                self.template_name,
                {
                    "object": device,
                    "tab": self.tab,
                    "show_tab": False,
                    "error": "Device does not meet requirements for Cisco Support lookup",
                },
            )

        # Render loading state - htmx will fetch content
        return render(
            request,
            self.template_name,
            {
                "object": device,
                "tab": self.tab,
                "show_tab": True,
                "loading": True,
            },
        )


class DeviceCiscoSupportContentView(LoginRequiredMixin, PermissionRequiredMixin, View):
    """HTMX endpoint that returns Cisco Support content for async loading."""

    # Read-only device data — must match the tab's permission (dcim.view_device) so
    # non-superusers can load content. Previously required the admin-only
    # configure_ciscosupport permission, which caused the spinner to hang for them.
    permission_required = "dcim.view_device"

    def get(self, request, pk, force_sync=False, sync_message=None):
        """Fetch Cisco Support data and return HTML content.

        Product info, EoX and coverage come from the stored sync data (SerialSupportData); serials not synced
        yet are fetched once in bulk and stored. force_sync re-fetches them (the tab's Sync now button).
        """
        device = Device.objects.select_related("device_type__manufacturer", "platform").get(pk=pk)

        # Get Cisco client
        client = get_client()
        if not client:
            return HttpResponse(
                render_to_string(
                    "netbox_cisco_support/device_tab_content.html",
                    {
                        "object": device,
                        "error": "Cisco Support API credentials not configured",
                    },
                    request=request,
                )
            )

        # Initialize data containers
        product_data = None
        eox_data = None
        bugs_data = None
        bugs_version_data = None
        psirt_data = None
        software_data = None
        coverage_data = None
        stack_coverage_data = None
        product_id = None
        software_version = None
        error = None

        # Get software version from custom fields or platform
        software_version = get_software_version(device)

        # Primary serial plus stack members: device.serial may hold "FCW2220G1DM, FCW2221E03P",
        # otherwise members come from a stack_serials custom field
        serial_number, stack_serials = device_serials(device)
        wanted = [serial_number] + stack_serials

        # Steps 1, 2 and 6: product info, EoX and coverage from stored sync data
        stored = {r.serial: r for r in SerialSupportData.objects.filter(serial__in=wanted)}
        primary = stored.get(serial_number)
        # Re-fetch when never synced or older than stored_max_age() (cache_timeout when sync_interval is 0)
        now = timezone.now()
        missing = force_sync or not (
            primary and is_fresh(primary.product_synced, now) and is_fresh(primary.eox_synced, now)
        )
        missing = missing or any(not (stored.get(s) and is_fresh(stored[s].coverage_synced, now)) for s in wanted)
        sync_errors = []
        if missing:
            try:
                sync_errors = run_sync(serials=wanted, prune=False)["errors"]
            except Exception as e:
                sync_errors = [str(e)]
            stored = {r.serial: r for r in SerialSupportData.objects.filter(serial__in=wanted)}
            primary = stored.get(serial_number)

        if not (primary and primary.product_synced):
            error = sync_errors[0] if sync_errors else "No Cisco product data for this serial number"
        else:
            if primary.product and not primary.product.get("ErrorResponse"):
                product_data = dict(primary.product)
                product_id = product_data.get("base_pid") or product_data.get("orderable_pid")
                product_data["synced"] = primary.product_synced
            if primary.eox:
                eox_data = dict(primary.eox[0])
                eox_data["synced"] = primary.eox_synced
            if primary.coverage:
                coverage_data = dict(primary.coverage)
                coverage_data["synced"] = primary.coverage_synced

        if stack_serials and not error:
            members = [stored[s].coverage for s in wanted if stored.get(s) and stored[s].coverage]
            if members:
                covered = sum(1 for m in members if m.get("is_covered") == "YES")
                stack_coverage_data = {
                    "members": members,
                    "total": len(members),
                    "covered": covered,
                    "not_covered": len(members) - covered,
                    "synced": min(stored[s].coverage_synced for s in wanted if stored.get(s) and stored[s].coverage),
                }

        # Get device type model as fallback product ID (e.g., "C9300-48P" from device type)
        device_type_model = None
        if device.device_type and device.device_type.model:
            device_type_model = device.device_type.model

        # Get cc_series custom field for product_name API (e.g., "Cisco Catalyst 9300 Series Switches")
        cc_series = None
        if hasattr(device, "custom_field_data") and device.custom_field_data:
            cc_series = device.custom_field_data.get("cc_series")

        # Step 3: Get general bugs (NOT version-specific) - by keyword or product_id
        # Note: Severity parameter removed - causes 500 errors on Cisco API
        # We filter client-side instead to get high severity bugs (1-3)
        bug_pid = product_id or device_type_model
        bugs_response = None

        # Approach 1: Keyword search using device type model (most reliable)
        if device_type_model and not error:
            bugs_response = client.get_bugs_by_keyword(device_type_model)

        # Approach 2: Fall back to product_id endpoint
        if (bugs_response is None or "error" in bugs_response) and bug_pid and not error:
            bugs_response = client.get_bugs_by_product(bug_pid)

        if bugs_response and "error" not in bugs_response:
            # Filter for high severity bugs (1-3) client-side
            all_bugs = bugs_response.get("bugs", [])
            high_severity_bugs = [b for b in all_bugs if b.get("severity") in ["1", "2", "3", 1, 2, 3]][:5]
            bugs_data = {
                "bugs": high_severity_bugs if high_severity_bugs else all_bugs[:5],
                "cached": bugs_response.get("cached", False),
            }

        # Step 3b: Get bugs by software version (try product_name first, then keyword)
        # Note: Severity parameter removed - causes 500 errors on Cisco API
        bugs_ver_response = None
        if software_version and not error:
            # Try product_name + affected_releases if cc_series available
            if cc_series:
                bugs_ver_response = client.get_bugs_by_product_name_and_version(cc_series, software_version)

            # Fall back to product_id + software_releases if available
            if (bugs_ver_response is None or "error" in bugs_ver_response) and bug_pid:
                bugs_ver_response = client.get_bugs_by_product_and_version(bug_pid, software_version)

        if bugs_ver_response and "error" not in bugs_ver_response:
            # Filter for high severity bugs (1-3) client-side
            all_ver_bugs = bugs_ver_response.get("bugs", [])
            high_severity_ver_bugs = [b for b in all_ver_bugs if b.get("severity") in ["1", "2", "3", 1, 2, 3]][:5]
            bugs_version_data = {
                "bugs": (high_severity_ver_bugs if high_severity_ver_bugs else all_ver_bugs[:5]),
                "version": software_version,
                "cached": bugs_ver_response.get("cached", False),
            }

        # Step 4: Get PSIRT advisories by product ID
        if product_id and not error:
            psirt_response = client.get_psirt_by_product(product_id)
            if "error" not in psirt_response:
                advisories = psirt_response.get("advisories", [])
                psirt_data = {
                    "advisories": advisories[:10],
                    "total": len(advisories),
                    "cached": psirt_response.get("cached", False),
                }

        # Step 5: Get software suggestions by product ID
        if product_id and not error:
            software_response = client.get_software_suggestions(product_id)
            if "error" not in software_response:
                software_data = software_response
                software_data["cached"] = software_response.get("cached", False)

        # Return just the content HTML for htmx to inject
        return HttpResponse(
            render_to_string(
                "netbox_cisco_support/device_tab_content.html",
                {
                    "object": device,
                    "error": error,
                    "serial_number": serial_number,
                    "product_id": product_id,
                    "cc_series": cc_series,
                    "software_version": software_version,
                    "product_data": product_data,
                    "eox_data": eox_data,
                    "bugs_data": bugs_data,
                    "bugs_version_data": bugs_version_data,
                    "psirt_data": psirt_data,
                    "software_data": software_data,
                    "coverage_data": coverage_data,
                    "stack_coverage_data": stack_coverage_data,
                    "can_sync": request.user.has_perm("dcim.change_device"),
                    "sync_message": sync_message,
                },
                request=request,
            )
        )


class CiscoSupportSettingsView(LoginRequiredMixin, PermissionRequiredMixin, View):
    """Plugin settings view."""

    permission_required = "dcim.view_device"
    template_name = "netbox_cisco_support/settings.html"

    def get(self, request):
        config = settings.PLUGINS_CONFIG.get("netbox_cisco_support", {})
        form = CiscoSupportSettingsForm(initial=dict(config))

        return render(
            request,
            self.template_name,
            {
                "form": form,
                "config": config,
                "plugin_version": __version__,
                "sync": sync_state(),
            },
        )


class TestConnectionView(LoginRequiredMixin, PermissionRequiredMixin, View):
    """Test Cisco API connection."""

    permission_required = "dcim.view_device"

    def get(self, request):
        from django.http import JsonResponse

        client = get_client()
        if not client:
            return JsonResponse(
                {
                    "success": False,
                    "message": "Cisco Support API credentials not configured",
                }
            )

        result = client.test_connection()
        return JsonResponse(result)


class DeviceSyncNowView(LoginRequiredMixin, PermissionRequiredMixin, View):
    """POST (htmx): re-fetch this device's product, EoX and coverage now, then re-render the tab content."""

    permission_required = "dcim.change_device"

    def post(self, request, pk):
        return DeviceCiscoSupportContentView().get(
            request, pk, force_sync=True, sync_message="Synced from Cisco just now."
        )


def worker_running() -> bool:
    """True when an RQ worker listens on the queue jobs go to (a second instance sharing the DB may have none)."""
    try:
        from django_rq import get_queue
        from rq import Worker

        return Worker.count(queue=get_queue("default")) > 0  # NetBox queues jobs without an object on "default"
    except Exception:
        return True  # can't tell: don't block the button


STALE_JOB_AGE = timedelta(hours=6)  # a pending/running job older than this was left behind by a dead worker


def sync_state():
    """Schedule, last/next/in-flight runs and stored-data counts for the Sync page and Settings page."""
    from core.choices import JobStatusChoices
    from core.models import Job

    from .jobs import JOB_TIMEOUT, SYNC_INTERVAL, SYNC_TIME, CiscoSupportSyncJob, parse_sync_time

    now = timezone.now()
    jobs = Job.objects.filter(name=CiscoSupportSyncJob.name, object_id__isnull=True)
    in_flight = jobs.filter(
        status__in=(JobStatusChoices.STATUS_PENDING, JobStatusChoices.STATUS_RUNNING),
        created__gt=now - STALE_JOB_AGE,
    ).first()
    last = jobs.exclude(status=JobStatusChoices.STATUS_SCHEDULED).order_by("-created").first()
    last_ok = jobs.filter(status=JobStatusChoices.STATUS_COMPLETED).order_by("-completed").first()
    rows = SerialSupportData.objects.all()
    counts = {
        "stored": rows.count(),
        "eox": sum(
            1
            for records in rows.exclude(eox__isnull=True).values_list("eox", flat=True)
            if any(r.get("EOLProductID") for r in records or [])
        ),
        "covered": rows.filter(coverage__is_covered="YES").count(),
        "not_covered": rows.filter(coverage__is_covered="NO").count(),
    }
    return {
        "job_name": CiscoSupportSyncJob.name,
        "interval": SYNC_INTERVAL,
        "sync_time": SYNC_TIME if parse_sync_time(SYNC_TIME) else "",
        "sync_time_invalid": bool(SYNC_TIME) and not parse_sync_time(SYNC_TIME),
        "timezone": timezone.get_current_timezone_name(),
        "job_timeout": JOB_TIMEOUT,
        "next": jobs.filter(status=JobStatusChoices.STATUS_SCHEDULED).order_by("scheduled").first(),
        "last": last,
        "last_ok": last_ok,
        "in_flight": in_flight,
        "worker": worker_running(),
        "counts": counts,
        "stale": bool(
            SYNC_INTERVAL
            and last_ok
            and last_ok.completed
            and now - last_ok.completed > timedelta(minutes=SYNC_INTERVAL * 2)
        ),
    }


class SyncView(LoginRequiredMixin, PermissionRequiredMixin, View):
    """Status of the scheduled Cisco Support sync: schedule, worker, last/next run, recent runs, Sync now."""

    permission_required = "dcim.view_device"

    def get(self, request):
        from core.choices import JobStatusChoices
        from core.models import Job

        state = sync_state()
        recent = list(
            Job.objects.filter(name=state["job_name"], object_id__isnull=True)
            .exclude(status=JobStatusChoices.STATUS_SCHEDULED)
            .order_by("-created")[:20]
        )
        return render(
            request,
            "netbox_cisco_support/sync.html",
            {
                "sync": state,
                "recent": recent,
                "auto_refresh": bool(state["in_flight"]),
                "can_run": request.user.has_perm("netbox_cisco_support.configure_ciscosupport"),
                "cache_timeout": settings.PLUGINS_CONFIG.get("netbox_cisco_support", {}).get("cache_timeout", 300),
            },
        )


class RunSyncNowView(LoginRequiredMixin, PermissionRequiredMixin, View):
    """POST: queue a full sync on the NetBox worker."""

    permission_required = "netbox_cisco_support.configure_ciscosupport"

    def post(self, request):
        from .jobs import CiscoSupportSyncJob

        state = sync_state()
        if not state["worker"]:
            messages.error(
                request,
                "No NetBox worker is running on this instance, so a queued sync would never start. "
                "Run 'manage.py cisco_support_sync' instead.",
            )
        elif state["in_flight"]:
            messages.info(request, f"A sync is already {state['in_flight'].status} (job #{state['in_flight'].pk}).")
        else:
            job = CiscoSupportSyncJob.enqueue(user=request.user)
            messages.success(request, f"Cisco Support sync queued (job #{job.pk}). It runs on the NetBox worker.")
        return redirect("plugins:netbox_cisco_support:sync")
