"""
Track A — WeChat Feed Discovery
基于 wx-mp-rss-core 的公众号文章发现层。

职责：
  - 登录微信公众平台（Playwright 扫码）
  - 搜索目标公众号 fakeid
  - 拉取最近 N 篇文章元数据
  - 输出 watch_queue.json 给 Track B 消费

不负责：抓取正文、解析 HTML、入库 wiki（这些归 Track B）。
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# ---- 配置 ----
WORKFLOW_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = WORKFLOW_DIR / "config"
DATA_DIR = WORKFLOW_DIR / "data"
LOGS_DIR = WORKFLOW_DIR / "logs"
FEEDS_FILE = CONFIG_DIR / "feeds.json"
QUEUE_FILE = DATA_DIR / "watch_queue.json"
SEEN_FILE = DATA_DIR / "seen_articles.json"
LOG_FILE = LOGS_DIR / "track_a.log"

for d in (DATA_DIR, LOGS_DIR):
    d.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [TrackA] %(levelname)s — %(message)s",
    handlers=[logging.FileHandler(LOG_FILE, encoding="utf-8"), logging.StreamHandler()],
)
log = logging.getLogger("track_a")


@dataclass
class FeedItem:
    """单篇文章元数据。"""
    url: str
    title: str
    mp_name: str
    mp_fakeid: str
    publish_time: int
    author: str = ""
    digest: str = ""
    cover: str = ""
    found_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_feeds_config() -> list[dict]:
    """读取 feeds.json — 用户关注列表。"""
    if not FEEDS_FILE.exists():
        log.warning("feeds.json 不存在，使用空列表。请在 %s 中配置关注的公众号。", FEEDS_FILE)
        return []
    try:
        cfg = json.loads(FEEDS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        log.error("feeds.json 解析失败: %s", e)
        return []
    feeds = cfg.get("feeds", [])
    # 类型规整：count 转为 int, keywords 转为 list
    for f in feeds:
        if "count" in f:
            try:
                f["count"] = int(f["count"])
            except (ValueError, TypeError):
                f["count"] = 10
        else:
            f["count"] = 10
        f.setdefault("require_keywords", [])
        f.setdefault("block_keywords", [])
    return feeds


def load_seen() -> set[str]:
    """已入库文章 URL 集合（去重依据）。"""
    if not SEEN_FILE.exists():
        return set()
    try:
        return set(json.loads(SEEN_FILE.read_text(encoding="utf-8")))
    except json.JSONDecodeError:
        return set()


def save_seen(seen: set[str]) -> None:
    SEEN_FILE.write_text(json.dumps(sorted(seen), ensure_ascii=False, indent=2), encoding="utf-8")


def discover_one(mp: Any, feed: dict) -> list[FeedItem]:
    """对单个公众号：搜索 fakeid → 抓取最新 count 篇 → 转换为 FeedItem。"""
    name = feed["name"]
    count = feed.get("count", 10)
    require_keywords = feed.get("require_keywords", []) or []
    block_keywords = feed.get("block_keywords", []) or []

    fakeid = mp.get_feed_fakeid(name)
    if not fakeid:
        log.warning("⚠️  未找到公众号: %s（请检查名称）", name)
        return []

    log.info("🔍 %s (fakeid=%s) — 抓取最近 %d 篇", name, fakeid[:8] + "...", count)
    try:
        raw_articles = mp.fetch_articles(fakeid=fakeid, count=count)
    except Exception as e:
        log.error("❌ 抓取失败 %s: %s", name, e)
        return []

    items: list[FeedItem] = []
    now = datetime.now(timezone.utc).isoformat()
    for art in raw_articles:
        url = art.get("url") or art.get("link", "")
        if not url:
            continue
        title = art.get("title", "")
        if require_keywords and not any(kw in title for kw in require_keywords):
            continue
        if any(kw in title for kw in block_keywords):
            continue
        items.append(FeedItem(
            url=url,
            title=title,
            mp_name=name,
            mp_fakeid=fakeid,
            publish_time=art.get("publish_time", 0),
            author=art.get("author", ""),
            digest=art.get("digest", ""),
            cover=art.get("cover", ""),
            found_at=now,
        ))
    log.info("  ✅ 命中 %d 篇（已过滤关键词）", len(items))
    return items


def push_to_queue(items: list[FeedItem], seen: set[str]) -> tuple[list[FeedItem], int]:
    """把新文章追加到 watch_queue.json，返回 (新加入的, 已存在的)。"""
    new_items = [it for it in items if it.url not in seen]
    skipped = len(items) - len(new_items)
    if not new_items:
        return [], skipped

    queue: list[dict] = []
    if QUEUE_FILE.exists():
        try:
            queue = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            queue = []

    # 追加新文章到队列，去重
    existing_urls = {x.get("url") for x in queue}
    for it in new_items:
        if it.url not in existing_urls:
            queue.append(it.to_dict())
            existing_urls.add(it.url)
            seen.add(it.url)

    QUEUE_FILE.write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")
    save_seen(seen)
    return new_items, skipped


def run(dry_run: bool = False) -> dict:
    """主入口。dry_run=True 时只打印，不写文件、不调用微信接口。"""
    log.info("=" * 60)
    log.info("Track A: WeChat Feed Discovery — %s", datetime.now().isoformat())
    feeds = load_feeds_config()
    if not feeds:
        log.warning("feeds.yaml 为空，无可监控的公众号。")
        return {"status": "empty", "new": 0, "skipped": 0}
    log.info("📋 监控列表: %d 个公众号", len(feeds))

    if dry_run:
        for f in feeds:
            log.info("  - %s (count=%d, require=%s, block=%s)",
                     f.get("name"), f.get("count", 10),
                     f.get("require_keywords", []), f.get("block_keywords", []))
        return {"status": "dry-run", "new": 0, "skipped": 0}

    # 真实运行：尝试导入 wx-mp-rss-core
    try:
        from wx_rss import WeChatMP
    except ImportError:
        log.error("❌ 未安装 wx-mp-rss-core，请运行: pip install wx-mp-rss-core")
        log.error("   并安装 Playwright 浏览器: python -m playwright install firefox")
        return {"status": "no-deps", "new": 0, "skipped": 0}

    seen = load_seen()
    all_new: list[FeedItem] = []
    total_skipped = 0

    with WeChatMP() as mp:
        if not mp._is_logged_in:
            log.info("🔐 需要登录 — 请在终端扫码")
            mp.login()

        for feed in feeds:
            items = discover_one(mp, feed)
            new_items, skipped = push_to_queue(items, seen)
            all_new.extend(new_items)
            total_skipped += skipped

    log.info("=" * 60)
    log.info("✨ 完成: 新增 %d 篇到 watch_queue, 跳过 %d 篇已存在", len(all_new), total_skipped)
    if all_new:
        for it in all_new[:5]:
            log.info("  + [%s] %s", it.mp_name, it.title)
        if len(all_new) > 5:
            log.info("  ... 还有 %d 篇", len(all_new) - 5)
    return {"status": "ok", "new": len(all_new), "skipped": total_skipped}


def main() -> int:
    parser = argparse.ArgumentParser(description="Track A: WeChat Feed Discovery")
    parser.add_argument("--dry-run", action="store_true", help="只读配置，不实际抓取")
    args = parser.parse_args()
    try:
        result = run(dry_run=args.dry_run)
        return 0 if result["status"] != "no-deps" else 1
    except KeyboardInterrupt:
        log.warning("用户中断")
        return 130
    except Exception as e:
        log.exception("未捕获异常: %s", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
