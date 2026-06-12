"""
Case Plan Generation Engine — 3-Step Pipeline
─────────────────────────────────────────────────────────────────────────────
Pipeline:
  Step 1 — DRAFT      : Generate a complete draft case plan.
  Step 2 — EVALUATOR  : Evaluate the draft against firm standards and the
                         master case plan guide. Must PASS before proceeding.
  Step 3 — FULL REVIEW: Generate a polished Admin review document and submit.
                         Plan is LOCKED until Admin approves.

The firm's actual case plan (case_plan.docx) is embedded as the master guide.
"""

import json
from datetime import datetime

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from langchain.agents import create_agent

from config import OPENAI_API_KEY, OPENAI_MODEL, MAX_REVISIONS
from tools.case_plan_tools import (
    get_case_plan_tools,
    EVALUATION_CRITERIA,
    _load_plans,
    _find_plan,
    _upsert_plan,
)
from models.case_plan import PlanStatus


# ─── Master Case Plan Guide (from case_plan.docx) ────────────────────────────
# The firm's actual process. Used as reference for generating and evaluating plans.

MASTER_CASE_PLAN_GUIDE = """
FIRM'S MASTER CASE PLAN GUIDE (Reference: case_plan.docx)
══════════════════════════════════════════════════════════

STAGE STRUCTURE (adapt stages, forms, and documents per visa type):

Stage 1  — Client Intake & Questionnaire
  Action  : Send questionnaire to client for completion
  Timeline: 3–5 business days from receipt of payment
  Docs    : Engagement letter, payment receipt, completed questionnaire
  Party   : Paralegal

Stage 2  — Application Form Preparation
  Action  : Begin completing all application forms
  Timeline: 6–8 business days following receipt of completed questionnaire
  Docs    : All applicable USCIS/NVC forms (I-130, I-130A, DS-260, etc.)
  Party   : Attorney / Paralegal

Stage 3  — Additional Questions (if needed)
  Action  : Send follow-up clarification questions to client
  Timeline: 2–3 business days from Stage 2 completion
  Docs    : Client clarification responses
  Party   : Paralegal

Stage 4  — Supporting Documents Collection
  Action  : Send client list of additional required documents
  Timeline: 5–6 business days following completion of all forms
  Docs    : Passport, birth/marriage certificates, police clearances,
            financial records, sponsor documents, photos
  Party   : Client

Stage 5  — Document Review & Further Requests
  Action  : Review submitted documents; request corrections if needed
  Timeline: 2–3 business days
  Docs    : Document review checklist, correction requests
  Party   : Peter (Case Manager)

Stage 6  — Form G-28 (Attorney Representation)
  Action  : Prepare and send Form G-28 for online signature
  Timeline: Scheduled after Stage 5
  Docs    : Form G-28
  Party   : Attorney

Stage 7  — Form I-130A / Supplemental Forms
  Action  : Prepare supplemental forms for manual signature
  Timeline: Scheduled after Stage 6
  Docs    : Form I-130A, supporting declarations
  Party   : Attorney

Stage 8  — Petition Preparation & Client Approval
  Action  : Assemble complete petition package for client review and approval
  Timeline: Scheduled after Stages 6 & 7
  Docs    : Complete petition package, cover letter, all supporting docs
  Party   : Attorney

Stage 9  — Filing Fee Payment
  Action  : Invoice client; collect filing fee payment
  Timeline: Prior to submission
  Docs    : Invoice, payment confirmation, filing fee receipt
  Party   : Admin

Stage 10 — Petition Submission
  Action  : Submit petition to USCIS / relevant authority
  Timeline: Same or next business day after payment confirmed
  Docs    : Filed petition, USCIS receipt notice (I-797)
  Party   : Attorney

Stage 11 — Government Processing / Await Decision
  Action  : Monitor case; respond to any RFEs
  Timeline: USCIS processing time (months; visa-type dependent)
  Docs    : Receipt notice, RFE responses if needed
  Party   : Peter (Case Manager)

Stage 12 — Approval & Next Steps
  Action  : Upon approval, invoice and initiate next phase
            (consular processing, AOS, or visa issuance)
  Timeline: 3–5 business days of receiving approval notice
  Docs    : Approval notice (I-797), DS-260, NVC checklist
  Party   : Attorney / Paralegal

FIRM NOTES:
- Estimated total timeline: 25–30 business days from completed questionnaire
  and documents (excludes government processing time).
- Steps may be combined or reordered as the case requires.
- Adapt stage names, forms, and documents to the specific visa being filed.
"""


# ─── System prompts ───────────────────────────────────────────────────────────

DRAFT_SYSTEM_PROMPT = f"""You are the Draft Case Plan Generator for an immigration law firm.

{MASTER_CASE_PLAN_GUIDE}

YOUR TASK:
Given a visa type and client details, generate a complete draft case plan that:
1. Follows the firm's master guide structure above — adapt stages for the visa type.
2. Includes ALL stages with every field:
   stage_number, name, description, documents_required (list), responsible_party,
   estimated_duration_days, expected_completion_date (YYYY-MM-DD), status="pending".
3. Sets realistic expected_completion_date for each stage relative to today's date.
4. Assigns responsible parties from: Attorney, Paralegal, Client, Admin, Peter (Case Manager).

Output the plan as a valid JSON dict with this top-level structure:
{{
  "plan_id": "<uuid4>",
  "visa_type": "<type>",
  "client_name": "<name>",
  "client_id": "<id>",
  "status": "draft",
  "created_at": "<iso datetime>",
  "approved_at": null,
  "approved_by": null,
  "rejection_reason": null,
  "notes": "",
  "evaluation_passed": null,
  "evaluation_report": null,
  "review_document": null,
  "stages": [ ... ]
}}

After generating the JSON, call save_case_plan to persist it.
"""

REVIEW_SYSTEM_PROMPT = f"""You are the Case Plan Review Writer for an immigration law firm.

{MASTER_CASE_PLAN_GUIDE}

YOUR TASK:
Given a case plan that has PASSED evaluation, generate a complete, professional
Admin Review Document and route it for approval. Follow these steps exactly:

1. Call get_case_plan to retrieve the full plan.
2. Write the review document with all sections below.
3. Call save_review_document to attach the document to the plan.
4. Call submit_for_admin_review to send it to Admin.

REVIEW DOCUMENT SECTIONS:
─────────────────────────
CASE PLAN REVIEW
Immigration Case Management System

1. CASE SUMMARY
   Client Name, Visa Type, Plan ID, Date Prepared,
   Total Stages, Estimated Duration, Target Completion Date

2. STAGE-BY-STAGE BREAKDOWN
   For each stage: number, name, responsible party, duration,
   expected completion date, documents required

3. CONSOLIDATED DOCUMENT CHECKLIST
   All documents required across all stages (grouped by stage)

4. TIMELINE OVERVIEW
   Sequential table: Stage | Name | Expected Completion Date

5. COMPLIANCE NOTE
   Confirm the plan follows the firm's master case plan guide

6. EVALUATION SUMMARY
   Brief summary of evaluation findings (all criteria passed)

7. RECOMMENDED NEXT STEPS
   First 3 actions after Admin approves

Use clear formatting with dividers and aligned columns.
"""


# ─── Agent builder ────────────────────────────────────────────────────────────

def _build_agent(system_prompt: str):
    llm = ChatOpenAI(model=OPENAI_MODEL, api_key=OPENAI_API_KEY, temperature=0)
    tools = get_case_plan_tools()
    return create_agent(llm, tools, system_prompt=system_prompt)


def _invoke(agent, user_message: str) -> str:
    result = agent.invoke({"messages": [HumanMessage(content=user_message)]})
    return result["messages"][-1].content


# ─── Step 2: Evaluator (direct LLM call — no tools needed) ───────────────────

def _run_evaluator(plan_id: str) -> tuple[bool, str]:
    plan = _find_plan(plan_id)
    if not plan:
        return False, f"ERROR: plan_id={plan_id} not found."

    llm = ChatOpenAI(model=OPENAI_MODEL, api_key=OPENAI_API_KEY, temperature=0)
    messages = [
        SystemMessage(content=EVALUATION_CRITERIA),
        HumanMessage(content=(
            f"Evaluate this draft case plan. Use the firm's master guide below as context.\n\n"
            f"MASTER GUIDE:\n{MASTER_CASE_PLAN_GUIDE}\n\n"
            f"DRAFT PLAN:\n{json.dumps(plan, indent=2)}"
        )),
    ]
    report = llm.invoke(messages).content
    passed = "OVERALL RESULT: PASS" in report
    plan["evaluation_report"] = report
    plan["evaluation_passed"] = passed
    _upsert_plan(plan)
    return passed, report


# ─── Pipeline ─────────────────────────────────────────────────────────────────


def _run_pipeline(
    visa_type: str,
    client_name: str,
    client_id: str,
    rejection_reason: str | None = None,
    revision_number: int = 1,
) -> dict:
    """
    Inner 3-step pipeline. Called by generate_case_plan and by regenerate_from_rejection.

    Step 1 — Draft       : Generate and save the case plan.
    Step 2 — Evaluate    : Check against firm standards. Fail fast if issues found.
    Step 3 — Full Review : Generate Admin review document and submit.
    """
    today = datetime.now().strftime("%Y-%m-%d")
    rev_tag = f"Revision {revision_number}" if revision_number > 1 else "Initial Draft"
    result = {
        "visa_type": visa_type,
        "client_name": client_name,
        "client_id": client_id,
        "revision_number": revision_number,
    }

    # ── Step 1: Draft ──────────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"  STEP 1 — DRAFT ({rev_tag})")
    print(f"{'='*60}")

    # When re-drafting after a rejection, inject the Admin's feedback so the
    # agent knows exactly what to fix in this revision.
    rejection_context = ""
    if rejection_reason:
        rejection_context = (
            f"\n\nREVISION CONTEXT:\n"
            f"This is revision {revision_number}. The previous version was REJECTED by Admin.\n"
            f"Admin's rejection reason: \"{rejection_reason}\"\n"
            f"You MUST address every point raised in the rejection reason."
        )

    draft_agent = _build_agent(DRAFT_SYSTEM_PROMPT)
    draft_out = _invoke(draft_agent, (
        f"Generate a complete draft case plan for:{rejection_context}\n"
        f"  Visa Type     : {visa_type}\n"
        f"  Client Name   : {client_name}\n"
        f"  Client ID     : {client_id}\n"
        f"  Today         : {today}\n"
        f"  Revision No.  : {revision_number}\n\n"
        f"Follow the firm's master guide. Set all expected_completion_dates "
        f"relative to today ({today}). Set revision_number={revision_number} "
        f"in the plan JSON. Save the draft using save_case_plan."
    ))
    result["draft_output"] = draft_out

    # Locate the freshest draft for this client
    plans = _load_plans()
    matching = [
        p for p in plans
        if p.get("client_id") == client_id and p.get("status") == PlanStatus.DRAFT
    ]
    if not matching:
        result["status"] = "FAILED — Draft was not saved."
        return result
    plan = sorted(matching, key=lambda p: p["created_at"])[-1]
    plan_id = plan["plan_id"]
    result["plan_id"] = plan_id
    print(f"\nDraft saved: plan_id={plan_id}  revision={revision_number}")

    # ── Step 2: Evaluate ───────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"  STEP 2 — EVALUATING DRAFT (Revision {revision_number})")
    print(f"{'='*60}")

    passed, evaluation_report = _run_evaluator(plan_id)
    result["evaluation_passed"] = passed
    result["evaluation_report"] = evaluation_report
    print(f"\nEvaluation: {'PASS' if passed else 'FAIL'}")
    print(evaluation_report)

    if not passed:
        result["status"] = (
            "FAILED EVALUATION — Not submitted to Admin. "
            "Fix issues in evaluation_report and regenerate."
        )
        return result

    # ── Step 3: Full Review & Submit ───────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"  STEP 3 — GENERATING FULL ADMIN REVIEW (Revision {revision_number})")
    print(f"{'='*60}")

    review_agent = _build_agent(REVIEW_SYSTEM_PROMPT)
    review_out = _invoke(review_agent, (
        f"Generate the full Admin review document for plan_id={plan_id} "
        f"(Revision {revision_number}).\n"
        + (f"Note: Previous version was rejected. Reason: \"{rejection_reason}\"\n"
           f"The review document should clearly note what was changed in this revision.\n"
           if rejection_reason else "")
        + f"Call get_case_plan, write the full review document, "
          f"call save_review_document, then call submit_for_admin_review."
    ))
    result["review_output"] = review_out
    result["status"] = f"SUBMITTED TO ADMIN — Revision {revision_number} awaiting approval."

    print(f"\n{'='*60}")
    print(f"  PIPELINE COMPLETE — plan_id={plan_id}  revision={revision_number}")
    print(f"{'='*60}")
    return result


# ─── Public functions ─────────────────────────────────────────────────────────

def generate_case_plan(visa_type: str, client_name: str, client_id: str) -> dict:
    """Start the pipeline for a brand-new case plan (revision 1)."""
    return _run_pipeline(visa_type, client_name, client_id, revision_number=1)


def regenerate_from_rejection(plan_id: str) -> dict:
    """
    Auto-triggered after Admin rejects a plan.
    Re-runs the full pipeline with the rejection reason as context so the
    agent knows exactly what to fix. Stops after MAX_REVISIONS attempts.
    """
    plan = _find_plan(plan_id)
    if not plan:
        return {"status": f"ERROR: plan_id={plan_id} not found."}

    next_revision = plan.get("revision_number", 1) + 1
    if next_revision > MAX_REVISIONS:
        return {
            "status": (
                f"MAX REVISIONS REACHED ({MAX_REVISIONS}). "
                f"Plan {plan_id} requires manual review — please contact Admin directly."
            ),
            "plan_id": plan_id,
            "revision_number": plan.get("revision_number", 1),
        }

    rejection_reason = plan.get("rejection_reason", "No reason provided.")
    print(f"\n{'='*60}")
    print(f"  AUTO-REGENERATING — Revision {next_revision}")
    print(f"  Rejection reason: {rejection_reason}")
    print(f"{'='*60}")

    return _run_pipeline(
        visa_type=plan["visa_type"],
        client_name=plan["client_name"],
        client_id=plan["client_id"],
        rejection_reason=rejection_reason,
        revision_number=next_revision,
    )


def reject_plan(plan_id: str, reason: str) -> str:
    """
    Admin rejects a plan with a reason.
    Automatically triggers a new revision so the pipeline retries without
    manual intervention. Returns a combined status message.
    """
    from tools.case_plan_tools import _find_plan as find, _upsert_plan as upsert
    from models.case_plan import PlanStatus as PS

    plan = find(plan_id)
    if not plan:
        return f"ERROR: plan_id={plan_id} not found."
    if plan["status"] != PS.PENDING_APPROVAL:
        return f"ERROR: Plan must be 'pending_approval' to reject. Current: {plan['status']}"

    plan["status"] = PS.DRAFT
    plan["rejection_reason"] = reason
    upsert(plan)
    print(f"\nPlan {plan_id} rejected by Admin. Reason: {reason}")
    print("Starting automatic revision...\n")

    regen = regenerate_from_rejection(plan_id)
    if "ERROR" in regen.get("status", "") or "MAX REVISIONS" in regen.get("status", ""):
        return f"Plan {plan_id} rejected. Auto-regeneration failed: {regen['status']}"

    return (
        f"Plan {plan_id} rejected. Reason: {reason}\n"
        f"Auto-generated revision {regen.get('revision_number')} "
        f"(plan_id={regen.get('plan_id')}) — {regen.get('status')}"
    )


def approve_plan(plan_id: str, approved_by: str = "Admin") -> str:
    agent = _build_agent(DRAFT_SYSTEM_PROMPT)
    return _invoke(agent, f"Approve case plan {plan_id}. Approved by: {approved_by}.")


def activate_plan(plan_id: str) -> str:
    agent = _build_agent(DRAFT_SYSTEM_PROMPT)
    return _invoke(agent, f"Activate case plan {plan_id}.")


def check_overdue(plan_id: str) -> str:
    agent = _build_agent(DRAFT_SYSTEM_PROMPT)
    return _invoke(agent, f"Check plan {plan_id} for overdue stages and notify Peter if any are found.")
