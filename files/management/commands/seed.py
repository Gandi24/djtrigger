import random
import uuid
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from files.models import File, FileVersion

CATEGORIES = ["report", "invoice", "contract", "memo", "presentation", "spreadsheet", "image", "archive"]
DEPARTMENTS = ["engineering", "sales", "marketing", "finance", "legal", "hr", "ops"]
TAGS = ["draft", "final", "reviewed", "approved", "archived", "confidential", "public", "internal"]
MIME_TYPES = ["application/pdf", "image/png", "image/jpeg", "text/csv", "application/json", "application/xml"]

NUM_FILES = 10_000
VERSIONS_PER_FILE = (1, 10)


class Command(BaseCommand):
    help = "Seed database with dummy files and file versions"

    def handle(self, *args, **options):
        self.stdout.write("Clearing existing data...")
        FileVersion.objects.all().delete()
        File.objects.all().delete()

        self.stdout.write(f"Creating {NUM_FILES} files with versions...")

        files = []
        versions = []
        now = timezone.now()

        for i in range(NUM_FILES):
            file = File(uuid=uuid.uuid4())
            files.append(file)

            if (i + 1) % 2000 == 0:
                self.stdout.write(f"  Prepared {i + 1}/{NUM_FILES} files...")

        File.objects.bulk_create(files, batch_size=2000)
        self.stdout.write(f"Inserted {NUM_FILES} files.")

        # Refresh to get PKs
        file_map = {f.uuid: f.pk for f in File.objects.only("pk", "uuid")}

        for i, file in enumerate(files):
            num_versions = random.randint(*VERSIONS_PER_FILE)
            base_time = now - timedelta(days=random.randint(30, 365))

            for v in range(num_versions):
                version_time = base_time + timedelta(hours=v * random.randint(1, 48))
                data = {
                    "category": random.choice(CATEGORIES),
                    "department": random.choice(DEPARTMENTS),
                    "tags": random.sample(TAGS, k=random.randint(1, 4)),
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

            if (i + 1) % 2000 == 0:
                self.stdout.write(f"  Prepared versions for {i + 1}/{NUM_FILES} files...")

        self.stdout.write(f"Inserting {len(versions)} versions...")
        FileVersion.objects.bulk_create(versions, batch_size=5000)
        self.stdout.write(self.style.SUCCESS(
            f"Done! Created {NUM_FILES} files with {len(versions)} total versions."
        ))
