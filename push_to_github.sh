#!/usr/bin/env bash
# Usage: ./push_to_github.sh https://github.com/aumis18/xava-btc-paper-desk.git
set -euo pipefail
URL="${1:?repo url}"
grep -rIl "$(head -c 20 /home/box/.xava/key 2>/dev/null || echo NOKEY_PLACEHOLDER_X)" . --exclude-dir=.git && { echo "KEY FOUND, abort"; exit 1; } || true
git remote remove origin 2>/dev/null || true
git remote add origin "$URL"
git branch -M main
git push -u origin main
