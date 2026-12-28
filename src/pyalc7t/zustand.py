# -*- coding: utf-8 -*-
# Mac-App 0.4.0: gemeinsames Zustandsbild für die lokalen Schnittstellen (HTTP/JSON, Webseite, MQTT) – ohne Qt.
# Eine Quelle (Programmfenster oder Dienst ohne Bildschirm) liefert regelmäßig ein Abbild aller Geräte und Kanäle;
# Befehle (Start/Stopp) gehen über eine Befehlsfunktion der Quelle, die selbst Freigabe und Erlaubnis prüft.
# Mac app 0.4.0: common state snapshot for the local interfaces (HTTP/JSON, web page, MQTT) – without Qt.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import datetime
import re
import threading

from .alccore import *

# Zustand als Zahlcode (für AGFEO und andere Systeme ohne Text) / state as numeric code
STATUSCODES = {
   0: "keine Verbindung",
   1: "bereit",
   2: "lädt",
   3: "entlädt",
   4: "Erhaltung/Pause",
   5: "fertig",
   6: "Fehler",
}
STATUSCODES_EN = {0: "not connected", 1: "ready", 2: "charging", 3: "discharging", 4: "trickle/pause", 5: "finished",
                  6: "error"}


def statuscode(verbunden, kanstatus, akstatus, irichtg, strom_a=0.0):
   """Zahlcode aus den Gerätewerten. / numeric code from the device values."""
   if not verbunden:
      return 0
   if akstatus == AKSTAT_FEHLER:
      return 6
   if kanstatus == KSTAT_AKTIV:
      if abs(strom_a or 0.0) < 0.0005:
         return 4
      if irichtg == STRR_ENTLADEN:
         return 3
      return 2
   if akstatus in (AKSTAT_AKKU_VOLL, AKSTAT_AKKU_LEER):
      return 5
   return 1


def kennung_teil(text, ersatz="x"):
   """Topic-/Kennungsteil nur aus a–z, 0–9 und „_“ (AGFEO: keine Bindestriche, keine Umlaute).
   topic part only from a–z, 0–9 and "_" (AGFEO: no dashes, no umlauts)."""
   t = (text or "").lower()
   for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
      t = t.replace(a, b)
   t = re.sub(r"[^a-z0-9_]+", "_", t).strip("_")
   return t or ersatz


def kanal_leer(nr):
   """Kanaleintrag für einen nicht verbundenen Kanal (alle Werte auf null). / channel entry for a disconnected channel."""
   return dict(id="k%d" % nr, nr=nr, statuscode=0, status=STATUSCODES[0], programm="", akkutyp="", zellen=0,
               kapazitaet_nenn_ah=0.0, spannung_v=0.0, strom_a=0.0, kapazitaet_mah=0.0, temperatur_c=None,
               dauer_s=0, restzeit_s=None, laeuft=False, fertig=False, fehler=False, akku="")


def kanal_aus_werten(nr, verbunden, kanstatus, akstatus, irichtg, progr, aktyp, zellen, cnenn, u, i, c_ah,
                     dauer_s=0, restzeit_s=None, temperatur=None, akku=""):
   """Ein Kanaleintrag des Abbilds aus Rohwerten (Spannung V, Strom A, Ladung Ah). / channel entry from values."""
   code = statuscode(verbunden, kanstatus, akstatus, irichtg, i)
   return dict(id="k%d" % nr, nr=nr, statuscode=code, status=STATUSCODES[code],
               programm=dict_programme.get(progr, "") if verbunden else "",
               akkutyp=dict_akku_typ.get(aktyp, "") if verbunden else "", zellen=int(zellen or 0),
               kapazitaet_nenn_ah=round(float(cnenn or 0.0), 3), spannung_v=round(float(u or 0.0), 4),
               strom_a=round(float(i or 0.0), 4), kapazitaet_mah=round(float(c_ah or 0.0) * 1000.0, 1),
               temperatur_c=None if temperatur is None else round(float(temperatur), 1),
               dauer_s=int(dauer_s or 0), restzeit_s=None if restzeit_s is None else int(restzeit_s),
               laeuft=code in (2, 3, 4), fertig=code == 5, fehler=code == 6, akku=akku or "")


class Zustand(object):
   """Threadsicherer Halter des aktuellen Abbilds und der Befehlsfunktion.
   thread-safe holder of the current snapshot and the command function.
   befehl(geraet_id, kanal_nr, aktion) → (ok, text); aktion "start" | "stopp"."""

   def __init__(self):
      """Leeres Abbild, Befehlsfunktion ohne Wirkung, bis eine Quelle sie setzt.
      empty snapshot and a no-op command function until a source sets one."""
      self._lock = threading.Lock()
      self._bild = dict(zeit="", app=MAC_VERSION, geraete=[])
      self._kurven = {}
      self.befehl = lambda g, k, a: (False, "keine Befehle möglich")
      self.beobachter = []                   # fn(bild) nach jeder Aktualisierung / called after every update
      # Mac-App 0.6.0: wer hat den Vorgang je Kanal gestartet und wohin gehen dessen Meldungen (0.8: Zustellung)
      # who started the process per channel and where its notifications go (0.8: delivery)
      self.starter = {}                      # (geraet_id, kanal_nr) → {benutzer, meldung_an, ziel, zeit}
      # Mac-App 0.7.0: Ladelotse-Anbindung (lotse_quelle.AppQuelle/DienstQuelle) oder None
      # 0.7.0: charging pilot binding or None
      self.lotse = None

   def starter_setzen(self, geraet_id, kanal_nr, benutzer, meldung_an="profil", ziel=""):
      """meldung_an: "profil" (Vorgabe aus dem Profil) | "telefon" | "handys" | "niemand" | "person" (ziel = Name)."""
      import datetime
      if meldung_an not in ("profil", "telefon", "handys", "niemand", "person"):
         raise ValueError("meldung_an: profil, telefon, handys, niemand oder person")
      with self._lock:
         self.starter[(geraet_id, int(kanal_nr))] = dict(
            benutzer=benutzer or "", meldung_an=meldung_an, ziel=str(ziel or "")[:32],
            zeit=datetime.datetime.now().replace(microsecond=0).isoformat())

   def starter_von(self, geraet_id, kanal_nr):
      with self._lock:
         return dict(self.starter.get((geraet_id, int(kanal_nr))) or {})

   def setzen(self, geraete, kurven=None):
      """Neues Abbild unter Sperre ablegen, dann die Beobachter außerhalb der Sperre benachrichtigen.
      store a new snapshot under the lock, then notify the observers outside the lock."""
      # Mac-App 0.9.2: eigener Name, Aufstellort, Kanalnamen und Anzeigezeilen je Gerät (eine Stelle für Programm und
      # Dienst; Status-API, MQTT, AGFEO, Meldungen und Ladelotse lesen sie aus dem Bild)
      # Mac app 0.9.2: own name, location, channel names and display lines per device (one place for program and
      # service; status API, MQTT, AGFEO, notifications and charging pilot read them from the snapshot)
      try:
         from . import geraetemerker
         geraete = geraetemerker.bild_ergaenzen(geraete)
      except Exception:
         pass
      bild = dict(zeit=datetime.datetime.now().isoformat(timespec="seconds"), app=MAC_VERSION, geraete=geraete)
      with self._lock:
         self._bild = bild
         if kurven is not None:
            self._kurven = kurven
      for f in list(self.beobachter):
         try:
            f(bild)
         except Exception:
            pass

   def bild(self):
      with self._lock:
         return self._bild

   def anzeige_auffrischen(self):
      """Mac-App 0.9.2: nach dem Umbenennen die Anzeigefelder im aktuellen Bild sofort neu setzen (ohne Beobachter;
      die nächste Aktualisierung der Quelle tut es ohnehin). / after renaming, refresh the display fields in the
      current snapshot right away (no observers; the source's next update does it anyway)."""
      try:
         from . import geraetemerker
         with self._lock:
            self._bild = dict(self._bild, geraete=geraetemerker.bild_ergaenzen(self._bild.get("geraete") or []))
      except Exception:
         pass

   def kurve(self, geraet_id, kanal_nr):
      with self._lock:
         return list(self._kurven.get((geraet_id, int(kanal_nr)), []))

   def geraet(self, geraet_id):
      return next((g for g in self.bild()["geraete"] if g["id"] == geraet_id), None)

   def ausfuehren(self, geraet_id, kanal_nr, aktion, erlaubt=False):
      """Befehl prüfen und an die Quelle geben. erlaubt = „steuern“ der jeweiligen Schnittstelle.
      check a command and hand it to the source; erlaubt = "steuern" of the interface."""
      if aktion not in ("start", "stopp"):
         return False, "unbekannte Aktion „%s“" % aktion
      if not erlaubt:
         return False, "Steuern ist in den Schnittstellen-Einstellungen nicht erlaubt"
      g = self.geraet(geraet_id)
      if g is None:
         return False, "Gerät „%s“ unbekannt" % geraet_id
      if aktion == "start" and not g.get("schreiben_freigegeben"):
         # Mac-App 0.9.1: klarer Grund (Katalogtext, API übersetzt ihn) / clear reason (catalogue text)
         from . import texte as T
         return False, T.KText("treiber.schreibsperre_start", name=g.get("modell") or g.get("name") or geraet_id)
      k = next((x for x in g["kanaele"] if x["nr"] == int(kanal_nr)), None)
      if k is None:
         return False, "Kanal %s unbekannt" % kanal_nr
      # Mac-App 0.9.3: eigenen Stopp (Webseite, App, MQTT, Ladelotse) merken → „gestoppt“ statt Fehlermeldung
      # 0.9.3: remember an own stop (web page, app, MQTT, pilot) → "stopped" instead of an error notification
      if aktion == "stopp":
         from . import ereignisse
         ereignisse.stopp_merken(geraet_id, kanal_nr)
      return self.befehl(geraet_id, int(kanal_nr), aktion)


# ------------------------------------------------------------------------------ Abbild aus dem Programmfenster
def aus_app(alc, mit_kurven=True):
   """GUI-Thread: Abbild aller Geräte des Programmfensters. / GUI thread: snapshot of all devices of the window."""
   from . import sammlungen, restzeit
   geraete, kurven = [], {}
   for g in getattr(alc, "geraete", []):
      co = getattr(g, "commobject", None)
      b = getattr(co, "b", None)
      verbunden = getattr(g, "status", STAT_DISABLED) == STAT_ENABLED and getattr(g, "commthread", None) is not None
      gid = "g%d" % int(getattr(g, "nr", 1) or 1)
      kan = []
      temp = getattr(g, "temperatur", None) or {}
      for nr in sorted(getattr(g, "kanaele", {})):
         k = g.kanaele[nr]
         rz, rz_ermitteln = None, False
         try:
            if verbunden and k.KanStatus == KSTAT_AKTIV:
               rz, rz_ermitteln = restzeit.fuer_bild(k)       # Mac-App 0.9.3: Anlauf → „wird ermittelt“
            else:
               restzeit.anlauf_zuruecksetzen(k)               # 0.9.3: nächster Start zählt neu / next start anew
         except Exception:
            rz = None
         dauer = 0
         try:
            if k.Aufz and k.TStart:
               dauer = (datetime.datetime.now() - k.TStart).total_seconds()
         except Exception:
            pass
         c_ah = getattr(k, "CMess", 0.0)          # laufend gemessene Ladung (Ah) / live measured charge
         kan.append(kanal_aus_werten(nr, verbunden, k.KanStatus, k.AkStatus, k.IRichtg, k.Progr, k.AKTyp, k.AnzZellen,
                                     k.CNenn, k.UMess, k.IMess, c_ah, dauer, rz,
                                     temp.get("akku") if nr == 1 else None,
                                     # Mac-App 0.9.3: wie die Kachel – nach dem Ende bleibt der gezeigte Akku
                                     # as the tile – after the end the shown battery stays
                                     getattr(k, "akku_nr", "") or getattr(k, "akku_anzeige", "") or ""))
         # Mac-App 0.9.3: Ergebnis des letzten Vorgangs statt „bereit“ (dauerhaft gemerkt) / last result instead of "ready"
         try:
            from . import letztes_ergebnis as _LE
            _LE.feld_setzen(kan[-1], _LE.kanal_schluessel(getattr(g, "nr", 1), nr), k.KanStatus, k.AkStatus)
         except Exception:
            pass
         # Mac-App 0.9.3: Kontakt-Hinweis nur bei Flachkopf-Akkus und „kein Akku“ (Feld fehlt sonst wie bisher)
         # 0.9.3: contact hint only for flat-top batteries and "no battery" (field absent otherwise, as before)
         from . import flachkopf as FK
         fk = FK.kanal_feld(k, verbunden)
         if fk:
            kan[-1]["flachkopf_hinweis"] = fk
         if rz_ermitteln:
            kan[-1]["restzeit_ermitteln"] = True
         if mit_kurven:
            werte = []
            for w in restzeit.ausduennen(list(getattr(k, "messwerte", []) or []), 600):
               try:
                  werte.append((int(float(w[0])), float(w[1]), float(w[2])))
               except Exception:
                  pass
            kurven[(gid, nr)] = werte
      frei = bool(b is not None and sammlungen.schreiben_freigegeben(b, getattr(co, "seriennummer", "") or ""))
      geraete.append(dict(id=gid, nr=int(getattr(g, "nr", 1) or 1), name=getattr(g, "name", ""),
                          modell=getattr(b, "name", ""), treiber=getattr(b, "schluessel", ""),
                          kennung=getattr(g, "kennung", ""), verbunden=verbunden, schreiben_freigegeben=frei,
                          kanaele=kan, **merk_felder(getattr(g, "modell", "") or getattr(b, "schluessel", ""),
                                                     getattr(g, "port", ""), getattr(co, "seriennummer", ""))))
   return geraete, kurven


def merk_felder(modell, port, sn="", vorgabe=None):
   """Mac-App 0.8.6: Felder port, seriennummer, merken, merk_id fürs Geräteabbild (Status, API, Lotse).
   Liefert die Felder für das Abbild. / 0.8.6: returns the fields port, serial number, remembered status for the
   device snapshot."""
   try:
      from . import geraetemerker
      merken, mid = geraetemerker.status(modell, port, sn or "")
   except Exception:
      merken, mid = None, None
   if vorgabe in ("eigen", "leih"):
      merken = vorgabe
   return dict(port=port or "", seriennummer=sn or "", merken=merken, merk_id=mid)


def befehl_in_app(alc, ui_call):
   """Befehlsfunktion für das Programmfenster: führt Start/Stopp im GUI-Thread aus.
   command function for the window: runs start/stop in the GUI thread."""
   import queue

   def befehl(geraet_id, kanal_nr, aktion):
      """Kanal suchen und Start/Stopp im GUI-Thread ausführen; wartet höchstens 10 s auf das Ergebnis.
      find the channel and run start/stop in the GUI thread; waits at most 10 s for the result."""
      g = next((x for x in alc.geraete if "g%d" % int(getattr(x, "nr", 1) or 1) == geraet_id), None)
      if g is None or kanal_nr not in g.kanaele:
         return False, "unbekannt"
      k = g.kanaele[kanal_nr]
      erg = queue.Queue()

      def im_gui():
         """Läuft im GUI-Thread, legt (ok, text) in die Schlange. / runs in the GUI thread, puts (ok, text) into the queue."""
         try:
            erg.put(start_stopp(k, aktion))
         except Exception as e:
            erg.put((False, str(e)))
      ui_call(im_gui)
      try:
         return erg.get(timeout=10)
      except Exception:
         return False, "Zeitüberschreitung"
   return befehl


def start_stopp(k, aktion):
   """GUI-Thread: Start nur mit dem eingestellten Programm, nur mit erkanntem Akku und bestandener Startprüfung;
   Stopp immer. / start only with the set program, detected battery and passed start check; stop always."""
   if aktion == "stopp":
      if k.KanStatus != KSTAT_AKTIV:
         return True, "Kanal läuft nicht"
      k.do_stop()
      return True, "Stopp gesendet"
   if k.KanStatus == KSTAT_AKTIV:
      return True, "Kanal läuft schon"
   if k.AkStatus != AKSTAT_AKKU_ANG or not k.CNenn or k.Progr in (None, PROG_UNKNOWN):
      return False, "Kein Akku erkannt oder kein Programm eingestellt – Start nur am Gerät bzw. im Programm"
   m = k.alc7t.commobject.start_pruefen(k)
   if m:
      # Mac-App 0.9.3: Zeilen mit „; “ verbinden – so übersetzt der Katalog jede Zeile
      # 0.9.3: join lines with "; " so the catalogue translates each line
      return False, "Startprüfung: " + "; ".join(z_.strip() for z_ in m.strip().splitlines() if z_.strip())
   # Mac-App 0.9.2: erster Start mit einem nicht am echten Gerät erprobten Treiber nur mit Rückfrage im Programm
   # 0.9.2: first start with a driver not tried on a real device only with the question in the program
   from . import sammlungen
   co = k.alc7t.commobject
   # Mac-App 0.9.2: mit gemeldeter Firmware (neuer als bekannt → erst Rückfrage im Programm)
   # 0.9.2: with the reported firmware (newer than known → question in the program first)
   fw = getattr(co, "version", "") or getattr(k.alc7t, "version", "") or ""
   if sammlungen.erststart_noetig(getattr(co, "b", None), getattr(co, "seriennummer", "") or "", fw):
      from . import texte as T
      from . import firmware as _FW
      if _FW.neuer_als_bekannt(getattr(co, "b", None), fw):
         return False, T.t("firmware_hinweis.api_neuer", "de", fw=_FW.zerlegen(fw)[1])
      return False, T.t("erststart.api_nur_programm", "de")
   # Mac-App 0.9.2: nie ohne Akku starten (sonst wird die Messung nirgends gespeichert)
   # 0.9.2: never start without a battery (else the measurement is stored nowhere)
   hatte = bool(getattr(k, "akku_nr", ""))
   nr = k.akku_vor_start() if hasattr(k, "akku_vor_start") else getattr(k, "akku_nr", "x")
   if not nr:
      return False, "Kein Akku zugeordnet – bitte zuerst über den Ladelotsen oder im Programm zuordnen"
   k.von_app = True
   k.do_start()
   if not hatte:
      try:
         from . import akkudb
         akkudb.ereignis(nr, k.schluessel, "start", "%s über die Schnittstelle gestartet (Akku %s zuletzt auf diesem "
                         "Kanal)" % (dict_programme.get(k.Progr, "Programm"), nr))
      except Exception:
         pass
   return True, "Start gesendet (%s)" % dict_programme.get(k.Progr, "?")
