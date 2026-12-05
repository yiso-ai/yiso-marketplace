"""按统一金额比例绘制单季利润桑基图。输入由 profit_sankey.build_chart 勾稽。"""

from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
import math
import os
import re
import tempfile

from PIL import Image, ImageDraw, PngImagePlugin

from sankey_amounts import amount_label
from yiso_typography import draw_mixed, mixed_font


SCALE = 2
DPI = 240
BODY_PT = 10
NOTE_PT = 9
BODY_LINE = 22
NOTE_LINE = 20
PRIMARY = "#312EA7"
DARK = "#161474"
PROFIT = "#247664"
COST = "#AD6258"
LOSS = "#913E35"
NEUTRAL = "#716D80"
TEXT = "#252337"
MUTED = "#444152"


def rgb(hex_color):
    return tuple(bytes.fromhex(hex_color.lstrip("#")))


def on_white(color, opacity):
    return tuple(round(255 + (component - 255) * opacity) for component in rgb(color))


@lru_cache(maxsize=None)
def font(points, bold=False):
    return mixed_font(round(points * DPI / 72), bold)


def text_width(text, face):
    return face.getlength(text) / SCALE


def row_width(runs):
    return sum(text_width(text, font(BODY_PT, bold)) for text, bold in runs)


def equation_runs(equation):
    # Only the signed amount at the end of a financial term is bold.
    parts = re.split(r"(?<!\S)([+−-]?\d[\d,]*(?:\.\d+)?)(?=\s*(?:[＋−＝≈=]|$))", equation)
    return [(part, bool(i % 2)) for i, part in enumerate(parts) if part]


def wrap(text, width, face):
    """Wrap Chinese between glyphs and English between words where there is room."""
    output = []
    for paragraph in str(text).splitlines():
        line = ""
        for part in re.findall(r"（[^（）\n]{1,20}）|[A-Za-z0-9][A-Za-z0-9.,:/_%+\-]*|\s+|.", paragraph):
            if line and text_width(line + part, face) > width:
                output.append(line.rstrip())
                line = ""
            part = part if line else part.lstrip()
            if text_width(part, face) > width:
                for ch in part:
                    if line and text_width(line + ch, face) > width:
                        output.append(line.rstrip())
                        line = ""
                    line += ch
            else:
                line += part
        if line.strip():
            output.append(line.rstrip())
    return output


@dataclass(eq=False)
class Node:
    key: object
    column: int
    order: float
    label: str
    value: Decimal
    kind: str
    color: str
    display_amount: str | None = None
    incoming: list = field(default_factory=list)
    outgoing: list = field(default_factory=list)
    caption_rows: list = field(default_factory=list)
    side: str = ""
    small: bool = False
    caption_width: float = 0
    caption_height: float = 0
    weight: Decimal = Decimal(0)
    height: float = 0
    y: float = 0

    @property
    def block_height(self):
        if self.side == "above":
            return self.caption_height + 8 + self.height
        return max(self.height, self.caption_height)

    @property
    def bar_top(self):
        if self.side == "above":
            return self.y + self.caption_height + 8
        return self.y + (self.block_height - self.height) / 2

    @property
    def center(self):
        return self.bar_top + self.height / 2

    def caption_box(self, x):
        top = self.y if self.side == "above" else self.center - self.caption_height / 2
        left = {"above": x - self.caption_width / 2, "left": x - 12 - self.caption_width,
                "right": x + 12}[self.side]
        return left, top, left + self.caption_width, top + self.caption_height


@dataclass(eq=False)
class Edge:
    a: Node
    b: Node
    value: Decimal
    color: str
    opacity: float
    width: float = 0
    left: float = 0
    right: float = 0


def graph(chart):
    layers = [[] for _ in chart["columns"]]
    by_id = {}
    for col, items in enumerate(chart["columns"]):
        for row, item in enumerate(items):
            kind = item["kind"]
            value = Decimal(str(item["value"]))
            if kind == "loss":
                color = LOSS
            elif value < 0 or kind in ("expense", "expense_total"):
                color = COST
            elif kind in ("segment", "revenue"):
                color = PRIMARY
            elif kind in ("adjustment", "junction"):
                color = NEUTRAL
            else:
                color = PROFIT
            node = Node(item["id"], col, row, item["label"], value, kind, color, item.get("display_amount"))
            if node.key in by_id:
                raise ValueError("重复的节点标识")
            layers[col].append(node)
            by_id[node.key] = node
    edges = []
    for i, link in enumerate(chart["links"]):
        start = by_id[link["source"]]
        end = by_id[link["target"]]
        value = Decimal(str(link["value"]))
        if start.column >= end.column or not value.is_finite() or value <= 0:
            raise ValueError("每条带须有正金额且从左侧节点流向右侧。")
        color = start.color if (end.kind == "expense_total" or
                                start.kind in ("segment", "addition", "loss", "adjustment")) else end.color
        opacity = {PRIMARY: 0.43, PROFIT: 0.58, COST: 0.40, LOSS: 0.72, NEUTRAL: 0.40}[color]
        previous = start
        for col in range(start.column + 1, end.column + 1):
            if col == end.column:
                target = end
            else:
                ratio = (col - start.column) / (end.column - start.column)
                order = (1 - ratio) * start.order + ratio * end.order
                target = Node(("pass", i, col), col, order, "", value, "pass", color)
                layers[col].append(target)
            edge = Edge(previous, target, value, color, opacity)
            previous.outgoing.append(edge)
            target.incoming.append(edge)
            edges.append(edge)
            previous = target
    for layer in layers:
        layer.sort(key=lambda node: node.order)
        for node in layer:
            node.weight = max(abs(node.value), sum(e.value for e in node.incoming),
                              sum(e.value for e in node.outgoing))
    return layers, edges


def arrange(layers, edges, precision=None):
    """Reserve a separate caption block for each node, including zero-value nodes."""
    peak = max((sum(n.weight for n in layer) for layer in layers), default=0) or Decimal(1)
    for edge in edges:
        edge.width = 285 * float(edge.value / peak)
    for layer in layers:
        for node in layer:
            node.height = 285 * float(node.weight / peak)
            if node.kind in ("pass", "junction"):
                continue
            # A source is read on its left, a sink on its right. Only through
            # nodes use the space above their bar.
            if node.incoming and node.outgoing:
                node.side = "above"
            elif node.outgoing or (node.column == 0 and not node.incoming):
                node.side = "left"
            else:
                node.side = "right"
            node.small = node.weight < peak * Decimal("0.035") and node.kind not in (
                "revenue", "net", "subtotal")
            value = (node.display_amount or amount_label(node.value, precision)).replace("-", "−")
            if node.kind == "addition" and node.value > 0:
                value = "+" + value
            limit = 208 if node.small else 194
            node.caption_rows = [[(s, False)] for s in wrap(node.label, limit, font(BODY_PT))]
            amount = (value, True)
            if node.small and node.caption_rows and row_width(node.caption_rows[-1] + [("  ", False), amount]) <= limit:
                node.caption_rows[-1].extend([("  ", False), amount])
            else:
                node.caption_rows.append([amount])
            node.caption_width = max(row_width(row) for row in node.caption_rows)
            node.caption_height = len(node.caption_rows) * BODY_LINE
    gap = 18
    heights = [sum(n.block_height for n in layer) + gap * max(0, len(layer)-1) for layer in layers]
    plot_height = math.ceil(max(425, *heights))
    for layer, height in zip(layers, heights):
        if len(layer) > 1:
            # Spread the shorter columns gently, preserving the accounting order.
            extra = min(58, (plot_height - height) / (len(layer) - 1))
        else:
            extra = 0
        y = (plot_height - height - extra * max(0, len(layer)-1)) / 2
        for node in layer:
            node.y = y
            y += node.block_height + gap + extra
    for layer in layers:
        for node in layer:
            cursor = node.center - sum(e.width for e in node.incoming) / 2
            for edge in sorted(node.incoming, key=lambda e: e.a.center):
                edge.right = cursor
                cursor += edge.width
            cursor = node.center - sum(e.width for e in node.outgoing) / 2
            for edge in sorted(node.outgoing, key=lambda e: e.b.center):
                edge.left = cursor
                cursor += edge.width
    return plot_height


def gutters(layer):
    # In a column's reserved label area the adjacent bands run horizontally
    # at their own nodes' heights. Labels cannot cross a sloping ribbon.
    left = right = 6
    for node in layer:
        if node.side == "left":
            left = max(left, node.caption_width + 13)
        elif node.side == "right":
            right = max(right, node.caption_width + 13)
        elif node.side == "above":
            left = max(left, node.caption_width / 2 + 4)
            right = max(right, node.caption_width / 2 + 4)
    return math.ceil(left), math.ceil(right)


def needs_label_clearance(edge, x0, x1, captions):
    # The plain ribbon is monotone on x and y. Its vertical range across
    # each caption is bounded by the two values at the caption's x limits.
    def top(x):
        t = (x-x0) / (x1-x0)
        return edge.left + (edge.right-edge.left)*t*t*(3-2*t)

    for left, upper, right, lower in captions:
        left, right = max(x0, left-3), min(x1, right+3)
        if left >= right:
            continue
        a, b = top(left), top(right)
        if min(a,b) < lower+3 and max(a,b)+edge.width > upper-3:
            return True
    return False


class Canvas:
    def __init__(self, width, height):
        self.image = Image.new("RGB", (width*SCALE, height*SCALE), "white")
        self.pen = ImageDraw.Draw(self.image)

    def rect(self, x0, y0, x1, y1, color):
        self.pen.rectangle((round(x0*SCALE),round(y0*SCALE),round(x1*SCALE),round(y1*SCALE)), fill=color)

    def text(self, x, y, lines, face, step, fill=TEXT):
        for line in lines:
            draw_mixed(self.pen, (round(x*SCALE),round(y*SCALE)), line, font=face, anchor="lt", fill=fill)
            y += step

    def body_row(self, x, y, runs, amount_color=TEXT):
        # Place regular Chinese labels and bold numbers on the same baseline.
        baseline = round(y*SCALE) - min(
            font(BODY_PT, bold).getbbox(text, anchor="ls")[1] for text, bold in runs if text.strip()
        )
        for text, bold in runs:
            face = font(BODY_PT, bold)
            draw_mixed(self.pen, (round(x*SCALE), baseline), text, font=face, anchor="ls",
                       fill=amount_color if bold else TEXT)
            x += text_width(text, face)

    def ribbon(self, x0, x1, y0, y1, width, color, opacity, straight_start, straight_end):
        # Cubic smoothstep moves both edges identically; vertical thickness is constant.
        steps = max(28, math.ceil((x1-x0)/3))
        top = [(x0*SCALE, y0*SCALE)]
        bottom = [(x0*SCALE, (y0+width)*SCALE)]
        for i in range(steps+1):
            t = i/steps
            curve_x = straight_start + (straight_end-straight_start)*t
            x = curve_x * SCALE
            y = (y0 + (y1-y0)*t*t*(3-2*t))*SCALE
            top.append((x,y))
            bottom.append((x,y+width*SCALE))
        top.append((x1*SCALE,y1*SCALE))
        bottom.append((x1*SCALE,(y1+width)*SCALE))
        ink = on_white(color, opacity)
        self.pen.polygon(top + bottom[::-1], fill=ink)


def render_chart(chart, output_path):
    """Write a high-resolution RGB PNG. All node values display their accounting sign."""
    target = Path(output_path)
    if target.exists():
        raise FileExistsError(f"图表文件已存在：{target}")
    layers, edges = graph(chart)
    if not any(layers):
        raise ValueError("没有可绘制的列或节点")
    plot_height = arrange(layers, edges, chart.get("display_decimals"))
    spans = [gutters(layer) for layer in layers]
    margin = 32
    minimum_gap = 95
    reserved = sum(left + right for left, right in spans)
    equation = equation_runs(chart.get("equation", ""))
    flow_minimum = reserved + minimum_gap*(len(layers)-1)
    width = math.ceil(max(1120, 2*margin + max(flow_minimum, row_width(equation))))
    flow_width = width - 2*margin
    gap = (flow_width - reserved) / max(1, len(layers)-1)
    x = margin if len(layers) > 1 else margin+(flow_width-reserved)/2
    xs = []
    for left, right in spans:
        x += left
        xs.append(x)
        x += right + gap
    title = f"{chart['company']} · 收入与经营利润"
    meta = f"{chart['period']}   ·   {chart['basis']}   ·   单位：{chart['unit']}"
    title_lines = wrap(title, width-2*margin, font(BODY_PT, True))
    meta_lines = wrap(meta, width-2*margin, font(BODY_PT))
    note_lines = []
    for note in chart.get("notes", []):
        note_lines.extend(wrap(note, width-2*margin, font(NOTE_PT)))
    meta_top = 20 + len(title_lines)*BODY_LINE + 4
    note_top = meta_top + len(meta_lines)*BODY_LINE
    plot_top = note_top + len(note_lines)*NOTE_LINE + 15
    source_lines = []
    footer_top = plot_top + plot_height + 15
    equation_height = BODY_LINE + 8 if equation else 0
    source_height = NOTE_LINE * len(source_lines)
    height = math.ceil(footer_top + equation_height + 12 + source_height + 12)
    canvas = Canvas(width,height)
    canvas.text(margin,20,title_lines,font(BODY_PT, True),BODY_LINE)
    canvas.text(margin,meta_top,meta_lines,font(BODY_PT),BODY_LINE,MUTED)
    canvas.text(margin,note_top,note_lines,font(NOTE_PT),NOTE_LINE,MUTED)
    bar_width = 7
    captions = [[n.caption_box(x) for n in layer if n.side] for x, layer in zip(xs, layers)]
    guarded = set()
    for edge in edges:
        col = edge.a.column
        if col not in guarded and needs_label_clearance(edge, xs[col], xs[col+1],
                                                         captions[col]+captions[col+1]):
            guarded.add(col)
    for edge in sorted(edges, key=lambda e: e.width, reverse=True):
        a, b = edge.a, edge.b
        start, end = xs[a.column], xs[b.column]
        straight_start, straight_end = start, end
        if a.column in guarded:
            straight_start += spans[a.column][1]
            straight_end -= spans[b.column][0]
        canvas.ribbon(start, end, plot_top+edge.left, plot_top+edge.right, edge.width,
                      edge.color, edge.opacity, straight_start, straight_end)
    for layer in layers:
        for node in layer:
            if node.kind in ("pass", "junction"):
                continue
            cx = xs[node.column]
            ybar = plot_top + node.bar_top
            canvas.rect(cx-bar_width/2,ybar,cx+bar_width/2,ybar+max(0.6,node.height),node.color)
            label_y = plot_top + node.caption_box(cx)[1]
            for row in node.caption_rows:
                w = row_width(row)
                if node.side == "right":
                    label_x = cx+12
                elif node.side == "left":
                    label_x = cx-12-w
                else:
                    label_x = cx-w/2
                canvas.body_row(label_x, label_y, row, node.color)
                label_y += BODY_LINE
    if equation or source_lines:
        canvas.rect(margin,footer_top,width-margin,footer_top+1,on_white(PRIMARY,0.24))
    y = footer_top + 12
    if equation:
        canvas.body_row(margin,y,equation)
        y += equation_height
    if source_lines:
        canvas.text(margin,y,["来源"],font(NOTE_PT,True),NOTE_LINE,DARK)
        canvas.text(margin+55,y,source_lines,font(NOTE_PT),NOTE_LINE,MUTED)
    # Publish only a complete file and never overwrite an existing figure.
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".png", delete=False) as f:
            tmp=Path(f.name)
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("yiso.sankey.body_px", str(round(BODY_PT * DPI / 72)))
        canvas.image.save(tmp, format="PNG", dpi=(DPI, DPI), pnginfo=metadata)
        if os.name=="nt":
            os.rename(tmp,target)
        else:
            os.link(tmp,target)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
