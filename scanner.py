"""Skill discovery, YAML frontmatter parsing, and auto-categorization."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

BUILTIN_CATEGORIES: list[dict[str, str]] = [
    {"id": "all", "name": "全部", "icon": "grid", "kind": "virtual"},
    {"id": "favorites", "name": "常用", "icon": "star", "kind": "virtual"},
    {"id": "slash-commands", "name": "内置命令", "icon": "slash", "kind": "builtin"},
    {"id": "academic-writing", "name": "学术写作", "icon": "pen", "kind": "builtin"},
    {"id": "literature-research", "name": "文献检索", "icon": "book", "kind": "builtin"},
    {"id": "browser-debug", "name": "前端调试", "icon": "globe", "kind": "builtin"},
    {"id": "system-tools", "name": "系统工具", "icon": "wrench", "kind": "builtin"},
    {"id": "other", "name": "其他技能", "icon": "layers", "kind": "builtin"},
]

BUILTIN_CATEGORY_IDS = {c["id"] for c in BUILTIN_CATEGORIES}

BUILTIN_SLASH_COMMANDS: list[dict[str, str]] = [
    {
        "id": "goal",
        "name": "goal",
        "shortDesc": "持续运行直至彻底完成指定目标。",
        "description": "用于长时自主执行任务，持续推进直到达成设定目标或遇到阻塞。",
    },
    {
        "id": "compact",
        "name": "compact",
        "shortDesc": "立即压缩当前对话（总结历史记录以释放上下文窗口）。",
        "description": "总结并压缩历史上下文，释放上下文窗口空间以便继续长对话。",
    },
    {
        "id": "schedule",
        "name": "schedule",
        "shortDesc": "按周期性计划或一次性定时器自动执行指定指令。",
        "description": "创建定时触发或周期性后台任务，按计划自动执行指令。",
    },
    {
        "id": "browser",
        "name": "browser",
        "shortDesc": "调用浏览器智能体处理网页浏览与交互任务。",
        "description": "启动内置浏览器子智能体，执行页面浏览、表单交互与状态核查。",
    },
    {
        "id": "plan",
        "name": "plan",
        "shortDesc": "在执行任务前进行周密的分步规划。",
        "description": "先进入规划模式拆分方案、明确验证条件，再分步落实改动。",
    },
    {
        "id": "grill-me",
        "name": "grill-me",
        "shortDesc": "通过交互式访谈与你对齐方案及设计细节。",
        "description": "通过多轮追问澄清需求边界、设计取舍与关键约束。",
    },
    {
        "id": "teamwork",
        "name": "teamwork",
        "shortDesc": "调用多智能体团队自主协作攻克大型项目。",
        "description": "组织多名专业智能体协同拆分并并行完成复杂工程任务。",
    },
    {
        "id": "learn",
        "name": "learn",
        "shortDesc": "复盘近期的成功经验或纠错记录，沉淀为可复用技能或规则。",
        "description": "总结本次会话的经验或纠错规则，沉淀为持久化 Skill 或 Rule。",
    },
    {
        "id": "boost",
        "name": "boost",
        "shortDesc": "针对复杂研发或调研任务开启深度思考与严格验证模式。",
        "description": "启用多视角深入推理与严格校验流程处理高难度研究与编码任务。",
    },
    {
        "id": "btw",
        "name": "btw",
        "shortDesc": "在不打断当前主线任务的情况下快速发起旁路询问。",
        "description": "旁路提问，不干扰当前正在进行的主对话流程。",
    },
]

SHORT_DESC_CN: dict[str, str] = {
    "academic-paper": "学术论文全流程撰写、审稿修改与结构规范。",
    "academic-paper-reviewer": "多视角模拟审稿人进行同行评审与深度批判。",
    "academic-humanizer": "优化学术表达自然度与严谨性，消除生硬痕迹。",
    "academic-pipeline": "串联文献综述、写作、完整性核查与审稿全流程。",
    "deep-research": "多源文献深度调研、系统综述与高质量报告生成。",
    "nature-figure": "绘制与审计符合顶刊规范的科研多面板配图。",
    "docx-editor-cn": "精准读取、排版与批注编辑中文 Word (.docx) 文档。",
    "cua-driver": "通过辅助功能树与坐标驱动本地桌面 GUI 应用。",
    "citation-checker": "核查参考文献元数据与正文引文声明一致性。",
    "citation-check-viewer": "可视化展示引文审计结果与 PDF 原文高亮证据。",
    "clinical-trials-database": "检索 ClinicalTrials.gov 临床试验注册与入组条件。",
    "credentials": "安全检测与引导配置插件所需的 API 密钥凭据。",
    "curated-dataset-viewer": "交互式展示与导出科研结构化抽取数据集。",
    "dataset-curator": "从学术文献中按严格 Schema 批量提取结构化数据。",
    "literature-search-arxiv": "检索 arXiv 预印本元数据、摘要并下载全文。",
    "literature-search-biorxiv": "按时间与学科过滤 bioRxiv / medRxiv 生命科学预印本。",
    "literature-search-europepmc": "检索 Europe PMC 开放获取论文并提取 XML/PDF 全文。",
    "literature-search-openalex": "查询 OpenAlex 学术图谱、DOI 解析与引文计量分析。",
    "map-ncbi-taxonomy": "将自由文本物种名称映射为标准 NCBI Taxonomy ID。",
    "map-uberon": "将解剖部位或细胞类型文本映射为标准 UBERON 术语。",
    "openfda-database": "查询 openFDA 药品不良反应、召回与审批监管数据。",
    "paper-finder": "下载学术论文 PDF、XML、源码及附表资源。",
    "paper-processing": "拆解论文 PDF 与附表为结构化文本块与高清图表。",
    "predictingthepast": "基于 Aeneas / Ithaca 修复、断代与溯源古代铭文。",
    "pubmed-database": "检索 PubMed 生物医学文献、摘要与基因/化合物关联。",
    "uv": "检测并配置 Python uv 包管理器运行环境。",
    "workflow-skill-creator": "将已完成的交互流程提炼封装为可复用 Agent Skill。",
    "a11y-debugging": "基于 Chrome DevTools 审计网页无障碍访问与对比度。",
    "chrome-devtools": "通过 Chrome DevTools 自动化调试网页、性能与网络请求。",
    "cookie-debugging": "排查 Cookie、鉴权跳转、401/403 与跨域合规问题。",
    "debug-optimize-lcp": "分析并优化网页核心指标 LCP 加载性能瓶颈。",
    "inspect-in-devtools": "联动 Chrome DevTools UI 进行交互式页面审查。",
    "memory-leak-debugging": "抓取并对比堆快照，定位 JS/Node.js 内存泄漏。",
    "troubleshooting": "排查 Chrome DevTools 连接失败与页面目标异常。",
    "agy-customizations": "详解 Antigravity 技能、规则、插件与加载优先级体系。",
    "antigravity-guide": "Antigravity CLI、IDE、2.0 桌面端与 SDK 全面使用指南。",
    "automation": "设计、创建与排查周期性后台自动化定时任务。",
    "conversations": "通过本地 API 列举、重命名、归档与管理历史对话。",
    "generative_ui": "在对话或独立产物中渲染富交互 HTML 可视化组件。",
    "mcp-app-development": "开发、调试并打包可在 Antigravity 面板运行的 MCP App。",
    "migrate-agent-settings": "从 Cursor/Claude Code/Codex 迁移配置为 Antigravity 插件。",
    "migrate-workflows": "将旧版工作流配置自动迁移为新版 Skill 目录。",
    "permissioned-github": "受权限控制的 GitHub 仓库与协作者工作流操作指南。",
    "plugin": "创建、打包、启停与管理 Antigravity 自定义插件包。",
    "run-workflow": "编写并运行 Python 编排脚本，并行调度多个子智能体。",
    "swarm": "协调多智能体 Swarm 共享消息板与工作区分工。",
}


def _strip_quotes(text: str) -> str:
    if len(text) >= 2 and ((text[0] == '"' and text[-1] == '"') or (text[0] == "'" and text[-1] == "'")):
        return text[1:-1]
    return text


def parse_frontmatter(markdown: str) -> tuple[dict[str, Any], str]:
    """Parse YAML frontmatter from SKILL.md without external YAML dependencies."""
    normalized = (markdown or "").replace("\r\n", "\n")
    if not normalized.startswith("---\n"):
        return {}, normalized

    end_idx = normalized.find("\n---\n", 4)
    if end_idx == -1:
        end_idx = normalized.find("\n---", 4)
    if end_idx == -1:
        return {}, normalized

    raw_header = normalized[4:end_idx]
    body = normalized[end_idx + 5 :].strip()
    lines = raw_header.split("\n")
    data: dict[str, Any] = {}

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not m:
            i += 1
            continue

        key, val = m.group(1), m.group(2).strip()

        if val in (">-", ">", "|-", "|"):
            folded = val.startswith(">")
            block: list[str] = []
            i += 1
            while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                block.append(re.sub(r"^\s{1,2}", "", lines[i]).rstrip())
                i += 1
            if folded:
                data[key] = " ".join(part.strip() for part in block if part.strip())
            else:
                data[key] = "\n".join(block).strip()
            continue

        if val == "":
            list_items: list[str] = []
            nested_lines: list[str] = []
            i += 1
            while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                t = lines[i].strip()
                if t.startswith("- "):
                    list_items.append(_strip_quotes(t[2:].strip()))
                elif t:
                    nested_lines.append(t)
                i += 1
            if list_items:
                data[key] = list_items
            elif nested_lines:
                nested_obj: dict[str, str] = {}
                for nl in nested_lines:
                    nm = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", nl)
                    if nm:
                        nested_obj[nm.group(1)] = _strip_quotes(nm.group(2).strip())
                data[key] = nested_obj if nested_obj else " ".join(nested_lines)
            else:
                data[key] = ""
            continue

        if val.startswith("[") and val.endswith("]"):
            data[key] = [_strip_quotes(x.strip()) for x in val[1:-1].split(",") if x.strip()]
        elif val == "true":
            data[key] = True
        elif val == "false":
            data[key] = False
        else:
            data[key] = _strip_quotes(val)
        i += 1

    return data, body


def _summarize_desc(name: str, description: str) -> str:
    if name in SHORT_DESC_CN:
        return SHORT_DESC_CN[name]
    clean = re.sub(r"\s+", " ", description or "").strip()
    if not clean:
        return "暂无描述"
    first = re.split(r"(?<=[。！？.!?])\s+", clean)[0] or clean
    return first if len(first) <= 58 else f"{first[:57]}…"


def _classify_skill(name: str, description: str, plugin_dir: str, fm_cat: str) -> str:
    if fm_cat and fm_cat in BUILTIN_CATEGORY_IDS:
        return fm_cat

    n = name.lower()
    d = (description or "").lower()

    if n.startswith("academic-") or n in ("deep-research", "nature-figure", "docx-editor-cn"):
        return "academic-writing"

    if (
        plugin_dir == "scientific-literature"
        or n.startswith(("literature-", "citation-", "paper-", "map-"))
        or n
        in (
            "pubmed-database",
            "clinical-trials-database",
            "openfda-database",
            "dataset-curator",
            "curated-dataset-viewer",
            "predictingthepast",
        )
    ):
        if n in ("uv", "credentials", "workflow-skill-creator"):
            return "system-tools"
        return "literature-research"

    if plugin_dir == "chrome-devtools-plugin" or n == "cua-driver" or "devtools" in n or "debugging" in n or n == "troubleshooting":
        return "browser-debug"

    if (
        n
        in (
            "plugin",
            "agy-customizations",
            "antigravity-guide",
            "mcp-app-development",
            "automation",
            "conversations",
            "run-workflow",
            "generative_ui",
            "permissioned-github",
            "swarm",
            "uv",
            "credentials",
            "workflow-skill-creator",
        )
        or n.startswith("migrate-")
    ):
        return "system-tools"

    if re.search(r"(paper|manuscript|thesis|latex|docx|writing|论文|学术)", d):
        return "academic-writing"
    if re.search(r"(arxiv|pubmed|biorxiv|openalex|citation|literature|clinical|文献|引文)", d):
        return "literature-research"
    if re.search(r"(browser|chrome|devtools|dom|a11y|cookie|lcp|gui|frontend|调试|网页)", d):
        return "browser-debug"
    if re.search(r"(plugin|mcp|workflow|agent|swarm|automation|config|cli|skill)", d):
        return "system-tools"

    return "other"


def _gather_roots(extra_dirs: list[str]) -> list[dict[str, Any]]:
    home = Path.home()
    roots: list[dict[str, Any]] = []

    for base in extra_dirs:
        p = Path(base).expanduser()
        if not p.exists():
            continue
        for sub in (".agents/skills", ".agent/skills", "_agents/skills", "_agent/skills", "skills"):
            cand = p / sub
            if cand.is_dir():
                roots.append({"dir": cand, "source": "workspace", "pluginDir": "", "pluginName": ""})

    global_skills = home / ".gemini" / "config" / "skills"
    if global_skills.is_dir():
        roots.append({"dir": global_skills, "source": "global", "pluginDir": "", "pluginName": ""})

    plugins_dir = home / ".gemini" / "config" / "plugins"
    if plugins_dir.is_dir():
        for entry in sorted(plugins_dir.iterdir()):
            if not entry.is_dir():
                continue
            skills_sub = entry / "skills"
            if not skills_sub.is_dir():
                continue
            plugin_name = entry.name
            manifest = entry / "plugin.json"
            if manifest.is_file():
                try:
                    m = json.loads(manifest.read_text(encoding="utf-8"))
                    plugin_name = m.get("displayName") or m.get("name") or entry.name
                except Exception:
                    pass
            roots.append(
                {
                    "dir": skills_sub,
                    "source": "plugin",
                    "pluginDir": entry.name,
                    "pluginName": str(plugin_name),
                }
            )

    builtin_skills = home / ".gemini" / "antigravity" / "builtin" / "skills"
    if builtin_skills.is_dir():
        roots.append({"dir": builtin_skills, "source": "builtin", "pluginDir": "", "pluginName": ""})

    return roots


def scan_all_skills(extra_dirs: list[str] | None = None) -> list[dict[str, Any]]:
    seen: set[str] = set()
    items: list[dict[str, Any]] = []

    for cmd in BUILTIN_SLASH_COMMANDS:
        seen.add(cmd["id"])
        items.append(
            {
                "id": cmd["id"],
                "name": cmd["name"],
                "shortDesc": cmd["shortDesc"],
                "description": cmd["description"],
                "autoCategory": "slash-commands",
                "source": "slash",
                "pluginName": "Antigravity",
                "filePath": "",
                "kind": "slash_command",
                "searchBlob": f"{cmd['name']} {cmd['shortDesc']} {cmd['description']} antigravity".lower(),
            }
        )

    for root in _gather_roots(extra_dirs or []):
        skills_dir: Path = root["dir"]
        try:
            subdirs = sorted(p for p in skills_dir.iterdir() if p.is_dir())
        except Exception:
            continue

        for sub in subdirs:
            skill_md = sub / "SKILL.md"
            if not skill_md.is_file():
                continue
            try:
                raw = skill_md.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue

            fm, _ = parse_frontmatter(raw)
            if fm.get("disable-slash-command") is True:
                continue

            name = str(fm.get("name") or sub.name).strip()
            if not name or name in seen:
                continue
            seen.add(name)

            desc = str(fm.get("description") or "").strip()
            fm_cat = str(fm.get("category") or "").strip()
            auto_cat = _classify_skill(name, desc, root["pluginDir"], fm_cat)

            items.append(
                {
                    "id": name,
                    "name": name,
                    "shortDesc": _summarize_desc(name, desc),
                    "description": desc or "暂无详细说明",
                    "autoCategory": auto_cat,
                    "source": root["source"],
                    "pluginName": root["pluginName"],
                    "filePath": str(skill_md),
                    "kind": "skill",
                    "searchBlob": f"{name} {_summarize_desc(name, desc)} {desc} {root['pluginName']}".lower(),
                }
            )

    return items


def build_catalog(
    state: dict[str, Any],
    raw_items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if raw_items is None:
        raw_items = scan_all_skills(state.get("extraDirs", []))
    fav_set = set(state.get("favorites", []))
    fav_order = {sid: idx for idx, sid in enumerate(state.get("favorites", []))}
    dis_set = set(state.get("disabledSkills", []))
    custom_cats: list[dict[str, str]] = state.get("customCategories", [])
    custom_cat_ids = {c["id"] for c in custom_cats}
    overrides: dict[str, str] = state.get("skillCategoryOverrides", {})
    usage: dict[str, int] = state.get("usageCounts", {})

    skills: list[dict[str, Any]] = []
    for item in raw_items:
        ov = overrides.get(item["id"], "")
        cat = ov if (ov in BUILTIN_CATEGORY_IDS or ov in custom_cat_ids) else item["autoCategory"]
        blob = item.get("searchBlob")
        if blob is None:
            blob = f"{item['name']} {item['shortDesc']} {item['description']} {item.get('pluginName', '')}".lower()
        skills.append(
            {
                **item,
                "searchBlob": blob,
                "category": cat,
                "isFavorite": item["id"] in fav_set,
                "isDisabled": item["id"] in dis_set,
                "useCount": int(usage.get(item["id"], 0)),
            }
        )

    skills.sort(
        key=lambda s: (
            0 if s["isFavorite"] else 1,
            fav_order.get(s["id"], 999999) if s["isFavorite"] else 0,
            -s["useCount"],
            s["name"].lower(),
        )
    )

    active_skills = [s for s in skills if not s["isDisabled"]]
    counts: dict[str, int] = {}
    for s in active_skills:
        counts[s["category"]] = counts.get(s["category"], 0) + 1

    categories: list[dict[str, Any]] = []
    for cat in BUILTIN_CATEGORIES:
        if cat["id"] == "all":
            cnt = len(active_skills)
        elif cat["id"] == "favorites":
            cnt = sum(1 for s in active_skills if s["isFavorite"])
        else:
            cnt = counts.get(cat["id"], 0)
        categories.append({**cat, "count": cnt})

    for custom in custom_cats:
        categories.append(
            {
                "id": custom["id"],
                "name": custom["name"],
                "icon": custom.get("icon", "folder"),
                "kind": "custom",
                "count": counts.get(custom["id"], 0),
            }
        )

    disabled_count = sum(1 for s in skills if s["isDisabled"])
    if disabled_count > 0:
        categories.append(
            {
                "id": "disabled",
                "name": "已停用",
                "icon": "ban",
                "kind": "virtual",
                "count": disabled_count,
            }
        )

    return {
        "enabled": bool(state.get("enabled", True)),
        "refreshedAt": datetime.now().strftime("%H:%M:%S"),
        "stats": {
            "total": len(skills),
            "active": len(active_skills),
            "favorites": sum(1 for s in active_skills if s["isFavorite"]),
            "disabled": disabled_count,
        },
        "categories": categories,
        "skills": skills,
        "rawItems": raw_items,
    }


def read_skill_detail(
    skill_id: str,
    extra_dirs: list[str] | None = None,
    skill_obj: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    target = (
        skill_obj
        if skill_obj is not None
        else next((s for s in scan_all_skills(extra_dirs or []) if s["id"] == skill_id), None)
    )
    if not target:
        return None
    if target["kind"] == "slash_command":
        return {
            **target,
            "markdown": (
                f"# /{target['name']}\n\n"
                f"{target['shortDesc']}\n\n"
                f"{target['description']}\n\n"
                f"> Antigravity 内置斜杠命令，按 Enter 可直接插入 `/{target['name']} `。"
            ),
        }
    try:
        content = Path(target["filePath"]).read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        content = f"读取失败：{exc}"
    if len(content.encode("utf-8")) > 64 * 1024:
        content = content[:32000] + "\n\n---\n*(文件较大，已截断预览)*"
    return {**target, "markdown": content}
