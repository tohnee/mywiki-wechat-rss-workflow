#!/usr/bin/env bash
# push-to-github.sh — 一键推送到 GitHub
# 用法：bash push-to-github.sh <github-username> [repo-name]
#
# 前置条件：
#   1. 已安装 gh CLI（brew install gh 或官网下载）
#   2. 已通过 gh auth login 完成认证
#   3. 本地仓库已 commit（v0.1.0）

set -e

USERNAME="${1:-yourname}"
REPO_NAME="${2:-mywiki-wechat-rss-workflow}"
DESCRIPTION="双轨制 WeChat RSS 自动化工作流 — Track A 发现 + Track B 入库"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "════════════════════════════════════════════════════════════"
echo "  推送 mywiki-wechat-rss-workflow 到 GitHub"
echo "════════════════════════════════════════════════════════════"
echo "  GitHub 用户: $USERNAME"
echo "  仓库名:      $REPO_NAME"
echo "════════════════════════════════════════════════════════════"
echo ""

# 1. 检查 gh CLI
if ! command -v gh &> /dev/null; then
    echo "❌ 未找到 gh CLI"
    echo "   安装方法：brew install gh"
    echo "   或下载:   https://cli.github.com/"
    exit 1
fi
echo "✅ gh CLI: $(gh --version | head -1)"

# 2. 检查认证
if ! gh auth status &> /dev/null; then
    echo "❌ 未登录 GitHub"
    echo "   请先运行: gh auth login"
    exit 1
fi
echo "✅ GitHub 认证: $(gh api user --jq .login)"

# 3. 创建 GitHub 仓库（如果不存在）
echo ""
echo "▶  创建 GitHub 仓库..."
if gh repo view "$USERNAME/$REPO_NAME" &> /dev/null; then
    echo "   ⚠️  仓库已存在，跳过创建"
else
    gh repo create "$REPO_NAME" \
        --public \
        --description "$DESCRIPTION" \
        --source "$SCRIPT_DIR" \
        --remote=origin
    echo "   ✅ 仓库已创建: https://github.com/$USERNAME/$REPO_NAME"
fi

# 4. 推送到 main
echo ""
echo "▶  推送到 main 分支..."
cd "$SCRIPT_DIR"
git push -u origin main
echo "   ✅ 推送完成"

# 5. 验证
echo ""
echo "▶  验证..."
echo "   仓库 URL: https://github.com/$USERNAME/$REPO_NAME"
gh repo view "$USERNAME/$REPO_NAME" --web

echo ""
echo "════════════════════════════════════════════════════════════"
echo "  ✅ 全部完成！"
echo "════════════════════════════════════════════════════════════"
echo ""
echo "后续可选操作："
echo "  1. 在 GitHub 上完善 repo description / topics / website"
echo "  2. 添加 GitHub Actions（README 提到的 CI 留待后续）"
echo "  3. 邀请协作者"
echo "  4. 设置 About 中的 Topics: wechat, rss, automation, obsidian, defuddle"
