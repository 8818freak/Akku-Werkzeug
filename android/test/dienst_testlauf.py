# -*- coding: utf-8 -*-
# Testlauf des Desktop-Dienstes für die Android-App: Emulatoren an Pseudo-Terminals, eigenes HOME, nur 127.0.0.1.
# test run of the desktop service for the Android app: emulators on pseudo terminals, own HOME, loopback only.
# Nie eine echte Schnittstelle / never a real serial port.
#
# Aufruf / usage (aus dem Projektordner / from the project folder):
#   HOME=/private/tmp/… QT_QPA_PLATFORM=offscreen venv/bin/python3 android/test/dienst_testlauf.py <port> [dauer_s]
import os, sys, time, threading
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Nur mit HOME im Scratch-Ordner / only with a scratch HOME")
os.environ["AKKUWERKZEUG_OHNE_QT"] = "1"
BASIS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(BASIS, "src"))

from pyalc7t import emulator as E, dienst as D, einrichtung as EI, akkudb, meldungen as MZ
from pyalc7t.alccore import AKKU_TYP_NIMH

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 18657
DAUER = float(sys.argv[2]) if len(sys.argv) > 2 else 0
TOKEN = "testtoken-android-0123"

ordner = os.path.join(os.environ["HOME"], "dienst")
os.makedirs(ordner, exist_ok=True)
p7 = E.pty_starten(E.Alc7000Emulator(zeitraffer=60), verzoegerung=0.002)
p8 = E.pty_starten(E.Alc8xxxEmulator(zeitraffer=60), verzoegerung=0.002)
p7 = p7[0] if isinstance(p7, tuple) else p7
p8 = p8[0] if isinstance(p8, tuple) else p8
cfgpfad = os.path.join(ordner, "Dienst.toml")
with open(cfgpfad, "w", encoding="utf-8") as f:
   f.write('einwilligung = "test"\n[dienst]\nintervall_s = 1\nordner = "%s"\n' % os.path.join(ordner, "mess"))
   f.write('[[geraet]]\nname = "ALC 7000 Emu"\nmodell = "alc7000"\nport = "%s"\n' % p7)
   f.write('[[geraet]]\nname = "ALC 8500-2 Emu"\nmodell = "alc8500-2"\nport = "%s"\n' % p8)
   f.write('[http]\nan = true\nheimnetz = false\nport = %d\ntoken = "%s"\nwebseite = true\nsteuern = true\n'
           'drucken = false\n' % (PORT, TOKEN))

e = EI.Einrichtung(cfgpfad)
if not e.konto.hat_passwort():
   e.konto.benutzer_anlegen("mathias", "geheim-geheim", "verwalter")
   e.konto.benutzer_anlegen("gast", "gast-gast-gast", "betrachter")
   e.konto.einrichtung_abschliessen()


def akku_anlegen(nr, typ, zellen, cnenn, name):
   """Legt eine Testvorlage und einen Akku damit an. / creates a test template and a battery using it."""
   with akkudb.db() as c:
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,profil) VALUES(?,?,?,?,?,?,?)",
                (name, typ, zellen, cnenn, cnenn * 0.5, cnenn * 0.2, "normal"))
      vid = c.execute("SELECT id FROM vorlagen WHERE name=?", (name,)).fetchone()[0]
      c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES(?,?,date('now'))", (nr, vid))


akku_anlegen("12", AKKU_TYP_NIMH, 1, 2.0, "Eneloop AA 2000")
akku_anlegen("A0123", AKKU_TYP_NIMH, 4, 2.5, "Pack 4,8 V")


def messdatei(pfad, zellen, cnenn, i_entl, i_lad):
   """Künstliche Meßdatei Entladen → Laden (Format wie pyalc7t), nur im Scratch-HOME.
   synthetic measurement file discharge → charge (pyalc7t format), scratch HOME only."""
   z = ["# Messdatendatei des Programms pyalc7t angelegt 26-12-2026 08:00:00", "#",
        "# Einstellungen beim Start der Aufzeichnung:",
        "# Kanal:              1         Programm:     Entl./Laden",
        "# Zellenzahl:         %d         Akkutyp:      NiCd/NiMH" % zellen,
        "# Nennspannung:    %.2f V     Ladestrom:    %.3f A" % (1.2 * zellen, i_lad),
        "# Nennkapazität:  %.3f Ah    Entladestrom: %.3f A" % (cnenn, i_entl), "#", "# Messwerte",
        "# Zeit [Sek] Spannung [V] Strom [A]"]
   t = 0
   for k in range(0, 120):                         # Entladen 2 h / discharge
      x = k / 119.0
      u = (1.30 - 0.12 * x - (0.18 * (x - 0.85) / 0.15 if x > 0.85 else 0)) * zellen
      z.append("  %06d        %.3f      %.3f" % (t, u, i_entl))
      t += 60
   z.append("# %06d Messwert beim Umschalten: %.3f V %.3f A" % (t, 1.0 * zellen, i_lad))
   z.append("# %06d Umgeschaltet auf Laden - entladene Kapazität  %.3f Ah" % (t, i_entl * 2))
   for k in range(0, 130):                         # Laden ~2 h / charge
      x = k / 129.0
      u = (1.22 + 0.2 * x + (0.06 * (x - 0.9) / 0.1 if x > 0.9 else 0)) * zellen
      z.append("  %06d        %.3f      %.3f" % (t, u, i_lad if x < 0.97 else i_lad * 0.1))
      t += 60
   with open(pfad, "w", encoding="utf-8") as f:
      f.write("\n".join(z) + "\n")


def testdaten():
   """0.90: Akkus mit Bezeichnung, Einsatzort, Vorgängen und Kurve für Liste, Detail, Wo-Suche und Bildschirmfotos.
   0.90: batteries with name, place of use, processes and a curve for list, detail, where-search and screenshots."""
   import datetime
   mess = os.path.join(ordner, "mess")
   os.makedirs(mess, exist_ok=True)
   heute = datetime.datetime.now()
   with akkudb.db() as c:
      c.execute("UPDATE vorlagen SET hersteller='Panasonic', bauform='AA' WHERE name='Eneloop AA 2000'")
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,profil,hersteller,bauform) "
                "VALUES('EVE 18650 3000', 4, 1, 3.0, 1.5, 1.0, 'schonend', 'EVE', '18650')")
      li = c.execute("SELECT id FROM vorlagen WHERE name='EVE 18650 3000'").fetchone()[0]
      ene = c.execute("SELECT id FROM vorlagen WHERE name='Eneloop AA 2000'").fetchone()[0]
      for nr, vid, bez, ort, gast in (("13", ene, "Uhr", "Küchenuhr", 0), ("20", li, "Taschenlampe", "Taschenlampe Keller", 0),
                                      ("G-001", ene, "Kamera-Akku Nachbar", "", 1)):
         c.execute("INSERT OR IGNORE INTO akkus(nummer, vorlage_id, bezeichnung, einsatzort, gast, datum) VALUES(?,?,?,?,?,?)",
                   (nr, vid, bez, ort, gast, "2023-03-01"))
      c.execute("UPDATE akkus SET bezeichnung='Fernbedienung', einsatzort='Fernbedienung Rolladen 1 Wohnzimmer', "
                "datum='2022-05-01' WHERE nummer='12'")
      if c.execute("SELECT COUNT(*) FROM vorgaenge").fetchone()[0] == 0:
         for nr, tage, gel, ent, datei in (("12", 40, 2.05, 1.86, None), ("12", 2, 2.08, 1.92, "12.amw"),
                                           ("13", 5, 1.10, 1.02, None), ("A0123", 9, 2.30, 2.12, None)):
            pfad = None
            if datei:
               pfad = os.path.join(mess, datei)
               messdatei(pfad, 1, 2.0, 0.5, 1.0)
            st = (heute - datetime.timedelta(days=tage)).strftime("%Y-%m-%d %H:%M")
            en = (heute - datetime.timedelta(days=tage) + datetime.timedelta(hours=4, minutes=10)).strftime("%Y-%m-%d %H:%M")
            c.execute("INSERT INTO vorgaenge(nummer, kanal, programm, start, ende, geladen, entladen, umax, umin, ergebnis, "
                      "messdatei) VALUES(?,?,?,?,?,?,?,?,?,?,?)", (nr, 1, "Entladen/Laden", st, en, gel, ent, 1.48, 1.0,
                                                                     "Programmende", pfad))


testdaten()

dienst, geraete, cfg = D.konfig_laden(cfgpfad)
d = D.Dienst(dienst, geraete, cfg, einrichtung=e, melden=lambda t: print("DIENST:", t, flush=True))
d.starten()
# 0.86: Koppeln braucht „Heimnetz“ – nur in der Konfiguration setzen, NACH dem Binden (lauscht weiter nur auf 127.0.0.1)
# 0.86: pairing needs "home network" – set only in the config AFTER binding (still listens on 127.0.0.1 only)
if d.verwaltung.http is not None:
   d.verwaltung.http.cfg["heimnetz"] = True
print("BEREIT http://127.0.0.1:%d token=%s" % (PORT, TOKEN), flush=True)


def meldungen_einspeisen():
   # alle 20 s eine Testmeldung an „mathias“ / every 20 s a test notification for "mathias"
   arten = ["fertig", "fehler", "warnung", "lotse", "erinnerung"]
   i = 0
   while True:
      time.sleep(20)
      a = arten[i % len(arten)]
      MZ.eingang_schreiben(dict(art=a, text="Testmeldung %d (%s)" % (i, a), akku="12", geraet="g1", kanal=1),
                           ["mathias"])
      i += 1


threading.Thread(target=meldungen_einspeisen, daemon=True).start()
# 0.90: Qt-Anwendung im Hauptfaden (offscreen), damit das Prüfprotokoll-PDF (GET akkus/<nr>/bericht) erzeugt werden kann –
# ohne sie legt der Dienst einen Qt-Faden außerhalb des Hauptfadens an, was unter macOS abstürzt.
# 0.90: Qt application in the main thread (offscreen) so the test report PDF can be created – without it the service
# starts Qt outside the main thread, which crashes on macOS.
qapp = None
try:
   from PySide6 import QtWidgets
   qapp = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
except Exception as x:
   print("ohne Qt / without Qt:", x, flush=True)
ende = time.monotonic() + DAUER if DAUER else None
try:
   while ende is None or time.monotonic() < ende:
      if qapp is None:
         d.laufen(1.0)
      else:
         for _ in range(10):
            d.laufen(0.1)
            qapp.processEvents()
except KeyboardInterrupt:
   pass
d.stoppen()
