# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (vierter Windows-Test): Hilfsprogramm für tests/test_vmbefunde3_093.py – englische Oberfläche,
# offscreen: jedes Fenster (QDialog-Klasse ohne Pflichtargumente) und die Gerätefenster Parameter/Uhr/Transponder/
# Datenbank (Emulator) anzeigen und ALLE sichtbaren Texte einsammeln: Beschriftungen, Knöpfe, Gruppentitel, Reiter,
# Listeneinträge der Auswahlfelder, Hinweise (Tooltips), Tabellenköpfe, Präfix/Suffix der Zahlenfelder, Platzhalter;
# dazu Zahlenfelder mit Dezimalkomma. Schreibt en_scan.json in HOME (Auswertung im Test).
# Mac app 0.9.3 (fourth Windows test): helper for tests/test_vmbefunde3_093.py – English UI, offscreen: shows every
# window (QDialog classes without required arguments) and the device windows parameters/clock/transponder/database
# (emulator) and collects ALL visible texts; also number fields with a decimal comma. Writes en_scan.json into HOME.
# Ab dem fünften Windows-Test mit GEFÜLLTEN Daten (Akku mit Vorgängen, Meßdatei und Logbuch, Auswertung,
# Etikettvorschau, Kanaldialog) und auch Tabellenzellen, Listeneinträgen und Textfeldern (auch für test_vmbefunde5_093).
# Since the fifth Windows test with POPULATED data (battery with runs, measurement file and log, analysis, label
# preview, channel dialog) and also table cells, list items and text fields (also for test_vmbefunde5_093).
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import json, os, re, sys, inspect, importlib, pkgutil, html
sys.path.insert(0, sys.argv[1])
sys.path.insert(0, sys.argv[2])
from PySide6 import QtWidgets, QtCore, QtGui
app = QtWidgets.QApplication([])
from pyalc7t.alccore import *
from pyalc7t.alcconfig import ALCCONFIG
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
ALCCONFIG.put("pyalc7t", "workdir", os.environ["HOME"]); ALCCONFIG.save()
os.chdir(os.environ["HOME"])            # Meßdateien und Akkus-Ordner nur im Test-HOME / files only in the test HOME
from pyalc7t import texte, qt_sprache
texte.sprache_setzen("en"); qt_sprache.einrichten(app, "en")
try:
   qt_sprache.zahlformat_setzen("en")
except AttributeError:
   pass
QtWidgets.QDialog.exec = lambda self, *a: 0
for n in ("critical", "warning", "information", "question"):
   setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: QtWidgets.QMessageBox.No))
for n in ("getOpenFileName", "getSaveFileName", "getOpenFileNames"):
   setattr(QtWidgets.QFileDialog, n, staticmethod(lambda *a, **k: ("", "")))
QtWidgets.QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: "")
QtGui.QDesktopServices.openUrl = staticmethod(lambda *a: True)
from pyalc7t import plattform
plattform.oeffnen = lambda *a, **k: None
# Auf Wunsch wie unter Windows (Texte mit „Mac“) / optionally as on Windows (texts with "Mac")
if os.environ.get("AKKU_SCAN_WINDOWS") == "1":
   # Datenordner bleiben im Test-HOME (sonst entstünde „~\\AppData…“ im Arbeitsordner)
   # data folders stay inside the test HOME (otherwise "~\\AppData…" would appear in the working folder)
   for n in ("APPDATA", "LOCALAPPDATA", "USERPROFILE"):
      os.environ[n] = os.path.join(os.environ["HOME"], n)
      os.makedirs(os.environ[n], exist_ok=True)
   plattform.ist_mac = lambda: False
   plattform.ist_windows = lambda: True
# Akkutyp mit Bauform „Akkupack“ für die Typenliste / battery type with form factor "Akkupack" for the type list
from pyalc7t import akku_anlegen as AN
try:
   AN.typ_anlegen(dict(name="Testpack NiMH 4,8 V", akkutyp=AKKU_TYP_NIMH, zellen=4, cnenn=2.0, bauform="Akkupack"))
except ValueError:                       # schon vorhanden / already there
   pass

# DE: 0.9.3 (fünfter Windows-Test): GEFÜLLTE Daten – ein Akku mit Vorgängen, Meßdatei, Logbuch (über die echten
#     Programmwege: akku_anlegen, vorgang_speichern, Phasenabschluß des Kanals) und Kalenderdaten.
# EN: 0.9.3 (fifth Windows test): POPULATED data – a battery with runs, measurement file and log entries (via the
#     real code paths) for the Akkus window, the analysis and the label preview.
import datetime, shutil, types
from pyalc7t import akkudb as _ADB, alckanal as _AK
_typ = AN.typ_anlegen(dict(name="Scan AA NiMH 2000", akkutyp=AKKU_TYP_NIMH, zellen=4, cnenn=2.0, bauform="AA"))
AN.akku_anlegen(dict(nummer="S1", vorlage_id=_typ["id"], bezeichnung="", kaufdatum="2024-03-01"))
_jetzt = datetime.datetime.now()
def _vorgang(progr, entnahme, clad, cenl, minuten):
   """Einen Lauf über vorgang_speichern ablegen (Meßdatei aus tests/daten). / store a run via vorgang_speichern."""
   name = "scan_kanal1_%d.amw" % progr
   shutil.copy(os.path.join(sys.argv[2], "daten", "alt_kanal2.amw"), os.path.join(os.getcwd(), name))
   k = types.SimpleNamespace(akku_nr="S1", TStart=_jetzt - datetime.timedelta(minutes=minuten), kanalnummer=1,
                             alc7t=types.SimpleNamespace(nr=1), logfilename=name, Progr=progr, UMax=5.6, UMin=4.6,
                             DP=0.005, CLad=clad, CEntl=cenl, letzte_entnahme=entnahme, CNenn=2.0)
   _ADB.vorgang_speichern(k, "Akku voll")
_vorgang(PROG_ENTLADEN_LADEN, 1.9, 2.3, 1.9, 190)
_vorgang(PROG_LADEN, None, 0.027, 0.0, 1)
for _r in (STRR_LADEN, STRR_ENTLADEN):
   _k = types.SimpleNamespace(akku_nr="S1", ph_start=_jetzt - datetime.timedelta(minutes=70), ph_n=10, ph_usum=51.0,
                              ph_isum=10.0, AnzZellen=4, ph_umax=5.6, DP=0.005, CLad=2.3, schluessel=1, CMess=1.9,
                              CEntl=1.9, ph_ulast=4.0)
   _AK.cls_kanal._phase_abschluss(_k, _r)
_ADB.ereignis("S1", 1, "info", "App neu gestartet – Aufzeichnung fortgesetzt (Lücke %d:%02d h)%s" % (
   0, 5, " (Ladung in der Lücke geschätzt)"))

# DE: 0.9.3 (sechster Windows-Test): ein Ladelotse-Lauf über die echten Programmwege (Plan anlegen, Start über das
#     Programmfenster mit einem Ersatzkanal, fertig, nächster Schritt, Erstaufnahme, Warten) und weitere
#     Logbuch-Erzeuger (Einsatzort, Erinnerungen) – alles landet im Logbuch von S1.
# EN: 0.9.3 (sixth Windows test): a charging pilot run via the real code paths and further log writers – everything
#     ends up in the log of S1.
from pyalc7t import lotse as _L, lotse_quelle as _LQ
_L._NAMEN["g1"] = "ALC 7000 Expert"


def _lotse_schritt(zweck):
   """Plan anlegen, als fertigen Schritt markieren und den Folgeschritt auslösen (fertig bzw. nächster Schritt).
   create a plan, mark the step finished and trigger the next step (finished or next step)."""
   p = _L.plan_anlegen("S1", zweck, "g1", 1)
   with _L._LOCK:
      d = _L._lesen()
      for x in d["plaene"]:
         if x.get("nummer") == "S1":
            x["zustand"] = "schritt_fertig"
      _L._schreiben(d)
   _L._folgeschritt(dict(p, zustand="schritt_fertig"), None)
   _L.plan_entfernen("S1")


class _Ersatzkanal(object):
   """Kanal-Attrappe für lotse_quelle.programmieren_und_starten (alles gelingt sofort).
   channel stand-in for programmieren_und_starten (everything succeeds at once)."""
   KanStatus = KSTAT_INAKTIV
   kanalnummer = 1; titel = "Kanal 1"; akku_nr = ""; akku_anzeige = ""; Beschreibung = ""
   alc7t = types.SimpleNamespace(name="ALC 7000 Expert", nr=1)

   def show_conf(self):
      pass

   def kanal_programmieren(self, config, rueckruf):
      rueckruf(True); return True

   def do_config_program(self, prog, rueckruf):
      rueckruf(True); return True

   def do_start(self, rueckruf, soll_progr=None):
      rueckruf(True); return True


_LQ.programmieren_und_starten(_Ersatzkanal(), _ADB.akku("S1"), PROG_LADEN, 0.5, 0.5,
                              lambda ok, text: _L.melden("%s: %s" % (_L.NAME, text), "S1"))
for _z in ("voll", "messen", "leer_voll", "erstaufnahme", "pflege"):
   _lotse_schritt(_z)
_L.erstaufnahme_abschliessen("S1", "2000-01-01T00:00:00")
_L.warten_anlegen("S1", "voll", "g1", 1)
_L.plan_entfernen("S1")
_L.warten_anlegen("S1", "voll", "g1", 1, verbindung=True, geraet_name="ALC 7000 Expert")
_L.plan_entfernen("S1")
from pyalc7t import akkuliste as _AL, erinnerung as _ER
_AL.einsatzort_setzen("S1", "Remote", "web")
_ER.spaeter("S1")
_ER.spaeter_aufgabe("S1", "lager")
# Etikettvorschau: eingesetzte Beispieldaten mitschreiben / record the sample data of the label preview
from pyalc7t import etiketten_bauform as _EB, etiketten as _ET
_VORSCHAU = []
_eb_bild = _EB.bild
def _bild(nr, cfg, dpi=300, daten=None, rahmen=True):
   _VORSCHAU.append(("bauform", nr, daten))
   return _eb_bild(nr, cfg, dpi=dpi, daten=daten, rahmen=rahmen)
_EB.bild = _bild
_et_bild = _ET.etikett_bild
def _etikett_bild(nr, bez, *a, **k):
   _VORSCHAU.append(("etiketten", nr, bez))
   return _et_bild(nr, bez, *a, **k)
_ET.etikett_bild = _etikett_bild


def texte_von(w):
   """Alle sichtbaren Texte eines Fensters als [(Quelle, Text)]. / all visible texts of a window."""
   erg = []
   def add(q, t):
      if isinstance(t, str) and t.strip():
         erg.append((q, t))
   add("titel", w.windowTitle())
   for c in [w] + w.findChildren(QtWidgets.QWidget):
      n = type(c).__name__ + ":" + (c.objectName() or "")
      add(n + " tip", c.toolTip())
      if isinstance(c, QtWidgets.QLabel):
         add(n, c.text())
      elif isinstance(c, QtWidgets.QAbstractButton):
         add(n, c.text())
      elif isinstance(c, QtWidgets.QGroupBox):
         add(n, c.title())
      if isinstance(c, QtWidgets.QTabWidget):
         for i in range(c.count()):
            add(n + " tab", c.tabText(i))
      if isinstance(c, QtWidgets.QComboBox) and not c.property("akku_roh"):
         m = c.model()
         for i in range(c.count()):
            add(n + " item", m.data(m.index(i, c.modelColumn()), QtCore.Qt.DisplayRole))
      if isinstance(c, (QtWidgets.QSpinBox, QtWidgets.QDoubleSpinBox)):
         add(n + " suffix", c.suffix()); add(n + " prefix", c.prefix()); add(n + " special", c.specialValueText())
         if isinstance(c, QtWidgets.QDoubleSpinBox) and "," in c.lineEdit().text():
            erg.append((n + " KOMMA", c.lineEdit().text()))
      if isinstance(c, QtWidgets.QLineEdit) and not isinstance(c.parent(), QtWidgets.QAbstractSpinBox):
         add(n + " placeholder", c.placeholderText())
      if isinstance(c, QtWidgets.QAbstractItemView) and c.model() is not None:
         m = c.model()
         if isinstance(c, (QtWidgets.QTableView, QtWidgets.QTreeView)):
            for i in range(m.columnCount()):
               add(n + " kopf", m.headerData(i, QtCore.Qt.Horizontal, QtCore.Qt.DisplayRole))
         # 0.9.3 (fünfter Test): auch Zellen und Listeneinträge (gefüllte Daten) / cells and list items too
         # (angezeigter Text = DisplayRole; item.text() liefert absichtlich Deutsch / item.text() returns German)
         if isinstance(c, QtWidgets.QTableWidget):
            for r in range(min(c.rowCount(), 60)):
               for k in range(c.columnCount()):
                  it = c.item(r, k)
                  if it is not None:
                     add(n + " zelle", it.data(QtCore.Qt.DisplayRole))
         elif isinstance(c, QtWidgets.QListWidget):
            for r in range(min(c.count(), 60)):
               add(n + " zelle", c.item(r).data(QtCore.Qt.DisplayRole))
      if isinstance(c, (QtWidgets.QTextBrowser, QtWidgets.QTextEdit)) and c.isReadOnly():
         add(n + " inhalt", c.toPlainText())                  # 0.9.3: z. B. Reiter Gesundheit / e.g. health tab
      if isinstance(c, QtWidgets.QLineEdit) and not isinstance(c.parent(), QtWidgets.QAbstractSpinBox) and \
            c.property("akku_zahlfeld"):
         add(n + " wert", c.text())
         if re.search(r"\d,\d", c.text()):
            erg.append((n + " KOMMA", c.text()))
   return erg

ergebnis = {}
def pruefen(name, w):
   """Fenster zeigen (Übersetzung beim Polieren), Texte sammeln, schließen. / show, collect, close."""
   w.show()
   for _ in range(5):
      app.processEvents()
   ergebnis[name] = texte_von(w)
   try:
      w.close(); w.deleteLater()
   except Exception:
      pass

pkg = importlib.import_module("pyalc7t")
for mi in pkgutil.iter_modules(pkg.__path__):
   if mi.name in ("emulator", "emulator_skyrc", "dienst", "pyalc7tmain"):
      continue
   try:
      mod = importlib.import_module("pyalc7t." + mi.name)
   except Exception:
      continue
   for n, c in inspect.getmembers(mod, inspect.isclass):
      if c.__module__ != mod.__name__ or not issubclass(c, QtWidgets.QDialog):
         continue
      for args in ((None,), ()):
         try:
            x = c(*args)
         except Exception:
            continue
         try:
            pruefen(mi.name + "." + n, x)
         except Exception as e:
            ergebnis[mi.name + "." + n] = [("FEHLER", repr(e))]
         break

# Gerätedialoge mit Emulator / device dialogs with emulator
from pyalc7t import treiberdatei as TD, treiber_alc8xxx as A8, emulator as E, zusatzfunktionen as Z, geraetefunktionen as GF
class Faden(object):
   """Gerätefaden-Ersatz: führt Aufträge sofort aus. / device thread stand-in: runs jobs at once."""
   def auftrag(self, job, text=""):
      job()
def geraet(schl, name):
   """Gerät mit Emulator ohne echte Schnittstelle. / device with emulator, no real port."""
   b = TD.beschreibung(schl)
   emu = E.aus_beschreibung(b, 3000)
   t = A8.Alc8xxxTreiber("emulator", schl, seriell=E.FakeSeriell(emu), beschreibung=b)
   t.verbinden()
   g = type("G", (), {})()
   g.ui = None; g.name = name; g.commobject = t; g.commthread = Faden(); g.status = STAT_ENABLED; g.kanaele = {}
   return g
for schl, name, kl in (("alc8500-2", "ALC 8500-2", GF.ParameterDialog), ("alc5000", "ALC 5000", Z.UhrDialog),
                       ("alc3000", "ALC 3000 PC", Z.TransponderDialog), ("alc8500-2", "ALC 8500-2", GF.DatenbankDialog)):
   try:
      d = kl(geraet(schl, name))
      for _ in range(20):
         app.processEvents()
      pruefen("geraet." + kl.__name__ + "." + schl, d)
   except Exception as e:
      import traceback
      ergebnis["geraet." + kl.__name__ + "." + schl] = [("FEHLER", traceback.format_exc())]

# --- 0.9.3 (fünfter Test): Fenster mit gefüllten Daten / windows with populated data
try:
   a = _ADB.AkkusDialog(None, auswahl="S1")
   a.verlauf_laden()
   pruefen("gefuellt.AkkusDialog", a)
except Exception:
   import traceback
   ergebnis["gefuellt.AkkusDialog"] = [("FEHLER", traceback.format_exc())]
try:
   from pyalc7t import auswertung_dialog as _AWD
   w = _AWD.AuswertungDialog(None, "S1")
   w.liste_laden()
   w.liste.setCurrentRow(0)
   it = w.liste.item(0)
   it.setCheckState(QtCore.Qt.Checked)
   w.statistik_zeigen()
   w.marke_setzen("A", 60); w.marke_setzen("B", 900); w.messung_zeigen()
   ergebnis["gefuellt.AuswertungDialog.laufzahl"] = [("anzahl", str(w.liste.count()))]
   pruefen("gefuellt.AuswertungDialog", w)
except Exception:
   import traceback
   ergebnis["gefuellt.AuswertungDialog"] = [("FEHLER", traceback.format_exc())]
try:
   e = _ET.EtikettenDialog(None)
   e.mit_bez.setChecked(True); e.mit_daten.setChecked(True); e._vorschau()
   e.deleteLater()
except Exception:
   import traceback
   ergebnis["gefuellt.EtikettenDialog"] = [("FEHLER", traceback.format_exc())]
vz = []
for art, nr, d in _VORSCHAU:
   if art == "bauform" and d:
      vz += [("bauform " + f, t) for f, t in _EB.werte(nr, ["name", "kapazitaet", "gemessen", "kaufdatum", "typ"], daten=d)]
   elif art == "etiketten" and nr == "123":
      vz.append(("etiketten", d))
ergebnis["gefuellt.Etikettvorschau"] = vz or [("FEHLER", "keine Vorschau / no preview")]
try:
   from pyalc7t import alcwidgets as _AW
   kk = types.SimpleNamespace(kanalnummer=1, AKTyp=AKKU_TYP_NIMH, AnzZellen=4, CNenn=2.0, ILad=1.0, IEntl=0.4,
                              Beschreibung="", Progr=PROG_LADEN, akku_nr="", akku_anzeige="",
                              alc7t=types.SimpleNamespace(commobject=types.SimpleNamespace(), kanaele={}, nr=1))
   kd = _AW.cls_KanalConfigWindow(kk)
   for f in (kd.lineEdit_Nennkapazitaet, kd.lineEdit_Ladestrom, kd.lineEdit_Entladestrom, kd.lineEdit_Nennspannung):
      f.setProperty("akku_zahlfeld", True)
   pruefen("gefuellt.KanalConfigWindow", kd)
except Exception:
   import traceback
   ergebnis["gefuellt.KanalConfigWindow"] = [("FEHLER", traceback.format_exc())]

# DE: 0.9.3 (achter Windows-Test): Ladelotse-Fenster mit Plänen in allen Zuständen (läuft, wartet, wartet auf
#     Verbindung, frei gemeldet, verbunden gemeldet, nächster Schritt mit und ohne Warten, Schritt fertig, Fehler).
# EN: 0.9.3 (eighth Windows test): charging pilot window with plans in every state.
try:
   from pyalc7t import lotse_dialog as _LD
   _plan = lambda nr, zu, **k: dict(dict(nummer=nr, zweck="voll", schritte=["voll"], schritt=0, gid="g1", kanal=1,
                                         zustand=zu, start=_jetzt.replace(microsecond=0).isoformat()), **k)
   with _L._LOCK:
      _d = _L._lesen()
      _d["plaene"] = [
         _plan("P1", "laeuft"), _plan("P2", "wartet"),
         _plan("P3", "wartet_verbindung", geraet_name="ALC 8500-2 Expert", wartet_auf="g2"),
         _plan("P4", "frei_gemeldet"), _plan("P5", "frei_gemeldet", gemeldet="verbunden"),
         _plan("P6", "naechster", zweck="erstaufnahme", schritte=["erstaufnahme", "lagern"], schritt=1),
         _plan("P7", "naechster", zweck="erstaufnahme", schritte=["erstaufnahme", "lagern"], schritt=1,
               wartet_auf="g2", geraet_name="ALC 8500-2 Expert"),
         _plan("P8", "schritt_fertig"), _plan("P9", "fehler", zweck="messen", schritte=["messen"])]
      _L._schreiben(_d)
   ld = _LD.LotseDialog(None)
   ld.plaene_laden(); ld.meldungen_laden()
   ergebnis["gefuellt.LotseDialog.plaene"] = [("anzahl", str(ld.planliste.count())), ("titel", ld.plan_box.title())]
   pruefen("gefuellt.LotseDialog", ld)
   with _L._LOCK:
      _d = _L._lesen(); _d["plaene"] = []; _L._schreiben(_d)
except Exception:
   import traceback
   ergebnis["gefuellt.LotseDialog"] = [("FEHLER", traceback.format_exc())]

from pyalc7t import akkudb
v = akkudb.VorlagenDialog(None)
ergebnis["typenliste"] = [("QListWidget: item", v.liste.item(i).text()) for i in range(v.liste.count())]
v.deleteLater()
# Wortschatz: Wörter, die nur in deutschen Katalogtexten vorkommen / words that only occur in German catalogue texts
texte._laden()
_W = re.compile(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß]+")
de, en = set(), set()
for k, v in texte._UE["en"].items():
   de.update(_W.findall(k)); en.update(x.lower() for x in _W.findall(v))
nur_de = sorted(w for w in de if w.lower() not in en)
with open(os.path.join(os.environ["HOME"], "en_scan.json"), "w", encoding="utf-8") as f:
   json.dump(dict(ergebnis=ergebnis, nur_de=nur_de, ist_mac=plattform.ist_mac(), home=os.environ["HOME"]), f, ensure_ascii=False, indent=0)
os._exit(0)
