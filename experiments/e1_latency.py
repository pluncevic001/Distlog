"""
E1 - Latencija ingest operacije.

Mjeri p50/p95/p99 latenciju POST /logs za razne konfiguracije:
- batch size: 1, 10, 100 logova
- concurrency (paralelnih "agenata"): 1, 3, 10

Svaki agent posalje N batch-eva sinhrono jedan za drugim. Ukupno mjerenje
po konfiguraciji: BATCHES_PER_AGENT * concurrency batch-eva.
"""

import asyncio
import time

import httpx

from experiments.util import (
    NODES, login_agent, make_batch, percentiles, print_header,
    print_stats, send_batch, write_csv,
)

BATCH_SIZES = [1, 10, 100]
CONCURRENCIES = [1, 3, 10]
BATCHES_PER_AGENT = 50


async def single_agent(
    agent_id: int, batch_size: int, batches: int, token: str,
) -> list:
    """Jedan agent salje `batches` batcheva sekvencijalno, vraca latencije."""
    latencies = []
    # Perzistentni klijent po agentu (isti pattern kao pravi agent)
    async with httpx.AsyncClient(timeout=10.0) as client:
        for _ in range(batches):
            node = NODES[agent_id % len(NODES)]
            batch = make_batch(batch_size)
            try:
                lat = await send_batch(client, node, token, batch)
                latencies.append(lat)
            except Exception as exc:
                print(f"  [agent {agent_id}] greska: {exc}")
    return latencies


async def run_config(batch_size: int, concurrency: int) -> dict:
    """Pokrene `concurrency` agenata paralelno. Vraca percentile."""
    token = await login_agent()

    start = time.perf_counter()
    all_latencies_lists = await asyncio.gather(*[
        single_agent(i, batch_size, BATCHES_PER_AGENT, token)
        for i in range(concurrency)
    ])
    elapsed = time.perf_counter() - start

    all_latencies = [l for sub in all_latencies_lists for l in sub]
    stats = percentiles(all_latencies)
    stats["batch_size"] = batch_size
    stats["concurrency"] = concurrency
    stats["total_batches"] = len(all_latencies)
    stats["total_logs"] = len(all_latencies) * batch_size
    stats["elapsed_s"] = elapsed
    stats["throughput_logs_per_s"] = (len(all_latencies) * batch_size) / elapsed if elapsed > 0 else 0
    return stats


async def main() -> None:
    print_header("E1 - Latencija ingest operacije")
    print(
        f"  Konfiguracije: batch_size = {BATCH_SIZES}, concurrency = {CONCURRENCIES}",
        flush=True,
    )
    print(
        f"  Po agentu: {BATCHES_PER_AGENT} batcheva sinhronno",
        flush=True,
    )
    print(
        f"  Cvorovi: round-robin preko {len(NODES)}",
        flush=True,
    )
    print("", flush=True)

    all_rows = []
    for bs in BATCH_SIZES:
        for cc in CONCURRENCIES:
            label = f"batch={bs:>3d}  agenti={cc:>2d}"
            stats = await run_config(bs, cc)
            print_stats(label, stats)
            all_rows.append(stats)

    header = [
        "batch_size", "concurrency", "n", "total_logs", "elapsed_s",
        "throughput_logs_per_s", "min", "avg", "p50", "p95", "p99", "max",
    ]
    # Uredi CSV redoslijed kolona
    csv_rows = [
        {k: row.get(k) for k in header} for row in all_rows
    ]
    path = write_csv("e1_latency", csv_rows, header)
    print(f"\n  Rezultati: {path}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
