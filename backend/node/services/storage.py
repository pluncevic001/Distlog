"""
Storage sloj nad asyncpg-om - upisivanje logova, query sa full-text searchom,
audit trail i anti-entropy sync.
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import asyncpg

from node.config import settings
from node.models.log_entry import LogEntry, LogEntryDB, LogQueryParams


class StorageService:
    """Drzi asyncpg pool i izlaze visoko-nivovske metode za rad sa bazom."""

    def __init__(self, database_url: str = settings.DATABASE_URL):
        self._database_url = database_url
        self._pool: Optional[asyncpg.Pool] = None

    async def connect(self) -> None:
        """Inicijalizuje connection pool. Pool drzi 5-20 konekcija."""
        self._pool = await asyncpg.create_pool(
            dsn=self._database_url,
            min_size=5,
            max_size=20,
        )

    async def disconnect(self) -> None:
        if self._pool:
            await self._pool.close()
            self._pool = None

    def _ensure_pool(self) -> asyncpg.Pool:
        if self._pool is None:
            raise RuntimeError("Storage pool nije povezan - pozvati connect() prvo.")
        return self._pool

    async def save_logs(self, entries: List[LogEntry], received_by: str) -> int:
        """
        Upisuje batch logova. ON CONFLICT DO NOTHING znaci da duplikati po id-u
        budu samo ignorisani - vazno za scenario gde isti log dodje i kroz direktni
        ingest i kroz replikaciju.
        """
        pool = self._ensure_pool()

        query = """
            INSERT INTO log_entries (id, timestamp, level, message, source, node_id, metadata, received_at, received_by)
            VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, $8, $9)
            ON CONFLICT (id) DO NOTHING
        """

        now = datetime.now(timezone.utc)
        rows: List[Tuple] = []
        for entry in entries:
            rows.append((
                entry.id,
                entry.timestamp,
                entry.level,
                entry.message,
                entry.source,
                entry.node_id,
                json.dumps(entry.metadata) if entry.metadata else None,
                now,
                received_by,
            ))

        async with pool.acquire() as conn:
            await conn.executemany(query, rows)

        # executemany ne vraca affected-row count, pa vracamo velicinu batch-a.
        # Pravi broj dedupiranih ne znamo bez extra query-ja.
        return len(entries)

    async def query_logs(
        self, params: LogQueryParams
    ) -> Tuple[List[LogEntryDB], int]:
        """
        Pretraga sa opcionalnim filterima, full-text search-om i paginacijom.
        Vraca (rezultati, ukupan_broj).
        """
        pool = self._ensure_pool()

        conditions: List[str] = []
        values: List[Any] = []
        idx = 1

        # Full-text na message polje preko GIN indeksa - efikasno za milione redova
        if params.q:
            conditions.append(f"to_tsvector('english', message) @@ plainto_tsquery('english', ${idx})")
            values.append(params.q)
            idx += 1

        if params.level:
            conditions.append(f"level = ${idx}")
            values.append(params.level)
            idx += 1

        if params.source:
            conditions.append(f"source = ${idx}")
            values.append(params.source)
            idx += 1

        if params.from_time:
            conditions.append(f"timestamp >= ${idx}")
            values.append(params.from_time)
            idx += 1

        if params.to_time:
            conditions.append(f"timestamp <= ${idx}")
            values.append(params.to_time)
            idx += 1

        # Filter po JSON metadata polju: WHERE metadata->>'key' = 'value'
        # JSONB u Postgresu ima built-in operator ->> koji vraca text.
        if params.meta_key and params.meta_value is not None:
            conditions.append(f"metadata->>${idx} = ${idx + 1}")
            values.append(params.meta_key)
            values.append(params.meta_value)
            idx += 2

        where_clause = (" WHERE " + " AND ".join(conditions)) if conditions else ""

        # Prvo total count za paginaciju
        count_query = f"SELECT COUNT(*) FROM log_entries{where_clause}"
        async with pool.acquire() as conn:
            total_count: int = await conn.fetchval(count_query, *values)

        # Pa stranica rezultata
        offset = (params.page - 1) * params.page_size
        data_query = (
            f"SELECT id, timestamp, level, message, source, node_id, "
            f"metadata, received_at, received_by "
            f"FROM log_entries{where_clause} "
            f"ORDER BY timestamp DESC "
            f"LIMIT ${idx} OFFSET ${idx + 1}"
        )
        values.extend([params.page_size, offset])

        async with pool.acquire() as conn:
            rows = await conn.fetch(data_query, *values)

        results = [
            LogEntryDB(
                id=row["id"],
                timestamp=row["timestamp"],
                level=row["level"],
                message=row["message"],
                source=row["source"],
                node_id=row["node_id"],
                metadata=json.loads(row["metadata"]) if row["metadata"] else None,
                received_at=row["received_at"],
                received_by=row["received_by"],
            )
            for row in rows
        ]

        return results, total_count

    async def get_max_received_at(self) -> Optional[datetime]:
        """Najveci received_at u lokalnoj bazi. Koristi anti-entropy."""
        pool = self._ensure_pool()
        async with pool.acquire() as conn:
            return await conn.fetchval("SELECT MAX(received_at) FROM log_entries")

    async def get_logs_after(
        self, since: datetime, limit: int = 1000
    ) -> Tuple[List[LogEntry], Optional[datetime]]:
        """
        Vraca logove sa received_at strogo vecim od `since` (u ASC redoslijedu)
        i cursor za sljedecu stranicu. Koriste peers kad se vracaju iz
        unreachable stanja da bi nadoknadili propustene logove.

        Cursor je received_at zadnjeg vracenog loga, ili None ako je vraceno
        manje od limit-a (znaci nema vise stranica).
        """
        pool = self._ensure_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT id, timestamp, level, message, source, node_id, "
                "metadata, received_at "
                "FROM log_entries WHERE received_at > $1 "
                "ORDER BY received_at ASC LIMIT $2",
                since, limit,
            )

        entries = [
            LogEntry(
                id=row["id"],
                timestamp=row["timestamp"],
                level=row["level"],
                message=row["message"],
                source=row["source"],
                node_id=row["node_id"],
                metadata=json.loads(row["metadata"]) if row["metadata"] else None,
            )
            for row in rows
        ]
        # Cursor za sljedecu stranicu samo ako smo napunili limit
        next_cursor = rows[-1]["received_at"] if len(rows) == limit else None
        return entries, next_cursor

    async def save_audit(
        self,
        actor: str,
        action: str,
        resource: Optional[str],
        ip_address: Optional[str],
        status: str,
        details: Optional[Dict] = None,
    ) -> None:
        """Upis u audit_trail. Tabela ima RULES koja blokiraju UPDATE/DELETE."""
        pool = self._ensure_pool()

        query = """
            INSERT INTO audit_trail (timestamp, actor, action, resource, ip_address, status, details)
            VALUES ($1, $2, $3, $4, $5::inet, $6, $7::jsonb)
        """

        async with pool.acquire() as conn:
            await conn.execute(
                query,
                datetime.now(timezone.utc),
                actor,
                action,
                resource,
                ip_address,
                status,
                json.dumps(details) if details else None,
            )


storage = StorageService()
