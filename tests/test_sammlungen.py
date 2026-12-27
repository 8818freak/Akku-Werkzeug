# -*- coding: utf-8 -*-
# Tests für Version 3.4: eigene Dateiendungen (.akkuvorlage/.ladetreiber), Export (Lizenz, basiert_auf
# erhalten/aufgelöst), TOML-Schreiber, Import mit Vorschau, URL-Schema akkuwerkzeug://, „Sammlungen
# aktualisieren“ aus einem LOKALEN Archiv (Ordner, ZIP, file://) mit index.toml/SHA-256/Feldvergleich,
# Einwilligung (ab Werk aus, nie Netz ohne), Vorrang eigener Dateien und Schreibsperre ungeprüfter Treiber.
# Kein Netzzugriff, keine serielle Schnittstelle.
# Tests for version 3.4. No network access, no serial port.
#
# Ausführen / run:
#   cd <Projektordner/project folder> && HOME=<scratch> QT_QPA_PLATFORM=offscreen \
#      ./venv/bin/python -m unittest tests.test_sammlungen -v
import hashlib
import os
import pwd
import shutil
import socket
import sys
import tempfile
import tomllib
import unittest
import zipfile

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))


def _home_pruefen():
   home = os.path.realpath(os.environ.get("HOME", ""))
   echt = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
   if not home or home == echt or not home.startswith(("/private/tmp", "/tmp")):
      raise RuntimeError("HOME=%r ist kein Scratch-Ordner – Test verweigert." % home)


_home_pruefen()

from PySide6 import QtWidgets                    # noqa: E402
_APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
from pyalc7t import akkukatalog as K             # noqa: E402
from pyalc7t import treiberdatei as T            # noqa: E402
from pyalc7t import sammlungen as S              # noqa: E402
from pyalc7t import austausch as AU              # noqa: E402
from pyalc7t import tomlschreiber as TS          # noqa: E402
from pyalc7t import etiketten as ETI             # noqa: E402
from pyalc7t import treiber                      # noqa: E402
from pyalc7t import treiberassistent as TA       # noqa: E402
from pyalc7t import einreichen as EIN            # noqa: E402
from pyalc7t.alcconfig import ALCCONFIG          # noqa: E402
from pyalc7t.alcrs232 import Rs232Error          # noqa: E402
from pyalc7t.alccore import *                    # noqa: E402,F403

VORLAGE = '''format = "akku-werkzeug-akkuvorlagen"
formatversion = 1
sammlung = "Archivtest"
lizenz = "CC BY 4.0"
namensnennung = "Test"

[[vorlage]]
id = "archiv-test-aa-2000"
version = %d
hersteller = "Archiv"
bezeichnung = "Archiv AA"
akkutyp = "nimh"
zellen = 1
u_nenn_v = 1.2
c_typ_mah = %d
quelle = "https://example.invalid/datenblatt.pdf"
'''

TREIBER = '''basiert_auf = "alc8500-2"
schluessel = "archiv-8500"
name = "Archiv-8500 (Test)"
'''


class _KeinNetz(object):
   """Jeder Verbindungsversuch scheitert laut. / any connection attempt fails loudly."""

   def __enter__(self):
      self.alt = socket.socket.connect

      def verboten(*a, **k):
         raise AssertionError("Netzzugriff im Test!")
      socket.socket.connect = verboten
      return self

   def __exit__(self, *a):
      socket.socket.connect = self.alt


def _lies(p):
   with open(p, encoding="utf-8") as f:
      return f.read()


def _schreib(p, t):
   with open(p, "w", encoding="utf-8") as f:
      f.write(t)


def _sha(b):
   return hashlib.sha256(b).hexdigest()


class Basis(unittest.TestCase):
   def setUp(self):
      self.tmp = tempfile.mkdtemp(prefix="sam_", dir=os.path.expanduser("~"))
      ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
      ALCCONFIG.put("pyalc7t", "sammlungen_einwilligung", False)
      ALCCONFIG.put("pyalc7t", "sammlungen_quelle", S.STD_QUELLE)
      self._leeren()
      self.netz = _KeinNetz().__enter__()

   def tearDown(self):
      self.netz.__exit__()
      self._leeren()

   def _leeren(self):
      for o in (S.basis_ordner(), K.eigener_ordner(), T.eigener_ordner()):
         shutil.rmtree(o, ignore_errors=True)
      try:
         os.remove(S._freigabe_datei())
      except OSError:
         pass
      K.alle(neu_laden=True); T.alle(True); treiber.modelle(True)

   def archiv(self, version=1, cap=2000, status_t="ungeprüft", kaputt=False):
      """Archiv-Ordner mit index.toml anlegen. / create an archive folder with index.toml."""
      a = os.path.join(self.tmp, "archiv%d" % version)
      os.makedirs(os.path.join(a, "Akkuvorlagen"), exist_ok=True)
      os.makedirs(os.path.join(a, "Ladetreiber"), exist_ok=True)
      v = (VORLAGE % (version, cap)).encode()
      t = TREIBER.encode()
      with open(os.path.join(a, "Akkuvorlagen", "archiv.akkuvorlage"), "wb") as f:
         f.write(v)
      with open(os.path.join(a, "Ladetreiber", "archiv-8500.ladetreiber"), "wb") as f:
         f.write(t)
      idx = {"format": S.INDEX_FORMAT, "formatversion": 1, "stand": "2026-12-25",
             "datei": [dict(pfad="Akkuvorlagen/archiv.akkuvorlage", art="akkuvorlage", version=version,
                            sha256=_sha(v) if not kaputt else "0" * 64, status="geprüft"),
                       dict(pfad="Ladetreiber/archiv-8500.ladetreiber", art="ladetreiber", version=1,
                            sha256=_sha(t), status=status_t)]}
      with open(os.path.join(a, "index.toml"), "w", encoding="utf-8") as f:
         f.write(TS.dumps(idx))
      return a


class TestSchreiber(Basis):
   def test_rundlauf(self):
      d = {"a": 1, "b": 1.5, "c": "x\"y\\z\n", "d": [1, 2], "e": True,
           "t": {"u": 2, "v": {"w": "tief"}}, "liste": [{"k": 1, "n": {"m": 2}}, {"k": 2}], "leer": []}
      self.assertEqual(tomllib.loads(TS.dumps(d, ["Kopf"])), d)


class TestEndungen(Basis):
   def test_akkuvorlage_und_toml_im_eigenen_ordner(self):
      os.makedirs(K.eigener_ordner(), exist_ok=True)
      with open(os.path.join(K.eigener_ordner(), "neu.akkuvorlage"), "w") as f:
         f.write(VORLAGE % (1, 2100))
      with open(os.path.join(K.eigener_ordner(), "alt.toml"), "w") as f:
         f.write((VORLAGE % (1, 900)).replace("archiv-test-aa-2000", "alt-toml-aaa"))
      K.alle(neu_laden=True)
      self.assertEqual(K.vorlage("archiv-test-aa-2000")["c_typ_mah"], 2100)
      self.assertIsNotNone(K.vorlage("alt-toml-aaa"))

   def test_ladetreiber_im_eigenen_ordner(self):
      os.makedirs(T.eigener_ordner(), exist_ok=True)
      with open(os.path.join(T.eigener_ordner(), "x.ladetreiber"), "w") as f:
         f.write(TREIBER)
      T.alle(True)
      b = T.beschreibung("archiv-8500")
      self.assertIsNotNone(b)
      self.assertEqual(b.herkunft, "eigen")
      # Mac-App 0.9.1: der Basistreiber alc8500-2 ist bis zum Gerätetest gesperrt → die eigene Ableitung erbt die Sperre
      # 0.9.1: the base driver alc8500-2 is locked until the device test → the own derivative inherits the lock
      self.assertTrue(b.ungeprueft)

   def test_art_erkennung(self):
      p = os.path.join(self.tmp, "a.toml")
      with open(p, "w") as f:
         f.write(TREIBER)
      self.assertEqual(AU.art_von(p), "ladetreiber")
      with open(p, "w") as f:
         f.write(VORLAGE % (1, 1))
      self.assertEqual(AU.art_von(p), "akkuvorlage")
      self.assertEqual(AU.art_von("x.akkuvorlage"), "akkuvorlage")


class TestExport(Basis):
   def test_vorlage_export_mit_lizenz(self):
      v = K.vorlage("panasonic-eneloop-bk3mcce-aa-1900")
      p = K.export_toml([v], os.path.join(self.tmp, "eneloop"), "Eneloop")
      self.assertTrue(p.endswith(".akkuvorlage"))
      d = tomllib.loads(_lies(p))
      self.assertEqual(d["lizenz"], "CC BY 4.0")
      self.assertIn("Mathias Akku-Werkzeug", d["namensnennung"])
      self.assertEqual(len(d["vorlage"]), 1)

   def test_eigene_vorlage_eigene_nennung(self):
      e = dict(K.vorlage("panasonic-eneloop-bk3mcce-aa-1900")); e["_eigen"] = True; e.pop("_ersetzt", None)
      k = K.namensnennung([e], "Beispielprojekt")
      self.assertEqual(k["lizenz"], "CC BY 4.0")
      self.assertEqual(k["namensnennung"], "Beispielprojekt")

   def test_treiber_export_erhalten_und_aufgeloest(self):
      b = T.beschreibung("voltcraft-alc8500")
      self.assertTrue(b.daten.get("basis"))
      p1 = T.exportieren(b, os.path.join(self.tmp, "v1"), aufloesen=False)
      self.assertTrue(p1.endswith(".ladetreiber"))
      self.assertIn("basiert_auf", tomllib.loads(_lies(p1)))
      p2 = T.exportieren(b, os.path.join(self.tmp, "v2.ladetreiber"), aufloesen=True)
      d2 = tomllib.loads(_lies(p2))
      self.assertNotIn("basiert_auf", d2)
      self.assertEqual(T.pruefen(d2, p2), [])
      erwartet = dict(b.daten); erwartet.pop("basis")
      self.assertEqual(d2, erwartet)

   def test_import_vorschau_und_uebernahme(self):
      b = T.beschreibung("voltcraft-alc8500")
      p = T.exportieren(b, os.path.join(self.tmp, "kopie.ladetreiber"), aufloesen=True)
      txt = _lies(p).replace('schluessel = "voltcraft-alc8500"', 'schluessel = "kopie-8500"')
      _schreib(p, txt)
      v = AU.vorschau(p)
      self.assertTrue(v["ok"], v)
      ziel = AU.uebernehmen(p)
      self.assertTrue(ziel.startswith(T.eigener_ordner()))
      self.assertIsNotNone(T.beschreibung("kopie-8500"))
      pv = os.path.join(self.tmp, "x.akkuvorlage")
      _schreib(pv, VORLAGE % (1, 1234))
      self.assertTrue(AU.vorschau(pv)["ok"])
      ziel = AU.uebernehmen(pv)
      self.assertTrue(ziel.endswith(".akkuvorlage"))
      self.assertEqual(K.vorlage("archiv-test-aa-2000")["c_typ_mah"], 1234)


class TestUrlSchema(Basis):
   def test_neu_und_alt(self):
      self.assertEqual(ETI.kennung("12"), "akkuwerkzeug://akku/12")
      for u in ("akkuwerkzeug://akku/12", "alc://akku/12", "de.mathias.alc7000://akku/12", "AKKUWERKZEUG://akku/12"):
         self.assertEqual(ETI.kennung_parsen(u), "12", u)
         self.assertTrue(ETI.ist_kennung_url(u))


class TestSammlungen(Basis):
   def test_einwilligung_ab_werk_aus_und_kein_netz(self):
      self.assertFalse(S.einwilligung())
      with self.assertRaises(S.SammlungFehler):
         S.holen("https://example.invalid/x.zip")
      S.einwilligung_setzen(True)
      self.assertTrue(S.einwilligung())
      S.einwilligung_setzen(False)
      self.assertFalse(S.einwilligung())

   def test_lokaler_ordner_vergleich_uebernahme(self):
      a = self.archiv()
      erg = S.vergleichen(q=a)
      e = {x["name"]: x for x in erg["eintraege"]}
      self.assertEqual(e["archiv.akkuvorlage"]["zustand"], "neu", e["archiv.akkuvorlage"])
      self.assertEqual(e["archiv-8500.ladetreiber"]["zustand"], "neu", e["archiv-8500.ladetreiber"])
      S.uebernehmen(erg["eintraege"], a)
      self.assertEqual(K.vorlage("archiv-test-aa-2000")["_herkunft"], "sammlung")
      b = T.beschreibung("archiv-8500")
      self.assertEqual(b.herkunft, "sammlung")
      self.assertTrue(b.ungeprueft)
      # zweiter Lauf: gleich / second run: unchanged
      erg = S.vergleichen(q=a)
      self.assertTrue(all(x["zustand"] == "gleich" for x in erg["eintraege"]))
      # neue Fassung: geändert mit Feldvergleich / new version: changed with field comparison
      a2 = self.archiv(version=2, cap=2100)
      erg = S.vergleichen(q="file://" + a2)
      x = [x for x in erg["eintraege"] if x["art"] == "akkuvorlage"][0]
      self.assertEqual(x["zustand"], "geändert")
      self.assertTrue(any("c_typ_mah 2000 → 2100" in u for u in x["unterschiede"]), x["unterschiede"])

   def test_zip_mit_oberordner(self):
      a = self.archiv()
      z = os.path.join(self.tmp, "main.zip")
      with zipfile.ZipFile(z, "w") as zf:
         for wurzel, _d, dateien in os.walk(a):
            for n in dateien:
               p = os.path.join(wurzel, n)
               zf.write(p, "Akku-Werkzeug-Sammlungen-main/" + os.path.relpath(p, a))
      erg = S.vergleichen(q=z)
      self.assertEqual(len([x for x in erg["eintraege"] if x["zustand"] == "neu"]), 2)

   def test_falsche_pruefsumme(self):
      a = self.archiv(kaputt=True)
      erg = S.vergleichen(q=a)
      x = [x for x in erg["eintraege"] if x["art"] == "akkuvorlage"][0]
      self.assertEqual(x["zustand"], "fehler")
      self.assertTrue(any("SHA-256" in f for f in x["fehler"]))
      self.assertEqual(S.uebernehmen([x], a), [])

   def test_eigene_dateien_bleiben_und_haben_vorrang(self):
      os.makedirs(K.eigener_ordner(), exist_ok=True)
      eigen = os.path.join(K.eigener_ordner(), "archiv.akkuvorlage")
      with open(eigen, "w") as f:
         f.write(VORLAGE % (9, 3333))
      K.alle(neu_laden=True)
      a = self.archiv()
      erg = S.vergleichen(q=a)
      x = [x for x in erg["eintraege"] if x["art"] == "akkuvorlage"][0]
      self.assertIn("archiv-test-aa-2000", x["eigen_vorrang"])
      S.uebernehmen(erg["eintraege"], a)
      with open(eigen) as f:
         self.assertIn("3333", f.read())
      self.assertEqual(K.vorlage("archiv-test-aa-2000")["c_typ_mah"], 3333)

   def test_schreibsperre_ungepruefter_treiber(self):
      a = self.archiv()
      S.uebernehmen(S.vergleichen(q=a)["eintraege"], a)
      b = T.beschreibung("archiv-8500")
      from pyalc7t import treiber_alc8xxx as A8
      co = A8.Alc8xxxTreiber("kein-port", "archiv-8500", beschreibung=b)
      co.seriennummer = "SN-TEST"
      with self.assertRaises(Rs232Error) as cm:
         co.anfrage(b"P" + b"\x00" * 4)
      self.assertIn("ungeprüft", str(cm.exception))
      self.assertFalse(S.schreiben_freigegeben(b, "SN-TEST"))
      S.freigeben(b, "SN-TEST")
      self.assertTrue(S.schreiben_freigegeben(b, "SN-TEST"))
      self.assertFalse(S.schreiben_freigegeben(b, "ANDERES-GERAET"))
      # nach Freigabe geht es bis zur (hier fehlenden) Schnittstelle / after unlock it reaches the (missing) port
      with self.assertRaises(Exception) as cm:
         co.anfrage(b"P" + b"\x00" * 4, versuche=1)
      self.assertNotIn("ungeprüft", str(cm.exception))
      # geprüft → keine Sperre / verified → no lock
      a2 = self.archiv(version=2, status_t="geprüft")
      S.uebernehmen(S.vergleichen(q=a2)["eintraege"], a2)
      # Mac-App 0.9.1: Sammlung „geprüft“, aber der Basistreiber alc8500-2 ist bis zum Gerätetest gesperrt → bleibt
      # gesperrt (vorsichtiger Wert). / collection "verified", but the base driver is locked → stays locked.
      self.assertTrue(T.beschreibung("archiv-8500").ungeprueft)

   def test_freigabe_an_aufgeloesten_treiber_gebunden(self):
      """3.4.1: Ändert sich ein Basistreiber, gilt die Freigabe nicht mehr; die Änderung wird angezeigt."""
      a = self.archiv()
      S.uebernehmen(S.vergleichen(q=a)["eintraege"], a)
      b = T.beschreibung("archiv-8500")
      S.freigeben(b, "SN-X")
      self.assertTrue(S.schreiben_freigegeben(b, "SN-X"))
      self.assertEqual(S.aenderungen_seit_freigabe(b, "SN-X"), [])
      # Basistreiber alc8500-2 durch eigene Datei ändern (Stromgrenze Kanal 1) – erbende Datei bleibt gleich
      basis = T.beschreibung("alc8500-2")
      txt = T.export_text(basis, False).replace("{ kanal = 1, i_laden = 5.0,", "{ kanal = 1, i_laden = 6.0,", 1)
      self.assertIn("i_laden = 6.0", txt)
      os.makedirs(T.eigener_ordner(), exist_ok=True)
      _schreib(os.path.join(T.eigener_ordner(), "alc8500-2.ladetreiber"), txt)
      T.alle(True)
      b2 = T.beschreibung("archiv-8500")
      self.assertNotEqual(S.treiber_hash(b), S.treiber_hash(b2))
      self.assertFalse(S.schreiben_freigegeben(b2, "SN-X"))
      diff = S.aenderungen_seit_freigabe(b2, "SN-X")
      self.assertTrue(any(f == "kanaele.grenzen" for f, _a, _n in diff), diff)
      self.assertIn("seit der Freigabe geändert", S.sperrtext(b2, "SN-X"))
      from pyalc7t import treiber_alc8xxx as A8
      co = A8.Alc8xxxTreiber("kein-port", "archiv-8500", beschreibung=b2)
      co.seriennummer = "SN-X"
      with self.assertRaises(Rs232Error) as cm:
         co.anfrage(b"P" + b"\x00" * 4)
      self.assertIn("geändert", str(cm.exception))
      S.freigeben(b2, "SN-X")
      self.assertTrue(S.schreiben_freigegeben(b2, "SN-X"))

   def test_lagerspannung_freischaltung_an_definition_gebunden(self):
      from pyalc7t import freischaltung as FS
      try:
         os.remove(FS._datei())
      except OSError:
         pass
      b = T.beschreibung("alc8500-2")
      art = [k for k, g in b.parameter.items() if g.get("freischaltung")][0]
      fname = b.parameter[art]["freischaltung"]
      k1 = FS.kennung(b, art)
      FS.setzen("alc8500-2", "SN-Z", fname, ["li"], None, k1)
      self.assertEqual(FS.felder("alc8500-2", "SN-Z", fname, k1), ["li"])
      self.assertEqual(FS.felder("alc8500-2", "SN-Z", fname, "anders"), [])
      self.assertTrue(FS.definition_geaendert("alc8500-2", "SN-Z", fname, "anders"))
      # Altbestand ohne Kennung wird übernommen / legacy entry adopted
      FS.entziehen("alc8500-2", "SN-Z", fname)
      FS.setzen("alc8500-2", "SN-Z", fname, ["li"])
      self.assertEqual(FS.felder("alc8500-2", "SN-Z", fname, k1), ["li"])
      self.assertEqual(FS.felder("alc8500-2", "SN-Z", fname, "anders"), [])
      os.remove(FS._datei())

   def test_alc7000_schreibsperre(self):
      class B(object):
         ungeprueft = True
         schluessel = "x"; name = "X"; datei = __file__
      co = treiber.Alc7000Treiber.__new__(treiber.Alc7000Treiber)
      co.b = B()
      with self.assertRaises(Rs232Error):
         co.write_ILad(1, 0.5)


class TestAssistent(Basis):
   def test_entwurf_pruefen_emulator_speichern(self):
      b = T.beschreibung("alc8500-2")
      d = TA.entwurf(b, "mein-8500", "Mein 8500", "X", "Anleitung", "", 2, {1: (3.0, 3.0)}, [0, 1, 4])
      self.assertEqual(d["basiert_auf"], "alc8500-2")
      self.assertEqual(d["status"], "ungeprüft")
      erg, fehler, hinweise = TA.pruefen(d)
      self.assertEqual(fehler, [])
      self.assertEqual(erg["kanaele"]["anzahl"], 2)
      ok, zeilen = TA.emulator_test(d)
      self.assertTrue(ok, zeilen)
      self.assertTrue(any("Verbunden" in z for z in zeilen))
      p = TA.speichern(d)
      self.assertTrue(p.endswith(".ladetreiber"))
      nb = T.beschreibung("mein-8500")
      self.assertTrue(nb.ungeprueft)
      self.assertEqual((nb.kanaele, nb.grenzen[1]["i_laden"], len(nb.akkutypen)), (2, 3.0, 3))
      self.assertFalse(S.schreiben_freigegeben(nb, "SN1"))

   def test_schluessel_und_hinweis_ueber_grenze(self):
      b = T.beschreibung("alc8500-2")
      self.assertTrue(TA.pruefen(TA.entwurf(b, "alc8500", "x"))[1])          # vorhandener Schlüssel
      self.assertTrue(TA.pruefen(TA.entwurf(b, "Groß!", "x"))[1])
      _e, f, h = TA.pruefen(TA.entwurf(b, "stark", "Stark", grenzen={1: (9.0, 9.0)}))
      self.assertEqual(f, [])
      self.assertTrue(any("über dem Basistreiber" in x for x in h))


class TestEinreichen(Basis):
   def test_issue_url_und_zu_lang(self):
      u, lang, _w = EIN.issue_url("akkuvorlage", "Akkuvorlage: A", {"quelle": "https://x.invalid/a b", "datei": "x = 1"})
      self.assertFalse(lang)
      self.assertIn("/issues/new?template=akkuvorlage.yml", u)
      self.assertIn("quelle=https%3A%2F%2Fx.invalid%2Fa%20b", u)
      u, lang, w = EIN.issue_url("ladetreiber", "T", {"datei": "x" * 20000})
      self.assertTrue(lang)
      self.assertLess(len(u), EIN.URL_MAX)
      self.assertEqual(w, ["datei"])

   def test_pruefen_text(self):
      v = K.vorlage("panasonic-eneloop-bk3mcce-aa-1900")
      txt = K.toml_text([K._sauber(v)], "x", K.namensnennung([v]))
      f, h, t = EIN.pruefen_text("akkuvorlage", txt)
      self.assertEqual(f, [])
      self.assertIn("eneloop", t)
      f, h, t = EIN.pruefen_text("akkuvorlage", (VORLAGE % (1, 1)).replace('lizenz = "CC BY 4.0"', ""))
      self.assertTrue(any("lizenz" in x for x in f))
      f, h, t = EIN.pruefen_text("ladetreiber", TREIBER)
      self.assertEqual(f, [])
      f, h, t = EIN.pruefen_text("ladetreiber", 'basiert_auf = "gibtsnicht"\nschluessel = "y"\nname = "y"\n')
      self.assertTrue(f)

   def test_mailskript_ohne_ausfuehren(self):
      sk = EIN.mail_skript(["/tmp/a \"b\".akkuvorlage"], "Betreff", "Text")
      self.assertIn('make new outgoing message', sk)
      self.assertIn('\\"b\\"', sk)
      self.assertNotIn("send", sk.replace("sender", ""))

   @unittest.skipUnless(sys.platform == "darwin", "nur macOS")
   def test_ns_urls(self):
      p = os.path.join(self.tmp, "a.akkuvorlage")
      _schreib(p, "x")
      _o, _arr, n = EIN.ns_urls([p, p])
      self.assertEqual(n, 2)


class TestErweiterung(Basis):
   def test_sammlung_197_und_datenbank(self):
      kat = K.alle(neu_laden=True)
      self.assertEqual(kat["fehler"], [])
      self.assertGreaterEqual(len(kat["reihe"]), 197)
      isi = [v for v in kat["vorlagen"].values() if v.get("sicherheit") == "datenbank"]
      self.assertGreaterEqual(len(isi), 20)
      self.assertTrue(all(v.get("lizenz") == "CC BY 4.0" and "ISI" in v.get("namensnennung", "") for v in isi))
      p = K.export_toml(isi[:1], os.path.join(self.tmp, "isi"))
      d = tomllib.loads(_lies(p))
      self.assertIn("ISI", d["namensnennung"])
      self.assertIn("ISI", d["vorlage"][0]["namensnennung"])

   def test_tk_hinweis_und_feld(self):
      v = K.vorlage("yuasa-np17-12i-pb-17000")
      h = K.tk_hinweise(v)
      self.assertTrue(h and "0,24 V" in h[0] and "nicht aus" in h[0])
      v2 = dict(v); v2["tk_ladung_mv_k_zelle"] = 4.0
      self.assertTrue(any("tk_ladung" in f for f in K.pruefen_vorlage({k: w for k, w in v2.items() if not k.startswith("_")})[0]))

   def test_ausgrauen_zellenzahl(self):
      b = T.beschreibung("alc3000")
      v = dict(K.vorlage("yuasa-np17-12i-pb-17000")); v["zellen"] = 30; v["u_nenn_v"] = 60.0
      ok, hinw = K.geraete_status(v, [b])
      self.assertFalse(ok)
      self.assertTrue(any("Zellen" in x for x in hinw), hinw)
      self.assertTrue(K.geraete_status(K.vorlage("yuasa-np17-12i-pb-17000"), [b])[0])


class TestIsiTum(Basis):
   """Mac-App 3.5: Sammlung isi-tum.toml, Akkutyp lto, einsatz heimspeicher, Quellen-Text. / 3.5 additions."""
   def test_isi_tum_sammlung(self):
      kat = K.alle(neu_laden=True)
      self.assertEqual(kat["fehler"], [])
      self.assertGreaterEqual(len(kat["reihe"]), 197 + 246)
      isi = [s for s in kat["sammlungen"] if os.path.basename(s["datei"]) == "isi-tum.toml"]
      self.assertEqual(len(isi), 1)
      self.assertIn("Steffen Link, Olaf Teichert (Fraunhofer ISI) / TUM", isi[0]["kopf"]["namensnennung"])
      vs = isi[0]["vorlagen"]
      self.assertEqual(len(vs), 246)
      self.assertTrue(all("Steffen Link, Olaf Teichert (Fraunhofer ISI) / TUM" in v["namensnennung"] for v in vs))
      self.assertTrue(all(v["sicherheit"] == "datenbank" for v in vs))
      self.assertEqual(sum(1 for v in vs if v.get("einsatz") == "heimspeicher"), 39)
      self.assertEqual(sum(1 for v in vs if v["akkutyp"] == "lto"), 13)
      self.assertIsNotNone(K.vorlage("bmz-terrae-inr-21700-50-e-21700-5000"))
      mit = [v for v in kat["vorlagen"].values() if os.path.basename(v["_datei"]) == "mitgeliefert.toml"
             and v.get("sicherheit") == "datenbank"]
      self.assertEqual(len(mit), 21)
      self.assertTrue(all("Steffen Link" in v["namensnennung"] for v in mit))

   def test_lto_grau_und_hinweis(self):
      v = K.vorlage("yinglong-lto-9ah-33140-9000")
      self.assertEqual(v["akkutyp"], "lto")
      geraete = [T.beschreibung("alc7000"), T.beschreibung("alc8500-2"), T.beschreibung("alc3000")]
      ok, hinw = K.geraete_status(v, geraete)
      self.assertFalse(ok)
      self.assertEqual(len(hinw), 3)
      self.assertIn("kein ALC-Gerät", K.html(v, geraete))
      self.assertIn("lto", T.AKKUTYP_APP)
      self.assertIn("naion", T.AKKUTYP_APP)

   def test_naion_vorbereitet(self):
      v = dict(id="naion-test", hersteller="X", bezeichnung="Y", akkutyp="naion", zellen=1, u_nenn_v=3.1,
               c_typ_mah=1500, quelle="q")
      f, h = K.pruefen_vorlage(v)
      self.assertEqual(f, [])
      self.assertTrue(any("Herstellerblättern" in x for x in h))

   def test_lto_ladeschluss_pruefung(self):
      v = dict(id="lto-test", hersteller="X", bezeichnung="Y", akkutyp="lto", zellen=1, u_nenn_v=2.3,
               c_typ_mah=1500, quelle="q", u_ladeschluss_v=2.8)
      self.assertEqual(K.pruefen_vorlage(v), ([], []))
      v["u_ladeschluss_v"] = 3.65
      self.assertTrue(any("paßt nicht" in x for x in K.pruefen_vorlage(v)[1]))

   def test_quellen_text_kein_link(self):
      v = K.vorlage("bmz-terrae-inr-21700-50-e-21700-5000")
      w = dict(v); w["quellen"] = {"u_ladeschluss_v": "generisch nach Chemie", "c_typ_mah": "https://x.invalid/a.pdf"}
      h = K.html(w)
      self.assertIn("u_ladeschluss_v: generisch nach Chemie", h)
      self.assertNotIn("href='generisch", h)
      self.assertIn("href='https://x.invalid/a.pdf'", h)

   def test_heimspeicher_anzeige(self):
      v = [x for x in K.alle(neu_laden=True)["vorlagen"].values() if x.get("einsatz") == "heimspeicher"][0]
      self.assertFalse(any("einsatz" in x for x in v.get("_hinweise", [])))
      self.assertIn("Heimspeicher/Wohnmobil (Einzelzelle, nur mit BMS)", K.html(v))


class TestTelefonNotstrom(Basis):
   """Mac-App 3.5.1: Sammlung telefon-notstrom-nicd.toml, alias, datenblatt_archiv. / 3.5.1 additions."""
   def test_sammlung_geladen(self):
      kat = K.alle(neu_laden=True)
      self.assertEqual(kat["fehler"], [])
      s = [x for x in kat["sammlungen"] if os.path.basename(x["datei"]) == "telefon-notstrom-nicd.toml"][0]
      self.assertEqual(len(s["vorlagen"]), 99)
      self.assertEqual(s["kopf"]["namensnennung"], "Mathias Akku-Werkzeug")
      self.assertGreaterEqual(len(kat["reihe"]), 197 + 246 + 99)
      self.assertIsNone(K.vorlage("ansmann-5035332-aaa-800"))
      self.assertIn("LC-R0612P", K.vorlage("panasonic-lc-r0612p-pb-12000")["modell"])
      self.assertIn("Druckfehler", K.vorlage("panasonic-lc-r0612p-pb-12000")["hinweis"])

   def test_alias_suche(self):
      ids = [v["id"] for v in K.suchen("5035332")]
      self.assertEqual(ids, ["ansmann-5035042-aaa-800"])
      self.assertIn("Weitere Artikelnummern", K.html(K.vorlage("ansmann-5035042-aaa-800")))

   def test_saft_packs_generisch(self):
      packs = [v for v in K.alle(neu_laden=True)["vorlagen"].values() if v["id"].startswith("saft-78")]
      self.assertEqual(len(packs), 6)
      for v in packs:
         self.assertEqual(K.pruefen_vorlage({k: w for k, w in v.items() if not k.startswith("_")})[0], [])
         self.assertAlmostEqual(v["i_lad_std_a"], 0.1 * v["c_typ_mah"] / 1000.0)
         self.assertIn("generisch nach Chemie", v["quellen"]["i_lad_std_a"])
         self.assertIn("i_lad_std_a: generisch nach Chemie", K.html(v))

   def test_datenblatt_archiv_pruefung(self):
      v = dict(id="x", hersteller="X", bezeichnung="Y", akkutyp="nimh", zellen=1, u_nenn_v=1.2, c_typ_mah=800, quelle="q",
               datenblatt_archiv="Ladegeräte und Akkus/_Akkus/X/a.pdf")
      self.assertEqual(K.pruefen_vorlage(v), ([], []))
      v["datenblatt_archiv"] = ["Ladegeräte und Akkus/_Akkus/X/a.pdf", "Ladegeräte und Akkus/_Akkus/X/b.pdf"]
      self.assertEqual(K.pruefen_vorlage(v)[0], [])
      for schlecht in ("/Volumes/x/a.pdf", "../a.pdf", "Datenblätter/../../a.pdf", "C:\\a.pdf", 5, []):
         v["datenblatt_archiv"] = schlecht
         self.assertTrue(K.pruefen_vorlage(v)[0], schlecht)

   def test_datenblatt_lokal_nur_mit_basis(self):
      v = dict(K.vorlage("panasonic-lc-r0612p-pb-12000"))
      rel = v["datenblatt_archiv"] if isinstance(v["datenblatt_archiv"], str) else v["datenblatt_archiv"][0]
      basis = os.path.join(self.tmp, "Servicedinge")
      ziel = os.path.join(basis, *rel.split("/"))
      os.makedirs(os.path.dirname(ziel))
      _schreib(ziel, "%PDF-1.4")
      alt = K.datenblatt_basis
      try:
         K.datenblatt_basis = lambda: ""
         self.assertFalse(K.datenblatt_dateien(v)[0][2])
         self.assertNotIn("file://", K.html(v))
         self.assertIn("nicht gesetzt", K.html(v))
         K.datenblatt_basis = lambda: basis
         d = K.datenblatt_dateien(v)
         self.assertTrue(d[0][2])
         self.assertEqual(d[0][1], os.path.realpath(ziel))
         self.assertIn("file://", K.html(v))
         w = dict(v); w["datenblatt_archiv"] = "../../etc/passwd"
         self.assertFalse(any(x[2] for x in K.datenblatt_dateien(w)))
      finally:
         K.datenblatt_basis = alt
      self.assertEqual(K.datenblatt_basis(), "")          # ab Werk leer / empty by default


class TestTechnik(Basis):
   def test_technik_hinweise(self):
      v = dict(id="blei-test", hersteller="X", bezeichnung="Y", akkutyp="blei", zellen=6, u_nenn_v=12.0,
               c_typ_mah=7000, quelle="q", technik="agm")
      f, h = K.pruefen_vorlage(v)
      self.assertEqual(f, [])
      self.assertTrue(any("AGM/CA" in x for x in h))
      v["technik"] = "gel"
      self.assertFalse(any("technik" in x for x in K.pruefen_vorlage(v)[1]))
      v["technik"] = "tppl"
      self.assertTrue(any("AGM/CA" in x for x in K.pruefen_vorlage(v)[1]))
      v["akkutyp"] = "nimh"; v["u_nenn_v"] = 1.2; v["zellen"] = 1
      self.assertTrue(any("nur bei Blei" in x for x in K.pruefen_vorlage(v)[1]))


if __name__ == "__main__":
   unittest.main()
