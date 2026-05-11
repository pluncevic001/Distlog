"""
Health endpoint-i - javni, bez auth-a. /health je za dashboard,
/health/ready koriste peers za health check.
"""

import logging
import time

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from node.config import settings
from node.services.storage import storage
from node.services.replication import cluster_status

logger = logging.getLogger("distlog.health")

router = APIRouter(prefix="/health", tags=["health"])

_START_TIME: float = time.time()


@router.get(
    "",
    summary="Pun pregled stanja cvora",
)
async def health():
    uptime = time.time() - _START_TIME

    # Provjera da li baza odgovara - ako ne, cvor je degradiran
    try:
        pool = storage._pool
        if pool is None:
            node_status = "degraded"
        else:
            async with pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            node_status = "healthy"
    except Exception:
        node_status = "degraded"

    return {
        "status": node_status,
        "node_id": settings.NODE_ID,
        "uptime_seconds": round(uptime, 2),
        "cluster": cluster_status,
    }


@router.get(
    "/ready",
    summary="Readiness probe - provjera baze",
)
async def readiness():
    try:
        pool = storage._pool
        if pool is None:
            raise RuntimeError("Pool nije inicijalizovan")
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
    except Exception as exc:
        logger.warning("Readiness check pao: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"ready": False, "detail": str(exc)},
        )

    return {"ready": True}
