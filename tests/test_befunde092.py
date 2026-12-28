# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Befunde N9–N12 des Windows-Tests 0.9.2 – Namensspalte nach „Umbenennen“, Schreibsperre vor der
# Rückfrage, Handbuch-PDFs (Namensschema wie werkzeuge/handbuecher_pdf.sh, Titel je Handbuch, Attrappen-Dateien
# im Scratch-Ordner) und englische Rahmentexte im Prüfassistenten/Prüfprotokoll.
# Offscreen, eigenes HOME; keine echte Schnittstelle, kein Drucken, kein Öffnen von Dateien (abgefangen).
# Mac app 0.9.2: findings N9–N12 of the Windows test 0.9.2 – name column after "rename", write lock before the
# question, manual PDFs (naming as in werkzeuge/handbuecher_pdf.sh, title per manual, dummy files in the scratch
# folder) and English frame texts in the check assistant/test report.
# Offscreen, own HOME; no real port, no printing, no file opening (intercepted).
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import datetime, os, re, sys, types, unittest
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets                      # noqa: E402
from pyalc7t import texte as T                     # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
# DE: früherer Programmname, zusammengesetzt (damit die Namensprüfung ihn hier nicht findet)
# EN: former program name, assembled (so the name check does not find it here)
ALTER_NAME = "Mathias " + "klei" + "nes Akku-Werkzeug"


class _Sprache(object):
   """Sprache für einen Block setzen und danach zurück. / set the language for a block and restore it."""
   def __init__(self, sp):
      self.sp = sp

   def __enter__(self):
      T.sprache_setzen(self.sp)

   def __exit__(self, *a):
      T.sprache_setzen(None)


class Handbuecher(unittest.TestCase):
   """N11: Namensschema, Auswahl der Datei, Titel der Hinweise, Specs. / naming, file choice, notice titles, specs."""

   def setUp(self):
      self.basis = os.path.join(os.environ["HOME"], "Manual092", self.id().rsplit(".", 1)[-1])
      for o in ("bedienung", "einrichtung", "schnittstellen", "lexikon"):          # 0.9.3: + lexikon
         os.makedirs(os.path.join(self.basis, o), exist_ok=True)

   def _attrappe(self, ordner, name):
      with open(os.path.join(self.basis, ordner, name), "wb") as f:
         f.write(b"%PDF-1.4 Attrappe / dummy\n")

   def test_schema_wie_skript(self):
      """Die vom Skript erzeugten Namen werden vom Programm gefunden. / names made by the script are found."""
      from pyalc7t import pyalc7tmain as M
      with open(os.path.join(WURZEL, "werkzeuge", "handbuecher_pdf.sh"), encoding="utf-8") as f:
         sh = f.read()
      name = re.search(r'^N="([^"]+)"', sh, re.M).group(1)
      self.assertEqual(name, M.HANDBUCH_NAME)
      titel = dict(re.findall(r'(\w+):"?([^" ]+(?: und [^" ]+)?)"?', sh.split("for d in", 1)[1].split(";", 1)[0]))
      # Mac-App 0.9.3: das Ladelexikon erzeugt werkzeuge/lexikon_erzeugen.py (gleiches Namensschema)
      # 0.9.3: the charging lexicon is made by werkzeuge/lexikon_erzeugen.py (same naming scheme)
      self.assertEqual(titel, {o: t for o, t in M.HANDBUCH_TITEL.items() if o != "lexikon"})
      self.assertIn('"$M/$o/$N $t V $V $D.pdf"', sh)
      self.assertIn('"$M/$o/$N $t V $V [EN] $D.pdf"', sh)
      for o, t in M.HANDBUCH_TITEL.items():
         self._attrappe(o, "%s %s V 0.9.2 2026-12.pdf" % (name, t))
         self._attrappe(o, "%s %s V 0.9.2 [EN] 2026-12.pdf" % (name, t))
         self.assertEqual(M.handbuch_pdf(o, "de", self.basis), "%s/%s %s V 0.9.2 2026-12.pdf" % (o, name, t))
         self.assertEqual(M.handbuch_pdf(o, "en", self.basis), "%s/%s %s V 0.9.2 [EN] 2026-12.pdf" % (o, name, t))

   def test_hoechste_fassung_und_rueckfall(self):
      """Höchste Fassung gewinnt (0.9.10 > 0.9.2); ohne Datei der Name der Programmfassung.
      highest version wins; without a file the name for the program version."""
      from pyalc7t import pyalc7tmain as M
      from pyalc7t.alccore import MAC_VERSION
      o = "einrichtung"
      self.assertTrue(M.handbuch_pdf(o, "de", self.basis).startswith(
         "%s/%s %s V %s " % (o, M.HANDBUCH_NAME, M.HANDBUCH_TITEL[o], MAC_VERSION)))
      self._attrappe(o, "%s %s V 0.9.2 2026-12.pdf" % (M.HANDBUCH_NAME, M.HANDBUCH_TITEL[o]))
      self._attrappe(o, "%s %s V 0.9.10 2027-03.pdf" % (M.HANDBUCH_NAME, M.HANDBUCH_TITEL[o]))
      self._attrappe(o, "%s %s V 0.9.11 [EN] 2027-04.pdf" % (M.HANDBUCH_NAME, M.HANDBUCH_TITEL[o]))
      self._attrappe(o, "%s %s V 0.9.9 2026-11.pdf" % (ALTER_NAME, M.HANDBUCH_TITEL[o]))   # alter Name / old name
      self.assertTrue(M.handbuch_pdf(o, "de", self.basis).endswith(" V 0.9.10 2027-03.pdf"))
      self.assertTrue(M.handbuch_pdf(o, "en", self.basis).endswith(" V 0.9.11 [EN] 2027-04.pdf"))

   def test_menue_und_hinweistitel(self):
      """Sechs Menüpunkte; fehlt die PDF, trägt der Hinweis den Titel DIESES Handbuchs (nie „Treiberanleitung“).
      six menu items; if the PDF is missing, the notice carries THIS manual's title (never "driver manual")."""
      from pyalc7t import pyalc7tmain as M
      self.assertEqual(len(M.HANDBUECHER_MENUE), 8)                     # 0.9.3: + Ladelexikon DE/EN
      self.assertEqual({(o, s) for _t, o, s in M.HANDBUECHER_MENUE},
                       {(o, s) for o in M.HANDBUCH_TITEL for s in ("de", "en")})
      gezeigt, geoeffnet = [], []
      fake = types.SimpleNamespace(ui=None)
      with mock.patch.object(QtWidgets.QMessageBox, "information", staticmethod(lambda *a: gezeigt.append(a[1:3]))), \
           mock.patch.object(M, "handbuch_pdf", lambda o, s=None, b=None: "%s/fehlt-%s.pdf" % (o, s)):
         for t, o, s in M.HANDBUECHER_MENUE:
            self.assertIsNone(M.cls_alc7t.do_Handbuch(fake, o, s, t))
         with _Sprache("en"):
            M.cls_alc7t.do_Handbuch(fake, "einrichtung", "de", "Einrichtung und Verwaltung (PDF)")
      titel = [g[0] for g in gezeigt]
      self.assertEqual(titel[:8], [t for t, _o, _s in M.HANDBUECHER_MENUE])   # 0.9.3: acht / eight
      self.assertTrue(all("Treiber" not in g[0] or "Schnittstellen" in g[0] for g in gezeigt))
      self.assertEqual(gezeigt[8][0], "Setup and administration (PDF, German)")
      self.assertIn("is not included", gezeigt[8][1])
      # vorhandene Datei wird geöffnet (Öffnen abgefangen) / an existing file is opened (opening intercepted)
      from pyalc7t import plattform
      import pyalc7t
      ziel = os.path.join(os.path.dirname(pyalc7t.__file__), "Manual", "bedienung", "x.pdf")
      with mock.patch.object(M, "handbuch_pdf", lambda o, s=None, b=None: "bedienung/x.pdf"), \
           mock.patch.object(M.os.path, "exists", lambda p: p == ziel), \
           mock.patch.object(plattform, "oeffnen", lambda p: geoeffnet.append(p)):
         self.assertEqual(M.cls_alc7t.do_Handbuch(fake, "bedienung", "de", "Bedienungsanleitung (PDF)"), ziel)
      self.assertEqual(geoeffnet, [ziel])

   def test_specs_nehmen_manual_mit(self):
      """Alle drei Specs nehmen den ganzen Ordner Manual (samt PDFs) ins Paket. / all specs bundle the Manual folder."""
      for spec in ("ALC7000.spec", "ALC7000-win.spec", "ALC7000-linux.spec"):
         with open(os.path.join(WURZEL, spec), encoding="utf-8") as f:
            s = f.read()
         self.assertTrue("('src/pyalc7t/Manual', 'pyalc7t/Manual')" in s or
                         re.search(r"for d in \('Manual'", s), spec)
         self.assertNotIn(ALTER_NAME, s, spec)


class Umbenennen(unittest.TestCase):
   """N9: nach „Umbenennen“ zeigt die Namensspalte den eigenen Namen. / name column shows the own name."""

   def test_namensspalte(self):
      from pyalc7t import geraetemerker as GM, geraetemerker_dialog as GD
      GM.verbunden("alc7000", "/dev/n9", "", name="ALC 7000 Expert", modellname="ALC 7000 Expert", kanaele=1)
      alc = types.SimpleNamespace(geraete=[], tabs=QtWidgets.QTabWidget())
      d = GD.GeraeteListe(alc)
      zeile = [r for r in range(d.tab.rowCount()) if d.tab.item(r, 2).text() == "/dev/n9"][0]
      self.assertEqual(d.tab.item(zeile, 0).text(), "ALC 7000 Expert")
      d.tab.selectRow(zeile)
      d.umbenennen(dict(anzeigename="Werkbank-ALC", ort="Keller", kanalnamen={}))
      zeile = [r for r in range(d.tab.rowCount()) if d.tab.item(r, 2).text() == "/dev/n9"][0]
      self.assertEqual(d.tab.item(zeile, 0).text(), "Werkbank-ALC")
      d.close()


class Schreibsperre(unittest.TestCase):
   """N10: gesperrter Treiber → sofort Ablehnung, keine Rückfrage. / locked driver → refused at once, no question."""

   def test_sperre_vor_rueckfrage(self):
      from pyalc7t import treiberdatei, alckanal, sammlungen
      b = treiberdatei.beschreibung("alc8500-2")
      self.assertTrue(getattr(b, "ungeprueft", False))
      self.assertFalse(sammlungen.schreiben_freigegeben(b, "N10-SN"))
      co = types.SimpleNamespace(b=b, seriennummer="N10-SN", start_pruefen=lambda k: "")
      fake = types.SimpleNamespace(alc7t=types.SimpleNamespace(commobject=co), ui=None, kanalnummer=1)
      fake._schreibsperre_grund = lambda: alckanal.cls_kanal._schreibsperre_grund(fake)
      gefragt, fehler, fertig = [], [], []
      fake._sammel_rueckfrage = lambda s: gefragt.append("sammel") or True
      fake._erststart_rueckfrage = lambda: gefragt.append("erststart") or True
      with mock.patch.object(QtWidgets.QMessageBox, "critical", staticmethod(lambda *a, **k: fehler.append(a[2]))), \
           mock.patch.object(QtWidgets.QMessageBox, "warning", staticmethod(lambda *a, **k: gefragt.append("warning"))), \
           mock.patch.object(QtWidgets.QMessageBox, "question", staticmethod(lambda *a, **k: gefragt.append("question"))):
         self.assertFalse(alckanal.cls_kanal.do_start(fake, fertig.append))
      self.assertEqual(gefragt, [])
      self.assertEqual(fertig, [False])
      self.assertEqual(len(fehler), 1)
      self.assertIn("Kanal 1", fehler[0]); self.assertIn("gesperrt", fehler[0])
      # freigegebener Treiber: keine Sperre / unlocked driver: no lock
      with mock.patch.object(sammlungen, "schreiben_freigegeben", lambda *a: True):
         self.assertEqual(alckanal.cls_kanal._schreibsperre_grund(fake), "")


class PruefassistentEnglisch(unittest.TestCase):
   """N12: Rahmentexte, Ergebnis, Gerätename, Seriennummer und Datum je Sprache. / frame texts etc. per language."""

   _DEUTSCH = re.compile(r"Abgleich ist nur|Noch keine Ergebnisse|bestanden|ungetestet|Serien-Nr|Gesamtergebnis|"
                         r"Quelle der Prüfpunkte|Genauigkeit prüfen")

   def _dialog(self):
      from pyalc7t import treiberdatei, pruefassistent as P
      b = treiberdatei.beschreibung("alc8500-2")
      info = types.SimpleNamespace(anzeigename=lambda: "ALC 8500-2 Expert (ungetestet – bitte Rückmeldung)")
      g = types.SimpleNamespace(ui=None, commobject=types.SimpleNamespace(seriennummer="WEQ0000001"), name="ALC 8500-2",
                                info=info, port="emu", version="FW h2.08, Serien-Nr. WEQ0000001")
      return P, P.PruefDialog(g, b)

   def test_dialog_englisch(self):
      with _Sprache("en"):
         P, d = self._dialog()
         d._gehe(-1)
         start = d.kopf.text() + d.text.text() + d.liste.toPlainText()
         d._gehe(len(d.schritte))
         ende = d.kopf.text() + d.text.text()
         d._gehe(0)
         schritt = d.kopf.text()
         d.close()
      self.assertIsNone(self._DEUTSCH.search(start), start)
      self.assertIn("No results yet.", start)
      self.assertIn("calibration menu", start)
      self.assertIn("untested – please report back", start)
      self.assertIsNone(self._DEUTSCH.search(ende), ende)
      self.assertIn("Overall result", ende)
      self.assertIn("Step 1 of", schritt)

   def test_dialog_deutsch_unveraendert(self):
      with _Sprache("de"):
         P, d = self._dialog()
         d._gehe(-1)
         self.assertIn("Noch keine Ergebnisse.", d.liste.toPlainText())
         self.assertIn("Genauigkeit prüfen", d.kopf.text())
         d.close()

   def test_protokoll_datum_und_kopf(self):
      from pyalc7t import pruefassistent as P
      kopf = dict(geraet="ALC 8500-2 Expert (ungetestet – bitte Rückmeldung)", firmware="FW h2.08, Serien-Nr. WEQ1",
                  datum=datetime.datetime(2026, 12, 27, 2, 14), quelle="Treiberdatei")
      en = P.protokoll_html(kopf, [], sprache="en")
      de = P.protokoll_html(kopf, [], sprache="de")
      self.assertIn("2026-12-27 02:14", en); self.assertNotIn("27.12.2026", en)
      self.assertIn("serial no. WEQ1", en); self.assertIn("(untested – please report back)", en)
      self.assertIn("27.12.2026 02:14", de); self.assertIn("Serien-Nr. WEQ1", de)
      self.assertIn("(ungetestet – bitte Rückmeldung)", de)


if __name__ == "__main__":
   unittest.main()
