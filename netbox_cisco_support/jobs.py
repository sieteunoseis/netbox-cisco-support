"""Scheduled bulk sync of Cisco product, EoX and coverage data.

Settings (PLUGINS_CONFIG["netbox_cisco_support"]):
    sync_interval: minutes between runs (default 1440 = daily; 0 = manual "Sync now" only)
    sync_time:     "HH:MM" in NetBox's TIME_ZONE that the schedule is anchored to (default "02:00");
                   "" = first run as soon as the worker starts, then every sync_interval
    job_timeout:   seconds a run may take before the worker kills it (RQ's own default is 300)

The schedule is registered as a NetBox system job, so the RQ worker sets it up at startup. Changing either
setting and restarting the worker replaces the scheduled run.
"""

from datetime import datetime, timedelta

from django.utils import timezone
from netbox.jobs import JobRunner
from netbox.registry import registry

from .serials import plugin_config
from .sync import run_sync

_CONF = plugin_config()
SYNC_INTERVAL = int(_CONF.get("sync_interval", 1440) or 0)
SYNC_TIME = str(_CONF.get("sync_time", "02:00") or "").strip()
JOB_TIMEOUT = int(_CONF.get("job_timeout", 3600) or 3600)


def parse_sync_time(value):
    """'HH:MM' -> (hour, minute), or None when empty or malformed."""
    try:
        hour, minute = (int(part) for part in value.split(":", 1))
    except (AttributeError, ValueError):
        return None
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return hour, minute
    return None


def next_run_at(interval=SYNC_INTERVAL, sync_time=SYNC_TIME, now=None):
    """Next run on the grid anchored at today's sync_time and repeating every interval minutes.

    Returns None (start now) without a valid sync_time. Deterministic for a given grid slot, so a worker restart
    computes the same time as the scheduled job and NetBox's enqueue_once keeps it instead of replacing it.
    """
    hm = parse_sync_time(sync_time)
    if not hm or interval <= 0:
        return None
    now = now or timezone.now()
    local_now = timezone.localtime(now)
    anchor = timezone.make_aware(
        datetime(local_now.year, local_now.month, local_now.day, hm[0], hm[1]),
        timezone.get_current_timezone(),
    )
    step = timedelta(minutes=interval)
    earliest = now + timedelta(minutes=1)  # NetBox never schedules closer than a minute out
    run = anchor
    while run - step >= earliest:
        run -= step
    while run < earliest:
        run += step
    return run


class CiscoSupportSyncJob(JobRunner):
    class Meta:
        name = "Cisco Support sync"

    @classmethod
    def enqueue(cls, *args, **kwargs):
        # Every path (Sync now, system schedule, reschedule) goes through here; RQ reads job_timeout.
        kwargs.setdefault("job_timeout", JOB_TIMEOUT)
        return super().enqueue(*args, **kwargs)

    def run(self, *args, **kwargs):
        self.job.data = run_sync(log=self.logger)


if SYNC_INTERVAL > 0:
    # Like @system_job(interval=...), plus a schedule_at the worker passes to enqueue_once() at startup.
    _schedule = {"interval": SYNC_INTERVAL}
    _first = next_run_at()
    if _first:
        _schedule["schedule_at"] = _first
    registry["system_jobs"][CiscoSupportSyncJob] = _schedule
