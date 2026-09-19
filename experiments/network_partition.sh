#!/usr/bin/env bash
#
# Simulacija mrezne particije - blokira TCP saobracaj ka portu jednog cvora.
#
# Za razliku od `./distlog kill N` (koji uzrokuje proces failure), ovo
# simulira scenario gdje je cvor ziv, procesa radi, ali mreza je prekinuta.
# Node moze i dalje da prima ingest, ali ne moze da se dogovori sa peer-ovima.
#
# macOS: koristi pfctl (packet filter)
# Linux: koristi iptables
#
# Usage:
#   ./experiments/network_partition.sh block 8002   # blokira port 8002
#   ./experiments/network_partition.sh unblock      # skida sve blokove

set -euo pipefail

ACTION="${1:-}"
PORT="${2:-8002}"

OS="$(uname -s)"

if [[ "$ACTION" == "block" ]]; then
    if [[ "$OS" == "Darwin" ]]; then
        echo "Blokiram TCP port ${PORT} preko pfctl (macOS)"
        echo "block drop proto tcp from any to any port ${PORT}" | sudo pfctl -f - -e 2>&1 | head -3
        echo "Napomena: pfctl trazi sudo. Za unblock: ./experiments/network_partition.sh unblock"
    else
        echo "Blokiram TCP port ${PORT} preko iptables (Linux)"
        sudo iptables -A INPUT -p tcp --dport "$PORT" -j DROP
        sudo iptables -A OUTPUT -p tcp --sport "$PORT" -j DROP
    fi
elif [[ "$ACTION" == "unblock" ]]; then
    if [[ "$OS" == "Darwin" ]]; then
        echo "Skidam sve pf blokove (macOS)"
        sudo pfctl -F all -f /etc/pf.conf 2>&1 | head -3
        sudo pfctl -d 2>&1 | head -1 || true
    else
        echo "Skidam iptables pravila za port ${PORT}"
        sudo iptables -D INPUT -p tcp --dport "$PORT" -j DROP 2>/dev/null || true
        sudo iptables -D OUTPUT -p tcp --sport "$PORT" -j DROP 2>/dev/null || true
    fi
else
    echo "Usage:"
    echo "  $0 block [port]     Blokiraj TCP na datom portu (default 8002)"
    echo "  $0 unblock          Skini sve blokove"
    echo ""
    echo "Primjer scenarija:"
    echo "  1. Pokreni klaster: ./distlog start"
    echo "  2. Kreni sa Locust: locust -f experiments/locustfile.py --host http://localhost:8001"
    echo "  3. Blokiraj node-02: $0 block 8002"
    echo "  4. Sacekaj ~30s pa provjeri Cluster Status u dashboard-u"
    echo "  5. Vrati mrezu: $0 unblock"
    echo "  6. Provjeri anti-entropy sync log-ove na node-02"
    exit 1
fi
