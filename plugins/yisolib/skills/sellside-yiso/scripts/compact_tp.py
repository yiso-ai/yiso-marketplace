"""Render comparable prior and current forecasts for the two years after the current FY."""
import argparse
import calendar
import json
import math
import re
from functools import lru_cache
from typing import NamedTuple
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from PIL import Image, ImageDraw
from yiso_typography import draw_mixed, mixed_font


LAYOUT_FILE = Path(__file__).resolve().parents[1] / "references" / "sellside-table-layout.json"
MISSING = "—"
YEAR = re.compile(r"(FY|CY)?(\d{4}|\d{2})([A-Z]{3})?([AE])?", re.I)
MONTHS = {name.upper(): i for i, name in enumerate(calendar.month_abbr) if name}


def fiscal_label(label):
    """Read an issuer FY label, including the abbreviated year-end month if present."""
    match = YEAR.fullmatch(str(label).strip())
    if not match:
        raise ValueError(f"Invalid annual fiscal label: {label}")
    prefix, digits, month, status = match.groups()
    month = month and month.upper()
    if month and month not in MONTHS:
        raise ValueError(f"Invalid fiscal month in {label}")
    year = int(digits) + (2000 if len(digits) == 2 else 0)
    return year, (prefix or "FY").upper(), digits, month, (status or "").upper()


def fiscal_years(spec):
    """Return two absolute year numbers and display labels, or relative labels for price-only rows."""
    input_years = spec.get("years", [])
    current = spec.get("current_fy")
    year_end = spec.get("fiscal_year_end")
    end_month = None
    if year_end:
        end_month, end_day = map(int, str(year_end).split("-"))
        date(2000, end_month, end_day)  # Validate the stated issuer calendar.
        if spec.get("as_of"):
            as_of = date.fromisoformat(str(spec["as_of"])[:10])
            ending_year = as_of.year + ((as_of.month, as_of.day) > (end_month, end_day))
            if current is not None and fiscal_label(current)[0] != ending_year:
                raise ValueError("current_fy conflicts with as_of and the stated fiscal_year_end")
            if current is None:
                current = ending_year
    if current is None:
        basis = valuation_basis(spec.get("valuation_basis", "PE"))
        fields = {"PE": ("eps1", "eps2"), "PS": ("revenue1", "revenue2", "revenue_per_share2")}.get(basis, ())
        has_forecasts = any(
            (any(v is not None for key in ("forecasts", "prior_forecasts") for v in row.get(key, {}).values()) or
             any(row.get(prefix + k) is not None for k in fields for prefix in ("", "prior_")) or
             (row.get("multiple") is not None and row.get("multiple_year") and
              valuation_basis(row.get("multiple_basis")) == basis))
            for row in spec.get("rows", []) if fields and valuation_basis(row.get("valuation_basis", basis)) == basis
        )
        if has_forecasts:
            raise ValueError("Supply verified current_fy or as_of and fiscal_year_end (MM-DD)")
        return (None, None), ["FY+1E", "FY+2E"]

    anchor, anchor_type, anchor_digits, month, _ = fiscal_label(current)
    recognized = {}
    labels = list(input_years)
    for row in spec.get("rows", []):
        labels.extend(row.get("forecasts", {}))
        labels.extend(row.get("prior_forecasts", {}))
        if row.get("multiple_year") is not None:
            labels.append(row["multiple_year"])
    explicit = {fiscal_label(label)[3] for label in labels}
    explicit.discard(None)
    if month:
        explicit.add(month)
    if len(explicit) > 1:
        raise ValueError("Fiscal labels contain inconsistent year-end months")
    month = next(iter(explicit), None)
    if month and end_month and MONTHS[month] != end_month:
        raise ValueError("Year label differs from the issuer's fiscal_year_end")
    calendar_aligned = (end_month == 12 and end_day == 31) if year_end else anchor_type == "CY"
    for label in labels:
        year, prefix, _, _, status = fiscal_label(label)
        if prefix == "CY" and not calendar_aligned:
            raise ValueError("CY requires a verified calendar-aligned fiscal year")
        if status != "A":
            recognized.setdefault(year, str(label))
    targets = (anchor + 1, anchor + 2)
    sample = next((recognized[target] for target in targets if target in recognized), None)
    prefix, digits = anchor_type, anchor_digits
    if sample is not None:
        _, prefix, digits, _, _ = fiscal_label(sample)
    display = []
    for target in targets:
        yy = str(target) if len(digits) == 4 else f"{target % 100:02d}"
        display.append(f"{prefix}{yy}{(month or '').title()}E")
    return targets, display


def decimal_value(value):
    if value is None or value == MISSING or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError("A numeric forecast cannot be boolean")
    parsed = Decimal(str(value).replace(",", "").replace("−", "-"))
    if not parsed.is_finite():
        raise ValueError("Amounts and ratios must be finite")
    return parsed


def number(value, places, trim=False, fixed=False):
    if value is None:
        return MISSING
    # Avoid displaying a small, verified nonzero amount as zero.
    if not fixed and value and abs(value) < 1:
        places = max(places, -value.copy_abs().adjusted())
    quantum = Decimal(1).scaleb(-places)
    text = f"{value.quantize(quantum, rounding=ROUND_HALF_UP):,.{places}f}"
    return text.rstrip("0").rstrip(".") if trim and "." in text else text


def valuation_basis(value):
    return str(value).strip().upper().replace("/", "")


def forecast_values(row, spec, targets, labels, basis, prefix=""):
    points_key = prefix + "forecasts"
    if points_key in row:
        points = row[points_key]
    else:
        keys = {"PE": ("eps1", "eps2"), "PS": ("revenue1", "revenue2")}.get(basis, ())
        points = {}
        if any(row.get(prefix + key) is not None for key in keys):
            given_years = spec.get("years") or labels
            if len(given_years) != 2:
                raise ValueError("Use a year-keyed forecasts mapping for more than two input years")
            points = dict(zip(given_years, (row.get(prefix + k) for k in keys)))
    result = {}
    for label, value in points.items():
        year, _, _, _, status = fiscal_label(label)
        if status != "A" and year in targets and value is not None:
            if year in result:
                raise ValueError(f"Duplicate forecast for {row['source']} in FY{year}")
            result[year] = decimal_value(value)
    return [result.get(year) for year in targets]


def conversion(row, spec, kind, tp_currency):
    explicit = decimal_value(row.get(kind + "_ccy_per_tp_ccy"))
    forecast_currency = str(row.get(kind + "_ccy") or spec.get(kind + "_ccy") or "").upper()
    if explicit is not None:
        if explicit <= 0 or (tp_currency and tp_currency == forecast_currency and explicit != 1):
            raise ValueError("Invalid currency conversion for the target multiple")
        return explicit
    if tp_currency and forecast_currency == tp_currency:
        return Decimal(1)
    return None


def explicit_multiple(row, basis, target_year):
    if row.get("multiple") is None or row.get("multiple_year") is None:
        return None
    fiscal, _, _, _, status = fiscal_label(row["multiple_year"])
    if fiscal != target_year or status == "A" or valuation_basis(row.get("multiple_basis")) != basis:
        return None
    multiple = decimal_value(row["multiple"])
    return multiple if multiple is not None and multiple > 0 else None


def forecast_multiple(row, spec, basis, second, target_year, price, tp_currency):
    if basis not in ("PE", "PS") or (second is not None and second <= 0):
        return None
    if price is not None and price <= 0:
        return None
    if basis == "PE":
        if second is None or price is None or not tp_currency:
            return None
        fx = conversion(row, spec, "eps", tp_currency)
        return price * fx / second if fx is not None else None
    if basis == "PS":
        # target_market_cap2 is equity value. The currency AND scale must match revenue.
        cap = decimal_value(row.get("target_market_cap2"))
        if (cap is not None and cap > 0 and second is not None and
                row.get("target_market_cap_unit") == spec.get("revenue_unit") and spec.get("revenue_unit")):
            return cap / second
        per_share = decimal_value(row.get("revenue_per_share2"))
        if per_share is not None and per_share > 0 and price is not None and tp_currency:
            fx = conversion(row, spec, "revenue", tp_currency)
            if fx is not None:
                return price * fx / per_share
    return explicit_multiple(row, basis, target_year)


def money(value, currency, places):
    if value is None:
        return MISSING
    text = number(value, places, fixed=True)
    if currency == "USD":
        return "-$" + text[1:] if text.startswith("-") else "$" + text
    return f"{currency} {text}" if currency else text


def revision(previous, current):
    if previous == current == MISSING:
        return MISSING
    return f"{previous}→{current}"


def english_output(spec):
    return str(spec.get("language", "")).strip().lower().split("-")[0] == "en"


def table_note(spec, rows=None):
    """Describe the currencies actually displayed, including partial and legacy rows."""
    basis = valuation_basis(spec.get("valuation_basis", "PE"))
    if rows is None:
        _, _, rows = prepare_table(spec)
    currencies = set()
    per_share_columns = (1, 2, 4) if basis == "PE" else (4,)
    for row in rows:
        for column in per_share_columns:
            for amount in row[column].split("→"):
                if amount == MISSING:
                    continue
                if amount.lstrip("-").startswith("$"):
                    currencies.add("USD")
                else:
                    code = re.match(r"^([A-Z]{3}) ", amount)
                    currencies.add(code.group(1) if code else None)
    english = english_output(spec)
    note = ("Prior → current. A dash means missing or inapplicable." if english else
            "上次→本次，— 表示缺项或倍数不适用。")
    if currencies:
        unit = str(spec.get("share_unit") or "share").strip().upper()
        units = {"SHARE": "股", "ADR": "份 ADR", "ADS": "份 ADS"}
        if unit not in units:
            raise ValueError("share_unit must be share, ADR, or ADS")
        metric = "EPS 和目标价" if basis == "PE" else "目标价"
        if english:
            description = "EPS and price targets" if basis == "PE" else "Price targets"
            unit_label = "share" if unit == "SHARE" else unit
            if len(currencies) == 1 and None not in currencies:
                return f"{note} {description} in {next(iter(currencies))}/{unit_label}."
            return f"{note} {description} per {unit_label}, with verified currencies shown in the cells."
        if len(currencies) == 1 and None not in currencies:
            note += f"{metric}单位为 {next(iter(currencies))}/{units[unit]}。"
        else:
            note += f"{metric}按每{units[unit]}计，已核实币种标在格内。"
    return note


def forecast_cells(row, spec, targets, labels, basis, price, tp_currency):
    if basis not in ("PE", "PS") or valuation_basis(row.get("valuation_basis", basis)) != basis:
        return [MISSING, MISSING], None

    current = forecast_values(row, spec, targets, labels, basis)
    previous = forecast_values(row, spec, targets, labels, basis, prefix="prior_")
    if valuation_basis(row.get("prior_valuation_basis", basis)) != basis:
        previous = [None, None]
    if basis == "PS":
        unit = spec.get("revenue_unit")
        if row.get("prior_revenue_unit", unit) != unit:
            previous = [None, None]
        if any(v is not None for v in [*current, *previous]) and not unit:
            raise ValueError("Set revenue_unit to the currency and scale of both revenue forecasts")
        cells = [revision(number(old, 1, trim=True), number(new, 1, trim=True))
                 for old, new in zip(previous, current)]
    else:
        currency = str(row.get("eps_ccy") or spec.get("eps_ccy") or "").strip().upper()
        if not currency and decimal_value(row.get("eps_ccy_per_tp_ccy")) == 1:
            currency = tp_currency
        old_currency = str(row.get("prior_eps_ccy") or currency).strip().upper()
        cells = []
        for old, new in zip(previous, current):
            if new is not None and old_currency != currency:
                old = None
            cells.append(revision(money(old, old_currency, 2), money(new, currency, 2)))
    multiple = forecast_multiple(row, spec, basis, current[1], targets[1], price, tp_currency)
    return cells, multiple


def prepare_table(spec):
    """Create the shared seven-column view used by both Word and PNG outputs."""
    basis = valuation_basis(spec.get("valuation_basis", "PE"))
    targets, labels = fiscal_years(spec)
    unit = str(spec.get("revenue_unit") or "").strip() if basis == "PS" else ""
    layout = json.loads(LAYOUT_FILE.read_text(encoding="utf-8-sig"))
    english = english_output(spec)
    if english:
        layout = layout["english"]
    title = spec.get("title") or layout["title"].format(TICKER=spec.get("ticker", "")).strip()
    generic = (["Source", "{FY1} Forecast", "{FY2} Forecast", "Rating", "Price target", "{FY2} Multiple", "Report date"]
               if english else ["预测来源", "{FY1} 预测", "{FY2} 预测", "评级", "目标价", "{FY2} 估值倍数", "本次研报日期"])
    columns = layout["columns"].get(basis, generic)
    headers = [column.format(FY1=labels[0], FY2=labels[1], UNIT=unit).replace("（）", "").replace(" ()", "") for column in columns]
    seen = set()
    rows = []
    for row in spec.get("rows", []):
        source = str(row.get("source") or "").strip()
        if not source or source in seen:
            raise ValueError("Each forecast source needs one unique display label")
        seen.add(source)
        currency = str(row.get("tp_ccy") or spec.get("tp_currency") or "").strip().upper()
        price = decimal_value(row.get("tp"))
        previous = decimal_value(row.get("prior_tp"))
        old_currency = str(row.get("prior_tp_ccy") or currency).strip().upper()
        if not old_currency or (price is not None and old_currency != currency):
            previous = None
        price_pair = revision(money(previous, old_currency, 0), money(price if currency else None, currency, 0))
        cells, multiple = forecast_cells(row, spec, targets, labels, basis, price, currency)
        rating = str(row.get("rating") or "").strip()
        if cells == [MISSING, MISSING] and not rating and price_pair == MISSING and multiple is None:
            continue
        multiple_text = MISSING if multiple is None else number(
            multiple, 1 if basis == "PS" else 0, trim=True, fixed=(basis == "PE")) + "x"
        report_date = row.get("report_date", row.get("tp_date"))
        rows.append([source, *cells, rating or MISSING, price_pair, multiple_text, str(report_date or MISSING)])
    return title, headers, rows


def wrapped(text, font, limit):
    if "\n" in text:
        return [line for para in text.split("\n") for line in wrapped(para, font, limit)]
    if font.getlength(text) <= limit:
        return [text]
    if "→" in text and not text.endswith("→"):
        before, after = text.split("→", 1)
        return [*wrapped(before + "→", font, limit), *wrapped(after, font, limit)]
    if text.find("（") > 0 and text.endswith("）"):
        heading, qualifier = text.split("（", 1)
        return wrapped(heading.rstrip(), font, limit) + wrapped("（" + qualifier, font, limit)
    lines, current = [], ""
    for token in re.findall(r"[A-Za-z0-9][A-Za-z0-9'./:+,_-]*|\s+|.", text):
        if current and font.getlength(current + token) > limit:
            lines.append(current.rstrip())
            current = ""
        if not current:
            token = token.lstrip()
        for character in token:
            if current and font.getlength(current + character) > limit:
                lines.append(current.rstrip())
                current = ""
            current += character
    return [*lines, current.rstrip()] if current else lines


def page_headers(spec, headers):
    """Shorten unambiguous month-qualified FY labels only on the displayed page."""
    _, years = fiscal_years(spec)
    months = [fiscal_label(y)[3] if YEAR.fullmatch(y) else None for y in years]
    if months[0] and months[0] == months[1]:
        month = MONTHS[months[0]]
        display = []
        for label in headers:
            for year in years:
                label = label.replace(year, year[:-4] + year[-1])
            display.append(label)
    elif not any(months) and spec.get("fiscal_year_end"):
        month = int(str(spec["fiscal_year_end"]).split("-")[0])
        display = headers
    else:
        return headers, ""
    english = english_output(spec)
    period = f"{calendar.month_name[month]} fiscal year-end" if english else f"财年于 {month} 月结束"
    return display, period


REVISION_COLUMNS = (1, 2, 4)
RIGHT_COLUMNS = (1, 2, 4, 5)


@lru_cache(maxsize=4096)
def _ink_span(font, value, alignment):
    """Measure the painted pixels, including bearings of mixed-script glyphs."""
    anchor = alignment + "s"
    l, t, r, b = font.getbbox(value, anchor)
    mask = Image.new("L", (max(1, r - l + 4), max(1, b - t + 4)))
    draw_mixed(ImageDraw.Draw(mask), (2-l, 2-t), value, font=font, fill=255, anchor=anchor)
    box = mask.getbbox()
    return (l + box[0] - 2, l + box[2] - 2) if box else (0, 0)


class Column(NamedTuple):
    alignment: str
    arrow: int          # relative to the right edge of the current amount
    cells: list         # row zero is the header; each cell has one or more lines
    left: int           # visible left and right edges relative to the alignment anchor
    right: int


def _pieces(value, column, alignment, arrow):
    if column in REVISION_COLUMNS and "→" in value and not value.endswith("→"):
        before, after = value.split("→", 1)
        return [(before, arrow, "r"), ("→", arrow, "l"), (after, 0, "r")]
    return [(value, 0, alignment)]


def plan_columns(headers, rows, style, width):
    """Measure each header and its data, then distribute whitespace on a fixed canvas."""
    dpi = style["dpi"]
    size = round(style["body_pt"] * dpi / 72)
    head, body = mixed_font(size, True), mixed_font(size)
    margin, minimum_gap = style["outer_margin_px"], round(8*dpi/72)
    budget = width - 2*margin - minimum_gap*(len(headers)-1)
    if budget < len(headers)*size:
        raise ValueError("Table area too narrow for seven columns at the configured font size")
    content = list(zip(*rows))
    natural = []
    arrows = []
    for j, (label, values) in enumerate(zip(headers, content)):
        needed = max(body.getlength(v) for v in values)
        arrow = 0
        if j in REVISION_COLUMNS:
            pairs = [v.split("→", 1) for v in values if "→" in v]
            if pairs:
                arrow = -round(body.getlength("→") + max(body.getlength(b) for _, b in pairs))
                needed = max(needed, max(body.getlength(a) for a, _ in pairs) - arrow)
        arrows.append(arrow)
        natural.append(max(needed, head.getlength(label)))
    # Allocate room to the short columns first. Oversized labels wrap; a price
    # pair can break after the arrow while keeping the forecast amounts legible.
    remaining = budget - 4*len(headers)  # account for overhang and rounding
    limits = [0]*len(headers)
    for n, j in enumerate(sorted(range(len(natural)), key=natural.__getitem__)):
        limit = min(math.ceil(natural[j])+1, remaining//(len(headers)-n))
        limits[j] = max(1, limit)
        remaining -= limits[j]
    columns = []
    for j, (label, values) in enumerate(zip(headers, content)):
        limit = limits[j]
        alignment = "r" if j in RIGHT_COLUMNS else "l"
        cells = [wrapped(label, head, limit)]
        for value in values:
            if j in REVISION_COLUMNS and "→" in value and natural[j] > limit:
                before, after = value.split("→", 1)
                cells.append([*wrapped(before+"→", body, limit), *wrapped(after, body, limit)])
            else:
                cells.append(wrapped(value, body, limit))
        spans = []
        for i, lines in enumerate(cells):
            font = body if i else head
            for line in lines:
                for part, offset, side in _pieces(line, j, alignment, arrows[j]):
                    left, right = _ink_span(font, part, side)
                    spans.append((left+offset, right+offset))
        columns.append(Column(alignment, arrows[j], cells, min(l for l, _ in spans), max(r for _, r in spans)))
    ink_width = sum(c.right-c.left for c in columns)
    gap = min(style["max_column_gap_px"], (width-2*margin-ink_width)//(len(columns)-1))
    start = (width-ink_width-gap*(len(columns)-1))//2
    anchors = []
    cuts = [0]
    x = start
    for col in columns:
        anchors.append(x-col.left)
        x += col.right-col.left+gap
        cuts.append(x-gap//2)
    cuts[-1] = width
    return columns, anchors, cuts, start


def render(spec, output):
    title, headers, rows = prepare_table(spec)
    if not rows:
        raise ValueError("No verified sources to display")
    headers, period = page_headers(spec, headers)
    style = json.loads(LAYOUT_FILE.read_text(encoding="utf-8-sig"))["style"]
    width, dpi = style["canvas_width_px"], style["dpi"]
    size = round(style["body_pt"] * dpi / 72)
    head, body = mixed_font(size, True), mixed_font(size)
    note_font = mixed_font(round(style["note_pt"] * dpi / 72))
    columns, anchors, _, margin = plan_columns(headers, rows, style, width)
    pad_y = round(2*dpi/72)
    content_width = width-2*margin
    title_width = content_width - (body.getlength(period) + 2*pad_y if period else 0)
    title_lines = wrapped(title, head, max(1, title_width))
    note_lines = wrapped(table_note(spec, rows), note_font, content_width)
    title_h = max(style["title_height_px"], len(title_lines)*sum(head.getmetrics())+2*pad_y)
    heights = []
    for i in range(len(rows)+1):
        font = body if i else head
        line_count = max(len(col.cells[i]) for col in columns)
        min_height = style["data_row_height_px"] if i else style["header_height_px"]
        heights.append(max(min_height, line_count*sum(font.getmetrics())+2*pad_y))
    note_h = len(note_lines)*sum(note_font.getmetrics())+2*pad_y
    image = Image.new("RGB", (width, title_h+sum(heights)+note_h), style["background"])
    draw = ImageDraw.Draw(image)

    def centers(lines, font, y, height):
        step = sum(font.getmetrics())
        return [y+height/2+(n-(len(lines)-1)/2)*step for n in range(len(lines))]

    draw.rectangle((0, 0, width-1, title_h-1), fill=style["title_fill"])
    for line, cy in zip(title_lines, centers(title_lines, head, 0, title_h)):
        draw_mixed(draw, (margin, cy), line, font=head, fill=style["header_text"], anchor="lm")
    if period:
        draw_mixed(draw, (width-margin, title_h/2), period, font=body, fill=style["header_text"], anchor="rm")
    y = title_h
    for i, height in enumerate(heights):
        font = body if i else head
        color = style["label"] if i else style["header_text"]
        if not i:
            draw.rectangle((0, y, width-1, y+height-1), fill=style["header_fill"])
        for j, col in enumerate(columns):
            lines = col.cells[i]
            for line, cy in zip(lines, centers(lines, font, y, height)):
                for value, offset, side in _pieces(line, j, col.alignment, col.arrow):
                    draw_mixed(draw, (anchors[j]+offset, cy), value, font=font, fill=color, anchor=side+"m")
        if i:
            draw.line((0, y+height-1, width-1, y+height-1), fill="#DDD9F8", width=2)
        y += height
    for line, cy in zip(note_lines, centers(note_lines, note_font, y, note_h)):
        draw_mixed(draw, (margin, cy), line, font=note_font, fill=style["label"], anchor="lm")
    image.save(output, dpi=(dpi, dpi))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    spec = json.loads(args.data.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    if spec.get("mode") == "preview":
        from forecast_table import render_comparison
        render_comparison(spec, args.output, embedded=True)
    else:
        if spec.get("as_of"):
            from forecast_table import prepare_comparison
            spec = prepare_comparison(spec)
        render(spec, args.output)
