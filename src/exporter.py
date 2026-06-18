"""
Multi-Sheet Excel Audit Report Exporter using openpyxl.
Generates institutional operational workbooks in `data/exports/` and in-memory bytes for Streamlit download.
"""

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Optional, Tuple
import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.config import DB_PATH, EXPORTS_DIR
from src.database import fetch_dataframe


def generate_excel_audit_report(db_path: Optional[Path] = None) -> Tuple[bytes, Path]:
    """
    Build a formatted 4-sheet openpyxl workbook containing:
      1. Executive_Audit_Log
      2. Deliverables_SLA_Matrix
      3. Dependency_Cascade_Map
      4. Team_Capacity_Ledger
    Saves a timestamped file to `data/exports/` and returns (excel_bytes, saved_path).
    """
    target_db = db_path or DB_PATH
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

    df_audit = fetch_dataframe(
        "SELECT * FROM agent_audit_log ORDER BY log_id DESC",
        db_path=target_db,
    )
    df_deliverables = fetch_dataframe(
        "SELECT * FROM deliverables ORDER BY sla_hours_remaining ASC",
        db_path=target_db,
    )
    df_dependencies = fetch_dataframe(
        """
        SELECT
            td.dependency_id,
            td.upstream_deliverable_id,
            u.title AS upstream_title,
            u.status AS upstream_status,
            u.sla_hours_remaining AS upstream_sla_hours,
            td.downstream_deliverable_id,
            d.title AS downstream_title,
            d.workstream AS downstream_workstream,
            td.dependency_type,
            td.milestone_impact_score
        FROM task_dependencies td
        JOIN deliverables u ON td.upstream_deliverable_id = u.deliverable_id
        JOIN deliverables d ON td.downstream_deliverable_id = d.deliverable_id
        ORDER BY td.milestone_impact_score DESC
        """,
        db_path=target_db,
    )
    df_capacity = fetch_dataframe(
        """
        SELECT
            member_id,
            member_name,
            email,
            workstream,
            role_level,
            active_tasks_count,
            baseline_utilization_pct,
            utilization_pct AS current_utilization_pct,
            ROUND(utilization_pct - baseline_utilization_pct, 1) AS utilization_delta_pct,
            is_available
        FROM team_capacity
        ORDER BY workstream, current_utilization_pct DESC
        """,
        db_path=target_db,
    )

    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df_audit.to_excel(writer, sheet_name="Executive_Audit_Log", index=False)
        df_deliverables.to_excel(writer, sheet_name="Deliverables_SLA_Matrix", index=False)
        df_dependencies.to_excel(writer, sheet_name="Dependency_Cascade_Map", index=False)
        df_capacity.to_excel(writer, sheet_name="Team_Capacity_Ledger", index=False)

        workbook = writer.book
        header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        cell_font = Font(name="Calibri", size=10, color="0F172A")
        thin_border = Border(
            left=Side(style="thin", color="CBD5E1"),
            right=Side(style="thin", color="CBD5E1"),
            top=Side(style="thin", color="CBD5E1"),
            bottom=Side(style="thin", color="CBD5E1"),
        )

        for sheet_name in workbook.sheetnames:
            ws = workbook[sheet_name]
            ws.views.sheetView[0].showGridLines = True
            for col_idx in range(1, ws.max_column + 1):
                col_letter = get_column_letter(col_idx)
                header_cell = ws.cell(row=1, column=col_idx)
                header_cell.fill = header_fill
                header_cell.font = header_font
                header_cell.alignment = Alignment(horizontal="left", vertical="center")
                header_cell.border = thin_border

                max_len = len(str(header_cell.value or ""))
                for row_idx in range(2, ws.max_row + 1):
                    c = ws.cell(row=row_idx, column=col_idx)
                    c.font = cell_font
                    c.border = thin_border
                    c.alignment = Alignment(vertical="center", wrap_text=False)
                    val_str = str(c.value or "")
                    if len(val_str) > max_len:
                        max_len = len(val_str)
                ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 52)
            ws.row_dimensions[1].height = 24

    excel_bytes = buffer.getvalue()
    ts_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    export_path = EXPORTS_DIR / f"SLA_Governance_Audit_Report_{ts_str}.xlsx"
    export_path.write_bytes(excel_bytes)

    return excel_bytes, export_path
