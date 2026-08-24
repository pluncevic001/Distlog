"""
Endpoint-i za primanje logova: od agenta (POST /logs), od peer cvora
(POST /logs/replicate) i interni catch-up endpoint (GET /logs/sync).
"""

import asyncio
import logging
import time
from datetime import datetime
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status

from node.config import settings
from node.models.log_entry import LogBatch
from node.services.auth import get_current_user, require_role
from node.services.rate_limiter import check_rate_limit
from node.services.replication import replication_service
from node.services.storage import storage

logger = logging.getLogger("distlog.ingest")

router = APIRouter(prefix="/logs", tags=["ingest"])


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Prima batch logova (samo agent rola)",
)
async def ingest_logs(
    batch: LogBatch,
    request: Request,
    current_user: Dict = Depends(require_role("agent")),
    _rate: None = Depends(check_rate_limit),
):
    start = time.perf_counter()

    accepted = await storage.save_logs(batch.entries, received_by=settings.NODE_ID)

    # Replikacija i WebSocket broadcast idu u background - agent vec ima
    # log perzistiran kod nas, ne treba da ceka peer ack.
    asyncio.create_task(replication_service.replicate(batch.entries))
    from node.routers.query import broadcast_logs
    asyncio.create_task(broadcast_logs(batch.entries))

    await storage.save_audit(
        actor=current_user["username"],
        action="ingest_logs",
        resource=f"batch:{len(batch.entries)}",
        ip_address=request.client.host if request.client else None,
        status="success",
        details={"count": len(batch.entries)},
    )

    elapsed = time.perf_counter() - start
    logger.info(
        "Primljeno %d logova za %.3fs (korisnik=%s)",
        accepted, elapsed, current_user["username"],
    )

    return {
        "accepted": accepted,
        "rejected": 0,
        "node_id": settings.NODE_ID,
        "elapsed_ms": round(elapsed * 1000, 2),
    }


# Interni endpoint koji peers zovu pri recovery-ju.
# Vraca logove sa received_at strogo vecim od datog timestamp-a.
@router.get(
    "/sync",
    summary="Catch-up sync za peer cvor (interno, X-Node-Key)",
)
async def sync_logs(
    since: datetime = Query(..., description="Logovi sa received_at > since"),
    limit: int = Query(1000, ge=1, le=5000),
    x_node_key: str = Header(..., alias="X-Node-Key"),
):
    if x_node_key != settings.CLUSTER_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Pogresan node key",
        )

    entries, next_cursor = await storage.get_logs_after(since, limit=limit)
    return {
        "node_id": settings.NODE_ID,
        "count": len(entries),
        "entries": [e.model_dump(mode="json") for e in entries],
        # None znaci "nema vise stranica". Klijent koristi ovo kao cursor
        # za sljedeci poziv da nastavi tacno gdje je stao.
        "next_cursor": next_cursor.isoformat() if next_cursor else None,
    }


@router.post(
    "/replicate",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Prima replikovane logove sa peer cvora (interno)",
)
async def replicate_logs(
    batch: LogBatch,
    request: Request,
    x_node_key: str = Header(..., alias="X-Node-Key"),
):
    if x_node_key != settings.CLUSTER_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Pogresan node key",
        )

    start = time.perf_counter()

    # Samo upisujemo lokalno - NE replicira se dalje, jer bi se vrtelo u krug.
    accepted = await storage.save_logs(batch.entries, received_by=settings.NODE_ID)

    from node.routers.query import broadcast_logs
    asyncio.create_task(broadcast_logs(batch.entries))

    elapsed = time.perf_counter() - start
    logger.info(
        "Replikovano %d logova za %.3fs (od=%s)",
        accepted, elapsed, request.client.host if request.client else "unknown",
    )

    return {
        "accepted": accepted,
        "rejected": 0,
        "node_id": settings.NODE_ID,
        "elapsed_ms": round(elapsed * 1000, 2),
    }
