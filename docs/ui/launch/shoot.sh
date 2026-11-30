#!/bin/sh
# 시안 캡처: sh docs/ui/launch/shoot.sh ga  (크롬 헤드리스, 지어낸 예시만)
C="${CHROME:-/c/Program Files/Google/Chrome/Application/chrome.exe}"
D="$(cd "$(dirname "$0")" && pwd -W 2>/dev/null || pwd)"
P="${TEMP:-/tmp}/pp-shoot-profile"
for f in "$@"; do
  for s in first result panel; do
    h=1100; [ "$s" = panel ] && h=960
    "$C" --headless=new --disable-gpu --no-first-run --user-data-dir="$P" --hide-scrollbars --allow-file-access-from-files \
      --window-size=1366,$h --screenshot="$D/$f-$s-pc.png" "file:///$D/$f.html?s=$s" 2>/dev/null
  done
  "$C" --headless=new --disable-gpu --no-first-run --user-data-dir="$P" --hide-scrollbars --allow-file-access-from-files \
    --window-size=480,1550 --screenshot="$D/$f-result-mobile.png" "file:///$D/frame.html?f=$f&s=result" 2>/dev/null
done
