#!/bin/bash
# Ändert die System-.desktop-Dateien damit der Lock für ALLE Browser greift.
# Einmalig mit sudo ausführen.

LOCK="/home/sohndesvolkes/Downloads/Jarvis/JArvis Linux Distribution mit KI/Originale/browser-lock/browser_lock.py"

declare -A BROWSERS=(
    ["opera.desktop"]="opera"
    ["google-chrome.desktop"]="google-chrome"
    ["firefox-esr.desktop"]="firefox-esr"
    ["chromium.desktop"]="chromium"
    ["vivaldi-stable.desktop"]="vivaldi"
)

echo "=== Jarvis Browser Lock — System-Patch ==="
echo ""

for FILE in "${!BROWSERS[@]}"; do
    CMD="${BROWSERS[$FILE]}"
    FULL="/usr/share/applications/$FILE"
    [ -f "$FULL" ] || { echo "⚠️  $FILE nicht gefunden — übersprungen"; continue; }

    # Backup (nur einmal)
    [ -f "$FULL.original" ] || sudo cp "$FULL" "$FULL.original"

    # Echten Programmpfad auflösen (Symlinks wie /usr/bin/opera -> .../opera-stable/opera).
    # Ohne --real würde der Start nach der Passwort-Eingabe nur den Befehlsnamen
    # (z.B. "opera") aufrufen — der über PATH wieder beim Binärdatei-Lock
    # landet und ein ZWEITES Mal nach dem Passwort fragt.
    REAL="$(readlink -f "$(command -v "$CMD" 2>/dev/null)" 2>/dev/null || echo "$CMD")"
    sudo sed -i "s|^Exec=.*|Exec=python3 $LOCK --browser=$CMD --real=$REAL.real-browser %U|" "$FULL"
    sudo sed -i "s|^TryExec=.*|TryExec=python3|" "$FULL"
    echo "✅ $FILE → --browser=$CMD"
done

sudo update-desktop-database /usr/share/applications/

echo ""
echo "Fertig! Alle Browser zeigen jetzt den Jarvis Browser Lock."
echo "Bei Browser-Updates: dieses Skript erneut ausführen (oder Watchdog nutzen)."
