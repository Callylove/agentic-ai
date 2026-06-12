from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional
import uuid


@dataclass
class LegalNameEntry:
    """Stores a client's name exactly as it appears on official documents."""
    client_id: str
    legal_full_name: str       # e.g. "John Michael O'Brien"
    first_name: str
    middle_name: Optional[str]
    last_name: str
    document_source: str = ""  # e.g. "Passport", "Birth Certificate"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "LegalNameEntry":
        return cls(**data)


@dataclass
class NameCheckResult:
    document_type: str         # e.g. "Passport", "I-130 Petition", "Cover Letter"
    client_id: str
    name_in_document: str
    legal_name: str
    is_match: bool
    discrepancy_type: Optional[str] = None  # spacing, hyphenation, middle_name, spelling
    discrepancy_details: str = ""
    blocked: bool = False
    resolved: bool = False
    resolved_by: Optional[str] = None
    checked_at: str = field(default_factory=lambda: datetime.now().isoformat())
    check_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def to_dict(self) -> dict:
        return asdict(self)
