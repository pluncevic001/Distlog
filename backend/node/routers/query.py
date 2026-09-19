"""
Query, stats i real-time WebSocket stream endpoint-i. Sve trazi rolu
analyst ili admin osim WebSocket-a koji ima eksplicitnu role provjeru.
"""

import asyncio
import json
import logging
import math
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Set

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)

from node.config import settings
from node.models.log_entry import LogQueryParams
from node.services.auth import get_current_user, require_role, verify_token
from node.services.storage import storage

logger = logging.getLogger("distlog.query")

router = APIRouter(prefix="/logs", tags=["query"])

# Set otvorenih WebSocket konekcija - svaka prima broadcast-ovane logove.
active_connections: Set[WebSocket] = set()


async def broadcast_logs(entries: list) -> None:
    """Salje nove logove svim povezanim WebSocket klijentima."""
    if not active_connections:
        return

    payload = json.dumps(
        [e if isinstance(e, dict) else e.model_dump(mode="json") for e in entries]
    )
    stale: Set[WebSocket] = set()

    for ws in active_connections:
        try:
            await ws.send_text(payload)
        except Exception:
            stale.add(ws)

    # Cleanup mrtvih konekcija da set ne raste beskonacno
    for ws in stale:
        active_connections.discard(ws)


# /logs/stats mora biti deklarisan pre /logs/{log_id} - inace bi FastAPI
# pokusao da parsuje "stats" kao UUID i dao 422.
@router.get(
    "/stats",
    summary="Agregirana statistika logova (zadnjih 24h)",
)
async def log_stats(
    current_user: Dict = Depends(require_role("analyst", "admin")),
):
    pool = storage._ensure_pool()

    since = datetime.now(timezone.utc) - timedelta(hours=24)
    today_start = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0,
    )

    async with pool.acquire() as conn:
        # Broj logova po nivou
        level_rows = await conn.fetch(
            "SELECT level, COUNT(*) AS cnt "
            "FROM log_entries WHERE timestamp >= $1 "
            "GROUP BY level ORDER BY cnt DESC",
            since,
        )

        # Top 5 izvora po broju ERROR logova
        top_error_rows = await conn.fetch(
            "SELECT source, COUNT(*) AS cnt "
            "FROM log_entries "
            "WHERE level = 'ERROR' AND timestamp >= $1 "
            "GROUP BY source ORDER BY cnt DESC LIMIT 5",
            since,
        )

        # Ukupno danas
        total_today: int = await conn.fetchval(
            "SELECT COUNT(*) FROM log_entries WHERE timestamp >= $1",
            today_start,
        )

        # Hourly bucketing za line chart u dashboardu
        hourly_rows = await conn.fetch(
            "SELECT date_trunc('hour', timestamp) AS hour, COUNT(*) AS cnt "
            "FROM log_entries WHERE timestamp >= $1 "
            "GROUP BY hour ORDER BY hour ASC",
            since,
        )

    await storage.save_audit(
        actor=current_user["username"],
        action="query_stats",
        resource="logs/stats",
        ip_address=None,
        status="success",
    )

    return {
        "levels": {row["level"]: row["cnt"] for row in level_rows},
        "top_error_sources": [
            {"source": row["source"], "count": row["cnt"]}
            for row in top_error_rows
        ],
        "total_today": total_today,
        "hourly": [
            {"hour": row["hour"].isoformat(), "count": row["cnt"]}
            for row in hourly_rows
        ],
    }


@router.get(
    "",
    summary="Pretraga logova sa filterima i paginacijom",
)
async def query_logs(
    current_user: Dict = Depends(require_role("analyst", "admin")),
    q: Optional[str] = Query(None),
    level: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    from_time: Optional[datetime] = Query(None, alias="from"),
    to_time: Optional[datetime] = Query(None, alias="to"),
    meta_key: Optional[str] = Query(None, description="JSON metadata kljuc"),
    meta_value: Optional[str] = Query(None, description="Vrijednost za meta_key"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
):
    params = LogQueryParams(
        q=q,
        level=level,
        source=source,
        from_time=from_time,
        to_time=to_time,
        meta_key=meta_key,
        meta_value=meta_value,
        page=page,
        page_size=page_size,
    )

    entries, total = await storage.query_logs(params)

    await storage.save_audit(
        actor=current_user["username"],
        action="query_logs",
        resource="logs",
        ip_address=None,
        status="success",
        details={"q": q, "level": level, "source": source, "results": total},
    )

    return {
        "total": total,
        "page": page,
        "pages": math.ceil(total / page_size) if total else 0,
        "entries": [e.model_dump(mode="json") for e in entries],
    }


@router.get(
    "/{log_id}",
    summary="Vraca jedan log po UUID-u",
)
async def get_log_by_id(
    log_id: uuid.UUID,
    current_user: Dict = Depends(require_role("analyst", "admin")),
):
    pool = storage._ensure_pool()

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, timestamp, level, message, source, node_id, "
            "metadata, received_at, received_by "
            "FROM log_entries WHERE id = $1",
            log_id,
        )

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Log {log_id} ne postoji",
        )

    import json as _json

    return {
        "id": str(row["id"]),
        "timestamp": row["timestamp"].isoformat(),
        "level": row["level"],
        "message": row["message"],
        "source": row["source"],
        "node_id": row["node_id"],
        "metadata": _json.loads(row["metadata"]) if row["metadata"] else None,
        "received_at": row["received_at"].isoformat(),
        "received_by": row["received_by"],
    }


@router.websocket("/stream")
async def log_stream(ws: WebSocket, token: str = Query(...)):
    """
    Real-time stream logova preko WebSocket-a. Smiju samo admin i analyst.
    Auth ide kroz ?token=<jwt> query param jer WebSocket ne moze nositi header.
    """
    try:
        payload = verify_token(token)
    except HTTPException:
        await ws.close(code=1008, reason="Token nije validan")
        return

    if payload.get("role") not in ("admin", "analyst"):
        await ws.close(code=1008, reason="Rola nema pristup stream-u")
        return

    await ws.accept()
    active_connections.add(ws)
    logger.info(
        "WebSocket povezan: korisnik=%s (ukupno=%d)",
        payload.get("sub"), len(active_connections),
    )

    try:
        # Drzi konekciju otvorenom dok klijent ne zatvori. Cita ping-ove.
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        active_connections.discard(ws)
        logger.info(
            "WebSocket odjavljen: korisnik=%s (ukupno=%d)",
            payload.get("sub"), len(active_connections),
        )
