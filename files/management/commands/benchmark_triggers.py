import random
import time
import uuid
from datetime import timedelta

import pgtrigger
from django.db import connection
from django.core.management.base import BaseCommand
from django.utils import timezone

from files.models import File, FileVersion

CATEGORIES = ["report", "invoice", "contract", "memo", "presentation", "spreadsheet", "image", "archive"]
DEPARTMENTS = ["engineering", "sales", "marketing", "finance", "legal", "hr", "ops"]
MIME_TYPES = ["application/pdf", "image/png", "image/jpeg", "text/csv", "application/json", "application/xml"]

DEFAULT_FILES = 10_000
DEFAULT_VERSIONS = 5


class Command(BaseCommand):
    help = "Benchmark pgtrigger overhead on bulk inserts"

    def add_arguments(self, parser):
        parser.add_argument("--files", type=int, default=DEFAULT_FILES)
        parser.add_argument("--versions", type=int, default=DEFAULT_VERSIONS)

    def handle(self, *args, **options):
        num_files = options["files"]
        num_versions = options["versions"]
        total_inserts = num_files * num_versions

        self.stdout.write(f"\nBenchmark: {num_files:,} files × {num_versions} versions = {total_inserts:,} inserts\n")

        # --- Setup: create files (not timed) ---
        self.stdout.write("Setting up files...")
        FileVersion.objects.all().delete()
        File.objects.all().delete()

        files = File.objects.bulk_create([File(uuid=uuid.uuid4()) for _ in range(num_files)])
        file_map = {f.uuid: f.pk for f in File.objects.filter(uuid__in=[f.uuid for f in files]).only("pk", "uuid")}
        self.stdout.write(self.style.SUCCESS(f"Created {num_files:,} files.\n"))

        versions = self._build_versions(files, file_map, num_versions)

        results = {}

        # --- Round 1: No triggers ---
        self._checkpoint("1/4", "No triggers")
        with pgtrigger.ignore(
            "files.FileVersion:update_file_latest_version",
            "files.FileVersion:annotate_file",
        ):
            t0 = time.perf_counter()
            FileVersion.objects.bulk_create(versions, batch_size=5000)
            results["none"] = time.perf_counter() - t0
        self.stdout.write(self.style.SUCCESS(f"  Done: {results['none']:.2f}s\n"))
        FileVersion.objects.all().delete()

        # --- Round 2: update_file_latest_version only ---
        self._checkpoint("2/4", "update_file_latest_version only")
        with pgtrigger.ignore("files.FileVersion:annotate_file"):
            t0 = time.perf_counter()
            FileVersion.objects.bulk_create(versions, batch_size=5000)
            results["latest"] = time.perf_counter() - t0
        self.stdout.write(self.style.SUCCESS(f"  Done: {results['latest']:.2f}s\n"))
        FileVersion.objects.all().delete()

        # --- Round 3: upsert_annotated_file only ---
        self._checkpoint("3/4", "upsert_annotated_file only")
        with pgtrigger.ignore("files.FileVersion:update_file_latest_version"):
            t0 = time.perf_counter()
            FileVersion.objects.bulk_create(versions, batch_size=5000)
            results["denorm"] = time.perf_counter() - t0
        self.stdout.write(self.style.SUCCESS(f"  Done: {results['denorm']:.2f}s\n"))
        FileVersion.objects.all().delete()

        # --- Round 4: Both triggers ---
        self._checkpoint("4/4", "Both triggers")
        t0 = time.perf_counter()
        FileVersion.objects.bulk_create(versions, batch_size=5000)
        results["both"] = time.perf_counter() - t0
        self.stdout.write(self.style.SUCCESS(f"  Done: {results['both']:.2f}s\n"))

        # --- Report ---
        self._report(results)

    def _checkpoint(self, label, description):
        self.stdout.write(f"[{label}] {description} — running CHECKPOINT...")
        with connection.cursor() as cursor:
            cursor.execute("CHECKPOINT")
        self.stdout.write(f"  Inserting...")

    def _build_versions(self, files, file_map, num_versions):
        now = timezone.now()
        versions = []
        for file in files:
            base_time = now - timedelta(days=random.randint(30, 365))
            for v in range(num_versions):
                version_time = base_time + timedelta(hours=v * random.randint(1, 48))
                versions.append(FileVersion(
                    uuid=uuid.uuid4(),
                    file_id=file_map[file.uuid],
                    data={
                        "category": random.choice(CATEGORIES),
                        "department": random.choice(DEPARTMENTS),
                        "tags": ["draft"],
                        "mime_type": random.choice(MIME_TYPES),
                        "size_bytes": random.randint(1024, 50_000_000),
                        "author": f"user_{random.randint(1, 200)}",
                        "title": f"Document {file.uuid.hex[:8]} v{v + 1}",
                        "description": f"Version {v + 1}",
                        "checksum": uuid.uuid4().hex,
                        "metadata": {"page_count": random.randint(1, 500)},
                    },
                    created_at=version_time,
                ))
        return versions

    def _report(self, results):
        baseline = results["none"]

        def fmt(t):
            if t == baseline:
                return f"{t:.2f}s  (baseline)"
            pct = (t - baseline) / baseline * 100
            return f"{t:.2f}s  +{pct:.0f}% (+{t - baseline:.2f}s)"

        width = 60
        self.stdout.write("-" * width)
        self.stdout.write(f"{'No triggers:':<32} {fmt(results['none'])}")
        self.stdout.write(f"{'update_file_latest_version:':<32} {fmt(results['latest'])}")
        self.stdout.write(f"{'annotate_file:':<32} {fmt(results['denorm'])}")
        self.stdout.write(f"{'Both triggers:':<32} {fmt(results['both'])}")
        self.stdout.write("-" * width + "\n")
