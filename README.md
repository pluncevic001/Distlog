# DistLog

Distribuirani sistem za prikupljanje, replikaciju i pretragu logova.

Tri nezavisna FastAPI čvora čine klaster. Svaki ima vlastitu PostgreSQL bazu.
Logovi se replciraju među čvorovima i ostaju dostupni i kad jedan čvor padne.
Agent prikuplja logove iz fajlova (tail -f) i šalje ih na klaster sa round-robin
failover-om. Dashboard u React-u pokazuje sve uživo i sam se prebacuje na drugi
čvor ako trenutni padne.


## Struktura projekta

```
distlog/
├── backend/
│   ├── node/                  FastAPI server (jedan čvor klastera)
│   │   ├── main.py            startup/shutdown, login endpoint
│   │   ├── config.py          Pydantic Settings (env vars)
│   │   ├── models/            Pydantic modeli
│   │   ├── services/          storage, replication, auth, rate limiter
│   │   └── routers/           ingest, query, health
│   ├── agent/                 prikupljanje logova (tail -f)
│   ├── simulator/             generator test logova
│   ├── db/init.sql            PostgreSQL šema + audit rules
│   ├── certs/                 TLS sertifikati za development
│   ├── logs/                  runtime log fajlovi
│   └── requirements.txt
├── frontend/                  React 19 + Vite + Tailwind dashboard
│   ├── src/
│   │   ├── components/        Login, LiveFeed, LogSearch, Stats, ClusterStatus, Layout
│   │   ├── hooks/             useAuth, useWebSocket
│   │   └── api/client.js      axios sa multi-backend failover
│   ├── package.json
│   └── vite.config.js
├── scripts/                   alternativne start/stop skripte
├── venv/                      Python virtualenv
├── distlog                    glavna control skripta
└── README.md
```


## Preduslovi

- Python 3.11+
- Node.js 18+
- PostgreSQL 15+
- macOS ili Linux


## Instalacija

```
git clone <repo-url> distlog
cd distlog

python3 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt

cd frontend
npm install
cd ..
```


## Pokretanje

### Opcija 1: docker-compose (najlakše)

```
docker-compose up -d
```

Podize 5 kontejnera: postgres + 3 backend cvora + frontend.
Otvori `http://localhost:5173` i uloguj se sa `admin` / `admin123`.

Za stop:
```
docker-compose down
```

Za brisanje svih podataka:
```
docker-compose down -v
```

### Opcija 2: lokalni razvoj (bez dockera)

Sve se kontrolise kroz jednu skriptu:

```
./distlog start            pokreni 3 cvora + simulator + agent + dashboard
./distlog stop             ugasi sve
./distlog status           provjeri zdravlje klastera
./distlog kill <1|2|3>     namjerno ubij cvor
./distlog up <1|2|3>       vrati cvor (anti-entropy sync radi catch-up)
./distlog audit            zadnjih 10 audit zapisa
./distlog audit-test       pokusaj brisanja audit log-a (ne uspijeva)
./distlog rbac-test        pokazi razliku medju rolama
./distlog logs <1|2|3>     tail -f logs/node-0X.log
```

Nakon `./distlog start` otvori `http://localhost:5173` i uloguj se sa
`admin` / `admin123`.

### Demo kredencijali

| Rola | Username | Password |
|---|---|---|
| admin | admin | admin123 |
| analyst | analyst | analyst123 |
| agent | agent-01 | agent-secret |


## Šta sistem radi sa otkazima

Postoje dvije vrste otkaza koje sistem tretira različito.

**Hardware otkaz** (čvor potpuno padne, npr. nestane struje, kill -9, hardver
pukne). Logovi koji su već stigli na čvor i još nisu replicirani su izgubljeni
sa tog čvora. Agent ima lokalni buffer pa nastavlja prikupljati logove i šalje
ih na preostala dva čvora kroz round-robin failover. Sistem ostaje funkcionalan.

**Network failure** (mreža prekinuta, čvor je živ ali nedostupan). Replikacija
ka tom čvoru fail-uje. Health check ga označava `unreachable` poslije timeout-a,
pa `inactive` nakon pet uzastopnih neuspjeha. Kad se mreža vrati, prvi uspješan
health check trigeruje **anti-entropy sync** - čvor poziva `GET /logs/sync` na
peers i povlači sve logove sa `received_at > local_max(received_at)`. Tako se
nadoknadi sve što je propušteno tokom prekida.

Dashboard takođe ima fault tolerance. Axios klijent ima listu sva tri backend
URL-a. Ako trenutni čvor ne odgovara, automatski prebacuje na sljedeći. Isto
važi i za WebSocket konekciju.


## TLS sertifikati (opcionalno)

```
chmod +x backend/certs/generate_certs.sh
bash backend/certs/generate_certs.sh
```

Generiše self-signed CA + certifikate za svaki čvor i agenta. Samo za development.

**Tehnički dug:** sertifikati su pripremljeni ali još nisu wired u uvicorn i
httpx klijent. Trenutno inter-node komunikacija ide preko HTTP-a, autentikacija
je preko X-Node-Key shared secret-a. Za produkciju treba pokrenuti uvicorn sa
`ssl_keyfile`/`ssl_certfile` i httpx sa `verify=path_to_ca`, plus mTLS na
inter-node konekcijama.


## API endpoints

| Metoda | Endpoint            | Opis                                  | Auth          |
|--------|---------------------|---------------------------------------|---------------|
| POST   | `/auth/login`       | Login, vraća JWT                       | javno         |
| POST   | `/logs`             | Primi batch logova od agenta           | role=agent    |
| POST   | `/logs/replicate`   | Interni endpoint za replikaciju        | X-Node-Key    |
| GET    | `/logs/sync`        | Anti-entropy fetch                     | X-Node-Key    |
| GET    | `/logs`             | Pretraga (q/level/source/from/to/meta_key/meta_value) | analyst/admin |
| GET    | `/logs/stats`       | Agregirana statistika (24h + hourly)   | analyst/admin |
| GET    | `/logs/{id}`        | Dohvati jedan log po UUID              | analyst/admin |
| WS     | `/logs/stream`      | Real-time stream (`?token=<jwt>`)      | JWT u query   |
| GET    | `/health`           | Status čvora i peers                   | javno         |
| GET    | `/health/ready`     | Readiness probe (DB check)             | javno         |


## Tehnologije

Backend: Python 3.11, FastAPI, asyncpg sa connection pool, Pydantic v2,
python-jose za JWT, passlib/bcrypt za hash-ovanje password-a, httpx za
inter-node komunikaciju.

Frontend: React 19, Vite 8, Tailwind CSS 4 (CSS-first config), Recharts,
axios.

Database: PostgreSQL 15+ sa GIN index-om za full-text search,
immutable audit trail kroz Postgres RULES koje blokiraju UPDATE/DELETE.


