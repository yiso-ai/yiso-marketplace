# Yiso Library：多 Agent 安装与 GBrain MCP

安装页面：[yiso.asia](https://yiso.asia/)。Claude Code 与 Codex 提供完整插件；Cursor 与其他 Agent 分别安装技能和 MCP。仅复制 library 技能不会连接云端。

## 仓库用途

可安装的 Claude Code / Codex 插件：把 `library` Skill、插件索引和静态安装引导页放在同一个 Git 仓库里。

仓库根目录是插件市场，`plugins/yisolib/` 是插件根目录，`site/` 是给人看的安装页面。没有构建步骤，也没有运行时依赖。

> Claude Code 使用 `.claude-plugin` 清单，Codex 使用 `.codex-plugin` 和 `.agents/plugins` 市场清单，共用技能与远程服务地址；Codex 使用 `codex.mcp.json` 设置 120 秒启动/调用超时，Claude Code 使用 `.mcp.json`。其他 Agent 按自身官方文档加载技能和远程 HTTP MCP。

## 更新 GBrain 入口示例

编辑 `onboarding/examples.json`，再运行：

```bash
python3 scripts/sync-quickstart.py
python3 scripts/sync-quickstart.py --check
```

同一份 GBrain 公共库示例会同步到 Codex 插件详情页、Claude Code / Cursor 的 `yiso-quickstart` Skill 和安装页，不改变本地 Library 归档流程。现有示例是占位，正式替换前先用新注册、只读公共库的账号核实答案和出处。打开快速开始只展示问题，不会自动查询。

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
│       ├── .mcp.json               # 内置远程 GBrain MCP（OAuth）
│       └── skills/
│           └── library/
│               ├── SKILL.md         # 技能入口
│               ├── references/      # 本地流程、数据库、图片、行业和验收规则
│               ├── scripts/         # 扫描、批次、写入、校验与回归脚本
│               ├── assets/          # Starter、合成样例和图标
│               ├── production/      # 本地归档依赖的固定运行模块
│               ├── tests/           # 技能级回归与验收脚本
│               └── openai.yaml      # OpenAI/Codex 元数据，Claude 不加载
└── site/
    ├── index.html                   # 安装与使用说明
    ├── style.css
    ├── app.js                       # 复制命令、仓库地址和安装提示
    ├── CNAME                        # GitHub Pages 自定义域名
    └── .nojekyll                    # 兼容静态托管，避免 Jekyll 处理
```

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

- Claude Code 完整插件：`/reload-plugins` 后在 `/mcp` 中选择 `plugin:yisolib:gbrain` 登录。
- Codex 完整插件：在插件的 MCP 连接入口选择 `yiso_gbrain` 登录。只安装独立技能时，可用下方独立连接命令；已有插件连接无需重复添加。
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

验证范围（2026-11-30）：Codex 独立 MCP OAuth 登录已通过，插件清单已由 Codex 原生解析出 gbrain；首个账号已完成开通与 136 项工具发现，私人库/公共库列表均读取成功且为空；团队库无授权。其他客户端完整流程仍需分别验收。浏览器成功页不能代替工具调用结果。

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

## 插件内置 GBrain MCP（0.2.3）

`.mcp.json` 只包含公开连接地址，不含 Token、密钥或用户数据。Claude Code 和 Codex 清单均携带这一连接。服务端实现与验收范围见[后端说明](https://github.com/yiso-ai/yiso-server/blob/codex/gbrain-plugin-oauth/GBRAIN_MCP.md)。本地 library 仍使用其现有归档流程，连接 GBrain 不会自动把本地 SQLite 资料迁到云端。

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

Codex 的插件服务命名为 `yiso_gbrain`，避免被用户配置中的旧 `gbrain` 连接遮蔽；Claude Code 保留命名空间内的 `plugin:yisolib:gbrain`。该问题已由真实 Codex app-server 的临时会话复现，改名后返回 `pluginId=yisolib@yiso-marketplace`，而不是旧的全局连接。

安装插件后可运行 `python3 scripts/check-codex-plugin.py --codex <当前 Codex 可执行文件>`。需要 Python 3.11+；脚本仅在临时进程中禁用其他手动连接，创建不持久化的测试会话，不调用模型、不复制 OAuth 凭据，不修改配置。它验证注册来源；OAuth 登录和实际读取另行验收。

### 终端与系统代理不一致

若浏览器能登录，而命令行客户端报 ECONNRESET，先核对客户端是否使用了系统已配置的代理。可在仓库目录用 `python3 scripts/with-system-proxy.py claude ...` 启动当前命令；该辅助脚本只继承现有系统代理，保留显式环境变量，不修改系统或用户配置，不输出代理凭据。
