import uuid

import pgtrigger
from django.db import models


class FileQuerySet(models.QuerySet):
    def with_current_version(self):
        from files.models import FileVersion
        return self.prefetch_related(
            models.Prefetch(
                "versions",
                queryset=FileVersion.objects.order_by("-created_at"),
            )
        )


class File(models.Model):
    objects = FileQuerySet.as_manager()
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    latest_version = models.ForeignKey(
        "FileVersion",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    @property
    def current_file_version(self):
        return self.versions.order_by('-created_at').first()


class FileVersion(models.Model):
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    file = models.ForeignKey(File, on_delete=models.CASCADE, related_name='versions')
    data = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        triggers = [
            pgtrigger.Trigger(
                name="update_file_latest_version",
                operation=pgtrigger.Insert,
                when=pgtrigger.After,
                func="""
                    UPDATE files_file
                    SET latest_version_id = NEW.id
                    WHERE id = NEW.file_id;
                """,
            ),
        ]
