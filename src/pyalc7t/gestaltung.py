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
   """Gemeinsames CSS (Kopfleiste, Navigation, Gruppen, Knöpfe, Kacheln, Tabellen, Zustände) für alle Seiten.
   shared CSS (header, navigation, groups, buttons, tiles, tables, states) for all pages.

   Mac-App 0.9.3 (Gestaltungs-Durchgang, „wie im Programm“): Gruppen als Rahmen mit Titel wie die QGroupBox des
   Programms (.karte, erster h2 = Titel auf der Rahmenlinie), Kanalkacheln wie die Desktop-Kachel (3-px-Rand und
   Kopfband in der Zustandsfarbe), EINE Knopf-Familie (button = normal, .primaer, .gefahr; Größen .gross/.riesig),
   gleichmäßige Raster (.rechte, .raster), Schalter (input.schalter), Rechte-Matrix (table.matrix) – alle Werte aus
   gestaltung.toml, Hell und Dunkel nach System.
   0.9.3 (design pass, "like the program"): groups as titled frames like the program's QGroupBox, channel tiles like
   the desktop tile, ONE button family (button = normal, .primaer, .gefahr; sizes .gross/.riesig), even grids,
   switches, rights matrix – all values from gestaltung.toml, light and dark following the system."""
   f, m = werte()["farbe"], werte()["mass"]
   z = werte()["zustand"]
   g = werte()["gesundheit"]
   fa = werte()["faellig"]
   r = werte().get("rahmen", {})
   zeilen = [
      ":root{--primaer:%s;--primaer-text:%s;--akzent:%s;--hg:%s;--karte:%s;--text:%s;--leise:%s;--rand:%s;"
      "--gut:%s;--warnung:%s;--fehler:%s;--abstand:%dpx;--abstand-k:%dpx;--abstand-g:%dpx;--ecke:%dpx;--knopf:%dpx;"
      "--zeile:%dpx;--k-u:%s;--k-i:%s;--k-t:%s;--k-z:%s}"
      % (f["primaer"], f["primaer_text"], f["akzent"], f["hintergrund"], f["karte"], f["text"], f["text_leise"],
         f["rand"], f["gut"], f["warnung"], f["fehler"], m["abstand"], m["abstand_klein"], m["abstand_gross"],
         m["ecke"], m["knopf_hoehe"], m["zeile_hoehe"],
         f["kurve_spannung"], f["kurve_strom"], f["kurve_temperatur"], f["kurve_zusatz"]),
      ":root{--gruppe:%s;--gruppe-rand:%s;--gruppe-titel:%s;--knopf-rand:%s;--abw:%s;--kachel-rand:%dpx;"
      "--kachel-ecke:%dpx;--band-ecke:%dpx;--kachel-breite:%dpx;--seite:%dpx;--knopf-breite:%dpx}"
      % (r.get("gruppe", "#eceef1"), r.get("gruppe_rand", "#d3d7dc"), r.get("gruppe_titel", "#33383e"),
         r.get("knopf_rand", "#c3c8ce"), r.get("abweichung", "#fff1c2"), r.get("kachel_rand", 3),
         r.get("kachel_ecke", 10), r.get("band_ecke", 6), r.get("kachel_breite", 300), r.get("seite_breite", 1000),
         r.get("knopf_breite", 128)),
      "@media (prefers-color-scheme: dark){:root{--hg:%s;--karte:%s;--text:%s;--leise:%s;--rand:%s;--gruppe:%s;"
      "--gruppe-rand:%s;--gruppe-titel:%s;--knopf-rand:%s;--abw:%s}}"
      % (f["hintergrund_dunkel"], f["karte_dunkel"], f["text_dunkel"], f["text_leise_dunkel"], f["rand_dunkel"],
         r.get("gruppe_dunkel", "#26292d"), r.get("gruppe_rand_dunkel", "#44484e"),
         r.get("gruppe_titel_dunkel", "#d2d5d9"), r.get("knopf_rand_dunkel", "#55595f"),
         r.get("abweichung_dunkel", "#4a3f17")),
      "*,*::before,*::after{box-sizing:border-box}",
      "body{font-family:-apple-system,\"Segoe UI\",Helvetica,Arial,sans-serif;margin:0;background:var(--hg);"
      "color:var(--text);font-size:%dpx;line-height:1.4}" % m["schrift"],
      # Kopfleiste und Menü / header and menu
      "header.kopf{background:var(--primaer);color:var(--primaer-text);padding:8px 16px;display:flex;flex-wrap:wrap;"
      "gap:6px 16px;justify-content:space-between;align-items:center}",
      "header.kopf h1{font-size:%dpx;margin:0;display:flex;align-items:center;gap:8px;flex-wrap:wrap}"
      % m["schrift_gross"],
      "header.kopf h1 img{width:28px;height:28px}",
      "nav.haupt{display:flex;flex-wrap:wrap;gap:4px}",
      "nav.haupt a,header.kopf button{color:var(--primaer-text);background:transparent;border:1px solid #fff6;"
      "border-radius:var(--ecke);text-decoration:none;padding:6px 10px;min-height:var(--knopf);min-width:0;"
      "box-shadow:none;display:inline-flex;align-items:center;font-size:%dpx}" % m["schrift"],
      "nav.haupt a.aktiv{background:#fff3;border-color:#fff}",
      "nav.haupt a:hover,header.kopf button:hover{background:#ffffff1f}",
      # Seiteninhalt / page content
      "main{max-width:var(--seite);margin:0 auto;padding:4px var(--abstand-g) 32px}",
      "h3{font-size:%dpx;margin:18px 0 6px}" % m["schrift"],
      # Gruppe = Rahmen mit Titel wie QGroupBox / group = titled frame like QGroupBox
      # Mac-App 0.9.3: Titel im Mac-Stil ÜBER dem Kasten (nicht auf der Rahmenlinie wie Windows/Fusion); der Titel
      # steht 7 px über dem Rahmen, der Inhalt beginnt wie gewohnt nach dem Innenabstand.
      # 0.9.3: title in Mac style ABOVE the box (not on the frame line like Windows/Fusion); the title sits 7 px above
      # the frame, the content starts after the padding as usual.
      ".karte{background:var(--gruppe);border:1px solid var(--gruppe-rand);border-radius:var(--ecke);"
      "padding:14px 16px;margin:40px 0 var(--abstand-g)}",
      ".karte>h2:first-child{display:block;max-width:100%;margin:-46px 0 22px -12px;"
      "padding:0;font-size:16px;font-weight:600;line-height:24px;color:var(--gruppe-titel);background:none}",
      ".karte>h2:first-child .hilfe{width:22px;height:22px;min-width:22px;line-height:22px;font-size:14px}",
      ".karte>:last-child{margin-bottom:0}",
      "details.karte>summary{font-weight:600;color:var(--gruppe-titel);cursor:pointer;min-height:32px;line-height:32px}",
      ".karte .karte{background:var(--karte)}",
      ".karte .karte>h2:first-child{background:none}",
      ".klein{color:var(--leise);font-size:%dpx}" % m["schrift_klein"],
      ".wert{font-size:%dpx;font-variant-numeric:tabular-nums}" % m["schrift_wert"],
      ".hinweis{background:var(--karte);border:1px solid var(--gruppe-rand);border-left:4px solid var(--primaer);"
      "border-radius:var(--ecke);padding:10px 14px}",
      ".sr{position:absolute!important;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}",
      # EINE Knopf-Familie / ONE button family
      "button,select,input,textarea{font-family:inherit;font-size:%dpx}" % m["schrift"],
      "button{min-height:var(--knopf);min-width:var(--knopf);border-radius:var(--ecke);padding:6px 16px;"
      "border:1px solid var(--knopf-rand);background:var(--karte);color:var(--text);cursor:pointer;line-height:1.2;"
      "box-shadow:0 1px 1px #0000000d;display:inline-flex;align-items:center;justify-content:center;gap:6px;"
      "vertical-align:middle;text-align:center}",
      "button:hover:not(:disabled){border-color:var(--primaer)}",
      "button.primaer{background:var(--primaer);border-color:var(--primaer);color:var(--primaer-text)}",
      "button.gefahr{background:var(--fehler);border-color:var(--fehler);color:#fff}",
      "button.primaer:hover:not(:disabled),button.gefahr:hover:not(:disabled){filter:brightness(1.1)}",
      "button:disabled{opacity:.5;cursor:default}",
      "button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--primaer);"
      "outline-offset:2px}",
      "button.gross{font-size:%dpx;min-height:64px;padding:10px 24px;font-weight:600}" % (m["schrift_gross"] + 3),
      "button.riesig{font-size:%dpx;min-height:72px;padding:10px 26px;font-weight:600}" % (m["schrift_wert"] + 2),
      ".knoepfe,.zeile{display:flex;flex-wrap:wrap;gap:var(--abstand);align-items:center}",
      ".knoepfe .rechts{margin-left:auto}",
      # Eingaben / inputs
      "select,input[type=text],input[type=search],input[type=number],input[type=password],input:not([type]),"
      "input[list],textarea{min-height:var(--knopf);padding:6px 10px;border:1px solid var(--knopf-rand);"
      "border-radius:var(--ecke);background:var(--karte);color:var(--text)}",
      "input[type=checkbox],input[type=radio]{width:22px;height:22px;margin:0;accent-color:var(--primaer);"
      "vertical-align:middle;flex:none}",
      "label{display:block;margin:12px 0 4px}",
      "label:has(>input[type=checkbox]),label:has(>input[type=radio]){display:flex;align-items:center;gap:8px;"
      "min-height:32px;margin:6px 0}",
      ".zeile label{margin:0}",
      # Formular wie QFormLayout: Beschriftung links, Feld rechts; schmal untereinander
      # form like QFormLayout: label left, field right; narrow stacked
      ".formular{display:grid;grid-template-columns:minmax(160px,36%) 1fr;gap:8px 16px;align-items:center;"
      "margin:8px 0}.formular>label{margin:0}.formular>input,.formular>select{width:100%}",
      "@media (max-width:600px){.formular{grid-template-columns:1fr;gap:4px}.formular>label{margin-top:8px}}",
      # Schalter (z. B. „aktiv“) / switch (e.g. "active")
      "input[type=checkbox].schalter{appearance:none;-webkit-appearance:none;width:44px;height:26px;border-radius:13px;"
      "background:var(--knopf-rand);position:relative;cursor:pointer;transition:background .15s}",
      "input[type=checkbox].schalter::before{content:\"\";position:absolute;top:3px;left:3px;width:20px;height:20px;"
      "border-radius:50%;background:#fff;box-shadow:0 1px 2px #0004;transition:left .15s}",
      "input[type=checkbox].schalter:checked{background:var(--gut)}",
      "input[type=checkbox].schalter:checked::before{left:21px}",
      # gleichmäßige Raster / even grids
      ".rechte{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:0 var(--abstand-g)}",
      ".raster{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(var(--kachel-breite),100%),1fr));"
      "gap:var(--abstand-g)}",
      "dl.felder{display:grid;grid-template-columns:max-content 1fr;gap:4px 14px;margin:0}"
      "dl.felder dt{color:var(--leise)}dl.felder dd{margin:0}",
      ".marke{display:inline-block;font-size:12px;border:1px solid var(--gruppe-rand);border-radius:8px;"
      "padding:0 6px;margin-left:4px;color:var(--leise);background:var(--karte)}",
      # Tabellen (weiß in der Gruppe, wie im Programm) / tables (white inside the group, as in the program)
      "table{border-collapse:separate;border-spacing:0;width:100%}",
      "th,td{padding:8px;text-align:left;vertical-align:middle;border-bottom:1px solid var(--rand)}",
      "th{font-size:13px;font-weight:600;color:var(--leise)}",
      "tr:last-child>td{border-bottom:0}",
      ".karte table{background:var(--karte);border:1px solid var(--gruppe-rand);border-radius:6px}",
      ".karte table th{background:color-mix(in srgb,var(--gruppe) 55%,var(--karte))}",
      ".karte table tr:first-child>th:first-child{border-top-left-radius:6px}"
      ".karte table tr:first-child>th:last-child{border-top-right-radius:6px}",
      "td.knopf,th.knopf{text-align:right;white-space:nowrap}",
      ".tabwrap{overflow-x:auto;max-width:100%}",
      ".karte p:empty{margin:0}",
      "@media (max-width:600px){th,td{padding:6px 5px}main{padding:4px 10px 24px}.karte{padding:12px}"
      ".karte>h2:first-child{margin:-44px 0 20px -8px}}",
      # Zustands-Etikett / state badge
      ".st{display:inline-block;padding:1px 8px;border-radius:9px;font-size:%dpx;font-weight:600;white-space:nowrap}"
      % m["schrift_klein"],
      # Kanalkachel wie im Programm / channel tile as in the program
      ".kachel{background:var(--karte);border:var(--kachel-rand) solid var(--zf,var(--gruppe-rand));"
      "border-radius:var(--kachel-ecke);padding:8px 10px 10px;display:flex;flex-direction:column;gap:4px;min-width:0}",
      ".kachel .band{background:var(--zf,var(--gruppe));color:var(--zt,var(--text));border-radius:var(--band-ecke);"
      "padding:6px 10px;display:flex;justify-content:space-between;align-items:center;gap:8px;font-weight:700}",
      ".kachel .band .titel{font-size:%dpx;overflow-wrap:anywhere}.kachel .band .zst{font-size:%dpx;white-space:nowrap}"
      % (m["schrift_gross"] - 1, m["schrift_klein"] + 1),
      ".kachel .band a{color:inherit}",
      ".kachel .knoepfe{margin-top:auto;padding-top:6px}",
   ]
   for k in sorted(z):
      zeilen.append(".%s{background:%s;color:%s}" % (k, z[k]["farbe"], z[k]["text"]))
      zeilen.append(".z%s{--zf:%s;--zt:%s}" % (k, z[k]["farbe"], z[k]["text"]))
   for k in ("g0", "g1", "g2", "g3"):
      zeilen.append(".%s{color:%s}" % (k, g[k]))
   zeilen.append(".gx{color:%s}" % g["grau"])
   zeilen.append(".ueberfaellig,.faellig{color:%s}.bald{color:%s}" % (fa["faellig"], fa["bald"]))
   zeilen.append("table.liste{border-collapse:separate;width:100%}table.liste th,table.liste td{text-align:left;"
                 "padding:6px 8px;border-bottom:1px solid var(--rand)}table.liste th{cursor:pointer;white-space:nowrap}"
                 "table.liste tr:hover td{background:#0000000a}")
   # Rechte-Matrix (Benutzer verwalten) / rights matrix (manage users)
   zeilen.append(
      "table.matrix th.recht,table.matrix td.recht{text-align:center;padding:6px 4px}"
      "table.matrix td.recht label{display:inline-flex;margin:0;min-height:0;justify-content:center;align-items:center;"
      "gap:2px;padding:4px 6px;border-radius:6px;border:1px solid transparent}"
      "table.matrix td.recht.abw label{background:var(--abw);border-color:var(--warnung)}"
      "table.matrix .abwz{font-weight:700;font-size:13px;min-width:1ch}"
      "table.matrix tbody.ben>tr:first-child>td{border-bottom:0;padding-bottom:2px}"
      "table.matrix tbody.ben+tbody.ben>tr:first-child>td{border-top:1px solid var(--gruppe-rand)}"
      "table.matrix tr.aktionen>td{padding-top:2px}"
      "table.matrix .aktionen button{width:var(--knopf-breite);min-height:36px;padding:4px 8px;font-size:14px}"
      "table.matrix .rolle select{max-width:150px}"
      ".abwlegende{display:inline-block;padding:0 6px;border-radius:6px;background:var(--abw);"
      "border:1px solid var(--warnung)}")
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
