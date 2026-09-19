"""
Konfiguracija cvora, citana iz environment varijabli (ili .env fajla).
Pydantic Settings automatski radi tip-validaciju.
"""

from typing import List
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    NODE_ID: str = Field(default="node-01", description="Jedinstveni ID ovog cvora")
    PORT: int = Field(default=8001, description="HTTP port na kome cvor slusa")

    DATABASE_URL: str = Field(
        default="postgresql://distlog:distlog@localhost:5432/distlog",
        description="asyncpg connection string",
    )

    # Dva odvojena kljuca - JWT je aplikativni auth (korisnici), CLUSTER_KEY
    # je infrastrukturni auth (server-server). Ako jedan curi, drugi ostaje
    # nezavisan pa napadac ne moze da prelazi kompromituje ceo sistem.
    JWT_SECRET: str = Field(
        default="change-me-in-production",
        description="Tajni kljuc za potpisivanje JWT tokena (aplikativni auth)",
    )
    CLUSTER_KEY: str = Field(
        default="change-me-cluster-key",
        description="Tajni kljuc za X-Node-Key header izmedju cvorova (server-server auth)",
    )

    CLUSTER_NODES: List[str] = Field(
        default_factory=list,
        description="Lista peer cvorova za replikaciju",
    )

    HEALTH_CHECK_INTERVAL: int = Field(
        default=5,
        description="Sekunde izmedju health-check ping-ova",
    )
    RATE_LIMIT_LOGS: int = Field(
        default=200,
        description="Maksimum log ingest zahtjeva u minuti (per IP+user)",
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        env_parse_none_str = None

    @classmethod
    def parse_cluster_nodes(cls, v):
        if isinstance(v, str):
            return [node.strip() for node in v.split(",") if node.strip()]
        return v

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Ako CLUSTER_NODES dolazi kao string sa zarezima umesto JSON liste,
        # rucno ga parsujemo ovde (Pydantic v2 inace ocekuje JSON).
        if isinstance(self.CLUSTER_NODES, str):
            object.__setattr__(
                self,
                "CLUSTER_NODES",
                [n.strip() for n in self.CLUSTER_NODES.split(",") if n.strip()],
            )


settings = Settings()
