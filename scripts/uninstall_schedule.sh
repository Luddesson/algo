#!/bin/bash
# Tar bort schemat och stoppar boten.
for name in se.algo.bot.start se.algo.bot.stop; do
  launchctl bootout "gui/$(id -u)/$name" 2>/dev/null || true
  rm -f "$HOME/Library/LaunchAgents/$name.plist"
done
bash "$(dirname "$0")/stop_bot.sh"
echo "Schemat är borttaget."
