# -*- coding: utf-8 -*-
# Mac-App: LSD bestimmen – prüfen, ob ein NiMH-Akku geringe Selbstentladung hat (LSD = low self-discharge).
#
# Ablauf (Zustand vollständig in der Tabelle lsd_pruefung, übersteht also Neustarts):
#   1. „laden“:   Referenz messen und voll laden – Test (laden → entladen = Kapazität → laden) oder Entladen/Laden.
#   2. „warten“:  Akku liegt N Tage (28/90/180) unberührt; die Ladeerinnerung schweigt, der Schnellstart warnt.
#   3. „messen“:  fällig – Restkapazität mit „Entladen“ (oder Entladen/Laden) messen.
#   4. „fertig“:  Rest in % der Referenz → Bewertung nach Wartezeit, Logbuch, Frage nach dem LSD-Häkchen des Akkutyps.
#
# Schwellen (Begründung): Gewöhnliche NiMH-Zellen verlieren im ersten Monat etwa 20–30 % (die ersten Tage
# am meisten), danach langsamer (etwa 10–15 % je Monat); nach 90 Tagen bleiben typisch 40–60 %, nach 180 Tagen
# 25–50 %. LSD-Zellen (eneloop & Co.) verlieren in den ersten Tagen wenige Prozent, danach etwa 1–2 % je Monat:
# nach 28 Tagen 90–95 %, nach 90 Tagen 85–90 %, nach 180 Tagen 80–88 %, nach einem Jahr 70–85 %.
# Die Grenzen liegen jeweils mit Abstand dazwischen (gealterte LSD-Zellen verlieren etwas mehr, gute
# Standardzellen etwas weniger); dazwischen heißt das Ergebnis „unsicher“. Nach 28 Tagen liegen beide Sorten
# noch nah beieinander – deshalb ist die kurze Wartezeit weniger sicher. Zwischenwerte werden linear eingeschoben.
#
# EN: Mac app: determine LSD – check whether a NiMH battery has low self-discharge. The state lives in the table
#     lsd_pruefung (survives restarts). Steps: "laden" (measure the reference and charge full), "warten" (the
#     battery rests 28/90/180 days untouched), "messen" (due: measure the remaining capacity with a discharge),
#     "fertig" (remainder in % of the reference → rating by waiting time, log book, offer to set the LSD flag of
#     the battery type). Thresholds: ordinary NiMH keeps about 40–60 % after 90 days, LSD cells 85–90 %; the
#     limits lie with a margin in between, values in the gap are rated "uncertain"; after 28 days both kinds are
#     still close, so the short waiting time is less reliable. Values in between are interpolated linearly.
import datetime
import os
import subprocess
import threading
import uuid
from PySide6 import QtCore, QtWidgets, QtGui
from .alccore import *
from . import plattform   # Mac-App: Kalender/Öffnen je System / calendar/open per OS

NAME = "pyalc7t"                 # Schlüssel-Präfix in der App-Konfiguration
WARTEZEITEN = ((28, "28 Tage – schnell, aber weniger sicher"),
               (90, "90 Tage – empfohlen"),
               (180, "180 Tage – am sichersten"))
STANDARD_TAGE = 90
REFERENZ_PROGRAMME = ("Test", "Entladen/Laden")      # danach ist der Akku voll und die Kapazität bekannt
MESS_PROGRAMME = ("Entladen", "Entladen/Laden")      # beginnen mit dem Entladen → messen den Rest
# (Tage, LSD ab … %, keine LSD bis … %)
SCHWELLEN = ((28, 88, 80), (90, 75, 60), (180, 70, 50), (365, 65, 40))
MIN_TAGE = 14                    # darunter ist kein Urteil möglich
AKTIV = ("laden", "warten", "messen")
PHASEN = {"laden": "Referenz messen und laden", "warten": "wartet", "messen": "Restkapazität messen",
          "fertig": "fertig", "abgebrochen": "abgebrochen"}
BEWERTUNG = {"lsd": "geringe Selbstentladung (LSD)", "keine": "keine LSD-Zelle (normale Selbstentladung)",
             "unsicher": "unsicher"}
PRUEF_STUNDEN = 6
# Mac-App 3.3: zweite Art „Selbstentladungstest“ für alle Zellchemien (gleicher Ablauf, Ergebnis in % je Monat)
# second kind "self-discharge test" for all chemistries (same procedure, result in % per month)
ARTNAME = {"lsd": "LSD-Prüfung", "selbstentladung": "Selbstentladungstest"}
WARTEZEITEN_SE = ((14, "14 Tage – schnell, für Nickel und NiZn"), (28, "28 Tage – empfohlen"),
                  (90, "90 Tage – für Lithium und Blei genauer"))
MONAT = 30.44
# üblicher Verlust in % je Monat (Mittel über die Wartezeit, Zimmertemperatur) je Familie
# usual loss in % per month (average over the waiting time, room temperature) per family
TYPISCH = {"nimh": (12.0, 30.0), "lsd": (0.5, 4.0), "nicd": (8.0, 20.0), "blei": (2.0, 6.0),
           "liion": (1.0, 4.0), "lipo": (1.0, 4.0), "lifepo4": (1.0, 3.5), "nizn": (5.0, 15.0)}
BEWERTUNG_SE = {"gering": "geringer als üblich", "normal": "üblich", "erhoeht": "erhöht",
                "hoch": "deutlich erhöht – Zellschluß/Alterung möglich"}
SYNCHRON = False                 # Tests: Kalenderaufrufe nicht im Hintergrund-Thread


def _z(x, n=3):
   return ("%.*f" % (n, x)).replace(".", ",")


def _zeit(s):
   from .erinnerung import _zeit as z
   return z(s or "")


def _tag(d):
   """Datum als TT.MM.JJJJ (Text oder datetime), leer bei None. / date as DD.MM.YYYY, empty for None."""
   if isinstance(d, str):
      d = _zeit(d)
   return d.strftime("%d.%m.%Y") if d else ""


def _art(r):
   """Art der Prüfung einer Zeile ("lsd"/"selbstentladung"); alte Zeilen ohne Spalte gelten als "lsd".
   EN: kind of test of a row; old rows without the column count as "lsd"."""
   try:
      return (r["art"] or "lsd") if r is not None and "art" in r.keys() else "lsd"
   except Exception:
      return "lsd"


def _n(r):
   """Name der Prüfung einer Zeile. / name of the test of a row."""
   return ARTNAME.get(_art(r), "LSD-Prüfung")


def pro_monat(prozent, tage):
   """Verlust in % je Monat aus Restladung (%) nach tage Tagen. / loss in % per month."""
   if not tage or tage <= 0:
      return None
   return max(0.0, (100.0 - float(prozent))) / float(tage) * MONAT


def bewerten_se(familie, pm, tage):
   """Selbstentladung bewerten: (Schlüssel, Text). / rates the self-discharge per month against the typical range
   of the chemistry: (key, text)."""
   lo, hi = TYPISCH.get(familie, TYPISCH["nimh"])
   if pm is None:
      return "normal", "keine Bewertung möglich"
   if pm < lo:
      k = "gering"
   elif pm <= hi:
      k = "normal"
   elif pm <= hi * 1.5:
      k = "erhoeht"
   else:
      k = "hoch"
   from .erinnerung import CHEMIE
   t = "%s %% je Monat – für %s %s (üblich %s–%s %%)" % (_z(pm, 1), CHEMIE.get(familie, familie), BEWERTUNG_SE[k],
                                                       _z(lo, 1), _z(hi, 1))
   if familie in ("nimh", "nicd", "nizn") and tage < 28:
      t += "; Nickelzellen verlieren in den ersten Tagen am meisten – kurze Wartezeiten überschätzen den Monatswert"
   return k, t


def _jetzt_text(d=None):
   return (d or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M")


# --------------------------------------------------------------------------- Einstellungen
def eingeschaltet():
   """Globaler Schalter „LSD-Prüfungen“ (Einstellungen). / global switch for the LSD tests (settings)."""
   from .alcconfig import ALCCONFIG
   try:
      return bool(ALCCONFIG.get(NAME, "lsd_pruefungen", True))
   except Exception:
      return True


def einschalten(an):
   """Schalter „LSD-Prüfungen“ setzen und speichern. / sets the LSD switch and saves the config."""
   from .alcconfig import ALCCONFIG
   ALCCONFIG.put(NAME, "lsd_pruefungen", bool(an))
   _speichern()


def kalender_vorgabe():
   """Vorgabe für „Kalendereintrag anlegen“ im Startdialog. / default of the calendar checkbox in the start dialog."""
   from .alcconfig import ALCCONFIG
   try:
      return bool(ALCCONFIG.get(NAME, "lsd_kalender", True))
   except Exception:
      return True


def kalender_name():
   """Name des Kalenders (leer = erster beschreibbarer). / name of the calendar (empty = the first writable one)."""
   from .alcconfig import ALCCONFIG
   try:
      return str(ALCCONFIG.get(NAME, "lsd_kalendername", "") or "")
   except Exception:
      return ""


def _speichern():
   """Konfiguration speichern, Fehler still übergehen. / saves the config, errors are ignored on purpose."""
   from .alcconfig import ALCCONFIG
   try:
      ALCCONFIG.save()
   except Exception:
      pass


# --------------------------------------------------------------------------- Bewertung
def schwellen(tage):
   """(LSD ab %, keine LSD bis %) für eine Wartezeit in Tagen, linear eingeschoben.
   EN: (LSD from %, no LSD up to %) for a waiting time in days, interpolated linearly."""
   t = max(SCHWELLEN[0][0], min(SCHWELLEN[-1][0], tage))
   for (t1, l1, k1), (t2, l2, k2) in zip(SCHWELLEN, SCHWELLEN[1:]):
      if t1 <= t <= t2:
         f = (t - t1) / float(t2 - t1)
         return l1 + f * (l2 - l1), k1 + f * (k2 - k1)
   return SCHWELLEN[-1][1], SCHWELLEN[-1][2]


def bewerten(prozent, tage):
   """Restladung nach Wartezeit bewerten → ('lsd'|'keine'|'unsicher', Begründung).
   EN: rates the remaining charge after the waiting time → (verdict, reason)."""
   ab, bis = schwellen(tage)
   grenzen = "Grenzen nach %d Tagen: LSD ab %d %%, keine LSD bis %d %%" % (round(tage), round(ab), round(bis))
   if tage < MIN_TAGE:
      return "unsicher", "nur %d Tage gewartet – zu kurz für ein Urteil (mindestens %d)" % (round(tage), MIN_TAGE)
   if prozent >= ab:
      return "lsd", "%d %% Restladung nach %d Tagen – %s" % (round(prozent), round(tage), grenzen)
   if prozent <= bis:
      return "keine", "%d %% Restladung nach %d Tagen – %s" % (round(prozent), round(tage), grenzen)
   return "unsicher", "%d %% Restladung nach %d Tagen liegt zwischen den Grenzen (%s); " \
                      "längere Wartezeit oder Wiederholung empfohlen" % (round(prozent), round(tage), grenzen)


def geeignet(a, art="lsd"):
   """(ok, Grund) – LSD: nur NiMH-Akkus mit Akkutyp, nicht ausgemustert; Selbstentladung: alle Chemien.
   EN: (ok, reason) – LSD only for NiMH batteries with a battery type that are not retired; self-discharge for
   all chemistries."""
   from .erinnerung import familie
   if a is None:
      return False, "Der Akku ist nicht erfaßt."
   if a["ausgemustert"]:
      return False, "Der Akku ist ausgemustert."
   if a["vorlage_id"] is None or a["vname"] is None:
      return False, "Dem Akku ist kein Akkutyp zugeordnet – der Schnellstart braucht ihn für Zellenzahl und Ströme."
   if art == "selbstentladung":
      return True, ""
   fam = familie(a)
   if fam == "nicd":
      return False, ("NiCd-Akkus gibt es nicht mit geringer Selbstentladung: „LSD“ ist eine Bauart von NiMH-Zellen "
                     "(andere Elektroden und Separatoren). NiCd verliert etwa 10–20 % je Monat – die Prüfung "
                     "hätte kein verwertbares Ergebnis.")
   if fam == "blei":
      return False, ("Bleiakkus entladen sich ohnehin nur um 3–5 % je Monat; die Unterscheidung LSD/normal gibt es nur "
                     "bei NiMH. Für Blei ist die Prüfung sinnlos.")
   if fam not in ("nimh", "lsd"):
      # Lithium: Selbstentladung ohnehin gering, LSD gibt es nur bei NiMH / lithium: LSD exists only for NiMH
      return False, ("Lithium-Akkus entladen sich ohnehin nur um 2–3 % je Monat; „LSD“ ist eine Bauart von "
                     "NiMH-Zellen. Für Lithium ist die Prüfung sinnlos.")
   return True, ""


# --------------------------------------------------------------------------- Datenbank
def laufend(nummer):
   """Aktive Prüfung eines Akkus (Zeile) oder None. / active test of a battery (row) or None."""
   from .akkudb import db
   with db() as c:
      return c.execute("SELECT * FROM lsd_pruefung WHERE nummer=? AND aktiv=1 ORDER BY id DESC LIMIT 1",
                       (nummer,)).fetchone()


def zeile(pid):
   """Prüfung nach id holen. / gets a test row by its id."""
   from .akkudb import db
   with db() as c:
      return c.execute("SELECT * FROM lsd_pruefung WHERE id=?", (pid,)).fetchone()


def letzte(nummer):
   """Jüngste Prüfung eines Akkus (auch beendete). / the latest test of a battery (also finished ones)."""
   from .akkudb import db
   with db() as c:
      return c.execute("SELECT * FROM lsd_pruefung WHERE nummer=? ORDER BY id DESC LIMIT 1", (nummer,)).fetchone()


def _setzen(pid, **werte):
   """Spalten einer Prüfung ändern (Spaltennamen nur aus dem eigenen Code, nie vom Nutzer).
   EN: updates columns of a test (column names come only from our own code, never from the user)."""
   from .akkudb import db
   with db() as c:
      c.execute("UPDATE lsd_pruefung SET %s WHERE id=?" % ",".join("%s=?" % k for k in werte),
                tuple(werte.values()) + (pid,))


def _log(nummer, text, art="lsd"):
   from .akkudb import ereignis
   ereignis(nummer, None, art, text)


def _mitteilung(titel, text):
   """Systemmitteilung, nur wenn die Prüfungen eingeschaltet sind. / system notification, only if the tests are on."""
   if not eingeschaltet():
      return
   from . import kachel
   kachel.mitteilung(titel, text, "erinnerung")


def referenz_aus(nummer, v=None):
   """Referenzkapazität: Entladekapazität des Referenzvorgangs; bei Entladen/Laden (mißt nur bei vorher vollem
   Akku die ganze Kapazität) höchstens bis zur besten guten Messung des letzten Jahres angehoben;
   sonst letzte gute Messung, sonst Nennkapazität. → (Ah, Quelle)
   EN: reference capacity: discharge capacity of the reference run; for discharge/charge (which only measures the
   full capacity if the battery was full before) raised at most to the best good measurement of the last year;
   else the last good measurement, else the nominal capacity. → (Ah, source)"""
   from .akkudb import db, akku, gemessene_kapazitaet
   wert = v["entladen"] if v is not None and (v["entladen"] or 0) >= 0.05 else None
   if wert and v["programm"] == "Entladen/Laden":
      vor_jahr = (datetime.datetime.now() - datetime.timedelta(days=365)).strftime("%Y-%m-%d %H:%M")
      with db() as c:
         r = c.execute("""SELECT MAX(entladen) FROM vorgaenge WHERE nummer=? AND id<? AND entladen >= 0.05
                          AND COALESCE(ergebnis,'') NOT LIKE 'Abbruch%' AND COALESCE(ergebnis,'') NOT LIKE 'von Hand%'
                          AND programm IN ('Test','Zyklisch') AND ende >= ?""", (nummer, v["id"], vor_jahr)).fetchone()
      if r and r[0] and r[0] > wert:
         return r[0], "beste Test-Messung des letzten Jahres (Entladen/Laden ergab nur %s Ah)" % _z(wert)
   if wert:
      return wert, "%s vom %s" % (v["programm"], _tag(v["ende"]))
   g, am = gemessene_kapazitaet(nummer)
   if g:
      return g, "letzte Kapazitätsmessung vom %s" % _tag(am)
   a = akku(nummer)
   if a is not None and a["cnenn"]:
      return a["cnenn"], "Nennkapazität (keine Messung vorhanden – Ergebnis ungenauer)"
   return None, "keine Kapazität bekannt"


def starten(nummer, wartetage=STANDARD_TAGE, kalender=True, schon_voll=False, referenz_prog="Test", jetzt=None,
            art="lsd"):
   """Neue Prüfung anlegen. schon_voll: Akku ist voll geladen, Kapazität bekannt → gleich „warten“.
   art: "lsd" (NiMH: LSD ja/nein) oder "selbstentladung" (alle Chemien, Ergebnis in % je Monat).
   Liefert die id; ValueError mit Begründung, wenn es nicht geht.
   EN: creates a new test. schon_voll: the battery is fully charged and the capacity is known → straight to
   "warten". art: "lsd" (NiMH yes/no) or "selbstentladung" (all chemistries, % per month). Returns the id;
   raises ValueError with a reason if it is not possible."""
   from .akkudb import db, akku, letzter_vorgang
   from . import erinnerung as ERI
   jetzt = jetzt or datetime.datetime.now()
   a = akku(nummer)
   ok, grund = geeignet(a, art)
   if not ok:
      raise ValueError(grund)
   if laufend(nummer) is not None:
      raise ValueError("Für Akku %s läuft schon eine %s." % (nummer, _n(laufend(nummer))))
   geladen_am = ""
   ref = None; quelle = ""; letzter = 0
   if schon_voll:
      zuletzt, bezug, leer = ERI.ladezustand(nummer)
      if zuletzt is None or leer:
         raise ValueError("Nach den erfaßten Vorgängen ist Akku %s nicht voll geladen (der letzte Vorgang war "
                          "kein vollständiges Laden). Bitte „Referenz messen und laden“ wählen." % nummer)
      v = letzter_vorgang(nummer)
      geladen_am = _jetzt_text(zuletzt)
      ref, quelle = referenz_aus(nummer, v if (v is not None and v["programm"] in REFERENZ_PROGRAMME
                                               and _zeit(v["ende"]) == zuletzt) else None)
      if not ref:
         raise ValueError("Für Akku %s ist keine Kapazität bekannt." % nummer)
      letzter = v["id"] if v is not None else 0
   with db() as c:
      cur = c.execute("""INSERT INTO lsd_pruefung(nummer,phase,gestartet,wartetage,referenz_prog,referenz_ah,geladen_am,
                         faellig_am,kalender,aktiv,letzter_vorgang,art) VALUES(?,?,?,?,?,?,?,?,?,1,?,?)""",
                      (nummer, "warten" if schon_voll else "laden", _jetzt_text(jetzt), int(wartetage),
                       "vorhanden" if schon_voll else referenz_prog, ref, geladen_am,
                       _jetzt_text(_zeit(geladen_am) + datetime.timedelta(days=wartetage)) if schon_voll else "",
                       1 if kalender else 0, letzter, art))
      pid = cur.lastrowid
   if schon_voll:
      r = zeile(pid)
      _log(nummer, ARTNAME[art] + " gestartet (Akku war schon voll): Referenz %s Ah (%s), geladen am %s, "
                   "Restkapazität messen ab %s (%d Tage)" % (_z(ref), quelle, _tag(geladen_am), _tag(r["faellig_am"]), wartetage))
      if kalender:
         kalender_anlegen(pid)
   else:
      _log(nummer, ARTNAME[art] + " gestartet: zuerst %s (Referenzkapazität und volle Ladung), dann %d Tage warten"
           % (referenz_prog, wartetage))
   return pid


def abbrechen(pid, grund="von Hand abgebrochen"):
   """Prüfung beenden, im Logbuch vermerken, Kalendereintrag entfernen.
   EN: stops a test, writes it to the log book and removes the calendar entry."""
   r = zeile(pid)
   if r is None or not r["aktiv"]:
      return
   _setzen(pid, aktiv=0, phase="abgebrochen", ergebnis=grund, beendet=_jetzt_text())
   _log(r["nummer"], _n(r) + " abgebrochen: %s" % grund, "warnung" if grund.startswith("verfälscht") else "lsd")
   kalender_entfernen(pid)


def wartezeit_aendern(pid, tage):
   """Wartezeit nachträglich ändern; der Kalendereintrag wird erneuert.
   EN: changes the waiting time afterwards; the calendar entry is renewed."""
   r = zeile(pid)
   if r is None or not r["aktiv"]:
      return
   werte = dict(wartetage=int(tage))
   if r["geladen_am"]:
      werte["faellig_am"] = _jetzt_text(_zeit(r["geladen_am"]) + datetime.timedelta(days=tage))
      if r["phase"] == "messen" and _zeit(werte["faellig_am"]) > datetime.datetime.now():
         werte["phase"] = "warten"
   _setzen(pid, **werte)
   _log(r["nummer"], _n(r) + ": Wartezeit auf %d Tage geändert%s" % (
      tage, (" – messen ab %s" % _tag(werte["faellig_am"])) if "faellig_am" in werte else ""))
   if r["geladen_am"] and r["kalender"]:
      kalender_entfernen(pid, dann=lambda: kalender_anlegen(pid))


# --------------------------------------------------------------------------- Auswertung der Vorgänge
def _ok(v):
   e = v["ergebnis"] or ""
   return not (e.startswith("Abbruch") or e.startswith("von Hand"))


def auswerten(nummer=None, jetzt=None):
   """Aktive Prüfungen anhand der gespeicherten Vorgänge weiterschalten.
   Liefert Ereignisse [(art, id)] mit art: 'warten' | 'faellig' | 'fertig' | 'verfaelscht'.
   EN: advances the active tests from the stored runs. Returns events [(kind, id)] with kind: 'warten' (reference
   done) | 'faellig' (waiting time over) | 'fertig' (result) | 'verfaelscht' (spoiled by a charge in between)."""
   from .akkudb import db
   jetzt = jetzt or datetime.datetime.now()
   ereignisse = []
   with db() as c:
      if nummer is None:
         pruef = c.execute("SELECT * FROM lsd_pruefung WHERE aktiv=1").fetchall()
      else:
         pruef = c.execute("SELECT * FROM lsd_pruefung WHERE aktiv=1 AND nummer=?", (nummer,)).fetchall()
   for p in pruef:
      with db() as c:
         vg = c.execute("SELECT * FROM vorgaenge WHERE nummer=? AND id>? ORDER BY id",
                        (p["nummer"], p["letzter_vorgang"] or 0)).fetchall()
      phase = p["phase"]; pid = p["id"]
      teil = p["teil_ah"] or 0.0
      geladen_am = p["geladen_am"]
      for v in vg:
         if phase == "laden":
            # Vorgang muß nach dem Start der Prüfung geendet haben (darf vorher begonnen haben)
            # EN: the run must have ended after the start of the test (it may have begun before)
            if (v["ende"] or "") < (p["gestartet"] or ""):
               _setzen(pid, letzter_vorgang=v["id"]); continue
            if v["programm"] in REFERENZ_PROGRAMME and _ok(v):
               ref, quelle = referenz_aus(p["nummer"], v)
               ende = _zeit(v["ende"]) or jetzt
               faellig = ende + datetime.timedelta(days=p["wartetage"] or STANDARD_TAGE)
               geladen_am = _jetzt_text(ende)
               _setzen(pid, phase="warten", referenz_ah=ref, geladen_am=geladen_am, faellig_am=_jetzt_text(faellig),
                       letzter_vorgang=v["id"])
               phase = "warten"
               _log(p["nummer"], _n(p) + ": Referenz %s Ah (%s), voll geladen am %s – jetzt %d Tage liegen lassen, "
                                 "Restkapazität messen ab %s" % (_z(ref) if ref else "?", quelle, _tag(ende),
                                                                p["wartetage"], _tag(faellig)))
               ereignisse.append(("warten", pid))
               if p["kalender"]:
                  kalender_anlegen(pid)
            else:
               _setzen(pid, letzter_vorgang=v["id"])
            continue
         # warten / messen: der Akku darf nur noch zum Messen entladen werden
         # EN: waiting / measuring: the battery may only be discharged for the measurement now
         if (v["start"] or "") < (geladen_am or ""):
            _setzen(pid, letzter_vorgang=v["id"]); continue
         if v["programm"] in MESS_PROGRAMME:
            if not _ok(v):
               # DE: abgebrochene Restmessung: entnommene Ah merken und beim nächsten Entladen hinzurechnen.
               # EN: aborted measurement: keep the Ah taken out and add them to the next discharge.
               teil += v["entladen"] or 0.0
               _setzen(pid, teil_ah=teil, letzter_vorgang=v["id"])
               _log(p["nummer"], _n(p) + ": Restmessung abgebrochen (%s) – %s Ah entnommen; sie werden beim nächsten "
                                 "Entladen hinzugerechnet. Bitte bald erneut „Entladen“ starten." % (
                                    v["ergebnis"], _z(v["entladen"] or 0)), "warnung")
               continue
            rest = teil + (v["entladen"] or 0.0)
            start = _zeit(v["start"]) or _zeit(v["ende"]) or jetzt
            tage = max(0.0, (start - _zeit(geladen_am)).total_seconds() / 86400.0)
            ref = p["referenz_ah"] or 0
            prozent = 100.0 * rest / ref if ref else 0.0
            pm = pro_monat(prozent, tage)
            if _art(p) == "selbstentladung":
               from .akkudb import akku
               from .erinnerung import familie
               bew, grund = bewerten_se(familie(akku(p["nummer"])), pm, tage)
               text = "Rest %s von %s Ah = %d %% nach %d Tagen → %s" % (_z(rest), _z(ref), round(prozent), round(tage), grund)
            else:
               bew, grund = bewerten(prozent, tage)
               text = "Rest %s von %s Ah = %d %% nach %d Tagen → %s" % (_z(rest), _z(ref), round(prozent), round(tage),
                                                                       BEWERTUNG[bew])
               if pm is not None:
                  text += " (%s %% je Monat)" % _z(pm, 1)
            _setzen(pid, phase="fertig", aktiv=0, rest_ah=rest, tage=round(tage, 2), prozent=round(prozent, 1),
                    bewertung=bew, ergebnis=text, beendet=_jetzt_text(jetzt), letzter_vorgang=v["id"], gefragt=0,
                    pro_monat=round(pm, 2) if pm is not None else None)
            _log(p["nummer"], _n(p) + " fertig: %s (%s)" % (text, grund))
            ereignisse.append(("fertig", pid))
            _mitteilung(_n(p) + " fertig", "Akku %s: %s" % (p["nummer"], text))
            f = _zeit(zeile(pid)["faellig_am"])
            if f and f > jetzt:
               kalender_entfernen(pid)       # früher gemessen: Termin ist überflüssig
            phase = "fertig"
            break
         # jeder andere Vorgang lädt den Akku nach → Prüfung verfälscht
         # EN: every other run recharges the battery → the test is spoiled (from 0.02 Ah charged)
         _setzen(pid, letzter_vorgang=v["id"])
         if (v["geladen"] or 0) >= 0.02:
            grund = "verfälscht: zwischendurch „%s“ (%s Ah geladen) am %s" % (v["programm"], _z(v["geladen"] or 0),
                                                                              _tag(v["ende"]))
            abbrechen(pid, grund)
            _mitteilung(_n(p) + " abgebrochen", "Akku %s: %s" % (p["nummer"], grund))
            ereignisse.append(("verfaelscht", pid))
            phase = "abgebrochen"
            break
      if phase == "warten":
         f = _zeit(zeile(pid)["faellig_am"])
         if f and f <= jetzt:
            _setzen(pid, phase="messen")
            _log(p["nummer"], _n(p) + ": Wartezeit vorbei – jetzt Restkapazität messen (Entladen)")
            ereignisse.append(("faellig", pid))
   return ereignisse


def vorgang_fertig(nummer, ergebnis=None):
   """Haken aus alckanal.close_log (GUI-Thread), nachdem der Vorgang gespeichert ist.
   EN: hook from alckanal.close_log (GUI thread) after the run is stored; advances the test of this battery."""
   if not nummer:
      return
   try:
      ev = auswerten(nummer)
   except Exception:
      return
   for art, pid in ev:
      if art == "warten":
         r = zeile(pid)
         _mitteilung(_n(r), "Akku %s: Referenz %s Ah gemessen. Jetzt liegen lassen bis %s, "
                     "dann Restkapazität messen." % (r["nummer"], _z(r["referenz_ah"] or 0), _tag(r["faellig_am"])))
      elif art == "fertig":
         QtCore.QTimer.singleShot(500, lambda pid=pid: ergebnis_zeigen(pid))


def pruefen(mitteilen=True, jetzt=None):
   """Weiterschalten, fällige Messungen melden (höchstens 1× je Tag), offene Ergebnisse zeigen.
   Liefert die Nummern mit fälliger Restmessung.
   EN: advances all tests, notifies due measurements (at most once a day), shows open results. Returns the
   numbers of the batteries with a due measurement."""
   jetzt = jetzt or datetime.datetime.now()
   try:
      auswerten(jetzt=jetzt)
   except Exception:
      pass
   from .akkudb import db, _nr_sort
   with db() as c:
      faellig = sorted((r["nummer"] for r in c.execute("SELECT nummer FROM lsd_pruefung WHERE aktiv=1 AND phase='messen'")),
                       key=_nr_sort)
      offen = [r["id"] for r in c.execute("SELECT id FROM lsd_pruefung WHERE phase='fertig' AND gefragt=0")]
   if not eingeschaltet():
      return faellig
   if faellig and mitteilen:
      from .alcconfig import ALCCONFIG
      heute = jetzt.strftime("%Y-%m-%d")
      if ALCCONFIG.get(NAME, "lsd_mitgeteilt", "") != heute:
         from . import kachel
         if len(faellig) == 1:
            text = "Akku %s: Wartezeit vorbei – jetzt Restkapazität messen (Entladen)." % faellig[0]
         else:
            text = "%d Akkus: Restkapazität messen (Entladen): %s" % (len(faellig), ", ".join(faellig[:8]) +
                                                                       (" …" if len(faellig) > 8 else ""))
         kachel.mitteilung("LSD-Prüfung", text, "erinnerung")
         ALCCONFIG.put(NAME, "lsd_mitgeteilt", heute)
         _speichern()
   if mitteilen:
      for pid in offen:
         ergebnis_zeigen(pid)
   return faellig


# --------------------------------------------------------------------------- für Ladeerinnerung / Schnellstart / Gesundheit
def erinnerung_text(nummer):
   """Für erinnerung.status: (Text, Fälligkeit) während Warten/Messen, sonst None.
   EN: for erinnerung.status: (text, due date) while waiting/measuring, else None."""
   r = laufend(nummer)
   if r is None or r["phase"] not in ("warten", "messen"):
      return None
   f = _zeit(r["faellig_am"])
   # Mac-App 0.9.0: als Katalog-Baustein (deutsch unverändert, englisch über texte) / as catalogue block
   from .texte import KText, Datum, Wort
   if r["phase"] == "messen":
      return KText("erinnerung.lsd_messen", name=Wort(_n(r)), datum=Datum(f)), f
   return KText("erinnerung.lsd_laeuft", name=Wort(_n(r)), datum=Datum(f)), f


def stoert(nummer, programm, jetzt=None):
   """Warntext, wenn der Start von programm (Name) eine laufende Prüfung verfälschen würde, sonst None.
   EN: warning text if starting this program would spoil a running test, else None."""
   r = laufend(nummer)
   if r is None or r["phase"] not in ("warten", "messen"):
      return None
   jetzt = jetzt or datetime.datetime.now()
   f = _zeit(r["faellig_am"])
   if programm in MESS_PROGRAMME:
      if f and f > jetzt:
         tage = (jetzt - _zeit(r["geladen_am"])).days
         return ("Für Akku %s läuft eine LSD-Prüfung; die Restmessung ist erst ab %s fällig.\n\n"
                 "Jetzt „%s“ zu starten mißt die Restkapazität schon nach %d Tagen – das Ergebnis ist dann "
                 "weniger sicher%s.\n\nTrotzdem starten?" % (nummer, _tag(f), programm, tage,
                                                             " (unter %d Tagen gar keins)" % MIN_TAGE if tage < MIN_TAGE else ""))
      return None
   return ("Für Akku %s läuft eine LSD-Prüfung (%s).\n\n„%s“ lädt den Akku und würde die LSD-Prüfung verfälschen – "
           "sie wird dann abgebrochen. Zum Messen der Restkapazität „Entladen“ wählen.\n\nTrotzdem starten?"
           % (nummer, "wartet bis %s" % _tag(f) if r["phase"] == "warten" else "Restkapazität messen", programm))


def html(nummer):
   """Zeile für die Gesundheitsseite. / HTML line for the health page of a battery."""
   r = letzte(nummer)
   if r is None:
      return ""
   if r["aktiv"]:
      if r["phase"] == "laden":
         t = "läuft – zuerst %s (Referenz messen und voll laden)" % (r["referenz_prog"] or "Test")
      elif r["phase"] == "warten":
         t = "läuft – Akku liegen lassen bis %s (Referenz %s Ah)" % (_tag(r["faellig_am"]), _z(r["referenz_ah"] or 0))
      else:
         t = "<span style='color:#d22'>fällig – jetzt Restkapazität messen (Entladen)</span>"
   elif r["phase"] == "fertig":
      farbe = {"lsd": "#2a8a3a", "keine": "#c60", "unsicher": "#888", "gering": "#2a8a3a", "normal": "#2a8a3a",
               "erhoeht": "#c60", "hoch": "#d22"}.get(r["bewertung"], "#222")
      t = "<span style='color:%s'>%s</span> (%s)" % (farbe, r["ergebnis"], _tag(r["beendet"]))
   else:
      t = "<span style='color:gray'>%s (%s)</span>" % (r["ergebnis"], _tag(r["beendet"]))
   return "<p style='margin:6px 0 2px 0'><b>%s:</b> %s</p>" % (_n(r), t)


def schnellstart_vorbelegen(nr, programm, fenster=None):
   """Schnellstart mit Akku und Programm vorbelegen (Starten muß der Nutzer selbst).
   EN: fills the quick start with battery and program (the user must start it himself)."""
   from .akkudb import _ALC
   alc = _ALC[0]
   ss = getattr(alc, "schnellstart", None) if alc is not None else None
   if ss is None:
      QtWidgets.QMessageBox.information(fenster, "Schnellstart", "Der Schnellstart ist nicht verfügbar.")
      return False
   ss.kanal_auto = True
   ss.nummer.setText(nr)
   idx = ss.funktion.findText(programm)
   if idx >= 0:
      ss.funktion.setCurrentIndex(idx)
   ss.info()
   try:
      alc.ui.raise_(); alc.ui.activateWindow(); ss.start.setFocus()
   except Exception:
      pass
   return True


# --------------------------------------------------------------------------- Kalender (macOS „Kalender“)
def _as(s):
   """Python-Text → AppleScript-Ausdruck (Zeilenumbrüche als linefeed)."""
   teile = str(s).replace("\\", "\\\\").replace('"', '\\"').split("\n")
   return " & linefeed & ".join('"%s"' % t for t in teile)


def kalender_titel(r):
   return "Akku %s: LSD-Prüfung – Restkapazität messen" % r["nummer"]


def kalender_notiz(r):
   """Notiztext des Kalendertermins. / note text of the calendar event."""
   return ("Akku-Werkzeug: Die Wartezeit der LSD-Prüfung von Akku %s ist vorbei.\n"
           "Akku in einen Kanal einsetzen und im Schnellstart „Entladen“ starten "
           "(Menü Akkus → LSD-Prüfungen … → Restkapazität messen).\n"
           "Referenz: %s Ah, voll geladen am %s, Wartezeit %d Tage.\n"
           "Bis dahin den Akku nicht laden – sonst ist die Prüfung verfälscht."
           % (r["nummer"], _z(r["referenz_ah"] or 0), _tag(r["geladen_am"]), r["wartetage"] or 0))


def kalender_skript(titel, notiz, tag, kalender=""):
   """AppleScript: ganztägigen Termin anlegen, liefert die uid.
   EN: AppleScript that creates an all-day event and returns its uid. The date is set field by field (day 1
   first), so that no month overflow happens (e.g. 31st into a short month)."""
   wahl = ""
   if kalender:
      wahl = ("   try\n      set kal to first calendar whose name is %s and writable is true\n   end try\n" % _as(kalender))
   return ('tell application "Calendar"\n'
           '   set kal to missing value\n'
           '%s'
           '   if kal is missing value then set kal to first calendar whose writable is true\n'
           '   set d to current date\n'
           '   set day of d to 1\n'
           '   set year of d to %d\n'
           '   set month of d to %d\n'
           '   set day of d to %d\n'
           '   set time of d to 0\n'
           '   set ev to make new event at end of events of kal with properties '
           '{summary:%s, start date:d, end date:(d + 1 * days), allday event:true, description:%s}\n'
           '   return uid of ev\n'
           'end tell\n' % (wahl, tag.year, tag.month, tag.day, _as(titel), _as(notiz)))


def kalender_loesch_skript(uid):
   """AppleScript: Termine mit dieser uid in allen Kalendern löschen, liefert die Anzahl.
   EN: AppleScript that deletes the events with this uid in all calendars and returns the count."""
   return ('tell application "Calendar"\n'
           '   set n to 0\n'
           '   repeat with k in calendars\n'
           '      try\n'
           '         set evs to (every event of k whose uid is %s)\n'
           '         repeat with e in evs\n'
           '            delete e\n'
           '            set n to n + 1\n'
           '         end repeat\n'
           '      end try\n'
           '   end repeat\n'
           '   return n\n'
           'end tell\n' % _as(uid))


def ics_text(uid, titel, notiz, tag, jetzt=None):
   """iCalendar-Datei (ganztägig) als Ersatz, wenn AppleScript nicht darf.
   EN: iCalendar file (all-day) as a fallback when AppleScript is not allowed."""
   jetzt = jetzt or datetime.datetime.utcnow()
   def esc(s):
      return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
   def falten(z):
      # DE: RFC 5545: Zeilen nach höchstens 75 Bytes falten, nie mitten in einem UTF-8-Zeichen.
      # EN: RFC 5545: fold lines after at most 75 bytes, never inside a UTF-8 character.
      b = z.encode("utf-8"); teile = []
      while len(b) > 73:
         n = 73
         while (b[n] & 0xC0) == 0x80:
            n -= 1
         teile.append(b[:n]); b = b[n:]
      teile.append(b)
      return "\r\n ".join(t.decode("utf-8") for t in teile)
   z = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Mathias Akku-Werkzeug//LSD-Pruefung//DE", "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH", "BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + jetzt.strftime("%Y%m%dT%H%M%SZ"),
        "DTSTART;VALUE=DATE:" + tag.strftime("%Y%m%d"),
        "DTEND;VALUE=DATE:" + (tag + datetime.timedelta(days=1)).strftime("%Y%m%d"),
        "SUMMARY:" + esc(titel), "DESCRIPTION:" + esc(notiz), "TRANSP:TRANSPARENT",
        "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + esc(titel), "TRIGGER:PT9H", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR"]
   return "\r\n".join(falten(x) for x in z) + "\r\n"


def _osascript(skript, timeout=90):
   """(ok, Ausgabe) – in Tests ersetzt. Nur macOS; sonst (False, "") / macOS only; otherwise (False, "")."""
   if not plattform.kalender_direkt():
      return False, ""
   try:
      p = subprocess.run(["osascript", "-"], input=skript, capture_output=True, text=True, timeout=timeout)
      return p.returncode == 0, (p.stdout.strip() if p.returncode == 0 else p.stderr.strip())
   except Exception as e:
      return False, str(e)


def _oeffnen(pfad):
   """.ics an das Kalenderprogramm übergeben (Importdialog) – in Tests ersetzt.
   Mac: „open“ wie bisher; Windows/Linux: Standardprogramm für .ics (Outlook, Windows-Kalender, Thunderbird …).
   Hand the .ics to the calendar app (import dialog) – replaced in tests. Mac: "open" as before;
   Windows/Linux: default app for .ics."""
   return plattform.oeffnen(pfad)


def kalender_hinweis():
   """Erklärung, wie der Termin in den Kalender kommt (je System). / How the event gets into the calendar (per OS)."""
   if plattform.kalender_direkt():
      return "Der Kalendereintrag wird angelegt (beim ersten Mal fragt macOS, ob die App auf den Kalender zugreifen darf)."
   return ("Der Termin wird als .ics-Datei gespeichert und an das %s übergeben. Dort den Import bestätigen "
           "(Outlook: „Speichern & schließen“, Thunderbird: Kalender wählen, „OK“).\n\n"
           "Öffnet sich nichts, die Datei von Hand importieren – sie liegt in:\n%s\n\n"
           "Wird die Prüfung abgebrochen oder verschoben, kann die App den alten Termin nicht selbst löschen – "
           "sie erinnert dann daran." % (plattform.kalender_programm(), _ics_ordner()))


def _ics_ordner():
   from .akkudb import DBPFAD
   return os.path.join(os.path.dirname(DBPFAD), "lsd-kalender")


def _im_hintergrund(fn):
   """fn im Hintergrund-Thread ausführen (Kalender kann lange hängen), in Tests direkt.
   EN: runs fn in a background thread (the calendar can hang for long), directly in tests."""
   if SYNCHRON:
      fn()
   else:
      threading.Thread(target=fn, daemon=True).start()


def kalender_anlegen(pid):
   """Termin am Fälligkeitstag anlegen (AppleScript → Kalender; sonst .ics öffnen). Nicht blockierend.
   EN: creates an event on the due day (AppleScript → Calendar; else opens an .ics file). Not blocking."""
   if not eingeschaltet():
      return
   r = zeile(pid)
   if r is None or not r["faellig_am"]:
      return
   tag = _zeit(r["faellig_am"]).date()
   titel, notiz, name = kalender_titel(r), kalender_notiz(r), kalender_name()

   def arbeit():
      # DE: erst direkt über AppleScript, sonst Ersatz über eine .ics-Datei. / EN: first AppleScript, else an .ics file.
      ok, aus = _osascript(kalender_skript(titel, notiz, tag, name)) if plattform.kalender_direkt() else (False, "")
      if ok and aus:
         _setzen(pid, kalender_uid=aus, kalender_art="kalender")
         _log(r["nummer"], "LSD-Prüfung: Kalendereintrag am %s angelegt" % _tag(r["faellig_am"]))
         return
      # Ersatz: .ics-Datei, der Kalender zeigt seinen Importdialog
      uid = "alc7000-lsd-%d-%s@pyalc7t" % (pid, uuid.uuid4().hex[:12])
      try:
         os.makedirs(_ics_ordner(), exist_ok=True)
         pfad = os.path.join(_ics_ordner(), "Akku %s LSD-Pruefung.ics" % plattform.dateiname_teil(r["nummer"]))
         with open(pfad, "w", encoding="utf-8", newline="") as f:
            f.write(ics_text(uid, titel, notiz, tag))
         _setzen(pid, kalender_uid=uid, kalender_art="ics")
         _oeffnen(pfad)
         if plattform.kalender_direkt():
            _log(r["nummer"], "LSD-Prüfung: Kalender nicht direkt erreichbar (%s) – Termin als Datei an den Kalender "
                              "übergeben: %s" % ((aus or "keine Antwort")[:120], pfad))
         else:
            # Windows/Linux: immer als .ics-Datei / always as .ics file
            _log(r["nummer"], "LSD-Prüfung: Termin am %s als .ics-Datei an das Kalenderprogramm übergeben "
                              "(Import dort bestätigen): %s" % (_tag(r["faellig_am"]), pfad))
      except Exception as e:
         _log(r["nummer"], "LSD-Prüfung: Kalendereintrag fehlgeschlagen: %s" % e, "warnung")
   _im_hintergrund(arbeit)


def kalender_entfernen(pid, dann=None):
   """Termin löschen (über die gespeicherte uid). Gelingt das nicht, Hinweis im Logbuch und als Mitteilung.
   EN: deletes the event (by the stored uid); if that fails, a notice goes to the log book and as a notification.
   dann: is called afterwards (e.g. to create a new event)."""
   r = zeile(pid)
   if r is None or not r["kalender_uid"]:
      if dann:
         dann()
      return
   uid = r["kalender_uid"]
   _setzen(pid, kalender_uid="", kalender_art="")

   def arbeit():
      # DE: Löschen im Hintergrund, danach dann() aufrufen. / EN: delete in the background, then call dann().
      # Windows/Linux: .ics-Termine kann die App nicht löschen → Hinweis / app cannot delete .ics events → notice
      ok, aus = _osascript(kalender_loesch_skript(uid)) if plattform.kalender_direkt() else (False, "")
      if ok and aus.strip() not in ("", "0"):
         _log(r["nummer"], "LSD-Prüfung: Kalendereintrag gelöscht")
      else:
         _log(r["nummer"], "LSD-Prüfung: Kalendereintrag „%s“ am %s konnte nicht gelöscht werden – bitte im Kalender "
                           "von Hand löschen" % (kalender_titel(r), _tag(r["faellig_am"])), "warnung")
         _mitteilung("LSD-Prüfung", "Bitte den Kalendereintrag für Akku %s am %s von Hand löschen." % (
            r["nummer"], _tag(r["faellig_am"])))
      if dann:
         dann()
   _im_hintergrund(arbeit)


# --------------------------------------------------------------------------- Ergebnis
def ergebnis_zeigen(pid, parent=None):
   """Ergebnis anzeigen, LSD-Häkchen des Akkutyps anbieten, ans Nachladen erinnern (einmal je Prüfung).
   EN: shows the result, offers to set the LSD flag of the battery type, reminds to recharge (once per test)."""
   from .akkudb import db, akku, _ALC
   r = zeile(pid)
   if r is None or r["phase"] != "fertig" or r["gefragt"]:
      return
   _setzen(pid, gefragt=1)
   if parent is None and _ALC[0] is not None:
      parent = _ALC[0].ui
   a = akku(r["nummer"])
   if _art(r) == "selbstentladung":
      text = "Akku %s: %s\n\nDas Ergebnis steht im Lebenslauf und auf der Akku-Seite." % (r["nummer"], r["ergebnis"])
   else:
      text = "Akku %s: %s\n\n%s" % (r["nummer"], r["ergebnis"], bewerten(r["prozent"] or 0, r["tage"] or 0)[1])
   QtWidgets.QMessageBox.information(parent, _n(r) + " fertig", text)
   bew = r["bewertung"]
   if _art(r) == "lsd" and a is not None and a["vorlage_id"] is not None and bew in ("lsd", "keine"):
      soll = 1 if bew == "lsd" else 0
      ist = 1 if a["lsd"] else 0
      if soll != ist:
         with db() as c:
            n = c.execute("SELECT COUNT(*) FROM akkus WHERE vorlage_id=?", (a["vorlage_id"],)).fetchone()[0]
         frage = ("Den Akkutyp „%s“ als LSD (geringe Selbstentladung) kennzeichnen?" if soll else
                  "Beim Akkutyp „%s“ das Häkchen „geringe Selbstentladung (LSD)“ entfernen?") % a["vname"]
         frage += ("\n\nDas gilt für alle %d Akku(s) dieses Typs und wirkt auf die Ladeerinnerung (%s)."
                   % (n, "12 statt 3 Monate" if soll else "3 statt 12 Monate"))
         if QtWidgets.QMessageBox.question(parent, "LSD-Prüfung", frage, QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                                           QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes:
            with db() as c:
               c.execute("UPDATE vorlagen SET lsd=? WHERE id=?", (soll, a["vorlage_id"]))
            _log(r["nummer"], "Akkutyp „%s“: LSD-Häkchen %s (nach LSD-Prüfung)" % (a["vname"], "gesetzt" if soll else "entfernt"),
                 "notiz")
   # Entladen läßt den Akku leer zurück
   with db() as c:
      v = c.execute("SELECT programm FROM vorgaenge WHERE id=?", (r["letzter_vorgang"],)).fetchone()
   if v is None or v["programm"] == "Entladen":
      if QtWidgets.QMessageBox.question(parent, "LSD-Prüfung", "Akku %s ist jetzt leer – bitte bald wieder laden.\n\n"
                                        "Jetzt im Schnellstart „Laden“ vorbelegen?" % r["nummer"]) == QtWidgets.QMessageBox.Yes:
         schnellstart_vorbelegen(r["nummer"], "Laden", parent)


# --------------------------------------------------------------------------- Dialoge
class LsdStart(QtWidgets.QDialog):
   """Ablauf erklären, Wartezeit und Kalendereintrag wählen, Prüfung starten.
   EN: start dialog: explains the steps, chooses the waiting time and calendar entry, starts the test."""

   def __init__(self, nummer, parent=None, art="lsd"):
      """Dialog aufbauen (Text je nach Art der Prüfung). / builds the dialog (text depends on the kind of test)."""
      super().__init__(parent)
      from .akkudb import akku, hilfeknopf
      self.nummer = nummer
      self.art = art
      self.pid = None
      self.setWindowTitle(("LSD bestimmen – Akku %s" if art == "lsd" else "Selbstentladung messen – Akku %s") % nummer)
      self.resize(620, 0)
      a = akku(nummer)
      lay = QtWidgets.QVBoxLayout(self)
      # Mac-App 0.9.3 (vierter Windows-Test): Vorlage erst übersetzen, dann befüllen
      # 0.9.3 (fourth Windows test): translate the template first, then fill it in
      from . import texte as _T
      _u = _T.uebersetzen
      kal = _u(", Kalendereintrag") if eingeschaltet() else ""
      se_text = _u(
         "<p><b>Wieviel Ladung verliert Akku %s im Monat?</b> Geführter Ablauf für alle Zellchemien:</p>"
         "<ol><li><b>Laden:</b> „Test“ mißt die Kapazität und lädt den Akku danach voll.</li>"
         "<li><b>Ruhen:</b> den Akku unbenutzt liegen lassen – nicht laden. Die App erinnert am Fälligkeitstag "
         "(Mitteilung%s).</li>"
         "<li><b>Messen:</b> „Entladen“ mißt die Restkapazität.</li>"
         "<li><b>Ergebnis:</b> Verlust in %% je Monat, im Lebenslauf gespeichert und mit der Herstellerangabe "
         "verglichen (Akkutyp aus dem Katalog).</li></ol>"
         "<p style='color:gray'>Zimmertemperatur verwenden; Wärme beschleunigt die Selbstentladung. Bei Lithium und "
         "Blei ist der Verlust klein – längere Wartezeit gibt ein genaueres Ergebnis.</p>"
         ) % (nummer, kal)
      t = QtWidgets.QLabel(se_text) if art == "selbstentladung" else QtWidgets.QLabel(_u(
         "<p><b>Hat Akku %s geringe Selbstentladung (LSD)?</b> Auf dem Akku steht das oft nicht. "
         "Die App findet es heraus, indem sie mißt, wieviel Ladung nach einer Wartezeit noch drin ist:</p>"
         "<ol><li><b>Referenz:</b> „Test“ mißt die Kapazität und lädt den Akku danach voll "
         "(„Entladen/Laden“ geht schneller, mißt die Kapazität aber nur richtig, wenn der Akku vorher voll war).</li>"
         "<li><b>Warten:</b> den Akku unbenutzt liegen lassen – nicht laden. Die Ladeerinnerung schweigt so lange, "
         "der Schnellstart warnt.</li>"
         "<li><b>Messen:</b> nach der Wartezeit erinnert die App (Mitteilung%s); dann „Entladen“ starten.</li>"
         "<li><b>Ergebnis:</b> Restladung in %% der Referenz. LSD-Zellen behalten nach 90 Tagen meist über 85 %%, "
         "gewöhnliche NiMH nur 40–60 %%.</li></ol>"
         "<p style='color:gray'>Zimmertemperatur verwenden; Wärme beschleunigt die Selbstentladung.</p>"
         ) % (nummer, kal))
      t.setWordWrap(True); t.setTextFormat(QtCore.Qt.RichText)
      lay.addWidget(t)
      form = QtWidgets.QFormLayout()
      form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)  # Mac: Felder sonst schmal
      self.warte = QtWidgets.QComboBox()
      for tage, text in (WARTEZEITEN_SE if art == "selbstentladung" else WARTEZEITEN):
         self.warte.addItem(text, tage)
      self.warte.setCurrentIndex(1)
      form.addRow("Wartezeit:", self.warte)
      self.ref = QtWidgets.QComboBox()
      self.ref.addItem("Test (genau, dauert länger)", "Test")
      self.ref.addItem("Entladen/Laden (schneller)", "Entladen/Laden")
      self.ref.addItem("Akku ist schon voll geladen und Kapazität bekannt – gleich warten", "vorhanden")
      form.addRow("Referenz:", self.ref)
      self.kal = QtWidgets.QCheckBox("Kalendereintrag am Fälligkeitstag anlegen (%s)" % (
         "Programm „Kalender“" if plattform.kalender_direkt() else ".ics-Datei für Outlook, Thunderbird && Co."))   # 0.9.3: „&&“ = sichtbares & (Qt-Kürzel) / visible &
      self.kal.setChecked(kalender_vorgabe() and eingeschaltet())
      self.kal.setEnabled(eingeschaltet())
      form.addRow("", self.kal)
      lay.addLayout(form)
      self.info = QtWidgets.QLabel(); self.info.setWordWrap(True); self.info.setStyleSheet("color: gray")
      lay.addWidget(self.info)
      if art == "lsd" and a is not None and a["lsd"]:
         self.info.setText("Der Akkutyp „%s“ ist schon als LSD gekennzeichnet – die Prüfung bestätigt oder widerlegt das." % a["vname"])
      bb = QtWidgets.QHBoxLayout()
      bb.addWidget(hilfeknopf(self, "lsd", "Hilfe"))
      bb.addStretch(1)
      ab = QtWidgets.QPushButton("Abbrechen"); ab.clicked.connect(self.reject); bb.addWidget(ab)
      self.los = QtWidgets.QPushButton("Prüfung starten"); self.los.setDefault(True); self.los.clicked.connect(self.starten)
      bb.addWidget(self.los)
      lay.addLayout(bb)

   def starten(self):
      """Prüfung anlegen, auf Wunsch den Schnellstart vorbelegen. / creates the test, optionally fills the quick start."""
      ref = self.ref.currentData()
      try:
         self.pid = starten(self.nummer, self.warte.currentData(), self.kal.isChecked(),
                            schon_voll=(ref == "vorhanden"), referenz_prog=ref if ref != "vorhanden" else "Test",
                            art=self.art)
      except ValueError as e:
         QtWidgets.QMessageBox.warning(self, self.windowTitle(), str(e)); return
      if ref != "vorhanden":
         if QtWidgets.QMessageBox.question(self, "LSD bestimmen",
               "Jetzt den Schnellstart mit Akku %s und „%s“ vorbelegen?\n\nStarten mußt Du selbst." % (self.nummer, ref)) \
               == QtWidgets.QMessageBox.Yes:
            schnellstart_vorbelegen(self.nummer, ref, self)
      self.accept()


def start_dialog(nummer, parent=None, art="lsd"):
   """Prüfung für einen Akku beginnen (mit Prüfung auf Eignung und Schalter). True, wenn gestartet.
   art: "lsd" oder "selbstentladung" (Mac-App 3.3).
   EN: begins a test for a battery (checks suitability and the switch first). True if started."""
   from .akkudb import akku
   titel = "LSD bestimmen" if art == "lsd" else "Selbstentladung messen"
   if not nummer:
      return False
   if not eingeschaltet():
      QtWidgets.QMessageBox.information(parent, titel, "Die LSD- und Selbstentladungsprüfungen sind ausgeschaltet "
                                        "(Einstellungen → Sicherung und LSD-Prüfung).")
      return False
   ok, grund = geeignet(akku(nummer), art)
   if not ok:
      QtWidgets.QMessageBox.information(parent, titel, "Für Akku %s nicht möglich:\n\n%s" % (nummer, grund))
      return False
   r = laufend(nummer)
   if r is not None:
      QtWidgets.QMessageBox.information(parent, titel, "Für Akku %s läuft schon eine %s (%s).\n\n"
                                        "Verwalten: Menü Akkus → LSD-Prüfungen …" % (nummer, _n(r), PHASEN[r["phase"]]))
      return False
   return bool(LsdStart(nummer, parent, art).exec())


class LsdDialog(QtWidgets.QDialog):
   """Alle LSD-Prüfungen: laufende oben, fällige rot.
   EN: list of all LSD tests: running ones on top, due ones in red."""

   def __init__(self, parent=None):
      """Tabelle und Knöpfe aufbauen, Prüfungen weiterschalten. / builds the table and buttons, advances the tests."""
      super().__init__(parent)
      from .akkudb import hilfeknopf
      self.setWindowTitle("LSD-Prüfungen")
      self.resize(1050, 440)
      self.ergebnis = None
      lay = QtWidgets.QVBoxLayout(self)
      self.aus_hinweis = QtWidgets.QLabel("Die LSD-Prüfungen sind ausgeschaltet (Einstellungen) – keine Mitteilungen, "
                                          "keine Kalendereinträge, keine neuen Prüfungen.")
      self.aus_hinweis.setStyleSheet("color: #c60"); self.aus_hinweis.setWordWrap(True)
      lay.addWidget(self.aus_hinweis)
      self.alle = QtWidgets.QCheckBox("auch beendete und abgebrochene zeigen")
      self.alle.toggled.connect(self.laden)
      lay.addWidget(self.alle)
      self.tab = QtWidgets.QTableWidget(0, 8)
      self.tab.setHorizontalHeaderLabels(["Nummer", "Bezeichnung", "Phase", "Referenz", "geladen am", "messen ab",
                                          "Kalender", "Ergebnis"])
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.verticalHeader().setVisible(False)
      self.tab.horizontalHeader().setStretchLastSection(True)
      self.tab.doubleClicked.connect(lambda *a: self.weiter())
      lay.addWidget(self.tab, 1)
      self.anzahl = QtWidgets.QLabel(); self.anzahl.setStyleSheet("color: gray"); lay.addWidget(self.anzahl)
      kn = QtWidgets.QHBoxLayout()
      self.k_weiter = QtWidgets.QPushButton("Im Schnellstart vorbelegen"); self.k_weiter.clicked.connect(self.weiter)
      self.k_warte = QtWidgets.QPushButton("Wartezeit ändern …"); self.k_warte.clicked.connect(self.warte)
      self.k_kal = QtWidgets.QPushButton("Kalendereintrag neu"); self.k_kal.clicked.connect(self.kalender)
      self.k_ab = QtWidgets.QPushButton("Prüfung abbrechen …"); self.k_ab.clicked.connect(self.abbrechen)
      for b in (self.k_weiter, self.k_warte, self.k_kal, self.k_ab):
         kn.addWidget(b)
      kn.addStretch(1)
      kn.addWidget(hilfeknopf(self, "lsd", "Hilfe"))
      zu = QtWidgets.QPushButton("Schließen"); zu.clicked.connect(self.reject); kn.addWidget(zu)
      lay.addLayout(kn)
      self.tab.itemSelectionChanged.connect(self._knoepfe)
      try:
         auswerten()
      except Exception:
         pass
      self.laden()

   def laden(self, *a):
      """Tabelle neu füllen (fällige zuerst). / refills the table (due tests first)."""
      from .akkudb import db, _NrItem, _nr_sort
      self.aus_hinweis.setVisible(not eingeschaltet())
      with db() as c:
         rows = c.execute("""SELECT p.*, a.bezeichnung FROM lsd_pruefung p LEFT JOIN akkus a ON a.nummer=p.nummer
                             %s ORDER BY p.id DESC""" % ("" if self.alle.isChecked() else "WHERE p.aktiv=1")).fetchall()
      rang = {"messen": 0, "laden": 1, "warten": 2, "fertig": 3, "abgebrochen": 4}
      rows = sorted(rows, key=lambda r: (rang.get(r["phase"], 9), r["faellig_am"] or "9999", _nr_sort(r["nummer"])))
      self.rows = rows
      self.tab.setRowCount(len(rows))
      for i, r in enumerate(rows):
         kal = {"kalender": "eingetragen", "ics": "als Datei übergeben"}.get(r["kalender_art"], "") if r["kalender"] else "nein"
         werte = (r["nummer"], r["bezeichnung"] or "", PHASEN.get(r["phase"], r["phase"]),
                  ("%s Ah" % _z(r["referenz_ah"])) if r["referenz_ah"] else "", _tag(r["geladen_am"]),
                  _tag(r["faellig_am"]), kal, r["ergebnis"] or "")
         for j, w in enumerate(werte):
            it = _NrItem(w) if j == 0 else QtWidgets.QTableWidgetItem(w)
            it.setData(QtCore.Qt.UserRole, r["id"])
            if r["phase"] == "messen":
               it.setForeground(QtGui.QColor("#d22"))
            elif not r["aktiv"]:
               it.setForeground(QtGui.QColor("gray"))
            if j == 7:
               it.setToolTip(w)
            self.tab.setItem(i, j, it)
      self.tab.resizeColumnsToContents()
      if rows:
         self.tab.selectRow(0)
      n = sum(1 for r in rows if r["phase"] == "messen")
      self.anzahl.setText(("%d fällig – Restkapazität messen" % n) if n else
                          ("%d laufend" % sum(1 for r in rows if r["aktiv"])))
      self._knoepfe()

   def gewaehlt(self):
      """Gewählte Prüfung (Zeile) oder None. / the selected test (row) or None."""
      r = self.tab.currentRow()
      if r < 0 or not self.tab.selectedItems():
         return None
      return zeile(self.tab.item(r, 0).data(QtCore.Qt.UserRole))

   def _knoepfe(self):
      """Knöpfe passend zur Phase freigeben. / enables the buttons that fit the phase."""
      r = self.gewaehlt()
      an = r is not None and bool(r["aktiv"])
      self.k_weiter.setEnabled(an and r["phase"] in ("laden", "messen"))
      self.k_weiter.setText("Restkapazität messen" if an and r["phase"] == "messen" else "Im Schnellstart vorbelegen")
      self.k_warte.setEnabled(an)
      self.k_kal.setEnabled(an and bool(r["geladen_am"]) and eingeschaltet())
      self.k_ab.setEnabled(an)

   def weiter(self):
      """Nächsten Schritt im Schnellstart vorbelegen. / fills the quick start with the next step."""
      r = self.gewaehlt()
      if r is None or not r["aktiv"]:
         return
      if r["phase"] == "laden":
         prog = r["referenz_prog"] if r["referenz_prog"] in REFERENZ_PROGRAMME else "Test"
      elif r["phase"] == "messen":
         prog = "Entladen"
      else:
         QtWidgets.QMessageBox.information(self, "LSD-Prüfung", "Akku %s wartet bis %s – bitte nicht laden." % (
            r["nummer"], _tag(r["faellig_am"]))); return
      if schnellstart_vorbelegen(r["nummer"], prog, self):
         self.ergebnis = "schnellstart"
         self.accept()

   def warte(self):
      """Wartezeit der gewählten Prüfung ändern. / changes the waiting time of the selected test."""
      r = self.gewaehlt()
      if r is None or not r["aktiv"]:
         return
      # Mac-App 0.9.2: beim Selbstentladungstest dessen eigene Wartezeiten (14/28/90 Tage) anbieten, nicht die der
      # LSD-Prüfung. / for the self-discharge test offer its own waiting times (14/28/90 days), not the LSD ones.
      wz = WARTEZEITEN_SE if _art(r) == "selbstentladung" else WARTEZEITEN
      texte = [t for _, t in wz]
      akt = [x for x, _ in wz].index(r["wartetage"]) if r["wartetage"] in [x for x, _ in wz] else 1
      t, ok = QtWidgets.QInputDialog.getItem(self, "Wartezeit", "Neue Wartezeit für Akku %s:" % r["nummer"], texte, akt, False)
      if ok:
         wartezeit_aendern(r["id"], wz[texte.index(t)][0])
         self.laden()

   def kalender(self):
      """Kalendereintrag neu anlegen (alten vorher löschen). / recreates the calendar entry (deletes the old one first)."""
      r = self.gewaehlt()
      if r is None:
         return
      _setzen(r["id"], kalender=1)
      kalender_entfernen(r["id"], dann=lambda: kalender_anlegen(r["id"]))
      QtWidgets.QMessageBox.information(self, "Kalender", kalender_hinweis())
      self.laden()

   def abbrechen(self):
      """Gewählte Prüfung nach Rückfrage abbrechen. / stops the selected test after asking."""
      r = self.gewaehlt()
      if r is None or not r["aktiv"]:
         return
      # Mac-App 0.9.2: Name der Prüfung je Art (LSD-Prüfung bzw. Selbstentladungstest) / test name per kind
      box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Question, _n(r),
                                  "%s von Akku %s abbrechen?\n\nDer Kalendereintrag wird gelöscht." % (_n(r), r["nummer"]),
                                  QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, self)
      box.setDefaultButton(QtWidgets.QMessageBox.No)
      if box.exec() == QtWidgets.QMessageBox.Yes:
         abbrechen(r["id"])
         self.laden()


# --------------------------------------------------------------------------- Einbindung
def einrichten(alc, menu):
   """Menüpunkt und Zeitgeber im Hauptprogramm. / menu item and timer in the main program."""
   a = menu.addAction("LSD-Prüfungen …")
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: __import__("pyalc7t.fenster", fromlist=["x"]).zeigen("lsd", lambda: LsdDialog(alc.ui), lambda: alc.schnellstart.info()))
   alc.lsd_aktion = a
   alc.lsd_timer = QtCore.QTimer(alc)
   alc.lsd_timer.timeout.connect(lambda: pruefen())
   alc.lsd_timer.start(PRUEF_STUNDEN * 3600 * 1000)
   QtCore.QTimer.singleShot(10000, lambda: pruefen())


# Mac-App: Dialoge mit umbrechenden Texten beim ersten Anzeigen auf passende Größe bringen
# EN: Mac app: bring dialogs with wrapping texts to a fitting size when they are shown for the first time
def _passend_zeigen(cls, breite):
   alt = cls.showEvent
   def showEvent(self, e):
      # DE: nur beim ersten Anzeigen Größe setzen, danach gilt die des Nutzers.
      # EN: set the size only on the first show, after that the user's size is kept.
      if not getattr(self, "_groesse_gesetzt", False):
         self._groesse_gesetzt = True
         self.setMinimumWidth(max(self.minimumWidth(), breite))
         self.adjustSize()
         self.resize(max(self.width(), breite), max(self.height(), self.sizeHint().height()))
      alt(self, e)
   cls.showEvent = showEvent
_passend_zeigen(LsdStart, 600)
