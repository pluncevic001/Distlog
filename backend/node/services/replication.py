"""
Replikacija logova izmedju cvorova, health checking peer-ova i anti-entropy
sync nakon sto cvor izadje iz unreachable/inactive stanja.
"""

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List

import httpx

from node.config import settings
from node.models.log_entry import LogEntry

logger = logging.getLogger("distlog.replication")

# Stanje peer cvorova, vidljivo i iz health routera.
# Format: { peer_url: { status, last_seen, failures } }
cluster_status: Dict[str, Dict[str, Any]] = {}


def _init_cluster_status() -> None:
    for peer in settings.CLUSTER_NODES:
        if peer not in cluster_status:
            cluster_status[peer] = {
                "status": "unknown",
                "last_seen": None,
                "failures": 0,
            }


class ReplicationService:
    """
    Replicira logove na peer cvorove, vrti periodicni health check, i pokrene
    anti-entropy sync kad se peer vrati iz unreachable stanja.
    """

    def __init__(self):
        self._health_task: asyncio.Task | None = None
        self._sync_in_flight: set[str] = set()

    async def replicate(self, entries: List[LogEntry]) -> None:
        """
        Posalje batch logova na svaki aktivni peer kroz POST /logs/replicate.
        Po peeru: pet pokusaja sa exponential backoff (1s, 2s, 4s, 8s, 16s).
        Nakon 5 uzastopnih neuspjeha peer ide u inactive stanje.
        """
        _init_cluster_status()

        payload = {"entries": [e.model_dump(mode="json") for e in entries]}
        headers = {"X-Node-Key": settings.SECRET_KEY}

        for peer in settings.CLUSTER_NODES:
            peer_info = cluster_status[peer]
            if peer_info["status"] == "inactive":
                continue
            await self._send_with_backoff(peer, payload, headers)

    async def _send_with_backoff(
        self, peer: str, payload: dict, headers: dict, max_retries: int = 5,
    ) -> None:
        for attempt in range(max_retries):
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    resp = await client.post(
                        f"{peer}/logs/replicate",
                        json=payload,
                        headers=headers,
                    )
                    resp.raise_for_status()
                cluster_status[peer]["failures"] = 0
                cluster_status[peer]["status"] = "active"
                return
            except Exception as exc:
                wait = 2 ** attempt
                cluster_status[peer]["failures"] = attempt + 1
                logger.warning(
                    "Replikacija na %s nije uspjela (pokusaj %d/%d, cekam %ds): %s",
                    peer, attempt + 1, max_retries, wait, exc,
                )
                await asyncio.sleep(wait)

        cluster_status[peer]["status"] = "inactive"
        logger.error(
            "Peer %s oznacen kao inactive nakon %d uzastopnih neuspjeha",
            peer, max_retries,
        )

    async def start_health_checks(self) -> None:
        _init_cluster_status()
        self._health_task = asyncio.create_task(self._health_loop())

    async def _health_loop(self) -> None:
        while True:
            for peer in settings.CLUSTER_NODES:
                await self._check_peer(peer)
            await asyncio.sleep(settings.HEALTH_CHECK_INTERVAL)

    async def _check_peer(self, peer: str) -> None:
        prev_status = cluster_status[peer].get("status", "unknown")
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{peer}/health/ready")
            if resp.status_code == 200:
                cluster_status[peer].update({
                    "status": "active",
                    "last_seen": time.time(),
                    "failures": 0,
                })
                # Ako smo upravo dosli iz unreachable/inactive stanja, pokrenemo
                # anti-entropy sync da nadoknadimo logove koji su nam promakli.
                if prev_status in ("unreachable", "inactive", "unknown"):
                    asyncio.create_task(self._sync_from_peer(peer))
            else:
                cluster_status[peer]["status"] = "degraded"
        except Exception as exc:
            failures = cluster_status[peer].get("failures", 0) + 1
            cluster_status[peer]["failures"] = failures
            cluster_status[peer]["status"] = (
                "inactive" if failures >= 5 else "unreachable"
            )
            logger.warning(
                "Health check na %s pao (%d): %s", peer, failures, exc,
            )

    async def _sync_from_peer(self, peer: str) -> None:
        """
        Povlaci sa peer-a sve logove koje jos nemamo (received_at > local_max).
        Vrti se jednom po recovery-ju; istovremene pozive de-dupliramo.
        """
        if peer in self._sync_in_flight:
            return
        self._sync_in_flight.add(peer)

        try:
            from node.services.storage import storage

            since = await storage.get_max_received_at()
            if since is None:
                # Lokalna baza prazna - krenemo od epoha
                since = datetime(1970, 1, 1, tzinfo=timezone.utc)

            headers = {"X-Node-Key": settings.SECRET_KEY}
            params = {"since": since.isoformat(), "limit": 1000}

            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"{peer}/logs/sync", headers=headers, params=params,
                )
                resp.raise_for_status()
                data = resp.json()

            entries_raw = data.get("entries", [])
            if not entries_raw:
                logger.info("Sync sa %s: nema sta da se nadoknadi", peer)
                return

            entries = [LogEntry(**e) for e in entries_raw]
            await storage.save_logs(entries, received_by=settings.NODE_ID)
            logger.info(
                "Sync sa %s: povucen %d log(ova) od %s",
                peer, len(entries), since.isoformat(),
            )
        except Exception as exc:
            logger.warning("Sync sa %s nije uspio: %s", peer, exc)
        finally:
            self._sync_in_flight.discard(peer)

    def cancel_health_checks(self) -> None:
        if self._health_task and not self._health_task.done():
            self._health_task.cancel()


replication_service = ReplicationService()
