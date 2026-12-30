# -*- coding: utf-8 -*-
# Mac-App 0.9.3.1: erste vierstellige Fassung. Prüft, daß alle Versionsvergleiche (Updateprüfung, Pi-Aktualisierung,
# Signaturkopf, alccore) vierstellige Fassungen richtig einordnen, daß die Bauvorschriften die Fassung aus MAC_VERSION
# nehmen und daß die Android-App versionName = MAC_VERSION und versionCode nach dem Schema
# Haupt×1000000 + Neben×10000 + Stufe×100 + Korrektur trägt (0.9.3.1 → 90301, größer als das alte 930).
# 0.9.3.1: first four-part version. Checks that all version comparisons handle four-part versions, that the build specs
# take the version from MAC_VERSION and that the Android app has versionName = MAC_VERSION and versionCode by the scheme
# major×1000000 + minor×10000 + stage×100 + fix (0.9.3.1 → 90301, larger than the old 930).
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os, re, sys, unittest
WURZEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(WURZEL, "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import alccore, signatur, updatepruefung, piaktualisierung


def version_code(v):
   """Schema für android:versionCode. / scheme for android:versionCode."""
   t = [int(x) for x in v.split(".")] + [0, 0, 0, 0]
   return t[0] * 1000000 + t[1] * 10000 + t[2] * 100 + t[3]


class Vierstellig(unittest.TestCase):
   def test_vergleiche(self):
      """0.9.3 < 0.9.3.1 < 0.9.3.2 < 0.9.4 überall. / ordering holds everywhere."""
      reihe = ["0.9.2", "0.9.3", "0.9.3.1", "0.9.3.2", "0.9.4", "1.0"]
      for a, b in zip(reihe, reihe[1:]):
         self.assertTrue(updatepruefung.neuer(b, a), (b, a))
         self.assertFalse(updatepruefung.neuer(a, b), (a, b))
         self.assertTrue(piaktualisierung.neuer(b + "-1", a + "-1"), (b, a))
         self.assertGreater(signatur.version_tupel(b), signatur.version_tupel(a))
         # alccore zählt alte Angaben „3.x“ als „0.3.x“ (Mac-App 0.3.9) – also nur unterhalb von 1.0 prüfen
         # alccore treats old "3.x" as "0.3.x" (0.3.9) – so check only below 1.0
         if not b.startswith("1"):
            self.assertEqual(alccore.version_vergleich(b, a), 1)
      self.assertFalse(updatepruefung.neuer("v0.9.3.1", "0.9.3.1"))
      self.assertEqual(alccore.version_vergleich("0.9.3.0", "0.9.3"), 0)

   def test_kopf_pruefen(self):
      """Eine .akkuupdate 0.9.3.1 wird von 0.9.3 angenommen, nicht von 0.9.3.1 selbst. / header check."""
      self.assertEqual(piaktualisierung.kopf_pruefen(dict(version="0.9.3.1", mindestens="0.9.0"), "0.9.3",
                                                     streng=False), "0.9.3.1")
      with self.assertRaises(ValueError):
         piaktualisierung.kopf_pruefen(dict(version="0.9.3.1"), "0.9.3.1", streng=False)

   def test_specs_lesen_mac_version(self):
      """Mac- und Windows-Spec nehmen die Fassung aus MAC_VERSION (keine feste Zahl). / specs read MAC_VERSION."""
      for spec in ("ALC7000.spec", "ALC7000-win.spec"):
         with open(os.path.join(WURZEL, spec), encoding="utf-8") as f:
            s = f.read()
         self.assertIn("MAC_VERSION", s, spec)
         self.assertNotRegex(s, r"CFBundle(Short)?VersionString'?: '\d", spec)

   def test_android_manifest(self):
      """App-Fassung nie neuer als MAC_VERSION; ab dem neuen Schema versionCode danach. 0.9.3.1 erscheint ohne neue APK
         (App unverändert, Texte kommen zur Laufzeit vom Mac), daher darf die App noch 0.9.3/930 tragen.
         app version never newer than MAC_VERSION; from the new scheme on versionCode follows it."""
      with open(os.path.join(WURZEL, "android", "AndroidManifest.xml"), encoding="utf-8") as f:
         m = f.read()
      name = re.search(r'android:versionName="([^"]+)"', m).group(1)
      code = int(re.search(r'android:versionCode="(\d+)"', m).group(1))
      self.assertFalse(alccore.version_vergleich(name, alccore.MAC_VERSION) > 0)
      if (name, code) != ("0.9.3", 930):
         self.assertEqual(code, version_code(name))
         self.assertGreater(code, 930)
      self.assertEqual(version_code("0.9.3.1"), 90301)
      self.assertEqual(version_code("0.9.4"), 90400)

if __name__ == "__main__":
   unittest.main()
