# -*- coding: utf-8 -*-
# Mac-App: Auswertung der Akkugesundheit aus Datenbank und Meßdateien (.amw)
#
# Bewertet je Akku: gemessene Kapazität (und Verlauf), geschätzten Innenwiderstand
# (Spannungssprung beim Wechsel Laden/Entladen bzw. beim Einschalten des Stroms),
# ob der Entladestrom gehalten wurde, vorzeitig erkannte „voll“-Meldungen,
# Spannungseinbruch unter Last, Abbrüche und Ladefaktor.
#
# Mac app: battery health evaluation from the database and the measurement files (.amw).
# Rates per battery: measured capacity (and its history), estimated internal resistance (voltage step when
# switching charge/discharge or when the current is switched on), whether the discharge current was held,
# early "full" detections, voltage drop under load, aborts and charge factor.
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import os
import re
import datetime

# Mac-App 0.9.0: Befund-/Empfehlungstexte als Katalog-Bausteine (str-Wert = bisheriger deutscher Wortlaut,
# englisch über texte.uebersetzen/en). / finding/recommendation texts as catalogue blocks (str value = German).
from . import texte as T
from .texte import KText as _K, Zahl as _Z

# Mac-App 0.9.1: Ri-Trend über die Vorgänge und Hinweis „vorzeitig voll – Innenwiderstand hoch“ (Schwellen bewußt
# vorsichtig, da der geschätzte Ri Kontakte und Leitungen enthält und je Kanal streut).
# Mac app 0.9.1: Ri trend across processes and the hint "full early – internal resistance high" (cautious thresholds,
# the estimated Ri includes contacts and leads and varies per channel).
# Mac-App 0.9.2: alle Schwellen unten sind SCHÄTZWERTE (noch nicht an echten Daten bestätigt); die Befundtexte sagen
# das ausdrücklich („wird mit echten Daten nachgeschärft“). / all thresholds below are ESTIMATES (not yet confirmed on
# real data); the finding texts say so explicitly ("will be refined with real data").
RI_TREND_MIN_VORGAENGE = 4         # mindestens so viele Vorgänge mit Ri-Schätzung / at least this many processes
RI_TREND_MAX_VORGAENGE = 20         # nur die letzten 20 betrachten / only the last 20
RI_TREND_HINWEIS = (1.3, 0.03)      # neuere Hälfte ≥ 130 % der älteren und ≥ +0,03 Ω je Zelle → Hinweis (Stufe 1)
RI_TREND_BEOBACHTEN = (1.6, 0.05)   # ≥ 160 % und ≥ +0,05 Ω je Zelle → beobachten (Stufe 2)
VORZEITIG_VOLL_ANTEIL = 0.6         # „voll“ unter 60 % der Nennkapazität / "full" below 60 % of nominal capacity
RI_HOCH_NICKEL = 0.15               # Ω je Zelle, wie „Innenwiderstand erhöht“ / per cell, as "raised"
RI_HOCH_ANDERE = 0.30               # Ω je Zelle für Blei/Lithium (vorsichtig hoch) / for lead/lithium (cautiously high)

STUFEN = {0: ("gesundheit.g0", "#2a4"), 1: ("gesundheit.g1", "#2a4"), 2: ("gesundheit.g2", "#c90"),
          3: ("gesundheit.g3", "#d22")}    # 0.9.3.1: Katalogschlüssel / catalogue keys

_RE_KOPF_STROM = re.compile(r"Ladestrom:\s+([\d.]+) A")
_RE_KOPF_ENTL = re.compile(r"Entladestrom:\s+([\d.]+) A")
_RE_KOPF_KAP = re.compile(r"Nennkapazität:\s+([\d.]+) Ah")
_RE_KOPF_ZELL = re.compile(r"Zellenzahl:\s+(\d+)")
_RE_KOPF_PROG = re.compile(r"Programm:\s+(.+)$")
_RE_KOPF_ZEIT = re.compile(r"angelegt (\d\d-\d\d-\d{4}) (\d\d:\d\d:\d\d)")
_RE_DATEN = re.compile(r"^\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s*$")
_RE_NOTIZ = re.compile(r"^#\s+(\d{6})\s+(.*)$")
_RE_UMSCH = re.compile(r"Messwert beim Umschalten: ([\d.]+) V ([\d.]+) A")
_RE_UEBER = re.compile(r"(Lade|Entlade)strom überschritten:? ([\d.]+) A")


def zahl(x, st=3):
   # Zahl mit Dezimalkomma / number with decimal comma
   return ("%.*f" % (st, x)).replace(".", ",")


def amw_lesen(pfad):
   """Meßdatei in Phasen zerlegen. Liefert dict oder None.
      Splits a measurement file into phases (L = charge, E = discharge); returns a dict or None."""
   try:
      with open(pfad, encoding="utf-8", errors="replace") as f:
         zeilen = f.read().splitlines()
   except Exception:
      return None
   d = dict(pfad=pfad, ilad=None, ientl=None, cnenn=None, zellen=1, programm="", start=None,
            punkte=[], umschaltungen=[], abbruch=None)
   phase = None          # 'L' / 'E' – aktuelle Phase / current phase
   offen = []            # Punkte, deren Phase erst beim nächsten Umschalten feststeht
                         # points whose phase is only known at the next switch-over
   beim_offen = None     # „Messwert beim Umschalten“ steht in alckanal VOR „Umgeschaltet auf“
                         # "Messwert beim Umschalten" is written by alckanal BEFORE "Umgeschaltet auf"
   for z in zeilen:
      if z.startswith("#"):
         for rx, feld, typ in ((_RE_KOPF_STROM, "ilad", float), (_RE_KOPF_ENTL, "ientl", float),
                               (_RE_KOPF_KAP, "cnenn", float), (_RE_KOPF_ZELL, "zellen", int)):
            m = rx.search(z)
            if m and d[feld] in (None, 1):
               d[feld] = typ(m.group(1))
         m = _RE_KOPF_PROG.search(z)
         if m and not d["programm"]:
            d["programm"] = m.group(1).strip()
         m = _RE_KOPF_ZEIT.search(z)
         if m:
            try:
               d["start"] = datetime.datetime.strptime(m.group(1) + " " + m.group(2), "%d-%m-%Y %H:%M:%S")
            except ValueError:
               pass
         m = _RE_NOTIZ.match(z)
         if not m:
            continue
         t, text = int(m.group(1)), m.group(2)
         neu = None
         if text.startswith("Umgeschaltet auf Entladen"):
            neu = "E"
         elif text.startswith("Umgeschaltet auf Laden"):
            neu = "L"
         if neu:
            alt = "L" if neu == "E" else "E"
            for p in offen:
               p[3] = alt
            offen = []
            vorher = d["punkte"][-1] if d["punkte"] else None
            beim = beim_offen if (beim_offen and abs(beim_offen[0] - t) <= 5) else None
            beim_offen = None
            d["umschaltungen"].append(dict(t=t, nach=neu, vorher=vorher, beim=beim))
            phase = neu
            continue
         m = _RE_UMSCH.search(text)
         if m:
            w = (t, float(m.group(1)), float(m.group(2)))
            u = d["umschaltungen"][-1] if d["umschaltungen"] else None
            if u and u["beim"] is None and u["t"] == t:
               u["beim"] = w            # ältere Reihenfolge: erst Umschalten, dann Meßwert / older order
            else:
               beim_offen = w           # gehört zum folgenden „Umgeschaltet auf“ / belongs to the next switch
            continue
         m = _RE_UEBER.search(text)
         if m:
            d["abbruch"] = dict(t=t, richtung="L" if m.group(1) == "Lade" else "E", i=float(m.group(2)))
         continue
      m = _RE_DATEN.match(z)
      if m:
         p = [int(m.group(1)), float(m.group(2)), float(m.group(3)), phase]
         d["punkte"].append(p)
         if phase is None:
            offen.append(p)
   # Phase der Punkte vor dem ersten Umschalten, wenn es keins gab
   # phase of the points before the first switch-over (or if there was none): from the program name, else from
   # the voltage trend (rising = charging)
   if offen:
      prog = d["programm"].lower()
      if prog.startswith("laden"):
         ph = "L"
      elif prog.startswith("entl") and "/" not in prog:
         ph = "E"                       # „Entladen“ (nicht „Entl./Laden“, „Entladen/Laden“)
      else:
         us = [p[1] for p in offen if p[2] > 0.02]
         ph = "L" if len(us) >= 2 and us[-1] >= us[0] else "E"
      for p in offen:
         p[3] = ph
   return d


def _vz(phase):
   # Vorzeichen des Stroms: Laden +, Entladen − / sign of the current: charge +, discharge −
   return 1.0 if phase == "L" else -1.0


def innenwiderstaende(d):
   """Schätzungen des Gleichstrom-Innenwiderstands (Ohm, gesamt, inkl. Kontakte): Liste (R, Anlaß).
      R = ΔU / ΔI an Stromsprüngen; nur plausible Werte (0…20 Ω) bleiben.
      Estimates of the DC internal resistance (ohm, total, contacts included): list (R, cause).
      R = ΔU / ΔI at current steps; only plausible values (0…20 Ω) are kept."""
   erg = []
   pkt = d["punkte"]
   # 1) beim Einschalten: erster Punkt fast stromlos, nächster mit Strom (innerhalb 2 min)
   #    at switch-on: first point almost without current, next one with current (within 2 min)
   if len(pkt) >= 2 and pkt[0][2] < 0.02 and pkt[1][2] >= 0.1 and pkt[1][0] - pkt[0][0] <= 120:
      a, b = pkt[0], pkt[1]
      di = _vz(b[3]) * b[2] - _vz(b[3]) * a[2]
      if abs(di) >= 0.1:
         erg.append(((b[1] - a[1]) / di, _K("befund.ri_einschalten")))
   # 2) beim Wechsel Entladen <-> Laden (erster Meßwert nach dem Wechsel, höchstens 150 s später)
   #    at the switch discharge <-> charge (first value after the switch, at most 150 s later)
   for u in d["umschaltungen"]:
      v = u["vorher"]
      if not v or v[2] < 0.02:
         continue
      kandidaten = []
      if u["beim"] and u["beim"][2] >= 0.05:
         kandidaten.append((u["beim"][0], u["beim"][1], u["beim"][2]))
      kandidaten += [(p[0], p[1], p[2]) for p in pkt if p[0] > u["t"] and p[3] == u["nach"] and p[2] >= 0.05][:1]
      ab = d.get("abbruch")
      if ab and ab["richtung"] == u["nach"] and ab["t"] >= u["t"]:
         # Abbruch-Meßwert: Spannung steht als Datenpunkt direkt davor (ab Version mit Mitschrift)
         for p in pkt:
            if p[0] == ab["t"]:
               kandidaten.append((p[0], p[1], p[2]))
      kandidaten = [k for k in kandidaten if k[0] - v[0] <= 150]
      if not kandidaten:
         continue
      k = min(kandidaten, key=lambda k: k[0])
      di = _vz(u["nach"]) * k[2] - _vz(v[3]) * v[2]
      if abs(di) >= 0.1:
         erg.append(((k[1] - v[1]) / di, _K("befund.ri_wechsel_laden" if u["nach"] == "L" else "befund.ri_wechsel_entladen")))
   return [(r, w) for r, w in erg if 0 < r < 20]


def _phasen(d):
   """Zusammenhängende Phasenstücke: Liste dict(phase, punkte).
      Contiguous phase pieces: list of dict(phase, punkte)."""
   stuecke = []
   for p in d["punkte"]:
      if not stuecke or stuecke[-1]["phase"] != p[3]:
         stuecke.append(dict(phase=p[3], punkte=[]))
      stuecke[-1]["punkte"].append(p)
   return stuecke


def bewerten(nummer):
   """Gesamtbewertung eines Akkus. Liefert dict(stufe, wort, farbe, befunde[(stufe,text)], kapazitaeten, widerstaende, empfehlung).
      Overall rating of one battery; returns a dict with level, word, colour, findings, capacities, resistances, advice."""
   from .akkudb import db, akku
   a = akku(nummer)
   erg = dict(stufe=0, befunde=[], kapazitaeten=[], widerstaende=[], vorgaenge=0, empfehlung=[])
   if a is None:
      erg.update(stufe=0, wort=_K("gesundheit.unbekannt"), farbe="gray"); return erg
   with db() as c:
      rows = c.execute("SELECT * FROM vorgaenge WHERE nummer=? ORDER BY id", (nummer,)).fetchall()
   erg["vorgaenge"] = len(rows)
   if not rows:
      erg.update(stufe=0, wort=_K("gesundheit.keine_daten"), farbe="gray",
                 befunde=[(1, _K("befund.keine_vorgaenge"))])
      return erg
   zellen = max(a["zellen"] or 1, 1)
   cnenn = a["cnenn"] or 0
   chemie = (a["chemie"] or "").lower()
   # Nickel: NiCd/NiMH (0), NiCd (2), NiMH (3) – nicht Blei (1) und nicht Lithium (4–6)
   # nickel: NiCd/NiMH (0), NiCd (2), NiMH (3) – not lead (1), not lithium (4–6)
   nickel = (a["akkutyp"] in (0, 2, 3, None)) and "blei" not in chemie and "pb" not in chemie \
      and not chemie.startswith("li")
   bef = erg["befunde"]

   flags = erg.setdefault("flags", set())
   # 0.9.3.1: Suchwörter im deutschen Befundtext (Kennungen) / search words in the German finding text (identifiers)
   _merk = ((T.kennung("nicht gehalten"), "strom"), (T.kennung("bricht unter Last"), "einbruch"),
            (T.kennung("Ladespannung schon"), "spannung_schnell"), (T.kennung("als „voll“ erkannt"), "frueh_voll"),
            (T.kennung("Ladefaktor"), "ladefaktor"), (T.kennung("gesunken"), "kap_sinkt"),
            (T.kennung("Noch keine vollständige"), "nie_gemessen"), (T.kennung("Innenwiderstand sehr hoch"), "r_hoch"),
            (T.kennung("Innenwiderstand erhöht"), "r_erhoeht"), (T.kennung("abgebrochen"), "abbruch"),
            (T.kennung("Memory"), "memory"), (T.kennung("Innenwiderstand steigt"), "r_steigt"))

   def befund(stufe, text):
      # DE: Befund merken und Kennzeichen (flags) aus dem deutschen Wortlaut ableiten – KText-Wert ist Deutsch.
      # EN: store a finding and derive flags from the German wording – the KText value is German.
      bef.append((stufe, text))
      for wort, fl in _merk:
         if wort in text:
            flags.add(fl)
      if text.startswith("Kapazität ") and "der Nennkapazität" in text:
         flags.add({3: "kap_schlecht", 2: "kap_schwach"}.get(stufe, "kap_gut"))

   abbrueche = 0
   ri_vorgang = []                     # Mac-App 0.9.1: [(vorgang_id, Ri je Zelle)] in zeitlicher Folge
   aktuelle = set(r["id"] for r in rows[-3:])   # Einzelbefunde nur aus den letzten drei Vorgängen
   if a["akkutyp"] in (4, 5, 6) or chemie.startswith("li"):
      erg["familie"] = "li"
   else:
      erg["familie"] = "nicd" if ("nicd" in chemie or a["akkutyp"] == 2) else ("blei" if not nickel else "nimh")
   for r in rows:
      ergebnis = r["ergebnis"] or ""
      datum = (r["ende"] or "")[:16]
      if ergebnis.startswith("Abbruch"):
         abbrueche += 1
      ent = r["entladen"] or 0
      # Mac-App 0.9.4: Handvorgänge zählen nur „aus vollem Akku entladen“ (aus_voll; Gerätelauf: NULL wie bisher)
      # 0.9.4: manual runs count only when "discharged from full" (device runs: NULL as before)
      _voll = r["aus_voll"] if "aus_voll" in r.keys() else None
      if ent >= 0.05 and not ergebnis.startswith("Abbruch") and not ergebnis.startswith("von Hand") \
            and r["programm"] in ("Entladen", "Entladen/Laden", "Test", "Zyklisch") and (_voll is None or _voll):
         erg["kapazitaeten"].append((datum, ent))
      d = amw_lesen(r["messdatei"]) if r["messdatei"] and os.path.exists(r["messdatei"]) else None
      if not d:
         continue
      eigene = []
      for rw, wann in innenwiderstaende(d):
         erg["widerstaende"].append((datum, r["kanal"], rw, wann))
         eigene.append(rw)
      if eigene:                       # Mac-App 0.9.1: Median je Vorgang für Trend und Hinweis / median per process
         ri_vorgang.append((r["id"], sorted(eigene)[len(eigene) // 2] / zellen))
      if r["id"] not in aktuelle:
         continue
      for st in _phasen(d):
         pk = st["punkte"]
         if len(pk) < 3:
            continue
         dauer = pk[-1][0] - pk[0][0]
         ischn = sum(p[2] for p in pk) / len(pk)
         if st["phase"] == "E" and d["ientl"] and d["ientl"] >= 0.1 and ischn < 0.7 * d["ientl"]:
            befund(3, _K("befund.strom_nicht_gehalten", datum=datum, kanal=r["kanal"], ist=_Z(ischn, 3),
                         soll=_Z(d["ientl"], 3)))
         if st["phase"] == "E" and dauer <= 900:
            einbruch = (pk[0][1] - pk[-1][1]) / zellen
            if einbruch >= 0.2 and (r["entladen"] or 0) < 0.05 * max(cnenn, 0.1):
               befund(3, _K("befund.einbruch", datum=datum, kanal=r["kanal"], wert=_Z(einbruch, 2),
                            minuten=int(max(1, dauer // 60))))
         if st["phase"] == "L" and nickel:
            for p in pk:
               if p[1] / zellen >= 1.55 and p[0] - pk[0][0] <= 300 and p[2] <= 0.6 * max(cnenn, 0.1) + 0.05:
                  befund(2, _K("befund.ladespannung_schnell", datum=datum, kanal=r["kanal"],
                               minuten=int(max(1, (p[0] - pk[0][0]) // 60)), wert=_Z(p[1] / zellen, 3)))
                  break
      if ergebnis == "Akku voll" and cnenn and (r["geladen"] or 0) < 0.3 * cnenn:
         startspannung = d["punkte"][0][1] / zellen if d["punkte"] else 9
         if startspannung < 1.15 or (r["entladen"] or 0) > 0 or d["umschaltungen"]:
            befund(2, _K("befund.frueh_voll", datum=datum, kanal=r["kanal"], ah=_Z(r["geladen"] or 0, 3),
                         prozent=int(round(100 * (r["geladen"] or 0) / cnenn))))
      if ent >= 0.1 and (r["geladen"] or 0) > 0 and ergebnis in ("Akku voll", "Akku leer"):
         f = r["geladen"] / ent
         if f > 1.6:
            befund(1, _K("befund.ladefaktor", datum=datum, faktor=_Z(f, 2)))

   # Kapazität
   if erg["kapazitaeten"] and cnenn:
      d0, k = erg["kapazitaeten"][-1]
      g = 100 * k / cnenn
      kt = _K("befund.kapazitaet", ah=_Z(k, 3), prozent=int(round(g)), datum=d0)
      befund(3 if g < 60 else (2 if g < 80 else 0), kt)
      if len(erg["kapazitaeten"]) >= 2:
         k0 = erg["kapazitaeten"][0][1]
         if k < 0.85 * k0:
            befund(2, _K("befund.kapazitaet_gesunken", prozent=int(round(100 * (1 - k / k0)))))
   elif cnenn:
      befund(1, _K("befund.nie_gemessen"))

   # Innenwiderstand (letzte Schätzungen, je Zelle)
   if erg["widerstaende"]:
      letzte = [w[2] for w in erg["widerstaende"][-3:]]
      r_mitte = sorted(letzte)[len(letzte) // 2] / zellen
      erg["r_zelle"] = r_mitte
      if nickel:
         if r_mitte > 0.4:
            befund(3, _K("befund.ri_sehr_hoch", ohm=_Z(r_mitte, 2)))
         elif r_mitte > 0.15:
            befund(2, _K("befund.ri_erhoeht", ohm=_Z(r_mitte, 2)))
         else:
            befund(0, _K("befund.ri_unauffaellig", ohm=_Z(r_mitte, 2)))
      else:
         befund(0, _K("befund.ri_inkl_kontakte", ohm=_Z(r_mitte, 2)))
   # Mac-App 0.9.1: Ri-Trend über die Vorgänge / Ri trend across processes
   tr = ri_trend([w for _i, w in ri_vorgang])
   erg["ri_trend"] = tr
   if tr and tr["stufe"]:
      befund(tr["stufe"], _K("befund.ri_steigt", alt=_Z(tr["alt"], 2), neu=_Z(tr["neu"], 2),
                             prozent=int(round(100 * (tr["neu"] / tr["alt"] - 1))), anzahl=tr["anzahl"]))
   # Mac-App 0.9.1: Hinweis „vorzeitig voll – Innenwiderstand hoch“ je Vorgang (für die Vorgangsliste)
   # hint "full early – internal resistance high" per process (for the process list)
   erg["hinweise"] = vorzeitig_voll_hinweise(rows, dict(ri_vorgang), erg.get("r_zelle"), cnenn, nickel)
   # NiCd: Memory-Effekt – regelmäßig vollständig entladen
   if erg["familie"] == "nicd":
      voll = [r for r in rows if r["programm"] in ("Entladen", "Entladen/Laden", "Test", "Zyklisch", "Auffrischen")
              and not (r["ergebnis"] or "").startswith("Abbruch")]
      seit = rows.index(voll[-1]) if voll else -1
      ladungen = len(rows) - 1 - seit
      tage = None
      if voll:
         try:
            tage = (datetime.datetime.now() - datetime.datetime.strptime(voll[-1]["ende"], "%Y-%m-%d %H:%M")).days
         except (ValueError, TypeError, KeyError, IndexError):
            pass
      if not voll or ladungen >= 10 or (tage is not None and tage > 60):
         seit = _K("befund.memory_ladungen", anzahl=ladungen) if voll and ladungen >= 10 else (
            _K("befund.memory_tage", anzahl=tage) if tage else _K("befund.memory_beginn"))
         befund(1, _K("befund.memory", seit=seit))
   if abbrueche:
      befund(1, _K("befund.abgebrochen", anzahl=abbrueche))

   # doppelte Befunde gleicher Art zusammenfassen (nur die letzten drei je Text-Anfang zeigen)
   # merge repeated findings of the same kind (show only the last three per text start)
   gesehen = {}
   for s, t in bef:
      gesehen.setdefault(t.split(":", 1)[-1][:40], []).append((s, t))
   bef[:] = [x for v in gesehen.values() for x in v[-3:]]

   stufe = max([s for s, _ in bef] or [0])
   erg["stufe"] = stufe
   _letzte[nummer] = erg               # Mac-App 0.9.1: für die Vorgangsliste am Desktop / for the desktop list
   erg["wort"], erg["farbe"] = _K(STUFEN[stufe][0]), STUFEN[stufe][1]
   if any("Innenwiderstand" in t or "nicht gehalten" in t or "bricht" in t for s, t in bef if s >= 2):
      erg["empfehlung"] = [_K("empfehlung.kontakte"), _K("empfehlung.auffrischen"), _K("empfehlung.verbraucht")]
   elif stufe >= 2:
      erg["empfehlung"] = [_K("empfehlung.vergleichen")]
   return erg


def ri_trend(werte):
   """Mac-App 0.9.1: Trend des Innenwiderstands (Ω je Zelle, ein Wert je Vorgang, zeitlich geordnet).
   Vergleicht den Median der älteren mit dem der neueren Hälfte der letzten RI_TREND_MAX_VORGAENGE Werte und
   verlangt zusätzlich eine positive Ausgleichsgerade. dict(stufe 0|1|2, alt, neu, anzahl, steigung) oder None
   (zu wenige Werte).
   Ri trend (Ω per cell, one value per process, in time order): compares the median of the older with that of the
   newer half and also requires a positive regression slope; returns a dict or None (too few values)."""
   w = [x for x in werte if x and x > 0][-RI_TREND_MAX_VORGAENGE:]
   n = len(w)
   if n < RI_TREND_MIN_VORGAENGE:
      return None
   h = n // 2
   med = lambda l: sorted(l)[len(l) // 2] if len(l) % 2 else (sorted(l)[len(l) // 2 - 1] + sorted(l)[len(l) // 2]) / 2.0  # noqa: E731
   alt, neu = med(w[:h]), med(w[n - h:])
   xm, ym = (n - 1) / 2.0, sum(w) / n
   nenner = sum((i - xm) ** 2 for i in range(n))
   steigung = sum((i - xm) * (y - ym) for i, y in enumerate(w)) / nenner if nenner else 0.0
   stufe = 0
   if steigung > 0 and alt > 0:
      for st, (faktor, delta) in ((2, RI_TREND_BEOBACHTEN), (1, RI_TREND_HINWEIS)):
         if neu >= faktor * alt and neu - alt >= delta:
            stufe = st
            break
   return dict(stufe=stufe, alt=alt, neu=neu, anzahl=n, steigung=steigung)


def vorzeitig_voll_hinweise(rows, ri_je_vorgang, r_zelle, cnenn, nickel):
   """Mac-App 0.9.1: {vorgang_id: KText} für Ladevorgänge, die mit „Akku voll“ deutlich unter der Nennkapazität
   (< VORZEITIG_VOLL_ANTEIL) endeten, wenn der Innenwiderstand (dieses Vorgangs, sonst der aktuelle) hoch ist.
   {process id: hint} for charges ending "full" well below nominal capacity while the Ri is high."""
   aus = {}
   if not cnenn:
      return aus
   grenze = RI_HOCH_NICKEL if nickel else RI_HOCH_ANDERE
   for r in rows:
      geladen = r["geladen"] or 0
      if (r["ergebnis"] or "") != "Akku voll" or geladen <= 0 or geladen >= VORZEITIG_VOLL_ANTEIL * cnenn:
         continue
      ri = ri_je_vorgang.get(r["id"], r_zelle)
      if ri is None or ri <= grenze:
         continue
      aus[r["id"]] = _K("befund.vorzeitig_voll_ri", ah=_Z(geladen, 3), prozent=int(round(100 * geladen / cnenn)),
                        ohm=_Z(ri, 2))
   return aus


_letzte = {}


def letzte(nummer):
   """Mac-App 0.9.1: Ergebnis der zuletzt gerechneten Bewertung (ohne neu zu rechnen) oder None.
   result of the most recent evaluation (without recalculating) or None."""
   return _letzte.get(nummer)


_cache = {}


def kurzbewertung(nummer):
   """(stufe, wort, farbe, ergebnis) mit Zwischenspeicher – für Listen und Kacheln. Neu gerechnet wird nur,
      wenn sich Anzahl oder letzte id der Vorgänge geändert haben.
      (level, word, colour, result) cached – for lists and tiles. Only recalculated when the number or the
      last id of the processes changed."""
   from .akkudb import db
   with db() as c:
      r = c.execute("SELECT COUNT(*), MAX(id) FROM vorgaenge WHERE nummer=?", (nummer,)).fetchone()
   schl = (r[0], r[1])
   z = _cache.get(nummer)
   if z and z[0] == schl:
      return z[1]
   try:
      e = bewerten(nummer)
      w = (e["stufe"], e["wort"], e["farbe"], e)
   except Exception:
      _plog.exception("kurzbewertung: Bewertung liefert still „keine“")
      w = (0, "", "gray", None)
   _cache[nummer] = (schl, w)
   return w


def html(nummer, einschub=None, sprache=None):
   """Gesundheitsseite als HTML; einschub (z. B. Pflegeempfehlung) ersetzt die eigene Empfehlung.
   Mac-App 0.9.0: in der Programmsprache (bzw. sprache). / in the program language (or sprache)."""
   sp = T.sprache_pruefen(sprache) if sprache else T.sprache()
   tr = lambda x: T.uebersetzen(x, sp)          # noqa: E731
   zahl = lambda x, st=3: _Z(x, st).text(sp)    # noqa: E731
   e = bewerten(nummer)
   _cache.pop(nummer, None)
   z = ["<h3 style='margin:2px 0'>%s <span style='color:%s'>%s</span></h3>" % (
      T.t("befund.html_titel", sp, nummer=nummer), e["farbe"], tr(e["wort"]))]
   zeichen = {0: "✓", 1: "•", 2: "▲", 3: "✖"}
   farben = {0: "#2a4", 1: "gray", 2: "#c90", 3: "#d22"}
   if e["befunde"]:
      z.append("<table cellspacing=0 cellpadding=2>")
      for s, t in sorted(e["befunde"], key=lambda x: -x[0]):
         z.append("<tr><td valign=top style='color:%s'><b>%s</b></td><td>%s</td></tr>" % (farben[s], zeichen[s], tr(t)))
      z.append("</table>")
   if einschub is not None:
      z.append(einschub)
   elif e["empfehlung"]:
      z.append("<p style='margin:6px 0 2px 0'><b>%s</b></p><ol style='margin-top:0'>" % T.t("befund.html_empfehlung", sp))
      z += ["<li>%s</li>" % tr(t) for t in e["empfehlung"]]
      z.append("</ol>")
   if e["kapazitaeten"]:
      z.append("<p style='margin:6px 0 2px 0'><b>%s</b></p><table cellspacing=0 cellpadding=2>" % T.t("befund.html_kapazitaeten", sp))
      z += ["<tr><td>%s</td><td align=right>%s Ah</td></tr>" % (d, zahl(k)) for d, k in e["kapazitaeten"][-10:]]
      z.append("</table>")
   if e["widerstaende"]:
      z.append("<p style='margin:6px 0 2px 0'><b>%s</b></p>"
               "<table cellspacing=0 cellpadding=2>" % T.t("befund.html_ri", sp))
      z += ["<tr><td>%s</td><td>%s</td><td align=right>%s Ω</td><td style='color:gray'>%s</td></tr>" % (
         d, T.t("befund.html_kanal", sp, kanal=k), zahl(r, 2), tr(w)) for d, k, r, w in e["widerstaende"][-10:]]
      z.append("</table>")
   z.append("<p style='color:gray;margin-top:8px'>%s</p>" % T.t("befund.html_grundlage", sp, anzahl=e["vorgaenge"]))
   return "".join(z)
