"""
Replikacija logova izmedju cvorova, health checking peer-ova i anti-entropy
sync nakon sto cvor izadje iz unreachable/inactive stanja.
"""

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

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
        # Perzistentni httpx klijent: TCP konekcija se recikllira izmedju
        # zahtjeva umesto da se za svaki batch pravi novi handshake.
        # Podize propusnost 3-5x pod opterecenjem.
        self._client: Optional[httpx.AsyncClient] = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=5.0,
                limits=httpx.Limits(max_keepalive_connections=20, max_connections=50),
            )
        return self._client

    async def replicate(self, entries: List[LogEntry]) -> None:
        """
        Salje batch logova svim aktivnim peer-ovima paralelno.
        Ako jedan peer ima retry backoff, drugi ne cekaju - ide gather.
        """
        _init_cluster_status()

        payload = {"entries": [e.model_dump(mode="json") for e in entries]}
        headers = {"X-Node-Key": settings.CLUSTER_KEY}

        active_peers = [
            peer for peer in settings.CLUSTER_NODES
            if cluster_status[peer]["status"] != "inactive"
        ]
        if not active_peers:
            return

        # Paralelno slanje. return_exceptions=True znaci da jedan pad ne
        # ubija ostale - svaki peer ima svoj nezavisni backoff.
        await asyncio.gather(
            *[self._send_with_backoff(peer, payload, headers) for peer in active_peers],
            return_exceptions=True,
        )

    async def _send_with_backoff(
        self, peer: str, payload: dict, headers: dict, max_retries: int = 5,
    ) -> None:
        client = self._get_client()
        for attempt in range(max_retries):
            try:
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
            # Paralelno pinguj sve peers da spori peer ne blokira ciklus
            await asyncio.gather(
                *[self._check_peer(peer) for peer in settings.CLUSTER_NODES],
                return_exceptions=True,
            )
            await asyncio.sleep(settings.HEALTH_CHECK_INTERVAL)

    async def _check_peer(self, peer: str) -> None:
        prev_status = cluster_status[peer].get("status", "unknown")
        client = self._get_client()
        try:
            resp = await client.get(f"{peer}/health/ready", timeout=3.0)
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
        Paginira dok endpoint vraca next_cursor - inace bi za velike prekide
        sinhronizovao samo prvih 1000 logova pa stao.

        Vrti se jednom po recovery-ju; istovremene pozive de-dupliramo.
        Safeguard: max 100 stranica (100k logova) po sync-u da se u patoloskom
        slucaju ne bi vrtelo beskonacno.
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

            headers = {"X-Node-Key": settings.CLUSTER_KEY}
            client = self._get_client()

            total_synced = 0
            cursor_iso = since.isoformat()
            max_pages = 100

            for page in range(max_pages):
                params = {"since": cursor_iso, "limit": 1000}
                resp = await client.get(
                    f"{peer}/logs/sync", headers=headers, params=params, timeout=10.0,
                )
                resp.raise_for_status()
                data = resp.json()

                entries_raw = data.get("entries", [])
                if not entries_raw:
                    break

                entries = [LogEntry(**e) for e in entries_raw]
                await storage.save_logs(entries, received_by=settings.NODE_ID)
                total_synced += len(entries)

                # Ako endpoint ne vrati next_cursor, znaci da je ovo bila
                # zadnja stranica (vratio manje od limit-a).
                next_cursor = data.get("next_cursor")
                if not next_cursor:
                    break
                cursor_iso = next_cursor
            else:
                logger.warning(
                    "Sync sa %s: dostignut limit od %d stranica, ostatak ce"
                    " se nadoknaditi u sledecem recovery ciklusu",
                    peer, max_pages,
                )

            if total_synced > 0:
                logger.info(
                    "Sync sa %s: povuceno ukupno %d logova od %s",
                    peer, total_synced, since.isoformat(),
                )
            else:
                logger.info("Sync sa %s: nema sta da se nadoknadi", peer)
        except Exception as exc:
            logger.warning("Sync sa %s nije uspio: %s", peer, exc)
        finally:
            self._sync_in_flight.discard(peer)

    def cancel_health_checks(self) -> None:
        if self._health_task and not self._health_task.done():
            self._health_task.cancel()

    async def close(self) -> None:
        """Zatvara perzistentni httpx klijent pri shutdown-u."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()


replication_service = ReplicationService()
