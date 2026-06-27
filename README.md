# mywiki-wechat-rss-workflow

> 把优质内容从微信里"解放"出来，重新掌控自己的信息流 — 双轨制 WeChat RSS 自动化工作流。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![Maintenance](https://img.shields.io/badge/Maintained%3F-yes-green.svg)](https://github.com/yourname/mywiki-wechat-rss-workflow/graphs/commit-activity)

## 这是什么

一个零依赖、易扩展的微信公众号文章自动化入库工作流。把"哪些公众号有新文章 → 抓取正文 → 写入本地知识库"这条链路拆成 3 个解耦的轨道 (Track A/B/C)，分别解决"找新文章"和"解析正文"两个不同的工程问题。

**核心设计：双轨制**

| 轨道 | 工具 | 解决 |
|---|---|---|
| Track A（发现层） | [wx-mp-rss-core](https://github.com/ditingdapeng/wx-mp-rss-core) | 自动搜 fakeid、批量抓取最近 N 篇 |
| Track B（入库层） | WebFetch + [Defuddle](https://github.com/defuddle/defuddle) | 干净提取正文、生成 Markdown 摘要 |
| Track C（调度器） | subprocess runner | 顺序执行 A→B、写运行日志 |

> 💡 为什么不用单一的 we-mp-rss 完整方案？那些方案要部署 Web 服务 + 数据库 + 容器，对个人用户太重。本项目只交付 5 行代码可运行的核心工具，存储、定时、阅读器由你自由组合。

## 5 分钟上手

### 1. 安装

```bash
git clone https://github.com/yourname/mywiki-wechat-rss-workflow.git
cd mywiki-wechat-rss-workflow
bash install.sh
```

> install.sh 会自动：`pip install -r requirements.txt` + `playwright install firefox` + 干跑验证。

### 2. 配置监控列表

编辑 `config/feeds.json`：

```json
{
  "feeds": [
    { "name": "Datawhale", "count": 5 },
    { "name": "阮一峰的网络日志", "count": 3, "block_keywords": ["广告"] },
    { "name": "机器之心", "count": 5 }
  ]
}
```

### 3. 第一次运行（需扫码登录）

```bash
python3 track_c/orchestrate.py
```

终端会显示二维码，用微信扫码。Token 缓存到 `wx_token.json`（约 3-7 天有效）。

### 4. 安装定时任务

```bash
python3 track_c/orchestrate.py --install-schedule
```

按提示把生成的 `crontab` / `launchd` 行复制粘贴。

## 日常使用

### 跑完整工作流

```bash
python3 track_c/orchestrate.py
```

### 只跑发现层（不抓正文）

```bash
python3 track_a/discover.py
```

发现的新文章追加到 `data/watch_queue.json`。

### 只跑入库层（消费队列）

```bash
python3 track_b/ingest.py --mode queue
```

### 临时入库单篇文章

```bash
python3 track_b/ingest.py --mode urls --urls \
  "https://mp.weixin.qq.com/s?__biz=xxx&mid=123&idx=1&sn=yyy"
```

### 干跑（不实际抓取）

```bash
python3 track_c/orchestrate.py --dry-run
```

## 架构图

```
┌──────────────────────────────────────────────────────────────┐
│                        Track C 调度器                         │
│              orchestrate.py (subprocess runner)              │
└──────────────┬───────────────────────────────────┬───────────┘
               ▼                                   ▼
┌────────────────────────────┐    ┌─────────────────────────────┐
│      Track A: 发现层        │    │      Track B: 入库层         │
│  discover.py               │    │  ingest.py                  │
│  ┌──────────────────────┐  │    │  ┌───────────────────────┐  │
│  │ wx-mp-rss-core       │  │    │  │ WebFetch / Defuddle   │  │
│  │ (Playwright 扫码登录)  │──┼──▶│  │ 头条镜像 fallback     │  │
│  │ 搜索 fakeid           │  │    │  └───────────────────────┘  │
│  │ 抓取最近 N 篇         │  │    │  ↓                          │
│  └──────────────────────┘  │    │  .raw/articles/[slug].md    │
│  ↓                          │    │  wiki/sources/[slug].md      │
│  watch_queue.json           │    │  wiki/index.md 更新         │
└────────────────────────────┘    └─────────────────────────────┘
```

## 目录结构

```
mywiki-wechat-rss-workflow/
├── track_a/
│   └── discover.py              # 公众号发现
├── track_b/
│   └── ingest.py                # 文章入库
├── track_c/
│   └── orchestrate.py           # 调度器
├── config/
│   ├── feeds.json               # 监控列表
│   ├── feeds.yaml               # YAML 格式 (备选)
│   └── workflow.yaml            # 全局参数
├── data/                        # 运行时数据 (.gitignore)
│   ├── watch_queue.json
│   ├── seen_articles.json
│   ├── track_b_state.json
│   ├── health.json
│   └── run_log.jsonl
├── logs/                        # 日志 (.gitignore)
├── schemas/                     # JSON Schema (预留)
├── requirements.txt
├── install.sh
├── LICENSE
├── CHANGELOG.md
├── CONTRIBUTING.md
└── README.md
```

## 关键设计

1. **JSON handoff 解耦** — Track A 与 Track B 通过 `watch_queue.json` 通讯，可以独立调试、独立重试
2. **三层去重** — `seen_articles.json` (Track A 发现) + `track_b_state.json` (Track B 入库) + 文件存在性检查
3. **dry-run 优先** — 所有轨道支持 `--dry-run`，先验证再执行
4. **可手动注入** — `track_b/ingest.py --mode urls --urls <URL>` 临时入库任意 URL
5. **零外部依赖即可跑通** — 纯 Python 标准库 + JSON；wx-mp-rss-core 仅在 Track A 真实运行时需要

## 与其他项目的对比

| 方案 | 部署成本 | 反爬抗性 | 灵活性 | 适用人群 |
|---|---|---|---|---|
| we-mp-rss (完整服务) | 高（Docker + DB） | 中 | 低 | 小团队 |
| **本项目（双轨制）** | **零**（5 行代码） | **中** | **高** | **个人用户** |
| 手动复制粘贴 | 零 | 强 | 强 | 不嫌烦的人 |

## 故障排查

| 现象 | 原因 | 解决 |
|---|---|---|
| `wx_rss` not found | 未安装依赖 | `pip install wx-mp-rss-core` |
| 扫码后仍报未登录 | Token 失效 | `rm wx_token.json` 重跑 |
| WebFetch 拿不到正文 | 微信反爬 | 头条镜像 fallback；或人工复制 |
| watch_queue 累积很多 | Track B 未跑 | `python3 track_b/ingest.py --mode queue` |
| 重复入库 | seen_articles.json 被清 | 一般无需清；如要重新入库再删 |

## 路线图

- [ ] AI 增强（Gemini 摘要/打标，预留接口已就位）
- [ ] `schemas/` JSON Schema 定义（防 watch_queue 格式漂移）
- [ ] GitHub Actions 自动 dry-run 检测
- [ ] 失败通知（邮件 / 飞书 / Slack）
- [ ] Notion / Obsidian 双写适配器

## 贡献

欢迎 PR！请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。所有 issue / PR 使用 Conventional Commits 规范。

## 致谢

- [wx-mp-rss-core](https://github.com/ditingdapeng/wx-mp-rss-core) — 公众号发现核心库
- [we-mp-rss](https://github.com/rachelos/we-mp-rss) — JSON Feed 规范
- [defuddle](https://github.com/defuddle/defuddle) — 网页正文清理
- [Obsidian](https://obsidian.md/) — 推荐 Markdown 阅读器

## 许可证

[MIT License](LICENSE)
