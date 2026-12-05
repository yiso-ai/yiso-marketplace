"""Assemble the FS snapshot from verified figures, without a workbook."""

import argparse
from datetime import date
from decimal import Decimal
import json
import math
from pathlib import Path
import re

from income_statement_layout import income_indent, income_role


TEMPLATE = Path(__file__).resolve().parents[1] / "references" / "财务指标模板.json"
DEFAULT_DECIMALS = {"amount": 0, "percent": 1, "days": 0, "eps": 2, "multiple": 1}
RETIRED_VALUATION_IDS = {"current_price", "target_price", "upside", "implied_pe"}


def text(value, field):
    if not isinstance(value, str) or not value.strip() or any(c in value for c in "\n\r\t"):
        raise ValueError(f"{field} must contain single-line text")
    return value.strip()


def iso_date(value, field):
    result = date.fromisoformat(text(value, field))
    if result.isoformat() != value:
        raise ValueError(f"{field} must use YYYY-MM-DD")
    return result


def check_periods(data):
    cutoff = iso_date(data.get("asOf"), "asOf")
    periods = data.get("periods")
    if not isinstance(periods, list) or not periods:
        raise ValueError("At least one fiscal period is required")
    last_group, last_end = 0, date.min
    identities, labels = set(), set()
    for p in periods:
        label = text(p.get("label"), "period label")
        end = iso_date(p.get("end"), label)
        kind, status = p.get("kind"), p.get("status")
        if kind not in ("annual", "quarter", "interim") or status not in ("actual", "forecast"):
            raise ValueError(f"{label}: invalid period kind or status")
        if (status == "forecast") != label.endswith("E"):
            raise ValueError(f"{label}: only forecast labels end in E")
        if status == "forecast":
            text(data.get("forecast_source"), "forecast_source (designated sell-side model)")
        elif end > cutoff:
            raise ValueError(f"{label}: actual period ends after asOf")
        start = iso_date(p["start"], label) if p.get("start") else None
        if start and start > end:
            raise ValueError(f"{label}: period start follows end")
        group = int(kind != "annual")
        if group < last_group or (group == last_group and end < last_end):
            raise ValueError("Put annual periods first and order each group by period end")
        identity = (kind, start, end, p.get("basis"))
        if label in labels or identity in identities:
            raise ValueError(f"Duplicate fiscal period: {label}")
        last_group, last_end = group, end
        identities.add(identity)
        labels.add(label)
    return periods


def values_in(values, periods, label):
    if not isinstance(values, list) or len(values) != len(periods):
        raise ValueError(f"{label}: supply one value per declared period, using null for gaps")
    for value in values:
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
            raise ValueError(f"{label}: values must be finite numbers or null")
    return values


def render_row(row, periods):
    label = text(row.get("label"), "row label")
    values = values_in(row.get("values"), periods, label)
    fmt = row.get("format", "amount")
    if fmt not in DEFAULT_DECIMALS:
        raise ValueError(f"{label}: unsupported format {fmt}")
    decimals = row.get("decimals", DEFAULT_DECIMALS[fmt])
    if type(decimals) != int or decimals not in (0, 1, 2) or (fmt == "days" and decimals):
        raise ValueError(f"{label}: invalid precision")
    result = {"label": label, "values": values, "format": fmt, "decimals": decimals}
    if row.get("id"):
        result["id"] = row["id"]
    for flag in ("bold", "italic"):
        if flag in row:
            if not isinstance(row[flag], bool):
                raise ValueError(f"{label}: {flag} must be boolean")
            result[flag] = row[flag]
    if "indentLevel" in row:
        indent = row["indentLevel"]
        if type(indent) != int or not 0 <= indent <= 3:
            raise ValueError(f"{label}: indentLevel must be 0 to 3")
        result["indentLevel"] = indent
    return result


def adjusted_expense(row):
    return bool(re.search(r"\badjusted\b|adjusted_|non[-_ ]?gaap|调整后|经调整",
                          f"{row.get('id', '')} {row.get('label', '')}", re.IGNORECASE))


def with_details(row, periods, *, income_statement=False, has_expense_total=False):
    role = income_role(row.get("label", ""), row.get("id", ""))
    if role == "retired":
        return []
    if income_statement:
        row = {**row, "indentLevel": income_indent(
            role, row.get("indentLevel", 0), has_expense_total=has_expense_total)}
    result = [render_row(row, periods)]
    for detail in row.get("details", []):
        if income_role(detail.get("label", ""), detail.get("id", "")) == "retired":
            continue
        display = {"indentLevel": min(row.get("indentLevel", 0) + 1, 3), **detail}
        if income_statement:
            display["indentLevel"] = min(row["indentLevel"] + 1, 3)
        if detail.get("label", "").startswith(("一致预期", "Consensus")):
            display.update(format=result[0]["format"], decimals=result[0]["decimals"], italic=True)
        item = render_row(display, periods)
        if any(value is not None for value in item["values"]):
            item["isDetail"] = True
            result.append(item)
    return result


def cash_flow(metrics, periods):
    def vector(key):
        return values_in(metrics.get(key, {}).get("values", [None] * len(periods)), periods, key)

    derived = list(vector("fcf"))
    for i, (ocf, capex) in enumerate(zip(vector("ocf"), vector("total_capex"))):
        if capex is not None and capex > 0:
            raise ValueError("Cash CapEx expenditure must be a negative amount or zero")
        if ocf is None or capex is None:
            continue
        total = Decimal(str(ocf)) + Decimal(str(capex))
        if derived[i] is None:
            derived[i] = float(total)
        elif not math.isclose(derived[i], float(total), rel_tol=1e-10, abs_tol=1e-10):
            raise ValueError(f"{periods[i]['label']}: FCF disagrees with same-scope OCF + signed CapEx")
    return {**metrics.get("fcf", {}), "values": derived}


def prepare_snapshot(data):
    periods = check_periods(data)
    result = {key: text(data.get(key), key) for key in ("ticker", "unit", "asOf", "sources")}
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    sections = template["sections"]
    known_ids = {row["id"] for section in sections for row in section["rows"]}
    metrics = {}
    for key, record in data.get("metrics", {}).items():
        if key in RETIRED_VALUATION_IDS or income_role(metric_id=key) == "retired":
            continue
        if key not in known_ids:
            raise ValueError(f"Unknown metric {key}; use extra_rows or business_rows for company-specific items")
        if not isinstance(record, (list, dict)):
            raise ValueError(f"{key}: supply an array or a row object with values")
        metrics[key] = record if isinstance(record, dict) else {"values": record}
        values_in(metrics[key].get("values"), periods, key)
    metrics["fcf"] = cash_flow(metrics, periods)

    extras = {section["id"]: [] for section in sections}
    income_items = {row["id"]: row for row in sections[0]["rows"]}
    by_label = {label.casefold(): key for key, row in income_items.items()
                for label in (row["label"], *row.get("aliases", []))}
    expense_details = []
    for row in data.get("extra_rows", []):
        if row.get("section") not in ("IS", "Key Financials"):
            raise ValueError("extra_rows must name IS or Key Financials; put segment drivers in business_rows")
        if row["section"] == "IS":
            key = row.get("id")
            if key not in income_items:
                key = by_label.get(str(row.get("label", "")).strip().casefold(), key)
            role = income_role(row.get("label", ""), key or "")
            if role == "retired":
                continue
            if role in ("expense_total", "expense_detail") and adjusted_expense(row):
                extras["IS"].append(row)
                continue
            if role == "expense_total":
                key = "operating_expenses"
            if key in income_items:
                if key in metrics:
                    raise ValueError(f"Duplicate IS metric {key} in metrics and extra_rows")
                metrics[key] = row
                continue
            if role == "expense_detail":
                expense_details.append(row)
                continue
        extras[row["section"]].append(row)
    extras["Business Breakdown"] = data.get("business_rows", [])
    expense_total = metrics.get("operating_expenses", {})
    has_expense_total = any(v is not None for v in expense_total.get("values", []))
    has_adjusted_expense_total = any(
        adjusted_expense(row) and income_role(row.get("label", ""), row.get("id", "")) == "expense_total"
        and any(v is not None for v in row["values"]) for row in extras["IS"])

    rows = []
    for section in sections:
        section_id = section["id"]
        rows.append({"section": section_id})
        for item in section["rows"]:
            if section_id == "IS" and item["id"] == "operating_income":
                for detail in expense_details:
                    rows.extend(with_details(detail, periods, income_statement=True,
                                             has_expense_total=has_expense_total))
            fields = metrics.get(item["id"], {"values": [None] * len(periods)})
            if "format" in fields and fields["format"] != item["format"]:
                raise ValueError(f"{item['id']}: retain the template's metric format")
            block = with_details({**item, **fields, "id": item["id"]}, periods,
                                 income_statement=section_id == "IS", has_expense_total=has_expense_total)
            if block and (not item.get("optional") or len(block) > 1 or any(v is not None for v in block[0]["values"])):
                rows.extend(block)
        for item in extras[section_id]:
            rows.extend(with_details(item, periods, income_statement=section_id == "IS",
                                     has_expense_total=has_adjusted_expense_total if adjusted_expense(item) else has_expense_total))
    if not any(v is not None for row in rows for v in row.get("values", [])):
        raise ValueError("No verified figures are available for the snapshot")
    result.update(mode="financial_template", periods=periods, rows=rows)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    payload = json.dumps(prepare_snapshot(data), ensure_ascii=False, indent=2, allow_nan=False)
    with args.output.open("x", encoding="utf-8") as target:
        target.write(payload + "\n")
