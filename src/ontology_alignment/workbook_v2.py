"""One candidate sheet with a manual-selection section at the bottom."""

import math
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.workbook.properties import CalcProperties

CANDIDATE_HEADERS = ["source_iri", "source_label", "rank", "candidate_iri", "candidate_label",
                     "score", "name_score", "definition_score", "source_definition", "candidate_definition", "warnings"]
SELECTION_HEADERS = ["source_iri", "source_label", "final_classiri", "final_label", "destination_namespace"]


def literal(cell, value):
    cell.value = value[:32700] + "\n[Full text in run JSON]" if isinstance(value, str) and len(value) > 32767 else value
    if isinstance(value, str):
        cell.data_type = "s"


def write_workbook(run, output):
    p = run["payload"]
    targets = {c["iri"]: c for c in p["targets"]}
    grouped = {c["iri"]: [] for c in p["sources"]}
    for candidate in p["candidates"]:
        grouped[candidate["source_iri"]].append(candidate)
    rows = []
    for source in p["sources"]:
        choices = grouped[source["iri"]]
        for candidate in choices or [None]:
            target = targets[candidate["target_iri"]] if candidate else None
            rows.append([source["iri"], source["label"], candidate["rank"] if candidate else None,
                         target["iri"] if target else None, target["label"] if target else None,
                         *[candidate[key] if candidate else None for key in ("score", "name_score", "definition_score")],
                         "\n".join(source["definitions"])[:500], "\n".join(target["definitions"])[:500] if target else None,
                         "; ".join(candidate["warnings"]) if candidate else "No candidates pass matching rules"])
    wb = Workbook()
    sheet = wb.active
    sheet.title = "Candidates"
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "D7"
    sheet.column_dimensions["A"].width = 2.83203125
    widths = [58, 27, 38, 58, 42, 18, 15, 17, 70, 70, 48]
    for col, width in enumerate(widths, 2):
        sheet.column_dimensions[sheet.cell(1, col).column_letter].width = width
    sheet["B2"] = "Ontology alignment candidates (v2)"
    sheet["B3"] = "Candidates"
    sheet["B5"] = f"Model: {p['settings']['model']}. Scores rank suggestions. Enter final selections below the candidate table."
    for cell in sheet["B2:L2"][0]:
        cell.font = Font(name="Helvetica Neue", size=14, color="233B50")
        cell.border = Border(bottom=Side(style="thin", color="B6C9D4"))
    sheet["B3"].font = Font(name="Helvetica Neue", size=10)
    sheet["B5"].font = Font(name="Helvetica Neue", size=10, italic=True)

    def table(start, headers, values, name):
        for offset, row in enumerate([headers] + values, start):
            height = 1
            for col, value in enumerate(row, 2):
                cell = sheet.cell(offset, col)
                literal(cell, value)
                cell.font = Font(name="Helvetica Neue", size=10, bold=offset == start)
                cell.alignment = Alignment(vertical="center", wrap_text=True,
                                           horizontal="center" if offset == start else "right" if isinstance(value, (float, int)) else "left")
                if offset == start:
                    cell.fill = PatternFill("solid", fgColor="F2F2F2")
                height = max(height, sum(max(1, math.ceil(len(line) / (widths[col - 2] - 3)))
                                         for line in str(value or "").split("\n")))
            sheet.row_dimensions[offset].height = max(14, min(200, 14 * height))
        last_col = sheet.cell(start, len(headers) + 1).column_letter
        area = Table(displayName=name, ref=f"B{start}:{last_col}{start + len(values)}")
        area.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=False)
        sheet.add_table(area)

    table(6, CANDIDATE_HEADERS, rows, "CandidatesV2")
    for row in sheet.iter_rows(min_row=7, max_row=6 + len(rows), min_col=7, max_col=9):
        for cell in row:
            cell.number_format = "0.000"
    selection_title = 6 + len(rows) + 3
    sheet.cell(selection_title, 2, "Final selection — leave final_classiri blank when none is selected")
    sheet.cell(selection_title, 2).font = Font(name="Helvetica Neue", size=10, bold=True)
    selections = [[c["iri"], c["label"], None, None, p["lower"]["namespace"]] for c in p["sources"]]
    table(selection_title + 1, SELECTION_HEADERS, selections, "FinalSelectionV2")
    for row in sheet.iter_rows(min_row=selection_title + 2, max_row=selection_title + 1 + len(selections), min_col=4, max_col=5):
        for cell in row:
            cell.fill = PatternFill("solid", fgColor="FFF2CC")
    wb.calculation = CalcProperties(calcMode="autoNoTable", iterate=True, iterateCount=100, iterateDelta=.001)
    # This is an on-screen working sheet, not a print packet.
    sheet.print_area = "A1"
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)
