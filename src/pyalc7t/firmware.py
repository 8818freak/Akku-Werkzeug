# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Firmware-Hinweis – meldet ein Gerät eine ältere Firmware als die neueste uns bekannte Fassung,
# zeigt das Programm einen Hinweis (Gerätekopf, Webseite, App, Gerätedaten-Zeile). Es spielt NIE selbst etwas ein;
# ein Firmware-Update bleibt bewußt draußen. Die Daten stehen im Abschnitt [firmware] der Treiberdateien (nur Links,
# keine fremden Dateien); es gibt keine Netzabfrage im Programm.
# Mac app 0.9.2: firmware notice – if a device reports an older firmware than the newest version known to us, the
# program shows a notice (device header, web page, app, device data line). It NEVER flashes anything itself; a
# firmware update is deliberately left out. The data live in the [firmware] section of the driver files (links only,
# no third-party files); there is no network access in the program.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Aufbau des Abschnitts / layout of the section (alle Texte mit *_en für Englisch / all texts with *_en for English):
#   [firmware]
#   neueste = "2.08"                 # neueste bekannte Fassung ("" = unbekannt) / newest known version
#   update_moeglich = true           # false: kein Update möglich (z. B. fest programmierter Prozessor)
#   grund / grund_en                 # warum kein Update möglich ist / why no update is possible
#   empfehlung / empfehlung_en       # nur belegte Aussage, sonst leer / only documented statements, else empty
#   treiber_geprueft = []            # Fassungen, mit denen der Treiber am echten Gerät geprüft ist
#   treiber_unterlagen = ["2.08"]    # Fassungen, zu denen der Treiber nach Unterlagen geschrieben ist
#   warnungen / warnungen_en = []    # Warnhinweise des Herstellers / manufacturer's warnings
#   rat / rat_en                     # eigener Rat (deutlich als solcher gekennzeichnet) / own advice
#   [firmware.bezug] / [firmware.werkzeug] / [firmware.anleitung]
#      name, name_en, url (Herstellerquelle), archiv (Wayback-Schnappschuß), erreichbar (true/false), geprueft (Datum)
#   [[firmware.fassungen]]  fassung, auch = ["1.5"], datum, quelle, aenderungen, aenderungen_en
#   [[firmware.varianten]]  kennbuchstaben = ["i"], dazu Felder, die für diese Ausführung abweichen
#   Mac-App 0.9.4 (nach der Testfassung, Format mit dem Zwilling abgestimmt, Nr. 167):
#   bekannt = [{ version, datum, neu, neu_en, quelle }]   alle uns bekannten Stände mit Beleg (Anzeige Geräteinfo)
#   abgedeckt = "nach Unterlagen 2.01 bis 2.08"           Stände, die der Treiber abdeckt (Text mit Versionsnummern;
#                                                          „A bis B“ / „A–B“ = Bereich), abgedeckt_en wahlweise
#   geprueft = ["1.6"]                                     am echten Gerät geprüfte Stände (wie treiber_geprueft)
#   Meldet das Gerät eine Firmware außerhalb von „abgedeckt“, zeigt das Programm einen Warnhinweis (abdeckung());
#   es sperrt nichts.
#   0.9.4 (after the test build): known versions with evidence, the versions the driver covers (text with version
#   numbers, "A bis B" = range) and versions checked on a real device. A reported firmware outside "abgedeckt" gives a
#   warning notice (abdeckung()); nothing is blocked.
#
# Der Abschnitt zählt NICHT zur Treiber-Prüfsumme (sammlungen._kanonisch): er ändert nichts an dem, was das Programm
# an das Gerät schickt, und neue Firmware-Daten dürfen Freigaben nicht ungültig machen.
# The section does NOT count for the driver checksum: it changes nothing sent to the device, and new firmware data
# must not invalidate releases.
#
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import re

_ZAHL = re.compile(r"(\d+)\.(\d+)")


# =========================================================================== Versionen / versions
def zerlegen(text):
   """(Kennbuchstabe oder "", "2.08") aus einer Gerätemeldung wie „h2.08“, „FW h2.08, Serien-Nr. …“, „FW 1.27, HW 2.2“
   oder „V1.6“; ohne Versionsnummer ("", "").
   (identity letter or "", "2.08") from a device report; without a version number ("", "")."""
   s = str(text or "")
   m = _ZAHL.search(s)
   if not m:
      return "", ""
   vor = s[:m.start()].rstrip()
   if vor[-1:] in ("V", "v") and (len(vor) == 1 or not vor[-2].isalpha()):
      vor = vor[:-1].rstrip()                       # „V2.08“ / „h V2.08“
   b = vor[-1:] if vor and vor[-1].islower() and (len(vor) == 1 or not vor[-2].isalpha()) else ""
   return b, "%s.%s" % (m.group(1), m.group(2))


def _tupel(v):
   """(Hauptnummer, Nachkommastellen als Text) oder None. / (major, minor as text) or None."""
   m = _ZAHL.search(str(v or ""))
   return (int(m.group(1)), m.group(2)) if m else None


def vergleichen(a, b):
   """-1 (a älter), 0 (gleich), 1 (a neuer) oder None (nicht eindeutig vergleichbar). Die Nachkommastellen werden
   als ganze Zahl (ELV-Zählweise: 1.5 = 1.05) UND als Dezimalbruch verglichen; widersprechen sich beide (z. B. 2.1
   gegen 2.08), ist das Ergebnis None – dann vorsichtig formulieren.
   -1 (a older), 0 (equal), 1 (a newer) or None (not clearly comparable). The minor part is compared as an integer
   (ELV counting: 1.5 = 1.05) AND as a decimal fraction; if both disagree (e.g. 2.1 vs 2.08) the result is None."""
   ta, tb = _tupel(a), _tupel(b)
   if ta is None or tb is None:
      return None
   if ta[0] != tb[0]:
      return -1 if ta[0] < tb[0] else 1
   ga, gb = int(ta[1]), int(tb[1])
   da, db = float("0." + ta[1]), float("0." + tb[1])
   g = (ga > gb) - (ga < gb)
   d = (da > db) - (da < db)
   return g if g == d else None


# =========================================================================== Treiberdaten / driver data
def daten(b, kennbuchstabe=""):
   """Abschnitt [firmware] des (aufgelösten) Treibers, mit der passenden Variante überlagert; {} wenn keiner.
   the driver's [firmware] section overlaid with the matching variant; {} if none."""
   d = getattr(b, "daten", b) if b is not None else None
   fw = dict((d or {}).get("firmware") or {}) if isinstance(d, dict) else {}
   if not fw:
      return {}
   for v in fw.get("varianten") or []:
      if kennbuchstabe and kennbuchstabe in (v.get("kennbuchstaben") or []):
         fw.update({k: w for k, w in v.items() if k != "kennbuchstaben"})
         break
   fw.pop("varianten", None)
   return fw


def _norm(fw, version):
   """Bekannte Schreibweisen („1.5“ für „1.05“) auf die Hauptschreibweise bringen. / map known aliases."""
   for f in fw.get("fassungen") or []:
      if version == f.get("fassung") or version in (f.get("auch") or []):
         return f.get("fassung")
   return version


def _fassung(fw, version):
   """Eintrag der Fassung aus [[firmware.fassungen]] oder {}. / entry of the version or {}."""
   for f in fw.get("fassungen") or []:
      if f.get("fassung") == version:
         return f
   return {}


def _sp(sprache):
   """Sprache auf „de“/„en“ abbilden. / map the language to de/en."""
   return "en" if str(sprache or "").lower().startswith("en") else "de"


def _x(d, k, sp):
   """Text in der Sprache (k_en), sonst Deutsch. / text in the language, else German."""
   if sp == "en" and d.get(k + "_en"):
      return d[k + "_en"]
   return d.get(k, "")


def _t(schluessel, sp, **w):
   """Katalogtext aus [firmware_hinweis]. / catalogue text from [firmware_hinweis]."""
   from . import texte
   return texte.t("firmware_hinweis." + schluessel, sp, **w)


def _link(d, sp):
   """Link-Eintrag (Bezug/Werkzeug/Anleitung) für die Anzeige. / link entry for display."""
   if not d:
      return None
   # Mac-App 0.9.2 (Mathias): Rangfolge Archiv (Wayback) → Hersteller → Händler; nur in der privaten Sammlung
   # vorhanden → kein Link, nur „öffentlich nicht mehr erhältlich“ (quelle_art = "keine").
   # order archive → manufacturer → dealer; private collection only → no link, only "no longer publicly available".
   art = d.get("quelle_art") or ("archiv" if d.get("archiv") else ("hersteller" if d.get("url") else "keine"))
   erreichbar = d.get("erreichbar", True) is not False
   url, archiv = ("", "") if art == "keine" else (d.get("url", ""), d.get("archiv", ""))
   e = dict(name=_x(d, "name", sp), url=url, archiv=archiv, link=archiv or url, quelle_art=art,
            erreichbar=erreichbar and art != "keine", geprueft=d.get("geprueft", ""))
   if art == "keine":
      e["hinweis"] = _t("nicht_oeffentlich", sp)
   elif not erreichbar:
      e["hinweis"] = _t("nicht_erhaeltlich", sp)
   return e


def neuer_als_bekannt(b, gemeldete_fw):
   """True, wenn die gemeldete Firmware neuer ist als jede dem Treiber bekannte Fassung (→ Rückfrage vor dem
   Schreiben, Treibertest bitten). Unbekannt oder nicht vergleichbar → False.
   True if the reported firmware is newer than every version known to the driver (→ ask before writing)."""
   kb, v = zerlegen(gemeldete_fw)
   fw = daten(b, kb)
   if not v or not fw:
      return False
   bekannt = [f.get("fassung") for f in fw.get("fassungen") or [] if f.get("fassung")]
   if fw.get("neueste"):
      bekannt.append(fw["neueste"])
   if not bekannt:
      return False
   v = _norm(fw, v)
   return all(vergleichen(v, x) == 1 for x in bekannt)


def hinweis(b, gemeldete_fw, sprache="de"):
   """Firmware-Hinweis als dict oder None (kein Hinweis nötig/möglich). Felder: art („aelter“, „unklar“, „neuer“),
   gemeldet, neueste, zusatz (für die Gerätedaten-Zeile), text (eine Zeile), aenderungen, empfehlung,
   treiber_geprueft, treiber_text, update_moeglich, update_text, bezug/werkzeug/anleitung (name, url, archiv,
   erreichbar, hinweis), warnungen, rat. Das Programm spielt nie etwas ein.
   firmware notice as dict or None. The program never flashes anything."""
   sp = _sp(sprache)
   kb, v = zerlegen(gemeldete_fw)
   fw = daten(b, kb)
   if not v or not fw:
      return None
   v = _norm(fw, v)
   neueste = str(fw.get("neueste") or "")
   if neuer_als_bekannt(b, gemeldete_fw):
      art = "neuer"
   elif not neueste:
      return None
   else:
      c = vergleichen(v, neueste)
      if c == 0 or c == 1:
         return None
      art = "aelter" if c == -1 else "unklar"
   update = fw.get("update_moeglich", True) is not False
   f = _fassung(fw, neueste)
   aend = _x(f, "aenderungen", sp) or _t("aenderungen_unbekannt", sp)
   geprueft = neueste in geprueft_liste(fw)
   if geprueft:
      ttext = _t("treiber_geprueft", sp, fw=neueste)
   elif neueste in (fw.get("treiber_unterlagen") or []):
      ttext = _t("treiber_unterlagen", sp, fw=neueste)
   else:
      ttext = _t("treiber_nicht_geprueft", sp, fw=neueste)
   if art == "neuer":
      zusatz = _t("zusatz_neuer", sp)
      text = _t("neuer_als_bekannt", sp, fw=v)
   elif art == "unklar":
      zusatz = _t("zusatz_unklar", sp, neueste=neueste)
      text = _t("text_unklar", sp, fw=v, neueste=neueste)
   else:
      zusatz = _t("zusatz_aelter", sp, neueste=neueste)
      text = _t("text_aelter", sp, fw=v, neueste=neueste)
   if not update:
      utext = _t("kein_update", sp) + ((" – " + _x(fw, "grund", sp)) if fw.get("grund") else "")
   else:
      utext = _t("nur_hinweis", sp)
   erg = dict(art=art, gemeldet=v, neueste=neueste, zusatz=zusatz, text=text, aenderungen=aend,
              empfehlung=_x(fw, "empfehlung", sp), treiber_geprueft=geprueft, treiber_text=ttext,
              update_moeglich=update, update_text=utext,
              bezug=_link(fw.get("bezug"), sp) if update else None,
              werkzeug=_link(fw.get("werkzeug"), sp) if update else None,
              anleitung=_link(fw.get("anleitung"), sp) if update else None,
              warnungen=list(fw.get("warnungen_en") if sp == "en" and fw.get("warnungen_en") else
                             fw.get("warnungen") or []),
              rat=_x(fw, "rat", sp))
   if art == "neuer":
      erg.update(aenderungen="", bezug=None, werkzeug=None, anleitung=None, warnungen=[])
   return erg


def zusatz(b, gemeldete_fw, sprache="de"):
   """Kurzer Zusatz für die Gerätedaten-Zeile, z. B. „– neuere 2.06 bekannt“; sonst "".
   short suffix for the device data line, e.g. "– newer 2.06 known"; else ""."""
   try:
      h = hinweis(b, gemeldete_fw, sprache)
   except Exception:
      _plog.debug("zusatz: Firmware-Hinweis", exc_info=True)
      return ""
   return (h or {}).get("zusatz", "")


def zusatz_fuer(treiber_schluessel, gemeldete_fw, sprache="de"):
   """Wie zusatz(), aber mit dem Treiberschlüssel (für geraetemerker). / like zusatz(), by driver key."""
   return zusatz(_beschreibung(treiber_schluessel), gemeldete_fw, sprache)


def hinweis_fuer(treiber_schluessel, gemeldete_fw, sprache="de"):
   """Wie hinweis(), aber mit dem Treiberschlüssel (für die API). / like hinweis(), by driver key."""
   try:
      return hinweis(_beschreibung(treiber_schluessel), gemeldete_fw, sprache)
   except Exception:
      _plog.debug("hinweis_fuer: Firmware-Hinweis", exc_info=True)
      return None


def _beschreibung(schluessel):
   """Treiberbeschreibung zum Schlüssel oder None. / driver description for the key or None."""
   if not schluessel:
      return None
   try:
      from . import treiberdatei
      return treiberdatei.beschreibung(str(schluessel))
   except Exception:
      _plog.warning("_beschreibung: Treiberbeschreibung nicht ladbar", exc_info=True)
      return None


def zeilen(h):
   """Mehrzeiliger Klartext eines Hinweises (Gerätekopf, Rückfrage). / multi-line plain text of a notice."""
   if not h:
      return []
   z = [h["text"]]
   if h["art"] != "neuer":
      z.append(h["aenderungen"])
      if h.get("empfehlung"):
         z.append(h["empfehlung"])
      z.append(h["treiber_text"])
   z.append(h["update_text"])
   for k in ("bezug", "werkzeug", "anleitung"):
      e = h.get(k)
      if e:
         z.append("%s: %s%s" % (e["name"], e["link"], (" – " + e["hinweis"]) if e.get("hinweis") else ""))
   z.extend(h.get("warnungen") or [])
   if h.get("rat"):
      z.append(h["rat"])
   return [x for x in z if x]


# =========================================================================== Mac-App 0.9.4: Abdeckung / coverage
_BIS = re.compile(r"\s*(bis|–|—|-|to)\s*")


def geprueft_liste(fw):
   """Am echten Gerät geprüfte Stände: treiber_geprueft (0.9.2) und geprueft (0.9.4) zusammen.
   versions checked on a real device: treiber_geprueft (0.9.2) and geprueft (0.9.4) together."""
   erg = []
   for v in list(fw.get("treiber_geprueft") or []) + list(fw.get("geprueft") or []):
      if v not in erg:
         erg.append(v)
   return erg


def abgedeckt_bereiche(fw):
   """Bereiche [(von, bis)] aus „abgedeckt“: Versionsnummern im Text, „A bis B“ / „A–B“ als Bereich, sonst einzeln.
   ranges [(from, to)] from "abgedeckt": version numbers in the text, "A bis B" / "A–B" as a range, else single."""
   ab = fw.get("abgedeckt")
   texte_ = [ab] if isinstance(ab, str) else [x for x in ab or [] if isinstance(x, str)] if isinstance(ab, list) else []
   erg = []
   for s in texte_:
      treffer = list(_ZAHL.finditer(s))
      i = 0
      while i < len(treffer):
         a = treffer[i]
         if i + 1 < len(treffer) and _BIS.fullmatch(s[a.end():treffer[i + 1].start()]):
            erg.append((a.group(0), treffer[i + 1].group(0)))
            i += 2
         else:
            erg.append((a.group(0), a.group(0)))
            i += 1
   return erg


def abgedeckt(b, gemeldete_fw):
   """True (liegt in „abgedeckt“), False (sicher außerhalb), None (keine Angabe, keine Versionsnummer oder nicht
   eindeutig vergleichbar). / True (covered), False (clearly outside), None (no data or not clearly comparable)."""
   kb, v = zerlegen(gemeldete_fw)
   fw = daten(b, kb)
   bereiche = abgedeckt_bereiche(fw) if fw else []
   if not v or not bereiche:
      return None
   v = _norm(fw, v)
   unklar = False
   for von, bis in bereiche:
      c1, c2 = vergleichen(v, _norm(fw, von)), vergleichen(v, _norm(fw, bis))
      if c1 in (0, 1) and c2 in (-1, 0):
         return True
      if c1 is None or c2 is None:
         unklar = True
   return None if unklar else False


def abdeckung(b, gemeldete_fw, sprache="de"):
   """Warnhinweis, wenn die gemeldete Firmware nicht in „abgedeckt“ liegt: dict(art „nicht_abgedeckt“|„unklar“,
   gemeldet, abgedeckt, text) oder None. Nur ein Hinweis – das Programm sperrt nichts.
   warning notice if the reported firmware is not covered, or None. Notice only – nothing is blocked."""
   sp = _sp(sprache)
   kb, v = zerlegen(gemeldete_fw)
   fw = daten(b, kb)
   if not v or not fw or fw.get("abgedeckt") is None:
      return None
   r = abgedeckt(b, gemeldete_fw)
   if r is True:
      return None
   ab = fw.get("abgedeckt_en") if sp == "en" and fw.get("abgedeckt_en") else fw.get("abgedeckt")
   ab = "; ".join(ab) if isinstance(ab, list) else str(ab or "")
   if r is None and not abgedeckt_bereiche(fw):
      return None
   art = "nicht_abgedeckt" if r is False else "unklar"
   from . import texte
   return dict(art=art, gemeldet=v, abgedeckt=ab, text=texte.t("c_fmt094.fw_" + art, sp, fw=v, abgedeckt=ab))


def abdeckung_fuer(treiber_schluessel, gemeldete_fw, sprache="de"):
   """Wie abdeckung(), aber mit dem Treiberschlüssel (für die API). / like abdeckung(), by driver key."""
   try:
      return abdeckung(_beschreibung(treiber_schluessel), gemeldete_fw, sprache)
   except Exception:
      _plog.debug("abdeckung_fuer: Firmware-Abdeckung", exc_info=True)
      return None
