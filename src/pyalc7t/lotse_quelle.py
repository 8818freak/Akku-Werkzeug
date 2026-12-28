# -*- coding: utf-8 -*-
# Mac-App 0.7.0: Anbindung des Ladelotsen an Programmfenster und Dienst (Gerätesicht, „Leg los“, Spannung lesen)
# Mac app 0.7.0: binding of the charging pilot to the window and the service (device view, "go", read voltage)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Die Logik steht in lotse.py (ohne Qt). Hier nur, WIE gestartet wird:
# - Programmfenster: wie der Schnellstart – Kanal programmieren (Akkutyp, Zellen, Kapazität, Ströme), Programm
#   einstellen, starten; do_start() enthält die normale Startprüfung und das Sicherheitsnetz (Zurücklesen).
# - Dienst ohne Bildschirm: programmiert nichts; Start nur, wenn das Gerät schon genau so eingestellt ist.
# the logic is in lotse.py (no Qt). Here only HOW to start: window = like quick start (program, set program, start,
# with the normal start check and the read-back safety net); headless service = no programming, start only if the
# device is already set exactly like this.
#
import queue
import threading

from .alccore import *
from . import lotse as L


def _akku(nummer):
   from .akkudb import akku
   return akku(nummer)


def plan_pruefen(nummer, zweck, gid, kanal, geraete, ilad=None, ientl=None, programm=None, schritt=None):
   """Vorschlag für genau diesen Kanal neu rechnen und Überstimmungen prüfen. Liefert (eintrag, fehler, abweichung).
   Überstimmte Ströme werden auf die Kanalgrenze begrenzt und mit der Startprüfung des Treibers geprüft.
   recompute the suggestion for exactly this channel and check overrides; returns (entry, error, deviation)."""
   a = _akku(nummer)
   if a is None:
      return None, "Akku %s ist nicht erfaßt" % nummer, {}
   if a["vorlage_id"] is None or a["vname"] is None:
      return None, "Dem Akku %s ist kein Akkutyp zugeordnet" % nummer, {}
   if schritt is None:
      o = L.offener_schritt(nummer)
      schritt = o[1] if o and o[0] == zweck else 0
   e = L.bewerten(a, zweck, geraete, schritt)
   x = next((y for y in e["alle"] if y["gid"] == gid and int(y["kanal"]) == int(kanal)), None)
   # Mac-App 0.8.6: gemerktes, ausgeschaltetes Gerät – erst einschalten und verbinden
   # 0.8.6: remembered device that is off – switch on and connect first
   nv = next((y for y in e.get("nicht_verbunden") or [] if y["gid"] == gid and int(y["kanal"]) == int(kanal)), None)
   if x is None and nv is not None:
      return None, nv["aufforderung"], {}
   if x is None:
      u = next((y for y in e["ungeeignet"] if y["gid"] == gid and int(y["kanal"]) == int(kanal)), None)
      return None, "Kanal ungeeignet: %s" % (u["grund"] if u else "unbekannt"), {}
   if x["belegt"]:
      return None, "%s ist belegt%s" % (x["titel"], (" (frei in %s)" % L.dauer_text(x["restzeit_s"]))
                                         if x.get("restzeit_s") else ""), {}
   abw = {}
   g = next(gg for gg in geraete if gg.gid == gid)
   w = g.kanaele[int(kanal)]
   if programm is not None and int(programm) != x["programm"]:
      b = getattr(g.co, "b", None)
      try:
         erlaubt = b.erlaubte_programme(a["akkutyp"], a["chemie"] or "") if b is not None else []
      except Exception:
         erlaubt = []
      if int(programm) not in erlaubt:
         return None, "Programm am Gerät für diesen Akkutyp nicht erlaubt", {}
      abw["Programm"] = dict_programme.get(int(programm), "?")
      x = dict(x, programm=int(programm), programm_name=dict_programme.get(int(programm), "?"))
   unenn = (a["zellen"] or 1) * dict_akku_spannung.get(a["akkutyp"], 1.2)
   for feld, wert, laden in (("ilad", ilad, True), ("ientl", ientl, False)):
      if wert is None:
         continue
      wert = float(wert)
      try:
         grenze = g.co.kanalgrenze(int(kanal), unenn, laden)
      except Exception:
         grenze = x[feld]
      wert = round(max(0.0, min(wert, grenze)), 3)
      if abs(wert - x[feld]) > 0.0005:
         abw["Ladestrom" if laden else "Entladestrom"] = "%s A" % L._z(wert, 3)
         x = dict(x, **{feld: wert})
   if abw:
      try:
         m = g.co.start_pruefen(L._abbild(w, a, x["programm"], x["ilad"], x["ientl"])) or ""
      except Exception as ex:
         m = str(ex)
      if m.strip():
         # Mac-App 0.9.3: Zeilen mit „; “ verbinden – so übersetzt der Katalog jede Zeile
         # 0.9.3: join lines with "; " so the catalogue translates each line
         return None, "Startprüfung: " + "; ".join(z_.strip() for z_ in m.strip().splitlines() if z_.strip()), abw
   return x, "", abw


def spannung_von(geraete, gid, kanal):
   """Gemessene Spannung des Kanals (V) oder None. / measured channel voltage."""
   g = next((x for x in geraete if x.gid == gid), None)
   w = g.kanaele.get(int(kanal)) if g is not None else None
   if w is None:
      return None
   try:
      return round(float(getattr(w, "UMess", 0) or 0), 3)
   except Exception:
      return None


def ri_von(geraete, gid, kanal):
   """Innenwiderstand in mΩ, wenn das Gerät ihn meldet (z. B. MC3000), sonst None. / internal resistance if reported."""
   g = next((x for x in geraete if x.gid == gid), None)
   w = g.kanaele.get(int(kanal)) if g is not None else None
   for name in ("Ri", "ri", "RiMess"):
      v = getattr(w, name, None) if w is not None else None
      try:
         if v is not None and float(v) > 0:
            return round(float(v), 1)
      except (TypeError, ValueError):
         pass
   return None


# =========================================================================== Programmfenster / window
def programmieren_und_starten(k, a, prog, ilad, ientl, fertig, profil_text="Ladelotse"):
   """GUI-Thread: Kanal k für Akku a programmieren, Programm einstellen und starten – wie der Schnellstart.
   fertig(ok, text) am Ende. Liefert False, wenn gar nicht begonnen wurde.
   GUI thread: program channel k for battery a, set the program and start – like the quick start."""
   from .akkudb import ereignis, geraet_von, PROGNAME
   if k.KanStatus == KSTAT_AKTIV:
      fertig(False, "%s läuft gerade" % getattr(k, "titel", "Kanal")); return False
   nr = a["nummer"]
   config = {'AKTyp': a["akkutyp"], 'AnzZellen': a["zellen"], 'CNenn': a["cnenn"], 'ILad': float(ilad),
             'IEntl': float(ientl), 'Beschreibung': ""}
   titel = getattr(k, "titel", None) or "Kanal %d" % k.kanalnummer
   # Mac-App 0.8.7: auch bei nur einem Gerät den Gerätenamen nennen / name the device even with a single device
   gname = getattr(getattr(k, "alc7t", None), "name", "") or ""
   if titel.startswith("Kanal ") and gname:
      titel = "%s · %s" % (gname, titel)

   def ende(ok, text):
      """Abschluß: bei Fehlschlag die Akkuzuordnung des Kanals lösen, dann melden.
      finish: on failure clear the channel's battery assignment, then report."""
      if not ok:
         k.akku_nr = ""
         # Mac-App 0.9.2: Anzeige mit zurücknehmen (sonst „Akku N“ ohne Zuordnung) / undo the display as well
         if getattr(k, "akku_anzeige", "") == nr:
            k.akku_anzeige = ""; k.Beschreibung = ""
      fertig(ok, text)

   def nach_start(ok):
      """Rückruf nach do_start: Ereignis ins Akkubuch schreiben und Ergebnis melden.
      callback after do_start: write the event to the battery log and report the result."""
      if ok:
         ereignis(nr, k.kanalnummer, "start", "%s gestartet durch %s (%s, %d Zelle(n), %.3f Ah, Laden %.3f A, "
                  "Entladen %.3f A)" % (PROGNAME.get(prog, "?"), profil_text, a["vname"], a["zellen"], a["cnenn"],
                                        float(ilad), float(ientl)), geraet_von(k))
      ende(ok, "%s: %s für Akku %s gestartet." % (titel, PROGNAME.get(prog, "?"), nr) if ok
           else "%s: Start abgelehnt oder fehlgeschlagen." % titel)

   def starten():
      """Akku dem Kanal zuordnen und über die normale Startprüfung (do_start) starten.
      assign the battery to the channel and start it via the normal start check (do_start)."""
      k.Beschreibung = "Akku %s" % nr
      k.akku_anzeige = nr
      k.akku_nr = nr
      try:
         k.show_conf()
      except Exception:
         pass
      if not k.do_start(nach_start, soll_progr=prog):
         ende(False, "%s: Start abgebrochen." % titel)

   def nach_programm(ok):
      """Rückruf, wenn das Programm eingestellt ist: dann starten. / callback once the program is set: then start."""
      if ok:
         starten()
      else:
         ende(False, "%s: Programm konnte nicht eingestellt werden." % titel)

   def nach_konfig(ok):
      """Rückruf nach dem Programmieren: Programm einstellen (außer Laden, das ist voreingestellt) oder gleich starten.
      callback after programming: set the program (except charging, which is the default) or start directly."""
      if not ok:
         ende(False, "%s: Programmieren fehlgeschlagen." % titel); return
      if prog != PROG_LADEN:
         if not k.do_config_program(prog, nach_programm):
            ende(False, "%s: abgebrochen." % titel)
      else:
         starten()

   if not k.kanal_programmieren(config, nach_konfig):
      ende(False, "%s: nicht programmiert." % titel)
      return False
   return True


class AppQuelle(object):
   """Lotse-Anbindung des Programmfensters für die Schnittstellen (HTTP läuft in einem anderen Faden: alles mit
   Geräteobjekten geschieht über ui_call im GUI-Thread).
   pilot binding of the window for the interfaces (HTTP runs in another thread: device objects via ui_call)."""

   programmiert = True        # Mac-App 0.8.5: das Programmfenster programmiert den Kanal selbst / programs itself

   def __init__(self, alc, ui_call):
      self.alc, self.ui_call = alc, ui_call

   def einstellen(self, nummer, gid, kanal, prog, ilad, ientl):
      """Nichts von Hand einzustellen – das Programm programmiert den Kanal. / nothing to set by hand."""
      return []

   def _im_gui(self, fn, frist=15):
      """fn im GUI-Thread ausführen und auf das Ergebnis warten (höchstens frist Sekunden); Ausnahmen weiterreichen.
      run fn in the GUI thread and wait for the result (at most frist seconds); exceptions are passed on.
      Mac-App 0.9.2: Bei Zeitüberschreitung wird fn abgesagt, falls es noch nicht begonnen hat (sonst hätte die
      Schnittstelle einen Fehler gemeldet und fn – etwa „Leg los“ – wäre später doch noch gestartet). Hat fn schon
      begonnen, wird noch einmal frist Sekunden auf sein Ergebnis gewartet.
      Mac app 0.9.2: on timeout fn is cancelled if it has not begun yet (otherwise the interface would have reported
      an error and fn – e.g. "go" – would still have started later). If fn has already begun, wait frist seconds more."""
      erg = queue.Queue()
      sperre = threading.Lock()
      stand = {"begonnen": False, "abgesagt": False}

      def lauf():
         """Läuft im GUI-Thread und legt (ok, wert) in die Schlange. / runs in the GUI thread, puts (ok, value) into the queue."""
         with sperre:
            if stand["abgesagt"]:      # Mac-App 0.9.2: zu spät – nicht mehr ausführen / too late – do not run any more
               return
            stand["begonnen"] = True
         try:
            erg.put((True, fn()))
         except Exception as e:
            erg.put((False, e))
      self.ui_call(lauf)
      try:
         ok, w = erg.get(timeout=frist)
      except queue.Empty:
         with sperre:
            if not stand["begonnen"]:
               stand["abgesagt"] = True
         if stand["abgesagt"]:
            raise RuntimeError("Zeitüberschreitung")
         try:
            ok, w = erg.get(timeout=frist)
         except queue.Empty:
            raise RuntimeError("Zeitüberschreitung")
      if not ok:
         raise w
      return w

   def bewerten(self, a, zweck):
      return self._im_gui(lambda: L.bewerten(a, zweck, L.aus_app(self.alc)))

   def spannung(self, gid, kanal):
      return self._im_gui(lambda: spannung_von(L.aus_app(self.alc), gid, kanal))

   def geraete(self):
      return L.aus_app(self.alc)

   def starten(self, nummer, zweck, gid, kanal, ilad=None, ientl=None, programm=None, benutzer=""):
      """Leg los (nur auf ausdrücklichen Auftrag): prüfen, dann programmieren und starten. Liefert (ok, text).
      go (only on explicit request): check, then program and start."""
      def im_gui():
         """Eigentlicher Ablauf im GUI-Thread: Plan prüfen, Spannung merken, programmieren und starten.
         the actual work in the GUI thread: check the plan, note the voltage, program and start."""
         geraete = L.aus_app(self.alc)
         x, fehler, abw = plan_pruefen(nummer, zweck, gid, kanal, geraete, ilad, ientl, programm)
         if x is None:
            return False, fehler
         g = next(gg for gg in geraete if gg.gid == gid)
         k = g.kanaele[int(kanal)]
         a = _akku(nummer)

         u = spannung_von(geraete, gid, kanal)

         def fertig(ok, text):
            """Ergebnis melden; nur bei Erfolg den Lotsenplan anlegen. / report the result; create the plan only on success."""
            L.melden("%s: %s" % (L.NAME, text), nummer)
            if ok:
               L.plan_anlegen(nummer, zweck, gid, kanal, benutzer, abw, u_start=u, ri_mohm=ri_von(geraete, gid, kanal))
         if not programmieren_und_starten(k, a, x["programm"], x["ilad"], x["ientl"], fertig):
            return False, "nicht begonnen"
         return True, "%s wird programmiert und gestartet (%s, Laden %s A, Entladen %s A)" % (
            x["titel"], x["programm_name"], L._z(x["ilad"], 3), L._z(x["ientl"], 3))
      return self._im_gui(im_gui)


# =========================================================================== Dienst / service
class DienstQuelle(object):
   """Lotse-Anbindung des Dienstes ohne Bildschirm. / pilot binding of the headless service."""

   programmiert = False       # Mac-App 0.8.5: der Dienst programmiert keine Kanäle / the service programs nothing

   def __init__(self, dienst):
      self.dienst = dienst

   def einstellen(self, nummer, gid, kanal, prog, ilad, ientl):
      """Mac-App 0.8.5: was am Gerät einzustellen ist (lotse.einstellen_liste), None = Kanal unbekannt.
      0.8.5: what to set on the device; None = unknown channel."""
      f = next((ff for ff in self.dienst.faeden if ff.gid == gid), None)
      w = f.kanaele.get(int(kanal)) if f is not None and hasattr(f.kanaele, "get") else None
      a = _akku(nummer)
      if w is None or a is None:
         return None
      return L.einstellen_liste(w, a, prog, float(ilad or 0), float(ientl or 0))

   def geraete(self):
      return L.aus_dienst(self.dienst)

   def bewerten(self, a, zweck):
      return L.bewerten(a, zweck, self.geraete())

   def spannung(self, gid, kanal):
      return spannung_von(self.geraete(), gid, kanal)

   def starten(self, nummer, zweck, gid, kanal, ilad=None, ientl=None, programm=None, benutzer=""):
      """Dienst: nichts programmieren – nur starten, wenn das Gerät schon genau passend eingestellt ist. Liefert (ok, text).
      service: program nothing – start only if the device is already set exactly right; returns (ok, text)."""
      geraete = self.geraete()
      x, fehler, abw = plan_pruefen(nummer, zweck, gid, kanal, geraete, ilad, ientl, programm)
      if x is None:
         return False, fehler
      f = next((ff for ff in self.dienst.faeden if ff.gid == gid), None)
      w = f.kanaele[int(kanal)]
      m = L.dienst_start_pruefen(w, _akku(nummer), x["programm"], x["ilad"], x["ientl"])
      if m:
         return False, m
      w.akku_nr = nummer
      u = spannung_von(geraete, gid, kanal)
      ok, text = f.befehl(int(kanal), "start")
      if ok:
         L.plan_anlegen(nummer, zweck, gid, kanal, benutzer, abw, u_start=u, ri_mohm=ri_von(geraete, gid, kanal))
      else:
         w.akku_nr = ""
      return ok, text
