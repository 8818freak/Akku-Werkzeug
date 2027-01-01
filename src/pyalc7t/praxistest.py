# -*- coding: utf-8 -*-
"""
praxistest.py – Mac-App 0.9.2: geführter Praxistest im Treibertest – Ablauf ohne Oberfläche.
praxistest.py – Mac app 0.9.2: guided practical test in the driver test – logic without UI.

Lizenz / licence: GPL v2 oder später / GPL v2 or later.

DE: Geräteunabhängig, richtet sich nach den Fähigkeiten des Treibers (Programme der Treiberdatei). Schritte:
      1. Vorbereiten („Am Ladegerät: Akku einlegen …“),
      2. je Programm (Laden, Entladen, Entladen/Laden, Test, Auffrischen – soweit der Treiber sie kennt): kurzer
         Vorgang mit kleinem Strom starten, Rückmeldung prüfen (Status aktiv, Programm, Strom), vom Programm beenden
         und prüfen, daß der Kanal steht,
      3. Abbruch am Gerät (Nutzer stoppt am Gerät, das Programm muß es erkennen),
      4. optional Akku abziehen (Fehlerfall, nur beobachten, danach vom Programm beenden).
    Jeder Schritt ist überspringbar. Ist Schreiben für den Treiber gesperrt, wird nur beobachtet (der Nutzer startet
    und beendet am Gerät, es wird nie geschrieben). Vor jedem Start gilt die Startprüfung (höchstens 1 C bzw.
    lade_c_max, Kanalgrenze, Mindeststrom, Zellen, Akkutyp, Akkuspannung).
    Ein Schritt läuft als Objekt Lauf; die Oberfläche (oder ein Test) ruft lauf.tick(co) im Gerätethread wiederholt
    auf, bis es True liefert. Jeder tick macht nur kurze Gerätezugriffe – die Oberfläche bleibt bedienbar.
EN: device-independent, follows the driver's capabilities. Steps: prepare; per program start a short process with a
    small current, check the response (status, program, current), end it from the program and verify; stop at the
    device; optionally remove the battery. Every step can be skipped. If writing is locked, only observe (never
    write). The start check (at most 1 C …) applies before each start. A step runs as a Lauf object; the UI (or a
    test) calls lauf.tick(co) repeatedly in the device thread until it returns True.
"""
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import time

from .alccore import (KSTAT_AKTIV, PROG_LADEN, PROG_ENTLADEN, PROG_ENTLADEN_LADEN, PROG_TEST, PROG_REFRESH,
                      AKSTAT_KEIN_AKKU, AKSTAT_FEHLER, dict_programme, dict_akku_status, dict_akku_uzelle_max)
from . import texte as T

# Programme, die der Praxistest prüft (Reihenfolge) / programs checked by the practical test (order)
PROGRAMME = (PROG_LADEN, PROG_ENTLADEN, PROG_ENTLADEN_LADEN, PROG_TEST, PROG_REFRESH)
WARTEN_S = 20          # so lange auf die Rückmeldung eines gestarteten Vorgangs warten / wait for the response
LAUFZEIT_S = 6         # so lange läuft ein erkannter Vorgang, bevor das Programm ihn beendet / run before stopping
GERAET_FRIST_S = 180   # so lange auf eine Handlung am Gerät warten / wait for an action at the device
ERGEBNISSE = ("ok", "fehler", "uebersprungen", "beobachtet", "gesperrt", "offen")


def _z(x, sprache_=None):
   """Zahl ohne Endnullen mit dem Dezimalzeichen der Sprache. / number with the language's decimal sign."""
   s = ("%.3f" % float(x)).rstrip("0").rstrip(".")
   return s.replace(".", T._sprachwert(sprache_, "dezimal", "."))


def programmname(p, sprache_=None):
   """Programmname in der Sprache (über die vorhandenen Programmnamen). / program name in the language."""
   # Mac-App 0.9.4: herstellerneutraler Name / manufacturer-neutral name
   from . import programmnamen as _PN094
   if _PN094.schluessel(p) is None:
      return T.Wort(dict_programme.get(p, str(p))).text(sprache_ or T.sprache())
   return _PN094.neutral(p, sprache_ or T.sprache())


def darf_schreiben(co, sn=""):
   """Darf der Praxistest schreiben (Treiber freigegeben)? Sonst nur beobachten. / may the test write?"""
   from . import sammlungen
   return bool(sammlungen.schreiben_freigegeben(co.b, sn))


def strom(co, kanal, kap_ah):
   """Kleiner Strom wie im Kurztest: höchstens 50 mA und C/10, nicht unter dem Kanal-Mindeststrom.
   small current as in the short test: at most 50 mA and C/10, not below the channel minimum."""
   from . import treibertest as TT
   return TT.kurztest_strom(co, kanal, kap_ah)


def startpruefung(co, kanal, akkutyp, zellen, kap_ah, i, u_mv=None, sprache_=None):
   """Liste der Einwände gegen den Start (leer = in Ordnung): höchstens lade_c_max (sonst 1 C), Kanalgrenze,
   Mindeststrom, Zellenzahl, Akkutyp des Geräts, Akkuspannung vor dem Start.
   list of objections against the start (empty = fine): at most lade_c_max (else 1 C), channel limit, minimum current,
   cells, battery type of the device, battery voltage before the start."""
   b = co.b
   f = []
   code = b.typ_nach_app(akkutyp) if hasattr(b, "typ_nach_app") else None
   t = b.typ_nach_code(code) if code is not None and hasattr(b, "typ_nach_code") else None
   if code is None or t is None:
      f.append(T.t("praxistest.sp_typ", sprache_))
   c_max = float((t or {}).get("lade_c_max") or 1.0)
   c_max = min(c_max, 1.0)                                  # nie über 1 C / never above 1 C
   if kap_ah <= 0 or i > kap_ah * c_max + 0.0005:
      f.append(T.t("praxistest.sp_c", sprache_, strom=_z(i, sprache_), c=_z(c_max, sprache_)))
   try:
      grenze = float(co.kanalgrenze(kanal, max(0.1, zellen * 1.2), True))
      if i > grenze + 0.0005:
         f.append(T.t("praxistest.sp_grenze", sprache_, grenze=_z(grenze, sprache_)))
   except Exception:
      _plog.warning("startpruefung: Stromgrenze im Praxistest nicht prüfbar", exc_info=True)
   smin = (b.daten.get("kanaele", {}) or {}).get("strom_min") or []
   if smin:
      lo = float(smin[min(kanal, len(smin)) - 1])
      if lo > kap_ah * c_max + 0.0005:
         f.append(T.t("praxistest.sp_min", sprache_, min=_z(lo, sprache_)))
   zmax = (t or {}).get("zellen_max")
   if isinstance(zmax, list) and zmax:
      zm = int(zmax[min(kanal, len(zmax)) - 1])
      if zellen > zm:
         f.append(T.t("praxistest.sp_zellen", sprache_, max=zm))
   if u_mv is not None:
      umax = dict_akku_uzelle_max.get(akkutyp, 1.6) * zellen
      if u_mv / 1000.0 > umax:
         f.append(T.t("praxistest.sp_spannung", sprache_, spannung=_z(u_mv / 1000.0, sprache_)))
   return f


def schritte(co, sn="", mit_abziehen=False, sprache_=None):
   """Schrittliste je nach Treiber: dict(id, art, programm, titel, optional). art: vorbereiten | programm |
   beobachten | geraet_stopp | abziehen. Gesperrter Treiber → beobachten statt programm, kein Abziehen-Start.
   step list depending on the driver; locked driver → observe instead of program."""
   schreiben = darf_schreiben(co, sn)
   try:
      progs = [p for p in PROGRAMME if p in (co.b.app_programme() or [])]
   except Exception:
      _plog.debug("schritte: Programmliste, Rückfall auf Laden", exc_info=True)
      progs = [PROG_LADEN]
   s = [dict(id="vorbereiten", art="vorbereiten", programm=None, titel=T.t("praxistest.s_vorbereiten", sprache_),
             optional=False)]
   for p in progs:
      n = programmname(p, sprache_)
      if schreiben:
         s.append(dict(id="programm.%d" % p, art="programm", programm=p, optional=False,
                       titel=T.t("praxistest.s_programm", sprache_, programm=n)))
      else:
         s.append(dict(id="beobachten.%d" % p, art="beobachten", programm=p, optional=False,
                       titel=T.t("praxistest.s_beobachten", sprache_, programm=n)))
   if schreiben:
      s.append(dict(id="geraet_stopp", art="geraet_stopp", programm=PROG_LADEN, optional=False,
                    titel=T.t("praxistest.s_geraet_stopp", sprache_)))
      if mit_abziehen:
         s.append(dict(id="abziehen", art="abziehen", programm=PROG_LADEN, optional=True,
                       titel=T.t("praxistest.s_abziehen", sprache_)))
   return s


def rueckmeldung(co, kanal):
   """Ein Blick auf den Kanal: dict(status, programm, akkustatus, u_mv, i_ma). Fehlt ein Wert, steht None da.
   one look at the channel; a missing value is None."""
   r = dict(status=None, programm=None, akkustatus=None, u_mv=None, i_ma=None)
   for k, fn in (("status", "read_KanStatus"), ("programm", "read_Progr"), ("akkustatus", "read_AkStatus")):
      try:
         r[k] = getattr(co, fn)(kanal)
      except Exception:
         _plog.debug("rueckmeldung: Rückmeldewert fehlt", exc_info=True)
   try:
      m = co.read_Mess(kanal)
      r["u_mv"], r["i_ma"] = int(m[0]), abs(int(m[1]))
   except Exception:
      _plog.debug("rueckmeldung: Meßwert fehlt", exc_info=True)
   return r


class Lauf(object):
   """Ein Schritt des Praxistests als kleiner Zustandsautomat. tick(co) im Gerätethread aufrufen, bis True kommt;
   anweisung() liefert den aktuellen Text für „Am Ladegerät: …“, ergebnis das Ergebnis.
   one step of the practical test as a small state machine; call tick(co) in the device thread until it returns True."""

   def __init__(self, schritt, kanal, akkutyp, zellen, kap_ah, sprache_=None, uhr=time.monotonic,
                warten_s=WARTEN_S, laufzeit_s=LAUFZEIT_S, frist_s=GERAET_FRIST_S):
      """Schritt (aus schritte()), Kanal und Akku festlegen; uhr/warten_s … sind für Tests einstellbar.
      sets step, channel and battery; clock and times can be set for tests."""
      self.s, self.kanal, self.akkutyp, self.zellen, self.kap = schritt, kanal, akkutyp, zellen, kap_ah
      self.sp, self.uhr = sprache_, uhr
      self.warten_s, self.laufzeit_s, self.frist_s = warten_s, laufzeit_s, frist_s
      self.phase = "start"
      self.t0 = None
      self.zeilen = []
      self.ergebnis = "offen"
      self.gestartet = False       # haben WIR den Kanal gestartet? / did WE start the channel?
      self.strom_a = None
      self.erkannt = dict(status=False, programm=False, strom=False)
      self.vorher = None

   # ------------------------------------------------------------------ Anzeige / display
   def anweisung(self):
      """Text für die Zeile „✋ Am Ladegerät: …“ (oder "" ohne Handlung). / text for the "at the charger" line."""
      k, a = self.kanal, self.s["art"]
      n = programmname(self.s.get("programm"), self.sp) if self.s.get("programm") is not None else ""
      if a == "vorbereiten":
         return T.t("praxistest.a_vorbereiten", self.sp, kanal=k)
      if a == "programm":
         return T.t("praxistest.a_programm", self.sp, kanal=k)
      if a == "beobachten":
         return T.t("praxistest.a_beobachten_stopp" if self.phase == "warten_aus" else "praxistest.a_beobachten",
                    self.sp, kanal=k, programm=n)
      if a == "geraet_stopp":
         return T.t("praxistest.a_geraet_stopp" if self.phase == "warten_aus" else "praxistest.a_warten", self.sp, kanal=k)
      if a == "abziehen":
         if self.phase == "fertig":
            return T.t("praxistest.a_abziehen_zurueck", self.sp)
         return T.t("praxistest.a_abziehen" if self.phase == "warten_abzug" else "praxistest.a_warten", self.sp, kanal=k)
      return ""

   def _d(self, schluessel, **w):
      self.zeilen.append(T.t("praxistest." + schluessel, self.sp, **w))

   def _ende(self, ergebnis):
      """Ergebnis merken und die Phase auf „fertig“ setzen; liefert True.
      store the result and set the phase to "fertig"; returns True."""
      self.ergebnis = ergebnis
      self.phase = "fertig"
      return True

   def bericht(self):
      """dict(id, titel, ergebnis, zeilen) für den Treibertest-Bericht. / entry for the driver test report."""
      return dict(id=self.s["id"], titel=self.s["titel"], ergebnis=self.ergebnis, zeilen=list(self.zeilen))

   # ------------------------------------------------------------------ Bedienung / operation
   def erledigt(self):
      """„Erledigt“ beim Vorbereiten. / "done" when preparing."""
      if self.s["art"] == "vorbereiten":
         return self._ende("ok")
      return False

   def ueberspringen(self, co=None):
      """Schritt überspringen; einen von uns gestarteten Kanal vorher stoppen. / skip; stop a channel we started."""
      if co is not None and self.gestartet:
         self._stopp(co)
      self._d("e_uebersprungen")
      return self._ende("uebersprungen")

   def abbrechen(self, co):
      """Sofort aufhören und – wenn wir gestartet haben – den Kanal stoppen. / stop now, stop our channel."""
      if self.gestartet:
         self._stopp(co)
      if self.phase != "fertig":
         self._ende("uebersprungen")

   def _stopp(self, co):
      """Kanal vom Programm beenden und prüfen; True, wenn er steht. / stop the channel and verify."""
      try:
         co.write_KanAktivieren(self.kanal, 0)
         st = co.read_KanStatus(self.kanal)
      except Exception as e:
         self._d("d_fehler", text=getattr(e, "value", None) or str(e))
         return False
      self.gestartet = st == KSTAT_AKTIV
      self._d("d_gestoppt" if st != KSTAT_AKTIV else "d_nicht_gestoppt")
      return st != KSTAT_AKTIV

   def _starten(self, co):
      """Startprüfung, dann kurzen Vorgang mit kleinem Strom starten. False = nicht gestartet (Ergebnis gesetzt).
      start check, then start a short process with a small current. False = not started (result set)."""
      vor = rueckmeldung(co, self.kanal)
      if vor["status"] == KSTAT_AKTIV:
         self._d("d_laeuft_schon", kanal=self.kanal)
         self._ende("uebersprungen")
         return False
      i = strom(co, self.kanal, self.kap)
      einwaende = startpruefung(co, self.kanal, self.akkutyp, self.zellen, self.kap, i, vor["u_mv"], self.sp)
      if einwaende:
         for x in einwaende:
            self._d("d_startpruefung", text=x)
         self._ende("fehler")
         return False
      try:
         co.write_AKTyp(self.kanal, self.akkutyp)
         co.write_AnzZellen(self.kanal, self.zellen)
         co.write_CNenn(self.kanal, self.kap)
         co.write_ILad(self.kanal, i)
         co.write_IEntl(self.kanal, i)
         co.write_Progr(self.kanal, self.s["programm"])
         co.write_KanAktivieren(self.kanal, 1)
      except Exception as e:
         self._d("d_fehler", text=getattr(e, "value", None) or str(e))
         self.gestartet = True                      # vorsichtshalber stoppen / stop to be safe
         self._stopp(co)
         self._ende("fehler")
         return False
      self.gestartet, self.strom_a = True, i
      self._d("d_gestartet", strom=_z(i, self.sp))
      return True

   def _pruefen(self, r):
      """Rückmeldung bewerten (Status aktiv, erwartetes Programm, Strom > 0) und merken.
      evaluate the response (status active, expected program, current > 0)."""
      if r["status"] == KSTAT_AKTIV:
         self.erkannt["status"] = True
      if r["programm"] is not None and r["programm"] == self.s.get("programm"):
         self.erkannt["programm"] = True
      self.letztes_programm = r["programm"]
      if r["i_ma"]:
         self.erkannt["strom"] = True
         self.letzter_strom = r["i_ma"]
      return all(self.erkannt.values())

   def _bewertung_schreiben(self):
      """Die drei Erkennungen als Zeilen; True, wenn alle stimmen. / the three recognitions as lines."""
      e = self.erkannt
      self._d("d_status" if e["status"] else "d_status_nein")
      if e["programm"]:
         self._d("d_programm", programm=programmname(self.s.get("programm"), self.sp))
      else:
         g = getattr(self, "letztes_programm", None)
         self._d("d_programm_nein", erwartet=programmname(self.s.get("programm"), self.sp),
                 gemeldet=programmname(g, self.sp) if g is not None else "–")
      if e["strom"]:
         self._d("d_strom", strom=_z(getattr(self, "letzter_strom", 0) / 1000.0, self.sp))
      else:
         self._d("d_strom_nein")
      return all(e.values())

   def tick(self, co):
      """Einen kurzen Schritt am Gerät ausführen; True = Schritt fertig. / perform one short step; True = done."""
      a = self.s["art"]
      jetzt = self.uhr()
      if self.phase == "fertig":
         return True
      if a == "vorbereiten":
         return False                                # wartet auf „Erledigt“ / waits for "done"
      if a in ("programm", "geraet_stopp", "abziehen"):
         if self.phase == "start":
            if not self._starten(co):
               return True
            self.phase, self.t0 = "warten_an", jetzt
            return False
         if self.phase == "warten_an":
            r = rueckmeldung(co, self.kanal)
            alle = self._pruefen(r)
            if a == "programm":
               if (alle and jetzt - self.t0 >= min(self.laufzeit_s, self.warten_s)) or jetzt - self.t0 >= self.warten_s:
                  ok = self._bewertung_schreiben()
                  gestoppt = self._stopp(co)
                  return self._ende("ok" if ok and gestoppt else "fehler")
               return False
            if alle:                                 # läuft – jetzt ist der Nutzer dran / running – user's turn
               self.phase, self.t0, self.vorher = ("warten_aus" if a == "geraet_stopp" else "warten_abzug"), jetzt, r
               return False
            if jetzt - self.t0 >= self.warten_s:
               self._bewertung_schreiben()
               self._stopp(co)
               return self._ende("fehler")
            return False
         if self.phase == "warten_aus":              # Abbruch am Gerät / stop at the device
            r = rueckmeldung(co, self.kanal)
            if r["status"] is not None and r["status"] != KSTAT_AKTIV:
               self.gestartet = False
               self._d("d_geraet_stopp", sekunden=int(round(jetzt - self.t0)))
               return self._ende("ok")
            if jetzt - self.t0 >= self.frist_s:
               self._d("d_zeit", sekunden=int(self.frist_s))
               self._stopp(co)
               return self._ende("fehler")
            return False
         if self.phase == "warten_abzug":            # Akku abgezogen? / battery removed?
            r = rueckmeldung(co, self.kanal)
            beob = []
            if r["akkustatus"] is not None and r["akkustatus"] in (AKSTAT_KEIN_AKKU, AKSTAT_FEHLER) \
                  and r["akkustatus"] != (self.vorher or {}).get("akkustatus"):
               beob.append(T.t("praxistest.d_abzug_status", self.sp,
                               status=T.Wort(dict_akku_status.get(r["akkustatus"], str(r["akkustatus"]))).text(
                                  self.sp or T.sprache())))
            if r["status"] is not None and r["status"] != KSTAT_AKTIV:
               beob.append(T.t("praxistest.d_abzug_aus", self.sp))
               self.gestartet = False
            if r["i_ma"] == 0:
               beob.append(T.t("praxistest.d_abzug_strom", self.sp))
            if beob or jetzt - self.t0 >= self.frist_s:
               self._d("d_abzug", text=", ".join(beob) if beob else T.t("praxistest.d_abzug_nichts", self.sp))
               if self.gestartet:
                  self._stopp(co)
               return self._ende("beobachtet")
            return False
      if a == "beobachten":                          # nur lesen / read only
         r = rueckmeldung(co, self.kanal)
         if self.phase == "start":
            self.phase, self.t0 = "warten_an", jetzt
         if self.phase == "warten_an":
            if self._pruefen(r):
               self._bewertung_schreiben()
               self.phase, self.t0 = "warten_aus", jetzt
               return False
            if jetzt - self.t0 >= self.frist_s:
               self._d("d_zeit", sekunden=int(self.frist_s))
               self._bewertung_schreiben()
               return self._ende("fehler")
            return False
         if self.phase == "warten_aus":
            if r["status"] is not None and r["status"] != KSTAT_AKTIV:
               self._d("d_geraet_stopp", sekunden=int(round(jetzt - self.t0)))
               return self._ende("beobachtet")
            if jetzt - self.t0 >= self.frist_s:
               self._d("d_zeit", sekunden=int(self.frist_s))
               return self._ende("fehler")
            return False
      return False


def zusammenfassung(laeufe, sprache_=None):
   """Zählung der Ergebnisse als Text. / count of the results as text."""
   e = [l.ergebnis if hasattr(l, "ergebnis") else l.get("ergebnis") for l in laeufe]
   return T.t("praxistest.fertig", sprache_, ok=e.count("ok"), fehler=e.count("fehler"),
              beobachtet=e.count("beobachtet"), ueber=e.count("uebersprungen"))


def bericht(kanal, akkutyp, zellen, kap_ah, strom_a, schreiben, laeufe):
   """Abschnitt „praxistest“ für den Treibertest-Bericht (ohne persönliche Daten).
   section "praxistest" for the driver test report (no personal data)."""
   return dict(kanal=int(kanal), akkutyp=int(akkutyp), zellen=int(zellen), kap_ah=float(kap_ah),
               strom_a=float(strom_a or 0), modus="schreiben" if schreiben else "beobachten",
               schritte=[l.bericht() if hasattr(l, "bericht") else dict(l) for l in laeufe])
