#!/bin/bash
# Browser-Lock Installer
# Ersetzt den Desktop-Launcher des gewählten Browsers durch den Lock-Wrapper.

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LOCK_SCRIPT="$SCRIPT_DIR/browser_lock.py"
DESKTOP_DIR="$HOME/.local/share/applications"
mkdir -p "$DESKTOP_DIR"

echo "=== Browser-Lock Installer ==="
echo ""
echo "Welchen Browser möchtest du sichern?"
echo "  1) Opera"
echo "  2) Google Chrome"
echo "  3) Firefox"
echo "  4) Chromium"
echo ""
read -rp "Wahl [1-4]: " choice

case "$choice" in
  1) BROWSER="opera";    DESKTOP_FILE="opera.desktop"    ;;
  2) BROWSER="chrome";   DESKTOP_FILE="google-chrome.desktop" ;;
  3) BROWSER="firefox";  DESKTOP_FILE="firefox.desktop"  ;;
  4) BROWSER="chromium"; DESKTOP_FILE="chromium-browser.desktop" ;;
  *) echo "Ungültige Wahl."; exit 1 ;;
esac

# Backup des originalen .desktop-Eintrags
ORIG="/usr/share/applications/$DESKTOP_FILE"
BACKUP="$DESKTOP_DIR/${DESKTOP_FILE}.original"
if [ -f "$ORIG" ] && [ ! -f "$BACKUP" ]; then
    cp "$ORIG" "$BACKUP"
    echo "Backup erstellt: $BACKUP"
fi

# Neuen Launcher erstellen
WRAPPER="$DESKTOP_DIR/browser-lock-$BROWSER.desktop"
cat > "$WRAPPER" <<EOF
[Desktop Entry]
Version=1.0
Name=$BROWSER (gesichert)
Comment=Browser mit Passwortschutz
Exec=python3 $LOCK_SCRIPT
Icon=$BROWSER
Terminal=false
Type=Application
Categories=Network;WebBrowser;
EOF

# Override für den originalen Eintrag
OVERRIDE="$DESKTOP_DIR/$DESKTOP_FILE"
cp "$WRAPPER" "$OVERRIDE"
sed -i "s|^Exec=.*|Exec=python3 $LOCK_SCRIPT|" "$OVERRIDE"

# Desktop-Datenbank aktualisieren
update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true

echo ""
echo "✅ Browser-Lock für $BROWSER installiert!"
echo ""

# Watchdog gleich mitinstallieren
if [ -f "$SCRIPT_DIR/install_watchdog.sh" ]; then
    echo "Installiere Watchdog (hält Schutz nach Updates aufrecht)..."
    bash "$SCRIPT_DIR/install_watchdog.sh"
fi

echo "Nächster Schritt (falls noch nicht gemacht): Passwort einrichten mit:"
echo "  python3 $LOCK_SCRIPT --setup"
echo ""
echo "Um rückgängig zu machen:"
echo "  bash $SCRIPT_DIR/uninstall.sh"
