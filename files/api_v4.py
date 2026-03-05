from uuid import UUID

from ninja import Router, Schema
from silk.profiling.profiler import silk_profile

from files.models import AnnotatedFile

router = Router()


class FileOut(Schema):
    uuid: UUID
    tags: list[str]
    title: str
    author: str
    category: str
    checksum: str
    metadata: dict
    mime_type: str
    department: str
    size_bytes: int
    description: str



@router.get("/", response=list[FileOut])
@silk_profile(name="v4 list_all_files")
def list_all_files(request):
    return AnnotatedFile.objects.all()


@router.get("/{file_uuid}", response=FileOut)
@silk_profile(name="v4 get_file")
def get_file(request, file_uuid: UUID):
    return AnnotatedFile.objects.get(uuid=file_uuid)


@router.get("/by-tags/{tags}", response=list[FileOut])
@silk_profile(name="v4 list_files by-tags")
def list_files(request, tags: str):
    tag_list = [t.strip() for t in tags.split(",")]
    return AnnotatedFile.objects.filter(tags__contains=tag_list)
