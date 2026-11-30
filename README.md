# Yiso Library：Codex 与 Claude Code

Codex 兼容入口：`plugin.json`、`mcp.json`、`.codex-plugin/plugin.json` 和 `.agents/plugins/marketplace.json`。支持的桌面 Codex 自带 CLI 可通过 `codex plugin marketplace add <本仓库目录>`、`codex plugin add yisolib@yiso-marketplace` 安装完整插件，包含 GBrain MCP。仅安装 `$library` 技能不会附带 MCP；已有本地技能不会被自动修改。

GBrain 的 OAuth 签发方是 Logto，由受保护资源元数据直接发现；客户端必须校验返回的 `iss`。不要把 Claude Code 的登录成功页作为 Codex 已连接的证据。需使用支持 CIMD 的 Codex 桌面运行时；较旧的全局 CLI 可能仅支持 DCR。

以下保留原 Claude Code 安装与本地归档说明。旧的 OAuth 代理描述仅作历史说明，新客户端应以线上受保护资源元数据为准。

# Library for Claude Code

一个可安装的 Claude Code 插件示例：把 `library` Skill、插件索引和静态安装引导页放在同一个 Git 仓库里。

仓库根目录是插件市场，`plugins/yisolib/` 是插件根目录，`site/` 是给人看的安装页面。没有构建步骤，也没有运行时依赖。

> **标准声明**：本插件市场和插件基于 Claude Code 插件标准。非 Claude Agent 安装插件时，需结合自身插件标准进行转换调整，不能假定目录、清单和调用方式可以直接复用。Claude Code 的插件组件默认从插件根目录的 `skills/`、`agents/`、`commands/`、`hooks/` 等位置加载；本仓库的插件根目录是 `plugins/yisolib/`。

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

## 远程 MCP（可选）

插件 0.2.0 已内置远程 MCP 配置，本地 `library` Skill 仍可独立使用。服务端启用 GBrain 身份绑定后，远程 MCP 提供当前用户获授权的知识库工具；部署前的 Phase 1 入口仍只提供 OAuth 身份检查。

服务地址是 `https://mcp.yiso.asia/mcp`，首次连接会打开 Logto 登录页。三个客户端都使用同一套 OAuth 2.1 + PKCE 流程。

### Claude Code

安装插件后，在交互会话中执行：

```text
/reload-plugins
/mcp
```

选择 `plugin:yisolib:gbrain` 完成登录，再调用其 `whoami` 核对身份与可用库。仅需独立 MCP、没有安装插件时，才使用原手动 `claude mcp add` 配置方式；避免重复添加同一入口。

### Cursor

```bash
cursor --add-mcp '{"name":"yiso-remote","url":"https://mcp.yiso.asia/mcp"}'
cursor-agent mcp enable yiso-remote
cursor-agent mcp login yiso-remote
```

`enable` 是首次审批，`login` 会打开浏览器完成 OAuth；也可以在 Cursor 的 MCP 设置里点 `Login` 代替这两条命令。用 `cursor-agent mcp list` 检查状态：`requires_authentication` 表示尚未登录，`ready` 才是连接成功；`cursor-agent mcp list-tools yiso-remote` 能看到 `whoami` 即工具已加载。也可以直接在 `~/.cursor/mcp.json` 中加入：

```json
{
  "mcpServers": {
    "yiso-remote": {
      "url": "https://mcp.yiso.asia/mcp",
      "type": "streamable-http"
    }
  }
}
```

### Codex

```bash
codex mcp add yiso-remote --url https://mcp.yiso.asia/mcp
codex mcp login yiso-remote
```

### 认证兼容说明

`mcp.yiso.asia` 在 Logto 前提供轻量 OAuth 兼容层：补齐动态客户端注册端点、常见 loopback 回调和 `openid offline_access` scope，再把授权与令牌请求代理给 Logto。客户端元数据地址由注册接口按回调地址动态生成（形如 `https://mcp.yiso.asia/oauth/client-metadata/<payload>`），另保留固定的 `https://mcp.yiso.asia/oauth/client-metadata.json` 供 Cursor 等客户端兼容使用；两者都是公开信息，不是密钥。令牌由客户端保存，服务端不落库、不写日志。

如果 Claude Code 的授权请求没有携带 scope，可在 `~/.claude.json` 的 `yiso-remote` 条目中加入：

```json
"oauth": {"scopes": "openid offline_access"}
```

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

## 插件内置 GBrain MCP（0.2.0）

插件根目录的 `.mcp.json` 声明远程 HTTP 服务 `gbrain`，地址为 `https://mcp.yiso.asia/mcp`。安装或更新插件后执行 `/reload-plugins`，再在 `/mcp` 中选择 `plugin:yisolib:gbrain` 完成 OAuth 登录；无需另外手工添加同地址的服务。已有手动 `yiso-remote` 配置时会显示为另一条连接，核验插件连接后可自行移除重复配置。

插件包只包含公开地址，不包含个人 Token、客户端私钥或用户身份。客户端负责 OAuth/PKCE 与令牌保存。服务端启用 GBrain 身份绑定后，`whoami` 返回已有 GBrain 用户及其 private/team/public 授权；工具列表和读写权限取决于该用户实际授权。未绑定用户收到拒绝，不会自动创建私人库或加入团队。

发布候选代码不等于线上部署：现有入口在部署后端桥接及保护绑定配置前仍只提供 Phase 1 的 OAuth 身份检查。完整服务端配置和验收见[后端接入与验收说明](https://github.com/yiso-ai/yiso-server/blob/codex/gbrain-plugin-oauth/GBRAIN_MCP.md)。完成登录后，需要从真实 Claude Code 会话调用 `whoami`、发现工具并读取合成样本，才能确认接入完成。

本阶段只增加连接能力，`/yisolib:library` 原有本地 SQLite 归档工作流保持原样，安装或登录不会自动上传本地资料。只复制 `skills/library` 的手动安装、Cursor 或 Codex Skills 安装不携带插件根 `.mcp.json`，仍需按各客户端标准另配 MCP。

本地验证：

```bash
claude plugin validate plugins/yisolib
claude --plugin-dir ./plugins/yisolib
# 在启动的交互会话中运行 /mcp 并完成登录。
```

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
