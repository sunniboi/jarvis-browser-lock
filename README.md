# 🔒 Jarvis Browser Lock

**Passwortschutz für alle Browser unter Linux — schützt auch vor versehentlichen Link-Klicks aus Thunderbird**

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-sunniboi-yellow?logo=buy-me-a-coffee)](https://www.buymeacoffee.com/sunniboi)

---

## Was ist Jarvis Browser Lock?

Jarvis Browser Lock schützt alle Browser auf deinem Linux-Rechner mit einem Passwort.
Ohne das Passwort kann kein Browser geöffnet werden — auch nicht per „Öffnen mit" für PDFs, Bilder oder Links.

**Besonderer Schutz:** Klickst du in Thunderbird (E-Mail) versehentlich auf einen Link,
öffnet sich kein Browser-Tab ohne deine Passwort-Freigabe — auch dann, wenn der
Browser bereits entsperrt offen ist. Ein reiner Browserstart ohne Link nutzt eine
bereits entsperrte Sitzung weiter (keine erneute Abfrage), damit man nicht bei
jedem Klick auf das Browser-Icon neu entsperren muss.

Im Passwort-Fenster gibt es dazu einen Haken „Mail-Links/Dateien in dieser
Sitzung immer mit Passwort sichern" — standardmäßig an. Nimmst du ihn für
eine Sitzung heraus, gilt das nur bis der Browser wieder geschlossen wird;
beim nächsten Start ist der Haken wieder an.

## Funktionen

- 🔑 Passwort- oder PIN-Abfrage vor jedem Browserstart
- 🌐 Unterstützt Opera, Chrome, Firefox, Chromium, Vivaldi
- 📧 Thunderbird-Schutz: Kein Tab ohne Freigabe bei Link-Klick aus E-Mails
- ⏱️ 5 Fehlversuche → 30 Minuten Sperrung
- 💣 10 Fehlversuche → Löschung aller Browser-Profile (mit Warnung!)
- 🛡️ Superpasswort zur Notfall-Wiederherstellung
- 🔄 Watchdog stellt Schutz nach Browser-Updates automatisch wieder her
- 📂 „Öffnen mit" für PDFs/Bilder funktioniert nach einmaliger Freigabe
- 🔐 PBKDF2-HMAC-SHA256 (390.000 Runden) + HMAC-signierte Zustandsdatei

## Installation

### Variante 1: .deb-Paket (empfohlen)

Das fertige Paket findest du unter [Releases](../../releases).

```bash
sudo dpkg -i jarvis-browser-lock_1.0.3_all.deb
sudo bash /usr/share/jarvis-browser-lock/patch_system.sh
```

Beim ersten Start öffnet sich der Einrichtungs-Assistent.

### Variante 2: Manuell

```bash
git clone https://github.com/sunniboi/jarvis-browser-lock
cd jarvis-browser-lock
bash install.sh
```

## Abhängigkeiten

```
python3  python3-gi  gir1.2-gtk-3.0  python3-psutil
```

## Deinstallation

```bash
sudo dpkg -r jarvis-browser-lock
# oder manuell:
bash uninstall.sh
```

## Lizenz

GNU General Public License v3.0 — siehe [LICENSE](LICENSE)

Copyright © 2026 Detlef Römmert <R-S-R@web.de>

---

## ☕ Unterstützung

Wenn dir Jarvis Browser Lock gefällt, freue ich mich über einen Kaffee:

[![Buy Me a Coffee](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://www.buymeacoffee.com/sunniboi)
