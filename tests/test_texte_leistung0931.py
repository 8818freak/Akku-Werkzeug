# -*- coding: utf-8 -*-
# Mac-App 0.9.3.1 (Leistung): Vorauswahl der %-Muster in texte.ueber(). Geprüft wird, daß die Vorauswahl
# (_VORAUSWAHL=True) für alle Katalogvorlagen mit Beispielwerten, für zusammengesetzte Zeilen und für unbekannte Texte
# genau dasselbe liefert wie der volle Durchlauf aller Muster (_VORAUSWAHL=False, Verhalten bis 0.9.3), daß die
# Vorauswahl nie ein passendes Muster ausläßt (auch „$“ vor einem Zeilenende am Schluß, „%%“) und daß eine
# Übersetzung im Mittel schnell genug ist (großzügige Zeitgrenze). Ohne Qt.
# 0.9.3.1 (performance): pre-selection of the %-patterns in texte.ueber(). Checks that the pre-selection gives exactly
# the same as trying all patterns (behaviour up to 0.9.3) for all catalogue templates with sample values, composite
# lines and unknown texts, that it never skips a matching pattern (also "$" before one final line end, "%%"), and that
# a translation is fast enough on average (generous time limit). No Qt.
import os, random, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from pyalc7t import texte as T

# Beispielwerte je Platzhaltertyp (Text, bekannter Text, Zahl, Dezimalkomma, Trenner im Wert)
# sample values per placeholder type (text, known text, number, decimal comma, separator inside the value)
WERTE_S = ("Beispiel", "Akku 3", "A7 · Kanal 1", "")
WERTE_D = ("12", "1,234", "-3")


def _fuellen(vorlage, ws, wd):
   """%-Vorlage mit einem Satz Beispielwerte füllen. / fill a %-template with one set of sample values."""
   def f(m):
      g = m.group(0)
      if g == "%%":
         return "%"
      return ws if g.endswith("s") else wd
   return T._RE_PL.sub(f, vorlage)


_VORRAT = {}


def _beispiele(code="en"):
   """Einmal je Lauf gebaut (siehe _beispiele_bauen). / built once per run."""
   if code not in _VORRAT:
      _VORRAT[code] = _beispiele_bauen(code)
   return _VORRAT[code]


def _beispiele_bauen(code):
   """Exakte Katalogtexte und gefüllte %-Vorlagen samt Abwandlungen. / exact texts and filled templates + variants."""
   T._laden()
   out = []
   for de in T._UE[code]:
      if "%" not in de:
         out.append(de)
         continue
      for ws in WERTE_S:
         for wd in WERTE_D[:2] if ws == "Beispiel" else WERTE_D[:1]:
            out.append(_fuellen(de, ws, wd))
   r = random.Random(931)
   vorrat = list(out)
   for _ in range(400):                      # zusammengesetzte Zeilen / composite lines
      a, b = r.choice(vorrat), r.choice(vorrat)
      out.append(r.choice((" · ", "; ", ": ", " → ", "\n")).join((a, b)))
   for x in vorrat[::25]:                    # Rand: Leerraum, Zeilenende, Doppelpunkt / edges
      out.extend((x + "\n", " " + x, x + ":", T.PROGRAMMNAME + " – " + x))
   woerter = "der Akku ist voll und Kanal drei belegt aber nicht frei Schnittstelle Fehler % –".split()
   for _ in range(300):                       # unbekannte Texte / unknown texts
      out.append(" ".join(r.choice(woerter) for _ in range(r.randint(1, 9))))
   return out


class Vorauswahl(unittest.TestCase):

   def tearDown(self):
      T._VORAUSWAHL = True

   def test_gleiches_ergebnis_wie_voller_durchlauf(self):
      texte_ = _beispiele()
      T._VORAUSWAHL = False
      alt = [T.ueber(x, "en") for x in texte_]
      T._VORAUSWAHL = True
      T._kandidaten_cache.clear()
      neu = [T.ueber(x, "en") for x in texte_]
      ungleich = [(x, a, b) for x, a, b in zip(texte_, alt, neu) if a != b]
      self.assertEqual(ungleich[:5], [], "%d von %d Texten anders" % (len(ungleich), len(texte_)))
      # zweiter Durchlauf aus dem Zwischenspeicher / second pass from the cache
      self.assertEqual([T.ueber(x, "en") for x in texte_], neu)

   def test_kein_passendes_muster_ausgelassen(self):
      T._laden()
      muster = T._MUSTER["en"]
      for x in _beispiele()[::10]:
         kand = set(T._INDEX["en"].kandidaten(x))
         for i, (rx, _v, _n) in enumerate(muster):
            if rx.match(x):
               self.assertIn(i, kand, "Muster %r fehlt für %r" % (rx.pattern, x))

   def test_raender_und_zeilenende(self):
      self.assertEqual(T._raender("Akku %s: %d %% voll"), ("Akku ", " % voll", ": "))
      self.assertEqual(T._raender("%s"), ("", "", ""))
      self.assertEqual(T._raender("%d%% von %s"), ("", "", "% von "))
      vorlagen = ["Akku %s fertig", "%s fertig", "%s: %s", "Kanal %d", "%s", "x%%%s%%y"]
      rx = [T._muster(v)[0] for v in vorlagen]
      vw = T._Vorauswahl([T._raender(v) for v in vorlagen])
      for x in ("Akku 3 fertig", "Akku 3 fertig\n", "3 fertig\n", "a: b\n", "Kanal 2\n", "Kanal 2\n\n", "x%1%y",
                "x%1%y\n", "", "\n", "Akku  fertig"):
         soll = tuple(i for i, r in enumerate(rx) if r.match(x))
         self.assertEqual(tuple(i for i in vw.kandidaten(x) if rx[i].match(x)), soll, repr(x))

   def test_zeit(self):
      texte_ = _beispiele()[:12000]
      T._kandidaten_cache.clear()
      t0 = time.perf_counter()
      for x in texte_:
         T.ueber(x, "en")
      kalt = (time.perf_counter() - t0) / len(texte_)
      t0 = time.perf_counter()
      for x in texte_:
         T.ueber(x, "en")
      warm = (time.perf_counter() - t0) / len(texte_)
      # großzügig (bis 0.9.3 etwa 600 µs je Treffer, 3 ms je Fehltreffer) / generous (up to 0.9.3 ~600 µs per hit)
      self.assertLess(kalt, 400e-6, "kalt %.0f µs" % (kalt * 1e6))
      self.assertLess(warm, 200e-6, "warm %.0f µs" % (warm * 1e6))


if __name__ == "__main__":
   unittest.main()
