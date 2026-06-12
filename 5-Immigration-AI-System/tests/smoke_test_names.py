import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.name_verification_tools import _detect_discrepancy

cases = [
    ("John Michael O'Brien", "John Michael O'Brien", True,  "exact match"),
    ("Mike O'Brien",         "John Michael O'Brien", False, "preferred name"),
    ("John Michael OBrien",  "John Michael O'Brien", False, "spacing/hyphen"),
    ("John O'Brien",         "John Michael O'Brien", False, "middle name omit"),
    ("Kathryn Ann Williams", "Katherine Ann Williams", False, "spelling variation"),
]
all_pass = True
for doc, legal, expect_match, label in cases:
    match, dtype, detail = _detect_discrepancy(doc, legal)
    ok = match == expect_match
    if not ok:
        all_pass = False
    print(f"{'OK' if ok else 'FAIL'} [{label}] doc={doc!r} -> match={match}, type={dtype!r}")

print()
print("All smoke tests passed." if all_pass else "Some tests FAILED.")
sys.exit(0 if all_pass else 1)
