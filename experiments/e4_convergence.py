"""
E4 - Vrijeme konvergencije nakon particije.

Scenario:
  1. Sva 3 cvora ziva, izmjere se pocetni COUNT po bazi
  2. Ubija se node-02 (simulira mreznu particiju)
  3. Agent salje N logova/s na preostala dva cvora kroz PARTITION_DURATION sec
  4. Broji koliko logova je akumulirano na "zivim" peer-ovima
  5. Vraca se node-02
  6. Meri vrijeme od trenutka kad node-02 postane ZIVI do momenta kad
     COUNT(*) na sve 3 baze bude jednak (potpuna konvergencija)
  7. Verifikuje da li je konvergencija stvarno potpuna

Ponavlja mjerenje TRIALS puta za razlicite duzine particije.
"""

import asyncio
import statistics
import time

import httpx

from experiments.util import (
    NODES, count_logs_all, kill_node, login_agent, make_batch, print_header,
    send_batch, up_node, wait_for_all_alive, write_csv,
)

# Testiraj razlicite trajanja particije: kratko, srednje, duze
PARTITION_DURATIONS = [10.0, 30.0, 60.0]
INGEST_RATE = 50.0  # logs/s tokom particije
CONVERGENCE_TIMEOUT = 120.0


async def ingest_workload(rate: float, duration: float, targets: list, token: str) -> int:
    """Salji na `targets` sa datim rate-om. Vraca broj uspjesnih pozivi."""
    interval = 1.0 / rate if rate > 0 else 1.0
    end = time.perf_counter() + duration
    sent = 0
    idx = 0
    async with httpx.AsyncClient(timeout=5.0) as client:
        while time.perf_counter() < end:
            node = targets[idx % len(targets)]
            idx += 1
            try:
                await send_batch(client, node, token, make_batch(1))
                sent += 1
            except Exception:
                pass
            await asyncio.sleep(interval)
    return sent


async def wait_for_convergence(target_count: int, timeout: float) -> float:
    """
    Ceka dok sve tri baze imaju >= target_count logova.
    Vraca sekunde do konvergencije, ili -1 ako je isteklo.
    """
    start = time.perf_counter()
    while time.perf_counter() - start < timeout:
        counts = await count_logs_all()
        if all(c >= target_count for c in counts.values()):
            return time.perf_counter() - start
        await asyncio.sleep(0.5)
    return -1.0


async def run_partition_trial(duration: float) -> dict:
    """Jedan partition test sa datom duzinom."""
    print(f"\n  --- Particija duga {duration:.0f}s ---")

    if not await wait_for_all_alive():
        return {"partition_s": duration, "error": "cluster nije zdrav"}

    # Prije particije: uporedi baze
    initial_counts = await count_logs_all()
    print(f"    Init counts: {initial_counts}")

    token = await login_agent(NODES[0])

    # 1. Ubij node-02 (simulira particiju)
    kill_node(2)
    print(f"    node-02 ubijen, krecem ingest sa {INGEST_RATE} logs/s na node-01/03...")

    # 2. Ingest workload na preostale
    partition_start = time.perf_counter()
    live_nodes = [NODES[0], NODES[2]]
    ingested = await ingest_workload(INGEST_RATE, duration, live_nodes, token)
    partition_elapsed = time.perf_counter() - partition_start

    # Brojevi na zivim tokom particije
    mid_counts = await count_logs_all()
    live_max = max(mid_counts.get(1, 0), mid_counts.get(3, 0))
    dead_count = mid_counts.get(2, 0)
    accumulated = live_max - initial_counts.get(2, 0)
    print(f"    Tokom particije: ingestovano {ingested} logova")
    print(f"    Akumulacija na zivim peer-ovima: {accumulated}")
    print(f"    Node-02 zaostaje: {live_max - dead_count} logova")

    # 3. Vrati node-02
    print(f"    Vracam node-02...")
    up_start = time.perf_counter()
    up_node(2)
    if not await wait_for_all_alive(timeout=10):
        print("    UPOZORENJE: node-02 nije podigao za 10s")

    # 4. Cekaj konvergenciju - koristimo max prije up-a kao ciljni broj
    # ali dodajemo malo bafera jer ingest nastavlja da ide na node-01/03
    # dok node-02 sync-uje. Za cistiji test, iskljucimo ingest sad.
    target = live_max
    conv_time = await wait_for_convergence(target, CONVERGENCE_TIMEOUT)

    # 5. Verifikacija: da li su brojevi zaista isti nakon konvergencije?
    final_counts = await count_logs_all()
    spread = max(final_counts.values()) - min(final_counts.values())
    print(f"    Final counts: {final_counts}")
    print(f"    Spread (max - min): {spread} logova")
    print(f"    Konvergencija: {conv_time:.2f}s (target = {target})")

    return {
        "partition_s": duration,
        "ingested_during": ingested,
        "accumulated_on_peers": accumulated,
        "dead_lag": live_max - dead_count,
        "convergence_s": round(conv_time, 2),
        "final_spread": spread,
        "converged": spread <= 5,  # 5 logova tolerancija zbog agent-a u pozadini
        "final_count_n1": final_counts.get(1, 0),
        "final_count_n2": final_counts.get(2, 0),
        "final_count_n3": final_counts.get(3, 0),
    }


async def main() -> None:
    print_header("E4 - Konvergencija nakon particije")
    print(f"  Trajanje particije: {PARTITION_DURATIONS} sekundi")
    print(f"  Ingest tokom particije: {INGEST_RATE} logs/s")
    print(f"  Timeout za konvergenciju: {CONVERGENCE_TIMEOUT}s")

    rows = []
    for dur in PARTITION_DURATIONS:
        result = await run_partition_trial(dur)
        rows.append(result)
        await asyncio.sleep(5)  # cooldown izmedju trial-ova

    # Sumarna
    print("\n\n  --- Sumarna statistika ---")
    for r in rows:
        status = "OK" if r.get("converged") else "NIJE POTPUNO"
        print(
            f"    Particija {r['partition_s']:>5.0f}s  "
            f"akumulirano={r['accumulated_on_peers']:>4d}  "
            f"convergence={r['convergence_s']:>6.2f}s  "
            f"spread={r['final_spread']:>3d}  {status}"
        )

    header = [
        "partition_s", "ingested_during", "accumulated_on_peers", "dead_lag",
        "convergence_s", "final_spread", "converged",
        "final_count_n1", "final_count_n2", "final_count_n3",
    ]
    csv_rows = [{k: r.get(k) for k in header} for r in rows]
    path = write_csv("e4_convergence", csv_rows, header)
    print(f"\n  Rezultati: {path}")


if __name__ == "__main__":
    asyncio.run(main())
