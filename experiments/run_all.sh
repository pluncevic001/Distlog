#!/usr/bin/env bash
#
# Pokrece sve eksperimente jedan za drugim i sacuvava rezultate u results/.
# Pretpostavlja da je klaster vec pokrenut (./distlog start).

set -e
cd "$(dirname "$0")/.."

echo "Provera da je klaster pokrenut..."
./distlog status | grep -q "MRTAV" && {
    echo "Neki cvor je mrtav. Restart-uj sa: ./distlog restart"
    exit 1
}

# Iskljuci agent i simulator - oni bi ometali kontrolisano mjerenje
echo "Zaustavljam agent i simulator za cistu izolaciju..."
pkill -f "agent.py" 2>/dev/null || true
pkill -f "simulator.py" 2>/dev/null || true
sleep 2

source venv/bin/activate

echo ""
echo "###############  E1  ###############"
python -m experiments.e1_latency

echo ""
echo "###############  E2  ###############"
python -m experiments.e2_throughput

echo ""
echo "###############  E3  ###############"
python -m experiments.e3_mttr

echo ""
echo "###############  E4  ###############"
python -m experiments.e4_convergence

echo ""
echo "Svi eksperimenti gotovi. CSV rezultati u experiments/results/"
ls -la experiments/results/
