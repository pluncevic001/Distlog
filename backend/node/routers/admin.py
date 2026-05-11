"""
Admin endpoint-i: audit trail i lista korisnika. Oba traze role=admin
da analyst ne moze citati korisnicke podatke ili compliance trail.
"""

from typing import Dict, Optional

from fastapi import APIRouter, Depends, Query

from node.services.auth import require_role
from node.services.storage import storage

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/audit", summary="Citanje audit trail-a (samo admin)")
async def read_audit(
    current_user: Dict = Depends(require_role("admin")),
    limit: int = Query(50, ge=1, le=500),
    actor: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
):
    pool = storage._ensure_pool()

    conditions = []
    values = []
    idx = 1
    if actor:
        conditions.append(f"actor = ${idx}")
        values.append(actor)
        idx += 1
    if action:
        conditions.append(f"action = ${idx}")
        values.append(action)
        idx += 1

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    query = (
        f"SELECT timestamp, actor, action, resource, ip_address::text, status, details "
        f"FROM audit_trail{where} ORDER BY timestamp DESC LIMIT ${idx}"
    )
    values.append(limit)

    async with pool.acquire() as conn:
        rows = await conn.fetch(query, *values)

    return {
        "count": len(rows),
        "entries": [
            {
                "timestamp": r["timestamp"].isoformat(),
                "actor": r["actor"],
                "action": r["action"],
                "resource": r["resource"],
                "ip_address": r["ip_address"],
                "status": r["status"],
                "details": r["details"],
            }
            for r in rows
        ],
    }


@router.get("/users", summary="Lista korisnika (samo admin)")
async def list_users(
    current_user: Dict = Depends(require_role("admin")),
):
    pool = storage._ensure_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, username, role, active, created_at FROM users ORDER BY username"
        )
    return {
        "count": len(rows),
        "users": [
            {
                "id": str(r["id"]),
                "username": r["username"],
                "role": r["role"],
                "active": r["active"],
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            }
            for r in rows
        ],
    }
