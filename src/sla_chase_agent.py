"""
LangGraph Stateful Autonomous Orchestrator for SLA & Deliverable Governance.
Executes a 5-node StateGraph pipeline:
  scanner_node -> dependency_analyzer_node -> capacity_matcher_node -> action_executor_node -> summary_synthesizer_node
Supports live Google Gemini API (gemini-2.5-flash) tool-calling reasoning with a
100% deterministic offline fallback state machine.
"""

from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict
import uuid

from langgraph.graph import END, START, StateGraph

from src.agent_tools import (
    ALL_SLA_TOOLS,
    analyze_dependency_chain,
    execute_reassignment_or_escalation,
    find_optimal_backup_owner,
    scan_at_risk_deliverables,
    set_tool_runtime_context,
)
from src.config import (
    AT_RISK_WINDOW_HOURS,
    GEMINI_API_KEY,
    GEMINI_MODEL_NAME,
    MAX_SAFE_UTILIZATION_PCT,
    is_gemini_configured,
)
from src.email_dispatcher import dispatch_html_notice


class SLAGovernanceState(TypedDict):
    """State schema for the LangGraph SLA Governance workflow."""

    execution_run_id: str
    engine_mode: str
    include_window_hours: int
    scanned_deliverables: List[Dict[str, Any]]
    dependency_map: Dict[str, Dict[str, Any]]
    capacity_matches: Dict[str, Dict[str, Any]]
    executed_actions: List[Dict[str, Any]]
    step_logs: List[Dict[str, Any]]
    executive_summary: str
    consolidated_email_result: Dict[str, Any]


def _now_ts() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S.%f")[:-3] + " UTC"


def _maybe_generate_gemini_rationale(
    deliverable: Dict[str, Any],
    dep_info: Dict[str, Any],
    backup_candidate: Optional[Dict[str, Any]],
    default_rationale: str,
) -> str:
    """
    If GEMINI_API_KEY is configured, invoke ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0)
    with bound tools to produce an institutional governance rationale; otherwise return deterministic rationale.
    """
    if not is_gemini_configured():
        return default_rationale

    try:
        from langchain_google_genai import ChatGoogleGenerativeAI

        api_key = os.getenv("GEMINI_API_KEY", GEMINI_API_KEY).strip()
        llm = ChatGoogleGenerativeAI(
            model=GEMINI_MODEL_NAME,
            google_api_key=api_key,
            temperature=0.0,
            max_retries=1,
        )
        llm_with_tools = llm.bind_tools(ALL_SLA_TOOLS)

        prompt = (
            "You are a Principal Operations Governance AI Auditor. Write a concise 2-sentence institutional "
            "rationale (strictly NO emojis) explaining the SLA intervention for the following deliverable:\n"
            f"- Deliverable: {deliverable['deliverable_id']} ({deliverable['title']})\n"
            f"- Workstream: {deliverable['workstream']}\n"
            f"- Current Owner: {deliverable['owner_name']} ({deliverable.get('owner_utilization_pct', 0)}% utilization)\n"
            f"- SLA Hours Remaining: {deliverable['sla_hours_remaining']}h\n"
            f"- Downstream Blocked Milestones: {dep_info['total_downstream_blocked']} "
            f"(Direct: {dep_info['direct_downstream_blocked']})\n"
            f"- Selected Backup Specialist: "
            f"{backup_candidate['member_name'] + ' (' + str(backup_candidate['utilization_pct']) + '% utilization)' if backup_candidate else 'None (Escalating in place)'}\n"
            "Return only the plain-text governance rationale."
        )
        response = llm_with_tools.invoke(prompt)
        content = getattr(response, "content", "")
        if isinstance(content, str) and len(content.strip()) > 20:
            return content.strip()
        return default_rationale
    except Exception:
        return default_rationale


def scanner_node(state: SLAGovernanceState) -> Dict[str, Any]:
    """[STEP 1: SQL SCAN] Query SQLite for overdue and at-risk deliverables within lookahead window."""
    window = state["include_window_hours"]
    scanned = scan_at_risk_deliverables.invoke({"include_window_hours": window})

    overdue_cnt = sum(1 for d in scanned if d["is_overdue"])
    at_risk_cnt = sum(1 for d in scanned if not d["is_overdue"])

    log_entry = {
        "step_number": 1,
        "node": "scanner_node",
        "stage_tag": "[STEP 1: SQL SCAN]",
        "tool_called": "scan_at_risk_deliverables",
        "timestamp": _now_ts(),
        "summary": (
            f"Scanned operational warehouse with {window}h lookahead window: "
            f"detected {len(scanned)} actionable deliverables ({overdue_cnt} OVERDUE breaches, {at_risk_cnt} AT_RISK warnings)."
        ),
        "details": [
            f"{d['deliverable_id']} [{d['workstream']}] — SLA: {d['sla_hours_remaining']:+.1f}h | "
            f"Owner: {d['owner_name']} ({d.get('owner_utilization_pct', 0):.1f}% util)"
            for d in scanned
        ],
    }
    return {
        "scanned_deliverables": scanned,
        "step_logs": state["step_logs"] + [log_entry],
    }


def dependency_analyzer_node(state: SLAGovernanceState) -> Dict[str, Any]:
    """[STEP 2: DEPENDENCY CASCADE] Traverse SQL dependency graph for each flagged deliverable."""
    dep_map: Dict[str, Dict[str, Any]] = {}
    detail_lines: List[str] = []
    total_direct_overdue_blocks = 0

    for deliv in state["scanned_deliverables"]:
        del_id = deliv["deliverable_id"]
        dep_res = analyze_dependency_chain.invoke({"deliverable_id": del_id})
        dep_map[del_id] = dep_res
        if deliv["is_overdue"]:
            total_direct_overdue_blocks += dep_res["direct_downstream_blocked"]

        detail_lines.append(
            f"{del_id}: blocks {dep_res['direct_downstream_blocked']} direct / "
            f"{dep_res['total_downstream_blocked']} total downstream milestone(s) "
            f"[Severity: {dep_res['critical_path_severity']} | Max Impact: {dep_res['max_milestone_impact_score']}]"
        )

    log_entry = {
        "step_number": 2,
        "node": "dependency_analyzer_node",
        "stage_tag": "[STEP 2: DEPENDENCY CASCADE]",
        "tool_called": "analyze_dependency_chain",
        "timestamp": _now_ts(),
        "summary": (
            f"Traversed multi-hop SQL dependency chains across {len(state['scanned_deliverables'])} deliverables; "
            f"overdue bottlenecks directly block {total_direct_overdue_blocks} executive milestones."
        ),
        "details": detail_lines,
    }
    return {
        "dependency_map": dep_map,
        "step_logs": state["step_logs"] + [log_entry],
    }


def capacity_matcher_node(state: SLAGovernanceState) -> Dict[str, Any]:
    """[STEP 3: CAPACITY MATCH] Identify overloaded owners (>85%) and match optimal backup specialists (<75%)."""
    matches: Dict[str, Dict[str, Any]] = {}
    detail_lines: List[str] = []

    for deliv in state["scanned_deliverables"]:
        del_id = deliv["deliverable_id"]
        ws = deliv["workstream"]
        curr_owner_id = deliv["owner_id"]
        curr_util = float(deliv.get("owner_utilization_pct") or 0.0)

        match_res = find_optimal_backup_owner.invoke(
            {"workstream": ws, "current_owner_id": curr_owner_id}
        )
        matches[del_id] = match_res

        opt = match_res.get("optimal_backup")
        if deliv["is_overdue"] and curr_util > MAX_SAFE_UTILIZATION_PCT and opt:
            detail_lines.append(
                f"{del_id} [{ws}]: Current owner {deliv['owner_name']} overloaded at {curr_util:.1f}% (>85% limit) "
                f"-> Matched backup specialist {opt['member_name']} ({opt['role_level']}, {opt['utilization_pct']:.1f}% util)."
            )
        elif opt:
            detail_lines.append(
                f"{del_id} [{ws}]: At-risk deliverable owned by {deliv['owner_name']} ({curr_util:.1f}% util) "
                f"-> Standby specialist verified: {opt['member_name']} ({opt['utilization_pct']:.1f}% util)."
            )
        else:
            detail_lines.append(
                f"{del_id} [{ws}]: No low-utilization backup below 75% in workstream; queued for executive escalation."
            )

    log_entry = {
        "step_number": 3,
        "node": "capacity_matcher_node",
        "stage_tag": "[STEP 3: CAPACITY MATCH]",
        "tool_called": "find_optimal_backup_owner",
        "timestamp": _now_ts(),
        "summary": (
            f"Audited consultant bandwidth across {len(state['scanned_deliverables'])} deliverables against "
            f"the {MAX_SAFE_UTILIZATION_PCT:.0f}% safe utilization ceiling."
        ),
        "details": detail_lines,
    }
    return {
        "capacity_matches": matches,
        "step_logs": state["step_logs"] + [log_entry],
    }


def action_executor_node(state: SLAGovernanceState) -> Dict[str, Any]:
    """[STEP 4: SQL UPDATE & SMTP DISPATCH] Execute autonomous SQLite reassignments/escalations and HTML alerts."""
    executed: List[Dict[str, Any]] = []
    detail_lines: List[str] = []

    for deliv in state["scanned_deliverables"]:
        del_id = deliv["deliverable_id"]
        dep_info = state["dependency_map"].get(del_id, {})
        match_info = state["capacity_matches"].get(del_id, {})
        opt_backup = match_info.get("optimal_backup")

        curr_owner_id = deliv["owner_id"]
        curr_owner_name = deliv["owner_name"]
        curr_util = float(deliv.get("owner_utilization_pct") or 0.0)
        sla_hrs = float(deliv["sla_hours_remaining"])
        direct_blk = dep_info.get("direct_downstream_blocked", 0)
        total_blk = dep_info.get("total_downstream_blocked", 0)

        # Overdue deliverables with overloaded owners (>85%) or critical bottlenecks are AUTO_REASSIGNED to available backup
        if deliv["is_overdue"] and opt_backup is not None:
            action_type = "AUTO_REASSIGNED"
            target_owner_id = opt_backup["member_id"]
            default_rationale = (
                f"Deliverable {del_id} breached SLA by {abs(sla_hrs):.1f}h while blocking {direct_blk} direct "
                f"({total_blk} total) downstream milestone(s). Primary owner {curr_owner_name} is overloaded at "
                f"{curr_util:.1f}% utilization (>85% threshold); autonomously reassigned to {opt_backup['member_name']} "
                f"({opt_backup['utilization_pct']:.1f}% utilization) in {deliv['workstream']}."
            )
            rationale = _maybe_generate_gemini_rationale(deliv, dep_info, opt_backup, default_rationale)
        else:
            # At-risk deliverables (<48h remaining) receive proactive SLA escalation / governance directive
            action_type = "SLA_ESCALATED"
            target_owner_id = curr_owner_id
            backup_note = (
                f" Designated standby backup: {opt_backup['member_name']} ({opt_backup['utilization_pct']:.1f}% util)."
                if opt_backup
                else ""
            )
            default_rationale = (
                f"Deliverable {del_id} enters {state['include_window_hours']}h at-risk window ({sla_hrs:.1f}h remaining) "
                f"with {total_blk} downstream dependent milestone(s). Issued formal SLA escalation directive to "
                f"{curr_owner_name} ({curr_util:.1f}% utilization) to prevent critical-path slippage.{backup_note}"
            )
            rationale = _maybe_generate_gemini_rationale(deliv, dep_info, opt_backup, default_rationale)

        action_result = execute_reassignment_or_escalation.invoke(
            {
                "deliverable_id": del_id,
                "action_type": action_type,
                "target_owner_id": target_owner_id,
                "rationale": rationale,
            }
        )
        executed.append(action_result)
        detail_lines.append(
            f"{del_id} -> {action_result['action_taken']}: {action_result['previous_owner']} -> "
            f"{action_result['new_owner']} | Blocked Milestones: {action_result['downstream_blocked_count']} | "
            f"Dispatch: {action_result['email_dispatch_status']}"
        )

    # Also dispatch a consolidated executive batch HTML notice for the entire cycle
    consolidated_email = dispatch_html_notice(
        actions=executed,
        execution_run_id=state["execution_run_id"],
        engine_mode=state["engine_mode"],
        subject_prefix="[CONSOLIDATED SLA GOVERNANCE BRIEFING]",
    )

    reassigned_cnt = sum(1 for a in executed if a["action_taken"] == "AUTO_REASSIGNED")
    escalated_cnt = sum(1 for a in executed if a["action_taken"] == "SLA_ESCALATED")

    log_entry = {
        "step_number": 4,
        "node": "action_executor_node",
        "stage_tag": "[STEP 4: SQL UPDATE & SMTP DISPATCH]",
        "tool_called": "execute_reassignment_or_escalation",
        "timestamp": _now_ts(),
        "summary": (
            f"Committed {len(executed)} SQLite governance transactions ({reassigned_cnt} AUTO_REASSIGNED, "
            f"{escalated_cnt} SLA_ESCALATED) and dispatched HTML notice ({consolidated_email['status']})."
        ),
        "details": detail_lines,
    }
    return {
        "executed_actions": executed,
        "consolidated_email_result": consolidated_email,
        "step_logs": state["step_logs"] + [log_entry],
    }


def summary_synthesizer_node(state: SLAGovernanceState) -> Dict[str, Any]:
    """[STEP 5: EXECUTIVE BRIEFING] Synthesize an institutional audit summary of the chase cycle."""
    actions = state["executed_actions"]
    reassigned = [a for a in actions if a["action_taken"] == "AUTO_REASSIGNED"]
    escalated = [a for a in actions if a["action_taken"] == "SLA_ESCALATED"]
    total_cascades_mitigated = sum(a.get("direct_downstream_blocked", 0) for a in reassigned)

    summary_text = (
        f"EXECUTION RUN {state['execution_run_id']} ({state['engine_mode']}): "
        f"Audited {len(state['scanned_deliverables'])} deliverables within the {state['include_window_hours']}h SLA governance window. "
        f"Autonomously reassigned {len(reassigned)} overdue bottlenecks from overloaded leads (>85% utilization) "
        f"to available workstream specialists (<75% utilization), unblocking {total_cascades_mitigated} direct executive milestones. "
        f"Issued {len(escalated)} proactive 48-hour at-risk SLA escalation directives and archived HTML audit notices."
    )

    log_entry = {
        "step_number": 5,
        "node": "summary_synthesizer_node",
        "stage_tag": "[STEP 5: EXECUTIVE SYNTHESIS]",
        "tool_called": "StateGraph.summary_synthesizer",
        "timestamp": _now_ts(),
        "summary": summary_text,
        "details": [
            f"Run ID: {state['execution_run_id']}",
            f"Engine Mode: {state['engine_mode']}",
            f"Overdue Bottlenecks Reassigned: {len(reassigned)}",
            f"At-Risk Deliverables Escalated: {len(escalated)}",
            f"Outbox HTML Archive: {state.get('consolidated_email_result', {}).get('archive_path', 'N/A')}",
        ],
    }

    return {
        "executive_summary": summary_text,
        "step_logs": state["step_logs"] + [log_entry],
    }


def build_sla_governance_graph():
    """Compile and return the stateful LangGraph StateGraph orchestrator."""
    workflow = StateGraph(SLAGovernanceState)

    workflow.add_node("scanner_node", scanner_node)
    workflow.add_node("dependency_analyzer_node", dependency_analyzer_node)
    workflow.add_node("capacity_matcher_node", capacity_matcher_node)
    workflow.add_node("action_executor_node", action_executor_node)
    workflow.add_node("summary_synthesizer_node", summary_synthesizer_node)

    workflow.add_edge(START, "scanner_node")
    workflow.add_edge("scanner_node", "dependency_analyzer_node")
    workflow.add_edge("dependency_analyzer_node", "capacity_matcher_node")
    workflow.add_edge("capacity_matcher_node", "action_executor_node")
    workflow.add_edge("action_executor_node", "summary_synthesizer_node")
    workflow.add_edge("summary_synthesizer_node", END)

    return workflow.compile()


def run_autonomous_sla_chase_cycle(
    include_window_hours: int = AT_RISK_WINDOW_HOURS,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Execute a complete end-to-end LangGraph autonomous SLA chase cycle.
    Automatically detects whether GEMINI_API_KEY is present or falls back to
    the deterministic LangGraph tool-calling state machine.
    """
    run_id = f"SLA-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"
    engine_mode = (
        "GEMINI-2.5-FLASH AGENT"
        if is_gemini_configured()
        else "DETERMINISTIC LANGGRAPH ENGINE"
    )

    set_tool_runtime_context(
        db_path=db_path,
        execution_run_id=run_id,
        engine_mode=engine_mode,
    )

    initial_state: SLAGovernanceState = {
        "execution_run_id": run_id,
        "engine_mode": engine_mode,
        "include_window_hours": int(include_window_hours),
        "scanned_deliverables": [],
        "dependency_map": {},
        "capacity_matches": {},
        "executed_actions": [],
        "step_logs": [],
        "executive_summary": "",
        "consolidated_email_result": {},
    }

    graph = build_sla_governance_graph()
    final_state = graph.invoke(initial_state)
    return dict(final_state)
