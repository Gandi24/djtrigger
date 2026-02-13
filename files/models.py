import uuid

import pgtrigger
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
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
                    RETURN NULL;
                """,
            ),
            pgtrigger.Trigger(
                name="upsert_annotated_file",
                operation=pgtrigger.Insert | pgtrigger.Update,
                when=pgtrigger.After,
                func="""
                    WITH latest AS (
                        SELECT fv.id, fv.file_id, fv.data, f.uuid AS file_uuid
                        FROM files_fileversion fv
                        JOIN files_file f ON f.id = fv.file_id
                        WHERE fv.file_id = NEW.file_id
                          AND fv.deleted_at IS NULL
                        ORDER BY fv.created_at DESC
                        LIMIT 1
                    )
                    INSERT INTO files_annotatedfile (
                        file_id, uuid, tags, title, author, category,
                        checksum, metadata, mime_type, department,
                        size_bytes, description
                    )
                    SELECT
                        l.file_id,
                        l.file_uuid,
                        COALESCE(ARRAY(SELECT jsonb_array_elements_text(l.data->'tags')), ARRAY[]::text[]),
                        COALESCE(l.data->>'title', ''),
                        COALESCE(l.data->>'author', ''),
                        COALESCE(l.data->>'category', ''),
                        COALESCE(l.data->>'checksum', ''),
                        COALESCE(l.data->'metadata', '{}'::jsonb),
                        COALESCE(l.data->>'mime_type', ''),
                        COALESCE(l.data->>'department', ''),
                        COALESCE((l.data->>'size_bytes')::bigint, 0),
                        COALESCE(l.data->>'description', '')
                    FROM latest l
                    ON CONFLICT (file_id) DO UPDATE SET
                        uuid = EXCLUDED.uuid,
                        tags = EXCLUDED.tags,
                        title = EXCLUDED.title,
                        author = EXCLUDED.author,
                        category = EXCLUDED.category,
                        checksum = EXCLUDED.checksum,
                        metadata = EXCLUDED.metadata,
                        mime_type = EXCLUDED.mime_type,
                        department = EXCLUDED.department,
                        size_bytes = EXCLUDED.size_bytes,
                        description = EXCLUDED.description;
                    RETURN NULL;
                """,
            ),
        ]


class AnnotatedFile(models.Model):
    file = models.OneToOneField(File, primary_key=True, on_delete=models.CASCADE)
    uuid = models.UUIDField(editable=False)
    tags = ArrayField(models.CharField(max_length=255), default=list, blank=True)
    title = models.CharField(max_length=255, default="", blank=True)
    author = models.CharField(max_length=255, default="", blank=True)
    category = models.CharField(max_length=255, default="", blank=True)
    checksum = models.CharField(max_length=255, default="", blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    mime_type = models.CharField(max_length=255, default="", blank=True)
    department = models.CharField(max_length=255, default="", blank=True)
    size_bytes = models.BigIntegerField(default=0)
    description = models.TextField(default="", blank=True)

    class Meta:
        indexes = [
            GinIndex(fields=["tags"], name="idx_annotatedfile_tags_gin"),
        ]
