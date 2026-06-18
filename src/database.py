"""
SQLite Database Connection and Schema Management for AutonomousSLAAgent.
"""

import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional
import pandas as pd

from src.config import DB_PATH


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Create and return a SQLite connection with row factory enabled."""
    target_path = db_path or DB_PATH
    target_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_schema(db_path: Optional[Path] = None) -> None:
    """Initialize the 4 core operational governance tables in SQLite."""
    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.executescript(
        """
        DROP TABLE IF EXISTS agent_audit_log;
        DROP TABLE IF EXISTS task_dependencies;
        DROP TABLE IF EXISTS deliverables;
        DROP TABLE IF EXISTS team_capacity;

        CREATE TABLE team_capacity (
            member_id TEXT PRIMARY KEY,
            member_name TEXT NOT NULL,
            email TEXT NOT NULL,
            workstream TEXT NOT NULL,
            role_level TEXT NOT NULL,
            active_tasks_count INTEGER NOT NULL,
            baseline_utilization_pct REAL NOT NULL,
            utilization_pct REAL NOT NULL,
            is_available INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE deliverables (
            deliverable_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            workstream TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            owner_name TEXT NOT NULL,
            owner_email TEXT NOT NULL,
            status TEXT NOT NULL,
            priority TEXT NOT NULL,
            due_timestamp TEXT NOT NULL,
            sla_hours_remaining REAL NOT NULL,
            last_activity_hours_ago INTEGER NOT NULL,
            FOREIGN KEY (owner_id) REFERENCES team_capacity(member_id)
        );

        CREATE TABLE task_dependencies (
            dependency_id TEXT PRIMARY KEY,
            upstream_deliverable_id TEXT NOT NULL,
            downstream_deliverable_id TEXT NOT NULL,
            dependency_type TEXT NOT NULL,
            milestone_impact_score INTEGER NOT NULL,
            FOREIGN KEY (upstream_deliverable_id) REFERENCES deliverables(deliverable_id),
            FOREIGN KEY (downstream_deliverable_id) REFERENCES deliverables(deliverable_id)
        );

        CREATE TABLE agent_audit_log (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            execution_run_id TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            deliverable_id TEXT NOT NULL,
            detected_issue TEXT NOT NULL,
            downstream_blocked_count INTEGER NOT NULL,
            action_taken TEXT NOT NULL,
            previous_owner TEXT NOT NULL,
            new_owner TEXT NOT NULL,
            agent_reasoning TEXT NOT NULL,
            email_dispatch_status TEXT NOT NULL
        );
        """
    )
    conn.commit()
    conn.close()


def fetch_dataframe(query: str, params: tuple = (), db_path: Optional[Path] = None) -> pd.DataFrame:
    """Execute a read query and return results as a pandas DataFrame."""
    conn = get_connection(db_path)
    try:
        df = pd.read_sql_query(query, conn, params=params)
        return df
    finally:
        conn.close()


def fetch_all_dicts(query: str, params: tuple = (), db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Execute a read query and return a list of dictionaries."""
    conn = get_connection(db_path)
    try:
        cur = conn.execute(query, params)
        rows = cur.fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_kpi_metrics(window_hours: int = 48, db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Compute real-time executive KPI card metrics from SQLite."""
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()

        cur.execute("SELECT COUNT(*) FROM deliverables WHERE status != 'COMPLETED'")
        total_active = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM deliverables")
        total_all = cur.fetchone()[0]

        cur.execute(
            "SELECT COUNT(*) FROM deliverables WHERE sla_hours_remaining < 0 AND status NOT IN ('COMPLETED', 'REASSIGNED')"
        )
        overdue_unmitigated = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM deliverables WHERE sla_hours_remaining < 0 AND status != 'COMPLETED'")
        overdue_total = cur.fetchone()[0]

        cur.execute(
            "SELECT COUNT(*) FROM deliverables WHERE sla_hours_remaining >= 0 AND sla_hours_remaining <= ? AND status != 'COMPLETED'",
            (float(window_hours),),
        )
        at_risk_count = cur.fetchone()[0]

        # Count distinct downstream milestones blocked by overdue or at-risk deliverables
        cur.execute(
            """
            SELECT COUNT(DISTINCT td.downstream_deliverable_id)
            FROM task_dependencies td
            JOIN deliverables u ON td.upstream_deliverable_id = u.deliverable_id
            WHERE u.sla_hours_remaining < 0 AND u.status != 'COMPLETED'
            """
        )
        direct_blocked_by_overdue = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM agent_audit_log")
        audit_actions_count = cur.fetchone()[0]

        return {
            "total_deliverables": total_all,
            "total_active_deliverables": total_active,
            "overdue_sla_breaches": overdue_total,
            "overdue_unmitigated": overdue_unmitigated,
            "at_risk_within_window": at_risk_count,
            "downstream_milestones_blocked": direct_blocked_by_overdue,
            "audit_actions_count": audit_actions_count,
        }
    finally:
        conn.close()
