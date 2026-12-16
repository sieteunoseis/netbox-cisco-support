"""Bulk sync of Cisco product, EoX and coverage data into SerialSupportData.

Uses the batch endpoints (product info 5, EoX 20, coverage 75 serials per call), so a full sync of N serials
costs about N/5 + N/20 + N/75 API calls. Bugs and PSIRT advisories are per product/version, not per serial,
and stay on demand in the device tab.
"""

import logging
import time
from datetime import timedelta

from django.utils import timezone

from .cisco_client import get_client
from .models import SerialSupportData
from .serials import all_cisco_serials, plugin_config

logger = logging.getLogger(__name__)


def stored_max_age():
    """How old stored data may be before a page view re-fetches it.

    With the schedule off (sync_interval 0) the plugin is on demand: stored data lives only cache_timeout
    seconds, like the API cache did before 1.2.0. With a schedule, the job keeps it fresh; a view re-fetches
    only after two missed intervals (e.g. the worker is down).
    """
    conf = plugin_config()
    interval = int(conf.get("sync_interval", 1440) or 0)
    if interval > 0:
        return timedelta(minutes=interval * 2)
    return timedelta(seconds=int(conf.get("cache_timeout", 300) or 300))


def is_fresh(synced_at, now=None):
    """True when a *_synced timestamp is set and within stored_max_age()."""
    return bool(synced_at) and (now or timezone.now()) - synced_at <= stored_max_age()


def _coverage_record(item):
    """Coverage summary item, plus coverage_end_date (the field the status API and the tab use)."""
    if item is None:
        return None
    item = dict(item)
    item.setdefault("coverage_end_date", item.get("covered_product_line_end_date", ""))
    return item


def run_sync(serials=None, log=None, prune=None):
    """Fetch and store product, EoX and coverage data.

    Args:
        serials: serials to sync; None = every Cisco device serial in NetBox (a full sync).
        log: logger to report progress to (a JobRunner's logger records into the job log).
        prune: delete stored rows for serials no longer in NetBox; defaults to True for a full sync.

    Returns a summary dict (stored as the job's data).
    """
    log = log or logger
    started = time.monotonic()
    full = serials is None
    prune = full if prune is None else prune

    client = get_client()
    if not client:
        raise RuntimeError("Cisco Support API credentials not configured")

    serials = all_cisco_serials() if full else list(dict.fromkeys(s.strip() for s in serials if s and s.strip()))
    summary = {
        "serials": len(serials),
        "product": 0,
        "eox": 0,
        "coverage": 0,
        "covered": 0,
        "not_covered": 0,
        "created": 0,
        "pruned": 0,
        "api_calls": 0,
        "errors": [],
    }
    if not serials:
        log.info("No Cisco serial numbers to sync")
        return summary

    delay = float(plugin_config().get("sync_request_delay", 0.5) or 0)
    calls = 0
    real_request = client._make_request

    def counting_request(*args, **kwargs):
        nonlocal calls
        calls += 1
        return real_request(*args, **kwargs)

    client._make_request = counting_request

    log.info(f"Syncing {len(serials)} serial numbers")
    products = client.get_product_info_bulk(serials, delay=delay)
    log.info(f"Product info: {len(products['records'])} serials fetched, {len(products['errors'])} failed batches")
    eox = client.get_eox_by_serials(serials, delay=delay)
    log.info(f"EoX: {len(eox['records'])} serials fetched, {len(eox['errors'])} failed batches")
    coverage = client.get_coverage_summary_by_serials(serials, delay=delay)
    log.info(f"Coverage: {len(coverage['records'])} serials fetched, {len(coverage['errors'])} failed batches")

    now = timezone.now()
    existing = {row.serial: row for row in SerialSupportData.objects.filter(serial__in=serials)}
    for serial in serials:
        row = existing.get(serial)
        if row is None:
            row = SerialSupportData(serial=serial)
            summary["created"] += 1
        # Only overwrite a source that was fetched; a failed batch keeps the last good data.
        if serial in products["records"]:
            row.product = products["records"][serial]
            row.product_synced = now
            summary["product"] += 1
        if serial in eox["records"]:
            row.eox = eox["records"][serial]
            row.eox_synced = now
            summary["eox"] += 1
        if serial in coverage["records"]:
            row.coverage = _coverage_record(coverage["records"][serial])
            row.coverage_synced = now
            summary["coverage"] += 1
            if (row.coverage or {}).get("is_covered") == "YES":
                summary["covered"] += 1
            else:
                summary["not_covered"] += 1
        row.save()

    if prune:
        summary["pruned"], _ = SerialSupportData.objects.exclude(serial__in=serials).delete()
        if summary["pruned"]:
            log.info(f"Removed {summary['pruned']} serials no longer on any Cisco device")

    client._make_request = real_request
    summary["errors"] = products["errors"] + eox["errors"] + coverage["errors"]
    summary["api_calls"] = calls
    summary["duration"] = round(time.monotonic() - started, 1)
    for error in summary["errors"]:
        log.warning(error)
    log.info(
        f"Done in {summary['duration']}s with {calls} API calls: product {summary['product']}, "
        f"EoX {summary['eox']}, coverage {summary['coverage']} of {len(serials)} serials"
    )
    if summary["errors"] and not (summary["product"] or summary["eox"] or summary["coverage"]):
        raise RuntimeError(f"Sync failed: {summary['errors'][0]}")
    return summary
