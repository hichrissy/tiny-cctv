#!/bin/bash
# Builds the screensaver, installs it for this user, and starts the helper at login.
#   AUTOSTART_AFTER=300 ./install.sh   seconds of no input before the saver starts while
#                                      caffeinate is running (default 0 = never; macOS starts it itself)
set -euo pipefail
cd "$(dirname "$0")"
AUTOSTART_AFTER="${AUTOSTART_AFTER:-0}"
LABEL=local.tinycctv.helper
SUPPORT="$HOME/Library/Application Support/TinyCCTV"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
PY="$(command -v python3)"

./build.sh
mkdir -p "$HOME/Library/Screen Savers" "$SUPPORT" "$HOME/Library/LaunchAgents"
rm -rf "$HOME/Library/Screen Savers/Tiny CCTV.saver"
# remove an install made under the old name, Tiny Office
launchctl bootout "gui/$(id -u)/local.tinyoffice.helper" 2>/dev/null || true
rm -rf "$HOME/Library/LaunchAgents/local.tinyoffice.helper.plist" "$HOME/Library/Screen Savers/TinyOffice.saver" "$HOME/Library/Application Support/TinyOffice"
cp -R "build/Tiny CCTV.saver" "$HOME/Library/Screen Savers/"
cp helper/tinycctv.py "$SUPPORT/"
# the helper serves the saver's own copy of the page: one copy on disk, not two
rm -f "$SUPPORT/index.html"
ln -s "$HOME/Library/Screen Savers/Tiny CCTV.saver/Contents/Resources/index.html" "$SUPPORT/index.html"

cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key><string>$LABEL</string>
	<key>ProgramArguments</key>
	<array>
		<string>$PY</string>
		<string>$SUPPORT/tinycctv.py</string>
		<string>--autostart-after</string>
		<string>$AUTOSTART_AFTER</string>
	</array>
	<key>RunAtLoad</key><true/>
	<key>KeepAlive</key><true/>
	<key>ProcessType</key><string>Background</string>
	<key>StandardErrorPath</key><string>$SUPPORT/helper.log</string>
	<key>StandardOutPath</key><string>$SUPPORT/helper.log</string>
</dict>
</plist>
PL
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"

echo
echo "Installed. Pick it in System Settings > Screen Saver > Other > Tiny CCTV."
echo "Preview in a browser: http://127.0.0.1:47600/"
