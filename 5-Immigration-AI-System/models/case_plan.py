from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from typing import List, Optional
from enum import Enum
import uuid


class PlanStatus(str, Enum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    ACTIVE = "active"
    REJECTED = "rejected"


class StageStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    OVERDUE = "overdue"


@dataclass
class Stage:
    stage_number: int
    name: str
    description: str
    documents_required: List[str]
    responsible_party: str
    estimated_duration_days: int
    expected_completion_date: Optional[str] = None
    actual_completion_date: Optional[str] = None
    status: str = StageStatus.PENDING

    def is_overdue(self) -> bool:
        if self.status == StageStatus.COMPLETED:
            return False
        if not self.expected_completion_date:
            return False
        expected = datetime.strptime(self.expected_completion_date, "%Y-%m-%d").date()
        return date.today() > expected

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class CasePlan:
    visa_type: str
    client_name: str
    client_id: str
    stages: List[Stage] = field(default_factory=list)
    plan_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    status: str = PlanStatus.DRAFT
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    approved_at: Optional[str] = None
    approved_by: Optional[str] = None
    rejection_reason: Optional[str] = None
    notes: str = ""
    # Tracks how many times this plan has been revised after Admin rejection
    revision_number: int = 1
    # Populated after evaluation step
    evaluation_passed: Optional[bool] = None
    evaluation_report: Optional[str] = None
    # Populated after review step — full document sent to Admin
    review_document: Optional[str] = None

    def can_activate(self) -> bool:
        return self.status == PlanStatus.APPROVED

    def get_overdue_stages(self) -> List[Stage]:
        return [s for s in self.stages if s.is_overdue()]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["stages"] = [s.to_dict() for s in self.stages]
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "CasePlan":
        stages = [Stage(**s) for s in data.pop("stages", [])]
        plan = cls(**data)
        plan.stages = stages
        return plan
