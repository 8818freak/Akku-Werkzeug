#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Bau-Werkzeug „Unterlagen je Gerät“ – liest den Abschnitt „Unterlagen und Artikel je Gerät“ der
# Linkliste (Doku/Linkliste_<Fassung>.md, erzeugt von linkliste_erzeugen.py) und schreibt daraus
# src/pyalc7t/akkuvorlagen/geraeteunterlagen.toml (im Paket mitgeliefert, ausgewertet in unterlagen.py).
# Ohne Netz. Nach jedem neuen Lauf von linkliste_erzeugen.py erneut aufrufen.
# Mac app 0.9.2: build tool "documents per device" – reads the section "documents and articles per device" of the
# link list and writes geraeteunterlagen.toml (shipped in the package, evaluated in unterlagen.py). No network.
# Run again after every new run of linkliste_erzeugen.py.
#
# Regeln / rules:
#   - nur Hersteller- und Händlerquellen (Art „hersteller“/„haendler“) – keine Foren, keine Fremdprojekte
#     only manufacturer and dealer sources – no forums, no third-party projects
#   - ohne Archivkopie und Original nicht erreichbar → „öffentlich nicht mehr erhältlich“ (kein Link)
#     no archived copy and original unreachable → "no longer publicly available" (no link)
#   - Zeilen mit „nicht verlinkt“ → nur als Angabe, ohne Link / rows marked "not linked" → listed without a link
#
# Aufruf / usage: venv/bin/python3 werkzeuge/unterlagen_erzeugen.py [Doku/Linkliste_0.9.2.md] [--pruefen]
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import glob
import os
import re
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.normpath(os.path.join(HIER, ".."))
ZIEL = os.path.join(WURZEL, "src", "pyalc7t", "akkuvorlagen", "geraeteunterlagen.toml")

# Abschnitt der Linkliste (Ordner der Bibliothek) → Treiberschlüssel / link list section → driver keys
ZUORDNUNG = {
   "ELV/ALC 7000 Expert": ["alc7000"],
   "ELV/ALC 3000 PC": ["alc3000"],
   "ELV/ALC 5000": ["alc5000"],
   "ELV/ALC 8000 und 8500": ["alc8000", "alc8500", "alc8500-2", "voltcraft-alc8500", "robbe-alc8500-2"],
   "ELV/ALC 8000 und 8500/ALC 8000 und 8500 Expert 1. Generation Software ChargeProfessional 2005": ["alc8000", "alc8500"],
   "ELV/ALC 8000 und 8500/ALC 8500-2 Expert Software ChargeProfessional": ["alc8500-2", "robbe-alc8500-2"],
   "ELV/ALC 8000 und 8500/Voltcraft ALC-8500 Expert": ["voltcraft-alc8500"],
   "ELV/ALM 7010": ["alm7010"],
   "ELV/ALM 9010 M": ["alm9010"],
   "ELV/PMess4Win": ["alc7000", "alm7004", "alm7006", "alm7010", "alm9010"],
   "robbe/ALC 8500-2 Expert": ["robbe-alc8500-2"],
   "SkyRC/MC3000": ["skyrc-mc3000"],
   "SkyRC/MC3000/Software und Firmware-Update": ["skyrc-mc3000"],
}
ARTEN_ERLAUBT = ("hersteller", "haendler")
_LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
_URL = re.compile(r"^https?://\S+$")


def _zellen(zeile):
   """Zellen einer Markdown-Tabellenzeile (ohne Rand). / cells of a markdown table row."""
   z = zeile.strip()
   if not z.startswith("|"):
      return None
   return [c.strip() for c in z.strip("|").split("|")]


def _link(zelle):
   """(Text, URL) eines Markdown-Links oder einer nackten URL, sonst ("", ""). / (text, URL) of a link."""
   m = _LINK.search(zelle or "")
   if m:
      return m.group(1), m.group(2)
   z = (zelle or "").strip()
   if _URL.match(z):
      return "", z
   return "", ""


def _leer(z):
   """Leere Zelle („–“)? / empty cell ("–")?"""
   return (z or "").strip() in ("", "–", "-", "—")


def _esc(s):
   """TOML-Zeichenkette maskieren. / escape a TOML string."""
   return '"%s"' % str(s).replace("\\", "\\\\").replace('"', '\\"')


def lesen(pfad):
   """Liest den Geräteteil der Linkliste. Liefert [eintrag-dict] (art = dokument | artikel).
   reads the device part of the link list; returns [entry dict]."""
   erg = []
   abschnitt = None
   tabelle = None
   im_teil = False
   with open(pfad, encoding="utf-8") as fh:
      for roh in fh:
         z = roh.rstrip("\n")
         if z.startswith("## "):
            im_teil = z.startswith("## Unterlagen und Artikel je Gerät")
            abschnitt = None
            continue
         if not im_teil:
            continue
         if z.startswith("### "):
            abschnitt, tabelle = z[4:].strip(), None
            continue
         if z.startswith("#### Artikel"):
            tabelle = "artikel_kopf"
            continue
         c = _zellen(z)
         if c is None or abschnitt not in ZUORDNUNG:
            continue
         if c and c[0] in ("Dokumentart", "Reihe"):
            tabelle = "dokument" if c[0] == "Dokumentart" else "artikel"
            continue
         if c and set(c[0]) <= set("-: "):
            continue
         treiber = ZUORDNUNG[abschnitt]
         nicht_verlinkt = "nicht verlinkt" in z
         if tabelle == "dokument" and len(c) >= 7:
            art, fassung, datei, orig, head, archiv, quelle = c[:7]
            if quelle not in ARTEN_ERLAUBT:
               continue
            titel = re.sub(r"\.(pdf|zip|htm|html|exe|rar|7z)$", "", datei, flags=re.I)
            _, au = _link(archiv)
            _, ou = _link(orig)
            nicht_oeff = not au and ("nein" in head)
            erg.append(dict(art="dokument", treiber=treiber, abschnitt=abschnitt, dokumentart=art,
                            fassung="" if _leer(fassung) else fassung.strip(), titel=titel,
                            original="" if (nicht_verlinkt or nicht_oeff) else ou,
                            archiv="" if nicht_verlinkt else au, quelle_art=quelle,
                            nicht_verlinkt=nicht_verlinkt, nicht_oeffentlich=nicht_oeff))
         elif tabelle == "artikel" and len(c) >= 9:
            reihe, teil, heft, seite, seite_a, pdf, pdf_a, heftpdf, heft2 = c[:9]
            hp_text, hp = _link(heftpdf)
            h2_text, h2 = _link(heft2)
            e = dict(art="artikel", treiber=treiber, abschnitt=abschnitt, reihe=reihe, teil=teil,
                     heft="" if _leer(heft) else heft, nicht_verlinkt=nicht_verlinkt)
            if not nicht_verlinkt:
               e.update(seite=_link(seite)[1], seite_archiv=_link(seite_a)[1], pdf=_link(pdf)[1],
                        pdf_archiv=_link(pdf_a)[1], heft_pdf=hp, heft_pdf_archiv=h2,
                        heft_pdf_name=hp_text or h2_text)
            erg.append(e)
   return erg


def toml_text(eintraege, quelle):
   """TOML-Text der Zuordnungsdatei. / TOML text of the mapping file."""
   z = ["# Mac-App 0.9.2: Unterlagen und Artikel je Gerät – erzeugt von werkzeuge/unterlagen_erzeugen.py aus",
        "# %s. Nicht von Hand pflegen. Ausgewertet in src/pyalc7t/unterlagen.py." % os.path.relpath(quelle, WURZEL),
        "# Mac app 0.9.2: documents and articles per device – generated, do not edit by hand.",
        "# Lizenz / licence: GPL v2 oder später / GPL v2 or later.",
        'format = "akku-werkzeug-geraeteunterlagen"', "formatversion = 1", ""]
   for e in eintraege:
      z.append("[[eintrag]]")
      for k, v in e.items():
         if isinstance(v, bool):
            if v:
               z.append("%s = true" % k)
         elif isinstance(v, list):
            z.append("%s = [%s]" % (k, ", ".join(_esc(x) for x in v)))
         elif v:
            z.append("%s = %s" % (k, _esc(v)))
      z.append("")
   return "\n".join(z)


def main(argv):
   """Datei schreiben oder mit --pruefen nur vergleichen. / write the file or only compare with --pruefen."""
   pruefen = "--pruefen" in argv
   argv = [a for a in argv if not a.startswith("--")]
   if argv:
      quelle = argv[0]
   else:
      kand = sorted(glob.glob(os.path.join(WURZEL, "Doku", "Linkliste_*.md")))
      if not kand:
         print("keine Linkliste gefunden / no link list found"); return 1
      quelle = kand[-1]
   e = lesen(quelle)
   text = toml_text(e, quelle)
   if pruefen:
      alt = open(ZIEL, encoding="utf-8").read() if os.path.exists(ZIEL) else ""
      print("aktuell / up to date" if alt == text else "veraltet / outdated")
      return 0 if alt == text else 1
   with open(ZIEL + ".neu", "w", encoding="utf-8") as fh:
      fh.write(text)
   os.replace(ZIEL + ".neu", ZIEL)
   print("%d Einträge (%d Dokumente, %d Artikel) → %s" % (len(e), sum(1 for x in e if x["art"] == "dokument"),
                                                         sum(1 for x in e if x["art"] == "artikel"), ZIEL))
   return 0


if __name__ == "__main__":
   sys.exit(main(sys.argv[1:]))
