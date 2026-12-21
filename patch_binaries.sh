#!/bin/bash
# Sperrt die Browser-PROGRAMME selbst (nicht nur das Startmenü), damit jeder
# Start — auch direkt aus einem Programm wie Jarvis via subprocess — durch
# den Lock muss. Einmalig mit sudo ausführen. Rückgängig mit --undo.
#
# Funktionsweise: der echte Browser wird nach <pfad>.real-browser verschoben,
# an seine ursprüngliche Stelle kommt ein kleiner Wrapper, der zuerst
# browser_lock.py --browser=<name> --real=<pfad>.real-browser startet.

set -e
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOCK="$HERE/browser_lock.py"
MARKER="# JARVIS-BROWSER-LOCK-WRAPPER"

declare -A BROWSERS=(
    ["opera"]="opera"
    ["google-chrome"]="google-chrome"
    ["firefox-esr"]="firefox-esr"
    ["firefox"]="firefox"
    ["chromium"]="chromium"
    ["vivaldi"]="vivaldi"
    ["brave-browser"]="brave-browser"
    ["microsoft-edge"]="microsoft-edge"
)

undo=false
[ "$1" = "--undo" ] && undo=true

echo "=== Jarvis Browser Lock — Binärdatei-Patch ==="
echo ""

for NAME in "${!BROWSERS[@]}"; do
    CMD_PATH="$(command -v "$NAME" 2>/dev/null || true)"
    [ -z "$CMD_PATH" ] && continue
    # Symlinks auflösen: viele Browser-Kommandos (/usr/bin/opera etc.) sind nur
    # Symlinks auf die echte Datei in /usr/lib oder /opt. Patchen wir den
    # Symlink-Pfad direkt, landet die Sicherung im falschen Verzeichnis und
    # der Browser findet seine Ressourcendateien (Sprachen, icudtl.dat, ...)
    # nicht mehr -> Absturz nach Lock-Entsperrung.
    REAL="$(readlink -f "$CMD_PATH" 2>/dev/null || echo "$CMD_PATH")"
    [ -z "$REAL" ] && continue

    # Schon ein Wrapper? (Marker in der Datei)
    if grep -qF "$MARKER" "$REAL" 2>/dev/null; then
        if $undo; then
            ORIG="$REAL.real-browser"
            if [ -f "$ORIG" ]; then
                sudo mv "$ORIG" "$REAL"
                echo "↩️  $NAME zurückgesetzt"
            else
                # Sicherung fehlt: Originaldatei über das Paket wiederherstellen
                PKG="$(dpkg -S "$REAL" 2>/dev/null | head -1 | cut -d: -f1)"
                if [ -n "$PKG" ] && sudo apt-get install --reinstall -y "$PKG"; then
                    echo "↩️  $NAME über apt --reinstall $PKG wiederhergestellt"
                else
                    echo "⚠️  $NAME: Sicherung fehlt und kein Paket gefunden ($REAL)"
                fi
            fi
        else
            echo "✅ $NAME schon gesperrt — übersprungen"
        fi
        continue
    fi

    $undo && continue

    ORIG="$REAL.real-browser"
    if [ ! -f "$ORIG" ]; then
        sudo cp "$REAL" "$ORIG"
    fi

    sudo tee "$REAL" > /dev/null <<EOF
#!/bin/bash
$MARKER
exec python3 "$LOCK" --browser=$NAME --real="$ORIG" "\$@"
EOF
    sudo chmod +x "$REAL"
    echo "✅ $NAME → Lock vor jedem Start (Original: $ORIG)"
done

echo ""
if $undo; then
    echo "Fertig! Alle Browser-Programme laufen wieder ungesperrt."
else
    echo "Fertig! ALLE Programme, die diese Browser starten (auch Jarvis),"
    echo "laufen jetzt zuerst durch den Lock. Rückgängig mit: $0 --undo"
fi
