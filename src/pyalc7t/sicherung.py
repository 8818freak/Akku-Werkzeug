# -*- coding: utf-8 -*-
# Mac-App: Sicherung, Export und Import der Akku-Datenbank (samt Meßkurven) und Einstellungen dazu.
#
# - Automatische Sicherung einmal am Tag beim Start (Hintergrund-Thread) und vor jeder Schemaänderung.
#   Kopie über die sqlite3-Backup-Schnittstelle (in sich stimmig, auch während die App schreibt).
# - Dateinamen: „akkus JJJJ-MM-TT HHMM[ zusatz].sqlite|zip“ – nur solche Dateien werden je aufgeräumt.
# - Aufbewahren: die neueste je Tag für die letzten N Tage, die neueste je Monat für die letzten M Monate,
#   Sicherungen mit Zusatz (vor-import, vor-migration …) zusätzlich mindestens 30 Tage.
# - Export: ZIP mit akkus.sqlite, manifest.json und (wahlweise) dem Ordner Akkus/ mit den Meßkurven.
# - Import: Ergänzen (zusammenführen) oder Ersetzen – vorher immer eine Sicherung des jetzigen Stands.
#
# EN: Mac app: backup, export and import of the battery database (including measurement curves) and their settings.
# - Automatic backup once a day at start (background thread) and before every schema change,
#   copied via the sqlite3 backup API (consistent even while the app is writing).
# - File names: "akkus YYYY-MM-DD HHMM[ suffix].sqlite|zip" – only such files are ever cleaned up.
# - Retention: newest per day for the last N days, newest per month for the last M months,
#   backups with a suffix (vor-import, vor-migration …) additionally at least 30 days.
# - Export: ZIP with akkus.sqlite, manifest.json and (optionally) the folder Akkus/ with the curves.
# - Import: merge or replace – always a backup of the current state first.
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from .alcconfig import AlcConfigError as _AlcConfigError
import datetime
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import zipfile
# Mac-App 0.9.3.1: im Pi-Dienst ohne Qt Platzhalter wie in akkudb – sonst scheiterte dort schon der Import und damit
# jede Sicherung vor einem Datenbankumbau. / in the headless Pi service use placeholders as in akkudb – otherwise the
# import, and with it every backup before a database upgrade, failed there.
if os.environ.get("AKKUWERKZEUG_OHNE_QT") == "1":
   from .qtersatz import QtCore, QtWidgets, QtGui
else:
   try:
      from PySide6 import QtCore, QtWidgets, QtGui
   except ImportError:
      from .qtersatz import QtCore, QtWidgets, QtGui
from .alccore import *
from . import plattform   # Mac-App: Ordner/Laufwerke/Öffnen je System / folders, drives, open per OS

NAME = "pyalc7t"
MUSTER = re.compile(r"^akkus (\d{4}-\d\d-\d\d) (\d{4}|\d{6})(?: ([a-z][a-z0-9-]*))?\.(sqlite|zip)$")
ZUSATZ_TAGE = 30            # Sicherungen mit Zusatz mindestens so lange behalten / keep suffixed backups at least this long
FORMAT = "ALC7000-Akkus"
ZUSATZ_NAMEN = {"": T.KText("vm093c.automatisch"), "manuell": T.KText("c_sicherung.hand"), "vor-import": T.KText("c_sicherung.vor_import"), "vor-migration": T.KText("c_sicherung.vor_umbau_datenbank"),
                "vor-wiederherstellen": T.KText("c_sicherung.vor_wiederherstellen")}


def standard_ordner():
   """Standard-Sicherungsordner (gilt nur, wenn in den Einstellungen kein Ordner gesetzt ist). / Default backup
   folder (only used if no folder is set in the settings)."""
   # Mac: ~/Documents wie bisher; Windows/Linux: Dokumente-Ordner des Systems / system documents folder
   # DE: Mac-App 0.9.2: immer unter dem Benutzerordner aus der Umgebung (plattform.heim_ordner), damit eine
   #     Umlenkung von HOME/USERPROFILE (Tests, Testmaschine) auch die Sicherungen umlenkt.
   # EN: Mac app 0.9.2: always below the user folder from the environment (plattform.heim_ordner) so that a
   #     redirection of HOME/USERPROFILE (tests, test machine) also redirects the backups.
   # Mac-App 3.0: neuer Name „Akku-Werkzeug Sicherungen“; ein vorhandener alter Ordner wird weiter benutzt
   # new name; an existing old folder ("ALC 7000 Sicherungen") keeps being used
   alt = os.path.join(plattform.dokumente_ordner(), "ALC 7000 Sicherungen")
   if os.path.isdir(alt):
      return alt
   return os.path.join(plattform.dokumente_ordner(), "Akku-Werkzeug Sicherungen")


def _notordner():
   """Letzter Ausweg (z. B. Dokumente nicht beschreibbar): neben der Datenbank.
   Last resort (e.g. Documents not writable): next to the database."""
   from .akkudb import DBPFAD
   return os.path.join(os.path.dirname(DBPFAD), "Sicherungen")


# --------------------------------------------------------------------------- Einstellungen
def einstellungen():
   """Sicherungs-Einstellungen aus der App-Konfiguration (mit Vorgaben). / Backup settings from the app config (with defaults)."""
   from .alcconfig import ALCCONFIG
   def g(k, d):
      """Wert lesen, bei Fehler Vorgabe. / Read value, default on error."""
      try:
         return ALCCONFIG.get(NAME, k, d)
      except _AlcConfigError:
         return d
   return dict(auto=bool(g("sicherung_auto", True)), ordner=str(g("sicherung_ordner", "") or standard_ordner()),
               tage=int(g("sicherung_tage", 14)), monate=int(g("sicherung_monate", 12)),
               kurven=bool(g("sicherung_kurven", True)))


def einstellungen_setzen(**kw):
   """Sicherungs-Einstellungen setzen und speichern. / Set and save backup settings."""
   from .alcconfig import ALCCONFIG
   for k, v in kw.items():
      ALCCONFIG.put(NAME, "sicherung_" + k, v)
   _speichern()


def _speichern():
   """Die Konfiguration speichern, Fehler still übergehen. / Save the config, silently ignore errors."""
   from .alcconfig import ALCCONFIG
   try:
      ALCCONFIG.save()
   except (_AlcConfigError, AttributeError):
      _plog.exception("_speichern")


def _speichern_im_hauptthread():
   """Mac-App 0.9.2: Konfiguration im GUI-Thread speichern (aus dem Sicherungs-Thread); ohne laufende GUI direkt.
   Mac app 0.9.2: save the config in the GUI thread (from the backup thread); directly when no GUI is running."""
   try:
      from . import alckanal
      if alckanal._invoker is not None and QtCore.QCoreApplication.instance() is not None:
         alckanal.ui_call(_speichern)
         return
   except Exception:
      _plog.exception("_speichern_im_hauptthread: Speichern im Hauptthread fällt aus")
   _speichern()


def _cfg(k, d=""):
   """Einzelnen Konfigurationswert lesen (Vorgabe bei Fehler). / Read one config value (default on error)."""
   from .alcconfig import ALCCONFIG
   try:
      return ALCCONFIG.get(NAME, k, d)
   except _AlcConfigError:
      return d


# --------------------------------------------------------------------------- Zielordner
def erreichbar(pfad):
   """Ordner vorhanden oder anlegbar und beschreibbar? Unter /Volumes nur, wenn das Laufwerk eingehängt ist
   (sonst entstünde ein lokaler Ordner unter /Volumes). Linux: /media, /run/media, /mnt entsprechend;
   Windows: Laufwerksbuchstabe muß vorhanden sein.
   Folder present or creatable and writable? Removable/network drives only when mounted (plattform.py)."""
   if not pfad:
      return False
   pfad = os.path.abspath(os.path.expanduser(pfad))
   if plattform.fehlendes_laufwerk(pfad):
      return False
   try:
      os.makedirs(pfad, exist_ok=True)
      # DE: Schreibprobe, da os.access bei Netzlaufwerken unzuverlässig ist / EN: write probe, os.access is unreliable on network drives
      probe = os.path.join(pfad, ".alc7000-probe")
      with open(probe, "w") as f:
         f.write("x")
      os.remove(probe)
      return True
   except Exception:
      return False


def ziel_ordner(melden=True, jetzt=None):
   """(Ordner, Ersatz?) – ist der eingestellte Ordner nicht erreichbar, der Standardordner (einmal je Tag gemeldet).
   (folder, fallback?) – if the configured folder is unreachable, the default folder (reported once a day)."""
   e = einstellungen()
   if erreichbar(e["ordner"]):
      return os.path.abspath(os.path.expanduser(e["ordner"])), False
   ersatz = standard_ordner() if erreichbar(standard_ordner()) else _notordner()
   os.makedirs(ersatz, exist_ok=True)
   if melden:
      heute = (jetzt or datetime.datetime.now()).strftime("%Y-%m-%d")
      if _cfg("sicherung_ersatz_gemeldet", "") != heute:
         from . import kachel
         kachel.mitteilung(T.KText("vm093l.mt_033"), T.KText("vm093l.mt_035")
                           % (e["ordner"], ersatz))
         from .alcconfig import ALCCONFIG
         ALCCONFIG.put(NAME, "sicherung_ersatz_gemeldet", heute)
   return ersatz, True


# --------------------------------------------------------------------------- Sichern
def zaehlen(pfad):
   """Anzahl der Einträge je Tabelle einer Datenbankdatei (fehlende Tabelle = 0).
   Number of rows per table of a database file (missing table = 0); opened read-only."""
   z = dict(vorlagen=0, akkus=0, vorgaenge=0, logbuch=0, lsd_pruefung=0)
   try:
      c = sqlite3.connect("file:%s?mode=ro" % pfad, uri=True, timeout=10)
      try:
         da = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
         for t in z:
            if t in da:
               z[t] = c.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
      finally:
         c.close()
   except Exception:
      pass
   return z


def db_kopieren(ziel, quelle=None):
   """Stimmige Kopie der Datenbank über die sqlite3-Backup-Schnittstelle.
   Consistent copy of the database via the sqlite3 backup API (safe while the app writes)."""
   from .akkudb import DBPFAD
   quelle = quelle or DBPFAD
   q = sqlite3.connect(quelle, timeout=30)
   z = sqlite3.connect(ziel)
   try:
      q.backup(z)
   finally:
      z.close(); q.close()


def _kurven_dateien():
   """[(absoluter Pfad, Name im ZIP)] aller Dateien im Meßkurven-Ordner (ohne versteckte).
   [(absolute path, name in ZIP)] of all files in the curves folder (hidden ones are skipped)."""
   from .akkudb import akkus_ordner
   basis = akkus_ordner()
   liste = []
   if os.path.isdir(basis):
      for wurzel, ordner, dateien in os.walk(basis):
         ordner[:] = [o for o in ordner if not o.startswith(".")]
         for d in dateien:
            if d.startswith("."):
               continue
            p = os.path.join(wurzel, d)
            liste.append((p, "Akkus/" + os.path.relpath(p, basis).replace(os.sep, "/")))
   return liste


def manifest(sqlite_pfad, kurven, jetzt=None):
   """Inhalt der manifest.json mit Format, Version, Datum und Anzahlen. / Content of the manifest.json with format, version, date and counts."""
   return dict(format=FORMAT, formatversion=1, app="Mathias Akku-Werkzeug %s" % MAC_VERSION, pyalc7t=VERSION,
               datum=(jetzt or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M:%S"),
               anzahl=zaehlen(sqlite_pfad), kurven=bool(kurven),
               kurven_dateien=len(_kurven_dateien()) if kurven else 0)


def zip_schreiben(ziel, kurven=True, jetzt=None):
   """ZIP mit akkus.sqlite, manifest.json und wahlweise Akkus/… schreiben (erst .teil, dann umbenennen).
   Write ZIP with akkus.sqlite, manifest.json and optionally Akkus/… (first .teil, then rename = atomic)."""
   tmp = tempfile.mkdtemp(prefix="alc7000-sich-")
   try:
      db = os.path.join(tmp, "akkus.sqlite")
      db_kopieren(db)
      teil = ziel + ".teil"
      with zipfile.ZipFile(teil, "w", zipfile.ZIP_DEFLATED) as z:
         z.write(db, "akkus.sqlite")
         z.writestr("manifest.json", json.dumps(manifest(db, kurven, jetzt), ensure_ascii=False, indent=2))
         if kurven:
            for p, name in _kurven_dateien():
               try:
                  z.write(p, name)
               except OSError:
                  pass
      os.replace(teil, ziel)
   finally:
      shutil.rmtree(tmp, ignore_errors=True)
   return ziel


def dateiname(ordner, jetzt, zusatz="", zip_=False):
   """Freier Name nach MUSTER; bei Gleichstand erst mit Sekunden, dann mit Zähler im Zusatz.
   Free name following MUSTER; on collision first with seconds, then with a counter in the suffix."""
   endung = ".zip" if zip_ else ".sqlite"
   tag = jetzt.strftime("%Y-%m-%d")
   kandidaten = [(jetzt.strftime("%H%M"), zusatz), (jetzt.strftime("%H%M%S"), zusatz)]
   kandidaten += [(jetzt.strftime("%H%M%S"), "%s-%d" % (zusatz or "nr", i)) for i in range(2, 1000)]
   for zeit, zus in kandidaten:
      p = os.path.join(ordner, "akkus %s %s%s%s" % (tag, zeit, (" " + zus) if zus else "", endung))
      if not os.path.exists(p) and not os.path.exists(p + ".teil"):
         return p
   raise OSError(T.KText("c_sicherung.kein_freier_name") % ordner)


def sichern(zusatz="", kurven=None, ordner=None, jetzt=None, melden=True):
   """Jetzt sichern. Liefert den Pfad der Sicherung (Fehler als Ausnahme).
   Back up now. Returns the backup path (errors raised as exception)."""
   jetzt = jetzt or datetime.datetime.now()
   if kurven is None:
      kurven = einstellungen()["kurven"]
   if ordner is None:
      ordner, _ = ziel_ordner(melden, jetzt)
   os.makedirs(ordner, exist_ok=True)
   ziel = dateiname(ordner, jetzt, zusatz, kurven)
   if kurven:
      return zip_schreiben(ziel, True, jetzt)
   teil = ziel + ".teil"
   db_kopieren(teil)
   os.replace(teil, ziel)
   return ziel


PLATZ_RESERVE = 2 * 1024 * 1024   # Mac-App 0.9.3.1: Byte zusätzlich zur Datenbankgröße / bytes in addition to the DB


def _platz_reicht(ordner, noetig):
   """Mac-App 0.9.3.1: Genug freier Platz im Ordner (bzw. im nächsten vorhandenen Elternordner) für noetig Byte?
   Läßt sich das nicht feststellen, wird es versucht (True).
   0.9.3.1: enough free space in the folder (or the nearest existing parent) for noetig bytes? If unknown, try (True)."""
   p = os.path.abspath(ordner)
   while p and not os.path.exists(p):
      oben = os.path.dirname(p)
      if oben == p:
         break
      p = oben
   try:
      return shutil.disk_usage(p).free >= noetig
   except OSError:
      return True


def _migrations_orte():
   """Mac-App 0.9.3.1: Orte für die Sicherung vor einem Umbau, der Reihe nach: eingestellter Sicherungsordner,
   Standardordner, neben der Datenbank, dann als Ersatz (Flag True) Protokoll- und Temp-Ordner. Doppelte entfallen.
   0.9.3.1: places for the backup before an upgrade in order: configured folder, default folder, next to the
   database, then as fallback (flag True) log and temp folder. Duplicates are dropped."""
   orte = []

   def dazu(funktion, ersatz):
      try:
         o = funktion()
      except Exception:          # noqa: BLE001 – ein Ort darf ausfallen / one place may fail
         _plog.exception("vor_migration: Sicherungsort nicht bestimmbar")
         return
      if o and all(os.path.realpath(o) != os.path.realpath(x) for x, _ in orte):
         orte.append((o, ersatz))
   dazu(lambda: ziel_ordner(melden=False)[0], False)
   dazu(standard_ordner, False)
   dazu(_notordner, False)
   dazu(lambda: os.path.join(plattform.log_ordner(), "Akku-Werkzeug Sicherungen"), True)
   dazu(lambda: os.path.join(tempfile.gettempdir(), "Akku-Werkzeug Sicherungen"), True)
   return orte


def vor_migration(fehlt):
   """Von akkudb.db() vor einer Schemaänderung aufgerufen (synchron, ohne Meßkurven). Liefert den Pfad der Sicherung
   oder None, wenn sie an keinem Ort gelang.
   DE: Mac-App 0.9.3.1: Scheitert der eingestellte Ort, folgen Standardordner, Ordner neben der Datenbank und als
       Ersatz Protokoll- und Temp-Ordner; vor jedem Ort wird der freie Platz geprüft (Datenbankgröße + Reserve).
       Landet die Sicherung an einem Ersatzort, kommt eine Mitteilung (der Temp-Ordner kann geleert werden).
   Called by akkudb.db() before a schema change (synchronous, without curves). Returns the backup path or None.
   EN: 0.9.3.1: if the configured place fails, default folder, folder next to the database and as fallback the log
       and temp folder follow; free space is checked before each (database size + reserve). A notification follows
       when the backup ends up in a fallback place (the temp folder may be emptied)."""
   from .akkudb import DBPFAD
   noetig = PLATZ_RESERVE
   for endung in ("", "-wal"):
      try:
         noetig += os.path.getsize(DBPFAD + endung)
      except OSError:
         pass
   for ordner, ersatz in _migrations_orte():
      if not _platz_reicht(ordner, noetig):
         _plog.warning("vor_migration: zu wenig Platz in %s (nötig %d Byte) / not enough space", ordner, noetig)
         continue
      try:
         p = sichern("vor-migration", kurven=False, ordner=ordner, melden=False)
      except Exception:          # noqa: BLE001 – nächster Ort / next place
         _plog.exception("vor_migration: Sicherung in %s mißlungen / backup failed", ordner)
         continue
      try:
         with open(os.path.join(os.path.dirname(p), os.path.basename(p) + ".txt"), "w", encoding="utf-8") as f:
            f.write(T.KText("c_sicherung.begleittext") % ", ".join(fehlt))
      except OSError:
         _plog.warning("vor_migration: Begleittext zu %s nicht geschrieben", p, exc_info=True)
      if ersatz:
         _plog.warning("vor_migration: Sicherung ersatzweise in %s / backup stored in fallback place", p)
         try:
            from . import kachel
            from . import texte as _T
            kachel.mitteilung(_T.t("aufr0931.sicherung_ersatzort_titel"), _T.t("aufr0931.sicherung_ersatzort", pfad=p))
         except Exception:       # noqa: BLE001 – Mitteilung darf nie stören / notification must never disturb
            _plog.exception("vor_migration: Mitteilung Ersatzort")
      return p
   return None


def aufraeumen(ordner, jetzt=None, tage=None, monate=None):
   """Alte Sicherungen löschen (nur Dateien nach MUSTER). Liefert die gelöschten Pfade.
   Delete old backups (only files matching MUSTER). Returns the deleted paths."""
   e = einstellungen()
   tage = e["tage"] if tage is None else tage
   monate = e["monate"] if monate is None else monate
   jetzt = jetzt or datetime.datetime.now()
   dateien = []
   try:
      namen = os.listdir(ordner)
   except OSError:
      return []
   for n in namen:
      m = MUSTER.match(n)
      if not m:
         continue
      try:
         zeit = datetime.datetime.strptime(m.group(1) + " " + m.group(2)[:4], "%Y-%m-%d %H%M")
      except ValueError:
         continue
      dateien.append((zeit, n, m.group(3) or ""))
   dateien.sort(reverse=True)            # neueste zuerst / newest first
   # Vertreter je Tag/Monat: die neueste ohne Zusatz (die regelmäßige); nur wenn es keine gibt, eine mit Zusatz
   # EN: representative per day/month: newest without suffix (the regular one); only if none, one with suffix
   def vertreter(schluessel):
      """[(Gruppe, Dateiname)] je Gruppe, neueste Gruppe zuerst. / [(group, file name)] per group, newest group first."""
      gruppen = {}
      for zeit, n, zusatz in dateien:
         g = gruppen.setdefault(schluessel(zeit), [])
         g.append((bool(zusatz), n))      # False (ohne Zusatz) sortiert zuerst; innerhalb neueste zuerst
      reihenfolge = sorted(gruppen, reverse=True)
      return [(k, sorted(gruppen[k], key=lambda x: x[0])[0][1]) for k in reihenfolge]
   behalten = set()
   for _, n in vertreter(lambda z: z.strftime("%Y-%m-%d"))[:tage]:
      behalten.add(n)
   for _, n in vertreter(lambda z: z.strftime("%Y-%m"))[:monate]:
      behalten.add(n)
   for zeit, n, zusatz in dateien:
      if zusatz and (jetzt - zeit).days < ZUSATZ_TAGE:
         behalten.add(n)
   if dateien:
      behalten.add(dateien[0][1])       # die neueste immer / always keep the newest
   weg = []
   for zeit, n, zusatz in dateien:
      if n not in behalten:
         try:
            os.remove(os.path.join(ordner, n))
            weg.append(os.path.join(ordner, n))
            if os.path.exists(os.path.join(ordner, n + ".txt")):
               os.remove(os.path.join(ordner, n + ".txt"))
         except OSError:
            pass
   return weg


def automatisch(jetzt=None, warten=False, fertig=None):
   """Tägliche Sicherung (einmal je Kalendertag), im Hintergrund. fertig(pfad|None, fehler|None) im Thread.
   Daily backup (once per calendar day) in the background; fertig(path|None, error|None) is called in the thread.
   Liefert True, wenn eine Sicherung gestartet wurde. / Returns True if a backup was started."""
   e = einstellungen()
   jetzt = jetzt or datetime.datetime.now()
   heute = jetzt.strftime("%Y-%m-%d")
   if not e["auto"] or _cfg("sicherung_letzte", "") == heute:
      return False
   from .alcconfig import ALCCONFIG
   ALCCONFIG.put(NAME, "sicherung_letzte", heute)     # sofort setzen: kein zweiter Lauf am selben Tag / set at once: no second run today
   _speichern()                                       # im Hauptthread speichern (nicht im Sicherungs-Thread) / save in main thread

   def arbeit():
      """Sichern + aufräumen; bei Fehler morgen erneut. / Back up + clean up; on error retry next time."""
      pfad = fehler = None
      try:
         pfad = sichern(jetzt=jetzt)
         aufraeumen(os.path.dirname(pfad), jetzt)
      except Exception as ex:
         fehler = str(ex)
         ALCCONFIG.put(NAME, "sicherung_letzte", "")   # morgen bzw. beim nächsten Start erneut versuchen / retry at next start
         # Mac-App 0.9.2: das Leeren auch speichern (sonst bleibt "heute" in der Datei und es gibt keinen neuen
         # Versuch beim nächsten Start) – im Hauptthread, damit nicht zwei Threads die Datei zugleich schreiben.
         # Mac app 0.9.2: also save the cleared value (else "today" stays in the file and there is no retry at
         # the next start) – in the main thread so that two threads never write the file at the same time.
         _speichern_im_hauptthread()
         from . import kachel
         kachel.mitteilung(T.KText("vm093l.mt_034"), fehler[:200])
      if fertig:
         fertig(pfad, fehler)
   if warten:
      arbeit()
   else:
      threading.Thread(target=arbeit, daemon=True).start()
   return True


def liste():
   """Vorhandene Sicherungen (eingestellter Ordner, Standardordner, Notordner): [dict]
   Liefert neueste zuerst. / Existing backups (configured, default and fallback folder), newest first: [dict]"""
   ordner = []
   for o in (einstellungen()["ordner"], standard_ordner(), _notordner()):
      o = os.path.abspath(os.path.expanduser(o))
      if plattform.fehlendes_laufwerk(o):    # Mac: /Volumes/… nicht eingehängt / not mounted
         continue
      if os.path.isdir(o) and o not in ordner:
         ordner.append(o)
   erg = []
   for o in ordner:
      for n in os.listdir(o):
         m = MUSTER.match(n)
         if not m:
            continue
         p = os.path.join(o, n)
         try:
            zeit = datetime.datetime.strptime(m.group(1) + " " + m.group(2)[:4], "%Y-%m-%d %H%M")
         except ValueError:
            continue
         erg.append(dict(pfad=p, zeit=zeit, groesse=os.path.getsize(p), zusatz=m.group(3) or "",
                         zip=m.group(4) == "zip", ordner=o))
   erg.sort(key=lambda d: d["zeit"], reverse=True)
   return erg


def inhalt(pfad):
   """(Anzahl-dict, Meßkurven?) einer Sicherung; ZIP über manifest.json, sonst die enthaltene Datenbank.
   (count dict, curves?) of a backup; ZIP via manifest.json, otherwise from the contained database."""
   if pfad.endswith(".zip"):
      try:
         with zipfile.ZipFile(pfad) as z:
            namen = z.namelist()
            kurven = any(n.startswith("Akkus/") and not n.endswith("/") for n in namen)
            if "manifest.json" in namen:
               m = json.loads(z.read("manifest.json").decode("utf-8"))
               return m.get("anzahl", {}), kurven
            tmp = tempfile.mkdtemp(prefix="alc7000-zeig-")
            try:
               z.extract("akkus.sqlite", tmp)
               return zaehlen(os.path.join(tmp, "akkus.sqlite")), kurven
            finally:
               shutil.rmtree(tmp, ignore_errors=True)
      except Exception:
         return {}, False
   return zaehlen(pfad), False


# --------------------------------------------------------------------------- Export
def exportieren(ziel, kurven=True):
   """Export als ZIP (Endung wird ergänzt). / Export as ZIP (extension added if missing)."""
   if not ziel.lower().endswith(".zip"):
      ziel += ".zip"
   return zip_schreiben(ziel, kurven)


# --------------------------------------------------------------------------- Import: Prüfen
class ImportFehler(Exception):
   pass


_PFLICHT = {"vorlagen": {"id", "name", "akkutyp", "zellen", "cnenn", "ilad", "ientl"},
            "akkus": {"nummer", "vorlage_id"},
            "vorgaenge": {"nummer", "programm", "start", "ende"}}


def vorbereiten(pfad):
   """Datei auspacken (Temp-Ordner), prüfen und auf einer Kopie auf den aktuellen Stand bringen.
   Liefert dict(tmp, db, kurven (Ordner oder None), kurven_anzahl, manifest, anzahl, pfad).
   Unpack file (temp folder), check it and bring a copy up to the current schema.
   Returns dict(tmp, db, kurven (folder or None), kurven_anzahl, manifest, anzahl, pfad)."""
   from .akkudb import schema_anwenden
   tmp = tempfile.mkdtemp(prefix="alc7000-import-")
   info = dict(tmp=tmp, db=os.path.join(tmp, "akkus.sqlite"), kurven=None, kurven_anzahl=0, manifest={}, pfad=pfad)
   try:
      if zipfile.is_zipfile(pfad):
         with zipfile.ZipFile(pfad) as z:
            namen = z.namelist()
            dbname = "akkus.sqlite" if "akkus.sqlite" in namen else next(
               (n for n in namen if n.endswith(".sqlite") and "/" not in n.strip("/")), None)
            if not dbname:
               raise ImportFehler(T.KText("c_sicherung.zip_ohne_db", datei=T.kennung("akkus.sqlite")))
            with z.open(dbname) as q, open(info["db"], "wb") as f:
               shutil.copyfileobj(q, f)
            if "manifest.json" in namen:
               try:
                  info["manifest"] = json.loads(z.read("manifest.json").decode("utf-8"))
               except (KeyError, ValueError, zipfile.BadZipFile):
                  _plog.debug("vorbereiten", exc_info=True)
            ziel = os.path.join(tmp, "Akkus")
            for n in namen:
               if not n.startswith("Akkus/") or n.endswith("/"):
                  continue
               rel = n[len("Akkus/"):]
               teile = rel.split("/")
               if rel.startswith("/") or ".." in teile or any(t.startswith(".") for t in teile):
                  continue                     # unsichere oder versteckte Pfade überspringen / skip unsafe (zip slip) or hidden paths
               p = os.path.join(ziel, *teile)
               os.makedirs(os.path.dirname(p), exist_ok=True)
               with z.open(n) as q, open(p, "wb") as f:
                  shutil.copyfileobj(q, f)
               info["kurven_anzahl"] += 1
            if info["kurven_anzahl"]:
               info["kurven"] = ziel
      else:
         # DE: SQLite-Dateikopf prüfen / EN: check SQLite file header magic
         with open(pfad, "rb") as f:
            if f.read(16) != b"SQLite format 3\x00":
               raise ImportFehler(T.KText("c_sicherung.weder_zip_noch_sqlite"))
         q = sqlite3.connect("file:%s?mode=ro" % pfad, uri=True)
         z = sqlite3.connect(info["db"])
         try:
            q.backup(z)
         finally:
            z.close(); q.close()
      c = sqlite3.connect(info["db"])
      try:
         try:
            ok = c.execute("PRAGMA integrity_check").fetchone()[0]
         except sqlite3.DatabaseError as e:
            raise ImportFehler(T.KText("c_sicherung.db_beschaedigt") % e)
         if ok != "ok":
            raise ImportFehler(T.KText("c_sicherung.db_beschaedigt") % ok)
         da = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
         for t, spalten in _PFLICHT.items():
            if t not in da:
               raise ImportFehler(T.KText("c_sicherung.tabelle_fehlt") % t)
            vorhanden = {r[1] for r in c.execute("PRAGMA table_info(%s)" % t)}
            if not spalten <= vorhanden:
               raise ImportFehler(T.KText("c_sicherung.spalten_fehlen")
                                  % (t, ", ".join(sorted(spalten - vorhanden))))
         schema_anwenden(c)          # Umbau auf den aktuellen Stand – nur auf der Kopie / migrate to current schema – copy only
         c.commit()
      finally:
         c.close()
      info["anzahl"] = zaehlen(info["db"])
      return info
   except ImportFehler:
      shutil.rmtree(tmp, ignore_errors=True)
      raise
   except Exception as e:
      shutil.rmtree(tmp, ignore_errors=True)
      raise ImportFehler(T.KText("c_sicherung.datei_nicht_lesbar") % e)


def aufraeumen_import(info):
   # Temp-Ordner des Imports löschen / delete the import temp folder
   shutil.rmtree(info.get("tmp", ""), ignore_errors=True)


def _rel(pfad):
   """Pfad einer Meßdatei relativ zum Ordner Akkus (oder None). / Path of a curve file relative to folder Akkus (or None)."""
   p = (pfad or "").replace("\\", "/")
   if "/Akkus/" in p:
      return p.split("/Akkus/")[-1]
   return None


def _ordnername(nummer):
   return plattform.dateiname_teil(nummer)   # Mac: „/“ → „-“ wie bisher / as before


# --------------------------------------------------------------------------- Import: Ergänzen
def ergaenzen(info, kurven=True):
   """In die laufende Datenbank einfügen, nichts überschreiben. Liefert einen Bericht (dict).
   Merge into the running database without overwriting anything. Returns a report (dict)."""
   from .akkudb import db, akkus_ordner, _schluessel
   ber = dict(vorlagen_neu=0, vorlagen_da=0, akkus_neu=0, akkus_gleich=0, konflikte=[], vorgaenge_neu=0,
              vorgaenge_da=0, logbuch_neu=0, logbuch_da=0, lsd_neu=0, kurven_neu=0, kurven_da=0)
   q = sqlite3.connect(info["db"]); q.row_factory = sqlite3.Row
   basis = akkus_ordner()
   try:
      with db() as c:
         # Akkutypen nach Name / battery types matched by name
         vsp = [r[1] for r in c.execute("PRAGMA table_info(vorlagen)") if r[1] != "id"]
         lokal = {r["name"]: r["id"] for r in c.execute("SELECT id, name FROM vorlagen")}
         vmap = {}
         for v in q.execute("SELECT * FROM vorlagen"):
            if v["name"] in lokal:
               vmap[v["id"]] = lokal[v["name"]]; ber["vorlagen_da"] += 1
            else:
               sp = [s for s in vsp if s in v.keys()]
               cur = c.execute("INSERT INTO vorlagen(%s) VALUES(%s)" % (",".join(sp), ",".join("?" * len(sp))),
                               [v[s] for s in sp])
               vmap[v["id"]] = cur.lastrowid; ber["vorlagen_neu"] += 1
         vname_q = {r["id"]: r["name"] for r in q.execute("SELECT id, name FROM vorlagen")}
         # Akkus nach Nummer (0815 = 815) / batteries matched by number (leading zeros ignored)
         asp = [r[1] for r in c.execute("PRAGMA table_info(akkus)")]
         lokal_a = {}
         for r in c.execute("SELECT a.*, v.name AS vname FROM akkus a LEFT JOIN vorlagen v ON v.id=a.vorlage_id"):
            lokal_a[_schluessel(r["nummer"])] = r
         nmap = {}          # Import-Nummer → lokale Nummer (nur für übernommene/gleiche Akkus) / import no. → local no.
         for a in q.execute("SELECT * FROM akkus"):
            k = _schluessel(a["nummer"])
            if k in lokal_a:
               l = lokal_a[k]
               if l is None:
                  ber["konflikte"].append(T.KText("c_sicherung.doppelt") % a["nummer"])
                  continue
               gleich = ((l["bezeichnung"] or "").strip() == (a["bezeichnung"] or "").strip() and
                         (l["vname"] or "") == (vname_q.get(a["vorlage_id"]) or ""))
               if gleich:
                  nmap[a["nummer"]] = l["nummer"]; ber["akkus_gleich"] += 1
               else:
                  ber["konflikte"].append(T.KText("c_sicherung.konflikt") % (
                     l["nummer"], l["bezeichnung"] or "", l["vname"] or "–", a["bezeichnung"] or "",
                     vname_q.get(a["vorlage_id"]) or "–"))
               continue
            sp = [s for s in asp if s in a.keys()]
            werte = [vmap.get(a[s]) if s == "vorlage_id" and a[s] is not None else a[s] for s in sp]
            c.execute("INSERT INTO akkus(%s) VALUES(%s)" % (",".join(sp), ",".join("?" * len(sp))), werte)
            nmap[a["nummer"]] = a["nummer"]; ber["akkus_neu"] += 1
            # DE: None merkt „gerade aus der Datei eingefügt“ → zweite Schreibweise derselben Nummer = doppelt
            # EN: None marks "just inserted from file" → another spelling of the same number = duplicate
            lokal_a[k] = None
         # Meßkurven kopieren (nur für übernommene/gleiche Akkus) / copy curves (only for taken-over/identical batteries)
         ordner_map = {_ordnername(n_imp): _ordnername(n_lok) for n_imp, n_lok in nmap.items()}
         konflikt_ordner = {_ordnername(a["nummer"]) for a in q.execute("SELECT nummer FROM akkus")
                            if a["nummer"] not in nmap}

         def kurve(rel):
            """rel (Import) → lokaler Pfad; kopiert, falls noch nicht vorhanden.
            rel (import) → local path; copies the file if not present yet (conflict folders skipped)."""
            if not rel:
               return None
            teile = rel.split("/")
            ordner = ordner_map.get(teile[0], None if teile[0] in konflikt_ordner else teile[0])
            if ordner is None:
               return None
            ziel = os.path.join(basis, ordner, *teile[1:])
            quelle = os.path.join(info["kurven"], *teile) if info.get("kurven") else None
            if os.path.exists(ziel):
               return ziel
            if kurven and quelle and os.path.isfile(quelle):
               os.makedirs(os.path.dirname(ziel), exist_ok=True)
               shutil.copy2(quelle, ziel)
               ber["kurven_neu"] += 1
               return ziel
            return None

         if kurven and info.get("kurven"):
            for wurzel, _, dateien in os.walk(info["kurven"]):
               for d in dateien:
                  rel = os.path.relpath(os.path.join(wurzel, d), info["kurven"]).replace(os.sep, "/")
                  vorher = ber["kurven_neu"]
                  kurve(rel)
                  if ber["kurven_neu"] == vorher:
                     ber["kurven_da"] += 1
         # Vorgänge: doppelt = gleiche Nummer + Start + Programm / runs: duplicate = same number + start + program
         gsp = [r[1] for r in c.execute("PRAGMA table_info(vorgaenge)") if r[1] != "id"]
         da = {(r["nummer"], r["start"], r["programm"]) for r in c.execute("SELECT nummer, start, programm FROM vorgaenge")}
         idmap = {}
         for v in q.execute("SELECT * FROM vorgaenge ORDER BY id"):
            nr = nmap.get(v["nummer"])
            if nr is None:
               continue
            if (nr, v["start"], v["programm"]) in da:
               ber["vorgaenge_da"] += 1
               r = c.execute("SELECT id FROM vorgaenge WHERE nummer=? AND start IS ? AND programm IS ?",
                             (nr, v["start"], v["programm"])).fetchone()
               if r:
                  idmap[v["id"]] = r[0]
               continue
            werte = {s: v[s] for s in gsp if s in v.keys()}
            werte["nummer"] = nr
            if werte.get("messdatei"):
               werte["messdatei"] = kurve(_rel(werte["messdatei"])) or werte["messdatei"]
            cur = c.execute("INSERT INTO vorgaenge(%s) VALUES(%s)" % (",".join(werte), ",".join("?" * len(werte))),
                            list(werte.values()))
            idmap[v["id"]] = cur.lastrowid
            da.add((nr, v["start"], v["programm"])); ber["vorgaenge_neu"] += 1
         # Logbuch: doppelt = gleiche Nummer + Zeit + Text / log: duplicate = same number + time + text
         da = {(r["nummer"], r["zeit"], r["text"]) for r in c.execute("SELECT nummer, zeit, text FROM logbuch")}
         for e in q.execute("SELECT * FROM logbuch ORDER BY id"):
            nr = nmap.get(e["nummer"])
            if nr is None:
               continue
            if (nr, e["zeit"], e["text"]) in da:
               ber["logbuch_da"] += 1; continue
            c.execute("INSERT INTO logbuch(nummer,zeit,kanal,art,text,geraet) VALUES(?,?,?,?,?,?)",
                      (nr, e["zeit"], e["kanal"], e["art"], e["text"],
                       (e["geraet"] if "geraet" in e.keys() else 1) or 1))
            da.add((nr, e["zeit"], e["text"])); ber["logbuch_neu"] += 1
         # Mac-App 0.9.4: Innenwiderstand von Hand: doppelt = gleiche Nummer + Zeit + Wert (Tabelle fehlt in älteren
         # Sicherungen) / manual internal resistance: duplicate = same number + time + value (missing in older backups)
         if q.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ri_messungen'").fetchone():
            rsp = [r[1] for r in c.execute("PRAGMA table_info(ri_messungen)") if r[1] != "id"]
            da = {(r["nummer"], r["zeit"], r["mohm"]) for r in c.execute("SELECT nummer, zeit, mohm FROM ri_messungen")}
            for e in q.execute("SELECT * FROM ri_messungen ORDER BY id"):
               nr = nmap.get(e["nummer"])
               if nr is None or (nr, e["zeit"], e["mohm"]) in da:
                  continue
               werte = {x: e[x] for x in rsp if x in e.keys()}
               werte["nummer"] = nr
               c.execute("INSERT INTO ri_messungen(%s) VALUES(%s)" % (",".join(werte), ",".join("?" * len(werte))),
                         list(werte.values()))
               da.add((nr, e["zeit"], e["mohm"]))
         # LSD-Prüfungen: doppelt = gleiche Nummer + Start; keine zweite aktive je Akku
         # EN: LSD tests: duplicate = same number + start; never a second active test per battery
         lsp = [r[1] for r in c.execute("PRAGMA table_info(lsd_pruefung)") if r[1] != "id"]
         da = {(r["nummer"], r["gestartet"]) for r in c.execute("SELECT nummer, gestartet FROM lsd_pruefung")}
         aktiv = {r["nummer"] for r in c.execute("SELECT nummer FROM lsd_pruefung WHERE aktiv=1")}
         for p in q.execute("SELECT * FROM lsd_pruefung ORDER BY id"):
            nr = nmap.get(p["nummer"])
            if nr is None or (nr, p["gestartet"]) in da or (p["aktiv"] and nr in aktiv):
               continue
            werte = {s: p[s] for s in lsp if s in p.keys()}
            werte.update(nummer=nr, letzter_vorgang=idmap.get(p["letzter_vorgang"], 0) if p["letzter_vorgang"] else 0,
                         kalender_uid=p["kalender_uid"] if p["aktiv"] else "", gefragt=1 if p["phase"] == "fertig" else werte.get("gefragt", 0))
            c.execute("INSERT INTO lsd_pruefung(%s) VALUES(%s)" % (",".join(werte), ",".join("?" * len(werte))),
                      list(werte.values()))
            if p["aktiv"]:
               aktiv.add(nr)
            ber["lsd_neu"] += 1
         # Einsatzgeräte (nach Name) und Einsatz-Verlauf; je Akku kein zweites offenes Intervall
         # devices of use (by name) and usage history; no second open interval per battery
         gmap = {}
         lokal_g = {r["name"]: r["id"] for r in c.execute("SELECT id, name FROM einsatzgeraete")}
         for g in q.execute("SELECT * FROM einsatzgeraete"):
            if g["name"] in lokal_g:
               gmap[g["id"]] = lokal_g[g["name"]]
            else:
               cur = c.execute("INSERT INTO einsatzgeraete(name,typ,standort,notiz,angelegt) VALUES(?,?,?,?,?)",
                               (g["name"], g["typ"], g["standort"], g["notiz"], g["angelegt"]))
               gmap[g["id"]] = lokal_g[g["name"]] = cur.lastrowid
         da = {(r["nummer"], r["geraet_id"], r["von"]) for r in c.execute("SELECT nummer, geraet_id, von FROM einsatz")}
         offen = {r["nummer"] for r in c.execute("SELECT nummer FROM einsatz WHERE bis=''")}
         for e in q.execute("SELECT * FROM einsatz ORDER BY id"):
            nr = nmap.get(e["nummer"]); gid = gmap.get(e["geraet_id"])
            if nr is None or gid is None or (nr, gid, e["von"]) in da or (not e["bis"] and nr in offen):
               continue
            c.execute("INSERT INTO einsatz(nummer,geraet_id,von,bis,notiz) VALUES(?,?,?,?,?)",
                      (nr, gid, e["von"], e["bis"] or "", e["notiz"] or ""))
            da.add((nr, gid, e["von"]))
            if not e["bis"]:
               offen.add(nr)
   finally:
      q.close()
   return ber


# --------------------------------------------------------------------------- Import: Ersetzen
def ersetzen(info, kurven=True, ordner_ersetzen=False, sicherungsordner=None, jetzt=None):
   """Datenbank durch die importierte ersetzen. Meßkurven: hinzufügen/überschreiben; den alten Ordner nur mit
   ordner_ersetzen – dann wird er in den Sicherungsordner verschoben (nie gelöscht).
   Replace the database with the imported one. Curves: add/overwrite; the old folder only with
   ordner_ersetzen – then it is moved into the backup folder (never deleted)."""
   from .akkudb import DBPFAD, akkus_ordner
   jetzt = jetzt or datetime.datetime.now()
   ber = dict(kurven_neu=0, kurven_ueberschrieben=0, ordner_verschoben="", anzahl=info.get("anzahl", {}))
   basis = akkus_ordner()
   if kurven and info.get("kurven"):
      if ordner_ersetzen and os.path.isdir(basis):
         ziel = os.path.join(sicherungsordner or ziel_ordner(False)[0],
                             "Akkus vor Import %s" % jetzt.strftime("%Y-%m-%d %H%M%S"))
         shutil.move(basis, ziel)
         ber["ordner_verschoben"] = ziel
      for wurzel, _, dateien in os.walk(info["kurven"]):
         for d in dateien:
            q = os.path.join(wurzel, d)
            z = os.path.join(basis, os.path.relpath(q, info["kurven"]))
            os.makedirs(os.path.dirname(z), exist_ok=True)
            ber["kurven_ueberschrieben" if os.path.exists(z) else "kurven_neu"] += 1
            shutil.copy2(q, z)
   # Pfade der Meßdateien auf den hiesigen Ordner umschreiben, wo die Datei hier liegt
   # EN: rewrite curve file paths to the local folder where the file exists here
   c = sqlite3.connect(info["db"])
   try:
      for vid, pfad in c.execute("SELECT id, messdatei FROM vorgaenge WHERE COALESCE(messdatei,'')!=''").fetchall():
         rel = _rel(pfad)
         if rel:
            lok = os.path.join(basis, *rel.split("/"))
            if lok != pfad and os.path.exists(lok):
               c.execute("UPDATE vorgaenge SET messdatei=? WHERE id=?", (lok, vid))
      c.commit()
   finally:
      c.close()
   # DE: Kopie per Backup-API über die laufende Datenbank legen / EN: overwrite the live database via backup API
   q = sqlite3.connect(info["db"])
   z = sqlite3.connect(DBPFAD, timeout=30)
   try:
      q.backup(z)
   finally:
      z.close(); q.close()
   return ber


# --------------------------------------------------------------------------- Oberfläche: gemeinsame Teile
def bestaetigen(parent, titel, text, knopf):
   """Sicherheitsabfrage; Vorgabe (Eingabetaste/Esc) ist „Abbrechen“.
   Safety question; default (Return/Esc) is "Cancel"."""
   box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Warning, titel, text,
                               QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel, parent)
   box.button(QtWidgets.QMessageBox.Ok).setText(knopf)
   box.button(QtWidgets.QMessageBox.Cancel).setText(T.t("knopf.abbrechen"))
   box.setDefaultButton(QtWidgets.QMessageBox.Cancel)
   box.setEscapeButton(QtWidgets.QMessageBox.Cancel)
   return box.exec() == QtWidgets.QMessageBox.Ok


def laufende_kanaele():
   """Kanäle, die gerade aufzeichnen. / Channels currently recording."""
   try:
      from .akkudb import _ALC
      alc = _ALC[0]
      return sorted(k for k, kan in alc.kanaele.items() if getattr(kan, T.kennung("Aufz"), False))
   except Exception:
      return []


def ansichten_neu_laden():
   """Nach Import/Wiederherstellen: Zwischenspeicher leeren und offene Fenster neu laden.
   After import/restore: clear caches and reload open windows."""
   from . import akkudb as A, gesundheit as GES, erinnerung as ERI, lsd as LSD
   A._cache.clear(); GES._cache.clear()
   app = QtWidgets.QApplication.instance()
   if app is None:
      return
   for w in app.allWidgets():
      try:
         if isinstance(w, (A.AkkusDialog, A.VorlagenDialog, ERI.FaelligDialog, LSD.LsdDialog)):
            w.laden()
      except Exception:
         pass
   try:
      A._ALC[0].schnellstart.info()
   except Exception:
      pass


def _groesse(n, sprache_=None):
   """Dateigröße lesbar mit dem Dezimalzeichen der Programmsprache (Mac-App 0.9.3.1, zweiter Windows-Test; vorher
   immer deutsches Komma). / human-readable file size with the decimal separator of the program language (before
   always a German comma)."""
   dez = T._sprachwert(sprache_ or T.sprache(), "dezimal", ".")
   for e in (T.kennung("Byte"), "KB", "MB", "GB"):
      if n < 1024 or e == "GB":
         return ("%d %s" % (n, e)) if e == "Byte" else ("%.1f %s" % (n, e)).replace(".", dez)
      n /= 1024.0


def _zeit_text(zeit, sprache_=None):
   """Zeitpunkt „Datum Uhrzeit“ in der Datumsform der Programmsprache (Deutsch 29.12.2026 14:05, Englisch
   2026-12-29 14:05) – Mac-App 0.9.3.1, zweiter Windows-Test. / point in time in the date form of the program
   language – 0.9.3.1, second Windows test."""
   sp = sprache_ or T.sprache()
   return zeit.strftime(T._sprachwert(sp, "datum", "%Y-%m-%d") + " %H:%M")


# --------------------------------------------------------------------------- Import-Dialog
class ImportDialog(QtWidgets.QDialog):
   """Inhalt der Datei vs. aktueller Stand; Ergänzen oder Ersetzen mit Sicherheitsabfrage.
   File content vs. current state; merge or replace with safety question."""

   def __init__(self, pfad, parent=None, ersetzen_vorschlagen=False, titel=T.KText("c_sicherung.importieren")):
      """Datei vorbereiten und Vergleichstabelle aufbauen. / Prepare file and build comparison table."""
      super().__init__(parent)
      from .akkudb import DBPFAD, hilfeknopf
      self.setWindowTitle(titel)
      self.resize(640, 0)
      self.info = vorbereiten(pfad)        # ImportFehler geht an den Aufrufer
      self.bericht = None
      lay = QtWidgets.QVBoxLayout(self)
      m = self.info["manifest"]
      kopf = "<b>%s</b>" % os.path.basename(pfad)
      if m:
         kopf += T.t("c_sicherung.erstellt_mit") % (m.get("datum", "?"), m.get("app", "?"))
      l = QtWidgets.QLabel(kopf); l.setTextFormat(QtCore.Qt.RichText); l.setWordWrap(True)
      lay.addWidget(l)
      jetzt_z = zaehlen(DBPFAD)
      tab = QtWidgets.QTableWidget(6, 2)
      tab.setHorizontalHeaderLabels([T.t("c_sicherung.datei"), T.t("c_sicherung.jetzt_app")])
      tab.setVerticalHeaderLabels([T.t("c_sicherung.akkutypen"), T.t("c_sicherung.akkus"), T.t("detail.vorgaenge"),
                                   T.t("c_sicherung.logbuch_eintraege"), T.t("c_sicherung.lsd_pruefungen"), T.t("c_sicherung.messkurven")])
      from .akkudb import akkus_ordner
      jetzt_k = sum(len(f) for _, _, f in os.walk(akkus_ordner())) if os.path.isdir(akkus_ordner()) else 0
      for i, k in enumerate(("vorlagen", "akkus", "vorgaenge", "logbuch", "lsd_pruefung")):
         tab.setItem(i, 0, QtWidgets.QTableWidgetItem(str(self.info["anzahl"].get(k, 0))))
         tab.setItem(i, 1, QtWidgets.QTableWidgetItem(str(jetzt_z.get(k, 0))))
      tab.setItem(5, 0, QtWidgets.QTableWidgetItem(str(self.info["kurven_anzahl"])))
      tab.setItem(5, 1, QtWidgets.QTableWidgetItem(str(jetzt_k)))
      tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      tab.horizontalHeader().setStretchLastSection(True)
      tab.setMaximumHeight(230)
      lay.addWidget(tab)
      self.erg = QtWidgets.QRadioButton(T.t("c_sicherung.ergaenzen_neues_hinzufuegen_vorhandenes"))
      self.ers = QtWidgets.QRadioButton(T.t("c_sicherung.ersetzen_datenbank_app_durch"))
      (self.ers if ersetzen_vorschlagen else self.erg).setChecked(True)
      lay.addWidget(self.erg); lay.addWidget(self.ers)
      erkl = QtWidgets.QLabel(T.t("c_sicherung.ergaenzen_akkutypen_nach_name"))
      erkl.setWordWrap(True); erkl.setTextFormat(QtCore.Qt.RichText)
      lay.addWidget(erkl)
      self.kurven = QtWidgets.QCheckBox(T.t("c_sicherung.messkurven_uebernehmen_dateien") % self.info["kurven_anzahl"])
      self.kurven.setChecked(self.info["kurven_anzahl"] > 0)
      self.kurven.setEnabled(self.info["kurven_anzahl"] > 0)
      lay.addWidget(self.kurven)
      self.ordner = QtWidgets.QCheckBox(T.t("c_sicherung.messkurven_ordner_ebenfalls_ersetzen"))
      lay.addWidget(self.ordner)
      for w in (self.erg, self.ers, self.kurven):
         w.toggled.connect(self._knoepfe)
      kn = QtWidgets.QHBoxLayout()
      kn.addWidget(hilfeknopf(self, "sicherung", T.KText("nav.hilfe")))
      kn.addStretch(1)
      ab = QtWidgets.QPushButton(T.t("knopf.abbrechen")); ab.clicked.connect(self.reject); kn.addWidget(ab)
      self.los = QtWidgets.QPushButton(T.t("c_sicherung.importieren_2")); self.los.clicked.connect(self.importieren); kn.addWidget(self.los)
      lay.addLayout(kn)
      self._knoepfe()

   def _knoepfe(self, *a):
      """Ordner-Ersetzen nur bei Ersetzen + Meßkurven. / Folder replace only with replace + curves."""
      self.ordner.setEnabled(self.ers.isChecked() and self.kurven.isChecked())
      if not self.ordner.isEnabled():
         self.ordner.setChecked(False)

   def done(self, r):
      """Den Temp-Ordner beim Schließen löschen. / Delete the temp folder on close."""
      aufraeumen_import(self.info)
      super().done(r)

   def importieren(self):
      """Nachfragen, vorher sichern, dann ergänzen/ersetzen und Bericht zeigen.
      Ask, back up first, then merge/replace and show report."""
      ersetzen_ = self.ers.isChecked()
      a = self.info["anzahl"]
      if ersetzen_:
         text = (T.t("c_sicherung.ersetzen_frage") % (
                    a.get("akkus", 0), a.get("vorgaenge", 0),
                    T.t("c_sicherung.ordner_verschieben") if self.ordner.isChecked() else ""))
         knopf = T.t("c_sicherung.ersetzen_knopf")
      else:
         text = (T.t("c_sicherung.ergaenzen_frage"))
         knopf = T.t("c_sicherung.ergaenzen_knopf")
      if not bestaetigen(self, T.t("c_sicherung.importieren"), text, knopf):
         return
      lauf = laufende_kanaele()
      if lauf and not bestaetigen(self, T.t("c_sicherung.importieren"), T.t("c_sicherung.kanal_laeuft") %
                                  ", ".join(str(k) for k in lauf), T.t("c_sicherung.trotzdem_knopf")):
         return
      QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
      try:
         # DE: ohne Sicherung kein Import / EN: no import without a backup
         try:
            vorher = sichern("vor-import", melden=True)
         except Exception as e:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.critical(self, T.t("c_sicherung.importieren"),
                                           T.t("c_sicherung.jetzige_stand_konnte_gesichert") % e)
            return
         try:
            if ersetzen_:
               self.bericht = ersetzen(self.info, self.kurven.isChecked(), self.ordner.isChecked(), os.path.dirname(vorher))
            else:
               self.bericht = ergaenzen(self.info, self.kurven.isChecked())
         except Exception as e:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.critical(self, T.t("c_sicherung.importieren"), T.t("c_sicherung.import_fehlgeschlagen_vorherige_stand")
                                           % (e, vorher))
            return
         self.bericht["sicherung"] = vorher
      finally:
         if QtWidgets.QApplication.overrideCursor() is not None:
            QtWidgets.QApplication.restoreOverrideCursor()
      ansichten_neu_laden()
      QtWidgets.QMessageBox.information(self, T.t("c_sicherung.importieren"), bericht_text(self.bericht, ersetzen_))
      self.accept()


def bericht_text(b, ersetzt):
   """Import-Bericht als Text. / Import report as text."""
   if ersetzt:
      a = b.get("anzahl", {})
      t = (T.KText("c_sicherung.bericht_ersetzt") % (
         a.get("vorlagen", 0), a.get("akkus", 0), a.get("vorgaenge", 0), a.get("logbuch", 0), a.get("lsd_pruefung", 0)))
      t += T.KText("c_sicherung.bericht_kurven") % (b["kurven_neu"], b["kurven_ueberschrieben"])
      if b.get("ordner_verschoben"):
         t += T.KText("c_sicherung.bericht_ordner") % b["ordner_verschoben"]
   else:
      t = (T.KText("c_sicherung.bericht_ergaenzt") % (
              b["vorlagen_neu"], b["vorlagen_da"], b["akkus_neu"], b["akkus_gleich"], b["vorgaenge_neu"], b["vorgaenge_da"],
              b["logbuch_neu"], b["logbuch_da"], b["lsd_neu"], b["kurven_neu"], b["kurven_da"]))
      if b["konflikte"]:
         t += T.KText("c_sicherung.bericht_konflikte") % len(b["konflikte"]) + \
              "\n".join(b["konflikte"][:20]) + ("\n…" if len(b["konflikte"]) > 20 else "")
   if b.get("sicherung"):
      t += T.KText("c_sicherung.bericht_sicherung") % b["sicherung"]
   return t


# --------------------------------------------------------------------------- Menübefehle
def jetzt_sichern(parent=None):
   """Menü „Datenbank sichern“: sichern, aufräumen und das Ergebnis melden.
   Menu "back up": back up, clean up and report the result."""
   QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
   try:
      ordner, ersatz = ziel_ordner(melden=False)
      p = sichern("manuell", ordner=ordner)
      weg = aufraeumen(ordner)
   except Exception as e:
      QtWidgets.QApplication.restoreOverrideCursor()
      QtWidgets.QMessageBox.critical(parent, T.t("c_sicherung.datenbank_sichern"),
                                     T.t("c_sicherung.sicherung_fehlgeschlagen") % e)
      return None
   QtWidgets.QApplication.restoreOverrideCursor()
   z = inhalt(p)[0]
   QtWidgets.QMessageBox.information(parent, T.t("c_sicherung.datenbank_sichern"), T.t("c_sicherung.gesichert_akkus_vorgaenge") % (
      _groesse(os.path.getsize(p)), z.get("akkus", 0), z.get("vorgaenge", 0), p,
      T.t("c_sicherung.ersatzordner") if ersatz else "",
      (T.t("c_sicherung.aufgeraeumt") % len(weg)) if weg else ""))
   return p


def export_dialog(parent=None):
   """Menü „Exportieren“: Zieldatei wählen und nach den Meßkurven fragen.
   Menu "export": choose the target file and ask about the curves."""
   # Mac-App 0.9.3 (achter Windows-Test): vorgeschlagener Dateiname in der Programmsprache
   # 0.9.3 (eighth Windows test): suggested file name in the program language
   from . import texte as _TXT
   vorschlag = os.path.join(plattform.dokumente_ordner(),
                            _TXT.t("dateiname.datenbank", datum=datetime.datetime.now().strftime("%Y-%m-%d")))
   pfad, _ = QtWidgets.QFileDialog.getSaveFileName(parent, T.t("c_sicherung.akku_datenbank_exportieren"), vorschlag,
                                                   T.t("c_sicherung.zip_archiv_zip"))
   if not pfad:
      return None
   n = len(_kurven_dateien())
   kurven = True
   if n:
      kurven = QtWidgets.QMessageBox.question(parent, T.t("c_sicherung.exportieren"), T.t("c_sicherung.messkurven_dateien_exportieren") % n,
                                              QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                                              QtWidgets.QMessageBox.Yes) == QtWidgets.QMessageBox.Yes
   try:
      p = exportieren(pfad, kurven)
   except Exception as e:
      QtWidgets.QMessageBox.critical(parent, T.t("c_sicherung.exportieren"),
                                     T.t("c_sicherung.export_fehlgeschlagen") % e)
      return None
   QtWidgets.QMessageBox.information(parent, T.t("c_sicherung.exportieren"),
                                     T.t("c_sicherung.exportiert") % (_groesse(os.path.getsize(p)), p))
   return p


def import_dialog(parent=None, pfad=None, ersetzen_vorschlagen=False, titel=T.KText("c_sicherung.importieren")):
   """Datei wählen und Import-Dialog zeigen; liefert den Bericht oder None.
   Choose file and show import dialog; returns the report or None."""
   if not pfad:
      pfad, _ = QtWidgets.QFileDialog.getOpenFileName(parent, T.t("c_sicherung.akku_datenbank_importieren"), plattform.dokumente_ordner(),
                                                      T.t("c_sicherung.akku_datenbank_zip_sqlite"))
   if not pfad:
      return None
   try:
      d = ImportDialog(pfad, parent, ersetzen_vorschlagen, titel)
   except ImportFehler as e:
      QtWidgets.QMessageBox.warning(parent, titel, str(e))
      return None
   d.exec()
   return d.bericht


class WiederherstellenDialog(QtWidgets.QDialog):
   """Liste der Sicherungen mit Datum, Größe und Inhalt.
   List of backups with date, size and content."""

   def __init__(self, parent=None):
      """Tabelle und Knöpfe aufbauen. / Build table and buttons."""
      super().__init__(parent)
      from .akkudb import hilfeknopf
      self.setWindowTitle(T.t("c_sicherung.sicherung_wiederherstellen"))
      self.resize(900, 440)
      self.ergebnis = None
      lay = QtWidgets.QVBoxLayout(self)
      self.tab = QtWidgets.QTableWidget(0, 8)
      self.tab.setHorizontalHeaderLabels([T.t("c_sicherung.datum"), T.t("c_sicherung.art"), T.t("c_sicherung.groesse"),
                                          T.t("c_sicherung.akkus"), T.t("c_sicherung.akkutypen"), T.t("detail.vorgaenge"), T.t("c_sicherung.messkurven"), T.t("c_sicherung.ordner")])
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.verticalHeader().setVisible(False)
      self.tab.horizontalHeader().setStretchLastSection(True)
      self.tab.doubleClicked.connect(lambda *a: self.wiederherstellen())
      lay.addWidget(self.tab, 1)
      self.leer = QtWidgets.QLabel(""); self.leer.setStyleSheet("color: gray"); lay.addWidget(self.leer)
      kn = QtWidgets.QHBoxLayout()
      b = QtWidgets.QPushButton(T.t("c_sicherung.wiederherstellen")); b.clicked.connect(self.wiederherstellen); kn.addWidget(b)
      b = QtWidgets.QPushButton(T.t("c_sicherung.zeigen") % plattform.dateimanager()); b.clicked.connect(self.finder); kn.addWidget(b)
      b = QtWidgets.QPushButton(T.t("c_sicherung.andere_datei")); b.clicked.connect(self.andere); kn.addWidget(b)
      kn.addStretch(1)
      kn.addWidget(hilfeknopf(self, "sicherung", T.KText("nav.hilfe")))
      zu = QtWidgets.QPushButton(T.t("knopf.schliessen")); zu.clicked.connect(self.reject); kn.addWidget(zu)
      lay.addLayout(kn)
      self.laden()

   def laden(self):
      """Sicherungen suchen und Tabelle füllen. / Find backups and fill the table."""
      self.daten = liste()
      self.tab.setRowCount(len(self.daten))
      for i, d in enumerate(self.daten):
         z, kurven = inhalt(d["pfad"])
         # DE: Mac-App 0.9.3.1 (erster Windows-Test): Art und „ja/nein“ in der Programmsprache
         # EN: 0.9.3.1 (first Windows test): kind and "yes/no" in the program language
         werte = (_zeit_text(d["zeit"]), T.uebersetzen(ZUSATZ_NAMEN.get(d["zusatz"], d["zusatz"])),
                  _groesse(d["groesse"]),
                  str(z.get("akkus", "?")), str(z.get("vorlagen", "?")), str(z.get("vorgaenge", "?")),
                  T.t("allgemein.ja") if kurven else T.t("allgemein.nein"), d["ordner"])
         for j, w in enumerate(werte):
            it = QtWidgets.QTableWidgetItem(w)
            it.setToolTip(d["pfad"])
            self.tab.setItem(i, j, it)
      self.tab.resizeColumnsToContents()
      if self.daten:
         self.tab.selectRow(0)
      self.leer.setText("" if self.daten else T.t("c_sicherung.keine_sicherungen_gefunden_ordner") % einstellungen()["ordner"])

   def gewaehlt(self):
      r = self.tab.currentRow()
      return self.daten[r]["pfad"] if 0 <= r < len(self.daten) and self.tab.selectedItems() else None

   def wiederherstellen(self):
      """Gewählte Sicherung über den Import-Dialog (Ersetzen) zurückholen. / Restore selected backup via import dialog (replace)."""
      p = self.gewaehlt()
      if p and import_dialog(self, p, True, T.KText("c_sicherung.sicherung_wiederherstellen")) is not None:
         self.ergebnis = "ok"
         self.laden()

   def andere(self):
      if import_dialog(self, None, True, T.KText("c_sicherung.sicherung_wiederherstellen")) is not None:
         self.laden()

   def finder(self):
      """Die gewählte Sicherung im Dateimanager zeigen. / Show the selected backup in the file manager."""
      p = self.gewaehlt()
      if p:
         plattform.im_dateimanager_zeigen(p)   # Mac: open -R


# --------------------------------------------------------------------------- Einstellungen-Dialog
class EinstellungenDialog(QtWidgets.QDialog):
   """Sicherung und LSD-Prüfung (gespeichert in der App-Konfiguration).
   Backup and LSD test settings (stored in the app config)."""

   def __init__(self, parent=None):
      """Formular mit den aktuellen Werten aufbauen. / Build the form with current values."""
      super().__init__(parent)
      from .akkudb import hilfeknopf
      from . import lsd as LSD
      self.setWindowTitle(T.t("c_sicherung.einstellungen_sicherung_lsd_pruefung"))
      e = einstellungen()
      lay = QtWidgets.QVBoxLayout(self)
      g = QtWidgets.QGroupBox(T.t("c_sicherung.sicherung_akku_datenbank"))
      f = QtWidgets.QFormLayout(g)
      f.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)  # Mac: Felder sonst schmal
      self.auto = QtWidgets.QCheckBox(T.t("c_sicherung.automatische_sicherung_einmal_am"))
      self.auto.setChecked(e["auto"])
      f.addRow(self.auto)
      self.ordner = QtWidgets.QLineEdit(e["ordner"])
      wahl = QtWidgets.QPushButton(T.t("c_sicherung.ordner_waehlen")); wahl.clicked.connect(self._waehlen)
      std = QtWidgets.QPushButton(T.t("c_sicherung.standard")); std.clicked.connect(lambda: self.ordner.setText(standard_ordner()))
      zeile = QtWidgets.QHBoxLayout(); zeile.addWidget(self.ordner, 1); zeile.addWidget(wahl); zeile.addWidget(std)
      f.addRow(T.t("c_sicherung.zielordner"), zeile)
      self.ordner_info = QtWidgets.QLabel(); self.ordner_info.setWordWrap(True); self.ordner_info.setStyleSheet("color: gray")
      self.ordner.textChanged.connect(self._ordner_pruefen)
      f.addRow("", self.ordner_info)
      self.tage = QtWidgets.QSpinBox(); self.tage.setRange(1,
                                                           365); self.tage.setValue(e["tage"]); self.tage.setSuffix(T.t("c_sicherung.tage"))
      self.monate = QtWidgets.QSpinBox(); self.monate.setRange(0,
                                                               240); self.monate.setValue(e["monate"]); self.monate.setSuffix(T.t("c_sicherung.monate"))
      zeile = QtWidgets.QHBoxLayout()
      zeile.addWidget(QtWidgets.QLabel(T.t("c_sicherung.je_tag_neueste_letzten"))); zeile.addWidget(self.tage)
      zeile.addWidget(QtWidgets.QLabel(T.t("c_sicherung.dazu_je_monat"))); zeile.addWidget(self.monate); zeile.addStretch(1)
      f.addRow(T.t("c_sicherung.aufbewahren"), zeile)
      self.kurven = QtWidgets.QCheckBox(T.t("c_sicherung.messkurven_mit_sichern", ordner=T.kennung("Akkus")))
      self.kurven.setChecked(e["kurven"])
      f.addRow("", self.kurven)
      kn = QtWidgets.QHBoxLayout()
      for text, fn in ((T.KText("c_sicherung.jetzt_sichern"), lambda: (self._uebernehmen(), jetzt_sichern(self))),
                       (T.KText("c_sicherung.sicherungen_zeigen"), lambda: (self._uebernehmen(),
                                                                            WiederherstellenDialog(self).exec())),
                       (T.KText("c_sicherung.ordner_oeffnen"), self._oeffnen)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); kn.addWidget(b)
      kn.addStretch(1)
      f.addRow(kn)
      lay.addWidget(g)
      g2 = QtWidgets.QGroupBox(T.t("c_sicherung.lsd_pruefung_geringe_selbstentladung"))
      f2 = QtWidgets.QFormLayout(g2)
      f2.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)  # Mac: Felder sonst schmal
      self.lsd = QtWidgets.QCheckBox(T.t("c_sicherung.lsd_pruefungen_knoepfe_mitteilungen"))
      self.lsd.setChecked(LSD.eingeschaltet())
      f2.addRow(self.lsd)
      self.lsd_kal = QtWidgets.QCheckBox(T.t("c_sicherung.kalendereintrag_vorschlagen_je_akku"))
      self.lsd_kal.setChecked(LSD.kalender_vorgabe())
      f2.addRow(self.lsd_kal)
      self.kal_name = QtWidgets.QLineEdit(LSD.kalender_name())
      self.kal_name.setPlaceholderText(T.t("c_sicherung.leer_erster_beschreibbarer_kalender"))
      f2.addRow(T.t("c_sicherung.kalender"), self.kal_name)
      if not plattform.kalender_direkt():
         # Windows/Linux: Kalendername gibt es nicht (.ics-Datei) / no calendar name (.ics file)
         f2.setRowVisible(self.kal_name, False)
         self.lsd_kal.setText(T.t("c_sicherung.kalendereintrag_vorschlagen_ics_datei"))
      lay.addWidget(g2)
      bb = QtWidgets.QHBoxLayout()
      bb.addWidget(hilfeknopf(self, "sicherung", T.KText("nav.hilfe")))
      bb.addStretch(1)
      ab = QtWidgets.QPushButton(T.t("knopf.abbrechen")); ab.clicked.connect(self.reject); bb.addWidget(ab)
      ok = QtWidgets.QPushButton("OK"); ok.setDefault(True); ok.clicked.connect(self._ok); bb.addWidget(ok)
      lay.addLayout(bb)
      self._ordner_pruefen()

   def _waehlen(self):
      """Den Sicherungsordner per Dialog wählen. / Choose the backup folder with a dialog."""
      d = QtWidgets.QFileDialog.getExistingDirectory(self, T.t("c_sicherung.sicherungsordner_waehlen"),
                                                     self.ordner.text() or standard_ordner())
      if d:
         self.ordner.setText(d)

   def _ordner_pruefen(self, *a):
      """Hinweis unter dem Ordnerfeld (Laufwerk fehlt / Ersatzordner). / Hint below folder field (drive missing / fallback)."""
      p = self.ordner.text().strip()
      fehlt = plattform.fehlendes_laufwerk(p or os.sep)   # Mac: /Volumes/<Name> nicht eingehängt / not mounted
      if fehlt:
         self.ordner_info.setText(T.t("c_sicherung.laufwerk_zeit_verbunden_dann") % fehlt)
      else:
         self.ordner_info.setText(T.t("c_sicherung.ordner_erreichbar_z_b") % standard_ordner())

   def _oeffnen(self):
      o, _ = ziel_ordner(melden=False)
      plattform.oeffnen(o)   # Mac: open

   def _uebernehmen(self):
      """Werte in die Konfiguration schreiben. / Write values to the config."""
      from . import lsd as LSD
      from .alcconfig import ALCCONFIG
      einstellungen_setzen(auto=self.auto.isChecked(), ordner=self.ordner.text().strip() or standard_ordner(),
                           tage=self.tage.value(), monate=self.monate.value(), kurven=self.kurven.isChecked())
      ALCCONFIG.put(NAME, "lsd_kalender", self.lsd_kal.isChecked())
      ALCCONFIG.put(NAME, "lsd_kalendername", self.kal_name.text().strip())
      LSD.einschalten(self.lsd.isChecked())

   def _ok(self):
      """Übernehmen, die Ansichten neu laden und schließen. / Apply, reload the views and close."""
      self._uebernehmen()
      ansichten_neu_laden()
      self.accept()


# --------------------------------------------------------------------------- Einbindung
def einrichten(alc, menu):
   """Menüpunkte und tägliche Sicherung beim Start (15 s verzögert, damit der Start flott bleibt).
   Menu entries and daily backup at start (delayed 15 s to keep startup quick)."""
   menu.addSeparator()
   for text, fn in ((T.KText("c_sicherung.datenbank_sichern_2"), lambda: jetzt_sichern(alc.ui)),
                    (T.KText("c_sicherung.exportieren_2"), lambda: export_dialog(alc.ui)),
                    (T.KText("c_sicherung.importieren_2"), lambda: import_dialog(alc.ui)),
                    (T.KText("c_sicherung.sicherung_wiederherstellen_2"), lambda: __import__("pyalc7t.fenster",
                                                                                             fromlist=["x"]).zeigen("wiederherstellen", lambda: WiederherstellenDialog(alc.ui))),
                    (T.KText("c_sicherung.einstellungen_sicherung_lsd_pruefung_2"),
                     lambda: EinstellungenDialog(alc.ui).exec())):
      a = menu.addAction(text)
      a.setMenuRole(QtGui.QAction.NoRole)
      a.triggered.connect(fn)
   QtCore.QTimer.singleShot(15000, lambda: automatisch())


# Mac-App: Dialoge mit umbrechenden Texten beim ersten Anzeigen auf passende Größe bringen
def _passend_zeigen(cls, breite):
   """showEvent der Klasse umhängen: beim ersten Zeigen Mindestbreite + passende Höhe.
   Patch the class's showEvent: on first show set minimum width + fitting height."""
   alt = cls.showEvent
   def showEvent(self, e):
      """Nur einmal anpassen, dann Original aufrufen. / Adjust once, then call original."""
      if not getattr(self, "_groesse_gesetzt", False):
         self._groesse_gesetzt = True
         self.setMinimumWidth(max(self.minimumWidth(), breite))
         self.adjustSize()
         self.resize(max(self.width(), breite), max(self.height(), self.sizeHint().height()))
      alt(self, e)
   cls.showEvent = showEvent
_passend_zeigen(ImportDialog, 640)
_passend_zeigen(EinstellungenDialog, 620)
