# -*- coding: utf-8 -*-
# Mac-App 0.9.1: Spannungsachse und Kennwerte (Umax/Umin) einer Vorgangskurve ohne Leerlauf-/Abklemmspitzen.
# Mac app 0.9.1: voltage axis and key values (Umax/Umin) of a process curve without no-load/disconnect spikes.
#
# Hintergrund (Handytest 0.9.0, Akku 53): Am Ende (bzw. Anfang) eines Vorgangs meldet das Ladegerät bei Strom ≈ 0
# die Leerlaufspannung des Ausgangs (z. B. 17,9 V), obwohl die eigentliche Kurve bei ~1,4 V liegt. Solche Punkte
# dürfen weder die Achse skalieren noch als Umax gelten. Darum:
#   • Leerlauf = |I| unter max(1 mA, 0,5 % des Bezugsstroms); Bezugsstrom = Nennstrom (Lade-/Entladestrom aus dem
#     Kopf) bzw. ersatzweise der größte Strom der Kurve.
#   • Umax/Umin nur aus Lastpunkten (|I| ≥ Schwelle); gibt es keine, alle Punkte (dann ist es eine reine
#     Spannungsmessung). Ab 0.9.2 ohne Spitzen über der oberen Achsgrenze (99. Perzentil + 30 % der Spanne).
#   • Achse robust: 1.–99. Perzentil der Lastpunkte; echte Lastwerte knapp außerhalb (bis 30 % der Spanne) werden
#     noch einbezogen, damit z. B. die Ladespitze sichtbar bleibt; dazu 8 % Rand, mindestens 0,1 V Spanne.
#   • Rohdaten bleiben unverändert – nur Anzeige, Skalierung und Kennwerte.
# Dieselbe Rechnung steht in der Android-App (kern/KurvenAchse.java) und im Webseiten-Skript (Achse aus der API).
#
# background (phone test 0.9.0, battery 53): at the end (or start) of a process the charger reports the no-load
# output voltage (e.g. 17.9 V) at ≈ 0 A although the real curve is ~1.4 V. Such points must neither scale the axis
# nor count as Umax. No-load = |I| below max(1 mA, 0.5 % of the reference current); Umax/Umin from load points only;
# robust axis from the 1st–99th percentile of the load points. Raw data stay unchanged. The same calculation lives
# in the Android app (kern/KurvenAchse.java); the web page uses the axis from the API.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os
import threading
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue

LEERLAUF_A = 0.001          # 1 mA – darunter gilt jeder Punkt als stromlos / below this every point is no-load
LEERLAUF_ANTEIL = 0.005     # 0,5 % des Bezugsstroms / 0.5 % of the reference current
PERZENTIL_UNTEN = 1.0
PERZENTIL_OBEN = 99.0
AUSREISSER_SPANNE = 0.30    # echte Lastwerte bis 30 % der Perzentil-Spanne außerhalb noch zeigen / still show
RAND = 0.08                 # 8 % Rand oben und unten / 8 % margin
MINDEST_SPANNE = 0.1        # V


def schwelle(stroeme, inenn=None):
   """Leerlaufschwelle in A: max(1 mA, 0,5 % des Bezugsstroms). / no-load threshold in A."""
   bezug = 0.0
   try:
      bezug = float(inenn or 0)
   except (TypeError, ValueError):
      bezug = 0.0
   if bezug <= 0:
      bezug = max((abs(i) for i in stroeme), default=0.0)
   return max(LEERLAUF_A, LEERLAUF_ANTEIL * bezug)


def lastmaske(stroeme, inenn=None):
   """Je Punkt True = unter Last (|I| ≥ Schwelle). / per point True = under load (|I| ≥ the threshold)."""
   stroeme = list(stroeme)
   s = schwelle(stroeme, inenn)
   return [abs(i) >= s for i in stroeme]


def _perzentil(sortiert, p):
   """Lineares Perzentil (wie numpy „linear“) einer sortierten Liste. / linear percentile of a sorted list."""
   if not sortiert:
      return None
   if len(sortiert) == 1:
      return sortiert[0]
   k = (len(sortiert) - 1) * p / 100.0
   f = int(k)
   c = min(f + 1, len(sortiert) - 1)
   return sortiert[f] + (sortiert[c] - sortiert[f]) * (k - f)


def kennwerte(spannungen, stroeme, inenn=None):
   """dict(umax, umin, n_last, n_leerlauf) aus den Lastpunkten; ohne Lastpunkte aus allen Punkten (n_last=0).
   None ohne Punkte. / Umax/Umin from the load points (all points if there are none)."""
   us = list(spannungen)
   if not us:
      return None
   m = lastmaske(stroeme, inenn)
   last = [u for u, ok in zip(us, m) if ok]
   basis = last or us
   # Mac-App 0.9.2: zusätzlich Spitzen NACH OBEN unter Last ausschließen – mit derselben oberen Grenze wie die Achse
   #   (99. Perzentil + 30 % der Spanne). Fall Akku 53, Vorgang 12: 17,9 V bei 3 mA zählte als Lastpunkt (Schwelle
   #   1,5 mA). Nach unten nicht: der erste Entladepunkt (z. B. 0,67 V) ist echt und bleibt Umin.
   # 0.9.2: also exclude UPWARD spikes under load – with the same upper limit as the axis (99th percentile + 30 % of
   #   the span). Case battery 53, process 12: 17.9 V at 3 mA counted as a load point. Not downward: the first
   #   discharge point (e.g. 0.67 V) is real and stays Umin.
   if len(basis) >= 3:
      s = sorted(basis)
      lo, hi = _perzentil(s, PERZENTIL_UNTEN), _perzentil(s, PERZENTIL_OBEN)
      spanne = max(hi - lo, MINDEST_SPANNE)
      innen = [u for u in basis if u <= hi + AUSREISSER_SPANNE * spanne]
      basis = innen or basis
   return dict(umax=max(basis), umin=min(basis), n_last=len(last), n_leerlauf=len(us) - len(last))


def bereich(spannungen, stroeme=None, inenn=None, rand=RAND, mindest=MINDEST_SPANNE):
   """Robuster Achsbereich (lo, hi) in V aus den Lastpunkten, mit Rand. None ohne Punkte.
   robust axis range (lo, hi) in V from the load points, with margin."""
   us = list(spannungen)
   if not us:
      return None
   if stroeme is not None:
      m = lastmaske(stroeme, inenn)
      last = [u for u, ok in zip(us, m) if ok]
      us = last or us
   s = sorted(us)
   lo, hi = _perzentil(s, PERZENTIL_UNTEN), _perzentil(s, PERZENTIL_OBEN)
   spanne = max(hi - lo, mindest)
   # echte Lastwerte knapp außerhalb der Perzentile noch zeigen (Ladespitze), weit entfernte abschneiden
   # still show real load values just outside the percentiles (charge peak), clip far ones
   if s[0] >= lo - AUSREISSER_SPANNE * spanne:
      lo = s[0]
   if s[-1] <= hi + AUSREISSER_SPANNE * spanne:
      hi = s[-1]
   if hi - lo < mindest:
      mitte = (hi + lo) / 2.0
      lo, hi = mitte - mindest / 2.0, mitte + mindest / 2.0
   r = (hi - lo) * rand
   return (lo - r, hi + r)


def achse(punkte, inenn=None):
   """Für Kurven [[s, V, A], …] (A mit Vorzeichen erlaubt): dict(u_min, u_max = Achsbereich, umax, umin =
   Kennwerte unter Last, i_min, i_max = Stromachse inkl. 0, n_last, n_leerlauf). None ohne Punkte.
   for curves [[s, V, A], …]: axis range, key values under load and current axis (including 0)."""
   if not punkte:
      return None
   us = [p[1] for p in punkte]
   is_ = [p[2] if len(p) > 2 else 0.0 for p in punkte]
   b = bereich(us, is_, inenn)
   k = kennwerte(us, is_, inenn)
   i0, i1 = min([0.0] + is_), max([0.0] + is_)
   if i1 - i0 < 0.01:
      i1 += 0.01
   return dict(u_min=round(b[0], 4), u_max=round(b[1], 4), umax=round(k["umax"], 3), umin=round(k["umin"], 3),
               i_min=round(i0, 4), i_max=round(i1, 4), n_last=k["n_last"], n_leerlauf=k["n_leerlauf"])


# ----------------------------------------------------------------------------------------------- Meßdatei
_CACHE = {}
_LOCK = threading.Lock()


def teilung(lo, hi, ziel=5):
   """Mac-App 0.9.3 (sechster Windows-Test): „runde“ Achsteilung für eine Zahlenachse (Minuten, mAh): (von, bis,
   Anzahl Teilstriche, Nachkommastellen). Die Grenzen werden auf ein Vielfaches der Schrittweite erweitert und die
   Nachkommastellen passen zur Schrittweite – so gibt es keine doppelten Beschriftungen mehr (vorher bei kurzen Läufen
   „0, 0, 1, 1, 1“ Minuten, weil feste fünf Striche mit „%.0f“ beschriftet wurden).
   0.9.3 (sixth Windows test): "nice" axis division for a numeric axis: (from, to, number of ticks, decimals). The
   limits are widened to a multiple of the step and the decimals match the step – so no duplicate labels any more
   (before, short runs showed "0, 0, 1, 1, 1" minutes because five fixed ticks were labelled with "%.0f")."""
   import math
   lo, hi = float(lo), float(hi)
   if not (hi > lo):
      hi = lo + 1.0
   roh = (hi - lo) / max(1, ziel - 1)
   e = math.floor(math.log10(roh))
   f = roh / 10 ** e
   schoen = next(n for n in (1.0, 2.0, 2.5, 5.0, 10.0) if n >= f - 1e-9)
   schritt = schoen * 10 ** e
   von = math.floor(lo / schritt + 1e-9) * schritt
   bis = math.ceil(hi / schritt - 1e-9) * schritt
   anzahl = max(2, int(round((bis - von) / schritt)) + 1)
   stellen = max(0, -int(math.floor(math.log10(schritt) + 1e-9)))
   if schoen == 2.5 and schritt < 10:
      stellen += 1
   return round(von, stellen + 3), round(bis, stellen + 3), anzahl, stellen


def _kopfstrom(zeile):
   """Nennstrom aus einer Kopfzeile („Ladestrom: 1.0“) oder None. / nominal current from a header line or None."""
   for wort in (T.kennung("Ladestrom:"), T.kennung("Entladestrom:")):
      if wort in zeile:
         try:
            return float(zeile.split(wort, 1)[1].split()[0])
         except (ValueError, IndexError):
            return None
   return None


def kennwerte_datei(pfad):
   """Umax/Umin unter Last aus einer Meßdatei (.amw: „Zeit U I“ je Zeile, Kopf mit #), zwischengespeichert nach
   Pfad, Größe und Änderungszeit. dict wie kennwerte() oder None. / key values from a measurement file, cached."""
   try:
      st = os.stat(pfad)
   except (OSError, TypeError):
      return None
   schl = (pfad, st.st_size, st.st_mtime)
   with _LOCK:
      if schl in _CACHE:
         return _CACHE[schl]
   us, is_, inenn = [], [], 0.0
   try:
      with open(pfad, encoding="utf-8", errors="replace") as f:
         for z in f:
            if z.startswith("#"):
               w = _kopfstrom(z)
               if w:
                  inenn = max(inenn, w)
               continue
            t = z.split()
            if len(t) < 3:
               continue
            try:
               u, i = float(t[1]), float(t[2])
            except ValueError:
               continue
            us.append(u); is_.append(i)
   except OSError:
      return None
   erg = kennwerte(us, is_, inenn or None)
   with _LOCK:
      if len(_CACHE) > 2000:
         _CACHE.clear()
      _CACHE[schl] = erg
   return erg
