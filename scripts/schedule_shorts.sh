#!/usr/bin/env bash
# Prepares 3 YouTube Shorts and schedules them on YouTube, 3 hours apart.
# Run it at any time of day; YouTube publishes the videos at the scheduled times.
#
#   scripts/schedule_shorts.sh                    # first Short ~1 hour from now
#   scripts/schedule_shorts.sh --start 18:00      # first at 18:00, then 21:00, 00:00
#   scripts/schedule_shorts.sh --count 2 --gap 4  # any option of src/schedule_batch.py
#
# Output is shown and also saved to logs/schedule-<date>.log.
set -u

cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
log="logs/schedule-$(date +%Y%m%d-%H%M%S).log"

# Keep the computer from sleeping while videos are made and uploaded.
inhibit=()
command -v systemd-inhibit >/dev/null && inhibit=(systemd-inhibit --what=sleep:idle --who=MoneyPrinterV2 --why="Uploading YouTube Shorts")

"${inhibit[@]}" flock -n /tmp/mpv2-youtube.lock venv/bin/python src/schedule_batch.py "$@" 2>&1 | tee "$log"
status=${PIPESTATUS[0]}
if [ "$status" -eq 1 ] && ! grep -q "SUMMARY\|nothing to schedule\|No pending" "$log"; then
    echo "Another MoneyPrinterV2 run may be in progress (lock held), or it failed early. See $log"
fi
exit "$status"
