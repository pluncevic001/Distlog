"""
Pydantic modeli za logove: ulazni LogEntry, batch, baza, i query parametri.
"""

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class LogEntry(BaseModel):
    """Jedan log koji stize od agenta ili sa peer-a."""
    id: uuid.UUID = Field(default_factory=uuid.uuid4, description="Jedinstveni ID")
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Kad se desio dogadjaj",
    )
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        description="Severity log nivoa",
    )
    message: str = Field(
        max_length=10_000,
        description="Citljiva log poruka",
    )
    source: str = Field(
        max_length=255,
        pattern=r"^[a-zA-Z0-9_.\-]+$",
        description="ID izvora (samo alfanumerik, _, -, .)",
    )
    node_id: str = Field(
        max_length=255,
        description="ID cvora koji je generisao log",
    )
    metadata: Optional[Dict] = Field(
        default=None,
        description="Dodatni key-value parovi",
    )


class LogBatch(BaseModel):
    """Batch logova - agent salje po batch-u radi efikasnosti."""
    entries: List[LogEntry] = Field(
        ...,
        max_length=500,
        description="Do 500 logova po batch-u",
    )

    @field_validator("entries")
    @classmethod
    def check_batch_not_empty(cls, v: List[LogEntry]) -> List[LogEntry]:
        if len(v) == 0:
            raise ValueError("Batch mora imati barem jedan log")
        return v


class LogEntryDB(LogEntry):
    """Log kako izgleda u bazi - dodaje server-side polja."""
    received_at: datetime = Field(description="Kad je cvor primio log")
    received_by: str = Field(description="ID cvora koji je upisao log")


class LogQueryParams(BaseModel):
    """Parametri za GET /logs."""
    q: Optional[str] = Field(
        default=None,
        description="Full-text pretraga po message polju",
    )
    level: Optional[Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]] = Field(
        default=None,
        description="Filter po nivou",
    )
    source: Optional[str] = Field(
        default=None,
        description="Filter po izvoru",
    )
    from_time: Optional[datetime] = Field(
        default=None,
        alias="from",
        description="Pocetak vremenskog opsega (ukljucivo)",
    )
    to_time: Optional[datetime] = Field(
        default=None,
        alias="to",
        description="Kraj vremenskog opsega (ukljucivo)",
    )
    meta_key: Optional[str] = Field(
        default=None,
        description="Kljuc u metadata JSONB polju za filter (npr. 'user_id')",
    )
    meta_value: Optional[str] = Field(
        default=None,
        description="Vrijednost za meta_key filter (npr. 'alice')",
    )
    page: int = Field(
        default=1,
        ge=1,
        description="Broj stranice (1-indeksirano)",
    )
    page_size: int = Field(
        default=50,
        ge=1,
        le=500,
        description="Broj rezultata po stranici (max 500)",
    )

    class Config:
        populate_by_name = True
