# -*- coding: utf-8 -*-
# Mac-App 0.9.1: Testhilfe – seit 0.9.1 sind ALC 8500-2, ALC 8500, ALC 3000, ALC 5000 und Voltcraft schreibgesperrt bis
# zum Gerätetest. Funktionstests gegen den Emulator geben diese Treiber deshalb über den echten Weg (Freigabe je Gerät,
# sammlungen.freigeben) für die Emulator-Seriennummern frei – nur im Scratch-HOME der Tests.
# 0.9.1: test helper – since 0.9.1 these drivers are write-locked until the device test. Functional tests against the
# emulator unlock them via the real path (per-device unlock) for the emulator serial numbers – only in the scratch HOME.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

GESPERRT_091 = ("alc8500-2", "alc8500", "alc3000", "alc5000", "voltcraft-alc8500")
EMULATOR_SN = ("", "WEQ0000001", "EMU0000001")


def emulator_freigeben(schluessel=GESPERRT_091, seriennummern=EMULATOR_SN):
   if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp", "/private/var/folders", "/var/folders")):
      raise SystemExit("Freigabe nur mit HOME im Scratch-Ordner / unlock only with a scratch HOME")
   from pyalc7t import treiberdatei, sammlungen
   for b in treiberdatei.alle(True)[0]:
      if b.schluessel in schluessel:
         for sn in seriennummern:
            sammlungen.freigeben(b, sn, True)
            # 0.9.2: Erststart-Rückfrage für die Emulatoren als bestätigt merken (sonst wartet ein Dialog)
            # 0.9.2: mark the first-start question as confirmed for the emulators (otherwise a dialog waits)
            sammlungen.erststart_merken(b, sn)
