#!/bin/bash
# Stoppar boten. Öppna positioner har boten redan stängt 15:45 New York-tid.
cd "$(dirname "$0")/.." || exit 1
if [ -f bot.pid ] && ps -p "$(cat bot.pid)" -o command= 2>/dev/null | grep -q "run_bot.sh"; then
  kill "$(cat bot.pid)" && echo "$(date '+%F %T') stoppsignal skickad"
else
  echo "$(date '+%F %T') boten körde inte"
  rm -f bot.pid
fi
