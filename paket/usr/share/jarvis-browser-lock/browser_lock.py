#!/usr/bin/env python3
"""
Browser-Lock — Passwortschutz vor dem Browserstart
Falsche Eingaben: 5x → Sperre, 10x → ALLE Browser-Profile gelöscht
Superpasswort ist die einzige Rettung — ohne es gibt es keine Wiederherstellung.
"""

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib, Pango

import sys, os, json, hashlib, hmac, shutil, shlex, subprocess, secrets, psutil
from pathlib import Path
from datetime import datetime, timedelta

CONFIG_DIR  = Path.home() / ".config" / "browser-lock"
STATE_FILE  = CONFIG_DIR / "state.json"
CONFIG_FILE = CONFIG_DIR / "config.json"

LOCK_AFTER        = 5
DELETE_AFTER      = 10
SUPER_DELETE_AFTER = 3   # falsche Eingaben waehrend der Sperre bzw. im Letzte-Warnung-Dialog
LOCK_DURATION_MIN = 30

# Originale Icons und Anzeigenamen der Browser
BROWSER_META = {
    "opera":          {"icon": "opera",          "label": "Opera"},
    "google-chrome":  {"icon": "google-chrome",  "label": "Google Chrome"},
    "chrome":         {"icon": "google-chrome",  "label": "Google Chrome"},
    "firefox":        {"icon": "firefox",         "label": "Firefox"},
    "firefox-esr":    {"icon": "firefox-esr",     "label": "Firefox"},
    "chromium":       {"icon": "chromium",        "label": "Chromium"},
    "vivaldi":        {"icon": "vivaldi",         "label": "Vivaldi"},
    "brave-browser":  {"icon": "brave-browser",   "label": "Brave"},
    "microsoft-edge": {"icon": "microsoft-edge",  "label": "Microsoft Edge"},
}

# Prozesspfade zum Erkennen ob Browser läuft
BROWSER_PROCESS = {
    "opera":          "opera",
    "google-chrome":  "chrome",
    "chrome":         "chrome",
    "firefox":        "firefox",
    "firefox-esr":    "firefox",
    "chromium":       "chromium",
    "vivaldi":        "vivaldi",
    "brave-browser":  "brave",
    "microsoft-edge": "msedge",
}

ALL_BROWSER_PROFILES = {
    "opera":    [Path.home() / ".config/opera",
                 Path.home() / ".config/opera-stable"],
    "chrome":   [Path.home() / ".config/google-chrome",
                 Path.home() / ".config/chromium"],
    "firefox":  [Path.home() / ".mozilla/firefox"],
    "chromium": [Path.home() / ".config/chromium"],
    "brave":    [Path.home() / ".config/BraveSoftware"],
    "vivaldi":  [Path.home() / ".config/vivaldi"],
    "edge":     [Path.home() / ".config/microsoft-edge"],
}

# ── Crypto ───────────────────────────────────────────────────────────────────

def _hash(password: str, salt: bytes = None):
    if salt is None:
        salt = os.urandom(32)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 390_000)
    return key.hex(), salt.hex()

def _verify(password: str, stored_hash: str, stored_salt: str) -> bool:
    salt = bytes.fromhex(stored_salt)
    key, _ = _hash(password, salt)
    return hmac.compare_digest(key, stored_hash)

def _sign(data: str, secret: str) -> str:
    return hmac.new(secret.encode(), data.encode(), hashlib.sha256).hexdigest()

# ── State ────────────────────────────────────────────────────────────────────

def _tampered_state() -> dict:
    # Beschädigte oder unsignierte Statusdatei: 30 Minuten sperren, aber NIE
    # direkt in die Profil-Löschung springen. Das Superpasswort setzt zurück.
    until = datetime.now() + timedelta(minutes=LOCK_DURATION_MIN)
    return {"attempts": LOCK_AFTER, "locked_until": until.isoformat(), "deleted": False}

def load_state() -> dict:
    if not STATE_FILE.exists():
        return {"attempts": 0, "locked_until": None, "deleted": False}
    try:
        lines = STATE_FILE.read_text().strip().split("\n")
        if len(lines) < 2:
            return _tampered_state()
        data_line, sig_line = lines[0], lines[1]
        expected = _sign(data_line, load_config().get("secret", ""))
        if not hmac.compare_digest(sig_line, expected):
            return _tampered_state()
        return json.loads(data_line)
    except (OSError, ValueError):
        return _tampered_state()

def _private_dir():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(CONFIG_DIR, 0o700)

def _write_private(path: Path, text: str):
    """Schreibt eine Datei, die nur der Besitzer lesen darf (Passwort-Hashes, Signatur-Geheimnis)."""
    _private_dir()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)

def save_state(state: dict):
    cfg = load_config()
    data_line = json.dumps(state)
    sig = _sign(data_line, cfg.get("secret", ""))
    _write_private(STATE_FILE, data_line + "\n" + sig + "\n")

def load_config() -> dict:
    if not CONFIG_FILE.exists():
        return {}
    return json.loads(CONFIG_FILE.read_text())

def save_config(cfg: dict):
    _write_private(CONFIG_FILE, json.dumps(cfg, indent=2))

def is_browser_running(cmd: str) -> bool:
    """Prüft ob der Browser als sichtbarer Prozess läuft (kein reiner Hintergrundprozess)."""
    proc_name = BROWSER_PROCESS.get(cmd.split("/")[-1], cmd.split("/")[-1])
    for proc in psutil.process_iter(["name", "cmdline"]):
        try:
            name = (proc.info["name"] or "").lower()
            cmdline = proc.info["cmdline"] or []
            cmdline_str = " ".join(cmdline).lower()
            if proc_name not in name and proc_name not in cmdline_str:
                continue
            if "browser_lock" in cmdline_str:
                continue
            # Hintergrundprozesse ausschließen (kein --type=gpu-process usw.)
            if any(x in cmdline_str for x in ["--type=gpu", "--type=utility", "--type=crashpad"]):
                continue
            return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return False

def open_url_in_running_browser(cmd: str, url: str, real_path: str = ""):
    """Übergibt URL an bereits laufenden Browser (neuer Tab)."""
    subprocess.Popen([real_path or cmd, url], start_new_session=True)

def start_browser(real_path: str, url: str = "", wait: float = 1.5):
    """Startet den Browser. Gibt (True, "") oder (False, Fehlertext) zurück.
    Ein Browser, der innerhalb von `wait` Sekunden mit Fehlercode endet, gilt als nicht gestartet."""
    args = shlex.split(real_path)
    if not args:
        return False, "Kein Browser-Befehl angegeben."
    exe = shutil.which(args[0])
    if exe is None:
        return False, f"Programm nicht gefunden: {args[0]}"
    args[0] = exe
    if url:
        args.append(url)
    try:
        proc = subprocess.Popen(args, start_new_session=True)
    except OSError as e:
        return False, f"Start fehlgeschlagen: {e}"
    try:
        code = proc.wait(timeout=wait)
    except subprocess.TimeoutExpired:
        return True, ""
    if code == 0:
        return True, ""
    return False, f"Der Browser beendete sich sofort mit Fehlercode {code}."

def delete_all_browser_profiles():
    deleted = []
    for browser, paths in ALL_BROWSER_PROFILES.items():
        for p in paths:
            if p.exists():
                shutil.rmtree(p, ignore_errors=True)
                deleted.append(str(p))
    return deleted

# ── CSS ──────────────────────────────────────────────────────────────────────

CSS = b"""
window { background-color: #0f0f1a; }
#warn-box {
    background-color: #2a0000;
    border: 2px solid #cc0000;
    border-radius: 10px;
    padding: 16px;
    margin: 8px 0;
}
#warn-title {
    color: #ff4444;
    font-size: 18px;
    font-weight: bold;
}
#warn-text { color: #ffaaaa; font-size: 13px; }
#step-label { color: #888888; font-size: 11px; }
#title-label { color: #e0e0e0; font-size: 18px; font-weight: bold; }
#subtitle-label { color: #9e9e9e; font-size: 12px; }
#check-label { color: #e0e0e0; font-size: 13px; }
#super-box {
    background-color: #1a2a00;
    border: 2px solid #44aa00;
    border-radius: 10px;
    padding: 14px;
    margin: 6px 0;
}
#super-title { color: #88ff44; font-size: 14px; font-weight: bold; }
#super-text  { color: #aaffaa; font-size: 12px; }
#dot-box button {
    background: #222244; border: 2px solid #333366;
    border-radius: 50%; min-width: 16px; min-height: 16px; padding: 0; margin: 3px;
}
#dot-box button.filled { background: #7c83ff; border-color: #7c83ff; }
#keypad button {
    background: #1a1a30; color: #e0e0e0; border: 1px solid #333355;
    border-radius: 8px; font-size: 20px; font-weight: bold;
    min-width: 65px; min-height: 55px; margin: 3px;
}
#keypad button:hover { background: #2a2a50; }
#keypad button:active { background: #7c83ff; }
#error-label { color: #ff6b6b; font-size: 13px; margin-top: 6px; }
#info-label  { color: #ffd166; font-size: 12px; }
#unlock-btn {
    background: #7c83ff; color: white; border-radius: 8px;
    padding: 10px 24px; font-size: 14px; font-weight: bold;
    margin-top: 12px; border: none;
}
#unlock-btn:hover { background: #6570ff; }
entry { background: #1a1a30; color: #e0e0e0; border: 1px solid #444466; border-radius: 6px; padding: 8px; }
"""

def apply_css():
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )

# ── Einrichtungs-Assistent ────────────────────────────────────────────────────

class SetupWizard(Gtk.Window):
    """Mehrstufiger Einrichtungs-Dialog mit Warnungen."""

    STEPS = ["warnung", "passwort", "superpasswort", "bestaetigung", "browser", "fertig"]

    def __init__(self):
        super().__init__(title="Browser-Lock Einrichtung")
        self.set_default_size(520, -1)
        self.set_border_width(0)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_resizable(False)
        self.connect("delete-event", lambda *_: sys.exit(0))
        apply_css()

        self.step_idx = 0
        self.pw = ""
        self.spw = ""
        self.browser = "opera"
        self.cmd = "opera"
        self.agreed_warning = False
        self.agreed_super = False
        self.agreed_nuclear = False

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT)
        self.add(self.stack)

        self._build_step_warning()
        self._build_step_password()
        self._build_step_superpassword()
        self._build_step_confirmation()
        self._build_step_browser()
        self._build_step_done()

        self.stack.set_visible_child_name("warnung")
        self.show_all()

    # ── Schritt 1: Warnung ────────────────────────────────────────────────────
    def _build_step_warning(self):
        box = self._page_box()

        lbl = Gtk.Label(label="⚠️  WICHTIGE WARNUNG")
        lbl.set_name("warn-title")
        lbl.set_xalign(0)
        box.pack_start(lbl, False, False, 0)

        warn_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        warn_box.set_name("warn-box")

        text = (
            "Dieses Programm schützt deinen Browser mit einem Passwort.\n\n"
            "Was passiert bei zu vielen falschen Eingaben:\n"
            "  • 5 Fehlversuche  →  Browser für 30 Minuten gesperrt\n"
            "  • 10 Fehlversuche →  ALLE Browser-Profile auf diesem Rechner\n"
            "                        werden unwiderruflich GELÖSCHT\n"
            f"  • {SUPER_DELETE_AFTER} falsche Eingaben während der Sperre (oder im letzten\n"
            "    Warnfenster) →  ebenfalls sofort GELÖSCHT\n\n"
            "Das einzige Mittel gegen die Löschung ist das SUPERPASSWORT.\n"
            "Ohne Superpasswort gibt es KEINE Wiederherstellung.\n\n"
            "Verlierst du das Superpasswort, verlierst du alle Browser-Daten."
        )
        t = Gtk.Label(label=text)
        t.set_name("warn-text")
        t.set_xalign(0)
        t.set_line_wrap(True)
        warn_box.pack_start(t, False, False, 0)
        box.pack_start(warn_box, False, False, 8)

        self.chk_warning = Gtk.CheckButton(
            label="Ich habe die Warnung gelesen und verstanden"
        )
        self.chk_warning.get_child().set_name("check-label")
        self.chk_warning.connect("toggled", lambda *_: self._update_next_btn())
        box.pack_start(self.chk_warning, False, False, 8)

        self.btn_next_w = self._next_btn("Weiter →", self._next_step)
        self.btn_next_w.set_sensitive(False)
        box.pack_start(self.btn_next_w, False, False, 0)

        self.stack.add_named(self._wrap(box), "warnung")

    # ── Schritt 2: Passwort ───────────────────────────────────────────────────
    def _build_step_password(self):
        box = self._page_box()
        self._step_header(box, "Schritt 1/3 — Passwort wählen",
                          "Nur Ziffern → PIN-Modus mit Zifferblock\nBuchstaben → Texteingabe")

        self.pw_entry1 = Gtk.Entry(visibility=False, placeholder_text="Passwort oder PIN")
        self.pw_entry2 = Gtk.Entry(visibility=False, placeholder_text="Wiederholen")
        self.pw_err = Gtk.Label(label="")
        self.pw_err.set_name("error-label")
        self.pw_err.set_xalign(0)

        box.pack_start(self.pw_entry1, False, False, 0)
        box.pack_start(self.pw_entry2, False, False, 0)
        box.pack_start(self.pw_err, False, False, 0)

        btn = self._next_btn("Weiter →", self._check_password_step)
        box.pack_start(btn, False, False, 8)
        self.stack.add_named(self._wrap(box), "passwort")

    # ── Schritt 3: Superpasswort ──────────────────────────────────────────────
    def _build_step_superpassword(self):
        box = self._page_box()
        self._step_header(box, "Schritt 2/3 — Superpasswort",
                          "Das Superpasswort ist deine EINZIGE Rettung.")

        sbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        sbox.set_name("super-box")
        st = Gtk.Label(label="🔑 Was ist das Superpasswort?")
        st.set_name("super-title"); st.set_xalign(0)
        sd = Gtk.Label(
            label="Mit dem Superpasswort kannst du den Fehlversuchs-Zähler\n"
                  "zurücksetzen und den Browser trotzdem starten —\n"
                  "auch wenn 10 falsche Versuche registriert wurden.\n\n"
                  "SCHREIBE ES AUF PAPIER und verwahre es sicher.\n"
                  "Es gibt keine andere Möglichkeit zur Wiederherstellung."
        )
        sd.set_name("super-text"); sd.set_xalign(0); sd.set_line_wrap(True)
        sbox.pack_start(st, False, False, 0)
        sbox.pack_start(sd, False, False, 0)
        box.pack_start(sbox, False, False, 0)

        self.spw_entry1 = Gtk.Entry(visibility=False,
                                    placeholder_text="Superpasswort (mind. 8 Zeichen)")
        self.spw_entry2 = Gtk.Entry(visibility=False,
                                    placeholder_text="Superpasswort wiederholen")
        self.spw_err = Gtk.Label(label="")
        self.spw_err.set_name("error-label"); self.spw_err.set_xalign(0)

        self.chk_written = Gtk.CheckButton(
            label="Ich habe das Superpasswort auf Papier notiert und sicher verwahrt"
        )
        self.chk_written.get_child().set_name("check-label")

        self.chk_nuclear = Gtk.CheckButton(
            label="Mir ist klar: Ohne Superpasswort werden ALLE Browser-Profile gelöscht"
        )
        self.chk_nuclear.get_child().set_name("check-label")

        box.pack_start(self.spw_entry1, False, False, 4)
        box.pack_start(self.spw_entry2, False, False, 0)
        box.pack_start(self.spw_err, False, False, 0)
        box.pack_start(self.chk_written, False, False, 6)
        box.pack_start(self.chk_nuclear, False, False, 0)

        btn = self._next_btn("Weiter →", self._check_super_step)
        box.pack_start(btn, False, False, 8)
        self.stack.add_named(self._wrap(box), "superpasswort")

    # ── Schritt 4: Bestätigung (Superpasswort abfragen) ───────────────────────
    def _build_step_confirmation(self):
        box = self._page_box()
        self._step_header(box, "Schritt 3/3 — Bestätigung",
                          "Gib das Superpasswort noch einmal ein, um zu beweisen\n"
                          "dass du es kennst und aufgeschrieben hast.")

        warn = Gtk.Label(
            label="⚠️  Nach dieser Einrichtung ist das Superpasswort\n"
                  "die EINZIGE Möglichkeit, eine Löschung abzuwenden."
        )
        warn.set_name("warn-text"); warn.set_xalign(0); warn.set_line_wrap(True)
        box.pack_start(warn, False, False, 4)

        self.confirm_entry = Gtk.Entry(visibility=False,
                                       placeholder_text="Superpasswort zur Bestätigung")
        self.confirm_err = Gtk.Label(label="")
        self.confirm_err.set_name("error-label"); self.confirm_err.set_xalign(0)

        box.pack_start(self.confirm_entry, False, False, 8)
        box.pack_start(self.confirm_err, False, False, 0)

        btn = self._next_btn("Einrichten →", self._check_confirm_step)
        box.pack_start(btn, False, False, 8)
        self.stack.add_named(self._wrap(box), "bestaetigung")

    # ── Schritt 5: Browser wählen ─────────────────────────────────────────────
    def _build_step_browser(self):
        box = self._page_box()
        self._step_header(box, "Browser auswählen", "Welcher Browser soll geschützt werden?")

        self.browser_combo = Gtk.ComboBoxText()
        for b in ["opera", "chrome", "firefox", "chromium", "brave", "vivaldi", "edge", "custom"]:
            self.browser_combo.append_text(b)
        self.browser_combo.set_active(0)
        self.browser_combo.connect("changed", self._on_browser_change)

        self.custom_cmd_entry = Gtk.Entry(
            placeholder_text="Eigener Startbefehl, z.B. /usr/bin/opera"
        )
        self.custom_cmd_entry.set_sensitive(False)

        box.pack_start(self.browser_combo, False, False, 0)
        box.pack_start(self.custom_cmd_entry, False, False, 4)

        btn = self._next_btn("Fertig stellen", self._finish_setup)
        box.pack_start(btn, False, False, 8)
        self.stack.add_named(self._wrap(box), "browser")

    # ── Schritt 6: Fertig ─────────────────────────────────────────────────────
    def _build_step_done(self):
        box = self._page_box()

        ok = Gtk.Label(label="✅ Browser-Lock ist eingerichtet!")
        ok.set_name("title-label"); ok.set_xalign(0)
        box.pack_start(ok, False, False, 0)

        self.done_text = Gtk.Label(label="")
        self.done_text.set_name("subtitle-label")
        self.done_text.set_xalign(0)
        self.done_text.set_line_wrap(True)
        box.pack_start(self.done_text, False, False, 8)

        note_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        note_box.set_name("super-box")
        note = Gtk.Label(
            label="Nächster Schritt:\n\n"
                  "  bash install.sh\n\n"
                  "Das Skript ersetzt den Desktop-Launcher und richtet\n"
                  "den Watchdog ein, der den Schutz nach Updates wiederherstellt."
        )
        note.set_name("super-text"); note.set_xalign(0); note.set_line_wrap(True)
        note.set_selectable(True)
        note_box.pack_start(note, False, False, 0)
        box.pack_start(note_box, False, False, 0)

        btn = self._next_btn("Schließen", lambda *_: Gtk.main_quit())
        box.pack_start(btn, False, False, 8)
        self.stack.add_named(self._wrap(box), "fertig")

    # ── Navigations-Logik ─────────────────────────────────────────────────────

    def _next_step(self, *_):
        self.step_idx += 1
        name = self.STEPS[self.step_idx]
        self.stack.set_visible_child_name(name)

    def _update_next_btn(self):
        self.btn_next_w.set_sensitive(self.chk_warning.get_active())

    def _check_password_step(self, *_):
        p1 = self.pw_entry1.get_text()
        p2 = self.pw_entry2.get_text()
        if len(p1) < 4:
            self.pw_err.set_text("Mindestens 4 Zeichen oder 4 Ziffern.")
            return
        if p1 != p2:
            self.pw_err.set_text("Passwörter stimmen nicht überein.")
            return
        self.pw = p1
        self.pw_err.set_text("")
        self._next_step()

    def _check_super_step(self, *_):
        s1 = self.spw_entry1.get_text()
        s2 = self.spw_entry2.get_text()
        if len(s1) < 8:
            self.spw_err.set_text("Superpasswort muss mind. 8 Zeichen haben.")
            return
        if s1 != s2:
            self.spw_err.set_text("Superpasswörter stimmen nicht überein.")
            return
        if s1 == self.pw:
            self.spw_err.set_text("Superpasswort darf nicht gleich dem Passwort sein.")
            return
        if not self.chk_written.get_active():
            self.spw_err.set_text("Bitte bestätige, dass du das Superpasswort aufgeschrieben hast.")
            return
        if not self.chk_nuclear.get_active():
            self.spw_err.set_text("Bitte bestätige, dass du die Löschungs-Warnung verstanden hast.")
            return
        self.spw = s1
        self.spw_err.set_text("")
        self._next_step()

    def _check_confirm_step(self, *_):
        entered = self.confirm_entry.get_text()
        if entered != self.spw:
            self.confirm_err.set_text(
                "❌ Falsches Superpasswort!\n"
                "Geh zurück und schreibe es auf, bevor du weiter machst."
            )
            self.confirm_entry.set_text("")
            return
        self.confirm_err.set_text("")
        self._next_step()

    def _on_browser_change(self, combo):
        self.custom_cmd_entry.set_sensitive(combo.get_active_text() == "custom")

    def _finish_setup(self, *_):
        browser = self.browser_combo.get_active_text()
        cmd = (self.custom_cmd_entry.get_text().strip()
               if browser == "custom" else browser)
        if not cmd:
            return

        pw_hash, pw_salt       = _hash(self.pw)
        super_hash, super_salt = _hash(self.spw)

        cfg = {
            "pw_hash":    pw_hash,
            "pw_salt":    pw_salt,
            "super_hash": super_hash,
            "super_salt": super_salt,
            "browser":    browser,
            "cmd":        cmd,
            "pin_mode":   self.pw.isdigit(),
            "secret":     secrets.token_hex(32),
        }
        save_config(cfg)
        save_state({"attempts": 0, "locked_until": None, "deleted": False})

        self.done_text.set_text(f"Browser: {cmd}\nPasswort: {'PIN' if cfg['pin_mode'] else 'Text'}-Modus")
        self._next_step()

    # ── Helfer ────────────────────────────────────────────────────────────────

    def _page_box(self):
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        b.set_border_width(24)
        return b

    def _wrap(self, box):
        return box

    def _step_header(self, box, title, subtitle=""):
        t = Gtk.Label(label=title)
        t.set_name("title-label"); t.set_xalign(0)
        box.pack_start(t, False, False, 0)
        if subtitle:
            s = Gtk.Label(label=subtitle)
            s.set_name("subtitle-label"); s.set_xalign(0); s.set_line_wrap(True)
            box.pack_start(s, False, False, 0)

    def _next_btn(self, label, cb):
        btn = Gtk.Button(label=label)
        btn.set_name("unlock-btn")
        btn.set_halign(Gtk.Align.END)
        btn.connect("clicked", cb)
        return btn


# ── Haupt-Sperr-Fenster ───────────────────────────────────────────────────────

class LockWindow(Gtk.Window):
    def __init__(self, browser_cmd: str, cfg: dict, url: str = "", real_path: str = ""):
        meta = BROWSER_META.get(browser_cmd.split("/")[-1], {})
        browser_label = meta.get("label", browser_cmd)
        icon_name     = meta.get("icon", browser_cmd)

        super().__init__(title=f"Jarvis Browser Lock {browser_label}")
        self.browser_cmd = browser_cmd
        # real_path: tatsächlicher Programmpfad (z.B. /usr/bin/chromium.real-browser).
        # Nötig, wenn der Befehlsname selbst vom Lock belegt ist (Binär-Wrapper) —
        # sonst würde der Start den Lock erneut aufrufen statt den echten Browser.
        self.real_path = real_path or browser_cmd
        self.url = url
        self.cfg = cfg
        self.pin_buffer = ""
        self.pin_mode = cfg.get("pin_mode", False)

        self.set_default_size(300, 460)
        self.set_resizable(False)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_keep_above(True)
        self.connect("delete-event", lambda *_: Gtk.main_quit())
        apply_css()

        # Fenster-Icon = originales Browser-Icon
        icon_theme = Gtk.IconTheme.get_default()
        try:
            pixbuf = icon_theme.load_icon(icon_name, 48, 0)
            self.set_icon(pixbuf)
        except Exception:
            pass

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.set_margin_top(20)
        outer.set_margin_bottom(16)
        outer.set_margin_start(18)
        outer.set_margin_end(18)
        self.add(outer)

        # Browser-Icon groß anzeigen
        icon_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        icon_box.set_halign(Gtk.Align.CENTER)
        try:
            img = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.DIALOG)
            icon_box.pack_start(img, False, False, 0)
        except Exception:
            pass
        outer.pack_start(icon_box, False, False, 0)

        self.title_label = Gtk.Label(label=f"Jarvis Browser Lock\n{browser_label}")
        self.title_label.set_name("title-label")
        self.title_label.set_justify(Gtk.Justification.CENTER)
        outer.pack_start(self.title_label, False, False, 4)

        self.subtitle_label = Gtk.Label(label="Bitte Passwort eingeben")
        self.subtitle_label.set_name("subtitle-label")
        outer.pack_start(self.subtitle_label, False, False, 2)

        # Punkte-Anzeige (PIN)
        dot_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        dot_box.set_name("dot-box")
        dot_box.set_halign(Gtk.Align.CENTER)
        self.dots = []
        for _ in range(8):
            b = Gtk.Button()
            b.set_sensitive(False)
            dot_box.pack_start(b, False, False, 0)
            self.dots.append(b)
        outer.pack_start(dot_box, False, False, 10)

        # Text-Eingabe
        if not self.pin_mode:
            self.pw_entry = Gtk.Entry(visibility=False,
                                       placeholder_text="Passwort eingeben")
            self.pw_entry.connect("activate", self._on_submit)
            outer.pack_start(self.pw_entry, False, False, 0)
            sub = Gtk.Button(label="Entsperren")
            sub.set_name("unlock-btn")
            sub.connect("clicked", self._on_submit)
            outer.pack_start(sub, False, False, 8)
        else:
            self.pw_entry = None
            grid = Gtk.Grid()
            grid.set_name("keypad")
            grid.set_row_homogeneous(True)
            grid.set_column_homogeneous(True)
            grid.set_halign(Gtk.Align.CENTER)
            for r, row in enumerate([["1","2","3"],["4","5","6"],
                                      ["7","8","9"],["⌫","0","✓"]]):
                for c, lbl in enumerate(row):
                    btn = Gtk.Button(label=lbl)
                    btn.connect("clicked", self._on_key, lbl)
                    grid.attach(btn, c, r, 1, 1)
            outer.pack_start(grid, True, True, 6)

        self.error_label = Gtk.Label(label="")
        self.error_label.set_name("error-label")
        self.error_label.set_line_wrap(True)
        outer.pack_start(self.error_label, False, False, 0)

        self.info_label = Gtk.Label(label="")
        self.info_label.set_name("info-label")
        outer.pack_start(self.info_label, False, False, 0)

        # Haken ist IMMER sichtbar (nicht nur bei Links) — jedes Mal neu
        self._refresh_state()

    def _refresh_state(self):
        state = load_state()

        if state.get("deleted"):
            self.title_label.set_text("❌ Profile gelöscht")
            self.error_label.set_text(
                "Alle Browser-Profile wurden gelöscht.\n"
                "Gib das Superpasswort ein, um den Zähler zurückzusetzen\n"
                "und den Browser neu zu starten."
            )
            return

        locked_until = state.get("locked_until")
        if locked_until:
            until_dt = datetime.fromisoformat(locked_until)
            remaining = (until_dt - datetime.now()).total_seconds()
            if remaining > 0:
                mins = int(remaining // 60) + 1
                self.error_label.set_text(
                    f"⛔ Gesperrt — noch {mins} Minuten warten.\n"
                    "Nur das Superpasswort funktioniert jetzt.\n"
                    f"ACHTUNG: noch {max(SUPER_DELETE_AFTER - state.get('super_fails', 0), 0)} falsche Eingaben, "
                    "dann werden ALLE Profile gelöscht."
                )
                GLib.timeout_add(10_000, self._refresh_state)
                return
            else:
                state["locked_until"] = None
                save_state(state)

        attempts = state.get("attempts", 0)
        if attempts > 0:
            remaining_del = DELETE_AFTER - attempts
            text = (f"Versuche bis zur Löschung ALLER Profile: {remaining_del}\n"
                    "Notfall: Superpasswort eingeben setzt den Zähler zurück.")
            if attempts >= LOCK_AFTER + 2:
                text = (f"⚠️ ACHTUNG: noch {remaining_del} Fehlversuche, dann werden ALLE "
                        "Browser-Profile auf diesem Rechner GELÖSCHT!\n"
                        "Gib jetzt das Superpasswort ein, um das zu verhindern.")
            self.info_label.set_text(text)

    def _on_key(self, _btn, label: str):
        if label == "⌫":
            self.pin_buffer = self.pin_buffer[:-1]
        elif label == "✓":
            self._check_password(self.pin_buffer)
            return
        elif len(self.pin_buffer) < 8:
            self.pin_buffer += label
        self._update_dots()

    def _update_dots(self):
        for i, dot in enumerate(self.dots):
            ctx = dot.get_style_context()
            if i < len(self.pin_buffer):
                ctx.add_class("filled")
            else:
                ctx.remove_class("filled")

    def _on_submit(self, *_):
        pw = self.pw_entry.get_text() if self.pw_entry else self.pin_buffer
        self._check_password(pw)

    def _check_password(self, entered: str):
        if not entered:
            return
        state = load_state()

        # Superpasswort?
        if _verify(entered, self.cfg["super_hash"], self.cfg["super_salt"]):
            self._recovery_menu(state)
            return

        # Aktive Sperre gilt auch für das normale Passwort (und die PIN-Tastatur)
        until = state.get("locked_until")
        if until:
            try:
                locked = datetime.fromisoformat(until) > datetime.now()
            except ValueError:
                locked = True
            if locked:
                if self.pw_entry:
                    self.pw_entry.set_text("")
                else:
                    self.pin_buffer = ""
                    self._update_dots()
                if _verify(entered, self.cfg["pw_hash"], self.cfg["pw_salt"]):
                    self.error_label.set_text("⛔ Gesperrt — bitte warten. Nur das Superpasswort funktioniert jetzt.")
                else:
                    self._super_fail(state)
                return

        # Richtiges Passwort?
        if _verify(entered, self.cfg["pw_hash"], self.cfg["pw_salt"]):
            state["attempts"] = 0
            state["super_fails"] = 0
            state["locked_until"] = None
            save_state(state)
            self._launch_browser()
            return

        # Fehlversuch
        state["attempts"] = state.get("attempts", 0) + 1
        attempts = state["attempts"]

        if attempts >= DELETE_AFTER:
            save_state(state)
            self._nuclear(state)
            return

        if attempts >= LOCK_AFTER:
            until = datetime.now() + timedelta(minutes=LOCK_DURATION_MIN)
            state["locked_until"] = until.isoformat()
            state["super_fails"] = 0
            save_state(state)
            self.error_label.set_text(
                f"⛔ {LOCK_AFTER} Fehlversuche — gesperrt für {LOCK_DURATION_MIN} Minuten!"
            )
        else:
            save_state(state)
            remaining = DELETE_AFTER - attempts
            self.error_label.set_text(
                f"❌ Falsches Passwort!  Noch {remaining} Versuche bis zur Profil-Löschung."
            )
            self._refresh_state()

        if self.pw_entry:
            self.pw_entry.set_text("")
        else:
            self.pin_buffer = ""
            self._update_dots()

    def _nuclear(self, state: dict):
        """10 Fehlversuche — Warnung zeigen, dann löschen."""
        dlg = Gtk.MessageDialog(
            parent=self,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.NONE,
            text="⛔ LETZTE WARNUNG — LÖSCHUNG STEHT BEVOR"
        )
        dlg.format_secondary_text(
            f"{DELETE_AFTER} falsche Versuche wurden registriert.\n\n"
            "Es werden ALLE Browser-Profile auf diesem Rechner\n"
            "unwiderruflich gelöscht:\n"
            "  Chrome, Opera, Firefox, Chromium, Brave, Vivaldi, Edge\n\n"
            "Nur das Superpasswort kann die Löschung abwenden.\n"
            "Gib es hier ein und drücke \"Löschung abwenden\"."
        )
        sp_entry = Gtk.Entry(visibility=False)
        sp_entry.set_placeholder_text("Superpasswort")
        sp_entry.set_activates_default(True)
        dlg.get_content_area().pack_end(sp_entry, False, False, 6)
        dlg.add_button("Jetzt löschen", Gtk.ResponseType.OK)
        dlg.add_button("Löschung abwenden", Gtk.ResponseType.APPLY)
        dlg.set_default_response(Gtk.ResponseType.APPLY)
        dlg.show_all()
        while True:
            resp = dlg.run()
            if resp == Gtk.ResponseType.APPLY:
                if _verify(sp_entry.get_text(), self.cfg["super_hash"], self.cfg["super_salt"]):
                    dlg.destroy()
                    state["attempts"] = 0
                    state["super_fails"] = 0
                    state["locked_until"] = None
                    save_state(state)
                    self._refresh_state()
                    return
                sp_entry.set_text("")
                state["super_fails"] = state.get("super_fails", 0) + 1
                save_state(state)
                left = SUPER_DELETE_AFTER - state["super_fails"]
                if left <= 0:
                    break
                dlg.format_secondary_text(f"❌ Falsches Superpasswort. Noch {left} Versuche,\n"
                                          "danach wird sofort gelöscht.")
                continue
            break
        dlg.destroy()

        self._delete_now(state)

    def _super_fail(self, state: dict) -> bool:
        """Falsche Eingabe waehrend der Sperre: zaehlt gegen das Superpasswort-Limit."""
        state["super_fails"] = state.get("super_fails", 0) + 1
        save_state(state)
        if state["super_fails"] >= SUPER_DELETE_AFTER:
            self._delete_now(state)
            return True
        left = SUPER_DELETE_AFTER - state["super_fails"]
        self.error_label.set_text(
            f"❌ Falsches Superpasswort! Noch {left} Versuch(e), dann werden ALLE Browser-Profile gelöscht."
        )
        return False

    def _delete_now(self, state: dict):
        deleted = delete_all_browser_profiles()
        state["deleted"] = True
        save_state(state)

        info = Gtk.MessageDialog(
            parent=self,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.OK,
            text="Profile gelöscht"
        )
        info.format_secondary_text(
            "Folgende Verzeichnisse wurden entfernt:\n" +
            ("\n".join(deleted) if deleted else "(keine gefunden)") +
            "\n\nNutze das Superpasswort im Entsperr-Fenster,\n"
            "um den Zähler zurückzusetzen."
        )
        info.run()
        info.destroy()
        self.title_label.set_text("❌ Profile gelöscht")
        self._refresh_state()

    def _recovery_menu(self, state: dict):
        dlg = Gtk.MessageDialog(
            parent=self,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.NONE,
            text="🔑 Superpasswort akzeptiert"
        )
        dlg.add_button("Browser starten + Zähler reset", 1)
        dlg.add_button("Nur Zähler zurücksetzen", 2)
        dlg.add_button("Abbrechen", Gtk.ResponseType.CANCEL)
        resp = dlg.run()
        dlg.destroy()

        if resp in (1, 2):
            state["attempts"] = 0
            state["super_fails"] = 0
            state["locked_until"] = None
            state["deleted"] = False
            save_state(state)
            if resp == 1:
                self._launch_browser()
            else:
                self.error_label.set_text("✅ Zähler zurückgesetzt.")
                self.info_label.set_text("")
                if self.pw_entry:
                    self.pw_entry.set_sensitive(True)

    def _launch_browser(self):
        self.hide()
        while Gtk.events_pending():
            Gtk.main_iteration()
        ok, msg = start_browser(self.real_path, self.url)
        if not ok:
            dlg = Gtk.MessageDialog(
                flags=Gtk.DialogFlags.MODAL,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.OK,
                text="Browser konnte nicht gestartet werden",
            )
            dlg.format_secondary_text(
                f"{msg}\n\nBefehl: {self.real_path}\n"
                "Zum Prüfen den Befehl im Terminal ausführen."
            )
            dlg.run()
            dlg.destroy()
        Gtk.main_quit()


# ── Einstiegspunkt ────────────────────────────────────────────────────────────

def _is_locked(state: dict) -> bool:
    until = state.get("locked_until")
    if not until:
        return False
    try:
        return datetime.fromisoformat(until) > datetime.now()
    except ValueError:
        return True

def verify_setup_auth(cfg: dict, entered: str, state: dict = None) -> bool:
    """Neu einrichten darf nur, wer das Superpasswort kennt -- oder bei aktiver Sperre gar nicht,
    sonst auch das normale Passwort. Fehlversuche werden gespeichert und zaehlen zur Sperre."""
    if not all(k in cfg for k in ("pw_hash", "pw_salt", "super_hash", "super_salt")):
        return True  # unvollstaendige Konfiguration: Einrichtung erlauben
    if state is None:
        state = load_state()
    if not entered:
        return False
    if _verify(entered, cfg["super_hash"], cfg["super_salt"]):
        return True
    if _is_locked(state):
        return False  # bei aktiver Sperre: nichts zaehlen, normales Passwort nicht pruefen
    if _verify(entered, cfg["pw_hash"], cfg["pw_salt"]):
        return True
    # Setup-Fehlversuche loesen nur die Sperre aus und treiben den Zaehler nie in Richtung Loeschung
    attempts = state.get("attempts", 0)
    if attempts < LOCK_AFTER:
        state["attempts"] = attempts + 1
    if state["attempts"] >= LOCK_AFTER:
        state["locked_until"] = (datetime.now() + timedelta(minutes=LOCK_DURATION_MIN)).isoformat()
    save_state(state)
    return False

def ask_setup_auth(cfg: dict) -> bool:
    for _ in range(3):
        dlg = Gtk.MessageDialog(
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.OK_CANCEL,
            text="Neu einrichten: aktuelles Passwort oder Superpasswort eingeben",
        )
        if _is_locked(load_state()):
            dlg.format_secondary_text("Gesperrt: nur das Superpasswort wird angenommen.")
        entry = Gtk.Entry(visibility=False)
        entry.set_activates_default(True)
        dlg.set_default_response(Gtk.ResponseType.OK)
        dlg.get_content_area().pack_end(entry, False, False, 6)
        dlg.show_all()
        resp = dlg.run()
        text = entry.get_text()
        dlg.destroy()
        if resp != Gtk.ResponseType.OK:
            return False
        if verify_setup_auth(cfg, text):
            return True
    return False

def main():
    cfg = load_config()
    if cfg and "--setup" in sys.argv and not ask_setup_auth(cfg):
        return
    if not cfg or "--setup" in sys.argv:
        wizard = SetupWizard()
        Gtk.main()
        cfg = load_config()
        if not cfg:
            return

    # Browser aus Argument lesen (--browser=opera), sonst aus Config
    cmd = cfg.get("cmd", "firefox")
    for arg in sys.argv[1:]:
        if arg.startswith("--browser="):
            cmd = arg.split("=", 1)[1]
            break

    # Echter Programmpfad (--real=/usr/bin/chromium.real-browser), falls der
    # Befehlsname selbst vom Lock belegt ist (Binär-Wrapper). Ohne --real wird
    # cmd wie bisher über PATH aufgelöst (z.B. direkter Python-Test).
    real_path = cmd
    for arg in sys.argv[1:]:
        if arg.startswith("--real="):
            real_path = arg.split("=", 1)[1]
            break

    # URL oder Dateipfad aus Argumenten lesen
    url = ""
    for arg in sys.argv[1:]:
        if arg.startswith(("http://", "https://", "ftp://", "file://")):
            url = arg
            break
        if arg.startswith("/") and os.path.exists(arg):
            url = arg  # lokale Datei (PDF, PNG, JPEG usw.)
            break

    win = LockWindow(cmd, cfg, url=url, real_path=real_path)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
