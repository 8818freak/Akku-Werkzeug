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
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import queue
import threading

from . import texte as T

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
      return None, T.t("vm093i.u_nicht_erfasst", "de") % nummer, {}
   if a["vorlage_id"] is None or a["vname"] is None:
      return None, T.t("vm093i.u_kein_typ", "de") % nummer, {}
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
      return None, T.t("vm093i.u_ungeeignet", "de") % (u["grund"] if u else T.t("gesundheit.unbekannt", "de")), {}
   # DE: Mac-App 0.9.3.1: gemeinsame Endstufe – lädt der Partner, genau das sagen (Dialog und Schnittstelle, dort 409
   #     mit diesem Text). Ist der Partner fertig, besteht die Prüfung: das Fenster fragt vor dem Start und beendet
   #     ihn, die Schnittstelle lehnt erst beim Start ab (wie beim eigenen fertigen Kanal).
   # EN: 0.9.3.1: shared output stage – if the partner charges, say exactly that (dialog and interface, there 409
   #     with this text). If the partner has finished, the check passes: the window asks before the start and ends
   #     it, the interface refuses only at the start (as for the own finished channel).
   g_ = next((gg for gg in geraete if gg.gid == gid), None)
   w_ = g_.kanaele.get(int(kanal)) if g_ is not None and hasattr(g_.kanaele, "get") else None
   partner, art = L.EMP.ladeteil_lage(w_, g_.co, g_.kanaele) if w_ is not None and g_.verbunden else (None, None)
   if art == "laeuft" and (not L.belegt(w_) or L.fertig(w_)):
      return None, L.EMP.ladeteil_text(w_, partner, "laeuft"), {}
   if x["belegt"]:
      return None, T.t("c_lotse_quelle.belegt", "de") % (x["titel"], (T.t("c_lotse_quelle.frei_in", "de") % L.dauer_text(x["restzeit_s"]))
                                                      if x.get("restzeit_s") else ""), {}
   abw = {}
   g = next(gg for gg in geraete if gg.gid == gid)
   w = g.kanaele[int(kanal)]
   if programm is not None and int(programm) != x["programm"]:
      b = getattr(g.co, "b", None)
      try:
         erlaubt = b.erlaubte_programme(a["akkutyp"], a["chemie"] or "") if b is not None else []
      except Exception:
         _plog.warning("plan_pruefen: Planprüfung ohne Programmliste", exc_info=True)
         erlaubt = []
      if int(programm) not in erlaubt:
         return None, T.t("vm093i.u_nicht_erlaubt", "de"), {}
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
         _plog.warning("plan_pruefen: Stromgrenze nicht abfragbar, Wunschwert wird auf den Planwert", exc_info=True)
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
         return None, T.t("vm093i.u_startpruefung", "de") % "; ".join(z_.strip() for z_ in m.strip().splitlines() if z_.strip()), abw
   return x, "", abw


def spannung_von(geraete, gid, kanal):
   """Gemessene Spannung des Kanals (V) oder None. / measured channel voltage."""
   g = next((x for x in geraete if x.gid == gid), None)
   w = g.kanaele.get(int(kanal)) if g is not None else None
   if w is None:
      return None
   try:
      return round(float(getattr(w, "UMess", 0) or 0), 3)
   except (ValueError, TypeError):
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
def programmieren_und_starten(k, a, prog, ilad, ientl, fertig, profil_text=None):
   """GUI-Thread: Kanal k für Akku a programmieren, Programm einstellen und starten – wie der Schnellstart.
   fertig(ok, text) am Ende. Liefert False, wenn gar nicht begonnen wurde.
   GUI thread: program channel k for battery a, set the program and start – like the quick start."""
   from .akkudb import ereignis, geraet_von, PROGNAME
   if k.KanStatus == KSTAT_AKTIV:
      fertig(False, T.t("vm093i.u_laeuft_gerade", "de") % getattr(k, "titel", T.t("c_lotse_quelle.kanal", "de"))); return False
   # Mac-App 0.9.3.1 (fünfter Windows-Test): beschäftigter Kanal → sofort klare Ablehnung statt Wartefenster/Timeout
   # 0.9.3.1 (fifth Windows test): busy channel → clear refusal at once instead of a waiting dialog/timeout
   if getattr(k, "busy", False):
      fertig(False, T.t("c_zustand.kanal_beschaeftigt", "de")); return False
   nr = a["nummer"]
   config = {'AKTyp': a["akkutyp"], 'AnzZellen': a["zellen"], 'CNenn': a["cnenn"], 'ILad': float(ilad),
             'IEntl': float(ientl), 'Beschreibung': ""}
   titel = getattr(k, "titel", None) or T.t("c_alckanal.kanal_n", "de") % k.kanalnummer
   # Mac-App 0.8.7: auch bei nur einem Gerät den Gerätenamen nennen / name the device even with a single device
   gname = getattr(getattr(k, "alc7t", None), "name", "") or ""
   if titel.startswith(T.kennung("Kanal ")) and gname:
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
         ereignis(nr, k.kanalnummer, "start", T.t("c_lotse_quelle.gestartet_durch", "de") % (
            PROGNAME.get(prog, "?"), profil_text or L.NAME, a["vname"], a["zellen"], a["cnenn"], float(ilad),
            float(ientl)), geraet_von(k))
      ende(ok, T.t("c_lotse_quelle.gestartet", "de") % (titel, PROGNAME.get(prog, "?"), nr) if ok
           else T.t("c_lotse_quelle.start_abgelehnt", "de") % titel)

   def starten():
      """Akku dem Kanal zuordnen und über die normale Startprüfung (do_start) starten.
      assign the battery to the channel and start it via the normal start check (do_start)."""
      k.Beschreibung = T.t("c_lotse_quelle.akku_n", "de") % nr
      k.akku_anzeige = nr
      k.akku_nr = nr
      try:
         k.show_conf()
      except Exception:
         pass
      if not k.do_start(nach_start, soll_progr=prog):
         ende(False, T.t("c_lotse_quelle.start_abgebrochen", "de") % titel)

   def nach_programm(ok):
      """Rückruf, wenn das Programm eingestellt ist: dann starten. / callback once the program is set: then start."""
      if ok:
         starten()
      else:
         ende(False, T.t("c_lotse_quelle.programm_nicht", "de") % titel)

   def nach_konfig(ok):
      """Rückruf nach dem Programmieren: Programm einstellen (außer Laden, das ist voreingestellt) oder gleich starten.
      callback after programming: set the program (except charging, which is the default) or start directly."""
      if not ok:
         ende(False, T.t("c_lotse_quelle.programmieren_fehler", "de") % titel); return
      if prog != PROG_LADEN:
         if not k.do_config_program(prog, nach_programm):
            ende(False, T.t("c_lotse_quelle.abgebrochen", "de") % titel)
      else:
         starten()

   if not k.kanal_programmieren(config, nach_konfig):
      ende(False, T.t("c_lotse_quelle.nicht_programmiert", "de") % titel)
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
            raise RuntimeError(T.t("c_zustand.zeitueberschreitung", "de"))
         try:
            ok, w = erg.get(timeout=frist)
         except queue.Empty:
            raise RuntimeError(T.t("c_zustand.zeitueberschreitung", "de"))
      if not ok:
         raise w
      return w

   def bewerten(self, a, zweck):
      return self._im_gui(lambda: L.bewerten(a, zweck, L.aus_app(self.alc)))

   def spannung(self, gid, kanal):
      return self._im_gui(lambda: spannung_von(L.aus_app(self.alc), gid, kanal))

   def geraete(self):
      return L.aus_app(self.alc)

   def starten(self, nummer, zweck, gid, kanal, ilad=None, ientl=None, programm=None, benutzer="",
               plan_konflikt_ok=False):
      """Leg los (nur auf ausdrücklichen Auftrag): prüfen, dann programmieren und starten. Liefert (ok, text) oder
      (ok, text, zusatz) mit zusätzlichen Antwortfeldern (Mac-App 0.9.3.1: Plan-Konflikt, beendeter Partner).
      go (only on explicit request): check, then program and start. Returns (ok, text) or (ok, text, extra) with
      additional answer fields (0.9.3.1: plan conflict, ended partner)."""
      def im_gui():
         """Eigentlicher Ablauf im GUI-Thread: Plan prüfen, Spannung merken, programmieren und starten.
         the actual work in the GUI thread: check the plan, note the voltage, program and start."""
         geraete = L.aus_app(self.alc)
         x, fehler, abw = plan_pruefen(nummer, zweck, gid, kanal, geraete, ilad, ientl, programm)
         if x is None:
            return False, fehler
         g = next(gg for gg in geraete if gg.gid == gid)
         k = g.kanaele[int(kanal)]
         # DE: Mac-App 0.9.3.1: fertiger Kanal in Erhaltungsladung/Entladeende – über die Schnittstelle nicht
         #     selbst stoppen, sondern klar ablehnen (Antwortfelder wie bisher). / EN: 0.9.3.1: finished channel in
         #     trickle charge/end of discharge – do not stop it via the interface, refuse clearly (same fields).
         if L.fertig(k):
            return False, L.fertig_ablehnung(k)
         # Mac-App 0.9.3.1: offener Plan eines anderen Akkus auf diesem Kanal/Partner → Rückfrage wie im Fenster
         # 0.9.3.1: open plan of another battery on this channel/partner → question as in the window
         konflikt = konflikt_antwort(k, nummer, gid, plan_konflikt_ok)
         if konflikt is not None:
            return konflikt
         a = _akku(nummer)

         u = spannung_von(geraete, gid, kanal)

         def fertig(ok, text):
            """Ergebnis melden; nur bei Erfolg den Lotsenplan anlegen. / report the result; create the plan only on success."""
            L.melden("%s: %s" % (L.NAME, text), nummer)
            if ok:
               L.plan_anlegen(nummer, zweck, gid, kanal, benutzer, abw, u_start=u, ri_mohm=ri_von(geraete, gid, kanal))
         text = T.t("vm093j.ll_04", "de") % (
            x["titel"], x["programm_name"], L._z(x["ilad"], 3), L._z(x["ientl"], 3))
         # DE: Mac-App 0.9.3.1 (Gerätetest 28.12.2026): Partner mit gemeinsamer Endstufe fertig → wie Kachel und
         #     Fenster erst den Partner beenden, dann programmieren und starten, „Akku aus Kanal Y entnehmen“ melden.
         #     „bestaetigt: true“ ist hier die Rückfrage. Die Antwort kommt sofort (das Beenden läuft im Hintergrund).
         # EN: 0.9.3.1 (device test): partner sharing the output stage finished → as tile and window, end the partner
         #     first, then program and start, report "remove the battery from channel Y". "bestaetigt: true" is the
         #     question here. The answer comes at once (ending runs in the background).
         # Mac-App 0.9.3.1 (sechster Windows-Test): beschäftigter Kanal → Grund „beschäftigt“ nennen, nicht „nicht begonnen“
         # 0.9.3.1 (sixth Windows test): busy channel → give the reason "busy", not "not started"
         if getattr(k, "busy", False) or getattr(k, "_start_steht_bevor", False):
            return False, T.t("c_zustand.kanal_beschaeftigt", "de")
         partner, art = L.EMP.ladeteil_lage(k, g.co, g.kanaele)
         if art == "fertig":
            ptitel = _partner_titel(g, partner)
            palt = _partner_akku(partner)

            def weiter(ok):
               """Nach dem Partner-Stopp: Plan neu prüfen, dann programmieren und starten.
               after the partner stop: check the plan again, then program and start."""
               if not ok:
                  fertig(False, T.t("lotse0931.stopp_fehler", "de") % ptitel)
                  return
               x2, fehler2, _abw2 = plan_pruefen(nummer, zweck, gid, kanal, L.aus_app(self.alc), ilad, ientl, programm)
               if x2 is None:
                  fertig(False, T.t("c_lotse_quelle.akku_fehler", "de", nummer=nummer, fehler=fehler2))
                  return
               programmieren_und_starten(k, a, x2["programm"], x2["ilad"], x2["ientl"], fertig)
            if not partner_stoppen_dann(partner, ptitel, palt, nummer, weiter, ziel=k):
               return False, T.t("lotse0931.stopp_fehler", "de") % ptitel
            return True, partner_start_text(ptitel, palt, text), dict(partner_beendet=ptitel,
                                                                      entnehmen=entnehmen_text(ptitel, palt))
         if not programmieren_und_starten(k, a, x["programm"], x["ilad"], x["ientl"], fertig):
            return False, T.t("c_lotse_quelle.nicht_begonnen", "de")
         return True, text
      return self._im_gui(im_gui)


def _partner_titel(g, partner):
   """DE: Mac-App 0.9.3.1: Anzeigetitel des Partnerkanals („A7 · Kanal 2“). / EN: display title of the partner."""
   return L.kanal_text(g.gid, partner.kanalnummer, name=g.name if g.name and g.name != g.gid else None)


def _partner_akku(partner):
   """DE: Nummer des Akkus im Partnerkanal oder "". / EN: number of the battery in the partner channel or ""."""
   return str(getattr(partner, "akku_nr", "") or getattr(partner, "akku_anzeige", "") or "")


def entnehmen_text(ptitel, palt=""):
   """DE: Mac-App 0.9.3.1: „Akku N aus Kanal Y entnehmen – er wird nicht mehr geladen.“ (ohne Lotsennamen).
   EN: 0.9.3.1: "remove battery N from channel Y – it is no longer being charged." (without the pilot name)."""
   if palt:
      return T.KText("api0931.entnehmen", akku=palt, partner=ptitel)
   return T.KText("api0931.entnehmen_ohne", partner=ptitel)


def partner_start_text(ptitel, palt, text):
   """DE: Mac-App 0.9.3.1: Antworttext für den Schnittstellen-Start mit beendetem Partner. / EN: answer text for
   the interface start with an ended partner."""
   return T.KText("api0931.partner_start", partner=ptitel, start=text, entnehmen=entnehmen_text(ptitel, palt))


def _entnehmen_melden(ptitel, palt, nummer):
   """DE: Mac-App 0.9.3.1: deutliche Meldung „Akku aus Kanal Y entnehmen“ (Programmfenster und Dienst).
   EN: 0.9.3.1: clear note "remove the battery from channel Y" (window and service)."""
   if palt:
      L.melden(T.t("c_lotse_quelle.entnehmen", "de") % (palt, ptitel), palt)
   else:
      L.melden(T.t("c_lotse_quelle.entnehmen_ohne", "de") % (ptitel), nummer)


def partner_stoppen_dann(partner, ptitel, palt, nummer, weiter, ziel=None):
   """DE: Mac-App 0.9.3.1, GUI-Thread: fertigen Endstufen-Partner beenden (do_stop); danach „Akku entnehmen“ melden
   und weiter(True), bei Fehlschlag weiter(False) – genau einmal. Liefert False, wenn do_stop gar nicht begann.
   EN: 0.9.3.1, GUI thread: end the finished output-stage partner (do_stop); then report "remove the battery" and
   call weiter(True), on failure weiter(False) – exactly once. Returns False if do_stop did not begin at all."""
   gemeldet = []
   # Mac-App 0.9.3.1 (sechster Windows-Test): Zielkanal als „Start steht bevor“ kennzeichnen – ein Stopp in dieser
   # Zeit wird vorgemerkt (zustand.start_stopp) und verhindert den Start, statt mit „läuft nicht“ verlorenzugehen.
   # 0.9.3.1 (sixth Windows test): mark the target channel "start pending" – a stop meanwhile is queued and prevents
   # the start instead of being lost with "not running".
   if ziel is not None:
      ziel._start_steht_bevor = True

   def nach_stopp(ok=True):
      if gemeldet:
         return
      gemeldet.append(True)
      if ziel is not None:
         ziel._start_steht_bevor = False
         if getattr(ziel, "_stopp_vorgemerkt", False):
            ziel._stopp_vorgemerkt = False
            if ok:
               _entnehmen_melden(ptitel, palt, nummer)
            L.melden(T.t("c_lotse_quelle.start_vor_stopp", "de", nummer=nummer), nummer)
            return
      if not ok:
         L.melden(T.t("c_lotse_quelle.name_stopp_fehler", "de") % (ptitel), nummer)
         weiter(False)
         return
      _entnehmen_melden(ptitel, palt, nummer)
      weiter(True)
   if not partner.do_stop(nach_stopp):
      gemeldet.append(True)
      if ziel is not None:
         ziel._start_steht_bevor = False
      return False
   return True


def auto_lage(geraete, nummer, gid, kanal):
   """DE: Mac-App 0.9.3.1: gemeinsame Bedingungen für den Autostart eines wartenden Plans (Programmfenster UND
   Dienst): Gerät verbunden und freigegeben, Kanal X ruht, in X steckt ein Akku (Spannung über ENTNAHME_U), der
   Endstufen-Partner Y ist fertig (fertig() – nie unterbrechen, solange Y arbeitet), Akku bekannt. Liefert dict(g, k,
   partner, u, a, ptitel, palt, titel) oder None (dann nichts tun).
   EN: 0.9.3.1: shared conditions for the automatic start of a waiting plan (window AND service): device connected
   and unlocked, channel X idle, a battery in X, partner Y finished (never interrupt Y while it works), battery known.
   Returns a dict or None (then do nothing)."""
   g = next((gg for gg in geraete if gg.gid == gid), None)
   if g is None or not g.verbunden or not g.freigegeben:
      return None
   k = g.kanaele.get(int(kanal)) if hasattr(g.kanaele, "get") else None
   partner = L.EMP.ladeteil_partner(k, g.co, g.kanaele) if k is not None else None
   if k is None or partner is None or L.belegt(k) or not L.fertig(partner):
      return None
   u = spannung_von(geraete, gid, kanal)
   if u is None or u <= L.ENTNAHME_U:
      return None
   a = _akku(nummer)
   if a is None:
      return None
   return dict(g=g, k=k, partner=partner, u=u, a=a, ptitel=_partner_titel(g, partner), palt=_partner_akku(partner),
               titel=L.kanal_text(gid, kanal, name=g.name if g.name and g.name != gid else None))


def partner_beenden_und_starten(alc, nummer, zweck, gid, kanal):
   """DE: Mac-App 0.9.3.1 (Mathias 28.12.2026), GUI-Thread, Aufruf aus lotse.beobachten: wartender Plan auf Kanal X,
   Endstufen-Partner Y fertig (Erhaltungsladung) → Y beenden, X mit dem Plan programmieren und starten, melden „Akku N
   aus Kanal Y entnehmen“. Alle Bedingungen hier noch einmal an den echten Kanälen (auto_lage, dieselben wie im
   Dienst). Sonst nichts tun. Liefert True, wenn begonnen.
   EN: 0.9.3.1, GUI thread, called from lotse.beobachten: waiting plan on channel X, output-stage partner Y finished →
   end Y, program and start X with the plan, report "remove battery N from channel Y". All conditions are checked
   again on the real channels (auto_lage, the same as in the service). Otherwise do nothing. Returns True if begun."""
   geraete = L.aus_app(alc)
   lg = auto_lage(geraete, nummer, gid, kanal)
   if lg is None:
      return False
   k, a, u = lg["k"], lg["a"], lg["u"]

   def fertig(ok, text):
      """Ergebnis melden; nur bei Erfolg den Lotsenplan anlegen.
      report the result; create the plan only on success."""
      L.melden("%s: %s" % (L.NAME, text), nummer)
      if ok:
         L.plan_anlegen(nummer, zweck, gid, kanal, "", {}, u_start=u, ri_mohm=ri_von(geraete, gid, kanal))

   def weiter(ok):
      """Nach dem Partner-Stopp: Plan prüfen, dann programmieren und starten.
      after the partner stop: check the plan, then program and start."""
      if not ok:
         return
      x, fehler, _abw = plan_pruefen(nummer, zweck, gid, kanal, L.aus_app(alc))
      if x is None:
         L.melden(T.t("c_lotse_quelle.name_akku_fehler", "de") % (nummer, fehler), nummer)
         return
      programmieren_und_starten(k, a, x["programm"], x["ilad"], x["ientl"], fertig)

   L.melden(T.t("c_lotse_quelle.partner_fertig", "de") % (
      lg["ptitel"], nummer, lg["titel"]), nummer)
   return partner_stoppen_dann(lg["partner"], lg["ptitel"], lg["palt"], nummer, weiter, ziel=k)


def konflikt_antwort(k, nummer, gid, ok_gegeben=False):
   """DE: Mac-App 0.9.3.1 (Mathias 29.12.2026): Plan-Konflikte beim Schnittstellen-Start wie im Programmfenster
   prüfen (lotse.start_konflikte: offener Plan eines anderen Akkus hat diesen Kanal bzw. seinen Endstufen-Partner
   vorgesehen). Ohne Bestätigung (plan_konflikt_bestaetigt) → (False, Text, zusatz) mit code "plan_konflikt" und
   der Liste; sonst None (weiter starten).
   EN: 0.9.3.1: check plan conflicts at the interface start as in the window. Without confirmation → (False, text,
   extra) with code "plan_konflikt" and the list; else None (go on starting)."""
   if ok_gegeben:
      return None
   liste = L.start_konflikte(k, nummer, gid=gid)
   if not liste:
      return None
   return False, L.konflikt_text(liste, schluessel="plan0931.konflikt_api"), dict(code="plan_konflikt",
                                                                                  konflikt_liste=liste)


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

   def starten(self, nummer, zweck, gid, kanal, ilad=None, ientl=None, programm=None, benutzer="",
               plan_konflikt_ok=False):
      """Dienst: nichts programmieren – nur starten, wenn das Gerät schon genau passend eingestellt ist. Liefert (ok, text)
      oder (ok, text, zusatz) wie AppQuelle.starten.
      service: program nothing – start only if the device is already set exactly right; returns (ok, text) or
      (ok, text, extra) as AppQuelle.starten."""
      geraete = self.geraete()
      x, fehler, abw = plan_pruefen(nummer, zweck, gid, kanal, geraete, ilad, ientl, programm)
      if x is None:
         return False, fehler
      f = next((ff for ff in self.dienst.faeden if ff.gid == gid), None)
      w = f.kanaele[int(kanal)]
      if L.fertig(w):             # Mac-App 0.9.3.1: wie im Programmfenster-Weg / as on the window path
         return False, L.fertig_ablehnung(w)
      konflikt = konflikt_antwort(w, nummer, gid, plan_konflikt_ok)     # Mac-App 0.9.3.1: wie im Programmfenster
      if konflikt is not None:
         return konflikt
      m = L.dienst_start_pruefen(w, _akku(nummer), x["programm"], x["ilad"], x["ientl"])
      if m:
         return False, m
      # DE: Mac-App 0.9.3.1: fertiger Endstufen-Partner → erst beenden (wie im Programmfenster), dann starten.
      #     Erst nach der Startprüfung, damit der Partner nicht umsonst beendet wird.
      # EN: 0.9.3.1: finished output-stage partner → end it first (as in the window), then start. Only after the
      #     start check, so that the partner is not ended in vain.
      partner, art = L.EMP.ladeteil_lage(w)
      zusatz = None
      if art == "fertig":
         g = next((gg for gg in geraete if gg.gid == gid), None)
         ptitel = _partner_titel(g, partner) if g is not None else L.kanal_text(gid, partner.kanalnummer)
         palt = _partner_akku(partner)
         if not self._partner_stoppen(gid, partner):
            L.melden(T.t("c_lotse_quelle.name_stopp_fehler", "de") % (ptitel), nummer)
            return False, T.t("lotse0931.stopp_fehler", "de") % ptitel
         _entnehmen_melden(ptitel, palt, nummer)
         zusatz = dict(partner_beendet=ptitel, entnehmen=entnehmen_text(ptitel, palt))
      ok, text = self._start(f, w, nummer, zweck, gid, kanal, abw, geraete, benutzer)
      if zusatz is not None:
         return ok, (partner_start_text(zusatz["partner_beendet"], palt, text) if ok else text), zusatz
      return ok, text

   def _start(self, f, w, nummer, zweck, gid, kanal, abw, geraete, benutzer=""):
      """DE: Startbefehl an den Gerätefaden, bei Erfolg Plan anlegen. / EN: start command to the device thread, on
      success create the plan."""
      w.akku_nr = nummer
      u = spannung_von(geraete, gid, kanal)
      ok, text = f.befehl(int(kanal), "start")
      if ok:
         L.plan_anlegen(nummer, zweck, gid, kanal, benutzer, abw, u_start=u, ri_mohm=ri_von(geraete, gid, kanal))
      else:
         w.akku_nr = ""
      return ok, text

   # Mac-App 0.9.3.1: so lange wartet der Dienst, bis der beendete Partner nicht mehr aktiv gelesen wird
   # 0.9.3.1: how long the service waits until the ended partner no longer reads active
   STOPP_WARTEN_S = 15.0

   def _partner_stoppen(self, gid, partner):
      """DE: Mac-App 0.9.3.1: fertigen Endstufen-Partner über den Zustand beenden (eigener Stopp gemerkt) und warten,
      bis der Gerätefaden ihn inaktiv liest (höchstens STOPP_WARTEN_S). True bei Erfolg.
      EN: 0.9.3.1: end the finished output-stage partner via the state (own stop remembered) and wait until the device
      thread reads it inactive (at most STOPP_WARTEN_S). True on success."""
      import time
      try:
         ok, _text = self.dienst.zustand.ausfuehren(gid, int(partner.kanalnummer), "stopp", erlaubt=True)
      except Exception:
         _plog.exception("DienstQuelle._partner_stoppen: Partnerkanal beenden")
         ok = False
      if not ok:
         return False
      ende = time.monotonic() + self.STOPP_WARTEN_S
      while getattr(partner, "KanStatus", KSTAT_INAKTIV) == KSTAT_AKTIV and time.monotonic() < ende:
         time.sleep(0.2)
      return getattr(partner, "KanStatus", KSTAT_INAKTIV) != KSTAT_AKTIV

   def auto_starten(self, nummer, zweck, gid, kanal):
      """DE: Mac-App 0.9.3.1 (Mathias 29.12.2026): Autostart eines wartenden Plans im Dienst, wenn der Endstufen-
      Partner fertig ist – dieselben Bedingungen wie im Programmfenster (auto_lage). Der Dienst programmiert nichts:
      paßt die Geräteeinstellung nicht, wird der Partner NICHT beendet, sondern einmal gemeldet, was am Gerät
      einzustellen ist. Liefert True, wenn begonnen.
      EN: 0.9.3.1: automatic start of a waiting plan in the service when the output-stage partner has finished –
      the same conditions as in the window (auto_lage). The service programs nothing: if the device setting does not
      fit, the partner is NOT ended; what to set on the device is reported once. Returns True if begun."""
      geraete = self.geraete()
      lg = auto_lage(geraete, nummer, gid, kanal)
      if lg is None:
         return False
      f = next((ff for ff in self.dienst.faeden if ff.gid == gid), None)
      if f is None:
         return False
      x, fehler, abw = plan_pruefen(nummer, zweck, gid, kanal, geraete)
      m = fehler if x is None else L.dienst_start_pruefen(lg["k"], lg["a"], x["programm"], x["ilad"], x["ientl"])
      if m:
         if _AUTO_GEMELDET.get(str(nummer)) != m:
            _AUTO_GEMELDET[str(nummer)] = m
            L.melden(T.t("c_lotse_quelle.partner_startet_nicht", "de") % (
               nummer, lg["ptitel"], lg["titel"], m), nummer)
         return False
      _AUTO_GEMELDET.pop(str(nummer), None)
      L.melden(T.t("c_lotse_quelle.partner_fertig", "de") % (
         lg["ptitel"], nummer, lg["titel"]), nummer)
      if not self._partner_stoppen(gid, lg["partner"]):
         L.melden(T.t("c_lotse_quelle.name_stopp_fehler", "de") % (lg["ptitel"]), nummer)
         return False
      _entnehmen_melden(lg["ptitel"], lg["palt"], nummer)
      ok, text = self._start(f, lg["k"], nummer, zweck, gid, kanal, abw, geraete)
      L.melden("%s: %s: %s" % (L.NAME, lg["titel"], text), nummer)
      return ok


# Mac-App 0.9.3.1: zuletzt gemeldeter Grund, warum der Dienst nicht von selbst startet (je Akku, nur einmal melden)
# 0.9.3.1: last reported reason why the service does not start by itself (per battery, report once)
_AUTO_GEMELDET = {}
