# -*- coding: utf-8 -*-
# Mac-App 0.4.0: Betrieb ohne Bildschirm („Dienst“) – für Raspberry Pi, VMs ohne Bildschirm und als Hintergrunddienst.
# Ohne Qt: dieselben Treiber (treiber*.py, Treiberdateien), dasselbe Meßdateiformat (.amw) und dieselben
# Schnittstellen (HTTP/JSON, Webseite, MQTT, AGFEO) wie das Programmfenster.
# Mac app 0.4.0: headless operation ("service") – Raspberry Pi, headless VMs, background service. Without Qt.
#
# Aufruf / usage:
#   python3 -m pyalc7t.dienst --config /pfad/Dienst.toml        (oder: start.py --dienst --config …)
#   python3 -m pyalc7t.dienst --beispiel /pfad/Dienst.toml      Beispielkonfiguration schreiben
#   python3 -m pyalc7t.dienst --config … --pruefen              Konfiguration prüfen
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

from . import texte as T
import argparse
import datetime
import logging
import os
import queue
import signal
import sys
import threading
import time
import tomllib
import types

# ohne Bildschirm kein Qt laden (wirkt nur, wenn alccore noch nicht geladen ist) / no Qt when headless
if __name__ == "__main__" or "pyalc7t.alccore" not in sys.modules:
   os.environ.setdefault("AKKUWERKZEUG_OHNE_QT", "1")
from .alccore import *
from . import zustand as Z
from .protokoll import Drossel as _Drossel

_plog = logging.getLogger(__name__)    # Mac-App 0.9.3.1: Programmprotokoll / program log

# Dateivorlage (Dienst.toml, zweisprachige Kommentare) – Datenformat, kein Anzeigetext
# file template (Dienst.toml, bilingual comments) – data format, not a display text
BEISPIEL = T.kennung("""# Dienst-Konfiguration – Mathias Akku-Werkzeug (headless service configuration)
# Ab Werk sind alle Schnittstellen aus. Zum Einschalten einwilligung setzen und den Abschnitt auf an = true stellen.
# All interfaces are off by default.

# Einwilligung ganz oben (vor allen [Abschnitten]) – erst nach bewußter Entscheidung setzen
# consent at the very top (before all [sections]) – set only after a conscious decision
# einwilligung = "2026-12-26"

[dienst]
intervall_s = 2                 # Abfrageabstand je Gerät (mindestens 0.5 s) / polling interval
ordner = ""                     # Meßdateien (.amw); leer = <Datenordner>/Dienst-Messungen

[[geraet]]
name = "ALC 8500-2"
modell = "alc8500-2"            # Schlüssel der Treiberdatei / driver key
port = "/dev/ttyUSB0"           # Linux; Mac /dev/cu.usbserial-…; Windows COM3
# akkus = ["12", "", "", ""]    # eigene Akkunummer je Kanal (für Restzeit-Kalibrierung) / battery per channel

[http]
an = false
heimnetz = false                # true: auch aus dem Heimnetz erreichbar (sonst nur 127.0.0.1)
port = 8657
token = ""                      # Pflicht, mindestens 12 Zeichen / required
webseite = true
steuern = false                 # Start/Stopp über HTTP erlauben / allow start/stop
drucken = false                 # Etiketten über HTTP drucken (CUPS, lp) / print labels (ab 0.6.0)
akkus = false                   # Akkus/Akkutypen mit dem Token anlegen (Handy, /akku-neu) / create batteries with the token (ab 0.8.8)
https = false                   # HTTPS mit eigenem Zertifikat (ab 0.9.3) / HTTPS with own certificate
https_port = 8658
nur_https = false               # true: http abschalten / switch http off

[mqtt]
an = false
host = ""                       # z. B. die AGFEO-Anlage (interner Broker) oder der Mosquitto auf dem Pi
port = 1883
benutzer = ""
passwort = ""
tls = false
praefix = "akkuwerkzeug"
ha_discovery = true
einheiten = "si"                # "si" = V/A, "milli" = mV/mA
steuern = false
""")


def konfig_laden(pfad):
   """Liest die TOML-Datei des Dienstes: (dienst-Einstellungen, Geräteliste, Schnittstellen-Einstellungen).
   loads the service TOML file: (service settings, device list, interface settings)."""
   from . import schnittstellen as S
   with open(pfad, "rb") as f:
      d = tomllib.load(f)
   dienst = dict(intervall_s=2.0, ordner="")
   dienst.update(d.get("dienst") or {})
   dienst["intervall_s"] = max(0.5, float(dienst.get("intervall_s") or 2))
   geraete = [g for g in d.get("geraet", []) if isinstance(g, dict)]
   # einwilligung auch unter [dienst] annehmen (TOML: Schlüssel nach [[geraet]] gehörten sonst zum Gerät)
   # also accept einwilligung in [dienst]
   if not d.get("einwilligung") and (d.get("dienst") or {}).get("einwilligung"):
      d["einwilligung"] = d["dienst"]["einwilligung"]
   if any(k in d for k in ("http", "mqtt", "agfeo_http", "einwilligung")):
      cfg = S._mischen(S.STANDARD, {k: d[k] for k in S.STANDARD if k in d})
   else:
      cfg = S.laden()
   return dienst, geraete, cfg


def konfig_pruefen(dienst, geraete, cfg, einrichtung=False):
   from . import treiber, schnittstellen as S
   f = []
   schl = {m.schluessel for m in treiber.modelle(True)}
   if not geraete and not einrichtung:      # bei der Browser-Einrichtung dürfen Geräte noch fehlen / may be empty
      f.append(T.t("c_dienst.kein_geraet", "de"))
   for i, g in enumerate(geraete, 1):
      if g.get("modell") not in schl:
         f.append(T.t("c_dienst.modell_unbekannt", "de") % (i, g.get("modell"), ", ".join(sorted(schl))))
      if not g.get("port"):
         f.append(T.t("c_dienst.port_fehlt", "de") % i)
   f += [x for x in S.pruefen(cfg) if not x.startswith("Ohne Einwilligung")]
   return f


class Messdatei(object):
   """Meßdatei im .amw-Format des Programms (lesbar für „Meßdatei zuordnen“). / measurement file in .amw format."""

   def __init__(self, ordner, geraet_nr, geraet_name, kennung, kanal, werte):
      """Legt die Meßdatei „Datum Gerät n Kanal k.amw“ an und schreibt den Kopf.
      creates the measurement file "date Gerät n Kanal k.amw" and writes the header."""
      jetzt = datetime.datetime.now()
      os.makedirs(ordner, exist_ok=True)
      self.pfad = os.path.join(ordner, "%s Gerät %d Kanal %d.amw" % (jetzt.strftime("%Y-%m-%d %H-%M-%S"), geraet_nr, kanal))
      self.start = time.monotonic()
      self.f = open(self.pfad, "w", encoding="utf-8")
      w = werte
      self.f.write("# Messdatendatei des Programms pyalc7t angelegt %s %s\n" % (jetzt.strftime("%d-%m-%Y"), jetzt.strftime("%H:%M:%S")))
      self.f.write("# (aufgezeichnet vom Dienst ohne Bildschirm, %s %s)\n#\n" % (APP_NAME, MAC_VERSION))
      self.f.write("# Einstellungen beim Start der Aufzeichnung:\n")
      self.f.write("# Kanal:         %6d         Programm:     %s\n" % (kanal, dict_programme.get(w.Progr, "?")))
      self.f.write("# Gerät: %d %s (%s)\n" % (geraet_nr, geraet_name, kennung))
      self.f.write("# Zellenzahl:    %6d         Akkutyp:      %s\n" % (w.AnzZellen, dict_akku_typ.get(w.AKTyp, "?")))
      self.f.write("# Nennkapazität: %6.3f Ah    Ladestrom:    %5.3f A\n" % (w.CNenn, w.ILad))
      self.f.write("#\n# Messwerte\n# Zeit [Sek] Spannung [V] Strom [A]\n")
      self.f.flush()

   def schreiben(self, u, i, temperatur=None, fuehler_c=None):
      sek = int(time.monotonic() - self.start)
      self.f.write("  %06d        %2.3f      %1.3f\n" % (sek, u, i))
      # Mac-App 0.9.0: Geräte- und Fühlertemperatur höchstens alle 30 s wie im Programmfenster
      # 0.9.0: device and sensor temperature at most every 30 s as in the program window
      if sek - getattr(self, "_temp_zeit", -99) >= 30:
         from . import fuehler as FU
         zeile = FU.temperaturzeile(sek, temperatur, fuehler_c)
         if zeile:
            self._temp_zeit = sek
            self.f.write(zeile)
      self.f.flush()

   def schliessen(self, text):
      """Schreibt die Schlußzeile mit Grund und schließt die Datei. / writes the closing line with the reason and closes the file."""
      try:
         self.f.write("# Programmende: %s\n" % text)
         self.f.close()
      except Exception:
         pass


class Geraetefaden(threading.Thread):
   """Fragt ein Gerät zyklisch ab, schreibt Meßdateien und führt Befehle aus (alle Zugriffe in diesem Faden).
   polls one device, writes measurement files and runs commands (all accesses in this thread)."""

   def __init__(self, nr, eintrag, dienst, melden, oeffnen=None):
      """Merkt Geräteeintrag und Einstellungen; verbunden wird erst in run(). / keeps the device entry and settings; connecting happens in run()."""
      super().__init__(name=T.kennung("Gerät %d") % nr, daemon=True)   # Thread-Name / thread name
      from . import plattform
      self.nr = nr
      self.gid = "g%d" % nr
      self.eintrag = eintrag
      self.intervall = dienst["intervall_s"]
      self.ordner = dienst.get("ordner") or os.path.join(plattform.daten_ordner(), "Dienst-Messungen")
      self.melden = melden
      self.oeffnen = oeffnen
      self.co = None
      self.verbunden = False
      self.kennung = ""
      self.fehler = ""
      self.kanaele = {}
      self.dateien = {}
      self.kurven = {}
      self.temperatur = {}
      self.befehle = queue.Queue()
      self.lauf = True
      # Mac-App 0.9.3.1: gleiche Verbindungsmeldung höchstens einmal je Minute / same connection message once a minute
      self.drossel = _Drossel(60)

   def _melden_gedrosselt(self, text, stufe=logging.WARNING):
      """Meldung über melden() und ins Protokoll, Wiederholungen derselben Meldung höchstens einmal je Minute
      (Zahl der unterdrückten wird angehängt). / message via melden() and to the log, repetitions of the same message
      at most once a minute (number suppressed is appended)."""
      if not self.drossel.erlaubt(text):
         return
      n = self.drossel.wiederholungen(text)
      zeile = text + ((" (%d× %s / %s)" % ((n,) + T.beide("c_dienst.wiederholt"))) if n else "")
      _plog.log(stufe, "%s", zeile)
      self.melden(zeile)

   def _pause(self, sekunden):
      """Wartet in 0,1-s-Schritten, bricht bei Stopp ab. / waits in 0.1 s steps, stops early on shutdown."""
      for _ in range(int(sekunden * 10)):
         if not self.lauf:
            break
         time.sleep(0.1)

   def _verbinden(self):
      """Öffnet das Gerät über den Treiber (oder die Testöffnung) und liest Kennung und Kanäle.
      opens the device via the driver (or the test opener) and reads the identification and channels."""
      from . import treiber
      if self.oeffnen:
         self.co = self.oeffnen(self.eintrag["modell"], self.eintrag["port"])
      else:
         self.co = treiber.oeffnen(self.eintrag["modell"], self.eintrag["port"])
         self.co.open()
      info = self.co.verbinden()
      self.kennung = info.get("kennung", "")
      n = int(info.get("kanaele") or getattr(self.co.b, "kanaele", 1) or 1)
      self.kanaele = {k: types.SimpleNamespace(kanalnummer=k, KanStatus=KSTAT_UNKNOWN, AkStatus=AKSTAT_KEIN_AKKU,
                                               IRichtg=STRR_UNDEF, Progr=PROG_UNKNOWN, AKTyp=0, AnzZellen=0, CNenn=0.0,
                                               ILad=0.0, IEntl=0.0, UMess=0.0, IMess=0.0, CMess=0.0, UNenn=0.0,
                                               start=None, einst_zeit=-999.0,
                                               # für restzeit.fuer_kanal wie im Programmfenster / as in the window
                                               status=STAT_ENABLED, Aufz=False, TStart=None, messwerte=[],
                                               CLad=0.0, CEntl=0.0, ph_start=None, ph_liste=[], akku_nr="")
                      for k in range(1, n + 1)}
      # Startprüfung und Leistungsrechnung erwarten kanal.alc7t.kanaele/.commobject wie im Programmfenster
      # start check and power calculation expect kanal.alc7t.kanaele/.commobject as in the window
      eltern = types.SimpleNamespace(kanaele=self.kanaele, commobject=self.co)
      # Mac-App 0.4.1: zugeordnete Akkus aus der Konfiguration (akkus = ["12", "", …] je Kanal) – damit nutzt die
      # Restzeit die Kalibrierung aus der Akkudatenbank. / assigned batteries per channel for the calibration.
      akkus = self.eintrag.get("akkus") or []
      for w in self.kanaele.values():
         w.alc7t = eltern
         if w.kanalnummer <= len(akkus):
            w.akku_nr = str(akkus[w.kanalnummer - 1] or "")
      self.verbunden = True
      self.fehler = ""

   def _merken(self):
      """Mac-App 0.8.6: verbundenes Gerät in der Merkliste eintragen bzw. auffrischen; ein neues Gerät meldet der
      Dienst einmal („eigenes Gerät merken?“ – entschieden wird im Programm, auf der Webseite oder per API).
      Ein Eintrag merken = "eigen"|"leih" in Dienst.toml entscheidet gleich.
      0.8.6: record/refresh the connected device in the memory list; a new device is announced once."""
      try:
         from . import geraetemerker as GM
         kan, typen, fuehler = GM.faehigkeiten(self.co)
         g = GM.verbunden(self.eintrag.get("modell", ""), self.eintrag.get("port", ""),
                          getattr(self.co, "seriennummer", "") or "", name=self.eintrag.get("name", ""),
                          modellname=getattr(getattr(self.co, "b", None), "name", ""), kennung=self.kennung,
                          version=getattr(self.co, "version", "") or "",       # Mac-App 0.9.2: Firmware-Hinweis
                          kanaele=len(self.kanaele) or kan, akkutypen=typen, fuehler=fuehler)
         vorgabe = self.eintrag.get("merken")
         if vorgabe in GM.WERTE and g.get("merken") != vorgabe:
            GM.setzen(g["id"], vorgabe)
         elif g.get("merken") is None and g.get("neu"):
            self.melden(T.t("c_dienst.neues_geraet", "de") % self.eintrag.get("name", self.gid))
      except Exception as e:
         self.melden(T.t("c_dienst.merken_fehler", "de") % (self.eintrag.get("name", self.gid), e))

   def _kanal_lesen(self, k):
      """Liest Meßwerte und Status eines Kanals und führt die Meßdatei. / reads the measurements and status of one channel and keeps the measurement file."""
      co, w = self.co, self.kanaele[k]
      # Meßwerte zuerst: manche Treiber leiten den Akkustatus aus der Spannung ab / measurements first
      m = co.read_Mess(k)
      w.UMess, w.IMess, w.CMess = m[0] / 1000.0, m[1] / 1000.0, m[2] / 100.0
      w.KanStatus = co.read_KanStatus(k)
      w.AkStatus = co.read_AkStatus(k)
      w.IRichtg = co.read_IRichtg(k)
      # Mac-App 0.9.3: neuer Vorgang oder Akku entnommen → gemerktes Ergebnis vergessen / forget the remembered result
      try:
         from . import letztes_ergebnis as _LE
         _LE.pruefen(_LE.kanal_schluessel(self.nr, k), w.KanStatus, w.AkStatus)
      except Exception:
         _plog.debug("Geraetefaden._kanal_lesen: letztes Ergebnis, im Takt", exc_info=True)
      # Einstellungen seltener lesen (alle 30 s oder beim Statuswechsel) / settings less often
      if time.monotonic() - w.einst_zeit > 30 or w.Progr == PROG_UNKNOWN:
         w.Progr = co.read_Progr(k); w.AKTyp = co.read_AKTyp(k); w.AnzZellen = co.read_AnzZellen(k)
         w.CNenn = float(co.read_CNenn(k)); w.ILad = float(co.read_ILad(k)); w.IEntl = float(co.read_IEntl(k))
         t = self.co.b.typ_nach_code(self.co.b.typ_nach_app(w.AKTyp)) if hasattr(self.co.b, "typ_nach_app") else None
         w.UNenn = (float(t.get("u_nenn", 1200)) / 1000.0 * w.AnzZellen) if t else 1.2 * w.AnzZellen
         w.einst_zeit = time.monotonic()
      aktiv = w.KanStatus == KSTAT_AKTIV and w.AkStatus == AKSTAT_AKKU_ANG
      if aktiv and k not in self.dateien:
         try:
            self.dateien[k] = Messdatei(self.ordner, self.nr, self.eintrag.get("name", ""), self.kennung, k, w)
            w.start = time.monotonic()
            w.Aufz, w.TStart, w.messwerte, w.CLad, w.CEntl = True, datetime.datetime.now(), [], 0.0, 0.0
            w.eigener_stopp = False   # Mac-App 0.9.3: neuer Lauf / new run
            self.kurven[k] = []
         except OSError as e:
            self.fehler = T.t("c_dienst.messdatei", "de") % e
      if k in self.dateien:
         d = self.dateien[k]
         try:
            from . import fuehler as FU
            fz = FU.fuer_kanal(self.gid, k)
         except Exception:
            _plog.debug("Geraetefaden._kanal_lesen: Fühler optional, im Takt", exc_info=True)
            fz = None
         d.schreiben(w.UMess, w.IMess, self.temperatur if k == 1 else None, fz)
         self.kurven.setdefault(k, []).append((int(time.monotonic() - d.start), w.UMess, w.IMess))
         w.messwerte.append(["%06d" % int(time.monotonic() - d.start), "%6.3f" % w.UMess, "%5.3f" % w.IMess])
         if len(w.messwerte) > 20000:
            w.messwerte = w.messwerte[::2]
         # Mac-App 0.9.3.1: zählt das Gerät in dieser Phase nicht (ALC 7000 beim Auffrischen), den gemessenen Strom
         # selbst aufaddieren (zustand.Ladezaehler) – sonst standen Ladezähler und Restzeit.
         # 0.9.3.1: if the device does not count in this phase (ALC 7000 when refreshing), add up the measured current
         # itself – otherwise charge counter and remaining time stood still.
         c_ah = Z.zaehler_von(w).wert(w.KanStatus == KSTAT_AKTIV, w.IRichtg, w.CMess, w.IMess)
         if w.IRichtg == STRR_ENTLADEN:
            w.CEntl = c_ah
         else:
            w.CLad = c_ah
         if len(self.kurven[k]) > 4000:
            self.kurven[k] = self.kurven[k][::2]                 # Speicher begrenzen / limit memory
         w.umax = max(getattr(w, "umax", 0.0), w.UMess)
         w.umin = min(getattr(w, "umin", 99.0), w.UMess) if w.UMess > 0.05 else getattr(w, "umin", 99.0)
         if w.KanStatus != KSTAT_AKTIV:
            # Mac-App 0.9.3: Endursache wie im Programmfenster („von Hand beendet“ nur nach eigenem Stopp), gemerkt
            # 0.9.3: end cause as in the window ("stopped by hand" only after an own stop), remembered
            from . import letztes_ergebnis as _LE
            ergebnis = _LE.ende_ergebnis(w.KanStatus, w.AkStatus, getattr(w, "eigener_stopp", False))
            w.eigener_stopp = False
            _LE.merken(_LE.kanal_schluessel(self.nr, k), ergebnis, w.akku_nr)
            d.schliessen(ergebnis)
            self._vorgang_eintragen(w, d, ergebnis)
            del self.dateien[k]
            w.start = None
            w.Aufz = False

   def _vorgang_eintragen(self, w, d, ergebnis):
      """Mac-App 0.4.1: Vorgang eines zugeordneten Akkus in die Akkudatenbank (wie im Programmfenster, ohne Qt).
      record the run of an assigned battery in the battery database (as in the window, without Qt)."""
      if not w.akku_nr or not w.TStart:
         return
      try:
         from . import akkudb
         prog = akkudb.PROGNAME.get(w.Progr, "?")
         # Mac-App 0.9.2: Umax/Umin ohne Leerlauf-/Abklemmspitzen aus der Meßdatei / without no-load spikes
         umax, umin, _dp = akkudb.kennwerte_bereinigt(d.pfad, getattr(w, "umax", 0.0),
                                                      None if getattr(w, "umin", 99.0) >= 99 else w.umin, None)
         with akkudb.db() as c:
            c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,umax,umin,ergebnis,
                         messdatei,geraet) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (w.akku_nr, w.kanalnummer, prog, w.TStart.strftime("%Y-%m-%d %H:%M"),
                       datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), round(w.CLad, 3), round(w.CEntl, 3),
                       umax, umin, ergebnis, d.pfad, self.nr))
         akkudb.ereignis(w.akku_nr, w.kanalnummer, "ende", T.t("vm093e.beendet_dienst", "de") % (prog, ergebnis),
                         self.nr)
      except Exception as e:
         self.melden(T.t("c_dienst.akkudatenbank", "de") % e)
      w.umax, w.umin = 0.0, 99.0

   def _befehl(self, k, aktion):
      """Im Gerätefaden: Start nur mit eingestelltem Programm, erkanntem Akku und bestandener Startprüfung.
      in the device thread: start only with set program, detected battery and passed start check."""
      w = self.kanaele.get(k)
      if w is None:
         return False, T.t("vm093k.da_001", "de")
      if aktion == "stopp":
         w.eigener_stopp = True    # Mac-App 0.9.3: eigener Stopp / own stop
         self.co.write_KanAktivieren(k, 0)
         return True, T.t("vm093k.da_002", "de")
      if w.KanStatus == KSTAT_AKTIV:
         return True, T.t("vm093k.da_003", "de")
      if w.AkStatus != AKSTAT_AKKU_ANG or not w.CNenn or w.Progr in (None, PROG_UNKNOWN):
         return False, T.t("vm093k.da_004", "de")
      m = self.co.start_pruefen(w)
      if m:
         # Mac-App 0.9.3: Zeilen mit „; “ verbinden – so übersetzt der Katalog jede Zeile
         # 0.9.3: join lines with "; " so the catalogue translates each line
         return False, T.t("vm093i.u_startpruefung", "de") % "; ".join(z_.strip() for z_ in m.strip().splitlines() if z_.strip())
      rf = self.co.start_rueckfrage(k, True) if hasattr(self.co, "start_rueckfrage") else ""
      if rf:
         # Mac-App 0.5.0: MC3000 über USB startet alle Schächte – ohne Rückfrage im Dienst nicht
         # MC3000 via USB starts all slots – not without a question in the service
         # Mac-App 0.8.8: per Bluetooth nur bei einer Warnung (Ruhespannung paßt nicht) – dann ebenfalls nicht
         # 0.8.8: via Bluetooth only with a warning (resting voltage does not fit) – then not either
         if getattr(self.co, "art", "") == "usb":
            return False, T.t("vm093k.da_005", "de")
         return False, T.t("vm093k.da_006", "de") % rf.replace("\n", " ").strip()
      self.co.write_KanAktivieren(k, 1)
      from . import programmnamen as _PN094           # Mac-App 0.9.4: neutraler Name / neutral name
      return True, T.t("vm093k.da_007", "de") % _PN094.meldungsname(getattr(self.co, "b", None), w.Progr)

   def befehl(self, k, aktion, frist=10):
      """Reicht einen Befehl in den Gerätefaden und wartet höchstens frist Sekunden auf (ok, Text).
      hands a command to the device thread and waits at most frist seconds for (ok, text)."""
      antwort = queue.Queue()
      self.befehle.put((k, aktion, antwort))
      try:
         return antwort.get(timeout=frist)
      except queue.Empty:
         return False, T.t("c_api_texte.zeitueberschreitung", "de")

   def abbild(self):
      """Momentaufnahme des Geräts mit allen Kanälen als dict (für Zustand/Webseite). / snapshot of the device with all channels as a dict (for state/web page)."""
      from . import sammlungen
      kan = []
      for k, w in sorted(self.kanaele.items()):
         dauer = (time.monotonic() - w.start) if w.start else 0
         c_ah = w.CMess
         if w.Aufz:          # Mac-App 0.9.3.1: wie CLad/CEntl gezählt (Ladezaehler) / counted as CLad/CEntl
            c_ah = w.CEntl if w.IRichtg == STRR_ENTLADEN else w.CLad
         rz, rz_ermitteln = None, False
         if w.Aufz:
            try:
               from . import restzeit
               rz, rz_ermitteln = restzeit.fuer_bild(w)     # Mac-App 0.9.3: Anlauf → „wird ermittelt“
            except Exception:
               _plog.debug("Geraetefaden.abbild: Restzeit optional, im Takt", exc_info=True)
               rz = None
         kan.append(Z.kanal_aus_werten(k, self.verbunden, w.KanStatus, w.AkStatus, w.IRichtg, w.Progr, w.AKTyp,
                                       w.AnzZellen, w.CNenn, w.UMess, w.IMess, c_ah, dauer, rz,
                                       self.temperatur.get("akku") if k == 1 else None, w.akku_nr))
         Z.vorgang_fertig_setzen(kan[-1], w, self.verbunden)     # Mac-App 0.9.3.1
         # Mac-App 0.9.3: Ergebnis des letzten Vorgangs statt „bereit“ (dauerhaft gemerkt) / last result instead of "ready"
         try:
            from . import letztes_ergebnis as _LE
            _LE.feld_setzen(kan[-1], _LE.kanal_schluessel(self.nr, k), w.KanStatus, w.AkStatus)
         except Exception:
            _plog.debug("Geraetefaden.abbild: Zusatzfeld, im Takt", exc_info=True)
         # Mac-App 0.9.3: Flachkopf-Akku und „aktiv, kein Akku“ → Kontakt-Hinweis (sonst kein Feld, wie bisher)
         # 0.9.3: flat-top battery and "active, no battery" → contact hint (otherwise no field, as before)
         from . import flachkopf as FK
         fk = FK.kanal_feld(w, self.verbunden)
         if fk:
            kan[-1]["flachkopf_hinweis"] = fk
         if rz_ermitteln:
            kan[-1]["restzeit_ermitteln"] = True
      b = getattr(self.co, "b", None)
      frei = bool(b is not None and sammlungen.schreiben_freigegeben(b, getattr(self.co, "seriennummer", "") or ""))
      return dict(id=self.gid, nr=self.nr, name=self.eintrag.get("name", ""), modell=getattr(b, "name", self.eintrag.get("modell")),
                  treiber=self.eintrag.get("modell", ""), kennung=self.kennung, verbunden=self.verbunden,
                  schreiben_freigegeben=frei, kanaele=kan or [Z.kanal_leer(1)],
                  **Z.merk_felder(self.eintrag.get("modell", ""), self.eintrag.get("port", ""),
                                  getattr(self.co, "seriennummer", "") if self.co is not None else "",
                                  self.eintrag.get("merken")))

   def run(self):
      """Fadenschleife: verbinden (Wartezeit verdoppelt sich bis 60 s), Befehle zuerst, dann alle Kanäle lesen.
      thread loop: connect (back-off doubles up to 60 s), commands first, then read all channels."""
      # DE: Mac-App 0.9.3.1: Die Wartezeit wird erst nach einer GELUNGENEN Leserunde zurückgesetzt, und auch nach
      #     „Verbindung verloren“ wird gewartet. Vorher lief die Schleife ohne Pause, wenn das Verbinden gelang, jedes
      #     Lesen aber scheiterte, und füllte die Meldungen (Pi-Dienst). Meldungen gedrosselt (_melden_gedrosselt).
      # EN: 0.9.3.1: the back-off is reset only after a SUCCESSFUL read round, and "connection lost" waits as well.
      #     Before, the loop ran without a pause when connecting worked but every read failed, flooding the messages.
      warten = 2
      while self.lauf:
         if not self.verbunden:
            try:
               self._verbinden()
               self._melden_gedrosselt(T.t("c_dienst.verbunden", "de") % (self.eintrag.get("name", self.gid), self.kennung),
                                       logging.INFO)
               self._merken()
            except Exception as e:     # noqa: BLE001 – jeder Treiberfehler = keine Verbindung / any driver error
               self.fehler = getattr(e, "value", None) or str(e)
               self._melden_gedrosselt(T.t("c_dienst.keine_verbindung", "de") % (self.eintrag.get("name", self.gid), self.fehler))
               # Mac-App 0.9.2: bei Stopp in der Wartezeit nicht mehr direkt „return“, sondern die Schleife
               # verlassen – so werden unten offene Meßdateien (z. B. nach Verbindungsverlust) sauber geschlossen.
               # Mac app 0.9.2: on stop during the wait no longer "return" directly but leave the loop – so open
               # measurement files (e.g. after a lost connection) are closed properly below.
               self._pause(warten)
               warten = min(60, warten * 2)
               continue
         t0 = time.monotonic()
         try:
            while not self.befehle.empty():
               k, aktion, antwort = self.befehle.get_nowait()
               try:
                  antwort.put(self._befehl(k, aktion))
               except Exception as e:
                  antwort.put((False, getattr(e, "value", None) or str(e)))
            for k in sorted(self.kanaele):
               self._kanal_lesen(k)
            b = getattr(self.co, "b", None)
            if b is not None and b.kann("temperaturen") and hasattr(self.co, "temperaturen"):
               try:
                  self.temperatur = self.co.temperaturen() or {}     # im Treiber höchstens alle 30 s / cached 30 s
               except Exception:
                  _plog.debug("Geraetefaden.run: Temperaturen optional", exc_info=True)
                  self.temperatur = {}
         except Exception as e:        # noqa: BLE001 – jeder Lesefehler = Verbindung verloren / any read error
            self.fehler = getattr(e, "value", None) or str(e)
            self._melden_gedrosselt(T.t("c_dienst.verbindung_verloren", "de") % (self.eintrag.get("name", self.gid), self.fehler))
            _plog.debug("Lesefehler Gerät %s / read error", self.gid, exc_info=True)
            self.verbunden = False
            try:
               self.co.close()
            except Exception:          # noqa: BLE001 – Schließen nach Fehler / close after an error
               _plog.debug("Schließen nach Lesefehler / close after read error", exc_info=True)
            self._pause(warten)
            warten = min(60, warten * 2)
            continue
         warten = 2                    # Leserunde gelungen / read round succeeded
         # Wartezeit bis zur nächsten Runde; Befehle sofort / wait until the next round; commands at once
         while self.lauf and time.monotonic() - t0 < self.intervall:
            if not self.befehle.empty():
               break
            time.sleep(0.05)
      for d in self.dateien.values():
         d.schliessen(T.t("c_dienst.dienst_beendet_grund", "de"))
      try:
         if self.co:
            self.co.close()
      except Exception:
         pass


class Dienst(object):
   """Der Dienst ohne Bildschirm: ein Faden je Gerät, gemeinsamer Zustand, Webseite/HTTP-Schnittstelle.
   the headless service: one thread per device, shared state, web page/HTTP interface."""
   def __init__(self, dienst, geraete, cfg, melden=None, oeffnen=None, einrichtung=None):
      """Legt die Gerätefäden und den Zustand an (gestartet wird mit starten()). / creates the device threads and the state (started via starten())."""
      from . import schnittstellen as S
      self.melden = melden or (lambda t: print(datetime.datetime.now().strftime("%H:%M:%S"), t, flush=True))
      self.faeden = [Geraetefaden(i, g, dienst, self.melden, oeffnen) for i, g in enumerate(geraete, 1)]
      self.zustand = Z.Zustand()
      self.zustand.befehl = self._befehl
      # Mac-App 0.7.0: Ladelotse (Dienst programmiert nichts; Start nur bei passender Geräteeinstellung)
      # 0.7.0: charging pilot (the service programs nothing; start only if the device setting matches)
      from . import lotse as L, lotse_quelle as LQ
      self.zustand.lotse = LQ.DienstQuelle(self)
      # Mac-App 0.9.3.1 (Mathias 29.12.2026): wartender Plan, Endstufen-Partner fertig → wie im Programmfenster von
      # selbst starten (DienstQuelle.auto_starten, gleiche Bedingungen) / 0.9.3.1: waiting plan, partner finished →
      # start by itself as in the window (same conditions)
      self.zustand.beobachter.append(
         lambda bild: L.beobachten(bild, lambda: L.aus_dienst(self), self.zustand.lotse.auto_starten)
         if L.einstellungen()["an"] else None)
      self.verwaltung = S.Verwaltung(self.zustand, cfg, einrichtung)
      self.lauf = False
      self.neu = False                     # Mac-App 0.6.0: Einstellungen neu laden / reload settings
      self.intervall = dienst["intervall_s"]

   def _befehl(self, gid, k, aktion):
      f = next((x for x in self.faeden if x.gid == gid), None)
      return f.befehl(k, aktion) if f else (False, T.t("c_api_texte.geraet_unbekannt", "de"))

   def aktualisieren(self):
      self.zustand.setzen([f.abbild() for f in self.faeden],
                          {(f.gid, k): list(v) for f in self.faeden for k, v in f.kurven.items()})

   def starten(self):
      """Startet alle Gerätefäden. / starts all device threads."""
      self.lauf = True
      for f in self.faeden:
         f.start()
      self.aktualisieren()
      for m in self.verwaltung.starten():
         self.melden(m)

   def stoppen(self):
      """Hält alle Fäden an (sie beenden ihre Runde selbst). / stops all threads (they finish their round on their own)."""
      self.lauf = False
      for f in self.faeden:
         f.lauf = False
      self.aktualisieren()
      self.verwaltung.stoppen()
      for f in self.faeden:
         f.join(timeout=5)
      # Mac-App 0.8.6: Leih- und Testgeräte beim Dienstende vergessen / forget loan devices at service end
      try:
         from . import geraetemerker
         for g in geraetemerker.leih_vergessen():
            self.melden(T.t("c_api_texte.m_leih_testgeraet_vergessen", "de") % (g.get("name") or g.get("modellname") or g.get("id")))
      except Exception:
         pass

   def laufen(self, dauer_s=None):
      """Hauptschleife: aktualisiert den Zustand, bis gestoppt, neu geladen oder dauer_s vorbei ist.
      main loop: updates the state until stopped, reloaded or dauer_s has passed."""
      ende = time.monotonic() + dauer_s if dauer_s else None
      while self.lauf and not self.neu and (ende is None or time.monotonic() < ende):
         self.aktualisieren()
         time.sleep(min(1.0, self.intervall))



def konfig_fehlertext(pfad, x):
   """Mac-App 0.8.7: Fehlertext für eine fehlende oder kaputte Dienst.toml (DE und EN, Pfad ohne doppelte
   Backslashes). / error text for a missing or broken Dienst.toml (DE and EN, path without doubled backslashes)."""
   if isinstance(x, FileNotFoundError):
      k, w = "c_dienst.keine_konfiguration", (pfad,)
   elif isinstance(x, tomllib.TOMLDecodeError):
      k, w = "c_dienst.konfiguration_fehlerhaft", (pfad, x)
   elif isinstance(x, PermissionError):
      k, w = "c_dienst.konfiguration_keine_berechtigung", (pfad,)
   else:
      k, w = "c_dienst.konfiguration_nicht_lesbar", (pfad, getattr(x, "strerror", None) or str(x))
   de, en = (t_ % w for t_ in T.beide(k))
   # zweisprachige Ausgabe „deutsch / englisch“ wie bisher / bilingual output "German / English" as before
   return ("%s\n  / %s\n%s / %s: %s \"%s\"\n%s / %s: %s" % ((de, en) + T.beide("c_dienst.beispiel_anlegen") + (
      T.kennung("--beispiel"), pfad) + T.beide("c_dienst.im_browser_einrichten") + (T.kennung("--einrichtung"),)))

_TICK_DROSSEL = _Drossel(60)


def _tick_melden(d, text):
   """Mac-App 0.9.3.1: dauerhafte Tick-Fehler höchstens einmal je Minute melden, mit Traceback ins Protokoll.
   0.9.3.1: report permanent tick errors at most once a minute, with traceback in the log."""
   if _TICK_DROSSEL.erlaubt(text):
      _plog.warning("%s", text, exc_info=True)
      d.melden(text)


def main(argv=None):
   """Einstieg für „--dienst“: Aufrufparameter auswerten, Einstellungen laden, Dienst starten.
   entry point for "--dienst": parse the arguments, load the settings, start the service."""
   argv = list(sys.argv[1:] if argv is None else argv)
   argv = [a for a in argv if a != "--dienst"]
   from . import plattform
   ap = argparse.ArgumentParser(prog="akkuwerkzeug-dienst", description=T.t("c_dienst.beschreibung", "de") % APP_NAME)
   ap.add_argument("--config", default=os.path.join(plattform.daten_ordner(), "Dienst.toml"))
   ap.add_argument("--beispiel", metavar="DATEI", help="%s / %s" % T.beide("c_dienst.hilfe_beispiel"))
   ap.add_argument("--pruefen", action="store_true", help="%s / %s" % T.beide("c_dienst.hilfe_pruefen"))
   ap.add_argument("--dauer", type=float, default=None, help="%s / %s" % T.beide("c_dienst.hilfe_dauer"))
   ap.add_argument("--einrichtung", action="store_true",
                   help="%s / %s" % T.beide("c_dienst.hilfe_einrichtung"))
   a = ap.parse_args(argv)
   # Mac-App 0.9.3.1: zentrales Protokoll des Dienstes (eigene Datei) / central service log (own file)
   from . import protokoll as _protokoll
   _protokoll.einrichten("dienst")
   if a.beispiel:
      if os.path.exists(a.beispiel):
         print(T.t("c_dienst.datei_gibt_es_schon", "de") % a.beispiel)
         return 1
      os.makedirs(os.path.dirname(os.path.abspath(a.beispiel)), exist_ok=True)
      with open(a.beispiel, "w", encoding="utf-8") as f:
         f.write(BEISPIEL)
      print(T.t("c_dienst.beispiel_geschrieben", "de") % a.beispiel)
      return 0
   e = None
   if a.einrichtung:
      # Mac-App 0.6.0: Browser-Einrichtung; fehlt die Konfiguration, wird eine Grundkonfiguration geschrieben
      # browser setup; without configuration a base configuration is written
      from . import einrichtung
      e = einrichtung.Einrichtung(a.config)
      if not os.path.exists(a.config) and not a.pruefen:
         e.konfig_schreiben(e.grundkonfig())
   zustand_alt = {"lauf": True}
   for name in ("SIGTERM", "SIGHUP"):
      try:      # SIGHUP fehlt unter Windows; außerhalb des Hauptfadens geht signal nicht / not in other threads
         signal.signal(getattr(signal, name), lambda *x: zustand_alt.update(lauf=False))
      except (AttributeError, ValueError):
         pass
   erstes = True
   while zustand_alt["lauf"]:
      try:
         dienst, geraete, cfg = konfig_laden(a.config)
      except (OSError, tomllib.TOMLDecodeError) as x:
         # Mac-App 0.8.7: verständliche Meldung DE/EN statt der Python-Fehlermeldung mit doppelten Backslashes
         # (Windows-Test, Befund B5). / 0.8.7: clear DE/EN message instead of the raw Python error.
         print(konfig_fehlertext(a.config, x))
         return 2
      if e is not None and not cfg.get("einwilligung"):
         cfg["einwilligung"] = "einrichtung"   # --einrichtung ist die Entscheidung für die Einrichtungsseite
      fehler = konfig_pruefen(dienst, geraete, cfg, e is not None)
      if a.pruefen or (fehler and e is None):
         for x in fehler:
            print(T.t("c_dienst.fehler", "de"), x)
         if not fehler:
            print(T.t("c_dienst.konfiguration_in_ordnung", "de"))
         return 1 if fehler else 0
      for x in fehler:
         print(T.t("c_dienst.hinweis", "de"), x, flush=True)
      d = Dienst(dienst, geraete, cfg, einrichtung=e)
      if e is not None:
         e.neu_laden = lambda d=d: setattr(d, "neu", True)
         # Mac-App 0.9.3: belegte Kanäle für das vorgemerkte Einspielen / busy channels for the queued install
         from . import einrichtung as _EI
         e.belegt = lambda d=d: _EI.belegte_kanaele(d.zustand.bild())
      d.starten()
      if erstes:
         d.melden(T.t("c_dienst.dienst_laeuft", "de") % (APP_NAME, MAC_VERSION))
         if e is not None and not e.konto.einrichtung_fertig():
            d.melden(T.t("c_dienst.einrichtung_im_browser", "de") % (
               __import__("socket").gethostname().split(".")[0], cfg["http"]["port"], cfg["http"]["port"]))
      erstes = False
      try:
         while zustand_alt["lauf"] and d.lauf and not d.neu:
            d.laufen(a.dauer if a.dauer else 1.0)
            if e is not None:
               # Mac-App 0.9.3: tägliche Updatesuche nur mit Einwilligung und eingeschalteter Automatik (ab Werk aus)
               # 0.9.3: daily update search only with consent and the automatic switch on (off by default)
               try:
                  e.automatik_tick()
               except Exception as x:          # noqa: BLE001 – darf den Dienst nie stören / never disturb
                  _tick_melden(d, T.t("c_dienst.updatesuche", "de") % x)
               # Mac-App 0.9.3: vorgemerktes Einspielen starten, sobald alle Kanäle frei sind
               # 0.9.3: start the queued install once all channels are free
               try:
                  if e.vormerkung_tick():
                     d.melden(T.t("c_dienst.vorgemerkt_beginnt", "de"))
               except Exception as x:          # noqa: BLE001
                  _tick_melden(d, T.t("c_dienst.aktualisierung", "de") % x)
            # Mac-App 0.9.4: Stromversorgung des Raspberry Pi (höchstens alle 30 s; Übergänge ins Protokoll und als
            # Mitteilung; auf anderen Systemen nichts) / 0.9.4: Pi power supply (at most every 30 s; nothing elsewhere)
            try:
               from . import pisystem as _PS
               _PS.tick()
            except Exception:                  # noqa: BLE001 – darf den Dienst nie stören / never disturb
               logging.getLogger(__name__).debug("pisystem.tick", exc_info=True)
            if a.dauer:
               zustand_alt["lauf"] = False
      except KeyboardInterrupt:
         zustand_alt["lauf"] = False
      neu = d.neu
      d.stoppen()
      if neu and zustand_alt["lauf"]:
         d.melden(T.t("c_dienst.neu_laden", "de"))
         continue
      break
   d.melden(T.t("c_dienst.dienst_beendet", "de"))
   return 0


if __name__ == "__main__":
   sys.exit(main())
