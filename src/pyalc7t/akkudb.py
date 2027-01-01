# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2):
# Akku-Datenbank (Akkutypen-Vorlagen, eigene Akkus mit Verlauf) und Schnellstart-Leiste.
#
from .alcconfig import AlcConfigError as _AlcConfigError
import logging
import os
import shutil
import sqlite3
import datetime
import json

from .alccore import *
# Mac-App 0.4.1: im Dienst ohne Bildschirm (AKKUWERKZEUG_OHNE_QT=1 oder ohne PySide6) nur Platzhalter – die
# Datenbankfunktionen arbeiten, Fenster nicht. / headless: placeholders only, database functions work.
if os.environ.get("AKKUWERKZEUG_OHNE_QT") == "1":
   from .qtersatz import QtCore, QtWidgets, QtGui
else:
   try:
      from PySide6 import QtCore, QtWidgets, QtGui
   except ImportError:
      from .qtersatz import QtCore, QtWidgets, QtGui
from .alcconfig import ALCCONFIG
from . import empfehlung as EMP
from . import gesundheit as GES
from . import texte as _T          # Mac-App 0.8.10: gemeinsamer Textkatalog / shared text catalogue
# Mac-App 0.9.3: zweiter Name, weil einige Methoden _T lokal neu importieren (sonst UnboundLocalError)
# 0.9.3: second name because some methods re-import _T locally (otherwise UnboundLocalError)
_TX = _T

# Mac-App: Mac ~/Library/Application Support/pyalc7t, Windows %APPDATA%\pyalc7t, Linux ~/.local/share/pyalc7t
# Mac app: per-OS data folder (plattform.daten_ordner)
from . import plattform
DBPFAD = os.path.join(plattform.daten_ordner(), "akkus.sqlite")
_plog = logging.getLogger(__name__)    # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log


class UmbauGesperrt(sqlite3.OperationalError):
   """Mac-App 0.9.3.1: Die Sicherung vor einem Datenbankumbau ist mißlungen – der Umbau unterbleibt, die Datenbank
   wird in diesem Zustand nicht geöffnet (Abkömmling von sqlite3.Error, damit vorhandene Fehlerwege greifen).
   0.9.3.1: the backup before a database upgrade failed – the upgrade is skipped and the database is not opened in
   this state (subclass of sqlite3.Error so existing error paths apply)."""

# Mac-App 0.9.3.1: gespeicherte Programmnamen (vorgaenge.programm, Meßdateiname) – Werte, keine Anzeigetexte;
# angezeigt über die Auswahlliste (qt_sprache) bzw. texte.uebersetzen.
# 0.9.3.1: stored program names (vorgaenge.programm, measurement file name) – values, not display texts.
PROGRAMME = _T.kennung([(PROG_LADEN, "Laden"), (PROG_ENTLADEN_LADEN, "Entladen/Laden"),
             (PROG_ENTLADEN, "Entladen"), (PROG_TEST, "Test"),
             (PROG_REFRESH, "Auffrischen"), (PROG_ZYKLISCH, "Zyklisch"),
             # nur Geräte, die das können (TreiberInfo.programme) / only devices that support it
             (PROG_WARTUNG, "Wartung"), (PROG_FORMIEREN, "Formieren"), (PROG_LAGERN, "Lagern")])
PROGNAME = dict(PROGRAMME)


def _PN094_anzeige(name):
   """Mac-App 0.9.4: gespeicherten Programmnamen herstellerneutral in der Programmsprache zeigen (gespeichert bleibt
   der alte Name). / 0.9.4: show a stored program name neutrally in the program language (the old name stays stored)."""
   from . import programmnamen as _PN094
   return _PN094.gespeichert_anzeige(name or "")


# --------------------------------------------------------------------------- Datenbank
# Tabellen und nachträglich ergänzte Spalten (Schema). Neue Spalten/Tabellen nur hier eintragen:
# vor einer Änderung an einer bestehenden Datenbank legt db() automatisch eine Sicherung an.
_TABELLEN = """
   CREATE TABLE IF NOT EXISTS vorlagen(
      id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, akkutyp INTEGER NOT NULL,
      zellen INTEGER NOT NULL, cnenn REAL NOT NULL, ilad REAL NOT NULL,
      ientl REAL NOT NULL, notiz TEXT DEFAULT '');
   CREATE TABLE IF NOT EXISTS akkus(
      nummer TEXT PRIMARY KEY, bezeichnung TEXT DEFAULT '', vorlage_id INTEGER,
      herkunft TEXT DEFAULT '', notiz TEXT DEFAULT '');
   CREATE TABLE IF NOT EXISTS vorgaenge(
      id INTEGER PRIMARY KEY, nummer TEXT, kanal INTEGER, programm TEXT,
      start TEXT, ende TEXT, geladen REAL, entladen REAL, umax REAL, umin REAL,
      deltapeak REAL, ergebnis TEXT, messdatei TEXT);
   CREATE TABLE IF NOT EXISTS logbuch(
      id INTEGER PRIMARY KEY, nummer TEXT, zeit TEXT, kanal INTEGER, art TEXT, text TEXT);
   CREATE TABLE IF NOT EXISTS lsd_pruefung(
      id INTEGER PRIMARY KEY, nummer TEXT NOT NULL, phase TEXT NOT NULL, gestartet TEXT,
      wartetage INTEGER, referenz_prog TEXT DEFAULT '', referenz_ah REAL, geladen_am TEXT DEFAULT '',
      faellig_am TEXT DEFAULT '', rest_ah REAL, teil_ah REAL DEFAULT 0, tage REAL, prozent REAL,
      ergebnis TEXT DEFAULT '', bewertung TEXT DEFAULT '', kalender INTEGER DEFAULT 0,
      kalender_uid TEXT DEFAULT '', kalender_art TEXT DEFAULT '', aktiv INTEGER DEFAULT 1,
      beendet TEXT DEFAULT '', gefragt INTEGER DEFAULT 0, letzter_vorgang INTEGER DEFAULT 0);
   CREATE TABLE IF NOT EXISTS einsatzgeraete(
      id INTEGER PRIMARY KEY, name TEXT NOT NULL, typ TEXT DEFAULT '', standort TEXT DEFAULT '',
      notiz TEXT DEFAULT '', angelegt TEXT DEFAULT '');
   CREATE TABLE IF NOT EXISTS einsatz(
      id INTEGER PRIMARY KEY, nummer TEXT NOT NULL, geraet_id INTEGER NOT NULL, von TEXT DEFAULT '',
      bis TEXT DEFAULT '', notiz TEXT DEFAULT '');
   CREATE TABLE IF NOT EXISTS papierkorb(
      id INTEGER PRIMARY KEY, nummer TEXT NOT NULL, zeit TEXT, daten TEXT);
   CREATE TABLE IF NOT EXISTS ri_messungen(
      id INTEGER PRIMARY KEY, nummer TEXT NOT NULL, zeit TEXT NOT NULL, treiber TEXT DEFAULT '', geraet_name TEXT DEFAULT '',
      mohm REAL NOT NULL, strom_a REAL, ladezustand TEXT DEFAULT 'unbekannt', temp_c REAL, bemerkung TEXT DEFAULT '',
      herkunft TEXT DEFAULT 'hand_vierleiter', eingetragen TEXT DEFAULT '');
   CREATE INDEX IF NOT EXISTS ri_messungen_nummer ON ri_messungen(nummer);
   CREATE TABLE IF NOT EXISTS hand_offen(
      id INTEGER PRIMARY KEY, nummer TEXT NOT NULL, treiber TEXT DEFAULT '', kanal INTEGER, programm TEXT DEFAULT '',
      start TEXT DEFAULT '', erwartet TEXT DEFAULT '', erinnern INTEGER DEFAULT 0, erinnert INTEGER DEFAULT 0,
      strom_a REAL, bemerkung TEXT DEFAULT '', benutzer TEXT DEFAULT '', angelegt TEXT DEFAULT '');
   CREATE INDEX IF NOT EXISTS einsatz_nummer ON einsatz(nummer);
   CREATE INDEX IF NOT EXISTS einsatz_geraet ON einsatz(geraet_id);
"""
# Einsatz-Verlauf: je Akku höchstens ein offenes Intervall (bis = '') – prüft einsatz.zuordnen.
# Usage history: at most one open interval per battery (bis = '') – checked by einsatz.zuordnen.
_TABELLENNAMEN = ("vorlagen", "akkus", "vorgaenge", "logbuch", "lsd_pruefung", "einsatzgeraete", "einsatz",
                  "papierkorb",   # Mac-App 0.7.0: Papierkorb für entfernte (Gast-)Akkus / recycle bin
                  # Mac-App 0.9.4 (Handeingabe, handeingabe.py): Innenwiderstand von Hand (Vierleiter) – eigene Tabelle,
                  # nie mit den Schätzwerten aus Stromsprüngen gemischt; offene Vorgänge an Geräten ohne Steuerung
                  # (Ladelotse „am Gerät eingestellt“, Ende noch nicht eingetragen).
                  # 0.9.4 (manual entry): internal resistance by hand (four-wire) – own table, never mixed with the
                  # estimates from current steps; open runs on devices without control (end not yet entered).
                  "ri_messungen", "hand_offen")
_SPALTEN = {
   "vorlagen": {"hersteller": "TEXT DEFAULT ''", "typbez": "TEXT DEFAULT ''",
                "bauform": "TEXT DEFAULT ''", "chemie": "TEXT DEFAULT ''",
                "profil": "TEXT DEFAULT 'normal'",
                # geringe Selbstentladung (LSD) – für die Ladeerinnerung
                "lsd": "INTEGER DEFAULT 0",
                # Aufgaben-Intervalle je Akkutyp als JSON (erinnerung.INTERVALL_ARTEN, Monate; 0 = aus)
                # task intervals per battery type as JSON (months; 0 = off)
                "intervalle": "TEXT DEFAULT ''",
                # Mac-App 3.3: Akkuvorlagen-Katalog (akkukatalog.py) und stabile Text-Kennung
                # catalogue link and stable text id
                "katalog_id": "TEXT DEFAULT ''", "katalog_version": "INTEGER DEFAULT 0",
                "kennung": "TEXT DEFAULT ''",
                # Mac-App 0.9.3: Flachkopf (ohne Pluspol-Nippel), 0/1 – Akkus erben das Merkmal (flachkopf.py)
                # 0.9.3: flat top (no positive nub), 0/1 – batteries inherit it
                "flachkopf": "INTEGER DEFAULT 0"},
   "akkus": {
             # Mac-App 3.3: Verweis auf den Akkutyp über dessen Text-Kennung (stabil über Sicherung/Import);
             # vorlage_id bleibt als schneller Schlüssel und wird daraus abgeleitet
             # reference to the battery type by its text id; vorlage_id is derived from it
             "vorlage_kennung": "TEXT DEFAULT ''","datum": "TEXT DEFAULT ''", "ausgemustert": "INTEGER DEFAULT 0",
             "ausgemustert_seit": "TEXT DEFAULT ''", "ausgemustert_grund": "TEXT DEFAULT ''",
             # Ladeerinnerung: 'auto' | 'aus' | Monate als Zahl; erinnert_bis = „später erinnern“
             "erinnerung": "TEXT DEFAULT 'auto'", "erinnert_bis": "TEXT DEFAULT ''",
             # außerhalb der App geladen (Datum JJJJ-MM-TT), zählt für die Ladeerinnerung
             "geladen_nachtrag": "TEXT DEFAULT ''",
             # Lebenslauf: Kauf und Einsatz / life cycle: purchase and use
             "kaufdatum": "TEXT DEFAULT ''", "haendler": "TEXT DEFAULT ''", "preis": "REAL",
             "einsatzort": "TEXT DEFAULT ''",
             # Aufgaben-Intervalle je Akku (JSON, überschreibt den Akkutyp) / per battery (JSON, overrides type)
             "intervalle": "TEXT DEFAULT ''",
             # Mac-App 0.7.0: Erstaufnahme (JSON: Leerlaufspannung, Ri, gemessene Kapazität, Urteil) als Ausgangswert
             # first check-in (JSON) as baseline
             "erstaufnahme": "TEXT DEFAULT ''",
             # Mac-App 0.7.0: Gastakkus (Fremdakkus, Nummernkreis G-001) – nicht in eigenen Statistiken/Fälligkeiten
             # guest batteries (numbers G-001 …) – not in own statistics/due lists
             "gast": "INTEGER DEFAULT 0", "besitzer": "TEXT DEFAULT ''", "gast_seit": "TEXT DEFAULT ''",
             # Mac-App 0.9.3: Flachkopf am Akku: NULL = wie der Akkutyp, 0 = nein, 1 = ja (flachkopf.py)
             # 0.9.3: flat top on the battery: NULL = like the type, 0 = no, 1 = yes
             "flachkopf": "INTEGER"},
   # Mehrgeräte: Gerätenummer (1-basiert); Energie (Wh) und höchste Akkutemperatur je Vorgang
   # multi-device: device number (1-based); energy (Wh) and max. battery temperature per run
   "vorgaenge": {"geraet": "INTEGER DEFAULT 1", "energie_wh": "REAL", "energie_entl_wh": "REAL",
                 "temp_max": "REAL",
                 # Mac-App 0.9.4 (Handeingabe, handeingabe.py): Herkunft je Vorgang geraet | hand | foto (foto erst mit
                 # dem Fotobeleg); Altdaten bleiben „geraet“. Für Handvorgänge: Gerätebeschreibung (Treiberschlüssel),
                 # Bezeichnung am Gerät, Bedeutung des Endwerts (geladen|entladen|keiner), „aus vollem Akku entladen“
                 # (NULL = Gerätelauf wie bisher; 0 = zählt NICHT als Kapazität), Endspannung, Strom, Bemerkung, Zeit
                 # des Eintrags. / 0.9.4 (manual entry): origin per run; old rows stay "geraet". For manual runs:
                 # device description, name on the device, meaning of the end value, "discharged from full" (NULL =
                 # device run as before; 0 = does NOT count as capacity), end voltage, current, remark, entry time.
                 "herkunft": "TEXT DEFAULT 'geraet'", "treiber": "TEXT DEFAULT ''",
                 "geraeteprogramm": "TEXT DEFAULT ''", "endwert": "TEXT DEFAULT ''", "aus_voll": "INTEGER",
                 "u_ende": "REAL", "strom": "REAL", "bemerkung": "TEXT DEFAULT ''", "eingetragen": "TEXT DEFAULT ''"},
   "logbuch": {"geraet": "INTEGER DEFAULT 1"},
   # Mac-App 3.3: Selbstentladungstest für alle Chemien (art) und Ergebnis in % je Monat
   # self-discharge test for all chemistries (art) and result in % per month
   "lsd_pruefung": {"art": "TEXT DEFAULT 'lsd'", "pro_monat": "REAL"},
}
_SCHEMA_OK = set()   # Mac-App 0.4.0: Datenbankpfade mit angewandtem Schema / paths with applied schema
_GEPRUEFT = set()    # Datenbankpfade, deren Schema in diesem Programmlauf schon geprüft ist


def schema_fehlt(c):
   """Liste der fehlenden Tabellen und Spalten einer geöffneten Datenbank (leer = aktuell)."""
   da = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
   fehlt = [t for t in _TABELLENNAMEN if t not in da]
   for t, sp in _SPALTEN.items():
      if t in da:
         vorhanden = {r[1] for r in c.execute("PRAGMA table_info(%s)" % t)}
         fehlt += ["%s.%s" % (t, n) for n in sp if n not in vorhanden]
   return fehlt


def _anweisungen(skript):
   """Mac-App 0.9.3.1: SQL-Skript in einzelne vollständige Anweisungen teilen (Auslöser mit „;“ im BEGIN … END
   bleiben ganz – sqlite3.complete_statement). / split an SQL script into complete statements (triggers stay whole)."""
   teile, puffer = [], ""
   for stueck in skript.split(";"):
      puffer += stueck + ";"
      if sqlite3.complete_statement(puffer):
         if puffer.strip(" \t\r\n;"):
            teile.append(puffer.strip())
         puffer = ""
   if puffer.strip(" \t\r\n;"):
      teile.append(puffer.strip())
   return teile


def schema_anwenden(c):
   """Tabellen anlegen und fehlende Spalten ergänzen (auch für Import-Prüfung auf einer Kopie).
   DE: Mac-App 0.9.3.1: in EINER Transaktion (BEGIN IMMEDIATE … COMMIT; DDL ist in SQLite transaktional): Der Umbau
       gelingt ganz, oder die Datenbank bleibt wie vorher. Früher committete executescript nach jedem Teil, ALTER
       TABLE lief ohne Transaktion – ein Fehler mittendrin (z. B. Platte voll) hinterließ einen halben Umbau.
   creates the tables and adds missing columns (also for the import check on a copy).
   EN: 0.9.3.1: in ONE transaction (DDL is transactional in SQLite): the upgrade succeeds completely or the database
       stays as it was. executescript used to commit after every part and ALTER TABLE ran outside a transaction."""
   if c.in_transaction:
      c.commit()                         # offene Arbeit des Aufrufers nicht mitnehmen / don't take the caller's work
   alt = c.isolation_level
   c.isolation_level = None              # Transaktion selbst steuern / control the transaction ourselves
   try:
      c.execute("BEGIN IMMEDIATE")
      try:
         for a in _anweisungen(_TABELLEN):
            c.execute(a)
         for t, sp in _SPALTEN.items():
            _spalten(c, t, sp)
         for a in _anweisungen(_AUSLOESER):
            c.execute(a)
         verweise_abgleichen(c, festschreiben=False)
         c.execute("COMMIT")
      except BaseException:
         if c.in_transaction:
            c.execute("ROLLBACK")
         _ABGEGLICHEN.discard(_db_pfad(c))  # zurückgenommen → nächstes Mal neu / rolled back → redo next time
         raise
   finally:
      c.isolation_level = alt


# Mac-App 3.3: Text-Kennungen pflegen. Jeder Akkutyp hat eine Kennung (Katalog-id oder „eigen-<id>“);
# akkus.vorlage_kennung folgt jeder Änderung von vorlage_id (Auslöser), und beim Öffnen wird vorlage_id
# aus der Kennung wiederhergestellt, falls die Zahlen nicht mehr passen (z. B. nach Import/Wiederherstellen).
# maintain text ids: triggers keep akkus.vorlage_kennung in step with vorlage_id; on open, vorlage_id is
# restored from the text id if the numbers no longer match (e.g. after import/restore).
_AUSLOESER = """
   CREATE TRIGGER IF NOT EXISTS vorlagen_kennung AFTER INSERT ON vorlagen
      WHEN COALESCE(NEW.kennung,'')='' BEGIN
      UPDATE vorlagen SET kennung=CASE WHEN COALESCE(NEW.katalog_id,'')<>'' AND NOT EXISTS(
               SELECT 1 FROM vorlagen x WHERE x.kennung=NEW.katalog_id AND x.id<>NEW.id)
            THEN NEW.katalog_id ELSE 'eigen-'||NEW.id END WHERE id=NEW.id; END;
   CREATE TRIGGER IF NOT EXISTS akkus_kennung_neu AFTER INSERT ON akkus
      WHEN NEW.vorlage_id IS NOT NULL BEGIN
      UPDATE akkus SET vorlage_kennung=COALESCE((SELECT kennung FROM vorlagen WHERE id=NEW.vorlage_id),'')
         WHERE nummer=NEW.nummer; END;
   CREATE TRIGGER IF NOT EXISTS akkus_kennung_aendern AFTER UPDATE OF vorlage_id ON akkus BEGIN
      UPDATE akkus SET vorlage_kennung=COALESCE((SELECT kennung FROM vorlagen WHERE id=NEW.vorlage_id),'')
         WHERE nummer=NEW.nummer; END;
"""
_ABGEGLICHEN = set()


def _db_pfad(c):
   """Dateipfad der Hauptdatenbank einer Verbindung (":memory:" ohne Datei). / main database file of a connection."""
   try:
      return c.execute("PRAGMA database_list").fetchone()[2] or ":memory:"
   except (sqlite3.Error, TypeError):
      _plog.debug("_db_pfad", exc_info=True)
      return ":memory:"


def verweise_abgleichen(c, immer=False, festschreiben=True):
   """Kennungen nachtragen und vorlage_id aus vorlage_kennung wiederherstellen (einmal je Datenbank und Lauf).
   festschreiben=False (Mac-App 0.9.3.1): kein commit – läuft innerhalb der Umbau-Transaktion von schema_anwenden.
   fill in text ids and restore vorlage_id from vorlage_kennung (once per database and run). festschreiben=False:
   no commit – runs inside the upgrade transaction of schema_anwenden."""
   pfad = _db_pfad(c)
   if pfad in _ABGEGLICHEN and not immer and pfad != ":memory:":
      return
   _ABGEGLICHEN.add(pfad)
   c.execute("""UPDATE vorlagen SET kennung=CASE WHEN COALESCE(katalog_id,'')<>'' THEN katalog_id ELSE 'eigen-'||id END
                WHERE COALESCE(kennung,'')=''""")
   # doppelte Kennungen (z. B. zweimal dieselbe Katalog-id) eindeutig machen / make duplicate ids unique
   c.execute("""UPDATE vorlagen SET kennung=kennung||'-'||id WHERE id NOT IN
                (SELECT MIN(id) FROM vorlagen GROUP BY kennung)""")
   c.execute("""UPDATE akkus SET vorlage_kennung=COALESCE((SELECT kennung FROM vorlagen v WHERE v.id=akkus.vorlage_id),'')
                WHERE vorlage_id IS NOT NULL AND COALESCE(vorlage_kennung,'')=''""")
   c.execute("""UPDATE akkus SET vorlage_id=(SELECT id FROM vorlagen v WHERE v.kennung=akkus.vorlage_kennung)
                WHERE COALESCE(vorlage_kennung,'')<>'' AND EXISTS(SELECT 1 FROM vorlagen v
                      WHERE v.kennung=akkus.vorlage_kennung AND v.id IS NOT akkus.vorlage_id)""")
   if festschreiben:
      c.commit()


SPERRE_S = 60          # Mac-App 0.9.3.1: neuer Umbauversuch frühestens nach … Sekunden / next upgrade attempt after
_UMBAU_GEMELDET = set()   # (Pfad, Art) schon gemeldet / already reported
_UMBAU_SPERRE = {}        # Pfad → (Zeitpunkt monotonic, Meldung) nach gescheitertem Umbau / after a failed upgrade
_UMBAU_VERWEIGERT = set() # Pfad: „ohne Sicherung umbauen?“ mit Nein beantwortet / answered No
_RUECKFRAGE_OFFEN = set() # Pfad: Rückfrage wird gerade gezeigt / question is being shown


def _einmal_melden(pfad, art, titel, text):
   """Mitteilung je Datenbank und Art nur einmal je Programmlauf. / notification once per database and kind per run."""
   if (pfad, art) not in _UMBAU_GEMELDET:
      _UMBAU_GEMELDET.add((pfad, art))
      _fehler_melden(titel, text)


def _umbau_rueckfrage(pfad, fehlt):
   """Mac-App 0.9.3.1: „Ohne Sicherung umbauen?“ – nur in der Mac-/Windows-App mit echtem Qt im Hauptthread.
   True = umbauen, False = nicht, None = keine Rückfrage möglich (Pi-Dienst, ohne Qt, Nebenfaden, Testlauf) → der
   Aufrufer verfährt wie der Dienst (transaktionsgeschützt umbauen und melden). In Tests ersetzbar.
   0.9.3.1: "Upgrade without a backup?" – only in the Mac/Windows app with real Qt in the main thread. True = upgrade,
   False = don't, None = no question possible (Pi service, no Qt, worker thread, test run) → act like the service."""
   import threading
   if plattform.testlauf() or os.environ.get("AKKUWERKZEUG_OHNE_QT") == "1":
      return None
   if threading.current_thread() is not threading.main_thread():
      return None
   try:
      from PySide6 import QtWidgets as W
   except ImportError:
      return None
   if W.QApplication.instance() is None:
      return None
   ja, nein = W.QMessageBox.StandardButton.Yes, W.QMessageBox.StandardButton.No
   antwort = W.QMessageBox.question(None, _TX.t("aufr0931.umbau_frage_titel"),
                                    _TX.t("aufr0931.umbau_frage", pfad=pfad), ja | nein, nein)
   return antwort == ja


def _sperre_pruefen(pfad):
   """Mac-App 0.9.3.1: UmbauGesperrt, solange die Datenbank in diesem Lauf nicht benutzt werden darf (Nein auf die
   Rückfrage), die Rückfrage noch offen ist oder ein Umbau vor weniger als SPERRE_S Sekunden scheiterte.
   0.9.3.1: UmbauGesperrt while the database must not be used in this run (No), the question is still open or an
   upgrade failed less than SPERRE_S seconds ago."""
   import time as _time
   if pfad in _UMBAU_VERWEIGERT:
      raise UmbauGesperrt(_TX.t("aufr0931.umbau_verweigert", pfad=pfad))
   if pfad in _RUECKFRAGE_OFFEN:
      raise UmbauGesperrt(_TX.t("aufr0931.umbau_rueckfrage_offen"))
   gesperrt = _UMBAU_SPERRE.get(pfad)
   if gesperrt is not None and _time.monotonic() - gesperrt[0] < SPERRE_S:
      raise UmbauGesperrt(gesperrt[1])


def _migration_pruefen():
   """Einmal je Programmlauf: würde db() das Schema einer vorhandenen Datenbank ändern,
   vorher eine Sicherung anlegen (sicherung.vor_migration).
   DE: Mac-App 0.9.3.1: Gelingt sie an keinem Ort, fragt die Mac-/Windows-App (Hauptthread) „Ohne Sicherung
       umbauen?“ – Nein: Datenbank in diesem Lauf nicht benutzt (UmbauGesperrt). Ohne Rückfrage (Pi-Dienst, ohne Qt,
       Nebenfaden, Test) wird transaktionsgeschützt umgebaut, deutlich protokolliert und gemeldet.
   once per run: if db() would change the schema of an existing database, make a backup first.
   EN: 0.9.3.1: if that fails everywhere, the Mac/Windows app (main thread) asks "Upgrade without a backup?" – No:
       database not used in this run. Without a question (Pi service, no Qt, worker thread, test) the upgrade runs
       protected by the transaction and is logged and reported clearly."""
   pfad = DBPFAD
   _GEPRUEFT.add(pfad)
   if not os.path.exists(pfad) or os.path.getsize(pfad) == 0:
      return
   try:
      c = sqlite3.connect(pfad, timeout=10)
      try:
         fehlt = schema_fehlt(c)
      finally:
         c.close()
   except (sqlite3.Error, OSError):
      _plog.exception("Schemaprüfung %s nicht möglich / schema check not possible", pfad)
      return
   if not fehlt:
      return
   try:
      from . import sicherung
      gesichert = sicherung.vor_migration(fehlt)
   except Exception:             # noqa: BLE001 – jeder Fehler heißt „nicht gesichert“ / any error means "not saved"
      _plog.exception("Sicherung vor Datenbankumbau fehlgeschlagen / backup before database upgrade failed")
      gesichert = None
   if gesichert:
      return
   _RUECKFRAGE_OFFEN.add(pfad)
   try:
      antwort = _umbau_rueckfrage(pfad, fehlt)
   except Exception:             # noqa: BLE001 – Rückfrage kaputt → wie Dienst / question broken → like the service
      _plog.exception("Rückfrage „ohne Sicherung umbauen“ / question failed")
      antwort = None
   finally:
      _RUECKFRAGE_OFFEN.discard(pfad)
   if antwort is False:
      _UMBAU_VERWEIGERT.add(pfad)
      _plog.error("Datenbankumbau ohne Sicherung abgelehnt, Datenbank in diesem Lauf nicht benutzt (%s): %s / "
                  "upgrade without backup declined, database not used in this run", ", ".join(fehlt), pfad)
      _einmal_melden(pfad, "verweigert", _TX.t("aufr0931.umbau_titel"), _TX.t("aufr0931.umbau_verweigert", pfad=pfad))
      raise UmbauGesperrt(_TX.t("aufr0931.umbau_verweigert", pfad=pfad))
   if antwort is None:
      _plog.error("KEINE Sicherung vor dem Datenbankumbau möglich – Umbau läuft transaktionsgeschützt ohne Sicherung "
                  "(%s): %s / NO backup possible before the upgrade – upgrading without backup, protected by the "
                  "transaction", ", ".join(fehlt), pfad)
      _einmal_melden(pfad, "ohne_sicherung", _TX.t("aufr0931.umbau_ohne_sicherung_titel"),
                     _TX.t("aufr0931.umbau_ohne_sicherung", pfad=pfad))
   else:
      _plog.warning("Datenbankumbau ohne Sicherung bestätigt (%s): %s / upgrade without backup confirmed",
                    ", ".join(fehlt), pfad)


def _umbau_tun(e):
   """Mac-App 0.9.3.1: Katalogschlüssel „was ist zu tun“ zum Grund eines gescheiterten Umbaus. / key "what to do"."""
   name = getattr(e, "sqlite_errorname", "") or ""
   text = str(e).lower()
   if name == "SQLITE_FULL" or "full" in text or "no space" in text:
      return "aufr0931.umbau_tun_voll"
   if name in ("SQLITE_BUSY", "SQLITE_LOCKED") or "locked" in text or "busy" in text:
      return "aufr0931.umbau_tun_belegt"
   if name == "SQLITE_READONLY" or "readonly" in text or "read-only" in text:
      return "aufr0931.umbau_tun_schreibschutz"
   return "aufr0931.umbau_tun_sonst"


def _umbau_gescheitert(pfad, fehlt, e):
   """Mac-App 0.9.3.1: Umbau scheiterte (schon zurückgenommen): sperren bis zum nächsten Versuch nach SPERRE_S,
   protokollieren, je Grund einmal melden und UmbauGesperrt werfen.
   0.9.3.1: the upgrade failed (already rolled back): block until the next attempt, log, report once per reason, raise."""
   import time as _time
   tun = _umbau_tun(e)
   text = _TX.t("aufr0931.umbau_gescheitert", pfad=pfad, grund=str(e) or type(e).__name__, tun=_TX.t(tun))
   _UMBAU_SPERRE[pfad] = (_time.monotonic(), text)
   _plog.error("Datenbankumbau gescheitert und zurückgenommen (%s): %s – %s / database upgrade failed and rolled back",
               ", ".join(fehlt), pfad, e)
   _einmal_melden(pfad, tun, _TX.t("aufr0931.umbau_gescheitert_titel"), text)
   raise UmbauGesperrt(text) from e


def _fehler_melden(titel, text):
   """Mac-App 0.9.3.1: Fehlermitteilung über kachel.mitteilung (Programmsprache); im Dienst ohne Qt nur ins Protokoll.
   Wirft nie. / 0.9.3.1: error notification via kachel.mitteilung (program language); in the service without Qt only
   to the log. Never raises."""
   try:
      from .kachel import mitteilung
   except ImportError:
      _plog.warning("%s: %s", titel, text)
      return
   try:
      mitteilung(titel, text, "fehler")
   except Exception:             # noqa: BLE001 – Meldung darf nie stören / notification must never disturb
      _plog.exception("Mitteilung / notification: %s", titel)


def db():
   """Öffnet die Akku-Datenbank (SQLite, Zeilen als sqlite3.Row); Schema wird einmal je Datei und Lauf geprüft.
   DE: Mac-App 0.9.3.1: Der Umbau läuft in einer Transaktion (schema_anwenden). Scheitert er, ist er zurückgenommen;
       dann UmbauGesperrt mit Grund und Rat, neuer Versuch frühestens nach SPERRE_S Sekunden.
   opens the battery database (SQLite, rows as sqlite3.Row); the schema is checked once per file and run.
   EN: 0.9.3.1: the upgrade runs in one transaction. If it fails it is rolled back; then UmbauGesperrt with reason
       and advice, next attempt after SPERRE_S seconds at the earliest."""
   pfad = DBPFAD
   os.makedirs(os.path.dirname(pfad), exist_ok=True)
   _sperre_pruefen(pfad)
   if pfad not in _GEPRUEFT:
      _migration_pruefen()
   # Mac-App 0.4.0: Schema nur einmal je Datenbankdatei und Programmlauf anwenden (vorher bei jedem Zugriff ein
   # executescript – bei vielen Kanälen spürbar). Schlüssel mit Inode: eine ersetzte/neue Datei wird erneut geprüft.
   # apply the schema once per database file and run; key includes the inode so a replaced file is checked again.
   try:
      st = os.stat(pfad)
      schluessel = (pfad, st.st_ino, st.st_dev)
   except OSError:
      schluessel = None
   c = sqlite3.connect(pfad, timeout=10)
   c.row_factory = sqlite3.Row
   if os.environ.get("AKKUWERKZEUG_DB_NETZLAUFWERK") == "1":
      # Mac-App 0.9.3.1: Pi-Dienst direkt auf SMB/NFS (Wrapper setzt die Variable) – WAL braucht gemeinsamen
      # Speicher und verträgt kein Netzlaufwerk, daher ausdrücklich DELETE (vor jedem Schemazugriff).
      # 0.9.3.1: Pi service directly on SMB/NFS (the wrapper sets the variable) – WAL needs shared memory and does
      # not work on network drives, so explicitly DELETE (before any schema access).
      try:
         c.execute("PRAGMA journal_mode=DELETE")
      except sqlite3.Error as e:
         _plog.warning("journal_mode=DELETE: %s", e)
   if schluessel is None or schluessel not in _SCHEMA_OK:
      fehlt = []
      try:
         fehlt = schema_fehlt(c)
         schema_anwenden(c)
      except sqlite3.Error as e:
         c.close()
         if fehlt:
            _umbau_gescheitert(pfad, fehlt, e)
         raise
      except BaseException:
         c.close()
         raise
      _UMBAU_SPERRE.pop(pfad, None)
      try:
         st = os.stat(pfad)
         _SCHEMA_OK.add((pfad, st.st_ino, st.st_dev))
      except OSError:
         pass
   return c


def _spalten(c, tabelle, spalten):
   """Ergänzt fehlende Spalten einer Tabelle (ALTER TABLE, nie löschen). / adds missing columns to a table (ALTER TABLE, never drops)."""
   da = {r[1] for r in c.execute("PRAGMA table_info(%s)" % tabelle)}
   for name, art in spalten.items():
      if name not in da:
         c.execute("ALTER TABLE %s ADD COLUMN %s %s" % (tabelle, name, art))


def akkus_ordner():
   """Ordner der dauerhaften Meßdatei-Kopien: <Arbeitsverzeichnis>/Akkus.
   folder of the permanent measurement file copies: <working dir>/Akkus."""
   try:
      w = ALCCONFIG.get("pyalc7t", "workdir", os.path.expanduser("~"))
   except _AlcConfigError:
      w = os.path.expanduser("~")
   return os.path.join(w or os.path.expanduser("~"), "Akkus")


def ereignis(nummer, kanal, art, text, geraet=None):
   """Eintrag ins Logbuch eines Akkus. art: start, aufzeichnung, info, warnung, ende, notiz.
   kanal = lokale Kanalnummer (1..4) des Geräts geraet (1-basiert). Ohne geraet darf kanal auch der
   Kanalschlüssel sein (>= 10: Gerät = kanal//10, Kanal = kanal%10); gespeichert wird stets lokal + Gerät.
   Log entry of a battery; kanal = local channel of device geraet. Without geraet, kanal may be the channel
   key (>= 10: device = kanal//10, channel = kanal%10); always stored as local channel + device."""
   if not nummer:
      return
   if geraet is None:
      geraet = 1
      try:
         if kanal is not None and int(kanal) >= 10:
            geraet, kanal = int(kanal) // 10, int(kanal) % 10
      except (TypeError, ValueError):
         pass
   try:
      with db() as c:
         c.execute("INSERT INTO logbuch(nummer,zeit,kanal,art,text,geraet) VALUES(?,?,?,?,?,?)",
                   (nummer, datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), kanal, art, text,
                    int(geraet or 1)))
   except Exception:              # noqa: BLE001 – Logbuch darf den Aufrufer nie stören / never disturb the caller
      _plog.exception("Logbucheintrag Akku %s verloren / log entry lost: %s", nummer, text)


def geraet_von(kanal):
   """Gerätenummer eines Kanal-Objekts (1, wenn unbekannt). / Device number of a channel object."""
   try:
      return int(getattr(getattr(kanal, "alc7t", None), "nr", 1) or 1)
   except (TypeError, ValueError, AttributeError):
      return 1


def kanal_text(kanal, geraet=1):
   """Anzeige „2“ bzw. „2 (Gerät 3)“ für Listen. / Display text for lists."""
   if kanal is None or kanal == "":
      return ""
   try:
      g = int(geraet or 1)
   except (TypeError, ValueError):
      g = 1
   return str(kanal) if g <= 1 else _T.t("c_akkudb.geraet_klammer", "de") % (kanal, g)


def vorlagen():
   with db() as c:
      return c.execute("SELECT * FROM vorlagen ORDER BY name").fetchall()


def akku(nummer):
   """Ein Akku mit den Daten seiner Vorlage (Akkutyp) oder None. / one battery with the data of its template, or None."""
   with db() as c:
      return c.execute("""SELECT a.*, v.name AS vname, v.akkutyp, v.zellen, v.cnenn, v.ilad, v.ientl,
                                 v.hersteller, v.typbez, v.bauform, v.chemie, v.profil, v.lsd,
                                 v.intervalle AS vintervalle, v.katalog_id, v.kennung AS vkennung,
                                 v.flachkopf AS vflachkopf
                          FROM akkus a LEFT JOIN vorlagen v ON v.id=a.vorlage_id
                          WHERE a.nummer=?""", (nummer,)).fetchone()


def _schluessel(nr):
   """Vergleichsform einer Akkunummer: '0815', ' 815 ' und '815' gelten als gleich; Groß/klein egal.
   comparison form of a battery number: '0815', ' 815 ' and '815' are equal; case is ignored."""
   nr = (nr or "").strip()
   return str(int(nr)) if nr.isdigit() else nr.lower()


def nummer_belegt(nr, ausser=None):
   """Liefert die schon vorhandene Nummer, die nr gleicht (auch ausgemusterte), sonst None.
   returns the existing number equal to nr (also retired ones), else None."""
   k = _schluessel(nr)
   with db() as c:
      for (n,) in c.execute("SELECT nummer FROM akkus"):
         if _schluessel(n) == k and n != ausser:
            return n
   return None


def naechste_freie():
   """Die niedrigste freie Akkunummer ab 1 (ausgemusterte bleiben belegt).
   lowest free battery number from 1 (retired ones stay taken)."""
   with db() as c:
      belegt = {int(n.strip()) for (n,) in c.execute("SELECT nummer FROM akkus") if n.strip().isdigit()}
   i = 1
   while i in belegt:
      i += 1
   return str(i)


def letzter_vorgang(nummer):
   """Der jüngste Vorgang (Lade-/Entladelauf) eines Akkus oder None. / the latest run (charge/discharge) of a battery, or None."""
   with db() as c:
      return c.execute("SELECT * FROM vorgaenge WHERE nummer=? ORDER BY id DESC LIMIT 1",
                       (nummer,)).fetchone()


def archivname_frei(ordner, name):
   """DE: Mac-App 0.9.3.1 (dritter Windows-Test): freier Dateiname im Archivordner – „stamm.amw“, sonst „stamm (2).amw“,
   „stamm (3).amw“ …; nie eine vorhandene Messung überschreiben (vorher nur minutengenau, copy2 überschrieb still).
   Der Name wird exklusiv angelegt (kein Wettlauf zwischen zwei Kanälen).
   EN: 0.9.3.1 (third Windows test): free file name in the archive folder – "stamm.amw", else "stamm (2).amw", …;
   never overwrite an existing measurement (before: minute precision only, copy2 silently overwrote). The name is
   created exclusively (no race between two channels)."""
   stamm, endung = os.path.splitext(name)
   n = 1
   while True:
      pfad = os.path.join(ordner, stamm + ("" if n == 1 else " (%d)" % n) + endung)
      try:
         fd = os.open(pfad, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
      except FileExistsError:
         n += 1
         continue
      os.close(fd)
      return pfad


def vorgang_speichern(kanal, ergebnis):
   """Wird beim Schließen der Messdatei eines Kanals aufgerufen (im Mess-Thread).
   called when the measurement file of a channel is closed (in the measuring thread); stores the run."""
   nummer = getattr(kanal, "akku_nr", "")
   if not nummer:
      return
   jetzt = datetime.datetime.now()
   start = kanal.TStart.strftime("%Y-%m-%d %H:%M") if kanal.TStart else ""
   geraet = geraet_von(kanal)
   # Messdatei sichern: die Kanaldateien werden beim nächsten Lauf umbenannt
   ziel = ""
   quelle = ""
   try:
      # DE: Mac-App 0.9.3.1 (dritter Windows-Test): ohne eigene Meßdatei dieses Laufs (Datei ließ sich nie öffnen) nicht
      #     die ältere Kanaldatei eines anderen Laufs archivieren. EN: 0.9.3.1 (third Windows test): without this run's
      #     own file (it could never be opened) do not archive the older channel file of another run.
      if not getattr(kanal, "_datei_eigen", True):
         raise FileNotFoundError(kanal.logfilename)
      quelle = os.path.join(os.getcwd(), kanal.logfilename)
      ordner = os.path.join(os.getcwd(), "Akkus", plattform.dateiname_teil(nummer))
      os.makedirs(ordner, exist_ok=True)
      ziel = archivname_frei(ordner, _T.kennung("%s %s Kanal %d%s.amw") % (
         jetzt.strftime("%Y-%m-%d %H-%M-%S"), PROGNAME.get(kanal.Progr, "?").replace("/", "-"), kanal.kanalnummer,
         (_T.kennung(" Gerät %d") % geraet) if geraet > 1 else ""))
      shutil.copy2(quelle, ziel)
   except (OSError, ValueError, TypeError, AttributeError):
      # Mac-App 0.9.3.1: nicht mehr still – ohne Kopie bleibt die Kanaldatei Quelle / no longer silent
      _plog.exception("Meßdatei Akku %s nicht kopiert / measurement file not copied: %s", nummer, quelle)
      # Mac-App 0.9.3.1: leeren Platzhalter (archivname_frei) wieder entfernen / remove the empty placeholder again
      try:
         if ziel and os.path.isfile(ziel) and os.path.getsize(ziel) == 0:
            os.remove(ziel)
      except OSError:
         pass
      ziel = ""
   # Energie und Temperatur aus der Meßdatei / energy and temperature from the measurement file
   en = _energie_aus(ziel or quelle)
   # Mac-App 0.9.2: Umax/Umin/Delta-Peak ohne Leerlauf-/Abklemmspitzen (Vorgang 12: 17,9 V / 16,4 V gespeichert)
   # 0.9.2: Umax/Umin/delta peak without no-load/disconnect spikes (process 12 stored 17.9 V / 16.4 V)
   umax, umin, dp = kennwerte_bereinigt(ziel or quelle, kanal.UMax, None if kanal.UMin == UMIN_INIT else kanal.UMin,
                                        kanal.DP)
   zeile = (nummer, kanal.kanalnummer, PROGNAME.get(kanal.Progr, "?"), start,
            jetzt.strftime("%Y-%m-%d %H:%M"), round(kanal.CLad, 3), round(getattr(kanal, "letzte_entnahme", None) or kanal.CEntl, 3),
            umax, umin, dp, ergebnis, ziel, geraet, en[0], en[1], en[2])
   vorgang_eintragen(zeile)
   # Mac-App 0.9.3.1: Logbuch deutsch gespeichert (%-Vorlagen aus dem Katalog, Rückwärtssuche) / log stored in German
   teile = [_T.t("vm093e.beendet", "de") % (PROGNAME.get(kanal.Progr, "?"), ergebnis)]
   entn = getattr(kanal, "letzte_entnahme", None)
   if entn:
      kap = ("%.3f" % entn).replace(".", ",")
      if kanal.CNenn:
         t = _T.t("vm093e.gem_kap_proz", "de") % (kap, round(100 * entn / kanal.CNenn))
      else:
         t = _T.t("vm093e.gem_kap", "de") % kap
      teile.append(t)
      if kanal.CLad > 0.05:
         teile.append(_T.t("vm093e.ladefaktor", "de") % ("%.2f" % (kanal.CLad / entn)).replace(".", ","))
   elif kanal.CLad > 0:
      teile.append(_T.t("vm093e.eingeladen", "de") % ("%.3f" % kanal.CLad).replace(".", ","))
   if start:
      try:
         sek = int((jetzt - kanal.TStart).total_seconds())
         teile.append(_T.t("vm093e.gesamtdauer", "de") % ("%d:%02d" % (sek // 3600, sek % 3600 // 60)))
      except Exception:
         pass
   ereignis(nummer, kanal.kanalnummer, "warnung" if ergebnis.startswith("Abbruch") else "ende", " · ".join(teile),
            geraet)
   kanal.akku_nr = ""
   _cache.pop(nummer, None)


# DE: Mac-App 0.9.3.1: Der Vorgang geht nicht mehr still verloren. Scheitert der Eintrag (z. B. Datenbank gesperrt),
#     wird einmal nach kurzer Pause wiederholt; scheitert auch das, landet die Zeile in VORGANG_NACHTRAG (JSON-Zeilen
#     neben der Datenbank), der Fehler steht im Protokoll und eine Mitteilung erscheint. Beim nächsten gelungenen
#     Eintrag werden vorgemerkte Zeilen nachgetragen.
# EN: 0.9.3.1: the run is no longer lost silently. If the insert fails (e.g. database locked) it is retried once
#     after a short pause; if that fails too, the row goes to VORGANG_NACHTRAG (JSON lines next to the database), the
#     error is logged and a notification appears. On the next successful insert queued rows are added.
_VORGANG_SQL = """INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,
                      umax,umin,deltapeak,ergebnis,messdatei,geraet,energie_wh,energie_entl_wh,temp_max)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"""


def vorgang_nachtrag_pfad():
   """Datei der vorgemerkten, noch nicht eingetragenen Vorgänge. / file of queued runs not yet stored."""
   return os.path.join(os.path.dirname(DBPFAD), "vorgaenge_nachtrag.jsonl")


def vorgang_eintragen(zeile, pause=0.5):
   """Vorgangszeile eintragen (siehe oben); True, wenn sie in der Datenbank steht.
   stores a run row (see above); True if it is in the database."""
   import time as _time
   fehler = None
   for versuch in (1, 2):
      try:
         with db() as c:
            c.execute(_VORGANG_SQL, zeile)
         fehler = None
         break
      except Exception as e:     # noqa: BLE001 – jede Fehlerart sichern statt verlieren / keep instead of losing
         fehler = e
         if versuch == 1:
            _plog.warning("Vorgang Akku %s: Eintrag mißlungen, neuer Versuch / insert failed, retrying: %s",
                          zeile[0], e)
            _time.sleep(pause)
   if fehler is None:
      vorgaenge_nachtragen()
      return True
   _plog.error("Vorgang Akku %s nicht in der Datenbank – vorgemerkt in %s / run not stored – queued",
               zeile[0], vorgang_nachtrag_pfad(), exc_info=fehler)
   try:
      with open(vorgang_nachtrag_pfad(), "a", encoding="utf-8") as f:
         f.write(json.dumps(list(zeile), ensure_ascii=False) + "\n")
   except OSError:
      _plog.exception("Vorgang Akku %s auch nicht vorgemerkt / run not queued either: %r", zeile[0], zeile)
   _fehler_melden(_TX.t("aufr0931.vorgang_titel"), _TX.t("aufr0931.vorgang_nicht_gespeichert", nummer=zeile[0]))
   return False


def vorgaenge_nachtragen():
   """Vorgemerkte Vorgänge eintragen; Liefert die Zahl der nachgetragenen. Was wieder scheitert, bleibt vorgemerkt.
   stores queued runs; returns how many were added. Rows failing again stay queued."""
   pfad = vorgang_nachtrag_pfad()
   if not os.path.exists(pfad):
      return 0
   try:
      with open(pfad, encoding="utf-8") as f:
         zeilen = [z for z in f.read().splitlines() if z.strip()]
   except OSError:
      _plog.exception("Vorgangs-Nachtrag nicht lesbar / run queue not readable: %s", pfad)
      return 0
   rest, n = [], 0
   for z in zeilen:
      try:
         werte = json.loads(z)
         with db() as c:
            c.execute(_VORGANG_SQL, tuple(werte))
         n += 1
      except Exception:          # noqa: BLE001 – Zeile bleibt vorgemerkt / row stays queued
         _plog.exception("Vorgang aus Nachtrag nicht eingetragen / queued run not stored: %s", z[:200])
         rest.append(z)
   try:
      if rest:
         tmp = pfad + ".tmp"
         with open(tmp, "w", encoding="utf-8") as f:
            f.write("\n".join(rest) + "\n")
         os.replace(tmp, pfad)
      else:
         os.remove(pfad)
   except OSError:
      _plog.exception("Vorgangs-Nachtrag nicht aktualisiert / run queue not updated: %s", pfad)
   if n:
      _plog.info("%d vorgemerkte Vorgänge nachgetragen / queued runs stored", n)
   return n


def kennwerte_bereinigt(pfad, umax, umin, dp):
   """Mac-App 0.9.2: (umax, umin, deltapeak) gerundet und ohne Leerlauf-/Abklemmspitzen. Umax/Umin aus den
   Lastpunkten der Meßdatei (kurvenachse.kennwerte_datei, ohne Spitzen über der Achsgrenze), sonst die übergebenen
   Werte; Delta-Peak höchstens Umax − Umin (eine Spitze kann ihn sonst auf Volt aufblähen).
   0.9.2: (umax, umin, delta peak) rounded and without no-load/disconnect spikes: Umax/Umin from the load points of
   the file, else the given values; delta peak at most Umax − Umin."""
   kw = None
   try:
      from . import kurvenachse as KA
      kw = KA.kennwerte_datei(pfad) if pfad else None
   except Exception:
      _plog.debug("kennwerte_bereinigt: Kennwerte-Berechnung fällt auf Rohwerte zurück", exc_info=True)
      kw = None
   if kw and kw.get("n_last"):
      umax, umin = kw["umax"], kw["umin"]
   if dp is not None and umax is not None and umin is not None:
      dp = min(dp, max(0.0, umax - umin))
   r = lambda x: None if x is None else round(float(x), 3)
   return r(umax), r(umin), r(dp)


def _energie_aus(pfad):
   """(Ladeenergie Wh, Entladeenergie Wh, höchste Akkutemperatur) aus einer .amw; bei Fehler (None, None, None).
   (charge Wh, discharge Wh, max. battery temperature) from an .amw; (None, None, None) on error."""
   try:
      from . import energie
      e = energie.aus_amw(pfad) if pfad else None
      if e:
         return e["lade_wh"], e["entl_wh"], e["temp_max"]
   except Exception:
      _plog.debug("_energie_aus: Energiewerte fehlen dann ohne Hinweis", exc_info=True)
   return None, None, None


def gemessene_kapazitaet(nummer):
   """Zuletzt vollständig gemessene Entladekapazität (Ah, Datum) oder (None, None).
   last fully measured discharge capacity (Ah, date) or (None, None)."""
   with db() as c:
      r = c.execute("""SELECT entladen, ende FROM vorgaenge WHERE nummer=? AND entladen >= 0.05
                       AND COALESCE(ergebnis,'') NOT LIKE 'Abbruch%' AND COALESCE(ergebnis,'') NOT LIKE 'von Hand%'
                       AND programm IN ('Entladen','Entladen/Laden','Test','Zyklisch')
                       AND COALESCE(aus_voll,1)=1
                       ORDER BY id DESC LIMIT 1""", (nummer,)).fetchone()
   return (r["entladen"], r["ende"]) if r else (None, None)


# --------------------------------------------------------------------------- Zuordnen
import re as _re
import glob as _glob


def messdatei_lesen(pfad):
   """Kopf, Schluß und Kennwerte einer .amw-Meßdatei.
   header, end and key values of an .amw measurement file."""
   d = dict(pfad=pfad, start=None, kanal=None, programm="?", zellen=None, cnenn=None,
            dauer=0, geladen=None, entladen=None, umax=0.0, umin=None, dp=None, ergebnis=_T.t("c_akkudb.unvollstaendig", "de"), n=0,
            geraet=1, geraet_name="")
   try:
      with open(pfad, encoding="utf-8", errors="replace") as f:
         zeilen = f.read().splitlines()
   except Exception:
      return None
   for z in zeilen:
      if z.startswith("#"):
         m = _re.search(r"angelegt (\d\d-\d\d-\d{4}) (\d\d:\d\d:\d\d)", z)
         if m:
            d["start"] = datetime.datetime.strptime(m.group(1) + " " + m.group(2), "%d-%m-%Y %H:%M:%S")
         m = _re.search(r"Kanal:\s+(\d+)\s+Programm:\s+(.+)$", z)
         if m:
            d["kanal"] = int(m.group(1)); d["programm"] = m.group(2).strip()
         # Mehrgeräte: „# Gerät: <nr> <name>“ / multi-device header line
         m = _re.match(r"#\s*Ger\S*t:\s+(\d+)\s*(.*)$", z)
         if m:
            d["geraet"] = int(m.group(1)); d["geraet_name"] = m.group(2).strip()
         m = _re.search(r"Zellenzahl:\s+(\d+)", z)
         if m: d["zellen"] = int(m.group(1))
         m = _re.search(r"Nennkapazit\S*:\s+([\d.]+)", z)
         if m: d["cnenn"] = float(m.group(1))
         m = _re.search(r"entladene Kapazit\S*\s+([\d.]+)", z)
         if m: d["entladen"] = max(d["entladen"] or 0, float(m.group(1)))
         m = _re.search(r"Zuletzt geladen:\s+([\d.]+)", z)
         if m: d["geladen"] = float(m.group(1))
         m = _re.search(r"Zuletzt entladen:\s+([\d.]+)", z)
         if m: d["entladen"] = max(d["entladen"] or 0, float(m.group(1)))
         m = _re.search(r"Delta-Peak Spannung:\s+([\d.]+)", z)
         if m: d["dp"] = float(m.group(1))
         if "Programmende" in z and d["ergebnis"] == _T.t("c_akkudb.unvollstaendig", "de"):
            d["ergebnis"] = "beendet"
         if "Abbruch" in z:
            d["ergebnis"] = _T.t("c_akkudb.abbruch", "de") % z.split("Abbruch:", 1)[-1].strip()[:60]
         continue
      t = z.split()
      if len(t) >= 3:
         try:
            sek, u = int(t[0]), float(t[1])
         except ValueError:
            continue
         d["dauer"] = sek; d["n"] += 1
         d["umax"] = max(d["umax"], u)
         d["umin"] = u if d["umin"] is None else min(d["umin"], u)
   # Kopfzeile des Geräts: „Entl./Laden“ → „Entladen/Laden“; „Entladen“ bleibt „Entladen“
   # device header: "Entl./Laden" → "Entladen/Laden"; "Entladen" stays "Entladen"
   if d["programm"].startswith("Entl.") or d["programm"].replace(" ", "") == "Entladen/Laden":
      d["programm"] = "Entladen/Laden"
   return d


_RE_MESSDATEI = _re.compile(r"^[01]_kanal(\d+)\.amw$")


def messdateien(ordner=None):
   """Meßdateien im Arbeitsordner (0_kanalN und 1_kanalN), neueste zuerst. N ist der Kanalschlüssel:
   Gerät 1 = Kanalnummer, Gerät n>1 = 10*n+Kanal (z. B. 0_kanal21.amw). Liefert je Datei zusätzlich
   schluessel, geraet und kanal (lokal).
   Measurement files in the working folder, newest first. N is the channel key (device 1: channel,
   device n>1: 10*n+channel); adds schluessel, geraet and local kanal."""
   liste = []
   ordner = ordner or os.getcwd()
   try:
      namen = os.listdir(ordner)
   except OSError:
      namen = []
   for name in namen:
      m = _RE_MESSDATEI.match(name)
      if not m:
         continue
      d = messdatei_lesen(os.path.join(ordner, name))
      if not (d and d["start"] and d["n"] > 0):
         continue
      schl = int(m.group(1))
      g, k = (1, schl) if schl < 10 else (schl // 10, schl % 10)
      if d["geraet"] <= 1:
         d["geraet"] = g
      if not d["kanal"]:
         d["kanal"] = k
      d["schluessel"] = schl
      liste.append(d)
   liste.sort(key=lambda d: d["start"], reverse=True)
   return liste


def zugeordnet_an(d):
   """Akkunummer, falls diese Messung schon als Vorgang gespeichert ist (Startzeit ±2 min).
   battery number if this measurement is already stored as a run (start time ±2 min)."""
   if not d["start"]:
      return None
   von = (d["start"] - datetime.timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M")
   bis = (d["start"] + datetime.timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M")
   with db() as c:
      r = c.execute("""SELECT nummer FROM vorgaenge WHERE kanal=? AND COALESCE(geraet,1)=?
                       AND start BETWEEN ? AND ? LIMIT 1""",
                    (d["kanal"], d.get("geraet", 1) or 1, von, bis)).fetchone()
   return r["nummer"] if r else None


def messung_zuordnen(d, nummer):
   """Eine fertige Meßdatei nachträglich als Vorgang beim Akku speichern.
   stores a finished measurement file afterwards as a run of the battery."""
   ende = d["start"] + datetime.timedelta(seconds=d["dauer"])
   # Mac-App 0.9.2: Ordner aus der Einstellung (akkus_ordner) statt vom aktuellen Arbeitsverzeichnis abhängig
   # Mac app 0.9.2: folder from the setting (akkus_ordner) instead of depending on the current working directory
   ordner = os.path.join(akkus_ordner(), plattform.dateiname_teil(nummer))
   os.makedirs(ordner, exist_ok=True)
   geraet = d.get("geraet", 1) or 1
   # Mac-App 0.9.3.1 (dritter Windows-Test): nie eine vorhandene Messung überschreiben / never overwrite a measurement
   ziel = archivname_frei(ordner, _T.kennung("%s %s Kanal %d%s.amw") % (d["start"].strftime("%Y-%m-%d %H-%M"),
                                                        d["programm"].replace("/", "-"), d["kanal"],
                                                        (_T.kennung(" Gerät %d") % geraet) if geraet > 1 else ""))
   try:
      shutil.copy2(d["pfad"], ziel)
   except BaseException:
      try:
         os.remove(ziel)
      except OSError:
         pass
      raise
   ergebnis = _T.t("vm093e.nachtraeglich_erg", "de") % d["ergebnis"]
   en = _energie_aus(ziel)
   # Mac-App 0.9.2: Kennwerte ohne Leerlaufspitzen / key values without no-load spikes
   d["umax"], d["umin"], d["dp"] = kennwerte_bereinigt(ziel, d.get("umax"), d.get("umin"), d.get("dp"))
   with db() as c:
      c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,
                   umax,umin,deltapeak,ergebnis,messdatei,geraet,energie_wh,energie_entl_wh,temp_max)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (nummer, d["kanal"], d["programm"], d["start"].strftime("%Y-%m-%d %H:%M"),
                 ende.strftime("%Y-%m-%d %H:%M"), d["geladen"], d["entladen"], d["umax"], d["umin"], d["dp"],
                 ergebnis, ziel, geraet, en[0], en[1], en[2]))
   teile = [_T.t("vm093e.nachtraeglich", "de") % (d["start"].strftime("%d.%m.%Y %H:%M"),
                                                  kanal_text(d["kanal"], geraet), d["programm"])]
   if d["entladen"]:
      kap = ("%.3f" % d["entladen"]).replace(".", ",")
      if d["cnenn"]:
         t = _T.t("vm093e.entnommen_proz", "de") % (kap, round(100 * d["entladen"] / d["cnenn"]))
      else:
         t = _T.t("vm093e.entnommen", "de") % kap
      teile.append(t)
   if d["geladen"]:
      teile.append(_T.t("vm093e.eingeladen", "de") % ("%.3f" % d["geladen"]).replace(".", ","))
   teile.append(_T.t("vm093e.dauer_h", "de") % ("%d:%02d" % (d["dauer"] // 3600, d["dauer"] % 3600 // 60)))
   ereignis(nummer, d["kanal"], "ende", " · ".join(teile), geraet)
   _cache.clear()


def _spalten_en(tabelle, spalten):
   """Mac-App 0.9.0: reine Anzeigespalten bei englischer Oberfläche übersetzen (item.text() bleibt deutsch).
   display-only columns are translated in the English UI (item.text() stays German)."""
   try:
      from . import qt_sprache
      qt_sprache.spalten_uebersetzen(tabelle, spalten)
   except Exception:
      _plog.debug("_spalten_en: reine Anzeigeübersetzung", exc_info=True)


class MessungZuordnen(QtWidgets.QDialog):
   """Liste der Meßdateien; die gewählte wird dem Akku zugeordnet.
   list of measurement files; the chosen one is assigned to the battery."""

   def __init__(self, parent, nummer, laufend=()):
      """Liest die Meßdateien ein (laufende ausgenommen) und baut die Tabelle. / reads the measurement files (except running ones) and builds the table."""
      super().__init__(parent)
      self.nummer = nummer
      self.setWindowTitle(_T.t("c_akkudb.zuordnen_titel", nr=nummer))
      self.resize(900, 360)
      lay = QtWidgets.QVBoxLayout(self)
      lay.addWidget(QtWidgets.QLabel(_T.t("c_akkudb.zuordnen_hinweis")))
      self.tab = QtWidgets.QTableWidget(0, 8)
      self.tab.setHorizontalHeaderLabels([_T.t("c_akkudb." + k) for k in (
         "sp_beginn", "sp_kanal", "sp_programm", "sp_dauer", "sp_entladen", "sp_geladen", "sp_ergebnis", "sp_zugeordnet")])
      _spalten_en(self.tab, (2, 6))                    # Mac-App 0.9.0: Programm, Ergebnis
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.verticalHeader().setVisible(False)
      lay.addWidget(self.tab)
      self.daten = []
      self._laeuft = _T.t("c_akkudb.laeuft_gerade")
      for d in messdateien():
         wer = zugeordnet_an(d)
         # laufend enthält Kanalschlüssel (Gerät 1: Kanalnummer, sonst 10*Gerät+Kanal)
         # laufend holds channel keys (device 1: channel number, else 10*device+channel)
         schl = d.get("schluessel", d["kanal"])
         if os.path.basename(d["pfad"]) == "0_kanal%d.amw" % schl and schl in laufend:
            wer = self._laeuft
         self.daten.append((d, wer))
      self.tab.setRowCount(len(self.daten))
      z = lambda x: (_zahl(x, 3) + " Ah") if x else ""
      for i, (d, wer) in enumerate(self.daten):
         for j, w in enumerate((d["start"].strftime("%d.%m.%Y %H:%M"), kanal_text(d["kanal"], d.get("geraet", 1)), d["programm"],
                                "%d:%02d h" % (d["dauer"] // 3600, d["dauer"] % 3600 // 60),
                                z(d["entladen"]), z(d["geladen"]), d["ergebnis"], wer or "–")):
            it = QtWidgets.QTableWidgetItem(w)
            if wer:
               it.setForeground(QtGui.QColor("gray"))
            self.tab.setItem(i, j, it)
      self.tab.resizeColumnsToContents()
      self.tab.doubleClicked.connect(self.zuordnen)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
      ok = bb.addButton(_T.t("c_akkudb.zuordnen_knopf"), QtWidgets.QDialogButtonBox.AcceptRole)
      ok.clicked.connect(self.zuordnen); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      if not self.daten:
         lay.insertWidget(1, QtWidgets.QLabel("<i>%s</i>" % _T.t("c_akkudb.keine_messdateien")))

   def zuordnen(self, *a):
      """Ordnet die gewählte Meßdatei dem Akku zu. / assigns the selected measurement file to the battery."""
      r = self.tab.currentRow()
      if r < 0:
         return
      d, wer = self.daten[r]
      titel = _T.t("c_akkudb.zuordnen_knopf")
      if wer == self._laeuft:
         QtWidgets.QMessageBox.information(self, titel, _T.t("c_akkudb.laeuft_noch")); return
      if wer and QtWidgets.QMessageBox.question(self, titel,
            _T.t("c_akkudb.schon_zugeordnet_frage", wer=wer, nr=self.nummer)) != QtWidgets.QMessageBox.Yes:
         return
      try:
         messung_zuordnen(d, self.nummer)
      except Exception as e:
         QtWidgets.QMessageBox.warning(self, titel, _T.t("c_akkudb.fehlgeschlagen", fehler=e)); return
      self.accept()


def _passt(suchtext, *felder):
   """Alle Suchwörter müssen (Groß/klein egal) irgendwo in den Feldern vorkommen.
   all search words must appear somewhere in the fields (case ignored)."""
   heu = " ".join(str(f or "") for f in felder).lower()
   return all(w in heu for w in suchtext.lower().split())


def _akkuliste():
   """Alle Akkus mit Bezeichnung und Typ für Suche und Vorschläge. / all batteries with name and type for search and suggestions."""
   with db() as c:
      return c.execute("""SELECT a.nummer, a.bezeichnung, a.herkunft, a.notiz, v.name AS vname, v.hersteller, v.typbez
                          FROM akkus a LEFT JOIN vorlagen v ON v.id=a.vorlage_id
                          WHERE COALESCE(a.ausgemustert,0)=0""").fetchall()


def _nr_sort(n):
   n = (n or "").strip()
   return (0, int(n), "") if n.isdigit() else (1, 0, n.lower())


def akku_zeile(r):
   return "%s  ·  %s%s" % (r["nummer"], r["bezeichnung"] or "", (" (%s)" % r["vname"]) if r["vname"] else "")


def akku_vervollstaendiger(feld):
   """Vorschläge beim Tippen der Akkunummer (sucht in Nummer, Bezeichnung, Typ, Hersteller).
   suggestions while typing the battery number (searches number, name, type, maker)."""
   # DE: Mac-App 0.9.3 (B1): das Modell gehört dem Vorschlagsobjekt (vorher ohne Eltern – lebte unabhängig von
   #     Vorschlagsliste und Feld weiter; beim Schließen fragte die Liste ihr Modell ab, Absturz unter Windows)
   # EN: 0.9.3 (B1): the model belongs to the completer (before without parent – lived on independently)
   comp = QtWidgets.QCompleter(feld)
   modell = QtCore.QStringListModel(comp)
   comp.setModel(modell)
   comp.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
   comp.setFilterMode(QtCore.Qt.MatchContains)
   comp.setMaxVisibleItems(15)
   comp.popup().setMinimumWidth(420)
   def neu_laden():
      rows = sorted(_akkuliste(), key=lambda r: _nr_sort(r["nummer"]))
      modell.setStringList([akku_zeile(r) + ("  " + r["hersteller"] if r["hersteller"] else "") for r in rows])
   neu_laden()
   comp.activated[str].connect(lambda t: QtCore.QTimer.singleShot(0, lambda: feld.setText(t.split("  ·  ")[0].strip())))
   feld.setCompleter(comp)
   feld.installEventFilter(_FokusLaden(feld, neu_laden))
   return comp


class _FokusLaden(QtCore.QObject):
   """Ereignisfilter: ruft fn auf, wenn das Feld den Fokus bekommt (Vorschläge frisch laden).
   event filter: calls fn when the field gets focus (reload the suggestions)."""
   def __init__(self, parent, fn):
      super().__init__(parent); self.fn = fn
   def eventFilter(self, obj, ev):
      """Bei FocusIn fn aufrufen; das Ereignis läuft immer weiter. / on FocusIn call fn; the event always passes on."""
      if ev.type() == QtCore.QEvent.FocusIn:
         self.fn()
      return False


class _NrItem(QtWidgets.QTableWidgetItem):
   """Tabellenzelle, die Akkunummern numerisch sortiert (2 vor 10). / table cell that sorts battery numbers numerically (2 before 10)."""
   def __lt__(self, other):
      return _nr_sort(self.text()) < _nr_sort(other.text())


class AkkuSuche(QtWidgets.QDialog):
   """Fenster, in dem ein Akku über ein Suchfeld gewählt wird. / window to choose a battery via a search field."""
   def __init__(self, parent, titel, text, vorbelegt=""):
      """Baut Suchfeld und Trefferliste auf, vorbelegt mit dem bisherigen Akku. / builds the search field and the result list, prefilled with the current battery."""
      super().__init__(parent)
      self.setWindowTitle(titel); self.resize(520, 460)
      lay = QtWidgets.QVBoxLayout(self)
      lay.addWidget(QtWidgets.QLabel(text))
      self.suche = QtWidgets.QLineEdit(); self.suche.setPlaceholderText(_T.t("c_akkudb.suchen_tip"))
      self.suche.setClearButtonEnabled(True)
      lay.addWidget(self.suche)
      self.liste = QtWidgets.QListWidget(); lay.addWidget(self.liste)
      self.anzahl = QtWidgets.QLabel(); self.anzahl.setStyleSheet("color: gray"); lay.addWidget(self.anzahl)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
      loesen = bb.addButton(_T.t("c_akkudb.zuordnung_aufheben"), QtWidgets.QDialogButtonBox.ResetRole)
      loesen.clicked.connect(self._loesen)
      bb.accepted.connect(self._ok); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self.rows = sorted(_akkuliste(), key=lambda r: _nr_sort(r["nummer"]))
      self.ergebnis = None
      self.suche.textChanged.connect(self._filtern)
      self.suche.returnPressed.connect(self._ok)
      self.liste.itemDoubleClicked.connect(lambda *a: self._ok())
      self._filtern()
      if vorbelegt:
         for i in range(self.liste.count()):
            if self.liste.item(i).data(QtCore.Qt.UserRole) == vorbelegt:
               self.liste.setCurrentRow(i)

   def _filtern(self, *a):
      """Füllt die Trefferliste neu; ein exakter Nummerntreffer wird vorgewählt. / refills the result list; an exact number match is preselected."""
      t = self.suche.text().strip()
      self.liste.clear()
      exakt = None
      for r in self.rows:
         if _passt(t, r["nummer"], r["bezeichnung"], r["vname"], r["hersteller"], r["typbez"], r["herkunft"], r["notiz"]):
            it = QtWidgets.QListWidgetItem(akku_zeile(r) + ("  –  " + r["hersteller"] if r["hersteller"] else ""))
            it.setData(QtCore.Qt.UserRole, r["nummer"])
            self.liste.addItem(it)
            if t and _schluessel(t) == _schluessel(r["nummer"]):
               exakt = self.liste.count() - 1
      self.liste.setCurrentRow(exakt if exakt is not None else 0)
      self.anzahl.setText(_T.t("c_akkudb.anzahl", n=self.liste.count(), gesamt=len(self.rows)))

   def _ok(self):
      """Übernimmt den gewählten Akku und schließt das Fenster. / takes the selected battery and closes the window."""
      it = self.liste.currentItem()
      if it is None:
         return
      self.ergebnis = it.data(QtCore.Qt.UserRole); self.accept()

   def _loesen(self):
      self.ergebnis = ""; self.accept()


def akku_waehlen(parent, titel, text, vorbelegt=""):
   d = AkkuSuche(parent, titel, text, vorbelegt)
   return d.ergebnis if d.exec() else None


def _alt_akku_waehlen(parent, titel, text, vorbelegt=""):
   """Akku aus der Datenbank wählen (Eingabe mit Vorschlägen). Liefert Nummer, "" (Zuordnung lösen) oder None.
   older way to choose a battery (input with suggestions). Returns the number, "" (unassign) or None."""
   with db() as c:
      rows = c.execute("""SELECT a.nummer, a.bezeichnung, v.name AS vname FROM akkus a
                          LEFT JOIN vorlagen v ON v.id=a.vorlage_id WHERE COALESCE(a.ausgemustert,0)=0
                          ORDER BY a.nummer""").fetchall()
   eintraege = [_T.t("c_akkudb.keine_zuordnung")] + ["%s  ·  %s%s" % (r["nummer"], r["bezeichnung"] or "", (" (%s)" % r["vname"]) if r["vname"] else "") for r in rows]
   start = 0
   for i, r in enumerate(rows):
      if r["nummer"] == vorbelegt:
         start = i + 1
   wahl, ok = QtWidgets.QInputDialog.getItem(parent, titel, text, eintraege, start, True)
   if not ok:
      return None
   if wahl == eintraege[0] or not wahl.strip():
      return ""
   nr = wahl.split("  ·  ")[0].strip()
   gefunden = nummer_belegt(nr)
   if not gefunden:
      QtWidgets.QMessageBox.warning(parent, titel, _T.t("c_akkudb.gibt_es_nicht", nr=nr)); return None
   return gefunden


_cache = {}
_ALC = [None]


def hilfe(parent, anker):
   """Hilfe an einer Stelle der Anleitung öffnen; als Kindfenster, damit sie auch neben modalen Dialogen bedienbar ist."""
   from .alcwidgets import cls_HelpWindow
   w = cls_HelpWindow()
   if parent is not None:
      w.setParent(parent.window(), QtCore.Qt.Window)
   w.setAttribute(QtCore.Qt.WA_DeleteOnClose)
   w.do_exit = w.close
   w.buttonExit.clicked.disconnect(); w.buttonExit.clicked.connect(w.close)
   w.resize(760, 720)
   from .pyalc7tmain import hilfe_datei          # 0.9.0: Bedienungsanleitung DE/EN / user manual DE/EN
   w.loadDocument("bedienung", hilfe_datei() + "#" + anker)
   w.show(); w.raise_()


def hilfeknopf(parent, anker, text="?"):
   """Knopf, der die Hilfe an der Stelle anker öffnet. / button that opens the help at the anchor."""
   b = QtWidgets.QPushButton(text)
   b.setToolTip(_T.t("c_akkudb.hilfe_tip"))
   if text == "?":
      b.setFixedWidth(32)
   b.clicked.connect(lambda: hilfe(parent, anker() if callable(anker) else anker))
   return b   # Verweis aufs Hauptobjekt (für „läuft gerade“)

def kachel_info(nummer):
   """Daten für die Kanal-Kachel (mit 5-s-Zwischenspeicher, damit die Anzeige die Datenbank nicht dauernd fragt).
   data for the channel tile (with a 5 s cache so the display does not query the database all the time)."""
   import time
   z = _cache.get(nummer)
   if z and time.monotonic() - z[0] < 5:
      return z[1]
   a = akku(nummer)
   info = {"nummer": nummer, "bezeichnung": "", "cnenn": None, "gemessen": None, "gemessen_am": ""}
   if a is not None:
      # Mac-App 0.9.3.1: ohne Namen kein „– · Typ“ in der Kachel / no "– · type" in the tile without a name
      info["bezeichnung"] = " · ".join(x for x in (a["bezeichnung"], a["vname"]) if x)
      info["cnenn"] = a["cnenn"]
      g, am = gemessene_kapazitaet(nummer)
      if g:
         info["gemessen"] = g
         info["gemessen_am"] = _datum(am).split(" ")[0]
      st, wort, farbe, e = GES.kurzbewertung(nummer)
      info["bewertung"] = (st, wort, farbe)
      if e and st >= 2:
         info["befund"] = sorted(e["befunde"], key=lambda x: -x[0])[0][1]
      # Mac-App 3.3: Alterungswarnung (Schwellen aus Einstellungen → Mitteilungen und Erinnerungen)
      try:
         from . import verlauf as VER
         info["alterung"] = VER.warnung(nummer, d=VER.daten(nummer, e) if e else None)
      except Exception:
         _plog.debug("kachel_info: Alterungshinweis fehlt still", exc_info=True)
         info["alterung"] = None
   _cache[nummer] = (time.monotonic(), info)
   return info


def akku_kurzinfo(nummer):
   """(Akku, Kurztext) für Schnellstart und Anzeige; Akku ist None, wenn er nicht erfaßt ist.
   (battery, short text) for quick start and display; the battery is None if it is not recorded."""
   a = akku(nummer)
   if a is None:
      return None, _T.t("c_akkudb.nicht_erfasst", nr=nummer)
   teile = ["<b>%s</b>" % (a["bezeichnung"] or _T.t("c_akkudb.akku_n", nr=nummer))]
   if a["ausgemustert"]:
      teile.append("<span style='color:#d22'>%s</span>" % (
         _T.t("c_akkudb.ausgemustert_seit_marke", datum=_tag(a["ausgemustert_seit"])) if a["ausgemustert_seit"]
         else _T.t("c_akkudb.ausgemustert_marke")))
   if a["hersteller"] or a["typbez"]:
      teile.append(" ".join(x for x in (a["hersteller"], a["typbez"]) if x))
   if a["vname"]:
      # Mac-App 0.9.4: Einzahl/Mehrzahl und Dezimalzeichen der Sprache / singular/plural and the language's decimal mark
      teile.append(_T.t("c_akkudb.typ_zeile_eins" if a["zellen"] == 1 else "c_akkudb.typ_zeile_mehr",
                        typ=a["vname"], zellen="%d" % a["zellen"], kap=_zahl(a["cnenn"], 3)))
   else:
      teile.append("<span style='color:#c33'>%s</span>" % _T.t("c_akkudb.kein_typ_zugeordnet_kurz"))
   # Mac-App 0.9.3: Flachkopf beim Einlegen sichtbar machen / show flat top when inserting
   from . import flachkopf as FK
   if FK.von_zeile(a):
      teile.append("<span style='color:#36c'>%s</span>" % _TX.t("flachkopf.merkmal"))
   g, am = gemessene_kapazitaet(nummer)
   if g and a["cnenn"]:
      teile.append(_T.t("c_akkudb.gesundheit_gemessen", proz="%d" % round(100 * g / a["cnenn"]), ah=_zahl(g, 2)))
   v = letzter_vorgang(nummer)
   if v:
      kap = []
      if v["geladen"]:
         kap.append(_T.t("c_akkudb.geladen_ah", ah=_zahl(v["geladen"], 3)))
      if v["entladen"]:
         kap.append(_T.t("c_akkudb.entladen_ah", ah=_zahl(v["entladen"], 3)))
      teile.append(_T.t("c_akkudb.zuletzt", datum=_datum(v["ende"]), programm=v["programm"],
                        kap="(" + ", ".join(kap) + ")" if kap else ""))
   else:
      teile.append(_T.t("c_akkudb.noch_nie_geladen"))
   return a, " — ".join(teile)


def _zahl(x, n=3):
   """Mac-App 0.9.4: Zahl für die Anzeige mit dem Dezimalzeichen der Programmsprache (Deutsch Komma, Englisch Punkt).
   0.9.4: number for display with the decimal mark of the program language (German comma, English point)."""
   return _T.Zahl(x, n).text(_T.sprache())


def _tag(s):
   """„JJJJ-MM-TT“ als „TT.MM.JJJJ“, sonst unverändert. / "YYYY-MM-DD" as "DD.MM.YYYY", else unchanged."""
   try:
      return datetime.datetime.strptime(s, "%Y-%m-%d").strftime("%d.%m.%Y")
   except (ValueError, TypeError):
      return s or ""


def _datum(s):
   """„JJJJ-MM-TT HH:MM“ als „TT.MM.JJJJ HH:MM“, sonst unverändert. / "YYYY-MM-DD HH:MM" as "DD.MM.YYYY HH:MM", else unchanged."""
   try:
      return datetime.datetime.strptime(s, "%Y-%m-%d %H:%M").strftime("%d.%m.%Y %H:%M")
   except (ValueError, TypeError):
      return s or ""


def kanal_auswahl(alc=None):
   """[(Kanalschlüssel, Anzeigetext)] aller Kanäle aller Geräte; ohne Hauptobjekt nur die Kanäle 1–4.
   [(channel key, display text)] of all channels of all devices; without main object channels 1–4."""
   alc = alc or _ALC[0]
   kan = getattr(alc, "kanaele", None) if alc is not None else None
   if not kan:
      return [(k, _T.t("c_akkudb.kanal_n", n=k)) for k in (KANAL1, KANAL2, KANAL3, KANAL4)]
   return [(s, getattr(kan[s], "titel", None) or _T.t("c_akkudb.kanal_n", n=s)) for s in sorted(kan)]


# --------------------------------------------------------------------------- Vorlagen
class VorlagenDialog(QtWidgets.QDialog):
   """Fenster „Akkutypen (Vorlagen)“: Typen anlegen, ändern, löschen, aus dem Katalog holen; auch als Auswahl.
   window for battery types (templates): create, edit, delete, take from the catalogue; also usable as a picker."""
   def __init__(self, parent=None, waehle=None, neu=False, auswahl=False):
      """Baut Liste und Eingabefelder auf; waehle = vorgewählte id, neu = gleich leeres Formular.
      builds the list and input fields; waehle = preselected id, neu = start with an empty form."""
      super().__init__(parent)
      self.setWindowTitle(_T.t("c_akkudb.vorlagen_titel"))
      self.resize(900, 640)
      lay = QtWidgets.QHBoxLayout(self)
      self.liste = QtWidgets.QListWidget()
      self.liste.currentRowChanged.connect(self.zeige)
      links = QtWidgets.QVBoxLayout()
      self.vsuche = QtWidgets.QLineEdit(); self.vsuche.setPlaceholderText(_T.t("c_akkudb.vorlagen_suchen_tip"))
      self.vsuche.setClearButtonEnabled(True)
      self.vsuche.textChanged.connect(self._vfiltern)
      links.addWidget(self.vsuche)
      links.addWidget(self.liste)
      knopf = QtWidgets.QHBoxLayout()
      # Mac-App 0.9.2: „Schnell anlegen …“ – Vorlagen 9-V-Block, Rundzellen, Packs … (schnellvorlagen_dialog.py)
      # 0.9.2: "quick create …" – templates 9 V block, round cells, packs …
      for text, fn in ((_T.t("knopf.neu"), self.neu), (_T.t("schnellvorlage.knopf"), self._schnell),
                       (_T.t("c_akkudb.aus_katalog_knopf"), self._aus_katalog), (_T.t("knopf.loeschen"), self.loeschen)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); knopf.addWidget(b)
      knopf.addWidget(hilfeknopf(self, "vorlagen"))
      links.addLayout(knopf)
      lay.addLayout(links, 1)

      form = QtWidgets.QFormLayout()
      form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)  # Mac: Felder sonst schmal
      self.name = QtWidgets.QLineEdit()
      self.typ = QtWidgets.QComboBox()
      # alle bekannten Ladeverfahren; ob ein Gerät sie kann, prüft der Schnellstart (TreiberInfo.akkutypen)
      # all known charge methods; whether a device supports them is checked at quick start
      for t in (AKKU_TYP_NICD_NIMH, AKKU_TYP_BLEI, AKKU_TYP_NICD, AKKU_TYP_NIMH, AKKU_TYP_LIION,
                AKKU_TYP_LIPO, AKKU_TYP_LIFEPO4, AKKU_TYP_LI435, AKKU_TYP_NIZN, AKKU_TYP_AGM, AKKU_TYP_LTO,
                AKKU_TYP_NAION,     # Mac-App 0.8.8: Na-Ion (nur MC3000 ab FW 1.25) / sodium-ion
                AKKU_TYP_RAM):      # Mac-App 0.9.2: RAM für die Hinweisvorlage (nur MC3000) / RAM (MC3000 only)
         # Mac-App 3.5: LTO nur zum Verwalten – kein ALC-Gerät lädt ihn / LTO for bookkeeping only
         self.typ.addItem(dict_akku_typ_lang[t], t)
      self.typ.setToolTip(_T.t("c_akkudb.typ_tip"))
      self.zellen = QtWidgets.QSpinBox(); self.zellen.setRange(1, 20)
      self.cnenn = self._zahl(0, 99.999, " Ah")
      self.ilad = self._zahl(0, 3.5, " A")
      self.ientl = self._zahl(0, 3.5, " A")
      self.notiz = QtWidgets.QPlainTextEdit(); self.notiz.setMaximumHeight(80)
      self.uinfo = QtWidgets.QLabel()
      for w in (self.typ, self.zellen):
         (w.currentIndexChanged if isinstance(w, QtWidgets.QComboBox) else w.valueChanged).connect(self._uinfo)
      self.hersteller = QtWidgets.QLineEdit(); self.hersteller.setPlaceholderText(_T.t("kosm0931b.beispiel_hersteller"))
      self.typbez = QtWidgets.QLineEdit(); self.typbez.setPlaceholderText(_T.t("c_akkudb.typbez_tip"))
      self.bauform = QtWidgets.QComboBox(); self.bauform.setEditable(True)
      # Mac-App 0.9.3.1: Bauform und Zellchemie sind gespeicherte Werte (vorlagen.bauform/chemie, Suche, Katalog);
      # die Anzeige übersetzt qt_sprache, currentText() liefert weiter den deutschen Wert.
      # 0.9.3.1: form factor and chemistry are stored values; qt_sprache translates the display.
      self.bauform.addItems(_T.kennung(["", "AA (Mignon)", "AAA (Micro)", "C (Baby)", "D (Mono)", "9V-Block", "Sub-C",
                             "AAAA", "Knopfzelle", "Akkupack", "Bleiakku",
                             # Mac-App 3.4: Bauformen der erweiterten Akkuvorlagen / shapes of the extended templates
                             "F", "LA", "4/5A", "4/3A", "4/3FA", "4/5SubC", "LIR2032", "18650", "21700", "26650",
                             "38120", "Prismatisch", "Pouch", "LFP-Block", "Pb-Block", "Pb-Starter", "Pb-Motorrad",
                             "Pb-Zelle rund"]))
      self.chemie = QtWidgets.QComboBox(); self.chemie.setEditable(True)
      self.chemie.addItems(_T.kennung(["", "NiMH", "NiMH (LSD, geringe Selbstentladung)", "NiCd", "Blei-Gel",
                                       "Blei-Vlies (AGM)", "Blei-Säure", "Li-Ion", "LiPo", "LiFePO4"]))
      form.addRow(_T.t("c_akkudb.f_name"), self.name)
      form.addRow(_T.t("c_akkudb.f_hersteller"), self.hersteller)
      form.addRow(_T.t("c_akkudb.f_typbez"), self.typbez)
      form.addRow(_T.t("c_akkudb.f_bauform"), self.bauform)
      form.addRow(_T.t("c_akkudb.f_zellchemie"), self.chemie)
      self.lsd = QtWidgets.QCheckBox(_T.t("c_akkudb.lsd_merkmal"))
      self.lsd.setToolTip(_T.t("c_akkudb.lsd_tip"))
      form.addRow("", self.lsd)
      # Mac-App 0.9.3: Flachkopf (ohne Pluspol-Nippel) – Akkus dieses Typs erben das Merkmal
      # 0.9.3: flat top (no positive nub) – batteries of this type inherit the attribute
      self.flachkopf = QtWidgets.QCheckBox(_T.t("flachkopf.merkmal"))
      self.flachkopf.setToolTip(_T.t("flachkopf.typ_tip"))
      form.addRow("", self.flachkopf)
      form.addRow(_T.t("c_akkudb.f_ladeverfahren"), self.typ)
      form.addRow(_T.t("c_akkudb.f_zellenzahl"), self.zellen)
      form.addRow(_T.t("c_akkudb.f_nennspannung"), self.uinfo)
      form.addRow(_T.t("c_akkudb.f_nennkapazitaet"), self.cnenn)
      self.profil = QtWidgets.QComboBox()
      for k, n in EMP.PROFILE:
         self.profil.addItem(n, k)
      self.empf = QtWidgets.QLabel(); self.empf.setWordWrap(True); self.empf.setTextFormat(QtCore.Qt.RichText)
      for w in (self.profil, self.chemie):
         w.currentIndexChanged.connect(self._empf)
      self.chemie.currentTextChanged.connect(self._empf)
      for w in (self.zellen, self.cnenn, self.ilad, self.ientl):
         w.valueChanged.connect(self._empf)
      form.addRow(_T.t("c_akkudb.f_stroeme"), self.profil)
      form.addRow(_T.t("c_akkudb.f_ladestrom"), self.ilad)
      form.addRow(_T.t("c_akkudb.f_entladestrom"), self.ientl)
      form.addRow(_T.t("c_akkudb.f_empfehlung"), self.empf)
      intv = QtWidgets.QPushButton(_T.t("c_akkudb.intervalle_typ_knopf"))
      intv.setToolTip(_T.t("c_akkudb.intervalle_typ_tip"))
      intv.clicked.connect(self._intervalle)
      form.addRow(_T.t("c_akkudb.f_faellig"), intv)
      form.addRow(_T.t("c_akkudb.f_notiz"), self.notiz)
      # Mac-App 3.3: Herkunft aus dem Akkuvorlagen-Katalog / origin from the template catalogue
      self.katalog = QtWidgets.QLabel(); self.katalog.setWordWrap(True); self.katalog.setStyleSheet("color: gray")
      self.katalog.setOpenExternalLinks(True)
      form.addRow(_T.t("c_akkudb.f_katalog"), self.katalog)
      hinweis = QtWidgets.QLabel(_T.t("c_akkudb.grenzen_hinweis"))
      hinweis.setStyleSheet("color: gray")
      form.addRow(hinweis)
      sp = QtWidgets.QPushButton(_T.t("knopf.speichern")); sp.setDefault(not auswahl); sp.clicked.connect(self.speichern)
      if auswahl:
         # aus „Akku anlegen/bearbeiten“ geöffnet: speichern und diesen Typ übernehmen
         zeile = QtWidgets.QHBoxLayout(); zeile.addWidget(sp)
         ueb = QtWidgets.QPushButton(_T.t("c_akkudb.speichern_uebernehmen")); ueb.setDefault(True)
         ueb.clicked.connect(self._uebernehmen); zeile.addWidget(ueb)
         form.addRow(zeile)
      else:
         form.addRow(sp)
      rechts = QtWidgets.QWidget(); rechts.setLayout(form)
      lay.addWidget(rechts, 2)
      self.aktuell = None
      self.laden(waehle)
      if neu:
         self.neu()

   def _schnell(self):
      """Mac-App 0.9.2: Vorlage „schnell anlegen“ wählen und ins Formular übernehmen (gespeichert wird mit
      „Speichern“). / 0.9.2: choose a quick template and fill in the form (saved with "Save")."""
      from . import schnellvorlagen as SV, schnellvorlagen_dialog as SVD
      d = SVD.SchnellvorlagenDialog(self, SV.bekannte_treiber(alc=_ALC[0]))
      if d.exec() and d.gewaehlt:
         SVD.in_formular(self, d.gewaehlt)

   def _aus_katalog(self):
      """Mac-App 3.3: öffnet den Akkuvorlagen-Katalog; danach wird die Liste neu geladen.
      Mac app 3.3: opens the template catalogue; then the list is reloaded."""
      from . import akkukatalog
      vorher = {v["id"] for v in self.daten}
      akkukatalog.KatalogDialog(self).exec()
      self.daten = list(vorlagen())
      neu = [v["id"] for v in self.daten if v["id"] not in vorher]
      self.laden(neu[-1] if neu else self.aktuell)

   def _katalog_text(self, v):
      """Herkunftstext eines Typs (Katalogeintrag oder „eigener Akkutyp“). / origin text of a type (catalogue entry or own type)."""
      if "katalog_id" not in v.keys() or not v["katalog_id"]:
         return _T.t("c_akkudb.eigener_typ")
      from . import akkukatalog
      k = akkukatalog.vorlage(v["katalog_id"])
      t = _T.t("c_akkudb.fassung", id=v["katalog_id"], v=v["katalog_version"] or 0)
      if k is None:
         return t + " – " + _T.t("c_akkudb.nicht_mehr_im_katalog")
      if int(k["version"]) > int(v["katalog_version"] or 0):
         t += " – <b style='color:#b60'>%s</b> %s" % (_T.t("c_akkudb.neuere_fassung", v="%d" % k["version"]),
                                                    _T.t("c_akkudb.aktualisieren_hinweis"))
      if k.get("quelle", "").startswith("http"):
         # Mac-App 0.9.2: dazu die Archivkopie (archive.org) / 0.9.2: plus the archived copy
         from . import archivlinks as ARL
         t += " · " + ARL.link_html(k["quelle"], _T.t("c_akkudb.datenblatt"))   # 0.9.2: unklarer Zugang nur Text / unclear: text
      return t

   def _intervalle(self):
      """Öffnet die Pflege-Intervalle für diesen Akkutyp (nur gespeichert). / opens the care intervals for this type (saved only)."""
      if self.aktuell is None:
         QtWidgets.QMessageBox.information(self, _T.t("c_akkudb.intervalle_titel"), _T.t("c_akkudb.typ_zuerst_speichern")); return
      from . import erinnerung as ERI
      ERI.IntervalleDialog(self, vorlage_id=self.aktuell).exec()

   def _vfiltern(self, *a):
      """Blendet Typen aus, die nicht zum Suchtext passen. / hides types that do not match the search text."""
      if not hasattr(self, "vsuche"):
         return
      t = self.vsuche.text().strip()
      erster = None
      for i, v in enumerate(self.daten):
         zeigen = _passt(t, v["name"], v["hersteller"], v["typbez"], v["bauform"], v["chemie"], v["notiz"])
         self.liste.item(i).setHidden(not zeigen)
         if zeigen and erster is None:
            erster = i
      cur = self.liste.currentRow()
      if t and erster is not None and (cur < 0 or self.liste.item(cur).isHidden()):
         self.liste.setCurrentRow(erster)

   def _uebernehmen(self):
      """Auswahlmodus: speichern und mit dem Typ schließen (nur wenn das Speichern klappte).
      picker mode: save and close with the type (only if saving worked)."""
      vorher = self.aktuell
      self.speichern()
      # speichern() bleibt bei Fehlern stehen; nur schließen, wenn ein Typ gespeichert ist
      if self.aktuell is not None and self.liste.currentRow() >= 0 and self.daten[self.liste.currentRow()]["id"] == self.aktuell:
         self.accept()

   def _zahl(self, lo, hi, suffix):
      s = QtWidgets.QDoubleSpinBox(); s.setDecimals(3); s.setRange(lo, hi); s.setSingleStep(0.1)
      s.setSuffix(suffix); return s

   def _uinfo(self, *a):
      self.uinfo.setText(_zahl(dict_akku_spannung[self.typ.currentData()] * self.zellen.value(), 1) + " V")

   def laden(self, waehle=None):
      """Lädt die Typenliste neu und wählt auf Wunsch einen Typ. / reloads the type list and optionally selects a type."""
      self.liste.blockSignals(True)
      self.liste.clear()
      self.daten = list(vorlagen())
      for v in self.daten:
         # Mac-App 0.9.3: Bauform ist ein fester Listenwert → in der Oberflächensprache / form factor in UI language
         zus = " · ".join(x for x in (v["hersteller"], _T.uebersetzen(v["bauform"]) if v["bauform"] else "") if x)
         self.liste.addItem(v["name"] + (("  –  " + zus) if zus else ""))
      self.liste.blockSignals(False)
      self._vfiltern()
      if self.daten:
         idx = 0
         for i, v in enumerate(self.daten):
            if v["id"] == waehle:
               idx = i
         self.liste.setCurrentRow(idx); self.zeige(idx)
      else:
         self.neu()

   def _vwerte(self):
      """Die Formularwerte als dict für die Empfehlungen. / the form values as a dict for the recommendations."""
      return {"akkutyp": self.typ.currentData(), "zellen": self.zellen.value(), "cnenn": self.cnenn.value(),
              "ilad": self.ilad.value(), "ientl": self.ientl.value(), "chemie": self.chemie.currentText(),
              "profil": self.profil.currentData()}

   def _empf(self, *a):
      """Aktualisiert den Empfehlungstext zu Strömen und Profil. / updates the recommendation text for currents and profile."""
      if not hasattr(self, "empf"):
         return
      fest = self.profil.currentData() == "fest"
      self.ilad.setEnabled(fest); self.ientl.setEnabled(fest)
      v = self._vwerte()
      z = []
      from .texte import uebersetzen as _ue
      for schl, titel in kanal_auswahl():
         try:
            e = EMP.empfehlen(v, schl)
         except Exception:
            _plog.debug("VorlagenDialog._empf: Vorlage wird bei der Empfehlung still übergangen", exc_info=True)
            continue
         # DE: Mac-App 0.9.3: Zeile für Zeile in der Programmsprache (unter Englisch blieb die Zusammenfassung deutsch)
         # EN: 0.9.3: line by line in the program language (the summary stayed German in English)
         z.append(_ue(_T.t("c_akkudb.empf_zeile", "de") % (titel, EMP._z(e["ilad"]), EMP._z(e["ientl"])))
                  + ((" <span style='color:gray'>(%s)</span>" % "; ".join(_ue(x) for x in e["hinweise"]))
                     if e["hinweise"] else ""))
      e = EMP.empfehlen(v, KANAL3, profil=None)
      z.append("<span style='color:gray'>%s</span>" % _ue(_T.t("c_akkudb.k34_teilen", "de") % e["grund"]))
      self.empf.setText("<br>".join(z))

   def zeige(self, i):
      """Zeigt den Typ in Zeile i im Formular. / shows the type in row i in the form."""
      if i < 0 or i >= len(self.daten):
         return
      v = self.daten[i]
      self.aktuell = v["id"]
      self.name.setText(v["name"])
      self.typ.setCurrentIndex(self.typ.findData(v["akkutyp"]))
      self.zellen.setValue(v["zellen"]); self.cnenn.setValue(v["cnenn"])
      self.ilad.setValue(v["ilad"]); self.ientl.setValue(v["ientl"])
      self.notiz.setPlainText(v["notiz"] or ""); self._uinfo()
      self.hersteller.setText(v["hersteller"] or ""); self.typbez.setText(v["typbez"] or "")
      self.bauform.setCurrentText(v["bauform"] or ""); self.chemie.setCurrentText(v["chemie"] or "")
      self.profil.setCurrentIndex(max(0, self.profil.findData(v["profil"] or "normal"))); self._empf()
      self.lsd.setChecked(bool(v["lsd"]) if "lsd" in v.keys() else False)
      self.flachkopf.setChecked(bool(v["flachkopf"]) if "flachkopf" in v.keys() else False)
      try:
         self.katalog.setText(self._katalog_text(v))
      except Exception:
         _plog.debug("VorlagenDialog.zeige: Katalogtext leer", exc_info=True)
         self.katalog.setText("")

   def neu(self):
      """Leert das Formular für einen neuen Typ. / clears the form for a new type."""
      self.aktuell = None
      self.liste.clearSelection()
      self.name.setText(""); self.typ.setCurrentIndex(0); self.zellen.setValue(1)
      self.cnenn.setValue(2.0); self.ilad.setValue(0.2); self.ientl.setValue(0.2)
      self.notiz.setPlainText(""); self._uinfo(); self.name.setFocus()
      self.hersteller.setText(""); self.typbez.setText(""); self.bauform.setCurrentText(""); self.chemie.setCurrentText("")
      self.profil.setCurrentIndex(self.profil.findData("normal")); self._empf()
      self.lsd.setChecked(False)
      self.flachkopf.setChecked(False)
      self.katalog.setText(_T.t("c_akkudb.eigener_typ"))

   def speichern(self):
      """Speichert den Typ; Ladestrom über 2 C wird abgelehnt (Sicherheitsgrenze).
      saves the type; a charge current above 2 C is refused (safety limit)."""
      name = self.name.text().strip()
      if not name:
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.akkutyp_titel"), _T.t("c_akkudb.name_fehlt")); return
      if self.ilad.value() > 2 * self.cnenn.value():
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.akkutyp_titel"), _T.t("c_akkudb.ladestrom_zu_hoch")); return
      werte = (name, self.typ.currentData(), self.zellen.value(), self.cnenn.value(),
               self.ilad.value(), self.ientl.value(), self.notiz.toPlainText(),
               self.hersteller.text().strip(), self.typbez.text().strip(),
               self.bauform.currentText().strip(), self.chemie.currentText().strip(), self.profil.currentData())
      try:
         with db() as c:
            if self.aktuell is None:
               cur = c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,notiz,hersteller,typbez,bauform,chemie,profil) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", werte)
               self.aktuell = cur.lastrowid
            else:
               c.execute("UPDATE vorlagen SET name=?,akkutyp=?,zellen=?,cnenn=?,ilad=?,ientl=?,notiz=?,hersteller=?,typbez=?,bauform=?,chemie=?,profil=? WHERE id=?",
                         werte + (self.aktuell,))
            c.execute("UPDATE vorlagen SET lsd=? WHERE id=?", (1 if self.lsd.isChecked() else 0, self.aktuell))
            c.execute("UPDATE vorlagen SET flachkopf=? WHERE id=?",
                      (1 if self.flachkopf.isChecked() else 0, self.aktuell))
      except sqlite3.IntegrityError:
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.akkutyp_titel"), _T.t("c_akkudb.name_doppelt")); return
      from . import flachkopf as FK
      FK.vergessen()                     # Mac-App 0.9.3: Merkmal kann sich geändert haben / attribute may have changed
      self.laden(self.aktuell)

   def loeschen(self):
      """Löscht den Typ nach Rückfrage (Hinweis, wenn Akkus ihn benutzen). / deletes the type after asking (warns if batteries use it)."""
      if self.aktuell is None:
         return
      with db() as c:
         n = c.execute("SELECT COUNT(*) FROM akkus WHERE vorlage_id=?", (self.aktuell,)).fetchone()[0]
      if n:
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.akkutyp_titel"), _T.t("c_akkudb.typ_belegt", n=n))
         return
      if QtWidgets.QMessageBox.question(self, _T.t("c_akkudb.akkutyp_titel"), _T.t("c_akkudb.typ_loeschen_frage", name=self.name.text())) != QtWidgets.QMessageBox.Yes:
         return
      with db() as c:
         c.execute("DELETE FROM vorlagen WHERE id=?", (self.aktuell,))
      self.laden()


# --------------------------------------------------------------------------- Akkus
class AkkuBearbeiten(QtWidgets.QDialog):
   """Fenster „Akku bearbeiten“ bzw. „Neuer Akku“ mit allen Angaben eines eigenen Akkus.
   window to edit or create one battery with all its data."""
   def __init__(self, parent, nummer=None):
      """Baut das Formular auf; nummer = vorhandener Akku, None = neuer Akku. / builds the form; nummer = existing battery, None = new one."""
      super().__init__(parent)
      self.setWindowTitle(_T.t("c_akkudb.titel_bearbeiten" if nummer else "c_akkudb.titel_neu"))
      self.alt = nummer
      form = QtWidgets.QFormLayout(self)
      form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)  # Mac: Felder sonst schmal
      self.nummer = QtWidgets.QLineEdit()
      self.bez = QtWidgets.QLineEdit()
      self.vorlage = QtWidgets.QComboBox()
      self.vorlage.addItem(_T.t("c_akkudb.kein_typ"), None)
      for v in vorlagen():
         self.vorlage.addItem(v["name"], v["id"])
      self.herkunft = QtWidgets.QLineEdit(); self.herkunft.setPlaceholderText(_T.t("c_akkudb.herkunft_tip"))
      self.datum_an, self.datum = self._datumfeld(_T.t("vm093c.bekannt"))
      self.aus = QtWidgets.QCheckBox(_T.t("c_akkudb.ausgemustert_merkmal"))
      self.aus_an, self.aus_seit = self._datumfeld(_T.t("c_akkudb.datum_seit"))
      self.aus_grund = QtWidgets.QLineEdit(); self.aus_grund.setPlaceholderText(_T.t("c_akkudb.grund_tip"))
      self.aus.toggled.connect(self._aus_umschalten)
      self.notiz = QtWidgets.QPlainTextEdit(); self.notiz.setMaximumHeight(80)
      frei = QtWidgets.QPushButton(_T.t("c_akkudb.frei_knopf"))
      frei.setToolTip(_T.t("c_akkudb.frei_tip"))
      frei.clicked.connect(lambda: self.nummer.setText(naechste_freie()))
      self.belegt = QtWidgets.QLabel(); self.belegt.setStyleSheet("color: #d22"); self.belegt.setVisible(False)
      self.nummer.textChanged.connect(self._pruefe_nummer)
      form.addRow(_T.t("c_akkudb.f_nummer"), self._zeile(self.nummer, frei))
      form.addRow("", self.belegt)
      form.addRow(_T.t("c_akkudb.f_bezeichnung"), self.bez)
      tneu = QtWidgets.QPushButton(_T.t("c_akkudb.typ_neu_knopf")); tneu.clicked.connect(lambda: self._typ_dialog(True))
      tbea = QtWidgets.QPushButton(_T.t("c_akkudb.typ_bearbeiten_knopf")); tbea.clicked.connect(lambda: self._typ_dialog(False))
      self.vorlage.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToContents)
      self._durchsuchbar(self.vorlage)
      form.addRow(_T.t("c_akkudb.f_akkutyp"), self._zeile(self.vorlage, tneu, tbea))
      form.addRow(_T.t("c_akkudb.f_herkunft"), self.herkunft)
      lbl = QtWidgets.QLabel(_T.t("c_akkudb.f_datum_erhalt"))
      lbl.setToolTip(_T.t("c_akkudb.datum_tip"))
      form.addRow(lbl, self._zeile(self.datum_an, self.datum))
      # Lebenslauf: Kauf und Einsatzort / life cycle: purchase and place of use
      self.kauf_an, self.kaufdatum = self._datumfeld(_T.t("c_akkudb.gekauft_am"))
      self.haendler = QtWidgets.QLineEdit(); self.haendler.setPlaceholderText(_T.t("c_akkudb.haendler_tip"))
      self.preis = QtWidgets.QDoubleSpinBox(); self.preis.setRange(0, 99999.99); self.preis.setDecimals(2)
      self.preis.setSuffix(" €"); self.preis.setSpecialValueText("–")
      self.preis.setToolTip(_T.t("c_akkudb.preis_tip"))
      form.addRow(_T.t("c_akkudb.f_kauf"), self._zeile(self.kauf_an, self.kaufdatum, self.haendler, self.preis))
      self.einsatzort = QtWidgets.QLineEdit()
      self.einsatzort.setPlaceholderText(_T.t("c_akkudb.einsatzort_tip"))
      # Mac-App 0.8.10: Vorschläge aus bisherigen Einsatzorten (wie Webseite und App) / suggestions from previous places
      try:
         from . import akkuliste as _AL
         _c = QtWidgets.QCompleter(_AL.einsatzorte(), self.einsatzort)
         _c.setCaseSensitivity(QtCore.Qt.CaseInsensitive); _c.setFilterMode(QtCore.Qt.MatchContains)
         self.einsatzort.setCompleter(_c)
      except Exception:
         _plog.debug("AkkuBearbeiten.__init__: nur Eingabevervollständigung", exc_info=True)
      form.addRow(_T.t("c_akkudb.f_einsatzort"), self.einsatzort)
      # Mac-App 0.9.3: Flachkopf – wie Akkutyp (Vorgabe) oder abweichend ja/nein
      # 0.9.3: flat top – like the battery type (default) or differently yes/no
      self.flachkopf = QtWidgets.QComboBox()
      self.flachkopf.addItem("", None)
      self.flachkopf.addItem(_TX.t("flachkopf.ja"), 1)
      self.flachkopf.addItem(_TX.t("flachkopf.nein"), 0)
      self.flachkopf.setToolTip(_TX.t("flachkopf.akku_tip"))
      self.vorlage.currentIndexChanged.connect(self._flachkopf_erben_text)
      self._flachkopf_erben_text()
      form.addRow(_TX.t("flachkopf.feld") + ":", self.flachkopf)
      form.addRow("", self.aus)
      form.addRow(_T.t("c_akkudb.f_ausgemustert"), self._zeile(self.aus_an, self.aus_seit))
      form.addRow(_T.t("c_akkudb.f_grund"), self.aus_grund)
      # Ladeerinnerung je Akku
      self.eri_art = QtWidgets.QComboBox()
      self.eri_art.addItem(_T.t("c_akkudb.eri_auto"), "auto")
      self.eri_art.addItem(_T.t("c_akkudb.eri_monate"), "monate")
      self.eri_art.addItem(_T.t("c_akkudb.eri_aus"), "aus")
      self.eri_monate = QtWidgets.QSpinBox(); self.eri_monate.setRange(1, 24); self.eri_monate.setValue(3)
      self.eri_monate.setSuffix(_T.t("c_akkudb.monate_suffix"))
      self.eri_art.currentIndexChanged.connect(lambda *a: self.eri_monate.setEnabled(self.eri_art.currentData() == "monate"))
      self.eri_monate.setEnabled(False)
      intv = QtWidgets.QPushButton(_T.t("c_akkudb.intervalle_knopf"))
      intv.setToolTip(_T.t("c_akkudb.intervalle_akku_tip"))
      intv.clicked.connect(self._intervalle)
      intv.setEnabled(bool(nummer))
      form.addRow(_T.t("c_akkudb.f_ladeerinnerung"), self._zeile(self.eri_art, self.eri_monate, intv))
      self.nach_an, self.nach_datum = self._datumfeld(_T.t("vm093c.am"))
      heute = QtWidgets.QPushButton(_T.t("allgemein.heute"))
      heute.clicked.connect(lambda: (self.nach_an.setChecked(True), self.nach_datum.setDate(QtCore.QDate.currentDate())))
      form.addRow(_T.t("c_akkudb.f_ohne_app"), self._zeile(self.nach_an, self.nach_datum, heute))
      self.eri_info = QtWidgets.QLabel(); self.eri_info.setStyleSheet("color: gray"); self.eri_info.setWordWrap(True)
      form.addRow("", self.eri_info)
      # LSD bestimmen (nur bei vorhandenem Akku)
      from . import lsd as LSD
      if nummer and LSD.eingeschaltet():
         self.lsd_info = QtWidgets.QLabel(); self.lsd_info.setWordWrap(True); self.lsd_info.setStyleSheet("color: gray")
         lsd_knopf = QtWidgets.QPushButton(_T.t("c_akkudb.lsd_knopf"))
         lsd_knopf.setToolTip(_T.t("c_akkudb.lsd_akku_tip"))
         lsd_knopf.clicked.connect(lambda: (LSD.start_dialog(self.alt, self), self._lsd_info()))
         form.addRow(_T.t("c_akkudb.f_selbstentladung"), self._zeile(lsd_knopf, self.lsd_info))
         self._lsd_info()
      form.addRow(_T.t("c_akkudb.f_notiz"), self.notiz)
      self._aus_umschalten(False)
      if not nummer:
         self.nummer.setText(naechste_freie())
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
      bb.accepted.connect(self.speichern); bb.rejected.connect(self.reject)
      form.addRow(bb)
      if nummer:
         a = akku(nummer)
         self.nummer.setText(a["nummer"]); self.bez.setText(a["bezeichnung"] or "")
         self.vorlage.setCurrentIndex(max(0, self.vorlage.findData(a["vorlage_id"])))
         self.herkunft.setText(a["herkunft"] or ""); self.notiz.setPlainText(a["notiz"] or "")
         self._datum_setzen(self.datum_an, self.datum, a["datum"])
         self.aus.setChecked(bool(a["ausgemustert"]))
         self._datum_setzen(self.aus_an, self.aus_seit, a["ausgemustert_seit"])
         self.aus_grund.setText(a["ausgemustert_grund"] or "")
         self._datum_setzen(self.kauf_an, self.kaufdatum, a["kaufdatum"] or "")
         self.haendler.setText(a["haendler"] or ""); self.preis.setValue(a["preis"] or 0)
         self.einsatzort.setText(a["einsatzort"] or "")
         fk = a["flachkopf"] if "flachkopf" in a.keys() else None
         self.flachkopf.setCurrentIndex(max(0, self.flachkopf.findData(None if fk is None or fk == "" else int(fk))))
         from . import erinnerung as ERI
         art, monate = ERI.einstellung_lesen(a["erinnerung"])
         self.eri_art.setCurrentIndex(self.eri_art.findData(art))
         if monate:
            self.eri_monate.setValue(monate)
         self._datum_setzen(self.nach_an, self.nach_datum, a["geladen_nachtrag"] if "geladen_nachtrag" in a.keys() else "")
         s = ERI.status(nummer)
         # Mac-App 0.9.0: Erinnerungstexte in der Programmsprache / reminder texts in the program language
         # (0.9.3.1: _T aus dem Modulkopf – ein lokaler Import machte _T im ganzen __init__ lokal)
         # (0.9.3.1: _T from the module head – a local import made _T local in all of __init__)
         self.eri_info.setText(_T.t("c_akkudb.zur_zeit", text=_T.uebersetzen(s["text"]),
                                    grund=_T.uebersetzen(s["grund"])).strip() if s["text"] else "")

   def _flachkopf_erben_text(self, *a):
      """Mac-App 0.9.3: Eintrag „wie Akkutyp (ja/nein)“ nach dem gewählten Typ beschriften.
      0.9.3: label the entry "like battery type (yes/no)" after the chosen type."""
      vid = self.vorlage.currentData()
      wert = False
      if vid is not None:
         try:
            with db() as c:
               r = c.execute("SELECT flachkopf FROM vorlagen WHERE id=?", (vid,)).fetchone()
            wert = bool(r and r[0])
         except Exception:
            wert = False
      self.flachkopf.setItemText(0, _T.t("flachkopf.erben", wert=_T.t("flachkopf.ja" if wert else "flachkopf.nein")))

   def _intervalle(self):
      """Öffnet die Pflege-Intervalle dieses Akkus. / opens the care intervals of this battery."""
      from . import erinnerung as ERI
      if self.alt:
         ERI.IntervalleDialog(self, nummer=self.alt).exec()

   def _lsd_info(self):
      """Zeigt das Ergebnis der LSD-Prüfung als schlichten Text. / shows the LSD test result as plain text."""
      from . import lsd as LSD
      import re
      t = LSD.html(self.alt)
      # Mac-App 0.9.3.1: Vorsatz „LSD-Prüfung: “ in beiden Fassungen entfernen (deutsch gespeichert bzw. Anzeige)
      # 0.9.3.1: remove the prefix in both forms (stored German or display language)
      if t:
         t = re.sub("<[^>]+>", "", t)
         for vors in (LSD.ARTNAME["lsd"], _T.uebersetzen(LSD.ARTNAME["lsd"])):   # wie lsd.html / as lsd.html
            t = t.replace(vors + ": ", "")
      self.lsd_info.setText(t if t else _T.t("c_akkudb.noch_nicht_geprueft"))

   @staticmethod
   def _durchsuchbar(combo):
      """Macht eine Auswahlliste durchsuchbar (Teilwort, Groß/klein egal). / makes a combo box searchable (substring, case ignored)."""
      combo.setEditable(True)
      combo.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
      combo.lineEdit().setPlaceholderText(_T.t("c_akkudb.typ_tippen_tip"))
      comp = combo.completer()
      comp.setFilterMode(QtCore.Qt.MatchContains)
      comp.setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
      comp.setCaseSensitivity(QtCore.Qt.CaseInsensitive)

   def _typ_dialog(self, neu):
      """Öffnet die Akkutypen zur Auswahl und füllt danach die Typenliste neu. / opens the battery types to choose from and then refills the type list."""
      d = VorlagenDialog(self, waehle=self.vorlage.currentData(), neu=neu or self.vorlage.currentData() is None,
                         auswahl=True)
      d.exec()
      gewaehlt = d.aktuell if d.aktuell is not None else self.vorlage.currentData()
      self.vorlage.blockSignals(True)
      self.vorlage.clear()
      self.vorlage.addItem(_T.t("c_akkudb.kein_typ"), None)
      for v in vorlagen():
         self.vorlage.addItem(v["name"], v["id"])
      self.vorlage.setCurrentIndex(max(0, self.vorlage.findData(gewaehlt)))
      self.vorlage.blockSignals(False)
      self._flachkopf_erben_text()          # Mac-App 0.9.3: Typ kann sich geändert haben / type may have changed

   def _pruefe_nummer(self, *a):
      """Warnt beim Tippen, wenn die Nummer schon vergeben ist, und nennt die nächste freie.
      warns while typing if the number is already taken and names the next free one."""
      n = nummer_belegt(self.nummer.text(), self.alt)
      self.belegt.setText(_T.t("c_akkudb.nummer_vergeben", nr=n, frei=naechste_freie()) if n else "")
      self.belegt.setVisible(bool(n))

   def _datumfeld(self, text):
      """Häkchen + Datumsfeld (nur mit Häkchen aktiv). / checkbox + date field (active only when checked)."""
      an = QtWidgets.QCheckBox(text)
      d = QtWidgets.QDateEdit(QtCore.QDate.currentDate())
      d.setCalendarPopup(True); d.setDisplayFormat("dd.MM.yyyy"); d.setEnabled(False)
      an.toggled.connect(d.setEnabled)
      return an, d

   def _zeile(self, *ws):
      """Legt die Elemente nebeneinander in eine Zeile. / puts the widgets side by side in a row."""
      w = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
      for x in ws:
         h.addWidget(x)
      h.addStretch(1); return w

   def _datum_setzen(self, an, d, wert):
      """Setzt Häkchen und Datum aus „JJJJ-MM-TT“; leer oder ungültig = kein Häkchen.
      sets checkbox and date from "YYYY-MM-DD"; empty or invalid = unchecked."""
      if wert:
         q = QtCore.QDate.fromString(wert, "yyyy-MM-dd")
         if q.isValid():
            an.setChecked(True); d.setDate(q); return
      an.setChecked(False)

   def _datum_lesen(self, an, d):
      return d.date().toString("yyyy-MM-dd") if an.isChecked() else ""

   def _aus_umschalten(self, an):
      """Schaltet die Ausmusterungs-Felder mit dem Häkchen „ausgemustert“ frei. / enables the retirement fields with the "retired" checkbox."""
      self.aus_an.setEnabled(an); self.aus_grund.setEnabled(an)
      self.aus_seit.setEnabled(an and self.aus_an.isChecked())
      if an and not self.aus_an.isChecked():
         self.aus_an.setChecked(True)

   def speichern(self):
      """Speichert den Akku; bei geänderter Nummer werden Vorgänge, Logbuch, LSD und Einsatz mit umbenannt.
      saves the battery; if the number changed, runs, log, LSD and usage entries are renamed too."""
      nr = self.nummer.text().strip()
      if not nr:
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.akku_titel"), _T.t("c_akkudb.nummer_fehlt")); return
      doppelt = nummer_belegt(nr, self.alt)
      if doppelt:
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.akku_titel"), _T.t(
            "c_akkudb.nummer_doppelt_aus" if akku(doppelt)["ausgemustert"] else "c_akkudb.nummer_doppelt",
            nr=nr, doppelt=doppelt, frei=naechste_freie())); return
      aus = 1 if self.aus.isChecked() else 0
      werte = (nr, self.bez.text().strip(), self.vorlage.currentData(), self.herkunft.text().strip(),
               self.notiz.toPlainText(), self._datum_lesen(self.datum_an, self.datum), aus,
               self._datum_lesen(self.aus_an, self.aus_seit) if aus else "", self.aus_grund.text().strip() if aus else "")
      vorher = akku(self.alt) if self.alt else None
      try:
         with db() as c:
            if self.alt is None:
               c.execute("INSERT INTO akkus(nummer,bezeichnung,vorlage_id,herkunft,notiz,datum,ausgemustert,ausgemustert_seit,ausgemustert_grund) VALUES(?,?,?,?,?,?,?,?,?)", werte)
            else:
               c.execute("UPDATE akkus SET nummer=?,bezeichnung=?,vorlage_id=?,herkunft=?,notiz=?,datum=?,ausgemustert=?,ausgemustert_seit=?,ausgemustert_grund=? WHERE nummer=?",
                         werte + (self.alt,))
               c.execute("UPDATE vorgaenge SET nummer=? WHERE nummer=?", (nr, self.alt))
               c.execute("UPDATE logbuch SET nummer=? WHERE nummer=?", (nr, self.alt))
               c.execute("UPDATE lsd_pruefung SET nummer=? WHERE nummer=?", (nr, self.alt))
               # Mac-App 0.9.4: Innenwiderstand von Hand und offene Handvorgänge folgen der Nummer
               # 0.9.4: manual internal resistance and open manual runs follow the number
               c.execute("UPDATE ri_messungen SET nummer=? WHERE nummer=?", (nr, self.alt))
               c.execute("UPDATE hand_offen SET nummer=? WHERE nummer=?", (nr, self.alt))
               # Mac-App 0.9.2 (geprüft): einsatz folgt unten; papierkorb bewußt nicht – dort liegen entfernte
               # Akkus, deren Nummer belegt bleibt. / checked: einsatz follows below; papierkorb deliberately not –
               # it holds removed batteries whose number stays taken.
            art = self.eri_art.currentData()
            c.execute("UPDATE akkus SET erinnerung=? WHERE nummer=?",
                      (str(self.eri_monate.value()) if art == "monate" else art, nr))
            nach = self._datum_lesen(self.nach_an, self.nach_datum)
            c.execute("UPDATE akkus SET geladen_nachtrag=? WHERE nummer=?", (nach, nr))
            c.execute("UPDATE akkus SET kaufdatum=?, haendler=?, preis=?, einsatzort=? WHERE nummer=?",
                      (self._datum_lesen(self.kauf_an, self.kaufdatum), self.haendler.text().strip(),
                       self.preis.value() or None, self.einsatzort.text().strip(), nr))
            if self.alt is not None and nr != self.alt:
               c.execute("UPDATE einsatz SET nummer=? WHERE nummer=?", (nr, self.alt))
      except sqlite3.IntegrityError:
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.akku_titel"), _T.t("c_akkudb.nummer_gibt_es", nr=nr)); return
      try:
         from . import flachkopf as FK
         FK.akku_setzen(nr, self.flachkopf.currentData(), _T.kennung("Programm"))   # 0.9.3, mit Logbuch / with log entry
      except Exception:
         _plog.exception("AkkuBearbeiten.speichern: Flachkopf-Kennzeichen (sicherheitsrelevant für das Laden) wird")
      if aus and not (vorher and vorher["ausgemustert"]):
         # Mac-App 0.9.3.1: Logbuch deutsch gespeichert, ganze Sätze als Vorlage / log stored in German
         seit = _datum(werte[7] + " 00:00").split(" ")[0] if werte[7] else ""
         if seit and werte[8]:
            lb = _T.t("c_akkudb.lb_ausgemustert_seit_grund", "de") % (seit, werte[8])
         elif seit:
            lb = _T.t("c_akkudb.lb_ausgemustert_seit", "de") % seit
         elif werte[8]:
            lb = _T.t("c_akkudb.lb_ausgemustert_grund", "de") % werte[8]
         else:
            lb = _T.t("c_akkudb.lb_ausgemustert", "de")
         ereignis(nr, None, "notiz", lb)
      elif not aus and vorher and vorher["ausgemustert"]:
         ereignis(nr, None, "notiz", _T.t("c_akkudb.lb_wieder_in_gebrauch", "de"))
      self.ergebnis = nr
      self.accept()


class AkkusDialog(QtWidgets.QDialog):
   """Fenster „Akkus“: Liste aller eigenen Akkus mit Filtern, Verlauf, Logbuch und Aktionen.
   window listing all own batteries with filters, history, log and actions."""
   def __init__(self, parent=None, auswahl=None):
      """Baut Liste, Filterzeile, Verlauf und Knöpfe auf; auswahl = vorgewählte Nummer.
      builds the list, filter row, history and buttons; auswahl = preselected number."""
      super().__init__(parent)
      self.setWindowTitle(_T.t("c_akkudb.akkus_titel"))
      self.resize(980, 560)
      lay = QtWidgets.QVBoxLayout(self)
      oben = QtWidgets.QHBoxLayout()
      self.suche = QtWidgets.QLineEdit(); self.suche.setPlaceholderText(_T.t("c_akkudb.akkus_suchen_tip"))
      self.suche.setClearButtonEnabled(True)
      self.suche.textChanged.connect(self.laden)
      oben.addWidget(self.suche, 1)
      self.auch_aus = QtWidgets.QCheckBox(_T.t("c_akkudb.ausgemusterte_zeigen"))
      self.auch_aus.toggled.connect(self.laden)
      oben.addWidget(self.auch_aus)
      # Mac-App 0.7.0: Gastakkus nur auf Wunsch / guest batteries only on request
      from . import gast as GAST
      self.auch_gast = QtWidgets.QCheckBox(_T.t("c_akkudb.gastakkus_zeigen"))
      self.auch_gast.setChecked(GAST.gaeste_zeigen())
      self.auch_gast.toggled.connect(self._gast_merken)
      oben.addWidget(self.auch_gast)
      for text, fn in ((_T.t("c_akkudb.neu_knopf"), self.neu), (_T.t("c_akkudb.bearbeiten_knopf"), self.bearbeiten), (_T.t("knopf.loeschen"), self.loeschen),
                       (_T.t("c_akkudb.messung_zuordnen_knopf"), self.messung_zuordnen), (_T.t("c_akkudb.faellig_knopf"), self.faellige)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); oben.addWidget(b)
      # Mac-App 3.0: Bericht als PDF und QR-Etikett für den gewählten Akku / PDF report and QR label
      def _bericht():
         from . import bericht
         nr = self.gewaehlt(); bericht.bericht_dialog(self, [nr] if nr else None)
      # Mac-App 0.7.0: nur noch EIN Etikettenknopf (ein zusammengeführter Dialog) / only ONE label button
      def _etikett():
         from . import etiketten_bauform_dialog
         nr = self.gewaehlt(); etiketten_bauform_dialog.oeffnen(self, [nr] if nr else None)
      for text, fn in ((_T.t("c_akkudb.bericht_knopf"), _bericht), (_T.t("c_akkudb.etikett_knopf"), _etikett)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); oben.addWidget(b)
      oben.addWidget(hilfeknopf(self, lambda: ("gesundheit", "akkus", "akkus")[self.tabs.currentIndex()]))
      lay.addLayout(oben)
      # Mac-App 0.8.10: Filter wie Webseite und App (gerechnet in akkuliste.py, gleiche Begriffe aus dem Katalog),
      # Akkutyp-Suche und „Wo steckt …?“ / filters like web page and app, type search and "where is …?"
      lay.addLayout(self._filterzeile())
      self.tab = QtWidgets.QTableWidget(0, 15)
      self.tab.setHorizontalHeaderLabels([_T.t("c_akkudb." + s_) for s_ in (
                                             "sp_nummer", "sp_bezeichnung", "sp_hersteller", "sp_akkutyp", "sp_datum",
                                             "sp_status", "sp_zuletzt", "sp_programm", "sp_kapazitaet", "gesundheit",
                                             "sp_naechste_ladung")] + [
                                          _T.t("liste.einsatzort"), _T.t("liste.zustand"), _T.t("liste.ri") + " (mΩ)",
                                          _T.t("liste.zyklen")])
      self._tabelle(self.tab)
      _spalten_en(self.tab, (5, 7, 8, 9))              # Mac-App 0.9.0: Status, Programm, Kapazität, Gesundheit
      self.tab.horizontalHeader().setSortIndicator(0, QtCore.Qt.AscendingOrder)
      self.tab.itemSelectionChanged.connect(self.verlauf_laden)
      self.tab.doubleClicked.connect(self.bearbeiten)
      lay.addWidget(self.tab, 2)
      self.tabs = QtWidgets.QTabWidget()
      gseite = QtWidgets.QWidget(); glay = QtWidgets.QVBoxLayout(gseite); glay.setContentsMargins(0, 6, 0, 0)
      self.ges = QtWidgets.QTextBrowser(); self.ges.setOpenLinks(False)
      self.ges.anchorClicked.connect(self._ges_link)        # Mac-App 3.5.1: Links erst auf Klick öffnen
      glay.addWidget(self.ges)
      gk = QtWidgets.QHBoxLayout()
      self.pflege_los = QtWidgets.QPushButton(_T.t("c_akkudb.pflege_starten_knopf")); self.pflege_los.clicked.connect(self.pflege_starten)
      self.pflege_stop = QtWidgets.QPushButton(_T.t("c_akkudb.pflege_abbrechen_knopf")); self.pflege_stop.clicked.connect(self.pflege_abbrechen)
      self.lsd_los = QtWidgets.QPushButton(_T.t("c_akkudb.lsd_knopf")); self.lsd_los.clicked.connect(self.lsd_bestimmen)
      self.lsd_los.setToolTip(_T.t("c_akkudb.lsd_nimh_tip"))
      # Mac-App 3.3: Selbstentladungstest (alle Chemien) und Vergleich gleicher Modelle
      self.se_los = QtWidgets.QPushButton(_T.t("c_selbstentladung.menue"))
      self.se_los.setToolTip(_T.t("c_akkudb.se_tip"))
      self.se_los.clicked.connect(self.se_messen)
      self.vgl_los = QtWidgets.QPushButton(_T.t("c_akkudb.vergleichen_knopf"))
      self.vgl_los.clicked.connect(self.vergleichen)
      gk.addWidget(self.pflege_los); gk.addWidget(self.pflege_stop); gk.addWidget(self.lsd_los)
      # Mac-App 0.7.0: Erstaufnahme anzeigen/messen/eintragen / first check-in
      self.erst_los = QtWidgets.QPushButton(_T.t("c_akkudb.erstaufnahme_knopf"))
      self.erst_los.setToolTip(_T.t("c_akkudb.erstaufnahme_tip"))
      self.erst_los.clicked.connect(self.erstaufnahme)
      # Mac-App 0.8.0: Auswertung (Läufe übereinander, Statistik, Trend) / analysis
      self.ausw_los = QtWidgets.QPushButton(_T.t("c_akkudb.auswertung_knopf"))
      self.ausw_los.setToolTip(_T.t("c_akkudb.auswertung_tip"))
      self.ausw_los.clicked.connect(self.auswertung)
      gk.addWidget(self.se_los); gk.addWidget(self.vgl_los); gk.addWidget(self.erst_los); gk.addWidget(self.ausw_los)
      # Mac-App 0.9.4: Vorgang von Hand eintragen, Innenwiderstand gemessen (Vierleiter) / manual run, manual Ri
      self.hand_los = QtWidgets.QPushButton(_T.t("c_hand094.knopf_vorgang"))
      self.hand_los.setToolTip(_T.t("c_hand094.knopf_vorgang_tip"))
      self.hand_los.clicked.connect(self.hand_vorgang)
      self.ri_los = QtWidgets.QPushButton(_T.t("c_hand094.knopf_ri"))
      self.ri_los.setToolTip(_T.t("c_hand094.knopf_ri_tip"))
      self.ri_los.clicked.connect(self.hand_ri)
      gk.addWidget(self.hand_los); gk.addWidget(self.ri_los)
      gk.addStretch(1)
      glay.addLayout(gk)
      self.tabs.addTab(gseite, _T.t("c_akkudb.gesundheit"))
      vseite = QtWidgets.QWidget(); vlay = QtWidgets.QVBoxLayout(vseite); vlay.setContentsMargins(0, 6, 0, 0)
      self.tabs.addTab(vseite, _T.t("c_akkudb.verlauf"))
      lseite = QtWidgets.QWidget(); llay = QtWidgets.QVBoxLayout(lseite); llay.setContentsMargins(0, 6, 0, 0)
      self.tabs.addTab(lseite, _T.t("c_akkudb.logbuch"))
      self.log = QtWidgets.QTableWidget(0, 4)
      self.log.setHorizontalHeaderLabels([_T.t("c_akkudb." + s_) for s_ in ("sp_zeit", "sp_kanal", "sp_art", "sp_eintrag")])
      _spalten_en(self.log, (2, 3))                    # Mac-App 0.9.0: Art, Eintrag
      self._tabelle(self.log)
      self.log.setWordWrap(True)
      llay.addWidget(self.log)
      lk = QtWidgets.QHBoxLayout()
      self.notiz = QtWidgets.QLineEdit(); self.notiz.setPlaceholderText(_T.t("c_akkudb.notiz_tip"))
      self.notiz.returnPressed.connect(self.notiz_speichern)
      b = QtWidgets.QPushButton(_T.t("c_akkudb.notiz_knopf")); b.clicked.connect(self.notiz_speichern)
      lk.addWidget(self.notiz, 1); lk.addWidget(b)
      llay.addLayout(lk)
      lay.addWidget(self.tabs, 3)
      lay = vlay
      self.ver = QtWidgets.QTableWidget(0, 8)
      self.ver.setHorizontalHeaderLabels([_T.t("c_akkudb.sp_ende"), _T.t("c_akkudb.sp_kanal"), _T.t("c_akkudb.sp_programm"),
                                          _T.t("c_akkudb.sp_geladen"), _T.t("c_akkudb.sp_entladen"),
                                          "U max", "Delta-Peak", _T.t("c_akkudb.sp_ergebnis")])
      _spalten_en(self.ver, (2, 7))                    # Mac-App 0.9.0: Programm, Ergebnis
      self._tabelle(self.ver)
      self.ver.doubleClicked.connect(self.kurve_zeigen)
      lay.addWidget(self.ver, 2)
      knz = QtWidgets.QHBoxLayout()
      b = QtWidgets.QPushButton(_T.t("c_akkudb.kurve_knopf")); b.clicked.connect(lambda: self.kurve_zeigen(self.ver.currentIndex()))
      knz.addWidget(b)
      def _verlauf():
         from . import verlauf
         verlauf.verlauf_zeigen(self, self.gewaehlt())
      b = QtWidgets.QPushButton(_T.t("c_akkudb.verlauf_alterung_knopf")); b.clicked.connect(_verlauf)   # Mac-App 3.0
      knz.addWidget(b)
      b = QtWidgets.QPushButton(_T.t("c_akkudb.messdatei_im", ort=plattform.dateimanager())); b.clicked.connect(lambda: self.messdatei_zeigen(self.ver.currentIndex()))
      knz.addWidget(b); knz.addStretch(1)
      lay.addLayout(knz)
      unten = QtWidgets.QLabel(_T.t("c_akkudb.doppelklick_hinweis"))
      unten.setStyleSheet("color: gray")
      lay.addWidget(unten)
      self.laden()
      if auswahl:
         self.auch_aus.setChecked(True)
         for r in range(self.tab.rowCount()):
            if self.tab.item(r, 0).text() == auswahl:
               self.tab.selectRow(r); self.tab.scrollToItem(self.tab.item(r, 0))
               self.setWindowTitle(_T.t("c_akkudb.akkus_akku_titel", nr=auswahl))
               break
         self.tabs.setCurrentIndex(0)

   def _tabelle(self, t):
      """Gemeinsame Tabelleneinstellungen (nur lesen, eine Zeile wählbar). / shared table settings (read only, one row selectable)."""
      t.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      t.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      t.verticalHeader().setVisible(False)
      t.horizontalHeader().setStretchLastSection(True)
      t.setSortingEnabled(True)

   def _gast_merken(self, an):
      """Merkt „Gastakkus zeigen“ in der Einstellung und lädt neu. / stores "show guest batteries" in the settings and reloads."""
      try:
         ALCCONFIG.put("pyalc7t", "gaeste_zeigen", bool(an))
      except _AlcConfigError:
         pass
      self.laden()

   def laden(self, *a):
      """Füllt die Akkuliste nach Suchtext und Filtern neu (Suchtext als SQL-LIKE-Muster, als Parameter übergeben).
      refills the battery list by search text and filters (search text as SQL LIKE pattern, passed as a parameter)."""
      f = "%" + self.suche.text().strip() + "%"
      with db() as c:
         rows = c.execute("""
            SELECT a.nummer, a.bezeichnung, v.name AS vname, v.hersteller, a.datum, a.ausgemustert, a.ausgemustert_seit,
               a.herkunft, a.notiz, v.typbez, v.bauform, a.gast, a.besitzer, a.einsatzort,
               (SELECT ende FROM vorgaenge g WHERE g.nummer=a.nummer ORDER BY id DESC LIMIT 1) AS ende,
               (SELECT programm FROM vorgaenge g WHERE g.nummer=a.nummer ORDER BY id DESC LIMIT 1) AS prog,
               (SELECT MAX(COALESCE(entladen,0)) FROM vorgaenge g WHERE g.nummer=a.nummer AND g.id=
                  (SELECT id FROM vorgaenge h WHERE h.nummer=a.nummer ORDER BY id DESC LIMIT 1)) AS ent,
               (SELECT geladen FROM vorgaenge g WHERE g.nummer=a.nummer ORDER BY id DESC LIMIT 1) AS gel
            FROM akkus a LEFT JOIN vorlagen v ON v.id=a.vorlage_id
            WHERE (? OR COALESCE(a.ausgemustert,0)=0) AND (? OR COALESCE(a.gast,0)=0)""",
            (1 if self.auch_aus.isChecked() else 0, 1 if self.auch_gast.isChecked() else 0)).fetchall()
      t = self.suche.text().strip()
      # Mac-App 0.8.10: Filter und Zusatzspalten aus akkuliste (dieselbe Rechnung wie für Webseite und App)
      # 0.8.10: filters and extra columns from akkuliste (same computation as for web page and app)
      from . import akkuliste as AL
      bild = None
      try:
         alc = _ALC[0]
         bild = alc.schnittstellen.zustand.bild() if getattr(alc, "schnittstellen", None) else None
      except Exception:
         _plog.debug("AkkusDialog.laden: Schnittstellen-Zustandsbild optional", exc_info=True)
         bild = None
      f = self._filter_werte()
      f.update(herkunft="alle", ausgemustert="1")         # diese zwei regeln die Ankreuzfelder / checkboxes
      try:
         self._zusatz = {x["nummer"]: x for x in AL.filtern(AL.zeilen(bild), f)}
      except Exception:
         _plog.exception("AkkusDialog.laden: Filter fällt ohne Hinweis aus, Liste zeigt dann alles")
         self._zusatz = None
      rows = sorted((r for r in rows if _passt(t, r["nummer"], r["bezeichnung"], r["vname"], r["hersteller"],
                                               r["typbez"], r["bauform"], r["herkunft"], r["notiz"], r["besitzer"],
                                               r["einsatzort"] if "einsatzort" in r.keys() else "")
                     and (self._zusatz is None or r["nummer"] in self._zusatz)),
                    key=lambda r: _nr_sort(r["nummer"]))
      from . import erinnerung as ERI
      eri_an = ERI.eingeschaltet()
      self.tab.setColumnHidden(10, not eri_an)
      jetzt = datetime.datetime.now(); laufend = ERI._laufende_akkus()
      self.tab.setSortingEnabled(False)
      self.tab.setRowCount(len(rows))
      for i, r in enumerate(rows):
         kap = ""
         if r["ent"]:
            kap = _T.t("c_akkudb.ah_entladen", "de") % r["ent"]
         elif r["gel"]:
            kap = _T.t("c_akkudb.ah_geladen", "de") % r["gel"]
         # Mac-App 0.9.3.1: Zellen deutsch, die Anzeige übersetzt _spalten_en / cells German, _spalten_en translates
         status = _T.t("c_akkudb.st_gastakku" if ("gast" in r.keys() and r["gast"]) else "c_akkudb.st_in_gebrauch", "de")
         if r["ausgemustert"]:
            status = (_T.t("c_akkudb.st_ausgemustert_seit", "de") % _tag(r["ausgemustert_seit"])
                      if r["ausgemustert_seit"] else _T.t("c_akkudb.st_ausgemustert", "de"))
         gst, gwort, gfarbe, _ = GES.kurzbewertung(r["nummer"])
         # Mac-App 0.9.3: Flachkopf dezent als „· FT“ hinter dem Akkutyp / flat top subtly as "· FT" after the type
         fk = bool(((self._zusatz or {}).get(r["nummer"]) or {}).get("flachkopf"))
         for j, w in enumerate((r["nummer"], r["bezeichnung"] or "", r["hersteller"] or "",
                                (r["vname"] or "–") + (("  · " + _TX.t("flachkopf.marke")) if fk else ""),
                                _tag(r["datum"]), status, _datum(r["ende"]), r["prog"] or "", kap, gwort)):
            it = _NrItem(w) if j == 0 else QtWidgets.QTableWidgetItem(w)
            # Mac-App 0.9.3: Volltext als Tooltip (falls eine Spalte doch gekürzt ist) / full text as tooltip
            if w:
               it.setToolTip(_T.uebersetzen(w))
            if j == 3 and fk:
               it.setToolTip(_TX.t("flachkopf.marke_tip"))
            if j == 9:
               it.setForeground(QtGui.QColor(gfarbe))
            if r["ausgemustert"]:
               it.setForeground(QtGui.QColor("gray"))
            self.tab.setItem(i, j, it)
         # Spalte „Nächste Ladung“ (nur bei eingeschalteter Ladeerinnerung)
         es = ERI.status(r["nummer"], jetzt, laufend=laufend) if eri_an else None
         it = ERI._SortItem("")
         if es:
            w = {"aus": "aus", "unbekannt": "unbekannt", "ausgemustert": "", "laeuft": _T.t("c_akkudb.laedt_gerade", "de"),
                 "lsd": _T.t("c_akkudb.lsd_pruefung", "de")}.get(
               es["art"], ERI._tag(es["faellig"]))
            # Mac-App 0.9.0: Anzeige in der Programmsprache (sortiert wird über UserRole) / display language
            # (0.9.3: _T kommt aus dem Modulkopf – ein lokaler Import machte _T in ganz laden() lokal)
            # (0.9.3: _T comes from the module head – a local import made _T local in all of laden())
            it.setText(_T.uebersetzen(w))
            it.setData(QtCore.Qt.UserRole, es["faellig"].strftime("%Y%m%d%H%M") if es["faellig"] else "99999999")
            it.setToolTip(" – ".join(_T.uebersetzen(x) for x in (es["text"], es["grund"], es["empfehlung"]) if x))
            if es["art"] == "faellig":
               it.setForeground(QtGui.QColor("#d22"))
            elif es["art"] == "bald":
               it.setForeground(QtGui.QColor("#d80"))
            elif es["art"] in ("aus", "unbekannt", "ausgemustert") or r["ausgemustert"]:
               it.setForeground(QtGui.QColor("gray"))
         self.tab.setItem(i, 10, it)
         # Mac-App 0.8.10: Einsatzort, Zustand %, Ri, Zyklen / place of use, condition %, Ri, cycles
         x = (self._zusatz or {}).get(r["nummer"]) or {}
         ort = x.get("einsatzort") or ""
         if x.get("einsatzgeraet"):
            ort = (ort + " · " if ort else "") + x["einsatzgeraet"]
         for j, (w, sortw) in enumerate(((ort, ort.lower() or "\uffff"),
                                         (("%d %%" % x["zustand_prozent"]) if x.get("zustand_prozent") is not None
                                          else "", x.get("zustand_prozent")),
                                         (("%d" % x["ri_mohm"]) if x.get("ri_mohm") is not None else "", x.get("ri_mohm")),
                                         (str(x.get("zyklen") or 0) if x else "", x.get("zyklen")))):
            it = ERI._SortItem(w)
            it.setData(QtCore.Qt.UserRole, ("%012.2f" % sortw) if isinstance(sortw, (int, float)) else
                       (sortw if isinstance(sortw, str) else "\uffff"))
            if r["ausgemustert"]:
               it.setForeground(QtGui.QColor("gray"))
            self.tab.setItem(i, 11 + j, it)
      self.tab.setSortingEnabled(True)
      self.tab.resizeColumnsToContents()
      self._spalten_mindestens()
      self.verlauf_laden()

   # DE: Mac-App 0.9.3: höchste Breite einer Spalte beim Verbreitern (lange Bezeichnungen rollen sonst zu weit).
   # EN: Mac app 0.9.3: largest width of a column when widening (long names would scroll too far otherwise).
   SPALTE_MAX = 420

   def _spalten_mindestens(self):
      """Mac-App 0.9.3: Spalten mindestens so breit wie ihr Inhalt (bis SPALTE_MAX) – auch nach dem Wiederherstellen
      gemerkter Spaltenbreiten (die stammten oft von einer leeren Liste: Status „in …“, Gesundheit „noch keine …“).
      0.9.3: columns at least as wide as their content (up to SPALTE_MAX) – also after stored column widths were
      restored (those often came from an empty list: status "in …", health "noch keine …")."""
      try:
         t, kopf = self.tab, self.tab.horizontalHeader()
         reserve = self._spalten_reserve()
         for c in range(t.columnCount()):
            if t.isColumnHidden(c):
               continue
            noetig = min(max(t.sizeHintForColumn(c) + reserve, kopf.sectionSizeHint(c)), self.SPALTE_MAX)
            if t.columnWidth(c) < noetig:
               t.setColumnWidth(c, noetig)
      except RuntimeError:
         pass

   def _spalten_reserve(self):
      """Mac-App 0.9.3 (B3, Windows-Test): Zuschlag je Spalte zur Inhaltsbreite. Der Windows-11-Stil zeichnet in
      jeder Zelle der gewählten Zeile links einen farbigen Randstrich mit Innenabstand, den sizeHintForColumn nicht
      mitrechnet – Status „in …“, Gesundheit „noch keine …“. Zwei Zeichenbreiten „M“ (mindestens 16 Pixel) reichen
      in allen Stilen. / 0.9.3 (B3, Windows test): allowance per column on top of the content width. The Windows 11
      style draws a coloured bar with padding at the left of each cell of the selected row, which sizeHintForColumn
      does not include. Two "M" widths (at least 16 px) suffice in all styles."""
      return max(16, 2 * self.tab.fontMetrics().horizontalAdvance("M"))

   def showEvent(self, ev):
      """Mac-App 0.9.3: nach dem Wiederherstellen der gemerkten Spaltenbreiten (läuft per Zeitgeber nach dem Zeigen)
      die Spalten auf ihren Inhalt verbreitern. / after the stored column widths were restored (timer after showing)
      widen the columns to their content."""
      super().showEvent(ev)
      QtCore.QTimer.singleShot(0, self._spalten_mindestens)
      QtCore.QTimer.singleShot(300, self._spalten_mindestens)

   # ------------------------------------------------------------------ Mac-App 0.8.10: Filter / filters
   _FILTER_FELDER = ("chemie", "zustand", "faellig", "im_geraet", "einsatzort")

   def _filterzeile(self):
      """Baut die Filterzeile (Chemie, Bauform, Zustand …) und stellt die gemerkten Werte wieder her.
      builds the filter row (chemistry, size, state …) and restores the stored values."""
      h = QtWidgets.QHBoxLayout()
      h.addWidget(QtWidgets.QLabel(_T.t("liste.filter") + ":"))
      self.f_chemie = QtWidgets.QComboBox(); self.f_chemie.addItem(_T.t("liste.f_chemie") + ": " + _T.t("liste.alle"), "")
      from .alccore import dict_akku_typ
      for code, name in sorted(dict_akku_typ.items(), key=lambda kv: kv[1].lower()):
         self.f_chemie.addItem(name, name)
      self.f_zustand = QtWidgets.QComboBox()
      for d, k in (("", "liste.alle"), ("g0", "gesundheit.g0"), ("g1", "gesundheit.g1"), ("g2", "gesundheit.g2"),
                   ("g3", "gesundheit.g3"), ("keine", "gesundheit.keine_daten")):
         self.f_zustand.addItem((_T.t("liste.f_zustand") + ": " if not d else "") + _T.t(k), d)
      self.f_faellig = QtWidgets.QComboBox()
      for d, k in (("", "liste.alle"), ("ja", "liste.f_faellig_ja"), ("ueberfaellig", "liste.f_ueberfaellig"),
                   ("bald", "liste.f_bald")):
         self.f_faellig.addItem((_T.t("liste.f_faellig") + ": " if not d else "") + _T.t(k), d)
      self.f_im_geraet = QtWidgets.QComboBox()
      for d, k in (("", "liste.alle"), ("ladegeraet", "liste.f_im_ladegeraet"), ("einsatz", "liste.f_im_einsatz"),
                   ("frei", "liste.f_frei")):
         self.f_im_geraet.addItem((_T.t("liste.f_im_geraet") + ": " if not d else "") + _T.t(k), d)
      self.f_einsatzort = QtWidgets.QComboBox(); self.f_einsatzort.setEditable(True)
      self.f_einsatzort.setMinimumWidth(180)
      self.f_einsatzort.lineEdit().setPlaceholderText(_T.t("liste.f_einsatzort"))
      self.f_einsatzort.addItem("", "")
      self.f_einsatzort.addItem(_T.t("liste.f_ohne_einsatzort"), "-")
      try:
         from . import akkuliste as AL
         for o in AL.einsatzorte()[:100]:
            self.f_einsatzort.addItem(o, o)
      except Exception:
         _plog.debug("AkkusDialog._filterzeile: Einsatzorte fehlen nur in der Auswahlliste", exc_info=True)
      gemerkt = {}
      try:
         gemerkt = json.loads(ALCCONFIG.get("pyalc7t", "akkuliste_filter", "{}") or "{}")
      except (ValueError, TypeError):
         _plog.debug("AkkusDialog._filterzeile", exc_info=True)
         gemerkt = {}
      for n in self._FILTER_FELDER:
         cb = getattr(self, "f_" + n)
         w = str(gemerkt.get(n) or "")
         i = cb.findData(w)
         if i >= 0:
            cb.setCurrentIndex(i)
         elif n == "einsatzort" and w:
            cb.setEditText(w)
         if n == "einsatzort":
            cb.editTextChanged.connect(self._filter_geaendert)
         cb.currentIndexChanged.connect(self._filter_geaendert)
         h.addWidget(cb)
      b = QtWidgets.QPushButton(_T.t("knopf.filter_zuruecksetzen")); b.clicked.connect(self._filter_zuruecksetzen)
      h.addWidget(b)
      h.addStretch(1)
      b = QtWidgets.QPushButton(_T.t("einsatzort.wo_ist").replace("…?", "").strip() + " …")
      b.setToolTip(_T.t("einsatzort.wo_ist") + " / " + _T.t("einsatzort.was_steckt"))
      b.clicked.connect(self._wo_steckt); h.addWidget(b)
      b = QtWidgets.QPushButton(_T.t("nav.typsuche") + " …"); b.clicked.connect(self._typsuche); h.addWidget(b)
      return h

   def _filter_werte(self):
      """Die gesetzten Filter als dict (leere fehlen). / the set filters as a dict (empty ones are left out)."""
      d = {}
      for n in self._FILTER_FELDER:
         cb = getattr(self, "f_" + n, None)
         if cb is None:
            continue
         if n == "einsatzort":
            w = cb.currentData() if cb.currentText() == cb.itemText(cb.currentIndex()) else cb.currentText().strip()
            w = w if w is not None else cb.currentText().strip()
         else:
            w = cb.currentData()
         if w:
            d[n] = str(w)
      return d

   def _filter_geaendert(self, *a):
      """Merkt die Filter in der Einstellung und lädt die Liste neu. / stores the filters in the settings and reloads the list."""
      try:
         ALCCONFIG.put("pyalc7t", "akkuliste_filter", json.dumps(self._filter_werte(), ensure_ascii=False))
      except Exception:
         pass
      self.laden()

   def _filter_zuruecksetzen(self):
      """Setzt alle Filter auf „alle“ zurück. / resets all filters to "all"."""
      for n in self._FILTER_FELDER:
         cb = getattr(self, "f_" + n)
         cb.blockSignals(True); cb.setCurrentIndex(0)
         if n == "einsatzort":
            cb.setEditText("")
         cb.blockSignals(False)
      self._filter_geaendert()

   def _typsuche(self):
      from . import typsuche_dialog
      typsuche_dialog.TypsucheDialog(self).exec()

   def _wo_steckt(self):
      """Öffnet „Wo steckt …?“ und springt zum gefundenen Akku. / opens "where is …?" and jumps to the found battery."""
      from . import typsuche_dialog
      nr = typsuche_dialog.wo_steckt(self, self.gewaehlt() or "")
      if nr:
         for r in range(self.tab.rowCount()):
            if self.tab.item(r, 0).text() == nr:
               self.tab.selectRow(r); self.tab.scrollToItem(self.tab.item(r, 0)); break

   def faellige(self):
      """Zeigt die fälligen Pflege-Erinnerungen. / shows the due care reminders."""
      from . import erinnerung as ERI
      d = ERI.FaelligDialog(self)
      d.exec()
      if d.ergebnis == "schnellstart":
         self.accept()
         return
      self.laden()
      if d.ergebnis and d.ergebnis.startswith("akku:"):
         nr = d.ergebnis[5:]
         if not self.auch_aus.isChecked():
            self.auch_aus.setChecked(True)
         for r in range(self.tab.rowCount()):
            if self.tab.item(r, 0).text() == nr:
               self.tab.selectRow(r); self.tab.scrollToItem(self.tab.item(r, 0)); break

   def messung_zuordnen(self):
      """Ordnet dem gewählten Akku eine fertige Meßdatei zu (laufende Messungen ausgenommen).
      assigns a finished measurement file to the selected battery (running measurements excluded)."""
      nr = self.gewaehlt()
      if not nr:
         QtWidgets.QMessageBox.information(self, _T.t("c_akkudb.zuordnen_knopf"), _T.t("c_akkudb.akku_zuerst_waehlen")); return
      laufend = ()
      try:
         from .alccore import KSTAT_AKTIV
         alc = getattr(self.parent(), "alc7t", None) or _ALC[0]
         laufend = tuple(k for k, kan in alc.kanaele.items() if getattr(kan, _T.kennung("Aufz"), False))
      except Exception:
         _plog.exception("AkkusDialog.messung_zuordnen: laufende Kanäle bleiben leer")
      if MessungZuordnen(self, nr, laufend).exec():
         self.laden()

   def _ges_link(self, url):
      """Link der Akku-Seite öffnen: Datenblatt im Browser bzw. lokales PDF (nur innerhalb des Basisordners).
      open a link of the battery page: data sheet in the browser or a local PDF (only inside the base folder)."""
      from . import akkukatalog
      sch = url.scheme().lower()
      if sch == "file":
         basis = akkukatalog.datenblatt_basis()
         pfad = os.path.realpath(url.toLocalFile())
         if not basis or not pfad.startswith(os.path.realpath(basis) + os.sep) or not os.path.isfile(pfad):
            return
      elif sch not in ("http", "https"):
         return
      QtGui.QDesktopServices.openUrl(url)

   def pflege_starten(self):
      """Startet eine Pflege (Auffrischen) für den gewählten Akku. / starts a care cycle (refresh) for the selected battery."""
      from . import pflege as PFL
      nr = self.gewaehlt()
      alc = _ALC[0]
      if not nr or alc is None:
         return
      if PFL.laufende_pflege(nr):
         QtWidgets.QMessageBox.information(self, _T.t("c_akkudb.pflege_titel"), _T.t("c_akkudb.pflege_laeuft", nr=nr)); return
      if PFL.PflegeStart(nr, alc, self).exec():
         self.verlauf_laden()

   def lsd_bestimmen(self):
      """Startet die LSD-Prüfung (Selbstentladung) für den gewählten Akku. / starts the LSD test (self-discharge) for the selected battery."""
      from . import lsd as LSD
      nr = self.gewaehlt()
      if not nr:
         return
      LSD.start_dialog(nr, self)
      self.laden()

   def se_messen(self):
      """Startet die Messung der Selbstentladung für den gewählten Akku. / starts the self-discharge measurement for the selected battery."""
      from . import lsd as LSD
      nr = self.gewaehlt()
      if not nr:
         return
      LSD.start_dialog(nr, self, "selbstentladung")
      self.laden()

   def vergleichen(self):
      """Öffnet den Vergleich mit Akkus des gleichen Typs. / opens the comparison with batteries of the same type."""
      from . import vergleich
      nr = self.gewaehlt()
      a = akku(nr) if nr else None
      vergleich.Dialog(self, a["vorlage_id"] if a is not None else None).exec()

   def auswertung(self):
      from . import auswertung_dialog
      return auswertung_dialog.oeffnen(self, self.gewaehlt())

   def hand_vorgang(self):
      """Mac-App 0.9.4: Vorgang von Hand eintragen (Geräte ohne nutzbare Schnittstelle). / enter a run by hand."""
      from . import handeingabe_dialog as HD
      if HD.vorgang_eintragen(self, self.gewaehlt() or ""):
         self.verlauf_laden()

   def hand_ri(self):
      """Mac-App 0.9.4: Innenwiderstand von Hand (Vierleiter) eintragen. / enter internal resistance by hand."""
      from . import handeingabe_dialog as HD
      if HD.ri_eintragen(self, self.gewaehlt() or ""):
         self.verlauf_laden()

   def erstaufnahme(self):
      """Startet die Erstaufnahme (Eingangsmessung) für den gewählten Akku. / starts the initial intake measurement for the selected battery."""
      nr = self.gewaehlt()
      if not nr:
         return
      from . import erstaufnahme_dialog
      if erstaufnahme_dialog.ErstaufnahmeDialog(self, nr).exec():
         self.verlauf_laden()

   def pflege_abbrechen(self):
      """Bricht die laufende Pflege des gewählten Akkus nach Rückfrage ab. / aborts the running care cycle of the selected battery after asking."""
      from . import pflege as PFL
      nr = self.gewaehlt(); d = PFL.laufende_pflege(nr) if nr else None
      if not d:
         return
      if QtWidgets.QMessageBox.question(self, _T.t("c_akkudb.pflege_titel"), _T.t("c_akkudb.pflege_abbrechen_frage", nr=nr, kanal=d["kanal"])) \
            == QtWidgets.QMessageBox.Yes:
         PFL.abbrechen(d["kanal"]); self.verlauf_laden()

   def gewaehlt(self):
      """Nummer des markierten Akkus oder None. / number of the selected battery, or None."""
      r = self.tab.currentRow()
      if r < 0 or not self.tab.selectedItems():
         return None
      return self.tab.item(r, 0).text()

   def notiz_speichern(self):
      """Schreibt die Notiz ins Logbuch des gewählten Akkus. / writes the note into the log of the selected battery."""
      nr = self.gewaehlt(); t = self.notiz.text().strip()
      if not nr or not t:
         return
      ereignis(nr, None, "notiz", t)
      self.notiz.clear(); self.logbuch_laden(nr)

   def logbuch_laden(self, nr):
      """Füllt die Logbuch-Tabelle für den Akku nr. / fills the log table for battery nr."""
      self.log.setRowCount(0)
      if not nr:
         return
      with db() as c:
         rows = c.execute("SELECT * FROM logbuch WHERE nummer=? ORDER BY id DESC", (nr,)).fetchall()
      namen = {a_: _T.t("c_akkudb.lb_art_" + a_) for a_ in ("start", "aufzeichnung", "phase", "info", "warnung",
                                                            "ende", "notiz", "pflege")}
      namen["lsd"] = _T.t("c_akkudb.lsd_pruefung")
      farben = {"warnung": QtGui.QColor(220, 40, 40, 90), "ende": QtGui.QColor(40, 170, 70, 60),
                "start": QtGui.QColor(240, 200, 0, 60), "notiz": QtGui.QColor(70, 130, 220, 50),
                "phase": QtGui.QColor(128, 128, 128, 35), "pflege": QtGui.QColor(60, 110, 230, 45),
                "lsd": QtGui.QColor(150, 80, 200, 45)}
      self.log.setSortingEnabled(False)
      self.log.setRowCount(len(rows))
      for i, r in enumerate(rows):
         try:
            zeit = datetime.datetime.strptime(r["zeit"], "%Y-%m-%d %H:%M:%S").strftime("%d.%m.%Y %H:%M:%S")
         except (ValueError, TypeError, IndexError):
            zeit = r["zeit"]
         g = r["geraet"] if "geraet" in r.keys() else 1
         for j, w in enumerate((zeit, kanal_text(r["kanal"], g), namen.get(r["art"], r["art"]), r["text"])):
            it = QtWidgets.QTableWidgetItem(w)
            if r["art"] in farben:
               it.setBackground(farben[r["art"]])
            self.log.setItem(i, j, it)
      self.log.resizeColumnsToContents()
      self.log.resizeRowsToContents()

   def verlauf_laden(self):
      """Füllt Verlauf (Vorgänge) und Logbuch des gewählten Akkus. / fills the history (runs) and log of the selected battery."""
      nr = self.gewaehlt()
      self.ver.setRowCount(0)
      self.logbuch_laden(nr)
      from . import pflege as PFL
      from . import erinnerung as ERI
      from . import lsd as LSD
      from . import lebenslauf as LL
      from . import einsatz as EIN
      from . import verlauf as VER
      def teil(modul):
         # ein fehlerhafter Baustein darf die Seite nicht verhindern / a broken part must not block the page
         try:
            return modul.html(nr)
         except Exception:
            _plog.exception("AkkusDialog.verlauf_laden.teil: Verlaufsabschnitt verschwindet still")
            return ""
      from . import sollist as SOI
      # Mac-App 0.7.0: Erstaufnahme (auffällig → Reklamationshinweis) und Gast-Kennzeichen ganz oben
      # 0.7.0: first check-in (needs attention → claim hint) and guest mark at the top
      oben = ""
      if nr:
         try:
            from . import lotse as LOT
            oben = LOT.erstaufnahme_html(nr)
         except Exception:
            _plog.debug("AkkusDialog.verlauf_laden: Zusatzabschnitt Erstaufnahme", exc_info=True)
            oben = ""
         try:
            from . import gast as GAST
            if GAST.ist_gast(nr):
               a = akku(nr)
               von = a["besitzer"] if a is not None and "besitzer" in a.keys() and a["besitzer"] else ""
               oben = ("<p style='background:#eef3fa;padding:4px'>%s</p>" % (
                  _T.t("c_akkudb.gast_hinweis_von", besitzer=von) if von else _T.t("c_akkudb.gast_hinweis"))) + oben
         except Exception:
            _plog.debug("AkkusDialog.verlauf_laden: Gast-Hinweis fehlt still", exc_info=True)
      from . import handeingabe as HAND           # Mac-App 0.9.4: Ri von Hand getrennt / manual Ri separately
      self.ges.setHtml(oben + GES.html(nr, PFL.html(nr) + ERI.html(nr) + LSD.html(nr) + teil(VER) + teil(HAND.ri_teil) + teil(SOI) + teil(LL) + teil(EIN))
                       if nr else "<p style='color:gray'>%s</p>" % _T.t("c_akkudb.akku_oben_waehlen"))
      self.erst_los.setEnabled(bool(nr))
      self.ausw_los.setEnabled(bool(nr))
      self.ri_los.setEnabled(bool(nr))           # Mac-App 0.9.4
      self.pflege_los.setEnabled(bool(nr))
      self.lsd_los.setVisible(LSD.eingeschaltet())
      self.lsd_los.setEnabled(bool(nr) and LSD.laufend(nr) is None)
      self.se_los.setVisible(LSD.eingeschaltet())
      self.se_los.setEnabled(bool(nr) and LSD.laufend(nr) is None)
      self.vgl_los.setEnabled(bool(nr))
      self.pflege_stop.setVisible(bool(nr) and PFL.laufende_pflege(nr) is not None)
      if not nr:
         return
      with db() as c:
         rows = c.execute("SELECT * FROM vorgaenge WHERE nummer=? ORDER BY id DESC", (nr,)).fetchall()
      self.verlauf = rows
      self.ver.setSortingEnabled(False)
      self.ver.setRowCount(len(rows))
      from . import kurvenachse as KA
      for i, r in enumerate(rows):
         f = lambda x, e: ("%s %s" % (_zahl(x, 3), e)) if x else ""
         # Mac-App 0.9.1: Umax nur aus Punkten unter Last (ohne Leerlauf-/Abklemmspitzen) aus der Meßdatei
         # Mac app 0.9.1: Umax from load points only (without no-load/disconnect spikes), from the file
         umax = r["umax"]
         dp = r["deltapeak"]
         if r["messdatei"] and os.path.exists(r["messdatei"]):
            kw = KA.kennwerte_datei(r["messdatei"])
            if kw and kw["n_last"]:
               umax = kw["umax"]
               # Mac-App 0.9.2: ältere Datensätze mit Spitze im Delta-Peak (Vorgang 12: 16,4 V) gedeckelt zeigen
               # 0.9.2: show older records with a spike in the delta peak capped
               if dp:
                  dp = min(dp, max(0.0, kw["umax"] - kw["umin"]))
         werte = (_datum(r["ende"]), kanal_text(r["kanal"], r["geraet"] if "geraet" in r.keys() else 1),
                  _PN094_anzeige(r["programm"]), f(r["geladen"], "Ah"),
                  f(r["entladen"], "Ah"), f(umax, "V"), f(dp, "V"), _vorgang_ergebnis(r))
         # Mac-App 0.9.4: Handvorgänge klar gekennzeichnet (Gerät/Schacht, „von Hand“, Kapazität zählt?)
         # 0.9.4: manual runs clearly marked (device/slot, "by hand", does the capacity count?)
         from . import handeingabe as HAND
         if HAND.ist_hand(r):
            werte = (werte[0], HAND.anzeige_geraet(r), werte[2], werte[3], werte[4], "", "", HAND.anzeige_ergebnis(r))
         hinweis = _vorgang_hinweis(r)
         for j, w in enumerate(werte):
            it = QtWidgets.QTableWidgetItem(w)
            it.setData(QtCore.Qt.UserRole, r["messdatei"])
            if hinweis is not None and j == len(werte) - 1:
               it.setToolTip(hinweis.text())          # Mac-App 0.9.1: ausführlicher Hinweis / full hint
            self.ver.setItem(i, j, it)
      self.ver.resizeColumnsToContents()

   def kurve_zeigen(self, idx):
      """Doppelklick im Verlauf: zeigt die Kurve der Meßdatei. / double click in the history: shows the curve of the measurement file."""
      if not idx.isValid():
         return
      pfad = self.ver.item(idx.row(), 0).data(QtCore.Qt.UserRole)
      if not pfad or not os.path.exists(pfad):
         QtWidgets.QMessageBox.information(self, _T.t("c_akkudb.kurve_titel"), _T.t("c_akkudb.keine_messdatei")); return
      KurveDialog(pfad, self).exec()

   def messdatei_zeigen(self, idx):
      """Zeigt die Meßdatei des Vorgangs im Dateisystem. / reveals the measurement file of the run in the file system."""
      if not idx.isValid():
         return
      pfad = self.ver.item(idx.row(), 0).data(QtCore.Qt.UserRole)
      if pfad and os.path.exists(pfad):
         plattform.im_dateimanager_zeigen(pfad)   # Mac-App: Finder/Explorer/Dateimanager
      else:
         QtWidgets.QMessageBox.information(self, _T.t("c_akkudb.messdatei_titel"), _T.t("c_akkudb.keine_messdatei"))

   def neu(self):
      """Legt einen neuen Akku an (Hinweis, wenn noch kein Akkutyp existiert). / creates a new battery (hint if no battery type exists yet)."""
      if not vorlagen():
         QtWidgets.QMessageBox.information(self, _T.t("c_akkudb.akku_titel"), _T.t("c_akkudb.zuerst_typ_anlegen"))
      d = AkkuBearbeiten(self)
      if d.exec():
         self.laden()
         # Mac-App 0.7.0: „Etikett drucken?“ nach dem Anlegen / "print label?" after creating
         try:
            from . import etiketten_bauform_dialog
            etiketten_bauform_dialog.nach_anlegen(self, getattr(d, "ergebnis", None))
         except Exception as e:
            print(_T.t("c_akkudb.etikett_nach_anlegen", fehler=e), file=__import__("sys").stderr)

   def bearbeiten(self, *a):
      """Öffnet den gewählten Akku zum Bearbeiten. / opens the selected battery for editing."""
      nr = self.gewaehlt()
      if nr and AkkuBearbeiten(self, nr).exec():
         self.laden()

   def loeschen(self):
      """Löscht den gewählten Akku nach Rückfrage. / deletes the selected battery after asking."""
      nr = self.gewaehlt()
      if not nr:
         return
      if QtWidgets.QMessageBox.question(self, _T.t("c_akkudb.akku_titel"), _T.t("c_akkudb.loeschen_frage", nr=nr)) != QtWidgets.QMessageBox.Yes:
         return
      from . import lsd as LSD
      r = LSD.laufend(nr)
      if r is not None:
         LSD.abbrechen(r["id"], _T.t("c_akkudb.akku_geloescht", "de"))
      with db() as c:
         c.execute("DELETE FROM lsd_pruefung WHERE nummer=?", (nr,))
         c.execute("DELETE FROM einsatz WHERE nummer=?", (nr,))
         c.execute("DELETE FROM vorgaenge WHERE nummer=?", (nr,))
         c.execute("DELETE FROM ri_messungen WHERE nummer=?", (nr,))     # Mac-App 0.9.4
         c.execute("DELETE FROM hand_offen WHERE nummer=?", (nr,))       # Mac-App 0.9.4
         c.execute("DELETE FROM akkus WHERE nummer=?", (nr,))
      self.laden()


# --------------------------------------------------------------------------- Schnellstart
class Schnellstart(QtWidgets.QGroupBox):
   """Leiste im Hauptfenster: Kanal + Akkunummer + Funktion → Starten.
   bar in the main window: channel + battery number + function → start."""

   def __init__(self, alc7t):
      """Baut die Felder der Leiste auf (Kanal, Nummer mit Vorschlägen, Funktion, Profil). / builds the fields of the bar (channel, number with suggestions, function, profile)."""
      super().__init__(_T.t("c_akkudb.schnellstart"))
      self.alc7t = alc7t
      lay = QtWidgets.QGridLayout(self)
      self.kanal = QtWidgets.QComboBox()
      self.kanaele_laden()
      self.nummer = QtWidgets.QLineEdit(); self.nummer.setPlaceholderText(_T.t("c_akkudb.schnell_nr_tip"))
      akku_vervollstaendiger(self.nummer)
      self.nummer.setMaximumWidth(170)
      self.nummer.textChanged.connect(self.info)
      self.nummer.returnPressed.connect(lambda: self.funktion.setFocus())
      self.funktion = QtWidgets.QComboBox()
      self._programme_laden()
      self.profil = QtWidgets.QComboBox()
      self.profil.addItem(_T.t("c_akkudb.profil_typ"), None)
      for k, n in EMP.PROFILE:
         # Profilnamen sind deutsch (EMP.PROFILE); die Anzeige übersetzt qt_sprache / German names, qt_sprache translates
         self.profil.addItem(n.replace(_T.t("c_akkudb.profil_auto_praefix", "de"), "")
                             .replace(_T.t("c_akkudb.profil_unten", "de"), ""), k)
      self.profil.setToolTip(_T.t("c_akkudb.profil_tip"))
      self.profil.currentIndexChanged.connect(self.info)
      self.kanal.currentIndexChanged.connect(self._kanal_von_hand)
      self.kanal_auto = True
      self.start = QtWidgets.QPushButton(_T.t("c_akkudb.start_knopf"))
      self.start.clicked.connect(self.starten)
      self.infotext = QtWidgets.QLabel(_T.t("c_akkudb.nr_eingeben"))
      self.infotext.setTextFormat(QtCore.Qt.RichText)
      self.infotext.setWordWrap(True)
      lay.addWidget(self.kanal, 0, 0)
      lay.addWidget(self.nummer, 0, 1)
      lay.addWidget(self.funktion, 0, 2)
      lay.addWidget(self.profil, 0, 3)
      lay.addWidget(self.start, 0, 4)
      lay.addWidget(hilfeknopf(self, "schnellstart"), 0, 5)
      lay.addWidget(self.infotext, 1, 0, 1, 5)
      # Mac-App 0.9.4: Verpolungs-Hinweis je Gerät und Kanal (merkmale.verpol_hinweis), folgt der Kanalwahl
      # 0.9.4: reverse-polarity note per device and channel, follows the channel selection
      self.polung = QtWidgets.QLabel()
      self.polung.setWordWrap(True)
      lay.addWidget(self.polung, 2, 0, 1, 6)
      lay.setColumnStretch(5, 1)
      self.akku = None
      self._polung_zeigen()

   def kanaele_laden(self):
      """Kanalauswahl neu füllen (Daten = Kanalschlüssel, Text = kanal.titel); nach Geräteänderung aufrufen.
      Refill the channel selection (data = channel key, text = kanal.titel); call after device changes."""
      alt = self.kanal.currentData()
      self._setze_kanal = True
      self.kanal.blockSignals(True)
      self.kanal.clear()
      for schl, titel in kanal_auswahl(self.alc7t):
         self.kanal.addItem(titel, schl)
      i = self.kanal.findData(alt)
      self.kanal.setCurrentIndex(i if i >= 0 else 0)
      self.kanal.blockSignals(False)
      self._setze_kanal = False
      if hasattr(self, "funktion"):
         self._programme_laden()
      if hasattr(self, "polung"):
         self._polung_zeigen()

   def _polung_zeigen(self):
      """Mac-App 0.9.4: Hinweis vor Verpolung für Gerät und Kanal der Auswahl (rot, solange kein Verpolschutz belegt
      ist). / 0.9.4: reverse-polarity note for the selected device and channel (red unless protection is documented)."""
      from . import merkmale as _MK094
      k = self._kanal_obj()
      geraet = getattr(getattr(getattr(k, "alc7t", None), "commobject", None), "b", None)
      kanal = getattr(k, "kanalnummer", None)
      text, deutlich = _MK094.verpol_hinweis(geraet, kanal)
      self.polung.setText(text)
      self.polung.setStyleSheet("color: #c33" if deutlich else "color: gray")

   def _kanal_obj(self):
      """Das Kanalobjekt zum gewählten Kanal oder None. / the channel object for the selected channel, or None."""
      try:
         return self.alc7t.kanaele[self.kanal.currentData()]
      except (KeyError, AttributeError):
         _plog.debug("Schnellstart._kanal_obj", exc_info=True)
         return None

   def _programme_laden(self):
      """Programmauswahl auf das beschränken, was das Gerät des gewählten Kanals kann.
      Restrict program selection to what the selected channel's device supports."""
      k = self._kanal_obj()
      info = getattr(getattr(k, "alc7t", None), "info", None)
      erlaubt = getattr(info, "programme", None)
      alt = self.funktion.currentData()
      self.funktion.blockSignals(True)
      self.funktion.clear()
      for p, n in PROGRAMME:
         if erlaubt is None and p in (PROG_WARTUNG, PROG_FORMIEREN):
            continue                 # ohne Geräteangabe: nur die ALC-7000-Programme / without info: ALC 7000 only
         if erlaubt is not None and p not in erlaubt:
            continue
         # Mac-App 0.9.4: herstellerneutraler Name mit Bezeichnung am Gerät, Beschreibung als Tooltip
         # 0.9.4: neutral name with the device's name, description as tooltip
         from . import programmnamen as _PN094
         _b094 = getattr(getattr(getattr(k, "alc7t", None), "commobject", None), "b", None)
         self.funktion.addItem(_PN094.anzeige(_b094, p), p)
         self.funktion.setItemData(self.funktion.count() - 1, _PN094.tipp(_b094, p), QtCore.Qt.ToolTipRole)
      i = self.funktion.findData(alt)
      self.funktion.setCurrentIndex(i if i >= 0 else 0)
      self.funktion.blockSignals(False)

   def _kanal_von_hand(self, *a):
      """Kanal von Hand gewählt: keine automatische Kanalwahl mehr bis zum nächsten Start.
      channel chosen by hand: no automatic channel choice until the next start."""
      if not getattr(self, "_setze_kanal", False):
         self.kanal_auto = False
      self._programme_laden()
      self._polung_zeigen()
      self.info()

   def info(self, *a):
      """Zeigt Kurzinfo und Stromempfehlung zum Akku; wählt ggf. selbst den besten freien Kanal.
      shows the short info and current recommendation for the battery; may pick the best free channel itself."""
      nr = self.nummer.text().strip()
      if not nr:
         self.akku = None; self.infotext.setText(_T.t("c_akkudb.nr_eingeben")); return
      self.akku, text = akku_kurzinfo(nr)
      if self.akku is not None and self.akku["vorlage_id"] is not None and self.akku["vname"] is not None:
         prof = self.profil.currentData()
         if self.kanal_auto:
            best = EMP.bester_kanal(self.akku, self.alc7t, prof)
            if best and best != self.kanal.currentData() and self.kanal.findData(best) >= 0:
               self._setze_kanal = True
               self.kanal.setCurrentIndex(self.kanal.findData(best))
               self._setze_kanal = False
               self._programme_laden()
               self._polung_zeigen()
         k = self.kanal.currentData()
         e = EMP.empfehlen(self.akku, k, self.alc7t, prof)
         text += "<br>%s<br><span style='color:gray'>%s</span>" % (
            _T.t("c_akkudb.info_empf", kanal=self.kanal.currentText(), laden=EMP._z(e["ilad"]), entladen=EMP._z(e["ientl"]),
                 grund=e["grund"], hinweise=("; " + "; ".join(e["hinweise"])) if e["hinweise"] else ""),
            _T.t("c_akkudb.info_uebersicht", liste=EMP.uebersicht(self.akku, self.alc7t, prof)))
      self.infotext.setText(text)

   def starten(self):
      """Prüft alles (erfaßt, ausgemustert, LSD, Verbindung, Akkutyp, Kanal frei, genug Strom) und startet dann
      in Schritten: ggf. stoppen → programmieren → Programm einstellen → starten (Rückrufe, das Gerät ist langsam).
      checks everything (recorded, retired, LSD, connection, battery type, channel free, enough current), then starts
      in steps: stop if needed → program → set program → start (callbacks, the device is slow)."""
      nr = self.nummer.text().strip()
      self.info()
      if self.akku is None:
         if nr and QtWidgets.QMessageBox.question(self, _T.t("c_akkudb.schnellstart"),
               _T.t("c_akkudb.nicht_erfasst_frage", nr=nr)) == QtWidgets.QMessageBox.Yes:
            d = AkkuBearbeiten(self); d.nummer.setText(nr)
            if d.exec():
               self.info()
         return
      if self.akku["ausgemustert"] and QtWidgets.QMessageBox.question(self, _T.t("c_akkudb.schnellstart"),
            _T.t("c_akkudb.ausgemustert_frage", nr=nr)) != QtWidgets.QMessageBox.Yes:
         return
      if self.akku["vorlage_id"] is None or self.akku["vname"] is None:
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.schnellstart"), _T.t("c_akkudb.kein_typ_zugeordnet")); return
      # laufende LSD-Prüfung nicht versehentlich verfälschen
      from . import lsd as LSD
      warn = LSD.stoert(self.akku["nummer"], PROGNAME.get(self.funktion.currentData(), ""))
      if warn and QtWidgets.QMessageBox.question(self, _T.t("c_akkudb.schnellstart_lsd"), warn,
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No) != QtWidgets.QMessageBox.Yes:
         return
      k = self._kanal_obj()
      if k is None:
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.schnellstart"), _T.t("c_akkudb.kein_kanal")); return
      geraet = getattr(k, "alc7t", None) or self.alc7t
      gname = getattr(geraet, "name", "") or getattr(getattr(geraet, "info", None), "name", "") or "ALC 7000"
      if getattr(geraet, "status", None) != STAT_ENABLED:
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.schnellstart"), _T.t("c_akkudb.keine_verbindung", geraet=gname)); return
      # Akkutyp muß vom Gerät unterstützt werden / battery type must be supported by the device
      typen = getattr(getattr(geraet, "info", None), "akkutypen", None)
      if typen is not None and self.akku["akkutyp"] not in typen:
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.schnellstart"), _T.t("c_akkudb.typ_nicht_ladbar", geraet=gname,
               typ=dict_akku_typ.get(self.akku["akkutyp"], "?"))); return
      ktitel = getattr(k, "titel", None) or _T.t("c_akkudb.kanal_n", n=k.kanalnummer)
      erst_stoppen = False
      if k.KanStatus == KSTAT_AKTIV and not EMP.belegt(k):
         # Gerät meldet „aktiv“, aber ohne Akku und ohne Aufzeichnung: erst stoppen, dann neu starten
         if QtWidgets.QMessageBox.question(self, _T.t("c_akkudb.schnellstart"),
               _T.t("c_akkudb.aktiv_ohne_akku", titel=ktitel, nr=nr)) != QtWidgets.QMessageBox.Yes:
            return
         erst_stoppen = True
      elif k.KanStatus == KSTAT_AKTIV:
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.schnellstart"), _T.t("c_akkudb.laeuft_beenden", titel=ktitel)); return
      # DE: Mac-App 0.9.3.1: gemeinsame Endstufe (Gerätebeschreibung endstufen_paare): lädt der Partner, startet der
      #     Kanal und wartet (das Gerät bedient ihn danach, Kachel „wartet“). Ist der Partner fertig, rückt er nie
      #     nach → Rückfrage, Partner beenden, Hinweis „Akku aus dem Partner entnehmen“.
      # EN: 0.9.3.1: shared output stage (device description endstufen_paare): if the partner charges, the channel
      #     starts and waits (the device serves it afterwards, tile "waiting"). If the partner has finished it never
      #     moves up → question, end the partner, note "remove the battery from the partner".
      from . import texte as _TX
      # Mac-App 0.9.3.1: offener Plan eines anderen Akkus auf diesem Kanal/Partner → Rückfrage / plan conflict
      from . import lotse_dialog as _LD
      if not _LD.plan_konflikt_fragen(self, k, nr):
         return
      partner, part_art = EMP.ladeteil_lage(k)
      ptitel = (getattr(partner, "titel", None) or _T.t("c_akkudb.kanal_n", n=partner.kanalnummer)) if partner is not None else ""
      zusatz = ""
      if part_art == "fertig":
         schl = "lotse_dlg.partner_frage" if partner.AkStatus == AKSTAT_AKKU_VOLL else "lotse_dlg.partner_frage_aktiv"
         if QtWidgets.QMessageBox.question(self, _T.t("c_akkudb.schnellstart"), _TX.t(schl, titel=ktitel, partner=ptitel)) \
               != QtWidgets.QMessageBox.Yes:
            return
         zusatz = " " + _TX.t("lotse_dlg.entnehmen", partner=ptitel)
      elif part_art == "laeuft":
         zusatz = " " + _TX.t("kachel0931.wartet_text", titel=ktitel, partner=ptitel) + "."
      else:
         partner = None
      a = self.akku
      e = EMP.empfehlen(a, getattr(k, "schluessel", k.kanalnummer), self.alc7t, self.profil.currentData())
      if e["ilad"] < 0.05 or e["ientl"] < 0.05:
         QtWidgets.QMessageBox.warning(self, _T.t("c_akkudb.schnellstart"), _T.t("c_akkudb.zu_wenig_strom", titel=ktitel,
                                                         hinweise="; ".join(e["hinweise"]))); return
      config = {'AKTyp': a["akkutyp"], 'AnzZellen': a["zellen"], 'CNenn': a["cnenn"],
                'ILad': e["ilad"], 'IEntl': e["ientl"], 'Beschreibung': ""}
      prog = self.funktion.currentData()
      nr = a["nummer"]
      self.start.setEnabled(False)
      self.infotext.setText(_T.t("c_akkudb.programmiere", titel=ktitel, nr=nr))

      def ende(ok, text):
         """Schlußschritt: Knopf wieder frei, Text zeigen; bei Fehler die Akkuzuordnung des Kanals lösen.
         final step: re-enable the button, show the text; on failure clear the battery of the channel."""
         self.start.setEnabled(True)
         self.kanal_auto = True
         if not ok:
            # Mac-App 0.9.2: auch die Anzeige zurücknehmen – sonst zeigt die Kachel „Akku N“, ohne zugeordnet zu sein,
            #   und ein späterer Start (Kachel/Gerät) lief ohne Akku (Ursache K4/Akku 56 am 27.12.)
            # 0.9.2: also undo the display – else the tile shows "battery N" without assignment and a later start ran
            #   without a battery
            k.akku_nr = ""
            if k.akku_anzeige == nr:
               k.akku_anzeige = ""; k.Beschreibung = ""
         self.infotext.setText(text)

      def nach_start(ok):
         """Nach dem Start: Ereignis ins Logbuch, dann ende(). / after the start: event into the log, then ende()."""
         if ok:
            ereignis(nr, k.kanalnummer, "start", _T.t("c_akkudb.lb_gestartet", "de") % (     # deutsch gespeichert
               PROGNAME[prog], a["vname"], a["zellen"], a["cnenn"], e["ilad"], e["ientl"], e["grund"]), geraet_von(k))
         ende(ok, _T.t("c_akkudb.fuer_akku_gestartet", titel=ktitel, programm=_T.uebersetzen(PROGNAME[prog]), nr=nr) + zusatz if ok
              else _T.t("c_akkudb.start_fehlgeschlagen", titel=ktitel))

      def starten():
         """Verknüpft den Kanal mit dem Akku und sendet den Start. / links the channel to the battery and sends the start."""
         k.Beschreibung = _T.t("c_lotse_quelle.akku_n", "de") % nr    # wie alckanal (deutsch) / like alckanal
         k.akku_anzeige = nr
         k.akku_nr = nr
         k.show_conf()
         if not k.do_start(nach_start):
            ende(False, _T.t("c_akkudb.start_abgebrochen", titel=ktitel))

      def nach_programm(ok):
         """Programm eingestellt → starten, sonst abbrechen. / program set → start, else abort."""
         if ok:
            starten()
         else:
            ende(False, _T.t("c_akkudb.programm_nicht", titel=ktitel))

      def nach_konfig(ok):
         """Kanal programmiert → bei „Laden“ gleich starten, sonst erst das Programm einstellen.
         channel programmed → for "charge" start at once, else set the program first."""
         if not ok:
            ende(False, _T.t("c_akkudb.programmieren_fehler", titel=ktitel)); return
         if prog != PROG_LADEN:
            if not k.do_config_program(prog, nach_programm):
               ende(False, _T.t("c_akkudb.abgebrochen", titel=ktitel))
         else:
            starten()

      def programmieren(ok=True):
         """Schreibt Akkutyp, Zellen, Kapazität und Ströme in den Kanal. / writes battery type, cells, capacity and currents to the channel."""
         if not ok:
            ende(False, _T.t("c_akkudb.nicht_beendet", titel=ktitel)); return
         if not k.kanal_programmieren(config, nach_konfig):
            ende(False, _T.t("c_akkudb.nicht_programmiert", titel=ktitel))

      def los(ok=True):
         """Nach dem Beenden des Partners (falls nötig) weiter wie bisher. / after ending the partner, go on as before."""
         if not ok:
            ende(False, _T.t("c_akkudb.nicht_beendet", titel=ptitel)); return
         if erst_stoppen:
            if not k.do_stop(programmieren):
               ende(False, _T.t("c_akkudb.nicht_beendet", titel=ktitel))
         else:
            programmieren()

      if part_art == "fertig":                       # Mac-App 0.9.3.1: erst den Partner / the partner first
         if not partner.do_stop(los):
            ende(False, _T.t("c_akkudb.nicht_beendet", titel=ptitel))
      else:
         los()


# --------------------------------------------------------------------------- Vorgangsergebnis mit Hinweis
def _vorgang_hinweis(r):
   """Mac-App 0.9.1: Hinweis „vorzeitig voll – Innenwiderstand hoch“ zu einer Vorgangszeile aus der zuletzt
   gerechneten Gesundheitsbewertung (GES.letzte, ohne neu zu rechnen) oder None.
   hint "full early – internal resistance high" for a process row from the latest health evaluation, or None."""
   try:
      e = GES.letzte(r["nummer"])
      return (e or {}).get("hinweise", {}).get(r["id"])
   except Exception:
      _plog.debug("_vorgang_hinweis: Hinweis fehlt", exc_info=True)
      return None


def _vorgang_ergebnis(r):
   """Mac-App 0.9.1: Ergebnis der Vorgangszeile, ggf. mit kurzem Hinweis „vorzeitig voll – Innenwiderstand hoch“.
   result of the process row, with a short hint if applicable."""
   erg = r["ergebnis"] or ""
   if _vorgang_hinweis(r) is not None:
      erg += " – " + _T.KText("befund.vorzeitig_voll_kurz").text()
   return erg


# --------------------------------------------------------------------------- Kurve aus Messdatei
class KurveDialog(QtWidgets.QDialog):
   """Zeigt die Spannungs-/Stromkurve einer Meßdatei (QtCharts). / shows the voltage/current curve of a measurement file (QtCharts)."""
   def __init__(self, pfad, parent=None):
      """Liest die Meßdatei und zeichnet die Kurven. / reads the measurement file and draws the curves."""
      super().__init__(parent)
      from PySide6 import QtCharts, QtGui
      self.setWindowTitle(os.path.basename(pfad))
      self.resize(760, 560)
      lay = QtWidgets.QVBoxLayout(self)
      werte = []; kopf = []
      with open(pfad, encoding="utf-8", errors="replace") as f:
         for z in f:
            if z.startswith("#"):
               t = z[1:].strip()
               if t and not t.startswith("Messwerte") and not t.startswith("Zeit ["):
                  kopf.append(t)
               continue
            try:
               t, u, i = z.split()[:3]
               werte.append((float(t) / 60.0, float(u), float(i)))
            except ValueError:
               pass
      for spalte, titel, farbe in ((1, _T.t("c_akkudb.spannung_v"), "#1f5fbf"), (2, _T.t("c_akkudb.strom_a"), "#2e8b3d")):
         chart = QtCharts.QChart(); chart.legend().hide(); chart.setTitle(titel)
         # Mac-App: Titel in Kurvenfarbe, fett / title in curve colour, bold
         tf = QtGui.QFont(); tf.setPointSize(13); tf.setBold(True); chart.setTitleFont(tf); chart.setTitleBrush(QtGui.QBrush(QtGui.QColor(farbe)))
         serie = QtCharts.QLineSeries()
         pen = QtGui.QPen(QtGui.QColor(farbe)); pen.setWidth(2); serie.setPen(pen)
         serie.replace([QtCore.QPointF(w[0], w[spalte]) for w in werte])
         chart.addSeries(serie)
         ax = QtCharts.QValueAxis(); ax.setTitleText(_T.t("c_akkudb.minuten")); ax.setLabelFormat("%.0f")
         ay = QtCharts.QValueAxis(); ay.setLabelFormat("%.2f")
         chart.addAxis(ax, QtCore.Qt.AlignBottom); chart.addAxis(ay, QtCore.Qt.AlignLeft)
         serie.attachAxis(ax); serie.attachAxis(ay)
         if werte:
            ys = [w[spalte] for w in werte]; rand = (max(ys) - min(ys)) * 0.05 or 0.1
            from .diagramm import x_achse_setzen       # Mac-App 0.9.3: keine doppelten Minuten / no duplicate minutes
            x_achse_setzen(ax, werte[0][0], max(werte[-1][0], werte[0][0] + 1)); ay.setRange(min(ys) - rand, max(ys) + rand)
            if spalte == 1:
               # Mac-App 0.9.1: Spannungsachse ohne Leerlauf-/Abklemmspitzen (Strom ≈ 0) / axis without no-load spikes
               from . import kurvenachse as KA
               b = KA.bereich(ys, [w[2] for w in werte])
               if b:
                  ay.setRange(b[0], b[1])
         from .diagramm import ZoomAnsicht      # Mac-App 3.1: Rechteck-Zoom / rectangle zoom
         v = ZoomAnsicht(chart)
         lay.addWidget(v, 1)
      # Mac-App 3.1: Gradient dU/dt (wie ChargeProfessional) zuschaltbar / gradient view, optional
      from .diagramm import ZoomAnsicht, gradient_chart
      gv = ZoomAnsicht(gradient_chart([(w[0], w[1]) for w in werte])); gv.setVisible(False)
      lay.addWidget(gv, 1)
      gk = QtWidgets.QCheckBox(_T.t("c_akkudb.gradient"))
      gk.toggled.connect(gv.setVisible)
      lay.addWidget(gk)
      # Mac-App 0.9.1: Umax/Umin unter Last zusätzlich zum Kopf der Meßdatei (der bleibt unverändert)
      # Umax/Umin under load in addition to the file header (which stays unchanged)
      from . import kurvenachse as KA
      from . import texte as TX
      kw = KA.kennwerte_datei(pfad)
      if kw and kw["n_last"] and kw["n_leerlauf"]:
         kopf.append(TX.KText("kurve091.umax_unter_last", umax=TX.Zahl(kw["umax"], 3), umin=TX.Zahl(kw["umin"], 3)).text())
      info = QtWidgets.QLabel("\n".join(kopf)); info.setStyleSheet("color: gray")
      info.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
      lay.addWidget(info)
