"""
Locust workload za DistLog. Pokrece se sa:

    pip install locust
    locust -f experiments/locustfile.py --host http://localhost:8001

Onda otvori http://localhost:8089 i podesi broj usera i spawn rate.

Alternativa headless mode:
    locust -f experiments/locustfile.py --host http://localhost:8001 \
        --headless -u 10 -r 2 -t 60s --csv=results/locust
"""

import random
import uuid
from datetime import datetime, timezone

from locust import HttpUser, task, between, events


LEVELS = ["INFO", "INFO", "INFO", "WARNING", "ERROR", "DEBUG"]
SOURCES = ["web-server", "auth-service", "payment-service"]


class DistLogAgent(HttpUser):
    """Simulira agenta koji salje logove kroz batching."""

    wait_time = between(0.5, 1.5)
    token = None

    def on_start(self):
        """Login pri startu, cuva JWT token."""
        resp = self.client.post(
            "/auth/login",
            json={"username": "agent-01", "password": "agent-secret"},
            name="POST /auth/login",
        )
        if resp.status_code == 200:
            self.token = resp.json()["access_token"]

    @task(10)
    def ingest_batch(self):
        """Salje batch od 10 logova."""
        if not self.token:
            return
        entries = []
        for _ in range(10):
            entries.append({
                "id": str(uuid.uuid4()),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": random.choice(LEVELS),
                "message": f"locust workload {random.randint(1, 1_000_000)}",
                "source": random.choice(SOURCES),
                "node_id": "locust-agent",
            })
        self.client.post(
            "/logs",
            json={"entries": entries},
            headers={"Authorization": f"Bearer {self.token}"},
            name="POST /logs (batch=10)",
        )


class DistLogAnalyst(HttpUser):
    """Simulira analyst-a koji pretrazuje logove."""

    wait_time = between(1.0, 3.0)
    token = None

    def on_start(self):
        resp = self.client.post(
            "/auth/login",
            json={"username": "analyst", "password": "analyst123"},
            name="POST /auth/login",
        )
        if resp.status_code == 200:
            self.token = resp.json()["access_token"]

    @task(3)
    def search_by_level(self):
        if not self.token:
            return
        level = random.choice(["INFO", "WARNING", "ERROR"])
        self.client.get(
            f"/logs?level={level}&page_size=20",
            headers={"Authorization": f"Bearer {self.token}"},
            name="GET /logs?level=...",
        )

    @task(2)
    def stats(self):
        if not self.token:
            return
        self.client.get(
            "/logs/stats",
            headers={"Authorization": f"Bearer {self.token}"},
            name="GET /logs/stats",
        )

    @task(1)
    def cluster_health(self):
        self.client.get("/health", name="GET /health")


@events.quitting.add_listener
def summary(environment, **kwargs):
    """Sazetak p50/p95 nakon zavrsetka."""
    stats = environment.stats.total
    print(f"\n--- Sazetak ---")
    print(f"  Ukupno zahtjeva: {stats.num_requests}")
    print(f"  Neuspjelih: {stats.num_failures}")
    print(f"  p50 latencija: {stats.get_response_time_percentile(0.5):.2f} ms")
    print(f"  p95 latencija: {stats.get_response_time_percentile(0.95):.2f} ms")
    print(f"  p99 latencija: {stats.get_response_time_percentile(0.99):.2f} ms")
