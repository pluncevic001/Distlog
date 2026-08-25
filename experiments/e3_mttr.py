"""
E3 - Mean Time To Recovery. Pojednostavljen:

  A. Client failover latency: od kill do prvog uspjesnog poziva na drugi cvor
  B. Peer detection: koliko traje dok peer-ovi ne oznace cvor kao "inactive"
     (5 uzastopnih neuspjelih health check-ova, HEALTH_CHECK_INTERVAL = 5s
      -> ocekivano ~25s)
  C. Post-restart avaialbility: koliko od up-a treba do prvog uspjesnog poziva

Bez ingest workload-a tokom outage-a (to je pokrio E4). Cist failover test.
Ponavlja mjerenje TRIALS puta i vraca prosjek + stdev.
"""

import asyncio
import statistics
import time

import httpx

from experiments.util import (
    NODES, kill_node, login_agent, make_batch, print_header,
    send_batch, up_node, wait_for_all_alive, write_csv,
)

TRIALS = 3
COOLDOWN_S = 15.0


async def measure_client_failover(dead_node: str, other_nodes: list, token: str) -> float:
    """
    Od trenutka kad ubijemo cvor - koliko prodje dok klijent koji je bio
    povezan na taj cvor uspije da posalje batch na drugi cvor.
    """
    async with httpx.AsyncClient(timeout=3.0) as client:
        start = time.perf_counter()
        try:
            await send_batch(client, dead_node, token, make_batch(1))
        except Exception:
            pass  # ocekivano
        for other in other_nodes:
            try:
                await send_batch(client, other, token, make_batch(1))
                return (time.perf_counter() - start) * 1000.0
            except Exception:
                continue
    return -1.0


async def measure_peer_detection(dead_node: str, live_node: str, token: str) -> float:
    """Vrijeme dok live_node oznaci dead_node kao 'inactive' u /health."""
    start = time.perf_counter()
    max_wait = 60.0
    async with httpx.AsyncClient(timeout=3.0) as client:
        while time.perf_counter() - start < max_wait:
            try:
                resp = await client.get(f"{live_node}/health")
                if resp.status_code == 200:
                    cluster = resp.json().get("cluster", {})
                    peer_info = cluster.get(dead_node, {})
                    if peer_info.get("status") == "inactive":
                        return time.perf_counter() - start
            except Exception:
                pass
            await asyncio.sleep(1.0)
    return -1.0


async def measure_restart_availability(node_url: str) -> float:
    """Vrijeme od poziva up_node do prvog HTTP 200 na /health."""
    start = time.perf_counter()
    max_wait = 30.0
    async with httpx.AsyncClient(timeout=2.0) as client:
        while time.perf_counter() - start < max_wait:
            try:
                resp = await client.get(f"{node_url}/health")
                if resp.status_code == 200:
                    return time.perf_counter() - start
            except Exception:
                pass
            await asyncio.sleep(0.2)
    return -1.0


async def run_trial(trial_num: int) -> dict:
    print(f"\n  --- Trial {trial_num + 1}/{TRIALS} ---")

    if not await wait_for_all_alive(timeout=20):
        return {"trial": trial_num + 1, "error": "cluster nije zdrav"}

    # Sacekaj jos par sekundi da se peer_status stabilizuje na 'active'
    await asyncio.sleep(5)

    token = await login_agent(NODES[0])

    dead_node = NODES[1]
    other_nodes = [NODES[0], NODES[2]]

    # 1. Ubij node-02
    kill_node(2)
    print(f"    node-02 killed")

    # 2. Metrika A: client failover
    client_ms = await measure_client_failover(dead_node, other_nodes, token)
    print(f"    A: client failover = {client_ms:.2f} ms")

    # 3. Metrika B: peer detection (ceka do 60s)
    peer_s = await measure_peer_detection(dead_node, NODES[0], token)
    print(f"    B: peer detection (inactive) = {peer_s:.2f} s")

    # 4. Vrati node-02, meri C
    up_node(2)
    avail_s = await measure_restart_availability(dead_node)
    print(f"    C: restart availability = {avail_s:.2f} s")

    return {
        "trial": trial_num + 1,
        "client_failover_ms": round(client_ms, 2),
        "peer_detection_s": round(peer_s, 2),
        "restart_availability_s": round(avail_s, 2),
    }


async def main() -> None:
    print_header("E3 - Mean Time To Recovery")
    print(f"  Trials: {TRIALS}")
    print(f"  Cooldown izmedju: {COOLDOWN_S}s")

    rows = []
    for i in range(TRIALS):
        result = await run_trial(i)
        rows.append(result)
        if i < TRIALS - 1:
            print(f"\n    -- cooldown {COOLDOWN_S}s --")
            await asyncio.sleep(COOLDOWN_S)

    # Sumarna statistika
    print("\n\n  --- Sumarna statistika ---")
    for metric in ("client_failover_ms", "peer_detection_s", "restart_availability_s"):
        vals = [r[metric] for r in rows if metric in r and r[metric] >= 0]
        if vals:
            avg = statistics.mean(vals)
            stdev = statistics.stdev(vals) if len(vals) > 1 else 0
            print(
                f"    {metric:25s}  avg={avg:>8.2f}  "
                f"min={min(vals):>7.2f}  max={max(vals):>7.2f}  stdev={stdev:>6.2f}"
            )
        else:
            print(f"    {metric:25s}  (svi trial-i failovali)")

    header = [
        "trial", "client_failover_ms", "peer_detection_s",
        "restart_availability_s",
    ]
    csv_rows = [{k: r.get(k) for k in header} for r in rows]
    path = write_csv("e3_mttr", csv_rows, header)
    print(f"\n  Rezultati: {path}")


if __name__ == "__main__":
    asyncio.run(main())
