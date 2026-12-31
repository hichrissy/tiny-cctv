#!/bin/bash
# Builds build/Tiny CCTV.saver. Needs the Xcode Command Line Tools (xcode-select --install).
set -euo pipefail
cd "$(dirname "$0")"
OUT="build/Tiny CCTV.saver"
rm -rf "$OUT"
mkdir -p "$OUT/Contents/MacOS" "$OUT/Contents/Resources"
xcrun clang -bundle -fobjc-arc -O2 -mmacosx-version-min=11.0 -arch arm64 -arch x86_64 \
  -framework Cocoa -framework ScreenSaver -framework WebKit -framework QuartzCore \
  -o "$OUT/Contents/MacOS/TinyCCTV" saver/TinyCCTVView.m
cp saver/Info.plist "$OUT/Contents/Info.plist"
cp saver/thumbnail.png "saver/thumbnail@2x.png" "$OUT/Contents/Resources/"
python3 tools/inline.py build/index.html
cp build/index.html "$OUT/Contents/Resources/index.html"
codesign --force --sign - "$OUT"
echo "Built $OUT"
