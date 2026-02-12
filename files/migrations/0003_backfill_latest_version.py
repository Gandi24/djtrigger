from django.db import migrations, models


def backfill_latest_version(apps, schema_editor):
    File = apps.get_model("files", "File")
    FileVersion = apps.get_model("files", "FileVersion")

    latest = (
        FileVersion.objects.filter(file=models.OuterRef("pk"))
        .order_by("-created_at")
        .values("pk")[:1]
    )
    File.objects.update(latest_version_id=models.Subquery(latest))


class Migration(migrations.Migration):

    dependencies = [
        ("files", "0002_file_latest_version_and_more"),
    ]

    operations = [
        migrations.RunPython(backfill_latest_version, migrations.RunPython.noop),
    ]
