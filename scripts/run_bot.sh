#!/bin/bash
# Startar boten och håller Macen vaken så länge den kör. Körs av schemat (launchd).
cd "$(dirname "$0")/.." || exit 1
if [ -f bot.pid ] && kill -0 "$(cat bot.pid)" 2>/dev/null; then
  echo "$(date '+%F %T') boten kör redan"; exit 0
fi
.venv/bin/python -m bot.app &
pid=$!
echo "$pid" > bot.pid
echo "$(date '+%F %T') boten startad (pid $pid)"
trap 'kill "$pid" 2>/dev/null' TERM INT
command -v caffeinate >/dev/null && caffeinate -i -w "$pid" &
wait "$pid"
rm -f bot.pid
echo "$(date '+%F %T') boten stoppad"
