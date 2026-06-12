"""
LangChain tools for the Case Plan Generation Engine.
Each tool is a discrete, testable action the agent can call.
"""

import json
import os
from datetime import datetime
from typing import List, Type

from langchain.tools import BaseTool
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from config import CASE_PLANS_FILE, OPENAI_API_KEY, OPENAI_MODEL
from models.case_plan import PlanStatus, StageStatus
from notifications.notifier import (
    notify_admin_case_plan_pending,
    notify_admin_full_review,
    notify_peter_overdue_stage,
)


# ─── Persistence helpers ─────────────────────────────────────────────────────

def _load_plans() -> List[dict]:
    if not os.path.exists(CASE_PLANS_FILE):
        return []
    with open(CASE_PLANS_FILE, "r") as f:
        return json.load(f)


def _save_plans(plans: List[dict]) -> None:
    os.makedirs(os.path.dirname(CASE_PLANS_FILE), exist_ok=True)
    with open(CASE_PLANS_FILE, "w") as f:
        json.dump(plans, f, indent=2)


def _find_plan(plan_id: str) -> dict | None:
    return next((p for p in _load_plans() if p["plan_id"] == plan_id), None)


def _upsert_plan(updated: dict) -> None:
    plans = _load_plans()
    plans = [p if p["plan_id"] != updated["plan_id"] else updated for p in plans]
    if not any(p["plan_id"] == updated["plan_id"] for p in plans):
        plans.append(updated)
    _save_plans(plans)


# ─── Tool input schemas ───────────────────────────────────────────────────────

class SaveCasePlanInput(BaseModel):
    plan_json: str = Field(description="JSON string of the complete CasePlan dict to persist")


class GetCasePlanInput(BaseModel):
    plan_id: str = Field(description="UUID of the case plan to retrieve")


class SubmitForApprovalInput(BaseModel):
    plan_id: str = Field(description="UUID of the case plan to submit for Admin approval")


class ApproveCasePlanInput(BaseModel):
    plan_id: str = Field(description="UUID of the case plan to approve")
    approved_by: str = Field(description="Name or email of the approver (must be Admin)")


class RejectCasePlanInput(BaseModel):
    plan_id: str = Field(description="UUID of the case plan to reject")
    reason: str = Field(description="Reason for rejection")


class ActivateCasePlanInput(BaseModel):
    plan_id: str = Field(description="UUID of the case plan to activate")


class CheckOverdueInput(BaseModel):
    plan_id: str = Field(description="UUID of the case plan to check for overdue stages")


class ListPlansInput(BaseModel):
    status_filter: str = Field(default="", description="Optional status to filter by")


class EvaluateCasePlanInput(BaseModel):
    plan_id: str = Field(description="UUID of the draft case plan to evaluate")


class SaveReviewDocumentInput(BaseModel):
    plan_id: str = Field(description="UUID of the case plan")
    review_document: str = Field(description="Full formatted review document text to attach to the plan")


# ─── Tools ───────────────────────────────────────────────────────────────────

class SaveCasePlanTool(BaseTool):
    name: str = "save_case_plan"
    description: str = "Persist a case plan (as JSON) to the data store. Returns the plan_id."
    args_schema: Type[BaseModel] = SaveCasePlanInput

    def _run(self, plan_json: str) -> str:
        try:
            plan_dict = json.loads(plan_json)
            _upsert_plan(plan_dict)
            return f"Case plan saved. plan_id={plan_dict['plan_id']}"
        except Exception as e:
            return f"ERROR saving plan: {e}"


class GetCasePlanTool(BaseTool):
    name: str = "get_case_plan"
    description: str = "Retrieve a case plan by plan_id. Returns full JSON of the plan."
    args_schema: Type[BaseModel] = GetCasePlanInput

    def _run(self, plan_id: str) -> str:
        plan = _find_plan(plan_id)
        if not plan:
            return f"ERROR: plan_id={plan_id} not found."
        return json.dumps(plan, indent=2)


class SubmitForApprovalTool(BaseTool):
    name: str = "submit_case_plan_for_approval"
    description: str = (
        "Change a DRAFT case plan status to PENDING_APPROVAL and notify the Admin. "
        "The plan cannot be activated until Admin approves."
    )
    args_schema: Type[BaseModel] = SubmitForApprovalInput

    def _run(self, plan_id: str) -> str:
        plan = _find_plan(plan_id)
        if not plan:
            return f"ERROR: plan_id={plan_id} not found."
        if plan["status"] != PlanStatus.DRAFT:
            return f"ERROR: Plan status is '{plan['status']}', must be 'draft' to submit."
        plan["status"] = PlanStatus.PENDING_APPROVAL
        _upsert_plan(plan)
        notify_admin_case_plan_pending(plan_id, plan["visa_type"], plan["client_name"])
        return (
            f"Plan {plan_id} submitted for Admin approval. "
            f"Admin has been notified. Plan is LOCKED until approved."
        )


class SubmitForAdminReviewTool(BaseTool):
    name: str = "submit_for_admin_review"
    description: str = (
        "Submit a fully evaluated case plan to Admin with the complete review document. "
        "HARD STOP: refuses if evaluation has not passed or review document is missing."
    )
    args_schema: Type[BaseModel] = SubmitForApprovalInput

    def _run(self, plan_id: str) -> str:
        plan = _find_plan(plan_id)
        if not plan:
            return f"ERROR: plan_id={plan_id} not found."
        if plan["status"] != PlanStatus.DRAFT:
            return f"ERROR: Plan status is '{plan['status']}', must be 'draft' to submit."
        if not plan.get("evaluation_passed"):
            return (
                f"HARD STOP: Plan {plan_id} cannot be submitted. "
                f"Evaluation has not passed. Run evaluate_case_plan_draft first."
            )
        if not plan.get("review_document"):
            return (
                f"HARD STOP: Plan {plan_id} has no review document. "
                f"Generate the review document and call save_review_document first."
            )
        plan["status"] = PlanStatus.PENDING_APPROVAL
        _upsert_plan(plan)
        notify_admin_full_review(
            plan_id=plan_id,
            visa_type=plan["visa_type"],
            client_name=plan["client_name"],
            review_document=plan["review_document"],
        )
        return (
            f"Plan {plan_id} submitted to Admin with full review document. "
            f"Plan is LOCKED until Admin approves or rejects."
        )


class ApproveCasePlanTool(BaseTool):
    name: str = "approve_case_plan"
    description: str = "Admin approves a pending case plan, allowing it to be activated."
    args_schema: Type[BaseModel] = ApproveCasePlanInput

    def _run(self, plan_id: str, approved_by: str) -> str:
        plan = _find_plan(plan_id)
        if not plan:
            return f"ERROR: plan_id={plan_id} not found."
        if plan["status"] != PlanStatus.PENDING_APPROVAL:
            return f"ERROR: Plan status is '{plan['status']}', must be 'pending_approval' to approve."
        plan["status"] = PlanStatus.APPROVED
        plan["approved_at"] = datetime.now().isoformat()
        plan["approved_by"] = approved_by
        _upsert_plan(plan)
        return f"Plan {plan_id} APPROVED by {approved_by}. It can now be activated."


class RejectCasePlanTool(BaseTool):
    name: str = "reject_case_plan"
    description: str = "Admin rejects a pending case plan, returning it to draft with a reason."
    args_schema: Type[BaseModel] = RejectCasePlanInput

    def _run(self, plan_id: str, reason: str) -> str:
        plan = _find_plan(plan_id)
        if not plan:
            return f"ERROR: plan_id={plan_id} not found."
        if plan["status"] != PlanStatus.PENDING_APPROVAL:
            return f"ERROR: Plan must be 'pending_approval' to reject."
        plan["status"] = PlanStatus.DRAFT
        plan["rejection_reason"] = reason
        _upsert_plan(plan)
        return f"Plan {plan_id} rejected. Reason: {reason}. Returned to DRAFT."


class ActivateCasePlanTool(BaseTool):
    name: str = "activate_case_plan"
    description: str = (
        "Activate an APPROVED case plan. HARD STOP: refuses if not Admin-approved."
    )
    args_schema: Type[BaseModel] = ActivateCasePlanInput

    def _run(self, plan_id: str) -> str:
        plan = _find_plan(plan_id)
        if not plan:
            return f"ERROR: plan_id={plan_id} not found."
        if plan["status"] == PlanStatus.ACTIVE:
            return f"Plan {plan_id} is already active."
        if plan["status"] != PlanStatus.APPROVED:
            return (
                f"HARD STOP: Plan {plan_id} cannot be activated. "
                f"Current status is '{plan['status']}'. Admin approval required."
            )
        plan["status"] = PlanStatus.ACTIVE
        _upsert_plan(plan)
        return f"Plan {plan_id} is now ACTIVE."


class CheckOverdueStagesTool(BaseTool):
    name: str = "check_overdue_stages"
    description: str = (
        "Check all stages in a case plan for overdue dates. "
        "Flags overdue stages and notifies Peter immediately."
    )
    args_schema: Type[BaseModel] = CheckOverdueInput

    def _run(self, plan_id: str) -> str:
        plan_dict = _find_plan(plan_id)
        if not plan_dict:
            return f"ERROR: plan_id={plan_id} not found."

        overdue_found = []
        for stage in plan_dict.get("stages", []):
            if stage.get("status") == StageStatus.COMPLETED:
                continue
            expected = stage.get("expected_completion_date")
            if not expected:
                continue
            expected_date = datetime.strptime(expected, "%Y-%m-%d").date()
            if datetime.today().date() > expected_date:
                stage["status"] = StageStatus.OVERDUE
                overdue_found.append(stage)
                notify_peter_overdue_stage(
                    plan_id=plan_id,
                    client_name=plan_dict["client_name"],
                    stage_name=stage["name"],
                    expected_date=expected,
                )

        if overdue_found:
            _upsert_plan(plan_dict)
            names = [s["name"] for s in overdue_found]
            return f"OVERDUE STAGES DETECTED: {names}. Peter notified for each."
        return f"No overdue stages found in plan {plan_id}."


class ListCasePlansTool(BaseTool):
    name: str = "list_case_plans"
    description: str = "List all case plans, optionally filtered by status."
    args_schema: Type[BaseModel] = ListPlansInput

    def _run(self, status_filter: str = "") -> str:
        plans = _load_plans()
        if status_filter:
            plans = [p for p in plans if p.get("status") == status_filter]
        if not plans:
            return "No case plans found."
        return "\n".join(
            f"plan_id={p['plan_id']} | {p['visa_type']} | {p['client_name']} | status={p['status']}"
            for p in plans
        )


# ─── Evaluator criteria (used by both the tool and the agent directly) ────────

EVALUATION_CRITERIA = """You are a senior immigration case manager evaluating a draft case plan.
Check every item below and report PASS or FAIL for each:

1. COMPLETENESS      — Does the plan have at least 4 stages?
2. STAGE NAMES       — Are stage names clear and specific to the visa type?
3. DOCUMENTS         — Does every stage list at least one required document?
4. TIMELINES         — Are estimated_duration_days realistic (non-zero)?
5. DATES             — Does every stage have an expected_completion_date?
6. RESPONSIBLE PARTY — Is every stage assigned to a responsible party?
7. SEQUENCING        — Do stages follow a logical order?
8. COVERAGE          — Are all key phases covered: intake, document collection,
                       form prep, filing, government processing, decision/outcome?

Output format:
EVALUATION REPORT
─────────────────
Visa Type   : <type>
Client      : <name>
Total Stages: <n>

CHECKLIST:
1. Completeness      : PASS/FAIL — <comment>
2. Stage Names       : PASS/FAIL — <comment>
3. Documents         : PASS/FAIL — <comment>
4. Timelines         : PASS/FAIL — <comment>
5. Dates             : PASS/FAIL — <comment>
6. Responsible Party : PASS/FAIL — <comment>
7. Sequencing        : PASS/FAIL — <comment>
8. Coverage          : PASS/FAIL — <comment>

OVERALL RESULT: PASS / FAIL
ISSUES FOUND  : <list failures>
RECOMMENDATIONS: <suggestions>
"""


class EvaluateCasePlanTool(BaseTool):
    name: str = "evaluate_case_plan_draft"
    description: str = (
        "Evaluate a draft case plan against quality criteria: completeness, "
        "stages, documents, timelines, responsible parties, and sequencing. "
        "Updates the plan with evaluation_passed flag and evaluation_report."
    )
    args_schema: Type[BaseModel] = EvaluateCasePlanInput

    def _run(self, plan_id: str) -> str:
        plan = _find_plan(plan_id)
        if not plan:
            return f"ERROR: plan_id={plan_id} not found."
        if plan["status"] != PlanStatus.DRAFT:
            return f"ERROR: Plan must be 'draft' to evaluate. Current: {plan['status']}"

        llm = ChatOpenAI(model=OPENAI_MODEL, api_key=OPENAI_API_KEY, temperature=0)
        messages = [
            SystemMessage(content=EVALUATION_CRITERIA),
            HumanMessage(content=f"Evaluate this case plan:\n\n{json.dumps(plan, indent=2)}"),
        ]
        report = llm.invoke(messages).content
        passed = "OVERALL RESULT: PASS" in report
        plan["evaluation_report"] = report
        plan["evaluation_passed"] = passed
        _upsert_plan(plan)

        suffix = "" if passed else "\n\nACTION REQUIRED: Fix issues before generating the Admin review."
        return f"EVALUATION COMPLETE\n\n{report}{suffix}"


class SaveReviewDocumentTool(BaseTool):
    name: str = "save_review_document"
    description: str = "Attach a formatted review document to a case plan before Admin submission."
    args_schema: Type[BaseModel] = SaveReviewDocumentInput

    def _run(self, plan_id: str, review_document: str) -> str:
        plan = _find_plan(plan_id)
        if not plan:
            return f"ERROR: plan_id={plan_id} not found."
        plan["review_document"] = review_document
        _upsert_plan(plan)
        return f"Review document saved to plan {plan_id}."


def get_case_plan_tools() -> list:
    return [
        SaveCasePlanTool(),
        GetCasePlanTool(),
        SubmitForApprovalTool(),
        SubmitForAdminReviewTool(),
        ApproveCasePlanTool(),
        RejectCasePlanTool(),
        ActivateCasePlanTool(),
        CheckOverdueStagesTool(),
        ListCasePlansTool(),
        EvaluateCasePlanTool(),
        SaveReviewDocumentTool(),
    ]
