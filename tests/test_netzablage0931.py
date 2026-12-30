# -*- coding: utf-8 -*-
# Mac-App 0.9.3.1 (Aufräumversion): Nacharbeiten zur USB-/Netzablage des Pi.
#   1. akkudb.db(): mit AKKUWERKZEUG_DB_NETZLAUFWERK=1 (setzt der Pi-Wrapper bei SMB/NFS ohne RAM-Puffer) läuft die
#      Datenbank im Journalmodus DELETE – auch wenn die Datei vorher auf WAL stand; ohne Variable bleibt alles, wie es ist.
#   2. piaktualisierung.sichern()/wiederherstellen(): /var/lib/akkuwerkzeug/ablage und …/notablage werden weder
#      gesichert noch beim Wiederherstellen angefaßt (auch wenn eine ältere Sicherung sie enthält).
#   3. Debian-preinst: das tar der Sicherung „von Hand“ läßt ablage und notablage aus.
# Eigenes HOME (Scratch), nichts wirkt nach außen (PYALC7T_TEST=1).
# 0.9.3.1 (clean-up release): follow-ups for the Pi's USB/network storage (journal mode DELETE on network drives,
# backups skip ablage/notablage, preinst tar excludes them).
import io, json, os, shutil, sqlite3, subprocess, sys, tarfile, tempfile, unittest, unittest.mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PYALC7T_TEST"] = "1"

PROJEKT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREINST = os.path.join(PROJEKT, "pi", "deb", "paket", "DEBIAN", "preinst")


def _schreiben(pfad, text):
   os.makedirs(os.path.dirname(pfad), exist_ok=True)
   with open(pfad, "w", encoding="utf-8") as f:
      f.write(text)


def _lesen(pfad):
   with open(pfad, encoding="utf-8") as f:
      return f.read()


# ------------------------------------------------------------------------------------------------ 1. journal_mode
class JournalNetzlaufwerk(unittest.TestCase):

   def setUp(self):
      from pyalc7t import akkudb as A
      self.alt = A.DBPFAD
      A.DBPFAD = os.path.join(tempfile.mkdtemp(dir=os.environ["HOME"]), "netz0931.sqlite")
      self.leeren()
      A.db().close()
      c = sqlite3.connect(A.DBPFAD)
      self.assertEqual(c.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower(), "wal")
      c.close()
      self.leeren()

   def tearDown(self):
      from pyalc7t import akkudb as A
      A.DBPFAD = self.alt
      self.leeren()

   def leeren(self):
      from pyalc7t import akkudb as A
      for m in (A._GEPRUEFT, A._SCHEMA_OK, A._UMBAU_SPERRE):
         m.clear()

   def modus(self, c):
      return c.execute("PRAGMA journal_mode").fetchone()[0].lower()

   def test_netzlaufwerk_delete(self):
      from pyalc7t import akkudb as A
      with unittest.mock.patch.dict(os.environ, {"AKKUWERKZEUG_DB_NETZLAUFWERK": "1"}):
         c = A.db()
         try:
            self.assertEqual(self.modus(c), "delete")
         finally:
            c.close()
      self.assertFalse(os.path.exists(A.DBPFAD + "-wal"))

   def test_ohne_variable_unveraendert(self):
      from pyalc7t import akkudb as A
      with unittest.mock.patch.dict(os.environ):
         os.environ.pop("AKKUWERKZEUG_DB_NETZLAUFWERK", None)
         c = A.db()
         try:
            self.assertEqual(self.modus(c), "wal")
         finally:
            c.close()


# ------------------------------------------------------------------------------------------------ 2. Sicherung
class SicherungOhneAblage(unittest.TestCase):

   def setUp(self):
      from pyalc7t import piaktualisierung as PA
      self.w = tempfile.mkdtemp(dir=os.environ["HOME"])
      self.orte = PA.Orte(self.w)
      self.h = PA.Helfer(self.orte)
      d = self.orte.daten
      _schreiben(os.path.join(d, "akkus.sqlite"), "alt")
      _schreiben(os.path.join(d, "ablage", "daten", "akkus.sqlite"), "usb")
      _schreiben(os.path.join(d, "notablage", "akkus.sqlite"), "not")
      _schreiben(os.path.join(self.orte.etc, "dienst.conf"), "x=1")

   def namen(self, m):
      with tarfile.open(os.path.join(self.orte.sicherungen, m["archiv"]), "r:gz") as t:
         return t.getnames()

   def test_sichern_laesst_aus(self):
      m = self.h.sichern("0.9.3.1", "Probe")
      n = self.namen(m)
      self.assertIn("daten/akkus.sqlite", n)
      self.assertFalse([x for x in n if x.startswith(("daten/ablage", "daten/notablage"))], n)

   def test_wiederherstellen_laesst_unberuehrt(self):
      d = self.orte.daten
      m = self.h.sichern("0.9.3.1", "Probe")
      _schreiben(os.path.join(d, "akkus.sqlite"), "neu")
      _schreiben(os.path.join(d, "ablage", "daten", "akkus.sqlite"), "usb-neu")
      _schreiben(os.path.join(d, "notablage", "akkus.sqlite"), "not-neu")
      self.h.wiederherstellen(m)
      self.assertEqual(_lesen(os.path.join(d, "akkus.sqlite")), "alt")
      self.assertEqual(_lesen(os.path.join(d, "ablage", "daten", "akkus.sqlite")), "usb-neu")
      self.assertEqual(_lesen(os.path.join(d, "notablage", "akkus.sqlite")), "not-neu")

   def test_alte_sicherung_mit_ablage(self):
      """Ältere Sicherung (vor 0.9.3.1) enthält ablage/notablage: beim Zurückspielen übergangen.
      older backup (before 0.9.3.1) contains them: skipped on restore."""
      from pyalc7t import piaktualisierung as PA
      d = self.orte.daten
      os.makedirs(self.orte.sicherungen, exist_ok=True)
      tgz = os.path.join(self.orte.sicherungen, "20261201-120000_0.9.3.tar.gz")
      with tarfile.open(tgz, "w:gz") as t:
         for name, text in (("daten/akkus.sqlite", "alt"), ("daten/ablage/daten/akkus.sqlite", "usb-alt"),
                            ("daten/notablage/akkus.sqlite", "not-alt")):
            b = text.encode()
            ti = tarfile.TarInfo(name); ti.size = len(b)
            t.addfile(ti, io.BytesIO(b))
      m = dict(id="20261201-120000_0.9.3", archiv=os.path.basename(tgz), sha256=PA._sha256_datei(tgz),
               bereiche=["daten"])
      self.h.wiederherstellen(m)
      self.assertEqual(_lesen(os.path.join(d, "akkus.sqlite")), "alt")
      self.assertEqual(_lesen(os.path.join(d, "ablage", "daten", "akkus.sqlite")), "usb")
      self.assertEqual(_lesen(os.path.join(d, "notablage", "akkus.sqlite")), "not")


# ------------------------------------------------------------------------------------------------ 3. preinst
class PreinstOhneAblage(unittest.TestCase):

   def test_tar_laesst_aus(self):
      w = tempfile.mkdtemp(dir=os.environ["HOME"])
      d = os.path.join(w, "var", "lib", "akkuwerkzeug")
      _schreiben(os.path.join(d, "akkus.sqlite"), "alt")
      _schreiben(os.path.join(d, "ablage", "daten", "akkus.sqlite"), "usb")
      _schreiben(os.path.join(d, "notablage", "akkus.sqlite"), "not")
      _schreiben(os.path.join(d, "aktualisierung", "paket.akkuupdate"), "gross")
      umg = dict(os.environ, AKKUWERKZEUG_WURZEL=w)
      umg.pop("AKKUWERKZEUG_SICHERUNG_GEMACHT", None)
      r = subprocess.run(["sh", PREINST, "upgrade", "0.9.3", "0.9.3.1"], env=umg, capture_output=True, text=True)
      self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
      s = os.path.join(w, "var", "lib", "akkuwerkzeug-aktualisierung", "sicherungen")
      archive = [n for n in os.listdir(s) if n.endswith(".tar.gz")]
      self.assertEqual(len(archive), 1)
      with tarfile.open(os.path.join(s, archive[0]), "r:gz") as t:
         n = [x.rstrip("/") for x in t.getnames()]
      self.assertIn("var/lib/akkuwerkzeug/akkus.sqlite", n)
      self.assertFalse([x for x in n if x.startswith(("var/lib/akkuwerkzeug/ablage", "var/lib/akkuwerkzeug/notablage",
                                                       "var/lib/akkuwerkzeug/aktualisierung"))], n)
      m = json.loads(_lesen(os.path.join(s, archive[0][:-len(".tar.gz")] + ".json")))
      self.assertEqual(m["aufbau"], "wurzel")


if __name__ == "__main__":
   unittest.main()
