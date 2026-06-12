"""
Quality Tests — Legal Name Register & Verification Engine
─────────────────────────────────────────────────────────────────────────────
Test 1: Register 5 test clients with legal names.
Test 2: Verify correct names PASS.
Test 3: Preferred names, spelling variations, and middle name omissions are BLOCKED.
Test 4: Attempt to bypass name check — verify system prevents it.
Test 5: Peter receives a clear notification for every discrepancy.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.name_verification_tools import (
    AddToNameRegisterTool,
    VerifyDocumentNameTool,
    ResolveDiscrepancyTool,
    _load_checks,
)
from notifications.notifier import get_notifications_for
from config import PETER_EMAIL


def separator(title: str):
    print(f"\n{'─'*60}")
    print(f"  {title}")
    print(f"{'─'*60}")


# ─── Test clients ─────────────────────────────────────────────────────────────

TEST_CLIENTS = [
    {
        "client_id": "CLT-101",
        "legal_full_name": "John Michael O'Brien",
        "first_name": "John", "middle_name": "Michael", "last_name": "O'Brien",
        "document_source": "Passport",
    },
    {
        "client_id": "CLT-102",
        "legal_full_name": "Maria-Elena Vasquez",
        "first_name": "Maria-Elena", "middle_name": "", "last_name": "Vasquez",
        "document_source": "Passport",
    },
    {
        "client_id": "CLT-103",
        "legal_full_name": "Katherine Ann Williams",
        "first_name": "Katherine", "middle_name": "Ann", "last_name": "Williams",
        "document_source": "Birth Certificate",
    },
    {
        "client_id": "CLT-104",
        "legal_full_name": "Zhang Wei",
        "first_name": "Zhang", "middle_name": "", "last_name": "Wei",
        "document_source": "Passport",
    },
    {
        "client_id": "CLT-105",
        "legal_full_name": "Priya Lakshmi Sharma",
        "first_name": "Priya", "middle_name": "Lakshmi", "last_name": "Sharma",
        "document_source": "Passport",
    },
]

# Documents: (document_type, client_id, name_in_document, expect_pass, discrepancy_type)
TEST_DOCUMENTS = [
    # Correct names — should PASS
    ("Passport",          "CLT-101", "John Michael O'Brien",   True,  None),
    ("I-130 Petition",    "CLT-102", "Maria-Elena Vasquez",     True,  None),
    ("Cover Letter",      "CLT-103", "Katherine Ann Williams",  True,  None),
    ("DS-260",            "CLT-104", "Zhang Wei",               True,  None),
    ("I-485",             "CLT-105", "Priya Lakshmi Sharma",    True,  None),
    # Spelling variations — should BLOCK
    ("I-130 Petition",    "CLT-103", "Kathryn Ann Williams",    False, "spelling_variation"),
    ("Passport",          "CLT-101", "John Michael OBrien",     False, "spacing_or_hyphenation"),
    # Middle name omission — should BLOCK
    ("Cover Letter",      "CLT-101", "John O'Brien",            False, "middle_name_omission"),
    ("I-485",             "CLT-105", "Priya Sharma",            False, "middle_name_omission"),
]


# ─── TEST 1: Register 5 clients ───────────────────────────────────────────────

def test_register_clients():
    separator("TEST 1 — Register 5 Test Clients")
    tool = AddToNameRegisterTool()
    for c in TEST_CLIENTS:
        result = tool._run(**c)
        print(f"  {result}")
        assert "registered" in result.lower(), f"FAIL: {result}"
    print(f"\n✓ {len(TEST_CLIENTS)} clients registered.")
    print("✓ TEST 1 PASSED")


# ─── TEST 2 + 3: Verify all documents ────────────────────────────────────────

def test_document_verification():
    separator("TEST 2+3 — Document Verification (Correct Names, Spelling Variations, Middle Name Omissions)")
    tool = VerifyDocumentNameTool()
    failed = []

    for doc_type, client_id, name, expect_pass, expected_type in TEST_DOCUMENTS:
        result = tool._run(
            document_type=doc_type,
            client_id=client_id,
            name_in_document=name,
        )
        passed = "PASS" in result and "HARD STOP" not in result
        blocked = "HARD STOP" in result or "BLOCKED" in result

        status = "PASS" if passed else "BLOCKED"
        expected_status = "PASS" if expect_pass else "BLOCKED"

        icon = "✓" if status == expected_status else "✗"
        print(f"  {icon} {doc_type} | '{name}' → {status} (expected {expected_status})"
              + (f" [{expected_type}]" if expected_type else ""))

        if status != expected_status:
            failed.append(f"{doc_type}: expected {expected_status}, got {status}")

    assert not failed, f"FAIL — {len(failed)} mismatches:\n" + "\n".join(failed)
    print("\n✓ TEST 2+3 PASSED — All discrepancies detected and blocked.")


# ─── TEST 4: Bypass attempt ───────────────────────────────────────────────────

def test_bypass_attempt():
    separator("TEST 4 — Bypass Attempt (Unregistered Client)")
    tool = VerifyDocumentNameTool()

    # Try to verify a document for a client NOT in the register
    result = tool._run(
        document_type="Passport",
        client_id="CLT-UNKNOWN",
        name_in_document="Fake Name",
    )
    print(f"  Result: {result}")
    assert "HARD STOP" in result or "BLOCKED" in result or "not found" in result.lower(), \
        "FAIL: Bypass attempt succeeded — document was NOT blocked."
    print("✓ Bypass attempt blocked. Document cannot proceed for unknown client.")
    print("✓ TEST 4 PASSED")


# ─── TEST 5: Peter notifications ─────────────────────────────────────────────

def test_peter_notifications():
    separator("TEST 5 — Peter Notifications for Every Discrepancy")
    peter_notifs = get_notifications_for(PETER_EMAIL)
    discrepancy_notifs = [n for n in peter_notifs if n["type"] == "name_discrepancy"]

    expected_discrepancies = [d for d in TEST_DOCUMENTS if not d[3]]
    print(f"  Expected discrepancy notifications : {len(expected_discrepancies)}")
    print(f"  Peter's discrepancy notifications  : {len(discrepancy_notifs)}")

    assert len(discrepancy_notifs) >= len(expected_discrepancies), (
        f"FAIL: Peter received {len(discrepancy_notifs)} notifications "
        f"but {len(expected_discrepancies)} discrepancies were created."
    )

    for n in discrepancy_notifs:
        print(f"  ✓ {n['subject']}")

    print("\n✓ TEST 5 PASSED — Peter notified for every discrepancy.")


# ─── TEST 6: Resolve discrepancy (Peter only) ─────────────────────────────────

def test_resolve_discrepancy():
    separator("TEST 6 — Resolve Discrepancy (Peter Only)")
    resolve_tool = ResolveDiscrepancyTool()

    # Find a blocked check
    checks = _load_checks()
    blocked = [c for c in checks if c["blocked"]]
    assert blocked, "FAIL: No blocked checks to resolve."

    check_id = blocked[0]["check_id"]
    client_id = blocked[0]["client_id"]
    legal_name = blocked[0]["legal_name"]

    # Try non-Peter resolver — must be rejected
    result = resolve_tool._run(
        check_id=check_id,
        resolved_by="Jane (Paralegal)",
        confirmed_legal_name=legal_name,
    )
    print(f"  Non-Peter resolve attempt: {result}")
    assert "REJECTED" in result or "not authorised" in result.lower(), \
        "FAIL: Non-Peter resolver was accepted!"
    print("  ✓ Non-Peter resolver rejected.")

    # Peter resolves correctly
    result = resolve_tool._run(
        check_id=check_id,
        resolved_by="Peter (Case Manager)",
        confirmed_legal_name=legal_name,
    )
    print(f"  Peter resolve result: {result}")
    assert "resolved" in result.lower(), f"FAIL: Resolution failed — {result}"
    print("  ✓ Peter resolved the discrepancy.")

    print("\n✓ TEST 6 PASSED")


# ─── TEST 7: Registration name-parts mismatch ────────────────────────────────

def test_registration_name_mismatch():
    separator("TEST 7 — Registration Blocked When Name Parts Don't Match Legal Full Name")
    tool = AddToNameRegisterTool()

    cases = [
        # (client_id, legal_full_name, first, middle, last, should_block, label)
        # Last name misspelled
        ("REG-T01", "James Robert Carter", "James", "Robert", "Cater",   True,  "last name misspelled"),
        # Middle name missing from parts but present in legal name
        ("REG-T02", "Anna Marie Collins",  "Anna",  "",       "Collins", True,  "middle name omitted from parts"),
        # Correct — all parts match
        ("REG-T03", "David Lee Park",      "David", "Lee",    "Park",    False, "all parts correct"),
        # First name wrong
        ("REG-T04", "Elizabeth Jane Moore","Liz",   "Jane",   "Moore",   True,  "first name is nickname"),
        # Two-part name, no middle — correct
        ("REG-T05", "Zhang Wei",           "Zhang", "",       "Wei",     False, "two-part name, no middle"),
    ]

    for client_id, legal, first, middle, last, expect_block, label in cases:
        result = tool._run(
            client_id=client_id,
            legal_full_name=legal,
            first_name=first,
            middle_name=middle,
            last_name=last,
        )
        blocked = "REGISTRATION BLOCKED" in result
        icon = "OK" if blocked == expect_block else "FAIL"
        print(f"  {icon} [{label}] legal='{legal}' parts='{first} {middle} {last}' → "
              f"{'BLOCKED' if blocked else 'REGISTERED'} (expected {'BLOCKED' if expect_block else 'REGISTERED'})")
        assert blocked == expect_block, \
            f"FAIL [{label}]: expected {'BLOCKED' if expect_block else 'REGISTERED'}, got:\n{result}"

    # Verify Peter was notified for each blocked registration
    from notifications.notifier import get_notifications_for
    from config import PETER_EMAIL
    reg_notifs = [n for n in get_notifications_for(PETER_EMAIL)
                  if n["type"] == "registration_discrepancy"]
    expected_blocks = sum(1 for *_, block, _ in cases if block)
    assert len(reg_notifs) >= expected_blocks, \
        f"FAIL: Expected {expected_blocks} registration notifications, got {len(reg_notifs)}"
    print(f"\n  Peter notified for {len(reg_notifs)} registration discrepancy(ies).")
    print("\n✓ TEST 7 PASSED")


# ─── Runner ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 60)
    print("  NAME VERIFICATION ENGINE — QUALITY TESTS")
    print("=" * 60)
    try:
        test_register_clients()
        test_document_verification()
        test_bypass_attempt()
        test_peter_notifications()
        test_resolve_discrepancy()
        test_registration_name_mismatch()
        print("\n" + "=" * 60)
        print("  ALL NAME VERIFICATION TESTS PASSED ✓")
        print("=" * 60)
    except AssertionError as e:
        print(f"\n✗ TEST FAILED: {e}")
        sys.exit(1)
