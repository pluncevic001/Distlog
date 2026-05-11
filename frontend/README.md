# DistLog Dashboard

React 19 + Vite 8 dashboard za DistLog klaster.

## Pokretanje

```
npm install
npm run dev
```

Dashboard slusa na portu 3000 i prica direktno sa backend cvorovima
preko portova 8001, 8002, 8003. Axios klijent ima multi-backend
failover - ako trenutni cvor ne odgovara, automatski prebacuje na sledeci.

## Struktura

```
src/
├── App.jsx                  view router i auth wrapper
├── main.jsx                 entry point
├── index.css                Tailwind + custom dark tema
├── api/client.js            axios sa failover-om
├── hooks/
│   ├── useAuth.js           login, logout, JWT u localStorage
│   └── useWebSocket.js      real-time stream sa auto-reconnect
└── components/
    ├── Login.jsx            login forma sa tri demo kredencijala
    ├── Layout.jsx           sidebar + header (nav po roli)
    ├── LiveFeed.jsx         real-time logovi preko WebSocket-a
    ├── LogSearch.jsx        pretraga sa filterima
    ├── Stats.jsx            grafici (Recharts)
    ├── ClusterStatus.jsx    status cvorova
    └── AuditTrail.jsx       audit log (samo admin)
```

## Tehnologije

- React 19
- Vite 8
- Tailwind CSS 4 (CSS-first config kroz `@import "tailwindcss"`)
- axios za HTTP
- Recharts za grafike

## Login kredencijali (development)

| Rola | Username | Password |
|---|---|---|
| admin | `admin` | `admin123` |
| analyst | `analyst` | `analyst123` |
| agent | `agent-01` | `agent-secret` (samo ingest, ne moze u dashboard) |
