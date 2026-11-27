#!/usr/bin/env bash
# Generates and uploads one YouTube Short. Meant to be called from crontab.
#
# Usage: scripts/run_scheduled_short.sh <account_uuid> <ollama_model> <queue|news|auto>
#   queue - next topic from topics.txt (falls back to news)
#   news  - latest AI news story picked by Gemini (falls back to topics.txt)
#   auto  - idea generated from the account niche
#
# Output is appended to logs/youtube-cron.log. A lock prevents overlapping runs,
# which would otherwise fight over the same Firefox profile.
set -u

cd "$(dirname "$0")/.." || exit 1
mkdir -p logs

exec flock -n /tmp/mpv2-youtube.lock \
    venv/bin/python src/cron.py youtube "$1" "$2" "${3:-auto}" \
    >> logs/youtube-cron.log 2>&1
