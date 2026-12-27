# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Befund 27.12.2026 Kanal 3/4 nachgestellt – laufende Vorgänge mit leerer akku_nr, aber angezeigtem
# Akku (laufend_kanalN.json / zuordnung_kanalN.json genau im Format der Fassung 0.9.2) werden nach dem Programmneustart
# still dem eindeutigen Akku zugeordnet, weitergeführt und am Ende als Vorgang gespeichert; mehrdeutig → Rückfrage;
# Start über die Schnittstelle nie ohne Akku. Nur Emulator (Pseudo-Terminal), nie eine echte Schnittstelle.
# 0.9.2: finding 2026-12-27 channel 3/4 re-enacted – running processes with an empty akku_nr but a shown battery
# (files exactly in the 0.9.2 format) are silently assigned to the unambiguous battery after a restart, continued and
# saved as a run at the end; ambiguous → question; never start via the interface without a battery. Emulator only.
import datetime, json, os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets
from pyalc7t import emulator as E
from pyalc7t.alccore import *

APP = None; ALC = None; EMU = None
FRAGEN = []
WORK = os.path.join(os.environ["HOME"], "work")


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


def logbuch(nr):
   from pyalc7t import akkudb
   with akkudb.db() as c:
      return [(r["art"], r["text"]) for r in c.execute("SELECT art, text FROM logbuch WHERE nummer=? ORDER BY id", (nr,))]


def vorgaenge(nr):
   from pyalc7t import akkudb
   with akkudb.db() as c:
      return [dict(r) for r in c.execute("SELECT * FROM vorgaenge WHERE nummer=? ORDER BY id", (nr,))]


def laufend(anzeige, progr, tstart, zeit, richtung):
   """Struktur wie ~/Library/Application Support/pyalc7t/laufend_kanal3.json vom 27.12.2026 (Kopie des Formats).
   structure as the real laufend_kanal3.json of 2026-12-27 (copy of the format, not the file)."""
   return {"akku_nr": "", "akku_anzeige": anzeige, "Beschreibung": "Akku %s" % anzeige, "Progr": progr,
           "CLad": 0.0622, "CEntl": 0.6776, "CEntlAlt": 0.0, "CMessAlt": 0.67, "CFlag": False, "UMin": 0.997,
           "UMax": 1.233, "DPMax": 1.227, "DP": 0.0, "IRichtg": richtung, "ILad": 0.5, "IEntl": 0.22,
           "letzte_entnahme": None, "ph_usum": 22.4, "ph_isum": 9.851, "ph_n": 19, "ph_umax": 1.227,
           "ph_ulast": 1.227, "ph_liste": [{"art": "E", "ah": 0.68, "sek": 11387}], "ph_u0": 1.079,
           "TStart": tstart.isoformat(), "ph_start": (zeit - datetime.timedelta(minutes=7)).isoformat(),
           "zeit": zeit.isoformat(), "ordner": WORK}


def setUpModule():
   global APP, ALC, EMU
   from pyalc7t import plattform, alckanal, akkudb
   plattform.mitteilung = lambda *a, **k: None                    # nie osascript / never osascript
   os.makedirs(WORK, exist_ok=True)
   jetzt = datetime.datetime.now()
   with akkudb.db() as c:
      for nr in ("55", "56", "57", "61", "62"):
         c.execute("INSERT INTO akkus(nummer,datum) VALUES(?,?)", (nr, "2026-12-27"))
   daten = plattform.daten_ordner()
   # Kanal 3: Akku 57 (wie Befund), Kanal 4: Akku 56 (wie Befund), Kanal 2: widersprüchlich 61/62
   # channel 3: battery 57, channel 4: battery 56 (as found), channel 2: contradictory 61/62
   for kan, anz, zu, richtung in ((3, "57", "57", STRR_LADEN), (4, "56", "56", STRR_ENTLADEN), (2, "61", "62", STRR_LADEN)):
      tstart = jetzt - datetime.timedelta(hours=3, minutes=kan)
      with open(os.path.join(daten, "laufend_kanal%d.json" % kan), "w") as f:
         json.dump(laufend(anz, PROG_ENTLADEN_LADEN, tstart, jetzt - datetime.timedelta(seconds=40), richtung), f)
      with open(os.path.join(daten, "zuordnung_kanal%d.json" % kan), "w") as f:
         json.dump({"akku_nr": "", "akku_anzeige": zu, "zeit": (jetzt - datetime.timedelta(hours=1)).isoformat(),
                    "zugeordnet": (jetzt - datetime.timedelta(hours=1)).isoformat()}, f)
      with open(os.path.join(WORK, "0_kanal%d.amw" % kan), "w") as f:
         f.write("# Messdatendatei des Programms pyalc7t\n# Kanal: %d  Programm: Entl./Laden\n" % kan)
         for n in range(20):
            f.write("  %06d        %.3f      %.3f\n" % (n * 60, 1.10 + 0.005 * n, 0.22))
   EMU = E.Alc7000Emulator(zeitraffer=1)
   for i in (1, 2, 3):                                            # Kanäle 2–4 laufen Entl./Laden am Gerät
      EMU.kan[i].update(f=PROG_ENTLADEN_LADEN, u=1, i=500, e=220, k=110, a=1, s=1, t=0)
      EMU.kan[i]["akku"].zellen = 1; EMU.kan[i]["akku"].soc = 0.5; EMU.kan[i]["akku"].vorhanden = True
   port, _ = E.pty_starten(EMU, verzoegerung=0.002)
   assert port.startswith("/dev/ttys"), port
   from pyalc7t.alcconfig import ALCCONFIG
   ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
   ALCCONFIG.put("pyalc7t", "workdir", WORK); ALCCONFIG.put("pyalc7t", "position", [60, 60])
   ALCCONFIG.put("pyalc7t", "version", VERSION); ALCCONFIG.put("pyalc7t", "delay", 0)
   ALCCONFIG.put("pyalc7t", "geraete", [dict(modell="alc7000", port=port, name="A7")])
   ALCCONFIG.save()
   APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
   for n in ("critical", "warning", "information"):
      setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: None))
   QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes)
   alckanal.cls_kanal._akku_fragen = lambda self, text: FRAGEN.append((self.kanalnummer, text))
   alckanal.cls_kanal._uebernahme_fragen = lambda self, nr, seit, text: FRAGEN.append((self.kanalnummer, text))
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
   assert warte(lambda: all(ALC.kanaele[s].Aufz for s in (2, 3, 4)), 30), "Fortsetzen fehlt / resume missing"


def tearDownModule():
   if ALC is not None and hasattr(ALC, "do_Exit"):
      ALC.do_Exit()


class FortsetzenOhneAkku(unittest.TestCase):
   def test_1_kanal3_und_4_still_uebernommen_und_gespeichert(self):
      """K3/K4 wie am 27.12.: nach dem Neustart still Akku 57 bzw. 56, keine Rückfrage, am Ende je ein Vorgang.
      K3/K4 as on 27 Dec: after the restart silently battery 57/56, no question, one run each at the end."""
      for kan, nr in ((3, "57"), (4, "56")):
         k = ALC.kanaele[kan]
         self.assertEqual(k.akku_nr, nr)
         self.assertEqual([f for f in FRAGEN if f[0] == kan], [])
         lb = logbuch(nr)
         self.assertTrue(any(a == "start" and "übernommen" in t for a, t in lb), lb)
         self.assertTrue(any(a == "info" and "fortgesetzt" in t for a, t in lb), lb)
         with open(k._laufend_pfad()) as f:
            self.assertEqual(json.load(f)["akku_nr"], nr)               # auch gesichert / saved as well
      for kan in (3, 4):
         EMU.am_geraet_beenden(kan, s=2)
      self.assertTrue(warte(lambda: not ALC.kanaele[3].Aufz and not ALC.kanaele[4].Aufz, 20))
      for nr in ("57", "56"):
         v = vorgaenge(nr)
         self.assertEqual(len(v), 1, (nr, v))
         self.assertEqual(v[0]["programm"], "Entladen/Laden")
         self.assertTrue(v[0]["messdatei"] and os.path.isfile(v[0]["messdatei"]), v[0])
         self.assertTrue(any(a == "ende" for a, t in logbuch(nr)), logbuch(nr))

   def test_2_mehrdeutig_fragt(self):
      """K2: Laufdatei zeigt 61, Zuordnung 62 → nicht raten, fragen. / contradictory → ask, do not guess."""
      self.assertEqual(ALC.kanaele[2].akku_nr, "")
      self.assertTrue(any(f[0] == 2 for f in FRAGEN), FRAGEN)

   def test_3_start_ueber_schnittstelle_nur_mit_akku(self):
      """K1: Start über die Schnittstelle ohne Akku wird abgelehnt; mit eindeutig gezeigtem Akku 55 zugeordnet.
      K1: interface start without a battery is refused; with the unambiguously shown battery 55 it is assigned."""
      from pyalc7t import zustand
      k = ALC.kanaele[1]
      self.assertTrue(warte(lambda: not k.busy, 10))
      k.akku_nr = ""; k.akku_anzeige = ""
      self.assertIsNone(k._eindeutiger_akku(""))
      self.assertEqual(k.akku_vor_start(), "")
      k.akku_anzeige = "55"
      self.assertEqual(k.akku_vor_start(), "55")
      self.assertEqual(k.akku_nr, "55")
      k.akku_nr = ""; k.akku_anzeige = ""
      self.assertTrue(k.AkStatus == AKSTAT_AKKU_ANG and k.CNenn and k.KanStatus != KSTAT_AKTIV)
      ok, text = zustand.start_stopp(k, "start")
      self.assertFalse(ok)
      self.assertIn("Kein Akku zugeordnet", text)
      self.assertNotEqual(k.KanStatus, KSTAT_AKTIV)

   def test_0_belegter_akku_nicht_doppelt(self):
      """Ein Akku, der an einem anderen Kanal hängt, wird nicht still übernommen. / a battery held elsewhere is not
      adopted silently."""
      self.assertEqual(ALC.kanaele[3].akku_nr, "57")
      self.assertIsNone(ALC.kanaele[1]._eindeutiger_akku("57"))

   def test_4_kachel_start_nur_mit_akku(self):
      """Kachel-Start: ohne Akku und ohne Wahl kein Start; mit eindeutig gezeigtem Akku 55 Start samt Logbuch-Start.
      tile start: no battery and no choice → no start; with the shown battery 55 → start plus log start entry."""
      k = ALC.kanaele[1]; kw = k.kwidget
      self.assertTrue(warte(lambda: not k.busy, 10))
      gewaehlt = []
      kw.akku_zuordnen = lambda: gewaehlt.append(1)               # Nutzer wählt keinen / user chooses none
      k.akku_nr = ""; k.akku_anzeige = ""
      kw.do_start()
      self.assertEqual(gewaehlt, [1])
      time.sleep(1.0); QtWidgets.QApplication.processEvents()
      self.assertNotEqual(k.KanStatus, KSTAT_AKTIV)
      k.akku_anzeige = "55"
      kw.do_start()
      self.assertTrue(warte(lambda: k.KanStatus == KSTAT_AKTIV and not k.busy, 25))
      self.assertEqual(k.akku_nr, "55")
      self.assertTrue(warte(lambda: any(a == "start" and "Kachel" in t for a, t in logbuch("55")), 10), logbuch("55"))
      k.do_stop(); self.assertTrue(warte(lambda: not k.busy and k.KanStatus != KSTAT_AKTIV, 20))


if __name__ == "__main__":
   unittest.main()
