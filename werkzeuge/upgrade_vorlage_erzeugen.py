# -*- coding: utf-8 -*-
"""
upgrade_vorlage_erzeugen.py – Mac-App 0.9.2: künstlichen Datenstand einer älteren Fassung für den Upgrade-Test erzeugen.
upgrade_vorlage_erzeugen.py – Mac app 0.9.2: create an artificial data state of an older version for the upgrade test.

DE: Läuft mit dem Quelltext der ALTEN Fassung (PYTHONPATH=<alt>/src) und einem leeren Scratch-HOME, legt über deren
    eigene Funktionen Einstellungen, Schnittstellen.toml, Akkudatenbank, gemerkte Geräte (Name) und
    Etiketten-Druckervorwahl an – nur erfundene Testwerte, nie echte Daten – und kopiert den Datenordner nach
    tests/daten/upgrade_<fassung>/. tests/test_upgrade092.py startet darauf die neue Fassung.
EN: runs with the source of the OLD version (PYTHONPATH=<old>/src) and an empty scratch HOME, creates settings,
    Schnittstellen.toml, battery database, remembered devices (name) and the label printer preselection through
    its own functions – invented test values only, never real data – and copies the data folder to
    tests/daten/upgrade_<version>/. tests/test_upgrade092.py starts the new version on it.

Aufruf / usage:
  HOME=/private/tmp/x PYTHONPATH=Sicherungen/Quelle-0.9.1/src venv/bin/python3 werkzeuge/upgrade_vorlage_erzeugen.py
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import os
import pwd
import shutil
import sys

# DE: Nie mit dem echten Home-Ordner laufen. / EN: never run with the real home folder.
assert os.path.realpath(os.environ["HOME"]) != os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir), "nur Scratch-HOME"

from pyalc7t import alccore, plattform, schnittstellen, akkudb, geraetemerker  # noqa: E402
from pyalc7t.alcconfig import ALCCONFIG  # noqa: E402

ZIEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests", "daten",
                    "upgrade_" + alccore.MAC_VERSION)


def einstellungen():
   """Einige typische Einstellungen mit erkennbaren Testwerten. / some typical settings with recognisable values."""
   ALCCONFIG.open("pyalc7t", alccore.CONFIG_VERSION, "")
   ALCCONFIG.put("pyalc7t", "workdir", "/tmp/upgrade-arbeitsordner")
   ALCCONFIG.put("pyalc7t", "version", alccore.VERSION)
   ALCCONFIG.put("pyalc7t", "sprache", "en")
   ALCCONFIG.put("pyalc7t", "etikett_lp_drucker", "Test_Etikettendrucker_11353")
   ALCCONFIG.put("pyalc7t", "etikett_bauform", '{"drucker": "dymo", "medium": "11353"}')
   ALCCONFIG.put("pyalc7t", "geraete", [dict(modell="alc7000", port="/dev/upgrade-test", name="Werkbank links")])
   ALCCONFIG.save()


def schnittstellen_setzen():
   """Schnittstellen eingeschaltet mit Testwerten (Port nicht 8657). / interfaces on with test values."""
   cfg = schnittstellen.laden()
   cfg["einwilligung"] = "2026-12-20"
   cfg["http"].update(an=True, heimnetz=True, port=18765, token="upgrade-test-token-0123456789", steuern=True,
                      drucken=True, akkus=True)
   cfg["mqtt"].update(host="broker.example.org", benutzer="upgrade", praefix="akku-upgrade")
   schnittstellen.speichern(cfg)


def datenbank():
   """Zwei Akkus mit Vorgang und Logbuch. / two batteries with an operation and a log entry."""
   c = akkudb.db()
   vid = c.execute("SELECT MIN(id) FROM vorlagen").fetchone()[0]
   c.execute("INSERT INTO akkus(nummer, bezeichnung, vorlage_id, herkunft, notiz) VALUES (?,?,?,?,?)",
             ("U-001", "Upgrade-Testakku eins", vid, "Testvorlage", "Notiz bleibt erhalten"))
   c.execute("INSERT INTO akkus(nummer, bezeichnung, vorlage_id, herkunft, notiz) VALUES (?,?,?,?,?)",
             ("U-002", "Upgrade-Testakku zwei", vid, "", ""))
   c.execute("INSERT INTO vorgaenge(nummer, kanal, programm, start, ende, geladen, entladen, ergebnis) "
             "VALUES ('U-001', 1, 'Laden', '2026-12-20 10:00', '2026-12-20 12:00', 1234.5, 0, 'fertig')")
   c.commit()
   akkudb.ereignis("U-001", 1, "test", "Upgrade-Logbuchzeile")


def geraete():
   """Ein gemerktes Gerät mit Namen. / one remembered device with a name."""
   geraetemerker.verbunden("alc7000", "/dev/upgrade-test", name="Werkbank links", modellname="ALC 7000 Expert",
                           version="1.6")


def main():
   """Erzeugt den Datenstand und kopiert ihn nach tests/daten. / creates the data state and copies it."""
   einstellungen()
   schnittstellen_setzen()
   datenbank()
   geraete()
   quelle = plattform.daten_ordner()
   if os.path.isdir(ZIEL):
      shutil.rmtree(ZIEL)
   shutil.copytree(quelle, ZIEL, ignore=shutil.ignore_patterns("*.lock", "*-wal", "*-shm", "Logs"))
   print("Datenstand / data state %s → %s: %s" % (alccore.MAC_VERSION, ZIEL, sorted(os.listdir(ZIEL))))
   return 0


if __name__ == "__main__":
   sys.exit(main())
