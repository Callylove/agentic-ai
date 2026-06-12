"""
Notification system — sends real emails via SMTP (DreamHost / STARTTLS port 587).
Every notification is also logged to data/notifications.json for audit purposes.
If the SMTP send fails, the failure is logged but does not raise — the system
continues running so a transient email outage never blocks a case plan.
"""

import json
import os
import smtplib
import ssl
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List

from config import (
    NOTIFICATIONS_FILE,
    ADMIN_EMAIL, PETER_EMAIL,
    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM,
)


# ─── JSON audit log ──────────────────────────────────────────────────────────

def _load() -> List[dict]:
    if not os.path.exists(NOTIFICATIONS_FILE):
        return []
    with open(NOTIFICATIONS_FILE, "r") as f:
        return json.load(f)


def _append_to_log(notification: dict) -> None:
    records = _load()
    records.append(notification)
    os.makedirs(os.path.dirname(NOTIFICATIONS_FILE), exist_ok=True)
    with open(NOTIFICATIONS_FILE, "w") as f:
        json.dump(records, f, indent=2)


# ─── SMTP sender ─────────────────────────────────────────────────────────────

def _send_email(to: str, subject: str, body: str) -> bool:
    """
    Send a plain-text email via STARTTLS on port 587.
    Returns True on success, False on failure (error is printed, not raised).
    """
    if not SMTP_USER or not SMTP_PASSWORD:
        print("[EMAIL] SMTP credentials not configured — skipping send.")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = SMTP_FROM
    msg["To"] = to
    msg.attach(MIMEText(body, "plain"))

    try:
        context = ssl.create_default_context()
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.ehlo()
            server.starttls(context=context)
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_FROM, to, msg.as_string())
        print(f"[EMAIL SENT] To: {to} | Subject: {subject}")
        return True
    except Exception as exc:
        print(f"[EMAIL ERROR] Failed to send to {to}: {exc}")
        return False


# ─── Core dispatcher ─────────────────────────────────────────────────────────

def send_notification(
    recipient: str,
    subject: str,
    body: str,
    notification_type: str = "general",
) -> dict:
    notification = {
        "id": f"notif_{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
        "recipient": recipient,
        "subject": subject,
        "body": body,
        "type": notification_type,
        "sent_at": datetime.now().isoformat(),
        "email_sent": False,
        "read": False,
    }

    # Always log first — even if email fails the record exists
    _append_to_log(notification)

    # Print to console (useful during development / tests)
    print(f"\n{'='*60}")
    print(f"[NOTIFICATION] To: {recipient}")
    print(f"Subject: {subject}")
    print(f"Body:\n{body}")
    print(f"{'='*60}\n")

    # Send real email
    sent = _send_email(recipient, subject, body)
    if sent:
        # Update the log entry to reflect successful send
        records = _load()
        for r in records:
            if r["id"] == notification["id"]:
                r["email_sent"] = True
        os.makedirs(os.path.dirname(NOTIFICATIONS_FILE), exist_ok=True)
        with open(NOTIFICATIONS_FILE, "w") as f:
            json.dump(records, f, indent=2)
        notification["email_sent"] = True

    return notification


# ─── Typed notification helpers ──────────────────────────────────────────────

def notify_admin_case_plan_pending(plan_id: str, visa_type: str, client_name: str) -> dict:
    return send_notification(
        recipient=ADMIN_EMAIL,
        subject=f"[ACTION REQUIRED] Case Plan Pending Approval — {visa_type} / {client_name}",
        body=(
            f"A new case plan requires your approval before it can be activated.\n\n"
            f"Plan ID   : {plan_id}\n"
            f"Visa Type : {visa_type}\n"
            f"Client    : {client_name}\n\n"
            f"Please review and approve or reject the plan."
        ),
        notification_type="case_plan_approval",
    )


def notify_admin_full_review(
    plan_id: str, visa_type: str, client_name: str, review_document: str
) -> dict:
    return send_notification(
        recipient=ADMIN_EMAIL,
        subject=f"[FULL REVIEW — ACTION REQUIRED] {visa_type} Case Plan — {client_name}",
        body=(
            f"A fully evaluated case plan is ready for your approval.\n\n"
            f"Plan ID   : {plan_id}\n"
            f"Visa Type : {visa_type}\n"
            f"Client    : {client_name}\n\n"
            f"{'─'*60}\n"
            f"FULL CASE PLAN REVIEW\n"
            f"{'─'*60}\n\n"
            f"{review_document}\n\n"
            f"{'─'*60}\n"
            f"Please APPROVE or REJECT this plan. "
            f"It cannot be activated until approved."
        ),
        notification_type="case_plan_full_review",
    )


def notify_peter_overdue_stage(
    plan_id: str, client_name: str, stage_name: str, expected_date: str
) -> dict:
    return send_notification(
        recipient=PETER_EMAIL,
        subject=f"[OVERDUE] Stage '{stage_name}' — {client_name}",
        body=(
            f"A case stage has passed its expected completion date.\n\n"
            f"Plan ID        : {plan_id}\n"
            f"Client         : {client_name}\n"
            f"Overdue Stage  : {stage_name}\n"
            f"Expected By    : {expected_date}\n\n"
            f"Please take immediate action."
        ),
        notification_type="overdue_stage",
    )


def notify_peter_registration_discrepancy(
    client_id: str, legal_full_name: str, reconstructed: str,
    first_name: str, middle_name: str, last_name: str,
    discrepancy_type: str, details: str,
) -> dict:
    return send_notification(
        recipient=PETER_EMAIL,
        subject=f"[REGISTRATION BLOCKED] Name Parts Mismatch — Client {client_id}",
        body=(
            f"A client registration has been blocked due to a mismatch between the\n"
            f"legal full name and the individual name parts provided.\n\n"
            f"Client ID        : {client_id}\n"
            f"Legal Full Name  : '{legal_full_name}'\n"
            f"Reconstructed    : '{reconstructed}'\n"
            f"  First Name     : '{first_name}'\n"
            f"  Middle Name    : '{middle_name}'\n"
            f"  Last Name      : '{last_name}'\n\n"
            f"Discrepancy Type : {discrepancy_type}\n"
            f"Details          : {details}\n\n"
            f"Please correct the name parts so they match the legal full name exactly."
        ),
        notification_type="registration_discrepancy",
    )


def notify_peter_name_discrepancy(
    check_id: str, client_id: str, doc_name: str,
    legal_name: str, discrepancy_type: str, details: str,
) -> dict:
    return send_notification(
        recipient=PETER_EMAIL,
        subject=f"[HARD STOP] Name Discrepancy Detected — Client {client_id}",
        body=(
            f"A name discrepancy has been detected. The document has been BLOCKED.\n\n"
            f"Check ID         : {check_id}\n"
            f"Client ID        : {client_id}\n"
            f"Name in Document : {doc_name}\n"
            f"Legal Name       : {legal_name}\n"
            f"Discrepancy Type : {discrepancy_type}\n"
            f"Details          : {details}\n\n"
            f"The document CANNOT proceed until you resolve and confirm the correct name."
        ),
        notification_type="name_discrepancy",
    )


# ─── Query helpers ────────────────────────────────────────────────────────────

def get_all_notifications() -> List[dict]:
    return _load()


def get_notifications_for(recipient: str) -> List[dict]:
    return [n for n in _load() if n["recipient"] == recipient]
