# Liest die ISI/TUM-Tabelle (XLSX) mit dem Leser der App und schreibt die Zeilen als JSON für isi_erzeugen.py.
# Reads the ISI/TUM table (XLSX) with the app's reader and writes the rows as JSON for isi_erzeugen.py.
# Aufruf / usage:  PYALC7T_SRC=<App>/src python3 -I isi_lesen.py v01.xlsx v01.json
import json
import os
import sys
sys.path.insert(0, os.environ.get("PYALC7T_SRC", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")))
from pyalc7t import akkukatalog as K    # noqa: E402

z = K.xlsx_lesen(sys.argv[1])
with open(sys.argv[2], "w", encoding="utf-8") as fh:
   json.dump(z, fh, ensure_ascii=False)
print(len(z) - 1, "Zeilen / rows")
