"""
NetBox Cisco Support Plugin

Displays Cisco product information, bugs, EoX dates, and security advisories
for devices with valid serial numbers from Cisco manufacturer.
"""

from netbox.plugins import PluginConfig

__version__ = "1.2.2"


class CiscoSupportConfig(PluginConfig):
    """Plugin configuration for NetBox Cisco Support."""

    name = "netbox_cisco_support"
    verbose_name = "Cisco Support"
    description = (
        "Display Cisco Support information including product details, EoX dates, bugs, and security advisories"
    )
    version = __version__
    author = "Jeremy Worden"
    author_email = "jeremy.worden@gmail.com"
    base_url = "cisco-support"
    min_version = "4.0.0"
    max_version = "5.99"

    default_settings = {
        "top_level_menu": True,
        "tab_weight": 9003,
        "cisco_client_id": "",
        "cisco_client_secret": "",
        "manufacturer_pattern": r"cisco",
        "timeout": 30,
        "cache_timeout": 300,
        # Scheduled bulk sync of product info, EoX and coverage for every Cisco serial (stored in NetBox).
        # Minutes between runs; 0 = manual "Sync now" only. Set 0 on a second instance sharing the database.
        "sync_interval": 1440,
        # "HH:MM" in NetBox's TIME_ZONE the schedule is anchored to; "" = first run when the worker starts.
        "sync_time": "02:00",
        # Seconds between batch API calls during a sync (Cisco rate-limits bursts).
        "sync_request_delay": 0.5,
        # Seconds a sync may run before the worker kills it (RQ's own default is 300).
        "job_timeout": 3600,
    }

    def ready(self):
        super().ready()
        from . import jobs, widgets  # noqa: F401


config = CiscoSupportConfig
