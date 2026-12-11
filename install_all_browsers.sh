#!/bin/bash
# Richtet Jarvis Browser Lock für alle installierten Browser ein.

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LOCK="$SCRIPT_DIR/browser_lock.py"
DESKTOP_DIR="$HOME/.local/share/applications"
mkdir -p "$DESKTOP_DIR"

# Browser-Definitionen: "desktop-datei|Anzeigename|Befehl"
BROWSERS=(
    "opera.desktop|Opera|opera"
    "google-chrome.desktop|Google Chrome|google-chrome"
    "firefox-esr.desktop|Firefox|firefox-esr"
    "chromium.desktop|Chromium|chromium"
    "vivaldi-stable.desktop|Vivaldi|vivaldi"
    "brave-browser.desktop|Brave|brave-browser"
    "microsoft-edge.desktop|Microsoft Edge|microsoft-edge"
)

echo "=== Jarvis Browser Lock — Alle Browser ==="
echo ""

for entry in "${BROWSERS[@]}"; do
    IFS='|' read -r DESKTOP_FILE DISPLAY_NAME CMD <<< "$entry"

    SYSTEM_FILE="/usr/share/applications/$DESKTOP_FILE"
    USER_FILE="$DESKTOP_DIR/$DESKTOP_FILE"
    BACKUP="$DESKTOP_DIR/$DESKTOP_FILE.original"

    # Nur installierte Browser
    if ! command -v "$CMD" &>/dev/null && [ ! -f "$SYSTEM_FILE" ]; then
        continue
    fi

    echo "→ Richte ein: Jarvis Browser Lock $DISPLAY_NAME"

    # Basis: System-Datei kopieren, oder neu anlegen
    if [ -f "$SYSTEM_FILE" ]; then
        cp "$SYSTEM_FILE" "$USER_FILE"
    elif [ -f "$USER_FILE" ]; then
        : # schon vorhanden
    else
        cat > "$USER_FILE" <<EOF
[Desktop Entry]
Version=1.0
Name=Placeholder
Type=Application
Categories=Network;WebBrowser;
EOF
    fi

    # Backup (nur beim ersten Mal)
    if [ ! -f "$BACKUP" ]; then
        cp "$USER_FILE" "$BACKUP"
    fi

    # Name setzen
    sed -i "s|^Name=.*|Name=Jarvis Browser Lock $DISPLAY_NAME|" "$USER_FILE"

    # Alle Exec-Zeilen auf unser Script umleiten
    sed -i "s|^Exec=.*|Exec=python3 $LOCK|" "$USER_FILE"
    sed -i "s|^TryExec=.*|TryExec=python3|" "$USER_FILE"

    # Browser-Name in Konfiguration speichern (für Profil-Löschung)
    # Jeder Browser bekommt eigene State-Datei über Umgebungsvariable
    # Wir nutzen eine gemeinsame Config mit Liste aller Browser
    echo "   ✅ Jarvis Browser Lock $DISPLAY_NAME"
done

# Desktop-Datenbank aktualisieren
update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true

echo ""
echo "=== Alle Browser eingerichtet ==="
echo ""
echo "Im Dash: Browser entfernen und über App-Übersicht neu suchen."
echo "Dort erscheinen sie jetzt als 'Jarvis Browser Lock <Name>'."
echo ""
echo "Watchdog installieren (Schutz nach Updates):"
echo "  bash $SCRIPT_DIR/install_watchdog.sh"
