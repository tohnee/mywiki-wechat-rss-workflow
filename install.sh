#!/usr/bin/env bash
# install.sh — MyWiki WeChat RSS 工作流一键安装
# 用法：bash .workflow/install.sh

set -e

WORKFLOW_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WIKI_ROOT="$(cd "$WORKFLOW_DIR/.." && pwd)"

echo "════════════════════════════════════════════════════════════"
echo "  MyWiki WeChat RSS 工作流 — 一键安装"
echo "════════════════════════════════════════════════════════════"
echo ""
echo "  工作流目录: $WORKFLOW_DIR"
echo "  Wiki 根目录: $WIKI_ROOT"
echo ""

# 1. 检查 Python
PY=${PYTHON:-python3}
if ! command -v $PY &> /dev/null; then
    echo "❌ 未找到 python3，请先安装 Python 3.8+"
    exit 1
fi
echo "✅ Python: $($PY --version)"

# 2. 安装 pip 依赖
echo ""
echo "▶  安装 Python 依赖..."
cd "$WORKFLOW_DIR"
$PY -m pip install --break-system-packages -r requirements.txt 2>&1 | tail -3 || \
$PY -m pip install -r requirements.txt 2>&1 | tail -3

# 3. 安装 Playwright 浏览器
echo ""
echo "▶  安装 Playwright 浏览器（首次运行需要）..."
$PY -m playwright install firefox 2>&1 | tail -3 || echo "⚠️  Playwright 浏览器安装失败，可能需要手动安装"

# 4. 验证安装
echo ""
echo "▶  验证安装..."
$PY -c "import yaml; print('✅ pyyaml')" 2>&1 || echo "❌ pyyaml 未安装"
$PY -c "import wx_rss; print('✅ wx-mp-rss-core')" 2>&1 || echo "❌ wx-mp-rss-core 未安装"
$PY -c "import defuddle; print('✅ defuddle')" 2>&1 || echo "❌ defuddle 未安装"

# 5. 干跑一次
echo ""
echo "▶  干跑 Track A 验证配置..."
$PY track_a/discover.py --dry-run

echo ""
echo "════════════════════════════════════════════════════════════"
echo "  ✅ 安装完成！"
echo "════════════════════════════════════════════════════════════"
echo ""
echo "下一步："
echo "  1. 编辑 config/feeds.yaml，添加你关注的公众号"
echo "  2. 跑一次完整工作流（需扫码登录）："
echo "     $PY track_c/orchestrate.py"
echo "  3. 安装定时任务："
echo "     $PY track_c/orchestrate.py --install-schedule"
echo ""
