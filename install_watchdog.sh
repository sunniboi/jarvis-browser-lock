#!/bin/bash
# Installiert den systemd Watchdog für Browser-Lock
# Überwacht Browser-Desktop-Dateien und stellt den Schutz nach Updates wieder her.

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
WATCHDOG_SCRIPT="$SCRIPT_DIR/watchdog.sh"
SYSTEMD_DIR="$HOME/.config/systemd/user"
CONFIG="$HOME/.config/browser-lock/config.json"

chmod +x "$WATCHDOG_SCRIPT"

if [ ! -f "$CONFIG" ]; then
    echo "❌ Browser-Lock noch nicht eingerichtet."
    echo "   Zuerst ausführen: python3 $SCRIPT_DIR/browser_lock.py --setup"
    exit 1
fi

BROWSER=$(python3 -c "import json; d=json.load(open('$CONFIG')); print(d.get('browser',''))" 2>/dev/null)
if [ -z "$BROWSER" ]; then
    echo "❌ Kein Browser in der Konfiguration gefunden."
    exit 1
fi

case "$BROWSER" in
  opera)    WATCH_FILE="/usr/share/applications/opera.desktop" ;;
  chrome)   WATCH_FILE="/usr/share/applications/google-chrome.desktop" ;;
  firefox)  WATCH_FILE="/usr/share/applications/firefox.desktop" ;;
  chromium) WATCH_FILE="/usr/share/applications/chromium-browser.desktop" ;;
  *)        WATCH_FILE="$HOME/.local/share/applications/${BROWSER}.desktop" ;;
esac

mkdir -p "$SYSTEMD_DIR"

# ── .path Unit: überwacht die Desktop-Datei auf Änderungen ──────────────────
cat > "$SYSTEMD_DIR/browser-lock-watchdog.path" <<EOF
[Unit]
Description=Browser-Lock Watchdog — überwacht Browser Desktop-Dateien
After=default.target

[Path]
PathChanged=$WATCH_FILE
PathChanged=$HOME/.local/share/applications/$BROWSER.desktop
Unit=browser-lock-watchdog.service

[Install]
WantedBy=default.target
EOF

# ── .service Unit: führt das Watchdog-Script aus ─────────────────────────────
cat > "$SYSTEMD_DIR/browser-lock-watchdog.service" <<EOF
[Unit]
Description=Browser-Lock Watchdog — stellt Override nach Browser-Update wieder her

[Service]
Type=oneshot
ExecStart=/bin/bash $WATCHDOG_SCRIPT
StandardOutput=journal
StandardError=journal
EOF

# ── Aktivieren ────────────────────────────────────────────────────────────────
systemctl --user daemon-reload
systemctl --user enable --now browser-lock-watchdog.path

echo ""
echo "✅ Browser-Lock Watchdog aktiv!"
echo ""
echo "Status prüfen:      systemctl --user status browser-lock-watchdog.path"
echo "Log anzeigen:       cat ~/.config/browser-lock/watchdog.log"
echo "Watchdog stoppen:   systemctl --user disable --now browser-lock-watchdog.path"
echo ""
echo "Der Schutz wird jetzt automatisch nach jedem Browser-Update wiederhergestellt."
