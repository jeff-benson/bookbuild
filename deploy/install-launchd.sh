#!/usr/bin/env bash
# Install (or reinstall) the bookbuild web UI as a LaunchAgent.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="com.bookbuild.web"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"

sed -e "s|__REPO__|$REPO|g" -e "s|__HOME__|$HOME|g" \
  "$REPO/deploy/com.bookbuild.web.plist" > "$PLIST"

launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
launchctl bootstrap "$DOMAIN" "$PLIST"
launchctl enable "$DOMAIN/$LABEL"
launchctl kickstart -k "$DOMAIN/$LABEL"

echo "Installed $LABEL"
echo "Plist:   $PLIST"
echo "Logs:    $HOME/Library/Logs/bookbuild-web.log"
echo "         $HOME/Library/Logs/bookbuild-web.err.log"
echo "Stop:    launchctl bootout $DOMAIN/$LABEL"
echo "Start:   launchctl kickstart -k $DOMAIN/$LABEL"
echo
echo "Check the port and address in the log; the default is http://127.0.0.1:8787"
echo "Edit $HOME/.config/bookbuild/web.env to listen on the LAN and set a password."
