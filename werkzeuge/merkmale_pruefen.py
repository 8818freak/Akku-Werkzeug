#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mathias Akku-Werkzeug 0.9.4: Merkmalskatalog prüfen – Lückenliste je Gerät und Hinweise zu den Abschnitten [merkmale].
# Mathias Akku-Werkzeug 0.9.4: check the feature catalogue – gap list per device and notes on the [merkmale] sections.
#
# Aufruf / call (im Projektordner / in the project folder):
#   venv/bin/python3 werkzeuge/merkmale_pruefen.py          Übersicht aller eingebauten Treiber (Tabelle)
#                                                           overview of all built-in drivers (table)
#   venv/bin/python3 werkzeuge/merkmale_pruefen.py --en     Anzeige englisch / display in English
# Rückgabe 0 = keine Hinweise, 1 = mindestens ein Treiber hat Hinweise zu [merkmale]. Lücken („unbekannt“) sind kein
# Fehler, sie werden nur aufgelistet.
# exit 0 = no notes, 1 = at least one driver has notes on [merkmale]. Gaps ("unknown") are listed, not errors.
#
# Nur eingebaute Treiber (src/pyalc7t/treiber); eigene und Sammlungs-Treiber des Benutzers werden nicht gelesen
# (eigenes HOME im Scratch-Ordner). / built-in drivers only (own HOME in a scratch folder).
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os
import sys
import tempfile

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "src"))
os.environ["HOME"] = tempfile.mkdtemp(prefix="merkmale_pruefen_")   # keine Benutzerdaten / no user data
os.environ.setdefault("PYALC7T_TEST", "1")

from pyalc7t import merkmale as M, treiberdatei as T   # noqa: E402


def main(argv):
   """Tabelle Gerät × Merkmal, Lückenliste und Hinweise ausgeben. / print table, gap list and notes."""
   sp = "en" if "--en" in argv else "de"
   bs, fehler = T.alle(True)
   spalten = list(M.KATALOG)
   breite = max(len(b.schluessel) for b in bs) + 2
   print("".ljust(breite) + "  ".join(M.KATALOG[s].name(sp) for s in spalten))
   hinweise = 0
   for b in bs:
      werte = []
      for s in spalten:
         w = M.merkmal(b, s)
         werte.append(w.wert_text(sp).ljust(len(M.KATALOG[s].name(sp))))
      print(b.schluessel.ljust(breite) + "  ".join(werte))
   print()
   for b in bs:
      lk = M.luecken(b)
      if lk:
         print("%s: %s" % (b.schluessel, ", ".join(M.KATALOG[s].name(sp) for s in lk)))
      for h in b.merkmal_hinweise:
         hinweise += 1
         print("  ! %s" % (h.text(sp) if hasattr(h, "text") else h))
   for f in fehler:
      print("  ! %s" % f)
   return 1 if hinweise or fehler else 0


if __name__ == "__main__":
   sys.exit(main(sys.argv[1:]))
