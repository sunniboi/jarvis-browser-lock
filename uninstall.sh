#!/bin/bash
# Browser-Lock Deinstallieren — stellt originale Launcher wieder her

DESKTOP_DIR="$HOME/.local/share/applications"

for browser in opera chrome firefox chromium; do
    BACKUP="$DESKTOP_DIR/$(ls $DESKTOP_DIR 2>/dev/null | grep "${browser}.*\.original" || true)"
    OVERRIDE="$DESKTOP_DIR/google-chrome.desktop"

    case "$browser" in
      opera)    FILE="opera.desktop" ;;
      chrome)   FILE="google-chrome.desktop" ;;
      firefox)  FILE="firefox.desktop" ;;
      chromium) FILE="chromium-browser.desktop" ;;
    esac

    ORIG="$DESKTOP_DIR/$FILE.original"
    TARGET="$DESKTOP_DIR/$FILE"
    LOCK="$DESKTOP_DIR/browser-lock-$browser.desktop"

    if [ -f "$ORIG" ]; then
        cp "$ORIG" "$TARGET"
        rm -f "$ORIG" "$LOCK"
        echo "✅ $browser wiederhergestellt."
    fi
done

update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
echo "Browser-Lock deinstalliert."
