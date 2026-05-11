"""
In-memory sliding-window rate limiter. Cuva timestamps po kljucu i provjerava
da li u zadnjih N sekundi ima vise od limita zahtjeva.
"""

import time
from collections import defaultdict
from typing import Dict, List, Tuple

from fastapi import Depends, HTTPException, Request, status

from node.config import settings
from node.services.auth import get_current_user


class RateLimiter:
    """
    Sliding-window rate limiter sa in-memory dict-om.
    Svaki kljuc mapira na sortiranu listu timestamp-ova. Stari unosi izvan
    prozora se brisu prilikom svake provjere.
    """

    def __init__(self):
        self._store: Dict[str, List[float]] = defaultdict(list)

    def is_allowed(self, key: str, limit: int, window_seconds: int) -> bool:
        """
        Vraca True ako je kljuc poslao manje od `limit` zahtjeva u zadnjih
        `window_seconds` sekundi. Evidentira trenutni zahtjev.
        """
        now = time.time()
        cutoff = now - window_seconds

        # Cleanup starih timestamp-ova
        timestamps = self._store[key]
        self._store[key] = [ts for ts in timestamps if ts > cutoff]

        if len(self._store[key]) >= limit:
            return False

        self._store[key].append(now)
        return True

    def cleanup(self, window_seconds: int = 60) -> int:
        """Brise kljuceve cije su sve evidencije starije od prozora."""
        now = time.time()
        cutoff = now - window_seconds
        stale = [k for k, ts_list in self._store.items() if all(t <= cutoff for t in ts_list)]
        for k in stale:
            del self._store[k]
        return len(stale)


rate_limiter = RateLimiter()


async def check_rate_limit(
    request: Request,
    current_user: Dict = Depends(get_current_user),
) -> None:
    """
    FastAPI dependency koji enforce-uje rate limit (RATE_LIMIT_LOGS u minuti)
    po kombinaciji IP-a i korisnika.
    """
    client_ip = request.client.host if request.client else "unknown"
    key = f"{client_ip}:{current_user['username']}"

    if not rate_limiter.is_allowed(
        key=key,
        limit=settings.RATE_LIMIT_LOGS,
        window_seconds=60,
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit pregazen: max {settings.RATE_LIMIT_LOGS} zahtjeva u minuti",
        )
