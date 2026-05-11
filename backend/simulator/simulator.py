"""
Simulator - generise realisticne logove tri izmisljene aplikacije
(web-server, auth-service, payment-service) i upisuje ih u logs/ folder.
Sluzi da bi se imao realan ulaz u agent kad se demonstrira sistem.

Pokretanje:
    python simulator/simulator.py              # default 2 logova/sec
    python simulator/simulator.py --rate 10    # 10 logova/sec
"""

import argparse
import os
import random
import time
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

# Tezinska raspodjela log nivoa - mimicira realnu aplikaciju gdje je
# INFO daleko dominantan a ERROR rijedak.
_LEVELS = ["INFO"] * 70 + ["WARNING"] * 15 + ["ERROR"] * 10 + ["DEBUG"] * 5


def _pick_level() -> str:
    return random.choice(_LEVELS)


# Realistic message templates per application
_HTTP_METHODS = ["GET", "POST", "PUT", "DELETE", "PATCH"]
_HTTP_PATHS = [
    "/", "/api/v1/users", "/api/v1/orders", "/api/v1/products",
    "/api/v1/search", "/api/v1/cart", "/api/v1/checkout",
    "/static/main.js", "/static/style.css", "/health", "/metrics",
    "/api/v1/users/profile", "/api/v1/notifications",
]
_HTTP_STATUS = {
    "INFO": [200, 201, 204, 301, 302],
    "WARNING": [400, 401, 403, 404, 405, 429],
    "ERROR": [500, 502, 503, 504],
    "DEBUG": [200],
}
_USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "curl/8.4.0",
    "python-httpx/0.27.0",
    "PostmanRuntime/7.36.0",
]


def _web_server_log(level: str) -> dict:
    method = random.choice(_HTTP_METHODS)
    path = random.choice(_HTTP_PATHS)
    status_code = random.choice(_HTTP_STATUS.get(level, [200]))
    duration_ms = round(random.uniform(1, 2500 if level == "ERROR" else 300), 1)
    ip = f"192.168.{random.randint(1,254)}.{random.randint(1,254)}"

    messages = {
        "INFO": f'{method} {path} {status_code} {duration_ms}ms - {ip}',
        "WARNING": f'{method} {path} {status_code} {duration_ms}ms - slow response from {ip}',
        "ERROR": f'{method} {path} {status_code} {duration_ms}ms - upstream timeout from {ip}',
        "DEBUG": f'Request headers: User-Agent={random.choice(_USER_AGENTS)}, X-Request-Id={uuid.uuid4()}',
    }

    return {
        "message": messages.get(level, messages["INFO"]),
        "metadata": {
            "method": method,
            "path": path,
            "status_code": status_code,
            "duration_ms": duration_ms,
            "client_ip": ip,
        },
    }


_AUTH_USERS = ["alice", "bob", "charlie", "diana", "eve", "frank", "grace"]
_AUTH_PROVIDERS = ["local", "google", "github", "saml"]


def _auth_service_log(level: str) -> dict:
    user = random.choice(_AUTH_USERS)
    provider = random.choice(_AUTH_PROVIDERS)

    templates = {
        "INFO": [
            f"User '{user}' authenticated successfully via {provider}",
            f"Token issued for user '{user}' (ttl=3600s)",
            f"Session created for user '{user}' from 10.0.{random.randint(1,50)}.{random.randint(1,254)}",
            f"Password reset email sent to {user}@example.com",
            f"User '{user}' logged out",
        ],
        "WARNING": [
            f"Failed login attempt for user '{user}' - invalid password (attempt {random.randint(2,4)}/5)",
            f"Rate limit reached for IP 10.0.{random.randint(1,50)}.{random.randint(1,254)} - 50 requests/min",
            f"Token for user '{user}' expires in {random.randint(30,300)} seconds",
            f"SAML assertion clock skew detected for provider '{provider}'",
        ],
        "ERROR": [
            f"Authentication failed for user '{user}' - account locked after 5 attempts",
            f"OAuth callback error from {provider}: invalid_grant",
            f"Database connection timeout during credential validation",
            f"JWT signature verification failed - possible token tampering",
        ],
        "DEBUG": [
            f"Checking credentials for user '{user}' against {provider} backend",
            f"bcrypt hash comparison took {random.randint(80,350)}ms",
            f"Loading RBAC permissions for role 'analyst'",
        ],
    }

    return {
        "message": random.choice(templates.get(level, templates["INFO"])),
        "metadata": {
            "user": user,
            "provider": provider,
        },
    }


_CURRENCIES = ["USD", "EUR", "GBP", "RSD", "BAM"]
_PAYMENT_METHODS = ["credit_card", "paypal", "wire_transfer", "crypto"]
_PAYMENT_STATUSES = ["completed", "pending", "refunded"]


def _payment_service_log(level: str) -> dict:
    tx_id = f"tx-{uuid.uuid4().hex[:12]}"
    amount = round(random.uniform(5.0, 9999.99), 2)
    currency = random.choice(_CURRENCIES)
    method = random.choice(_PAYMENT_METHODS)

    templates = {
        "INFO": [
            f"Payment {tx_id} processed: {amount} {currency} via {method} - completed",
            f"Refund initiated for {tx_id}: {round(amount * random.uniform(0.1, 1.0), 2)} {currency}",
            f"Invoice INV-{random.randint(10000,99999)} generated for {amount} {currency}",
            f"Webhook delivered to merchant for {tx_id}",
        ],
        "WARNING": [
            f"Payment {tx_id} retry #{random.randint(1,3)} - gateway returned soft decline",
            f"High-value transaction detected: {amount} {currency} via {method} - flagged for review",
            f"Currency conversion rate cache expired - fetching live rate for {currency}",
            f"Partial capture for {tx_id}: {round(amount * 0.5, 2)} of {amount} {currency}",
        ],
        "ERROR": [
            f"Payment {tx_id} failed: gateway error 'insufficient_funds' for {amount} {currency}",
            f"Fraud detection triggered for {tx_id} - transaction blocked",
            f"Payment provider API timeout after 30s for {method}",
            f"Double charge detected for {tx_id} - automatic reversal initiated",
        ],
        "DEBUG": [
            f"Validating card BIN {random.randint(400000,499999)} for {method}",
            f"Calculating fees: base={round(amount * 0.029, 2)}, platform={round(amount * 0.005, 2)}",
            f"Idempotency key check for {tx_id}: not found, proceeding",
        ],
    }

    return {
        "message": random.choice(templates.get(level, templates["INFO"])),
        "metadata": {
            "transaction_id": tx_id,
            "amount": amount,
            "currency": currency,
            "method": method,
        },
    }


APPS = {
    "web-server": _web_server_log,
    "auth-service": _auth_service_log,
    "payment-service": _payment_service_log,
}


def generate_log_line(app_name: str) -> str:
    """Generise jednu JSON log liniju za datu aplikaciju."""
    level = _pick_level()
    generator = APPS[app_name]
    data = generator(level)

    entry = {
        "id": str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "message": data["message"],
        "source": app_name,
        "node_id": "simulator",
        "metadata": data.get("metadata"),
    }
    return json.dumps(entry)


def run(rate: float):
    """
    Glavna petlja - distribuira `rate` logova/sec preko svih aplikacija,
    upisuje svaku liniju u odgovarajuci fajl unutar logs/ foldera.
    """
    logs_dir = Path("logs")
    logs_dir.mkdir(exist_ok=True)

    app_names = list(APPS.keys())

    # Otvori sve fajlove sa line buffering-om da agent moze odmah da cita
    handles = {}
    for name in app_names:
        path = logs_dir / f"{name}.log"
        handles[name] = open(path, "a", buffering=1)

    interval = 1.0 / rate if rate > 0 else 1.0
    count = 0

    print(
        f"Simulator pokrenut - {rate} logova/sec preko {len(app_names)} aplikacija\n"
        f"Upisujem u: {', '.join(str(logs_dir / f'{n}.log') for n in app_names)}\n"
        f"Ctrl+C za zaustavljanje.\n"
    )

    try:
        while True:
            app = random.choice(app_names)
            line = generate_log_line(app)
            handles[app].write(line + "\n")
            count += 1

            if count % 50 == 0:
                print(f"  [{datetime.now().strftime('%H:%M:%S')}] generisano {count} logova")

            time.sleep(interval)
    except KeyboardInterrupt:
        print(f"\nZaustavljen nakon {count} logova.")
    finally:
        for fh in handles.values():
            fh.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generise realisticne logove za tri izmisljene aplikacije",
    )
    parser.add_argument(
        "--rate",
        type=float,
        default=2.0,
        help="Broj logova u sekundi (default: 2)",
    )
    args = parser.parse_args()
    run(rate=args.rate)
