# Erzeugt die Prüfregeln des Archivs aus den App-Quellen (einmalig) / generates archive check rules
# Aufruf / usage: PYALC7T_SRC=<App>/src python3 -I werkzeuge/regeln_erzeugen.py  (schreibt regeln_*.py neben sich)
import ast, re, sys
import os
# App-Quellen und Ziel über Umgebungsvariablen / app sources and target via environment variables
APP = os.path.join(os.environ.get("PYALC7T_SRC", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")), "pyalc7t", "")
ZIEL = os.environ.get("REGELN_ZIEL", os.path.join(os.path.dirname(os.path.abspath(__file__)), ""))
KOPF = '''# -*- coding: utf-8 -*-
# Prüfregeln für %s – automatisch übernommen aus „Mathias Akku-Werkzeug“ (%s).
# Check rules for %s – taken over automatically from "Mathias Akku-Werkzeug" (%s).
# Lizenz / licence: GPL-2.0-or-later (wie das Programm / like the program).
# Nicht von Hand ändern – bei Formatänderungen aus dem Programm neu erzeugen.
# Do not edit by hand – regenerate from the program when the format changes.
import re

'''
def teile(datei, namen):
   """Holt die genannten Zuweisungen/Funktionen wörtlich aus einer App-Datei, in der Reihenfolge der Liste.
      Copies the named assignments/functions verbatim out of an app file, in the order of the list."""
   src = open(APP + datei, encoding="utf-8").read()
   baum = ast.parse(src)
   aus = []
   for n in baum.body:
      nm = None
      if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
         nm = n.targets[0].id
      elif isinstance(n, ast.FunctionDef):
         nm = n.name
      if nm in namen:
         aus.append((namen.index(nm), ast.get_source_segment(src, n)))
   aus.sort()
   # DE: Fehlt ein Name, ist die App-Quelle umgebaut worden – dann lieber abbrechen als halbe Regeln schreiben.
   # EN: if a name is missing the app source was restructured – abort rather than write half the rules.
   assert len(aus) == len(namen), (datei, [a for a in namen])
   t = "\n\n\n".join(a for _, a in aus) + "\n"
   # DE: Konstanten der App (AKKU_TYP_…, PROG_…) gibt es im Archiv nicht – als Zeichenketten einsetzen.
   # EN: the app's constants (AKKU_TYP_…, PROG_…) do not exist in the archive – insert them as strings.
   return re.sub(r"\b(AKKU_TYP_[A-Z0-9_]+|PROG_[A-Z0-9_]+)\b", lambda m: '"%s"' % m.group(1), t)
# DE: Regeln für Ladetreiber-Dateien. / EN: rules for charger driver files.
t = KOPF % ("Ladetreiber", "treiberdatei.py", "charger drivers", "treiberdatei.py") + teile("treiberdatei.py",
   ["FORMAT", "FORMATVERSION", "PROTOKOLLE", "AKKUTYP_APP", "PROGRAMM_APP", "PRUEFARTEN", "FAEHIGKEITEN", "FELDARTEN", "GEGENPRUEFT", "STROMMODI",
    "zusammenfuehren", "pruefen"])
open(ZIEL + "regeln_treiber.py", "w", encoding="utf-8").write(t)
# DE: Regeln für Akkuvorlagen. / EN: rules for battery templates.
t = KOPF % ("Akkuvorlagen", "akkukatalog.py", "battery templates", "akkukatalog.py") + teile("akkukatalog.py",
   ["FORMAT", "FORMATVERSION", "TYP_SCHLUESSEL", "U_ZELLE", "U_LADESCHLUSS", "SICHERHEIT", "TECHNIK_TYP", "EINSATZ", "PFLICHT", "FELDER", "_zahl",
    "pruefen_vorlage", "kapazitaet_mah"])
open(ZIEL + "regeln_vorlagen.py", "w", encoding="utf-8").write(t)
