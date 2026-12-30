# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (neunter Windows-Test): Ladelotse-Fenster auf Englisch INTERAKTIV durchlaufen (Akku eingeben,
# Vorschläge, Zweck, Kanalwahl mit belegtem besten Kanal, andere Kanäle, Spannungsprüfung, Warten, Leg los) und alle
# sichtbaren Texte (Beschriftungen, Knöpfe, Listen, Auswahlfelder, Hinweisfenster, Meldungen) auf deutsche Reste
# prüfen; dazu die Wache für modale Meldungen über sich selbst löschenden Fenstern (Absturz 0xc0000374) und die
# Zuordnen-Rückfrage. Nur Emulator (Pseudo-Terminal), nie eine echte Schnittstelle; eigenes HOME im Scratch-Ordner.
# 0.9.3 (ninth Windows test): walk the charging pilot window INTERACTIVELY in English and check every visible text
# for German leftovers; plus the guard for modal message boxes over self-deleting windows (crash 0xc0000374) and the
# assign question. Emulator only (pseudo terminal), never a real port; own HOME in the scratch folder.
import os, re, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtWidgets
from pyalc7t import emulator as E
from pyalc7t.alccore import *

APP = None; ALC = None; EMU = None
BOXEN = []
_ORIG_INFO = QtWidgets.QMessageBox.information        # Original von Qt (vor Aufzeichner/Übersetzung) / Qt original
WORK = os.path.join(os.environ["HOME"], "work")
# Deutsche Wörter, die in englischen Texten nicht vorkommen dürfen (Nutzerdaten sind englisch gewählt)
# German words that must not appear in English texts (user data is chosen in English)
DEUTSCH = re.compile(r"(?<![A-Za-z])(Akku|Kanal|belegt|frei|Spannung|prüfen|Laden|Entladen|wäre|Vorschl\w*|Meldung|"
                     r"Sobald|mit|aber|und|oder|nicht|für|gestartet|Zelle\w*|etwa|ca\.|Liegt|Erstaufnahme|Einlaufen|"
                     r"Auffrischen|Kapazität|Schlechter|Voll|machen|Hinweis|Nächst\w*|zuordnen|Unbekannt\w*|"
                     r"wählen|lassen|Gerät|läuft|Pflege\w*)(?![A-Za-z])|[äöüß]")


def warte(bed, frist=20.0):
   ende = time.monotonic() + frist
   while time.monotonic() < ende:
      QtWidgets.QApplication.processEvents()
      try:
         if bed():
            return True
      except Exception:
         pass
      time.sleep(0.03)
   return False


def texte_von(w):
   """Alle sichtbaren Texte eines Fensters. / all visible texts of a window."""
   erg = [("titel", w.windowTitle())]
   for c in [w] + w.findChildren(QtWidgets.QWidget):
      if not c.isVisibleTo(w) and c is not w:
         continue
      n = type(c).__name__
      if isinstance(c, (QtWidgets.QLabel, QtWidgets.QAbstractButton)):
         erg.append((n, c.text()))
      elif isinstance(c, QtWidgets.QGroupBox):
         erg.append((n, c.title()))
      if isinstance(c, QtWidgets.QComboBox):
         m = c.model()                     # angezeigter Text (itemText liefert absichtlich Deutsch)
         erg += [(n + " item", m.data(m.index(i, c.modelColumn()), QtCore.Qt.DisplayRole)) for i in range(c.count())]
      if isinstance(c, QtWidgets.QListWidget):
         erg += [(n + " zeile", c.item(i).data(QtCore.Qt.DisplayRole)) for i in range(c.count())]
      if isinstance(c, QtWidgets.QLineEdit):
         erg.append((n + " platzhalter", c.placeholderText()))
   return [(q, re.sub(r"<[^>]+>", "", t or "")) for q, t in erg if (t or "").strip()]


def deutsch(texte):
   """Texte mit deutschen Wörtern (Typname des Akkus ausgenommen). / texts with German words."""
   return [(q, t) for q, t in texte if DEUTSCH.search(t.replace("Pack AA NiMH 2000", ""))]


def setUpModule():
   global APP, ALC, EMU
   from pyalc7t import plattform, alckanal, texte, qt_sprache, boxwache, akkudb
   plattform.mitteilung = lambda *a, **k: None                    # nie osascript / never osascript
   os.makedirs(WORK, exist_ok=True)
   EMU = E.Alc7000Emulator(zeitraffer=1)
   for i in range(4):
      EMU.kan[i]["akku"].vorhanden = True; EMU.kan[i]["akku"].zellen = 4; EMU.kan[i]["akku"].soc = 0.5
      EMU.kan[i].update(u=4, s=1)
   EMU.kan[0].update(f=PROG_LADEN, i=1000, e=400, k=200, a=1, s=1, t=0)     # Kanal 1 belegt / channel 1 busy
   # Mac-App 0.9.3.1: Kanal 2 teilt den Ladeteil mit Kanal 1 und ist damit auch belegt – „nächstbester“ ist jetzt
   # Kanal 3/4; dafür dort kleinere Ströme vorbelegen (Summe 3+4 höchstens 1 A). / 0.9.3.1: channel 2 shares the
   # charging section with channel 1 and is busy too – "next best" is now channel 3/4; smaller preset currents there.
   for i in (2, 3):
      EMU.kan[i].update(i=400, e=400)
   port, _ = E.pty_starten(EMU, verzoegerung=0.002)
   assert port.startswith("/dev/ttys"), port
   from pyalc7t.alcconfig import ALCCONFIG
   ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
   ALCCONFIG.put("pyalc7t", "workdir", WORK); ALCCONFIG.put("pyalc7t", "position", [60, 60])
   ALCCONFIG.put("pyalc7t", "version", VERSION); ALCCONFIG.put("pyalc7t", "delay", 0)
   ALCCONFIG.put("pyalc7t", "geraete", [dict(modell="alc7000", port=port, name="A7")])
   ALCCONFIG.put("pyalc7t", "lotse_an", True)
   ALCCONFIG.save()
   APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
   # Aufzeichner VOR qt_sprache: sie bekommen die übersetzten Texte / recorders BEFORE qt_sprache: translated texts
   for n in ("critical", "warning", "information"):
      setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: BOXEN.append(tuple(a[1:3]))))
   QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: (BOXEN.append(tuple(a[1:3])),
                                                                  QtWidgets.QMessageBox.Yes)[1])
   texte.sprache_setzen("en"); qt_sprache.einrichten(APP, "en")
   alckanal.cls_kanal._akku_fragen = lambda self, text: None
   alckanal.cls_kanal._uebernahme_fragen = lambda self, nr, seit, text: None
   alckanal.cls_kanal._abweichung_melden = lambda self, liste: None
   from pyalc7t.pyalc7tmain import cls_alc7t

   class A:
      instance = ""
   ALC = cls_alc7t(A())
   assert warte(lambda: all(ALC.kanaele.get(s) is not None and ALC.kanaele[s].status == STAT_ENABLED
                            and ALC.kanaele[s].Progr != PROG_UNKNOWN for s in (1, 2, 3, 4)), 40)
   from pyalc7t import sammlungen as SA
   co = ALC.kanaele[1].alc7t.commobject
   SA.erststart_merken(co.b, getattr(co, "seriennummer", "") or "")
   SA.freigeben(co.b, getattr(co, "seriennummer", "") or "", True)
   assert warte(lambda: ALC.kanaele[1].KanStatus == KSTAT_AKTIV, 20)
   with akkudb.db() as c:
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,profil) VALUES(?,?,?,?,?,?,?)",
                ("Pack AA NiMH 2000", AKKU_TYP_NIMH, 4, 2.0, 1.0, 0.4, "normal"))
      vid = c.execute("SELECT id FROM vorlagen WHERE name=?", ("Pack AA NiMH 2000",)).fetchone()[0]
      for nr in ("L1", "L2"):
         c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES(?,?,date('now'))", (nr, vid))


def tearDownModule():
   if ALC is not None and hasattr(ALC, "do_Exit"):
      ALC.do_Exit()


class A_LotseEnglisch(unittest.TestCase):
   def test_1_durchlauf(self):
      """Ganzer Ablauf auf Englisch; jede Stufe ohne deutsche Wörter. / whole flow in English without German words."""
      from pyalc7t import lotse_dialog as LD, lotse
      d = LD.LotseDialog(ALC, None)
      d.show()
      funde = {}

      def sammeln(stufe):
         for _ in range(5):
            APP.processEvents()
         t = texte_von(d) + [("box", b.text()) for b in d.findChildren(QtWidgets.QMessageBox)]
         t += [("statisch", x) for b in BOXEN for x in b if isinstance(x, str)]
         BOXEN.clear()
         f = deutsch(t)
         if f:
            funde[stufe] = f
         return t
      sammeln("leer")
      d.nummer.setText("L1"); d.akku_laden()
      self.assertIsNotNone(d.a)
      alle = sammeln("akku")
      self.assertTrue(any(t.startswith("Battery L1") for q, t in alle), alle)
      self.assertTrue(any("First check-in – " in t for q, t in alle), alle)
      d.zweck_waehlen("voll")
      alle = sammeln("kanal")
      self.assertIsNotNone(d.erg)
      self.assertIsNotNone(d.erg["belegt_besser"], d.kanaltext.text())   # Kanal 1 ist belegt / channel 1 busy
      kt = d.kanaltext.text()
      self.assertIn("would be best", kt); self.assertNotIn("etwa", kt); self.assertIn("approx.", kt)
      for i in range(d.andere.count()):                                  # anderer Kanal, auch belegter
         d.anderer_kanal(i)
         sammeln("andere%d" % i)
      d.naechstbester()
      sammeln("naechstbester")
      d.pruefen()
      alle = sammeln("pruefen")
      self.assertTrue(d.pruef_text.text().startswith(("✔", "⚠", "✖")), d.pruef_text.text())
      d.zweck_waehlen("voll")
      d.warten()
      alle = sammeln("warten")
      self.assertTrue(any(q == "box" and t.startswith("As soon as") for q, t in alle), alle)
      self.assertTrue(warte(lambda: any(p["nummer"] == "L1" for p in lotse.plaene()), 5))
      d.plaene_laden()
      sammeln("plaene")
      # Leg los mit L2 auf dem nächstbesten Kanal / go with L2 on the next best channel
      d.nummer.setText("L2"); d.akku_laden(); d.zweck_waehlen("voll"); d.naechstbester(); d.pruefen()
      self.assertTrue(d.pruef_ok, d.pruef_text.text())
      kanal = ALC.geraete[0].kanaele[int(d.wahl["kanal"])]
      d.leg_los()
      self.assertTrue(warte(lambda: kanal.KanStatus == KSTAT_AKTIV, 30), d.pruef_text.text())
      self.assertTrue(warte(lambda: (d.meldungen_laden() or True) and
                            any("started for battery L2" in d.meldliste.item(i).text()
                                for i in range(d.meldliste.count())), 20),
                      [d.meldliste.item(i).text() for i in range(d.meldliste.count())])
      sammeln("gestartet")
      for z in ("leer_voll", "erstaufnahme", "messen", "einlaufen", "auffrischen", "pflege"):
         d.nummer.setText("L1"); d.akku_laden(); d.zweck_waehlen(z)
         sammeln("zweck_" + z)
      kanal.do_stop(); warte(lambda: kanal.KanStatus != KSTAT_AKTIV, 20)
      lotse.plan_entfernen("L1"); lotse.plan_entfernen("L2")
      d.close()
      self.maxDiff = None
      self.assertEqual(funde, {})

   def test_2_deutsch_ohne_etwa_ca(self):
      """Deutsch: kein doppeltes „etwa ca.“ mehr. / German: no doubled "etwa ca." any more."""
      from pyalc7t import texte as T, lotse as L
      dauer = L.dauer_text(8460)
      for k in ("belegt_besser", "wahl", "nv_besser"):
         t = T.t("lotse_dlg." + k, "de", titel="X", frei=T.t("lotse_dlg.frei_in", "de", dauer=dauer), dauer=dauer,
                 zweck="Voll machen", programm="Laden", ilad="1", ientl="0,4", aufforderung="")
         self.assertNotIn("etwa ca.", t)
         self.assertNotIn("etwa", t)


class B_Boxwache(unittest.TestCase):
   def _szenario(self, mit_box_klasse):
      """Fenster mit WA_DeleteOnClose, statische Box offen, Fenster wird währenddessen geschlossen, dann die Box.
      window with WA_DeleteOnClose, static box open, the window is closed meanwhile, then the box."""
      import shiboken6
      from pyalc7t import boxwache
      d = QtWidgets.QDialog(); d.setAttribute(QtCore.Qt.WA_DeleteOnClose); d.show()
      zustand = {}

      def schliessen():
         zustand["attr_waehrend"] = d.testAttribute(QtCore.Qt.WA_DeleteOnClose)
         d.close()

      def box_zu():
         for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
               w.reject()
      QtCore.QTimer.singleShot(60, schliessen)
      QtCore.QTimer.singleShot(200, box_zu)
      echte = boxwache.bewacht(mit_box_klasse)
      echte(d, "T", "Text")
      self.assertFalse(zustand["attr_waehrend"])          # während der Box kein Löschen beim Schließen
      self.assertTrue(shiboken6.isValid(d))                # nach der Box noch da / still there after the box
      QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
      APP.processEvents()
      warte(lambda: not shiboken6.isValid(d), 3)
      self.assertFalse(shiboken6.isValid(d))               # danach sicher gelöscht / deleted safely afterwards

   def test_dreimal(self):
      for _ in range(3):
         self._szenario(_ORIG_INFO)

   def test_offen_bleibt(self):
      """Fenster bleibt offen → WA_DeleteOnClose wieder an. / window stays open → attribute restored."""
      from pyalc7t import boxwache
      d = QtWidgets.QDialog(); d.setAttribute(QtCore.Qt.WA_DeleteOnClose); d.show()
      QtCore.QTimer.singleShot(80, lambda: [w.reject() for w in QtWidgets.QApplication.topLevelWidgets()
                                             if isinstance(w, QtWidgets.QMessageBox) and w.isVisible()])
      boxwache.bewacht(_ORIG_INFO)(d, "T", "Text")
      self.assertTrue(d.testAttribute(QtCore.Qt.WA_DeleteOnClose))
      d.close()

   def test_lotse_hinweis_nicht_modal(self):
      """Lotse „Warten“: Hinweis nicht modal, Fenster samt Hinweis schließbar. / note non-modal, closable."""
      import shiboken6
      from pyalc7t import lotse_dialog as LD, lotse
      d = LD.oeffnen(ALC, "L1", "voll")
      self.assertTrue(warte(lambda: d.erg is not None, 5))
      if d.erg["belegt_besser"] is None:
         self.skipTest("kein belegter bester Kanal / no busy best channel")
      d.warten()
      box = d._hinweis
      self.assertFalse(box.isModal())
      self.assertTrue(box.isVisible())
      d.close()
      QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
      warte(lambda: not shiboken6.isValid(box), 3)
      self.assertFalse(shiboken6.isValid(box))
      lotse.plan_entfernen("L1")


   def test_belegt_hinweis_nicht_modal(self):
      """Zehnter Windows-Test: belegten Kanal in „Anderer Kanal“ gewählt → Hinweis erst nach dem Schließen der Liste,
      nicht modal, Lotse bleibt bedienbar. / tenth Windows test: busy channel chosen → note deferred, non-modal."""
      from pyalc7t import lotse_dialog as LD
      d = LD.oeffnen(ALC, "L1", "voll")
      self.assertTrue(warte(lambda: d.erg is not None, 5))
      belegt = [i for i in range(d.andere.count()) if (d.andere.itemData(i) or {}).get("belegt")]
      if not belegt:
         self.skipTest("kein belegter Kanal in der Liste / no busy channel in the list")
      d._hinweis = None
      d.anderer_kanal(belegt[0])
      self.assertIsNone(d._hinweis)                        # erst im nächsten Durchlauf / only in the next pass
      self.assertTrue(warte(lambda: d._hinweis is not None, 3))
      box = d._hinweis
      self.assertTrue(box.isVisible())
      self.assertFalse(box.isModal())
      self.assertEqual(box.windowModality(), QtCore.Qt.NonModal)
      self.assertIsNone(QtWidgets.QApplication.activeModalWidget())
      self.assertIsNone(QtWidgets.QWidget.mouseGrabber())
      self.assertTrue(d.isEnabled())
      self.assertTrue(box.text().endswith("is busy."), box.text())
      box.close(); d.close()
      APP.processEvents()


class C_Zuordnen(unittest.TestCase):
   def test_rueckfrage_englisch(self):
      from pyalc7t import texte as T
      self.assertEqual(T.t("zuordnen.titel", "en", n=2), "Channel 2: assign battery?")
      txt = T.t("zuordnen.text", "en", n=2, vorgang=T.uebersetzen("Laden vom Programm gestartet", "en"))
      self.assertIn("Charge started by the program.", txt)
      self.assertEqual(deutsch([("t", txt), ("k", T.t("zuordnen.waehlen", "en")),
                                ("k", T.t("zuordnen.unbekannt", "en")), ("k", T.t("zuordnen.zuletzt", "en", nr="5")),
                                ("kachel", T.uebersetzen("Unbekannter Akku – zuordnen?", "en"))]), [])


class D_CsvName(unittest.TestCase):
   def test_namen(self):
      from pyalc7t import auswertung_dialog as A
      self.assertEqual(A.dateiname_sprache("2026-12-27 23-45 Laden Kanal 1", "en"), "2026-12-27 23-45 Charge Channel 1")
      self.assertEqual(A.dateiname_sprache("2026-12-27 23-45-10 Gerät 1 Kanal 2", "en"),
                       "2026-12-27 23-45-10 Device 1 Channel 2")
      self.assertEqual(A.dateiname_sprache("0_kanal1", "en"), "0_channel1")
      self.assertEqual(A.dateiname_sprache("2026-12-27 Entladen-Laden Kanal 3", "en"),
                       "2026-12-27 Discharge-charge Channel 3")
      self.assertEqual(A.dateiname_sprache("2026-12-27 23-45 Laden Kanal 1", "de"), "2026-12-27 23-45 Laden Kanal 1")


if __name__ == "__main__":
   unittest.main()
