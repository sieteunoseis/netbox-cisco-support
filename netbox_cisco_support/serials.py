"""Which serial numbers the plugin looks up, shared by the device tab and the sync job."""

import re

from django.conf import settings


def plugin_config():
    return settings.PLUGINS_CONFIG.get("netbox_cisco_support", {})


def parse_serials(serial_field):
    """
    Parse serial number field which may contain comma-separated stack members.

    Args:
        serial_field: Device serial field value (e.g., "FCW2220G1DM, FCW2221E03P")

    Returns:
        List of serial numbers, with primary first.
    """
    if not serial_field:
        return []
    return [s.strip() for s in serial_field.split(",") if s.strip()]


def get_stack_serials(device):
    """
    Get additional stack member serial numbers from custom fields.

    This is a fallback when device.serial doesn't contain comma-separated values.

    Checks custom fields: 'stack_serials', 'stack_members', 'member_serials'

    Returns list of additional serial numbers.
    """
    if not hasattr(device, "custom_field_data") or not device.custom_field_data:
        return []

    for field in ["stack_serials", "stack_members", "member_serials"]:
        if field in device.custom_field_data and device.custom_field_data[field]:
            value = str(device.custom_field_data[field])
            return [s.strip() for s in re.split(r"[,;\s]+", value) if s.strip()]

    return []


def device_serials(device):
    """(primary serial, [stack member serials]) as the device tab shows them."""
    all_serials = parse_serials(device.serial)
    primary = all_serials[0] if all_serials else (device.serial or "").strip()
    stack = all_serials[1:] if len(all_serials) > 1 else get_stack_serials(device)
    return primary, [s for s in stack if s != primary]


def cisco_devices():
    """Devices whose manufacturer matches manufacturer_pattern and that have a serial."""
    from dcim.models import Device

    pattern = plugin_config().get("manufacturer_pattern", r"cisco")
    return (
        Device.objects.filter(device_type__manufacturer__name__iregex=pattern, serial__gt="")
        .select_related("device_type__manufacturer")
        .only("serial", "custom_field_data", "device_type")
    )


def all_cisco_serials():
    """Every primary and stack-member serial of every Cisco device, de-duplicated, in a stable order."""
    seen = {}
    for device in cisco_devices():
        primary, stack = device_serials(device)
        for serial in [primary, *stack]:
            if serial:
                seen.setdefault(serial, None)
    return list(seen)
