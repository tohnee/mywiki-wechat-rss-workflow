# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-06-27

### Added
- Track A (发现层): wx-mp-rss-core 封装，支持按公众号名称搜 fakeid + 抓取最近 N 篇
- Track B (入库层): WebFetch + Defuddle 正文解析，自动写 `.raw/articles/` + `wiki/sources/`
- Track C (调度器): 顺序执行 A→B，写 `health.json` + `run_log.jsonl`
- `feeds.json` 监控列表配置（10 个示例公众号）
- `workflow.yaml` 全局参数（含 AI 增强预留接口）
- `--dry-run` / `--skip-a` / `--skip-b` / `--install-schedule` 等 CLI 开关
- 一键安装脚本 `install.sh`
- 5 分钟上手文档（README）
- 故障排查表

### Design
- JSON handoff 解耦 A/B 轨道
- 三层去重（seen_articles + track_b_state + 文件存在性）
- 零外部依赖即可跑通（仅 Track A 真实运行需要 wx-mp-rss-core）
