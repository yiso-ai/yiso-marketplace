---
name: company-initial-research-yiso
description: 当用户希望快速了解一家公司的业务与投资逻辑时，生成一张完整图文公司卡片。
---

# 快速了解一家公司

先读[输出样式](references/answer-style.md)和[Public 原生检索](../fact-lookup-yiso/references/native-retrieval.md)。当用户希望快速了解一家具体公司（例如“帮我快速了解一下 Cloudflare”）时使用。根据公司名称、证券代码或对话中已明确的公司，用当前连接已发现的原生工具查询并读回 Public 中的主营业务、行情、经营观点及财务资料，核准主体、期间与币种。只问品牌归属、某项事实或单个数值时，交由事实查询场景处理。

最终交付一张完整图文公司卡片。开头说明产品归属、主要业务、客户及收费方式；交代行情时点、股价、市值、币种和估算股本口径。根据材料中的经营或投资逻辑分组，每条机构观点保留原意，写明判断、期间、关键数字和依据。公司披露、市场预测和情景假设分别标明。每个逻辑下只列实际讨论它的机构。卡内只有标题加粗。

在当前客户端按同一主体、财期和币种调用插件同目录的 [sellside-yiso](../sellside-yiso/SKILL.md) 和 [company-card-yiso](../company-card-yiso/SKILL.md)。前者画卖方预测与目标价图，后者画最近实际季度的经营利润桑基图和财务快照。输出大小、字色和字段口径沿用各自的制图说明。正文和图共用同一组材料；卖方预测与目标价图紧跟相应段落，全部正文之后依次放桑基图和快照。三图各一次、等比嵌入。

在工作目录准备 UTF-8 JSON，包含 `title`、按正文顺序排列的 `sections` 和 `figures`。每节可有 `heading`、字符串数组 `paragraphs` 和 `bullets`。卖方图所跟的那一节标记 `"after":"sellside"`。三个图位与本地图路径写为 `"figures":{"sellside":"卖方.png","sankey":"利润.png","snapshot":"快照.png"}`，路径以 JSON 所在目录为准。字段不全时用已核实字段制图；补查后确无数据的图位填 null，按资料能支持的范围成卡。核心资料仍不足时用输出样式中的无结果文案。

从本 Skill 目录运行 `python -B scripts/compose_card.py 卡片.json 公司卡.png`（Python 3.10+、Pillow）。打开最终 PNG，核对文字、同季数据、图片顺序及在实际阅读尺寸的可读性，只向用户交付这一张完整卡。
