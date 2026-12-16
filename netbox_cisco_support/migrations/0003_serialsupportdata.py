from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("netbox_cisco_support", "0002_mark_stub_model_private"),
    ]

    operations = [
        migrations.CreateModel(
            name="SerialSupportData",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ("serial", models.CharField(max_length=64, unique=True)),
                ("product", models.JSONField(blank=True, null=True)),
                ("eox", models.JSONField(blank=True, null=True)),
                ("coverage", models.JSONField(blank=True, null=True)),
                ("product_synced", models.DateTimeField(blank=True, null=True)),
                ("eox_synced", models.DateTimeField(blank=True, null=True)),
                ("coverage_synced", models.DateTimeField(blank=True, null=True)),
                ("created", models.DateTimeField(auto_now_add=True)),
                ("updated", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ("serial",),
                "default_permissions": (),
            },
        ),
    ]
