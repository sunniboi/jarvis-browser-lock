#!/bin/bash
# Jarvis Browser Lock — Systemstarter sperren (apply) und zurückstellen (remove).
# Aufruf als root:  lockctl.sh apply|remove      (LOCK_ROOT=/pfad nur für Tests)
set -u
ROOT="${LOCK_ROOT:-}"
APPS="$ROOT/usr/share/applications"
LOCK="/usr/share/jarvis-browser-lock/browser_lock.py"

# Startdatei | Lock-Name | Programme, von denen das erste mit "--version" läuft, wird benutzt
ENTRIES=(
  "opera.desktop|opera|opera"
  "google-chrome.desktop|google-chrome|google-chrome-stable google-chrome"
  "firefox-esr.desktop|firefox-esr|firefox-esr firefox"
  "chromium.desktop|chromium|chromium"
  "vivaldi-stable.desktop|vivaldi|vivaldi-stable vivaldi"
)

find_real() {
  local c p
  for c in $1; do
    p="$(command -v "$c" 2>/dev/null)" || continue
    [ -n "$p" ] && timeout 15 "$p" --version >/dev/null 2>&1 && { echo "$p"; return 0; }
  done
  return 1
}

apply() {
  local e FILE NAME CANDS F REAL
  for e in "${ENTRIES[@]}"; do
    IFS='|' read -r FILE NAME CANDS <<<"$e"
    F="$APPS/$FILE"
    [ -f "$F" ] || { echo "  $NAME: $FILE nicht vorhanden, übersprungen"; continue; }
    if [ ! -f "$F.original" ] && grep -q "browser_lock.py" "$F"; then
      echo "  WARNUNG $NAME: Starter ist schon gepatcht, aber ohne Sicherung. Nicht angefasst."
      echo "          Wiederherstellen: apt-get install --reinstall <Paket des Browsers>"
      continue
    fi
    REAL="$(find_real "$CANDS")" || { echo "  WARNUNG $NAME: kein startbares Programm gefunden, nicht gesperrt"; continue; }
    [ -f "$F.original" ] || cp -a "$F" "$F.original"
    sed -i "s|^Exec=.*|Exec=python3 $LOCK --browser=$NAME --real=$REAL %U|" "$F"
    echo "  $NAME: gesperrt (startet danach: $REAL)"
  done
  command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null
  return 0
}

remove() {
  local e FILE NAME CANDS F H f
  for e in "${ENTRIES[@]}"; do
    IFS='|' read -r FILE NAME CANDS <<<"$e"
    F="$APPS/$FILE"
    if [ -f "$F.original" ]; then
      cp -a "$F.original" "$F" && rm -f "$F.original" && echo "  $NAME: Starter wiederhergestellt"
    elif [ -f "$F" ] && grep -q "$LOCK" "$F"; then
      echo "  WARNUNG $NAME: gepatcht, aber keine Sicherung. Wiederherstellen: apt-get install --reinstall <Paket des Browsers>"
    fi
  done
  for H in "$ROOT"/home/*/.local/share/applications "$ROOT"/root/.local/share/applications; do
    [ -d "$H" ] || continue
    for f in "$H"/*.desktop; do
      [ -f "$f" ] && grep -q "$LOCK" "$f" && mv "$f" "$f.lock-entfernt" && echo "  Benutzerstarter beiseite gelegt: $f.lock-entfernt"
    done
  done
  command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null
  return 0
}

case "${1:-}" in
  apply)  apply ;;
  remove) remove ;;
  *) echo "Aufruf: $0 apply|remove"; exit 1 ;;
esac
