#!/bin/bash
# Jarvis Browser Lock — Komplett-Deinstallation
# Läuft als root (via pkexec). Räumt auf, egal in welchem Zustand das System ist:
# findet jeden verbliebenen Wrapper im System, nicht nur an den erwarteten Pfaden.
set -u

LOG="/var/log/jarvis-browser-lock-uninstall.log"
umask 077
exec > >(tee "$LOG") 2>&1

echo "=== Jarvis Browser Lock — Deinstallation ==="
echo "Gestartet: $(date)"

notify() {
    if command -v zenity >/dev/null 2>&1; then
        zenity --info --title="Jarvis Browser Lock" --text="$1" 2>/dev/null
    elif command -v notify-send >/dev/null 2>&1; then
        notify-send "Jarvis Browser Lock" "$1" 2>/dev/null
    fi
}

# 1. Laufende Lock-Fenster/Prozesse beenden
pkill -9 -f browser_lock.py 2>/dev/null
echo "✅ Lock-Prozesse beendet (falls vorhanden)"

# 2. Jeden Wrapper im System finden und durch die echte Binary ersetzen.
#    Der Wrapper liegt an der originalen Stelle, das Backup der echten Binary
#    liegt daneben als "<name>.real-browser" — unabhängig davon, ob das über
#    einen Symlink oder einen direkten Pfad (z.B. /opt/google/chrome/) lief.
echo ""
echo "Suche nach Browser-Lock-Wrappern im System..."
FOUND=0
while IFS= read -r wrapper; do
    FOUND=1
    backup="${wrapper}.real-browser"
    if [ -f "$backup" ]; then
        rm -f "$wrapper"
        mv "$backup" "$wrapper"
        chmod +x "$wrapper"
        echo "✅ Wiederhergestellt: $wrapper"
    else
        echo "⚠️  Kein Backup für $wrapper gefunden — bitte manuell prüfen"
    fi
done < <(grep -rl "JARVIS-BROWSER-LOCK-WRAPPER" /usr/bin /opt /usr/lib 2>/dev/null)

if [ "$FOUND" -eq 0 ]; then
    echo "ℹ️  Keine Wrapper gefunden (eventuell schon entfernt)"
fi

# 3. Desktop-Dateien reparieren: Exec=/TryExec= wieder auf den echten Browser zeigen lassen
echo ""
echo "Repariere Desktop-Dateien..."
for desktop in /usr/share/applications/*.desktop; do
    [ -f "$desktop" ] || continue
    if grep -q "jarvis-browser-lock/browser_lock.py" "$desktop" 2>/dev/null; then
        cmd=$(grep -oP -- '--browser=\K[^ ]+' "$desktop" | head -1)
        if [ -n "$cmd" ]; then
            real_bin="$(command -v "$cmd" 2>/dev/null)"
            [ -z "$real_bin" ] && real_bin="/usr/bin/$cmd"
            sed -i "s|^Exec=.*browser_lock\.py.*|Exec=${real_bin} %U|" "$desktop"
            sed -i "s|^TryExec=.*|TryExec=${real_bin}|" "$desktop"
            echo "✅ Repariert: $desktop (→ $real_bin)"
        fi
    fi
done
update-desktop-database /usr/share/applications 2>/dev/null

# 4. Lock-Dateien und Paket entfernen
echo ""
rm -rf /usr/share/jarvis-browser-lock
rm -f /usr/share/applications/jarvis-browser-lock-setup.desktop
echo "✅ Lock-Verzeichnis entfernt"

if dpkg -l jarvis-browser-lock 2>/dev/null | grep -q "^ii"; then
    dpkg --purge jarvis-browser-lock 2>/dev/null
    echo "✅ Paket jarvis-browser-lock entfernt"
fi

echo ""
echo "=== Fertig! Alle Browser sollten jetzt normal starten. ==="
notify "Jarvis Browser Lock wurde komplett entfernt.\nAlle Browser starten jetzt wieder normal.\n\nProtokoll: $LOG"
