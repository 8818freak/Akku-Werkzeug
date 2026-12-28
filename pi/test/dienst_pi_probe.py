# -*- coding: utf-8 -*-
# Probe des Pi-Pakets auf dem Mac: .deb auspacken (ar + tar, wie dpkg), Dienst aus dem ausgepackten Baum OHNE PySide6
# starten (Import gesperrt), Zustand wie beim ersten Start auf dem Pi (keine Geräte, nur Einrichtungsseite), dann
# Browser-Einrichtung über die API: Paßwort → Gerät (Emulator an Pseudo-Terminal) → fertig → Status → Kopplungscode
# → Einlösen. Dazu die Adreßermittlung der Kopplung mit Linux-Ausgabe von „ip -4 -o addr“ und Rechnername
# „akkuwerkzeug“. Nie eine echte Schnittstelle, eigener Scratch-HOME, freier Port (nicht 8657).
# Probe of the Pi package on the Mac: unpack .deb, start the service WITHOUT PySide6 from the unpacked tree, first-boot
# state, browser setup via API, status, pairing code and redemption; never a real serial port, scratch HOME.
#
# Aufruf / usage:  venv/bin/python3 pi/test/dienst_pi_probe.py <deb> <scratch-ordner> [port]

import io
import json
import lzma
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request

DEB, SCRATCH = sys.argv[1], os.path.abspath(sys.argv[2])
PORT = int(sys.argv[3]) if len(sys.argv) > 3 else 18671
if PORT == 8657:
   raise SystemExit("Port 8657 gehört Mathias' echtem Programm")
if not SCRATCH.startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Nur in einem Scratch-Ordner / scratch folder only")
FEHLER = []


def pruefe(bed, text):
   """Gibt OK/FEHLER aus und merkt sich Fehler für den Rückgabewert.
      Prints OK/FEHLER and remembers failures for the exit code."""
   print(("OK    " if bed else "FEHLER") + " " + text, flush=True)
   if not bed:
      FEHLER.append(text)


# ---------------------------------------------------------------- 1. .deb auspacken / unpack
shutil.rmtree(SCRATCH, ignore_errors=True)
WURZEL = os.path.join(SCRATCH, "wurzel")
os.makedirs(WURZEL)
with open(DEB, "rb") as f:
   roh = f.read()
pruefe(roh[:8] == b"!<arch>\n", "ar-Kennung")
teile, pos = {}, 8
while pos < len(roh):
   kopf = roh[pos:pos + 60]
   name = kopf[:16].decode().strip().rstrip("/")
   groesse = int(kopf[48:58])
   pruefe(kopf[58:60] == b"`\n", "ar-Kopf %s" % name)
   teile[name] = roh[pos + 60:pos + 60 + groesse]
   pos += 60 + groesse + (groesse % 2)
pruefe(list(teile) == ["debian-binary", "control.tar.xz", "data.tar.xz"], "Reihenfolge der ar-Teile")
pruefe(teile["debian-binary"] == b"2.0\n", "debian-binary = 2.0")
with tarfile.open(fileobj=io.BytesIO(teile["control.tar.xz"])) as t:
   control = t.extractfile("./control").read().decode()
   namen = t.getnames()
pruefe("Package: akkuwerkzeug" in control and "Architecture: all" in control, "control: Paket/Architektur")
pruefe(all(n in namen for n in ("./control", "./md5sums", "./conffiles", "./preinst", "./postinst", "./prerm",
                                 "./postrm")),
       "control.tar: alle Steuerdateien")
with tarfile.open(fileobj=io.BytesIO(teile["data.tar.xz"])) as t:
   alle = t.getmembers()
   pruefe(all(m.uid == 0 and m.gid == 0 for m in alle), "data.tar: alles root:root")
   t.extractall(WURZEL, filter="data") if hasattr(tarfile, "data_filter") else t.extractall(WURZEL)
for p in ("usr/bin/akkuwerkzeug-dienst", "usr/lib/systemd/system/akkuwerkzeug.service",
          "usr/lib/akkuwerkzeug/start.py", "usr/lib/akkuwerkzeug/pyalc7t/dienst.py",
          "usr/lib/akkuwerkzeug/pyalc7t/treiber", "usr/share/polkit-1/rules.d/50-akkuwerkzeug.rules",
          "etc/akkuwerkzeug/pi.conf",
          # 0.9.3: Aktualisierungshelfer / update helper
          "usr/lib/akkuwerkzeug/aktualisieren", "usr/lib/systemd/system/akkuwerkzeug-aktualisieren.path",
          "usr/lib/systemd/system/akkuwerkzeug-aktualisieren.service"):
   pruefe(os.path.exists(os.path.join(WURZEL, p)), "im Paket: /" + p)
pruefe(not any(".vor-" in m.name or "__pycache__" in m.name for m in alle), "keine Sicherungs-/Cache-Dateien")

# ---------------------------------------------------------------- 2. Emulator an Pseudo-Terminal / emulator on pty
LIB = os.path.join(WURZEL, "usr/lib/akkuwerkzeug")
os.environ["AKKUWERKZEUG_OHNE_QT"] = "1"
os.environ["HOME"] = os.path.join(SCRATCH, "emu-home")
sys.path.insert(0, LIB)
from pyalc7t import emulator as E, kopplung as KP          # noqa: E402

pty = E.pty_starten(E.Alc7000Emulator(zeitraffer=60), verzoegerung=0.002)
pty = pty[0] if isinstance(pty, tuple) else pty
pruefe(pty.startswith("/dev/"), "Emulator an %s" % pty)

# ---------------------------------------------------------------- 3. Kopplungsadressen unter Linux / pairing addresses
IP_AUSGABE = """1: lo    inet 127.0.0.1/8 scope host lo\\       valid_lft forever preferred_lft forever
2: eth0    inet 192.168.102.77/24 brd 192.168.102.255 scope global dynamic noprefixroute eth0\\       valid_lft 86000sec
3: wlan0    inet 10.42.0.1/24 brd 10.42.0.255 scope global noprefixroute wlan0\\       valid_lft forever
4: docker0    inet 172.17.0.1/16 brd 172.17.255.255 scope global docker0\\       valid_lft forever
"""
alt_run, alt_host, alt_sock = KP.subprocess.run, KP.socket.gethostname, KP.socket.socket


class _R:
   def __init__(self, s): self.stdout = s


def _run(befehl, **k):
   if befehl[0] == "ifconfig":
      raise FileNotFoundError("ifconfig")            # fehlt auf Raspberry Pi OS Lite / missing on Pi OS Lite
   return _R(IP_AUSGABE)


class _KeinNetz:
   def __init__(self, *a): pass
   def connect(self, *a): raise OSError("keine Route")
   def close(self): pass


KP.subprocess.run, KP.socket.gethostname, KP.socket.socket = _run, (lambda: "akkuwerkzeug"), _KeinNetz
try:
   adr = KP.adressen()
finally:
   KP.subprocess.run, KP.socket.gethostname, KP.socket.socket = alt_run, alt_host, alt_sock
pruefe(adr == ["192.168.102.77", "10.42.0.1", "akkuwerkzeug.local"], "Kopplungsadressen Pi: %s" % adr)

# ---------------------------------------------------------------- 4. Dienst wie auf dem Pi starten / start like on the Pi
HOME = os.path.join(SCRATCH, "var-lib-akkuwerkzeug")
DATEN = os.path.join(HOME, "daten")
CFG = os.path.join(DATEN, "pyalc7t", "Dienst.toml")
os.makedirs(os.path.dirname(CFG))
# wie Einrichtung.grundkonfig() beim ersten Start, nur anderer Port / like grundkonfig() on first start, other port
with open(CFG, "w", encoding="utf-8") as f:
   f.write('[dienst]\nintervall_s = 1\nordner = ""\n\n[http]\nan = true\nheimnetz = true\nport = %d\n'
           'token = "probe-token-0123456789"\nwebseite = true\nsteuern = false\ndrucken = false\n' % PORT)
SPERRE = os.path.join(SCRATCH, "ohne-qt")
os.makedirs(SPERRE)
with open(os.path.join(SPERRE, "sitecustomize.py"), "w") as f:
   f.write("import sys\nclass S:\n def find_spec(self, n, p=None, t=None):\n"
           "  if n.split('.')[0] in ('PySide6','shiboken6','hid','bleak'):\n   raise ImportError('gesperrt: '+n)\n"
           "sys.meta_path.insert(0, S())\n")
umg = dict(os.environ, HOME=HOME, XDG_DATA_HOME=DATEN, XDG_CONFIG_HOME=os.path.join(HOME, "konfig"),
           XDG_STATE_HOME=os.path.join(HOME, "zustand"), PYTHONPATH=SPERRE, PYTHONUTF8="1",
           PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1", AKKUWERKZEUG_OHNE_QT="1")
log = open(os.path.join(SCRATCH, "dienst.log"), "w")
# gleicher Aufruf wie /usr/bin/akkuwerkzeug-dienst / same call as the wrapper
proz = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(LIB, "start.py"), "--dienst", "--einrichtung",
                         "--config", CFG], env=umg, stdout=log, stderr=subprocess.STDOUT)
BASIS_URL = "http://127.0.0.1:%d" % PORT


def hole(pfad, daten=None, schl=None, roh=False, warte=10):
   """Ruft die Dienst-API auf (GET, mit Daten POST als JSON, optional mit Bearer-Schlüssel).
      Calls the service API (GET, or POST with JSON data, optionally with a bearer key)."""
   body = json.dumps(daten).encode() if daten is not None else None
   r = urllib.request.Request(BASIS_URL + pfad, data=body, method="POST" if body is not None else "GET")
   if body is not None:
      r.add_header("Content-Type", "application/json")
   if schl:
      r.add_header("Authorization", "Bearer " + schl)
   try:
      with urllib.request.urlopen(r, timeout=warte) as a:
         d = a.read()
         return a.status, (d if roh else json.loads(d))
   except urllib.error.HTTPError as x:
      d = x.read()
      try:
         return x.code, (d if roh else json.loads(d or b"{}"))
      except ValueError:
         return x.code, d


try:
   for _ in range(40):
      try:
         c, html = hole("/", roh=True)
         break
      except OSError:
         time.sleep(0.5)
   pruefe(c == 200 and "Paßwort festlegen".encode() in html, "erster Aufruf: Einrichtungsseite „Paßwort festlegen“")
   c, st = hole("/api/v1/einrichtung/stand")
   pruefe(c == 200 and not st["passwort_gesetzt"], "Stand: noch kein Paßwort")
   pruefe(hole("/api/v1/einrichtung/konfig")[0] == 401, "ohne Paßwort keine Konfiguration (401)")
   c, d = hole("/api/v1/einrichtung/passwort", dict(passwort="probe-paßwort-1"))
   pruefe(c == 200 and d.get("schluessel"), "Paßwort gesetzt (= Einwilligung Heimnetz)")
   s = d.get("schluessel")
   with open(CFG, encoding="utf-8") as f:
      pruefe("einwilligung" in f.read(), "Einwilligung in Dienst.toml eingetragen")
   pruefe(oct(os.stat(CFG).st_mode & 0o777) == "0o600", "Dienst.toml nur für den Dienstbenutzer (600)")
   t0 = time.monotonic()
   c, d = hole("/api/v1/einrichtung/suche", schl=s, warte=120)   # lpinfo -v (CUPS) ist langsam / is slow
   print("      Suche dauerte %.1f s" % (time.monotonic() - t0))
   pruefe(c == 200 and any(m["schluessel"] == "alc7000" for m in d["modelle"]), "Suche: Modelle (alc7000)")
   c, d = hole("/api/v1/einrichtung/geraete", dict(geraete=[dict(name="ALC 7000", modell="alc7000", port=pty)]), schl=s)
   pruefe(c == 200, "Gerät eingetragen: %s" % d)
   c, d = hole("/api/v1/einrichtung/fertig", {}, schl=s)
   pruefe(c == 200, "Einrichtung fertig → Dienst lädt neu")
   verbunden = False
   for _ in range(30):
      time.sleep(1)
      try:
         c, st = hole("/api/v1/status", schl="probe-token-0123456789")
         if c == 200 and st["geraete"] and st["geraete"][0]["verbunden"]:
            verbunden = True
            break
      except OSError:
         pass
   pruefe(verbunden, "Status: ALC 7000 (Emulator) verbunden")
   c, html = hole("/", roh=True)
   pruefe(c in (200, 302, 401) and "Paßwort festlegen".encode() not in html, "nach Einrichtung: keine Paßwortseite mehr")
   c, d = hole("/api/v1/ich/kopplung", {}, schl=s)
   pruefe(c == 200 and d.get("inhalt", "").startswith("AWV1:"), "Kopplungscode: %s" % d.get("inhalt", d))
   if c == 200:
      teile_ = KP.zerlegen(d["inhalt"])
      pruefe(teile_[1] == PORT and "probe-token" not in d["inhalt"], "Code: Port stimmt, kein Token im Code")
      c, r = hole("/api/v1/koppeln", dict(code=d["code"], name="Probe-Handy"))
      pruefe(c == 200 and r.get("modus") == "benutzer", "Code eingelöst → Sitzung (%s)" % c)
      pruefe(hole("/api/v1/koppeln", dict(code=d["code"], name="nochmal"))[0] in (403, 404), "Code nur einmal gültig")
   pruefe(hole("/api/v1/g1/k1/start", {}, schl="probe-token-0123456789")[0] in (403, 401),
          "Start über HTTP ab Werk gesperrt (steuern aus)")
finally:
   proz.send_signal(signal.SIGTERM)
   try:
      proz.wait(15)
   except subprocess.TimeoutExpired:
      proz.kill()
   log.close()
with open(os.path.join(SCRATCH, "dienst.log"), encoding="utf-8") as f:
   text = f.read()
pruefe("Traceback" not in text, "kein Traceback im Dienstprotokoll")
pruefe("Dienst beendet." in text, "sauber beendet auf SIGTERM")
pruefe("PySide6" not in text, "keine PySide6-Meldung")
print("\n" + ("PROBE OK" if not FEHLER else "PROBE MIT %d FEHLERN: %s" % (len(FEHLER), FEHLER)))
sys.exit(1 if FEHLER else 0)
