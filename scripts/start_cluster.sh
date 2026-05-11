#!/usr/bin/env bash
#
# Pokrece 3-cvorni DistLog klaster lokalno.
# Napomena: zahteva bash 4+ zbog asocijativnih nizova (declare -A).
# Za macOS bash 3.2 koristi `./distlog start` umesto ove skripte.

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PIDS_FILE="${PROJECT_DIR}/.pids"
INIT_SQL="${PROJECT_DIR}/backend/db/init.sql"
SECRET="distlog-cluster-secret-key-change-me"

declare -A PORTS=( [node-01]=8001 [node-02]=8002 [node-03]=8003 )
declare -A DBS=(   [node-01]=distlog_node1 [node-02]=distlog_node2 [node-03]=distlog_node3 )

echo "Pokrecem DistLog klaster (3 cvora)"
echo ""

echo "Provera PostgreSQL baza..."
for NODE in node-01 node-02 node-03; do
    DB="${DBS[$NODE]}"
    if psql -lqt | cut -d \| -f 1 | grep -qw "${DB}"; then
        echo "  ${DB}: vec postoji"
    else
        if createdb "${DB}" 2>/dev/null; then
            echo "  ${DB}: kreirana"
        else
            echo "  ${DB}: GRESKA pri kreiranju"
        fi
    fi
done

echo ""
echo "Inicijalizacija sema (init.sql)..."
for NODE in node-01 node-02 node-03; do
    DB="${DBS[$NODE]}"
    if psql -d "${DB}" -f "${INIT_SQL}" -q 2>/dev/null; then
        echo "  ${DB}: spremna"
    else
        echo "  ${DB}: sema vec postoji (preskacem)"
    fi
done

echo ""
echo "Pokrecem uvicorn procese..."

> "${PIDS_FILE}"
mkdir -p "${PROJECT_DIR}/backend/logs"

cd "${PROJECT_DIR}/backend"

for NODE in node-01 node-02 node-03; do
    PORT="${PORTS[$NODE]}"
    DB="${DBS[$NODE]}"
    DB_URL="postgresql://localhost:5432/${DB}"

    # Lista peer cvorova (svi osim trenutnog) u JSON formatu - Pydantic v2
    # parsira List[str] kao JSON ako dolazi kroz env var.
    PEERS="["
    FIRST=1
    for OTHER in node-01 node-02 node-03; do
        if [[ "${OTHER}" != "${NODE}" ]]; then
            [[ "${FIRST}" -eq 0 ]] && PEERS="${PEERS},"
            PEERS="${PEERS}\"http://localhost:${PORTS[$OTHER]}\""
            FIRST=0
        fi
    done
    PEERS="${PEERS}]"

    LOG_FILE="${PROJECT_DIR}/backend/logs/${NODE}.log"

    NODE_ID="${NODE}" \
    PORT="${PORT}" \
    DATABASE_URL="${DB_URL}" \
    SECRET_KEY="${SECRET}" \
    CLUSTER_NODES="${PEERS}" \
    HEALTH_CHECK_INTERVAL=5 \
    RATE_LIMIT_LOGS=1000 \
    nohup python -m uvicorn node.main:app \
        --host 0.0.0.0 \
        --port "${PORT}" \
        > "${LOG_FILE}" 2>&1 &

    PID=$!
    echo "${NODE}:${PID}:${PORT}" >> "${PIDS_FILE}"
    echo "  ${NODE} -> PID ${PID}, port ${PORT}"
done

cd "${PROJECT_DIR}"

echo ""
echo "Cekam 3 sekunde da cvorovi krenu..."
sleep 3

echo ""
echo "Status:"
for NODE in node-01 node-02 node-03; do
    PORT="${PORTS[$NODE]}"
    STATUS=$(curl -s -o /dev/null -w "%{http_code}" "http://localhost:${PORT}/health" 2>/dev/null || echo "000")
    if [[ "${STATUS}" == "200" ]]; then
        echo "  ${NODE} (port ${PORT}): zivi"
    else
        echo "  ${NODE} (port ${PORT}): ne odgovara (HTTP ${STATUS})"
    fi
done

echo ""
echo "PID lista: ${PIDS_FILE}"
echo "Logovi:    ${PROJECT_DIR}/backend/logs/"
echo ""
echo "Da zaustavis: bash scripts/stop_cluster.sh"
