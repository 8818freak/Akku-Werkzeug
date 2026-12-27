# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später):
# Einstellungen „Mitteilungen und Erinnerungen“: macOS-Mitteilungen je Art (fertig, Fehler, Erinnerung)
# ein/aus, wahlweise mit Ton (System-Töne, lokal, kein Netz); Lager-Erinnerung je Zellchemie in Tagen;
# Schwellen der Alterungswarnung (verlauf.py).
# Settings "notifications and reminders": notifications per kind on/off, optional sound (local system sounds),
# storage reminder per chemistry in days, ageing warning thresholds.
#
import os

NAME = "pyalc7t"
ARTEN = (("fertig", "Kanal fertig bzw. beendet"), ("fehler", "Fehler, Warnung, Verbindung verloren"),
         ("erinnerung", "Erinnerungen (Lagerladung, Aufgaben, Selbstentladung/LSD)"))
TOENE = ("Glass", "Ping", "Pop", "Purr", "Hero", "Submarine", "Funk", "Tink", "Morse", "Bottle", "Frog", "Sosumi", "Basso", "Blow")
# Familien wie erinnerung.familie / families as erinnerung.familie
FAMILIEN = (("nimh", "NiMH"), ("lsd", "NiMH mit geringer Selbstentladung (LSD)"), ("nicd", "NiCd"),
            ("blei", "Blei/AGM"), ("liion", "Li-Ion"), ("lipo", "LiPo"), ("lifepo4", "LiFePO4"), ("nizn", "NiZn"),
            ("lto", "LTO (Lithiumtitanat)"))


def _get(schl, vorgabe):
   """Wert aus der Programmeinstellung oder die Vorgabe, wenn sie (noch) nicht lesbar ist.
      Value from the program settings, or the default if they are not readable (yet)."""
   try:
      from .alcconfig import ALCCONFIG
      return ALCCONFIG.get(NAME, schl, vorgabe)
   except Exception:
      return vorgabe


def _put(schl, wert):
   from .alcconfig import ALCCONFIG
   ALCCONFIG.put(NAME, schl, wert)


def _speichern():
   """Einstellungen sichern; ein Fehler beim Schreiben bleibt still. / save the settings; write errors stay silent."""
   try:
      from .alcconfig import ALCCONFIG
      ALCCONFIG.save()
   except Exception:
      pass


# --------------------------------------------------------------------------- Mitteilungen / notifications
def mitteilungen_an():
   return bool(_get("mitteilungen", True))


def art_an(art):
   """Mitteilungen dieser Art zeigen? Unbekannte Arten folgen dem Hauptschalter. / show this kind?"""
   if not mitteilungen_an():
      return False
   d = _get("mitteilungen_arten", {}) or {}
   return bool(d.get(art, True)) if isinstance(d, dict) else True


def ton():
   """Name des System-Tons oder "" (kein Ton). / system sound name or ""."""
   if not bool(_get("mitteilungen_ton", True)):
      return ""
   t = str(_get("mitteilungen_tonname", "Glass") or "Glass")
   return t if t in TOENE else "Glass"


def setzen(an=None, arten=None, mit_ton=None, tonname=None):
   """Setzt die übergebenen Mitteilungs-Einstellungen (None = unverändert) und speichert.
      Sets the given notification settings (None = unchanged) and saves."""
   if an is not None:
      _put("mitteilungen", bool(an))
   if arten is not None:
      _put("mitteilungen_arten", {k: bool(v) for k, v in arten.items()})
   if mit_ton is not None:
      _put("mitteilungen_ton", bool(mit_ton))
   if tonname is not None:
      _put("mitteilungen_tonname", str(tonname))
   _speichern()


def ton_probe(name):
   """Ton einmal abspielen (lokal, /System/Library/Sounds), ohne auf das Ende zu warten.
      Plays the sound once (local, /System/Library/Sounds) without waiting for it to end."""
   p = "/System/Library/Sounds/%s.aiff" % name
   if os.path.exists(p):
      import subprocess
      try:
         subprocess.Popen(["afplay", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
      except Exception:
         pass


# --------------------------------------------------------------------------- Lager-Erinnerung je Chemie
def lager_tage(familie):
   """Eingestellte Tage bis zur Lager-Erinnerung für eine Familie, 0 = Standard des Programms.
   configured days until the storage reminder for a family, 0 = program default."""
   d = _get("lager_tage", {}) or {}
   try:
      return max(0, int(d.get(familie, 0))) if isinstance(d, dict) else 0
   except (TypeError, ValueError):
      return 0


def lager_tage_setzen(werte):
   _put("lager_tage", {k: int(v) for k, v in werte.items() if int(v) > 0})
   _speichern()


# --------------------------------------------------------------------------- Dialog
def Dialog(parent=None):
   """Baut den Einstellungsdialog „Mitteilungen und Erinnerungen“ (Qt erst hier importiert, Modul bleibt Qt-frei).
      Builds the settings dialog "notifications and reminders" (Qt imported only here, module stays Qt-free)."""
   from PySide6 import QtWidgets, QtCore
   from . import erinnerung as ERI
   from . import verlauf as VER

   class _D(QtWidgets.QDialog):
      """Der eigentliche Dialog mit drei Gruppen. / the actual dialog with three groups."""
      def __init__(self):
         """Legt Mitteilungen, Lager-Erinnerung und Alterungswarnung mit den aktuellen Werten an.
            Creates notifications, storage reminder and ageing warning with the current values."""
         super().__init__(parent)
         self.setWindowTitle("Mitteilungen und Erinnerungen")
         lay = QtWidgets.QVBoxLayout(self)
         g = QtWidgets.QGroupBox("Mitteilungen (Mitteilungszentrale, lokal – kein Netz)")
         gl = QtWidgets.QVBoxLayout(g)
         self.an = QtWidgets.QCheckBox("Mitteilungen anzeigen"); self.an.setChecked(mitteilungen_an())
         gl.addWidget(self.an)
         self.arten = {}
         d = _get("mitteilungen_arten", {}) or {}
         for k, t in ARTEN:
            c = QtWidgets.QCheckBox(t); c.setChecked(bool(d.get(k, True)) if isinstance(d, dict) else True)
            c.setContentsMargins(20, 0, 0, 0); gl.addWidget(c); self.arten[k] = c
         zt = QtWidgets.QHBoxLayout()
         self.mit_ton = QtWidgets.QCheckBox("mit Ton:"); self.mit_ton.setChecked(bool(_get("mitteilungen_ton", True)))
         self.tonname = QtWidgets.QComboBox(); self.tonname.addItems(TOENE)
         self.tonname.setCurrentText(str(_get("mitteilungen_tonname", "Glass") or "Glass"))
         probe = QtWidgets.QPushButton("Anhören"); probe.clicked.connect(lambda: ton_probe(self.tonname.currentText()))
         zt.addWidget(self.mit_ton); zt.addWidget(self.tonname); zt.addWidget(probe); zt.addStretch(1)
         gl.addLayout(zt)
         self.an.toggled.connect(self._grau); self.mit_ton.toggled.connect(self._grau)
         lay.addWidget(g)

         g2 = QtWidgets.QGroupBox("Lager-Erinnerung je Zellchemie (Tage unbenutzt bis „nachladen bzw. auf Lagerspannung“)")
         f2 = QtWidgets.QFormLayout(g2)
         self.tage = {}
         for k, t in FAMILIEN:
            s = QtWidgets.QSpinBox(); s.setRange(0, 1095); s.setSuffix(" Tage")
            std = ERI.INTERVALLE.get((k, False), ERI.INTERVALLE[("nimh", False)])[0]
            s.setSpecialValueText("Standard (%d Tage)" % std)
            s.setValue(lager_tage(k)); f2.addRow(t + ":", s); self.tage[k] = s
         hin = QtWidgets.QLabel("Gilt für Akkus mit „automatisch“; ein Intervall am Akku oder Akkutyp geht vor. "
                                "Liegt ein Akku leer, erinnert die App früher (Tiefentladeschutz).")
         hin.setWordWrap(True); hin.setStyleSheet("color: gray"); f2.addRow(hin)
         lay.addWidget(g2)

         g3 = QtWidgets.QGroupBox("Alterungswarnung (Lebenslauf, Kachel, Akku-Seite)")
         f3 = QtWidgets.QFormLayout(g3)
         sk, sr = VER.schwellen()
         self.sk = QtWidgets.QSpinBox(); self.sk.setRange(30, 100); self.sk.setSuffix(" % der Nennkapazität"); self.sk.setValue(int(round(sk)))
         self.sr = QtWidgets.QSpinBox(); self.sr.setRange(10, 500); self.sr.setSuffix(" % Anstieg"); self.sr.setValue(int(round(sr)))
         f3.addRow("Kapazität unter:", self.sk); f3.addRow("Innenwiderstand gestiegen um mehr als:", self.sr)
         lay.addWidget(g3)
         bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
         bb.accepted.connect(self.ok); bb.rejected.connect(self.reject)
         lay.addWidget(bb)
         self._grau()

      def _grau(self, *a):
         """Graut abhängige Felder aus, wenn der Hauptschalter bzw. der Ton aus ist.
            Greys out dependent fields when the main switch or the sound is off."""
         for c in self.arten.values():
            c.setEnabled(self.an.isChecked())
         self.mit_ton.setEnabled(self.an.isChecked())
         self.tonname.setEnabled(self.an.isChecked() and self.mit_ton.isChecked())

      def ok(self):
         """Übernimmt alle drei Gruppen in die Einstellungen und schließt. / stores all three groups and closes."""
         setzen(self.an.isChecked(), {k: c.isChecked() for k, c in self.arten.items()},
                self.mit_ton.isChecked(), self.tonname.currentText())
         lager_tage_setzen({k: s.value() for k, s in self.tage.items()})
         VER.schwellen_setzen(self.sk.value(), self.sr.value())
         self.accept()

   return _D()
