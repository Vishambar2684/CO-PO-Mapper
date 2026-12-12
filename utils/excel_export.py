import io
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
import pandas as pd


def generate_nba_excel(
    pi_df: pd.DataFrame,
    summary_df: pd.DataFrame,
    course_code: str,
    course_name: str,
    cos_dict: dict[str, str] | None = None,
    reason_lookup: dict[str, dict[str, str]] | None = None,
) -> bytes:
    wb = Workbook()

    bold_font = Font(bold=True, name="Arial", size=10)
    header_font = Font(bold=True, name="Arial", size=10)
    regular_font = Font(name="Arial", size=10)
    header_fill = PatternFill(start_color="EAEAEA", end_color="EAEAEA", fill_type="solid")
    center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left_align = Alignment(horizontal="left", vertical="center", wrap_text=True)
    thin_side = Side(style="thin", color="000000")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    # Sheet 1: PI_Mapping
    ws1 = wb.active
    ws1.title = "PI_Mapping"

    co_cols = [c for c in pi_df.columns if c.startswith(f"{course_code}.")]
    total_cols = 5 + len(co_cols)

    c_code_cell = ws1.cell(row=1, column=1, value=course_code)
    c_code_cell.font = bold_font
    c_code_cell.alignment = center_align
    c_code_cell.border = border

    ws1.merge_cells(start_row=1, start_column=2, end_row=1, end_column=total_cols)
    c_name_cell = ws1.cell(row=1, column=2, value=course_name)
    c_name_cell.font = bold_font
    c_name_cell.alignment = center_align
    for col_i in range(2, total_cols + 1):
        ws1.cell(row=1, column=col_i).border = border

    headers = ["Program Outcomes", "C.No", "Competencies", "PI No.", "Performance Indicators"] + co_cols
    for col_idx, h_text in enumerate(headers, start=1):
        cell = ws1.cell(row=2, column=col_idx, value=h_text)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center_align
        cell.border = border

    for idx, row in pi_df.iterrows():
        r_num = idx + 3
        row_vals = [
            row["po_statement"],
            row["c_no"],
            row["competency"],
            row["pi_no"],
            row["pi_statement"],
        ] + [row[c] for c in co_cols]

        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws1.cell(row=r_num, column=c_idx, value=val)
            cell.font = bold_font if c_idx == 1 else regular_font
            cell.alignment = center_align if (c_idx in [1, 2, 4] or c_idx > 5) else left_align
            cell.border = border

    start_row = 3
    while start_row <= len(pi_df) + 2:
        end_row = start_row
        current_po = ws1.cell(row=start_row, column=1).value
        while end_row + 1 <= len(pi_df) + 2 and ws1.cell(row=end_row + 1, column=1).value == current_po:
            end_row += 1
        if end_row > start_row:
            ws1.merge_cells(start_row=start_row, start_column=1, end_row=end_row, end_column=1)
        start_row = end_row + 1

    fixed_widths = {1: 36, 2: 8, 3: 30, 4: 10, 5: 48}
    for col_i in range(1, total_cols + 1):
        col_letter = ws1.cell(row=2, column=col_i).column_letter
        ws1.column_dimensions[col_letter].width = fixed_widths.get(col_i, 13)

    # Sheet 2: CO_PO_Matrix
    ws2 = wb.create_sheet(title="CO_PO_Matrix")
    sum_headers = list(summary_df.columns)
    for col_idx, h_text in enumerate(sum_headers, start=1):
        cell = ws2.cell(row=1, column=col_idx, value=h_text)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center_align
        cell.border = border

    for r_idx, row in summary_df.iterrows():
        for c_idx, col_name in enumerate(sum_headers, start=1):
            cell = ws2.cell(row=r_idx + 2, column=c_idx, value=row[col_name])
            cell.font = bold_font if c_idx == 1 else regular_font
            cell.alignment = center_align
            cell.border = border

    for col_i in range(1, len(sum_headers) + 1):
        col_letter = ws2.cell(row=1, column=col_i).column_letter
        ws2.column_dimensions[col_letter].width = 15

    # Sheet 3: Mapping_Reasons (every "Yes" mapping with its reason)
    ws3 = wb.create_sheet(title="Mapping_Reasons")
    reason_headers = [
        "PO / PSO",
        "PI No.",
        "Performance Indicator",
        "CO Code",
        "Course Outcome",
        "Mapped",
        "Reason",
    ]
    for col_idx, h_text in enumerate(reason_headers, start=1):
        cell = ws3.cell(row=1, column=col_idx, value=h_text)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center_align
        cell.border = border

    cos_map = cos_dict or {}
    reasons_map = reason_lookup or {}
    reason_row_idx = 2

    for _, row in pi_df.iterrows():
        pi_no = str(row.get("pi_no", ""))
        po_id = str(row.get("po_id", ""))
        pi_stmt = str(row.get("pi_statement", ""))
        competency = str(row.get("competency", ""))

        for co_col in co_cols:
            if str(row.get(co_col, "")).strip().lower() == "yes":
                reason_text = reasons_map.get(pi_no, {}).get(co_col, "").strip()
                if not reason_text:
                    reason_text = f"Mapped because {co_col} supports {pi_no} ({competency})."

                vals = [
                    po_id,
                    pi_no,
                    pi_stmt,
                    co_col,
                    cos_map.get(co_col, ""),
                    "Yes",
                    reason_text,
                ]
                for c_idx, val in enumerate(vals, start=1):
                    cell = ws3.cell(row=reason_row_idx, column=c_idx, value=val)
                    cell.font = bold_font if c_idx in [1, 4, 6] else regular_font
                    cell.alignment = center_align if c_idx in [1, 2, 4, 6] else left_align
                    cell.border = border

                reason_row_idx += 1

    reason_widths = {1: 14, 2: 12, 3: 45, 4: 14, 5: 42, 6: 10, 7: 55}
    for col_i, width_val in reason_widths.items():
        col_letter = ws3.cell(row=1, column=col_i).column_letter
        ws3.column_dimensions[col_letter].width = width_val

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()