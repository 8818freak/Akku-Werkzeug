# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2): Restlaufzeit je Kanal schätzen.
#
# Aufbau:
#   - reine Funktionen (ohne Qt, ohne Datenbank, leicht testbar):
#       ladefaktor, soc_aus_spannung, soc_aus_historie, kalibrierung, schaetzen,
#       dauer_text, zeit_text, Glaetter
#   - Anbindung an Kanal/Datenbank: lage_aus_kanal, kalibrierung_fuer_akku, fuer_kanal
#
# Modell:
#   Jedes Geräteprogramm ist eine Folge von Schritten: E (entladen), L (laden),
#   P (Auffrischen: Prüfung + Stromimpulse).  Für den laufenden Schritt rechnen wir
#   mit den Live-Werten (entnommene/eingeladene Ah, Strom, Spannung), für die
#   folgenden Schritte mit der erwarteten Kapazität C_erw.  Alles in drei Fassungen:
#   kurz (lo), typisch (typ), lang (hi) – daraus werden Spannen.
#
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import math
import statistics

from . import texte as T

# Programme (wie alccore)
P_LADEN, P_ENTLADEN, P_ENTL_LADEN, P_TEST, P_ZYKLISCH, P_AUFFRISCHEN = 0, 1, 2, 3, 4, 5
P_WARTUNG, P_FORMIEREN = 7, 8          # Mac-App 3.2.1: ALC 8xxx
FOLGE = {P_LADEN: "L", P_ENTLADEN: "E", P_ENTL_LADEN: "EL", P_TEST: "LEL", P_AUFFRISCHEN: "PELEL",
         P_WARTUNG: "LW"}
# Mac-App 0.9.3.1: Namen aus dem Katalog (deutsch wie bisher, Anzeige über _tr) / names from the catalogue (German)
NAME = {P_LADEN: T.t("c_restzeit.p_laden", "de"), P_ENTLADEN: T.t("c_restzeit.p_entladen", "de"), P_ENTL_LADEN: T.t("c_restzeit.p_entl_laden", "de"), P_TEST: T.t("vm093e.prog_test", "de"),
        P_ZYKLISCH: T.t("c_restzeit.p_zyklisch", "de"), P_AUFFRISCHEN: T.t("c_restzeit.p_auffrischen", "de"), P_WARTUNG: T.t("c_restzeit.p_wartung", "de"), P_FORMIEREN: T.t("c_restzeit.p_formieren", "de")}
# Schritte: E entladen, L laden, P Impulse, F Formierladung (Formierstrom, Faktor 1,6),
# S auf Lagerspannung bringen (Lithium/NiZn, Wartung FW 2.08), W Wartung/Erhaltung (offen bis zur Entnahme)
SCHRITTNAME = {"E": T.t("c_restzeit.p_entladen", "de"), "L": T.t("c_restzeit.p_laden", "de"), "P": T.t("vm093e.rz_impulse", "de"), "F": T.t("vm093e.rz_formierladung", "de"),
               "S": T.t("c_restzeit.s_lagerspannung", "de"), "W": T.t("vm093e.rz_wartung_entnahme", "de")}
SOC_NACH = {"E": 0.0, "L": 1.0, "P": 0.5, "F": 1.0, "S": 0.5, "W": 1.0}
FORMIER_FAKTOR = 1.6          # Formierladung: 160 % der Kapazität mit kleinem Strom (übliche Regel C/10 · 16 h)

# Mac-App 3.2.1: Kennwerte je Zellchemie (Entladeschluß, Knie, Konstantspannung, CC-Anteil, Abschaltstrom, Ladefaktor)
# per chemistry: end-of-discharge, knee, constant voltage, CC share, cut-off current share, charge factor
CHEMIE = {
   "nimh":    dict(fam="nickel", ende=1.00, knie=1.12),
   "lsd":     dict(fam="nickel", ende=1.00, knie=1.12),
   "nicd":    dict(fam="nickel", ende=1.00, knie=1.12),
   "blei":    dict(fam="cccv", ende=1.75, knie=1.90, u_cv=2.30, cc=0.85, i_ende=0.10, f=1.10),
   "liion":   dict(fam="cccv", ende=3.00, knie=3.40, u_cv=4.08, cc=0.85, i_ende=0.10, f=1.02),
   "lipo":    dict(fam="cccv", ende=3.10, knie=3.50, u_cv=4.18, cc=0.85, i_ende=0.10, f=1.02),
   "li435":   dict(fam="cccv", ende=3.10, knie=3.50, u_cv=4.32, cc=0.85, i_ende=0.10, f=1.02),
   "lifepo4": dict(fam="cccv", ende=2.30, knie=2.90, u_cv=3.62, cc=0.85, i_ende=0.10, f=1.02),
   "nizn":    dict(fam="cccv", ende=1.40, knie=1.55, u_cv=1.88, cc=0.80, i_ende=0.10, f=1.10),
}


def _p(chemie):
   return CHEMIE.get(chemie, CHEMIE["nimh"])

ZYKLEN = (2, 3, 5)            # Zyklisch: kurz / typisch / lang
# Mac-App 0.9.3 (vierter Windows-Test): in den ersten ANLAUF_S Sekunden eines Schritts (bzw. des Laufs, solange die
# Richtung noch nicht feststeht) keine Zahl – vorher erschien kurz „noch etwa 1:18 h“ vor „wird ermittelt“
# 0.9.3 (fourth Windows test): no number during the first ANLAUF_S seconds of a step (or of the run while the
# direction is not known yet) – before, "about 1:18 h left" appeared briefly before "being determined"
ANLAUF_S = 30
ZYKLUS_SCHWELLE = 0.025       # Kapazitätsgewinn darunter → Gerät hört auf (wie im Gerät: „keine Steigerung“)
U_ENDE = {"nickel": 1.00, "blei": 1.75}        # Entladeschluß je Zelle
U_KNIE = {"nickel": 1.12, "blei": 1.90}        # ab hier fällt die Spannung steil
BLEI_U_CV = 2.30              # ab hier (je Zelle) Konstantspannungsphase
BLEI_CC_ANTEIL = 0.85         # Anteil der Ladung in der Konstantstromphase
BLEI_I_ENDE = 0.10            # Ladeende bei Strom < 10 % des Ladestroms (Annahme)
SCHRITT_PAUSE = 60            # Sekunden zwischen zwei Schritten (Umschalten), ohne Verlauf
PFLEGE_PAUSE = 120            # Sekunden zwischen zwei Pflege-Programmen (Programmieren + Start)
IMPULS_DAUER = (60, 300, 900)  # Auffrischen: Prüfung + Impulse
CHEMIE_NAME = {"nimh": "NiMH", "lsd": T.t("c_restzeit.c_lsd", "de"), "nicd": "NiCd", "blei": T.t("c_restzeit.c_blei", "de"), "liion": T.t("vm093e.rz_li41", "de"),
               "lipo": T.t("vm093e.rz_li42", "de"), "li435": T.t("vm093e.rz_li435", "de"), "lifepo4": "LiFePO4", "nizn": "NiZn"}
SELBSTENTLADUNG = {"nimh": 0.008, "lsd": 0.001, "nicd": 0.005, "blei": 0.0012}   # Anteil je Tag


# =============================================================== Hilfen
def chemie_art(akkutyp, chemie_text="", lsd=False):
   """'nimh' / 'lsd' / 'nicd' / 'blei' / 'liion' / 'lipo' / 'li435' / 'lifepo4' / 'nizn' aus Gerätetyp
   (alccore AKKU_TYP_*) und Zellchemie der Datenbank."""
   t = (chemie_text or "").lower()
   # Mac-App 3.2.1: Typen der ALC-8xxx-Familie / types of the ALC 8xxx family
   neu = {2: "nicd", 3: "nimh", 4: "liion", 5: "lipo", 6: "lifepo4", 7: "li435", 8: "nizn", 9: "blei"}
   if akkutyp in (4, 5, 6, 7, 8, 9):
      return neu[akkutyp]
   if akkutyp == 1 or "blei" in t or "pb" in t or "agm" in t:
      return "blei"
   if akkutyp == 2:
      return "nicd"
   if "nicd" in t:
      return "nicd"
   if lsd or "lsd" in t:
      return "lsd"
   return "nimh"


def _familie(chemie):
   """'nickel' (−ΔU-Ladeende) oder 'cccv' (Konstantstrom/Konstantspannung: Blei, Lithium, NiZn)."""
   return _p(chemie)["fam"]


def ladefaktor(chemie, c_rate):
   """Typischer Ladefaktor (eingeladene / entnehmbare Ah) nach Chemie und C-Rate.
   NiMH bei kleinen Strömen 1,3–1,4, bei 1 C weniger; NiCd 1,2–1,4; Blei ~1,1.
   Typical charge factor (charged / usable Ah) by chemistry and C rate; CC/CV chemistries use a fixed value,
   nickel chemistries go linearly from 0.2 C (high) to 1 C (low)."""
   if _familie(chemie) == "cccv":
      return _p(chemie)["f"]
   r = max(0.05, min(c_rate or 0.3, 2.0))
   # Mac-App 0.9.2: beide Zweige waren gleich. NiCd laut obiger Spanne 1,2–1,4 → bei 1 C 1,20 statt 1,15 (der
   # größere Faktor gibt die längere, also vorsichtigere Restzeit-Schätzung; nur Anzeige). NiMH/LSD unverändert.
   # Mac app 0.9.2: both branches were equal. NiCd per the range above 1.2–1.4 → 1.20 at 1 C instead of 1.15 (the
   # larger factor gives the longer, i.e. more cautious remaining-time estimate; display only). NiMH/LSD unchanged.
   hoch, tief = (1.40, 1.15) if chemie in ("nimh", "lsd") else (1.40, 1.20)
   # zwischen 0,2 C (hoch) und 1 C (tief) linear
   if r <= 0.2:
      return hoch
   if r >= 1.0:
      return tief
   return hoch + (tief - hoch) * (r - 0.2) / 0.8


def soc_aus_spannung(u_zelle):
   """Grobe Ladezustands-Spanne (Anteil 0..1) aus der Zellspannung kurz nach Ladebeginn (NiCd/NiMH).
   Rough state-of-charge range (0..1) from the cell voltage shortly after the charge starts (NiCd/NiMH)."""
   if not u_zelle or u_zelle < 0.5:
      return None
   if u_zelle < 1.28:
      return (0.0, 0.1, 0.25)
   if u_zelle < 1.36:
      return (0.1, 0.35, 0.6)
   if u_zelle < 1.42:
      return (0.3, 0.6, 0.85)
   return (0.6, 0.8, 1.0)


def soc_aus_historie(zustand, tage, chemie):
   """Ladezustand aus dem letzten Vorgang ('voll'/'leer' vor `tage` Tagen) oder None; bei „voll“ wird die
   Selbstentladung abgezogen, älter als 90 Tage zählt nicht.
   State of charge from the last run ('voll'/'leer' `tage` days ago) or None; for "full" the self-discharge is
   subtracted, older than 90 days does not count."""
   if zustand is None or tage is None or tage < 0 or tage > 90:
      return None
   if zustand == "leer":
      return (0.0, 0.0, 0.05)
   if zustand == "voll":
      verlust = min(0.6, SELBSTENTLADUNG.get(chemie, 0.008) * tage)
      typ = 1.0 - verlust
      return (max(0.0, typ - 0.4), typ, min(1.0, typ + 0.05))   # evtl. inzwischen benutzt
   return None


# =============================================================== Kalibrierung aus früheren Läufen
def kalibrierung(laeufe, programm=None):
   """Aus früheren Läufen desselben Akkus Korrekturen ableiten.

   laeufe: Liste dict(programm, ok, gesamt_sek, phasen=[dict(art 'L'/'E', ah, sek, i_soll, fertig)])
   Liefert dict(f_lad, k_lad, k_entl, pause, zyklen, n, n_gleich) – fehlende Werte None.
   Derive corrections from earlier runs of the same battery (medians, clamped to plausible limits); returns the
   dict above, missing values are None."""
   f, kl, ke, pausen, zyklen = [], [], [], [], []
   n = n_gleich = 0
   for l in laeufe or ():
      ph = l.get("phasen") or []
      if not ph:
         continue
      n += 1
      if programm and l.get("programm") == programm:
         n_gleich += 1
      for i, p in enumerate(ph):
         if not p.get("fertig") or p.get("ah", 0) < 0.05 or not p.get("i_soll"):
            continue
         modell = p["ah"] / p["i_soll"] * 3600
         if modell <= 0:
            continue
         (kl if p["art"] == "L" else ke).append(p["sek"] / modell)
         if p["art"] == "L" and i > 0 and ph[i - 1]["art"] == "E" and ph[i - 1].get("fertig") and ph[i - 1]["ah"] >= 0.05:
            f.append(p["ah"] / ph[i - 1]["ah"])
      if l.get("ok") and len(ph) > 1 and l.get("gesamt_sek"):
         pausen.append(max(0.0, l["gesamt_sek"] - sum(p["sek"] for p in ph)) / (len(ph) - 1))
      if l.get("ok") and l.get("programm") == "Zyklisch":
         zyklen.append(sum(1 for p in ph if p["art"] == "E"))

   def med(xs, lo, hi):
      return min(hi, max(lo, statistics.median(xs))) if xs else None
   return dict(f_lad=med(f, 1.0, 1.7), k_lad=med(kl, 0.8, 2.0), k_entl=med(ke, 0.8, 1.6),
               pause=med(pausen, 0, 1800), zyklen=(round(statistics.median(zyklen)) if zyklen else None),
               n=n, n_gleich=n_gleich, n_f=len(f))


# =============================================================== Kernschätzung
def _blei_lade_sek(fill_ah, f, ilad, chemie="blei"):
   """CC/CV-Ladung (Blei, Lithium, NiZn): Konstantstrom bis zum CC-Anteil, dann exponentiell abklingender
   Strom bis zum Abschaltstrom. / CC/CV charge: constant current, then exponentially decaying current."""
   p = _p(chemie)
   q = fill_ah * f
   cc = p["cc"] * q / ilad * 3600
   r = p["i_ende"]
   tau = (1 - p["cc"]) * q / ilad / (1 - r) * 3600
   return cc + tau * math.log(1 / r)


def _exp_fit(punkte):
   """Exponentieller Abfall I(t)=I0·e^(−t/τ) aus [(t, I)] – liefert τ (s) oder None.
   Fits an exponential decay to [(t, I)] (linear regression on log I); returns τ in seconds or None."""
   pts = [(t, math.log(i)) for t, i in punkte if i > 0.001]
   if len(pts) < 5:
      return None
   n = len(pts)
   mt = sum(t for t, _ in pts) / n
   ml = sum(l for _, l in pts) / n
   sxx = sum((t - mt) ** 2 for t, _ in pts)
   if sxx <= 0:
      return None
   steig = sum((t - mt) * (l - ml) for t, l in pts) / sxx
   if steig >= -1e-6:
      return None
   return -1 / steig


def _steigung(punkte):
   """Lineare Steigung (V/s) aus [(t, U)], None bei weniger als 4 Punkten.
   Linear slope (V/s) from [(t, U)]; None with fewer than 4 points."""
   n = len(punkte)
   if n < 4:
      return None
   mt = sum(t for t, _ in punkte) / n
   mu = sum(u for _, u in punkte) / n
   sxx = sum((t - mt) ** 2 for t, _ in punkte)
   if sxx <= 0:
      return None
   return sum((t - mt) * (u - mu) for t, u in punkte) / sxx


def _folge(prog, phasen_fertig, aktuell, zyklen_n, chemie=None):
   """Schrittfolge des Programms und Position des laufenden Schritts.
   Liefert (folge als Liste, index des laufenden Schritts).
   Step sequence of the program and the position of the running step; the observed steps are matched against
   the expected sequence, which is extended if more steps occur. Returns (sequence, index)."""
   if prog == P_ZYKLISCH:
      basis = list("EL" * max(zyklen_n, 1))
   elif prog == P_FORMIEREN:
      basis = list("FE" * max(zyklen_n, 1) + "F")
   elif prog == P_WARTUNG and chemie and _familie(chemie) == "cccv" and chemie != "blei":
      basis = list("S")           # Lithium/NiZn (FW 2.08): auf Lagerspannung / to storage voltage
   else:
      basis = list(FOLGE.get(prog, "L"))
   beobachtet = [p["art"] for p in phasen_fertig] + ([aktuell] if aktuell else [])
   pos = -1
   for art in beobachtet:
      j = pos + 1
      while j < len(basis) and not (basis[j] == art or (basis[j] in "PFSW" and art == "L") or (basis[j] == "S" and art == "E")):
         j += 1
      if j >= len(basis):        # mehr Schritte als erwartet (z. B. weitere Zyklen): verlängern
         basis.append(art)
         j = len(basis) - 1
      pos = j
   return basis, max(pos, 0)


def schaetzen(lage, jetzt=None):
   """Restzeit schätzen.  `lage` ist ein dict (siehe lage_aus_kanal), Ergebnis ein dict:
      schritt: Name des laufenden Schritts, s_schritt: (lo, typ, hi) s, s_gesamt: (lo, typ, hi) s,
      obergrenze_schritt / obergrenze_gesamt: nur Obergrenze bekannt, offen_gesamt: nur Untergrenze,
      fertig: (lo, typ, hi) datetime, zeile1/zeile2: Kachel-Text, tooltip, zustand ('laeuft'/'erhaltung'/None)."""
   jetzt = jetzt or datetime.datetime.now()
   L = lage
   if L.get("erhaltung"):
      return dict(zustand="erhaltung", zeile1=_tr(T.t("vm093e.rz_erhaltung", "de")), zeile2="",   # 0.9.3: Sprache / language
                  tooltip=_tr(T.t("vm093e.rz_erhaltung_tip", "de")))
   chemie = L.get("chemie", "nimh")
   fam = _familie(chemie)
   zellen = max(L.get("zellen") or 1, 1)
   prog = L.get("prog", P_LADEN)
   ilad = max(L.get("ilad") or 0.0, 0.01)
   ientl = max(L.get("ientl") or 0.0, 0.01)
   kal = L.get("kalib") or {}
   basis = []        # Begründung für den Tooltip
   annahmen = []

   # --- erwartete Kapazität
   c_mess, c_nenn = L.get("c_gemessen"), L.get("cnenn") or 0.0
   if c_mess:
      c_erw = c_mess
      alt = L.get("c_gemessen_tage")
      c_spanne = (0.85 if (alt or 0) > 180 else 0.92, 1.0, 1.05)
      basis.append(T.t("vm093e.rz_kap_gemessen", "de") % (_z(c_mess, 2), (T.t("vm093e.rz_vor_tagen", "de") % alt) if alt is not None else ""))
   elif c_nenn:
      faktor = L.get("gesundheit_faktor") or 1.0
      c_erw = c_nenn * faktor
      c_spanne = (0.7, 1.0, 1.05)
      basis.append(T.t("vm093e.rz_kap_nenn", "de") % (
         _z(c_nenn, 2), (T.t("vm093e.rz_gesundheit", "de") % _z(faktor, 2)) if faktor != 1.0 else ""))
   else:
      return dict(zustand=None, zeile1="", zeile2="", tooltip="")
   c_rate = ilad / max(c_erw, 0.05)
   f_typ = ladefaktor(chemie, c_rate)
   if kal.get("f_lad"):
      f = (max(1.0, kal["f_lad"] - 0.08), kal["f_lad"], kal["f_lad"] + 0.08)
      basis.append(T.t("vm093e.rz_ladefaktor_frueher", "de") % (_z(kal["f_lad"], 2), kal.get("n_f", 0), _z(f_typ, 2)))
   else:
      f = (max(1.0, f_typ - 0.15), f_typ, f_typ + 0.1)
      basis.append(T.t("vm093e.rz_ladefaktor_tabelle", "de") % (_z(f_typ, 2), CHEMIE_NAME.get(chemie, chemie), _z(c_rate, 2)))
   k_l = kal.get("k_lad") or 1.0
   k_e = kal.get("k_entl") or 1.0
   pause = kal.get("pause") if kal.get("pause") is not None else (
      L["pause_s"] + 30 if L.get("pause_s") is not None else SCHRITT_PAUSE)     # Gerätepause (8xxx) + Umschalten
   if kal.get("n"):
      basis.append(T.t("vm093e.rz_verlauf", "de") % (
         kal["n"], kal.get("n_gleich", 0), _z(k_l, 2), _z(k_e, 2)))
   # Ladegrenze der App: Laden wird bei 120 % der Nennkapazität abgebrochen (außer Auffrischen)
   lade_grenze = (L.get("cnenn") or 0) * 1.2 if prog != P_AUFFRISCHEN and L.get("cnenn") else None

   # --- Zyklen
   phasen = L.get("phasen") or []
   aktuell = L.get("richtung")          # 'L' / 'E' / None (noch kein Strom)
   caps = [p["ah"] for p in phasen if p["art"] == "E"]
   zyk = list(ZYKLEN)
   if kal.get("zyklen"):
      zyk[1] = max(2, kal["zyklen"])
      zyk[2] = max(zyk[2], zyk[1] + 1)
   zyklus_info = ""
   if prog in (P_ZYKLISCH, P_FORMIEREN):
      j = len(caps) + (1 if aktuell == "E" else 0)      # angefangene Zyklen
      gewinn = (caps[-1] - caps[-2]) / caps[-2] if len(caps) >= 2 and caps[-2] > 0 else None
      if aktuell == "L" and gewinn is not None and gewinn < ZYKLUS_SCHWELLE:
         zyk = [j, j, j]
         zyklus_info = T.t("c_restzeit.letzter_zyklus", "de") % round(100 * gewinn)
      else:
         mindest = j + 1 if (aktuell == "L" and gewinn is not None) else max(j, 2)
         zyk = [max(zyk[0], mindest), max(zyk[1], mindest), max(zyk[2], mindest + 1)]
         zyklus_info = T.t("c_restzeit.zyklus_n", "de") % (max(j, 1), zyk[1])
         annahmen.append(T.t("vm093e.rz_zyklen", "de") % (
                            zyk[1], zyk[0], zyk[2], T.t("vm093e.rz_frueher", "de") if kal.get("zyklen") else "",
                            _z(100 * ZYKLUS_SCHWELLE, 1)))

   # DE: Mac-App 0.9.3 (Windows-Test, Einfach-Seite „noch etwa 58:46 h“ statt 2:20 h): Direkt nach dem Start steigt
   #     der Strom erst an (Emulator und Geräte melden z. B. 0,04 A statt 1,0 A). Dieser Anlaufwert wurde als
   #     Ladestrom genommen. Jetzt: (1) der gemessene Strom zählt höchstens bis zur Hälfte des eingestellten nach
   #     unten – so wird kein Schritt länger als die doppelte Plandauer; (2) solange der laufende Schritt weniger als
   #     drei Meßpunkte hat (und noch kaum Ladung geflossen ist) oder der Strom in den ersten zwei Minuten noch unter
   #     der Hälfte liegt, heißt es
   #     „wird ermittelt“ (ermitteln=True, keine Zahl nach außen).
   # EN: 0.9.3 (Windows test, simple page "58:46 h" instead of 2:20 h): right after the start the current is still
   #     ramping up (e.g. 0.04 A instead of 1.0 A) and was taken as charging current. Now (1) the measured current
   #     counts at least as half the programmed one – no step longer than twice its planned duration; (2) while the
   #     running step has fewer than three readings, or the current is still below half within the first two
   #     minutes, the estimate is "being determined" (ermitteln=True, no number shown).
   verl = L.get("verlauf") or []
   i_prog = ilad if aktuell == "L" else ientl
   c_schritt = (L.get("clad") if aktuell == "L" else L.get("centl")) or 0.0
   ermitteln = bool(aktuell) and fam != "cccv" and (
      (len(verl) < 3 and c_schritt < 0.005)                 # noch fast nichts geflossen / hardly anything yet
      or (len(verl) >= 3 and (L.get("imess") or 0) < 0.5 * i_prog and (verl[-1][0] - verl[0][0]) < 120))
   # Mac-App 0.9.3: Anlaufsperre – Schritt (oder Lauf ohne feste Richtung) jünger als ANLAUF_S Sekunden
   # 0.9.3: start-up hold – step (or run without a known direction) younger than ANLAUF_S seconds
   schritt_s, lauf_s = L.get("schritt_s"), L.get("lauf_s")
   if (aktuell and schritt_s is not None and 0 <= schritt_s < ANLAUF_S) or \
         (not aktuell and lauf_s is not None and 0 <= lauf_s < ANLAUF_S):
      ermitteln = True

   ergebnisse = []
   schrittname = SCHRITTNAME.get(aktuell or "", T.t("knopf.start", "de"))
   ober_schritt = ober_gesamt = offen = False
   schritt_hinweis = ""
   for s, szen in enumerate(("lo", "typ", "hi")):
      folge, pos = _folge(prog, phasen, aktuell, zyk[s], chemie)
      c = c_erw * c_spanne[s]
      ff = f[s]
      # weniger Ah aus dem Akku → kürzer; für Ladung: höherer Faktor → länger
      t_schritt = 0.0
      soc_nach = None                  # Ladezustand nach dem laufenden Schritt (Anteil von c)
      art = aktuell or folge[pos]
      if not aktuell:                   # noch kein Strom geflossen (z. B. wartet): ganzer Ablauf ab Schritt 0
         pos = -1
         soc_nach = None
      elif art == "E":
         centl = L.get("centl") or 0.0
         c_start = None
         if pos > 0 and phasen and phasen[-1]["art"] == "L":
            c_start = c                 # vorher im selben Programm voll geladen
         else:
            soc = L.get("soc_start")
            if soc:
               c_start = c * soc[(0, 1, 2)[s]]
            else:
               ober_schritt = True
               c_start = c if s != 0 else max(centl, 0.0)
         rest = max(0.0, c_start - centl)
         i = max(L.get("imess"), 0.5 * ientl) if (L.get("imess") or 0) > 0.02 else ientl
         t = rest / i * 3600 * k_e
         if rest <= 0.0 and s != 0:
            t = (600, 1200)[s - 1]
            schritt_hinweis = T.t("vm093e.rz_mehr_entnommen", "de")
         # Knie der Entladekurve: Spannung fällt steil Richtung Entladeschluß
         knie = _knie_sek(L.get("verlauf") or [], zellen, chemie)
         if knie is not None:
            t = min(t, knie * (0.6, 1.0, 1.5)[s])
            schritt_hinweis = T.t("vm093e.rz_steil", "de")
         t_schritt = t
         soc_nach = 0.0
         c = max(c, centl)              # mehr entnommen als erwartet → größere Kapazität für die Folgeschritte
      elif art == "L":
         clad = L.get("clad") or 0.0
         if phasen and phasen[-1]["art"] == "E" and phasen[-1]["ah"] >= 0.02:
            fill = phasen[-1]["ah"]          # gerade entnommen: so viel fehlt
         else:
            soc = L.get("soc_start")
            if soc is None and fam == "nickel":
               soc = soc_aus_spannung((L.get("u_ladebeginn") or 0) / zellen)
               if soc:
                  annahmen.append(T.t("vm093e.rz_soc_spannung", "de") % (
                     round(100 * soc[0]), round(100 * soc[2])))
            if soc:
               fill = c * (1 - soc[(2, 1, 0)[s]])
            else:
               ober_schritt = True
               fill = c if s != 0 else 0.0
         i = max(L.get("imess"), 0.5 * ilad) if (L.get("imess") or 0) > 0.02 else ilad
         if fam == "cccv":
            t = _blei_rest(L, fill, ff, ilad, i, clad, s, chemie)
            if t is None:
               offen = True
               schritt_hinweis = T.t("vm093e.rz_cv", "de")
               t = (1800, 3600, 4 * 3600)[s]
         else:
            need = ff * fill
            if lade_grenze:
               need = min(need, lade_grenze)
            rest = max(0.0, need - clad)
            t = rest / i * 3600 * k_l
            if rest <= 0.0 and s != 0:
               t = (300, 1200)[s - 1]
               schritt_hinweis = T.t("vm093e.rz_mehr_geladen", "de")
         t_schritt = t
         soc_nach = 1.0
      elif art == "P":
         t_schritt = IMPULS_DAUER[s]
         soc_nach = 0.5
      # --- folgende Schritte
      t_rest = 0.0
      soc_lauf = soc_nach
      if not aktuell:                   # Programm hat noch nicht begonnen
         soc = L.get("soc_start")
         soc_lauf = soc[(0, 1, 2)[s] if folge[0] == "E" else (2, 1, 0)[s]] if soc else None
         if soc is None and folge[0] in "EL":
            ober_gesamt = True
      erster = True
      t_vorher = 0.0
      if s == 1:
         schritte_typ = ([(T.t("c_restzeit.laeuft", "de") % SCHRITTNAME.get(art, art), t_schritt)] if aktuell else [])
      for art2 in folge[pos + 1:]:
         if not erster or aktuell:
            t_rest += pause
         t_vorher = t_rest                 # Schrittdauer ohne Pause / step duration without pause
         t_rest += _schritt_dauer(art2, soc_lauf, c, ff, ilad, ientl, k_l, k_e, chemie, lade_grenze, s, L)
         soc_lauf = SOC_NACH[art2]
         erster = False
         if s == 1:
            schritte_typ.append((SCHRITTNAME.get(art2, art2), t_rest - t_vorher)); t_vorher = t_rest
      # --- Pflegekette: weitere Geräteprogramme
      for p2 in L.get("pflege_rest") or ():
         t_rest += PFLEGE_PAUSE
         f2 = list("EL" * zyk[s]) if p2 == P_ZYKLISCH else list(FOLGE.get(p2, "L"))
         for k2, art2 in enumerate(f2):
            if k2:
               t_rest += pause
            t_rest += _schritt_dauer(art2, soc_lauf, c, ff, ilad, ientl, k_l, k_e, chemie, lade_grenze, s, L)
            soc_lauf = SOC_NACH[art2]
      ergebnisse.append((t_schritt, t_schritt + t_rest, folge, pos))

   lo, typ, hi = ergebnisse
   s_schritt = _sortiert(lo[0], typ[0], hi[0])
   s_gesamt = _sortiert(lo[1], typ[1], hi[1])
   # Wartezeit auf den Nachbarkanal (Kanal 1/2 teilen sich die Endstufe)
   warte = L.get("wartet_auf")
   if warte:
      w = warte["rest"]
      s_gesamt = tuple(a + b for a, b in zip(s_gesamt, w))
      if warte.get("obergrenze"):
         ober_gesamt = True
      annahmen.append(T.t("vm093e.rz_wartet", "de") % (warte["kanal"], dauer_text(w)))
   folge, pos = typ[2], typ[3]
   if not aktuell:
      schrittname = T.t("c_restzeit.wartet", "de") if warte else T.t("knopf.start", "de")
   fertig = tuple(jetzt + datetime.timedelta(seconds=x) for x in s_gesamt)

   # --- Texte
   extra = []
   if zyklus_info:
      extra.append(zyklus_info)
   elif len(folge) > 1 and aktuell:
      extra.append(T.t("restzeit.schritt", nr=pos + 1, von=len(folge)))
   if L.get("pflege_rest"):
      extra.append(T.t("c_restzeit.plus_pflege", "de") % len(L["pflege_rest"]))
   meta = dict(schritt=schrittname, aktuell=aktuell, offen=offen, ober_schritt=ober_schritt,
               ober_gesamt=ober_gesamt or (ober_schritt and pos == len(folge) - 1),
               wartet=(warte["kanal"] if warte else None), extra=extra,
               mehrere=(pos < len(folge) - 1) or bool(L.get("pflege_rest")) or bool(warte) or not aktuell,
               ermitteln=ermitteln)
   z1, z2 = texte(meta, s_schritt, s_gesamt, jetzt)

   tip = [T.t("vm093e.rz_titel", "de"),
          T.t("vm093e.rz_programm", "de") % (NAME.get(prog, "?"), " → ".join(SCHRITTNAME[a] for a in folge)),
          (T.t("vm093e.rz_schritt", "de") % (schrittname, dauer_text(s_schritt, ober_schritt, offen=offen))) if aktuell
          else T.t("vm093e.rz_nicht_begonnen", "de"),
          T.t("vm093e.rz_gesamt", "de") % (_hm(s_gesamt[0]), _hm(s_gesamt[2]), _hm(s_gesamt[1]))]
   if schritte_typ:
      # Mac-App 0.9.3: Vorspann und Schrittnamen gleich in der Programmsprache / prefix and step names in the language
      tip.append(_tr(T.t("vm093e.rz_schritte", "de")) % _hm(pause) + " · ".join(
         ("%s %s" % (_tr(n), _hm(t))) if t > 0 else _tr(n) for n, t in schritte_typ))
   if "W" in folge:
      tip.append(T.t("vm093e.rz_wartung", "de"))
   if schritt_hinweis:
      tip.append("<i>%s</i>" % schritt_hinweis)
   if L.get("soc_quelle"):
      annahmen.insert(0, L["soc_quelle"])
   if L.get("leistung_hinweis"):
      annahmen.insert(0, L["leistung_hinweis"])
   tip += basis + annahmen
   if L.get("pflege_rest"):
      tip.append(T.t("vm093e.rz_pflegekette", "de") % " → ".join(
         NAME.get(p, "?") for p in L["pflege_rest"]))
   if ober_schritt or ober_gesamt:
      tip.append(T.t("vm093e.rz_soc_unbekannt", "de"))
   tip.append(T.t("vm093e.rz_ende", "de"))
   return dict(zustand="laeuft", schritt=schrittname, schritte=schritte_typ, s_schritt=s_schritt, s_gesamt=s_gesamt,
               obergrenze_schritt=ober_schritt, obergrenze_gesamt=ober_gesamt, offen_gesamt=offen,
               fertig=fertig, pos=pos, meta=meta, zeile1=z1, zeile2=z2, hinweis=schritt_hinweis,
               # Mac-App 0.9.3 (fünfter Windows-Test): jede Hinweiszeile in der Programmsprache (Katalog [vm093e] rz_…)
               # 0.9.3 (fifth Windows test): every tooltip line in the program language (catalogue [vm093e] rz_…)
               tooltip="<br>".join(_tr(x) for x in tip),
               ermitteln=ermitteln)


def texte(meta, s_schritt, s_gesamt, jetzt=None):
   """Die zwei Kachelzeilen aus (ggf. geglätteten) Spannen bilden."""
   jetzt = jetzt or datetime.datetime.now()
   # Mac-App 0.9.1: Zeilen in der Programmsprache (Katalog [restzeit]); Deutsch unverändert
   # 0.9.1: lines in the program language (catalogue [restzeit]); German unchanged
   from . import texte as T
   schritt = T.Wort(meta["schritt"]).text(T.sprache()) if meta["schritt"] else meta["schritt"]
   if meta.get("ermitteln"):                  # Mac-App 0.9.3: Strom noch nicht stabil / current not stable yet
      return T.t("restzeit.ermitteln", schritt=schritt), ""
   if meta["aktuell"]:
      if meta["offen"]:
         z1 = T.t("restzeit.konstant", schritt=schritt)
      else:
         z1 = T.t("restzeit.noch", schritt=schritt, dauer=dauer_text(s_schritt, meta["ober_schritt"]))
   else:
      z1 = T.t("restzeit.wartet", kanal=meta["wartet"]) if meta["wartet"] else T.t("restzeit.start")
   if meta["mehrere"]:
      z1 += " · " + T.t("restzeit.gesamt", dauer=dauer_text(s_gesamt, meta["ober_gesamt"], meta["offen"]))
   fertig = tuple(jetzt + datetime.timedelta(seconds=x) for x in s_gesamt)
   ober = meta["ober_gesamt"] or (s_gesamt[0] < 60 and s_gesamt[2] >= 300)
   z2 = T.t("restzeit.fertig", zeit=zeit_text(fertig, ober, meta["offen"], jetzt))
   if meta["extra"]:
      z2 += " · " + " · ".join(meta["extra"])
   return z1, z2


def _sortiert(a, b, c):
   x = sorted((a, b, c))
   return (x[0], min(max(b, x[0]), x[2]), x[2])


def _schritt_dauer(art, soc, c, f, ilad, ientl, k_l, k_e, chemie, lade_grenze, s, L=None):
   """Dauer (s) eines kommenden Schritts bei Ladezustand `soc` (Anteil, None = unbekannt).
   Duration (s) of an upcoming step at state of charge `soc` (fraction, None = unknown)."""
   fam = _familie(chemie)
   if art == "P":
      return IMPULS_DAUER[s]
   if art == "W":
      return 0.0                  # offen bis zur Entnahme – zählt nicht / open-ended, not counted
   if art == "F":
      iform = (L or {}).get("iform") or max(c / 10.0, 0.01)
      if soc is None:
         soc = (1.0, 0.5, 0.0)[s]
      return FORMIER_FAKTOR * (1 - soc) * c / iform * 3600 * k_l
   if art == "S":
      if soc is None:
         soc = (0.5, 0.8, 1.0)[s]
      d = soc - 0.5
      return abs(d) * c / (ientl if d > 0 else ilad) * 3600
   if soc is None:
      soc = (0.0, 0.5, 1.0)[s] if art == "E" else (1.0, 0.5, 0.0)[s]
   if art == "E":
      return soc * c / ientl * 3600 * k_e
   fill = (1 - soc) * c
   if fam == "cccv":
      return _blei_lade_sek(fill, f, ilad, chemie) * (0.8, 1.0, 1.4)[s]
   need = f * fill
   if lade_grenze:
      need = min(need, lade_grenze)
   return need / ilad * 3600 * k_l


def _blei_rest(L, fill, f, ilad, i, clad, s, chemie="blei"):
   """Restzeit CC/CV-Ladung (s) oder None (Konstantspannungsphase ohne brauchbare Anpassung).
   Remaining time of a CC/CV charge (s) or None (constant-voltage phase without a usable fit)."""
   p = _p(chemie)
   zellen = max(L.get("zellen") or 1, 1)
   u = (L.get("umess") or 0) / zellen
   cv = u >= p["u_cv"] and i < 0.85 * ilad
   i_ende = p["i_ende"] * ilad
   if not cv:
      q_cc = p["cc"] * f * fill
      cc = max(0.0, q_cc - clad) / max(i, 0.01) * 3600
      tau = (1 - p["cc"]) * f * fill / ilad / (1 - p["i_ende"]) * 3600
      return cc + tau * math.log(1 / p["i_ende"]) * (0.7, 1.0, 1.5)[s]
   pkt = [(t, i_) for t, u_, i_ in (L.get("verlauf") or [])[-40:]]
   tau = _exp_fit(pkt)
   if tau is None or i <= i_ende:
      return None if i > i_ende else (0, 300, 900)[s]
   return tau * math.log(i / i_ende) * (0.7, 1.0, 1.4)[s]


def _knie_sek(verlauf, zellen, chemie):
   """Entladung: liegt die Spannung im Knie und fällt, Sekunden bis zum Entladeschluß, sonst None.
   Discharge: if the voltage is in the knee and falling, seconds until end of discharge, otherwise None."""
   if len(verlauf) < 6:
      return None
   p = _p(chemie) if chemie in CHEMIE else _p({"blei": "blei"}.get(chemie, "nimh"))
   u_jetzt = verlauf[-1][1] / zellen
   if u_jetzt > p["knie"]:
      return None
   pkt = [(t, u / zellen) for t, u, _ in verlauf[-12:]]
   st = _steigung(pkt)
   if st is None or st >= -1e-6:
      return None
   return max(0.0, (u_jetzt - p["ende"]) / -st)


# =============================================================== Texte
def _z(x, n=1):
   return ("%.*f" % (n, x)).replace(".", ",")


def _hm(sek):
   m = int(round(sek / 60.0))
   return "%d:%02d h" % (m // 60, m % 60) if m >= 60 else "%d min" % m


def _rund(sek, schritt):
   return int(round(sek / schritt)) * schritt


def dauer_text(sp, obergrenze=False, offen=False):
   """Spanne (lo, typ, hi) in Sekunden wird zu kurzem Text: „ca. 1:20 h“, „3–5 h“, „≤ 2:30 h“, „≥ 4 h“.
   Range (lo, typ, hi) in seconds → short text; only an upper bound or only a lower bound is shown as ≤ / ≥."""
   lo, typ, hi = sp
   if offen:
      return "≥ " + _kurz(lo)
   if obergrenze or lo < 60 and hi >= 300:
      return "≤ " + _kurz(hi)
   if hi - lo <= max(600, 0.15 * typ):
      return _ca(_kurz(typ))
   if hi < 3600:
      return "%d–%d min" % (max(1, _rund(lo, 300) // 60), max(5, _rund(hi, 300) // 60))
   if hi < 3 * 3600:
      return "%s–%s" % (_hm(_rund(lo, 300)).replace(" h", "").replace(" min", " min"), _hm(_rund(hi, 300)))
   a, b = _rund(lo, 1800) / 3600, _rund(hi, 1800) / 3600
   if a == b:
      return _ca("%s h" % _halb(a))
   return "%s–%s h" % (_halb(a), _halb(b))


def _dezimal():
   """Mac-App 0.9.2: Dezimalzeichen der Programmsprache (Deutsch Komma, Englisch Punkt) für angezeigte Dauern.
   0.9.2: decimal sign of the program language (German comma, English point) for displayed durations."""
   try:
      from . import texte as T
      return T._sprachwert(T.sprache(), "dezimal", ",")
   except Exception:
      _plog.debug("_dezimal: Sprachwert", exc_info=True)
      return ","


def _ca(text):
   """Mac-App 0.9.2: „ca. …“ in der Programmsprache (EN „approx. …“). / "ca. …" in the program language."""
   try:
      from .texte import uebersetzen as _ue
      return _ue("ca. %s") % text
   except Exception:
      _plog.debug("_ca: Übersetzung", exc_info=True)
      return "ca. %s" % text


def _halb(x):
   # Mac-App 0.9.2: Dezimalzeichen je Sprache (EN „3.5–9 h“ statt „3,5–9 h“) / decimal sign per language
   return ("%d" % x) if abs(x - round(x)) < 0.01 else ("%.1f" % x).replace(".", _dezimal())


def _kurz(sek):
   """Sekunden werden zu kurzem Text, je länger, desto gröber gerundet. / seconds → short text, rounded more coarsely
   the longer it is."""
   if sek < 60:
      return "1 min"
   if sek < 3600:
      return "%d min" % max(1, round(sek / 60))
   if sek < 10 * 3600:
      return _hm(_rund(sek, 300))
   return "%s h" % _halb(_rund(sek, 1800) / 3600)


def _uhr(t, jetzt):
   """Uhrzeit, mit „morgen“ bzw. Wochentag, wenn nicht heute. / clock time, with "tomorrow" or the weekday if
   not today."""
   if t.date() == jetzt.date():
      return t.strftime("%H:%M")
   from . import texte as T                      # Mac-App 0.9.1: Programmsprache / program language
   if t.date() == (jetzt + datetime.timedelta(days=1)).date():
      return T.t("restzeit.morgen") + " " + t.strftime("%H:%M")
   return T.t("restzeit.wochentage").split(",")[t.weekday()] + " " + t.strftime("%H:%M")


def zeit_text(fertig, obergrenze=False, offen=False, jetzt=None):
   """Endzeit (lo, typ, hi) als Text: „≈ 18:35“, „18:00–20:30“, „bis ≈ 18:35“, „nicht vor 18:35“."""
   jetzt = jetzt or datetime.datetime.now()
   lo, typ, hi = fertig
   from . import texte as T                      # Mac-App 0.9.1
   if offen:
      return T.t("restzeit.nicht_vor") + " " + _uhr(lo, jetzt)
   if obergrenze:
      return T.t("restzeit.spaetestens") + " ≈ " + _uhr(hi, jetzt)
   if (hi - lo).total_seconds() <= max(600, 0.15 * (typ - jetzt).total_seconds()):
      return "≈ " + _uhr(typ, jetzt)
   a = _uhr(lo - datetime.timedelta(minutes=lo.minute % 5), jetzt)
   b = _uhr(hi + datetime.timedelta(minutes=(5 - hi.minute % 5) % 5), jetzt)
   m = T.t("restzeit.morgen") + " "
   if a.startswith(m) and b.startswith(m):
      b = b[len(m):]
   return "%s–%s" % (a, b)


# =============================================================== Glättung
class Glaetter:
   """Ruhige Anzeige: Endzeitpunkte exponentiell glätten; neuer Text erst, wenn sich die
   geglättete Restzeit um mehr als 1 min bzw. 3 % ändert (oder der Schritt wechselt).
   Calm display: end times are smoothed exponentially; a new text only appears when the smoothed remaining time
   changes by more than 1 min or 3 % (or the step changes)."""

   def __init__(self, alpha=0.3):
      """alpha ist der Glättungsfaktor (0..1, größer = schneller). / alpha is the smoothing factor (0..1, larger = faster)."""
      self.alpha = alpha
      self.schluessel = None
      self.ende = None          # geglättete Endzeitpunkte: (schritt lo/typ/hi, gesamt lo/typ/hi) als Zeitstempel
      self.gezeigt = None

   def glaetten(self, schluessel, s_schritt, s_gesamt, jetzt_ts):
      """Neue Schätzung einrechnen; liefert (geändert?, (Schrittspanne, Gesamtspanne)). Neuer Schlüssel = neu
         beginnen. / Blend in a new estimate; returns (changed?, (step range, total range)); a new key restarts."""
      neu = [jetzt_ts + x for x in tuple(s_schritt) + tuple(s_gesamt)]
      if self.schluessel != schluessel or self.ende is None:
         self.schluessel, self.ende, self.gezeigt = schluessel, neu, neu
         return True, self._rest(neu, jetzt_ts)
      self.ende = [a + self.alpha * (b - a) for a, b in zip(self.ende, neu)]
      geaendert = any(abs(a - g) > max(60.0, 0.03 * max(a - jetzt_ts, 0)) for a, g in zip(self.ende, self.gezeigt))
      if geaendert:
         self.gezeigt = list(self.ende)
      return geaendert, self._rest(self.gezeigt, jetzt_ts)

   @staticmethod
   def _rest(werte, jetzt_ts):
      r = [max(0.0, w - jetzt_ts) for w in werte]
      return _sortiert(*r[:3]), _sortiert(*r[3:])


def ausduennen(werte, hoechstens=1500):
   """Mac-App 0.4.0: Kurvenpunkte für die Anzeige ausdünnen (jeder n-te Punkt, letzter immer dabei). Die Meßdatei
   bleibt vollständig. / thin curve points for display (every n-th point, last always kept); files stay complete."""
   n = len(werte)
   if n <= hoechstens:
      return werte
   schritt = n / float(hoechstens - 1)
   erg = [werte[int(i * schritt)] for i in range(hoechstens - 1)]
   erg.append(werte[-1])
   return erg


# =============================================================== Anbindung an Kanal und Datenbank
_kal_cache = {}


def _laeufe_aus_db(nummer, limit=12):
   """Frühere Läufe des Akkus aus Datenbank + Meßdateien (nur lesen)."""
   from .akkudb import db
   from . import gesundheit as GES
   with db() as c:
      rows = c.execute("SELECT * FROM vorgaenge WHERE nummer=? ORDER BY id DESC LIMIT ?", (nummer, limit)).fetchall()
   laeufe = []
   for r in rows:
      ok = (r["ergebnis"] or "") in ("Akku voll", "Akku leer")
      gesamt = None
      try:
         gesamt = (datetime.datetime.strptime(r["ende"], "%Y-%m-%d %H:%M") -
                   datetime.datetime.strptime(r["start"], "%Y-%m-%d %H:%M")).total_seconds()
      except (ValueError, TypeError, IndexError):
         pass
      phasen = []
      d = GES.amw_lesen(r["messdatei"]) if r["messdatei"] else None
      if d and d["punkte"]:
         stuecke = GES._phasen(d)
         for k, st in enumerate(stuecke):
            pk = [p for p in st["punkte"] if p[2] > 0.005]
            if len(pk) < 2 or st["phase"] not in ("L", "E"):
               continue
            ah = sum((b[0] - a[0]) * (a[2] + b[2]) / 2 for a, b in zip(pk, pk[1:])) / 3600 * 0.975
            letzt = k == len(stuecke) - 1
            fertig = (not letzt) or (ok and ((st["phase"] == "L") == (r["ergebnis"] == "Akku voll")))
            phasen.append(dict(art=st["phase"], ah=ah, sek=pk[-1][0] - pk[0][0], fertig=fertig,
                               i_soll=d["ilad"] if st["phase"] == "L" else d["ientl"]))
         if d["punkte"]:
            gesamt = d["punkte"][-1][0] - d["punkte"][0][0]
      laeufe.append(dict(programm=r["programm"], ok=ok, gesamt_sek=gesamt, phasen=phasen,
                         ergebnis=r["ergebnis"], ende=r["ende"]))
   return laeufe


def kalibrierung_fuer_akku(nummer, programm_name):
   """Kalibrierung (mit Zwischenspeicher je Akku; neu bei neuem Vorgang oder nach 10 min).
   Calibration (cached per battery; recomputed on a new run or after 10 min, the database is asked at most every
   30 s)."""
   import time
   from .akkudb import db
   z = _kal_cache.get(nummer)
   # Mac-App 0.4.0: innerhalb von 30 s ohne Datenbankzugriff / within 30 s without database access
   if z and z[0][1] == programm_name and time.monotonic() - z[1] < 30:
      return z[2]
   try:
      with db() as c:
         r = c.execute("SELECT COUNT(*), MAX(id) FROM vorgaenge WHERE nummer=?", (nummer,)).fetchone()
      schl = (nummer, programm_name, r[0], r[1])
      z = _kal_cache.get(nummer)
      # Eintrag: (Schlüssel, zuletzt geprüft, Kalibrierung, berechnet) / (key, last checked, result, computed)
      if z and z[0] == schl and time.monotonic() - z[3] < 600:
         _kal_cache[nummer] = (schl, time.monotonic(), z[2], z[3])
         return z[2]
      laeufe = _laeufe_aus_db(nummer)
      kal = kalibrierung(laeufe, programm_name)
      # letzter Zustand (voll/leer) für den Ladezustand beim Start
      kal["letzter"] = None
      for l in laeufe:
         if l["ergebnis"] in ("Akku voll", "Akku leer") and l["ende"]:
            try:
               tage = (datetime.datetime.now() - datetime.datetime.strptime(l["ende"], "%Y-%m-%d %H:%M")).total_seconds() / 86400
               kal["letzter"] = ("voll" if l["ergebnis"] == "Akku voll" else "leer", tage)
            except Exception:
               pass
         break
      _kal_cache[nummer] = (schl, time.monotonic(), kal, time.monotonic())
      return kal
   except Exception:
      _plog.debug("kalibrierung_fuer_akku: Kalibrierung leer", exc_info=True)
      return {}


def lage_aus_kanal(k, mit_warten=True):
   """Lage-dict aus einem cls_kanal bauen (GUI-Thread; liest Datenbank nur über Zwischenspeicher)."""
   # Mac-App 3.2.1: AKKU_TYPEN_BLEI fehlte hier seit 3.1 → NameError, die Kachel zeigte gar keine Restzeit mehr
   # AKKU_TYPEN_BLEI was missing here since 3.1 → NameError, the tile showed no remaining time at all
   from .alccore import (STRR_LADEN, STRR_ENTLADEN, KSTAT_AKTIV, AKSTAT_AKKU_VOLL, AKSTAT_KEIN_AKKU, AKSTAT_AKKU_ANG,
                         AKKU_TYP_BLEI, AKKU_TYPEN_BLEI, STAT_ENABLED)
   if k.status != STAT_ENABLED or k.KanStatus != KSTAT_AKTIV or k.AkStatus == AKSTAT_AKKU_VOLL or (
         k.AkStatus != AKSTAT_AKKU_ANG and not (k.AkStatus == AKSTAT_KEIN_AKKU and getattr(k, "akku_vermutet", False))):
      anlauf_zuruecksetzen(k)
   if k.status != STAT_ENABLED or k.KanStatus != KSTAT_AKTIV:
      return None
   if k.AkStatus == AKSTAT_AKKU_VOLL:
      return dict(erhaltung=True)
   if k.AkStatus != AKSTAT_AKKU_ANG and not (k.AkStatus == AKSTAT_KEIN_AKKU and getattr(k, "akku_vermutet", False)):
      return None
   nr = getattr(k, "akku_nr", "") or getattr(k, "akku_anzeige", "")
   info, a = None, None
   if nr:
      try:
         from . import akkudb
         info = akkudb.kachel_info(nr)
         a = akkudb.akku(nr)
      except Exception:
         _plog.debug("lage_aus_kanal: Kachelinfo, im Takt", exc_info=True)
         info = None
   chemie = chemie_art(k.AKTyp if a is None or a["akkutyp"] is None else a["akkutyp"],
                       (a["chemie"] if a is not None else "") or "", bool(a["lsd"]) if a is not None and a["lsd"] else False)
   if k.AKTyp in AKKU_TYPEN_BLEI:
      chemie = "blei"
   lage = dict(prog=k.Progr, chemie=chemie, zellen=k.AnzZellen, ilad=k.ILad, ientl=k.IEntl,
               cnenn=(info["cnenn"] if info and info.get("cnenn") else 0) or k.CNenn)
   _zusatz(k, lage)
   _leistung_kappen(k, lage)
   if info and info.get("gemessen"):
      lage["c_gemessen"] = info["gemessen"]
      try:
         am = datetime.datetime.strptime(info.get("gemessen_am", ""), "%d.%m.%Y")
         lage["c_gemessen_tage"] = (datetime.datetime.now() - am).days
      except Exception:
         pass
   aufz = getattr(k, T.kennung("Aufz"), False)
   if aufz and abs(k.IMess) > 0.005:
      lage["richtung"] = "L" if k.IRichtg == STRR_LADEN else ("E" if k.IRichtg == STRR_ENTLADEN else None)
   elif aufz and getattr(k, "ph_liste", None) is not None and k.IRichtg in (STRR_LADEN, STRR_ENTLADEN):
      lage["richtung"] = "L" if k.IRichtg == STRR_LADEN else "E"
   lage.update(imess=k.IMess, umess=k.UMess, clad=k.CLad if aufz else 0.0, centl=k.CEntl if aufz else 0.0,
               phasen=list(getattr(k, "ph_liste", None) or []) if aufz else [],
               u_ladebeginn=getattr(k, "ph_u0", None))
   # letzte Meßwerte des laufenden Schritts (t, U, I)
   verlauf = []
   try:
      ph0 = (k.ph_start - k.TStart).total_seconds() if getattr(k, "ph_start", None) and k.TStart else 0
      for w in k.messwerte[-60:]:
         t = float(w[0])
         if t >= ph0:
            verlauf.append((t, float(w[1]), float(w[2])))
   except Exception:
      pass
   lage["verlauf"] = verlauf
   # Mac-App 0.9.3: Alter des Laufs und des laufenden Schritts in Sekunden (für die Anlaufsperre)
   # 0.9.3: age of the run and of the running step in seconds (for the start-up hold)
   try:
      jetzt_ = datetime.datetime.now()
      if aufz and k.TStart:
         lage["lauf_s"] = (jetzt_ - k.TStart).total_seconds()
         ps = getattr(k, "ph_start", None)
         lage["schritt_s"] = (jetzt_ - (ps if ps else k.TStart)).total_seconds()
         k._rz_ohne_aufz_seit = None
      else:
         # Mac-App 0.9.3 (fünfter Windows-Test, Einfach-Seite 7–10 s nach dem Start „noch etwa 1:18 h“): Der Kanal
         #   meldet schon „aktiv, Akku angeschlossen“, die Aufzeichnung beginnt aber erst, wenn Strom fließt oder nach
         #   einigen Abfragen – bis dahin fehlte lauf_s und die Anlaufsperre griff nicht. Jetzt zählt die Sperre ab
         #   dem ersten Blick auf den aktiven Kanal ohne Aufzeichnung (danach wie bisher die Schätzung ab Anfang).
         # 0.9.3 (fifth Windows test, simple page "about 1:18 h" 7–10 s after the start): the channel already reports
         #   "active, battery connected" but recording only starts once current flows or after a few polls – lauf_s
         #   was missing until then and the hold did not apply. Now the hold counts from the first look at the active
         #   channel without recording (afterwards, as before, the estimate from the start).
         #   Wurde der Kanal länger als ANLAUF_S/2 nicht angesehen, beginnt die Zählung neu (dazwischen kann ein
         #   anderer Lauf gewesen sein). / If the channel was not looked at for longer than ANLAUF_S/2, start over.
         seit = getattr(k, "_rz_ohne_aufz_seit", None)
         zuletzt = getattr(k, "_rz_ohne_aufz_zuletzt", None)
         if seit is None or (zuletzt is not None and (jetzt_ - zuletzt).total_seconds() > ANLAUF_S / 2):
            seit = jetzt_
            k._rz_ohne_aufz_seit = seit
         k._rz_ohne_aufz_zuletzt = jetzt_
         lage["lauf_s"] = (jetzt_ - seit).total_seconds()
   except Exception:
      pass
   if nr:
      from .akkudb import PROGNAME
      kal = kalibrierung_fuer_akku(nr, PROGNAME.get(k.Progr, "?"))
      lage["kalib"] = kal
      # Ladezustand beim Start nur für den ersten Schritt des Programms interessant
      if not lage["phasen"] and kal.get("letzter"):
         soc = soc_aus_historie(kal["letzter"][0], kal["letzter"][1], chemie)
         # nur, wenn der letzte Vorgang vor diesem Programm endete (Aufzeichnungsbeginn danach)
         if soc:
            lage["soc_start"] = soc
            lage["soc_quelle"] = T.t("vm093e.rz_soc_vorgang", "de") % (
               T.t("vm093e.rz_voll", "de") if kal["letzter"][0] == "voll" else T.t("vm093e.rz_leer", "de"), round(kal["letzter"][1]))
   if info and info.get("bewertung") and info["bewertung"][0] >= 3 and not lage.get("c_gemessen"):
      lage["gesundheit_faktor"] = 0.8
   try:
      from . import pflege
      d = pflege.zustand(k.schluessel)
      if d and (not nr or d.get("nummer") == nr):
         lage["pflege_rest"] = list(d["kette"][d["schritt"] + 1:])
   except Exception:
      _plog.debug("lage_aus_kanal: Pflegerest, im Takt", exc_info=True)
   # Kanal 1/2: wartet dieser Kanal auf den Nachbarn?
   paar = None
   try:
      paar = k.alc7t.commobject.endstufen_paar(k.kanalnummer)   # Mac-App 3.0: nur ALC 7000 / only ALC 7000
   except Exception:
      _plog.debug("lage_aus_kanal: Endstufenpaar, im Takt", exc_info=True)
   if mit_warten and paar:
      try:
         andere = k.alc7t.kanaele[paar]
         if andere.KanStatus == KSTAT_AKTIV and abs(andere.IMess) > 0.02 and abs(k.IMess) < 0.005:
            la = lage_aus_kanal(andere, mit_warten=False)
            if la and not la.get("erhaltung"):
               e = schaetzen(dict(la, pflege_rest=[]))
               if e.get("zustand") == "laeuft":
                  lage["wartet_auf"] = dict(kanal=andere.kanalnummer, rest=e["s_gesamt"],
                                            obergrenze=e["obergrenze_gesamt"] or e["obergrenze_schritt"])
                  lage["richtung"] = None
                  lage["phasen"] = list(getattr(k, "ph_liste", None) or []) if aufz else []
      except Exception:
         _plog.debug("lage_aus_kanal: Wartezeit auf Nachbarkanal, im Takt", exc_info=True)
   return lage


def leistung_frei(k):
   """Mac-App 3.6: Ladeleistung (VA), die Kanal k neben den gerade ladenden Kanälen seiner Gruppe mit gemeinsamer
   Ladeleistung (Treiberdatei kanaele.leistung_gemeinsam) noch bleibt: (frei_va, gruppe) oder None.
   charging power left for channel k next to the charging channels of its shared-power group, or None."""
   from .alccore import KSTAT_AKTIV, STRR_LADEN
   try:
      b = k.alc7t.commobject.b
      g = b.leistungsgruppe(k.kanalnummer) if hasattr(b, "leistungsgruppe") else None
      if not g:
         return None
      belegt = 0.0
      for n in g["kanaele"]:
         o = k.alc7t.kanaele.get(n) if isinstance(k.alc7t.kanaele, dict) else k.alc7t.kanaele[n]
         if o is None or o is k or n == k.kanalnummer:
            continue
         if getattr(o, "KanStatus", None) == KSTAT_AKTIV and getattr(o, "IRichtg", None) == STRR_LADEN:
            belegt += abs(float(o.UMess or 0) * float(o.IMess or 0))
      return max(0.0, g["va"] - belegt), g
   except Exception:
      _plog.debug("leistung_frei: Leistungsbudget unbekannt", exc_info=True)
      return None


def _leistung_kappen(k, lage):
   """Ladestrom der Schätzung auf die freie gemeinsame Ladeleistung begrenzen. / cap by free shared power."""
   lf = leistung_frei(k)
   if not lf or not lage.get("ilad"):
      return
   frei, g = lf
   u = max(float(getattr(k, "UMess", 0) or 0), float(getattr(k, "UNenn", 0) or 0))
   if u <= 0:
      return
   imax = frei / u
   if imax < lage["ilad"] - 1e-6:
      lage["ilad"] = max(imax, 0.005)
      lage["leistung_hinweis"] = (T.t("vm093e.rz_leistung", "de") % (
                                     "+".join(str(x) for x in g["kanaele"]), _z(g["va"], 0), _z(imax, 2)))


def _zusatz(k, lage):
   """Formierstrom und Gerätepause (ALC 8xxx) in die Lage übernehmen. / forming current and device pause."""
   if getattr(k, "IForm", None):
      lage["iform"] = k.IForm
   if getattr(k, "PauseMin", None) is not None and hasattr(getattr(getattr(k, "alc7t", None), "commobject", None), "write_Zusatz"):
      lage["pause_s"] = 60 * float(k.PauseMin)


def vorab(prog, akkutyp, zellen, cnenn, ilad, ientl, chemie_text="", iform=None, pause_min=None, soc=None, jetzt=None):
   """Mac-App 3.2.1: geschätzte Gesamtlaufzeit VOR dem Start (Programmdialog, ruhender Kanal).
   Liefert das Ergebnis von schaetzen() (s_gesamt, schritte, tooltip …) oder None.
   estimated total runtime BEFORE the start; returns schaetzen()'s result or None."""
   if not cnenn:
      return None
   ch = chemie_art(akkutyp, chemie_text)
   lage = dict(prog=prog, chemie=ch, zellen=zellen or 1, ilad=ilad, ientl=ientl, cnenn=cnenn)
   if iform:
      lage["iform"] = iform
   if pause_min is not None:
      lage["pause_s"] = 60 * float(pause_min)
   if soc:
      lage["soc_start"] = soc
   return schaetzen(lage, jetzt)


def vorab_text(e):
   """Kurzer Text „ca. 3–5 h (typ. 4 h) · Schritte …“ für Dialog und Kachel. / short text."""
   if not e or e.get("zustand") != "laeuft":
      return ""
   lo, typ, hi = e["s_gesamt"]
   # DE: Mac-App 0.9.2: Teilstücke in der Programmsprache (Übersetzungstabelle; ohne Katalog bleibt es deutsch)
   # EN: Mac app 0.9.2: pieces in the program language (translation table; without catalogue it stays German)
   try:
      from .texte import uebersetzen as _ue
   except ImportError:
      _ue = lambda x: x
   t = _ue("ca. %s") % _kurz(typ)
   if e.get("obergrenze_gesamt"):
      t += _ue(T.t("c_restzeit.hoechstens", "de")) % _kurz(hi)
   elif hi - lo > max(600, 0.15 * typ):
      t += " (%s–%s)" % (_kurz(lo), _kurz(hi))
   if e.get("offen_gesamt"):
      t += _ue(T.t("c_restzeit.ende_offen", "de"))
   return t


def fuer_kanal_vorab(k, jetzt=None):
   """Ruhender, eingestellter Kanal: Schätzung „falls jetzt gestartet“ oder None.
   idle configured channel: estimate “if started now” or None."""
   from .alccore import KSTAT_AKTIV, STAT_ENABLED
   if getattr(k, "status", None) != STAT_ENABLED or getattr(k, "KanStatus", None) == KSTAT_AKTIV:
      return None
   if not getattr(k, "CNenn", 0) or getattr(k, T.kennung("Progr"), None) is None:
      return None
   from .alccore import AKSTAT_AKKU_ANG
   if getattr(k, "AkStatus", None) != AKSTAT_AKKU_ANG and not (getattr(k, "akku_nr", "") or ""):
      return None                    # kein Akku angeschlossen/zugeordnet / no battery attached or assigned
   nr = getattr(k, "akku_nr", "") or ""
   ch_text = ""
   if nr:
      try:
         from . import akkudb
         a = akkudb.akku(nr)
         ch_text = (a["chemie"] if a is not None else "") or ""
      except Exception:
         _plog.debug("fuer_kanal_vorab: Chemie des Akkus", exc_info=True)
   lage = dict(prog=k.Progr, chemie=chemie_art(k.AKTyp, ch_text), zellen=k.AnzZellen or 1, ilad=k.ILad,
               ientl=k.IEntl, cnenn=k.CNenn)
   _zusatz(k, lage)
   _leistung_kappen(k, lage)
   return schaetzen(lage, jetzt)


def anlauf_zuruecksetzen(k):
   """Mac-App 0.9.3: Zählung der Anlaufsperre vor Beginn der Aufzeichnung zurücksetzen (Kanal nicht aktiv).
   0.9.3: reset the start-up hold count before recording starts (channel not active)."""
   try:
      k._rz_ohne_aufz_seit = None
      k._rz_ohne_aufz_zuletzt = None
   except Exception:
      pass


def _tr(text):
   """Mac-App 0.9.3: Text in die Programmsprache (Deutsch unverändert). / text into the program language."""
   try:
      from . import texte as _T
      return _T.uebersetzen(text)
   except Exception:
      _plog.debug("_tr: Übersetzung", exc_info=True)
      return text


def fuer_bild(k, jetzt=None):
   """Mac-App 0.9.3: Restzeit für das Zustandsbild (Webseite, App, MQTT): (Sekunden oder None, wird_ermittelt).
   0.9.3: remaining time for the snapshot: (seconds or None, being determined)."""
   e = fuer_kanal(k, jetzt)
   if not e:
      return None, False
   if e.get("ermitteln"):
      return None, True
   if e.get("s_gesamt"):
      return e["s_gesamt"][1], False
   if e.get("s_schritt"):
      return e["s_schritt"][1], False
   return None, False


def fuer_kanal(k, jetzt=None):
   """Schätzung für die Kachel (oder None, wenn nichts zu zeigen ist).
   Estimate for the channel tile (or None if there is nothing to show)."""
   lage = lage_aus_kanal(k)
   if lage is None:
      return None
   return schaetzen(lage, jetzt)
