# -*- coding: utf-8 -*-
# Schreibt DataMatrix-Raster des Desktop-Erzeugers (datamatrix_mini.py) als Textdatei für den Java-Test.
# writes DataMatrix grids from the desktop encoder as a text file for the Java test.
import os, sys
BASIS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(BASIS, "src"))
from pyalc7t import datamatrix_mini as DM

INHALTE = ["AW:12", "AW:A0123", "AW:G001", "AW:G1", "AW:9", "akkuwerkzeug://akku/A0123", "AW:12345678",
           # 0.9.2: neutraler Langtext statt Programmname (sonst veralten die Prüfdaten bei jeder Umbenennung)
           # 0.9.2: neutral long text instead of the program name (else test data go stale on every rename)
           "Langtext-Test 0123456789 - DataMatrix", "x" * 100, "AW:Ä-Prüfung",
           # 0.86: Kopplungscodes / pairing codes
           "AWV1:192.168.102.128,mbp-von-mathias.local:8657:K5ZDQ3GHKQ",
           "AWV1:192.168.102.128,192.168.178.20,192.168.0.10,mein-langer-rechnername.local:65535:ABCDEFGHJK"]
with open(sys.argv[1], "w", encoding="utf-8") as f:
   for t in INHALTE:
      m = DM.matrix(t)
      f.write(t + "\n")
      f.write(str(len(m)) + "\n")
      for z in m:
         f.write("".join("1" if v else "0" for v in z) + "\n")
print("ok", len(INHALTE))
