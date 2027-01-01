# -*- coding: utf-8 -*-
# Mac-App 0.4.1: Etiketten-Vorlagen je Bauform (AAAA bis D, 9 V, 18650/21700, Sub-C, Packs).
# Zwei Arten je Bauform: Wickeletikett (Breite = Umfang, Höhe = Länge ohne Pole) und Fahne (um den Akku geklebt,
# die beiden Enden Rücken an Rücken zu einer Fahne zusammengeklebt). Inhalt wählbar, Code als QR oder – für sehr
# kleine Etiketten – DataMatrix (beide offline erzeugt), automatisch verkleinert, Felder fallen weg, wenn der Platz
# nicht reicht. Druckervorlagen für Brother P-touch/QL, Dymo LabelWriter, A4-Bögen und freie Größe.
# Mac app 0.4.1: label templates per cell size. Wrap-around and flag labels, selectable content, QR or DataMatrix
# (generated offline), auto-shrink, fields dropped when space runs out; printer presets.
#
# Aufbau: Maße und Anordnung sind reines Python (ohne Qt, testbar); nur zeichnen/pdf/Dialog brauchen PySide6.
# Structure: geometry and layout are pure Python (no Qt, testable); only drawing/PDF/dialog need PySide6.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import math
import re
import urllib.parse

from . import qrcode_mini
from . import datamatrix_mini

NAME = "pyalc7t"
A4 = (210.0, 297.0)
MIN_MODUL_MM = 0.3         # kleinere Module druckt ein 180/300-dpi-Thermodrucker nicht sicher / smaller is unsafe
MIN_TEXT_MM = 1.8          # kleinste Zeilenhöhe (≈ 5 pt) / smallest line height
MAX_TEXT_MM = 4.5          # größte Zeilenhöhe für Nebenfelder / largest line height for secondary fields
PRIORITAET = dict(nummer=0, kapazitaet=1, typ=2, name=3, gemessen=4, kaufdatum=5, einsatzort=6)   # 0.6.0: Weglass-Reihenfolge
# Mac-App 0.9.3: Kennzeichen „FT“ (Flachkopf) bleibt so lange wie möglich, gleich nach der Nummer
# 0.9.3: the "FT" (flat top) mark stays as long as possible, right after the number
PRIORITAET["flachkopf"] = 0.5
FT_TEXT = "FT"
MAX_NUMMER_MM = 8.0        # größte Zeilenhöhe der Nummer / largest line height of the number
QR_RUHEZONE = 4
POL_ABZUG = 5.0            # Rundzellen: Länge minus Pole und Ränder (vorsichtig) / length minus poles (cautious)

# Bauformen: d = Durchmesser, l = Länge (mm, Normmaße IEC 60086 bzw. übliche Herstellerangaben).
# Prismatisch (9 V): umfang und seite = breite Seitenfläche. Pack: flach, Fahne um ein Kabel (umfang frei).
# cell sizes: d = diameter, l = length (mm). Prismatic (9 V): perimeter and broad face. Pack: flat or flag on a cable.
BAUFORMEN = {
   "AAAA": dict(name=T.KText("c_etiketten_bauform.aaaa"), d=8.3, l=42.5),
   "AAA": dict(name=T.KText("c_etiketten_bauform.aaa"), d=10.5, l=44.5),
   "AA": dict(name=T.KText("c_etiketten_bauform.aa"), d=14.5, l=50.5),
   "SubC": dict(name="Sub-C", d=22.2, l=42.9),
   "C": dict(name=T.KText("c_etiketten_bauform.c"), d=26.2, l=50.0),
   "D": dict(name="D (Mono)", d=34.2, l=61.5),
   "9V": dict(name="9 V (E-Block)", umfang=2 * (26.5 + 17.5), seite=26.5, l=48.5, pol=6.0),
   "18650": dict(name="18650", d=18.6, l=65.2),
   "21700": dict(name="21700", d=21.4, l=70.4),
   "Pack": dict(name=T.KText("vm093c.eb_pack"), umfang=15.0, l=None, pack=True),
}
# Bauform-Texte der Akkuvorlagen → Schlüssel / template cell size texts → key
BAUFORM_AUS_VORLAGE = {"AAAA": "AAAA", "AAA": "AAA", "10440": "AAA", "AA": "AA", "14500": "AA", "SubC": "SubC",
                       "Sub-C": "SubC", "C": "C", "D": "D", "9V": "9V", "18650": "18650", "21700": "21700",
                       "Pack": T.kennung("Pack"), "Pouch": T.kennung("Pack"), "Prismatisch": T.kennung("Pack"), "Pb-Block": T.kennung("Pack"),
                       "LFP-Block": T.kennung("Pack"), "Pb-Motorrad": T.kennung("Pack"), "Pb-Starter": T.kennung("Pack")}

ARTEN = (("wickel", T.KText("vm093c.eb_wickel")), ("fahne", T.KText("vm093c.eb_fahne")), ("flach",
                                                                                          T.KText("vm093c.eb_flach")))

# Druckervorlagen. art: endlos (Höhe = bedruckbare Bandbreite, vorsichtig knapp), einzel (Stanzetikett b×h),
# bogen (A4-Bogen aus etiketten.FORMATE oder frei), frei. / printer presets.
MEDIEN = {
   "ptouch9": dict(name=T.KText("vm093c.eb_tze9"), art="endlos", druckhoehe=7.0),
   "ptouch12": dict(name=T.KText("vm093c.eb_tze12"), art="endlos", druckhoehe=9.0),
   "ptouch18": dict(name=T.KText("vm093c.eb_tze18"), art="endlos", druckhoehe=15.0),
   "ql12": dict(name=T.KText("vm093c.eb_dk12"), art="endlos", druckhoehe=10.0),
   "ql29": dict(name=T.KText("vm093c.eb_dk29"), art="endlos", druckhoehe=25.0),
   "ql62": dict(name=T.KText("vm093c.eb_dk62"), art="endlos", druckhoehe=58.0),
   # Dymo LabelWriter: 300 dpi (LW 320/400/450) – Modul mindestens 3 Punkte = 0,25 mm (ab 0.6.0; Module werden auf
   # ganze Druckpunkte gerundet, DataMatrix mit Ruhezone 1 Modul) / at least 3 dots, modules snapped to whole dots.
   # Seiten wie im CUPS-PPD („ppd“ = PageSize-Name). Inhalt nur im bedruckbaren Bereich plus 0,5 mm Sicherheit.
   # 11353: EINE Seite 25,4 × 25,4 mm (w72h72) mit ZWEI Etiketten nebeneinander; ImageableArea laut PPD
   # 4,08 4,32 69,12 65,28 pt, Mitte bei 36 pt → je Etikett 9,5 × 20,5 mm, hochkant, Schrift waagerecht (am LW 320
   # geprüft). Übrige Dymo-Formate: Druckbereich unbekannt → vorsichtig 2 mm Rand; Etikett quer angeordnet und um 90°
   # gedreht auf die hochkant liegende Seite gesetzt.
   # pages as in the CUPS PPD; content only inside the imageable area plus 0.5 mm.
   # Mac-App 0.9.4: code_breit_ok – Hinweis „Code breiter als der halbe Durchmesser“ bleibt still (11353 ist für
   # AAA/AAAA gedacht, Code ~8 mm + Nummer ist dort Absicht). / the "code wider than half the diameter" note stays
   # quiet (11353 is meant for AAA/AAAA, a ~8 mm code + number is intended there).
   "dymo11353": dict(name=T.KText("vm093c.eb_11353"), art="einzel", b=9.5, h=20.5,
                     modul_min=0.25, seite=(25.4, 25.4), plaetze=[(1.95, 2.87), (13.9, 2.87)], ppd="w72h72",
                     drehen=False, text_quer=True, code_breit_ok=True),
   "dymo11355": dict(name="Dymo LabelWriter 11355 – 51 × 19 mm", art="einzel", b=46.8, h=15.05, modul_min=0.25,
                     seite=(19.05, 50.8), plaetze=[(2.0, 2.0)], ppd="w54h144"),
   "dymo11352": dict(name="Dymo LabelWriter 11352 – 54 × 25 mm", art="einzel", b=50.3, h=21.4, modul_min=0.25,
                     seite=(25.4, 54.3), plaetze=[(2.0, 2.0)], ppd="w72h154"),
   "dymo11354": dict(name="Dymo LabelWriter 11354 – 57 × 32 mm", art="einzel", b=57.0, h=32.0, modul_min=0.25),
   "dymo99010": dict(name="Dymo LabelWriter 99010 – 89 × 28 mm", art="einzel", b=85.0, h=23.9, modul_min=0.25,
                     seite=(27.9, 89.0), plaetze=[(2.0, 2.0)], ppd="w79h252.2"),
   # Mac-App 0.6.0: weitere Drucker (ungetestet, Maße laut Hersteller, 2 mm Sicherheitsrand)
   # more printers (untested, sizes per manufacturer, 2 mm safety margin)
   "ql11204": dict(name="Brother QL, DK-11204 – 17 × 54 mm", art="einzel", b=50.0, h=13.0, modul_min=0.25,
                   seite=(17.0, 54.0), plaetze=[(2.0, 2.0)], ppd="17x54"),
   "ql11209": dict(name="Brother QL, DK-11209 – 29 × 62 mm", art="einzel", b=58.0, h=25.0, modul_min=0.25,
                   seite=(29.0, 62.0), plaetze=[(2.0, 2.0)], ppd="29x62"),
   "zebra51x25": dict(name=T.KText("vm093c.eb_zoll"), art="einzel", b=47.0, h=21.0, modul_min=0.25),
   "zebra57x32": dict(name=T.KText("vm093c.eb_thermo57"), art="einzel", b=53.0, h=28.0, modul_min=0.25),
   "zebra25x13": dict(name=T.KText("vm093c.eb_thermo25"), art="einzel", b=22.0, h=10.0, modul_min=0.25),
   "bogen:L4730": dict(name=T.KText("vm093c.eb_bogen_l4730"), art="bogen", fmt="L4730"),
   "bogen:L4731": dict(name=T.KText("vm093c.eb_bogen_l4731"), art="bogen", fmt="L4731"),
   "bogen:3666": dict(name=T.KText("vm093c.eb_bogen_3666"), art="bogen", fmt="3666"),
   "bogen:3667": dict(name=T.KText("vm093c.eb_bogen_3667"), art="bogen", fmt="3667"),
   "bogen:3474": dict(name=T.KText("vm093c.eb_bogen_3474"), art="bogen", fmt="3474"),
   "bogen:frei": dict(name=T.KText("vm093c.eb_bogen_frei"), art="bogen", fmt=None),
   "frei": dict(name=T.KText("vm093c.eb_frei"), art="frei"),
}

# Druckervorgaben: wählt je Bauform Etikett und Art passend zu einem bestimmten Drucker.
# printer presets: choose label and kind per cell size for a given printer.
DRUCKER = {
   "dymo320": dict(name="Dymo LabelWriter 320 (300 dpi)", dpi=300, zuordnung={
      "AAAA": ("dymo11353", "wickel"), "AAA": ("dymo11353", "wickel"), "AA": ("dymo11355", "wickel"),
      "SubC": ("dymo11352", "wickel"), "C": ("dymo11352", "wickel"), "D": ("dymo11352", "wickel"),
      "18650": ("dymo11352", "wickel"), "21700": ("dymo11352", "wickel"), "9V": ("dymo11352", "wickel"),
      "Pack": ("dymo99010", "flach")}),
}
# Mac-App 0.6.0: weitere Drucker (ungetestet). „sprache“: pdf (über CUPS bzw. Windows-Treiber) oder zpl (roh).
# more printers (untested). "sprache": pdf (via CUPS/Windows driver) or zpl (raw).
_DYMO_ZUORDNUNG = dict(DRUCKER["dymo320"]["zuordnung"])
DRUCKER.update({
   "dymo4xx": dict(name="Dymo LabelWriter 400/450 (300 dpi)", dpi=300, zuordnung=_DYMO_ZUORDNUNG),
   "dymo5xx": dict(name=T.KText("vm093c.eb_dymo550"), dpi=300,
                   zuordnung=_DYMO_ZUORDNUNG),
   "brother_ql": dict(name="Brother QL-500/570/700/800 (300 dpi)", dpi=300, zuordnung={
      "AAAA": ("ql12", "wickel"), "AAA": ("ql12", "wickel"), "AA": ("ql11204", "wickel"),
      "SubC": ("ql11209", "wickel"), "C": ("ql11209", "wickel"), "D": ("ql11209", "wickel"),
      "18650": ("ql11209", "wickel"), "21700": ("ql11209", "wickel"), "9V": ("ql29", "wickel"),
      "Pack": ("ql62", "flach")}),
   "ptouch": dict(name=T.KText("vm093c.eb_ptouch"), dpi=180, zuordnung={
      "AAAA": ("ptouch9", "wickel"), "AAA": ("ptouch9", "wickel"), "AA": ("ptouch12", "wickel"),
      "SubC": ("ptouch12", "wickel"), "C": ("ptouch18", "wickel"), "D": ("ptouch18", "wickel"),
      "18650": ("ptouch12", "wickel"), "21700": ("ptouch18", "wickel"), "9V": ("ptouch12", "wickel"),
      "Pack": ("ptouch18", "flach")}),
   "zebra203": dict(name=T.KText("vm093c.eb_zebra203"), dpi=203, sprache="zpl", zuordnung={
      "AAAA": ("zebra25x13", "fahne"), "AAA": ("zebra25x13", "fahne"), "AA": ("zebra51x25", "wickel"),
      "SubC": ("zebra51x25", "wickel"), "C": ("zebra57x32", "wickel"), "D": ("zebra57x32", "wickel"),
      "18650": ("zebra51x25", "wickel"), "21700": ("zebra57x32", "wickel"), "9V": ("zebra51x25", "wickel"),
      "Pack": ("zebra57x32", "flach")}),
   "zebra300": dict(name=T.KText("vm093c.eb_zebra300"), dpi=300, sprache="zpl", zuordnung={}),
   "a4": dict(name=T.KText("vm093c.eb_a4drucker"), dpi=300, zuordnung={
      bf: ("bogen:3666", "fahne" if bf in ("AAAA", "AAA") else "wickel") for bf in
      ("AAAA", "AAA", "AA", "SubC", "C", "D", "18650", "21700", "9V")}),
})
DRUCKER["zebra300"]["zuordnung"] = DRUCKER["zebra203"]["zuordnung"]


def medium_aus_ppd(name):
   """Mac-App 0.6.0: Etikett aus einem PPD-Seitennamen (beliebiger CUPS-/Windows-Drucker): „w72h154“ (Punkt),
   „Custom.50x25mm“ oder „62x29“ (mm). Druckbereich unbekannt → 2 mm Rand. Liefert den MEDIEN-Schlüssel oder None.
   label from a PPD page name (any printer); unknown imageable area → 2 mm margin. Returns the MEDIEN key or None."""
   import re as _re
   t = str(name or "").strip()
   m = _re.match(r"^w(\d+(?:\.\d+)?)h(\d+(?:\.\d+)?)$", t)
   if m:
      pw, ph = float(m.group(1)) / 72 * 25.4, float(m.group(2)) / 72 * 25.4
   else:
      m = _re.match(r"^(?:Custom\.)?(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(?:mm)?$", t, _re.I)
      if not m:
         return None
      pw, ph = float(m.group(1)), float(m.group(2))
   if min(pw, ph) < 8 or max(pw, ph) > 300:
      return None
   key = "ppd:" + t
   if key not in MEDIEN:
      quer = pw >= ph
      MEDIEN[key] = dict(name=T.KText("c_etiketten_bauform.aus_treiber") % (t, pw, ph), art="einzel",
                         b=(pw if quer else ph) - 4.0, h=(ph if quer else pw) - 4.0, modul_min=0.25,
                         seite=(round(pw, 2), round(ph, 2)), plaetze=[(2.0, 2.0)], ppd=t, drehen=not quer)
   return key


def ppd_hinweis(medium, warteschlange="DYMO_LabelWriter_320"):
   """Befehl zum Drucken eines PDFs in exakter Größe mit CUPS (nur als Text, nichts wird ausgeführt).
   CUPS command to print an exact-size PDF (text only, nothing is run)."""
   m = MEDIEN.get(medium, {})
   if not m.get("ppd"):
      return ""
   return T.kennung('lp -d %s -o PageSize=%s "<Datei>.pdf"') % (warteschlange, m["ppd"])


def drucker_vorgabe(drucker, bauform):
   """(medium, art) für Drucker und Bauform oder None. / (media, kind) for printer and cell size or None."""
   d = DRUCKER.get(drucker)
   return d["zuordnung"].get(bauform) if d else None


FELDER = (("nummer", T.KText("vm093c.et_eigene_nummer")), ("name", "Name/Bezeichnung"), ("kapazitaet", T.KText("c_etiketten_bauform.nennkapazitaet")),
          ("gemessen", T.KText("detail.kapazitaet_gemessen")), ("kaufdatum", T.KText("detail.kaufdatum")), ("typ",
                                                                                                            T.KText("c_etiketten_bauform.akkutyp")),
          # Mac-App 0.8.10: Einsatzort auf Wunsch (ab Werk nicht gewählt, fällt bei Platzmangel zuerst weg)
          # 0.8.10: place of use on request (not chosen by default, dropped first when space is short)
          ("einsatzort", T.KText("c_etiketten_bauform.einsatzort")))
STD_FELDER = ("nummer", "name", "kapazitaet", "gemessen")
# Mac-App 0.6.0: ab Werk IMMER DataMatrix mit kurzem Inhalt „AW:<Nummer>“ auf allen Größen (große Etiketten: größer
# gedruckt); QR nur als Einstellung. „auto“ bleibt als Schlüssel für alte Einstellungen und bedeutet jetzt DataMatrix.
# from 0.6.0 always DataMatrix with the short content "AW:<number>"; QR only as a setting.
CODES = (("auto", T.KText("vm093c.eb_datamatrix")), ("qr", "QR-Code"), ("kein", T.KText("vm093c.eb_kein_code")))
INHALTE = (("auto", T.KText("vm093c.eb_kurz")), ("lang", T.KText("vm093c.eb_lang")),
           ("kurz", T.KText("vm093c.eb_nur_nummer")))
KURZ_PRAEFIX = "AW:"
DPI_STANDARD = 300                # wenn Medium/Drucker nichts sagt / if media/printer gives nothing

STANDARD = dict(bauform="AA", art="wickel", medium="ptouch12", frei_b=50.0, frei_h=20.0, fahne_b=20.0,
                fahne_h=12.0, flach_b=40.0, flach_h=20.0, felder=list(STD_FELDER), code="auto", inhalt="auto",
                falz=True,
                # Mac-App 0.9.3: „FT“ auf Etiketten von Flachkopf-Akkus (ab Werk an; erscheint nur bei markierten Akkus)
                # 0.9.3: "FT" on labels of flat-top batteries (on by default; appears only on marked batteries)
                ft=True,
                # Mac-App 0.9.4: Akkunummer immer in Klarschrift (Vorrang vor allen anderen Feldern; der Code wird dafür
                # verkleinert, nur wenn er dann unlesbar wäre, weggelassen)
                # 0.9.4: battery number always in plain text (wins over all other fields; the code is shrunk for it and
                # left out only if it would become unreadable)
                nummer_immer=True)
NUMMER_MIN_MM = 2.5        # Mac-App 0.9.4: kleinste Zeilenhöhe der Nummer bei „immer in Klarschrift“ / smallest number line
NUMMER_KLEIN_MM = 4.5      # Mac-App 0.9.4: Nummer unter dem Code auf kleinen Etiketten (11353: ~4 mm) / number under the code
KLEIN_FLAECHE_MM2 = 300.0  # Mac-App 0.9.4: Stanzetiketten darunter gelten als klein (11353: 9,5 × 20,5) / small die-cut labels


def ist_klein(medium):
   """Mac-App 0.9.4: kleines Stanzetikett (11353, Zebra 25 × 13 …)? Dann ab Werk nur Code + Nummer.
   0.9.4: small die-cut label (11353, Zebra 25 × 13 …)? Then code + number only by default."""
   m = MEDIEN.get(medium) or {}
   return m.get("art") == "einzel" and float(m.get("b") or 99) * float(m.get("h") or 99) < KLEIN_FLAECHE_MM2


def felder_vorgabe(medium):
   """Mac-App 0.9.4: Felder ab Werk je Etikettengröße: klein → nur die Nummer (neben dem Code), sonst wie bisher.
   0.9.4: factory fields per label size: small → the number only (next to the code), else as before."""
   return ["nummer"] if ist_klein(medium) else list(STD_FELDER)


# --------------------------------------------------------------------------- Maße / dimensions
def umfang(bauform):
   """Umfang in mm (Rundzelle π·d, 9 V aus den Seiten, Pack: Kabel).
   circumference in mm (round cell π·d, 9 V from the sides, pack: cable)."""
   b = BAUFORMEN[bauform]
   return float(b["umfang"]) if b.get("umfang") else math.pi * b["d"]


def wickel_hoehe(bauform):
   """Etikettenhöhe beim Wickeln: die Länge ohne Pole (vorsichtig knapp), None ohne Länge.
   label height when wrapping: the length without the poles (kept short), None without a length."""
   b = BAUFORMEN[bauform]
   if not b.get("l"):
      return None
   return round(b["l"] - b.get("pol", POL_ABZUG), 1)


def code_max(bauform, art):
   """Größte Codeseite, damit der Code auf der Rundung noch lesbar bleibt (halber Durchmesser; 9 V: Seitenfläche).
   largest code side still readable on the curved surface."""
   b = BAUFORMEN[bauform]
   if art != "wickel" or b.get("pack"):
      return 1e9
   if b.get("seite"):
      return b["seite"] - 2.0
   return 0.5 * b["d"]


def ideal(bauform, art, cfg=None):
   """Ideale Etikettengröße (b, h) in mm für Bauform und Art. / ideal label size for cell size and kind."""
   cfg = dict(STANDARD, **(cfg or {}))
   b = BAUFORMEN[bauform]
   if art == "fahne":
      return round(umfang(bauform) + 2 * cfg["fahne_b"], 1), float(cfg["fahne_h"])
   if art == "flach" or b.get("pack"):
      return float(cfg["flach_b"]), float(cfg["flach_h"])
   return round(umfang(bauform), 1), wickel_hoehe(bauform)


def arten(bauform):
   """Erlaubte Etikettenarten je Bauform (Packs flach oder Fahne, Zellen Wickel oder Fahne).
   allowed label kinds per cell size (packs flat or flag, cells wrap or flag)."""
   if BAUFORMEN[bauform].get("pack"):
      return ("flach", "fahne")
   return ("wickel", "fahne")


def groesse(cfg):
   """(b, h, hinweise, medium_art) des Etiketts für die Einstellungen cfg. / label size and hints."""
   cfg = dict(STANDARD, **(cfg or {}))
   bf, art, m = cfg["bauform"], cfg["art"], MEDIEN[cfg["medium"]]
   ib, ih = ideal(bf, art, cfg)
   hinweise = []
   if m["art"] == "endlos":
      b, h = ib, min(ih, m["druckhoehe"])
      if h < ih - 0.05:
         if art == "wickel":
            hinweise.append(T.KText("vm093b.band_hoehe") % (_z(h), _z(ih)))
         else:
            hinweise.append(T.KText("vm093b.hoehe_gekuerzt") % _z(h))
   elif m["art"] == "einzel":
      b, h = m["b"], m["h"]
   elif m["art"] == "bogen":
      f = _bogenformat(cfg)
      b, h = f["b"], f["h"]
   else:
      b, h = float(cfg["frei_b"]), float(cfg["frei_h"])
   if m["art"] in ("einzel", "bogen", "frei") and art == "wickel":
      u = umfang(bf)
      if b < u * 0.9:
         hinweise.append(T.KText("vm093b.nicht_herum") % (_z(b), _z(u)))
      elif b > u * 1.15:
         hinweise.append(T.KText("vm093b.laenger_umfang") % _z(u))
      wh = wickel_hoehe(bf)
      if wh and h > wh + 0.5:
         hinweise.append(T.KText("vm093b.hoeher_mantel") % _z(wh))
   if art == "fahne" and m["art"] in ("einzel", "bogen") and b < ib - 0.5:
      hinweise.append(T.KText("vm093b.fahne_kurz") % (BAUFORMEN[bf]["name"], _z(ib)))
   return round(b, 2), round(h, 2), hinweise, m["art"]


def _bogenformat(cfg):
   """Bogenformat des Mediums: festes Format aus etiketten_formate oder eigene Bogenmaße aus der Einstellung.
   sheet format of the medium: a fixed format from etiketten_formate or custom sheet sizes from the settings."""
   from . import etiketten_formate as EF
   m = MEDIEN[cfg["medium"]]
   if m.get("fmt"):
      return EF.FORMATE[m["fmt"]]
   g = cfg.get("bogen") or {}
   return EF.format_frei(g.get("b", 38.0), g.get("h", 21.2), A4, g.get("spalten", 5), g.get("zeilen", 13),
                         g.get("links", 10.0), g.get("oben", 10.7), g.get("abstand_x", 0.0), g.get("abstand_y", 0.0))


def _z(x):
   return ("%.1f" % x).replace(".", ",").replace(",0", "")


# --------------------------------------------------------------------------- Code / code
def kennung(nummer):
   """Wie etiketten.kennung (ohne Qt). / like etiketten.kennung (without Qt)."""
   return "akkuwerkzeug://akku/" + urllib.parse.quote(str(nummer).strip(), safe="")


def code_art():
   """Mac-App 0.6.0: Einstellung Etiketten → Code-Art: "auto" (= DataMatrix, Standard) oder "qr".
   label setting code type: "auto" (= DataMatrix, default) or "qr"."""
   try:
      from .alcconfig import ALCCONFIG
      w = ALCCONFIG.get("pyalc7t", "etiketten_code", "auto")
   except Exception:
      w = "auto"
   return w if w in ("auto", "qr") else "auto"


def kennung_kurz(nummer):
   """Mac-App 0.6.0: kurzer Code-Inhalt „AW:<Nummer>“ (ergibt etwa 12×12 bis 14×14 Module). / short code content."""
   return KURZ_PRAEFIX + str(nummer).strip()


def code_waehlen(nummer, seite_mm, code="auto", inhalt="auto", modul_min=None):
   """Code für eine Codeseite wählen. Liefert dict(typ, text, matrix, ruhe, modul) oder None (kein Code).
   Reihenfolge automatisch: QR mit Kennung → DataMatrix mit Kennung → DataMatrix nur Nummer; genommen wird der erste
   mit Modul ≥ MIN_MODUL_MM, sonst der mit den größten Modulen.
   choose a code for the given side; first candidate with module ≥ MIN_MODUL_MM, else the largest modules."""
   if code == "kein" or seite_mm <= 0:
      return None
   modul_min = modul_min or MIN_MODUL_MM
   lang, aw, nur = kennung(nummer), kennung_kurz(nummer), str(nummer).strip()
   typ = "qr" if code == "qr" or (code == "auto" and code_art() == "qr") else "dm"
   text = {"lang": lang, "kurz": nur}.get(inhalt, aw)
   # Ein Inhalt für alle Größen; paßt der lange Inhalt nicht, als Rückfall der kurze / one content for all sizes
   reihe = [(typ, text)] + ([(typ, aw)] if text == lang else [])
   bestes = None
   for typ, text in reihe:
      if typ == "qr":
         m, ruhe = None, QR_RUHEZONE
         for ecc in "HQML":
            try:
               mm = qrcode_mini.matrix(text, ecc)
            except ValueError:
               continue
            m = mm
            if seite_mm / (len(mm) + 2 * ruhe) >= modul_min:
               break
         if m is None:
            continue
      else:
         try:
            m = datamatrix_mini.matrix(text)
         except ValueError:
            continue
         ruhe = datamatrix_mini.RUHEZONE
      modul = seite_mm / (len(m) + 2 * ruhe)
      k = dict(typ=typ, text=text, matrix=m, ruhe=ruhe, modul=modul)
      if modul >= modul_min:
         return k
      if bestes is None or modul > bestes["modul"]:
         bestes = k
   return bestes


# --------------------------------------------------------------------------- Inhalt / content
def _englisch():
   """Mac-App 0.9.3: True, wenn die Programmsprache nicht Deutsch ist (Etikettentexte, Dezimalzeichen).
   0.9.3: True if the program language is not German (label texts, decimal mark)."""
   try:
      from . import texte as _T
      return _T.sprache() != "de"
   except Exception:
      _plog.debug("_englisch: Sprachabfrage", exc_info=True)
      return False


def _wort(text):
   """Mac-App 0.9.3: kurzer Etikettentext in der Programmsprache (Katalog). / short label text in the program language."""
   try:
      from . import texte as _T
      return _T.uebersetzen(text)
   except Exception:
      _plog.debug("_wort: Übersetzung", exc_info=True)
      return text


def _mah(ah):
   # Mac-App 0.9.3: Dezimalzeichen nach Programmsprache / decimal mark per program language
   if ah < 10:
      return "%d mAh" % round(ah * 1000)
   t = "%.1f" % ah
   return "%s Ah" % (t if _englisch() else t.replace(".", ","))


def werte(nummer, felder, daten=None):
   """[(feld, text)] in der gewählten Reihenfolge; leere Felder entfallen. daten: dict zum Testen/Vorschau, sonst aus
   der Akkudatenbank. / [(field, text)] in the chosen order; empty fields are skipped."""
   if daten is None:
      daten = akkudaten(nummer)
   aus = []
   for f in felder:
      t = ""
      if f == "nummer":
         t = str(nummer)
      elif f == "name":
         t = daten.get("name") or ""
      elif f == "kapazitaet" and daten.get("cnenn"):
         t = _mah(daten["cnenn"])
      elif f == "gemessen" and daten.get("gemessen"):
         t = _wort("gem.") + " " + _mah(daten["gemessen"]) + ((" " + daten["gemessen_am"]) if daten.get("gemessen_am") else "")
      elif f == "kaufdatum" and daten.get("kaufdatum"):
         t = _wort(T.KText("vm093e.et_kauf")) + " " + daten["kaufdatum"]
      elif f == "typ":
         t = daten.get("typ") or ""
      elif f == "einsatzort":
         t = daten.get("einsatzort") or ""
      if t:
         aus.append((f, t))
   return aus


def ft_einfuegen(texte, cfg, daten):
   """Mac-App 0.9.3: „FT“ vorn an die Kapazitätszeile setzen („FT 2.000 mAh“), wenn eingeschaltet (cfg „ft“) und der
   Akku als Flachkopf markiert ist (daten „flachkopf“) – keine eigene Zeile mehr, damit auf kleinen Etiketten (11353)
   nicht der Name verdrängt wird. Gibt es keine Kapazitätszeile (Feld abgewählt oder Kapazität unbekannt), bleibt
   „FT“ als eigene kurze Zeile hinter der Nummer, damit das Merkmal nicht verlorengeht. Sonst unverändert.
   0.9.3: put "FT" in front of the capacity line ("FT 2.000 mAh") if switched on and the battery is marked as flat
   top – no separate line any more so the name is not pushed off small labels (11353). Without a capacity line
   (field deselected or capacity unknown) "FT" stays a short line of its own after the number so the mark is not
   lost. Otherwise unchanged."""
   if not (cfg.get("ft", True) and (daten or {}).get("flachkopf")):
      return texte
   texte = list(texte)
   k = next((j for j, (f, _t) in enumerate(texte) if f == "kapazitaet"), None)
   if k is not None:
      texte[k] = ("kapazitaet", FT_TEXT + " " + texte[k][1])
      return texte
   i = next((j + 1 for j, (f, _t) in enumerate(texte) if f == "nummer"), 0)
   texte.insert(i, ("flachkopf", FT_TEXT))
   return texte


def akkudaten(nummer):
   """Felder aus der Akkudatenbank (funktioniert auch ohne Qt). / fields from the battery database."""
   d = {}
   try:
      from . import akkudb
      a = akkudb.akku(nummer)
      if a is None:
         return d
      d["name"] = a["bezeichnung"] or a["vname"] or ""
      d["vorlage"] = a["vname"] or ""            # Mac-App 0.9.3: für bauform_vorschlag / for bauform_vorschlag
      d["cnenn"] = a["cnenn"]
      kd = (a["kaufdatum"] if "kaufdatum" in a.keys() else "") or ""
      if len(kd) >= 7 and kd[4] == "-":
         kd = "%s/%s" % (kd[5:7], kd[:4])
      d["kaufdatum"] = kd
      ch = (a["chemie"] or "") if "chemie" in a.keys() else ""
      if not ch and a["akkutyp"] is not None:
         from .alccore import dict_akku_typ
         ch = dict_akku_typ.get(a["akkutyp"], "")
      if ch and "lsd" in a.keys() and a["lsd"]:
         ch += " LSD"
      d["typ"] = ch
      d["bauform"] = (a["bauform"] if "bauform" in a.keys() else "") or ""
      d["einsatzort"] = (a["einsatzort"] if "einsatzort" in a.keys() else "") or ""
      from . import flachkopf as FK
      d["flachkopf"] = FK.von_zeile(a)          # Mac-App 0.9.3 / 0.9.3
      g, am = akkudb.gemessene_kapazitaet(nummer)
      if g:
         d["gemessen"] = g
         d["gemessen_am"] = ("%s/%s" % (am[5:7], am[2:4])) if am and len(am) >= 10 else ""
   except Exception:
      _plog.exception("akkudaten: Etikett wird mit unvollständigen Daten gedruckt")
   return d


# Mac-App 0.9.3 (N7): Bauform-Texte, wie sie Akkutyp-Fenster und Schnellvorlagen speichern („9V-Block“,
# „AA (Mignon)“, „Akkupack“ …), und Alltagsnamen → Schlüssel. Vorher kannte bauform_vorschlag nur die Texte der
# Akkuvorlagen-Dateien, ein 9-V-Block aus den Schnellvorlagen bekam deshalb „AA (Mignon)“.
# 0.9.3 (N7): cell size texts as stored by the battery type window and quick templates ("9V-Block", "AA (Mignon)",
# "Akkupack" …) and everyday names → key. Before, bauform_vorschlag only knew the texts of the template files, so a
# 9 V block from the quick templates got "AA (Mignon)".
_BAUFORM_NAMEN = {"9vblock": "9V", "9v": "9V", "eblock": "9V", "6f22": "9V", "6lr61": "9V", "6hr61": "9V",
                  "pp3": "9V", "mignon": "AA", "micro": "AAA", "mikro": "AAA", "mini": "AAAA", "baby": "C",
                  "mono": "D", "subc": "SubC", "akkupack": T.kennung("Pack"), "pack": T.kennung("Pack"), "bleiakku": T.kennung("Pack"),
                  "hr6": "AA", "lr6": "AA", "hr03": "AAA", "lr03": "AAA", "hr14": "C", "lr14": "C", "hr20": "D",
                  "lr20": "D"}
# eindeutige Wörter im Namen eines Akkus (nur als letzter Rückgriff) / unambiguous words in a battery's name
_RE_NAME_BAUFORM = ((re.compile(r"\b(?:9[\s-]?V[\s-]?Block|E[\s-]?Block|6F22|6[HL]R61)\b", re.I), "9V"),
                    (re.compile(r"\bMignon\b", re.I), "AA"), (re.compile(r"\bMi[ck]ro\b", re.I), "AAA"),
                    (re.compile(r"\bBaby\b", re.I), "C"), (re.compile(r"\bMono\b", re.I), "D"))


def bauform_schluessel(text):
   """Mac-App 0.9.3: Bauform-Schlüssel (BAUFORMEN) aus einem gespeicherten Bauform-Text oder None.
   0.9.3: cell size key (BAUFORMEN) from a stored cell size text, or None."""
   t = (text or "").strip()
   if not t:
      return None
   if t in BAUFORM_AUS_VORLAGE:
      return BAUFORM_AUS_VORLAGE[t]
   kern = t.split("(")[0].strip()                  # „AA (Mignon)“ → „AA“
   if kern in BAUFORM_AUS_VORLAGE:
      return BAUFORM_AUS_VORLAGE[kern]
   for teil in (t, kern) + tuple(x.strip() for x in t[len(kern):].strip("() ").split(",") if x.strip()):
      k = re.sub(r"[\s\-_/.]", "", teil.lower())
      if k in _BAUFORM_NAMEN:
         return _BAUFORM_NAMEN[k]
   return None


def bauform_vorschlag(nummer):
   """Bauform-Schlüssel aus der Bauform des Akkus bzw. seiner Vorlage, sonst aus eindeutigen Wörtern im Namen
   (9-V-Block, Mignon …), sonst None (dann gilt die Vorgabe AA). Mac-App 0.9.3: auch „9V-Block“, „AA (Mignon)“ …
   cell size key from the battery's (template's) cell size, else from unambiguous words in the name, else None
   (then the default AA applies). 0.9.3: also "9V-Block", "AA (Mignon)" …"""
   d = akkudaten(nummer)
   k = bauform_schluessel(d.get("bauform", ""))
   if k:
      return k
   for name in (d.get("name", ""), d.get("vorlage", "")):
      for rx, schl in _RE_NAME_BAUFORM:
         if name and rx.search(name):
            return schl
   return None


def serie(praefix, start, anzahl, stellen=0):
   """Laufende Nummern, z. B. serie("E-", 1, 3, 3) → E-001, E-002, E-003. / running numbers."""
   return ["%s%s" % (praefix or "", str(int(start) + i).zfill(int(stellen or 0))) for i in range(max(0, int(anzahl)))]


def nummern_text(text):
   return [t for t in re.split(r"[,;\s]+", text or "") if t]


# --------------------------------------------------------------------------- Anordnung / layout
def _block(w, h, nummer, texte, cfg, cmax):
   """Code und Textzeilen in einem Rechteck w×h (Ursprung 0,0, ohne Drehung).
   code and text lines in a w×h rectangle (origin 0,0, unrotated). Returns (items, code, dropped)."""
   m = max(0.4, min(1.0, 0.06 * min(w, h)))
   items, code = [], None
   tx, ty, tw, th = m, m, w - 2 * m, h - 2 * m
   quer = w >= h
   # Mac-App 0.9.4: „Nummer immer in Klarschrift“ – Platz für die Nummer zuerst freihalten; kompakt = nur Nummer (und
   # FT) unter dem Code, als Gruppe mittig (11353: Code oben ~8 mm, Nummer darunter ~4 mm)
   # 0.9.4: "number always in plain text" – keep room for the number first; compact = number (and FT) only below the
   # code, centred as a group (11353: code on top ~8 mm, number below ~4 mm)
   nr_vorrang = bool(cfg.get("nummer_immer")) and any(f == "nummer" for f, _t in texte)
   kompakt = (not quer and cfg["code"] != "kein" and bool(texte)
              and all(f in ("nummer", "flachkopf") for f, _t in texte))
   code_weg = False
   if cfg["code"] != "kein":
      cmax_hart = min((h if quer else w) - 2 * m, 0.55 * (w if quer else h))
      if kompakt:
         cmax_hart = min(w - 2 * m, h - 3 * m - NUMMER_KLEIN_MM * len(texte))
      s = min(cmax_hart, cmax if not kompakt else 1e9)
      gedeckelt = False
      if nr_vorrang:
         nr_text = next(t for f, t in texte if f == "nummer")
         platz = (max(3.0, len(nr_text) * 0.62 * NUMMER_MIN_MM) if quer else NUMMER_MIN_MM)
         grenze = (w if quer else h) - 3 * m - platz
         if grenze < s:
            # die weiche Rundungsgrenze darf den Code danach nicht über die Nummer wachsen lassen
            # the soft curvature limit must not grow the code over the number afterwards
            s, gedeckelt = grenze, True
            cmax_hart = min(cmax_hart, grenze)
      if kompakt and s > cmax and art_ist_wickel(cfg):
         gedeckelt_rund = True
      else:
         gedeckelt_rund = False
      code = code_waehlen(nummer, s, cfg["code"], cfg["inhalt"], cfg.get("modul_min")) if s > 1.0 else None
      # Rundungsgrenze ist weich: reicht sie nicht für die Mindestmodulgröße, darf der Code größer werden, solange
      # das Etikett Platz hat. / the curvature limit is soft: grow the code up to the label space if needed.
      mm = cfg.get("modul_min") or MIN_MODUL_MM
      if code and code["modul"] < mm and s < cmax_hart:
         noetig = mm * (len(code["matrix"]) + 2 * code["ruhe"])
         s2 = min(noetig, cmax_hart)
         if s2 > s:
            s = s2
            code = code_waehlen(nummer, s, cfg["code"], cfg["inhalt"], mm)
            if code and s > cmax:
               code["gewoelbt"] = True
      if gedeckelt and (code is None or code["modul"] < mm - 0.01):
         # Mac-App 0.9.4: Nummer hat Vorrang – ein dafür unlesbar kleiner Code entfällt / number wins, unreadable code goes
         code, code_weg = None, True
      if code and gedeckelt_rund:
         code["gewoelbt"] = True
      if code:
         s = _auf_druckpunkte(code, s, cfg)
         if quer:
            cx, cy = m, (h - s) / 2
            tx, tw = m + s + m, w - s - 3 * m
         else:
            cx, cy = (w - s) / 2, m
            ty, th = m + s + m, h - s - 3 * m
         items.append(dict(art="code", x=cx, y=cy, s=s, **code))
   gewicht = [1.6 if f == "nummer" else 1.0 for f, _ in texte]
   weg = ["code"] if code_weg else []
   texte = list(texte)
   if tw < 3.0 or th < MIN_TEXT_MM:
      return items, code, weg + [f for f, _ in texte]
   if texte and th / sum(gewicht) < MIN_TEXT_MM and tw >= 30.0:
      items, code, w2 = _spalten(items, code, tx, ty, tw, th, texte)
      return items, code, weg + w2
   while texte and th / sum(gewicht) < MIN_TEXT_MM:
      # Mac-App 0.6.0: nach Priorität weglassen: Nummer > Kapazität > Typ > Name > Datum
      # drop by priority: number > capacity > type > name > date
      # Mac-App 0.9.4: bei „Nummer immer“ bleibt die Nummer als letzte stehen / with "number always" it stays last
      if nr_vorrang and len(texte) == 1 and texte[0][0] == "nummer":
         break
      i = max(range(len(texte)), key=lambda j: (PRIORITAET.get(texte[j][0], 9), j))
      weg.insert(0, texte.pop(i)[0]); gewicht.pop(i)
   if texte:
      basis = min(th / sum(gewicht), MAX_TEXT_MM)
      hoehen = [min(basis * g, MAX_NUMMER_MM if f == "nummer" else MAX_TEXT_MM) for (f, _), g in zip(texte, gewicht)]
      if kompakt and code:
         # Mac-App 0.9.4: Code und Nummer als Gruppe mittig, Nummer bescheiden (~4 mm) / code and number centred
         hoehen = [min(hh, NUMMER_KLEIN_MM) for hh in hoehen]
         gruppe = code_s(items) + m + sum(hoehen)
         y0 = max(m, (h - gruppe) / 2)
         for it in items:
            if it["art"] == "code":
               it["y"] = y0
         y = y0 + code_s(items) + m
      else:
         y = ty + (th - sum(hoehen)) / 2
      for (f, t), hh in zip(texte, hoehen):
         items.append(dict(art="text", x=tx, y=y, b=tw, h=hh, text=t, feld=f, fett=f == "nummer", rot=0))
         y += hh
   return items, code, weg


def code_s(items):
   """Mac-App 0.9.4: Kantenlänge des Codes unter den Elementen (0 ohne Code). / code side among the items."""
   return next((it["s"] for it in items if it["art"] == "code"), 0.0)


def art_ist_wickel(cfg):
   """Mac-App 0.9.4: Wickeletikett auf einer Rundzelle (Code auf der Rundung)? / wrap label on a round cell?"""
   b = BAUFORMEN.get(cfg.get("bauform")) or {}
   return cfg.get("art") == "wickel" and not b.get("pack") and not b.get("seite")


def dpi_fuer(cfg):
   """Druckerauflösung: Einstellung „dpi“, sonst Drucker-Vorgabe, sonst Medium, sonst 300.
   printer resolution: the "dpi" setting, else the printer default, else the medium, else 300."""
   try:
      return float(cfg.get("dpi") or DRUCKER.get(cfg.get("drucker") or "", {}).get("dpi")
                   or MEDIEN[cfg["medium"]].get("dpi") or DPI_STANDARD)
   except (KeyError, TypeError, ValueError):
      return float(DPI_STANDARD)


def _auf_druckpunkte(code, s, cfg):
   """Mac-App 0.6.0: Modul auf ganze Druckpunkte abrunden (kein Bitmap-Skalieren, gleichmäßige Module).
   Liefert die neue Kantenlänge; code["modul"] wird angepaßt. / round modules down to whole printer dots."""
   punkt = 25.4 / dpi_fuer(cfg)
   n = len(code["matrix"]) + 2 * code["ruhe"]
   punkte = int(code["modul"] / punkt + 1e-9)
   if punkte < 1:
      return s
   code["modul"] = punkte * punkt
   code["punkte"] = punkte
   return code["modul"] * n


def _spalten(items, code, tx, ty, tw, th, texte):
   """Breites, niedriges Feld (z. B. Endlosband): Nummer groß in der ersten Spalte, übrige Felder in Spalten daneben.
   wide, low area: number large in the first column, other fields in columns beside it."""
   weg = []
   x = tx
   rest = [(f, t) for f, t in texte if f != "nummer"]
   nr = [(f, t) for f, t in texte if f == "nummer"]
   if nr:
      hh = min(th, MAX_NUMMER_MM)
      bw = min(tw * 0.35, max(4.0, len(nr[0][1]) * 0.62 * hh))
      items.append(dict(art="text", x=x, y=ty + (th - hh) / 2, b=bw, h=hh, text=nr[0][1], feld="nummer", fett=True, rot=0))
      x += bw + 1.0
   zeilen = max(1, int(th // max(MIN_TEXT_MM, min(2.6, th))))
   hh = min(th / zeilen, MAX_TEXT_MM)
   sw = 22.0
   while rest and x + 8.0 <= tx + tw:
      breite = min(sw, tx + tw - x)
      for z in range(zeilen):
         if not rest:
            break
         f, t = rest.pop(0)
         items.append(dict(art="text", x=x, y=ty + (th - zeilen * hh) / 2 + z * hh, b=breite, h=hh, text=t, feld=f,
                           fett=False, rot=0))
      x += breite + 1.0
   weg = [f for f, _ in rest]
   return items, code, weg


def _verschieben(items, dx, dy):
   """Verschiebt Code- und Textelemente um dx/dy (mm), andere bleiben stehen. / moves code and text items by dx/dy (mm), others stay."""
   for it in items:
      if it["art"] in ("code", "text"):
         it["x"] += dx; it["y"] += dy
   return items


def _drehen(items, x0, y0, h):
   """Block aus einem gedrehten Rahmen (u entlang der Achse nach oben, v nach rechts) ins Etikett übertragen.
   Text liest dann von unten nach oben (rot = 90). / map items from the rotated frame into the label."""
   for it in items:
      u, v = it["x"], it["y"]
      if it["art"] == "code":
         it["x"], it["y"] = x0 + v, y0 + h - u - it["s"]
      else:
         it["x"], it["y"] = x0 + v, y0 + h - u     # Ankerpunkt unten links / anchor bottom left
         it["rot"] = 90
   return items


def anordnen(nummer, cfg, daten=None):
   """Etikett anordnen. Liefert dict(b, h, items, code, weg, hinweise).
   items: code (x, y, s, matrix, ruhe, typ), text (x, y, b, h, text, fett, rot; bei rot=90 ist (x, y) die untere linke
   Ecke und b die Länge entlang der Achse), linie (x1, y1, x2, y2). Alle Maße in mm.
   lay out one label; all sizes in mm."""
   cfg = dict(STANDARD, **(cfg or {}))
   b, h, hinweise, _ = groesse(cfg)
   cfg["modul_min"] = MEDIEN[cfg["medium"]].get("modul_min") or MIN_MODUL_MM
   bf, art = cfg["bauform"], cfg["art"]
   if daten is None:
      daten = akkudaten(nummer)
   texte = ft_einfuegen(werte(nummer, cfg["felder"], daten), cfg, daten)
   if cfg.get("nummer_immer") and not any(f == "nummer" for f, _t in texte):
      # Mac-App 0.9.4: Nummer immer in Klarschrift, auch wenn das Feld abgewählt ist / number always in plain text
      texte.insert(0, ("nummer", str(nummer)))
   items, code, weg = [], None, []
   if art == "fahne":
      fb = max(5.0, min(float(cfg["fahne_b"]), (b - 4.0) / 2))
      mitte = b - 2 * fb
      for x0 in (0.0, b - fb):
         it, c, w_ = _block(fb, h, nummer, texte, cfg, 1e9)
         items += _verschieben(it, x0, 0.0)
         code, weg = code or c, w_
      if cfg.get("falz", True) and mitte > 0:
         items.append(dict(art="linie", x1=fb, y1=0.0, x2=fb, y2=h))
         items.append(dict(art="linie", x1=b - fb, y1=0.0, x2=b - fb, y2=h))
   elif art == "wickel" and h >= 15.0 and not BAUFORMEN[bf].get("pack") and not MEDIEN[cfg["medium"]].get("text_quer"):
      # Text entlang der Achse (gerade Richtung), Code und Text mittig = Vorderseite
      # text along the axis (straight direction), code and text centred = front
      it, code, weg = _block(h, b, nummer, texte, cfg, code_max(bf, art))
      items = _drehen(it, 0.0, 0.0, h)
   else:
      it, code, weg = _block(b, h, nummer, texte, cfg, code_max(bf, art) if art == "wickel" else 1e9)
      items = it
   if code and code.get("gewoelbt") and not MEDIEN.get(cfg["medium"], {}).get("code_breit_ok"):
      hinweise.append(T.KText("vm093b.code_breit"))
   if code and code["modul"] < cfg["modul_min"] - 0.01:
      hinweise.append(T.KText("vm093b.code_klein")
                      % ("%.2f" % code["modul"]).replace(".", ","))
   if "code" in weg:
      weg = [f for f in weg if f != "code"]
      hinweise.append(T.KText("e094.code_weg_nummer"))
      code_weg = True
   else:
      code_weg = False
   if weg:
      namen = dict(FELDER, flachkopf=FT_TEXT)
      hinweise.append(T.KText("vm093b.kein_platz") % ", ".join(namen.get(f, f) for f in weg))
   return dict(b=b, h=h, items=items, code=code, weg=weg, hinweise=hinweise, code_weg=code_weg)


def felder_status(nummer, cfg, daten=None):
   """Mac-App 0.9.4: Vorschau-Markierung je Feld: {feld: "ok" | "weg" | "leer"} – „weg“ = paßt nicht auf das
   Etikett (in der Vorschau grau statt still weggelassen), „leer“ = keine Daten. Zusätzlich "code": "ok" | "weg" |
   "aus". / 0.9.4: preview marking per field: "weg" = does not fit (grey in the preview instead of silently dropped),
   "leer" = no data; plus "code"."""
   cfg = dict(STANDARD, **(cfg or {}))
   if daten is None:
      daten = akkudaten(nummer)
   lay = anordnen(nummer, cfg, daten)
   gezeigt = {it.get("feld") for it in lay["items"] if it["art"] == "text"}
   aus = {}
   for f in cfg["felder"]:
      if f in lay["weg"]:
         aus[f] = "weg"
      elif f in gezeigt:
         aus[f] = "ok"
      else:
         aus[f] = "leer"
   if cfg.get("nummer_immer") and "nummer" not in aus:
      aus["nummer"] = "ok" if "nummer" in gezeigt else "weg"
   aus["code"] = "aus" if cfg["code"] == "kein" else ("weg" if lay.get("code_weg") or not lay["code"] else "ok")
   return aus


# --------------------------------------------------------------------------- Zeichnen (Qt) / drawing (Qt)
def _qt():
   from PySide6 import QtCore, QtGui
   return QtCore, QtGui


def zeichnen(p, lay, k, ox=0.0, oy=0.0, rahmen=False):
   """Angeordnetes Etikett mit QPainter zeichnen; k = Gerätepixel je mm, (ox, oy) = linke obere Ecke in Pixeln.
   draw a laid-out label; k = device pixels per mm."""
   QtCore, QtGui = _qt()
   p.save()
   if rahmen:
      pen = QtGui.QPen(QtGui.QColor(170, 170, 170)); pen.setWidthF(0.1 * k); p.setPen(pen)
      p.setBrush(QtCore.Qt.NoBrush); p.drawRect(QtCore.QRectF(ox, oy, lay["b"] * k, lay["h"] * k))
   for it in lay["items"]:
      if it["art"] == "code":
         _code_zeichnen(p, ox + it["x"] * k, oy + it["y"] * k, it["s"] * k, it["matrix"], it["ruhe"])
      elif it["art"] == "linie":
         pen = QtGui.QPen(QtGui.QColor(150, 150, 150)); pen.setWidthF(0.15 * k); pen.setStyle(QtCore.Qt.DashLine)
         p.setPen(pen)
         p.drawLine(QtCore.QPointF(ox + it["x1"] * k, oy + it["y1"] * k), QtCore.QPointF(ox + it["x2"] * k, oy + it["y2"] * k))
      elif it["art"] == "text":
         bw, bh = it["b"] * k, it["h"] * k
         f = QtGui.QFont("Helvetica"); f.setBold(it["fett"])
         px = max(2, int(bh * 0.92))
         px_min = max(2, int(1.5 * k))   # kleiner als ≈ 4 pt wird gekürzt statt verkleinert / below ≈ 4 pt: elide
         while px > px_min:
            f.setPixelSize(px)
            fm = QtGui.QFontMetricsF(f, p.device())
            if fm.horizontalAdvance(it["text"]) <= bw and fm.height() <= bh * 1.05:
               break
            px = int(px * 0.92)
         f.setPixelSize(px)
         p.setFont(f); p.setPen(QtGui.QColor("black"))
         p.save()
         p.translate(ox + it["x"] * k, oy + it["y"] * k)
         if it["rot"] == 90:
            p.rotate(-90)
         fm = QtGui.QFontMetricsF(f, p.device())
         p.drawText(QtCore.QRectF(0, 0, bw, bh), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter,
                    fm.elidedText(it["text"], QtCore.Qt.ElideRight, bw))
         p.restore()
   p.restore()


def _code_zeichnen(p, x, y, seite, matrix, ruhe):
   """Zeichnet die Code-Matrix als schwarze Quadrate mit Ruhezone (ruhe Module) in ein Quadrat der Seitenlänge seite.
   draws the code matrix as black squares with a quiet zone (ruhe modules) into a square of side length seite."""
   QtCore, QtGui = _qt()
   n = len(matrix)
   modul = seite / (n + 2 * ruhe)
   p.save()
   p.setPen(QtCore.Qt.NoPen)
   p.setBrush(QtGui.QColor("white")); p.drawRect(QtCore.QRectF(x, y, seite, seite))
   p.setBrush(QtGui.QColor("black"))
   x0, y0 = x + ruhe * modul, y + ruhe * modul
   for z in range(n):
      s = 0
      while s < n:
         if matrix[z][s]:
            e = s
            while e < n and matrix[z][e]:
               e += 1
            p.drawRect(QtCore.QRectF(x0 + s * modul, y0 + z * modul, (e - s) * modul, modul * 1.02))
            s = e
         else:
            s += 1
   p.restore()


def bild(nummer, cfg, dpi=300, daten=None, rahmen=True):
   """Ein Etikett als QImage (Vorschau, Tests). / one label as QImage."""
   QtCore, QtGui = _qt()
   from PySide6 import QtWidgets
   if QtWidgets.QApplication.instance() is None and QtGui.QGuiApplication.instance() is None:
      QtWidgets.QApplication([])
   lay = anordnen(nummer, cfg, daten)
   k = dpi / 25.4
   img = QtGui.QImage(max(1, int(round(lay["b"] * k))), max(1, int(round(lay["h"] * k))), QtGui.QImage.Format_RGB32)
   img.setDotsPerMeterX(int(dpi / 0.0254)); img.setDotsPerMeterY(int(dpi / 0.0254))
   img.fill(QtGui.QColor("white"))
   p = QtGui.QPainter(img)
   p.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
   zeichnen(p, lay, k, 0, 0, rahmen)
   p.end()
   return img, lay


def eintraege(nummern, cfg, kopien=1):
   """Mac-App 0.9.2: Druckliste [(nummer, cfg_je_etikett)] × Kopien. Ein Eintrag ist eine Nummer (dann gilt cfg) oder
   (nummer, eigene_cfg) – so teilen sich Akkus verschiedener Bauform eine Seite einer Rolle mit zwei Etiketten je
   Seite (11353); Seite und Etikett (medium) kommen immer aus cfg.
   0.9.2: print list [(number, cfg_per_label)] × copies. An entry is a number (cfg applies) or (number, own_cfg) – so
   batteries of different cell sizes share one page of a two-up roll; page and label (medium) always come from cfg."""
   basis = dict(STANDARD, **(cfg or {}))
   aus = []
   for e in nummern:
      if isinstance(e, (tuple, list)):
         eigen = dict(basis, **(e[1] or {}))
         eigen["medium"] = basis["medium"]
         nr = str(e[0])
      else:
         eigen, nr = basis, str(e)
      aus += [(nr, eigen)] * max(1, int(kopien or 1))
   return aus


def pdf(nummern, ziel, cfg, start=0, kopien=1, rahmen=False, daten=None):
   """Etiketten als PDF in exakter Größe (ziel = Pfad) oder an einen QPrinter (ziel = QPrinter).
   Endlos/Stanz/frei: ein Etikett je Seite, Seite = Etikett; Bogen: Raster auf A4.
   daten: {nummer: dict} zum Testen. Liefert (ziel, seiten).
   labels as PDF in exact size or to a QPrinter; returns (target, pages)."""
   QtCore, QtGui = _qt()
   from PySide6 import QtWidgets
   if QtWidgets.QApplication.instance() is None and QtGui.QGuiApplication.instance() is None:
      QtWidgets.QApplication([])
   cfg = dict(STANDARD, **(cfg or {}))
   liste = eintraege(nummern, cfg, kopien)
   if not liste:
      raise ValueError("%s / %s" % T.beide("c_etiketten_pdf.keine_etiketten"))
   b, h, _, art = groesse(cfg)
   if isinstance(ziel, str):
      w = QtGui.QPdfWriter(ziel)
      w.setResolution(1200)
      w.setCreator("Mathias Akku-Werkzeug")
      w.setTitle(T.t("c_etiketten_bauform.akku_etiketten_je_bauform"))
   else:
      w = ziel
   bogen = _bogenformat(cfg) if art == "bogen" else None
   med = MEDIEN[cfg["medium"]]
   plaetze = med.get("plaetze") if med.get("seite") else None
   seite = A4 if bogen else (tuple(med["seite"]) if plaetze else (b, h))
   w.setPageSize(QtGui.QPageSize(QtCore.QSizeF(seite[0], seite[1]), QtGui.QPageSize.Millimeter, (plaetze and med.get("ppd")) or T.t("c_etiketten_bauform.etikett"),
                                 QtGui.QPageSize.ExactMatch))
   w.setPageOrientation(QtGui.QPageLayout.Portrait)
   w.setPageMargins(QtCore.QMarginsF(0, 0, 0, 0), QtGui.QPageLayout.Millimeter)
   k = w.resolution() / 25.4
   n_seite = bogen["spalten"] * bogen["zeilen"] if bogen else (len(plaetze) if plaetze else 1)
   pos = int(start) % n_seite if (bogen or plaetze) else 0
   p = QtGui.QPainter(w)
   seiten = 1
   for i, (nr, cfg_i) in enumerate(liste):
      if i > 0 and pos == 0:
         w.newPage(); seiten += 1
      lay = anordnen(nr, cfg_i, (daten or {}).get(nr) if daten is not None else None)
      if bogen:
         sp, ze = pos % bogen["spalten"], pos // bogen["spalten"]
         x = bogen["links"] + sp * (bogen["b"] + bogen["abstand_x"])
         y = bogen["oben"] + ze * (bogen["h"] + bogen["abstand_y"])
      elif plaetze:
         # gedreht: Etikett quer angeordnet, Platz auf der Seite hochkant / rotated into a portrait slot
         x, y = plaetze[pos]
         if med.get("drehen", True):
            p.save()
            p.translate((x + lay["h"]) * k, y * k)
            p.rotate(90)
            zeichnen(p, lay, k, 0.0, 0.0, rahmen)
            p.restore()
         else:
            zeichnen(p, lay, k, x * k, y * k, rahmen)
         pos = (pos + 1) % n_seite
         continue
      else:
         x = y = 0.0
      zeichnen(p, lay, k, x * k, y * k, rahmen)
      pos = (pos + 1) % n_seite
   p.end()
   return ziel, seiten
