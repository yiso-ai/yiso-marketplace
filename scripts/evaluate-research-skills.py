"""Evaluate the research skills locally, using synthetic inputs and no services.

Requires Python 3.10+ and Pillow. The optional client renderers use only fonts
selected in the user's environment. --fonts selects four local files through
the same environment variables used by the renderers; no font family is required.
The report records the actual family/style names for visual review.

Example:
  python -B scripts/evaluate-research-skills.py --output /new/evaluation-directory

The output directory must not exist. Reports and PNGs belong outside the repo.
This checks local scripts, not routing by an AI client, authentication, live
materials, server policy enforcement, or an end-to-end installed plugin session.
"""
import argparse
import ast
from copy import deepcopy
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True


ENTRYPOINTS = {"fact-lookup-yiso", "company-initial-research-yiso", "event-impact-yiso"}
DRAWING = {"sellside-yiso", "company-card-yiso"}
FIXTURES = Path(__file__).with_name("fixtures") / "research-skills"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def rejected(callback, error=ValueError):
    try:
        callback()
    except error:
        return
    raise AssertionError("Invalid input was accepted")


def read_fixture(name):
    return json.loads((FIXTURES / (name + ".json")).read_text(encoding="utf-8"))


def package_check(skills):
    manifest = json.loads(Path(__file__).with_name("research-skills-files.json").read_text(encoding="utf-8"))
    expected = manifest["files"]
    require({Path(key).parts[0] for key in expected} == ENTRYPOINTS | DRAWING, "Wrong public skill set")
    found = set()
    for name in ENTRYPOINTS | DRAWING:
        require((skills / name / "SKILL.md").is_file(), "Missing skill " + name)
        for file in (skills / name).rglob("*"):
            require(not file.is_symlink(), "A public package entry is a symbolic link")
            if file.is_file():
                rel = file.relative_to(skills).as_posix()
                require(rel in expected, "Unexpected public skill file")
                require(hashlib.sha256(file.read_bytes()).hexdigest() == expected[rel], "Public skill digest mismatch")
                found.add(rel)
    require(found == set(expected), "Missing public skill files")
    python_files = list(skills.glob("*-yiso/scripts/*.py"))
    for file in python_files:
        ast.parse(file.read_text(encoding="utf-8"))
    for name in ENTRYPOINTS | DRAWING:
        for file in (skills / name).rglob("*.json"):
            json.loads(file.read_text(encoding="utf-8"))
        for file in (skills / name).rglob("*.md"):
            for link in re.findall(r"\]\(([^)]+)\)", file.read_text(encoding="utf-8")):
                if "://" not in link and not link.startswith("#"):
                    require((file.parent / link.split("#")[0]).exists(), "Broken local skill reference")
    return {"version": manifest["version"], "skills": 5, "public_files": len(found),
            "python_scripts": len(python_files)}


def load_modules(skills):
    for name in ("sellside-yiso", "company-card-yiso", "company-initial-research-yiso"):
        sys.path.insert(0, str(skills / name / "scripts"))
    names = ("yiso_typography", "forecast_table", "compact_tp", "profit_sankey",
             "draw_profit_sankey", "prepare_financial_snapshot", "render_snapshot", "compose_card")
    return {name: importlib.import_module(name) for name in names}


FONT_ENV = tuple('YISO_' + role + suffix
                 for role in ('CJK', 'LATIN', 'YAHEI', 'ARIAL')
                 for suffix in ('_FONT', '_BOLD_FONT'))


def setup_fonts(modules, fonts):
    from PIL import ImageFont
    typography = modules["yiso_typography"]
    if fonts:
        keys = ('YISO_CJK_FONT', 'YISO_CJK_BOLD_FONT', 'YISO_LATIN_FONT', 'YISO_LATIN_BOLD_FONT')
        os.environ.update(zip(keys, (str(path.expanduser().resolve(strict=True)) for path in fonts)))
    families = {}
    for bold in (False, True):
        latin, cjk = typography.font_files(bold)
        for name, file in (("latin", latin), ("cjk", cjk)):
            face = ImageFont.truetype(file, 16)
            families[name + ("_bold" if bold else "")] = list(face.getname())
    return {"mode": "user_selected_local_fonts", "actual_faces": families,
            "provider_fonts_required": False, "visual_readability_review": "required"}


def font_selection_checks(modules):
    typography = modules["yiso_typography"]
    regular, bold = typography.font_files(), typography.font_files(True)
    selected = {'YISO_LATIN_FONT': regular[0], 'YISO_CJK_FONT': regular[1],
                'YISO_LATIN_BOLD_FONT': bold[0], 'YISO_CJK_BOLD_FONT': bold[1]}
    previous = {key: os.environ[key] for key in FONT_ENV if key in os.environ}
    try:
        for key in FONT_ENV:
            os.environ.pop(key, None)
        rejected(typography.font_files, OSError)
        legacy = {key.replace('LATIN', 'ARIAL').replace('CJK', 'YAHEI'): value
                  for key, value in selected.items()}
        os.environ.update(legacy)
        require(typography.font_files() == regular, "Legacy font path compatibility changed")
        require(typography.font_files(True) == bold, "Legacy bold font path compatibility changed")
        os.environ.update({key: '/missing-client-font.ttf' for key in legacy})
        os.environ.update(selected)
        require(typography.font_files() == regular, "Generic font selection must override legacy settings")
        require(typography.font_files(True) == bold, "Generic bold font selection must override legacy settings")
        os.environ['YISO_CJK_FONT'] = '/missing-client-font.ttf'
        rejected(typography.font_files, OSError)
        require(typography.font_files(cjk_path=regular[1], latin_path=regular[0]) == regular,
                "Explicit client paths must override environment settings")
        os.environ.update(selected)
        os.environ.pop('YISO_CJK_BOLD_FONT')
        os.environ.pop('YISO_YAHEI_BOLD_FONT')
        rejected(lambda: typography.font_files(True), OSError)
        return {"unconfigured_rejected": True, "invalid_selection_rejected": True,
                "legacy_paths_supported": True, "generic_settings_take_priority": True,
                "explicit_paths_take_priority": True, "bold_selection_required": True}
    finally:
        for key in FONT_ENV:
            os.environ.pop(key, None)
        os.environ.update(previous)


def image_check(file, expected_width=None, dpi=None):
    from PIL import Image, ImageChops
    with Image.open(file) as source:
        require(source.format == "PNG", "Expected a PNG")
        require(source.mode == "RGB", "Expected RGB pixels")
        require(source.width > 100 and source.height > 100, "Image is unexpectedly small")
        if expected_width:
            require(source.width == expected_width, "Unexpected PNG width")
        if dpi:
            actual = source.info.get("dpi", (0, 0))
            require(all(abs(value - dpi) < 0.1 for value in actual), "Unexpected PNG DPI")
        require(ImageChops.difference(source, Image.new("RGB", source.size, "white")).getbbox(),
                "Image is blank")
        preview = source.copy()
        preview.thumbnail((960, 12000), Image.Resampling.LANCZOS)
        preview.save(file.with_name(file.stem + "-preview.png"))
        return {"width": source.width, "height": source.height}


def figure_positions(card_file, figure_files):
    """Locate exact rendered chart pixels, catching reorderings and duplicates."""
    from PIL import Image, ImageChops
    result = {}
    with Image.open(card_file) as source:
        card = source.convert("RGB")
    for name, file in figure_files.items():
        with Image.open(file) as source:
            figure = source.convert("RGB")
        width = min(card.width - 144, figure.width)
        height = max(1, round(figure.height * width / figure.width))
        if figure.size != (width, height):
            figure = figure.resize((width, height), Image.Resampling.LANCZOS)
        x = (card.width - width) // 2
        candidates = range(0, height, max(1, height // 48))
        # A row with varied glyph/line pixels is a more selective anchor than a
        # solid title/header fill, avoiding an expensive full crop at every y.
        anchor = max(candidates, key=lambda y: len(set(figure.crop((0, y, width, y + 1)).tobytes())))
        signature = figure.crop((0, anchor, width, anchor + 1)).tobytes()
        matches = []
        for y in range(anchor, card.height - height + anchor + 1):
            if card.crop((x, y, x + width, y + 1)).tobytes() != signature:
                continue
            top = y - anchor
            crop = card.crop((x, top, x + width, top + height))
            if ImageChops.difference(crop, figure).getbbox() is None:
                matches.append(top)
        require(len(matches) == 1, name + " must appear exactly once in the card")
        result[name] = {"top": matches[0], "height": height}
    require(result["sellside"]["top"] + result["sellside"]["height"] <= result["sankey"]["top"],
            "Sell-side chart must precede the Sankey chart")
    require(result["sankey"]["top"] + result["sankey"]["height"] <= result["snapshot"]["top"],
            "Sankey chart must precede the financial snapshot")
    return result


def evaluate(skills, output, fonts):
    report = {"scope": "offline synthetic data and local rendering only", "checks": [],
              "ai_client_acceptance": "not tested", "live_service_acceptance": "not tested"}
    def check(name, callback):
        try:
            value = callback()
            report["checks"].append({"name": name, "status": "passed", "details": value})
            return True
        except Exception as exc:
            report["checks"].append({"name": name, "status": "failed",
                                     "error": type(exc).__name__, "message": str(exc)})
            return False
    if not check("package_files_and_references", lambda: package_check(skills)):
        return report
    modules = {}
    if not check("script_imports", lambda: modules.update(load_modules(skills))):
        return report
    forecast = modules["forecast_table"]
    compact = modules["compact_tp"]
    snapshot_module = modules["prepare_financial_snapshot"]
    sankey = modules["profit_sankey"]
    pe, ps = read_fixture("forecast-pe"), read_fixture("forecast-ps")
    snapshot, quarter = read_fixture("snapshot"), read_fixture("profit-quarter")
    def forecast_values():
        tables = [compact.prepare_table(forecast.prepare_comparison(spec)) for spec in (pe, ps)]
        require(all(len(headers) == 7 and len(rows) == 3 for _, headers, rows in tables), "Wrong table coverage")
        require(tables[0][2][0][5] == "78x" and tables[1][2][0][5] == "9x", "Valuation arithmetic changed")
        row = tables[0][2][2]
        require(row[1] == "$0.00→-$0.20", "Real zero or negative EPS lost")
        require(row[2] == "$5.20→—" and row[5] == "—", "Missing side or invalid P/E was filled")
        return {"tables": 2, "institutions_per_table": 3, "columns": 7}
    check("forecast_values_zero_missing_and_negative", forecast_values)
    empty = deepcopy(pe)
    empty["rows"] = []
    def no_forecast():
        file = output / "no-forecast.png"
        value = forecast.render_comparison(empty, file)
        require(value["status"] == "no_verified_data" and not file.exists(), "Empty coverage created an image")
    check("no_forecast_does_not_fabricate_an_image", no_forecast)
    def snapshot_values():
        spec = deepcopy(snapshot)
        spec["metrics"].update(gross_margin=[0, None], net_income=[-7, None])
        result = snapshot_module.prepare_snapshot(spec)
        rows = {row["id"]: row for row in result["rows"] if "id" in row}
        require(rows["fcf"]["values"] == [70, 22], "FCF must equal OCF plus signed CapEx")
        require(rows["gross_margin"]["values"] == [0, None], "Zero and missing metric values merged")
        require(rows["net_income"]["values"] == [-7, None], "Negative income lost")
        return {"periods": len(result["periods"]), "rows": len(result["rows"])}
    check("snapshot_cashflow_zero_missing_and_loss", snapshot_values)
    for name, mutate in (
        ("positive_cash_capex", lambda spec: spec["metrics"].update(total_capex=[20, 8])),
        ("inconsistent_fcf", lambda spec: spec["metrics"].update(fcf=[1, 2])),
        ("duplicate_period", lambda spec: spec["periods"].append(deepcopy(spec["periods"][0]))),
        ("nonfinite_metric", lambda spec: spec["metrics"].update(revenue=[float("inf"), 120])),
    ):
        spec = deepcopy(snapshot)
        mutate(spec)
        check("snapshot_rejects_" + name, lambda spec=spec: rejected(lambda: snapshot_module.prepare_snapshot(spec)))
    def quarter_values():
        value = sankey.build_chart(quarter)
        require(value["result"]["value"] == 20 and "16" in value["equation"], "Quarter reconciliation changed")
        require(all(link["value"] > 0 for link in value["links"]), "Sankey links require positive widths")
        return {"columns": len(value["columns"]), "links": len(value["links"])}
    check("quarter_reconciliation", quarter_values)
    loss = deepcopy(quarter)
    loss["stages"][1]["changes"][0]["amount"] = -40
    loss["stages"][1]["changes"][1]["amount"] = -27
    for index, value in ((1, -7), (2, -5), (3, -4), (4, -5)):
        loss["stages"][index]["result"]["amount"] = value
    loss["stages"][3]["changes"][0]["amount"] = 1
    def loss_values():
        value = sankey.build_chart(loss)
        require(value["result"]["value"] == -7, "Operating loss sign was lost")
        require(all(link["value"] > 0 for link in value["links"]), "Loss flows have invalid widths")
        return {"operating_loss": -7}
    check("quarter_operating_loss", loss_values)
    zero = deepcopy(quarter)
    zero["segments"]["rows"][0]["amount"] = 120
    zero["segments"]["rows"][1]["amount"] = 0
    check("quarter_zero_segment", lambda: sankey.build_chart(zero) and None)
    partial = deepcopy(quarter)
    del partial["segments"]
    partial["segment_metrics"] = []
    check("quarter_missing_segments", lambda: sankey.build_chart(partial) and None)
    invalid = deepcopy(quarter)
    invalid["stages"][0]["result"]["amount"] = 61
    check("quarter_rejects_unbalanced_figures", lambda: rejected(lambda: sankey.build_chart(invalid)))
    invalid_period = deepcopy(quarter)
    invalid_period["period_start"] = "2025-01-01"
    check("quarter_rejects_annual_input", lambda: rejected(lambda: sankey.build_chart(invalid_period)))
    card = read_fixture("company-card")
    card_forecast = read_fixture("card-forecast")
    card_quarter = read_fixture("card-profit-quarter")
    card_snapshot = read_fixture("card-snapshot")
    def shared_card_context():
        context = card["context"]
        subject = context["subject"]
        require(card_forecast["ticker"] == card_snapshot["ticker"] == card_quarter["company"] == subject,
                "Company-card figures use different subjects")
        require(card["title"].startswith(subject), "Card title has a different subject")
        require(card_forecast["as_of"] == card_snapshot["asOf"] == card_quarter["as_of"] == context["as_of"],
                "Company-card research cutoffs differ")
        require(card_forecast["eps_ccy"] == card_forecast["tp_currency"] == card_snapshot["currency"]
                == card_quarter["currency"] == context["currency"], "Company-card currencies differ")
        require(card_snapshot["unit"] == card_quarter["unit"] == context["amount_unit"],
                "Company-card financial units differ")
        require(card_forecast["current_fy"] == context["current_fy"]
                and card_forecast["fiscal_year_end"] == context["fiscal_year_end"], "Company fiscal calendars differ")
        require(compact.fiscal_years(card_forecast)[0] == (2027, 2028), "Wrong forward fiscal years")
        require(card_quarter["period"] == context["latest_actual_period"]
                and card_quarter["period_start"] == context["period_start"]
                and card_quarter["period_end"] == context["period_end"], "Quarter identity differs")
        periods = card_snapshot["periods"]
        index = next(i for i, period in enumerate(periods) if period["label"] == context["latest_actual_period"])
        require(periods[index]["start"] == context["period_start"] and periods[index]["end"] == context["period_end"]
                and periods[index]["status"] == "actual", "Snapshot quarter identity differs")
        metrics = card_snapshot["metrics"]
        require(metrics["revenue"][index] == card_quarter["revenue"]["amount"] == 120, "Quarter revenue differs")
        require(metrics["operating_income"][index] == sankey.build_chart(card_quarter)["result"]["value"] == 20,
                "Quarter operating income differs")
        require(metrics["net_income"][index] == card_quarter["stages"][-1]["result"]["amount"] == 16,
                "Quarter parent net income differs")
        require(metrics["consolidated_net_income"][index] - metrics["noncontrolling_income"][index]
                == metrics["net_income"][index], "Snapshot ownership reconciliation differs")
        text = json.dumps(card["sections"], ensure_ascii=False)
        require(all(value in text for value in (subject, context["as_of"], context["latest_actual_period"], "FY2027E", "FY2028E")),
                "Card narrative does not declare the shared company and periods")
        return context
    check("company_card_shared_subject_period_currency_and_cutoff", shared_card_context)
    fonts_ready = check("font_environment", lambda: report.update(fonts=setup_fonts(modules, fonts)))
    if not fonts_ready:
        return report
    check("user_font_selection_boundaries", lambda: font_selection_checks(modules))
    figures = {"sellside": output / "forecast-pe.png", "sankey": output / "profit-quarter.png",
               "snapshot": output / "snapshot.png"}
    def render_forecast():
        forecast.render_comparison(pe, figures["sellside"])
        return image_check(figures["sellside"], 2738, 300)
    def render_ps():
        file = output / "forecast-ps.png"
        forecast.render_comparison(ps, file)
        return image_check(file, 2738, 300)
    def render_sankey(spec, file):
        modules["draw_profit_sankey"].render_chart(sankey.build_chart(spec), file)
        return image_check(file, dpi=240)
    def render_snapshot():
        modules["render_snapshot"].render(snapshot, figures["snapshot"])
        return image_check(figures["snapshot"], dpi=260)
    check("forecast_pe_png", render_forecast)
    check("forecast_ps_png", render_ps)
    check("quarter_png", lambda: render_sankey(quarter, figures["sankey"]))
    check("quarter_loss_png", lambda: render_sankey(loss, output / "profit-loss.png"))
    check("snapshot_png", render_snapshot)
    card_figures = {key: output / value for key, value in card["figures"].items()}
    def card_forecast_png():
        forecast.render_comparison(card_forecast, card_figures["sellside"])
        return image_check(card_figures["sellside"], 2738, 300)
    def card_snapshot_png():
        modules["render_snapshot"].render(card_snapshot, card_figures["snapshot"])
        return image_check(card_figures["snapshot"], dpi=260)
    check("company_card_forecast_png", card_forecast_png)
    check("company_card_quarter_png", lambda: render_sankey(card_quarter, card_figures["sankey"]))
    check("company_card_snapshot_png", card_snapshot_png)
    composer = modules["compose_card"]
    def compose_card():
        file = output / "company-card.png"
        composer.compose(card, output, file)
        return {**image_check(file, 2600, 300), "figures": figure_positions(file, card_figures)}
    check("company_card_png_order_and_no_duplicate_figures", compose_card)
    duplicate = deepcopy(card)
    duplicate["figures"]["snapshot"] = duplicate["figures"]["sankey"]
    check("card_rejects_duplicate_figure", lambda: rejected(lambda: composer.compose(duplicate, output, output / "invalid-duplicate.png")))
    no_anchor = deepcopy(card)
    for section in no_anchor["sections"]:
        section.pop("after", None)
    check("card_rejects_missing_sellside_anchor", lambda: rejected(lambda: composer.compose(no_anchor, output, output / "invalid-anchor.png")))
    def no_charts():
        spec = deepcopy(card)
        spec["figures"] = {key: None for key in spec["figures"]}
        file = output / "company-card-partial.png"
        composer.compose(spec, output, file)
        return image_check(file, 2600, 300)
    check("card_with_unavailable_figures", no_charts)
    check("card_refuses_overwrite", lambda: rejected(lambda: composer.compose(card, output, output / "company-card.png"), FileExistsError))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills", type=Path, default=Path(__file__).resolve().parents[1] / "plugins/yisolib/skills")
    parser.add_argument("--output", type=Path, required=True, help="New directory for the report and rendered PNGs")
    parser.add_argument("--fonts", "--layout-fonts", dest="fonts", type=Path, nargs=4,
                        metavar=("CJK", "CJK_BOLD", "LATIN", "LATIN_BOLD"),
                        help="User-selected local font files; --layout-fonts is a compatibility alias")
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        parser.error("Python 3.10+ is required")
    try:
        import PIL
    except ImportError:
        parser.error("Pillow is required in the evaluation environment")
    skills = args.skills.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = evaluate(skills, output, args.fonts)
    report.update(python=".".join(map(str, sys.version_info[:3])), pillow=PIL.__version__)
    report["passed"] = all(check["status"] == "passed" for check in report["checks"])
    report["passed_checks"] = sum(check["status"] == "passed" for check in report["checks"])
    report["total_checks"] = len(report["checks"])
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("passed", "passed_checks", "total_checks", "scope")}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
