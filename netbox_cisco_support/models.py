from django.db import models


class CiscoSupport(models.Model):
    """Unmanaged model to register custom permissions for the Cisco Support plugin."""

    # Excluded from NetBox's /core/system/ object-count loop; the model has no DB table.
    _netbox_private = True

    class Meta:
        managed = False
        default_permissions = ()
        permissions = (("configure_ciscosupport", "Can configure Cisco Support plugin settings"),)


class SerialSupportData(models.Model):
    """Cisco product, EoX and coverage data for one serial number, kept by the scheduled sync.

    Keyed by serial (not device) so stack members are covered and a device swap needs no migration of rows.
    A *_synced timestamp of NULL means that source has never been fetched for this serial.
    """

    serial = models.CharField(max_length=64, unique=True)
    product = models.JSONField(null=True, blank=True)
    eox = models.JSONField(null=True, blank=True)
    coverage = models.JSONField(null=True, blank=True)
    product_synced = models.DateTimeField(null=True, blank=True)
    eox_synced = models.DateTimeField(null=True, blank=True)
    coverage_synced = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    # Plugin cache table, not a NetBox object: no changelog, no /core/system/ count.
    _netbox_private = True

    class Meta:
        ordering = ("serial",)
        default_permissions = ()

    def __str__(self):
        return self.serial
