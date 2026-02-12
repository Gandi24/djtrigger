from uuid import UUID
from typing import Optional

from django.db.models import F, Subquery, OuterRef
from ninja import Router, Schema

from files.models import File, FileVersion

router = Router()


class FileOut(Schema):
    uuid: UUID
    current_file_version: Optional[UUID] = None

    @staticmethod
    def resolve_current_file_version(obj):
        versions = obj.versions.all()
        return versions[0].uuid if versions else None


class FileVersionOut(Schema):
    uuid: UUID
    data: dict
    created_at: str
    deleted_at: Optional[str] = None


@router.get("/", response=list[FileOut])
def list_all_files(request):
    return File.objects.with_current_version()


@router.get("/by-tags/{tags}", response=list[FileOut])
def list_files(request, tags: str):
    tag_list = [t.strip() for t in tags.split(",")]
    latest_version_id = Subquery(
        FileVersion.objects.filter(file_id=OuterRef("pk"))
        .order_by("-created_at")
        .values("pk")[:1]
    )
    return File.objects.with_current_version().annotate(
        _latest_vid=latest_version_id
    ).filter(
        versions__pk=F("_latest_vid"),
        versions__data__tags__contains=tag_list,
    )


@router.get("/versions/{version_uuid}", response=FileVersionOut)
def get_file_version(request, version_uuid: UUID):
    return FileVersion.objects.get(uuid=version_uuid)
