# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Befunde aus dem Mac-Bedientest – Zahlformat und Einzahl/Mehrzahl im Schnellstart, Handeingabe
# (Erklärtext wächst, Schacht-Feld zweistellig, Geräte alphabetisch ohne doppelten Hersteller), Dialoge passen auf
# den Schirm (Schnittstellen-Dialog rollbar), Treibertest (Titel, Kanäle, Spalten, Mitschnitt), Hilfe-Stand,
# Etiketten-Hinweise („Alle bestätigen“ nur mit offenen). Eigenes HOME (Scratch), keine Geräte.
# 0.9.4: findings of the Mac operating test – number format and singular/plural in the quick start, manual entry,
# dialogs fit onto the screen, driver test, help date, label notes. Scratch HOME, no devices.
import datetime, os, shutil, sys, tempfile, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
P = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(P, "src"))
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PYALC7T_TEST"] = "1"

from PySide6 import QtCore, QtWidgets                        # noqa: E402
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from pyalc7t import texte as T, akkudb as A, handeingabe as H  # noqa: E402


def _leeren():
   for m in (A._GEPRUEFT, A._SCHEMA_OK, A._UMBAU_SPERRE, A._UMBAU_GEMELDET, A._UMBAU_VERWEIGERT,
             A._RUECKFRAGE_OFFEN, A._ABGEGLICHEN):
      m.clear()
   A._cache.clear()


class Schnellstart(unittest.TestCase):
   """Befund 1: Zahlen mit dem Dezimalzeichen der Sprache, „1 Zelle“ / „4 Zellen“. / finding 1."""

   @classmethod
   def setUpClass(cls):
      cls.alt = A.DBPFAD
      A.DBPFAD = os.path.join(tempfile.mkdtemp(dir=os.environ["HOME"]), "bedien094.sqlite")
      _leeren()
      with A.db() as c:
         c.execute("INSERT INTO vorlagen(id,name,akkutyp,zellen,cnenn,ilad,ientl) VALUES(1,'Eneloop AA',3,1,2.6,1,0.4)")
         c.execute("INSERT INTO vorlagen(id,name,akkutyp,zellen,cnenn,ilad,ientl) VALUES(2,'Pack 4',3,4,2.0,1,0.4)")
         c.execute("INSERT INTO akkus(nummer,bezeichnung,vorlage_id) VALUES('1','Zelle',1)")
         c.execute("INSERT INTO akkus(nummer,bezeichnung,vorlage_id) VALUES('2','Pack',2)")
         c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,umax,umin,deltapeak,
                      ergebnis,messdatei,geraet) VALUES('1',1,'Laden','2026-12-31 10:00','2026-12-31 11:00',0.009,0,
                      1.5,1.0,0.0,'Akku voll','',1)""")

   @classmethod
   def tearDownClass(cls):
      A.DBPFAD = cls.alt
      _leeren()
      T.sprache_setzen(None)

   def test_deutsch_komma_einzahl(self):
      T.sprache_setzen("de")
      _, text = A.akku_kurzinfo("1")
      self.assertIn("1 Zelle · 2,600 Ah", text)
      self.assertIn("geladen 0,009 Ah", text)
      self.assertNotIn("2.600", text)
      self.assertNotIn("Zelle(n)", text)
      _, text = A.akku_kurzinfo("2")
      self.assertIn("4 Zellen · 2,000 Ah", text)

   def test_englisch_punkt_mehrzahl(self):
      T.sprache_setzen("en")
      _, text = A.akku_kurzinfo("1")
      self.assertIn("1 cell · 2.600 Ah", text)
      _, text = A.akku_kurzinfo("2")
      self.assertIn("4 cells · 2.000 Ah", text)
      T.sprache_setzen("de")


class Handeingabe(unittest.TestCase):
   """Befunde 2–4. / findings 2–4."""

   def test_geraetenamen_ohne_doppelten_hersteller(self):
      namen = {b.schluessel: H.geraet_name(b) for b in H.geraete()}
      self.assertEqual(namen["voltcraft-alc8500"], "Voltcraft ALC 8500 Expert (Conrad 200850)")
      self.assertEqual(namen["robbe-alc8500-2"], "robbe ALC 8500-2 Expert")
      self.assertEqual(namen["alc7000"], "ELV ALC 7000 Expert")
      self.assertEqual(namen["powerex-mh-c9000"], "Powerex/Maha MH-C9000")
      api = {g["schluessel"]: g["name"] for g in H.geraete_api("de")}
      self.assertEqual(api["voltcraft-alc8500"], namen["voltcraft-alc8500"])

   def test_alphabetisch(self):
      from pyalc7t import handeingabe_dialog as HD
      for mit in (False, True):
         cb = QtWidgets.QComboBox()
         HD._geraete_combo(cb, mit_anderem=mit)
         texte = [cb.itemText(i) for i in range(cb.count())]
         if mit:
            self.assertEqual(cb.itemData(0), "")              # „anderes Meßgerät“ oben / "other" on top
            texte = texte[1:]
         self.assertEqual(texte, sorted(texte, key=str.casefold))
      self.assertEqual([g["name"] for g in H.geraete_api("de")],
                       sorted((g["name"] for g in H.geraete_api("de")), key=str.casefold))

   def test_erklaertext_waechst_und_kanal_breit(self):
      from pyalc7t import handeingabe_dialog as HD
      from pyalc7t.treiberdatei import KANAELE_MAX
      d = HD.VorgangDialog(None, "", treiber="alc9000")
      d.show()
      for _ in range(3):
         APP.processEvents()
      d.programm.setCurrentIndex(d.programm.findData("entladen_laden"))
      for _ in range(3):
         APP.processEvents()
      for l in (d.prog_info, d.hinweis):
         self.assertGreaterEqual(l.height(), l.heightForWidth(l.width()), l.text())
         self.assertGreater(l.text().count("\n") + 1, 0)
      # die Folgezeile beginnt unter dem Text / the next row starts below the text
      self.assertGreaterEqual(d.kanal.geometry().top(), d.hinweis.geometry().bottom())
      self.assertGreaterEqual(d.start.geometry().top(), d.prog_info.geometry().bottom())
      self.assertGreaterEqual(d.kanal.width(), d.kanal.fontMetrics().horizontalAdvance("88") + 30)
      d.geraet.setCurrentIndex(d.geraet.findData("alc7000"))
      self.assertEqual(d.kanal.maximum(), 4)
      k = HD._kanal_feld()
      self.assertEqual(k.maximum(), KANAELE_MAX)
      d.close()


class Bildschirm(unittest.TestCase):
   """Befund 6: Dialoge passen auf den Schirm. / finding 6: dialogs fit onto the screen."""

   def test_schnittstellendialog_rollbar(self):
      from pyalc7t import schnittstellendialog as SD

      class _S(object):
         def text(self):
            return "x"

         def __getattr__(self, n):
            return lambda *a, **k: None

      class _A(object):
         schnittstellen = _S(); ui = None; geraete = []; kanaele = []

         def __getattr__(self, n):
            return None

      d = SD.SchnittstellenDialog(_A())
      self.assertTrue(d.findChildren(QtWidgets.QScrollArea))
      g = APP.primaryScreen().availableGeometry()
      self.assertLess(d.minimumSizeHint().height(), 500)
      self.assertLessEqual(d.height(), g.height())
      d.close()

   def test_hineinschieben(self):
      from pyalc7t import fenster as FE
      g = APP.primaryScreen().availableGeometry()
      w = QtWidgets.QDialog(); w.resize(300, 200); w.show(); APP.processEvents()
      w.move(g.x() + 10, g.y() + g.height() - 50)                # ragt unten hinaus / sticks out at the bottom
      APP.processEvents()
      FE.groesse_begrenzen(w)
      self.assertTrue(g.contains(w.frameGeometry()), (g, w.frameGeometry()))
      w.close()


class Treibertest(unittest.TestCase):
   """Befund 7. / finding 7."""

   def test_titel(self):
      from pyalc7t import treibertestdialog as TD
      T.sprache_setzen("de")
      self.assertEqual(TD.titel("ALC 7000 Expert", "ALC 7000 Expert"), "Treibertest – ALC 7000 Expert")
      self.assertEqual(TD.titel("Ladegerät oben", "ALC 7000 Expert"), "Treibertest – Ladegerät oben (ALC 7000 Expert)")

   def test_kanaele_einzahl_mehrzahl(self):
      T.sprache_setzen("de")
      self.assertEqual(T.t("vm093b.treiber_kanaele_eins") % ("x", 1), "Treiber x · 1 Kanal")
      self.assertEqual(T.t("vm093b.treiber_kanaele_mehr") % ("x", 4), "Treiber x · 4 Kanäle")
      self.assertEqual(T.t("vm093b.treiber_kanaele_mehr", "en") % ("x", 4), "Driver x · 4 channels")

   def test_dialog(self):
      import freigabe_hilfe
      freigabe_hilfe.emulator_freigeben()
      from pyalc7t.alccore import STAT_ENABLED
      from pyalc7t import treibertestdialog as TD
      from test_treibertest import mk
      emu, t = mk("alc7000")

      class Faden(object):
         def auftrag(self, job, text=""):
            job()

      class Geraet(object):
         ui = None; name = "ALC 7000 Expert"; commobject = t; commthread = Faden(); status = STAT_ENABLED
         kanaele = {1: None, 2: None, 3: None, 4: None}; treibertest = None

         def pause_commthread(self): pass
         def resume_commthread(self): pass
         def kopf_zeigen(self): pass
         def show_message(self, m): pass

      d = TD.TreibertestDialog(Geraet())
      self.assertNotIn("(", d.windowTitle())
      self.assertIn("4 Kan", d.geraet_kopf.text())
      self.assertNotIn("Kanal/Kanäle", d.geraet_kopf.text())
      self.assertTrue(d.mtext.placeholderText())                 # leer nicht ohne Erklärung / explained when empty
      d.lesen()
      self.assertLessEqual(d.tab.columnWidth(3), TD.ROH_BREITE)
      self.assertTrue(d.mtext.toPlainText())                     # Mitschnitt des Lesetests / trace of the read test
      self.assertGreaterEqual(d.ptab.columnWidth(1), 200)
      d.ergebnisse = []                                          # keine Rückfrage beim Schließen / no question
      d.done(0)


class HilfeStand(unittest.TestCase):
   """Befund 8: Stand-Datum der Handbücher wird beim Bau gesetzt. / finding 8: the manuals' date is set when building."""

   def test_stand_in_kopie(self):
      sys.path.insert(0, os.path.join(P, "werkzeuge"))
      import handbuch_fassung as hf
      tmp = tempfile.mkdtemp(dir=os.environ["HOME"])
      try:
         d = os.path.join(tmp, "pyalc7t", "Manual", "x")
         os.makedirs(d)
         with open(os.path.join(tmp, "pyalc7t", "alccore.py"), "w", encoding="utf-8") as f:
            f.write('MAC_VERSION="1.2.3"\n')
         for n, alt in (("x.de.html", "27.12.2026"), ("x.en.html", "27 Dec 2026")):
            with open(os.path.join(d, n), "w", encoding="utf-8") as f:
               f.write('<p>Fassung <span class="fassung">1.2.3</span> · Stand <span class="stand">%s</span></p>' % alt)
         self.assertEqual(hf.main([tmp, "1.2.3", "2027-01-05"]), 0)
         with open(os.path.join(d, "x.de.html"), encoding="utf-8") as f:
            self.assertIn('<span class="stand">05.01.2027</span>', f.read())
         with open(os.path.join(d, "x.en.html"), encoding="utf-8") as f:
            self.assertIn('<span class="stand">5 Jan 2027</span>', f.read())
         self.assertEqual(hf.main(["--pruefen", tmp]), 0)
      finally:
         shutil.rmtree(tmp)

   def test_handbuecher_tragen_stand(self):
      sys.path.insert(0, os.path.join(P, "werkzeuge"))
      import handbuch_fassung as hf
      src = os.path.join(P, "src")
      self.assertEqual(hf.stand_fehler(src), [])
      for p in hf.handbuecher(src):
         with open(p, encoding="utf-8") as f:
            self.assertTrue(hf.STAND.search(f.read()), p)


class EtikettenHinweise(unittest.TestCase):
   """Befund 9: „Alle Hinweise bestätigen“ nur mit offenen Hinweisen. / finding 9."""

   def test_knopf(self):
      from pyalc7t import etiketten_hinweise as EH, etiketten_hinweise_dialog as D
      EH.quittieren(alle_=True)
      d = D.HinweisDialog(None); d.show(); APP.processEvents()
      self.assertFalse(d.alle.isEnabled())
      EH.anlegen("info", {"de": "Test-Hinweis 0.9.4", "en": "test note 0.9.4"}, quelle="test", melden=False)
      d.hide(); d.show(); APP.processEvents()                     # frisch geladen beim Zeigen / reloaded on show
      self.assertTrue(d.alle.isEnabled())
      EH.quittieren(alle_=True)
      d.laden()
      self.assertFalse(d.alle.isEnabled())
      d.close()


class RiAuswahl(unittest.TestCase):
   """Ri-Auswahl nur mit Geräten, deren Treiber Ri mißt (Dlyfull T5 nicht). / Ri choice only with Ri-capable devices."""

   def test_dialog_und_api(self):
      from pyalc7t import handeingabe_dialog as HD
      c = QtWidgets.QComboBox()
      HD._geraete_combo(c, mit_anderem=True)
      schl = [c.itemData(i) for i in range(c.count())]
      self.assertEqual(schl[0], "")
      self.assertNotIn("dlyfull-t5", schl)
      self.assertNotIn("alc7000", schl)
      self.assertIn("rim1000", schl)
      HD._geraete_combo(c)
      self.assertIn("dlyfull-t5", [c.itemData(i) for i in range(c.count())])
      api = {g["schluessel"]: g["ri_messen"] for g in H.geraete_api()}
      self.assertFalse(api["dlyfull-t5"])
      self.assertTrue(api["rim1000"])


class Ansprache(unittest.TestCase):
   """Mac-App 0.9.4: Deutsch nie siezen – neutral oder „Du“. Ein „Sie“/„Ihr…“ mitten im Satz ist eine Anrede; am
   Satzanfang meint es „sie“ (die App, die Datei, die Akkus) und ist erlaubt.
   0.9.4: never address the user formally in German – neutral or "Du". "Sie"/"Ihr…" mid-sentence is a formal
   address; at the start of a sentence it means "they/it" and is allowed."""

   import re as _re
   MUSTER = _re.compile(r"(?<![.!?:>\n„“\"…])(?<![.!?:>„“\"…] )\b(Sie|Ihr|Ihre|Ihren|Ihrem|Ihrer|Ihres|Ihnen)\b")

   def _funde(self, text):
      return [text[max(0, m.start() - 30):m.end() + 20] for m in self.MUSTER.finditer(text)]

   def test_texte_de(self):
      ordner = os.path.join(P, "src", "pyalc7t", "texte", "de")
      funde = []
      for n in sorted(os.listdir(ordner)):
         if n.endswith(".toml"):
            d = T._toml(os.path.join(ordner, n))
            for bereich, eintraege in d.items():
               for k, w in (eintraege.items() if isinstance(eintraege, dict) else ()):
                  if isinstance(w, str):
                     funde += ["%s %s.%s: %s" % (n, bereich, k, f) for f in self._funde(w)]
      self.assertEqual(funde, [])

   def test_handbuecher_de(self):
      funde = []
      for teil in ("bedienung", "einrichtung", "schnittstellen", "lexikon"):
         with open(os.path.join(P, "src", "pyalc7t", "Manual", teil, teil + ".de.html"), encoding="utf-8") as f:
            funde += ["%s: %s" % (teil, x) for x in self._funde(f.read())]
      self.assertEqual(funde, [])

   def test_beispiele(self):
      self.assertEqual(T.t("c_treibertestdialog.p_antwort", "de"), "Deine Antwort")
      self.assertTrue(self._funde("Das geht, wenn Sie wollen."))
      self.assertFalse(self._funde("Die App ist fertig. Sie spricht nur mit dem Mac."))


class Fuehlertemperatur(unittest.TestCase):
   """Mac-App 0.9.4: Fühlerwerte im Schnittstellen-Dialog mit dem Dezimalzeichen der Sprache.
   0.9.4: sensor values in the interfaces dialog with the decimal mark of the language."""

   def test_text(self):
      from pyalc7t import schnittstellendialog as SD
      liste = [{"id": "temper-1", "temperatur_c": 21.5}, {"id": "28-0001", "temperatur_c": -3.25}]
      self.assertEqual(SD.fuehler_text(liste, "de"), "temper-1 21,5 °C; 28-0001 -3,2 °C")
      self.assertEqual(SD.fuehler_text(liste, "en"), "temper-1 21.5 °C; 28-0001 -3.2 °C")
      self.assertEqual(SD.fuehler_text([], "de"), "–")

   def test_pi_temperatur(self):
      from pyalc7t import pisystem as PS
      d = {"pi": True, "lesbar": False, "temperatur_c": 48.3}
      self.assertIn("48,3", PS.anzeige(d, "de")[0])
      self.assertIn("48.3", PS.anzeige(d, "en")[0])


if __name__ == "__main__":
   unittest.main()
