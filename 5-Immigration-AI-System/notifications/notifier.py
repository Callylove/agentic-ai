"""
Notification system — sends styled HTML emails via SMTP (DreamHost / STARTTLS port 587).
Every notification is also logged to data/notifications.json for audit purposes.
If the SMTP send fails, the failure is logged but does not raise — the system
continues running so a transient email outage never blocks a case plan.
"""

import html as _html_lib
import json
import os
import smtplib
import ssl
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Optional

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


# ─── HTML email template ──────────────────────────────────────────────────────

def _build_html_email(
    title: str,
    badge_label: str,
    badge_color: str,
    rows: list,
    action_title: str,
    action_body: str,
    review_block: Optional[str] = None,
) -> str:
    """
    Builds a styled HTML email.
    rows     : list of (label, value) — values may contain safe HTML like <strong>
    review_block : optional pre-formatted text block (case plan review document)
    """
    timestamp = datetime.now().strftime("%d %b %Y, %H:%M")

    rows_html = "".join(
        f'<tr>'
        f'<td style="padding:11px 0;border-bottom:1px solid #e8ecf0;color:#6b7a8d;'
        f'font-size:13px;width:170px;vertical-align:top;white-space:nowrap;">'
        f'{_html_lib.escape(label)}</td>'
        f'<td style="padding:11px 0;border-bottom:1px solid #e8ecf0;color:#1a2744;'
        f'font-size:13px;font-weight:500;">{value}</td>'
        f'</tr>'
        for label, value in rows
    )

    review_html = ""
    if review_block:
        escaped_review = _html_lib.escape(review_block)
        review_html = f"""
        <div style="margin-top:28px;">
          <p style="margin:0 0 10px;color:#6b7a8d;font-size:11px;font-weight:700;
                    text-transform:uppercase;letter-spacing:1.5px;">Case Plan Review Document</p>
          <div style="background:#f8fafc;border:1px solid #dce3eb;border-radius:6px;padding:20px 24px;">
            <pre style="margin:0;color:#1a2744;font-size:12px;line-height:1.7;
                        white-space:pre-wrap;font-family:'Courier New',Courier,monospace;">{escaped_review}</pre>
          </div>
        </div>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin:0;padding:0;background:#eef1f5;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0"
         style="background:#eef1f5;padding:36px 0;">
    <tr><td align="center">
      <table width="620" cellpadding="0" cellspacing="0"
             style="background:#ffffff;border-radius:10px;overflow:hidden;
                    box-shadow:0 4px 16px rgba(0,0,0,0.10);">

        <!-- ── Header ── -->
        <tr>
          <td style="background:#1a2744;padding:30px 40px 24px;">
            <p style="margin:0 0 4px;color:#a8bbd4;font-size:11px;
                      letter-spacing:2.5px;text-transform:uppercase;">
              Foundation Builders Immigration
            </p>
            <h1 style="margin:0;color:#ffffff;font-size:22px;font-weight:600;
                        line-height:1.3;">{_html_lib.escape(title)}</h1>
          </td>
        </tr>

        <!-- ── Status badge ── -->
        <tr>
          <td style="background:{badge_color};padding:9px 40px;">
            <p style="margin:0;color:#ffffff;font-size:11px;font-weight:700;
                      letter-spacing:1.8px;text-transform:uppercase;">
              {_html_lib.escape(badge_label)}
            </p>
          </td>
        </tr>

        <!-- ── Body ── -->
        <tr>
          <td style="padding:32px 40px 36px;">

            <!-- Key details table -->
            <table width="100%" cellpadding="0" cellspacing="0"
                   style="border-collapse:collapse;margin-bottom:28px;">
              {rows_html}
            </table>

            <!-- Action box -->
            <div style="background:#fffbf0;border-left:4px solid #e8940a;
                        border-radius:0 6px 6px 0;padding:16px 20px;">
              <p style="margin:0 0 7px;color:#a86a00;font-size:11px;font-weight:700;
                        text-transform:uppercase;letter-spacing:1.5px;">
                {_html_lib.escape(action_title)}
              </p>
              <p style="margin:0;color:#1a2744;font-size:14px;line-height:1.7;">
                {action_body}
              </p>
            </div>

            {review_html}

          </td>
        </tr>

        <!-- ── Footer ── -->
        <tr>
          <td style="background:#f4f7fa;padding:14px 40px;border-top:1px solid #dce3eb;">
            <p style="margin:0;color:#9aaabb;font-size:11px;">
              Immigration AI System &nbsp;&middot;&nbsp; {timestamp}
              &nbsp;&middot;&nbsp; Automated notification — please do not reply to this email.
            </p>
          </td>
        </tr>

      </table>
    </td></tr>
  </table>
</body>
</html>"""


# ─── SMTP sender ──────────────────────────────────────────────────────────────

def _send_email(
    to: str,
    subject: str,
    body: str,
    html_body: Optional[str] = None,
) -> bool:
    """
    Send an email via STARTTLS on port 587.
    Attaches plain-text first, then HTML alternative if provided.
    Returns True on success, False on failure (non-raising).
    """
    if not SMTP_USER or not SMTP_PASSWORD:
        print("[EMAIL] SMTP credentials not configured — skipping send.")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = SMTP_FROM
    msg["To"] = to
    msg.attach(MIMEText(body, "plain", "utf-8"))
    if html_body:
        msg.attach(MIMEText(html_body, "html", "utf-8"))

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


# ─── Core dispatcher ──────────────────────────────────────────────────────────

def send_notification(
    recipient: str,
    subject: str,
    body: str,
    notification_type: str = "general",
    html_body: Optional[str] = None,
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

    # Always log first — record exists even if email fails
    _append_to_log(notification)

    print(f"\n{'='*60}")
    print(f"[NOTIFICATION] To: {recipient}")
    print(f"Subject: {subject}")
    print(f"{'='*60}\n")

    sent = _send_email(recipient, subject, body, html_body=html_body)
    if sent:
        records = _load()
        for r in records:
            if r["id"] == notification["id"]:
                r["email_sent"] = True
        os.makedirs(os.path.dirname(NOTIFICATIONS_FILE), exist_ok=True)
        with open(NOTIFICATIONS_FILE, "w") as f:
            json.dump(records, f, indent=2)
        notification["email_sent"] = True

    return notification


# ─── Typed notification helpers ───────────────────────────────────────────────

def notify_admin_case_plan_pending(visa_type: str, client_name: str) -> dict:
    subject = f"[ACTION REQUIRED] Case Plan Ready for Review — {visa_type} / {client_name}"
    body = (
        f"A new case plan requires your review and approval.\n\n"
        f"Visa Type : {visa_type}\n"
        f"Client    : {client_name}\n\n"
        f"What to do:\n"
        f"  - Log into the system and open the case plan.\n"
        f"  - If the plan is satisfactory, APPROVE it to allow the team to activate the case.\n"
        f"  - If revisions are needed, REJECT it with a clear reason — the system will\n"
        f"    automatically regenerate and resubmit for your review."
    )
    html = _build_html_email(
        title="Case Plan Pending Your Approval",
        badge_label="Action Required",
        badge_color="#e8620a",
        rows=[
            ("Visa Type", _html_lib.escape(visa_type)),
            ("Client", _html_lib.escape(client_name)),
        ],
        action_title="What to do next",
        action_body=(
            "Open the case plan in the system and review the stage breakdown.<br><br>"
            "<strong>To approve:</strong> If the plan is complete and accurate, approve it — "
            "this allows the team to activate the case and begin work.<br><br>"
            "<strong>To reject:</strong> If changes are required, reject the plan and provide "
            "a specific reason. The system will automatically incorporate your feedback, "
            "regenerate the plan, and send you a new version for review."
        ),
    )
    return send_notification(
        recipient=ADMIN_EMAIL,
        subject=subject,
        body=body,
        notification_type="case_plan_approval",
        html_body=html,
    )


def notify_admin_full_review(
    visa_type: str, client_name: str, review_document: str,
) -> dict:
    subject = f"[FULL REVIEW — ACTION REQUIRED] {visa_type} Case Plan — {client_name}"
    body = (
        f"A fully evaluated case plan is ready for your approval.\n\n"
        f"Visa Type : {visa_type}\n"
        f"Client    : {client_name}\n\n"
        f"The full review document is attached below.\n\n"
        f"{'─'*60}\n"
        f"{review_document}\n"
        f"{'─'*60}\n\n"
        f"What to do:\n"
        f"  1. Read through the review document above.\n"
        f"  2. APPROVE the plan to allow the team to activate it, OR\n"
        f"  3. REJECT it with a specific reason — the system regenerates and resubmits automatically."
    )
    html = _build_html_email(
        title="Case Plan Ready for Your Approval",
        badge_label="Full Review — Action Required",
        badge_color="#e8620a",
        rows=[
            ("Visa Type", _html_lib.escape(visa_type)),
            ("Client", _html_lib.escape(client_name)),
        ],
        action_title="Your next steps",
        action_body=(
            "1. Read through the case plan review document below.<br><br>"
            "2. <strong>Approve the plan</strong> if the stage breakdown, documents, "
            "timeline, and responsible parties are all correct — this unlocks the case "
            "so the team can activate it and begin work.<br><br>"
            "3. <strong>Reject the plan</strong> if any changes are needed — provide a "
            "specific reason and the system will automatically incorporate your feedback, "
            "regenerate the plan, and send you a fresh review."
        ),
        review_block=review_document,
    )
    return send_notification(
        recipient=ADMIN_EMAIL,
        subject=subject,
        body=body,
        notification_type="case_plan_full_review",
        html_body=html,
    )


def notify_peter_overdue_stage(
    client_name: str, stage_name: str, expected_date: str,
) -> dict:
    subject = f"[OVERDUE] Stage '{stage_name}' — {client_name}"
    body = (
        f"A case stage has passed its expected completion date.\n\n"
        f"Client        : {client_name}\n"
        f"Overdue Stage : {stage_name}\n"
        f"Expected By   : {expected_date}\n\n"
        f"Please follow up with the responsible party immediately and update the case timeline."
    )
    html = _build_html_email(
        title="Overdue Stage Alert",
        badge_label="Overdue — Immediate Attention Required",
        badge_color="#c0392b",
        rows=[
            ("Client", _html_lib.escape(client_name)),
            ("Overdue Stage", _html_lib.escape(stage_name)),
            ("Expected By", _html_lib.escape(expected_date)),
        ],
        action_title="Action required",
        action_body=(
            "This stage has passed its expected completion date. "
            "Follow up with the responsible party immediately, confirm the updated timeline, "
            "and mark the stage complete in the system once done."
        ),
    )
    return send_notification(
        recipient=PETER_EMAIL,
        subject=subject,
        body=body,
        notification_type="overdue_stage",
        html_body=html,
    )


def notify_peter_registration_discrepancy(
    client_id: str,
    legal_full_name: str,
    reconstructed: str,
    first_name: str,
    middle_name: str,
    last_name: str,
    discrepancy_type: str,
    details: str,
) -> dict:
    subject = f"[REGISTRATION BLOCKED] Name Parts Mismatch — Client {client_id}"
    body = (
        f"A client registration has been blocked — the name parts do not match the legal full name.\n\n"
        f"Client ID        : {client_id}\n"
        f"Legal Full Name  : '{legal_full_name}'\n"
        f"Reconstructed    : '{reconstructed}'\n"
        f"  First Name     : '{first_name}'\n"
        f"  Middle Name    : '{middle_name}'\n"
        f"  Last Name      : '{last_name}'\n\n"
        f"Discrepancy Type : {discrepancy_type}\n"
        f"Details          : {details}\n\n"
        f"Please correct the name parts so they match the legal full name exactly, then re-register."
    )
    disc_label = discrepancy_type.replace("_", " ").title()
    html = _build_html_email(
        title="Client Registration Blocked",
        badge_label="Registration Blocked — Name Mismatch",
        badge_color="#7d3c98",
        rows=[
            ("Client ID", _html_lib.escape(client_id)),
            ("Legal Full Name", f"<strong>{_html_lib.escape(legal_full_name)}</strong>"),
            ("Reconstructed Name", _html_lib.escape(reconstructed)),
            ("First Name", _html_lib.escape(first_name)),
            ("Middle Name", _html_lib.escape(middle_name) if middle_name else "<em style='color:#9aaabb;'>none provided</em>"),
            ("Last Name", _html_lib.escape(last_name)),
            ("Discrepancy Type", _html_lib.escape(disc_label)),
            ("Details", _html_lib.escape(details)),
        ],
        action_title="Action required",
        action_body=(
            "The individual name fields (first / middle / last) do not reconstruct to match "
            "the legal full name on file. The client has <strong>not</strong> been registered.<br><br>"
            "Contact the intake team or the client directly to obtain the correct name parts, "
            "then re-submit the registration with values that match the legal full name exactly."
        ),
    )
    return send_notification(
        recipient=PETER_EMAIL,
        subject=subject,
        body=body,
        notification_type="registration_discrepancy",
        html_body=html,
    )


def notify_peter_name_discrepancy(
    check_id: str,
    client_id: str,
    doc_name: str,
    legal_name: str,
    discrepancy_type: str,
    details: str,
) -> dict:
    subject = f"[HARD STOP] Name Discrepancy — Client {client_id}"
    body = (
        f"A name discrepancy has been detected. The document is BLOCKED.\n\n"
        f"Check ID         : {check_id}\n"
        f"Client ID        : {client_id}\n"
        f"Name in Document : {doc_name}\n"
        f"Legal Name       : {legal_name}\n"
        f"Discrepancy Type : {discrepancy_type}\n"
        f"Details          : {details}\n\n"
        f"The document cannot proceed until you resolve and confirm the correct name in the system."
    )
    disc_label = discrepancy_type.replace("_", " ").title()
    html = _build_html_email(
        title="Document Blocked — Name Discrepancy",
        badge_label="Hard Stop — Document Cannot Proceed",
        badge_color="#c0392b",
        rows=[
            ("Check ID", _html_lib.escape(check_id)),
            ("Client ID", _html_lib.escape(client_id)),
            ("Name in Document", f"<strong style='color:#c0392b;'>{_html_lib.escape(doc_name)}</strong>"),
            ("Legal Name on File", f"<strong>{_html_lib.escape(legal_name)}</strong>"),
            ("Discrepancy Type", _html_lib.escape(disc_label)),
            ("Details", _html_lib.escape(details)),
        ],
        action_title="Action required",
        action_body=(
            "The name in this document does not match the client's registered legal name. "
            "The document is <strong>blocked</strong> and cannot be finalised.<br><br>"
            "Review the discrepancy above, confirm the correct legal name with the client, "
            "then use <em>Resolve Discrepancy</em> in the system to clear the block "
            "and allow the document to proceed."
        ),
    )
    return send_notification(
        recipient=PETER_EMAIL,
        subject=subject,
        body=body,
        notification_type="name_discrepancy",
        html_body=html,
    )


# ─── Query helpers ────────────────────────────────────────────────────────────

def get_all_notifications() -> List[dict]:
    return _load()


def get_notifications_for(recipient: str) -> List[dict]:
    return [n for n in _load() if n["recipient"] == recipient]
