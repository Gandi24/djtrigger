from django.urls import include, path
from ninja import NinjaAPI

from files.api_v1 import router as files_v1_router
from files.api_v2 import router as files_v2_router
from files.api_v3 import router as files_v3_router
from files.api_v4 import router as files_v4_router

api_v1 = NinjaAPI(version="1.0", urls_namespace="v1")
api_v1.add_router("/files", files_v1_router)

api_v2 = NinjaAPI(version="2.0", urls_namespace="v2")
api_v2.add_router("/files", files_v2_router)

api_v3 = NinjaAPI(version="3.0", urls_namespace="v3")
api_v3.add_router("/files", files_v3_router)

api_v4 = NinjaAPI(version="4.0", urls_namespace="v4")
api_v4.add_router("/files", files_v4_router)

urlpatterns = [
    path("api/v1/", api_v1.urls),
    path("api/v2/", api_v2.urls),
    path("api/v3/", api_v3.urls),
    path("api/v4/", api_v4.urls),
    path("silk/", include("silk.urls", namespace="silk")),
]
