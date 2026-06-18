# AutonomousSLAAgent — Deliverable & SLA Governance Engine

An enterprise consulting and research governance web application powered by a stateful **LangGraph** multi-step tool-calling orchestrator and **Google Gemini (`gemini-2.5-flash`)**, backed by a normalized **SQLite** operational warehouse and an institutional **Streamlit** executive workbench.

---

## 1. Operational Problem & Solution Architecture

In large-scale advisory engagements (such as PwC digital transformations) and multi-institution research programs, project deliverables and regulatory sign-offs tracked across relational tables frequently slip past SLA deadlines. Engagement directors cannot manually traverse multi-hop dependency chains, audit consultant utilization percentages, and chase overloaded task owners every morning.

**AutonomousSLAAgent** eliminates this bottleneck through a 5-node stateful **LangGraph** pipeline:
1. **`scanner_node` (`scan_at_risk_deliverables`)**: Scans `db/sla_governance_warehouse.db` for overdue breaches (`sla_hours_remaining < 0`) and deliverables entering the 48-hour at-risk window (`0 <= sla_hours_remaining <= 48`).
2. **`dependency_analyzer_node` (`analyze_dependency_chain`)**: Recursively traverses `task_dependencies` to quantify direct and multi-hop downstream milestone cascade severity.
3. **`capacity_matcher_node` (`find_optimal_backup_owner`)**: Audits `team_capacity` to flag overloaded owners (`>85%` utilization) and rank available workstream specialists (`<75%` utilization, `is_available = 1`).
4. **`action_executor_node` (`execute_reassignment_or_escalation`)**: Executes atomic SQLite state updates (reassigning overdue bottlenecks or escalating 48-hour at-risk tasks), rebalances specialist utilization metrics, writes immutable records to `agent_audit_log`, and dispatches structured HTML notices via Gmail SMTP (`smtp.gmail.com:465`) with a local HTML outbox archive (`data/alerts_outbox/`).
5. **`summary_synthesizer_node`**: Produces an institutional executive briefing and audit trace.

### Dual-Mode Execution (Live Gemini 2.5 Flash + 100% Offline Deterministic Fallback)
- **Live LLM Mode (`GEMINI-2.5-FLASH AGENT`)**: When `GEMINI_API_KEY` is provided in `.env`, the orchestrator binds the 4 `@tool` functions to `ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0)` to generate contextual governance rationales.
- **Offline Fallback Mode (`DETERMINISTIC LANGGRAPH ENGINE`)**: When `GEMINI_API_KEY` is empty or omitted, the exact same 5-node LangGraph `StateGraph` executes deterministically across all 4 tools so the workbench and `pytest` suite run 100% offline without external API dependencies.

---

## 2. Repository Structure

```text
AutonomousSLAAgent/
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
├── run_app.sh
├── data/
│   ├── alerts_outbox/
│   └── exports/
├── db/
│   └── sla_governance_warehouse.db
├── src/
│   ├── __init__.py
│   ├── config.py
│   ├── database.py
│   ├── data_generator.py
│   ├── agent_tools.py
│   ├── sla_chase_agent.py
│   ├── email_dispatcher.py
│   └── exporter.py
├── app.py
└── tests/
    └── test_sla_agent.py
```

---

## 3. Normalized SQLite Schema (`db/sla_governance_warehouse.db`)

| Table | Primary Key | Description |
| :--- | :--- | :--- |
| `deliverables` | `deliverable_id` | 36 deliverables (`DEL-2026-101` to `DEL-2026-136`) across 5 workstreams (`Data Platform Migration`, `SOW Compliance Audit`, `ERP Integration`, `Security Sign-Off`, `Academic Grant Governance`). Seeded with **5 OVERDUE**, **4 AT_RISK (<48h)**, and **27 HEALTHY/COMPLETED** records. |
| `task_dependencies` | `dependency_id` | 18 multi-hop dependency links (`HARD_BLOCKER`, `SEQUENTIAL_HANDOFF`) where the 5 overdue bottlenecks directly block 8 downstream executive milestones. |
| `team_capacity` | `member_id` | 15 specialists across 5 workstreams (`Lead Data Engineer`, `Senior Consultant`, `Quality Reviewer`, `Research Associate`) tracking `baseline_utilization_pct`, `utilization_pct`, and `active_tasks_count`. |
| `agent_audit_log` | `log_id` | Immutable audit ledger recording `execution_run_id`, `deliverable_id`, `downstream_blocked_count`, `action_taken`, `previous_owner`, `new_owner`, `agent_reasoning`, and `email_dispatch_status`. |

---

## 4. Quickstart & Local Execution (macOS Native, No Docker)

### Step 1: Clone & Configure Environment
```bash
cd AutonomousSLAAgent
cp .env.example .env
# Optional: Add GEMINI_API_KEY and SMTP_APP_PASSWORD in .env
```

### Step 2: Launch the Workbench via `run_app.sh`
```bash
chmod +x run_app.sh
./run_app.sh
```
Or run manually using the virtual environment:
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python src/data_generator.py
.venv/bin/streamlit run app.py
```

### Step 3: Run the Automated Test Suite
```bash
.venv/bin/pytest -v
```
