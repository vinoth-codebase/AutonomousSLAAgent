"""
Unit & Integration Test Suite for AutonomousSLAAgent.
Verifies SQLite schema seeding, LangGraph @tool accuracy, end-to-end autonomous
reassignment/escalation cycle, Excel audit export, and strict Zero-Emoji compliance.
"""

from pathlib import Path
import re
import sys
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.agent_tools import (
    analyze_dependency_chain,
    find_optimal_backup_owner,
    scan_at_risk_deliverables,
    set_tool_runtime_context,
)
from src.config import BASE_DIR
from src.data_generator import seed_database
from src.database import fetch_all_dicts, get_kpi_metrics
from src.exporter import generate_excel_audit_report
from src.sla_chase_agent import run_autonomous_sla_chase_cycle


@pytest.fixture()
def temp_warehouse(tmp_path: Path) -> Path:
    """Create and seed an isolated SQLite SLA Governance Warehouse for testing."""
    db_file = tmp_path / "test_sla_warehouse.db"
    seed_database(db_file)
    set_tool_runtime_context(db_path=db_file, execution_run_id="TEST-RUN-001")
    return db_file


def test_scan_at_risk_deliverables_counts(temp_warehouse: Path) -> None:
    """Verify scan_at_risk_deliverables accurately identifies 5 overdue and 4 at-risk deliverables."""
    results = scan_at_risk_deliverables.invoke({"include_window_hours": 48})
    assert len(results) == 9, f"Expected 9 actionable deliverables (5 overdue + 4 at-risk), got {len(results)}"

    overdue = [r for r in results if r["is_overdue"]]
    at_risk = [r for r in results if not r["is_overdue"]]

    assert len(overdue) == 5, f"Expected 5 OVERDUE deliverables, got {len(overdue)}"
    assert len(at_risk) == 4, f"Expected 4 AT_RISK deliverables (<48h), got {len(at_risk)}"

    # Verify total deliverable count is 36 (5 overdue + 4 at-risk + 27 healthy/completed)
    kpis = get_kpi_metrics(window_hours=48, db_path=temp_warehouse)
    assert kpis["total_deliverables"] == 36
    assert kpis["overdue_sla_breaches"] == 5
    assert kpis["at_risk_within_window"] == 4


def test_analyze_dependency_chain_accuracy(temp_warehouse: Path) -> None:
    """Verify analyze_dependency_chain accurately counts direct and multi-hop blocked milestones."""
    overdue_ids = [f"DEL-2026-10{i}" for i in range(1, 6)]
    total_direct_blocked = 0

    for del_id in overdue_ids:
        dep_info = analyze_dependency_chain.invoke({"deliverable_id": del_id})
        assert dep_info["deliverable_id"] == del_id
        assert dep_info["direct_downstream_blocked"] >= 1
        assert dep_info["total_downstream_blocked"] >= dep_info["direct_downstream_blocked"]
        assert dep_info["critical_path_severity"] in ("CRITICAL_CASCADE", "HIGH_CASCADE")
        total_direct_blocked += dep_info["direct_downstream_blocked"]

    # The 5 overdue deliverables directly block 8 downstream executive milestones
    assert total_direct_blocked == 8, f"Expected 8 direct downstream milestones blocked by overdue tasks, got {total_direct_blocked}"

    # Verify specific multi-hop cascade on DEL-2026-101 (2 direct + 2 second-hop = 4 total)
    del_101_chain = analyze_dependency_chain.invoke({"deliverable_id": "DEL-2026-101"})
    assert del_101_chain["direct_downstream_blocked"] == 2
    assert del_101_chain["total_downstream_blocked"] == 4


def test_find_optimal_backup_owner(temp_warehouse: Path) -> None:
    """Verify each workstream has an available low-utilization (<75%) specialist."""
    res = find_optimal_backup_owner.invoke(
        {"workstream": "Data Platform Migration", "current_owner_id": "MEM-101"}
    )
    assert res["candidate_found"] is True
    optimal = res["optimal_backup"]
    assert optimal is not None
    assert optimal["member_id"] == "MEM-102"
    assert optimal["utilization_pct"] < 75.0


def test_full_autonomous_chase_cycle_reassignment_and_audit_log(temp_warehouse: Path) -> None:
    """
    Verify running a full autonomous chase cycle reassigns overloaded overdue tasks
    to available low-utilization specialists in the same workstream and logs entries in agent_audit_log.
    """
    final_state = run_autonomous_sla_chase_cycle(include_window_hours=48, db_path=temp_warehouse)

    assert len(final_state["scanned_deliverables"]) == 9
    assert len(final_state["executed_actions"]) == 9
    assert len(final_state["step_logs"]) == 5

    reassigned = [a for a in final_state["executed_actions"] if a["action_taken"] == "AUTO_REASSIGNED"]
    escalated = [a for a in final_state["executed_actions"] if a["action_taken"] == "SLA_ESCALATED"]

    assert len(reassigned) == 5
    assert len(escalated) == 4

    # Verify database state mutations for the 5 overdue deliverables
    for action in reassigned:
        assert action["previous_owner"] != action["new_owner"]
        assert action["new_deliverable_status"] == "REASSIGNED"

    audit_rows = fetch_all_dicts("SELECT * FROM agent_audit_log", db_path=temp_warehouse)
    assert len(audit_rows) == 9

    # Verify Excel Audit Report generation
    excel_bytes, excel_path = generate_excel_audit_report(db_path=temp_warehouse)
    assert len(excel_bytes) > 2000
    assert excel_path.exists()


def test_zero_emojis_across_codebase() -> None:
    """Static codebase scan confirming zero emojis exist across app.py, src/, tests/, and README.md."""
    emoji_pattern = re.compile(
        "["
        "\U0001F300-\U0001F5FF"
        "\U0001F600-\U0001F64F"
        "\U0001F680-\U0001F6FF"
        "\U0001F700-\U0001F77F"
        "\U0001F780-\U0001F7FF"
        "\U0001F800-\U0001F8FF"
        "\U0001F900-\U0001F9FF"
        "\U0001FA00-\U0001FA6F"
        "\U0001FA70-\U0001FAFF"
        "\u2600-\u26FF"
        "\u2700-\u27BF"
        "]+",
        flags=re.UNICODE,
    )

    files_to_scan = [
        BASE_DIR / "app.py",
        BASE_DIR / "README.md",
        BASE_DIR / "requirements.txt",
        BASE_DIR / "run_app.sh",
    ]
    files_to_scan.extend((BASE_DIR / "src").glob("*.py"))
    files_to_scan.extend((BASE_DIR / "tests").glob("*.py"))

    for file_path in files_to_scan:
        assert file_path.exists(), f"Expected file {file_path} to exist"
        content = file_path.read_text(encoding="utf-8")
        matches = emoji_pattern.findall(content)
        assert not matches, f"Emoji character(s) found in {file_path.name}: {matches}"
