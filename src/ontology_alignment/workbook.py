"""One column per matched source class, with ranked choices and manual selection rows."""

from collections import defaultdict
import math
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.workbook.properties import CalcProperties


def literal(cell, value):
    cell.value = value[:32700] + "\n[Full text in run JSON]" if isinstance(value, str) and len(value) > 32767 else value
    if isinstance(value, str):
        cell.data_type = "s"


def write_workbook(run, output):
    payload = run["payload"]
    targets = {record["iri"]: record for record in payload["targets"]}
    choices = defaultdict(dict)
    minimum = payload["settings"]["minimum"]
    qualifying = {candidate["source_iri"] for candidate in payload["candidates"]}
    for candidate in payload["candidates"] + payload.get("alternatives", []):
        choices[candidate["source_iri"]][candidate["rank"]] = candidate
    sources = [record for record in payload["sources"] if record["iri"] in qualifying]
    widths = [26] + [40] * len(sources)

    wb = Workbook()
    sheet = wb.active
    sheet.title = "Candidates"
    sheet.sheet_view.showGridLines = False
    sheet.column_dimensions["A"].width = 2.83203125
    for column, width in enumerate(widths, start=2):
        sheet.column_dimensions[sheet.cell(1, column).column_letter].width = width
    sheet["B2"] = "Ontology alignment candidates"
    for column in range(2, 2 + len(widths)):
        cell = sheet.cell(2, column)
        cell.font = Font(name="Helvetica Neue", size=14, color="233B50")
        cell.border = Border(bottom=Side(style="thin", color="B6C9D4"))
    sheet["B3"] = "Candidates"
    sheet["B3"].font = Font(name="Helvetica Neue", size=10)

    def write_row(row, label, values=(), *, section=False, editable=False):
        height = 1
        for column, value in enumerate([label, *values], start=2):
            cell = sheet.cell(row, column)
            literal(cell, value)
            cell.font = Font(name="Helvetica Neue", size=10, bold=section)
            numeric = isinstance(value, (float, int))
            cell.alignment = Alignment(vertical="center", wrap_text=True, horizontal="right" if numeric else "left")
            if numeric:
                cell.number_format = "0.000"
            if section:
                cell.fill = PatternFill("solid", fgColor="F2F2F2")
            if editable and column > 2:
                cell.fill = PatternFill("solid", fgColor="FFF2CC")
            lines = str(value or "").split("\n")
            height = max(height, sum(max(1, math.ceil(len(line) / (widths[column - 2] - 3))) for line in lines))
        sheet.row_dimensions[row].height = min(200, 14 * height)

    if not sources:
        sheet["B5"] = "No candidate pairs pass the matching rules."
        sheet["B5"].font = Font(name="Helvetica Neue", size=10)
    else:
        sheet.freeze_panes = "C7"
        sheet["B5"] = "Enter your final selections in the yellow cells below."
        sheet["B5"].font = Font(name="Helvetica Neue", size=10, italic=True)
        write_row(6, "Source class", [source["label"] for source in sources], section=True)
        write_row(7, "source_iri", [source["iri"] for source in sources])
        row = 9
        below_cutoff = PatternFill("solid", fgColor="FCE8E6")
        ranks = {rank for source in sources for rank in choices[source["iri"]]}
        for rank in sorted(ranks):
            ranked = [choices[source["iri"]].get(rank) for source in sources]
            write_row(row, f"Choice {rank}", [targets[c["target_iri"]]["label"] if c else None for c in ranked], section=True)
            write_row(row + 1, "Candidate IRI", [c["target_iri"] if c else None for c in ranked])
            write_row(row + 2, "Score", [c["score"] if c else None for c in ranked])
            write_row(row + 3, "Name score", [c["name_score"] if c else None for c in ranked])
            warnings = []
            for column, candidate in enumerate(ranked, start=3):
                if candidate is None:
                    warnings.append(None)
                    continue
                lines = candidate["warnings"]
                if candidate["score"] < minimum:
                    lines = [f"Below cutoff ({minimum:g})", *lines]
                    sheet.cell(row + 2, column).fill = below_cutoff
                warnings.append("\n".join(lines))
            write_row(row + 4, "Warnings", warnings)
            row += 6

        write_row(row, "Final selection", [None] * len(sources), section=True)
        write_row(row + 1, "final_classiri", [None] * len(sources), editable=True)
        write_row(row + 2, "final_label", [None] * len(sources), editable=True)
        write_row(row + 3, "destination_namespace", [payload["lower"]["namespace"]] * len(sources))

    wb.calculation = CalcProperties(calcMode="autoNoTable", iterate=True, iterateCount=100, iterateDelta=.001)
    sheet.print_area = "A1"
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)
