"""
Glavni FastAPI entry point za jedan DistLog cvor.
Pokrece se sa: python -m uvicorn node.main:app
"""

import asyncio
import logging
import time
import traceback
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from node.config import settings
from node.services.auth import create_token, hash_password, verify_password
from node.services.storage import storage
from node.services.replication import replication_service

from node.routers import ingest, health, query, admin

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-25s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger("distlog.main")

app = FastAPI(
    title="DistLog Node",
    version="1.0.0",
    description="Cvor u distribuiranom sistemu za logove",
)

# CORS - dashboard prica direktno sa svim cvorovima, ne kroz Vite proxy.
# NAPOMENA: "*" sa allow_credentials=True je nevalidna CORS kombinacija,
# browseri je odbijaju. Zato eksplicitna lista dev origin-a.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ingest.router)
app.include_router(query.router)
app.include_router(health.router)
app.include_router(admin.router)

_START_TIME: float = 0.0
_health_task: Optional[asyncio.Task] = None


@app.on_event("startup")
async def on_startup():
    global _START_TIME, _health_task

    # asyncpg pool - bez ovoga sve query operacije ce baciti exception
    await storage.connect()
    logger.info("Storage pool povezan")

    # background task koji svake N sekundi pinguje peer cvorove
    await replication_service.start_health_checks()
    logger.info("Health-check background task pokrenut")

    _START_TIME = time.time()
    logger.info(
        "Cvor '%s' pokrenut na portu %d", settings.NODE_ID, settings.PORT,
    )


@app.on_event("shutdown")
async def on_shutdown():
    replication_service.cancel_health_checks()
    await replication_service.close()
    await storage.disconnect()
    logger.info("Cvor ugasen")


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    # Pokusavamo da logujemo exception u audit trail. Ako ni audit ne radi
    # (npr. baza je pukla), samo logujemo lokalno - inace bi se vrtilo u krug.
    try:
        await storage.save_audit(
            actor="system",
            action="unhandled_exception",
            resource=str(request.url),
            ip_address=request.client.host if request.client else None,
            status="failure",
            details={
                "error": str(exc),
                "traceback": traceback.format_exc(),
            },
        )
    except Exception:
        logger.error("Nisam mogao upisati exception u audit trail", exc_info=True)

    logger.error("Neobradjena greska na %s: %s", request.url, exc, exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Interna greska servera"},
    )


# POST /auth/login
class LoginRequest(BaseModel):
    username: str
    password: str


@app.post("/auth/login", tags=["auth"], summary="Login - vraca JWT token")
async def login(body: LoginRequest, request: Request):
    pool = storage._ensure_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, username, password_hash, role, active "
            "FROM users WHERE username = $1",
            body.username,
        )

    if row is None or not verify_password(body.password, row["password_hash"]):
        # Logujemo neuspjeli pokusaj radi forenzike
        await storage.save_audit(
            actor=body.username,
            action="login",
            resource="auth",
            ip_address=request.client.host if request.client else None,
            status="failure",
            details={"reason": "invalid credentials"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Pogresno korisnicko ime ili lozinka",
        )

    if not row["active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Nalog je deaktiviran",
        )

    token = create_token(username=row["username"], role=row["role"])

    await storage.save_audit(
        actor=row["username"],
        action="login",
        resource="auth",
        ip_address=request.client.host if request.client else None,
        status="success",
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "role": row["role"],
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "node.main:app",
        host="0.0.0.0",
        port=settings.PORT,
        reload=True,
    )
