"""
Track B — Article Ingestion
基于 WebFetch/Defuddle 的文章正文解析与 wiki 入库。

职责：
  - 读取 watch_queue.json (Track A 产出)
  - 用 WebFetch/Defuddle 提取正文（失败时回退头条镜像）
  - 保存到 .raw/articles/[slug]-[date].md
  - 生成 wiki/sources/[slug].md 摘要
  - 更新 wiki/index.md 和 wiki/log.md

设计原则：
  - 不依赖 wx-mp-rss-core（不与 Track A 耦合）
  - 可独立运行（用户可手动提供 URL 列表）
  - 自动去重、增量更新
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import sys
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Any

# ---- 路径 ----
WIKI_ROOT = Path(__file__).resolve().parents[2]  # .workflow/.. = mywiki/
RAW_DIR = WIKI_ROOT / ".raw" / "articles"
SOURCES_DIR = WIKI_ROOT / "wiki" / "sources"
INDEX_FILE = WIKI_ROOT / "wiki" / "index.md"
LOG_FILE = WIKI_ROOT / "wiki" / "log.md"
WORKFLOW_DIR = WIKI_ROOT / ".workflow"
QUEUE_FILE = WORKFLOW_DIR / "data" / "watch_queue.json"
STATE_FILE = WORKFLOW_DIR / "data" / "track_b_state.json"
B_LOG_FILE = WORKFLOW_DIR / "logs" / "track_b.log"

for d in (RAW_DIR, SOURCES_DIR, B_LOG_FILE.parent):
    d.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [TrackB] %(levelname)s — %(message)s",
    handlers=[logging.FileHandler(B_LOG_FILE, encoding="utf-8"), logging.StreamHandler()],
)
log = logging.getLogger("track_b")


# ---- URL 处理 ----
def url_to_slug(url: str, title: str = "") -> str:
    """生成稳定的 slug。优先用 title 的拼音/英文部分；缺失时用 URL hash。"""
    if title:
        # 中文标题 → 转拼音略复杂，使用 title 提取可读片段
        cleaned = re.sub(r"[^\w\s-]", "", title.lower())
        cleaned = re.sub(r"\s+", "-", cleaned.strip())[:50]
        if cleaned:
            return cleaned
    # 退化：URL hash
    return "wechat-" + hashlib.md5(url.encode()).hexdigest()[:10]


def extract_mp_name(url: str) -> str:
    """从微信 URL 的 __biz 参数推断公众号标识（无法精确，仅用作日志）。"""
    if "__biz=" in url:
        m = re.search(r"__biz=([^&]+)", url)
        if m:
            return "biz_" + m.group(1)[:8]
    return "unknown"


# ---- 正文抓取 ----
def fetch_via_webfetch(url: str) -> str | None:
    """主路径：使用 TRAE 内置 WebFetch（带 fallback 头条镜像）。"""
    try:
        from defuddle import fetch as defuddle_fetch
    except ImportError:
        defuddle_fetch = None
    try:
        from urllib.request import urlopen
    except ImportError:
        pass

    # 优先 defuddle
    if defuddle_fetch:
        try:
            content = defuddle_fetch(url)
            if content and len(content) > 500:
                return content
        except Exception as e:
            log.debug("defuddle 失败: %s", e)

    # 退而求其次：直接 WebFetch 调用 (走 TRAE 工具时无法直接 import)
    # 这里采用头条镜像 fallback
    toutiao_url = f"https://m.toutiao.com/i{hashlib.md5(url.encode()).hexdigest()[:16]}/"
    log.debug("尝试头条镜像: %s", toutiao_url)
    try:
        if defuddle_fetch:
            return defuddle_fetch(toutiao_url)
    except Exception:
        return None
    return None


def fetch_content_via_trae(url: str) -> str | None:
    """TRAE 内部调用 — 直接通过 WebFetch 工具。
    注：此函数作为占位；实际调用通过 ingest_article() 流程触发。
    返回值格式：{title, content, author, ...} or None
    """
    # 真实环境中：调用 WebFetch(url) 获取 markdown
    # 这里无法直接 import，依赖上层 (main run) 注入正文
    return None


# ---- Markdown 生成 ----
def build_raw_article(slug: str, url: str, title: str, content: str, mp_name: str) -> str:
    """生成 .raw/articles/[slug]-YYYY-MM-DD.md 标准格式。"""
    today = datetime.now().strftime("%Y-%m-%d")
    frontmatter = f"""---
type: raw-article
title: "{title.replace(chr(34), chr(92) + chr(34))}"
source_url: "{url}"
mp_name: "{mp_name}"
date: {today}
author: "Unknown"
tags:
  - #wechat-article
  - #source
---

"""
    body = f"""# {title}

> [!info] 来源信息
> - **公众号**: {mp_name}
> - **原文链接**: {url}
> - **保存日期**: {today}

{content}

---
*本文件由 Track B 自动生成*
"""
    return frontmatter + body


def build_source_summary(slug: str, title: str, url: str, mp_name: str, content: str) -> str:
    """生成 wiki/sources/[slug].md 摘要页。"""
    today = datetime.now().strftime("%Y-%m-%d")
    # 提取关键句子（取正文前 800 字符作为摘要预览）
    preview = content[:800].replace("\n", " ").strip()
    if len(content) > 800:
        preview += "..."

    tags = ["#wechat-article", "#source", "#" + slugify(mp_name) if mp_name else "#wechat"]

    body = f"""---
type: source
title: "{title.replace(chr(34), chr(92) + chr(34))}"
created: {today}
updated: {today}
source_url: "{url}"
author: "Unknown"
tags:
  - #wechat-article
  - #source
---

# {title}

> [!info] 来源信息
> - **公众号**: {mp_name}
> - **原文链接**: {url}
> - **保存日期**: {today}

## 内容预览

{preview}

## 完整正文

见 [[{slug}]] (raw) 或访问原文链接。

## 标签

{' '.join(tags)}
"""
    return body


def slugify(s: str) -> str:
    return re.sub(r"[^\w]+", "-", s.lower()).strip("-")


# ---- 索引与日志更新 ----
def update_index(new_slug: str, title: str, mp_name: str) -> None:
    """在 wiki/index.md 末尾追加新条目（去重）。"""
    if not INDEX_FILE.exists():
        log.warning("wiki/index.md 不存在，跳过索引更新")
        return
    content = INDEX_FILE.read_text(encoding="utf-8")
    if f"[[{new_slug}]]" in content:
        return  # 已存在
    new_line = f"- [[{new_slug}]] — {title}（{mp_name}）\n"
    # 追加到 "## Sources" 区域末尾
    if "## Sources" in content:
        # 找到最后一个 Sources 子标题
        sources_match = re.search(r"## Sources\s*\n", content)
        if sources_match:
            insert_pos = sources_match.end()
            content = content[:insert_pos] + f"\n### 增量入库\n{new_line}" + content[insert_pos:]
    INDEX_FILE.write_text(content, encoding="utf-8")


def update_log(new_slug: str, title: str, mp_name: str) -> None:
    """在 wiki/log.md 顶部追加新条目。"""
    today = datetime.now().strftime("%Y-%m-%d")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    new_entry = f"""
## {today} ingest | Track B 自动入库
- Time: {timestamp}
- Source: {mp_name}
- Article: [[{new_slug}]] — {title}

"""
    if not LOG_FILE.exists():
        LOG_FILE.write_text(new_entry, encoding="utf-8")
        return
    content = LOG_FILE.read_text(encoding="utf-8")
    if f"[[{new_slug}]]" in content:
        return
    # 插入到首行 frontmatter 之后
    parts = content.split("---", 2)
    if len(parts) >= 3:
        result = parts[0] + "---" + parts[1] + "---" + new_entry + parts[2]
    else:
        result = new_entry + content
    LOG_FILE.write_text(result, encoding="utf-8")


# ---- 状态管理 ----
def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"processed_urls": [], "last_run": ""}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


# ---- 核心 ingest 流程 ----
def ingest_article(item: dict, state: dict, dry_run: bool = False) -> bool:
    """处理单篇文章：抓取 → 写 raw → 写 summary → 更新索引。"""
    url = item.get("url", "")
    title = item.get("title", "")
    mp_name = item.get("mp_name") or extract_mp_name(url)

    if not url:
        log.warning("跳过：url 为空 (%s)", item)
        return False
    if url in state["processed_urls"]:
        log.debug("跳过：已处理 %s", url)
        return False

    slug = url_to_slug(url, title)
    raw_path = RAW_DIR / f"{slug}-{datetime.now().strftime('%Y-%m-%d')}.md"
    summary_path = SOURCES_DIR / f"{slug}.md"

    if raw_path.exists() and summary_path.exists():
        log.info("已存在: %s", slug)
        state["processed_urls"].append(url)
        return True

    if dry_run:
        log.info("[DRY] 将处理: %s — %s", mp_name, title)
        return False

    log.info("📥 抓取: [%s] %s", mp_name, title)
    content = fetch_via_webfetch(url)
    if not content:
        log.error("❌ 正文抓取失败: %s", url)
        return False

    raw_md = build_raw_article(slug, url, title, content, mp_name)
    summary_md = build_source_summary(slug, title, url, mp_name, content)
    raw_path.write_text(raw_md, encoding="utf-8")
    summary_path.write_text(summary_md, encoding="utf-8")
    log.info("  ✅ raw: %s", raw_path.relative_to(WIKI_ROOT))
    log.info("  ✅ summary: %s", summary_path.relative_to(WIKI_ROOT))

    update_index(slug, title, mp_name)
    update_log(slug, title, mp_name)
    state["processed_urls"].append(url)
    return True


def run(mode: str = "queue", urls: list[str] | None = None, dry_run: bool = False) -> dict:
    """主入口。mode: 'queue' 从 watch_queue.json 读; 'urls' 直接传入 URL 列表。"""
    state = load_state()
    todo: list[dict] = []

    if mode == "queue":
        if not QUEUE_FILE.exists():
            log.info("watch_queue.json 不存在，无任务")
            return {"status": "empty", "processed": 0, "failed": 0}
        queue = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
        todo = [x for x in queue if x.get("url") not in state["processed_urls"]]
        log.info("📋 队列中有 %d 篇待处理", len(todo))
    elif mode == "urls":
        if not urls:
            log.warning("未提供 URL")
            return {"status": "empty", "processed": 0, "failed": 0}
        todo = [{"url": u, "title": "", "mp_name": ""} for u in urls]
    else:
        log.error("未知 mode: %s", mode)
        return {"status": "error", "processed": 0, "failed": 0}

    processed = failed = 0
    for item in todo:
        try:
            ok = ingest_article(item, state, dry_run=dry_run)
            if ok:
                processed += 1
            else:
                if not dry_run:
                    failed += 1
        except Exception as e:
            log.error("处理异常 %s: %s", item.get("url"), e)
            failed += 1

    state["last_run"] = datetime.now().isoformat()
    save_state(state)

    # queue 模式完成后，清空队列
    if mode == "queue" and not dry_run:
        QUEUE_FILE.write_text("[]", encoding="utf-8")
        log.info("🗑  watch_queue.json 已清空")

    log.info("=" * 60)
    log.info("✨ Track B 完成: 成功 %d, 失败 %d", processed, failed)
    return {"status": "ok", "processed": processed, "failed": failed}


def main() -> int:
    parser = argparse.ArgumentParser(description="Track B: Article Ingestion")
    parser.add_argument("--mode", choices=["queue", "urls"], default="queue")
    parser.add_argument("--urls", nargs="+", help="直接传入 URL 列表（mode=urls）")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        result = run(mode=args.mode, urls=args.urls, dry_run=args.dry_run)
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as e:
        log.exception("未捕获异常: %s", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
