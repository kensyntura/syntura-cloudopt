from __future__ import annotations

import io
import json
import re
from functools import wraps
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional

RC11_RELEASE = "CloudOpt Azure Evidence, Risk & Remediation Tracker RC1.1.10"
PRIMARY_BASELINE = "CloudOpt Azure Technical Control Catalogue"


def _text(v: Any) -> str:
    return "" if v is None else str(v).strip()


def _norm(v: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", _text(v).lower())


def _resource_index(search_root: Path) -> Dict[str, Dict[str, str]]:
    """Index Azure resources from any collected JSON/CSV evidence under the report/evidence tree."""
    import csv
    out: Dict[str, Dict[str, str]] = {}

    def make(row: Mapping[str, Any]) -> Optional[Dict[str, str]]:
        by_norm = {_norm(k): v for k, v in row.items()}
        rid = _text(by_norm.get("id") or by_norm.get("resourceid") or by_norm.get("azureid"))
        rtype = _text(by_norm.get("type") or by_norm.get("resourcetype"))
        name = _text(by_norm.get("name") or by_norm.get("resourcename") or by_norm.get("resource"))
        if not name and rid:
            name = rid.rstrip("/").split("/")[-1]
        if not name or (not rid and not rtype):
            return None
        parts = rid.strip("/").split("/") if rid else []
        lowers = [x.lower() for x in parts]
        sub = _text(by_norm.get("subscriptionid"))
        rg = _text(by_norm.get("resourcegroup") or by_norm.get("resourcegroupname"))
        if not sub and "subscriptions" in lowers:
            i = lowers.index("subscriptions")
            if len(parts) > i + 1: sub = parts[i + 1]
        if not rg and "resourcegroups" in lowers:
            i = lowers.index("resourcegroups")
            if len(parts) > i + 1: rg = parts[i + 1]
        return {
            "subscription": _text(by_norm.get("subscriptionname") or by_norm.get("subscriptiondisplayname")),
            "subscription_id": sub,
            "resource_group": rg,
            "resource_id": rid,
            "resource_name": name,
            "resource_type": rtype,
            "region": _text(by_norm.get("location") or by_norm.get("region")),
        }

    def add(row: Mapping[str, Any]) -> None:
        item = make(row)
        if not item: return
        name = item["resource_name"].lower()
        rid = item["resource_id"].lower()
        # Prefer the record with the fullest identity.
        score = sum(bool(v) for v in item.values())
        current = out.get(name)
        if current is None or score > sum(bool(v) for v in current.values()): out[name] = item
        if rid: out[rid] = item

    def visit(value: Any, depth: int = 0) -> None:
        # Bounded traversal: Azure evidence can contain deeply nested/cyclic-looking
        # serialization structures. Identity fields live near the record surface.
        if depth > 6:
            return
        if isinstance(value, list):
            for x in value[:10000]:
                visit(x, depth + 1)
        elif isinstance(value, dict):
            add(value)
            for v in value.values():
                if isinstance(v, (list, dict)):
                    visit(v, depth + 1)

    roots = [search_root]
    backend_data = next((p for p in search_root.parents if p.name == "data"), None)
    if backend_data is not None and backend_data not in roots:
        roots.append(backend_data)
    files = []
    for root in roots:
        if root.exists():
            files.extend(root.rglob("*.json")); files.extend(root.rglob("*.csv"))
    files = sorted({p for p in files if p.is_file()}, key=lambda p: p.stat().st_mtime, reverse=True)[:160]
    for path in files:
        try:
            if path.suffix.lower() == ".json":
                data = json.loads(path.read_text(encoding="utf-8-sig"))
                visit(data)
            else:
                with path.open(encoding="utf-8-sig", newline="") as fh:
                    for row in csv.DictReader(fh): add(row)
        except Exception:
            continue
    return out

def _find_header(ws, aliases: Iterable[str]) -> Optional[int]:
    wanted = {_norm(x) for x in aliases}
    for cell in ws[1]:
        if _norm(cell.value) in wanted:
            return cell.column
    return None


def _ensure_header(ws, name: str) -> int:
    existing = _find_header(ws, [name])
    if existing:
        return existing
    # Reuse the first blank header cell. The original hand-authored OOXML has
    # 28 headers but 29-cell data rows, so max_column remains 29 even after a
    # delete operation. Appending at max_column+1 would preserve a blank AC.
    for col in range(1, ws.max_column + 1):
        if _text(ws.cell(1, col).value) == "":
            ws.cell(1, col, name)
            return col
    col = ws.max_column + 1
    ws.cell(1, col, name)
    return col


def _formula_count(status_col: str, label: str, last_row: int) -> str:
    safe = label.replace('"', '""')
    return f'=COUNTIF(\'Findings & Recommendations\'!${status_col}$2:${status_col}${last_row},"{safe}")'


def upgrade_workbook(path: str | Path, search_root: str | Path | None = None) -> Path:
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.table import Table, TableStyleInfo

    target = Path(path)
    wb = load_workbook(target)
    if "Findings & Recommendations" not in wb.sheetnames:
        return target
    ws = wb["Findings & Recommendations"]

    # Remove every blank header column before adding RC1.1.10 fields. This closes the old AC/None table column.
    for col in range(ws.max_column, 0, -1):
        if _text(ws.cell(1, col).value) == "":
            ws.delete_cols(col)

    cols = {}
    requested = [
        "Primary Baseline", "External Framework", "External Control ID", "Mapping Status",
        "Subscription", "Subscription ID", "Resource Group", "Full Resource ID",
        "Resource Name", "Resource Type", "Region", "Provider Severity", "Customer Risk Rating"
    ]
    for h in requested:
        cols[h] = _ensure_header(ws, h)

    source_cols = {
        "control": _find_header(ws, ["Control ID"]),
        "resource": _find_header(ws, ["Resource", "Affected Resource", "Resource Name"]),
        "baseline": _find_header(ws, ["Baseline"]),
        "impact": _find_header(ws, ["Business Impact"]),
        "likelihood": _find_header(ws, ["Likelihood"]),
        "status": _find_header(ws, ["Status"]),
        "target": _find_header(ws, ["Target Date"]),
    }

    root = Path(search_root) if search_root else target.parents[2] if len(target.parents) > 2 else target.parent
    resources = _resource_index(root)
    for r in range(2, ws.max_row + 1):
        control = _text(ws.cell(r, source_cols["control"]).value) if source_cols["control"] else ""
        resource = _text(ws.cell(r, source_cols["resource"]).value) if source_cols["resource"] else ""
        item = resources.get(resource.lower(), {}) if resource and resource.lower() not in {"subscription scope", "azure environment"} else {}

        ws.cell(r, cols["Primary Baseline"], PRIMARY_BASELINE)
        # Fail closed: never assert MCSB/WAF/CIS without an explicit mapping ID already in source data.
        external_id = ""
        existing_baseline = _text(ws.cell(r, source_cols["baseline"]).value) if source_cols["baseline"] else ""
        match = re.search(r"\b(MCSB|CIS|WAF)[- :][A-Za-z0-9.\-_]+", existing_baseline, re.I)
        if match:
            external_id = match.group(0)
        if external_id:
            ws.cell(r, cols["External Framework"], external_id.split("-")[0].split(":")[0].strip())
            ws.cell(r, cols["External Control ID"], external_id)
            ws.cell(r, cols["Mapping Status"], "Explicit mapping present")
        else:
            ws.cell(r, cols["External Framework"], "Not asserted")
            ws.cell(r, cols["External Control ID"], "")
            ws.cell(r, cols["Mapping Status"], "Unmapped / not asserted")
        if source_cols["baseline"]:
            ws.cell(r, source_cols["baseline"], PRIMARY_BASELINE)

        ws.cell(r, cols["Subscription"], item.get("subscription", ""))
        ws.cell(r, cols["Subscription ID"], item.get("subscription_id", ""))
        ws.cell(r, cols["Resource Group"], item.get("resource_group", ""))
        ws.cell(r, cols["Full Resource ID"], item.get("resource_id", ""))
        ws.cell(r, cols["Resource Name"], item.get("resource_name", resource if resource not in {"Subscription scope", "Azure environment"} else ""))
        ws.cell(r, cols["Resource Type"], item.get("resource_type", ""))
        ws.cell(r, cols["Region"], item.get("region", ""))

        # Keep provider severity separate; do not infer customer impact or likelihood from priority.
        current_impact = _text(ws.cell(r, source_cols["impact"]).value) if source_cols["impact"] else ""
        if source_cols["impact"] and current_impact.lower() in {"high", "medium", "low", "critical"}:
            ws.cell(r, source_cols["impact"], "Not assessed")
        if source_cols["likelihood"]:
            ws.cell(r, source_cols["likelihood"], "Not assessed")
        ws.cell(r, cols["Provider Severity"], "")
        ws.cell(r, cols["Customer Risk Rating"], "Not assessed")

    # Make the finding range a real Excel table, without adding an extra blank field.
    if not ws.tables:
        ref = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"
        tab = Table(displayName="CloudOptFindings", ref=ref)
        tab.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True, showFirstColumn=False, showLastColumn=False)
        ws.add_table(tab)

    # Header polish and widths.
    for c in ws[1]:
        c.fill = PatternFill("solid", fgColor="0B2A4A")
        c.font = Font(color="FFFFFF", bold=True)
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"
    for col in range(1, ws.max_column + 1):
        header = _text(ws.cell(1, col).value)
        ws.column_dimensions[get_column_letter(col)].width = 38 if any(x in header.lower() for x in ("risk", "recommend", "validation", "evidence", "requirement")) else 20

    # Formula-driven dashboard. Existing dashboard remains styled; values become live formulas.
    if "Executive Dashboard" in wb.sheetnames and source_cols["status"]:
        dash = wb["Executive Dashboard"]
        status_letter = get_column_letter(source_cols["status"])
        labels = {"New", "Triaged", "Planned", "In Progress", "Blocked", "Risk Accepted", "Resolved"}
        for row in dash.iter_rows():
            for cell in row:
                label = _text(cell.value)
                if label in labels:
                    dash.cell(cell.row, cell.column + 1, _formula_count(status_letter, label, ws.max_row))
        # Add overdue KPI if absent.
        found_overdue = any(_text(c.value).lower() == "overdue" for row in dash.iter_rows() for c in row)
        if not found_overdue:
            row = dash.max_row + 2
            dash.cell(row, 1, "Overdue")
            if source_cols["target"]:
                target_letter = get_column_letter(source_cols["target"])
                dash.cell(row, 2, f'=COUNTIFS(\'Findings & Recommendations\'!${target_letter}$2:${target_letter}${ws.max_row},"<"&TODAY(),\'Findings & Recommendations\'!${target_letter}$2:${target_letter}${ws.max_row},"<>",\'Findings & Recommendations\'!${status_letter}$2:${status_letter}${ws.max_row},"<>Resolved")')
        dash.cell(1, 1, RC11_RELEASE)

    # Evidence inventory: expose collection layer and prevent interpretation as additive totals.
    if "Evidence Inventory" in wb.sheetnames:
        ev = wb["Evidence Inventory"]
        layer_col = _ensure_header(ev, "Collection Layer")
        note_col = _ensure_header(ev, "Counting Note")
        domain_col = _find_header(ev, ["Evidence Domain", "Domain", "Source"])
        contract_col = _find_header(ev, ["Contract"])
        for r in range(2, ev.max_row + 1):
            contract = _text(ev.cell(r, contract_col).value) if contract_col else ""
            low = contract.lower()
            layer = "Canonical Azure evidence" if "canonical" in low else "Production evidence" if "production" in low else "Other"
            ev.cell(r, layer_col, layer)
            ev.cell(r, note_col, "Layer-specific count; do not add to another layer for the same source.")

    # Baseline coverage: explicit mapping disclosure.
    if "Baseline Coverage" in wb.sheetnames:
        base = wb["Baseline Coverage"]
        seen = False
        for r in range(base.max_row, 1, -1):
            if _text(base.cell(r, 1).value) == "External framework mapping rule":
                if seen: base.delete_rows(r)
                else: seen = True
        if not seen:
            r = base.max_row + 2
            base.cell(r, 1, "External framework mapping rule")
            base.cell(r, 2, "MCSB, Azure Well-Architected Framework and CIS mappings are displayed only when an explicit control ID mapping exists; otherwise CloudOpt reports Unmapped / not asserted.")

    # The original CloudOpt OOXML workbook has no calcPr/default workbook calculation object.
    # Do not force calculation metadata here; formulas remain valid and Excel recalculates them on edit/open.
    if getattr(wb, "calculation", None) is not None:
        wb.calculation.fullCalcOnLoad = True
        wb.calculation.forceFullCalc = True
        wb.calculation.calcMode = "auto"
    wb.save(target)
    return target


def _postprocess_result(result: Any, root: Path) -> Any:
    candidates = []
    if isinstance(result, (str, Path)) and str(result).lower().endswith(".xlsx"):
        candidates.append(Path(result))
    elif isinstance(result, bytes) and result[:2] == b"PK":
        tmp = root / ".cloudopt-tracker-rc11-bytes.xlsx"
        tmp.write_bytes(result)
        upgrade_workbook(tmp, root)
        return tmp.read_bytes()
    elif isinstance(result, dict):
        for key in ("path", "file", "output", "xlsx_path", "tracker_path"):
            value = result.get(key)
            if isinstance(value, (str, Path)) and str(value).lower().endswith(".xlsx"):
                candidates.append(Path(value))
    for p in candidates:
        if p.exists():
            upgrade_workbook(p, root)
    return result


def apply_patch(namespace: Dict[str, Any]) -> None:
    # RC1.1.10 uses the explicit terminal generate_tracker binding only.
    # Legacy discovery wrapping is deliberately disabled to guarantee one processing pass.
    return None
