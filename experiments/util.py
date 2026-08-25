"""
Zajednicki helperi za sve eksperimente: login, mjerenje latencije, percentili.
Pokrece se iz root foldera projekta: python -m experiments.e1_latency itd.
"""

import asyncio
import csv
import statistics
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import httpx


NODES = [
    "http://localhost:8001",
    "http://localhost:8002",
    "http://localhost:8003",
]

CLUSTER_KEY = "distlog-cluster-key-change-me"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)


async def login_agent(node: str = None) -> str:
    """Login sa agent kredencijalima. Vraca JWT token."""
    target = node or NODES[0]
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.post(
            f"{target}/auth/login",
            json={"username": "agent-01", "password": "agent-secret"},
        )
        resp.raise_for_status()
        return resp.json()["access_token"]


async def login_admin(node: str = None) -> str:
    """Login sa admin kredencijalima."""
    target = node or NODES[0]
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.post(
            f"{target}/auth/login",
            json={"username": "admin", "password": "admin123"},
        )
        resp.raise_for_status()
        return resp.json()["access_token"]


def make_batch(size: int) -> Dict:
    """Fabrikuj batch od N sintetickih logova."""
    now = datetime.now(timezone.utc).isoformat()
    entries = []
    for i in range(size):
        entries.append({
            "id": str(uuid.uuid4()),
            "timestamp": now,
            "level": "INFO",
            "message": f"exp-log-{i} synthetic payload",
            "source": "experiment-agent",
            "node_id": "exp-node",
            "metadata": None,
        })
    return {"entries": entries}


async def send_batch(
    client: httpx.AsyncClient,
    node: str,
    token: str,
    batch: Dict,
) -> float:
    """
    Salje jedan batch, vraca latenciju u milisekundama.
    Baca izuzetak ako server ne odgovori 2xx.
    """
    headers = {"Authorization": f"Bearer {token}"}
    start = time.perf_counter()
    resp = await client.post(f"{node}/logs", json=batch, headers=headers)
    resp.raise_for_status()
    return (time.perf_counter() - start) * 1000.0


def percentiles(samples: List[float]) -> Dict[str, float]:
    """Vraca p50, p95, p99, min, max, avg za listu mjerenja."""
    if not samples:
        return {"p50": 0, "p95": 0, "p99": 0, "min": 0, "max": 0, "avg": 0, "n": 0}
    sorted_samples = sorted(samples)
    n = len(sorted_samples)

    def pct(p):
        # linear interpolation percentile
        k = (n - 1) * p / 100
        f = int(k)
        c = min(f + 1, n - 1)
        if f == c:
            return sorted_samples[f]
        return sorted_samples[f] + (sorted_samples[c] - sorted_samples[f]) * (k - f)

    return {
        "n": n,
        "min": min(sorted_samples),
        "max": max(sorted_samples),
        "avg": statistics.mean(sorted_samples),
        "p50": pct(50),
        "p95": pct(95),
        "p99": pct(99),
    }


def write_csv(name: str, rows: List[Dict], header: List[str]) -> Path:
    """Upisi rezultate u CSV. Vraca putanju."""
    path = RESULTS_DIR / f"{name}.csv"
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=header)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def kill_node(n: int) -> None:
    """Ubi node-0N preko distlog skripte."""
    subprocess.run(
        ["./distlog", "kill", str(n)],
        cwd=Path(__file__).parent.parent,
        check=True,
        capture_output=True,
    )


def up_node(n: int) -> None:
    """Pokreni node-0N preko distlog skripte."""
    subprocess.run(
        ["./distlog", "up", str(n)],
        cwd=Path(__file__).parent.parent,
        check=True,
        capture_output=True,
    )


def status_all() -> Dict[int, bool]:
    """Vraca dict {1: True, 2: False, 3: True} - da li je cvor N ziv."""
    result = subprocess.run(
        ["./distlog", "status"],
        cwd=Path(__file__).parent.parent,
        check=True,
        capture_output=True,
        text=True,
    )
    alive = {}
    for line in result.stdout.splitlines():
        for n in (1, 2, 3):
            if f"node-0{n}" in line:
                alive[n] = "ZIVI" in line
    return alive


async def wait_for_all_alive(timeout: float = 30.0) -> bool:
    """Ceka da sva tri cvora budu ZIVI. Vraca True ako je uspjelo."""
    start = time.time()
    while time.time() - start < timeout:
        status = status_all()
        if all(status.values()):
            return True
        await asyncio.sleep(0.5)
    return False


async def count_logs_all() -> Dict[int, int]:
    """Broj logova u svakoj bazi (koristi psql direktno)."""
    counts = {}
    for n in (1, 2, 3):
        result = subprocess.run(
            ["psql", "-d", f"distlog_node{n}", "-tAc", "SELECT COUNT(*) FROM log_entries"],
            capture_output=True,
            text=True,
        )
        try:
            counts[n] = int(result.stdout.strip())
        except ValueError:
            counts[n] = -1  # error/dead
    return counts


def print_header(title: str) -> None:
    line = "=" * 70
    print(f"\n{line}\n  {title}\n{line}\n", flush=True)


def print_stats(label: str, stats: Dict) -> None:
    print(
        f"  {label:30s}  n={stats['n']:>6d}  "
        f"p50={stats['p50']:>7.2f}ms  p95={stats['p95']:>7.2f}ms  "
        f"p99={stats['p99']:>7.2f}ms  min={stats['min']:>6.2f}  max={stats['max']:>7.2f}",
        flush=True,
    )
