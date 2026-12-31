#!/bin/bash
LABEL=local.tinycctv.helper
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
rm -rf "$HOME/Library/Screen Savers/Tiny CCTV.saver" "$HOME/Library/Application Support/TinyCCTV"
echo "Tiny CCTV removed."
