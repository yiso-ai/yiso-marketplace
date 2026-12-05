---
name: sellside-yiso
description: 根据同一证券的卖方预测、评级和目标价修订，在客户端制作机构对照图。
---

# 卖方预测与目标价对照图

复用本插件的[输出样式](../company-initial-research-yiso/references/answer-style.md)，补查前读[Public 原生检索](../fact-lookup-yiso/references/native-retrieval.md)。若输入不足，用当前连接已发现的原生工具在 Public 按公司、财期和字段补查，再基于实际返回值制图。

使用本次 Public 材料中的机构、研报日期、评级、盈利预测或收入预测和目标价。以研究时点正在经历的公司财年为基准，取后续两个完整财年的 EPS（P/E）或收入（P/S）。逐家配对同一证券、期间、币种与每股口径的前后值，保留评级原意。只核实一端时保留该端，缺值、零和已证实持平分别处理。按未取整数计算估值倍数，EPS 非正时留空相应 P/E。

读[输入、版式与合成示例](references/制表接口.md)。用户侧 Agent 选择绘图工具和可用且获授权的字体，在用户执行环境生成图片；服务端不提供字体或执行渲染。随附的 `python -B scripts/forecast_table.py 预测.json 卖方.png` 是可选实现，需要 Python 3.10+、Pillow，以及用户通过 `YISO_CJK_FONT`、`YISO_CJK_BOLD_FONT`、`YISO_LATIN_FONT`、`YISO_LATIN_BOLD_FONT` 选择的本地字体，不限定家族。收盘日、预测值、目标价与评级以实际可核字段为准。本次材料没有可核记录时先按母 Skill 补查。用户侧 Agent 打开 PNG，核对两端、财年、币种、倍数、长机构名和缺字；把该图交给调用方嵌入一次。
