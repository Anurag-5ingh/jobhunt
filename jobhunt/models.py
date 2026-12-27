from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional


@dataclass
class Company:
    """One employer's job board. `config` holds source-specific fields (token, tenant, site...)."""
    name: str
    source: str
    config: dict
    tags: list = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "Company":
        d = dict(d)
        return cls(name=d.pop("name"), source=d.pop("source"), tags=d.pop("tags", []), config=d)


@dataclass
class Job:
    source: str
    company: str
    external_id: str
    title: str
    location: str
    url: str
    posted_at: Optional[datetime] = None  # UTC, None if the source has no date
    date_precision: str = "exact"         # exact | day | unknown
    remote: bool = False
    department: str = ""
    apply_url: str = ""
    first_seen: Optional[datetime] = None  # filled by the store
    req_years: Optional[int] = None        # minimum years of experience asked for, set by fit.apply

    @property
    def uid(self) -> str:
        return f"{self.source}:{self.company}:{self.external_id}"

    @classmethod
    def from_dict(cls, d: dict) -> "Job":
        """Inverse of to_dict (used to rebuild jobs from the store's `data` column)."""
        names = {f for f in cls.__dataclass_fields__}
        d = {k: v for k, v in d.items() if k in names}
        for k in ("posted_at", "first_seen"):
            d[k] = datetime.fromisoformat(d[k]) if d.get(k) else None
        return cls(**d)

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("posted_at", "first_seen"):
            d[k] = d[k].isoformat() if d[k] else None
        d["uid"] = self.uid
        return d
