"""Run the Cisco Support bulk sync in this process (for instances without a NetBox worker)."""

import json
import logging

from django.core.management.base import BaseCommand

from netbox_cisco_support.sync import run_sync


class Command(BaseCommand):
    help = "Fetch product info, EoX and coverage for every Cisco serial in NetBox and store them"

    def add_arguments(self, parser):
        parser.add_argument("serials", nargs="*", help="Only these serial numbers (default: all Cisco devices)")

    def handle(self, *args, **options):
        log = logging.getLogger("netbox_cisco_support.sync")
        log.setLevel(logging.INFO)
        if not log.handlers:
            log.addHandler(logging.StreamHandler(self.stdout))
        summary = run_sync(serials=options["serials"] or None, log=log)
        self.stdout.write(json.dumps(summary, indent=2, default=str))
