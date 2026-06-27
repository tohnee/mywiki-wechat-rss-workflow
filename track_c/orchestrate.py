"""
Track C — Workflow Orchestrator
双轨制工作流协调器。

职责：
  - 按顺序执行 Track A → Track B
  - 失败时按可恢复性决定重试策略
  - 写入统一的 health.json / run_log.jsonl
  - 支持 dry-run / 单独运行任一轨道
  - 提供 `register_schedule` 接口，让 launchd / cron / schedule 库使用
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

WORKFLOW_DIR = Path(__file__).resolve().parent.parent
TRACK_A = WORKFLOW_DIR / "track_a" / "discover.py"
TRACK_B = WORKFLOW_DIR / "track_b" / "ingest.py"
DATA_DIR = WORKFLOW_DIR / "data"
LOGS_DIR = WORKFLOW_DIR / "logs"
HEALTH_FILE = DATA_DIR / "health.json"
RUN_LOG_FILE = DATA_DIR / "run_log.jsonl"
C_LOG_FILE = LOGS_DIR / "track_c.log"

for d in (DATA_DIR, LOGS_DIR):
    d.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [TrackC] %(levelname)s — %(message)s",
    handlers=[logging.FileHandler(C_LOG_FILE, encoding="utf-8"), logging.StreamHandler()],
)
log = logging.getLogger("track_c")


def run_subprocess(script: Path, args: list[str] | None = None, timeout: int = 600) -> dict:
    """运行一个轨道脚本，返回 {returncode, stdout, stderr}。"""
    cmd = [sys.executable, str(script)] + (args or [])
    log.info("▶️  执行: %s", " ".join(cmd))
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
            cwd=str(WORKFLOW_DIR),
        )
        if result.stdout:
            for line in result.stdout.strip().splitlines()[-10:]:
                log.info("  │ %s", line)
        if result.stderr:
            # stderr 大概率是子进程 INFO 日志被错误路由；仅当包含 ERROR/Traceback 时才视为真警告
            has_real_error = any(
                kw in result.stderr for kw in ("ERROR", "Traceback", "Exception", "FATAL")
            )
            for line in result.stderr.strip().splitlines()[-5:]:
                if has_real_error:
                    log.warning("  ⚠️  %s", line)
                else:
                    log.debug("  │ stderr: %s", line)
        return {
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    except subprocess.TimeoutExpired:
        log.error("⏰ 超时 (%ds): %s", timeout, script.name)
        return {"returncode": 124, "stdout": "", "stderr": "TIMEOUT"}
    except Exception as e:
        log.exception("执行失败: %s", e)
        return {"returncode": 1, "stdout": "", "stderr": str(e)}


def record_run(track: str, status: str, details: dict) -> None:
    """追加一条运行记录到 run_log.jsonl。"""
    entry = {
        "ts": datetime.now().isoformat(),
        "track": track,
        "status": status,
        **details,
    }
    with RUN_LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def update_health(track_a_status: str, track_b_status: str, last_run: str) -> None:
    """更新 health.json — 供外部 dashboard / 监控读取。"""
    HEALTH_FILE.write_text(json.dumps({
        "last_run": last_run,
        "track_a": track_a_status,
        "track_b": track_b_status,
        "queue_file": str((DATA_DIR / "watch_queue.json").relative_to(WORKFLOW_DIR)),
        "queue_count": _count_queue(),
    }, ensure_ascii=False, indent=2), encoding="utf-8")


def _count_queue() -> int:
    qf = DATA_DIR / "watch_queue.json"
    if not qf.exists():
        return 0
    try:
        return len(json.loads(qf.read_text(encoding="utf-8")))
    except json.JSONDecodeError:
        return 0


def orchestrate(skip_a: bool = False, skip_b: bool = False, dry_run: bool = False) -> dict:
    """完整双轨流程。"""
    log.info("=" * 60)
    log.info("Track C: 双轨制工作流启动 — %s", datetime.now().isoformat())
    log.info("=" * 60)

    a_result = b_result = {"returncode": -1, "stdout": "", "stderr": ""}
    a_status = b_status = "skipped"

    if not skip_a:
        log.info("─── Track A: 公众号发现层 ───")
        a_args = ["--dry-run"] if dry_run else []
        a_result = run_subprocess(TRACK_A, a_args, timeout=900)
        a_status = "ok" if a_result["returncode"] == 0 else "failed"
        record_run("A", a_status, {"returncode": a_result["returncode"]})
    else:
        log.info("⏭  跳过 Track A")

    if not skip_b:
        log.info("─── Track B: 文章入库层 ───")
        b_args = ["--mode", "queue"]
        if dry_run:
            b_args.append("--dry-run")
        b_result = run_subprocess(TRACK_B, b_args, timeout=1200)
        b_status = "ok" if b_result["returncode"] == 0 else "failed"
        record_run("B", b_status, {"returncode": b_result["returncode"]})
    else:
        log.info("⏭  跳过 Track B")

    update_health(a_status, b_status, datetime.now().isoformat())
    log.info("=" * 60)
    log.info("✨ 双轨流程完成 — TrackA=%s, TrackB=%s", a_status, b_status)
    log.info("📊 健康状态: %s", HEALTH_FILE.relative_to(WORKFLOW_DIR.parent))

    return {
        "track_a": a_status,
        "track_b": b_status,
        "success": a_status in ("ok", "skipped") and b_status in ("ok", "skipped"),
    }


# ---- 定时任务支持 ----
def install_schedule(platform: str = "auto") -> None:
    """打印安装定时任务的命令。不直接修改系统配置。"""
    py = sys.executable
    c_main = f"{py} {WORKFLOW_DIR / 'track_c' / 'orchestrate.py'}"
    log.info("=" * 60)
    log.info("定时任务安装指南（请复制以下命令到终端）")
    log.info("=" * 60)

    if platform in ("auto", "macos"):
        log.info("macOS — launchd:")
        log.info(f"  # 编辑 ~/Library/LaunchAgents/com.mywiki.wechat-rss.plist")
        log.info(f"  # 添加 ProgramArguments: {py} {WORKFLOW_DIR / 'track_c' / 'orchestrate.py'}")
        log.info(f"  # StartCalendarInterval: Hour=8, Minute=0")
        log.info("")

    if platform in ("auto", "linux"):
        log.info("Linux — crontab:")
        log.info(f'  0 8 * * * {c_main} >> {LOGS_DIR}/cron.log 2>&1')
        log.info("")

    if platform in ("auto", "any"):
        log.info("Python schedule (在常驻进程中):")
        log.info("  from track_c.orchestrate import orchestrate")
        log.info("  import schedule")
        log.info('  schedule.every().day.at("08:00").do(orchestrate)')
        log.info("  while True: schedule.run_pending(); time.sleep(60)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Track C: Workflow Orchestrator")
    parser.add_argument("--skip-a", action="store_true", help="跳过 Track A")
    parser.add_argument("--skip-b", action="store_true", help="跳过 Track B")
    parser.add_argument("--dry-run", action="store_true", help="所有轨道走 dry-run")
    parser.add_argument("--install-schedule", action="store_true", help="打印定时任务安装指南")
    parser.add_argument("--platform", choices=["auto", "macos", "linux", "any"], default="auto")
    args = parser.parse_args()

    if args.install_schedule:
        install_schedule(platform=args.platform)
        return 0

    try:
        result = orchestrate(skip_a=args.skip_a, skip_b=args.skip_b, dry_run=args.dry_run)
        return 0 if result["success"] else 1
    except KeyboardInterrupt:
        return 130
    except Exception as e:
        log.exception("未捕获异常: %s", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
