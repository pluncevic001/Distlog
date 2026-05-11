#!/usr/bin/env bash
#
# Zaustavlja sve DistLog cvorove iz .pids fajla.

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PIDS_FILE="${PROJECT_DIR}/.pids"

echo "Zaustavljam klaster"
echo ""

if [[ ! -f "${PIDS_FILE}" ]]; then
    echo "Ne mogu da nadjem .pids fajl - mozda klaster nije pokrenut?"
    exit 1
fi

while IFS=: read -r NODE PID PORT; do
    if kill -0 "${PID}" 2>/dev/null; then
        kill "${PID}" 2>/dev/null
        echo "  ${NODE} (PID ${PID}, port ${PORT}) zaustavljen"
    else
        echo "  ${NODE} (PID ${PID}) vec ugasen"
    fi
done < "${PIDS_FILE}"

rm -f "${PIDS_FILE}"

echo ""
echo "Sve zaustavljeno."
