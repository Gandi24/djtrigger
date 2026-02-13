import pgtrigger.compiler
import pgtrigger.migrations
from django.db import migrations


BACKFILL_SQL = """
INSERT INTO files_annotatedfile (
    file_id, uuid, tags, title, author, category,
    checksum, metadata, mime_type, department,
    size_bytes, description
)
SELECT DISTINCT ON (f.id)
    f.id,
    f.uuid,
    COALESCE(ARRAY(SELECT jsonb_array_elements_text(fv.data->'tags')), ARRAY[]::text[]),
    COALESCE(fv.data->>'title', ''),
    COALESCE(fv.data->>'author', ''),
    COALESCE(fv.data->>'category', ''),
    COALESCE(fv.data->>'checksum', ''),
    COALESCE(fv.data->'metadata', '{}'::jsonb),
    COALESCE(fv.data->>'mime_type', ''),
    COALESCE(fv.data->>'department', ''),
    COALESCE((fv.data->>'size_bytes')::bigint, 0),
    COALESCE(fv.data->>'description', '')
FROM files_file f
JOIN files_fileversion fv ON fv.file_id = f.id AND fv.deleted_at IS NULL
ORDER BY f.id, fv.created_at DESC
ON CONFLICT (file_id) DO NOTHING;
"""


class Migration(migrations.Migration):

    dependencies = [
        ("files", "0004_annotatedfile_fileversion_upsert_annotated_file_and_more"),
    ]

    operations = [
        migrations.RunSQL(BACKFILL_SQL, migrations.RunSQL.noop),
        pgtrigger.migrations.RemoveTrigger(
            model_name='fileversion',
            name='update_file_latest_version',
        ),
        pgtrigger.migrations.AddTrigger(
            model_name='fileversion',
            trigger=pgtrigger.compiler.Trigger(name='update_file_latest_version', sql=pgtrigger.compiler.UpsertTriggerSql(func='\n                    UPDATE files_file\n                    SET latest_version_id = NEW.id\n                    WHERE id = NEW.file_id;\n                    RETURN NULL;\n                ', hash='96037aa034db65780f413f914a6b93210b785884', operation='INSERT', pgid='pgtrigger_update_file_latest_version_f859b', table='files_fileversion', when='AFTER')),
        ),
    ]
