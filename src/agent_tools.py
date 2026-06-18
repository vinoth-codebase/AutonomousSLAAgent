"""
Structured LangChain / LangGraph Tools for Autonomous SLA & Deliverable Governance.
Provides 4 modular, well-typed tools decorated with @tool from langchain_core.tools.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from langchain_core.tools import tool

from src.config import BACKUP_MAX_UTILIZATION_PCT, DB_PATH
from src.database import get_connection
from src.email_dispatcher import dispatch_html_notice

# Mutable runtime context for current execution run ID and DB override (used in tests)
_RUNTIME_CONTEXT: Dict[str, Any] = {
    "db_path": None,
    "execution_run_id": "RUN-DEFAULT",
    "engine_mode": "DETERMINISTIC LANGGRAPH ENGINE",
}


def set_tool_runtime_context(
    db_path: Optional[Path] = None,
    execution_run_id: str = "RUN-DEFAULT",
    engine_mode: str = "DETERMINISTIC LANGGRAPH ENGINE",
) -> None:
    """Configure runtime parameters for tool executions."""
    _RUNTIME_CONTEXT["db_path"] = db_path
    _RUNTIME_CONTEXT["execution_run_id"] = execution_run_id
    _RUNTIME_CONTEXT["engine_mode"] = engine_mode


def _active_db_path() -> Path:
    return _RUNTIME_CONTEXT.get("db_path") or DB_PATH


@tool
def scan_at_risk_deliverables(include_window_hours: int = 48) -> List[Dict[str, Any]]:
    """
    Scan the operational SQLite database for all incomplete deliverables where
    sla_hours_remaining <= include_window_hours. Returns overdue duration, current owner,
    owner utilization percentage, workstream, status, and priority.
    """
    conn = get_connection(_active_db_path())
    try:
        query = """
            SELECT
                d.deliverable_id,
                d.title,
                d.workstream,
                d.owner_id,
                d.owner_name,
                d.owner_email,
                d.status,
                d.priority,
                d.due_timestamp,
                d.sla_hours_remaining,
                d.last_activity_hours_ago,
                tc.utilization_pct AS owner_utilization_pct,
                tc.role_level AS owner_role_level,
                tc.active_tasks_count AS owner_active_tasks
            FROM deliverables d
            LEFT JOIN team_capacity tc ON d.owner_id = tc.member_id
            WHERE d.status NOT IN ('COMPLETED', 'REASSIGNED')
              AND d.sla_hours_remaining <= ?
            ORDER BY d.sla_hours_remaining ASC
        """
        cur = conn.execute(query, (float(include_window_hours),))
        rows = [dict(r) for r in cur.fetchall()]
        for r in rows:
            sla_rem = float(r["sla_hours_remaining"])
            r["is_overdue"] = sla_rem < 0.0
            r["overdue_duration_hours"] = round(abs(sla_rem), 1) if sla_rem < 0.0 else 0.0
            r["risk_classification"] = "OVERDUE_BREACH" if sla_rem < 0.0 else "AT_RISK_WINDOW"
        return rows
    finally:
        conn.close()


@tool
def analyze_dependency_chain(deliverable_id: str) -> Dict[str, Any]:
    """
    Recursively traverse task_dependencies in SQLite to find all downstream deliverables
    blocked directly or transitively by deliverable_id. Calculates direct_downstream_blocked,
    total_downstream_blocked, critical_path_severity, and affected milestone titles.
    """
    conn = get_connection(_active_db_path())
    try:
        visited: set = set()
        direct_blocked: List[Dict[str, Any]] = []
        all_blocked: List[Dict[str, Any]] = []
        queue: List[tuple] = [(deliverable_id, 1)]

        while queue:
            current_id, hop_depth = queue.pop(0)
            cur = conn.execute(
                """
                SELECT
                    td.dependency_id,
                    td.upstream_deliverable_id,
                    td.downstream_deliverable_id,
                    td.dependency_type,
                    td.milestone_impact_score,
                    d.title AS downstream_title,
                    d.workstream AS downstream_workstream,
                    d.priority AS downstream_priority,
                    d.owner_name AS downstream_owner,
                    d.sla_hours_remaining AS downstream_sla_hours
                FROM task_dependencies td
                JOIN deliverables d ON td.downstream_deliverable_id = d.deliverable_id
                WHERE td.upstream_deliverable_id = ?
                ORDER BY td.milestone_impact_score DESC
                """,
                (current_id,),
            )
            children = [dict(r) for r in cur.fetchall()]
            for child in children:
                down_id = child["downstream_deliverable_id"]
                child["hop_depth"] = hop_depth
                if hop_depth == 1 and down_id not in {d["downstream_deliverable_id"] for d in direct_blocked}:
                    direct_blocked.append(child)
                if down_id not in visited:
                    visited.add(down_id)
                    all_blocked.append(child)
                    queue.append((down_id, hop_depth + 1))

        max_impact = max((c["milestone_impact_score"] for c in all_blocked), default=0)
        total_blocked = len(all_blocked)
        if total_blocked >= 3 or max_impact >= 90:
            severity = "CRITICAL_CASCADE"
        elif total_blocked >= 1 or max_impact >= 75:
            severity = "HIGH_CASCADE"
        else:
            severity = "ISOLATED"

        return {
            "deliverable_id": deliverable_id,
            "direct_downstream_blocked": len(direct_blocked),
            "total_downstream_blocked": total_blocked,
            "max_milestone_impact_score": max_impact,
            "critical_path_severity": severity,
            "direct_affected_milestones": [
                f"{d['downstream_deliverable_id']}: {d['downstream_title']}" for d in direct_blocked
            ],
            " affected_milestone_titles" if False else "affected_milestone_titles": [
                f"{d['downstream_deliverable_id']} (Hop {d['hop_depth']}): {d['downstream_title']}"
                for d in all_blocked
            ],
            "downstream_records": all_blocked,
        }
    finally:
        conn.close()


@tool
def find_optimal_backup_owner(workstream: str, current_owner_id: str) -> Dict[str, Any]:
    """
    Query team_capacity for available specialists in the same workstream with
    utilization_pct < 75.0 and is_available = 1, excluding current_owner_id,
    ranked by lowest utilization_pct.
    """
    conn = get_connection(_active_db_path())
    try:
        cur = conn.execute(
            """
            SELECT
                member_id,
                member_name,
                email,
                workstream,
                role_level,
                active_tasks_count,
                baseline_utilization_pct,
                utilization_pct,
                is_available
            FROM team_capacity
            WHERE workstream = ?
              AND member_id != ?
              AND utilization_pct < ?
              AND is_available = 1
            ORDER BY utilization_pct ASC, active_tasks_count ASC
            """,
            (workstream, current_owner_id, float(BACKUP_MAX_UTILIZATION_PCT)),
        )
        candidates = [dict(r) for r in cur.fetchall()]
        optimal = candidates[0] if candidates else None
        return {
            "workstream": workstream,
            "excluded_owner_id": current_owner_id,
            "candidate_found": optimal is not None,
            "optimal_backup": optimal,
            "all_qualified_candidates": candidates,
        }
    finally:
        conn.close()


@tool
def execute_reassignment_or_escalation(
    deliverable_id: str,
    action_type: str,
    target_owner_id: str,
    rationale: str,
) -> Dict[str, Any]:
    """
    Execute an autonomous governance intervention in SQLite:
    - Updates deliverables (owner_id, owner_name, owner_email, and status to REASSIGNED or ESCALATED)
    - Adjusts team_capacity active_tasks_count and utilization_pct for previous and target owners
    - Inserts an immutable audit record into agent_audit_log
    - Dispatches/archives an HTML notification via email_dispatcher.py
    """
    db_path = _active_db_path()
    run_id = _RUNTIME_CONTEXT.get("execution_run_id", "RUN-DEFAULT")
    engine_mode = _RUNTIME_CONTEXT.get("engine_mode", "DETERMINISTIC LANGGRAPH ENGINE")

    # Compute downstream impact first
    dep_info = analyze_dependency_chain.invoke({"deliverable_id": deliverable_id})
    direct_blocked_count = dep_info["direct_downstream_blocked"]
    total_blocked_count = dep_info["total_downstream_blocked"]

    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM deliverables WHERE deliverable_id = ?", (deliverable_id,))
        deliv_row = cur.fetchone()
        if not deliv_row:
            raise ValueError(f"Deliverable {deliverable_id} not found in database.")
        deliv = dict(deliv_row)

        prev_owner_id = deliv["owner_id"]
        prev_owner_name = deliv["owner_name"]
        sla_hrs = float(deliv["sla_hours_remaining"])

        cur.execute("SELECT * FROM team_capacity WHERE member_id = ?", (target_owner_id,))
        target_row = cur.fetchone()
        if not target_row:
            # Fallback to current owner if target not found
            cur.execute("SELECT * FROM team_capacity WHERE member_id = ?", (prev_owner_id,))
            target_row = cur.fetchone()
        target_member = dict(target_row)

        new_owner_id = target_member["member_id"]
        new_owner_name = target_member["member_name"]
        new_owner_email = target_member["email"]

        normalized_action = action_type.upper().strip()
        if normalized_action not in ("AUTO_REASSIGNED", "SLA_ESCALATED", "NUDGE_DISPATCHED"):
            normalized_action = "AUTO_REASSIGNED" if new_owner_id != prev_owner_id else "SLA_ESCALATED"

        new_deliv_status = "REASSIGNED" if normalized_action == "AUTO_REASSIGNED" else "ESCALATED"

        # Update deliverable record
        cur.execute(
            """
            UPDATE deliverables
            SET owner_id = ?,
                owner_name = ?,
                owner_email = ?,
                status = ?,
                last_activity_hours_ago = 0
            WHERE deliverable_id = ?
            """,
            (new_owner_id, new_owner_name, new_owner_email, new_deliv_status, deliverable_id),
        )

        # Rebalance team_capacity if reassigned to a new specialist
        if new_owner_id != prev_owner_id:
            cur.execute(
                """
                UPDATE team_capacity
                SET active_tasks_count = MAX(1, active_tasks_count - 1),
                    utilization_pct = ROUND(MAX(35.0, utilization_pct - 12.5), 1)
                WHERE member_id = ?
                """,
                (prev_owner_id,),
            )
            cur.execute(
                """
                UPDATE team_capacity
                SET active_tasks_count = active_tasks_count + 1,
                    utilization_pct = ROUND(MIN(84.0, utilization_pct + 12.5), 1)
                WHERE member_id = ?
                """,
                (new_owner_id,),
            )

        detected_issue = (
            f"OVERDUE ({abs(sla_hrs):.1f}h past SLA)"
            if sla_hrs < 0
            else f"AT_RISK ({sla_hrs:.1f}h remaining)"
        )

        # Dispatch single-action HTML notification archive
        dispatch_payload = [
            {
                "deliverable_id": deliverable_id,
                "title": deliv["title"],
                "workstream": deliv["workstream"],
                "sla_hours_remaining": sla_hrs,
                "downstream_blocked_count": total_blocked_count,
                "previous_owner": prev_owner_name,
                "new_owner": new_owner_name,
                "action_taken": normalized_action,
                "agent_reasoning": rationale,
            }
        ]
        email_res = dispatch_html_notice(
            actions=dispatch_payload,
            execution_run_id=run_id,
            engine_mode=engine_mode,
        )
        email_status = email_res["status"]

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        cur.execute(
            """
            INSERT INTO agent_audit_log (
                execution_run_id,
                timestamp,
                deliverable_id,
                detected_issue,
                downstream_blocked_count,
                action_taken,
                previous_owner,
                new_owner,
                agent_reasoning,
                email_dispatch_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                now_iso,
                deliverable_id,
                detected_issue,
                total_blocked_count,
                normalized_action,
                prev_owner_name,
                new_owner_name,
                rationale,
                email_status,
            ),
        )
        log_id = cur.lastrowid
        conn.commit()

        return {
            "log_id": log_id,
            "execution_run_id": run_id,
            "deliverable_id": deliverable_id,
            "title": deliv["title"],
            "workstream": deliv["workstream"],
            "sla_hours_remaining": sla_hrs,
            "detected_issue": detected_issue,
            "direct_downstream_blocked": direct_blocked_count,
            "downstream_blocked_count": total_blocked_count,
            "action_taken": normalized_action,
            "new_deliverable_status": new_deliv_status,
            "previous_owner_id": prev_owner_id,
            "previous_owner": prev_owner_name,
            "new_owner_id": new_owner_id,
            "new_owner": new_owner_name,
            "agent_reasoning": rationale,
            "email_dispatch_status": email_status,
            "archive_path": email_res["archive_path"],
        }
    finally:
        conn.close()


ALL_SLA_TOOLS = [
    scan_at_risk_deliverables,
    analyze_dependency_chain,
    find_optimal_backup_owner,
    execute_reassignment_or_escalation,
]
