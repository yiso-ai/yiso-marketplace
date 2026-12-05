"""Render the compact sell-side forecast table as a PNG or an editable Word table."""
import argparse
import json
import os
import re
import tempfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import compact_tp

LAYOUT_PATH = Path(__file__).resolve().parents[1] / "references" / "sellside-table-layout.json"
EPS = re.compile(r"\bEPS\b|每股收益|earnings per (?:diluted |basic |ordinary |common )?(?:share|ADS|ADR)\b", re.I)
REVENUE = re.compile(r"^(?:(?:(?:total|consolidated|net) )?(?:revenues?|sales)|营业总收入|营业收入|总收入|销售收入|销售额|收入|营收)\s*(?:[（(][^()（）]*[）)])?\s*$", re.I)
DERIVATIVE = re.compile(r"YoY|QoQ|growth|margin|revision|previous|pre[- ]earnings|P/E|P/S|同比|增速|增幅|利润率|修订|财报前|前版", re.I)
PRIOR_PREFIX = re.compile(r"^(?:previous|prior|pre[- ]earnings|pre[- ]release)\s+|^(?:财报前|业绩前|前版|此前|上次)", re.I)
FORECAST_SUFFIX = re.compile(r"\s+forecasts?$|预测$", re.I)
QUOTED_YEAR = re.compile(r"\b(?:FY|CY)(?:\d{4}|\d{2})(?:[a-z]{3})?[AE]?\b", re.I)
QUOTED_BASIS = re.compile(r"(?<!\w)P/[ES](?!\w)|市盈率|市销率", re.I)
QUOTED_TIMES = re.compile(r"(?<![\d.])([0-9]+(?:\.\d+)?)\s*(?:[x×]|倍)(?!\w)", re.I)


def scalar(value):
    """Unwrap the prior matrix's display-cell representation."""
    if isinstance(value, dict):
        if set(value) != {"calculated"}:
            raise ValueError("Expected a calculated display value")
        value = value["calculated"]
    if value is not None and (isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal))):
        raise ValueError("Expected a scalar display value")
    return value


def present(value):
    return value is not None and str(value).strip() not in {"", "—", "–", "-", "N/A", "n/a"}


def amount(value, currency=None):
    value = scalar(value)
    if not present(value):
        return None
    if isinstance(value, str):
        value = value.strip().replace("−", "-").replace(",", "")
        if currency:
            value = re.sub(rf"^(?:{re.escape(currency)})\s*|\s*(?:{re.escape(currency)})$", "", value, flags=re.I)
    return value


def preview_date(value, cutoff, *, verify_availability=False):
    if len(value) == 10:
        stamp = date.fromisoformat(value)
        if verify_availability and stamp == cutoff.date():
            raise ValueError(f"Provide the time of availability for a same-day preview version: {value}")
        future = stamp > cutoff.date()
    else:
        stamp = datetime.fromisoformat(value)
        if stamp.utcoffset() is None:
            raise ValueError("Use timezone offsets for timed source versions")
        stamp = stamp.astimezone(cutoff.tzinfo)
        future = stamp > cutoff
    if future:
        raise ValueError(f"Source version after the preview cutoff: {value}")
    return stamp


def _version_order(previous, latest):
    """Preserve intraday order when both publications carry an exact time."""
    previous = datetime.fromisoformat(previous)
    latest = datetime.fromisoformat(latest)
    if previous.utcoffset() is None or latest.utcoffset() is None:
        return previous.date() <= latest.date()
    return previous < latest


def _check_versions(spec, sources, used, previous):
    mode = spec.get("mode", "review")
    if mode not in {"review", "preview", "ru"}:
        raise ValueError("mode must be review, preview, or ru")
    versions = spec.get("versions", {})
    if versions.keys() - set(sources):
        raise ValueError("Version data for an unknown source")
    if mode != "preview":
        for source in used:
            version = versions.get(source, {})
            if version.get("latest") and version.get("previous") and not _version_order(version["previous"], version["latest"]):
                raise ValueError(f"Previous version must precede latest version for {source}")
        return
    cutoff = datetime.fromisoformat(spec["as_of"])
    if cutoff.utcoffset() is None:
        raise ValueError("Use a timezone-aware preview cutoff")
    for source in used:
        version = versions.get(source, {})
        if not version.get("latest"):
            raise ValueError(f"Missing latest preview version for {source}")
        latest = preview_date(version["latest"], cutoff, verify_availability=True)
        if not version.get("previous"):
            if source in previous and version.get("prior_in_latest") is not True:
                raise ValueError(f"Missing previous preview version for {source}")
            continue
        prior = preview_date(version["previous"], cutoff, verify_availability=True)
        if type(prior) is not type(latest):
            prior = prior.date() if isinstance(prior, datetime) else prior
            latest = latest.date() if isinstance(latest, datetime) else latest
        if prior >= latest:
            raise ValueError(f"Previous version must precede latest version for {source}")


def _forecast_line(spec, statement):
    available = [row for row in statement if any(present(scalar(v)) for vector in row["values"].values() for v in vector)
                 or any(values for values in row.get("eps_raw", {}).values())]
    if not available:
        return None
    basis = compact_tp.valuation_basis(spec.get("valuation_basis", "PE"))
    if basis not in {"PS", "PE"}:
        return None
    ps = basis == "PS"
    metric = REVENUE if ps else EPS
    label = spec.get("forecast_metric")
    if label:
        matches = [row for row in available if row["label"] == label and metric.search(label)
                   and not DERIVATIVE.search(label)]
        if not matches:
            raise ValueError("forecast_metric must identify the verified EPS or consolidated revenue row")
    else:
        matches = [row for row in available if metric.search(row["label"]) and not DERIVATIVE.search(row["label"])]
    if not label and not ps:
        primary = [row for row in matches if row.get("eps_role") == "main"]
        matches = primary or [row for row in matches if row.get("eps_role") != "supplemental"]
    if len(matches) > 1:
        raise ValueError("Specify forecast_metric to select one comparable EPS or consolidated revenue basis")
    return matches[0] if matches else None


def _quoted_multiple(value):
    """Accept a single, explicitly labelled target FY, multiple and metric, in any order."""
    remaining = str(scalar(value) or "")
    parts = []
    for pattern in (QUOTED_YEAR, QUOTED_BASIS, QUOTED_TIMES):
        match = pattern.search(remaining)
        if match is None:
            return {}
        parts.append(match.group(1) if match.lastindex else match.group())
        remaining = remaining[:match.start()] + " " + remaining[match.end():]
    if remaining.strip(" \t:：(),，（）@"):
        return {}
    year, basis, multiple = parts
    return {"multiple_year": year, "multiple_basis": {"市盈率": "PE", "市销率": "PS"}.get(basis, basis), "multiple": multiple}


def _prior_forecast_line(spec, revisions, current):
    """Use only a comparable prior level. Revision percentages are not prior amounts."""
    basis = compact_tp.valuation_basis(spec.get("valuation_basis", "PE"))
    metric = {"PE": EPS, "PS": REVENUE}.get(basis)
    if metric is None:
        return None
    requested = spec.get("prior_forecast_metric")
    matches = []
    for row in revisions:
        original = row["label"]
        prior_label = PRIOR_PREFIX.sub("", original, count=1)
        if not requested and prior_label == original:
            continue
        prior_label = FORECAST_SUFFIX.sub("", prior_label.strip()).strip()
        if not metric.search(prior_label) or DERIVATIVE.search(prior_label):
            continue
        if requested:
            if original == requested:
                matches.append(row)
            continue
        if current:
            current_label = current["label"].strip()
            # A missing unit suffix inherits the matrix's units. Keep distinct
            # stated currencies and distinct basic/diluted bases separate.
            comparable = current_label.casefold() == prior_label.casefold()
            if not comparable:
                # Only strip a unit suffix, never accounting or share-basis qualifiers.
                no_unit = re.sub(r"\s*[（(][A-Z]{3}(?:[/ ]share|[/ ]ADS|\s+(?:mn|bn))?[)）]$", "", current_label)
                comparable = no_unit.casefold() == prior_label.casefold()
            if not comparable:
                continue
        matches.append(row)
    if requested and len(matches) != 1:
        raise ValueError("prior_forecast_metric must name one prior EPS or consolidated revenue level")
    return matches[0] if len(matches) == 1 else None


def _forecast_values(line, source, years, basis):
    if not line:
        return {}
    raw = line.get("eps_raw", {}).get(source, {}) if basis == "PE" else {}
    displayed = line["values"].get(source, [None] * len(years))
    return {year: amount(raw[year] if raw.get(year) is not None else value)
            for year, value in zip(years, displayed)}


def _from_matrix(spec):
    sources = spec["sources"]
    years = spec.get("years", [])
    if len(sources) != len(set(sources)) or len(years) != len(set(years)):
        raise ValueError("Sources and fiscal period labels must be unique")
    targets = spec.get("targets", {})
    if targets.keys() - set(sources):
        raise ValueError("Target data for an unknown source")
    preview = spec.get("mode") == "preview"
    latest, prior = ("latest", "previous") if preview else ("post", "pre")
    sections = spec.get("sections", {})
    for lines in sections.values():
        for line in lines:
            label = line["label"]
            if preview and ("post-earnings" in label.lower() or "财报后" in label):
                raise ValueError("Post-earnings rows cannot appear in a preview")
            for source, vector in line["values"].items():
                if source not in sources or not isinstance(vector, list) or len(vector) != len(years):
                    raise ValueError(f"Unknown source or inconsistent year count in {label}")

    basis = compact_tp.valuation_basis(spec.get("valuation_basis", "PE"))
    current_line = _forecast_line(spec, sections.get("income_statement", []))
    prior_line = _prior_forecast_line(spec, sections.get("forecast_revisions", []), current_line)
    compact_rows = []
    for source in sources:
        fields = targets.get(source, {})
        if preview and any(k.startswith(("post_", "pre_")) for k in fields):
            raise ValueError("Use latest/previous target fields for a preview matrix")
        common_currency = fields.get("tp_ccy") or spec.get("tp_currency")
        currency = fields.get(f"{latest}_tp_ccy") or common_currency
        prior_currency = fields.get(f"{prior}_tp_ccy") or fields.get("prior_tp_ccy") or common_currency
        forecasts = _forecast_values(current_line, source, years, basis)
        prior_forecasts = _forecast_values(prior_line, source, years, basis)
        row = {
            "source": source, "forecasts": forecasts, "prior_forecasts": prior_forecasts,
            "tp_ccy": currency, "prior_tp_ccy": prior_currency,
            "tp": amount(fields.get(f"{latest}_tp"), currency),
            "prior_tp": amount(fields.get(f"{prior}_tp"), prior_currency),
            "rating": scalar(fields.get(f"{latest}_rating")),
            "report_date": fields.get("report_date") or fields.get(f"{latest}_report_date"),
            "tp_date": fields.get(f"{latest}_tp_date") or fields.get("tp_date"),
            "prior_tp_date": fields.get(f"{prior}_tp_date"),
            "prior_report_date": fields.get(f"{prior}_report_date"),
        }
        if not any(k in fields for k in ("report_date", f"{latest}_report_date")) and row["tp"] is not None:
            row.pop("report_date")  # Old matrices supplied only the current target confirmation date.
        if "multiple" not in fields:
            row.update(_quoted_multiple(fields.get(f"{latest}_valuation")))
        for key in ("eps_ccy", "prior_eps_ccy", "revenue_ccy", "prior_revenue_unit",
                    "eps_ccy_per_tp_ccy", "revenue_ccy_per_tp_ccy", "target_market_cap2",
                    "target_market_cap_unit", "revenue_per_share2", "valuation_basis", "prior_valuation_basis",
                    "multiple", "multiple_year", "multiple_basis"):
            if key in fields:
                row[key] = scalar(fields[key])
        if (row["tp"] is None and not row["rating"] and not any(present(v) for v in forecasts.values())
                and not present(row.get("multiple"))):
            row["tp_date"] = None
        compact_rows.append(row)
    return {**spec, "rows": compact_rows}


def _has_period_values(row, prefix):
    keys = ("tp", "eps1", "eps2", "revenue1", "revenue2")
    return (any(present(row.get(prefix + key)) for key in keys)
            or any(present(v) for v in row.get(prefix + "forecasts", {}).values()))


def prepare_comparison(spec):
    """Adapt historical matrices, then check evidence dates for both input forms."""
    if "rows" not in spec:
        spec = _from_matrix(spec)
    rows = spec["rows"]
    for row in rows:
        if (row.get("prior_report_date") and row.get("report_date")
                and not _version_order(row["prior_report_date"], row["report_date"])):
            raise ValueError(f"Prior report is newer than current report for {row['source']}")
    previous = {row["source"] for row in rows if _has_period_values(row, "prior_")}
    used = previous | {row["source"] for row in rows if _has_period_values(row, "")
                       or present(row.get("rating")) or present(row.get("multiple"))}
    _check_versions(spec, [row["source"] for row in rows], used, previous)
    if spec.get("as_of"):
        cutoff = spec["as_of"]
        date_fields = ("report_date", "tp_date", "tp_verified_at", "rating_date", "prior_report_date", "prior_tp_date")
        stamps = [row[field] for row in rows for field in date_fields if row.get(field)]
        for version in spec.get("versions", {}).values():
            stamps.extend(version[key] for key in ("latest", "previous") if version.get(key))
        if len(cutoff) == 10:
            cutoff_day = date.fromisoformat(cutoff)
            for value in stamps:
                if datetime.fromisoformat(value).date() > cutoff_day:
                    raise ValueError(f"Source or target date after the as-of date: {value}")
        else:
            instant = datetime.fromisoformat(cutoff)
            if instant.utcoffset() is None:
                raise ValueError("Use a timezone offset for an intraday research cutoff")
            for value in stamps:
                preview_date(value, instant)
    return spec


def _word_font_names(style):
    """Use caller font names, selected local files, or the document's own style."""
    configured = any(os.environ.get('YISO_' + role + suffix)
                     for role in ('CJK', 'LATIN', 'YAHEI', 'ARIAL')
                     for suffix in ('_FONT', '_BOLD_FONT'))
    names = {key: style[key] for key in ('font', 'east_asian_font') if style.get(key)}
    if configured:
        from PIL import ImageFont
        from yiso_typography import font_files
        latin, cjk = font_files()
        names.setdefault('font', ImageFont.truetype(latin, 16).getname()[0])
        names.setdefault('east_asian_font', ImageFont.truetype(cjk, 16).getname()[0])
    return names, configured


def _apply_word_fonts(run, names):
    from docx.oxml.ns import qn
    if names.get('font'):
        run.font.name = names['font']
        run._element.get_or_add_rPr().rFonts.set(qn('w:cs'), names['font'])
    if names.get('east_asian_font'):
        fonts = run._element.get_or_add_rPr().get_or_add_rFonts()
        fonts.set(qn('w:eastAsia'), names['east_asian_font'])


def _word_table(document, title, headers, rows, width, period="", font_style=None):
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    style = json.loads(LAYOUT_PATH.read_text(encoding="utf-8"))["style"]
    table = document.add_table(rows=0, cols=len(headers))
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    dpi = style["dpi"]
    font_names, configured = _word_font_names(font_style or {})
    if configured:
        body = compact_tp.mixed_font(round(style["body_pt"]*dpi/72))
        columns, anchors, cuts, _ = compact_tp.plan_columns(headers, rows, style, round(width*dpi))
    else:
        # Word resolves document fonts and wraps these unmeasured cells itself.
        body, columns, anchors = None, [], []
        cuts = [width*dpi*j/len(headers) for j in range(len(headers)+1)]
    for j, col in enumerate(table.columns):
        col.width = Inches((cuts[j+1]-cuts[j])/dpi)
    margins = OxmlElement("w:tblCellMar")
    for side, twips in (("top", 40), ("left", 80), ("bottom", 40), ("right", 80)):
        margin = OxmlElement("w:" + side)
        margin.set(qn("w:w"), str(twips))
        margin.set(qn("w:type"), "dxa")
        margins.append(margin)
    props = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    line = OxmlElement("w:insideH")
    for attr, value in {"val": "single", "sz": "4", "color": "DDD9F8"}.items():
        line.set(qn("w:" + attr), value)
    borders.append(line)
    props.insert_element_before(borders, "w:tblLayout", "w:tblCellMar", "w:tblLook")
    props.insert_element_before(margins, "w:tblLook")
    for index, values in enumerate([[title], headers, *rows]):
        row = table.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        if index < 2:
            row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        cells = list(row.cells)
        for cell, col in zip(cells, table.columns):
            cell.width = col.width
        if index == 0:
            cells = [cells[0].merge(cells[-1])]
        for column, (cell, text) in enumerate(zip(cells, values)):
            p = cell.paragraphs[0]
            fmt = p.paragraph_format
            fmt.space_before = fmt.space_after = Pt(0)
            fmt.line_spacing = 1
            fmt.keep_together = True
            fmt.keep_with_next = index < 2
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            if index == 0 and period:
                fmt.tab_stops.add_tab_stop(Inches(width)-Pt(8), WD_TAB_ALIGNMENT.RIGHT)
                text += "\t" + period
            elif index > 0 and columns:
                content = columns[column]
                lines = content.cells[index-1]
                text = "\n".join(lines)
                anchor = anchors[column]
                cell_start = cuts[column] + 4*dpi/72
                cell_end = cuts[column+1] - 4*dpi/72
                # Right-aligned tab stops hold both endpoints on a common axis.
                # Narrow pages use the planned line breaks at the revision arrow.
                if len(lines) == 1 and column in compact_tp.REVISION_COLUMNS and "→" in text:
                    previous, current = text.split("→", 1)
                    for position in (anchor+content.arrow+body.getlength("→"), anchor):
                        fmt.tab_stops.add_tab_stop(Inches((position-cell_start)/dpi), WD_TAB_ALIGNMENT.RIGHT)
                    text = "\t" + previous + "→\t" + current
                elif content.alignment == "r":
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    fmt.right_indent = Inches(max(0, cell_end-anchor)/dpi)
                else:
                    fmt.left_indent = Inches(max(0, anchor-cell_start)/dpi)
            if index > 0 and not columns:
                p.alignment = (WD_ALIGN_PARAGRAPH.RIGHT if column in compact_tp.RIGHT_COLUMNS
                               else WD_ALIGN_PARAGRAPH.LEFT)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            shade = OxmlElement("w:shd")
            fill = style["title_fill"] if index == 0 else style["header_fill"] if index == 1 else "#FFFFFF"
            shade.set(qn("w:fill"), fill.lstrip("#"))
            cell._tc.get_or_add_tcPr().append(shade)
            run = p.add_run(text)
            _apply_word_fonts(run, font_names)
            run.font.size = Pt(style["body_pt"])
            run.font.bold = index < 2
            run.font.color.rgb = RGBColor.from_string("FFFFFF" if index < 2 else "000000")
    return table


def append_comparison(doc, spec, *, before=None, width=None):
    """Insert the native compact table, using the same cells as the PNG."""
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    normalized = prepare_comparison(spec)
    title, headers, rows = compact_tp.prepare_table(normalized)
    if not rows:
        return []
    section = doc.sections[-1]
    if width is None:
        width = (section.page_width - section.left_margin - section.right_margin) / 914400
    headers, period = compact_tp.page_headers(normalized, headers)
    font_style = spec.get("style", {})
    table = _word_table(doc, title, headers, rows, width, period, font_style)
    note = doc.add_paragraph()
    note.paragraph_format.space_before = Pt(2)
    note.paragraph_format.space_after = Pt(0)
    run = note.add_run(compact_tp.table_note(normalized, rows))
    _apply_word_fonts(run, _word_font_names(font_style)[0])
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor.from_string("000000")
    if before is not None:
        before._element.addprevious(table._tbl)
        before._element.addprevious(note._p)
    return [table]


def render_comparison(spec, output, *, embedded=False):
    """Render the compact forecast table from the supplied observations."""
    normalized = prepare_comparison(spec)
    _, _, rows = compact_tp.prepare_table(normalized)
    if not rows:
        return {"status": "no_verified_data", "reason": spec.get("reason") or "本次材料中无可核实的预测、目标价或评级"}
    output = Path(output).resolve()
    if output.suffix.lower() != ".png":
        raise ValueError("Expected a .png output path")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(prefix=".sellside-", suffix=".png", dir=output.parent)
    os.close(fd)
    try:
        compact_tp.render(normalized, Path(filename))
        os.replace(filename, output)
    finally:
        Path(filename).unlink(missing_ok=True)
    result = {"status": "rendered", "png": str(output)}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--embedded", action="store_true", help="Compose the public image for its parent document")
    args = parser.parse_args()
    spec = json.loads(args.input.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    result = render_comparison(spec, args.output, embedded=args.embedded)
    # Only auxiliary source/coverage metadata can still contain a Decimal here.
    # The numeric table cells have already been calculated at original precision.
    print(json.dumps(result, ensure_ascii=False, default=float, allow_nan=False))
