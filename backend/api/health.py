import asyncio

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from logger import enhanced_logger

router = APIRouter()

CHECK_TIMEOUT_SECONDS = 5


async def _check_mongodb():
    from utils.database import get_database
    await get_database().command("ping")


async def _check_milvus():
    from services.milvus_service import get_milvus_manager
    manager = await get_milvus_manager()
    await manager.client.has_collection(collection_name=manager.COLLECTION_NAME)


async def _check_elasticsearch():
    from services.elastic_incident_service import es
    await asyncio.to_thread(es.info)


CHECKS = {"mongodb": _check_mongodb, "milvus": _check_milvus, "elasticsearch": _check_elasticsearch}
# Without these, document questions cannot be answered. Elasticsearch only affects incident search.
REQUIRED = {"mongodb", "milvus"}


async def _status(name: str, check) -> str:
    try:
        await asyncio.wait_for(check(), timeout=CHECK_TIMEOUT_SECONDS)
        return "ok"
    except Exception as e:
        # The reason can contain host names, so it goes to the log and not to the caller.
        enhanced_logger.warning(f"Readiness check failed for {name}: {type(e).__name__}: {e}")
        return "unavailable"


@router.get("/health/ready")
async def readiness():
    """Whether the services behind the API answer. 503 if a required one does not."""
    names = list(CHECKS)
    services = dict(zip(names, await asyncio.gather(*(_status(name, CHECKS[name]) for name in names))))
    ready = all(services.get(name) == "ok" for name in REQUIRED)
    return JSONResponse(status_code=200 if ready else 503, content={"ready": ready, "services": services})
