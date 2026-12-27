# -*- coding: utf-8 -*-
# Mac-App 0.8.10 (0.9 Teil 2): gemeinsame Gestaltungswerte aus gestaltung.toml – Farben je Zustand, Symbole, Abstände,
# Schriftgrößen. Daraus: Qt-Stylesheet-Teile (Desktop), CSS (Webseite, /stil.css), Android colors.xml/dimens.xml
# (beim Bau über werkzeuge/gemeinsam_erzeugen.py). Ohne Qt.
# Mac app 0.8.10 (0.9 part 2): shared design values from gestaltung.toml – colours per state, symbols, spacing, type
# sizes. From them: Qt stylesheet parts (desktop), CSS (web page, /stil.css), Android colors.xml/dimens.xml (at build
# time via werkzeuge/gemeinsam_erzeugen.py). No Qt.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import os

PFAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gestaltung.toml")
_G = None


def werte():
   """Alle Gestaltungswerte als dict. / all design values as dict."""
   global _G
   if _G is None:
      from .texte import _toml
      _G = _toml(PFAD)
   return _G


def farbe(name):
   return werte()["farbe"][name]


def zustand(code):
   """dict(farbe, text, symbol, art) für Statuscode 0–6. / state values for status code 0–6."""
   try:
      return dict(werte()["zustand"]["s%d" % int(code)])
   except (KeyError, ValueError, TypeError):
      return dict(werte()["zustand"]["s0"])


def kachel_farben():
   """{art: (hintergrund, rand)} für die Desktop-Kacheln. / {kind: (background, border)} for desktop tiles."""
   return {k: tuple(v) for k, v in werte()["kachel"].items()}


def gesundheit_farbe(stufe, keine_daten=False):
   g = werte()["gesundheit"]
   return g["grau"] if keine_daten else g.get("g%d" % int(stufe or 0), g["grau"])


def mass(name):
   return werte()["mass"][name]


# ----------------------------------------------------------------------------------------------- Webseite / web page
def css():
   """Gemeinsames CSS (Kopfleiste, Navigation, Karten, Zustände, Listen) für alle Seiten.
   shared CSS (header, navigation, cards, states, lists) for all pages."""
   f, m = werte()["farbe"], werte()["mass"]
   z = werte()["zustand"]
   g = werte()["gesundheit"]
   fa = werte()["faellig"]
   zeilen = [
      ":root{--primaer:%s;--primaer-text:%s;--akzent:%s;--hg:%s;--karte:%s;--text:%s;--leise:%s;--rand:%s;"
      "--gut:%s;--warnung:%s;--fehler:%s;--abstand:%dpx;--ecke:%dpx;--knopf:%dpx;--k-u:%s;--k-i:%s;--k-t:%s;--k-z:%s}"
      % (f["primaer"], f["primaer_text"], f["akzent"], f["hintergrund"], f["karte"], f["text"], f["text_leise"],
         f["rand"], f["gut"], f["warnung"], f["fehler"], m["abstand"], m["ecke"], m["knopf_hoehe"],
         f["kurve_spannung"], f["kurve_strom"], f["kurve_temperatur"], f["kurve_zusatz"]),
      "@media (prefers-color-scheme: dark){:root{--hg:%s;--karte:%s;--text:%s;--leise:%s;--rand:%s}}"
      % (f["hintergrund_dunkel"], f["karte_dunkel"], f["text_dunkel"], f["text_leise_dunkel"], f["rand_dunkel"]),
      "body{font-family:-apple-system,\"Segoe UI\",Helvetica,Arial,sans-serif;margin:0;background:var(--hg);"
      "color:var(--text);font-size:%dpx}" % m["schrift"],
      "header.kopf{background:var(--primaer);color:var(--primaer-text);padding:8px 16px;display:flex;flex-wrap:wrap;"
      "gap:6px;justify-content:space-between;align-items:center}",
      "header.kopf h1{font-size:%dpx;margin:0;display:flex;align-items:center;gap:8px}" % m["schrift_gross"],
      "header.kopf h1 img{width:28px;height:28px}",
      "nav.haupt{display:flex;flex-wrap:wrap;gap:4px}",
      "nav.haupt a,header.kopf button{color:var(--primaer-text);background:transparent;border:1px solid #fff6;"
      "border-radius:var(--ecke);text-decoration:none;padding:10px;min-height:var(--knopf);box-sizing:border-box;"
      "display:inline-flex;align-items:center;font-size:%dpx}" % m["schrift"],
      "nav.haupt a.aktiv{background:#fff3;border-color:#fff}",
      ".karte{background:var(--karte);border-radius:var(--ecke);box-shadow:0 1px 3px #0002;padding:10px 12px}",
      ".klein{color:var(--leise);font-size:%dpx}" % m["schrift_klein"],
      ".wert{font-size:%dpx;font-variant-numeric:tabular-nums}" % m["schrift_wert"],
      "button,select,input{font-size:%dpx}" % m["schrift"],
      "button{min-height:var(--knopf);min-width:var(--knopf);border-radius:var(--ecke);padding:4px 14px}",
      "select,input[type=text],input[type=search],input[type=number],input[type=password]{min-height:var(--knopf);"
      "box-sizing:border-box;padding:4px 8px}",
      ".st{display:inline-block;padding:1px 8px;border-radius:9px;font-size:%dpx}" % m["schrift_klein"],
   ]
   for k in sorted(z):
      zeilen.append(".%s{background:%s;color:%s}" % (k, z[k]["farbe"], z[k]["text"]))
   for k in ("g0", "g1", "g2", "g3"):
      zeilen.append(".%s{color:%s}" % (k, g[k]))
   zeilen.append(".gx{color:%s}" % g["grau"])
   zeilen.append(".ueberfaellig,.faellig{color:%s}.bald{color:%s}" % (fa["faellig"], fa["bald"]))
   zeilen.append("table.liste{border-collapse:collapse;width:100%}table.liste th,table.liste td{text-align:left;"
                 "padding:6px;border-bottom:1px solid var(--rand)}table.liste th{cursor:pointer;white-space:nowrap}"
                 "table.liste tr:hover td{background:#0001}")
   return "\n".join(zeilen) + "\n"


# ----------------------------------------------------------------------------------------------- Desktop (Qt)
def qss_zustand(code):
   """Qt-Stylesheet für ein Zustandsetikett (Hintergrund + Textfarbe). / Qt stylesheet for a state badge."""
   z = zustand(code)
   return "background:%s; color:%s; border-radius:8px; padding:1px 8px;" % (z["farbe"], z["text"])


# ----------------------------------------------------------------------------------------------- Android
def _xml_kopf():
   """XML-Kopf mit Hinweis, daß die Datei erzeugt ist. / XML header noting that the file is generated."""
   return ('<?xml version="1.0" encoding="utf-8"?>\n'
           "<!-- Erzeugt aus src/pyalc7t/gestaltung.toml durch werkzeuge/gemeinsam_erzeugen.py – nicht von Hand "
           "ändern. -->\n<!-- Generated from src/pyalc7t/gestaltung.toml by werkzeuge/gemeinsam_erzeugen.py – do not "
           "edit by hand. -->\n<resources>\n")


def android_colors_xml():
   """Farben, Zustands-, Gesundheits- und Fälligkeitsfarben als Android-colors.xml.
      Colours, state, health and due colours as Android colors.xml."""
   w = werte()
   z = ["   <color name=\"%s\">%s</color>\n" % (k, v) for k, v in sorted(w["farbe"].items())]
   for k in sorted(w["zustand"]):
      z.append("   <color name=\"zustand_%s\">%s</color>\n" % (k, w["zustand"][k]["farbe"]))
      z.append("   <color name=\"zustand_%s_text\">%s</color>\n" % (k, w["zustand"][k]["text"]))
   for k, v in sorted(w["gesundheit"].items()):
      if not k.startswith("symbol"):
         z.append("   <color name=\"gesundheit_%s\">%s</color>\n" % (k, v))
   for k, v in sorted(w["faellig"].items()):
      z.append("   <color name=\"faellig_%s\">%s</color>\n" % (k, v))
   return _xml_kopf() + "".join(z) + "</resources>\n"


def android_dimens_xml():
   """Maße als Android-dimens.xml (Schrift in sp, sonst dp). / sizes as Android dimens.xml (fonts in sp, else dp)."""
   m = werte()["mass"]
   z = []
   for k, v in sorted(m.items()):
      einheit = "sp" if k.startswith("schrift") else "dp"
      z.append("   <dimen name=\"%s\">%d%s</dimen>\n" % (k, int(v), einheit))
   return _xml_kopf() + "".join(z) + "</resources>\n"


def android_symbole():
   """Symbole je Zustand/Gesundheit für die App (in texte.json). / symbols per state/health for the app."""
   w = werte()
   d = {"s%d" % i: w["zustand"]["s%d" % i]["symbol"] for i in range(7)}
   d.update({k[7:]: v for k, v in w["gesundheit"].items() if k.startswith("symbol_")})
   return d


def json_fuer_app():
   """Gestaltungswerte für die App (Farben als Zeichenketten). / design values for the app."""
   w = werte()
   return {"farbe": dict(w["farbe"]), "zustand": {k: dict(v) for k, v in w["zustand"].items()},
           "gesundheit": dict(w["gesundheit"]), "faellig": dict(w["faellig"]), "mass": dict(w["mass"])}
