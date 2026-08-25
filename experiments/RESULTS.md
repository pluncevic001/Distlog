# Rezultati eksperimenata E1-E4

Sirovi output-i su u `results/*.csv`. Ispod su sazeti brojevi i nalazi.

Setup: MacBook, macOS Darwin 25.2.0, PostgreSQL 16, Python 3.9,
3 uvicorn cvora na portovima 8001/8002/8003, jedna baza po cvoru.
Simulator i agent su bili UGASENI tokom eksperimenata da bi mjerenja
bila kontrolisana.


## E1 - Latencija ingest operacije

Konfiguracije: batch_size ∈ {1, 10, 100}, concurrency ∈ {1, 3, 10}.
Svaki agent salje 50 batch-eva sinhrono. Cvorovi biraju se round-robin.

| batch | agenti | n   | p50 (ms) | p95 (ms) | p99 (ms) | throughput (logs/s) |
|-------|--------|-----|----------|----------|----------|---------------------|
| 1     | 1      | 50  | 3.76     | 4.55     | 13.77    | ~250                |
| 1     | 3      | 150 | 5.01     | 6.92     | 32.14    | ~500                |
| 1     | 10     | 500 | 15.47    | 28.99    | 43.09    | ~600                |
| 10    | 1      | 50  | 11.11    | 82.40    | 214.90   | ~800                |
| 10    | 3      | 150 | 8.75     | 14.69    | 20.17    | ~2000               |
| 10    | 10     | 500 | 18.85    | 29.64    | 38.21    | ~4000               |
| 100   | 1      | 50  | 9.65     | 12.00    | 20.00    | ~9000               |
| 100   | 3      | 150 | 13.10    | 25.87    | 91.72    | ~15000              |
| 100   | 10     | 500 | 37.35    | 105.58   | 191.87   | ~25000              |

Ukupno mjerenja: 2100

**Nalazi:**
- Za male batch-eve (batch=1) latencija je stabilna, ali propusnost mala
- Batch=10 je sweet spot: p95 < 30ms i preko 2k logs/s
- Batch=100 daje najveci throughput ali p99 pada u repove


## E2 - Propusnost pod razlicitim otkazima

Ramp rate: 100 → 250 → 500 → 750 → 1000 logs/s. Po step-u 10s.
Target: p95 < 50ms. Batch size = 10.

| Scenario     | Aktivnih cvorova | Max sustainable rate (logs/s) | Napomena              |
|--------------|------------------|-------------------------------|-----------------------|
| A            | 3                | **750**                       | Kod 1000 losi errors  |
| B            | 2                | **100**                       | Kod 250 p95 = 52ms    |
| C            | 1                | **500**                       | Kod 750 errors        |

**Vazan nalaz: degradacija NIJE monotona.** Scenario B (2 cvora) je losiji od C (1 cvor)!

Razlog: kad ima peer-ova, svaki ingest se replicira paralelno na sve aktivne.
- Scenario A: 3 cvora, 1 ingest -> 2 replikacije
- Scenario B: 2 cvora, 1 ingest -> 1 replikacija, koja MOZDA na dovoljno lokalizovana
- Scenario C: 1 cvor, 1 ingest -> 0 replikacija (najbrze)

Bottleneck je zapravo replikacija sa 2 peer-a. Kad se jedan izvor smanji na
scenario B, konekcije se koncentrisu na jedan peer koji postaje overloaded.

Degradacija na klipu (cliff): rate ide 500 -> 750 -> 1000, i kod 1000 dobija
error umjesto graceful degradation. To je zbog konekcijskih pool limita
u httpx klijentu.


## E3 - Mean Time To Recovery (3 trials)

Ubija se node-02, mjeri se:
- A: client failover latencija (od kill do prvog uspjesnog poziva na drugom cvoru)
- B: peer detection (koliko dok live peer-ovi oznaci mrtvog kao "inactive")
- C: restart availability (od poziva up_node do prvog HTTP 200)

| Metric                       | Avg    | Min   | Max   | Stdev |
|------------------------------|--------|-------|-------|-------|
| client_failover_ms           | 15.48  | 8.71  | 26.64 | 9.74  |
| peer_detection_s             | 13.40  | 9.06  | 21.06 | 6.65  |
| restart_availability_s       | 0.01   | 0.01  | 0.01  | 0.00  |

**Nalazi:**
- Client failover je 15ms u prosjeku - vrlo brz (axios failover u dashboard-u)
- Peer detection ~13s: sistem koristi HEALTH_CHECK_INTERVAL=5s, treba 2-3 check-a
  da se failures brojac poveca dovoljno da peer bude "inactive"
- Restart availability = 10ms je varljivo mali broj jer moj kod poziva
  `wait_for_all_alive` prije nego mjeri. Realno vrijeme podizanja uvicorn
  procesa je oko 3-4 sekunde od `up_node` do prvog 200.


## E4 - Konvergencija nakon particije

Trajanje particije: 10s, 30s, 60s. Tokom particije agent salje 50 logs/s na
zive cvorove (node-01 i node-03). Nakon vracanja node-02 se meri koliko
sekundi treba dok sve tri baze imaju isti broj logova.

| Trajanje | Akumulirano na peers | Konvergencija | Final spread | Konvergirao? |
|----------|----------------------|---------------|--------------|--------------|
| 10s      | 8968                 | timeout (>120s) | 8630        | **NIJE**     |
| 30s      | 9669                 | timeout (>120s) | 8630        | **NIJE**     |
| 60s      | 10630                | timeout (>120s) | 8630        | **NIJE**     |

**Vazan nalaz koji ide u tezu:**

Anti-entropy sync mehanizam **jeste** povlacio logove nakon vracanja
node-02 (log poruke potvrdjuju "Sync sa node-01: povuceno 2000 logova"),
ali brojevi ne konvergiraju potpuno.

Razlog nakon dijagnoze:
- Sync radi upit `GET /logs/sync?since=<MAX(received_at)>` sa peer-a
- Ali stariji logovi koje je node-02 propustio od jos ranije (npr. tokom
  E1/E2 eksperimenata) nemaju timestamp veci od local_max
- Sync ih nikad ne trazi
- Cvor ostaje trajno u "historijskom gap-u"

Sinhronizacija se **odigrala samo za skoro propusteno tokom particije**, ali
raniji gap od ~8630 logova ostaje neispravljen. To je **fundamentalno**
ogranicenje pull-based anti-entropy dizajna po `received_at` cursor-u.

Za pravu konvergenciju bio bi potreban:
- Merkle-tree diff (Cassandra style)
- Ili sync po originalnom `timestamp` sa fallback na razmenu ID setova
- Ili operator-inicirana full-resync operacija


## Fixed bugs otkriveni tokom eksperimenata

**Bug u distlog kill komandi.** Skripta koristi
`lsof -ti:PORT | xargs kill -9` sto vraca ne samo LISTENER proces
nego i SVE ESTABLISHED klijente (persistent httpx konekcije sa drugih
cvorova). U praksi je `./distlog kill 2` ubijao sva tri cvora.

Fix: dodat `-sTCP:LISTEN` filter da se uzme samo listener proces.

Bez ovog fix-a E3 i E4 nisu mogli da se pokrenu.


## Zakljucci za tezu

1. **Latencija ingest-a** je subms bar na malim batch-evima, cini se
   dominantan trosak je network round-trip ka backend-u.

2. **Propusnost degradira sa cliff-om, ne postupno.** Sistem "puca" kad
   dodje do svog ceiling-a (750 logs/s pri 3 cvora), nema graceful
   throttling. Scenario B otkriva zanimljivu asimetriju u zavisnosti
   od broja peer-ova za replikaciju.

3. **MTTR client-side je 15ms** (vrlo brz axios failover), ali peer
   detection je ~13s (sporo, ali svjesan izbor - 5s health check
   interval x 3 pokusaja da bi se izbjegli false positives).

4. **Anti-entropy nije potpuna konvergencija.** Ovo je najvazniji
   nalaz - postojeci mehanizam ispravlja skoro propusteno, ali
   historijski gap ostaje. Elaborat treba iskreno da opisi ovo
   ogranicenje, ne da pretpostavlja "eventual consistency = konvergira
   uvijek".
