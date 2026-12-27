# -*- coding: utf-8 -*-
# Mac-App 0.9.0: Werte externer Temperaturfühler in der Meßdatei (Programmfenster und Dienst), Lesen in Energie,
# Auswertung und Temperaturverlauf; ältere Leser bleiben verträglich.
# Eigenes HOME, offscreen, keine echte Schnittstelle, kein Netz.
# 0.9.0: external temperature sensor values in the measurement file (window and service), read by energy,
# analysis and temperature chart; older readers stay compatible. Own HOME, offscreen, no real port, no network.
import os, re, sys, tempfile, types, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import fuehler as FU

KOPF = ["# Messdatendatei des Programms pyalc7t angelegt 01-02-2025 10:00:00", "#",
        "# Kanal:              1         Programm:     Laden",
        "# Zellenzahl:         4         Akkutyp:      NiCd/NiMH",
        "# Nennspannung:    4.80 V     Ladestrom:    1.000 A",
        "# Nennkapazität:  2.000 Ah    Entladestrom: 0.500 A", "#", "# Messwerte",
        "# Zeit [Sek] Spannung [V] Strom [A]"]


def amw(pfad, mit_geraet):
   z = list(KOPF)
   for k in range(6):
      z.append("  %06d        %.3f      1.000" % (k * 60, 5.0 + 0.01 * k))
      geraet = {"akku": 25.0 + k, "trafo": None, "kuehler": 30.0} if mit_geraet else None
      z.append(FU.temperaturzeile(k * 60, geraet, 20.0 + k).rstrip("\n"))
   z.append("# Programmende: Akku voll")
   with open(pfad, "w", encoding="utf-8") as f:
      f.write("\n".join(z) + "\n")


class Fuehler090(unittest.TestCase):

   def setUp(self):
      self.tmp = tempfile.mkdtemp(dir=os.environ["HOME"])
      with FU._LOCK:
         FU.WERTE.clear()

   def test_zeile(self):
      self.assertIsNone(FU.temperaturzeile(10, None, None))
      self.assertIsNone(FU.temperaturzeile(10, {"akku": None}, None))
      self.assertEqual(FU.temperaturzeile(120, {"akku": 25.34}, None),
                       "# Temperatur: 000120 Akku 25.3 Trafo - Kühlkörper -\n")
      self.assertEqual(FU.temperaturzeile(120, None, 21.06),
                       "# Temperatur: 000120 Akku - Trafo - Kühlkörper - Fühler 21.1\n")

   def test_energie_lesen(self):
      from pyalc7t import energie as EN
      p = os.path.join(self.tmp, "a.amw")
      amw(p, True)
      alt = EN.temperaturen(p)                         # ältere 4-Felder-Form bleibt / old 4-field form stays
      self.assertEqual(alt[0], (0, 25.0, None, 30.0))
      neu = EN.temperaturen(p, mit_fuehler=True)
      self.assertEqual(neu[2], (120, 27.0, None, 30.0, 22.0))
      # nur Fühler: Energie nimmt dessen Höchstwert / sensor only: energy takes its maximum
      q = os.path.join(self.tmp, "b.amw")
      amw(q, False)
      self.assertEqual(EN.temperaturen(q)[0], (0, None, None, None))
      self.assertEqual(EN.aus_amw(q)["temp_max"], 25.0)
      self.assertEqual(EN.aus_amw(p)["temp_max"], 30.0)

   def test_auswertung_und_verlauf(self):
      from pyalc7t import auswertung as AW, verlauf as VER
      q = os.path.join(self.tmp, "b.amw")
      amw(q, False)
      lauf = AW.lauf_lesen(q)
      self.assertEqual([p[4] for p in lauf["punkte"]], [20.0, 21.0, 22.0, 23.0, 24.0, 25.0])
      self.assertEqual(len(VER.temperaturen(q)), 6)
      self.assertIsNotNone(VER.temperaturbild(q, 320, 160, 1.0))

   def test_fuer_kanal(self):
      with FU._LOCK:
         FU.WERTE["ds18b20:28-1"] = dict(id="ds18b20:28-1", name="", quelle="ds18b20", temperatur_c=23.5,
                                         zeit="", kanal="g1/k2")
      self.assertEqual(FU.fuer_kanal("g1", 2), 23.5)
      self.assertIsNone(FU.fuer_kanal("g1", 1))

   def test_dienst_messdatei(self):
      from pyalc7t import dienst as D
      w = types.SimpleNamespace(Progr=0, AKTyp=0, AnzZellen=4, CNenn=2.0, ILad=1.0)
      m = D.Messdatei(self.tmp, 1, "Test", "EMU", 2, w)
      m.schreiben(5.0, 1.0, {"akku": 24.0}, 21.5)     # erste Zeile mit Temperatur / first line with temperature
      m.schreiben(5.0, 1.0, {"akku": 24.0}, 21.5)     # innerhalb 30 s keine weitere / none within 30 s
      m.schreiben(5.0, 1.0, None, None)
      m.schliessen("Test")
      with open(m.pfad, encoding="utf-8") as f:
         text = f.read()
      self.assertEqual(len(re.findall(r"^# Temperatur: ", text, re.M)), 1)
      self.assertIn("Akku 24.0 Trafo - Kühlkörper - Fühler 21.5", text)
      from pyalc7t import energie as EN
      self.assertEqual(EN.temperaturen(m.pfad, mit_fuehler=True)[0][4], 21.5)


if __name__ == "__main__":
   unittest.main()
