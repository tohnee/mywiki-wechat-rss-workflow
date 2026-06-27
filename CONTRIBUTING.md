# Contributing

感谢你愿意为 `mywiki-wechat-rss-workflow` 贡献代码！

## 提交规范

本项目使用 [Conventional Commits](https://www.conventionalcommits.org/) 规范：

```
<type>(<scope>): <subject>

<body>

<footer>
```

**Type 列表：**
- `feat` — 新功能
- `fix` — Bug 修复
- `docs` — 仅文档改动
- `style` — 不影响代码含义（格式、空格等）
- `refactor` — 既不是新功能也不是 bug 修复的代码改动
- `perf` — 性能优化
- `test` — 添加或修正测试
- `chore` — 工具/构建/CI 改动

**示例：**
```
feat(track_a): 支持按关键词组组合过滤文章
fix(track_b): WebFetch 超时后未清理残留文件
docs: 补充 Track A 失败排查步骤
```

## PR 流程

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feat/my-feature`)
3. 提交改动 (`git commit -m 'feat: ...'`)
4. 推送到 Fork (`git push origin feat/my-feature`)
5. 创建 PR，描述：
   - **What** — 改了什么
   - **Why** — 为什么改
   - **How to test** — 怎么测试

## 本地开发

```bash
git clone https://github.com/yourname/mywiki-wechat-rss-workflow.git
cd mywiki-wechat-rss-workflow
pip install -r requirements.txt
python3 -m playwright install firefox

# 干跑验证
python3 track_a/discover.py --dry-run
python3 track_c/orchestrate.py --dry-run
```

## 代码风格

- Python: PEP 8
- 缩进: 4 空格
- 行宽: 100 字符
- Docstring: Google 风格
- Type hints: 鼓励使用

## 行为准则

- 友善、包容、专业
- 尊重不同观点
- 建设性反馈
- 聚焦技术本身

## 报告问题

用 [GitHub Issues](https://github.com/yourname/mywiki-wechat-rss-workflow/issues) 报告问题，请提供：
- 复现步骤
- 期望行为
- 实际行为
- 环境信息（Python 版本、操作系统、wx-mp-rss-core 版本）
- 相关日志片段
