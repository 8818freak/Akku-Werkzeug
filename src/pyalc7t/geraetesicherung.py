# -*- coding: utf-8 -*-
# Mac-App 3.1: Geräteeinstellungen komplett sichern und wiederherstellen
# Mac app 3.1: back up and restore all device settings
#
# Gesichert werden (soweit das Gerät sie kennt): Geräteinfo (Modell, Kennung, Firmware,
# Seriennummer), alle Parametergruppen der Treiberdatei (g, h, j, e, z …), die Akku-Datenbank im
# Gerät (alle Plätze) und die Kanalparameter. Die Datei ist lesbares JSON: je Wert Rohwert,
# Anzeigewert, Einheit und Bezeichnung. Wiederhergestellt wird nur nach Vorschau und Bestätigung,
# wahlweise nur einzelne Teile; vorher prüft die App, ob Modell und Firmware passen.
#
# Backed up (as far as the device knows them): device info, all parameter groups of the driver
# file, the battery database in the device (all slots) and the channel parameters. The file is
# readable JSON with raw value, display value, unit and label per value. Restoring happens only
# after preview and confirmation, optionally only selected parts; model and firmware are checked.
#
import datetime
import json

from .alccore import MAC_VERSION, APP_NAME
from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue

FORMAT = "akku-werkzeug-geraetesicherung"
FORMATVERSION = 1
# Mac-App 0.9.3.1: Titel aus dem Katalog (str-Wert deutsch) / titles from the catalogue (str value German)
TEILE = (("parameter", _T.KText("c_geraetesicherung.teil_parameter")),
         ("datenbank", _T.KText("c_geraetesicherung.teil_datenbank")),
         ("kanaele", _T.KText("c_geraetesicherung.teil_kanaele")))


def _werte(satz, roh):
   """Bereitet die Rohwerte eines Satzes lesbar auf (mit Titel, Anzeigewert und Einheit).
   makes the raw values of a record readable (with title, display value and unit)."""
   erg = {}
   for f in satz.felder:
      if f.name not in roh:
         continue
      e = dict(roh=roh[f.name], titel=f.titel)
      a = f.anzeige(roh[f.name])
      if a is not None and a != roh[f.name]:
         e["wert"] = a
      if f.einheit:
         e["einheit"] = f.einheit
      erg[f.name] = e
   return erg


def _roh(werte):
   return {k: (v["roh"] if isinstance(v, dict) else v) for k, v in werte.items()}


def auslesen(treiber, kanaele, fortschritt=None, abbruch=None):
   """Alles lesen (im Gerätethread aufrufen). Liefert das Sicherungs-dict.
   Read everything (call in the device thread). Returns the backup dict."""
   b = treiber.b
   schritte = []
   gruppen = treiber.parameter_gruppen() if hasattr(treiber, "parameter_gruppen") else []
   plaetze = int(b.daten.get("kanaele", {}).get("datenbank_plaetze", 40)) if b.kann("datenbank") else 0
   gesamt = len(gruppen) + plaetze + len(kanaele)
   n = [0]

   def weiter(text):
      """Zählt den Fortschritt hoch und bricht auf Wunsch ab. / advances the progress and aborts if requested."""
      n[0] += 1
      if fortschritt:
         fortschritt(n[0], gesamt, text)
      if abbruch and abbruch():
         raise RuntimeError("abgebrochen")

   s = dict(format=FORMAT, formatversion=FORMATVERSION, app="%s %s" % (APP_NAME, MAC_VERSION),
            datum=datetime.datetime.now().isoformat(timespec="seconds"),
            geraet=dict(modell=b.schluessel, name=b.name, kennung=getattr(treiber, "kennung", ""),
                        variante=getattr(treiber, "variante", ""), firmware=getattr(treiber, "version", ""),
                        seriennummer=getattr(treiber, "seriennummer", ""), fw2=bool(getattr(treiber, "neu", True))),
            parameter={}, datenbank=[], kanaele={}, fehler=[])
   for art, titel, satz in gruppen:
      try:
         s["parameter"][art] = dict(titel=titel, werte=_werte(satz, treiber.parameter_lesen(art)))
      except Exception as e:
         s["fehler"].append(_T.t("c_geraetesicherung.parameter_fehler", "de") % (art, getattr(e, "value", e)))
      weiter(_T.t("c_geraetesicherung.parameter", art=art))
   if plaetze:
      satz = b.saetze["datenbank"]
      for p in range(plaetze):
         try:
            e = treiber.db_lesen(p)
            s["datenbank"].append(_werte(satz, e.als_dict()))
         except Exception as e:
            s["fehler"].append(_T.t("c_geraetesicherung.platz_fehler", "de") % (p + 1, getattr(e, "value", e)))
         weiter(_T.t("c_geraetesicherung.platz", nr=p + 1))
   satz = b.saetze.get("kanal")
   for k in kanaele:
      try:
         p = treiber.kanalparameter(k)
         s["kanaele"][str(k)] = _werte(satz, p.als_dict())
      except Exception as e:
         s["fehler"].append(_T.t("c_geraetesicherung.kanal_fehler", "de") % (k, getattr(e, "value", e)))
      weiter(_T.t("c_geraetesicherung.kanal", nr=k))
   return s


def speichern(sicherung, pfad):
   with open(pfad, "w", encoding="utf-8") as f:
      json.dump(sicherung, f, ensure_ascii=False, indent=1)


def laden(pfad):
   """Liest eine Sicherungsdatei und prüft Format und Formatversion. / reads a backup file and checks the format and its version."""
   with open(pfad, encoding="utf-8") as f:
      s = json.load(f)
   if s.get("format") != FORMAT:
      raise ValueError(_T.KText("c_geraetesicherung.keine_sicherung"))
   if int(s.get("formatversion", 0)) > FORMATVERSION:
      raise ValueError(_T.KText("c_geraetesicherung.zu_neu"))
   return s


def passt(sicherung, treiber):
   """(ok, Hinweise) – paßt die Sicherung zu Modell und Firmware? / does the backup fit?"""
   g = sicherung.get("geraet", {})
   hinweise = []
   ok = True
   if g.get("modell") != treiber.b.schluessel:
      ok = False
      hinweise.append(_T.t("c_geraetesicherung.anderes_geraet", alt=g.get("name"), neu=treiber.b.name))
   if bool(g.get("fw2", True)) != bool(getattr(treiber, "neu", True)):
      ok = False
      hinweise.append(_T.t("c_geraetesicherung.fw_generation", alt="≥ 2" if g.get("fw2", True) else "< 2",
                                           neu="≥ 2" if getattr(treiber, "neu", True) else "< 2"))
   fw_alt, fw_neu = g.get("firmware", ""), getattr(treiber, "version", "")
   if fw_alt and fw_neu and fw_alt != fw_neu:
      hinweise.append(_T.t("c_geraetesicherung.fw_fassung", alt=fw_alt, neu=fw_neu))
   if g.get("seriennummer") and getattr(treiber, "seriennummer", "") and g["seriennummer"] != treiber.seriennummer:
      hinweise.append(_T.t("c_geraetesicherung.seriennummer", alt=g["seriennummer"], neu=treiber.seriennummer))
   return ok, hinweise


def vergleichen(alt, neu):
   """Liefert die Unterschiede zweier Sicherungen (alt = Datei, neu = Gerät jetzt): Liste (Teil, Stelle, Gerät, Sicherung).
   returns the differences between two backups: list (part, place, device, backup)."""
   erg = []

   def text(v):
      """Ein Wert als Text mit Einheit, „–“ wenn er fehlt. / a value as text with its unit, "–" if missing."""
      if v is None:
         return "–"
      w = v.get("wert", v.get("roh"))
      return "%s%s" % (w, (" " + v["einheit"]) if v.get("einheit") else "")

   for art, g in alt.get("parameter", {}).items():
      jetzt = neu.get("parameter", {}).get(art, {}).get("werte", {})
      for f, v in g.get("werte", {}).items():
         if f == "platzhalter":
            continue
         if jetzt.get(f, {}).get("roh") != v.get("roh"):
            erg.append(("parameter", "%s: %s" % (g.get("titel", art), v.get("titel", f)), text(jetzt.get(f)), text(v)))
   for i, e in enumerate(alt.get("datenbank", [])):
      j = neu.get("datenbank", [])[i] if i < len(neu.get("datenbank", [])) else {}
      for f, v in e.items():
         if f == "platz":
            continue
         if j.get(f, {}).get("roh") != v.get("roh"):
            erg.append(("datenbank", _T.t("c_geraetesicherung.platz_feld", nr=i + 1, feld=v.get("titel", f)), text(j.get(f)), text(v)))
   for k, e in alt.get("kanaele", {}).items():
      j = neu.get("kanaele", {}).get(k, {})
      for f, v in e.items():
         if f in ("kanal", "messende"):
            continue
         if j.get(f, {}).get("roh") != v.get("roh"):
            erg.append(("kanaele", _T.t("c_geraetesicherung.kanal_feld", nr=k, feld=v.get("titel", f)), text(j.get(f)), text(v)))
   return erg


def wiederherstellen(treiber, sicherung, teile, fortschritt=None):
   """Ausgewählte Teile schreiben (im Gerätethread). Liefert Liste der Fehler.
   Write the selected parts (device thread). Returns list of errors."""
   from . import treiber_alc8xxx as A8
   fehler = []
   if "parameter" in teile:
      for art, g in sicherung.get("parameter", {}).items():
         grp = treiber.b.parameter.get(art)
         if not grp or not grp.get("schreiben") or grp.get("nur_lesen"):
            continue
         try:
            treiber.parameter_schreiben(art, _roh(g.get("werte", {})))
         except Exception as e:
            fehler.append(_T.t("c_geraetesicherung.parameter_fehler", "de") % (art, getattr(e, "value", e)))
         if fortschritt:
            fortschritt(_T.t("c_geraetesicherung.parameter", art=art))
   if "datenbank" in teile:
      for e in sicherung.get("datenbank", []):
         w = _roh(e)
         try:
            treiber.db_schreiben(A8.DatenbankEintrag(**{k: w.get(k) for k in A8.DatenbankEintrag.FELDER}))
         except Exception as x:
            fehler.append(_T.t("c_geraetesicherung.platz_fehler", "de") % (w.get("platz", 0) + 1, getattr(x, "value", x)))
         if fortschritt:
            fortschritt(_T.t("c_geraetesicherung.platz", nr=w.get("platz", 0) + 1))
   if "kanaele" in teile:
      for k, e in sicherung.get("kanaele", {}).items():
         w = _roh(e)
         try:
            treiber.kanal_wiederherstellen(int(k), w)
         except Exception as x:
            fehler.append(_T.t("c_geraetesicherung.kanal_fehler", "de") % (k, getattr(x, "value", x)))
         if fortschritt:
            fortschritt(_T.t("c_geraetesicherung.kanal", nr=k))
   return fehler
