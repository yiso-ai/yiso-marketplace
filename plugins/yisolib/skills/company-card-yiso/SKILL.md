---
name: company-card-yiso
description: 从已核实的实际财务及业务数据，在客户端生成三板块财务快照和同季经营利润桑基图。
---

# 财务快照和当季经营利润桑基图

复用本插件的[输出样式](../company-initial-research-yiso/references/answer-style.md)，补查前读[Public 原生检索](../fact-lookup-yiso/references/native-retrieval.md)。若输入不足，用当前连接已发现的原生工具在 Public 按公司、财期和字段补查，再基于实际返回值制图。

使用本次 Public 材料给出的数据，确定主体、研究日、财年、季度、币种、单位和会计口径。同一份输入底稿供两图复核。期间和分部按实际可核范围呈现，正负号、实际与预测分别处理。年度在左、中期在右，各组内按期末升序。逐项保留真实零，缺值留空。

- 财务快照按[快照口径与合成输入](references/快照口径.md)和[内置模板](references/财务指标模板.json)列利润表、业务拆分、二十项关键财务指标。可选客户端脚本为 `python -B scripts/render_snapshot.py 快照.json 快照.png`。
- 利润桑基图按[季度取数、勾稽与合成输入](references/季度利润桑基图.md)，用最近已披露或用户所指的实际单季数据。可选客户端脚本为 `python -B scripts/profit_sankey.py 单季损益.json 利润.png`。分部对外收入汇入合并收入，按法定口径分出成本和费用，勾稽经营损益与可核净利润。亏损保留方向。补查后仍缺少必要数据时，仅使用规则允许的可核部分。
- 在本地打开两图，核对同季收入、经营利润、净利润、单位与时点。制作 04 公司卡时把两张 PNG 交给母 Skill 嵌入正文之后，先桑基图，再快照。

用户侧 Agent 负责选用绘图工具和获授权的字体，在用户执行环境中生成并检查两图；服务端不提供字体或执行渲染。随附脚本仅为可选实现，需要 Python 3.10+ 和 Pillow。使用脚本时以 `YISO_CJK_FONT`、`YISO_CJK_BOLD_FONT`、`YISO_LATIN_FONT`、`YISO_LATIN_BOLD_FONT` 指向用户侧选定的中文、拉丁常规及粗体字体文件；可为两种文字选择同一多语字体，不限定字体家族。其他客户端绘图工具遵守相同的数据与可读性要求。
