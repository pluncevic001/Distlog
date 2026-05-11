"""
Agent - prikuplja logove iz fajlova (tail -f) ili stdin-a i salje ih
na DistLog cvorove sa round-robin failover-om, JWT auth-om, batching-om
i lokalnim buffer-om za offline resilience.
"""

import asyncio
import json
import logging
import os
import signal
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import aiofiles
import httpx
import yaml

# Logger
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-20s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger("distlog.agent")

# Citanje konfiguracije iz YAML-a
def load_config(path: str = "agent/config.yaml") -> Dict[str, Any]:
    with open(path, "r") as f:
        return yaml.safe_load(f)


# JWT token manager - login i refresh
class TokenManager:
    """Cuva JWT token i osvjezava ga prije isteka."""

    def __init__(self, nodes: List[str], username: str, password: str):
        self._nodes = nodes
        self._username = username
        self._password = password
        self._token: Optional[str] = None
        self._obtained_at: float = 0
        # Agent token vazi 24h, mi ga osvjezavamo na 23h da ne dodjemo do isteka
        self._ttl: float = 23 * 3600

    async def get_token(self) -> str:
        if self._token and (time.time() - self._obtained_at) < self._ttl:
            return self._token
        await self._login()
        return self._token  # type: ignore[return-value]

    async def _login(self) -> None:
        payload = {"username": self._username, "password": self._password}
        for node in self._nodes:
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    resp = await client.post(f"{node}/auth/login", json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    self._token = data["access_token"]
                    self._obtained_at = time.time()
                    logger.info("Autentikovan sa %s", node)
                    return
            except Exception as exc:
                logger.warning("Login na %s nije uspio: %s", node, exc)
        raise RuntimeError("Nije moguca autentikacija ni na jednom cvoru")


# Lokalni buffer - sluzi kad su svi cvorovi nedostupni
class LocalBuffer:
    """Append-only JSONL fajl za logove koji nisu uspjeli da se posalju."""

    def __init__(self, path: str):
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)

    async def append(self, entries: List[Dict]) -> None:
        async with aiofiles.open(self._path, mode="a") as f:
            for entry in entries:
                await f.write(json.dumps(entry) + "\n")
        logger.info("Bufferovano %d logova lokalno", len(entries))

    async def drain(self) -> List[Dict]:
        """Cita i prazni buffer fajl, vraca listu entry dict-ova."""
        if not self._path.exists() or self._path.stat().st_size == 0:
            return []
        entries: List[Dict] = []
        async with aiofiles.open(self._path, mode="r") as f:
            async for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
        # Prazni fajl
        async with aiofiles.open(self._path, mode="w") as f:
            await f.write("")
        logger.info("Procitano %d logova iz lokalnog buffer-a", len(entries))
        return entries


# Parser jedne log linije
def parse_line(line: str, source: str, node_id: str) -> Dict:
    """
    Pokusava parsirati liniju kao JSON. Ako ne uspije, tretira kao plain
    text sa level=INFO. Vraca dict spreman za LogBatch schemu.
    """
    line = line.strip()
    if not line:
        return {}

    try:
        data = json.loads(line)
        # Ocekuje barem "message" kljuc
        return {
            "id": data.get("id", str(uuid.uuid4())),
            "timestamp": data.get("timestamp", datetime.now(timezone.utc).isoformat()),
            "level": data.get("level", "INFO"),
            "message": data.get("message", line),
            "source": data.get("source", source),
            "node_id": data.get("node_id", node_id),
            "metadata": data.get("metadata"),
        }
    except (json.JSONDecodeError, TypeError):
        return {
            "id": str(uuid.uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": "INFO",
            "message": line,
            "source": source,
            "node_id": node_id,
            "metadata": None,
        }


# Shipper - round-robin slanje sa failover-om
class LogShipper:
    """Salje batch logova na cvorove kroz round-robin."""

    def __init__(
        self,
        nodes: List[str],
        token_manager: TokenManager,
        local_buffer: LocalBuffer,
    ):
        self._nodes = nodes
        self._token = token_manager
        self._buffer = local_buffer
        self._idx = 0  # pointer za round-robin

    async def ship(self, entries: List[Dict]) -> bool:
        """
        Pokusava POST na sljedeci cvor. Ako padne, rotira kroz sve cvorove.
        Ako svi padnu, logovi idu u lokalni buffer. Vraca True ako je proslo.
        """
        if not entries:
            return True

        token = await self._token.get_token()
        headers = {"Authorization": f"Bearer {token}"}
        payload = {"entries": entries}

        for _ in range(len(self._nodes)):
            node = self._nodes[self._idx % len(self._nodes)]
            self._idx += 1
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    resp = await client.post(
                        f"{node}/logs", json=payload, headers=headers,
                    )
                    resp.raise_for_status()
                    logger.debug("Poslato %d logova na %s", len(entries), node)
                    return True
            except Exception as exc:
                logger.warning("Slanje na %s nije uspjelo: %s", node, exc)

        # Svi cvorovi nedostupni - sacuvaj lokalno
        await self._buffer.append(entries)
        return False

    async def flush_buffer(self) -> None:
        """Salje sve sto je u lokalnom buffer-u."""
        entries = await self._buffer.drain()
        if entries:
            # Salji u chunkovima od 100
            for i in range(0, len(entries), 100):
                chunk = entries[i : i + 100]
                ok = await self.ship(chunk)
                if not ok:
                    # Vrati ostatak u buffer
                    remaining = entries[i:]
                    await self._buffer.append(remaining)
                    return


# Tail -f implementacija za file source
async def tail_file(
    path: str,
    source: str,
    node_id: str,
    queue: asyncio.Queue,
):
    """
    Async tail -f: krece od kraja fajla i emituje nove linije kako stizu.
    """
    logger.info("Tail-ujem %s (source=%s)", path, source)

    # Saceka da fajl postoji (simulator ga mozda jos nije napravio)
    while not os.path.exists(path):
        logger.debug("Cekam da se pojavi %s", path)
        await asyncio.sleep(1)

    async with aiofiles.open(path, mode="r") as f:
        # Skoci na kraj fajla
        await f.seek(0, 2)

        while True:
            line = await f.readline()
            if line:
                entry = parse_line(line, source=source, node_id=node_id)
                if entry:
                    await queue.put(entry)
            else:
                await asyncio.sleep(0.1)


# Stdin reader
async def read_stdin(
    source: str,
    node_id: str,
    queue: asyncio.Queue,
):
    """Cita linije sa stdin-a asinhrono."""
    logger.info("Citam sa stdin-a (source=%s)", source)
    loop = asyncio.get_event_loop()
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    await loop.connect_read_pipe(lambda: protocol, sys.stdin)

    while True:
        line_bytes = await reader.readline()
        if not line_bytes:
            break
        line = line_bytes.decode("utf-8", errors="replace")
        entry = parse_line(line, source=source, node_id=node_id)
        if entry:
            await queue.put(entry)


# Batcher - akumulira logove i salje u grupama
async def batcher(
    queue: asyncio.Queue,
    shipper: LogShipper,
    max_size: int = 100,
    flush_interval: float = 1.0,
):
    """
    Akumulira logove iz reda i salje ih kad batch dostigne max_size
    ili istekne flush_interval.
    """
    batch: List[Dict] = []
    last_flush = time.time()

    while True:
        try:
            entry = await asyncio.wait_for(queue.get(), timeout=0.1)
            batch.append(entry)
        except asyncio.TimeoutError:
            pass

        now = time.time()
        if len(batch) >= max_size or (batch and now - last_flush >= flush_interval):
            await shipper.ship(batch)
            batch = []
            last_flush = now

        # Periodicno pokusaj da pošaljes sto je u lokalnom buffer-u
        if now - last_flush >= flush_interval * 10:
            await shipper.flush_buffer()


# Main event loop
async def main():
    config = load_config()

    node_id = config.get("node_id", "agent-node-01")
    nodes = config.get("nodes", ["http://localhost:8001"])
    auth_cfg = config.get("auth", {})
    batch_cfg = config.get("batch", {})
    sources = config.get("sources", [])

    # Komponente
    token_mgr = TokenManager(
        nodes=nodes,
        username=auth_cfg.get("username", "agent-01"),
        password=auth_cfg.get("password", "agent-secret"),
    )
    buffer = LocalBuffer(config.get("buffer_file", "agent/buffer.jsonl"))
    shipper = LogShipper(nodes=nodes, token_manager=token_mgr, local_buffer=buffer)
    queue: asyncio.Queue = asyncio.Queue(maxsize=10_000)

    # Task-ovi za svaki izvor
    tasks: List[asyncio.Task] = []

    for src in sources:
        src_type = src.get("type", "file")
        src_name = src.get("name", "unknown")

        if src_type == "file":
            tasks.append(
                asyncio.create_task(
                    tail_file(src["path"], source=src_name, node_id=node_id, queue=queue),
                    name=f"tail-{src_name}",
                )
            )
        elif src_type == "stdout":
            tasks.append(
                asyncio.create_task(
                    read_stdin(source=src_name, node_id=node_id, queue=queue),
                    name=f"stdin-{src_name}",
                )
            )

    # Plus jedan batcher task
    tasks.append(
        asyncio.create_task(
            batcher(
                queue,
                shipper,
                max_size=batch_cfg.get("max_size", 100),
                flush_interval=batch_cfg.get("flush_interval", 1.0),
            ),
            name="batcher",
        )
    )

    logger.info(
        "Agent pokrenut - %d izvor(a), salje na %s", len(sources), nodes,
    )

    # Graceful shutdown na SIGINT/SIGTERM
    stop = asyncio.Event()

    def _signal_handler():
        logger.info("Primljen signal za zaustavljanje")
        stop.set()

    loop = asyncio.get_event_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal_handler)

    # Cekaj signal za stop
    await stop.wait()

    # Otkazi sve task-ove
    logger.info("Otkazujem %d task-ova", len(tasks))
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)

    # Final flush - posalji sto je ostalo u redu
    remaining: List[Dict] = []
    while not queue.empty():
        remaining.append(queue.get_nowait())
    if remaining:
        await shipper.ship(remaining)

    # Flush local buffer one last time
    await shipper.flush_buffer()

    logger.info("Agent shut down cleanly")


if __name__ == "__main__":
    asyncio.run(main())
