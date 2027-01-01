# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später), Version 3.4:
# „Sammlungen aktualisieren …“ – Akkuvorlagen (.akkuvorlage) und Ladetreiber (.ladetreiber) aus einem
# gemeinsamen Archiv holen. Regeln:
#   * ab Werk AUS; erst nach ausdrücklicher Einwilligung (widerrufbar in den Einstellungen),
#   * nur auf Knopfdruck, nie automatisch, keine Updateprüfung im Hintergrund,
#   * Quelle einstellbar (GitHub-Archiv, lokaler Ordner, file://-Adresse oder ZIP-Datei),
#   * index.toml mit Datei, Art, Version, SHA-256 und Status (geprüft/ungeprüft); Prüfsumme wird kontrolliert,
#   * vor der Übernahme Liste neu/geändert mit Feldvergleich; Ablage in eigenen Ordnern
#     <Datenordner>/Sammlungen/Akkuvorlagen und …/Ladetreiber – eigene Dateien werden nie überschrieben
#     (sie haben beim Laden ohnehin Vorrang),
#   * heruntergeladene Ladetreiber mit Status „ungeprüft“: nur lesen; Schreibbefehle erst nach Bestätigung
#     je Gerät (Treiberfreigaben.json, wie die Lagerspannungs-Freischaltung).
# Mac app extension to pyalc7t (GPLv2 or later), version 3.4:
# "update collections" – battery templates and charger drivers from a shared archive. Off by default, only
# after explicit consent (revocable), only on request, never automatic; configurable source; index.toml with
# file, kind, version, SHA-256 and status; list of new/changed items with field comparison before installing;
# own files are never overwritten; unverified drivers are read-only until confirmed per device.
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import hashlib
import io
import json
import os
import tomllib
import urllib.parse
import urllib.request
import zipfile

from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue

# Mac-App 0.9.3.1: gespeicherte Status-/Zustandswerte (Kennungen, Anzeige über den Katalog)
# stored status/condition values (identifiers, displayed via the catalogue)
GEPRUEFT = _T.kennung("geprüft")
UNGEPRUEFT = _T.kennung("ungeprüft")
GEAENDERT = _T.kennung("geändert")
_STATUS_KEY = {GEPRUEFT: "status_geprueft", UNGEPRUEFT: "status_ungeprueft"}
_ZUSTAND_KEY = {"neu": "zustand_neu", GEAENDERT: "zustand_geaendert", "gleich": "zustand_gleich", "fehler": "zustand_fehler"}


def _status_text(s):
   """Status zur Anzeige (unbekannte Werte unverändert). / status for display (unknown values unchanged)."""
   return _T.t("c_sammlungen." + _STATUS_KEY[s]) if s in _STATUS_KEY else str(s)


def _zustand_text(z):
   """Zustand zur Anzeige. / condition for display."""
   return _T.t("c_sammlungen." + _ZUSTAND_KEY[z]) if z in _ZUSTAND_KEY else str(z)

NAME = "pyalc7t"
ARCHIV = _T.kennung("8818freak/Akku-Werkzeug-Sammlungen")
STD_QUELLE = "https://github.com/%s/archive/refs/heads/main.zip" % ARCHIV
INDEX_FORMAT = "akku-werkzeug-sammlungen-index"
# (Ordnername, Endung) – Ordnernamen sind Kennungen / (folder name, extension) – folder names are identifiers
ARTEN = {"akkuvorlage": (_T.kennung("Akkuvorlagen"), ".akkuvorlage"), "ladetreiber": (_T.kennung("Ladetreiber"), ".ladetreiber")}
GROESSE_MAX = 20 * 1024 * 1024        # Schutz gegen übergroße Archive / guard against oversized archives


class SammlungFehler(Exception):
   pass


# --------------------------------------------------------------------------- Ordner / folders
def basis_ordner():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Sammlungen")


def ordner(art_ordner):
   """art_ordner: "Akkuvorlagen" oder "Ladetreiber". / folder of downloaded files."""
   return os.path.join(basis_ordner(), art_ordner)


def _status_datei():
   return os.path.join(basis_ordner(), "status.json")


def _json_laden(pfad):
   """Liest eine JSON-Datei; fehlt sie oder ist sie kaputt, gibt es ein leeres dict. / reads a JSON file; missing or broken gives an empty dict."""
   try:
      with open(pfad, encoding="utf-8") as f:
         return json.load(f)
   except (OSError, ValueError):
      return {}


def _json_speichern(pfad, d):
   """Schreibt JSON erst nach „.neu“ und ersetzt dann (nie halbe Dateien). / writes JSON to ".neu" first, then replaces (never half files)."""
   os.makedirs(os.path.dirname(pfad), exist_ok=True)
   with open(pfad + ".neu", "w", encoding="utf-8") as f:
      json.dump(d, f, ensure_ascii=False, indent=1)
   os.replace(pfad + ".neu", pfad)


def status_von(datei):
   """Status („geprüft“/„ungeprüft“) einer heruntergeladenen Datei; unbekannt = „ungeprüft“.
   status of a downloaded file; unknown = unverified."""
   e = _json_laden(_status_datei()).get(os.path.basename(datei))
   return (e or {}).get("status", UNGEPRUEFT)


def installiert():
   """Name → Eintrag (art, version, sha256, status, quelle, datum) der übernommenen Dateien."""
   return _json_laden(_status_datei())


# --------------------------------------------------------------------------- Einwilligung / consent
def _cfg(param, vorgabe):
   """Liest eine Einstellung dieses Bereichs, sonst die Vorgabe. / reads a setting of this section, else the default."""
   try:
      from .alcconfig import ALCCONFIG
      return ALCCONFIG.get(NAME, param, vorgabe)
   except Exception:
      return vorgabe


def _cfg_setzen(param, wert):
   """Setzt und speichert eine Einstellung dieses Bereichs. / sets and saves a setting of this section."""
   try:
      from .alcconfig import ALCCONFIG
      ALCCONFIG.put(NAME, param, wert)
      ALCCONFIG.save()
   except Exception:
      pass


def einwilligung():
   """True nur nach ausdrücklicher Einwilligung (ab Werk False). / True only after explicit consent."""
   return _cfg("sammlungen_einwilligung", False) is True


def einwilligung_setzen(ja):
   _cfg_setzen("sammlungen_einwilligung", bool(ja))


def quelle():
   q = _cfg("sammlungen_quelle", STD_QUELLE)
   return (q or "").strip() or STD_QUELLE


def quelle_setzen(q):
   _cfg_setzen("sammlungen_quelle", (q or "").strip() or STD_QUELLE)


def ist_netzquelle(q):
   return urllib.parse.urlparse(q).scheme.lower() in ("http", "https")


# --------------------------------------------------------------------------- Holen / fetch
class _Archiv(object):
   """Einheitlicher Zugriff auf Ordner oder ZIP (auch mit Oberordner wie „…-main/“).
   uniform access to a folder or a ZIP (also with a top folder like "…-main/")."""

   def __init__(self, ordner_=None, zipdaten=None):
      """Quelle ist ein Ordner oder ZIP-Daten im Speicher (gemeinsamer Oberordner wird erkannt).
      the source is a folder or ZIP data in memory (a common top folder is detected)."""
      self.ordner = ordner_
      self.zip = zipfile.ZipFile(io.BytesIO(zipdaten)) if zipdaten is not None else None
      self.praefix = ""
      if self.zip is not None:
         namen = [n for n in self.zip.namelist() if n.endswith("index.toml")]
         if not namen:
            raise SammlungFehler(_T.t("vm093j.fe_050", "de"))
         namen.sort(key=lambda n: n.count("/"))
         self.praefix = namen[0][:-len("index.toml")]
      elif not os.path.isfile(os.path.join(self.ordner, "index.toml")):
         raise SammlungFehler(_T.t("vm093j.fe_052", "de") % self.ordner)

   def lesen(self, rel):
      """Liest eine Datei relativ zur Quelle; „..“ ist verboten (kein Ausbruch aus dem Archiv).
      reads a file relative to the source; ".." is forbidden (no escape from the archive)."""
      rel = rel.replace("\\", "/").lstrip("/")
      if ".." in rel.split("/"):
         raise SammlungFehler(_T.t("vm093j.fe_117", "de") % rel)
      if self.zip is not None:
         try:
            return self.zip.read(self.praefix + rel)
         except KeyError:
            raise SammlungFehler(_T.t("vm093j.fe_032", "de") % rel)
      p = os.path.join(self.ordner, *rel.split("/"))
      try:
         with open(p, "rb") as f:
            return f.read()
      except OSError:
         raise SammlungFehler(_T.t("vm093j.fe_033", "de") % rel)


def holen(q=None, netz_erlaubt=None):
   """Archiv öffnen. Netzadressen nur mit Einwilligung (netz_erlaubt=None → einwilligung()).
   open the archive; network addresses only with consent."""
   q = q or quelle()
   u = urllib.parse.urlparse(q)
   if ist_netzquelle(q):
      if not (einwilligung() if netz_erlaubt is None else netz_erlaubt):
         raise SammlungFehler(_T.t("vm093j.fe_090", "de"))
      pass
      req = urllib.request.Request(q, headers={"User-Agent": "Akku-Werkzeug-Sammlungen"})
      with urllib.request.urlopen(req, timeout=30) as r:
         daten = r.read(GROESSE_MAX + 1)
      if len(daten) > GROESSE_MAX:
         raise SammlungFehler(_T.t("vm093j.fe_020", "de"))
      return _Archiv(zipdaten=daten)
   if u.scheme.lower() == "file":
      pfad = urllib.parse.unquote(u.path)
   elif u.scheme == "" or len(u.scheme) == 1:   # Pfad (auch C:\…) / path
      pfad = os.path.expanduser(q)
   else:
      raise SammlungFehler(_T.t("vm093j.fe_110", "de") % q)
   if os.path.isdir(pfad):
      return _Archiv(ordner_=pfad)
   if os.path.isfile(pfad):
      with open(pfad, "rb") as f:
         return _Archiv(zipdaten=f.read(GROESSE_MAX + 1))
   raise SammlungFehler(_T.t("vm093j.fe_095", "de") % pfad)


def index_lesen(archiv):
   """Liest und prüft index.toml (Format und Formatversion ≤ 1). / reads and checks index.toml (format and format version ≤ 1)."""
   try:
      idx = tomllib.loads(archiv.lesen("index.toml").decode("utf-8"))
   except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
      raise SammlungFehler(_T.t("vm093j.fe_113", "de") % e)
   if idx.get("format") != INDEX_FORMAT:
      raise SammlungFehler(_T.t("vm093j.fe_114", "de") % INDEX_FORMAT)
   if int(idx.get("formatversion", 0)) > 1:
      raise SammlungFehler(_T.t("vm093j.fe_115", "de"))
   return idx


# --------------------------------------------------------------------------- Vergleich / comparison
def _flach(d, pfad=""):
   """verschachteltes dict → {"a.b": wert}; Tabellenlisten als Ganzes. / flatten nested dict."""
   erg = {}
   for k, v in d.items():
      p = pfad + "." + k if pfad else k
      if isinstance(v, dict):
         erg.update(_flach(v, p))
      else:
         erg[p] = v
   return erg


def _feldvergleich(alt, neu):
   """Liste (Feld, alt, neu) der Unterschiede. / list of differences."""
   a, n = _flach(alt or {}), _flach(neu or {})
   erg = []
   for k in sorted(set(a) | set(n)):
      if k.startswith("_") or ("." + k).endswith(".stand"):
         continue
      if a.get(k) != n.get(k):
         erg.append((k, a.get(k), n.get(k)))
   return erg


def _kurz(w):
   t = "–" if w is None else str(w)
   return t if len(t) <= 60 else t[:57] + "…"


def _pruefen_vorlagen(name, daten):
   """Prüft eine Vorlagen-Sammlung, indem der Akkukatalog sie liest. / checks a template collection by letting the battery catalogue read it."""
   from . import akkukatalog as K
   s = K.sammlung_lesen(name, False, text=daten.decode("utf-8"))
   return s


def _pruefen_treiber(name, daten, andere):
   """Treiber prüfen; basiert_auf gegen andere Treiber im Archiv und die vorhandenen auflösen.
   check a driver; resolve basiert_auf against other archive drivers and the installed ones."""
   from . import treiberdatei as T
   try:
      d = tomllib.loads(daten.decode("utf-8"))
   except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
      return None, [_T.t("c_sammlungen.schreibfehler", "de") % e]
   roh = dict(T._alle_roh()[0])
   roh.update(andere)
   aufgeloest = d
   try:
      if d.get("basiert_auf"):
         aufgeloest = T._aufloesen(d, name, roh)
   except T.TreiberdateiFehler as e:
      return d, e.meldungen
   return aufgeloest, T.pruefen(aufgeloest, name)


def vergleichen(archiv=None, q=None, netz_erlaubt=None):
   """Index lesen, Dateien laden, prüfen, mit dem Vorhandenen vergleichen.
   Liefert dict(stand, eintraege=[…], fehler=[…]); jeder Eintrag: name, art, pfad, version, status, sha256,
   daten, zustand ("neu" | "geändert" | "gleich" | "fehler"), fehler, unterschiede (Text-Zeilen), eigen_vorrang.
   read the index, load, check and compare with what is installed."""
   from . import akkukatalog as K, treiberdatei as T
   archiv = archiv or holen(q, netz_erlaubt)
   idx = index_lesen(archiv)
   inst = installiert()
   erg = dict(stand=idx.get("stand", ""), eintraege=[], fehler=[])
   roh_neu = {}
   geladen = []
   for e in idx.get("datei", []):
      art = e.get("art")
      pfad = e.get("pfad", "")
      name = os.path.basename(pfad)
      ein = dict(name=name, art=art, pfad=pfad, version=e.get("version", ""), status=e.get("status", UNGEPRUEFT),
                 sha256=(e.get("sha256") or "").lower(), titel=e.get("titel", name), daten=None, zustand="fehler",
                 fehler=[], unterschiede=[], eigen_vorrang=[])
      erg["eintraege"].append(ein)
      if art not in ARTEN:
         ein["fehler"].append(_T.t("c_sammlungen.art_unbekannt", "de") % art); continue
      if not name.endswith(ARTEN[art][1]):
         ein["fehler"].append(_T.t("c_sammlungen.endung", "de") % ARTEN[art][1]); continue
      if ein["status"] not in (GEPRUEFT, UNGEPRUEFT):
         ein["status"] = UNGEPRUEFT
      try:
         daten = archiv.lesen(pfad)
      except SammlungFehler as x:
         ein["fehler"].append(str(x)); continue
      if hashlib.sha256(daten).hexdigest() != ein["sha256"]:
         ein["fehler"].append(_T.t("c_sammlungen.sha_falsch", "de")); continue
      ein["daten"] = daten
      if art == "ladetreiber":
         try:
            d = tomllib.loads(daten.decode("utf-8"))
            if d.get("schluessel"):
               roh_neu[d["schluessel"]] = (name, d)
         except (UnicodeDecodeError, tomllib.TOMLDecodeError):
            pass
      geladen.append(ein)
   # Vorhandenes (ohne eigene Dateien) / installed (without own files)
   kat = K.alle()
   eigene_ids = {kid for kid, v in kat["vorlagen"].items() if v.get("_eigen")}
   vorlagen_alt = {}
   for s in kat["sammlungen"]:
      if s.get("herkunft") in ("eingebaut", "sammlung"):
         for v in s["vorlagen"]:
            vorlagen_alt[v["id"]] = v
   treiber_alt = {}
   for datei_, eigen_, schl, herkunft in T._alle_roh()[2]:
      if herkunft != "eigen":
         try:
            treiber_alt[schl] = T.laden(datei_, False, None, herkunft).daten
         except T.TreiberdateiFehler:
            pass
   eigene_treiber = {schl for datei_, eigen_, schl, herkunft in T._alle_roh()[2] if herkunft == "eigen"}
   for ein in geladen:
      alt_inst = inst.get(ein["name"])
      if ein["art"] == "akkuvorlage":
         s = _pruefen_vorlagen(ein["name"], ein["daten"])
         if s["fehler"] and not s["vorlagen"]:
            ein["fehler"] += s["fehler"]; continue
         ein["fehler"] += [_T.t("c_sammlungen.vorlage_uebersprungen", "de") % f for f in s["fehler"]]
         for v in s["vorlagen"]:
            alt = vorlagen_alt.get(v["id"])
            if alt is None:
               ein["unterschiede"].append(_T.t("c_sammlungen.neu_zeile", "de") % (v.get("bezeichnung") or v["id"]))
            else:
               diff = _feldvergleich({k: w for k, w in alt.items() if not k.startswith("_")},
                                     {k: w for k, w in v.items() if not k.startswith("_")})
               if diff:
                  ein["unterschiede"].append(_T.t("c_sammlungen.geaendert_zeile", "de") % (v.get("bezeichnung") or v["id"], "; ".join(
                     "%s %s → %s" % (f, _kurz(a), _kurz(n)) for f, a, n in diff[:8]) + (" …" if len(diff) > 8 else "")))
            if v["id"] in eigene_ids:
               ein["eigen_vorrang"].append(v["id"])
      else:
         andere = {k: w for k, w in roh_neu.items() if w[0] != ein["name"]}
         d, fehler = _pruefen_treiber(ein["name"], ein["daten"], andere)
         if fehler:
            ein["fehler"] += fehler; continue
         schl = d.get("schluessel")
         alt = treiber_alt.get(schl)
         if alt is None:
            ein["unterschiede"].append(_T.t("c_sammlungen.neuer_treiber", "de") % (d.get("name", schl), schl))
         else:
            diff = _feldvergleich({k: w for k, w in alt.items() if k != "basis"}, d)
            for f, a, n in diff[:15]:
               ein["unterschiede"].append(_T.t("c_sammlungen.feld_zeile", "de", feld=f, alt=_kurz(a), neu=_kurz(n)))
            if len(diff) > 15:
               ein["unterschiede"].append(_T.t("c_sammlungen.weitere_felder", "de") % (len(diff) - 15))
         if schl in eigene_treiber:
            ein["eigen_vorrang"].append(schl)
      if alt_inst and alt_inst.get("sha256") == ein["sha256"]:
         ein["zustand"] = "gleich"
         if alt_inst.get("status") != ein["status"]:
            ein["zustand"] = GEAENDERT
            ein["unterschiede"] = [_T.t("c_sammlungen.status_zeile", "de") % (alt_inst.get("status", "–"), ein["status"])]
      elif alt_inst or ein["unterschiede"] and not all(u.startswith("neu") for u in ein["unterschiede"]):
         ein["zustand"] = GEAENDERT
      elif not ein["unterschiede"]:
         ein["zustand"] = "gleich"     # entspricht der mitgelieferten Fassung / same as built-in
         ein["unterschiede"] = [_T.t("c_sammlungen.wie_mitgeliefert", "de")]
      else:
         ein["zustand"] = "neu"
      if alt_inst and alt_inst.get("sha256") != ein["sha256"] and not ein["unterschiede"]:
         ein["unterschiede"].append(_T.t("c_sammlungen.nur_kommentare", "de"))
   return erg


def uebernehmen(eintraege, q=None):
   """Gewählte Einträge in die Sammlungsordner schreiben (nie in die eigenen Ordner) und neu laden.
   write the chosen entries into the collection folders (never into the own folders) and reload."""
   from . import akkukatalog as K, treiberdatei as T
   st = installiert()
   geschrieben = []
   for e in eintraege:
      if e.get("daten") is None or e.get("zustand") in ("fehler", "gleich"):
         continue
      o = ordner(ARTEN[e["art"]][0])
      os.makedirs(o, exist_ok=True)
      ziel = os.path.join(o, e["name"])
      with open(ziel + ".neu", "wb") as f:
         f.write(e["daten"])
      os.replace(ziel + ".neu", ziel)
      st[e["name"]] = dict(art=e["art"], version=e.get("version", ""), sha256=e["sha256"], status=e["status"],
                           quelle=q or quelle(), datum=datetime.datetime.now().isoformat(timespec="seconds"))
      geschrieben.append(ziel)
   _json_speichern(_status_datei(), st)
   K.alle(neu_laden=True)
   T.alle(True)
   try:
      from . import treiber
      treiber.modelle(True)
   except Exception:
      _plog.warning("uebernehmen: Treiberliste neu lesen", exc_info=True)
   return geschrieben


def entfernen(name):
   """Entfernt eine heruntergeladene Datei wieder und vergißt sie. / removes a downloaded file again and forgets it."""
   st = installiert()
   e = st.pop(name, None)
   if e:
      p = os.path.join(ordner(ARTEN[e["art"]][0]), name)
      if os.path.exists(p):
         os.remove(p)
      _json_speichern(_status_datei(), st)


# --------------------------------------------------------------------------- Treiberfreigabe / driver unlock
def _freigabe_datei():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Treiberfreigaben.json")


# Abschnitte außerhalb der Treiber-Prüfsumme (siehe _kanonisch) / sections outside the driver checksum
AUSSERHALB_PRUEFSUMME = ("basis", "firmware", "merkmale", "funktionen", "frontplatte", "anzeige", "vertriebsnamen",
                         "ausfuehrungen", "bezugsquellen")


def _kanonisch(d):
   """Kanonische, JSON-taugliche Form eines (aufgelösten) Treibers ohne „basis“ – für Hash und Vergleich.
   canonical JSON-able form of a (resolved) driver without "basis" – for the hash and comparison.
   Mac-App 0.9.2: auch ohne den Abschnitt „firmware“ (Firmware-Hinweis: Stände, Links). Er ändert nichts an dem, was
   das Programm an das Gerät schickt; neue Firmware-Daten oder geprüfte Links dürfen Freigaben und bestätigte
   Erststarts nicht ungültig machen. Alle Hashes von vor 0.9.2 bleiben gleich (dort gab es den Abschnitt nicht).
   0.9.2: also without the "firmware" section (firmware notice: versions, links). It changes nothing sent to the
   device; new firmware data must not invalidate releases. All hashes from before 0.9.2 stay the same.
   Mac-App 0.9.4: ebenso ohne „merkmale“ (Merkmalskatalog: Verpolschutz usw. – Wissen über das Gerät, keine Befehle);
   neue Merkmalswerte dürfen Freigaben nicht ungültig machen, alle älteren Hashes bleiben gleich.
   0.9.4: likewise without "merkmale" (feature catalogue: knowledge about the device, no commands); older hashes stay.
   Mac-App 0.9.4 (Programmnamen): in [[programme]] zählen die reinen Anzeigefelder (geraetename, beschreibung,
   beschreibung_en, endwert, quelle – programmnamen.ANZEIGEFELDER) nicht mit; code/app/name usw. bleiben drin.
   0.9.4 (program names): in [[programme]] the display-only fields do not count; code/app/name etc. stay in.
   Mac-App 0.9.4 (Geräteentwürfe): ebenso ohne [[funktionen]] und [frontplatte] (funktionen.py). Sie enthalten keine
   Befehle – nur Gerätenamen, Parameterbereiche, Bedienschritte, Quellen und nur_am_geraet, das das Senden nur
   EINSCHRÄNKT, nie freigibt. Neue Funktionsangaben dürfen Freigaben nicht ungültig machen; alle Hashes von vor diesem
   Schritt bleiben gleich (die 14 Treiber mit Protokoll hatten keinen dieser Abschnitte).
   0.9.4 (device drafts): likewise without [[funktionen]] and [frontplatte]: no commands, only names, ranges, key
   steps, sources and nur_am_geraet, which only RESTRICTS sending. Older hashes stay the same.
   Mac-App 0.9.4 (nach der Testfassung): ebenso ohne [anzeige], vertriebsnamen, ausfuehrungen und bezugsquellen
   (AUSSERHALB_PRUEFSUMME) – Wissen über Gerät, Namen und Bezug, keine Befehle; ältere Hashes bleiben gleich.
   0.9.4 (after the test build): likewise without [anzeige], sales names, versions and sources; older hashes stay."""
   from .programmnamen import ANZEIGEFELDER
   aus = {k: w for k, w in d.items() if k not in AUSSERHALB_PRUEFSUMME}
   if isinstance(aus.get("programme"), list):
      aus["programme"] = [{f: v for f, v in p.items() if f not in ANZEIGEFELDER} if isinstance(p, dict) else p
                          for p in aus["programme"]]
   return json.loads(json.dumps(aus, sort_keys=True, ensure_ascii=False, default=str))


def treiber_hash(b):
   """Mac-App 3.4.1: SHA-256 des AUFGELÖSTEN Treibers (alle basiert_auf-Stufen eingerechnet) – genau das, was
   das Programm an das Gerät schickt. Ändert sich ein Basistreiber, ändert sich der Hash.
   SHA-256 of the RESOLVED driver (all basiert_auf levels) – exactly what the program uses."""
   t = json.dumps(_kanonisch(b.daten), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
   return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _freigabe_schluessel(b, seriennummer):
   return "%s|%s" % (b.schluessel, (seriennummer or "").strip() or "-")


def _freigabe_eintrag(b, seriennummer):
   return _json_laden(_freigabe_datei()).get(_freigabe_schluessel(b, seriennummer))


def schreiben_freigegeben(b, seriennummer=""):
   """Darf mit diesem Treiber an diesem Gerät geschrieben werden? Geprüfte/eingebaute/eigene immer; ungeprüfte
   erst nach Bestätigung – gebunden an Gerät (Seriennummer) und den aufgelösten Treiberstand (Hash).
   may this driver write to this device? unverified ones only after confirmation, bound to the device and the
   resolved driver (hash, incl. base drivers)."""
   if b is None or not getattr(b, "ungeprueft", False):
      return True
   e = _freigabe_eintrag(b, seriennummer)
   return bool(e) and e.get("hash") == treiber_hash(b)


def aenderungen_seit_freigabe(b, seriennummer=""):
   """None = nie freigegeben; [] = unverändert; sonst Liste (Feld, alt, neu) seit der Freigabe.
   None = never unlocked; [] = unchanged; else list of (field, old, new) since the unlock."""
   e = _freigabe_eintrag(b, seriennummer)
   if not e:
      return None
   if e.get("hash") == treiber_hash(b):
      return []
   alt = e.get("stand")
   if not isinstance(alt, dict):
      return [(_T.t("c_sammlungen.stand_alt", "de"), _T.t("allgemein.unbekannt", "de"), GEAENDERT)]
   return _feldvergleich(alt, _kanonisch(b.daten)) or [(_T.t("c_sammlungen.reihenfolge", "de"), "", GEAENDERT)]


def freigeben(b, seriennummer="", ja=True):
   """Gibt einen ungeprüften Treiber je Gerät (Seriennummer) frei bzw. nimmt die Freigabe zurück. Gemerkt werden
   Hash und Stand – ändert sich der Treiber, gilt die Freigabe nicht mehr.
   releases an unverified driver per device (serial number) or revokes it. The hash and state are stored – if the
   driver changes, the release no longer applies."""
   d = _json_laden(_freigabe_datei())
   k = _freigabe_schluessel(b, seriennummer)
   for alt in [x for x in d if x.startswith(k + "|")]:      # Einträge von 3.4 / entries of 3.4
      d.pop(alt, None)
   if ja:
      d[k] = dict(treiber=b.schluessel, seriennummer=(seriennummer or "").strip(), datei=os.path.basename(b.datei),
                  basis=b.daten.get("basis", ""), hash=treiber_hash(b), stand=_kanonisch(b.daten),
                  datum=datetime.datetime.now().isoformat(timespec="seconds"))
   else:
      d.pop(k, None)
   _json_speichern(_freigabe_datei(), d)


def _erststart_datei():
   """Mac-App 0.9.2: Datei der bestätigten Erststarts. / file of confirmed first starts."""
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Erststarts.json")


def erststart_noetig(b, seriennummer="", fw=""):
   """Mac-App 0.9.2: Muß vor dem ERSTEN „Programmieren und starten“ mit diesem Treiber an diesem Gerät nachgefragt
   werden? Ja bei jedem Treiber, der nicht am echten Gerät erprobt ist (getestet = false), bis der Erststart für
   Gerät und Treiberstand einmal bestätigt wurde. Greift also auch nach einer Freigabe.
   0.9.2: must the user confirm before the FIRST "program and start" with this driver on this device? Yes for every
   driver not tried on a real device, until the first start was confirmed once for device and driver state.
   Mac-App 0.9.2 (Firmware-Hinweis): fw = vom Gerät gemeldete Firmware. Ist sie neuer als jede dem Treiber bekannte
   Fassung (firmware.neuer_als_bekannt), gilt die Rückfrage auch bei erprobten Treibern – bis sie für genau diese
   Firmware bestätigt ist. Schreibsperren bleiben davon unberührt.
   0.9.2: fw = firmware reported by the device; if newer than every version known to the driver, the question also
   applies to tried drivers – until confirmed for exactly this firmware. Write locks are unaffected."""
   if b is None:
      return False
   neu = ""
   if fw:
      try:
         from . import firmware as _FW
         if _FW.neuer_als_bekannt(b, fw):
            neu = _FW.zerlegen(fw)[1]
      except Exception:
         _plog.debug("erststart_noetig: Firmware-Vergleich", exc_info=True)
         neu = ""
   if getattr(b, "getestet", False) and not neu:
      return False
   e = _json_laden(_erststart_datei()).get(_freigabe_schluessel(b, seriennummer))
   ok = bool(e) and e.get("hash") == treiber_hash(b)
   if ok and neu:
      ok = e.get("fw") == neu
   return not ok


def erststart_merken(b, seriennummer="", fw=""):
   """Mac-App 0.9.2: Bestätigten Erststart merken (mit Treiberstand und – falls bekannt – Firmware).
   remember a confirmed first start (with driver state and, if known, firmware)."""
   d = _json_laden(_erststart_datei())
   try:
      from . import firmware as _FW
      fwn = _FW.zerlegen(fw)[1] if fw else ""
   except Exception:
      _plog.debug("erststart_merken: Firmware merken", exc_info=True)
      fwn = ""
   d[_freigabe_schluessel(b, seriennummer)] = dict(treiber=b.schluessel, hash=treiber_hash(b), fw=fwn,
                                                   datum=datetime.datetime.now().isoformat(timespec="seconds"))
   _json_speichern(_erststart_datei(), d)


def sperrtext(b, seriennummer=""):
   """Text, warum Schreibbefehle für diesen Treiber gesperrt sind. / text explaining why write commands are locked for this driver."""
   # Mac-App 0.9.1: eingebaute ungeprüfte Treiber → „Schreiben gesperrt bis Gerätetest – Lesen geht“
   # 0.9.1: built-in unverified drivers → "writing locked until device test – reading works"
   if getattr(b, "herkunft", "") == "eingebaut":
      from . import texte as T
      t = T.KText("treiber.schreibsperre_lang", name=b.name)
   else:
      t = _T.KText(SPERRTEXT, name=b.name)
   if aenderungen_seit_freigabe(b, seriennummer):
      t += _T.KText("c_sammlungen.seit_freigabe")
   return t


SPERRTEXT = "c_sammlungen.sperrtext"      # Mac-App 0.9.3.1: Katalogschlüssel / catalogue key


# --------------------------------------------------------------------------- Oberfläche / UI
def einwilligung_dialog(parent):
   """Einwilligung erfragen. True bei Ja. / ask for consent."""
   from PySide6 import QtWidgets
   mb = QtWidgets.QMessageBox(parent)
   mb.setWindowTitle(_T.t("c_sammlungen.aktualisieren_titel"))
   mb.setIcon(QtWidgets.QMessageBox.Question)
   mb.setText(_T.t("c_sammlungen.internet_frage"))
   mb.setInformativeText(_T.t("c_sammlungen.internet_info", quelle=quelle()))
   ja = mb.addButton(_T.t("c_sammlungen.ja_knopf"), QtWidgets.QMessageBox.AcceptRole)
   mb.addButton(_T.t("knopf.nein"), QtWidgets.QMessageBox.RejectRole)
   mb.exec()
   if mb.clickedButton() is ja:
      einwilligung_setzen(True)
      return True
   return False


def aktualisieren(parent):
   """Menüpunkt „Sammlungen aktualisieren …“: Einwilligung bei Netzquelle, laden, prüfen, Vorschau zeigen.
   menu item "Sammlungen aktualisieren …": consent for a network source, fetch, check, show the preview."""
   from PySide6 import QtWidgets, QtCore, QtGui
   q = quelle()
   if ist_netzquelle(q) and not einwilligung():
      if not einwilligung_dialog(parent):
         return
   QtWidgets.QApplication.setOverrideCursor(QtGui.QCursor(QtCore.Qt.WaitCursor))
   try:
      erg = vergleichen(q=q)
   except Exception as e:
      QtWidgets.QApplication.restoreOverrideCursor()
      QtWidgets.QMessageBox.warning(parent, _T.t("c_sammlungen.aktualisieren_titel"), _T.t("c_sammlungen.lesen_fehler", fehler=_T.uebersetzen(str(e))))
      return
   QtWidgets.QApplication.restoreOverrideCursor()
   VorschauDialog(parent, erg, q).exec()


def _html(t):
   return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _vorschau_klasse():
   """Baut die Dialogklasse erst bei Bedarf (Qt wird nur dann geladen). / builds the dialog class only when needed (Qt is loaded only then)."""
   from PySide6 import QtWidgets, QtCore

   class VorschauDialog(QtWidgets.QDialog):
      """Vorschau der gefundenen Sammlungen mit Auswahl zum Übernehmen. / preview of the found collections with a choice to apply."""
      def __init__(self, parent, erg, q):
         """Baut die Liste und den Detailbereich auf. / builds the list and the detail area."""
         super().__init__(parent)
         self.erg, self.q = erg, q
         self.setWindowTitle(_T.t("c_sammlungen.vorschau_titel"))
         self.resize(860, 560)
         lay = QtWidgets.QVBoxLayout(self)
         lay.addWidget(QtWidgets.QLabel(_T.t("c_sammlungen.quelle", quelle=_html(q), stand=_T.t("c_sammlungen.stand", stand=_html(erg["stand"])) if erg["stand"] else "")))
         split = QtWidgets.QSplitter(QtCore.Qt.Vertical)
         self.liste = QtWidgets.QTreeWidget()
         self.liste.setHeaderLabels([_T.t("c_sammlungen.spalte_" + s) for s in ("datei", "art", "version", "status", "zustand")])
         self.liste.setRootIsDecorated(False)
         for e in erg["eintraege"]:
            it = QtWidgets.QTreeWidgetItem([e["name"], _T.t("c_sammlungen.art_akkuvorlage") if e["art"] == "akkuvorlage" else _T.t("c_sammlungen.art_ladetreiber"),
                                            str(e["version"]), _status_text(e["status"]), _zustand_text(e["zustand"])])
            wahl = e["zustand"] in ("neu", GEAENDERT)
            if e["zustand"] not in ("fehler", "gleich"):
               it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
               it.setCheckState(0, QtCore.Qt.Checked if wahl else QtCore.Qt.Unchecked)
            it.setData(0, QtCore.Qt.UserRole, e)
            self.liste.addTopLevelItem(it)
         for i in range(5):
            self.liste.resizeColumnToContents(i)
         self.liste.currentItemChanged.connect(self._zeigen)
         split.addWidget(self.liste)
         self.text = QtWidgets.QTextBrowser()
         split.addWidget(self.text)
         split.setSizes([260, 300])
         lay.addWidget(split, 1)
         hinweis = QtWidgets.QLabel(_T.t("c_sammlungen.hinweis"))
         hinweis.setWordWrap(True); hinweis.setStyleSheet("color:gray")
         lay.addWidget(hinweis)
         bb = QtWidgets.QDialogButtonBox()
         self.ok = bb.addButton(_T.t("c_sammlungen.uebernehmen_knopf"), QtWidgets.QDialogButtonBox.AcceptRole)
         bb.addButton(_T.t("knopf.schliessen"), QtWidgets.QDialogButtonBox.RejectRole)
         bb.accepted.connect(self._uebernehmen); bb.rejected.connect(self.reject)
         lay.addWidget(bb)
         if self.liste.topLevelItemCount():
            self.liste.setCurrentItem(self.liste.topLevelItem(0))
         else:
            self.text.setHtml(_T.t("c_sammlungen.leer"))

      def _zeigen(self, it, *a):
         """Zeigt die Einzelheiten und Unterschiede des gewählten Eintrags. / shows the details and differences of the selected entry."""
         if it is None:
            return
         e = it.data(0, QtCore.Qt.UserRole)
         z = [_T.t("c_sammlungen.kopf", titel=_html(e["titel"]), name=_html(e["name"]), version=_html(e["version"]), status=_html(_status_text(e["status"])))]
         if e["fehler"]:
            z.append("<b style='color:#c00'>%s</b><ul>%s</ul>" % (_T.t("c_sammlungen.fehler_hinweise"), "".join(
               "<li>%s</li>" % _html(_T.uebersetzen(str(f))) for f in e["fehler"])))
         if e["unterschiede"]:
            z.append("<b>%s</b><ul>%s</ul>" % (_T.t("c_sammlungen.aenderungen"), "".join(
               "<li>%s</li>" % _html(_T.uebersetzen(str(u))) for u in e["unterschiede"])))
         elif e["zustand"] == "gleich":
            z.append(_T.t("c_sammlungen.schon_uebernommen"))
         if e["eigen_vorrang"]:
            z.append("<i>%s</i>" % _T.t("c_sammlungen.eigen_vorrang", liste=_html(", ".join(e["eigen_vorrang"]))))
         if e["art"] == "ladetreiber" and e["status"] != GEPRUEFT:
            z.append("<p style='color:#a60'>%s</p>" % _T.t("c_sammlungen.ungeprueft_hinweis"))
         self.text.setHtml("".join(z))

      def gewaehlt(self):
         """Liste der angehakten Einträge. / list of the checked entries."""
         erg = []
         for i in range(self.liste.topLevelItemCount()):
            it = self.liste.topLevelItem(i)
            if it.flags() & QtCore.Qt.ItemIsUserCheckable and it.checkState(0) == QtCore.Qt.Checked:
               erg.append(it.data(0, QtCore.Qt.UserRole))
         return erg

      def _uebernehmen(self):
         """Installiert die gewählten Einträge. / installs the selected entries."""
         w = self.gewaehlt()
         if not w:
            QtWidgets.QMessageBox.information(self, _T.t("c_sammlungen.sammlungen_titel"), _T.t("c_sammlungen.nichts_gewaehlt")); return
         try:
            pf = uebernehmen(w, self.q)
         except Exception as e:
            QtWidgets.QMessageBox.warning(self, _T.t("c_sammlungen.sammlungen_titel"), _T.t("c_sammlungen.uebernahme_fehler", fehler=_T.uebersetzen(str(e)))); return
         QtWidgets.QMessageBox.information(self, _T.t("c_sammlungen.sammlungen_titel"), _T.t("c_sammlungen.uebernommen", n=len(pf), ordner=basis_ordner()))
         self.accept()

   return VorschauDialog


class _Lazy(object):
   def __call__(self, *a, **k):
      return _vorschau_klasse()(*a, **k)


# --------------------------------------------------------------------------- Mac-App 3.8: Befehlsfreigabe
# Zusatzbefehle (Uhr stellen, Transponder anlernen, aktiven Akku setzen), die noch nicht durch mehrere Quellen
# bestätigt sind (Treiberdatei zusatzbefehle_gegenprueft), schreibt die App erst nach einer eigenen Freigabe – gebunden
# an Treiber, Gerät (Seriennummer) und den aufgelösten Treiberstand. Eigener Schlüssel „befehl|…“, damit die
# allgemeine Treiberfreigabe ihn nicht mitlöscht.
# extra commands not yet confirmed by several sources need their own unlock, bound to driver, device and hash.
def _befehl_schluessel(b, seriennummer, faehigkeit):
   return "befehl|%s|%s|%s" % (b.schluessel, (seriennummer or "").strip() or "-", faehigkeit)


def befehl_freigegeben(b, seriennummer, faehigkeit):
   """True, wenn der Befehl im Treiber bestätigt ist oder für dieses Gerät mit gleichem Treiber-Hash freigegeben wurde.
   True if the command is confirmed in the driver or was released for this device with the same driver hash."""
   if b is None or (hasattr(b, "befehl_bestaetigt") and b.befehl_bestaetigt(faehigkeit)):
      return True
   e = _json_laden(_freigabe_datei()).get(_befehl_schluessel(b, seriennummer, faehigkeit))
   return bool(e) and e.get("hash") == treiber_hash(b)


def befehl_freigeben(b, seriennummer, faehigkeit, ja=True):
   """Gibt einen einzelnen Befehl je Gerät frei bzw. nimmt die Freigabe zurück. / releases a single command per device or revokes it."""
   d = _json_laden(_freigabe_datei())
   k = _befehl_schluessel(b, seriennummer, faehigkeit)
   if ja:
      d[k] = dict(treiber=b.schluessel, seriennummer=(seriennummer or "").strip(), befehl=faehigkeit,
                  hash=treiber_hash(b), datum=datetime.datetime.now().isoformat(timespec="seconds"))
   else:
      d.pop(k, None)
   _json_speichern(_freigabe_datei(), d)


def befehl_gesperrt(b, seriennummer, faehigkeit):
   """"" = Schreiben erlaubt; sonst der Grund. Zuerst die allgemeine Treiberfreigabe, dann die Befehlsfreigabe.
   "" = writing allowed; otherwise the reason. Driver unlock first, then the command unlock."""
   if not schreiben_freigegeben(b, seriennummer):
      return sperrtext(b, seriennummer)
   if not befehl_freigegeben(b, seriennummer, faehigkeit):
      # DE: Mac-App 0.9.3: in der Programmsprache (unter Englisch blieb der Hinweis deutsch)
      # EN: 0.9.3: in the program language (the note stayed German in English)
      from . import texte as _T
      return _T.uebersetzen(_T.t("vm093b.befehl_quelle", "de") %
                            _T.t({"quellen-1": "vm093b.eine_quelle", "nein": "vm093b.keine_quelle"}.get(
                               b.zusatzbefehle_gegenprueft.get(faehigkeit, "nein"), "vm093b.eine_quelle"), "de"))
   return ""


VorschauDialog = _Lazy()


def freigabe_dialog(geraet):
   """Ungeprüften Treiber für ein verbundenes Gerät freigeben. / unlock an unverified driver for a device."""
   from PySide6 import QtWidgets
   co = geraet.commobject
   b = getattr(co, "b", None) or getattr(geraet.info, "beschreibung", None)
   sn = getattr(co, "seriennummer", "") or ""
   parent = geraet.app.ui
   if b is None or not b.ungeprueft:
      QtWidgets.QMessageBox.information(parent, _T.t("c_sammlungen.freigabe_titel"), _T.t("c_sammlungen.schon_geprueft"))
      return
   diff = aenderungen_seit_freigabe(b, sn)
   if diff:
      zeilen = "\n".join("• %s: %s → %s" % (f, _kurz(a), _kurz(n)) for f, a, n in diff[:25])
      if len(diff) > 25:
         zeilen += _T.t("c_sammlungen.weitere", n=len(diff) - 25)
      t = _T.t("c_sammlungen.geaendert_frage", name=b.name, zeilen=zeilen)
      if QtWidgets.QMessageBox.question(parent, _T.t("c_sammlungen.geaendert_titel"), t) == QtWidgets.QMessageBox.Yes:
         freigeben(b, sn, True)
      return
   if schreiben_freigegeben(b, sn):
      if QtWidgets.QMessageBox.question(parent, _T.t("c_sammlungen.freigabe_titel"), _T.t("c_sammlungen.zuruecknehmen", name=b.name)) == QtWidgets.QMessageBox.Yes:
         freigeben(b, sn, False)
      return
   # Mac-App 0.9.1: eingebaute Treiber ohne Gerätetest nennen den richtigen Grund / built-in drivers name the right reason
   herkunft = (_T.t("c_sammlungen.herkunft_eingebaut") if getattr(b, "herkunft", "") == "eingebaut" else _T.t("c_sammlungen.herkunft_sammlung"))
   t = _T.t("c_sammlungen.freigabe_frage", name=b.name, datei=os.path.basename(b.datei), herkunft=herkunft,
            geraet=geraet.name, sn=_T.t("c_sammlungen.seriennummer", sn=sn) if sn else _T.t("c_sammlungen.keine_seriennummer"))
   if QtWidgets.QMessageBox.question(parent, _T.t("c_sammlungen.freigeben_titel"), t) == QtWidgets.QMessageBox.Yes:
      freigeben(b, sn, True)


def einrichten(alc, menu):
   """Legt den Menüpunkt „Sammlungen aktualisieren …“ an. / adds the menu item "Sammlungen aktualisieren …"."""
   from PySide6 import QtGui
   a = menu.addAction(_T.t("c_sammlungen.menue"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: aktualisieren(alc.ui))
   return a
