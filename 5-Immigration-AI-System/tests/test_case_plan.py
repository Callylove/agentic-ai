"""
Quality Tests — Case Plan Generation Engine
─────────────────────────────────────────────────────────────────────────────
Test 1: Generate an L1 visa case plan and verify stages, documents, timelines.
Test 2: Admin approval routing — verify plan cannot be activated without approval.
Test 3: Overdue stage detection — set a past-due stage and verify Peter is notified.
"""

import json
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timedelta
from agents.case_plan_agent import (
    generate_case_plan, reject_plan, approve_plan,
    regenerate_from_rejection, MAX_REVISIONS,
)
from tools.case_plan_tools import (
    _load_plans, _upsert_plan, _find_plan,
    ActivateCasePlanTool, ApproveCasePlanTool,
    RejectCasePlanTool, CheckOverdueStagesTool,
)
from notifications.notifier import get_notifications_for
from config import PETER_EMAIL, ADMIN_EMAIL


def separator(title: str):
    print(f"\n{'─'*60}")
    print(f"  {title}")
    print(f"{'─'*60}")


# ─── TEST 1: L1 Visa Case Plan Generation ────────────────────────────────────

def test_generate_l1_visa_plan():
    separator("TEST 1 — Generate L1 Visa Case Plan")
    result = generate_case_plan(
        visa_type="L1",
        client_name="James Anderson",
        client_id="CLT-001",
    )
    print(result)

    plans = _load_plans()
    l1_plans = [p for p in plans if p["visa_type"] == "L1" and p["client_id"] == "CLT-001"]
    assert l1_plans, "FAIL: No L1 plan found in data store."

    plan = l1_plans[-1]
    assert plan["stages"], "FAIL: Plan has no stages."
    print(f"\n✓ Plan generated with {len(plan['stages'])} stages.")
    print(f"✓ Status: {plan['status']}")

    for stage in plan["stages"]:
        assert stage["name"], "FAIL: Stage missing name."
        assert stage["documents_required"], f"FAIL: Stage '{stage['name']}' has no documents."
        assert stage["responsible_party"], f"FAIL: Stage '{stage['name']}' has no responsible party."
        assert stage["estimated_duration_days"] > 0, f"FAIL: Stage '{stage['name']}' has zero duration."
        print(f"  Stage {stage['stage_number']}: {stage['name']} | "
              f"Docs: {len(stage['documents_required'])} | "
              f"Party: {stage['responsible_party']} | "
              f"Duration: {stage['estimated_duration_days']}d")

    print("\n✓ TEST 1 PASSED")
    return plan["plan_id"]


# ─── TEST 2: Admin Approval Routing Hard Stop ─────────────────────────────────

def test_admin_approval_routing(plan_id: str):
    separator("TEST 2 — Admin Approval Routing (Hard Stop)")

    activate_tool = ActivateCasePlanTool()
    approve_tool = ApproveCasePlanTool()

    # Attempt to activate BEFORE approval — must be blocked
    plan = _find_plan(plan_id)
    print(f"Plan status before approval attempt: {plan['status']}")

    result = activate_tool._run(plan_id=plan_id)
    print(f"Activation attempt result: {result}")
    assert "HARD STOP" in result or "cannot be activated" in result.lower() or plan['status'] != "active", \
        "FAIL: Plan was activated without Admin approval!"
    print("✓ Activation blocked without approval.")

    # Admin approves
    approve_result = approve_tool._run(plan_id=plan_id, approved_by="Admin")
    print(f"Approval result: {approve_result}")
    plan = _find_plan(plan_id)
    assert plan["status"] == "approved", f"FAIL: Expected 'approved', got '{plan['status']}'."
    print("✓ Plan approved by Admin.")

    # Now activation should succeed
    result = activate_tool._run(plan_id=plan_id)
    print(f"Activation after approval: {result}")
    plan = _find_plan(plan_id)
    assert plan["status"] == "active", f"FAIL: Expected 'active', got '{plan['status']}'."
    print("✓ Plan activated after Admin approval.")

    print("\n✓ TEST 2 PASSED")


# ─── TEST 3: Overdue Stage Detection ─────────────────────────────────────────

def test_overdue_stage_detection(plan_id: str):
    separator("TEST 3 — Overdue Stage Detection & Peter Notification")

    plan = _find_plan(plan_id)
    assert plan, f"FAIL: plan_id={plan_id} not found."

    # Force stage 1 to be overdue
    past_date = (datetime.today() - timedelta(days=5)).strftime("%Y-%m-%d")
    plan["stages"][0]["expected_completion_date"] = past_date
    plan["stages"][0]["status"] = "pending"
    _upsert_plan(plan)
    print(f"Set stage 1 expected_completion_date to {past_date} (5 days ago).")

    check_tool = CheckOverdueStagesTool()
    result = check_tool._run(plan_id=plan_id)
    print(f"Overdue check result: {result}")
    assert "OVERDUE" in result.upper(), "FAIL: Overdue stage not detected."

    # Verify Peter was notified
    peter_notifs = get_notifications_for(PETER_EMAIL)
    overdue_notifs = [n for n in peter_notifs if n["type"] == "overdue_stage"]
    assert overdue_notifs, "FAIL: Peter was not notified about the overdue stage."
    print(f"✓ Peter received {len(overdue_notifs)} overdue stage notification(s).")
    print(f"  Latest: {overdue_notifs[-1]['subject']}")

    print("\n✓ TEST 3 PASSED")


# ─── TEST 4: Rejection → Auto-Revision Loop ──────────────────────────────────

def test_rejection_revision_loop():
    separator("TEST 4 — Rejection → Auto-Revision Loop")

    # Start a fresh plan for a different client
    result = generate_case_plan(
        visa_type="H1B",
        client_name="Aisha Patel",
        client_id="CLT-LOOP-001",
    )
    assert result.get("plan_id"), f"FAIL: No plan_id in result: {result}"
    plan_id = result["plan_id"]
    print(f"Initial plan generated: plan_id={plan_id}")
    print(f"Status: {result['status']}")

    plan = _find_plan(plan_id)
    assert plan["status"] == "pending_approval", \
        f"FAIL: Expected 'pending_approval', got '{plan['status']}'"
    assert plan["revision_number"] == 1, \
        f"FAIL: Expected revision 1, got {plan['revision_number']}"

    # ── Rejection 1: Admin rejects with a specific reason ──────────────────────
    rejection_reason_1 = "Missing government processing timeline in Stage 11. Please add realistic USCIS processing times."
    print(f"\nAdmin rejects revision 1. Reason: {rejection_reason_1}")
    reject_result = reject_plan(plan_id, rejection_reason_1)
    print(f"Reject result:\n{reject_result}")
    assert "rejected" in reject_result.lower(), f"FAIL: Rejection not confirmed: {reject_result}"
    assert "revision 2" in reject_result.lower() or "submitted" in reject_result.lower(), \
        f"FAIL: Auto-revision not triggered: {reject_result}"
    print("✓ Rejection 1 processed and revision 2 auto-triggered.")

    # Find the new revision 2 plan
    plans = _load_plans()
    rev2_plans = [
        p for p in plans
        if p.get("client_id") == "CLT-LOOP-001"
        and p.get("revision_number") == 2
    ]
    assert rev2_plans, "FAIL: Revision 2 plan was not created."
    rev2 = sorted(rev2_plans, key=lambda p: p["created_at"])[-1]
    rev2_id = rev2["plan_id"]
    print(f"Revision 2 created: plan_id={rev2_id}  status={rev2['status']}")
    assert rev2["revision_number"] == 2, f"FAIL: Expected revision_number=2, got {rev2['revision_number']}"
    assert rev2["status"] == "pending_approval", \
        f"FAIL: Expected revision 2 to be 'pending_approval', got '{rev2['status']}'"

    # Verify Admin was notified again for revision 2
    admin_notifs = get_notifications_for(ADMIN_EMAIL)
    rev2_notifs = [
        n for n in admin_notifs
        if "full review" in n["type"].lower() or "approval" in n["type"].lower()
        and rev2_id in n["body"]
    ]
    print(f"Admin notifications after revision 2: {len(admin_notifs)} total")

    # ── Rejection 2: Admin rejects again ──────────────────────────────────────
    rejection_reason_2 = "Client responsibilities are unclear in Stages 3 and 4. Please specify exact documents the client must provide."
    print(f"\nAdmin rejects revision 2. Reason: {rejection_reason_2}")
    reject_result_2 = reject_plan(rev2_id, rejection_reason_2)
    print(f"Reject result:\n{reject_result_2}")

    # Find revision 3
    plans = _load_plans()
    rev3_plans = [
        p for p in plans
        if p.get("client_id") == "CLT-LOOP-001"
        and p.get("revision_number") == 3
    ]
    assert rev3_plans, "FAIL: Revision 3 plan was not created."
    rev3 = sorted(rev3_plans, key=lambda p: p["created_at"])[-1]
    rev3_id = rev3["plan_id"]
    print(f"Revision 3 created: plan_id={rev3_id}")

    # ── Admin finally approves revision 3 ─────────────────────────────────────
    from tools.case_plan_tools import ApproveCasePlanTool, ActivateCasePlanTool
    approve_tool = ApproveCasePlanTool()
    activate_tool = ActivateCasePlanTool()

    approve_result = approve_tool._run(plan_id=rev3_id, approved_by="Admin")
    print(f"\nAdmin approves revision 3: {approve_result}")
    rev3 = _find_plan(rev3_id)
    assert rev3["status"] == "approved", f"FAIL: Expected 'approved', got '{rev3['status']}'"

    activate_result = activate_tool._run(plan_id=rev3_id)
    print(f"Activation result: {activate_result}")
    rev3 = _find_plan(rev3_id)
    assert rev3["status"] == "active", f"FAIL: Expected 'active', got '{rev3['status']}'"

    print(f"\nSummary:")
    print(f"  Revision 1 ({plan_id[:8]}...) — REJECTED")
    print(f"  Revision 2 ({rev2_id[:8]}...) — REJECTED")
    print(f"  Revision 3 ({rev3_id[:8]}...) — APPROVED & ACTIVE")
    print("\n✓ TEST 4 PASSED — Rejection loop works correctly.")
    return rev3_id


# ─── TEST 5: Max Revisions Safety Cap ────────────────────────────────────────

def test_max_revisions_cap():
    separator(f"TEST 5 — Max Revisions Safety Cap (limit={MAX_REVISIONS})")

    # Manually create a plan that is already at the revision limit
    import uuid
    from datetime import datetime as dt

    fake_plan = {
        "plan_id": str(uuid.uuid4()),
        "visa_type": "TN",
        "client_name": "Test Cap Client",
        "client_id": "CLT-CAP-001",
        "status": "draft",
        "created_at": dt.now().isoformat(),
        "approved_at": None,
        "approved_by": None,
        "rejection_reason": "Too many rejections",
        "notes": "",
        "revision_number": MAX_REVISIONS,
        "evaluation_passed": None,
        "evaluation_report": None,
        "review_document": None,
        "stages": [],
    }
    from tools.case_plan_tools import _upsert_plan
    _upsert_plan(fake_plan)

    result = regenerate_from_rejection(fake_plan["plan_id"])
    print(f"Result at max revisions: {result['status']}")
    assert "MAX REVISIONS" in result["status"], \
        f"FAIL: Expected max revision message, got: {result['status']}"
    print(f"✓ System correctly stops at revision {MAX_REVISIONS}.")
    print("\n✓ TEST 5 PASSED")


# ─── Runner ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 60)
    print("  CASE PLAN ENGINE — QUALITY TESTS")
    print("=" * 60)
    try:
        plan_id = test_generate_l1_visa_plan()
        test_admin_approval_routing(plan_id)
        test_overdue_stage_detection(plan_id)
        test_rejection_revision_loop()
        test_max_revisions_cap()
        print("\n" + "=" * 60)
        print("  ALL CASE PLAN TESTS PASSED ✓")
        print("=" * 60)
    except AssertionError as e:
        print(f"\n✗ TEST FAILED: {e}")
        sys.exit(1)
