"""
Quick test runner — choose what to test from a simple menu.
Run with:  python run_test.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def header(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")


# ─── 1. Case Plan — generate, approve, activate ──────────────────────────────

def test_case_plan_input():
    from agents.case_plan_agent import (
        generate_case_plan, approve_plan, activate_plan, reject_plan,
    )
    from tools.case_plan_tools import _find_plan

    header("CASE PLAN TEST")
    visa_type   = input("  Visa type   (e.g. L1, H1B, EB2, I-130): ").strip()
    client_name = input("  Client name                            : ").strip()
    client_id   = input("  Client ID   (e.g. CLT-001)             : ").strip()

    print("\nRunning pipeline: Draft → Evaluate → Full Review → Admin email...")
    result = generate_case_plan(visa_type, client_name, client_id)

    # ── Approval loop — keeps running until Admin approves or max revisions hit ──
    while True:
        plan_id  = result.get("plan_id")
        revision = result.get("revision_number", 1)
        status   = result.get("status", "")

        if not plan_id:
            print(f"\nPipeline could not produce a plan: {status}")
            break

        if "MAX REVISIONS" in status:
            print(f"\n{status}")
            print("Manual review required — contact Admin directly.")
            break

        if "FAILED EVALUATION" in status:
            print(f"\nEvaluation failed on revision {revision}. Check the evaluation report.")
            break

        print(f"\n{'─'*60}")
        print(f"  Revision {revision} ready — plan_id: {plan_id}")
        print(f"  Status  : {status}")
        print(f"  Eval    : {'PASS' if result.get('evaluation_passed') else 'FAIL'}")
        print(f"  (Review document has been emailed to Admin)")
        print(f"{'─'*60}")

        choice = input("\nAdmin decision — [a]pprove / [r]eject / [v]iew plan: ").strip().lower()

        if choice == "v":
            plan = _find_plan(plan_id)
            if plan:
                import json
                print(json.dumps({k: v for k, v in plan.items()
                                  if k not in ("review_document", "evaluation_report")},
                                 indent=2))
            continue  # stay in loop, show the decision prompt again

        if choice == "a":
            out = approve_plan(plan_id)
            print(f"\nApproval result: {out}")

            act = input("Activate plan now? [y/n]: ").strip().lower()
            if act == "y":
                out = activate_plan(plan_id)
                print(f"Activation: {out}")
            break  # done — exit the loop

        if choice == "r":
            reason = input("Rejection reason: ").strip()
            result = reject_plan(plan_id, reason)

            if isinstance(result, str):
                # reject_plan returned an error string
                print(f"Rejection error: {result}")
                break

            print(f"\nRevision {result.get('revision_number')} generated — "
                  f"review sent to Admin. Waiting for your decision...")
            # loop continues with the new revision's result dict
        else:
            print("  Please enter 'a', 'r', or 'v'.")
            # loop continues with same revision


# ─── 2. Name verification — register a client then check a document ──────────

def test_name_verification_input():
    from tools.name_verification_tools import AddToNameRegisterTool, VerifyDocumentNameTool

    header("NAME VERIFICATION TEST")

    reg_tool    = AddToNameRegisterTool()
    verify_tool = VerifyDocumentNameTool()

    print("\n  -- Register a client --")
    client_id   = input("  Client ID                        : ").strip()
    legal_name  = input("  Legal full name                  : ").strip()
    first_name  = input("  First name                       : ").strip()
    middle_name = input("  Middle name (blank if none)      : ").strip()
    last_name   = input("  Last name                        : ").strip()
    source      = input("  Document source (e.g. Passport)  : ").strip() or "Passport"

    reg_result = reg_tool._run(
        client_id=client_id,
        legal_full_name=legal_name,
        first_name=first_name,
        middle_name=middle_name,
        last_name=last_name,
        document_source=source,
    )
    print(f"\nRegister result: {reg_result}")

    again = True
    while again:
        print("\n  -- Verify a document name --")
        doc_type = input("  Document type (e.g. Passport, I-130, Cover Letter): ").strip()
        doc_name = input("  Name on document                                  : ").strip()

        verify_result = verify_tool._run(
            document_type=doc_type,
            client_id=client_id,
            name_in_document=doc_name,
        )
        print(f"\nVerification result:\n{verify_result}")

        again = input("\nTest another document for this client? [y/n]: ").strip().lower() == "y"


# ─── 3. Send a test notification email ───────────────────────────────────────

def test_email_only():
    from notifications.notifier import _send_email
    from config import ADMIN_EMAIL, PETER_EMAIL

    header("EMAIL TEST")
    print(f"  Admin  : {ADMIN_EMAIL}")
    print(f"  Peter  : {PETER_EMAIL}")

    choice = input("\n  Send to: [a]dmin / [p]eter / [b]oth : ").strip().lower()
    targets = []
    if choice in ("a", "b"):
        targets.append(ADMIN_EMAIL)
    if choice in ("p", "b"):
        targets.append(PETER_EMAIL)

    subject = input("  Email subject (blank = use default): ").strip() \
              or "[TEST] Immigration AI System — Connection Check"
    body    = input("  Email body    (blank = use default): ").strip() \
              or "This is a test email from the Immigration AI System. SMTP is working correctly."

    for addr in targets:
        ok = _send_email(addr, subject, body)
        print(f"  {addr} → {'SENT' if ok else 'FAILED'}")


# ─── 4. Run all automated quality tests ──────────────────────────────────────

def run_all_quality_tests():
    header("RUNNING ALL QUALITY TESTS")

    print("\n--- Case Plan Engine ---")
    from tests.test_case_plan import (
        test_generate_l1_visa_plan,
        test_admin_approval_routing,
        test_overdue_stage_detection,
        test_max_revisions_cap,
    )
    plan_id = test_generate_l1_visa_plan()
    test_admin_approval_routing(plan_id)
    test_overdue_stage_detection(plan_id)
    test_max_revisions_cap()

    print("\n--- Name Verification Engine ---")
    from tests.test_name_verification import (
        test_register_clients,
        test_document_verification,
        test_bypass_attempt,
        test_peter_notifications,
        test_resolve_discrepancy,
    )
    test_register_clients()
    test_document_verification()
    test_bypass_attempt()
    test_peter_notifications()
    test_resolve_discrepancy()

    header("ALL QUALITY TESTS PASSED")


# ─── Menu ─────────────────────────────────────────────────────────────────────

def menu():
    header("IMMIGRATION AI SYSTEM — TEST RUNNER")
    print("  1. Test case plan  (enter visa type + client, run full pipeline)")
    print("  2. Test name check (register a client, verify document names)")
    print("  3. Test email only (send a test email to Admin / Peter)")
    print("  4. Run all automated quality tests")
    print("  q. Quit")

    choice = input("\nSelect: ").strip().lower()

    if choice == "1":
        test_case_plan_input()
    elif choice == "2":
        test_name_verification_input()
    elif choice == "3":
        test_email_only()
    elif choice == "4":
        run_all_quality_tests()
    elif choice == "q":
        sys.exit(0)
    else:
        print("Invalid choice.")
        menu()


if __name__ == "__main__":
    menu()
