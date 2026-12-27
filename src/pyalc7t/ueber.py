# -*- coding: utf-8 -*-
"""
ueber.py – Mac-App 0.9.2: gemeinsamer Inhalt des Über-Fensters für Programm, Webseite und App (ohne Qt).
ueber.py – Mac app 0.9.2: shared content of the about window for program, web page and app (no Qt).

Lizenz / licence: GPL v2 oder später / GPL v2 or later.

DE: Eine Quelle für „Dank und Ursprung“ (Frank Steinberg, Joachim Siebold – mit Links), den Beta-Hinweis, die
    Bitte um Rückmeldung und den Prüfstand je Ladegerät. Texte kommen aus dem Katalog (texte/<code>/nachtrag092.toml),
    die Prüfstufe aus den Treiberdateien (getestet = true → am echten Gerät geprüft). Das Desktop-Über-Fenster, die
    Kontoseite der Webseite (GET /api/v1/ueber) und die App (Einstellungen/Konto) zeigen denselben Wortlaut.
EN: One source for "thanks and origin" (with links), the beta notice, the request for feedback and the test status
    per charger. Texts come from the catalogue, the test level from the driver files. Desktop about window, web
    account page (GET /api/v1/ueber) and app show the same wording.
"""
import html

# DE: Links zum Ursprung – ausdrücklich erwünscht („präsent nennen mit Links“).
# EN: links to the origin – explicitly wanted ("name them prominently, with links").
LINK_STEINBERG = "https://www.franksteinberg.de/fstAlt/alc7t.html"
LINK_SIEBOLD = "https://github.com/bug400/pyalc7t"
# Mac-App 0.9.2: Archivkopien (archive.org) zusätzlich, falls die Originalseiten einmal verschwinden.
# 0.9.2: archived copies (archive.org) in addition, in case the original pages disappear one day.
ARCHIV_STEINBERG = "https://web.archive.org/web/20250328031852/https://www.franksteinberg.de/fstAlt/alc7t.html"
ARCHIV_SIEBOLD = "https://web.archive.org/web/20250419223915/https://github.com/bug400/pyalc7t"


def pruefstand(sprache=None):
   """Liefert die Liste aller Gerätemodelle mit Prüfstufe und Text, in der Reihenfolge der Auswahl.
      list of all device models in selection order with their test level and text."""
   from . import texte as T
   from . import treiber
   erg = []
   for m in treiber.modelle():
      stufe = "echt" if m.getestet else "emulator"
      erg.append({"schluessel": m.schluessel, "name": m.name,
                  "hersteller": getattr(m.beschreibung, "hersteller", "") or "",
                  "stufe": stufe, "text": T.t("ueber.stufe_" + stufe, sprache)})
   return erg


def daten(sprache=None):
   """Alles für das Über-Fenster als dict (für die API und die App).
      everything for the about window as a dict (for the API and the app)."""
   from . import texte as T
   from .alccore import MAC_VERSION, APP_NAME
   return {"name": APP_NAME, "version": MAC_VERSION, "kurz": T.t("ueber.kurz", sprache),
           "beta_titel": T.t("ueber.beta_titel", sprache), "beta": T.t("ueber.beta", sprache),
           "rueckmeldung": T.t("ueber.rueckmeldung", sprache),
           "dank_titel": T.t("ueber.dank_titel", sprache), "dank": T.t("ueber.dank", sprache),
           "links": [{"text": T.t("ueber.steinberg", sprache), "url": LINK_STEINBERG, "archiv": ARCHIV_STEINBERG},
                     {"text": T.t("ueber.siebold", sprache), "url": LINK_SIEBOLD, "archiv": ARCHIV_SIEBOLD}],
           "archiv_text": T.t("ueber.archiv", sprache),
           "lizenz": T.t("ueber.lizenz", sprache),
           "pruefstand_titel": T.t("ueber.pruefstand_titel", sprache), "pruefstand": pruefstand(sprache)}


def html_text(sprache=None, zusatz=""):
   """Liefert den Über-Text als einfaches HTML für Qt und die Webseite; zusatz ist eine weitere Zeile.
      about text as simple HTML (Qt rich text and web page). zusatz: an extra line (e.g. Python/Qt version)."""
   d = daten(sprache)
   e = html.escape
   links = " · ".join("<a href='%s'>%s</a> (<a href='%s'>%s</a>)" % (e(l["url"]), e(l["text"]), e(l["archiv"]),
                                                                     e(d["archiv_text"])) for l in d["links"])
   # DE: Prüfstand kompakt: zuerst die am echten Gerät geprüften, dann die übrigen in einer Zeile.
   # EN: compact test status: first the ones checked on real hardware, then the others in one line.
   echt = [p["name"] for p in d["pruefstand"] if p["stufe"] == "echt"]
   rest = [p["name"] for p in d["pruefstand"] if p["stufe"] != "echt"]
   from . import texte as T
   zeilen = ["<h2 style='margin-bottom:0'>%s</h2>" % e(d["name"]),
             "<p style='margin-top:2px'>%s<br>%s</p>" % (e(T.t("allgemein.version", sprache, version=d["version"])),
                                                        e(d["kurz"])),
             "<p><b>%s</b><br>%s<br>%s<br>%s</p>" % (e(d["dank_titel"]), e(d["dank"]), links, e(d["lizenz"])),
             "<p><b>%s</b><br>%s</p>" % (e(d["beta_titel"]), e(d["beta"])),
             "<p><b>%s</b><br>%s: %s<br>%s: %s</p>" % (e(d["pruefstand_titel"]), e(T.t("ueber.stufe_echt", sprache)),
                                                        e(", ".join(echt)), e(T.t("ueber.stufe_emulator", sprache)),
                                                        e(", ".join(rest))),
             "<p>%s</p>" % e(d["rueckmeldung"])]
   if zusatz:
      zeilen.append("<p style='color:gray'>%s</p>" % e(zusatz))
   return "".join(zeilen)
