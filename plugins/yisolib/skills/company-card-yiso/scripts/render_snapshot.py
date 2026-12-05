"""Build a three-section PNG from a verified financial snapshot input."""
import argparse
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
from PIL import Image, ImageDraw
from prepare_financial_snapshot import prepare_snapshot, TEMPLATE
from yiso_typography import mixed_font, draw_mixed


def display(value, row):
    if value is None:
        return ""
    kind = row["format"]
    n = Decimal(str(value)) * (100 if kind == "percent" else 1)
    rounded = n.quantize(Decimal(1), rounding=ROUND_HALF_UP)
    # Keep an explicit precision for comparisons; preserve material differences and small signed values.
    precision = row["decimals"] if kind in ("eps", "multiple") else 0
    if n and (rounded == 0 or abs(n-rounded) / abs(n) > Decimal("0.1")):
        precision = max(precision, 1)
        tenth = n.quantize(Decimal(".1"), rounding=ROUND_HALF_UP)
        if tenth == 0 or abs(n-tenth) / abs(n) > Decimal("0.1"):
            precision = 2
    if row.get("display_decimals") is not None:
        precision = row["display_decimals"]
    v = n.quantize(Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP)
    text = f"{abs(v):,.{precision}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if v < 0:
        text = f"({text})" if kind == "amount" else "-"+text
    return text+{"percent":"%", "multiple":"x"}.get(kind, "")


def render(data, target):
    snapshot = prepare_snapshot(data)
    bands = {s["id"]:s["label"] for s in json.loads(TEMPLATE.read_text(encoding="utf-8"))["sections"]}
    body, bold, title = mixed_font(36), mixed_font(36, True), mixed_font(45, True)
    pads, rh = 16, 61
    header = [p["label"] for p in snapshot["periods"]]
    rows = snapshot["rows"]
    precision = data.get("display_decimals", {})
    known = {row.get("id") or row.get("label") for row in rows if "values" in row}
    if not isinstance(precision,dict) or set(precision)-known or any(type(x) != int or not 0<=x<=2 for x in precision.values()):
        raise ValueError("display_decimals must map known metric IDs or labels to 0, 1 or 2")
    widths = [bold.getlength(label)+2*pads for label in header]
    labels = [bold.getlength(snapshot["ticker"])]
    lines = []
    for row in rows:
        if "section" in row:
            lines.append((bands[row["section"]], None, True, 0))
            continue
        key = row.get("id") or row["label"]
        indent = row.get("indentLevel", 0)*35
        face = bold if row.get("bold") else body
        labels.append(face.getlength(row["label"])+indent)
        values = [display(v, {**row, "display_decimals":precision.get(key)}) for v in row["values"]]
        widths = [max(width, face.getlength(v)+2*pads) for width,v in zip(widths,values)]
        lines.append((row["label"],values,bool(row.get("bold")),indent))
    first = int(max(labels))+2*pads+10
    title_text=f'{snapshot["ticker"]}  |  {snapshot["unit"]}  |  {snapshot["asOf"]}'
    width=max(first+sum(map(int,widths)), int(title.getlength(title_text))+2*pads)
    first += width-first-sum(map(int,widths))
    im=Image.new("RGB",(width, 82+rh*(len(lines)+1)), "white")
    dr=ImageDraw.Draw(im)
    dr.rectangle((0,0,width,81), fill="#161474")
    draw_mixed(dr,(pads,40),title_text,font=title,fill="white",anchor="lm")
    def line(y,label,values,face,indent,bg,ink):
        dr.rectangle((0,y,width,y+rh-1), fill=bg)
        draw_mixed(dr,(pads+indent,y+rh/2),label,font=face,fill=ink,anchor="lm")
        if values is not None:
            right=first
            for value,column in zip(values,widths):
                right+=int(column)
                draw_mixed(dr,(right-pads,y+rh/2),value,font=face,fill=ink,anchor="rm")
        dr.line((0,y+rh-1,width,y+rh-1),fill="#E2E2E2")
    line(82,"",header,bold,0,"#312EA7","white")
    for i,(label,values,heavy,indent) in enumerate(lines,1):
        band=values is None
        line(82+i*rh,label,values,bold if heavy else body,indent,"#4742CD" if band else "white","white" if band else "black")
    with target.open("xb") as f:
        im.save(f,format="PNG",dpi=(260,260))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input",type=Path)
    ap.add_argument("output",type=Path)
    args=ap.parse_args()
    render(json.loads(args.input.read_text(encoding="utf-8-sig")), args.output)
