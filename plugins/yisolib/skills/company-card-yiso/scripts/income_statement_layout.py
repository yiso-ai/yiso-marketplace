"""Presentation rules shared by the structured and workbook FS snapshot exporters."""

from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata


@lru_cache(maxsize=1)
def _rules():
    path = Path(__file__).resolve().parents[1] / "references" / "财务指标模板.json"
    template = json.loads(path.read_text(encoding="utf-8"))
    unit = re.compile(template["incomeStatementUnitSuffix"], re.IGNORECASE)
    roles = [(entry["role"], re.compile(entry["pattern"], re.IGNORECASE))
             for entry in template["incomeStatementLayout"]]
    return unit, roles


def income_role(label="", metric_id="", tags=()):
    if "incremental" in (tags or ()):
        return "retired"
    unit, roles = _rules()
    names = []
    for value in (metric_id, label):
        name = unicodedata.normalize("NFKC", str(value or "")).strip()
        name = re.sub(r"[_\s]+", " ", re.sub(r"^x_", "", name, flags=re.IGNORECASE))
        if name:
            names.append(name)
            without_unit = unit.sub("", name)
            if without_unit != name:
                names.append(without_unit)
    for role, pattern in roles:
        if any(pattern.fullmatch(name) for name in names):
            return role
    return ""


def income_indent(role, fallback, has_expense_total=False, parent_indent=None):
    if role in ("main", "expense_total"):
        return 0
    if role == "expense_detail":
        return int(has_expense_total)
    if role in ("component", "detail"):
        return 1
    if role in ("growth", "consensus") and parent_indent is not None:
        return min(int(parent_indent) + 1, 3)
    return fallback
