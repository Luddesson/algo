#!/bin/bash
# Lägger in schemat på en Mac: start vardagar 14:15, stopp 22:05 (svensk tid).
# Boten sköter själv de exakta handelstiderna (09:30 till 15:45 New York-tid).
set -e
repo="$(cd "$(dirname "$0")/.." && pwd)"
agents="$HOME/Library/LaunchAgents"
logs="$HOME/Library/Logs"
mkdir -p "$agents" "$logs"

write_plist() {  # namn, skript, timme, minut
  local days=""
  for d in 1 2 3 4 5; do
    days+="<dict><key>Weekday</key><integer>$d</integer><key>Hour</key><integer>$3</integer><key>Minute</key><integer>$4</integer></dict>"
  done
  cat > "$agents/$1.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$1</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$repo/scripts/$2</string></array>
<key>StartCalendarInterval</key><array>$days</array>
<key>StandardOutPath</key><string>$logs/algo-bot-schema.log</string>
<key>StandardErrorPath</key><string>$logs/algo-bot-schema.log</string>
</dict></plist>
PLIST
  launchctl bootout "gui/$(id -u)/$1" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$agents/$1.plist"
}

write_plist se.algo.bot.start run_bot.sh 14 15
write_plist se.algo.bot.stop stop_bot.sh 22 5
echo "Schemat är inlagt. Logg: $logs/algo-bot-schema.log"
