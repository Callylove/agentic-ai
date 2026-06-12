"""
Immigration AI System — Main Entry Point
─────────────────────────────────────────────────────────────────────────────
Run individual engines or the full quality test suite from here.

Usage:
  python main.py                        # interactive menu
  python main.py case-plan              # run case plan tests
  python main.py name-verification      # run name verification tests
  python main.py all                    # run all tests
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def run_case_plan_tests():
    from tests.test_case_plan import (
        test_generate_l1_visa_plan,
        test_admin_approval_routing,
        test_overdue_stage_detection,
    )
    plan_id = test_generate_l1_visa_plan()
    test_admin_approval_routing(plan_id)
    test_overdue_stage_detection(plan_id)
    print("\n✓ ALL CASE PLAN TESTS PASSED")


def run_name_verification_tests():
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
    print("\n✓ ALL NAME VERIFICATION TESTS PASSED")


def interactive_menu():
    print("\n" + "="*60)
    print("  IMMIGRATION AI SYSTEM")
    print("="*60)
    print("  1. Generate case plan (interactive)")
    print("  2. Verify a document name (interactive)")
    print("  3. Run Case Plan quality tests")
    print("  4. Run Name Verification quality tests")
    print("  5. Run ALL quality tests")
    print("  q. Quit")
    print()

    choice = input("Select option: ").strip().lower()

    if choice == "1":
        from agents.case_plan_agent import generate_case_plan
        visa_type = input("Visa type (e.g. L1, H1B, EB2): ").strip()
        client_name = input("Client name: ").strip()
        client_id = input("Client ID: ").strip()
        result = generate_case_plan(visa_type, client_name, client_id)
        print(f"\nResult:\n{result}")

    elif choice == "2":
        from agents.name_verification_agent import verify_document
        doc_id = input("Document ID: ").strip()
        client_id = input("Client ID: ").strip()
        name = input("Name as it appears in document: ").strip()
        result = verify_document(doc_id, client_id, name)
        print(f"\nResult:\n{result}")

    elif choice == "3":
        run_case_plan_tests()

    elif choice == "4":
        run_name_verification_tests()

    elif choice == "5":
        run_case_plan_tests()
        run_name_verification_tests()
        print("\n" + "="*60)
        print("  ALL QUALITY TESTS PASSED ✓")
        print("="*60)

    elif choice == "q":
        sys.exit(0)

    else:
        print("Invalid option.")


if __name__ == "__main__":
    args = sys.argv[1:]

    if not args:
        interactive_menu()
    elif args[0] == "case-aplan":
        run_case_plan_tests()
    elif args[0] == "name-verification":
        run_name_verification_tests()
    elif args[0] == "all":
        run_case_plan_tests()
        run_name_verification_tests()
        print("\n" + "="*60)
        print("  ALL QUALITY TESTS PASSED ✓")
        print("="*60)
    else:
        print(f"Unknown command: {args[0]}")
        print("Usage: python main.py [case-plan | name-verification | all]")
        sys.exit(1)
