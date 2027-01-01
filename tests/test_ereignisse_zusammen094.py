# -*- coding: utf-8 -*-
# Mac-App 0.9.4 (Sicherheitsfehler, VM-Test 0.9.4-2 B4): Browser-Ereignisse dürfen Warnungen nicht verschlucken.
# Bisher faßte ereignisse.aufnehmen gleiche Art + Gerät + Kanal binnen 20 s zusammen; Fühlermeldungen haben keinen
# Kanal → zwei ausfallende Fühler ergaben eine Meldung, eine Übertemperatur nach einem Fühlerausfall am selben Gerät
# fehlte, ebenso die Entwarnung. Jetzt: zusammengefaßt wird nur derselbe Text oder die Doppelmeldung desselben
# Kanal-Übergangs (ursprünglicher Zweck, keine Warnungen). Echter Weg fuehler → meldungen.melden → ereignisse.
# 0.9.4 (safety bug, VM test B4): browser events must not swallow warnings. Merging now only for the same text or a
# duplicate of the same channel transition (the original purpose, never warnings). Real path sensor → melden → events.
import os, sys, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import ereignisse as E, fuehler as FU


class EreignisseZusammen094(unittest.TestCase):

   def setUp(self):
      E.leeren()
      with FU._LOCK:
         FU.WERTE.clear()

   tearDown = setUp

   def _abfrage(self, **zuordnung):
      return FU.Abfrage(dict(an=True, mqtt_topic=",".join(zuordnung), grenze_c=45,
                             zuordnung={"mqtt:" + k: v for k, v in zuordnung.items()}), None)

   def _ausfall(self, a, *sids):
      for s in sids:
         a.wert("mqtt:" + s, 21.0, "MQTT")
      with FU._LOCK:
         for v in FU.WERTE.values():
            v["_t"] -= 1000
      self.assertEqual(sorted(a.pruefen()), sorted("mqtt:" + s for s in sids))

   def _texte(self):
      return [(e["art"], e["text"]) for e in E.liste()["ereignisse"]]

   def test_zwei_fuehler_fallen_aus(self):
      a = self._abfrage(x="g1/k1", y="g1/k2")
      self._ausfall(a, "x", "y")
      t = self._texte()
      self.assertEqual(len(t), 2)
      self.assertTrue(all(art == "warnung" for art, _ in t))
      self.assertTrue(any("x" in s and "g1/k1" in s for _, s in t))
      self.assertTrue(any("y" in s and "g1/k2" in s for _, s in t))

   def test_uebertemperatur_nach_ausfall(self):
      a = self._abfrage(x="g1/k1", y="g1/k2")
      self._ausfall(a, "x", "y")
      a.wert("mqtt:y", 60.0, "MQTT")                # Entwarnung für y + Übertemperatur / all-clear + over-temp
      t = self._texte()
      self.assertEqual(len(t), 4, t)                # 2 Ausfälle, Entwarnung, Übertemperatur
      self.assertTrue(any("60" in s and "45" in s for _, s in t), t)

   def test_ausfall_und_entwarnung(self):
      a = self._abfrage(x="g1/k1")
      self._ausfall(a, "x")
      a.wert("mqtt:x", 22.0, "MQTT")
      t = self._texte()
      self.assertEqual(len(t), 2, t)
      self.assertNotEqual(t[0][1], t[1][1])

   def test_warnung_mit_kanal_nie_verdraengt(self):
      a = E.aufnehmen("warnung", "kurz", geraet="g1", kanal=1)
      b = E.aufnehmen("warnung", "eine längere andere Warnung", geraet="g1", kanal=1)
      self.assertNotEqual(a, b)
      self.assertEqual([s for _, s in self._texte()], ["kurz", "eine längere andere Warnung"])

   def test_doppelmeldung_bleibt_zusammengefasst(self):
      # ursprünglicher Zweck: derselbe Kanal-Übergang aus Beobachter und melden() / original purpose
      a = E.aufnehmen("fertig", "G1 · Kanal 1: fertig", akku="12", geraet="g1", kanal=1)
      b = E.aufnehmen("fertig", "G1 · Kanal 1: fertig – Akku 12, 900 mAh", akku="12", geraet="g1", kanal=1)
      self.assertEqual(a, b)
      c = E.aufnehmen("fehler", "G1 · Kanal 2: abgebrochen", akku="7", geraet="g1", kanal=2)
      d = E.aufnehmen("fehler", "G1 · Kanal 2: kein Akku – Flachkopf-Hinweis", akku="7", geraet="g1", kanal=2)
      self.assertEqual(c, d)
      # gleicher Text zweimal (auch ohne Kanal, auch Warnung) / same text twice
      e = E.aufnehmen("warnung", "Fühler x liefert keine Werte mehr", geraet="g1")
      f = E.aufnehmen("warnung", "Fühler x liefert keine Werte mehr", geraet="g1")
      self.assertEqual(e, f)
      g = E.aufnehmen("system", "Speicher knapp")
      self.assertEqual(g, E.aufnehmen("system", "Speicher knapp"))
      t = self._texte()
      self.assertEqual(len(t), 4)
      self.assertIn("900 mAh", t[0][1])
      self.assertIn("Flachkopf", t[1][1])

   def test_ohne_kanal_anderer_text_getrennt(self):
      a = E.aufnehmen("fehler", "Gerät g1: Verbindung weg", geraet="g1")
      b = E.aufnehmen("fehler", "Gerät g1: Datei nicht schreibbar", geraet="g1")
      self.assertNotEqual(a, b)


if __name__ == "__main__":
   unittest.main()
