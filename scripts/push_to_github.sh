#!/usr/bin/env bash
# 一键把当前目录推到 GitHub（在 price-power-agent 目录下执行）。
#
# 用法一（已建好仓库，推荐）：
#   bash scripts/push_to_github.sh git@github.com:<你的账号>/price-power-agent.git
#   bash scripts/push_to_github.sh https://github.com/<你的账号>/price-power-agent.git
#
# 用法二（本机装了 gh CLI，自动建仓库）：
#   bash scripts/push_to_github.sh --create price-power-agent --public
#
# 脚本不保存任何凭证，走你本机已有的 git 凭证。

set -euo pipefail
cd "$(dirname "$0")/.."

REMOTE=""

if [[ "${1:-}" == "--create" ]]; then
  NAME="${2:-price-power-agent}"
  VIS="${3:---public}"
  if ! command -v gh >/dev/null 2>&1; then
    echo "未检测到 gh CLI。请先在 GitHub 网页建好仓库，再用："
    echo "  bash scripts/push_to_github.sh git@github.com:<你的账号>/${NAME}.git"
    exit 1
  fi
  git init -q 2>/dev/null || true
  git checkout -b main 2>/dev/null || git branch -M main
  git add -A
  git commit -q -m "chore: price-power-agent 初始化" 2>/dev/null || echo "无可提交改动"
  gh repo create "$NAME" "$VIS" --source=. --remote=origin --push
  gh repo view "$NAME" --web
  exit 0
fi

REMOTE="${1:-}"
if [[ -z "$REMOTE" ]]; then
  echo "缺少仓库地址。示例："
  echo "  bash scripts/push_to_github.sh git@github.com:<你的账号>/price-power-agent.git"
  exit 1
fi

# 1. 初始化本地仓库（已有则跳过）
if [[ ! -d .git ]]; then
  git init -q
fi
git checkout -b main 2>/dev/null || git branch -M main

# 2. 提交（沿用你本机已有的 git 身份，不覆盖全局配置）
git add -A
if git diff --cached --quiet; then
  echo "没有需要提交的改动"
else
  git commit -q -m "chore: price-power-agent 初始化（Prompt + 可执行仿真引擎 + CI）"
  echo "已提交本地改动"
fi

# 3. 绑定 remote 并推送
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$REMOTE"
else
  git remote add origin "$REMOTE"
fi
git push -u origin main

echo
echo "完成。仓库地址：${REMOTE%.git}"
