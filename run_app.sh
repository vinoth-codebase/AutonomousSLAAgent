#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d ".venv" ]; then
    echo "[INFO] Creating Python virtual environment (.venv)..."
    python3 -m venv .venv
    .venv/bin/pip install --upgrade pip
    .venv/bin/pip install -r requirements.txt
fi

echo "[INFO] Initializing SQLite SLA Governance Warehouse if not present..."
.venv/bin/python -c "from src.data_generator import ensure_database_seeded; ensure_database_seeded()"

echo "[INFO] Launching AutonomousSLAAgent Workbench on http://localhost:8501 ..."
exec .venv/bin/streamlit run app.py --server.port 8501 --server.headless false
