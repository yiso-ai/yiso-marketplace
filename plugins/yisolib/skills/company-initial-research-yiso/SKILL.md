---
name: company-initial-research-yiso
description: 当用户希望快速了解一家公司的业务与投资逻辑时，生成一张完整图文公司卡片。
---

# 快速了解一家公司

先读[输出样式](references/answer-style.md)。当用户希望快速了解一家具体公司（例如“帮我快速了解一下 Cloudflare”）时使用。**必须先调用 `yiso_research_materials` 检索 Yiso 公共投研库**，并至少按主题做定向补查（如主营业务与行情快照、`<公司名> 卖方 评级 目标价 EPS`、`<公司名> 财务时间序列 原始财务表`），读回全部已披露卖方研报与一致预期、经营观点以及完整历史财务时间序列（如最近 3 个年度 + 全部已披露单季与补充字段），核准主体、期间与币种。每次 `query` 保持简短单行（不含换行符）；按 `next` 续读时只传 `continuation`，不要与 `query` 同时传入。只问品牌归属、某项事实或单个数值时，交由事实查询场景处理。

最终**必须**交付一张完整图文公司卡片 PNG（不要因懒得配环境变量或字体就退化为纯 Markdown 文本）。开头说明产品归属、主要业务、客户及收费方式；交代行情时点、股价、市值、币种和估算股本口径。根据材料中的经营或投资逻辑分组，每条机构观点保留原意，写明判断、期间、关键数字和依据。公司披露、市场预测和情景假设分别标明。每个逻辑下只列实际讨论它的机构。卡内只有标题加粗。

由用户侧 Agent 按同一主体、财期和币种读取插件同目录的 [sellside-yiso](../sellside-yiso/SKILL.md) 和 [company-card-yiso](../company-card-yiso/SKILL.md)，在用户执行环境中完成三图制图与整卡合成。前者指导卖方预测与目标价图（尽量收齐库内全部已核机构及一致预期，且保留调整前后两端值），后者指导最近实际季度的经营利润桑基图和完整历史财务快照（完整保留库内连续年度与单季，勿人为截断成 2–3 列）。字段口径、字色和信息顺序沿用各自的制图说明，具体中文、英文和数字字体由用户侧 Agent 选择本地可用且获授权的方案；服务端不提供字体或代为渲染。正文和图共用同一组材料；卖方预测与目标价图紧跟相应段落，全部正文之后依次放桑基图和快照。三图各一次、等比嵌入。

字段不全时用已核实字段制图；补查后确无数据的图位留空，按资料能支持的范围成卡。核心资料仍不足时用输出样式中的无结果文案。

**必须依次调用随附的 4 个官方客户端脚本完成制图与整卡合成**：`sellside-yiso/scripts/forecast_table.py`、`company-card-yiso/scripts/profit_sankey.py`、`company-card-yiso/scripts/render_snapshot.py`、`company-initial-research-yiso/scripts/compose_card.py`（除非用户明确要求其他工具；**禁止**跳过官方脚本自行手写 Pillow/matplotlib 面板卡片，也**禁止**在 `profit_sankey.py` 报错后用柱状图顶替利润桑基图）。在工作目录准备 UTF-8 JSON，包含 `title`、按正文顺序排列的 `sections` 和 `figures`。每节可有 `heading`、字符串数组 `paragraphs` 和 `bullets`。卖方图所跟的那一节标记 `"after":"sellside"`。三个图位与本地图路径写为 `"figures":{"sellside":"卖方.png","sankey":"利润.png","snapshot":"快照.png"}`，路径以 JSON 所在目录为准，无数据的图位填 null。执行脚本时：使用 `python3`（若默认 `python3` 缺少 Pillow，检查本地已安装的 Python 3.10+ 环境），并**在同一条 Shell 命令中统一导出** `YISO_CJK_FONT`、`YISO_CJK_BOLD_FONT`、`YISO_LATIN_FONT`、`YISO_LATIN_BOLD_FONT` 指向本地已存在的字体文件后，依次运行上述 4 个脚本，避免子步骤漏传字体变量报错。

用户侧 Agent 必须打开最终 PNG 视觉核对文字、箭头 `→` 等符号、同季数据、图片顺序、缺字与实际阅读尺寸的可读性，确认无误后再向用户交付这一张完整卡。仅当客户端确实缺少 Python 3.10+/Pillow 或可用本地字体且无法补救时，才可交代未完成渲染的环节，且不得以纯文字回答冒充图卡成品；客户端工具问题与服务端检索结果分别记录。
