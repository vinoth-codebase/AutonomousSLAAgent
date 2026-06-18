"""
AutonomousSLAAgent — Deliverable & SLA Governance Engine
Institutional Enterprise Operations Workbench (Streamlit).
Strictly adheres to the Zero-Emoji Policy and McKinsey/PwC/Bloomberg visual architecture.
"""

from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import plotly.graph_objects as go

from src.config import (
    ALERTS_OUTBOX_DIR,
    AT_RISK_WINDOW_HOURS,
    MAX_SAFE_UTILIZATION_PCT,
    SMTP_RECIPIENT_EMAIL,
    WORKSTREAMS,
    is_gemini_configured,
)
from src.data_generator import ensure_database_seeded, seed_database
from src.database import fetch_all_dicts, fetch_dataframe, get_kpi_metrics
from src.email_dispatcher import build_escalation_email_html, dispatch_html_notice
from src.exporter import generate_excel_audit_report
from src.sla_chase_agent import run_autonomous_sla_chase_cycle

st.set_page_config(
    page_title="AutonomousSLAAgent | Deliverable & SLA Governance Engine",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Ensure database is initialized and seeded on startup
ensure_database_seeded()


def inject_institutional_css() -> None:
    """Inject McKinsey / PwC / Bloomberg enterprise portal CSS and hide Streamlit chrome."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

        /* Hide default Streamlit chrome, header decoration, menu, and footer */
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        header {visibility: hidden;}
        [data-testid="stDecoration"] {display: none;}
        [data-testid="stToolbar"] {display: none;}

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background-color: #F8FAFC;
            color: #0F172A;
        }

        .stApp {
            background-color: #F8FAFC;
        }

        .block-container {
            padding-top: 1.25rem !important;
            padding-bottom: 2.5rem !important;
            padding-left: 2.25rem !important;
            padding-right: 2.25rem !important;
            max-width: 1600px !important;
        }

        /* Institutional Top Banner */
        .exec-header-bar {
            background-color: #1E293B;
            color: #FFFFFF;
            padding: 16px 22px;
            border: 1px solid #0F172A;
            border-bottom: 3px solid #0D9488;
            margin-bottom: 16px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .exec-header-kicker {
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 1.3px;
            text-transform: uppercase;
            color: #94A3B8;
            margin-bottom: 4px;
        }
        .exec-header-title {
            font-size: 20px;
            font-weight: 700;
            letter-spacing: 0.4px;
            color: #FFFFFF;
            margin: 0;
        }
        .engine-badge {
            display: inline-block;
            background-color: #0F172A;
            border: 1px solid #475569;
            padding: 6px 12px;
            font-family: 'JetBrains Mono', monospace;
            font-size: 11px;
            font-weight: 600;
            color: #2DD4BF;
            letter-spacing: 0.6px;
        }

        /* Executive KPI Cards */
        .kpi-card {
            background-color: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-top: 3px solid #1E293B;
            padding: 16px 18px;
            height: 118px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }
        .kpi-card-crimson {
            border-top: 3px solid #DC2626;
        }
        .kpi-card-amber {
            border-top: 3px solid #D97706;
        }
        .kpi-card-teal {
            border-top: 3px solid #0D9488;
        }
        .kpi-label {
            font-size: 11px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.8px;
            color: #475569;
        }
        .kpi-value {
            font-size: 28px;
            font-weight: 700;
            color: #0F172A;
            line-height: 1.1;
            font-family: 'Inter', sans-serif;
        }
        .kpi-subtext {
            font-size: 11px;
            font-weight: 500;
            color: #64748B;
        }

        /* Section Containers & Panels */
        .section-panel {
            background-color: #FFFFFF;
            border: 1px solid #CBD5E1;
            padding: 16px 20px;
            margin-bottom: 16px;
        }
        .section-title {
            font-size: 13px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.8px;
            color: #1E293B;
            border-bottom: 1px solid #E2E8F0;
            padding-bottom: 8px;
            margin-bottom: 12px;
        }

        /* Pipeline Step Trace Box */
        .pipeline-ribbon {
            background-color: #F1F5F9;
            border: 1px solid #CBD5E1;
            padding: 10px 16px;
            font-family: 'JetBrains Mono', monospace;
            font-size: 12px;
            font-weight: 600;
            color: #1E293B;
            margin-bottom: 14px;
        }
        .trace-step-card {
            background-color: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-left: 4px solid #1E293B;
            padding: 12px 16px;
            margin-bottom: 10px;
        }
        .trace-step-header {
            display: flex;
            justify-content: space-between;
            font-family: 'JetBrains Mono', monospace;
            font-size: 12px;
            font-weight: 700;
            color: #0F172A;
            margin-bottom: 4px;
        }
        .trace-step-summary {
            font-size: 13px;
            font-weight: 500;
            color: #334155;
            margin-bottom: 6px;
        }
        .trace-step-detail {
            font-family: 'JetBrains Mono', monospace;
            font-size: 11px;
            color: #475569;
            background-color: #F8FAFC;
            border: 1px solid #E2E8F0;
            padding: 8px 12px;
            line-height: 1.5;
        }

        /* Status Pills for Operational Grid */
        .status-pill {
            display: inline-block;
            padding: 2px 8px;
            font-size: 10px;
            font-weight: 700;
            letter-spacing: 0.5px;
            text-transform: uppercase;
            color: #FFFFFF;
        }
        .pill-overdue { background-color: #DC2626; }
        .pill-at-risk { background-color: #D97706; }
        .pill-reassigned { background-color: #0D9488; }
        .pill-healthy { background-color: #1E293B; }

        /* Buttons & Tabs Styling */
        div.stButton > button[kind="primary"] {
            background-color: #1E293B !important;
            color: #FFFFFF !important;
            border: 1px solid #0F172A !important;
            border-radius: 0px !important;
            font-weight: 600 !important;
            font-size: 12px !important;
            letter-spacing: 0.5px !important;
            text-transform: uppercase !important;
            padding: 0.5rem 1rem !important;
        }
        div.stButton > button[kind="primary"]:hover {
            background-color: #0D9488 !important;
            border-color: #0F766E !important;
        }
        div.stButton > button[kind="secondary"] {
            background-color: #FFFFFF !important;
            color: #1E293B !important;
            border: 1px solid #CBD5E1 !important;
            border-radius: 0px !important;
            font-weight: 600 !important;
            font-size: 12px !important;
            letter-spacing: 0.5px !important;
            text-transform: uppercase !important;
            padding: 0.5rem 1rem !important;
        }
        div.stDownloadButton > button {
            background-color: #1E293B !important;
            color: #FFFFFF !important;
            border: 1px solid #0F172A !important;
            border-radius: 0px !important;
            font-weight: 600 !important;
            font-size: 12px !important;
            letter-spacing: 0.5px !important;
            text-transform: uppercase !important;
        }
        .stTabs [data-baseweb="tab-list"] {
            gap: 4px;
            border-bottom: 1px solid #CBD5E1;
        }
        .stTabs [data-baseweb="tab"] {
            background-color: #F1F5F9;
            border: 1px solid #CBD5E1;
            border-bottom: none;
            border-radius: 0px;
            padding: 10px 18px;
            font-size: 12px;
            font-weight: 600;
            color: #475569;
            letter-spacing: 0.3px;
        }
        .stTabs [aria-selected="true"] {
            background-color: #FFFFFF !important;
            color: #0F172A !important;
            border-top: 3px solid #1E293B !important;
            font-weight: 700 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


inject_institutional_css()

# Session state initialization
if "last_agent_trace" not in st.session_state:
    st.session_state["last_agent_trace"] = None
if "status_banner" not in st.session_state:
    st.session_state["status_banner"] = None

engine_mode_label = (
    "GEMINI-2.5-FLASH AGENT"
    if is_gemini_configured()
    else "DETERMINISTIC LANGGRAPH ENGINE"
)

# --- TOP EXECUTIVE BANNER ---
st.markdown(
    f"""
    <div class="exec-header-bar">
        <div>
            <div class="exec-header-kicker">ENTERPRISE CONSULTING &amp; RESEARCH PROGRAM GOVERNANCE</div>
            <h1 class="exec-header-title">AUTONOMOUS SLA &amp; DELIVERABLE GOVERNANCE AGENT</h1>
        </div>
        <div>
            <span class="engine-badge">ORCHESTRATOR MODE: {engine_mode_label}</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# --- TOP CONTROL BAR ---
ctrl_col1, ctrl_col2, ctrl_col3, ctrl_col4 = st.columns([2.2, 1.4, 2.2, 1.4])

with ctrl_col1:
    st.markdown(
        "<div style='font-size:11px; font-weight:700; color:#475569; text-transform:uppercase; letter-spacing:0.6px; padding-top:4px;'>"
        "Active Warehouse: db/sla_governance_warehouse.db (SQLite 3 Normalized Schema)</div>"
        "<div style='font-size:12px; color:#0F172A; font-weight:500; margin-top:2px;'>"
        "Scope: 36 Deliverables | 5 Workstreams | 18 Dependency Chains | 15 Specialists</div>",
        unsafe_allow_html=True,
    )

with ctrl_col2:
    window_choice = st.selectbox(
        "Lookahead Window",
        options=["24h", "48h", "72h"],
        index=1,
        label_visibility="collapsed",
    )
    selected_window_hours = int(window_choice.replace("h", ""))

with ctrl_col3:
    run_chase_clicked = st.button(
        "Run Autonomous SLA Chase Cycle",
        type="primary",
        use_container_width=True,
    )

with ctrl_col4:
    reset_db_clicked = st.button(
        "Reset Demo Database",
        type="secondary",
        use_container_width=True,
    )

if reset_db_clicked:
    seed_database()
    st.session_state["last_agent_trace"] = None
    st.session_state["status_banner"] = (
        "RESET COMPLETE: SQLite warehouse restored to initial baseline "
        "(5 Overdue SLA Breaches, 4 At-Risk Deliverables <48h, 27 Healthy/Completed)."
    )
    st.rerun()

if run_chase_clicked:
    with st.spinner("Executing Stateful LangGraph SLA Chase Cycle across SQLite Warehouse..."):
        trace_result = run_autonomous_sla_chase_cycle(include_window_hours=selected_window_hours)
        st.session_state["last_agent_trace"] = trace_result
        st.session_state["status_banner"] = trace_result.get("executive_summary", "Autonomous cycle complete.")
    st.rerun()

if st.session_state.get("status_banner"):
    st.markdown(
        f"""
        <div style="background-color:#F1F5F9; border:1px solid #CBD5E1; border-left:4px solid #0D9488; padding:10px 16px; margin-bottom:16px; font-size:12px; font-weight:600; color:#0F172A;">
            {st.session_state["status_banner"]}
        </div>
        """,
        unsafe_allow_html=True,
    )

# --- 4 TOP-LEVEL KPI CARDS ---
kpis = get_kpi_metrics(window_hours=selected_window_hours)

kpi_c1, kpi_c2, kpi_c3, kpi_c4 = st.columns(4)

with kpi_c1:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">Total Active Deliverables</div>
            <div class="kpi-value">{kpis['total_active_deliverables']} <span style="font-size:14px; font-weight:500; color:#64748B;">/ {kpis['total_deliverables']} Total</span></div>
            <div class="kpi-subtext">Tracked across 5 Consulting &amp; Grant Workstreams</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with kpi_c2:
    overdue_unmitigated = kpis["overdue_unmitigated"]
    overdue_color = "#DC2626" if overdue_unmitigated > 0 else "#0D9488"
    overdue_sub = (
        f"{overdue_unmitigated} Unmitigated Bottlenecks Require Reassignment"
        if overdue_unmitigated > 0
        else f"All {kpis['overdue_sla_breaches']} Overdue Tasks Reassigned to Specialists"
    )
    st.markdown(
        f"""
        <div class="kpi-card kpi-card-crimson">
            <div class="kpi-label">Overdue SLA Breaches</div>
            <div class="kpi-value" style="color:{overdue_color};">{kpis['overdue_sla_breaches']}</div>
            <div class="kpi-subtext">{overdue_sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with kpi_c3:
    st.markdown(
        f"""
        <div class="kpi-card kpi-card-amber">
            <div class="kpi-label">At-Risk Within 48h</div>
            <div class="kpi-value" style="color:#D97706;">{kpis['at_risk_within_window']}</div>
            <div class="kpi-subtext">Lookahead Window: {selected_window_hours}h SLA Warning Threshold</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with kpi_c4:
    st.markdown(
        f"""
        <div class="kpi-card kpi-card-teal">
            <div class="kpi-label">Downstream Milestones Blocked</div>
            <div class="kpi-value" style="color:#1E293B;">{kpis['downstream_milestones_blocked']}</div>
            <div class="kpi-subtext">Direct Executive Milestones Dependent on Overdue Tasks</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)

# --- 4 WORKBENCH TABS ---
tab1, tab2, tab3, tab4 = st.tabs(
    [
        "Tab 1: Autonomous Agent Execution Trace & Action Log",
        "Tab 2: Deliverable SLA Matrix & Dependency Cascade",
        "Tab 3: Team Workload & Capacity Rebalancing",
        "Tab 4: Dispatched Escalation Notices & Excel Audit Export",
    ]
)

# ==============================================================================
# TAB 1: AUTONOMOUS AGENT EXECUTION TRACE & ACTION LOG
# ==============================================================================
with tab1:
    st.markdown(
        """
        <div class="pipeline-ribbon">
            LANGGRAPH STATE PIPELINE: [STEP 1: SQL SCAN] -&gt; [STEP 2: DEPENDENCY CASCADE] -&gt; [STEP 3: CAPACITY MATCH] -&gt; [STEP 4: SQL UPDATE &amp; SMTP DISPATCH]
        </div>
        """,
        unsafe_allow_html=True,
    )

    trace = st.session_state.get("last_agent_trace")
    if trace and trace.get("step_logs"):
        st.markdown('<div class="section-title">Live LangGraph Node Execution Trace</div>', unsafe_allow_html=True)
        for step in trace["step_logs"]:
            details_html = "<br/>".join(step.get("details", []))
            st.markdown(
                f"""
                <div class="trace-step-card">
                    <div class="trace-step-header">
                        <span>{step['stage_tag']} // NODE: {step['node']} // TOOL: {step['tool_called']}</span>
                        <span style="color:#64748B;">{step['timestamp']}</span>
                    </div>
                    <div class="trace-step-summary">{step['summary']}</div>
                    <div class="trace-step-detail">{details_html}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    else:
        st.markdown(
            """
            <div class="section-panel" style="border-left: 4px solid #1E293B;">
                <div class="section-title">LangGraph Orchestrator Ready</div>
                <div style="font-size:13px; color:#334155; line-height:1.5;">
                    Click <strong>"Run Autonomous SLA Chase Cycle"</strong> in the top control bar to execute the 4-stage
                    LangGraph tool-calling state machine (<code>scan_at_risk_deliverables</code> -&gt;
                    <code>analyze_dependency_chain</code> -&gt; <code>find_optimal_backup_owner</code> -&gt;
                    <code>execute_reassignment_or_escalation</code>).
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('<div class="section-title">Immutable SQLite Agent Audit Log (agent_audit_log)</div>', unsafe_allow_html=True)
    df_audit_log = fetch_dataframe(
        """
        SELECT
            log_id AS "Log ID",
            execution_run_id AS "Run ID",
            timestamp AS "Timestamp (UTC)",
            deliverable_id AS "Deliverable ID",
            detected_issue AS "Detected SLA Issue",
            downstream_blocked_count AS "Downstream Blocked",
            action_taken AS "Governance Action",
            previous_owner AS "Previous Owner",
            new_owner AS "Assigned Owner",
            agent_reasoning AS "Autonomous Agent Rationale",
            email_dispatch_status AS "Notification Dispatch Status"
        FROM agent_audit_log
        ORDER BY log_id DESC
        """
    )
    if df_audit_log.empty:
        st.info("No autonomous governance interventions logged yet. Trigger 'Run Autonomous SLA Chase Cycle' above to populate `agent_audit_log`.")
    else:
        st.dataframe(df_audit_log, use_container_width=True, hide_index=True, height=340)

# ==============================================================================
# TAB 2: DELIVERABLE SLA MATRIX & DEPENDENCY CASCADE
# ==============================================================================
with tab2:
    f_col1, f_col2, f_col3 = st.columns([2, 2, 2])
    with f_col1:
        ws_filter = st.multiselect(
            "Filter by Workstream",
            options=WORKSTREAMS,
            default=WORKSTREAMS,
        )
    with f_col2:
        state_filter = st.multiselect(
            "Filter by Operational SLA State",
            options=["OVERDUE", "AT_RISK", "REASSIGNED", "HEALTHY"],
            default=["OVERDUE", "AT_RISK", "REASSIGNED", "HEALTHY"],
        )
    with f_col3:
        priority_filter = st.multiselect(
            "Filter by Priority Level",
            options=["CRITICAL", "HIGH", "STANDARD"],
            default=["CRITICAL", "HIGH", "STANDARD"],
        )

    df_deliv = fetch_dataframe(
        """
        SELECT
            d.deliverable_id,
            d.title,
            d.workstream,
            d.owner_id,
            d.owner_name,
            d.status,
            d.priority,
            d.due_timestamp,
            d.sla_hours_remaining,
            d.last_activity_hours_ago,
            tc.utilization_pct AS owner_utilization_pct,
            (
                SELECT COUNT(*)
                FROM task_dependencies td
                WHERE td.upstream_deliverable_id = d.deliverable_id
            ) AS direct_downstream_count
        FROM deliverables d
        LEFT JOIN team_capacity tc ON d.owner_id = tc.member_id
        ORDER BY d.sla_hours_remaining ASC
        """
    )

    def classify_operational_pill(row: pd.Series) -> str:
        if row["status"] == "REASSIGNED":
            return "REASSIGNED"
        if float(row["sla_hours_remaining"]) < 0 and row["status"] != "COMPLETED":
            return "OVERDUE"
        if 0 <= float(row["sla_hours_remaining"]) <= selected_window_hours and row["status"] != "COMPLETED":
            return "AT_RISK"
        return "HEALTHY"

    df_deliv["operational_pill"] = df_deliv.apply(classify_operational_pill, axis=1)

    filtered_df = df_deliv[
        df_deliv["workstream"].isin(ws_filter)
        & df_deliv["operational_pill"].isin(state_filter)
        & df_deliv["priority"].isin(priority_filter)
    ].copy()

    st.markdown(
        f'<div class="section-title">Deliverable SLA Governance Matrix ({len(filtered_df)} of {len(df_deliv)} Deliverables Shown)</div>',
        unsafe_allow_html=True,
    )

    # Render color-coded HTML table with status pills
    pill_class_map = {
        "OVERDUE": "pill-overdue",
        "AT_RISK": "pill-at-risk",
        "REASSIGNED": "pill-reassigned",
        "HEALTHY": "pill-healthy",
    }
    table_rows_html = ""
    for _, r in filtered_df.iterrows():
        p_label = r["operational_pill"]
        p_cls = pill_class_map.get(p_label, "pill-healthy")
        sla_v = float(r["sla_hours_remaining"])
        sla_color = "#DC2626" if sla_v < 0 else ("#D97706" if sla_v <= 48 else "#0D9488")
        table_rows_html += (
            f"<tr>"
            f"<td style='padding:7px 10px; border:1px solid #CBD5E1; font-family:JetBrains Mono, monospace; font-size:11px; font-weight:600;'>{r['deliverable_id']}</td>"
            f"<td style='padding:7px 10px; border:1px solid #CBD5E1; font-size:12px; font-weight:500; color:#0F172A;'>{r['title']}</td>"
            f"<td style='padding:7px 10px; border:1px solid #CBD5E1; font-size:11px; color:#334155;'>{r['workstream']}</td>"
            f"<td style='padding:7px 10px; border:1px solid #CBD5E1; font-size:12px;'>{r['owner_name']} <span style='color:#64748B; font-size:11px;'>({r['owner_utilization_pct']:.1f}%)</span></td>"
            f"<td style='padding:7px 10px; border:1px solid #CBD5E1; text-align:center;'><span class='status-pill {p_cls}'>{p_label}</span></td>"
            f"<td style='padding:7px 10px; border:1px solid #CBD5E1; font-size:11px; font-weight:600;'>{r['status']}</td>"
            f"<td style='padding:7px 10px; border:1px solid #CBD5E1; font-size:11px; font-weight:600;'>{r['priority']}</td>"
            f"<td style='padding:7px 10px; border:1px solid #CBD5E1; font-family:JetBrains Mono, monospace; font-size:11px; font-weight:700; color:{sla_color}; text-align:right;'>{sla_v:+.1f}h</td>"
            f"<td style='padding:7px 10px; border:1px solid #CBD5E1; font-size:11px; text-align:center; font-weight:600;'>{int(r['direct_downstream_count'])}</td>"
            f"</tr>"
        )

    matrix_html = f"""
    <div style="max-height: 340px; overflow-y: auto; border: 1px solid #CBD5E1; background-color: #FFFFFF; margin-bottom: 18px;">
        <table style="width: 100%; border-collapse: collapse;">
            <thead style="position: sticky; top: 0; background-color: #1E293B; color: #FFFFFF; z-index: 1;">
                <tr>
                    <th style="padding: 8px 10px; font-size: 11px; text-transform: uppercase; text-align: left;">ID</th>
                    <th style="padding: 8px 10px; font-size: 11px; text-transform: uppercase; text-align: left;">Deliverable Title</th>
                    <th style="padding: 8px 10px; font-size: 11px; text-transform: uppercase; text-align: left;">Workstream</th>
                    <th style="padding: 8px 10px; font-size: 11px; text-transform: uppercase; text-align: left;">Assigned Owner (Util)</th>
                    <th style="padding: 8px 10px; font-size: 11px; text-transform: uppercase; text-align: center;">SLA State Pill</th>
                    <th style="padding: 8px 10px; font-size: 11px; text-transform: uppercase; text-align: left;">DB Status</th>
                    <th style="padding: 8px 10px; font-size: 11px; text-transform: uppercase; text-align: left;">Priority</th>
                    <th style="padding: 8px 10px; font-size: 11px; text-transform: uppercase; text-align: right;">SLA Hours</th>
                    <th style="padding: 8px 10px; font-size: 11px; text-transform: uppercase; text-align: center;">Direct Blocks</th>
                </tr>
            </thead>
            <tbody>
                {table_rows_html}
            </tbody>
        </table>
    </div>
    """
    st.markdown(matrix_html, unsafe_allow_html=True)

    chart_col1, chart_col2 = st.columns(2)

    with chart_col1:
        st.markdown('<div class="section-title">SLA Hours Remaining Timeline (Top 18 Critical &amp; Active Deliverables)</div>', unsafe_allow_html=True)
        timeline_df = df_deliv.sort_values("sla_hours_remaining", ascending=True).head(18).iloc[::-1]
        bar_colors = [
            "#0D9488"
            if s == "REASSIGNED"
            else ("#DC2626" if h < 0 else ("#D97706" if h <= 48 else "#1E293B"))
            for h, s in zip(timeline_df["sla_hours_remaining"], timeline_df["status"])
        ]
        fig_timeline = go.Figure(
            go.Bar(
                x=timeline_df["sla_hours_remaining"],
                y=timeline_df["deliverable_id"] + " | " + timeline_df["title"].str.slice(0, 32) + "...",
                orientation="h",
                marker_color=bar_colors,
                text=[f"{v:+.1f}h ({st_val})" for v, st_val in zip(timeline_df["sla_hours_remaining"], timeline_df["status"])],
                textposition="outside",
            )
        )
        fig_timeline.add_vline(x=0, line_width=2, line_dash="solid", line_color="#DC2626")
        fig_timeline.add_vline(x=48, line_width=1.5, line_dash="dash", line_color="#D97706")
        fig_timeline.update_layout(
            height=460,
            margin=dict(l=10, r=65, t=15, b=35),
            paper_bgcolor="#FFFFFF",
            plot_bgcolor="#F8FAFC",
            font=dict(family="Inter, sans-serif", size=11, color="#0F172A"),
            xaxis=dict(title="SLA Hours Remaining (Negative = Overdue Breach)", gridcolor="#E2E8F0", range=[-55, 145]),
            yaxis=dict(title=""),
        )
        st.plotly_chart(fig_timeline, use_container_width=True)

    with chart_col2:
        st.markdown('<div class="section-title">Multi-Hop Dependency Cascade (Upstream Blockers to Executive Milestones)</div>', unsafe_allow_html=True)
        dep_edges = fetch_all_dicts(
            """
            SELECT
                td.upstream_deliverable_id,
                u.title AS upstream_title,
                u.sla_hours_remaining AS upstream_sla,
                u.status AS upstream_status,
                td.downstream_deliverable_id,
                d.title AS downstream_title,
                td.milestone_impact_score
            FROM task_dependencies td
            JOIN deliverables u ON td.upstream_deliverable_id = u.deliverable_id
            JOIN deliverables d ON td.downstream_deliverable_id = d.deliverable_id
            ORDER BY td.dependency_id ASC
            """
        )
        node_ids: list = []
        node_labels: list = []
        node_colors: list = []

        for edge in dep_edges:
            for nid, ntitle, nsla, nstat in [
                (edge["upstream_deliverable_id"], edge["upstream_title"], edge["upstream_sla"], edge["upstream_status"]),
                (edge["downstream_deliverable_id"], edge["downstream_title"], 72.0, "IN_PROGRESS"),
            ]:
                if nid not in node_ids:
                    node_ids.append(nid)
                    node_labels.append(f"{nid}: {ntitle[:24]}...")
                    if nstat == "REASSIGNED":
                        node_colors.append("#0D9488")
                    elif float(nsla) < 0:
                        node_colors.append("#DC2626")
                    elif float(nsla) <= 48:
                        node_colors.append("#D97706")
                    else:
                        node_colors.append("#1E293B")

        sources = [node_ids.index(e["upstream_deliverable_id"]) for e in dep_edges]
        targets = [node_ids.index(e["downstream_deliverable_id"]) for e in dep_edges]
        values = [int(e["milestone_impact_score"]) for e in dep_edges]
        link_colors = [
            "rgba(13, 148, 136, 0.35)"
            if e["upstream_status"] == "REASSIGNED"
            else ("rgba(220, 38, 38, 0.38)" if float(e["upstream_sla"]) < 0 else "rgba(217, 119, 6, 0.32)")
            for e in dep_edges
        ]

        fig_sankey = go.Figure(
            data=[
                go.Sankey(
                    node=dict(
                        pad=14,
                        thickness=16,
                        line=dict(color="#0F172A", width=1),
                        label=node_labels,
                        color=node_colors,
                    ),
                    link=dict(
                        source=sources,
                        target=targets,
                        value=values,
                        color=link_colors,
                    ),
                )
            ]
        )
        fig_sankey.update_layout(
            height=460,
            margin=dict(l=10, r=10, t=15, b=20),
            paper_bgcolor="#FFFFFF",
            font=dict(family="Inter, sans-serif", size=10, color="#0F172A"),
        )
        st.plotly_chart(fig_sankey, use_container_width=True)

# ==============================================================================
# TAB 3: TEAM WORKLOAD & CAPACITY REBALANCING
# ==============================================================================
with tab3:
    st.markdown(
        '<div class="section-title">Consultant Utilization Percentage: Before vs. After Autonomous Load Balancing</div>',
        unsafe_allow_html=True,
    )
    df_cap = fetch_dataframe(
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
            ROUND(utilization_pct - baseline_utilization_pct, 1) AS delta_pct,
            is_available
        FROM team_capacity
        ORDER BY workstream ASC, baseline_utilization_pct DESC
        """
    )

    fig_cap = go.Figure()
    fig_cap.add_trace(
        go.Bar(
            name="Baseline Utilization (%) [Before Agent Rebalancing]",
            x=df_cap["member_name"] + " (" + df_cap["workstream"].str.slice(0, 14) + ")",
            y=df_cap["baseline_utilization_pct"],
            marker_color="#64748B",
            text=[f"{v:.1f}%" for v in df_cap["baseline_utilization_pct"]],
            textposition="outside",
        )
    )
    after_colors = [
        "#DC2626" if v > MAX_SAFE_UTILIZATION_PCT else "#0D9488"
        for v in df_cap["utilization_pct"]
    ]
    fig_cap.add_trace(
        go.Bar(
            name="Current Utilization (%) [After Agent Rebalancing]",
            x=df_cap["member_name"] + " (" + df_cap["workstream"].str.slice(0, 14) + ")",
            y=df_cap["utilization_pct"],
            marker_color=after_colors,
            text=[f"{v:.1f}%" for v in df_cap["utilization_pct"]],
            textposition="outside",
        )
    )
    fig_cap.add_hline(
        y=MAX_SAFE_UTILIZATION_PCT,
        line_width=2,
        line_dash="dash",
        line_color="#DC2626",
        annotation_text="85% Max Safe Capacity Threshold",
        annotation_position="top right",
    )
    fig_cap.update_layout(
        barmode="group",
        height=440,
        margin=dict(l=20, r=20, t=30, b=95),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#F8FAFC",
        font=dict(family="Inter, sans-serif", size=11, color="#0F172A"),
        yaxis=dict(title="Utilization Percentage (%)", range=[0, 112], gridcolor="#E2E8F0"),
        xaxis=dict(title="", tickangle=-28),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    st.plotly_chart(fig_cap, use_container_width=True)

    st.markdown('<div class="section-title">Workstream Specialist Capacity &amp; Availability Ledger</div>', unsafe_allow_html=True)
    df_cap_display = df_cap.rename(
        columns={
            "member_id": "Member ID",
            "member_name": "Specialist Name",
            "email": "Enterprise Email",
            "workstream": "Workstream",
            "role_level": "Role Level",
            "active_tasks_count": "Active Tasks",
            "baseline_utilization_pct": "Baseline Util (%)",
            "utilization_pct": "Current Util (%)",
            "delta_pct": "Rebalance Delta (%)",
            "is_available": "Available (1/0)",
        }
    )
    st.dataframe(df_cap_display, use_container_width=True, hide_index=True)

# ==============================================================================
# TAB 4: DISPATCHED ESCALATION NOTICES & EXCEL AUDIT EXPORT
# ==============================================================================
with tab4:
    exp_col1, exp_col2 = st.columns([1.4, 1.4])

    audit_records = fetch_all_dicts(
        """
        SELECT
            a.deliverable_id,
            d.title,
            d.workstream,
            d.sla_hours_remaining,
            a.downstream_blocked_count,
            a.previous_owner,
            a.new_owner,
            a.action_taken,
            a.agent_reasoning,
            a.execution_run_id
        FROM agent_audit_log a
        LEFT JOIN deliverables d ON a.deliverable_id = d.deliverable_id
        ORDER BY a.log_id DESC
        """
    )

    if not audit_records:
        # Build preview from current overdue & at-risk scan if cycle hasn't been triggered yet
        preview_rows = fetch_all_dicts(
            """
            SELECT
                deliverable_id,
                title,
                workstream,
                sla_hours_remaining,
                owner_name AS previous_owner,
                'Pending Autonomous Chase Cycle' AS new_owner,
                'PENDING_INTERVENTION' AS action_taken,
                'Awaiting autonomous LangGraph execution cycle.' AS agent_reasoning,
                2 AS downstream_blocked_count
            FROM deliverables
            WHERE sla_hours_remaining <= 48 AND status != 'COMPLETED'
            ORDER BY sla_hours_remaining ASC
            """
        )
        active_run_id = "PREVIEW-PENDING-CYCLE"
    else:
        preview_rows = audit_records
        active_run_id = audit_records[0].get("execution_run_id", "RUN-LATEST")

    email_html_preview = build_escalation_email_html(
        actions=preview_rows,
        execution_run_id=active_run_id,
        engine_mode=engine_mode_label,
    )

    with exp_col1:
        st.markdown('<div class="section-title">Live Gmail SMTP Escalation Dispatch</div>', unsafe_allow_html=True)
        st.markdown(
            f"<div style='font-size:12px; color:#334155; margin-bottom:10px;'>"
            f"Target Recipient: <code>{SMTP_RECIPIENT_EMAIL}</code> via <code>smtp.gmail.com:465</code> "
            f"(SSL unverified context enabled for macOS certificate compatibility + local HTML archive outbox)."
            f"</div>",
            unsafe_allow_html=True,
        )
        if st.button("Dispatch Escalation Notice via Gmail SMTP", type="primary", use_container_width=True):
            dispatch_res = dispatch_html_notice(
                actions=preview_rows,
                execution_run_id=active_run_id,
                engine_mode=engine_mode_label,
                recipient_email=SMTP_RECIPIENT_EMAIL,
            )
            st.success(dispatch_res["message"])

    with exp_col2:
        st.markdown('<div class="section-title">Multi-Sheet Excel Governance Audit Export (openpyxl)</div>', unsafe_allow_html=True)
        st.markdown(
            "<div style='font-size:12px; color:#334155; margin-bottom:10px;'>"
            "Generates a 4-sheet institutional Excel workbook (<code>Executive_Audit_Log</code>, "
            "<code>Deliverables_SLA_Matrix</code>, <code>Dependency_Cascade_Map</code>, <code>Team_Capacity_Ledger</code>)."
            "</div>",
            unsafe_allow_html=True,
        )
        excel_bytes, saved_excel_path = generate_excel_audit_report()
        st.download_button(
            label="Download Multi-Sheet Excel Audit Report (.xlsx)",
            data=excel_bytes,
            file_name=saved_excel_path.name,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

    st.markdown('<div class="section-title">HTML Escalation &amp; Reassignment Notice Live Preview</div>', unsafe_allow_html=True)
    components.html(email_html_preview, height=520, scrolling=True)

    outbox_files = sorted(ALERTS_OUTBOX_DIR.glob("*.html"), key=lambda p: p.stat().st_mtime, reverse=True)
    st.markdown(
        f"<div style='font-size:11px; color:#475569; margin-top:8px;'>"
        f"Local HTML Outbox Archive (<code>data/alerts_outbox/</code>): {len(outbox_files)} notice file(s) archived."
        f"</div>",
        unsafe_allow_html=True,
    )
