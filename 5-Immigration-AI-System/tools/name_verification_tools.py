"""
LangChain tools for the Legal Name Register & Verification Engine.
"""

import json
import os
import re
import unicodedata
from typing import List, Type

from langchain.tools import BaseTool
from pydantic import BaseModel, Field

from config import NAME_REGISTER_FILE
from models.client import LegalNameEntry, NameCheckResult
from notifications.notifier import notify_peter_name_discrepancy


# ─── Persistence helpers ─────────────────────────────────────────────────────

def _load_register() -> List[dict]:
    if not os.path.exists(NAME_REGISTER_FILE):
        return []
    with open(NAME_REGISTER_FILE, "r") as f:
        return json.load(f)


def _save_register(entries: List[dict]) -> None:
    os.makedirs(os.path.dirname(NAME_REGISTER_FILE), exist_ok=True)
    with open(NAME_REGISTER_FILE, "w") as f:
        json.dump(entries, f, indent=2)


CHECKS_FILE = os.path.join(os.path.dirname(NAME_REGISTER_FILE), "name_checks.json")


def _load_checks() -> List[dict]:
    if not os.path.exists(CHECKS_FILE):
        return []
    with open(CHECKS_FILE, "r") as f:
        return json.load(f)


def _save_check(check: dict) -> None:
    checks = _load_checks()
    checks = [c if c["check_id"] != check["check_id"] else check for c in checks]
    if not any(c["check_id"] == check["check_id"] for c in checks):
        checks.append(check)
    os.makedirs(os.path.dirname(CHECKS_FILE), exist_ok=True)
    with open(CHECKS_FILE, "w") as f:
        json.dump(checks, f, indent=2)


# ─── Name normalisation & comparison ─────────────────────────────────────────

def _normalise(name: str) -> str:
    """Lowercase, strip accents, collapse whitespace."""
    name = unicodedata.normalize("NFD", name)
    name = "".join(c for c in name if unicodedata.category(c) != "Mn")
    name = name.lower().strip()
    name = re.sub(r"\s+", " ", name)
    return name


def _detect_discrepancy(doc_name: str, legal_name: str) -> tuple[bool, str, str]:
    """
    Returns (is_match, discrepancy_type, details).
    is_match=True means names are equivalent.
    """
    if _normalise(doc_name) == _normalise(legal_name):
        return True, "", ""

    doc_norm = _normalise(doc_name)
    legal_norm = _normalise(legal_name)

    # Spacing difference (e.g. "O Brien" vs "O'Brien" or "O Brien")
    doc_no_space = re.sub(r"[\s\-']", "", doc_norm)
    legal_no_space = re.sub(r"[\s\-']", "", legal_norm)

    if doc_no_space == legal_no_space:
        return False, "spacing_or_hyphenation", (
            f"Same letters but different spacing/hyphenation: "
            f"'{doc_name}' vs '{legal_name}'"
        )

    # Middle name omitted
    legal_parts = legal_norm.split()
    doc_parts = doc_norm.split()
    if len(legal_parts) > len(doc_parts):
        # Check if doc is a subset of legal in order
        doc_idx = 0
        for part in legal_parts:
            if doc_idx < len(doc_parts) and part == doc_parts[doc_idx]:
                doc_idx += 1
        if doc_idx == len(doc_parts):
            return False, "middle_name_omission", (
                f"Middle name(s) omitted in document: '{doc_name}' vs '{legal_name}'"
            )

    # Spelling variation (edit distance <= 2)
    def levenshtein(a: str, b: str) -> int:
        if len(a) < len(b):
            return levenshtein(b, a)
        if not b:
            return len(a)
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a):
            curr = [i + 1]
            for j, cb in enumerate(b):
                curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (ca != cb)))
            prev = curr
        return prev[-1]

    if levenshtein(doc_no_space, legal_no_space) <= 2:
        return False, "spelling_variation", (
            f"Possible spelling error: '{doc_name}' vs '{legal_name}'"
        )

    return False, "name_mismatch", (
        f"Names do not match: '{doc_name}' vs '{legal_name}'"
    )


# ─── Tool input schemas ───────────────────────────────────────────────────────

class AddClientInput(BaseModel):
    client_id: str = Field(description="Unique client identifier")
    legal_full_name: str = Field(description="Full legal name as on official documents")
    first_name: str
    middle_name: str = Field(default="")
    last_name: str
    document_source: str = Field(default="Passport")


class GetClientInput(BaseModel):
    client_id: str = Field(description="Client ID to look up in the register")


class VerifyNameInput(BaseModel):
    document_type: str = Field(description="Type of document being verified (e.g. Passport, I-130, Cover Letter)")
    client_id: str = Field(description="Client ID whose name is in the document")
    name_in_document: str = Field(description="Name exactly as it appears in the document")


class ResolveDiscrepancyInput(BaseModel):
    check_id: str = Field(description="ID of the name check to resolve")
    resolved_by: str = Field(description="Staff member resolving (must be Peter)")
    confirmed_legal_name: str = Field(description="The confirmed correct legal name")


class ListChecksInput(BaseModel):
    client_id: str = Field(default="", description="Filter checks by client_id (optional)")
    blocked_only: bool = Field(default=False, description="Return only blocked/unresolved checks")


# ─── Tools ───────────────────────────────────────────────────────────────────

class AddToNameRegisterTool(BaseTool):
    name: str = "add_to_name_register"
    description: str = "Add or update a client's legal name in the official name register."
    args_schema: Type[BaseModel] = AddClientInput

    def _run(self, client_id: str, legal_full_name: str, first_name: str,
             last_name: str, middle_name: str = "",
             document_source: str = "Passport") -> str:
        from datetime import datetime
        from notifications.notifier import notify_peter_registration_discrepancy

        # ── Validate: reconstruct full name from parts and compare to legal_full_name ──
        parts = [p for p in [first_name.strip(), middle_name.strip(), last_name.strip()] if p]
        reconstructed = " ".join(parts)

        is_match, disc_type, disc_details = _detect_discrepancy(reconstructed, legal_full_name)

        if not is_match:
            notify_peter_registration_discrepancy(
                client_id=client_id,
                legal_full_name=legal_full_name,
                reconstructed=reconstructed,
                first_name=first_name,
                middle_name=middle_name,
                last_name=last_name,
                discrepancy_type=disc_type,
                details=disc_details,
            )
            return (
                f"REGISTRATION BLOCKED — Name parts do not match the legal full name.\n"
                f"Legal full name  : '{legal_full_name}'\n"
                f"Reconstructed    : '{reconstructed}' "
                f"(first='{first_name}' middle='{middle_name}' last='{last_name}')\n"
                f"Discrepancy type : {disc_type}\n"
                f"Details          : {disc_details}\n"
                f"Peter has been notified. Correct the name parts and try again."
            )

        entries = _load_register()
        existing = next((e for e in entries if e["client_id"] == client_id), None)
        entry = {
            "client_id": client_id,
            "legal_full_name": legal_full_name,
            "first_name": first_name,
            "middle_name": middle_name or None,
            "last_name": last_name,
            "document_source": document_source,
            "created_at": existing["created_at"] if existing else datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
        }
        entries = [e if e["client_id"] != client_id else entry for e in entries]
        if not existing:
            entries.append(entry)
        _save_register(entries)
        return f"Client {client_id} registered: '{legal_full_name}' (source: {document_source})"


class GetNameRegisterEntryTool(BaseTool):
    name: str = "get_name_register_entry"
    description: str = "Look up a client's legal name entry from the register by client_id."
    args_schema: Type[BaseModel] = GetClientInput

    def _run(self, client_id: str) -> str:
        entry = next((e for e in _load_register() if e["client_id"] == client_id), None)
        if not entry:
            return f"ERROR: client_id={client_id} not found in name register."
        return json.dumps(entry, indent=2)


class VerifyDocumentNameTool(BaseTool):
    name: str = "verify_document_name"
    description: str = (
        "INTERCEPT a document before finalisation — check the name in the document "
        "against the legal name register. Returns PASS or BLOCKED. "
        "If blocked, Peter is notified immediately."
    )
    args_schema: Type[BaseModel] = VerifyNameInput

    def _run(self, document_type: str, client_id: str, name_in_document: str) -> str:
        register = _load_register()
        entry = next((e for e in register if e["client_id"] == client_id), None)
        if not entry:
            return (
                f"HARD STOP: client_id={client_id} not found in name register. "
                f"Document type '{document_type}' is BLOCKED until client is registered."
            )

        legal_name = entry["legal_full_name"]
        is_match, disc_type, details = _detect_discrepancy(name_in_document, legal_name)

        check = NameCheckResult(
            document_type=document_type,
            client_id=client_id,
            name_in_document=name_in_document,
            legal_name=legal_name,
            is_match=is_match,
            discrepancy_type=disc_type if not is_match else None,
            discrepancy_details=details,
            blocked=not is_match,
        )
        check_dict = check.to_dict()
        _save_check(check_dict)

        if not is_match:
            notify_peter_name_discrepancy(
                check_id=check.check_id,
                client_id=client_id,
                doc_name=name_in_document,
                legal_name=legal_name,
                discrepancy_type=disc_type,
                details=details,
            )
            return (
                f"HARD STOP — Document BLOCKED.\n"
                f"check_id      : {check.check_id}\n"
                f"Document type : {document_type}\n"
                f"Name in doc   : '{name_in_document}'\n"
                f"Legal name    : '{legal_name}'\n"
                f"Discrepancy   : {disc_type}\n"
                f"Details       : {details}\n"
                f"Peter has been notified. Document cannot proceed until resolved."
            )

        return (
            f"PASS — Name verified.\n"
            f"check_id      : {check.check_id}\n"
            f"Document type : {document_type}\n"
            f"Name in doc   : '{name_in_document}' matches legal name '{legal_name}'."
        )


class ResolveDiscrepancyTool(BaseTool):
    name: str = "resolve_name_discrepancy"
    description: str = (
        "Peter resolves a blocked name discrepancy and confirms the correct name. "
        "Only Peter can resolve — any other resolver is rejected."
    )
    args_schema: Type[BaseModel] = ResolveDiscrepancyInput

    def _run(self, check_id: str, resolved_by: str, confirmed_legal_name: str) -> str:
        if "peter" not in resolved_by.lower():
            return (
                f"REJECTED: Only Peter can resolve name discrepancies. "
                f"Resolver '{resolved_by}' is not authorised."
            )
        checks = _load_checks()
        check = next((c for c in checks if c["check_id"] == check_id), None)
        if not check:
            return f"ERROR: check_id={check_id} not found."
        if not check["blocked"]:
            return f"Check {check_id} is not blocked — nothing to resolve."
        check["resolved"] = True
        check["blocked"] = False
        check["resolved_by"] = resolved_by
        os.makedirs(os.path.dirname(CHECKS_FILE), exist_ok=True)
        with open(CHECKS_FILE, "w") as f:
            json.dump([c if c["check_id"] != check_id else check for c in checks], f, indent=2)
        return (
            f"Discrepancy {check_id} resolved by {resolved_by}. "
            f"Confirmed legal name: '{confirmed_legal_name}'. Document can now proceed."
        )


class ListNameChecksTool(BaseTool):
    name: str = "list_name_checks"
    description: str = "List name verification checks, optionally filtered by client or blocked status."
    args_schema: Type[BaseModel] = ListChecksInput

    def _run(self, client_id: str = "", blocked_only: bool = False) -> str:
        checks = _load_checks()
        if client_id:
            checks = [c for c in checks if c["client_id"] == client_id]
        if blocked_only:
            checks = [c for c in checks if c["blocked"]]
        if not checks:
            return "No checks found."
        lines = []
        for c in checks:
            lines.append(
                f"check_id={c['check_id']} | client={c['client_id']} | "
                f"doc_name='{c['name_in_document']}' | match={c['is_match']} | "
                f"blocked={c['blocked']} | resolved={c['resolved']}"
            )
        return "\n".join(lines)


def get_name_verification_tools() -> list:
    return [
        AddToNameRegisterTool(),
        GetNameRegisterEntryTool(),
        VerifyDocumentNameTool(),
        ResolveDiscrepancyTool(),
        ListNameChecksTool(),
    ]
