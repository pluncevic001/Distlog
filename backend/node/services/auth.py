"""
JWT autentikacija i RBAC helpers.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from node.config import settings


def hash_password(password: str) -> str:
    """Vraca bcrypt hash lozinke."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Provjera lozinke u odnosu na bcrypt hash."""
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


_ALGORITHM = "HS256"
_bearer_scheme = HTTPBearer()


def create_token(username: str, role: str) -> str:
    """
    Kreira potpisan JWT.
    Agenti dobijaju duzi TTL (24h) jer obnavljaju token automatski u backgroundu,
    dok je za ljude (admin/analyst) kraci (8h) iz sigurnosnih razloga.
    """
    now = datetime.now(timezone.utc)
    ttl = timedelta(hours=24) if role == "agent" else timedelta(hours=8)

    payload = {
        "sub": username,
        "role": role,
        "iat": now,
        "exp": now + ttl,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=_ALGORITHM)


def verify_token(token: str) -> Dict:
    """Dekodira JWT i baca 401 ako nije validan."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[_ALGORITHM])
        if payload.get("sub") is None:
            raise JWTError("Nedostaje subject claim")
        return payload
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token nije validan ili je istekao: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
) -> Dict:
    """FastAPI dependency - cita Authorization: Bearer header i dekodira token."""
    payload = verify_token(credentials.credentials)
    return {"username": payload["sub"], "role": payload["role"]}


def require_role(*roles: str) -> Callable:
    """
    Vraca FastAPI dependency koji provjerava da li korisnik ima jednu od datih rola.
    Primjer:
        @router.post("/logs", dependencies=[Depends(require_role("agent"))])
    """
    async def _role_checker(
        current_user: Dict = Depends(get_current_user),
    ) -> Dict:
        if current_user["role"] not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Rola '{current_user['role']}' nema pristup. "
                       f"Potrebno: {', '.join(roles)}",
            )
        return current_user

    return _role_checker
