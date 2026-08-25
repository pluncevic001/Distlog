"""
E2 - Propusnost. Za svaki scenario (3, 2, 1 aktivan cvor):
- Ramp rate: 100, 250, 500, 1000, 2000 logova/s
- Trajanje po step-u: 15s
- Mjeri p95 latenciju
- Trazi najveci rate gdje p95 < 50ms

Za scenario "2 aktivna" - ubija node-03. Za "1 aktivan" - ubija node-02 i 03.
Nakon svakog scenarija vraca cvorove.
"""

import asyncio
import time

import httpx

from experiments.util import (
    NODES, kill_node, login_agent, make_batch, percentiles, print_header,
    print_stats, send_batch, up_node, wait_for_all_alive, write_csv,
)

RATES = [100, 250, 500, 750, 1000]
STEP_DURATION = 10.0
P95_TARGET_MS = 50.0
BATCH_SIZE = 10


async def sustained_workload(
    rate: float, duration: float, active_nodes: list, token: str,
) -> dict:
    """
    Salje batch-eve zeljenim rate-om (batches_per_second = rate/BATCH_SIZE)
    kroz `duration` sekundi, round-robin preko `active_nodes`.
    Vraca latencije + statistiku.
    """
    batches_per_sec = rate / BATCH_SIZE
    interval = 1.0 / batches_per_sec if batches_per_sec > 0 else 1.0
    end_time = time.perf_counter() + duration

    latencies = []
    errors = 0
    sent = 0
    idx = 0

    async with httpx.AsyncClient(timeout=10.0) as client:
        next_send = time.perf_counter()
        while time.perf_counter() < end_time:
            now = time.perf_counter()
            if now < next_send:
                await asyncio.sleep(next_send - now)
                continue

            node = active_nodes[idx % len(active_nodes)]
            idx += 1
            batch = make_batch(BATCH_SIZE)

            async def _send():
                try:
                    lat = await send_batch(client, node, token, batch)
                    latencies.append(lat)
                except Exception:
                    nonlocal_errors[0] += 1

            nonlocal_errors = [errors]
            asyncio.create_task(_send())
            sent += 1
            next_send += interval

        # Sacekaj da se pending pozivi zavrse (do 5s)
        await asyncio.sleep(5.0)
        errors = nonlocal_errors[0]

    stats = percentiles(latencies)
    stats["target_rate"] = rate
    stats["achieved_batches"] = sent
    stats["successful"] = len(latencies)
    stats["errors"] = errors
    stats["duration_s"] = duration
    stats["actual_logs_per_s"] = len(latencies) * BATCH_SIZE / duration
    return stats


async def run_scenario(name: str, active_nodes: list) -> list:
    """Ramp rate za jedan scenario. Vraca listu rezultata."""
    print(f"\n  Scenario: {name} ({len(active_nodes)} aktivnih cvorova)")
    print(f"  Aktivni: {active_nodes}")

    # Sacekaj da cluster bude spreman prije login-a
    for attempt in range(5):
        try:
            token = await login_agent(active_nodes[0])
            break
        except Exception:
            if attempt == 4:
                print(f"    GRESKA: cvor {active_nodes[0]} nije spreman za login")
                return []
            await asyncio.sleep(2)

    rows = []
    ceiling_rate = None

    for rate in RATES:
        stats = await sustained_workload(rate, STEP_DURATION, active_nodes, token)
        stats["scenario"] = name
        stats["active_count"] = len(active_nodes)
        rows.append(stats)

        status = "OK" if stats["p95"] < P95_TARGET_MS and stats["errors"] == 0 else "PRSNUTO"
        print(
            f"    rate={rate:>5d} logs/s  actual={stats['actual_logs_per_s']:>7.1f}  "
            f"p95={stats['p95']:>7.2f}ms  errors={stats['errors']:>3d}  {status}",
            flush=True,
        )

        if stats["p95"] < P95_TARGET_MS and stats["errors"] == 0:
            ceiling_rate = rate
        else:
            break  # Presao target, ne idi vise

        # Cooldown izmedju rate step-ova da server ne bude preopterecen
        await asyncio.sleep(2)

    print(f"    -> Max sustainable rate sa p95 < {P95_TARGET_MS}ms: {ceiling_rate} logs/s")
    return rows


async def main() -> None:
    print_header("E2 - Propusnost pod razlicitim otkazima")
    print(f"  Rate steps: {RATES} logs/s, po {STEP_DURATION}s")
    print(f"  Batch size: {BATCH_SIZE}, target: p95 < {P95_TARGET_MS}ms\n")

    # Osiguraj da su sva 3 cvora ziva na pocetku
    if not await wait_for_all_alive():
        print("  GRESKA: nisu sva 3 cvora ziva na pocetku, prekidam")
        return

    all_rows = []

    # Scenario A: sva 3 cvora
    all_rows += await run_scenario("A: 3 aktivna", list(NODES))

    # Scenario B: 2 cvora (ubij node-03)
    print("\n  --- Ubijam node-03 za scenario B ---")
    kill_node(3)
    await asyncio.sleep(3)
    all_rows += await run_scenario("B: 2 aktivna", [NODES[0], NODES[1]])

    # Scenario C: 1 cvor (ubij node-02 takodje)
    print("\n  --- Ubijam node-02 za scenario C ---")
    kill_node(2)
    await asyncio.sleep(3)
    all_rows += await run_scenario("C: 1 aktivan", [NODES[0]])

    # Cleanup - vrati sve
    print("\n  --- Vracam node-02 i node-03 ---")
    up_node(2)
    up_node(3)
    await wait_for_all_alive()

    header = [
        "scenario", "active_count", "target_rate", "actual_logs_per_s",
        "n", "successful", "errors", "duration_s",
        "min", "avg", "p50", "p95", "p99", "max",
    ]
    csv_rows = [{k: r.get(k) for k in header} for r in all_rows]
    path = write_csv("e2_throughput", csv_rows, header)
    print(f"\n  Rezultati: {path}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
