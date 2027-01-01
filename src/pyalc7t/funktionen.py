# -*- coding: utf-8 -*-
# Mathias Akku-Werkzeug – Mac-App 0.9.4: Gerätefunktionen jenseits der Lade-/Entladeprogramme (Abschnitt
# [[funktionen]] der Treiberdatei) und Frontplatten-Schema ([frontplatte]) – nur Datenformat, Prüfung und Abfrage,
# keine Oberfläche. Device functions beyond charge/discharge programs ([[funktionen]]) and the front panel scheme
# ([frontplatte]) – data format, check and query only, no user interface.
#
# Grundsätze / principles:
#  * Jede Funktion eines Geräts ist abbildbar: Programme (Schlüssel aus programmnamen.py) und Meß-/Anzeigefunktionen
#    (FUNKTIONEN unten, erweiterbar). Je Funktion: schluessel, geraetename, parameter (Bereiche/Raster/Werte), chemien,
#    kanaele, endwert/ergebnisse, quelle, optional tasten (Bedienschritte).
#    Every device function can be described: programs plus measuring/display functions (extensible vocabulary).
#  * Unbekannter Funktionsschlüssel: kein Fehler, der Treiber bleibt ladbar; die Funktion gilt als „nur Handwahl“ und
#    wird vom Lotsen nie verwendet. / unknown key: no error, driver stays loadable; manual choice only, pilot ignores it.
#  * [frontplatte] (alle Maße in mm, Ursprung links oben):
#      gehaeuse = { breite, hoehe, umriss? }  – umriss = SVG-Pfad (d-String) für nicht rechteckige Gehäuse, z. B.
#                                               dreieckig-rund oder mit nach innen gebogenen Kanten (kreuzähnlich)
#      display  = { pos = [x, y, b, h] } oder { pfad = "M …" }
#      [[frontplatte.tasten]] kennung, aufdruck, form = rechteck|kreis|pfad, pos = [x, y, b, h] (kreis: b = h =
#                             Durchmesser), pfad (bei form = pfad), drehung (Grad, optional)
#    ODER svg = Datei mit eigenen Tastenkennungen (svg_tasten = [...]); quelle und lizenz sind Pflicht
#    (nachgezeichnete, eigene Zeichnungen). / front panel in mm: housing with optional SVG outline path, display as
#    rectangle or path, keys rectangle|circle|path with optional rotation – OR an own SVG; source and licence required.
#  * Zeichnen/Hervorheben der Tasten kommt in einem späteren Schritt. / drawing/highlighting comes later.
#  * Mac-App 0.9.4 (nach der Testfassung, Abstimmung mit dem Zwilling Nr. 169): in [frontplatte] zusätzlich
#      leuchten = [{ kennung, aufdruck, farbe, form, pos }]                 – Leuchtdioden (form/pos wie Tasten)
#      buchsen  = [{ kennung, kanal, pol, farbe, form, pos }]                – pol aus POLE, kanal 1 … anzahl
#      schaechte = [{ kennung, kanal, form, pos, laenge, breite }]           – Rundzellenlader statt Buchsen: form aus
#                  SCHACHTFORMEN, pos [x, y, b, h] in mm (Rechteck des Schachts), laenge/breite (mm) wahlweise =
#                  größte Zellenlänge/-breite; kanal 1 … anzahl (ein Kanal darf mehrere Schächte haben)
#      slots for round-cell chargers instead of sockets: form from SCHACHTFORMEN, pos in mm, optional laenge/breite
#    Kennungen (Tasten, Leuchten, Buchsen, Anzeigefelder, Marken, Ansichten) nur ASCII klein mit Ziffern und „_“
#    (enter, pfeil_hoch, kanal_1); der echte Aufdruck (auch ↑, ◄, Umlaute) steht frei in „aufdruck“. Farben ebenso
#    als ASCII-Schlüssel (gruen, rot, schwarz …). Bedienschritte (tasten = [{taste}]) nennen die Kennungen.
#    [anzeige] (sichtbare Anzeige; pos als Anteil 0–1, Ursprung links oben – paßt zu jedem entzerrten Foto):
#      art, blasse_segmente (bool), quelle
#      [[anzeige.felder]]    kennung, bedeutung (BEDEUTUNGEN), schrift (SCHRIFTEN), stellen, einheiten = ["mA", "A"],
#                            groesse (Zeichenhöhe in mm, optional), pos = [x, y, b, h], einheit_pos, gilt_wenn
#      [[anzeige.marken]]    kennung, aufdruck, bedeutung, wert, pos, gilt_wenn – Kapseln/Symbole (Programm, Akkutyp …)
#      [[anzeige.ansichten]] kennung, erkennung (Erkennungsmerkmal, Text) oder gilt_wenn, felder, marken – Geräte mit
#                            mehreren Bildschirmen (MC3000, ISDT …)
#      gilt_wenn = { leuchte = "<kennung>", an = true }  – Feld/Marke/Ansicht gilt nur bei dieser Leuchte (ALM-Reihe:
#                            welche Größe die eine Zahlenanzeige zeigt, sagt nur die Leuchte)
#    Prüfbilder (Fotos mit Sollwerten) gehören NICHT in die Treiberdatei (eigene, interne Datei).
#    Vererbung über basiert_auf: [frontplatte] und [anzeige] werden geerbt; eine eigene Angabe ersetzt die geerbte
#    als Ganzes (nie gemischt – treiberdatei.zusammenfuehren). Beide zählen nicht zur Prüfsumme.
#    0.9.4 (after the test build, agreed with the twin no. 169): [frontplatte] also has LEDs and sockets; identifiers
#    ASCII lower case with digits and "_", the real printing free in "aufdruck"; [anzeige] with fields, marks and views
#    (pos as share 0–1 of the visible display), gilt_wenn refers to an LED. Test photos never go into the driver file.
#    Inheritance: [frontplatte] and [anzeige] are inherited; an own entry replaces the inherited one as a whole.
#  * Mac-App 0.9.4 (Zwilling Nr. 234): [[funktionen]] wahlweise ab_firmware = "2.08" – nur verfügbar, wenn das Gerät
#    eine Firmware ≥ ab_firmware gemeldet hat (verfuegbar); unbekannt → nicht verfügbar, der Lotse bietet sie nicht an.
#    optional ab_firmware: available only when the device reported firmware ≥ ab_firmware; unknown → not available.
#  * Mac-App 0.9.4: Klasse „Geräteeinstellung“ (GERAETEEINSTELLUNGEN): Abgleich, Kanalwahl der Anzeige usw. – gehören
#    zum Vokabular (kein „unbekannt“), sind aber NIE etwas für den Lotsen (fuer_lotse() ist immer False).
#    0.9.4: class "device setting": part of the vocabulary, but NEVER for the pilot (fuer_lotse() is always False).
#  * nur_am_geraet = true (je Funktion, Mac-App 0.9.4): die Funktion geht nur am Gerät, nicht über die Schnittstelle.
#    Der Lotse bietet dafür ausschließlich die Handeingabe an – auch bei einem steuerbaren Gerät (steuerbar() ist dann
#    False, geraete_mit_funktion meldet das Gerät als nicht angebunden, lotse.programm_fuer läßt ein solches Programm
#    an einem steuerbaren Gerät weg). Das Feld schränkt nur ein, es gibt nie etwas frei.
#    nur_am_geraet = true (per function): the function works on the device only, never via the interface. The pilot
#    offers manual entry only, also on a controllable device. The field only restricts, it never enables anything.
#  * Prüfsumme: [[funktionen]] und [frontplatte] zählen NICHT zur Treiber-Prüfsumme (sammlungen._kanonisch), wie
#    [merkmale] – sie enthalten keine Befehle, nur Wissen über die Bedienung am Gerät.
#    checksum: [[funktionen]] and [frontplatte] are NOT part of the driver checksum, like [merkmale] – no commands.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
from . import programmnamen as PN, texte as T

# Meß- und Anzeigefunktionen (neutrale Schlüssel) zusätzlich zu den Programmen / measuring and display functions
# Anzeigenamen: Textkatalog [c_fn094] n_<schlüssel> (neutral(), DE/EN). / display names from the catalogue.
FUNKTIONEN = ("ri_messen",            # Innenwiderstand (Gleichstrom/Impuls oder 1 kHz) / internal resistance
              "spannung_messen",      # Leerlaufspannung je Schacht / open-circuit voltage per slot
              "zellspannung",         # Einzelzellspannungen (Balancer-Anschluß) / cell voltages
              "temperatur_messen",    # Akku-/Schachttemperatur / battery or slot temperature
              "lasttest",             # Tester-/Lastfunktion (Spannung unter Last) / load test
              "kapazitaet_anzeigen",  # mitlaufende oder gespeicherte Ladungs-/Entlademenge / running or stored amount
              # Mac-App 0.9.4 (Geräteentwürfe): / 0.9.4 (device drafts):
              "aktivator",            # Bleiakku-Aktivator (Impulse während der Erhaltungsladung) / lead activator
              "tiefentladene_wecken", # tiefentladene Zellen mit kleinem Strom anheben / revive deeply discharged cells
              "schonladung",          # schonendes Laden mit kleinerem Strom (Geräteeinstellung) / gentle charging
              # Mac-App 0.9.4 (Geräteentwürfe Runde 2, PB 500): / 0.9.4 (device drafts round 2, PB 500):
              "zustand_anzeigen")     # Zustand/Qualität des Akkus in Prozent (Meßgerät) / battery condition in percent
# Mac-App 0.9.4 (nach der Testfassung): Klasse „Geräteeinstellung“ – nur von Hand, nie für den Lotsen. Anzeigenamen
# ebenfalls aus [c_fn094] n_<schlüssel>. / class "device setting" – manual only, never for the pilot.
GERAETEEINSTELLUNGEN = ("abgleich",                # Abgleich/Kalibrierung (nur Fachleute) / calibration
                        "anzeigekanal_waehlen",    # welchen Kanal die Anzeige zeigt / which channel the display shows
                        "einstellungen_anzeigen",  # programmierte Werte im Display zeigen / show the set values
                        "lagerspannung_einstellen")  # Lagerspannung je Chemie einstellen / set the storage voltage
# Klassen einer Funktion (Feld „klasse“ in funktionen()) / classes of a function
KLASSE_PROGRAMM, KLASSE_MESSUNG, KLASSE_EINSTELLUNG, KLASSE_UNBEKANNT = (
   T.kennung("programm"), T.kennung("messung"), T.kennung("geraeteeinstellung"), T.kennung("unbekannt"))
# Mac-App 0.9.4: Frontplatte und Anzeige – feste Schlüsselsätze / front panel and display – fixed key sets
# Mac-App 0.9.4: Schachtformen für [frontplatte].schaechte (Rundzellenlader); erweiterbar. „flach“ = Flachzelle/
# Akkupack-Mulde, „universal“ = verstellbarer Schacht für mehrere Größen.
# 0.9.4: slot forms for round-cell chargers; extensible. "flach" = flat cell/pack, "universal" = adjustable slot.
SCHACHTFORMEN = ("rund_aaaa", "rund_aaa", "rund_aa", "rund_c", "rund_d", "rund_sub_c", "rund_18650", "rund_21700",
                 "rund_26650", "9v_block", "flach", "universal")
POLE = ("plus", "minus", "sensor_plus", "sensor_minus", "temperatur", "balancer")
SCHRIFTEN = ("7segment", "punktraster", "text")
BEDEUTUNGEN = ("spannung", "strom", "kapazitaet", "energie", "leistung", "zeit", "temperatur", "ri", "programm",
               "kanal", "zellenzahl", "akkutyp", "zyklus", "zustand", "richtung", "zusatz", "text")
# Parameterarten; „anzahl“ (ohne Einheit, z. B. Zyklen) und „prozent“ seit den Geräteentwürfen 0.9.4. „auswahl“
# verlangt eine Werteliste. / parameter kinds; "anzahl" (count, e.g. cycles) and "prozent" added in 0.9.4;
# "auswahl" requires a list of values.
PARAMETERARTEN = ("strom", "spannung", "schlussspannung", "kapazitaet", "zellen", "chemie", "zeit", "temperatur",
                  "auswahl", "anzahl", "prozent")


TASTENFORMEN = ("rechteck", "kreis", "pfad")


def _zahl_pos(x):
   return isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0


def _pos(p):
   """[x, y, b, h] in mm, b und h größer 0. / [x, y, w, h] in mm."""
   return isinstance(p, list) and len(p) == 4 and all(isinstance(x, (int, float)) for x in p) and p[2] > 0 and p[3] > 0


def _pfad(d):
   """SVG-Pfad (d-String): beginnt mit M/m, nur Pfadbefehle und Zahlen. / SVG path data: starts with M/m, only path
   commands and numbers."""
   import re
   return isinstance(d, str) and bool(re.fullmatch(r"\s*[Mm][\sMmLlHhVvCcSsQqTtAaZz0-9.,eE+-]*", d))


_KENNUNG = None


def _kennung(k):
   """Mac-App 0.9.4: Kennung nur ASCII klein, Ziffern und „_“, beginnt mit Buchstabe oder Ziffer.
   identifier ASCII lower case, digits and "_" only."""
   global _KENNUNG
   if _KENNUNG is None:
      import re
      _KENNUNG = re.compile(r"[a-z0-9][a-z0-9_]*")
   return isinstance(k, str) and bool(_KENNUNG.fullmatch(k))


def _anteil(p):
   """[x, y, b, h] als Anteil 0–1 der sichtbaren Anzeige (b, h größer 0, nicht über den Rand).
   [x, y, w, h] as share 0–1 of the visible display (w, h above 0, not beyond the edge)."""
   if not (isinstance(p, list) and len(p) == 4 and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                                         for x in p)):
      return False
   x, y, b, h = p
   return 0 <= x <= 1 and 0 <= y <= 1 and b > 0 and h > 0 and x + b <= 1.001 and y + h <= 1.001


def bekannt(schluessel):
   """Gehört der Schlüssel zum gemeinsamen Vokabular (Programm, Meßfunktion oder – Mac-App 0.9.4 – Geräteeinstellung)?
   known vocabulary key (program, measuring function or device setting)?"""
   return schluessel in PN.PROG or schluessel in FUNKTIONEN or schluessel in GERAETEEINSTELLUNGEN


def klasse(schluessel):
   """Mac-App 0.9.4: Klasse eines Funktionsschlüssels (KLASSE_*). / class of a function key."""
   if schluessel in PN.PROG:
      return KLASSE_PROGRAMM
   if schluessel in FUNKTIONEN:
      return KLASSE_MESSUNG
   if schluessel in GERAETEEINSTELLUNGEN:
      return KLASSE_EINSTELLUNG
   return KLASSE_UNBEKANNT


def neutral(schluessel, sprache=None):
   """Herstellerneutraler Anzeigename einer Funktion: Programmschlüssel wie programmnamen.neutral, Meßfunktionen aus
   [c_fn094]; unbekannter Schlüssel → der Schlüssel selbst. / neutral display name; unknown key → the key itself."""
   if schluessel in PN.PROG:
      return PN.neutral(schluessel, sprache)
   if schluessel in FUNKTIONEN or schluessel in GERAETEEINSTELLUNGEN:
      return T.t("c_fn094.n_" + schluessel, sprache)
   return str(schluessel or "?")


def _f(schluessel, **werte):
   return T.t("c_hand094." + schluessel, "de", **werte)


def pruefen(d):
   """Fehlerliste (deutsch) für [[funktionen]] und [frontplatte]. Unbekannte Funktionsschlüssel sind KEIN Fehler.
   error list for [[funktionen]] and [frontplatte]; unknown function keys are no error."""
   f = []
   n = 0
   try:
      n = int((d.get("kanaele") or {}).get("anzahl", 0))
   except (TypeError, ValueError, AttributeError):
      pass
   fp = d.get("frontplatte")
   tasten_ids = set()
   leuchten_ids = set()
   if fp is not None:
      if not isinstance(fp, dict):
         f.append(_f("p_fp_tabelle"))
      else:
         for k in ("quelle", "lizenz"):
            if not str(fp.get(k) or "").strip():
               f.append(_f("p_fp_pflicht", feld=k))
         tl = fp.get("tasten") or []
         if not fp.get("svg") and not tl:
            f.append(_f("p_fp_leer"))
         g = fp.get("gehaeuse")
         if g is not None:
            if not isinstance(g, dict) or not all(_zahl_pos(g.get(k)) for k in ("breite", "hoehe")):
               f.append(_f("p_fp_teil", teil="gehaeuse"))
            elif g.get("umriss") is not None and not _pfad(g["umriss"]):
               f.append(_f("p_fp_teil", teil="gehaeuse.umriss"))
         dp = fp.get("display")
         if dp is not None and not (isinstance(dp, dict) and (_pos(dp.get("pos")) or _pfad(dp.get("pfad")))):
            f.append(_f("p_fp_teil", teil="display"))
         for i, t in enumerate(tl if isinstance(tl, list) else []):
            if not isinstance(t, dict) or not str(t.get("kennung") or "").strip():
               f.append(_f("p_fp_taste", nr=i + 1)); continue
            form = t.get("form", "rechteck")
            ok = form in TASTENFORMEN and (_pfad(t.get("pfad")) if form == "pfad" else
                                           (t.get("pos") is None or _pos(t.get("pos"))))
            if not ok or (t.get("drehung") is not None and not isinstance(t["drehung"], (int, float))):
               f.append(_f("p_fp_pos", taste=t["kennung"]))
            tasten_ids.add(t["kennung"])
         for k in (fp.get("svg_tasten") or []):
            tasten_ids.add(str(k))
         # Mac-App 0.9.4 (nach der Testfassung): Leuchten, Buchsen, ASCII-Kennungen / LEDs, sockets, ASCII identifiers
         leuchten_ids = _frontplatte_teile_pruefen(fp, tl, n, f)
   an = d.get("anzeige")
   if an is not None:
      _anzeige_pruefen(an, leuchten_ids if fp is not None and isinstance(fp, dict) else set(), f, n)
   fl = d.get("funktionen", [])
   if not isinstance(fl, list):
      return f + [_f("p_fn_liste")]
   for i, fn in enumerate(fl):
      if not isinstance(fn, dict) or not str(fn.get("schluessel") or "").strip():
         f.append(_f("p_fn_schluessel", nr=i + 1)); continue
      s = fn["schluessel"]
      if "nur_am_geraet" in fn and not isinstance(fn["nur_am_geraet"], bool):
         f.append(_f("p_fn_nur_am_geraet", funktion=s))
      erg = fn.get("ergebnisse")
      if erg is not None and not (isinstance(erg, list) and all(isinstance(x, str) and x for x in erg)):
         f.append(_f("p_fn_ergebnisse", funktion=s))
      ew = fn.get("endwert")
      if ew is not None and ew not in PN.ENDWERTE:
         f.append(_f("p_fn_endwert", funktion=s, wert=ew, erlaubt=", ".join(PN.ENDWERTE)))
      for k in fn.get("kanaele") or []:
         if not isinstance(k, int) or not 1 <= k <= max(n, 1):
            f.append(_f("p_fn_kanal", funktion=s, kanal=k))
      for c in fn.get("chemien") or []:
         if c not in _chemien():
            f.append(_f("p_fn_chemie", funktion=s, wert=c))
      par = fn.get("parameter") or {}
      if not isinstance(par, dict):
         f.append(_f("p_fn_parameter", funktion=s, parameter="–")); par = {}
      for pn, pw in par.items():
         if not isinstance(pw, dict) or pw.get("art", "auswahl") not in PARAMETERARTEN:
            f.append(_f("p_fn_parameter", funktion=s, parameter=pn)); continue
         if "werte" in pw:
            if not isinstance(pw["werte"], list) or not pw["werte"]:
               f.append(_f("p_fn_parameter", funktion=s, parameter=pn))
         elif pw.get("art", "auswahl") == "auswahl":
            # Mac-App 0.9.4: Auswahl ohne Werteliste ist ein Fehler (Zahlenbereiche: art = anzahl, prozent …)
            # 0.9.4: a choice without a list of values is an error (number ranges: art = anzahl, prozent …)
            f.append(_f("p_fn_auswahl", funktion=s, parameter=pn))
         elif not (isinstance(pw.get("min"), (int, float)) and isinstance(pw.get("max"), (int, float))
                   and pw["min"] <= pw["max"]) or ("raster" in pw and not (isinstance(pw["raster"], (int, float))
                                                                           and pw["raster"] > 0)):
            f.append(_f("p_fn_parameter", funktion=s, parameter=pn))
      ab = fn.get("ab_firmware")
      if ab is not None and not (isinstance(ab, str) and _re_version(ab)):
         f.append(_fmt("p_fn_ab_firmware", funktion=s, wert=ab))
      for j, t in enumerate(fn.get("tasten") or []):
         if not isinstance(t, dict) or not str(t.get("taste") or "").strip():
            f.append(_f("p_fn_taste", funktion=s, nr=j + 1)); continue
         if tasten_ids and t["taste"] not in tasten_ids:
            f.append(_f("p_fn_taste_fehlt", funktion=s, taste=t["taste"]))
         if not isinstance(t.get("anzahl", 1), int) or t.get("anzahl", 1) < 1:
            f.append(_f("p_fn_taste", funktion=s, nr=j + 1))
   return f


def _re_version(v):
   """Versionsnummer wie „2.08“ / „1.6“. / version number."""
   import re
   return re.fullmatch(r"\d+(\.\d+)*", v.strip()) is not None


def _fmt(schluessel, **werte):
   return T.t("c_fmt094." + schluessel, "de", **werte)


def _form_ok(e):
   """Form und Lage eines Teils (Leuchte, Buchse) wie bei Tasten; ohne Form: Kreis. / shape and position like keys."""
   form = e.get("form", "kreis")
   return form in TASTENFORMEN and (_pfad(e.get("pfad")) if form == "pfad" else
                                    (e.get("pos") is None or _pos(e.get("pos"))))


def _frontplatte_teile_pruefen(fp, tasten, n, f):
   """Mac-App 0.9.4: Leuchten und Buchsen der Frontplatte prüfen, dazu die Kennungen aller Teile (ASCII, eindeutig).
   Liefert die Kennungen der Leuchten (für gilt_wenn). / check LEDs and sockets and the identifiers of all parts;
   returns the LED identifiers (for gilt_wenn)."""
   gesehen, leuchten_ids = set(), set()
   for t in tasten if isinstance(tasten, list) else []:
      if isinstance(t, dict) and t.get("kennung"):
         if not _kennung(t["kennung"]):
            f.append(_fmt("p_kennung", teil="frontplatte.tasten", kennung=t["kennung"]))
         if t["kennung"] in gesehen:
            f.append(_fmt("p_kennung_doppelt", teil="frontplatte", kennung=t["kennung"]))
         gesehen.add(t["kennung"])
   for teil in ("leuchten", "buchsen", "schaechte"):
      liste = fp.get(teil)
      if liste is None:
         continue
      if not isinstance(liste, list):
         f.append(_fmt("p_liste", teil="frontplatte." + teil)); continue
      for i, e in enumerate(liste):
         if not isinstance(e, dict) or not _kennung(e.get("kennung")):
            f.append(_fmt("p_kennung", teil=" ".join((".".join(("frontplatte", teil)), str(i + 1))),
                          kennung=(e.get("kennung") if isinstance(e, dict) else "") or "–"))
            continue
         k = e["kennung"]
         if k in gesehen:
            f.append(_fmt("p_kennung_doppelt", teil="frontplatte", kennung=k))
         gesehen.add(k)
         if teil != "schaechte" and not _form_ok(e):
            f.append(_fmt("p_teil_lage", teil="frontplatte." + teil, kennung=k))
         if e.get("farbe") is not None and not _kennung(e["farbe"]):
            f.append(_fmt("p_farbe", kennung=k, wert=e["farbe"]))
         if teil == "leuchten":
            leuchten_ids.add(k)
         elif teil == "schaechte":
            if not isinstance(e.get("kanal"), int) or isinstance(e.get("kanal"), bool) or not 1 <= e["kanal"] <= max(n, 1):
               f.append(_fmt("p_schacht_kanal", kennung=k, kanal=e.get("kanal", "–")))
            if e.get("form") not in SCHACHTFORMEN:
               f.append(_fmt("p_schacht_form", kennung=k, wert=e.get("form", "–"), erlaubt=", ".join(SCHACHTFORMEN)))
            if not _pos(e.get("pos")):
               f.append(_fmt("p_teil_lage", teil="frontplatte." + teil, kennung=k))
            for m in ("laenge", "breite"):
               w = e.get(m)
               if w is not None and (isinstance(w, bool) or not isinstance(w, (int, float)) or w <= 0):
                  f.append(_fmt("p_schacht_mass", kennung=k, feld=m))
         else:
            if not isinstance(e.get("kanal"), int) or isinstance(e.get("kanal"), bool) or not 1 <= e["kanal"] <= max(n, 1):
               f.append(_fmt("p_buchse_kanal", kennung=k, kanal=e.get("kanal", "–")))
            if e.get("pol") not in POLE:
               f.append(_fmt("p_buchse_pol", kennung=k, wert=e.get("pol", "–"), erlaubt=", ".join(POLE)))
   return leuchten_ids


def _gilt_wenn_ok(g, leuchten_ids):
   """gilt_wenn = { leuchte = "<kennung>", an = true|false } mit einer Leuchte der Frontplatte. / refers to an LED."""
   return (isinstance(g, dict) and set(g) <= {"leuchte", "an"} and g.get("leuchte") in leuchten_ids
           and isinstance(g.get("an", True), bool))


def _anzeige_eintraege(liste, art, wo, leuchten_ids, f, n=0):
   """Felder oder Marken einer Anzeige(-Ansicht) prüfen. / check the fields or marks of a display (view).
   Mac-App 0.9.4 (Runde 2): kanal = n an Feldern und Marken (Übersicht mehrerer Kanäle zugleich, Zwilling Nr. 232);
   bei Marken mit bedeutung „kanal“ darf wert eine Kanalnummer sein. / 0.9.4 (round 2): kanal = n on fields and marks
   (overview of several channels at once); marks with bedeutung "kanal" may give a channel number as wert."""
   if liste is None:
      return
   if not isinstance(liste, list):
      f.append(_fmt("p_liste", teil=wo)); return
   gesehen = set()
   for i, e in enumerate(liste):
      if not isinstance(e, dict) or not _kennung(e.get("kennung")):
         f.append(_fmt("p_kennung", teil="%s %d" % (wo, i + 1),
                       kennung=(e.get("kennung") if isinstance(e, dict) else "") or "–"))
         continue
      k = e["kennung"]
      # gleiche Kennung nur mit verschiedenem gilt_wenn (ALM-Reihe) / same identifier only with different gilt_wenn
      schl = (k, str(sorted((e.get("gilt_wenn") or {}).items())) if isinstance(e.get("gilt_wenn"), dict) else "")
      if schl in gesehen:
         f.append(_fmt("p_kennung_doppelt", teil=wo, kennung=k))
      gesehen.add(schl)
      if e.get("bedeutung") not in BEDEUTUNGEN:
         f.append(_fmt("p_bedeutung", teil=wo, kennung=k, wert=e.get("bedeutung", "–"),
                       erlaubt=", ".join(BEDEUTUNGEN)))
      if not _anteil(e.get("pos")):
         f.append(_fmt("p_anteil", teil=wo, kennung=k, feld="pos"))
      if "gilt_wenn" in e and not _gilt_wenn_ok(e["gilt_wenn"], leuchten_ids):
         f.append(_fmt("p_gilt_wenn", teil=wo, kennung=k))
      if "kanal" in e and not _kanal_ok(e["kanal"], n):
         f.append(_fmt("p_feldwert", kennung=k, feld="kanal"))
      if art == "felder":
         if e.get("schrift") not in SCHRIFTEN:
            f.append(_fmt("p_schrift", kennung=k, wert=e.get("schrift", "–"), erlaubt=", ".join(SCHRIFTEN)))
         st = e.get("stellen")
         if st is not None and (not isinstance(st, int) or isinstance(st, bool) or st < 1):
            f.append(_fmt("p_feldwert", kennung=k, feld="stellen"))
         ei = e.get("einheiten")
         if ei is not None and not (isinstance(ei, list) and all(isinstance(x, str) and x.strip() for x in ei)):
            f.append(_fmt("p_feldwert", kennung=k, feld="einheiten"))
         gr = e.get("groesse")
         if gr is not None and not _zahl_pos(gr):
            f.append(_fmt("p_feldwert", kennung=k, feld="groesse"))
         if e.get("einheit_pos") is not None and not _anteil(e["einheit_pos"]):
            f.append(_fmt("p_anteil", teil=wo, kennung=k, feld="einheit_pos"))
      elif e.get("wert") is not None and not isinstance(e["wert"], str) and not (
            e.get("bedeutung") == "kanal" and _kanal_ok(e["wert"], n)):
         f.append(_fmt("p_feldwert", kennung=k, feld="wert"))


def _kanal_ok(k, n):
   """Kanalnummer 1 bis n (n unbekannt → nur ≥ 1). / channel number 1 to n (n unknown → only ≥ 1)."""
   return isinstance(k, int) and not isinstance(k, bool) and 1 <= k <= (n if n > 0 else k)


def _zeilen_pruefen(zeilen, wo, f):
   """Mac-App 0.9.4 (Runde 2, Zwilling Nr. 232): zeilen einer Ansicht – Werte, die beim Blättern wandern, über ihre
   Beschriftung statt über eine feste Lage. / lines of a view: values that move when scrolling, found by their label
   instead of a fixed position."""
   if not isinstance(zeilen, list):
      f.append(_fmt("p_liste", teil=wo)); return
   for i, z in enumerate(zeilen):
      if not isinstance(z, dict) or not str(z.get("beschriftung") or "").strip():
         f.append(_fmt("p_feldwert", kennung="%s %d" % (wo, i + 1), feld="beschriftung")); continue
      if z.get("bedeutung") not in BEDEUTUNGEN:
         f.append(_fmt("p_bedeutung", teil=wo, kennung=z["beschriftung"], wert=z.get("bedeutung", "–"),
                       erlaubt=", ".join(BEDEUTUNGEN)))
      ei = z.get("einheiten")
      if ei is not None and not (isinstance(ei, list) and all(isinstance(x, str) and x.strip() for x in ei)):
         f.append(_fmt("p_feldwert", kennung=z["beschriftung"], feld="einheiten"))


def _anzeige_pruefen(an, leuchten_ids, f, n=0):
   """Mac-App 0.9.4: Abschnitt [anzeige] prüfen (Felder, Marken, Ansichten, gilt_wenn). / check [anzeige].
   Mac-App 0.9.4 (Runde 2): erkennung_kopf (Text im Kopf der Anzeige, an dem der Leser die Ansicht erkennt) zählt als
   Erkennungsmerkmal; zeilen siehe _zeilen_pruefen. / erkennung_kopf (header text identifying the view) counts as a
   recognition feature; for zeilen see _zeilen_pruefen."""
   if not isinstance(an, dict):
      f.append(_fmt("p_anzeige_tabelle")); return
   if "blasse_segmente" in an and not isinstance(an["blasse_segmente"], bool):
      f.append(_fmt("p_feldwert", kennung="anzeige", feld="blasse_segmente"))
   _anzeige_eintraege(an.get("felder"), "felder", "anzeige.felder", leuchten_ids, f, n)
   _anzeige_eintraege(an.get("marken"), "marken", "anzeige.marken", leuchten_ids, f, n)
   if "erkennung_kopf" in an and not isinstance(an["erkennung_kopf"], str):
      f.append(_fmt("p_feldwert", kennung="anzeige", feld="erkennung_kopf"))
   ans = an.get("ansichten")
   if ans is not None and not isinstance(ans, list):
      f.append(_fmt("p_liste", teil="anzeige.ansichten")); ans = []
   gesehen = set()
   for i, a in enumerate(ans or []):
      if not isinstance(a, dict) or not _kennung(a.get("kennung")):
         f.append(_fmt("p_kennung", teil=".".join(("anzeige", "ansichten", str(i + 1))),
                       kennung=(a.get("kennung") if isinstance(a, dict) else "") or "–"))
         continue
      k = a["kennung"]
      if k in gesehen:
         f.append(_fmt("p_kennung_doppelt", teil="anzeige.ansichten", kennung=k))
      gesehen.add(k)
      if not (str(a.get("erkennung") or "").strip() or str(a.get("erkennung_kopf") or "").strip() or "gilt_wenn" in a):
         f.append(_fmt("p_ansicht_erkennung", kennung=k))
      if "gilt_wenn" in a and not _gilt_wenn_ok(a["gilt_wenn"], leuchten_ids):
         f.append(_fmt("p_gilt_wenn", teil="anzeige.ansichten", kennung=k))
      _anzeige_eintraege(a.get("felder"), "felder", ".".join(("anzeige", "ansichten", k, "felder")), leuchten_ids, f, n)
      _anzeige_eintraege(a.get("marken"), "marken", ".".join(("anzeige", "ansichten", k, "marken")), leuchten_ids, f, n)
      if "zeilen" in a:
         _zeilen_pruefen(a["zeilen"], ".".join(("anzeige", "ansichten", k, "zeilen")), f)
   if not an.get("felder") and not an.get("marken") and not ans:
      f.append(_fmt("p_anzeige_leer"))


def _chemien():
   from .treiberdatei import AKKUTYP_APP
   return set(AKKUTYP_APP)


def _beschreibung(geraet):
   """Beschreibung zu Schlüssel oder Beschreibung (durchgereicht). / the description for a key, or passed through."""
   from .treiberdatei import beschreibung
   if isinstance(geraet, str):
      return beschreibung(geraet)
   return geraet


def funktionen(geraet):
   """Alle Funktionen des Geräts: Programme (aus [[programme]]) und [[funktionen]] – je dict(schluessel, geraetename,
   parameter, chemien, kanaele, endwert, quelle, tasten, bekannt, herkunft "programm"|"funktion").
   Ein [[funktionen]]-Eintrag mit dem Schlüssel eines Programms ergänzt dieses (Parameter, Tasten).
   all functions of the device: programs and [[funktionen]]; an entry with a program key extends that program.
   Mac-App 0.9.4: dazu nur_am_geraet (bool) und klasse (KLASSE_*). / 0.9.4: plus nur_am_geraet (bool) and klasse."""
   b = _beschreibung(geraet)
   if b is None:
      return []
   erg, nach = [], {}
   for p in b.programme:
      e = dict(schluessel=p.get("app"), geraetename=p.get("geraetename") or p.get("name") or "",
               parameter={}, chemien=[], kanaele=[], endwert=p.get("endwert") or "", quelle=p.get("quelle") or "",
               tasten=[], bekannt=bekannt(p.get("app")), herkunft="programm", nur_am_geraet=False,
               klasse=klasse(p.get("app")))
      nach[e["schluessel"]] = e
      erg.append(e)
   for fn in b.daten.get("funktionen") or []:
      if not isinstance(fn, dict) or not fn.get("schluessel"):
         continue
      e = nach.get(fn["schluessel"])
      if e is None:
         e = dict(schluessel=fn["schluessel"], geraetename="", parameter={}, chemien=[], kanaele=[], endwert="",
                  quelle="", tasten=[], bekannt=bekannt(fn["schluessel"]), herkunft="funktion", nur_am_geraet=False,
                  klasse=klasse(fn["schluessel"]))
         nach[e["schluessel"]] = e
         erg.append(e)
      for k in ("geraetename", "parameter", "chemien", "kanaele", "endwert", "quelle", "tasten", "ergebnisse",
                "ab_firmware"):
         if fn.get(k):
            e[k] = fn[k]
      if fn.get("nur_am_geraet") is True:
         e["nur_am_geraet"] = True
   return erg


def funktion(geraet, schluessel):
   """Eine Funktion oder None. / one function or None."""
   return next((e for e in funktionen(geraet) if e["schluessel"] == schluessel), None)


def verfuegbar(geraet, schluessel, firmware=None):
   """Mac-App 0.9.4 (nach der Testfassung, Zwilling Nr. 234): Hat das Gerät die Funktion bei dieser Firmware? Mit
   ab_firmware nur, wenn das Gerät eine Firmware ≥ ab_firmware tatsächlich gemeldet hat – unbekannt oder nicht
   eindeutig vergleichbar (1.6 gegen 1.06) gilt als NICHT verfügbar. Ohne ab_firmware: vorhanden = True.
   0.9.4 (twin no. 234): with ab_firmware only if the device actually reported firmware ≥ ab_firmware – unknown or not
   clearly comparable counts as NOT available. Without ab_firmware: present = True."""
   e = funktion(geraet, schluessel)
   if e is None:
      return False
   ab = e.get("ab_firmware")
   if not ab:
      return True
   if not firmware:
      return False
   from . import firmware as _FW
   v = _FW.vergleichen(_FW.zerlegen(firmware)[1], ab.strip())
   return v is not None and v >= 0


def fuer_lotse(geraet, schluessel, chemie="", firmware=None):
   """Darf der Lotse diese Funktion an diesem Gerät nutzen? Nur bekannte Schlüssel, passende Chemie (falls genannt).
   Mac-App 0.9.4: mit ab_firmware nur bei gemeldeter passender Firmware (verfuegbar) – ohne Meldung nie.
   may the pilot use this function on this device? Known keys only, matching chemistry (if listed); with ab_firmware
   only with a reported matching firmware – never without a report."""
   e = funktion(geraet, schluessel)
   if e is None or not e["bekannt"]:
      return False
   if e.get("ab_firmware") and not verfuegbar(geraet, schluessel, firmware):
      return False
   # Mac-App 0.9.4: Geräteeinstellungen (Abgleich, Anzeigekanal …) nie für den Lotsen / device settings never
   if e.get("klasse") == KLASSE_EINSTELLUNG:
      return False
   return not e["chemien"] or not chemie or chemie in e["chemien"]


def nur_am_geraet(geraet, schluessel):
   """Geht diese Funktion nur am Gerät (nur_am_geraet = true)? / does this function work on the device only?"""
   e = funktion(geraet, schluessel)
   return bool(e and e.get("nur_am_geraet"))


def steuerbar(geraet, schluessel):
   """Darf das Programm diese Funktion über die Schnittstelle nutzen? Nur bei angebundenem Gerät (merkmale.angebunden)
   und ohne nur_am_geraet. / may the program use this function via the interface? Only on a controllable device and
   without nur_am_geraet."""
   from . import merkmale as M
   b = _beschreibung(geraet)
   return b is not None and M.angebunden(b) and not nur_am_geraet(b, schluessel)


def frontplatte(geraet):
   """[frontplatte] des Geräts (geerbt über basiert_auf) oder None. / the front panel scheme or None."""
   b = _beschreibung(geraet)
   fp = b.daten.get("frontplatte") if b is not None else None
   return fp if isinstance(fp, dict) else None


def anzeige(geraet):
   """Mac-App 0.9.4: [anzeige] des Geräts (geerbt über basiert_auf) oder None. / the display scheme or None."""
   b = _beschreibung(geraet)
   an = b.daten.get("anzeige") if b is not None else None
   return an if isinstance(an, dict) else None


def leuchten(geraet):
   """Mac-App 0.9.4: Leuchten der Frontplatte (Liste, leer wenn keine). / LEDs of the front panel."""
   fp = frontplatte(geraet) or {}
   return [e for e in fp.get("leuchten") or [] if isinstance(e, dict)]


def schaechte(geraet, kanal=None):
   """Mac-App 0.9.4: Schächte der Frontplatte (Rundzellenlader), wahlweise nur eines Kanals. / slots of the front
   panel (round-cell chargers), optionally of one channel only."""
   fp = frontplatte(geraet) or {}
   return [e for e in fp.get("schaechte") or [] if isinstance(e, dict) and (kanal is None or e.get("kanal") == kanal)]


def buchsen(geraet, kanal=None):
   """Mac-App 0.9.4: Buchsen der Frontplatte, wahlweise nur eines Kanals (für den Lotsen: richtige Buchse und Polung
   zeigen). / sockets of the front panel, optionally of one channel only."""
   fp = frontplatte(geraet) or {}
   return [e for e in fp.get("buchsen") or [] if isinstance(e, dict) and (kanal is None or e.get("kanal") == kanal)]
