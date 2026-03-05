from uuid import UUID
from typing import Optional

from ninja import Router, Schema
from silk.profiling.profiler import silk_profile

from files.models import File, FileVersion

router = Router()


class FileOut(Schema):
    uuid: UUID
    current_file_version: Optional[UUID] = None

    @staticmethod
    def resolve_current_file_version(obj):
        if obj.latest_version_id is None:
            return None
        return obj.latest_version.uuid


class FileVersionOut(Schema):
    uuid: UUID
    data: dict
    created_at: str
    deleted_at: Optional[str] = None


@router.get("/", response=list[FileOut])
@silk_profile(name="v3 list_all_files")
def list_all_files(request):
    return File.objects.select_related("latest_version").all()


@router.get("/by-tags/{tags}", response=list[FileOut])
@silk_profile(name="v3 list_files by-tags")
def list_files(request, tags: str):
    tag_list = [t.strip() for t in tags.split(",")]
    return File.objects.select_related("latest_version").filter(
        latest_version__data__tags__contains=tag_list,
    )


@router.get("/versions/{version_uuid}", response=FileVersionOut)
@silk_profile(name="v3 get_file_version")
def get_file_version(request, version_uuid: UUID):
    return FileVersion.objects.get(uuid=version_uuid)
