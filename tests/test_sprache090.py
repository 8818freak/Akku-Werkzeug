# -*- coding: utf-8 -*-
# Mac-App 0.9.0 (0.9 Teil 3): Befund-, Empfehlungs- und Erinnerungstexte als Katalog-Bausteine (deutsch unverändert,
# englisch vollständig) und englische Auswahllisten/Tabellenwerte im Desktop, die intern deutsch bleiben.
# Offscreen, eigenes HOME; Englisch im Desktop läuft in einem eigenen Prozeß (qt_sprache umhüllt Qt prozeßweit).
# Mac app 0.9.0 (0.9 part 3): finding/recommendation/reminder texts as catalogue blocks (German unchanged, English
# complete) and English combo boxes/table values in the desktop that stay German internally.
# Offscreen, own HOME; desktop English runs in its own process (qt_sprache wraps Qt process-wide).
import datetime, json, os, re, shutil, subprocess, sys, tempfile, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["AKKUWERKZEUG_OHNE_QT"] = "1"           # Rechenteil ohne Qt / calculations without Qt

from pyalc7t.alccore import *
from pyalc7t.alcconfig import ALCCONFIG

# deutsche Reste im Englischen / German leftovers in English
_DEUTSCH = re.compile(r"[äöüßÄÖÜ]|\b(der|die|das|und|nicht|noch|seit|Akku|Kanal|Kapazität|Laden|Entladen|"
                      r"alle|Monate?|Tagen?|fällig|gemessen)\b")


def _rest(text):
   return _DEUTSCH.findall(text or "")


class Bausteine(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from pyalc7t import akkudb as A, gesundheit as GES
      cls.tmp = tempfile.mkdtemp(prefix="s090_", dir=os.path.expanduser("~"))
      ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
      ALCCONFIG.put("pyalc7t", "workdir", cls.tmp)
      A.DBPFAD = os.path.join(cls.tmp, "akkus.sqlite")
      A._GEPRUEFT.clear(); A._cache.clear(); GES._cache.clear()
      with A.db() as c:
         v = c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl) VALUES('S090 AA',3,1,2.0,0.5,0.5)").lastrowid
         c.execute("INSERT INTO akkus(nummer,vorlage_id,datum) VALUES('S1',?,'2024-01-01')", (v,))
         c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,ergebnis)
                      VALUES('S1',1,'Test','2026-11-01 10:00','2026-11-01 14:00',2.0,1.0,'Akku voll')""")
         c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,ergebnis)
                      VALUES('S1',2,'Laden','2026-11-02 10:00','2026-11-02 11:00',0.1,0,'Abbruch: Fehler')""")
         n = c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,chemie) "
                       "VALUES('S090 NiCd',2,1,1.0,0.3,0.3,'NiCd')").lastrowid
         c.execute("INSERT INTO akkus(nummer,vorlage_id,datum) VALUES('S2',?,'2024-01-01')", (n,))
         c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,ergebnis)
                      VALUES('S2',1,'Laden','2026-11-03 10:00','2026-11-03 12:00',1.0,0,'Akku voll')""")
      cls.jetzt = datetime.datetime(2026, 12, 20, 12, 0)

   @classmethod
   def tearDownClass(cls):
      shutil.rmtree(cls.tmp, ignore_errors=True)

   def test_katalog_ohne_fehler(self):
      from pyalc7t import texte as T
      T.neu_laden()
      self.assertEqual(T.pruefen(nur_keyed=False), [])

   def test_bausteine_grundlagen(self):
      from pyalc7t import texte as T
      k = T.KText("befund.kapazitaet", ah=T.Zahl(1.5, 3), prozent=75, datum="2026-12-01 10:00")
      self.assertEqual(k, "Kapazität 1,500 Ah = 75 % der Nennkapazität (gemessen 2026-12-01 10:00).")
      self.assertEqual(k.text("en"), "Capacity 1.500 Ah = 75 % of the nominal capacity (measured 2026-12-01 10:00).")
      # auch als reiner str (Qt, JSON) findet en() die englische Fassung / plain str copy still translates
      self.assertEqual(T.en(str(k)), k.text("en"))
      self.assertEqual(T.uebersetzen(k, "de"), str(k))
      v = T.KText.verbinden([k, T.KText("erinnerung.vermutlich_leer")])
      self.assertEqual(v.text("en"), k.text("en") + " (probably stored empty)")
      self.assertEqual(json.loads(json.dumps({"t": k}))["t"], str(k))
      self.assertEqual(T.Datum(datetime.datetime(2026, 3, 4)).text("de"), "04.03.2026")
      self.assertEqual(T.Wort("Entladen").text("en"), "Discharge")

   def test_befunde_und_empfehlung(self):
      from pyalc7t import gesundheit as GES, texte as T
      e = GES.bewerten("S1")
      texte = [t for _s, t in e["befunde"]]
      self.assertIn("Kapazität 1,000 Ah = 50 % der Nennkapazität (gemessen 2026-11-01 14:00).", texte)
      self.assertIn("1 Vorgang/Vorgänge abgebrochen (siehe Logbuch).", texte)
      self.assertEqual(e["stufe"], 3)
      self.assertIn("kap_schlecht", e["flags"])
      self.assertEqual(e["empfehlung"], ["Bei der nächsten Gelegenheit „Entladen/Laden“ oder „Test“ laufen lassen "
                                         "und vergleichen."])
      for t in texte + e["empfehlung"]:
         en_ = T.uebersetzen(t, "en")
         self.assertNotEqual(en_, t)
         self.assertEqual(_rest(en_), [], en_)
      self.assertIn("Capacity 1.000 Ah = 50 % of the nominal capacity", T.uebersetzen(texte[0], "en") +
                    "".join(T.uebersetzen(x, "en") for x in texte))
      # NiCd: Memory-Hinweis / memory note
      t2 = [t for _s, t in GES.bewerten("S2")["befunde"] if t.startswith("NiCd")]
      self.assertEqual(t2, ["NiCd: seit Beginn der Aufzeichnung nicht mehr vollständig entladen – gegen den "
                            "Memory-Effekt einmal „Entladen/Laden“."])
      self.assertEqual(T.uebersetzen(t2[0], "en"), "NiCd: not fully discharged since the start of the records – "
                                                   "run “Discharge/charge” once against the memory effect.")
      # Gesundheitsseite in beiden Sprachen / health page in both languages
      h_de, h_en = GES.html("S1", sprache="de"), GES.html("S1", sprache="en")
      self.assertIn("Empfehlung:", h_de); self.assertIn("Kapazitätsmessungen", h_de)
      self.assertIn("Recommendation:", h_en); self.assertIn("Capacity measurements", h_en)
      self.assertNotIn("Kapazität", h_en)

   def test_erinnerung_gruende(self):
      from pyalc7t import erinnerung as ERI, texte as T
      s = ERI.status("S1", jetzt=self.jetzt)
      leer = bool(s["leer"])
      self.assertEqual(s["grund"], ("NiMH liegt leer – spätestens nach einem Monat laden, sonst droht Tiefentladung"
                                    if leer else "NiMH verliert etwa 20–30 % je Monat – alle 3 Monate nachladen") +
                       "; Gesundheit „auffällig“ – Abstand halbiert")
      self.assertEqual(T.uebersetzen(s["grund"], "en"), ("NiMH is stored empty – charge after one month at the latest, "
                                                        "otherwise deep discharge threatens" if leer else
                                                        "NiMH loses about 20–30 % per month – recharge every 3 months") +
                       "; health “needs attention” – interval halved")
      self.assertTrue(s["text"].startswith("fällig "))
      self.assertTrue(T.uebersetzen(s["text"], "en").startswith("due "))
      auf = {f["aufgabe"]: f for f in ERI.aufgaben(self.jetzt, nummer="S1")}
      self.assertEqual(auf["kaptest"]["grund"], "Kapazitätstest alle 12 Monate")
      self.assertEqual(T.uebersetzen(auf["kaptest"]["grund"], "en"), "Capacity test every 12 months")
      self.assertEqual(auf["pflege"]["grund"], "vollständig entladen und laden hält die Zellen in Form – alle 3 Monate")
      for f in auf.values():
         for feld in ("text", "grund", "empfehlung"):
            if f.get(feld):
               self.assertEqual(_rest(T.uebersetzen(f[feld], "en")), [], (feld, T.uebersetzen(f[feld], "en")))
      self.assertIn("Ladeerinnerung:", ERI.html("S1", sprache="de"))
      self.assertNotIn("Ladeerinnerung", ERI.html("S1", sprache="en"))

   def test_ausmusterung_und_api(self):
      from pyalc7t import lebenslauf as LL, erinnerungen_api as EA, akkuliste as AL, texte as T
      v = LL.vorschlag("S1", self.jetzt)
      self.assertTrue(v.startswith("gemessene Kapazität nur 50 % der Nennkapazität (Schwelle "), v)
      self.assertTrue(T.uebersetzen(v, "en").startswith("measured capacity only 50 % of the nominal capacity"))
      de = EA.erinnerungen(self.jetzt, sprache="de")["eintraege"]
      en_ = EA.erinnerungen(self.jetzt, sprache="en")["eintraege"]
      self.assertEqual(len(de), len(en_))
      alt = [x for x in de if x["art"] == "alterung"]
      self.assertTrue(alt and alt[0]["text"] == "Ausmustern erwägen")
      for x in en_:
         for feld in ("art_name", "text", "grund"):
            self.assertEqual(_rest(x.get(feld)), [], (feld, x.get(feld)))
      json.dumps(en_)
      d = AL.detail("S1", sprache="en")
      g = d["zustand"]["gesundheit"]
      self.assertTrue(g["befunde"] and all(not _rest(b["text"]) for b in g["befunde"]), g["befunde"])
      self.assertTrue(all(not _rest(t) for t in g["empfehlung"]))
      self.assertTrue(all(not _rest(a["grund"]) and not _rest(a["text"]) for a in d["erinnerungen"]), d["erinnerungen"])
      d_de = AL.detail("S1", sprache="de")
      self.assertIn("Kapazität 1,000 Ah = 50 % der Nennkapazität (gemessen 2026-11-01 14:00).",
                    [b["text"] for b in d_de["zustand"]["gesundheit"]["befunde"]])


SKRIPT = r'''
import json, os, sys
sys.path.insert(0, %r)
from PySide6 import QtWidgets, QtCore
app = QtWidgets.QApplication([])
from pyalc7t.alccore import *
from pyalc7t.alcconfig import ALCCONFIG
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
from pyalc7t import texte, qt_sprache
texte.sprache_setzen(sys.argv[1])
aktiv = qt_sprache.einrichten(app, sys.argv[1])
from pyalc7t import akkudb, einsatz
erg = dict(aktiv=aktiv)
anz = lambda cb, i: cb.model().data(cb.model().index(i, 0))        # was Qt zeichnet / what Qt paints
# 1) allgemeine Auswahlliste / generic combo box
cb = QtWidgets.QComboBox(); cb.addItems(["Laden", "Entladen", "Test"]); cb.insertItem(0, "Blei-Gel")
erg["cb_anzeige"] = [anz(cb, i) for i in range(cb.count())]
cb.setCurrentIndex(2)
erg["cb_wert"] = cb.currentText()
erg["cb_find"] = cb.findText("Entladen")
cb.setCurrentText("Laden"); erg["cb_gesetzt"] = cb.currentIndex()
erg["cb_items"] = [cb.itemText(i) for i in range(cb.count())]
roh = QtWidgets.QComboBox(); roh.setProperty("akku_roh", True); roh.addItems(["Laden"])
erg["roh"] = anz(roh, 0)
# 2) Akkutyp: Zellchemie/Bauform englisch anzeigen, deutsch speichern / battery type: show English, store German
d = akkudb.VorlagenDialog(); d.neu()
d.name.setText("S090 Gel")
d.chemie.setCurrentIndex(d.chemie.findText("Blei-Gel"))
d.bauform.setCurrentIndex(d.bauform.findText("Knopfzelle"))
erg["chemie_anzeige"] = d.chemie.lineEdit().text()
erg["bauform_anzeige"] = d.bauform.lineEdit().text()
d.speichern()
with akkudb.db() as c:
   r = c.execute("SELECT chemie, bauform FROM vorlagen WHERE name='S090 Gel'").fetchone()
erg["chemie_db"], erg["bauform_db"] = r[0], r[1]
# Laden eines gespeicherten deutschen Werts wählt den richtigen (englischen) Eintrag / load German value
d.neu(); d.chemie.setCurrentText("Blei-Vlies (AGM)")
erg["chemie_geladen"] = [d.chemie.currentText(), d.chemie.lineEdit().text()]
d.chemie.setCurrentText("Blei-Gel")
erg["chemie_geladen2"] = d.chemie.currentText()
# 3) Einsatzgerät: Typ / appliance type
e = einsatz.EinsatzDialog(); e.neu() if hasattr(e, "neu") else None
e.name.setText("S090 Gerät"); e.typ.setCurrentIndex(e.typ.findText("Fernbedienung"))
erg["typ_anzeige"] = e.typ.lineEdit().text()
e.speichern()
with akkudb.db() as c:
   erg["typ_db"] = c.execute("SELECT typ FROM einsatzgeraete WHERE name='S090 Gerät'").fetchone()[0]
e.zeige(next(i for i, g in enumerate(e.daten) if g["name"] == "S090 Gerät"))
erg["typ_geladen"] = [e.typ.currentText(), e.typ.lineEdit().text()]
# 4) Tabelle: freigegebene Spalte zeigt englisch, text() bleibt deutsch / table column
t = QtWidgets.QTableWidget(1, 2); qt_sprache.spalten_uebersetzen(t, [1])
t.setItem(0, 0, QtWidgets.QTableWidgetItem("Entladen")); t.setItem(0, 1, QtWidgets.QTableWidgetItem("Entladen"))
erg["zelle"] = [t.item(0, 0).text(), t.item(0, 1).text(), t.item(0, 1).data(QtCore.Qt.DisplayRole)]
t.item(0, 1).setText("Laden")
erg["zelle2"] = [t.item(0, 1).text(), t.item(0, 1).data(QtCore.Qt.DisplayRole)]
print(json.dumps(erg))
'''


def _lauf(sprache, home):
   os.makedirs(home, exist_ok=True)
   env = dict(os.environ, HOME=home, QT_QPA_PLATFORM="offscreen")
   env.pop("AKKUWERKZEUG_OHNE_QT", None)
   r = subprocess.run([sys.executable, "-c", SKRIPT % os.path.join(WURZEL, "src"), sprache], env=env,
                      capture_output=True, text=True, timeout=180)
   zeilen = [z for z in r.stdout.splitlines() if z.startswith("{")]
   if not zeilen:
      raise AssertionError("kein Ergebnis / no result:\n" + r.stdout[-2000:] + r.stderr[-3000:])
   return json.loads(zeilen[-1])


class DesktopAuswahl(unittest.TestCase):
   def test_englisch_anzeigen_deutsch_speichern(self):
      e = _lauf("en", os.path.join(os.environ["HOME"], "s090_en"))
      self.assertTrue(e["aktiv"])
      self.assertEqual(e["cb_anzeige"], ["Lead gel", "Charge", "Discharge", "Test"])
      self.assertEqual(e["cb_wert"], "Entladen")
      self.assertEqual(e["cb_find"], 2)
      self.assertEqual(e["cb_gesetzt"], 1)
      self.assertEqual(e["cb_items"], ["Blei-Gel", "Laden", "Entladen", "Test"])
      self.assertEqual(e["roh"], "Laden")
      self.assertEqual(e["chemie_anzeige"], "Lead gel")
      self.assertNotEqual(e["bauform_anzeige"], "Knopfzelle")
      self.assertEqual((e["chemie_db"], e["bauform_db"]), ("Blei-Gel", "Knopfzelle"))
      self.assertEqual(e["chemie_geladen"][0], "Blei-Vlies (AGM)")
      self.assertNotEqual(e["chemie_geladen"][1], "Blei-Vlies (AGM)")
      self.assertEqual(e["chemie_geladen2"], "Blei-Gel")
      self.assertEqual(e["typ_anzeige"], "Remote control")
      self.assertEqual(e["typ_db"], "Fernbedienung")
      self.assertEqual(e["typ_geladen"], ["Fernbedienung", "Remote control"])
      self.assertEqual(e["zelle"], ["Entladen", "Entladen", "Discharge"])
      self.assertEqual(e["zelle2"], ["Laden", "Charge"])

   def test_deutsch_unveraendert(self):
      d = _lauf("de", os.path.join(os.environ["HOME"], "s090_de"))
      self.assertFalse(d["aktiv"])
      self.assertEqual(d["cb_anzeige"], ["Blei-Gel", "Laden", "Entladen", "Test"])
      self.assertEqual(d["chemie_anzeige"], "Blei-Gel")
      self.assertEqual((d["chemie_db"], d["bauform_db"]), ("Blei-Gel", "Knopfzelle"))
      self.assertEqual(d["typ_db"], "Fernbedienung")
      self.assertEqual(d["zelle"], ["Entladen", "Entladen", "Entladen"])


if __name__ == "__main__":
   unittest.main()
