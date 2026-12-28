# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (Nachtest zum Windows-Test): Hilfsprogramm für tests/test_vmbefunde093.py – echtes Programm mit dem
# Emulator ALC 7000 (geprüfter Treiber, Pseudo-Terminal), HTTP auf einem freien Port nur 127.0.0.1, Akku „E1“;
# Start über POST /api/v1/einfach/start erst mit „Start/Stopp über HTTP“ aus (403 mit Hinweis), dann an → Ampel
# „laeuft“. Gibt eine JSON-Zeile „ERGEBNIS …“ aus.
# Mac app 0.9.3 (retest of the Windows test): helper – real program with the ALC 7000 emulator, HTTP on a free port
# (127.0.0.1 only), battery "E1"; start via the simple page's API with control off (403), then on → light "laeuft".
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import pwd
import json, os, socket, sys, time, urllib.request, urllib.error
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
assert os.path.realpath(os.environ["HOME"]) != os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
sys.path.insert(0, W + "/src"); sys.path.insert(0, W + "/tests")
from PySide6 import QtWidgets
app = QtWidgets.QApplication([])
import freigabe_hilfe
from pyalc7t import emulator as E, alckanal, schnittstellen as S
from pyalc7t.alccore import *
from pyalc7t.alcconfig import ALCCONFIG
EMU = E.Alc7000Emulator(zeitraffer=1)
port, _ = E.pty_starten(EMU, verzoegerung=0.002); assert port.startswith("/dev/ttys")
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
w = os.path.join(os.environ["HOME"], "work"); os.makedirs(w, exist_ok=True)
for k, v in (("workdir", w), ("position", [60, 60]), ("version", VERSION), ("delay", 0),
             ("geraete", [dict(modell="alc7000", port=port, name="A7")])):
   ALCCONFIG.put("pyalc7t", k, v)
ALCCONFIG.save()
s = socket.socket(); s.bind(("127.0.0.1", 0)); hport = s.getsockname()[1]; s.close()
TOKEN = "vm093-ampel-token-123456"
steuern = False
c = S.laden(); c["einwilligung"] = "2026-12-27"; c["http"].update(an=True, port=hport, token=TOKEN, steuern=steuern)
S.speichern(c)
for n in ("critical", "warning", "information"):
   setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: None))
QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes)
alckanal.cls_kanal._akku_fragen = lambda self, text: None
alckanal.cls_kanal._uebernahme_fragen = lambda self, nr, seit, text: None
alckanal.cls_AlcMessageBox.exec = lambda self: 0
def warte(bed, frist=30):
   e = time.monotonic() + frist
   while time.monotonic() < e:
      app.processEvents()
      try:
         if bed(): return True
      except Exception: pass
      time.sleep(0.03)
   return False
from pyalc7t.pyalc7tmain import cls_alc7t
class A: instance = ""
ALC = cls_alc7t(A())
assert warte(lambda: all(ALC.kanaele.get(k) is not None and ALC.kanaele[k].status == STAT_ENABLED and ALC.kanaele[k].Progr != PROG_UNKNOWN for k in (1, 2, 3, 4)), 40)
from pyalc7t import sammlungen as SA
co = ALC.kanaele[1].alc7t.commobject
SA.erststart_merken(co.b, getattr(co, "seriennummer", "") or "")
from pyalc7t import akku_anlegen as AN
vid = AN.typ_anlegen(dict(name="VM AA", akkutyp=3, zellen=4, cnenn=2.0, bauform="AA (Mignon)"))["id"]
AN.akku_anlegen(dict(vorlage_id=vid, nummer="E1"))
import threading
def hole(pfad, d=None):
   r = urllib.request.Request("http://127.0.0.1:%d%s" % (hport, pfad), data=json.dumps(d).encode() if d is not None else None,
                              method="POST" if d is not None else "GET", headers={"Authorization": "Bearer " + TOKEN})
   try:
      with urllib.request.urlopen(r, timeout=30) as a: return a.status, json.loads(a.read())
   except urllib.error.HTTPError as x: return x.code, json.loads(x.read() or b"{}")
def im_thread(f):
   erg = []
   t = threading.Thread(target=lambda: erg.append(f())); t.start()
   warte(lambda: not t.is_alive(), 60)
   return erg[0] if erg else None
erg = {}
erg["verbunden"] = True
warte(lambda: im_thread(lambda: hole("/api/v1/einfach/stand"))[1]["kacheln"][0]["ampel"] == "frei", 20)
st = im_thread(lambda: hole("/api/v1/einfach/stand"))
erg["stand_vorher"] = [k["ampel"] for k in st[1].get("kacheln", [])]
erg["steuern_hinweis"] = st[1].get("steuern_hinweis")
gid = st[1]["kacheln"][0]["gid"]
v = im_thread(lambda: hole("/api/v1/einfach/vorschlag?akku=E1"))
kan = (v[1].get("kanal") or {}).get("kanal") or 1
r = im_thread(lambda: hole("/api/v1/einfach/start", dict(akku="E1", geraet=gid, kanal=kan)))
erg["start_aus"] = [r[0], r[1].get("meldung")]
ALC.schnittstellen.verwaltung.http.cfg["steuern"] = True          # wie „Start/Stopp über HTTP“ einschalten / switch control on
r = im_thread(lambda: hole("/api/v1/einfach/start", dict(akku="E1", geraet=gid, kanal=kan)))
erg["start_an"] = [r[0], r[1].get("meldung")]
warte(lambda: im_thread(lambda: hole("/api/v1/einfach/stand"))[1]["kacheln"][kan - 1]["ampel"] == "laeuft", 20)
st = im_thread(lambda: hole("/api/v1/einfach/stand"))
erg["stand_nachher"] = [[k["kanal"], k["ampel"], k["text"]] for k in st[1].get("kacheln", [])]
erg["kanal"] = kan
print("ERGEBNIS " + json.dumps(erg, ensure_ascii=False), flush=True)
try:
   ALC.do_Exit()
except Exception:
   pass
os._exit(0)
