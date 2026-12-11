#!/bin/bash
# Wird von systemd aufgerufen wenn ein Browser-Update das .desktop überschreibt.
# Stellt den Browser-Lock-Override sofort wieder her.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LOCK_SCRIPT="$SCRIPT_DIR/browser_lock.py"
DESKTOP_DIR="$HOME/.local/share/applications"
CONFIG="$HOME/.config/browser-lock/config.json"
LOG="$HOME/.config/browser-lock/watchdog.log"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG"; }

# Konfiguration lesen
if [ ! -f "$CONFIG" ]; then
    log "Keine Konfiguration gefunden — Watchdog inaktiv."
    exit 0
fi

BROWSER=$(python3 -c "import json; d=json.load(open('$CONFIG')); print(d.get('browser',''))" 2>/dev/null)
if [ -z "$BROWSER" ]; then
    log "Kein Browser in Konfiguration — Watchdog inaktiv."
    exit 0
fi

# Alle bekannten Browser prüfen
ALL_DESKTOPS=(
    "opera.desktop|Opera"
    "google-chrome.desktop|Google Chrome"
    "firefox-esr.desktop|Firefox"
    "chromium.desktop|Chromium"
    "vivaldi-stable.desktop|Vivaldi"
    "brave-browser.desktop|Brave"
    "microsoft-edge.desktop|Microsoft Edge"
)

for entry in "${ALL_DESKTOPS[@]}"; do
    IFS='|' read -r FILE DISPLAY_NAME <<< "$entry"
    SYSTEM_DESKTOP="/usr/share/applications/$FILE"
    USER_DESKTOP="$DESKTOP_DIR/$FILE"

    [ -f "$USER_DESKTOP" ] || continue
    grep -q "browser_lock.py" "$USER_DESKTOP" 2>/dev/null && continue

    # Override fehlt — wiederherstellen
    if [ -f "$SYSTEM_DESKTOP" ]; then
        cp "$SYSTEM_DESKTOP" "$USER_DESKTOP"
    fi
    sed -i "s|^Name=.*|Name=Jarvis Browser Lock $DISPLAY_NAME|" "$USER_DESKTOP"
    sed -i "s|^Exec=.*|Exec=python3 $LOCK_SCRIPT|" "$USER_DESKTOP"
    sed -i "s|^TryExec=.*|TryExec=python3|" "$USER_DESKTOP"
    update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
    log "✅ Jarvis Browser Lock $DISPLAY_NAME nach Update wiederhergestellt."
done
exit 0

# (legacy single-browser path — nicht mehr erreicht)
case "$BROWSER" in
  opera)    FILE="opera.desktop"            ;;
  chrome)   FILE="google-chrome.desktop"    ;;
  firefox)  FILE="firefox.desktop"          ;;
  chromium) FILE="chromium-browser.desktop" ;;
  *)        log "Unbekannter Browser: $BROWSER"; exit 0 ;;
esac

SYSTEM_DESKTOP="/usr/share/applications/$FILE"
USER_DESKTOP="$DESKTOP_DIR/$FILE"

# Prüfen ob unser Override noch aktiv ist
if grep -q "browser_lock.py" "$USER_DESKTOP" 2>/dev/null; then
    log "Override für $BROWSER ist noch aktiv — nichts zu tun."
    exit 0
fi

# Override wiederherstellen
mkdir -p "$DESKTOP_DIR"
if [ -f "$SYSTEM_DESKTOP" ]; then
    cp "$SYSTEM_DESKTOP" "$USER_DESKTOP"
    sed -i "s|^Exec=.*|Exec=python3 $LOCK_SCRIPT|" "$USER_DESKTOP"
    # Name anpassen damit der Nutzer sieht dass der Schutz aktiv ist
    sed -i "s|^Name=.*|Name=${BROWSER^} (gesichert)|" "$USER_DESKTOP"
    update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
    log "✅ Override für $BROWSER nach Update wiederhergestellt."
else
    # Kein System-Desktop-File? Eigenes anlegen
    cat > "$USER_DESKTOP" <<EOF
[Desktop Entry]
Version=1.0
Name=${BROWSER^} (gesichert)
Comment=Browser mit Passwortschutz
Exec=python3 $LOCK_SCRIPT
Icon=$BROWSER
Terminal=false
Type=Application
Categories=Network;WebBrowser;
EOF
    update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
    log "✅ Eigener Override für $BROWSER angelegt."
fi
