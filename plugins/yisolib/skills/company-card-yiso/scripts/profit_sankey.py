"""核验单季法定损益及分部收入勾稽，生成同页利润桑基图。"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from graphlib import TopologicalSorter
import json
from pathlib import Path
import re

from sankey_amounts import equation_labels


ZERO = Decimal(0)


def required_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} 需要非空文字")
    return value.strip()


def number(value, field):
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError(f"{field} 需要以同一货币单位给出金额；缺失值不能作为零")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"{field} 金额无效：{value}") from exc
    if not result.is_finite():
        raise ValueError(f"{field} 金额必须有限")
    return result


def array(value, field):
    if not isinstance(value, list):
        raise ValueError(f"{field} 需要数组")
    return value


def record(value, field):
    if not isinstance(value, dict):
        raise ValueError(f"{field} 需要对象")
    return value


def read_item(raw, sources):
    record(raw, "报表科目")
    label = required_text(raw.get("label"), "科目名称")
    source = required_text(raw.get("source"), f"{label} 来源")
    if source not in sources:
        raise ValueError(f"{label} 的来源标识未列入 sources：{source}")
    return {"label": label, "value": number(raw.get("amount"), label), "source": source}


def read_items(raw, sources, field):
    rows = [read_item(x, sources) for x in array(raw, field)]
    labels = [x["label"].casefold() for x in rows]
    if len(labels) != len(set(labels)):
        raise ValueError(f"{field} 内含重名科目，请对齐范围并防止重复计入")
    return rows


def display(value):
    return format(value, ",f")


def rounding_entry(group, values, target, sources, where):
    difference = target - sum(values, ZERO)
    declaration = group.get("rounding")
    if declaration is not None:
        record(declaration, f"{where}.rounding")
        unit = number(declaration.get("unit"), f"{where} 原始披露取整步长")
        if unit <= 0 or unit.normalize().as_tuple().digits != (1,):
            raise ValueError(f"{where} 原始披露取整步长须为 10 的整数次幂")
        source = required_text(declaration.get("source"), f"{where} 尾差出处")
        if source not in sources:
            raise ValueError(f"{where} 尾差出处未列入 sources")
        if any(x % unit for x in [*values, target]):
            raise ValueError(f"{where} 原值精度与声明的取整步长不符")
    if difference == 0:
        return None
    # Each separately rounded operand and the independently rounded result
    # can be at most half a published unit from its unrounded value.
    if declaration is None or abs(difference) > unit * (len(values) + 1) / 2:
        raise ValueError(f"{where} 无法勾稽，差额 {display(difference)}；核对原报表、正负号与单位")
    return {"label": "披露取整尾差", "value": difference, "source": source}


class Flow:
    def __init__(self):
        self.columns = [[]]
        self.links = []
        self.count = 0

    def node(self, col, item, kind):
        while col >= len(self.columns):
            self.columns.append([])
        self.count += 1
        node = {"id": f"n{self.count}", "label": item["label"],
                "value": item["value"], "kind": kind}
        self.columns[col].append(node)
        return node

    def link(self, start, end, value):
        self.links.append({"source": start["id"], "target": end["id"], "value": value})

    def bridge(self, col, prior_node, changes, result, kind, *, operating_expenses=False):
        # prior + signed changes = result. Move every negative term to the
        # other side, so both sides consist entirely of positive ribbon widths.
        incoming, outgoing = [], []
        if prior_node and prior_node["value"]:
            (incoming if prior_node["value"] > 0 else outgoing).append(prior_node)

        loss = result["value"] < 0
        result_node = self.node(col if loss else col + 1, result, "loss" if loss else kind)
        if result["value"]:
            (incoming if loss else outgoing).append(result_node)
        for item, role in changes:
            source = item["value"] > 0 or (item["value"] == 0 and role == "segment")
            node = self.node(col if source else col + 1, item, role)
            if node["value"]:
                (incoming if source else outgoing).append(node)

        total = sum((abs(n["value"]) for n in incoming), ZERO)
        if total != sum((abs(n["value"]) for n in outgoing), ZERO):
            raise ValueError(f"{result['label']} 的入流和出流不守恒")

        # Avoid attributing individual expense lines to specific revenue sources.
        # Where all deductions are operating expenses, expose their actual total.
        if len(incoming) > 1 and len(outgoing) > 1:
            if operating_expenses:
                pool = self.node(col + 1, {"label": "营业费用", "value": total}, "expense_total")
            else:
                pool = self.node(col + 1, {"label": "", "value": total}, "junction")
            for n in incoming:
                self.link(n, pool, abs(n["value"]))
            for n in outgoing:
                self.link(pool, n, abs(n["value"]))
        elif len(incoming) == 1:
            for n in outgoing:
                self.link(incoming[0], n, abs(n["value"]))
        elif len(outgoing) == 1:
            for n in incoming:
                self.link(n, outgoing[0], abs(n["value"]))
        return col + 1, result_node

    def ordered_columns(self):
        # Consecutive negative subtotals point back through the loss chain.
        # Lay the resulting DAG out by flow direction, retaining the input's
        # accounting order within each column and zero-value rows as labels.
        nodes = [node for layer in self.columns for node in layer]
        parents = {n["id"]: [] for n in nodes}
        children = {n["id"]: [] for n in nodes}
        for edge in self.links:
            parents[edge["target"]].append(edge["source"])
            children[edge["source"]].append(edge["target"])
        ranks = {}
        for key in TopologicalSorter(parents).static_order():
            ranks[key] = max((ranks[parent] + 1 for parent in parents[key]), default=0)
        # Place a new source next to its first use (e.g. the operating loss
        # beside gross profit), rather than next to the initial revenue sources.
        for n in nodes:
            key = n["id"]
            if not parents[key] and children[key]:
                ranks[key] = min(ranks[child] for child in children[key]) - 1
        layers = defaultdict(list)
        for original_col, layer in enumerate(self.columns):
            for n in layer:
                key = n["id"]
                col = ranks[key] if parents[key] or children[key] else original_col
                layers[col].append(n)
        return [layers[col] for col in sorted(layers)]


@dataclass
class Stage:
    result: dict
    items: list
    rounding: dict | None
    role: str


def subtotal_role(stage, label):
    """Only recognise a whole statutory subtotal name, never a segment or adjusted variant."""
    explicit = stage.get("role")
    if explicit is not None:
        if explicit not in ("operating", "pretax") or stage.get("type") != "subtotal":
            raise ValueError(f"{label} 的 role 应标在对应经营或税前小计上")
        if re.search(r"non[\s-]*(?:gaap|ifrs)|adjusted|EBITDA|[经調调]整", label, re.I):
            raise ValueError(f"{label} 为调整口径，请选择法定小计")
        return explicit
    if stage.get("type") != "subtotal":
        return ""
    name = re.sub(r"[\s（）()/／\-]+", "", label.casefold())
    name = re.sub(r"^(?:ifrs|usgaap|gaap)|(?:ifrs|usgaap|gaap)$", "", name)
    if re.fullmatch(r"(?:营业|经营|營業|經營)(?:利润|利潤|盈利|溢利|亏损|虧損)(?:亏损|虧損)?|"
                    r"operating(?:income|earnings|profit|loss)(?:loss|income|profit)?|"
                    r"(?:income|profit|loss)(?:loss|income|profit)?fromoperations", name):
        return "operating"
    if re.fullmatch(r"(?:税前|稅前|除税前|除稅前)(?:利润|利潤|盈利|溢利|亏损|虧損)|利润总额|利潤總額|"
                    r"(?:income|profit|loss)(?:loss)?before(?:income)?tax(?:es|ation)?|pretax(?:income|profit|loss)", name):
        return "pretax"
    if name in ("毛利", "毛利润", "毛利潤", "毛亏损", "毛虧損", "grossprofit", "grossloss"):
        return "gross"
    return ""


def net_label(label, scope):
    minority = (r"(?:少[数數]股[东東]|非控股(?:股[东東]|[权權]益)|非控制(?:性)?[权權]益|"
                r"non[ -]?controlling (?:interests?|shareholders?)|minority (?:interests?|shareholders?)|NCI\b)")
    if re.search(r"(?:^|[归歸][属屬][于於]?|attributable to (?:the )?)" + minority, label, re.I):
        raise ValueError(f"末项 {label} 仅为少数股东归属份额，请核对归母或合并净利润")
    parent = re.search(r"归母|歸母|[归歸][属屬].*母公司|本公司.*[应應]占|"
                       r"attributable to.*(?:parent|shareholders|owners|equity holders)", label, re.I)
    consolidated = re.search(r"合并|合併|consolidated", label, re.I)
    if (scope == "consolidated" and parent) or (scope == "parent" and consolidated and not parent):
        raise ValueError(f"末项 {label} 与 net_scope 不一致，请核对权益归属")
    if scope == "parent":
        return label if parent else f"{label}（归属母公司）"
    return label if consolidated else f"{label}（合并）"


def reconciliation(first, remaining, operating, precision=None):
    """Flatten subsequent validated stages; each change appears exactly once."""
    terms = []
    pretax = next((i for i, stage in enumerate(remaining) if stage.role == "pretax"), -1)
    if operating and pretax >= 0:
        before_tax = remaining[:pretax + 1]
        items = [item for stage in before_tax for item in stage.items]
        if len(items) > 1:
            value = sum((item["value"] for item in items), ZERO)
            label = "经营利润以外的净收益" if value >= 0 else "经营利润以外的净损失"
            terms.append({"label": label, "value": value})
        else:
            terms.extend(items)
        terms.extend(stage.rounding for stage in before_tax if stage.rounding)
        remaining_stages = remaining[pretax + 1:]
    else:
        remaining_stages = remaining
    for stage in remaining_stages:
        terms.extend(stage.items)
        if stage.rounding:
            terms.append(stage.rounding)
    end = remaining[-1].result
    labels, equals = equation_labels([first["value"], *[t["value"] for t in terms], end["value"]], precision)
    pieces = ["上图结果" if first["value"] < 0 else f"{first['label']} {labels[0]}"]
    for term, label in zip(terms, labels[1:-1]):
        sign = "＋" if term["value"] >= 0 else "−"
        pieces.append(f"{sign} {term['label']} {label.lstrip('-')}")
    pieces.append(f"{equals} {end['label']} {labels[-1]}")
    return "  ".join(" ".join(piece.split()) for piece in pieces), labels[0]


def build_chart(data):
    record(data, "输入")
    chart = {k: required_text(data.get(k), k) for k in ("company", "period", "unit", "basis")}
    precision = data.get("display_decimals")
    if precision not in (None, "source") and (type(precision) is not int or precision < 0):
        raise ValueError("display_decimals 需为非负整数或 source")
    chart["display_decimals"] = precision
    start = date.fromisoformat(required_text(data.get("period_start"), "period_start"))
    end = date.fromisoformat(required_text(data.get("period_end"), "period_end"))
    if not 0 < (end - start).days + 1 <= 120:
        raise ValueError("需要实际单季（含已披露的短过渡季）起止日期")
    caption = chart["period"]
    if not re.search(r"Q\s*[1-4]|[1-4]\s*Q|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s*Q\s*\d{2}|\bquarter\b", caption, re.I):
        raise ValueError("period 需要已核实的英文实际季度，如 Q1 FY2026、1Q26 或 DecQ25")
    if re.search(r"\dE\b|\b(?:forecast|estimate)\b", caption, re.I):
        raise ValueError("桑基图需使用已公布的单季实际，不能用预测期间")
    if re.search(r"non[\s-]*(?:gaap|ifrs)|adjusted|调整后|经调整", chart["basis"], re.I):
        raise ValueError("请使用法定合并报表口径，调整后业绩可以另行说明")
    source_map = record(data.get("sources"), "sources")
    if not source_map:
        raise ValueError("需要可核实的来源标识和出处")
    sources = {required_text(k, "来源标识"): required_text(v, "来源题名及定位")
               for k, v in source_map.items()}
    chart.update(period_start=start.isoformat(), period_end=end.isoformat())
    notes = [required_text(v, "notes") for v in array(data.get("notes", []), "notes")]
    if data.get("net_scope") not in ("consolidated", "parent"):
        raise ValueError("net_scope 需指定 consolidated 或 parent")
    revenue = read_item(data.get("revenue"), sources)
    flow = Flow()
    col = 0
    prev_node = None
    segments = data.get("segments")
    if segments is None:
        prev_node = flow.node(0, revenue, "revenue")
    else:
        record(segments, "segments")
        basis, coverage = segments.get("basis"), segments.get("coverage")
        if basis not in ("external", "before_eliminations") or coverage not in ("complete", "partial"):
            raise ValueError("segments 需声明 basis 和 coverage")
        rows = read_items(segments.get("rows"), sources, "segments.rows")
        if not rows:
            raise ValueError("没有可比的分业务收入行，请省略 segments 并说明披露情况")
        adj = read_items(segments.get("adjustments", []), sources, "segments.adjustments")
        values = [r["value"] for r in rows + adj]
        if coverage == "partial":
            if "rounding" in segments:
                raise ValueError("部分分业务覆盖时不可同时将合并差额归类为取整尾差")
            if basis != "external":
                raise ValueError("抵销前分部未齐时，不能用合并收入倒算未拆业务")
            remark = required_text(segments.get("note"), "部分拆分的可比范围说明")
            gap = revenue["value"] - sum(values, ZERO)
            if gap < 0:
                raise ValueError("已列可比外部收入超过合并数，请复核范围")
            if gap:
                adj.append({"label":"未分拆外部收入（合并差额）", "value":gap,
                            "source":revenue["source"]})
            notes.append("分部仅部分拆分。" + remark)
        else:
            tail = rounding_entry(segments, values, revenue["value"], sources, "分部收入")
            if tail:
                adj.append(tail)
                notes.append(f"分部披露取整尾差 {display(tail['value'])}。")
        if basis == "before_eliminations":
            notes.append("分部采用抵销前口径；抵销及调节项目按原表列示。" if adj else "已列分部采用抵销前口径，金额合计与本季合并收入相同。")
        col, prev_node = flow.bridge(0, None,
            [(r,"segment") for r in rows] + [(r,"adjustment") for r in adj], revenue, "revenue")

    metrics = array(data.get("segment_metrics", []), "segment_metrics")
    for m in metrics:
        r = read_item(m, sources)
        business = required_text(m.get("segment"), "segment_metrics.segment")
        unit = required_text(m.get("unit", chart["unit"]), "segment_metrics.unit")
        notes.append(f"{business}｜{r['label']} {display(r['value'])} {unit}")
    if data.get("segment_note") is not None:
        notes.append(required_text(data["segment_note"], "segment_note"))
    elif not segments:
        notes.append("图从合并收入起算；输入资料未提供可比的分业务收入拆分。")

    stages = array(data.get("stages"), "stages")
    if not stages:
        raise ValueError("至少需要从收入到法定净利润的一步对账")
    prior = revenue
    verified = []
    for i, stage in enumerate(stages):
        record(stage, f"stages[{i}]")
        result = read_item(stage.get("result"), sources)
        items = read_items(stage.get("changes"), sources, f"stages[{i}].changes")
        terminal = i == len(stages)-1
        if terminal:
            result["label"] = net_label(result["label"], data["net_scope"])
        if stage.get("type") != ("net" if terminal else "subtotal"):
            raise ValueError(f"{result['label']} 的阶段类型不符：末项必须是 net，之前均为 subtotal")
        vals = [prior["value"], *[item["value"] for item in items]]
        tail = rounding_entry(stage, vals, result["value"], sources, result["label"])
        if tail:
            notes.append(f"{result['label']}披露取整尾差 {display(tail['value'])}。")
        verified.append(Stage(result, items, tail, subtotal_role(stage, result["label"])))
        prior = result

    operating = [i for i, stage in enumerate(verified) if stage.role == "operating"]
    if len(operating) > 1:
        raise ValueError("请只保留一个合并法定经营利润小计")
    if operating:
        cut = operating[0]
        if any(s.role == "pretax" for s in verified[:cut]):
            raise ValueError("税前利润出现在经营利润之前，请核对阶段顺序")
    else:
        cut = next((i for i, stage in enumerate(verified) if stage.role == "gross"), -1)
        fallback = revenue if cut < 0 else verified[cut].result
        notes.append(f"资料未单列可确认的法定经营利润，主图止于{fallback['label']}。")

    prior = revenue
    for i, stage in enumerate(verified[:cut+1]):
        changes = [(r, "addition" if r["value"] > 0 else "expense") for r in stage.items]
        if stage.rounding:
            changes.append((stage.rounding, "adjustment"))
        kind = "net" if i == cut else "subtotal"
        operating_expenses = (stage.role == "operating" and i > 0 and verified[i-1].role == "gross"
                              and prior["value"] >= 0 and stage.result["value"] < 0 and not stage.rounding
                              and all(item["value"] <= 0 for item, _ in changes))
        col, prev_node = flow.bridge(col, prev_node, changes, stage.result, kind,
                                     operating_expenses=operating_expenses)
        if operating_expenses:
            notes.append("深红色流带表示营业费用超过毛利的部分。")
        prior = stage.result
    if data["net_scope"] == "consolidated":
        notes.append("算式止于合并净利润，归母口径未取得。")
    equation, opening_label = reconciliation(prior, verified[cut+1:], bool(operating), precision)
    if prior["value"] < 0:
        prev_node["display_amount"] = opening_label
    chart.update(columns=flow.ordered_columns(), links=flow.links, notes=notes,
                 sources=[],  # Evidence stays in the input after validation.
                 result={"label": prior["label"], "value": prior["value"]},
                 equation=equation)
    return chart


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="UTF-8 JSON 财报底稿")
    parser.add_argument("output", type=Path, help="新的 PNG 路径")
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".png" or args.output.exists():
            raise ValueError("请给出尚未占用的 .png 输出路径")
        data = json.loads(args.input.read_text(encoding="utf-8-sig"), parse_float=Decimal)
        chart = build_chart(data)
        from draw_profit_sankey import render_chart
        render_chart(chart, args.output)
    except (ValueError, OSError, InvalidOperation) as exc:
        parser.exit(2, f"季度利润桑基图未生成：{exc}\n")


if __name__ == "__main__":
    main()
