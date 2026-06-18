"""
Deterministic Enterprise Consulting & Academic Governance Data Seeder.
Populates 36 deliverables (5 Overdue, 4 At-Risk <48h, 27 Healthy/Completed),
multi-hop dependency chains (5 overdue deliverables directly blocking 8 downstream executive milestones),
and 15 team capacity records across 5 workstreams.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import DB_PATH
from src.database import get_connection, init_schema


def seed_database(db_path: Optional[Path] = None) -> None:
    """Reset and seed the SQLite database with realistic SLA governance records."""
    target_path = db_path or DB_PATH
    init_schema(target_path)

    now = datetime.now(timezone.utc)

    def iso_offset(hours_delta: float) -> str:
        dt = now + timedelta(hours=hours_delta)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    # 1. Seed Team Capacity (15 members across 5 workstreams)
    # Each workstream has:
    # - 1 overloaded primary owner (92% - 98% utilization) holding an overdue bottleneck
    # - 1 optimal available backup specialist (46% - 60% utilization)
    # - 1 moderate-load specialist (70% - 82% utilization)
    team_members = [
        # Workstream 1: Data Platform Migration
        ("MEM-101", "Marcus Vance", "marcus.vance@enterprise-advisory.com", "Data Platform Migration", "Lead Data Engineer", 7, 96.0, 96.0, 1),
        ("MEM-102", "Elena Rostova", "elena.rostova@enterprise-advisory.com", "Data Platform Migration", "Lead Data Engineer", 3, 48.0, 48.0, 1),
        ("MEM-103", "Devon Brooks", "devon.brooks@enterprise-advisory.com", "Data Platform Migration", "Senior Consultant", 5, 76.0, 76.0, 1),
        # Workstream 2: SOW Compliance Audit
        ("MEM-104", "claire.ashford" if False else "Claire Ashford", "claire.ashford@enterprise-advisory.com", "SOW Compliance Audit", "Quality Reviewer", 8, 94.5, 94.5, 1),
        ("MEM-105", "Tariq Al-Mansoor", "tariq.almansoor@enterprise-advisory.com", "SOW Compliance Audit", "Quality Reviewer", 3, 52.0, 52.0, 1),
        ("MEM-106", "Hannah Lindqvist", "hannah.lindqvist@enterprise-advisory.com", "SOW Compliance Audit", "Senior Consultant", 5, 79.0, 79.0, 1),
        # Workstream 3: ERP Integration
        ("MEM-107", "Julian Mercer", "julian.mercer@enterprise-advisory.com", "ERP Integration", "Senior Consultant", 8, 97.5, 97.5, 1),
        ("MEM-108", "Priya Nair", "priya.nair@enterprise-advisory.com", "ERP Integration", "Lead Data Engineer", 3, 55.0, 55.0, 1),
        ("MEM-109", "Lucas Meyer", "lucas.meyer@enterprise-advisory.com", "ERP Integration", "Senior Consultant", 5, 74.0, 74.0, 1),
        # Workstream 4: Security Sign-Off
        ("MEM-110", "Victor Sterling", "victor.sterling@enterprise-advisory.com", "Security Sign-Off", "Quality Reviewer", 7, 93.0, 93.0, 1),
        ("MEM-111", "Sora Takahashi", "sora.takahashi@enterprise-advisory.com", "Security Sign-Off", "Quality Reviewer", 2, 46.5, 46.5, 1),
        ("MEM-112", "Nadia Kowalski", "nadia.kowalski@enterprise-advisory.com", "Security Sign-Off", "Senior Consultant", 5, 81.0, 81.0, 1),
        # Workstream 5: Academic Grant Governance
        ("MEM-113", "Dr. Arthur Pendelton", "arthur.pendelton@uni-research.org", "Academic Grant Governance", "Research Associate", 7, 92.5, 92.5, 1),
        ("MEM-114", "Dr. Mei-Ling Zhou", "meiling.zhou@uni-research.org", "Academic Grant Governance", "Research Associate", 3, 58.0, 58.0, 1),
        ("MEM-115", "sebastian.kline" if False else "Sebastian Kline", "sebastian.kline@uni-research.org", "Academic Grant Governance", "Senior Consultant", 4, 71.0, 71.0, 1),
    ]

    member_lookup = {m[0]: (m[1], m[2], m[3]) for m in team_members}

    # 2. Seed 36 Deliverables (DEL-2026-101 to DEL-2026-136)
    # - DEL-2026-101 to DEL-2026-105: 5 OVERDUE deliverables (sla_hours_remaining < 0)
    # - DEL-2026-106 to DEL-2026-109: 4 AT_RISK deliverables (0 < sla_hours_remaining <= 48)
    # - DEL-2026-110 to DEL-2026-136: 27 HEALTHY / COMPLETED deliverables (sla_hours_remaining > 48 or COMPLETED)
    raw_deliverables = [
        # --- 5 OVERDUE DELIVERABLES (CRITICAL BOTTLENECKS) ---
        ("DEL-2026-101", "Snowflake Gold-Layer Schema Cutover & Lineage Validation", "Data Platform Migration", "MEM-101", "BLOCKED", "CRITICAL", -36.5, 41),
        ("DEL-2026-102", "PwC Q3 Subcontractor SOW Rate Card & Independence Sign-Off", "SOW Compliance Audit", "MEM-104", "IN_PROGRESS", "CRITICAL", -28.0, 33),
        ("DEL-2026-103", "SAP S/4HANA General Ledger Reconciliation Interface Spec", "ERP Integration", "MEM-107", "BLOCKED", "CRITICAL", -21.5, 29),
        ("DEL-2026-104", "Zero-Trust IAM Role Matrix & SOC2 Type II Evidence Pack", "Security Sign-Off", "MEM-110", "PENDING_REVIEW", "CRITICAL", -16.0, 24),
        ("DEL-2026-105", "Horizon Europe Grant WP4 Ethics & Data Sovereignty Dossier", "Academic Grant Governance", "MEM-113", "IN_PROGRESS", "HIGH", -9.5, 19),

        # --- 4 AT-RISK DELIVERABLES (DUE WITHIN 48 HOURS) ---
        ("DEL-2026-106", "Kafka Real-Time CDC Connector Throughput Stress Report", "Data Platform Migration", "MEM-103", "IN_PROGRESS", "HIGH", 12.5, 14),
        ("DEL-2026-107", "Vendor Master SLA Penalty Clause Legal Attestation", "SOW Compliance Audit", "MEM-106", "PENDING_REVIEW", "HIGH", 21.0, 18),
        ("DEL-2026-108", "NetSuite-to-SAP Multi-Currency Treasury Batch Pipeline", "ERP Integration", "MEM-109", "IN_PROGRESS", "CRITICAL", 33.5, 11),
        ("DEL-2026-109", "TLS 1.3 Mutual Auth Penetration Test Remediation Log", "Security Sign-Off", "MEM-112", "IN_PROGRESS", "HIGH", 43.0, 9),

        # --- 8 DOWNSTREAM EXECUTIVE MILESTONES DIRECTLY BLOCKED BY THE 5 OVERDUE DELIVERABLES ---
        ("DEL-2026-110", "Executive Steering Committee Data Warehouse Go-Live Sign-Off", "Data Platform Migration", "MEM-102", "IN_PROGRESS", "CRITICAL", 72.0, 6),
        ("DEL-2026-111", "Automated Regulatory PII Masking Pipeline Deployment", "Data Platform Migration", "MEM-103", "IN_PROGRESS", "HIGH", 84.0, 8),
        ("DEL-2026-112", "Global Procurement Board SOW Commercial Release Gate", "SOW Compliance Audit", "MEM-105", "IN_PROGRESS", "CRITICAL", 68.0, 5),
        ("DEL-2026-113", "External Statutory Audit Readiness Certification Packet", "SOW Compliance Audit", "MEM-106", "IN_PROGRESS", "HIGH", 96.0, 7),
        ("DEL-2026-114", "Group CFO Automated Month-End Close Parallel Run", "ERP Integration", "MEM-108", "IN_PROGRESS", "CRITICAL", 64.0, 4),
        ("DEL-2026-115", " EMEA Subsidiary Tax & Intercompany Ledger Cutover", "ERP Integration", "MEM-109", "IN_PROGRESS", "HIGH", 90.0, 6),
        ("DEL-2026-116", "CISO Production Cloud Authority-to-Operate (ATO) Charter", "Security Sign-Off", "MEM-111", "IN_PROGRESS", "CRITICAL", 60.0, 5),
        ("DEL-2026-117", "National Science Foundation Consortium Tranche-2 Disbursement", "Academic Grant Governance", "MEM-114", "IN_PROGRESS", "CRITICAL", 78.0, 4),

        # --- ADDITIONAL HEALTHY & COMPLETED DELIVERABLES (DEL-2026-118 to DEL-2026-136) ---
        ("DEL-2026-118", "dbt Core Semantic Layer Metric Definitions v2.4", "Data Platform Migration", "MEM-102", "IN_PROGRESS", "STANDARD", 110.0, 3),
        ("DEL-2026-119", "Airflow DAG SLA Telemetry & PagerDuty Webhook Integration", "Data Platform Migration", "MEM-103", "IN_PROGRESS", "STANDARD", 128.0, 4),
        ("DEL-2026-120", "Legacy Teradata Decommissioning Archival Checksum Audit", "Data Platform Migration", "MEM-102", "COMPLETED", "STANDARD", 160.0, 2),
        ("DEL-2026-121", "Historical Parquet Cold-Storage Compression Benchmark", "Data Platform Migration", "MEM-103", "COMPLETED", "STANDARD", 192.0, 1),
        ("DEL-2026-122", "Third-Party Advisory Fee Cap Variance Reconciliation", "SOW Compliance Audit", "MEM-105", "IN_PROGRESS", "STANDARD", 115.0, 5),
        ("DEL-2026-123", "ISO 27001 Supplier Compliance Questionnaire Matrix", "SOW Compliance Audit", "MEM-106", "IN_PROGRESS", "STANDARD", 140.0, 3),
        ("DEL-2026-124", "Q2 Consulting Milestone Billing Timesheet Forensic Audit", "SOW Compliance Audit", "MEM-105", "COMPLETED", "HIGH", 180.0, 2),
        ("DEL-2026-125", "Partner Conflict-of-Interest Annual Registry Update", "SOW Compliance Audit", "MEM-106", "COMPLETED", "STANDARD", 210.0, 1),
        ("DEL-2026-126", "Accounts Payable 3-Way Match Tolerance Rule Engine", "ERP Integration", "MEM-108", "IN_PROGRESS", "STANDARD", 105.0, 6),
        ("DEL-2026-127", "Fixed Asset Depreciation Schedule Migration Validation", "ERP Integration", "MEM-109", "IN_PROGRESS", "STANDARD", 132.0, 4),
        ("DEL-2026-128", "Workday HCM Payroll Cost-Center Mapping Sync", "ERP Integration", "MEM-108", "COMPLETED", "HIGH", 175.0, 2),
        ("DEL-2026-129", "EDI 850 Purchase Order Gateway Regression Suite", "ERP Integration", "MEM-109", "COMPLETED", "STANDARD", 204.0, 1),
        ("DEL-2026-130", "AWS KMS Customer-Managed Key Rotation Policy Verification", "Security Sign-Off", "MEM-111", "IN_PROGRESS", "HIGH", 102.0, 3),
        ("DEL-2026-131", "Container Image SBOM Vulnerability Triage Report", "Security Sign-Off", "MEM-112", "IN_PROGRESS", "STANDARD", 124.0, 5),
        ("DEL-2026-132", "Privileged Access Management (PAM) Bastion Session Audit", "Security Sign-Off", "MEM-111", "COMPLETED", "HIGH", 168.0, 2),
        ("DEL-2026-133", "WAF Rate-Limiting & DDoS Simulation Sign-Off", "Security Sign-Off", "MEM-112", "COMPLETED", "STANDARD", 216.0, 1),
        ("DEL-2026-134", "Multi-University Federated Learning IRB Protocol Renewal", "Academic Grant Governance", "MEM-114", "IN_PROGRESS", "HIGH", 108.0, 4),
        ("DEL-2026-135", "Open-Access Dataset DOI Metadata & Anonymization Review", "Academic Grant Governance", "MEM-115", "IN_PROGRESS", "STANDARD", 136.0, 3),
        ("DEL-2026-136", "Annual Principal Investigator Effort Reporting Attestation", "Academic Grant Governance", "MEM-115", "COMPLETED", "STANDARD", 188.0, 1),
    ]

    deliverable_rows = []
    for del_id, title, ws, owner_id, status, priority, sla_hrs, last_act in raw_deliverables:
        owner_name, owner_email, _ = member_lookup[owner_id]
        deliverable_rows.append(
            (
                del_id,
                title.strip(),
                ws,
                owner_id,
                owner_name,
                owner_email,
                status,
                priority,
                iso_offset(sla_hrs),
                float(sla_hrs),
                int(last_act),
            )
        )

    # 3. Seed Task Dependencies
    # The 5 overdue deliverables (DEL-2026-101 .. 105) directly block 8 downstream executive milestones
    # (DEL-2026-110 .. 117), plus multi-hop cascades and at-risk deliverable dependencies.
    dependencies = [
        # Direct blocks from the 5 Overdue deliverables -> 8 Executive Milestones
        ("DEP-001", "DEL-2026-101", "DEL-2026-110", "HARD_BLOCKER", 95),
        ("DEP-002", "DEL-2026-101", "DEL-2026-111", "HARD_BLOCKER", 88),
        ("DEP-003", "DEL-2026-102", "DEL-2026-112", "HARD_BLOCKER", 94),
        ("DEP-004", "DEL-2026-102", "DEL-2026-113", "SEQUENTIAL_HANDOFF", 85),
        ("DEP-005", "DEL-2026-103", "DEL-2026-114", "HARD_BLOCKER", 98),
        ("DEP-006", "DEL-2026-103", "DEL-2026-115", "HARD_BLOCKER", 89),
        ("DEP-007", "DEL-2026-104", "DEL-2026-116", "HARD_BLOCKER", 96),
        ("DEP-008", "DEL-2026-105", "DEL-2026-117", "HARD_BLOCKER", 92),

        # Second-hop downstream dependencies (Multi-hop cascade from executive milestones)
        ("DEP-009", "DEL-2026-110", "DEL-2026-118", "SEQUENTIAL_HANDOFF", 76),
        ("DEP-010", "DEL-2026-111", "DEL-2026-119", "SEQUENTIAL_HANDOFF", 72),
        ("DEP-011", "DEL-2026-112", "DEL-2026-122", "SEQUENTIAL_HANDOFF", 74),
        ("DEP-012", "DEL-2026-114", "DEL-2026-126", "SEQUENTIAL_HANDOFF", 80),
        ("DEP-013", "DEL-2026-116", "DEL-2026-130", "HARD_BLOCKER", 84),
        ("DEP-014", "DEL-2026-117", "DEL-2026-134", "SEQUENTIAL_HANDOFF", 78),

        # Dependencies from the 4 At-Risk (<48h) deliverables
        ("DEP-015", "DEL-2026-106", "DEL-2026-119", "HARD_BLOCKER", 82),
        ("DEP-016", "DEL-2026-107", "DEL-2026-123", "SEQUENTIAL_HANDOFF", 75),
        ("DEP-017", "DEL-2026-108", "DEL-2026-127", "HARD_BLOCKER", 86),
        ("DEP-018", "DEL-2026-109", "DEL-2026-131", "HARD_BLOCKER", 81),
    ]

    conn = get_connection(target_path)
    try:
        cur = conn.cursor()
        cur.executemany(
            """
            INSERT INTO team_capacity (
                member_id, member_name, email, workstream, role_level,
                active_tasks_count, baseline_utilization_pct, utilization_pct, is_available
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            team_members,
        )

        cur.executemany(
            """
            INSERT INTO deliverables (
                deliverable_id, title, workstream, owner_id, owner_name, owner_email,
                status, priority, due_timestamp, sla_hours_remaining, last_activity_hours_ago
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            deliverable_rows,
        )

        cur.executemany(
            """
            INSERT INTO task_dependencies (
                dependency_id, upstream_deliverable_id, downstream_deliverable_id,
                dependency_type, milestone_impact_score
            ) VALUES (?, ?, ?, ?, ?)
            """,
            dependencies,
        )
        conn.commit()
    finally:
        conn.close()


def ensure_database_seeded(db_path: Optional[Path] = None) -> None:
    """Ensure the SQLite database exists and has seeded records."""
    target_path = db_path or DB_PATH
    if not target_path.exists():
        seed_database(target_path)
        return

    conn = get_connection(target_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='deliverables'")
        if not cur.fetchone():
            conn.close()
            seed_database(target_path)
            return
        cur.execute("SELECT COUNT(*) FROM deliverables")
        if cur.fetchone()[0] == 0:
            conn.close()
            seed_database(target_path)
            return
    finally:
        try:
            conn.close()
        except Exception:
            pass


if __name__ == "__main__":
    seed_database()
    print("[INFO] Seeded SLA Governance Warehouse at:", DB_PATH)
