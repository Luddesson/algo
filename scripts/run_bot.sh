#!/bin/bash
# Startar boten och håller Macen vaken så länge den kör. Körs av schemat (launchd).
# Kraschar boten startas den om, högst 10 gånger per dag.
cd "$(dirname "$0")/.." || exit 1

running() {  # sant bara om pid-filen pekar på just det här skriptet
  [ -f bot.pid ] && ps -p "$(cat bot.pid)" -o command= 2>/dev/null | grep -q "run_bot.sh"
}
if running; then echo "$(date '+%F %T') boten kör redan"; exit 0; fi
echo $$ > bot.pid

child=""
stopping=0
trap 'stopping=1; [ -n "$child" ] && kill "$child" 2>/dev/null' TERM INT
command -v caffeinate >/dev/null && caffeinate -i -w $$ &

for attempt in 1 2 3 4 5 6 7 8 9 10; do
  .venv/bin/python -m bot.app &
  child=$!
  echo "$(date '+%F %T') boten startad (försök $attempt)"
  wait "$child"; code=$?
  [ "$stopping" = 1 ] && break
  if [ "$code" = 78 ]; then
    echo "$(date '+%F %T') inloggningen hos IG nekades, försöker inte igen (se bot.log)"; break
  fi
  echo "$(date '+%F %T') boten avslutades oväntat (kod $code), startar om om 30 sekunder"
  sleep 30 & wait $!
  [ "$stopping" = 1 ] && break
done
rm -f bot.pid
echo "$(date '+%F %T') boten stoppad"
