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


# ─── Review document formatter ────────────────────────────────────────────────

def _md(text: str) -> str:
    """
    Convert markdown inline markers to HTML after html-escaping.
    Asterisks are not escaped by html.escape(), so this is safe to run after it.
    """
    import re
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)   # **bold**
    text = re.sub(r'\*([^*\s][^*]*?)\*', r'<em>\1</em>', text)       # *italic*
    text = re.sub(r'__(.+?)__', r'<strong>\1</strong>', text)         # __bold__
    return text


def _format_review_block(text: str) -> str:
    """
    Convert the LLM-generated plain-text review document into readable HTML.
    Detects: numbered section headers, stage lines, key-value pairs,
    pipe-separated tables, bullet lists, and dividers.
    Uses only inline styles compatible with all major email clients.
    """
    import re

    lines = text.split('\n')
    output = []
    in_table = False
    table_rows: list = []

    def flush_table() -> None:
        nonlocal in_table
        if not table_rows:
            in_table = False
            return
        t = (
            '<table width="100%" cellpadding="0" cellspacing="0" '
            'style="border-collapse:collapse;margin:10px 0 18px;font-size:12px;">'
        )
        for idx, row in enumerate(table_rows):
            cells = [c.strip() for c in row.split('|')]
            cells = [c for c in cells if c]
            if not cells:
                continue
            is_hdr = idx == 0
            bg = '#e8ecf2' if is_hdr else ('#f8fafc' if idx % 2 == 0 else '#ffffff')
            tag = 'th' if is_hdr else 'td'
            fw = 'font-weight:700;' if is_hdr else ''
            t += f'<tr style="background-color:{bg};">'
            for cell in cells:
                t += (
                    f'<{tag} style="padding:8px 12px;border:1px solid #dce3eb;'
                    f'color:#1a2744;{fw}text-align:left;">'
                    f'{_md(_html_lib.escape(cell))}</{tag}>'
                )
            t += '</tr>'
        t += '</table>'
        output.append(t)
        table_rows.clear()
        in_table = False

    for raw_line in lines:
        stripped = raw_line.rstrip()
        lstripped = stripped.lstrip()
        indent = len(stripped) - len(lstripped)

        # ── Pipe-separated table rows ──────────────────────────────────────────
        if stripped.count('|') >= 2:
            # separator rows like ---+---  or ───+─── → skip
            if re.match(r'^[\s\-\+\|─═]+$', stripped):
                pass
            else:
                in_table = True
                table_rows.append(stripped)
            continue
        elif in_table:
            flush_table()

        # ── Pure divider lines (═══, ───, ---) ────────────────────────────────
        if re.match(r'^[\s\-=─═]{4,}$', stripped):
            output.append(
                '<hr style="border:0;border-top:1px solid #e0e6ed;margin:14px 0;">'
            )
            continue

        # ── Empty line ─────────────────────────────────────────────────────────
        if not stripped:
            output.append('<div style="height:5px;"></div>')
            continue

        # ── Numbered section header (e.g. "1. CASE SUMMARY") ──────────────────
        m = re.match(r'^(\d+)\.\s+([A-Z][A-Z0-9 &\-–\/]{2,})\s*$', lstripped)
        if m:
            output.append(
                '<table width="100%" cellpadding="0" cellspacing="0" '
                'style="margin:24px 0 10px;">'
                '<tr><td style="background-color:#1a2744;padding:9px 16px;border-radius:5px;">'
                f'<span style="color:#ffffff;font-size:13px;font-weight:700;letter-spacing:0.5px;">'
                f'{_html_lib.escape(m.group(1))}. {_html_lib.escape(m.group(2))}'
                f'</span></td></tr></table>'
            )
            continue

        # ── Stage header (e.g. "Stage 3 — Document Review") ──────────────────
        m = re.match(r'^(Stage\s+\d+)\s*[—:\-–]+\s*(.+)$', lstripped, re.IGNORECASE)
        if m:
            output.append(
                '<table width="100%" cellpadding="0" cellspacing="0" '
                'style="margin:14px 0 5px;">'
                '<tr>'
                '<td style="width:4px;background-color:#1a2744;border-radius:3px 0 0 3px;"></td>'
                '<td style="background-color:#eef2f7;padding:8px 14px;">'
                f'<span style="color:#1a2744;font-size:13px;font-weight:600;">'
                f'{_html_lib.escape(m.group(1))} — {_html_lib.escape(m.group(2))}'
                f'</span></td></tr></table>'
            )
            continue

        # ── Key: Value line ────────────────────────────────────────────────────
        m = re.match(r'^([A-Za-z][A-Za-z0-9 \/()\-]{1,35}?)\s*:\s*(.+)$', lstripped)
        if m:
            pad = f'padding-left:{indent * 6}px;' if indent > 0 else ''
            output.append(
                f'<p style="margin:4px 0;font-size:12px;{pad}">'
                f'<span style="color:#6b7a8d;">{_html_lib.escape(m.group(1))}: </span>'
                f'<span style="color:#1a2744;font-weight:500;">'
                f'{_md(_html_lib.escape(m.group(2)))}</span></p>'
            )
            continue

        # ── Bullet point ───────────────────────────────────────────────────────
        if lstripped and lstripped[0] in '•-*–▪·':
            bullet_text = lstripped[1:].strip()
            pad = f'padding-left:{(indent + 1) * 8 + 4}px;'
            output.append(
                f'<p style="margin:3px 0;font-size:12px;{pad}color:#3d4f61;">'
                f'<span style="color:#9aaabb;margin-right:5px;">•</span>'
                f'{_md(_html_lib.escape(bullet_text))}</p>'
            )
            continue

        # ── ALL-CAPS document header (e.g. "CASE PLAN REVIEW") ────────────────
        if lstripped.isupper() and 3 < len(lstripped) < 60 and not lstripped[0].isdigit():
            output.append(
                f'<p style="margin:8px 0 3px;color:#8a9bb0;font-size:11px;font-weight:700;'
                f'text-transform:uppercase;letter-spacing:2px;">'
                f'{_html_lib.escape(lstripped)}</p>'
            )
            continue

        # ── Regular text ───────────────────────────────────────────────────────
        pad = f'padding-left:{indent * 6}px;' if indent > 0 else ''
        output.append(
            f'<p style="margin:3px 0;font-size:13px;line-height:1.5;color:#3d4f61;{pad}">'
            f'{_md(_html_lib.escape(lstripped))}</p>'
        )

    if in_table:
        flush_table()

    return '\n'.join(output)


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
    rows         : list of (label, value) — values may contain safe HTML like <strong>
    review_block : optional case plan review document text — formatted into readable sections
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
        formatted = _format_review_block(review_block)
        review_html = (
            '<tr><td style="padding:0 40px 36px;">'
            '<p style="margin:0 0 12px;color:#6b7a8d;font-size:11px;font-weight:700;'
            'text-transform:uppercase;letter-spacing:2px;border-top:1px solid #e8ecf0;'
            'padding-top:24px;">Case Plan Review Document</p>'
            '<div style="background:#f8fafc;border:1px solid #dce3eb;border-radius:8px;'
            f'padding:24px 28px;">{formatted}</div>'
            '</td></tr>'
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin:0;padding:0;background:#eef1f5;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#eef1f5;padding:36px 0;">
    <tr><td align="center">
      <table width="640" cellpadding="0" cellspacing="0"
             style="background:#ffffff;border-radius:10px;overflow:hidden;
                    box-shadow:0 4px 16px rgba(0,0,0,0.10);">

        <!-- ── Header ─────────────────────────────────────── -->
        <tr>
          <td style="background-color:#1a2744;padding:30px 40px 24px;">
            <p style="margin:0 0 4px;color:#a8bbd4;font-size:11px;
                      letter-spacing:2.5px;text-transform:uppercase;">
              Foundation Builders Immigration
            </p>
            <h1 style="margin:0;color:#ffffff;font-size:22px;font-weight:600;
                       line-height:1.3;">{_html_lib.escape(title)}</h1>
          </td>
        </tr>

        <!-- ── Status badge ────────────────────────────────── -->
        <tr>
          <td style="background-color:{badge_color};padding:9px 40px;">
            <p style="margin:0;color:#ffffff;font-size:11px;font-weight:700;
                      letter-spacing:1.8px;text-transform:uppercase;">
              {_html_lib.escape(badge_label)}
            </p>
          </td>
        </tr>

        <!-- ── Key details + action box ────────────────────── -->
        <tr>
          <td style="padding:32px 40px 28px;">
            <table width="100%" cellpadding="0" cellspacing="0"
                   style="border-collapse:collapse;margin-bottom:24px;">
              {rows_html}
            </table>
            <table width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td style="width:4px;background-color:#e8940a;border-radius:3px 0 0 3px;"></td>
                <td style="background-color:#fffbf0;padding:14px 18px;">
                  <p style="margin:0 0 6px;color:#a86a00;font-size:11px;font-weight:700;
                            text-transform:uppercase;letter-spacing:1.5px;">
                    {_html_lib.escape(action_title)}
                  </p>
                  <p style="margin:0;color:#1a2744;font-size:14px;line-height:1.7;">
                    {action_body}
                  </p>
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- ── Case plan review document (if present) ──────── -->
        {review_html}

        <!-- ── Footer ─────────────────────────────────────── -->
        <tr>
          <td style="background-color:#f4f7fa;padding:14px 40px;border-top:1px solid #dce3eb;">
            <p style="margin:0;color:#9aaabb;font-size:11px;">
              Immigration AI System &nbsp;&middot;&nbsp; {timestamp}
              &nbsp;&middot;&nbsp; Automated notification — do not reply.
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
