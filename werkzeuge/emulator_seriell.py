# -*- coding: utf-8 -*-
# Mac-App 0.8.7: Emulator an einer echten seriellen Schnittstelle (pyserial) – für Tests unter Windows, wo
# emulator.py kein Pseudo-Terminal (pty) hat. Mit einem Nullmodem-Paar (com0com: z. B. COM5 ↔ COM6) läuft der
# Nachbau an COM5, das Programm verbindet sich mit COM6. Geht auch unter macOS/Linux mit socat-Paaren.
# Nur zum Testen: NIE an eine Schnittstelle hängen, an der ein echtes Ladegerät steckt.
# 0.8.7: emulator on a real serial port (pyserial) – for tests on Windows, where emulator.py has no pty. With a
# null-modem pair (com0com: e.g. COM5 ↔ COM6) the emulator runs on COM5 and the program connects to COM6.
# For testing only: NEVER use a port with a real charger attached.
#
# Aufruf / usage:  python werkzeuge/emulator_seriell.py COM5 alc8500-2 [--zeitraffer 60] [--baud 9600]
#                  [--paritaet N|E|O]   (ohne --baud/--paritaet gelten die Werte der Treiberdatei)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))


def main(argv=None):
   """Liest die Aufrufwerte und startet den Nachbau an der genannten Schnittstelle.
      Reads the arguments and starts the emulator on the given port."""
   ap = argparse.ArgumentParser(description="Emulator an einer seriellen Schnittstelle / emulator on a serial port")
   ap.add_argument("port", help="z. B. / e.g. COM5 oder /dev/ttys004")
   ap.add_argument("modell", nargs="?", default="alc8500-2", help="Treiber-Schlüssel / driver key (alc8500-2, alc7000, alm7004 …)")
   ap.add_argument("--zeitraffer", type=float, default=60.0)
   ap.add_argument("--baud", type=int)
   ap.add_argument("--paritaet", choices=("N", "E", "O"))
   a = ap.parse_args(argv)
   if a.port.startswith("/dev/cu.usbserial") or a.port.startswith("/dev/tty.usbserial"):
      raise SystemExit("Abgelehnt: %s sieht nach einem echten USB-Seriell-Adapter aus. / refused: looks like a real "
                       "adapter." % a.port)
   import serial
   from pyalc7t import emulator, treiberdatei
   b = treiberdatei.beschreibung(a.modell)
   if b is None:
      raise SystemExit("Unbekanntes Modell „%s“ / unknown model" % a.modell)
   s = b.schnittstelle or {}
   baud = a.baud or int(s.get("baud", 9600))
   par = a.paritaet or str(s.get("paritaet", "N"))
   emu = emulator.aus_beschreibung(b, a.zeitraffer)
   # FakeSeriell enthält die Rahmenzerlegung (STX/ETX bzw. SOH/EOT) – hier nur als Vermittler genutzt
   # FakeSeriell holds the framing logic – used here only as the go-between
   fake = emulator.FakeSeriell(emu, verzoegerung=0.02)
   port = serial.Serial(a.port, baudrate=baud, bytesize=int(s.get("datenbits", 8)),
                        parity={"N": serial.PARITY_NONE, "E": serial.PARITY_EVEN, "O": serial.PARITY_ODD}[par],
                        stopbits=int(s.get("stopbits", 1)), timeout=0.05)
   print("Emulator %s an %s (%d Bd, %s, Zeitraffer %g) – Strg+C beendet / Ctrl+C ends"
         % (a.modell, a.port, baud, par, a.zeitraffer), flush=True)
   try:
      while True:
         d = port.read(256)
         if d:
            fake.write(d)
         if fake.aus:
            port.write(bytes(fake.aus)); fake.aus.clear()
         elif not d:
            time.sleep(0.005)
   except KeyboardInterrupt:
      pass
   finally:
      port.close()


if __name__ == "__main__":
   main()
