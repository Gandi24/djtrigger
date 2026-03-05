import random
import uuid
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from files.models import File, FileVersion

CATEGORIES = ["report", "invoice", "contract", "memo", "presentation", "spreadsheet", "image", "archive"]
DEPARTMENTS = ["engineering", "sales", "marketing", "finance", "legal", "hr", "ops"]
_STATUS_TAGS = [
    "draft", "final", "reviewed", "approved", "archived", "confidential",
    "public", "internal", "pending", "rejected", "signed", "expired",
    "active", "locked", "superseded", "in-review", "on-hold", "cancelled",
    "published", "redacted",
]
_PROJECT_TAGS = [f"project-{i:03d}" for i in range(1, 500)]
TAGS = _STATUS_TAGS + _PROJECT_TAGS  # ~519 tags
MIME_TYPES = ["application/pdf", "image/png", "image/jpeg", "text/csv", "application/json", "application/xml"]

NUM_FILES = 10_000
VERSIONS_PER_FILE = (1, 10)
FILE_BATCH_SIZE = 10_000


class Command(BaseCommand):
    help = "Seed database with dummy files and file versions"

    def add_arguments(self, parser):
        parser.add_argument("--files", type=int, default=NUM_FILES)

    def handle(self, *args, **options):
        num_files = options["files"]
        now = timezone.now()
        total_versions = 0

        self.stdout.write("Clearing existing data...")
        FileVersion.objects.all().delete()
        File.objects.all().delete()
        self.stdout.write(self.style.WARNING("Database cleared."))

        num_batches = (num_files + FILE_BATCH_SIZE - 1) // FILE_BATCH_SIZE
        self.stdout.write(f"Seeding {num_files:,} files in {num_batches} batches of {FILE_BATCH_SIZE:,}...\n")

        for batch_num, batch_start in enumerate(range(0, num_files, FILE_BATCH_SIZE), start=1):
            batch_end = min(batch_start + FILE_BATCH_SIZE, num_files)
            batch_size = batch_end - batch_start

            self.stdout.write(f"[{batch_num}/{num_batches}] Creating {batch_size:,} files...")
            files = [File(uuid=uuid.uuid4()) for _ in range(batch_size)]
            File.objects.bulk_create(files, batch_size=2000)

            self.stdout.write(f"[{batch_num}/{num_batches}] Fetching PKs...")
            file_uuids = [f.uuid for f in files]
            file_map = {
                f.uuid: f.pk
                for f in File.objects.filter(uuid__in=file_uuids).only("pk", "uuid")
            }

            self.stdout.write(f"[{batch_num}/{num_batches}] Building versions...")
            versions = []
            for file in files:
                num_versions = random.randint(*VERSIONS_PER_FILE)
                base_time = now - timedelta(days=random.randint(30, 365))

                for v in range(num_versions):
                    version_time = base_time + timedelta(hours=v * random.randint(1, 48))
                    data = {
                        "category": random.choice(CATEGORIES),
                        "department": random.choice(DEPARTMENTS),
                        "tags": random.sample(TAGS, k=random.randint(1, 2)),
                        "mime_type": random.choice(MIME_TYPES),
                        "size_bytes": random.randint(1024, 50_000_000),
                        "author": f"user_{random.randint(1, 200)}",
                        "title": f"Document {file.uuid.hex[:8]} v{v + 1}",
                        "description": f"Auto-generated version {v + 1} of file {file.uuid.hex[:8]}. "
                                       f"This document contains important information regarding "
                                       f"{random.choice(CATEGORIES)} materials for the "
                                       f"{random.choice(DEPARTMENTS)} department. " * 3,
                        "checksum": uuid.uuid4().hex,
                        "metadata": {
                            "page_count": random.randint(1, 500),
                            "language": random.choice(["en", "de", "fr", "es", "ja"]),
                            "version_note": f"Revision {v + 1}",
                        },
                    }
                    versions.append(FileVersion(
                        uuid=uuid.uuid4(),
                        file_id=file_map[file.uuid],
                        data=data,
                        created_at=version_time,
                    ))

            self.stdout.write(f"[{batch_num}/{num_batches}] Inserting {len(versions):,} versions...")
            FileVersion.objects.bulk_create(versions, batch_size=5000)
            total_versions += len(versions)

            pct = batch_end / num_files * 100
            self.stdout.write(self.style.SUCCESS(
                f"[{batch_num}/{num_batches}] ✓ {batch_end:,}/{num_files:,} files ({pct:.0f}%) — "
                f"{total_versions:,} versions total\n"
            ))

        self.stdout.write(self.style.SUCCESS(
            f"Done! Created {num_files:,} files with {total_versions:,} total versions."
        ))
