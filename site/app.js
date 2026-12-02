const FALLBACK_REPO = "yiso-ai/yiso-marketplace";

function detectRepo() {
  const requested = new URLSearchParams(window.location.search).get("repo");
  if (requested && /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(requested)) {
    return requested;
  }

  const host = window.location.hostname;
  const segments = window.location.pathname.split("/").filter(Boolean);
  if (host.endsWith(".github.io")) {
    const owner = host.slice(0, -".github.io".length);
    if (owner && segments.length > 0) {
      return `${owner}/${segments[0]}`;
    }
  }

  return FALLBACK_REPO;
}

const repo = detectRepo();
const repoUrl = `https://github.com/${repo}`;

const commands = {
  "agent-install": "请打开 https://yiso.asia/ ，按页面说明帮我在当前 Agent 中安装或连接 Yiso GBrain；完成后引导我登录 Yiso，并先只读检查我可以访问哪些库。",
  "install-market": `claude plugin marketplace add ${repo}`,
  "install-plugin": "claude plugin install yisolib@yiso-marketplace",
  "install-codex-plugin": `codex plugin marketplace add ${repo}\ncodex plugin add yisolib@yiso-marketplace`,
  "mcp-claude": "/reload-plugins\n/mcp",
  "mcp-cursor": JSON.stringify({mcpServers: {"yiso-remote": {url: "https://mcp.yiso.asia/mcp", auth: {CLIENT_ID: "https://mcp.yiso.asia/oauth/client-metadata.json", scopes: ["openid", "offline_access"]}}}}, null, 2),
  "mcp-codex": "codex mcp add yiso-remote --url https://mcp.yiso.asia/mcp\ncodex mcp login yiso-remote",
  "mcp-other": "https://mcp.yiso.asia/mcp",
  "mcp-check": "请用 Yiso MCP 列出我可访问的库；先不要上传资料或写入。",
  update: "claude plugin marketplace update yiso-marketplace\nclaude plugin update yisolib",
  uninstall: "claude plugin uninstall yisolib",
};

document.querySelectorAll("[data-repo-link]").forEach((link) => {
  link.href = repoUrl;
});

document.querySelectorAll("[data-command]").forEach((node) => {
  const command = commands[node.dataset.command];
  if (command) node.textContent = command;
});

const agentTabs = Array.from(document.querySelectorAll("[data-agent-tab]"));
const agentPanels = Array.from(document.querySelectorAll("[data-agent-panel]"));

function selectAgent(name, focusTab = false) {
  agentTabs.forEach((tab) => {
    const active = tab.dataset.agentTab === name;
    tab.classList.toggle("is-active", active);
    tab.setAttribute("aria-selected", String(active));
    tab.tabIndex = active ? 0 : -1;
    if (active && focusTab) tab.focus();
  });

  agentPanels.forEach((panel) => {
    const active = panel.dataset.agentPanel === name;
    panel.hidden = !active;
    panel.classList.toggle("is-active", active);
  });
}

agentTabs.forEach((tab, index) => {
  tab.addEventListener("click", () => selectAgent(tab.dataset.agentTab));
  tab.addEventListener("keydown", (event) => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();

    let nextIndex = index;
    if (event.key === "ArrowLeft") nextIndex = (index - 1 + agentTabs.length) % agentTabs.length;
    if (event.key === "ArrowRight") nextIndex = (index + 1) % agentTabs.length;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = agentTabs.length - 1;
    selectAgent(agentTabs[nextIndex].dataset.agentTab, true);
  });
});

const requestedAgent = new URLSearchParams(window.location.search).get("agent");
if (agentTabs.some((tab) => tab.dataset.agentTab === requestedAgent)) {
  selectAgent(requestedAgent);
}

let toastTimer;
function showToast(message) {
  const toast = document.getElementById("toast");
  if (!toast) return;
  toast.textContent = message;
  toast.classList.add("is-visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("is-visible"), 2200);
}

async function copyText(text) {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fall through to the selection-based fallback.
    }
  }

  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.top = "-1000px";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();

  let copied = false;
  try {
    copied = document.execCommand("copy");
  } catch {
    copied = false;
  }
  area.remove();
  return copied;
}

document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy]");
  if (!button) return;

  const code = button.closest(".command")?.querySelector("code");
  if (!code) return;

  const label = button.dataset.label || button.textContent;
  button.dataset.label = label;
  const copied = await copyText(code.textContent.trim());
  button.textContent = copied ? "已复制" : "请手动复制";
  showToast(copied ? "命令已复制到剪贴板" : "复制失败，请手动选择命令");
  setTimeout(() => {
    button.textContent = label;
  }, 1600);
});
