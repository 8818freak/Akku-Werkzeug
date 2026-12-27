#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mathias Akku-Werkzeug 0.8.10: erzeugt aus den gemeinsamen Quellen (Textkatalog src/pyalc7t/texte/*.toml,
# Gestaltung src/pyalc7t/gestaltung.toml, Programmsymbol src/pyalc7t/icons/programmsymbol.png) die Dateien der
# anderen Oberflächen:
#   android/assets/texte.json            Katalog aller Sprachen + Gestaltung + Symbole (App läuft auch ohne Verbindung)
#   src/pyalc7t/texte/_vorlage/          0.9.1: Vorlage für neue Sprachen (werkzeuge/sprachen_pruefen.py)
#   android/res/values/colors.xml        Farben / colours
#   android/res/values/dimens.xml        Abstände, Schriftgrößen / spacing, type sizes
#   android/assets/LICENSE.txt           GPL-Text aus src/LICENSE / GPL text from src/LICENSE
#   src/pyalc7t/icons/favicon.png        64×64 aus dem Programmsymbol (nur am Mac mit sips / Mac only with sips)
# Aufruf: python3 werkzeuge/gemeinsam_erzeugen.py [--pruefen]   (--pruefen: nichts schreiben, Rückgabe 1 wenn veraltet)
# Mathias Akku-Werkzeug 0.8.10: generates the files of the other interfaces from the shared sources.
# Call: python3 werkzeuge/gemeinsam_erzeugen.py [--check]  (--pruefen: write nothing, exit 1 if outdated)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import json
import os
import shutil
import subprocess
import sys

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pyalc7t import texte, gestaltung          # noqa: E402


def inhalte():
   """Liefert {pfad: text} für alle erzeugten Textdateien. / returns {path: text} of all generated text files."""
   texte.neu_laden()
   k = texte.katalog_json()
   k["gestaltung"] = gestaltung.json_fuer_app()
   k["symbole"] = gestaltung.android_symbole()
   return {
      os.path.join(WURZEL, "android", "assets", "texte.json"):
         json.dumps(k, ensure_ascii=False, indent=0, sort_keys=True) + "\n",
      os.path.join(WURZEL, "android", "res", "values", "colors.xml"): gestaltung.android_colors_xml(),
      os.path.join(WURZEL, "android", "res", "values", "dimens.xml"): gestaltung.android_dimens_xml(),
      os.path.join(WURZEL, "android", "assets", "LICENSE.txt"): texte.lizenz_text(),
   }


def favicon(pruefen=False):
   """Favicon (64×64) mit sips erneuern, wenn es älter als das Programmsymbol ist; False = veraltet (nur bei pruefen).
   renew the favicon with sips if it is older than the program icon; False = outdated (only when checking)."""
   quelle = os.path.join(WURZEL, "src", "pyalc7t", "icons", "programmsymbol.png")
   ziel = os.path.join(WURZEL, "src", "pyalc7t", "icons", "favicon.png")
   if os.path.exists(ziel) and os.path.getmtime(ziel) >= os.path.getmtime(quelle):
      return True
   if pruefen:
      return False
   if not shutil.which("sips"):
      print("sips fehlt – Favicon nicht erneuert / sips missing – favicon not renewed")
      return True
   subprocess.run(["sips", "-z", "64", "64", quelle, "--out", ziel], check=True, capture_output=True)
   return True


def main(argv):
   """Katalog prüfen, dann alle erzeugten Dateien schreiben bzw. (--pruefen) nur vergleichen. Rückgabe 0/1/2.
   check the catalogue, then write all generated files or (--pruefen) only compare them; returns 0/1/2."""
   pruefen = "--pruefen" in argv or "--check" in argv
   fehler = texte.pruefen()
   if fehler:
      print("Textkatalog fehlerhaft / catalogue has errors:\n  " + "\n  ".join(fehler))
      return 2
   veraltet = []
   for pfad, text in inhalte().items():
      try:
         with open(pfad, encoding="utf-8") as f:
            alt = f.read()
      except OSError:
         alt = None
      if alt == text:
         continue
      veraltet.append(os.path.relpath(pfad, WURZEL))
      if not pruefen:
         os.makedirs(os.path.dirname(pfad), exist_ok=True)
         with open(pfad, "w", encoding="utf-8") as f:
            f.write(text)
   # Mac-App 0.9.1: Vorlage für Übersetzer aktuell halten / keep the translator template up to date
   import sprachen_pruefen
   veraltet += sprachen_pruefen.vorlage_schreiben(pruefen)
   if not favicon(pruefen):
      veraltet.append("src/pyalc7t/icons/favicon.png")
   if pruefen:
      if veraltet:
         print("Veraltet / outdated: " + ", ".join(veraltet))
         return 1
      print("Erzeugte Dateien aktuell / generated files up to date")
      return 0
   print("Erzeugt / generated: " + (", ".join(veraltet) if veraltet else "nichts zu tun / nothing to do"))
   return 0


if __name__ == "__main__":
   sys.exit(main(sys.argv[1:]))
