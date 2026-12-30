# -*- coding: utf-8 -*-
# Mac-App 0.8.0: Auswertung ohne Qt – Läufe lesen und übereinanderlegen (Zeit oder Ladung als x-Achse), Zweipunkt-
# messung, Statistik je Lauf mit Grenzwerten, CSV je Lauf, Kapazitätsverlauf mit Trendprognose und Ausreißer-
# Ausblenden, Darstellungsvorlagen. Grundlage: Doku/Funktionsvergleich_Ladeprogramme.md, Abschnitt 2.
# Mac app 0.8.0: analysis without Qt – read and overlay runs (time or charge as x axis), two-point measurement,
# statistics per run with limits, CSV per run, capacity history with trend forecast and outlier hiding, view presets.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import json
import math
import os
import threading

X_ARTEN = (("zeit", T.KText("vm093c.x_zeit")), ("ladung", T.KText("w_ausw.y_c")))
REIHEN = (("u", T.KText("w_ausw.y_u")), ("i", T.KText("w_ausw.y_i")), ("c", T.KText("w_ausw.y_c")), ("t",
                                                                                                     T.KText("w_ausw.y_t")))
# Mac-App 0.8.9: berechnete Kurven aus vorhandenen Größen (Funktionsvergleich Punkt 10): Leistung U·I (mit dem Vorzeichen
# des Stroms), bewegte Energie (Wh, Betrag, trapezförmig) und fortlaufender Innenwiderstands-Schätzwert (mΩ, aus
# Stromsprüngen; enthält Kontakte und Leitungen, nur ein Anhaltspunkt).
# 0.8.9: computed curves from existing values: power U·I (signed like the current), energy moved (Wh, absolute) and a
# running internal-resistance estimate (mΩ, from current steps; includes contacts and leads, only a guide).
BERECHNET = (("p", T.KText("c_auswertung.leistung_w")), ("e", T.KText("c_auswertung.energie_wh")), ("ri",
                                                                                                    T.KText("c_auswertung.ri_geschaetzt")))
ALLE_REIHEN = REIHEN + BERECHNET
# Grenzen der Ri-Schätzung / limits of the Ri estimate
RI_DI_MIN_A = 0.05        # kleinster Stromsprung / smallest current step
RI_DI_ANTEIL = 0.2        # Sprung mindestens 20 % des Stroms / step at least 20 % of the current
RI_DT_MAX_S = 120         # Sprung innerhalb von 2 min / step within 2 min
RI_DU_MIN_V = 0.003       # kleinste Spannungsänderung (Auflösung) / smallest voltage change (resolution)
RI_MAX_OHM = 10.0         # größere Werte sind Meßfehler / larger values are measurement errors
# Mac-App 0.8.9: berechnet = berechnete Kurven anbieten, rechts = zweite Kurve auf der rechten Achse ("" = keine)
# 0.8.9: berechnet = offer computed curves, rechts = second curve on the right axis ("" = none)
STANDARD_VORLAGE = dict(x="zeit", reihe="u", je_zelle=False, ausreisser=True, schwelle=80.0, berechnet=False, rechts="")
# Mac-App 0.9.2: RLock, damit vorlage_speichern/vorlage_loeschen Lesen + Schreiben unter EINER Sperre halten können
# (vorlagen()/_schreiben() nehmen sie darin erneut). / RLock so that saving/deleting a preset can hold read + write
# under ONE lock (vorlagen()/_schreiben() take it again inside).
_LOCK = threading.RLock()


# --------------------------------------------------------------------------- Läufe / runs
def lauf_lesen(pfad):
   """Meßdatei als Lauf: dict(pfad, start, programm, zellen, cnenn, punkte=[(t_s, u, i_vorzeichen, c_mah, temp)],
   phasen=[(t_s, "L"|"E")]). Der Strom trägt das Vorzeichen der Phase (Laden +, Entladen −); c_mah ist die seit dem
   Start bewegte Ladung (Betrag, trapezförmig). None, wenn die Datei fehlt oder keine Meßwerte hat.
   measurement file as a run; current signed by phase, c_mah = charge moved since start (absolute, trapezoidal)."""
   from . import gesundheit as GES
   if not pfad or not os.path.isfile(pfad):
      return None
   d = GES.amw_lesen(pfad)
   if d is None or not d["punkte"]:
      return None
   temps = {}
   try:
      from . import energie
      # Mac-App 0.9.0: ohne Akkutemperatur des Geräts die des externen Fühlers / else the external sensor's value
      for z in energie.temperaturen(pfad, mit_fuehler=True) or []:
         w = z[1] if z and z[1] is not None else (z[4] if z and len(z) > 4 else None)
         if z and z[0] is not None and w is not None:
            temps[int(z[0])] = float(w)
   except Exception:
      _plog.debug("lauf_lesen: Temperaturkurve fehlt", exc_info=True)
      temps = {}
   tz = sorted(temps)
   punkte, c, vor = [], 0.0, None
   for t, u, i, ph in d["punkte"]:
      iv = float(i) * (1.0 if ph == "L" else -1.0)
      if vor is not None and t > vor[0]:
         c += (abs(vor[2]) + abs(iv)) / 2.0 * (t - vor[0]) / 3.6        # A·s → mAh
      temp = None
      if tz:
         # nächstliegende Temperatur innerhalb 90 s / nearest temperature within 90 s
         nah = min(tz, key=lambda x: abs(x - t))
         if abs(nah - t) <= 90:
            temp = temps[nah]
      punkte.append((int(t), float(u), iv, round(c, 3), temp))
      vor = (t, u, iv)
   phasen = [(u["t"], u["nach"]) for u in d["umschaltungen"]]
   return dict(pfad=pfad, start=d.get("start"), programm=d.get("programm") or "", zellen=max(1, int(d.get("zellen") or 1)),
               cnenn=d.get("cnenn"), punkte=punkte, phasen=phasen, name=os.path.basename(pfad))


def laeufe_fuer(nummer, gleiche_akkus=False):
   """Vorgänge mit vorhandener Meßdatei: [dict(id, nummer, ende, programm, messdatei, entladen, geladen)].
   gleiche_akkus: auch Vorgänge anderer Akkus desselben Akkutyps (ohne Gastakkus).
   processes with an existing measurement file; optionally of batteries of the same type."""
   from .akkudb import db
   with db() as c:
      if gleiche_akkus:
         rows = c.execute("""SELECT g.id, g.nummer, g.ende, g.programm, g.messdatei, g.entladen, g.geladen FROM vorgaenge g
                             JOIN akkus a ON a.nummer=g.nummer WHERE a.vorlage_id=(SELECT vorlage_id FROM akkus WHERE
                             nummer=?) AND (g.nummer=? OR COALESCE(a.gast,0)=0) ORDER BY g.ende""",
                          (nummer, nummer)).fetchall()
      else:
         rows = c.execute("SELECT id, nummer, ende, programm, messdatei, entladen, geladen FROM vorgaenge WHERE nummer=? "
                          "ORDER BY ende", (nummer,)).fetchall()
   return [dict(id=r["id"], nummer=r["nummer"], ende=r["ende"] or "", programm=r["programm"] or "",
                messdatei=r["messdatei"], entladen=r["entladen"], geladen=r["geladen"]) for r in rows
           if r["messdatei"] and os.path.isfile(r["messdatei"])]


def ri_schaetzungen(punkte):
   """Innenwiderstands-Schätzungen [(t_s, R_Ohm)] an sprunghaften Stromänderungen (Ein-/Ausschalten, Umschalten
   Laden/Entladen, Pausen). Ein Sprung zählt, wenn er zwischen zwei Meßwerten liegt, davor der Strom ruhig war (kein
   allmähliches Abklingen wie in der Konstantspannungsphase) und sich die Spannung meßbar ändert.
   internal-resistance estimates at sudden current changes; gradual decay (CV phase) is ignored."""
   erg = []
   for k in range(1, len(punkte)):
      a, b = punkte[k - 1], punkte[k]
      dt = b[0] - a[0]
      if dt <= 0 or dt > RI_DT_MAX_S:
         continue
      di = b[2] - a[2]
      if abs(di) < max(RI_DI_MIN_A, RI_DI_ANTEIL * max(abs(a[2]), abs(b[2]))):
         continue
      if k >= 2:
         v = punkte[k - 2]
         # vorher ruhiger Strom / steady current before the step
         if abs(a[2] - v[2]) > max(0.02, 0.1 * abs(a[2])):
            continue
      du = b[1] - a[1]
      if abs(du) < RI_DU_MIN_V:
         continue
      r = du / di
      if 0.0 < r < RI_MAX_OHM:
         erg.append((b[0], r))
   return erg


def berechnet(lauf):
   """Berechnete Werte je Meßpunkt: [(p_w, e_wh, ri_mohm|None)], im Lauf zwischengespeichert. Ri fortlaufend = Median
   der letzten (höchstens drei) Schätzungen bis zu diesem Punkt.
   computed values per point, cached in the run; running Ri = median of the last (up to three) estimates so far."""
   if lauf.get("_berechnet") is not None:
      return lauf["_berechnet"]
   p = lauf["punkte"]
   ri = ri_schaetzungen(p)
   erg, e, k, letzte = [], 0.0, 0, []
   for n, (t, u, i, c, temp) in enumerate(p):
      if n:
         q = p[n - 1]
         if t > q[0]:
            e += (q[1] * abs(q[2]) + u * abs(i)) / 2.0 * (t - q[0]) / 3600.0
      while k < len(ri) and ri[k][0] <= t:
         letzte = (letzte + [ri[k][1]])[-3:]
         k += 1
      r = sorted(letzte)[len(letzte) // 2] * 1000.0 if letzte else None
      erg.append((u * i, e, r))
   lauf["_berechnet"] = erg
   return erg


def reihe(lauf, x="zeit", y="u", je_zelle=False):
   """[(x, y)] eines Laufs für die Darstellung; Punkte ohne Wert (Temperatur, Ri vor der ersten Schätzung) fehlen.
   y: u, i, c, t oder berechnet p, e, ri. / [(x, y)] of a run for display; points without value are left out."""
   erg = []
   z = lauf.get("zellen") or 1
   ber = berechnet(lauf) if y in ("p", "e", "ri") else None
   for n, (t, u, i, c, temp) in enumerate(lauf["punkte"]):
      xv = t / 60.0 if x == "zeit" else c
      if ber is not None:
         yv = ber[n][("p", "e", "ri").index(y)]
      else:
         yv = {"u": u / z if je_zelle else u, "i": i, "c": c, "t": temp}[y]
      if yv is not None:
         erg.append((xv, yv))
   return erg


def _bei(punkte, x, art):
   """Punkt (linear interpoliert) an der Stelle x (Minuten bzw. mAh). / point interpolated at x."""
   def xw(p):
      return p[0] / 60.0 if art == "zeit" else p[3]
   if not punkte:
      return None
   if x <= xw(punkte[0]):
      return punkte[0]
   for a, b in zip(punkte, punkte[1:]):
      if xw(a) <= x <= xw(b):
         d = xw(b) - xw(a)
         f = (x - xw(a)) / d if d else 0.0
         return tuple((pa + (pb - pa) * f) if (pa is not None and pb is not None) else (pa if pb is None else pb)
                      for pa, pb in zip(a, b))
   return punkte[-1]


def zweipunkt(lauf, x1, x2, art="zeit"):
   """Zweipunktmessung zwischen zwei Cursorn: dict(t1, t2, dt_s, u1, u2, du, i1, i2, di, dc_mah, e_wh, p_mittel_w).
   Energie und mittlere Leistung aus U·|I| zwischen den Marken (trapezförmig).
   two-point measurement between two cursors; energy and mean power from U·|I| between the marks."""
   if x2 < x1:
      x1, x2 = x2, x1
   p = lauf["punkte"]
   a, b = _bei(p, x1, art), _bei(p, x2, art)
   if a is None or b is None:
      return None
   e = 0.0
   innen = [q for q in p if a[0] <= q[0] <= b[0]]
   folge = [a] + innen + [b]
   for q, r in zip(folge, folge[1:]):
      if r[0] > q[0]:
         e += (q[1] * abs(q[2]) + r[1] * abs(r[2])) / 2.0 * (r[0] - q[0]) / 3600.0
   dt = b[0] - a[0]
   return dict(t1=a[0], t2=b[0], dt_s=dt, u1=a[1], u2=b[1], du=b[1] - a[1], i1=a[2], i2=b[2], di=b[2] - a[2],
               dc_mah=b[3] - a[3], e_wh=e, p_mittel_w=(e * 3600.0 / dt) if dt > 0 else None,
               temp1=a[4], temp2=b[4])


def statistik(lauf, grenzen=None):
   """Statistik je Lauf mit Grenzwerten: dict(dauer_s, u_min, u_max, u_mittel, i_max, i_mittel, c_mah, lade_mah,
   entl_mah, e_wh, t_max, verletzungen=[text]). grenzen: dict(u_max, u_min, i_max, t_max, dauer_max_h) – leer/None
   = keine Prüfung. / statistics per run with limits."""
   p = lauf["punkte"]
   g = grenzen or {}
   if not p:
      return None
   us = [q[1] for q in p]
   is_ = [abs(q[2]) for q in p]
   ts = [q[4] for q in p if q[4] is not None]
   lade = entl = e = 0.0
   for q, r in zip(p, p[1:]):
      dt = r[0] - q[0]
      if dt <= 0:
         continue
      dq = (abs(q[2]) + abs(r[2])) / 2.0 * dt / 3.6
      if r[2] >= 0:
         lade += dq
      else:
         entl += dq
      e += (q[1] * abs(q[2]) + r[1] * abs(r[2])) / 2.0 * dt / 3600.0
   dauer = p[-1][0] - p[0][0]
   # zeitgewichtete Mittel / time-weighted means
   def mittel(werte):
      # DE: Trapezmittel über die Zeit; mit weniger als zwei Punkten das einfache Mittel.
      # EN: trapezoidal mean over time; with fewer than two points the plain mean.
      if len(p) < 2 or dauer <= 0:
         return sum(werte) / len(werte)
      s = sum((werte[k] + werte[k + 1]) / 2.0 * (p[k + 1][0] - p[k][0]) for k in range(len(p) - 1))
      return s / dauer
   # Mac-App 0.8.9: Ri-Schätzung (Median aller Sprünge) und höchste Leistung / Ri estimate (median) and peak power
   ri = sorted(r for _t, r in ri_schaetzungen(p))
   # Mac-App 0.9.1: U max/min nur aus Punkten unter Last (ohne Leerlauf-/Abklemmspitzen bei Strom ≈ 0)
   # Mac app 0.9.1: U max/min from load points only (without no-load/disconnect spikes at ≈ 0 A)
   from . import kurvenachse as KA
   kw = KA.kennwerte(us, [q[2] for q in p])
   erg = dict(dauer_s=dauer, u_min=kw["umin"], u_max=kw["umax"], u_mittel=mittel(us), i_max=max(is_), i_mittel=mittel(is_),
              c_mah=p[-1][3], lade_mah=lade, entl_mah=entl, e_wh=e, t_max=max(ts) if ts else None,
              ri_mohm=(ri[len(ri) // 2] * 1000.0) if ri else None, ri_anzahl=len(ri),
              p_max_w=max(abs(q[1] * q[2]) for q in p), verletzungen=[])
   v = erg["verletzungen"]

   def zahl(k):
      # DE: Grenzwert als Zahl; leer oder 0 heißt „keine Grenze“. / EN: limit as a number; empty or 0 means no limit.
      try:
         return float(g[k]) if g.get(k) not in (None, "", 0, 0.0) else None
      except (TypeError, ValueError):
         return None
   if zahl("u_max") is not None and erg["u_max"] > zahl("u_max"):
      v.append(T.KText("c_auswertung.u_ueber") % (erg["u_max"], zahl("u_max")))
   if zahl("u_min") is not None and erg["u_min"] < zahl("u_min"):
      v.append(T.KText("c_auswertung.u_unter") % (erg["u_min"], zahl("u_min")))
   if zahl("i_max") is not None and erg["i_max"] > zahl("i_max"):
      v.append(T.KText("c_auswertung.i_ueber") % (erg["i_max"], zahl("i_max")))
   if zahl("t_max") is not None and erg["t_max"] is not None and erg["t_max"] > zahl("t_max"):
      v.append(T.KText("c_auswertung.t_ueber") % (erg["t_max"], zahl("t_max")))
   if zahl("dauer_max_h") is not None and dauer > zahl("dauer_max_h") * 3600:
      v.append(T.KText("c_auswertung.dauer_ueber") % (dauer / 3600.0, zahl("dauer_max_h")))
   return erg


def csv_text(lauf, dezimal=",", trenner=";", mit_berechnet=False):
   """Lauf als CSV (Zeit s; Spannung V; Strom A mit Vorzeichen; Ladung mAh; Temperatur °C). Ab Werk deutsches
   Zahlformat (Komma, Semikolon) für Tabellenprogramme. Mac-App 0.8.9: mit_berechnet hängt Leistung W, Energie Wh und
   Ri-Schätzwert mΩ an. / run as CSV, German number format by default; optionally with the computed columns."""
   def f(x, n):
      # DE: Zahl mit n Nachkommastellen und gewähltem Dezimalzeichen, leer für None.
      # EN: number with n decimals and the chosen decimal mark, empty for None.
      if x is None:
         return ""
      t = ("%." + str(n) + "f") % x
      return t.replace(".", dezimal) if dezimal != "." else t
   kopf = ["zeit_s", "spannung_v", "strom_a", "ladung_mah", "temperatur_c"]
   if mit_berechnet:
      kopf += ["leistung_w", "energie_wh", "ri_mohm"]
      ber = berechnet(lauf)
   z = [trenner.join(kopf)]
   for n, (t, u, i, c, temp) in enumerate(lauf["punkte"]):
      felder = [str(t), f(u, 3), f(i, 3), f(c, 1), f(temp, 1)]
      if mit_berechnet:
         pw, ew, ri = ber[n]
         felder += [f(pw, 3), f(ew, 4), f(ri, 1)]
      z.append(trenner.join(felder))
   return "\n".join(z) + "\n"


# --------------------------------------------------------------------------- Trend / trend
def ausreisser(werte, grenze=3.5):
   """Indizes der Ausreißer nach dem robusten z-Wert (Median/MAD). / outlier indices by the robust z score."""
   if len(werte) < 4:
      return set()
   s = sorted(werte)
   n = len(s)
   med = (s[n // 2] + s[(n - 1) // 2]) / 2.0
   abw = sorted(abs(w - med) for w in werte)
   mad = (abw[n // 2] + abw[(n - 1) // 2]) / 2.0
   if mad <= 0:
      return set()
   return {k for k, w in enumerate(werte) if 0.6745 * abs(w - med) / mad > grenze}


def trend(kap, cnenn=None, schwelle_prozent=80.0, ohne_ausreisser=True):
   """Lineare Trendlinie des Kapazitätsverlaufs: kap = [(datetime, Ah, …)]. Liefert dict(steigung_ah_jahr,
   achse_ah (Wert heute), r2, ausreisser=[Index], prognose (Datum, an dem die Schwelle in % der Nennkapazität
   erreicht wird, oder None), schwelle_ah, punkte_genutzt) oder None bei weniger als 3 Punkten.
   linear trend of the capacity history; forecast date for the threshold in % of the rated capacity."""
   pkt = [(t, float(ah)) for t, ah, *_ in kap if t is not None and ah]
   if len(pkt) < 3:
      return None
   weg = ausreisser([a for _t, a in pkt]) if ohne_ausreisser else set()
   nutz = [p for k, p in enumerate(pkt) if k not in weg]
   if len(nutz) < 3:
      nutz = pkt; weg = set()
   t0 = nutz[0][0]
   xs = [(t - t0).total_seconds() / 86400.0 / 365.25 for t, _a in nutz]
   ys = [a for _t, a in nutz]
   n = len(xs)
   mx, my = sum(xs) / n, sum(ys) / n
   sxx = sum((x - mx) ** 2 for x in xs)
   if sxx <= 0:
      return None
   b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
   a = my - b * mx
   syy = sum((y - my) ** 2 for y in ys)
   r2 = 1.0 - sum((y - (a + b * x)) ** 2 for x, y in zip(xs, ys)) / syy if syy > 0 else 1.0
   heute = datetime.datetime.now()
   x_heute = (heute - t0).total_seconds() / 86400.0 / 365.25
   erg = dict(steigung_ah_jahr=b, achse_ah=a + b * x_heute, r2=r2, ausreisser=sorted(weg), prognose=None,
              schwelle_ah=None, punkte_genutzt=n, t0=t0, a=a, b=b)
   if cnenn:
      s = float(cnenn) * float(schwelle_prozent) / 100.0
      erg["schwelle_ah"] = s
      if b < 0:
         x_s = (s - a) / b
         try:
            erg["prognose"] = t0 + datetime.timedelta(days=x_s * 365.25)
         except OverflowError:
            erg["prognose"] = None
   return erg


def trend_wert(tr, t):
   """Wert der Trendlinie zum Zeitpunkt t. / value of the trend line at time t."""
   x = (t - tr["t0"]).total_seconds() / 86400.0 / 365.25
   return tr["a"] + tr["b"] * x


# --------------------------------------------------------------------------- Vorlagen / presets
def _datei():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "auswertung_vorlagen.json")


def vorlagen():
   """{name: cfg} der gespeicherten Darstellungsvorlagen. / {name: cfg} of the saved view presets."""
   with _LOCK:
      try:
         with open(_datei(), encoding="utf-8") as f:
            d = json.load(f)
         return {k: dict(STANDARD_VORLAGE, **v) for k, v in d.items() if isinstance(v, dict)}
      except (OSError, ValueError):
         return {}


def vorlage_speichern(name, cfg):
   """Vorlage unter einem Namen speichern (nur bekannte Schlüssel). / saves a preset under a name (known keys only)."""
   name = str(name or "").strip()[:60]
   if not name:
      raise ValueError(T.KText("c_auswertung.name_fehlt"))
   with _LOCK:      # Mac-App 0.9.2: Lesen + Schreiben zusammen / read + write together
      d = vorlagen()
      d[name] = {k: cfg.get(k, v) for k, v in STANDARD_VORLAGE.items()}
      _schreiben(d)


def vorlage_loeschen(name):
   """Vorlage löschen (unbekannte Namen werden still übergangen). / deletes a preset (unknown names are ignored)."""
   with _LOCK:      # Mac-App 0.9.2: Lesen + Schreiben zusammen / read + write together
      d = vorlagen()
      d.pop(name, None)
      _schreiben(d)


def _schreiben(d):
   """Vorlagendatei sicher schreiben (erst .neu, dann umbenennen). / writes the preset file safely (.neu, then rename)."""
   p = _datei()
   os.makedirs(os.path.dirname(p), exist_ok=True)
   with _LOCK:
      with open(p + ".neu", "w", encoding="utf-8") as f:
         json.dump(d, f, ensure_ascii=False, indent=1)
      os.replace(p + ".neu", p)


def zahl(x, n=2):
   """Zahl mit n Nachkommastellen, „–“ für None oder NaN. / number with n decimals, "–" for None or NaN."""
   if x is None or (isinstance(x, float) and math.isnan(x)):
      return "–"
   return ("%." + str(n) + "f") % x


def zahl_de(x, n=2):
   return zahl(x, n).replace(".", ",")
