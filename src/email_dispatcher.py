"""
SSL-Safe Gmail SMTP Dispatcher and Local HTML Alert Outbox Archiver.
Strictly adheres to zero-emoji institutional formatting.
"""

from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import os
from pathlib import Path
import smtplib
import ssl
from typing import Any, Dict, List, Optional

from src.config import (
    ALERTS_OUTBOX_DIR,
    SMTP_APP_PASSWORD,
    SMTP_HOST,
    SMTP_PORT,
    SMTP_RECIPIENT_EMAIL,
    SMTP_SENDER_EMAIL,
)


def build_escalation_email_html(
    actions: List[Dict[str, Any]],
    execution_run_id: str = "RUN-MANUAL",
    engine_mode: str = "DETERMINISTIC LANGGRAPH ENGINE",
) -> str:
    """
    Build an institutional, zero-emoji HTML notification report summarizing
    reassigned deliverables, SLA breach durations, downstream blocked milestones,
    and new assigned owners.
    """
    timestamp_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    rows_html = ""
    for item in actions:
        action_type = str(item.get("action_taken", item.get("action_type", "AUTO_REASSIGNED")))
        badge_bg = "#DC2626" if "ESCALAT" in action_type else "#0D9488"
        sla_hrs = float(item.get("sla_hours_remaining", 0.0))
        if sla_hrs < 0:
            sla_label = f"OVERDUE ({abs(sla_hrs):.1f}h past SLA)"
            sla_color = "#DC2626"
        else:
            sla_label = f"AT-RISK ({sla_hrs:.1f}h remaining)"
            sla_color = "#D97706"

        rows_html += f"""
        <tr>
            <td style="padding: 10px 12px; border: 1px solid #CBD5E1; font-family: Inter, Arial, sans-serif; font-size: 12px; font-weight: 600; color: #0F172A;">
                {item.get("deliverable_id", "N/A")}<br/>
                <span style="font-weight: 400; color: #475569; font-size: 11px;">{item.get("title", "")}</span>
            </td>
            <td style="padding: 10px 12px; border: 1px solid #CBD5E1; font-family: Inter, Arial, sans-serif; font-size: 12px; color: #1E293B;">
                {item.get("workstream", "N/A")}
            </td>
            <td style="padding: 10px 12px; border: 1px solid #CBD5E1; font-family: Inter, Arial, sans-serif; font-size: 12px; font-weight: 600; color: {sla_color};">
                {sla_label}
            </td>
            <td style="padding: 10px 12px; border: 1px solid #CBD5E1; font-family: Inter, Arial, sans-serif; font-size: 12px; text-align: center; font-weight: 600; color: #0F172A;">
                {item.get("downstream_blocked_count", 0)}
            </td>
            <td style="padding: 10px 12px; border: 1px solid #CBD5E1; font-family: Inter, Arial, sans-serif; font-size: 12px; color: #475569;">
                {item.get("previous_owner", "N/A")}
            </td>
            <td style="padding: 10px 12px; border: 1px solid #CBD5E1; font-family: Inter, Arial, sans-serif; font-size: 12px; font-weight: 600; color: #0F172A;">
                {item.get("new_owner", "N/A")}
            </td>
            <td style="padding: 10px 12px; border: 1px solid #CBD5E1; font-family: Inter, Arial, sans-serif; font-size: 11px;">
                <span style="background-color: {badge_bg}; color: #FFFFFF; padding: 3px 7px; font-weight: 600; letter-spacing: 0.4px;">
                    {action_type}
                </span>
            </td>
            <td style="padding: 10px 12px; border: 1px solid #CBD5E1; font-family: Inter, Arial, sans-serif; font-size: 11px; color: #334155; line-height: 1.4;">
                {item.get("agent_reasoning", item.get("rationale", ""))}
            </td>
        </tr>
        """

    if not rows_html:
        rows_html = """
        <tr>
            <td colspan="8" style="padding: 16px; border: 1px solid #CBD5E1; text-align: center; color: #64748B; font-family: Inter, Arial, sans-serif; font-size: 12px;">
                No SLA interventions recorded in this governance cycle.
            </td>
        </tr>
        """

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>SLA Governance Escalation & Reassignment Notice</title>
</head>
<body style="margin: 0; padding: 24px; background-color: #F8FAFC; font-family: Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif; color: #0F172A;">
    <div style="max-width: 1100px; margin: 0 auto; background-color: #FFFFFF; border: 1px solid #CBD5E1;">
        <div style="background-color: #1E293B; color: #FFFFFF; padding: 18px 24px; border-bottom: 3px solid #0D9488;">
            <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 1.2px; color: #94A3B8; font-weight: 600;">
                ENTERPRISE OPERATIONS GOVERNANCE // AUTONOMOUS SLA CONTROL
            </div>
            <h1 style="margin: 6px 0 0 0; font-size: 18px; font-weight: 700; letter-spacing: 0.3px;">
                DELIVERABLE SLA BREACH REASSIGNMENT &amp; ESCALATION DIRECTIVE
            </h1>
        </div>

        <div style="padding: 20px 24px;">
            <table style="width: 100%; border-collapse: collapse; margin-bottom: 18px; background-color: #F8FAFC; border: 1px solid #CBD5E1;">
                <tr>
                    <td style="padding: 10px 14px; font-size: 12px; border-right: 1px solid #CBD5E1;">
                        <strong style="color: #475569; text-transform: uppercase; font-size: 10px; display: block;">Execution Run ID</strong>
                        <span style="color: #0F172A; font-weight: 600;">{execution_run_id}</span>
                    </td>
                    <td style="padding: 10px 14px; font-size: 12px; border-right: 1px solid #CBD5E1;">
                        <strong style="color: #475569; text-transform: uppercase; font-size: 10px; display: block;">Orchestrator Mode</strong>
                        <span style="color: #0F172A; font-weight: 600;">{engine_mode}</span>
                    </td>
                    <td style="padding: 10px 14px; font-size: 12px; border-right: 1px solid #CBD5E1;">
                        <strong style="color: #475569; text-transform: uppercase; font-size: 10px; display: block;">Interventions Executed</strong>
                        <span style="color: #DC2626; font-weight: 700;">{len(actions)} Actions</span>
                    </td>
                    <td style="padding: 10px 14px; font-size: 12px;">
                        <strong style="color: #475569; text-transform: uppercase; font-size: 10px; display: block;">Dispatch Timestamp</strong>
                        <span style="color: #0F172A; font-weight: 600;">{timestamp_str}</span>
                    </td>
                </tr>
            </table>

            <p style="font-size: 13px; color: #334155; line-height: 1.5; margin-top: 0; margin-bottom: 16px;">
                The Autonomous SLA &amp; Deliverable Governance Engine completed a dependency cascade and consultant capacity audit.
                The following overdue or at-risk deliverables have been autonomously reassigned to available specialists (&lt;75% utilization)
                or escalated to protect downstream executive milestones.
            </p>

            <table style="width: 100%; border-collapse: collapse; border: 1px solid #CBD5E1;">
                <thead>
                    <tr style="background-color: #F1F5F9; text-align: left;">
                        <th style="padding: 10px 12px; border: 1px solid #CBD5E1; font-size: 11px; text-transform: uppercase; color: #1E293B; letter-spacing: 0.5px;">Deliverable</th>
                        <th style="padding: 10px 12px; border: 1px solid #CBD5E1; font-size: 11px; text-transform: uppercase; color: #1E293B; letter-spacing: 0.5px;">Workstream</th>
                        <th style="padding: 10px 12px; border: 1px solid #CBD5E1; font-size: 11px; text-transform: uppercase; color: #1E293B; letter-spacing: 0.5px;">SLA Variance</th>
                        <th style="padding: 10px 12px; border: 1px solid #CBD5E1; font-size: 11px; text-transform: uppercase; color: #1E293B; letter-spacing: 0.5px; text-align: center;">Blocked Milestones</th>
                        <th style="padding: 10px 12px; border: 1px solid #CBD5E1; font-size: 11px; text-transform: uppercase; color: #1E293B; letter-spacing: 0.5px;">Previous Owner</th>
                        <th style="padding: 10px 12px; border: 1px solid #CBD5E1; font-size: 11px; text-transform: uppercase; color: #1E293B; letter-spacing: 0.5px;">Assigned Owner</th>
                        <th style="padding: 10px 12px; border: 1px solid #CBD5E1; font-size: 11px; text-transform: uppercase; color: #1E293B; letter-spacing: 0.5px;">Action</th>
                        <th style="padding: 10px 12px; border: 1px solid #CBD5E1; font-size: 11px; text-transform: uppercase; color: #1E293B; letter-spacing: 0.5px;">Governance Rationale</th>
                    </tr>
                </thead>
                <tbody>
                    {rows_html}
                </tbody>
            </table>

            <div style="margin-top: 20px; padding-top: 12px; border-top: 1px solid #CBD5E1; font-size: 11px; color: #64748B; display: flex; justify-content: space-between;">
                <span>System: AutonomousSLAAgent — Deliverable &amp; SLA Governance Engine</span>
                <span> Audit Target: {SMTP_RECIPIENT_EMAIL}</span>
            </div>
        </div>
    </div>
</body>
</html>"""
    return html_content


def dispatch_html_notice(
    actions: List[Dict[str, Any]],
    execution_run_id: str = "RUN-MANUAL",
    engine_mode: str = "DETERMINISTIC LANGGRAPH ENGINE",
    recipient_email: Optional[str] = None,
    subject_prefix: str = "[SLA GOVERNANCE DIRECTIVE]",
    outbox_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Archive the HTML escalation notice locally to `data/alerts_outbox/` and,
    if `SMTP_APP_PASSWORD` is configured, dispatch live via Gmail SMTP (port 465)
    using `ssl._create_unverified_context()` for macOS SSL compatibility.
    """
    target_outbox = outbox_dir or ALERTS_OUTBOX_DIR
    target_outbox.mkdir(parents=True, exist_ok=True)

    html_body = build_escalation_email_html(
        actions=actions,
        execution_run_id=execution_run_id,
        engine_mode=engine_mode,
    )

    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    safe_run_id = execution_run_id.replace(" ", "_").replace("/", "-")
    filename = f"sla_notice_{safe_run_id}_{ts_slug}.html"
    archive_path = target_outbox / filename
    archive_path.write_text(html_body, encoding="utf-8")

    sender = os.getenv("SMTP_SENDER_EMAIL", SMTP_SENDER_EMAIL).strip() or "vinothofficial14@gmail.com"
    recipient = (recipient_email or os.getenv("SMTP_RECIPIENT_EMAIL", SMTP_RECIPIENT_EMAIL)).strip() or "vinothofficial14@gmail.com"
    app_password = os.getenv("SMTP_APP_PASSWORD", SMTP_APP_PASSWORD).strip()

    subject = f"{subject_prefix} {len(actions)} Deliverable Intervention(s) — Run {execution_run_id}"

    if not app_password:
        return {
            "status": "ARCHIVED_LOCAL_OUTBOX",
            "smtp_sent": False,
            "recipient": recipient,
            "archive_path": str(archive_path),
            "message": f"Archived HTML notice locally to {archive_path.name} (SMTP_APP_PASSWORD not set).",
            "html": html_body,
        }

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        ssl_context = ssl._create_unverified_context()
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ssl_context, timeout=12) as server:
            server.login(sender, app_password)
            server.sendmail(sender, [recipient], msg.as_string())

        return {
            "status": f"SENT_SMTP_AND_ARCHIVED ({recipient})",
            "smtp_sent": True,
            "recipient": recipient,
            "archive_path": str(archive_path),
            "message": f"Dispatched live HTML alert to {recipient} via {SMTP_HOST}:{SMTP_PORT} and archived {archive_path.name}.",
            "html": html_body,
        }
    except Exception as exc:
        return {
            "status": f"ARCHIVED_LOCAL_FALLBACK (SMTP Error: {type(exc).__name__})",
            "smtp_sent": False,
            "recipient": recipient,
            "archive_path": str(archive_path),
            "message": f"SMTP dispatch encountered {type(exc).__name__}; archived notice locally at {archive_path.name}.",
            "html": html_body,
        }
