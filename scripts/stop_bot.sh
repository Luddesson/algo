#!/bin/bash
# Stoppar boten. Öppna positioner har boten redan stängt 15:45 New York-tid.
cd "$(dirname "$0")/.." || exit 1
if [ -f bot.pid ] && kill "$(cat bot.pid)" 2>/dev/null; then
  echo "$(date '+%F %T') stoppsignal skickad"
else
  echo "$(date '+%F %T') boten körde inte"
fi
rm -f bot.pid
