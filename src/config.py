"""
Configuration and Environment Management for AutonomousSLAAgent.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"

load_dotenv(dotenv_path=ENV_PATH, override=True)

# Paths
DB_DIR = BASE_DIR / "db"
DB_PATH = DB_DIR / "sla_governance_warehouse.db"
DATA_DIR = BASE_DIR / "data"
ALERTS_OUTBOX_DIR = DATA_DIR / "alerts_outbox"
EXPORTS_DIR = DATA_DIR / "exports"

# Ensure directories exist
DB_DIR.mkdir(parents=True, exist_ok=True)
ALERTS_OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

# LLM & SMTP Credentials
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL_NAME: str = "gemini-2.5-flash"

SMTP_SENDER_EMAIL: str = os.getenv("SMTP_SENDER_EMAIL", "vinothofficial14@gmail.com").strip()
SMTP_RECIPIENT_EMAIL: str = os.getenv("SMTP_RECIPIENT_EMAIL", "vinothofficial14@gmail.com").strip()
SMTP_APP_PASSWORD: str = os.getenv("SMTP_APP_PASSWORD", "").strip()
SMTP_HOST: str = "smtp.gmail.com"
SMTP_PORT: int = 465

# Operational SLA Governance Thresholds
AT_RISK_WINDOW_HOURS: int = 48
MAX_SAFE_UTILIZATION_PCT: float = 85.0
BACKUP_MAX_UTILIZATION_PCT: float = 75.0

WORKSTREAMS = [
    "Data Platform Migration",
    "SOW Compliance Audit",
    "ERP Integration",
    "Security Sign-Off",
    "Academic Grant Governance",
]


def is_gemini_configured() -> bool:
    """Return True if a non-empty GEMINI_API_KEY is present in environment or .env."""
    key = os.getenv("GEMINI_API_KEY", GEMINI_API_KEY).strip()
    return bool(key and len(key) > 10 and not key.startswith("your_"))
