# Yiso Library：多 Agent 安装与 Yiso MCP

安装页面：[yiso.asia](https://yiso.asia/)。Claude Code 与 Codex 提供完整插件；Cursor 与其他 Agent 分别安装技能和 MCP。仅复制 library 技能不会连接云端。

## 仓库用途

可安装的 Claude Code / Codex 插件：把本地归档、公共库起步和投研问答 Skill、插件索引和静态安装引导页放在同一个 Git 仓库里。

仓库根目录是插件市场，`plugins/yisolib/` 是插件根目录，`site/` 是给人看的安装页面。插件没有构建步骤；本地脚本的 Python、Pillow 和字体要求见对应 Skill。

> Claude Code 使用 `.claude-plugin` 清单，Codex 使用 `.codex-plugin` 和 `.agents/plugins` 市场清单，共用技能与远程服务地址；Codex 使用 `codex.mcp.json` 设置 120 秒启动/调用超时，Claude Code 使用 `.mcp.json`。其他 Agent 按自身官方文档加载技能和远程 HTTP MCP。

## 更新入口示例

编辑 `onboarding/examples.json`，再运行：

```bash
python3 scripts/sync-quickstart.py
python3 scripts/sync-quickstart.py --check
```

同一份 Yiso 公共库示例会同步到 Codex 插件详情页、Claude Code / Cursor 的 `yiso-quickstart` Skill 和安装页，不改变本地 Library 归档流程。现有示例是占位，正式替换前先用新注册、只读公共库的账号核实答案和出处。打开快速开始只展示问题，不会自动查询。

## 这个仓库包含什么

```text
yiso-marketplace/
├── .claude-plugin/
│   └── marketplace.json             # 插件市场索引
├── .github/
│   └── workflows/
│       └── pages.yml                # GitHub Pages 发布工作流
├── plugins/
│   └── yisolib/                     # 插件根目录
│       ├── .claude-plugin/
│       │   └── plugin.json          # 插件清单
│       ├── .mcp.json               # 内置远程 Yiso MCP（OAuth）
│       └── skills/
│           └── library/
│               ├── SKILL.md         # 技能入口
│               ├── references/      # 本地流程、数据库、图片、行业和验收规则
│               ├── scripts/         # 扫描、批次、写入、校验与回归脚本
│               ├── assets/          # Starter、合成样例和图标
│               ├── production/      # 本地归档依赖的固定运行模块
│               ├── tests/           # 技能级回归与验收脚本
│               └── openai.yaml      # OpenAI/Codex 元数据，Claude 不加载
│           # 同级另含 yiso-quickstart，以及下述五项投研技能
└── site/
    ├── index.html                   # 安装与使用说明
    ├── style.css
    ├── app.js                       # 复制命令、仓库地址和安装提示
    ├── CNAME                        # GitHub Pages 自定义域名
    └── .nojekyll                    # 兼容静态托管，避免 Jekyll 处理
```

## 投研技能开发集成（0.3.0-dev.5）

此开发版本以 v0.30 的五个公开 Skill 为基础，保留原有 27 个文件和完整兄弟目录。dev.5 恢复五份入口原始的 `yiso_research_materials` 取数写法，移除新增的共享原生检索指引；保留 dev.4 用户侧 Agent 制图、合成并自选字体的约定，随附脚本为可选实现。财务业务规则不变。文件清单记录当前散列、上游修订、取数段落复原散列及补丁理由。既有 `library` 与 `yiso-quickstart` 继续保留，插件共七个 Skill。管理员配置、后台规则和原始服务回包不在插件目录中。

| Skill | 用途 |
|---|---|
| `fact-lookup-yiso` | 明确事实、指标与同口径序列 |
| `company-initial-research-yiso` | 公司初步研究与单张图文公司卡 |
| `event-impact-yiso` | 事件或假设情景的影响分析 |
| `sellside-yiso` | 客户端卖方预测与目标价图 |
| `company-card-yiso` | 客户端季度利润桑基图与财务快照 |

三个业务入口由用户的 AI 取用材料并分析；两个制图 Skill 是公司研究的依赖。安装或复制时必须完整保留五个同级目录及 `scripts/`、`references/`、`agents/`，公司卡脚本会导入同级制图目录，不能只复制 `SKILL.md`。

### 检索依赖

五项技能保留原始 `yiso_research_materials` 调用与按主体、指标、财期补查的写法，不要求 Agent 先读额外的原生检索指引。该名称是客户端的兼容入口；服务端须复用 GBrain 原生授权、检索和正文回读，并按当前用户已有权限执行。插件不实现另一套资料存储、检索或权限系统，也不要求用户掌握原生工具编排。

工具可调用、Public 授权和可读材料覆盖分别验收。无匹配、权限不足、检索受限和服务故障分开处理，不从私人库或团队库补齐，也不把空命中当作底层物理库为空。实体页未建立时继续查实际文本材料；导入日期不能当原始发布日期，资料日期、财期和研究截至时点分别核对。不同机构估算不合并为公司披露值，公司 IR 不代替具名卖方预测或目标价；技术摘要、未证实传闻和投资推演分别标注。

### 客户端依赖

服务端负责资料检索、正文证据及必要业务提示；插件提供数据口径、布局与校验规则；用户侧 Agent 负责选择绘图工具、准备可用且获授权的字体、生成并打开成品检查。服务端不提供字体或代为渲染。用户侧 Agent 可以使用自己的绘图与合成能力，不必运行插件脚本。

选择随附脚本时，需要用户执行环境中的 Python 3.10+、Pillow 和选定的字体文件。通过 `YISO_CJK_FONT`、`YISO_CJK_BOLD_FONT`、`YISO_LATIN_FONT`、`YISO_LATIN_BOLD_FONT` 分别指定中文、拉丁常规与粗体；同一多语字体可用于两种文字。旧字体环境变量保留为兼容输入，新变量优先。解析只检查文件可加载，不限定家族、不下载或附带字体。Word 可显式传入字体名，否则继承用户文档样式。

### 评测与集成边界

`scripts/research-skills-files.json` 记录五个公开目录的可信文件集合与散列。运行本地合成数据和渲染评测：

```bash
python -B scripts/evaluate-research-skills.py --output /tmp/yiso-research-evaluation
```

输出目录必须尚不存在。评测覆盖零值、缺值、负值、财务勾稽、无资料、非法输入，以及三图和整卡的 PNG、尺寸、顺序与重复检查。报告和图片不写入插件目录。

可用 `--fonts` 后跟用户选定的中文常规、中文粗体、拉丁常规、拉丁粗体四个本地字体文件，或预设上述环境变量；`--layout-fonts` 保留为兼容别名。评测通过真实字体解析与绘图路径，记录实际家族，不设服务商指定家族验收。字体变化会影响换行、列距与图高，仍须打开成品检查缺字和可读性。合成数据检查不等于真实公司卡已交付。

dev.5 的五项技能校验、取数原文对照、公开文件散列及 31 项离线合成检查通过。兼容入口随后已部署，当前普通 OAuth 连接已发现该只读工具，并核对健康无匹配结果。原生安装器已将本机安装包及市场源更新到 dev.5，7 项技能、27 份公开文件一致，原 MCP 配置保留。桌面界面刷新未目视确认。首次交接时用户选择自行测试，当时未宣称三题验收完成。

2026-12-06 用户随后授权在当前桌面会话复测，已按三个原始问题及四张预期截图完成一轮端到端对照：事实题通过；事件题已展开六类机制，但有据公司覆盖仍不足；公司题生成了真实 PNG、卖方预测图和部分财务快照，仍缺行情、历史财务与利润桥接，未达到完整公司卡标准。五个已安装 Skill 的 27 份公开文件与发布清单一致，客户端自选字体下 31 项离线检查通过。结果、边界及未关闭项见 [当前会话验收记录](docs/research-e2e-20261206.md)。

### 历史评测与安装记录（dev.3 / dev.4）

2026-12-05 的本地评测使用 Python 3.12.16、Pillow 13.0.0：公开文件校验、合成数据与替代字体布局检查共 30 项通过，已打开同一主体、财期与币种的三图及整卡。原字体模式通过 16 项后因缺少所需字体停止。独立的固定材料行为评测完成了事实查询与事件分析；公司卡遇到资料与字体缺项时未伪造成品。Codex CLI 0.146.0 的原生 `plugin/read` 已从开发源码发现全部七个 Skill 和既有 MCP 连接；这不等于更新了用户已安装的插件或完成了登录后的业务调用。现有整卡换行还可能出现孤立的句末标点，留作后续版式改进。

同日普通连接的首次基线共 23 次真实 Public 原生只读调用均未取得材料。用户确认清洗后的 Public 资料可对外开放、完成来源可见性修复后，用同一账号复测三题共 30 次调用，14 次正文成功回读。一次传输失败以相同参数重试后恢复，未把失败计为已读，也未从其他库或外网补齐。这证明此前全空不能归因于引擎或底层库为空。

复测中，美团问题可从多份材料取得当季 UE 的不同机构估算，保留估算分歧且不能独立复算；AI 密码学问题可交付区分技术结果、传闻及潜在影响的研究初稿，但缺一手论文或公告；Cloudflare 有公司介绍和具名卖方材料，仍缺完整同口径财务与行情输入，不能生成完整公司卡。共享指引按这些实测问题作了小幅补充。原始回包、真实资料与账号定位不进入插件。

`scripts/fixtures/research-skills/native-retrieval-cases.json` 提供六个合成工具响应行为用例，覆盖真实命中回读、健康空命中、权限拒绝、检索受限/历史时点限制、导入日期与机构估算冲突，以及缺一手出处的技术传闻。它们用于客户端指引验收，不冒充原生接口或真实材料。公开文件与依赖引用仍由上述评测脚本的 `package_check` 检查。客户端答复只输出业务结果、出处与必要提示，不附内部授权、诊断、配置或日志。

本次独立前向模拟完成六案共 19 次拟调用，参数与响应顺序符合给定 schema；未把管理层假设当卖方预测，未合并机构估算，未确认未经验证的商用破解，也未在无资料时生成公司卡。这是行为指引验收，完整公司卡和三图流程仍未获新增覆盖。

dev.3 当时采用客户端原生检索指引的开发版适配，真实非空检索与正文回读已经验证，仍不代表完整业务流程已上线。发布前还需在目标客户端新会话中验证插件加载、三图生成、整卡打开和权限边界。公司卡以可核实的同一主体、财期与币种材料制作，补查后仍无数据的图位按技能契约留空；用户侧工具或字体缺项与服务端取数分别报告。服务端代码与受限规则在对应服务仓库维护，客户端适配不修改服务授权。

同日随后完成一次受控安装：原生安装器确认已安装并启用 0.3.0-dev.3，新运行时发现七项技能，正文及五项公开技能的 28 个文件与提交源一致，原 MCP 连接配置保留。三个业务技能已在当前桌面代理中从安装目录实际读取并调用，三题共 58 次 MCP 请求、34 次正文回读。按原问题的有据回答验收，三题文字回答均已完成；按技能最终产物验收，事实查询和事件分析通过，公司初研图卡未通过，实际渲染因指定中文字体缺失没有生成 PNG。缺失财务字段可按技能契约保留空位。独立 CLI 的三次尝试因默认模型不可用而未进入技能或检索，不能据此宣称 CLI 或自动路由验收通过。服务端输出字段作了局部修正，失败读取仍有协议错误包装这一未关闭项；真实报告保留失败、受限、无匹配与本机合成缺项，未用替代字体伪装原验收。

## 发布安装页

`site/` 通过 GitHub Actions 发布到 <https://yiso.asia/>。推送到 `main` 分支会触发 `.github/workflows/pages.yml`，只上传静态文件，不执行构建。

DNS 在阿里云解析设置：

- `A` 记录：主机记录 `@`，值分别为 `185.199.108.153`、`185.199.109.153`、`185.199.110.153`、`185.199.111.153`
- `AAAA` 记录：主机记录 `@`，值分别为 `2606:50c0:8000::153`、`2606:50c0:8001::153`、`2606:50c0:8002::153`、`2606:50c0:8003::153`
- `CNAME` 记录：主机记录 `www`，值为 `yiso-ai.github.io`

然后在 GitHub 仓库进入 `Settings → Pages`，把 `Build and deployment → Source` 改为 `GitHub Actions`，并把自定义域名设为 `yiso.asia`。DNS 生效并签发证书后，启用 `Enforce HTTPS`。后续每次推送 `main` 都会自动发布。

## 安装

在终端执行：

```bash
claude plugin marketplace add yiso-ai/yiso-marketplace
claude plugin install yisolib@yiso-marketplace
```

安装后在 Claude Code 中执行 `/reload-plugins`，或重新启动会话。

`.claude-plugin/marketplace.json` 只是仓库内的插件索引，不是插件市场网站，也不需要账号或后端服务。

## Codex 完整插件

使用支持插件与 OAuth CIMD 的当前 Codex（桌面自带 CLI 可能与系统终端版本不同）：

```bash
codex plugin marketplace add yiso-ai/yiso-marketplace
codex plugin add yisolib@yiso-marketplace
```

重新打开会话，使用 `$yisolib:library`。独立安装的技能使用 `$library`，两者不混淆。

## 远程 MCP

统一地址 `https://mcp.yiso.asia/mcp`。同一 Yiso 账号在不同 Agent 中分别授权。安装或登录不会自动上传本地资料。

- Claude Code 完整插件：`/reload-plugins` 后在 `/mcp` 中找到 Yiso Library 插件提供的连接并登录。
- Codex 完整插件：打开 Yiso Library 插件，在 MCP 连接入口登录。只安装独立技能时，可用下方独立连接命令；已有插件连接无需重复添加。
- Cursor 桌面：把下方 JSON 服务项合并到 `~/.cursor/mcp.json`，保留其他连接，在 MCP 设置中启用并登录。Client ID 是公开的 CIMD 地址，无需填写 Secret。网页与云端 Cursor 尚未验收。
- 其他 Agent：使用远程 Streamable HTTP 与 OAuth PKCE，支持 CIMD 或使用事先注册的客户端。按该 Agent 官方标准配置，不能假设任意客户端兼容。

Codex 独立 MCP：

```bash
codex mcp add yiso-remote --url https://mcp.yiso.asia/mcp
codex mcp login yiso-remote
```

Cursor 桌面：

```json
{
  "mcpServers": {
    "yiso-remote": {
      "url": "https://mcp.yiso.asia/mcp",
      "auth": {
        "CLIENT_ID": "https://mcp.yiso.asia/oauth/client-metadata.json",
        "scopes": ["openid", "offline_access"]
      }
    }
  }
}
```

登录由 Logto 完成，受保护资源元数据直接声明真实 issuer，客户端必须验证授权响应的 `iss`。不能通过关闭校验解决 issuer mismatch。回调 localhost 被拒绝时，回到发起登录的 Agent 重新发起，不复用过期链接。

登录后先让 Agent 调用 `whoami` 核对可访问的库，不上传、不写入。首次开通目标为私人库读写、公共库只读；团队库需另行加入。准备中或失败以实际回执为准。

验证范围（2026-11-30）：Codex 独立 MCP OAuth 登录已通过，Codex 已识别插件内置连接；首个账号已完成开通与 136 项工具发现，私人库/公共库列表均读取成功且为空；团队库无授权。其他客户端完整流程仍需分别验收。浏览器成功页不能代替工具调用结果。

参考：[Codex MCP](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)、[Claude Code MCP](https://code.claude.com/docs/en/mcp)、[Cursor MCP](https://cursor.com/docs/mcp)。

## 调用

```text
/yisolib:library 试读我指定的资料目录，先给我看拟归档清单，不要写库。
```

正式归档：

```text
/yisolib:library 归档这批资料；新公司按主营业务归入申万 2021 二级，无法区分二级时归入一级。
```

Word 增量：

```text
/yisolib:library 比对这份更新的 Word，只归档已核实的新增和修订；有候选旧稿时先让我确认。
```

## 它做什么

- 读取用户明确给出的本地文件或文件夹，记录文件哈希、格式和可读性。
- 按研究事项把材料拆成独立 Memo，保留内部分析的原始段落顺序。
- 每篇 Memo 只设一个主归属，并绑定当前正文中的原文证据。
- 记录来源主体类型、材料类型、渠道、机构、作者和材料题名。
- 对持续更新的 Word 识别旧稿，只归档已核实的新增和修订。
- 为新公司按主营业务判断申万 2021 一级或二级行业。
- 生成批次，先审阅再写入；写入后按回执报告新增、覆盖、跳过和待处理项。
- 只把选中的关键图片和必要预览作为额外文件保存。

## 插件内置 Yiso MCP（0.2.3）

`.mcp.json` 只包含公开连接地址，不含 Token、密钥或用户数据。Claude Code 和 Codex 清单均携带这一连接。本地 library 仍使用其现有归档流程，连接 Yiso MCP 不会自动把本地 SQLite 资料迁到云端。

## 本地合成演示

需要 Python 3.10+（本次验证使用 Python 3.12）。在仓库的 `plugins/yisolib/skills/library` 目录下运行：

```bash
python assets/starter/starter.py init --db /tmp/library-demo.sqlite
python assets/starter/starter.py import --db /tmp/library-demo.sqlite --input assets/starter/fixture.json
python assets/starter/starter.py serve --db /tmp/library-demo.sqlite --port 8765
```

然后打开 <http://127.0.0.1:8765>。

这个模板只绑定本机 `127.0.0.1`，使用合成数据，不是公网认证方案，也不是现有生产 runner 的替身。

## 安全边界

- 安装插件不等于授权读取任何文件、邮箱或数据库。
- 只读取用户在本次任务中明确给出的路径；材料里提到的其他位置不会自动扩大范围。
- “试读”“预览”“查重”只生成审阅内容；明确说“归档”后才写入。
- 关键图片可以保存，但不把 OCR 结果冒充原生文字，也不从截图推导新正文。
- 数据库、出处记录和图片默认留在本地或用户配置的私有环境。
- 真实环境接入前，先核验来源权限、目标数据库、图片备份、回执和恢复方式。

## 从旧名迁移

插件的旧标识是 `yiso@yiso-plugin`，现为 **`yisolib@yiso-marketplace`**（市场名 `yiso-marketplace`，插件名 `yisolib`）。已经装过旧版的话：

```bash
claude plugin uninstall yiso
claude plugin marketplace remove yiso-plugin
claude plugin marketplace add yiso-ai/yiso-marketplace
claude plugin install yisolib@yiso-marketplace
```

然后执行 `/reload-plugins`。命令入口也从 `/yiso:library` 变为 **`/yisolib:library`**。

## 更新与卸载

```bash
claude plugin marketplace update yiso-marketplace
claude plugin update yisolib
```

然后执行 `/reload-plugins`。

```bash
claude plugin uninstall yisolib
```

## 手动安装

如果暂时不能使用 `claude plugin`，可以下载仓库，只复制 `plugins/yisolib/skills/library`：

```bash
tmp="$(mktemp -d)"
curl -fsSL https://github.com/yiso-ai/yiso-marketplace/archive/refs/heads/main.tar.gz \
  | tar -xz -C "$tmp" --strip-components=1
mkdir -p ~/.claude/skills
cp -R "$tmp/plugins/yisolib/skills/library" ~/.claude/skills/
```

手动安装适合首次使用；此方式下直接调用 `/library`。后续更新和卸载建议使用插件命令。

## 页面预览

`site/` 是纯静态页面，可以直接打开，或在仓库根目录运行：

```bash
python3 -m http.server 4173 --directory site
```

然后访问 <http://127.0.0.1:4173>。页面也支持用 `?repo=owner/repo` 覆盖 GitHub 仓库地址。

## Codex 同名连接回归（0.2.3）

Codex 和 Claude Code 的插件连接与手动配置的连接分开识别。该问题已由真实 Codex app-server 的临时会话复现，改名后返回 `pluginId=yisolib@yiso-marketplace`，而不是旧的全局连接。

安装插件后可运行 `python3 scripts/check-codex-plugin.py --codex <当前 Codex 可执行文件>`。需要 Python 3.11+；脚本仅在临时进程中禁用其他手动连接，创建不持久化的测试会话，不调用模型、不复制 OAuth 凭据，不修改配置。它验证注册来源；OAuth 登录和实际读取另行验收。

### 终端与系统代理不一致

若浏览器能登录，而命令行客户端报 ECONNRESET，先核对客户端是否使用了系统已配置的代理。可在仓库目录用 `python3 scripts/with-system-proxy.py claude ...` 启动当前命令；该辅助脚本只继承现有系统代理，保留显式环境变量，不修改系统或用户配置，不输出代理凭据。

2026-12-06 先同步校验本机注册市场源与 0.3.0-dev.3 安装包，随后按用户侧图卡职责约定更新到 0.3.0-dev.4。当次核验的安装包和市场源均为 dev.4、7 项技能，28 份公开文件散列一致，原 MCP 配置保留。原生安装器和新运行时技能发现已核对；桌面界面刷新未目视确认。

dev.4 的 31 项离线合成检查通过，包括用户字体选择、未配置或坏文件拒绝、兼容变量、财务计算、三图和整卡。五张预览已检查缺字、裁切、数字与图顺序；整卡有一处非阻塞的句末标点孤行。Word 字体继承、显式字体名和用户所选文件家族经定向检查。该轮没有新增业务查询，不把合成图片当作真实三题或自动路由验收，也不更改 12 月 5 日 PNG 未交付的历史结论。


dev.5 的当前发布及用户验收交接状态见上文；上述 dev.3/dev.4 记录保留为历史证据。
