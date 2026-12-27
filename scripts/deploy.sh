#!/usr/bin/env bash
# 上线到 https://gyang.ai/（Cloudflare Pages 项目 gyang-ai）。用法：scripts/deploy.sh —— 工作区须干净
set -euo pipefail
cd "$(dirname "$0")/.."
[ -z "$(git status --porcelain -- blog site tools scripts)" ] || { echo "工作区不干净，先提交再上线" >&2; exit 1; }
rev=$(git rev-parse --short HEAD)
uv run site/build.py --out dist
root=$PWD
# 在仓外目录跑，免得 wrangler 猜框架
cd "$(mktemp -d)"
WRANGLER_HIDE_BANNER=true npx --yes wrangler@4 pages deploy "$root/dist" \
  --project-name gyang-ai --branch main --commit-hash "$rev" --commit-message "$rev" --commit-dirty=true
