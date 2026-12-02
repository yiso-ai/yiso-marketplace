#!/usr/bin/env python3
"""Generate the Yiso starter entry points from onboarding/examples.json."""

import argparse
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/yisolib"
START = "            <!-- yiso:examples:start -->"
END = "            <!-- yiso:examples:end -->"


def render():
    prompts = json.loads((ROOT / "onboarding/examples.json").read_text(encoding="utf-8"))
    if (
        not isinstance(prompts, list)
        or not 1 <= len(prompts) <= 3
        or not all(
            isinstance(p, str) and p == p.strip() and 0 < len(p) <= 128
            and p.splitlines() == [p] for p in prompts
        )
        or len(set(prompts)) != len(prompts)
    ):
        raise ValueError("Provide one to three unique, single-line prompts of at most 128 characters.")

    manifest_path = PLUGIN / ".codex-plugin/plugin.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["interface"]["defaultPrompt"] = prompts

    skill_path = PLUGIN / "skills/yiso-quickstart/SKILL.md"
    skill = """---
name: yiso-quickstart
description: 在用户明确要求 GBrain 快速开始、示例提问或公共知识库用法时，展示可复制的起步问题。
---

# GBrain 快速开始

仅展示以下示例并让用户选一句。打开这个 Skill 不会自动查询、读取本地文件、修改权限或写入知识库。需要查询时，由用户明确发起，并使用当前 Agent 已连接的 GBrain MCP，仅查询公共库。公开知识不足就说明缺少证据，不改查本地 Library、私人库或团队库。

""" + "\n".join(f"{i}. {prompt}" for i, prompt in enumerate(prompts, 1)) + "\n"

    site_path = ROOT / "site/index.html"
    site = site_path.read_text(encoding="utf-8")
    if site.count(START) != 1 or site.count(END) != 1 or site.index(START) > site.index(END):
        raise ValueError("Expected one correctly ordered pair of example markers in site/index.html.")
    rows = "\n".join(
        f'              <li><div class="command"><code>{html.escape(prompt)}</code>'
        f'<button type="button" class="copy-button" data-copy aria-label="复制示例提问 {i}">复制</button>'
        f'</div></li>'
        for i, prompt in enumerate(prompts, 1)
    )
    before, _, remainder = site.partition(START)
    _, _, after = remainder.partition(END)
    site = f'{before}{START}\n            <ol>\n{rows}\n            </ol>\n{END}{after}'
    return {
        manifest_path: json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        skill_path: skill,
        site_path: site,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Report differences without writing any files.")
    args = parser.parse_args()
    try:
        outputs = render()
    except (OSError, ValueError, KeyError) as e:
        parser.error(str(e))
    stale = []
    for path, wanted in outputs.items():
        if path.exists() and path.read_text(encoding="utf-8") == wanted:
            continue
        stale.append(str(path.relative_to(ROOT)))
        if not args.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(wanted, encoding="utf-8")
    if args.check and stale:
        parser.exit(1, "Out of sync; run python3 scripts/sync-quickstart.py: " + ", ".join(stale) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
