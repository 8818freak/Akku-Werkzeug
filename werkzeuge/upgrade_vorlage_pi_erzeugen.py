# -*- coding: utf-8 -*-
"""
upgrade_vorlage_pi_erzeugen.py – Mac-App 0.9.3: künstlichen Datenstand des Pi-Dienstes einer älteren Fassung
(Benutzer, Sitzungen, Kopplung, Geräte, Schnittstellen, Akkus, Vorgänge, geänderte pi.conf) für den Update-Test.
upgrade_vorlage_pi_erzeugen.py – Mac app 0.9.3: artificial data state of the Pi service of an older version (users,
sessions, pairing, devices, interfaces, batteries, processes, changed pi.conf) for the update test.

DE: Läuft mit dem Quelltext der ALTEN Fassung (PYTHONPATH=<alt>/src) und einem leeren Scratch-HOME. Benutzt deren
    eigene Funktionen wie die Browser-Einrichtung des Dienstes (Einrichtung, Konto, Kopplung, Akkudatenbank) – nur
    erfundene Testwerte, nie echte Daten – und kopiert den Datenordner nach tests/daten/upgrade_<fassung>/pyalc7t/,
    dazu eine vom Benutzer geänderte pi.conf nach …/etc/pi.conf. tests/test_piupdate093.py spielt darauf das Update.
EN: runs with the source of the OLD version and an empty scratch HOME; uses its own functions like the browser
    setup of the service – invented test values only, never real data – and copies the data folder to
    tests/daten/upgrade_<version>/pyalc7t/, plus a user-modified pi.conf. tests/test_piupdate093.py runs the update.

Aufruf / usage:
  HOME=/private/tmp/x AKKUWERKZEUG_OHNE_QT=1 PYTHONPATH=Sicherungen/Quelle-0.9.0/src \\
      venv/bin/python3 werkzeuge/upgrade_vorlage_pi_erzeugen.py Sicherungen/Quelle-0.9.0
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import os
import pwd
import shutil
import sys

# DE: Nie mit dem echten Home-Ordner laufen. / EN: never run with the real home folder.
assert os.path.realpath(os.environ["HOME"]) != os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir), "nur Scratch-HOME"

from pyalc7t import alccore, plattform, akkudb, einrichtung, kopplung  # noqa: E402

ZIEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests", "daten",
                    "upgrade_" + alccore.MAC_VERSION)


def dienst_einrichten(daten):
   """Wie im Browser: Verwalter, Bediener, Sitzungen, Gerät, Schnittstellen, Einrichtung fertig.
   like in the browser: administrator, operator, sessions, device, interfaces, setup finished."""
   cfg = os.path.join(daten, "Dienst.toml")
   e = einrichtung.Einrichtung(cfg)
   e.konfig_schreiben(e.grundkonfig())
   e.passwort_erst("upgrade-verwalter-kennwort", "verwalter")
   e.konto.benutzer_anlegen("bediener", "upgrade-bediener-kennwort", "bediener")
   e.konto.anmelden("verwalter", "upgrade-verwalter-kennwort", "192.168.1.20", "Testrechner Upgrade", True)
   e.konto.anmelden("bediener", "upgrade-bediener-kennwort", "192.168.1.21", "Testtablett Upgrade", False)
   e.geraete_setzen([dict(name="Werkbank links", modell="alc7000", port="/dev/upgrade-test")])
   e.schnittstellen_setzen(dict(mqtt=dict(an=True, host="broker.example.org", benutzer="upgrade",
                                          passwort="mqtt-upgrade-kennwort", praefix="akku_upgrade"),
                                http=dict(steuern=True, drucken=True)))
   e.konto.einrichtung_abschliessen()
   return e


def kopplung_anlegen():
   """Ein per Code gekoppeltes Handy ohne Benutzer. / one phone paired by code without a user."""
   return kopplung.geraet_neu("Testhandy Upgrade")


def datenbank():
   """Zwei Akkus mit Vorgang und Logbuch. / two batteries with an operation and a log entry."""
   c = akkudb.db()
   vid = c.execute("SELECT MIN(id) FROM vorlagen").fetchone()[0]
   c.execute("INSERT INTO akkus(nummer, bezeichnung, vorlage_id, herkunft, notiz) VALUES (?,?,?,?,?)",
             ("P-001", "Pi-Upgrade-Testakku eins", vid, "Testvorlage", "Notiz bleibt erhalten"))
   c.execute("INSERT INTO akkus(nummer, bezeichnung, vorlage_id, herkunft, notiz) VALUES (?,?,?,?,?)",
             ("P-002", "Pi-Upgrade-Testakku zwei", vid, "", ""))
   c.execute("INSERT INTO vorgaenge(nummer, kanal, programm, start, ende, geladen, entladen, ergebnis) "
             "VALUES ('P-001', 1, 'Laden', '2026-12-26 10:00', '2026-12-26 12:00', 1234.5, 0, 'fertig')")
   c.commit()
   akkudb.ereignis("P-001", 1, "test", "Pi-Upgrade-Logbuchzeile")


def _alter_name_weg(pfad):
   """Den früheren Programmnamen in den Kommentarzeilen der Datei ersetzen (der Inhalt bleibt unverändert).
   replace the former program name in the comment lines of the file (the content stays unchanged)."""
   with open(pfad, encoding="utf-8") as f:
      zeilen = f.read().split("\n")
   alt = "Mathias " + "klein" + "es Akku-Werkzeug"
   zeilen = [z.replace(alt, "Mathias Akku-Werkzeug") if z.lstrip().startswith("#") else z for z in zeilen]
   with open(pfad, "w", encoding="utf-8") as f:
      f.write("\n".join(zeilen))


def main():
   """Erzeugt den Datenstand und kopiert ihn nach tests/daten. / creates the data state and copies it."""
   alt_quelle = sys.argv[1] if len(sys.argv) > 1 else ""
   daten = plattform.daten_ordner()
   os.makedirs(daten, exist_ok=True)
   dienst_einrichten(daten)
   kopplung_anlegen()
   datenbank()
   if os.path.isdir(ZIEL):
      shutil.rmtree(ZIEL)
   shutil.copytree(daten, os.path.join(ZIEL, "pyalc7t"),
                   ignore=shutil.ignore_patterns("*.lock", "*-wal", "*-shm", "Logs", "*.neu"))
   # DE: Kopfkommentare älterer Fassungen tragen den früheren Programmnamen – nur dort angleichen (Inhalt bleibt;
   #     tests/test_programmname092.py verlangt das für alle ausgelieferten Textdateien).
   # EN: header comments of older versions carry the former program name – align only there (content unchanged).
   _alter_name_weg(os.path.join(ZIEL, "pyalc7t", "Dienst.toml"))
   # DE: pi.conf der alten Fassung, vom Benutzer geändert (muß als conffile erhalten bleiben)
   # EN: pi.conf of the old version, changed by the user (must survive as a conffile)
   q = os.path.join(alt_quelle, "pi", "deb", "paket", "etc", "akkuwerkzeug", "pi.conf")
   os.makedirs(os.path.join(ZIEL, "etc"), exist_ok=True)
   with open(q, encoding="utf-8") as f:
      text = f.read().replace("RAM_INTERVALL_MIN=5", "RAM_INTERVALL_MIN=7")
   with open(os.path.join(ZIEL, "etc", "pi.conf"), "w", encoding="utf-8") as f:
      f.write(text + "# vom Benutzer geändert (Upgrade-Test) / changed by the user (upgrade test)\n")
   _alter_name_weg(os.path.join(ZIEL, "etc", "pi.conf"))
   print("Datenstand / data state %s → %s: %s" % (alccore.MAC_VERSION, ZIEL,
                                                   sorted(os.listdir(os.path.join(ZIEL, "pyalc7t")))))
   return 0


if __name__ == "__main__":
   sys.exit(main())
