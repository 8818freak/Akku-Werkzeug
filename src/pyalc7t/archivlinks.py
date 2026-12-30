# -*- coding: utf-8 -*-
"""
archivlinks.py – Mac-App 0.9.2: Archivkopien (Internet Archive, Wayback Machine) zu Quellen-Links.
archivlinks.py – Mac app 0.9.2: archived copies (Internet Archive, Wayback Machine) of source links.

Lizenz / licence: GPL v2 oder später / GPL v2 or later.

DE: Die Zuordnung Original-URL → Wayback-Adresse steht in akkuvorlagen/archivlinks.toml (beim Bau erzeugt von
    werkzeuge/linkliste_erzeugen.py, im Paket mitgeliefert). Das Programm fragt dafür NIE das Netz ab. Angezeigt
    wird immer das Original, daneben „Archivkopie“, falls eine Zuordnung besteht. Bei Dateien (PDF, ZIP …) ist die
    Archivadresse die id_-Form https://web.archive.org/web/<Zeitstempel>id_/<URL> (Originalbytes ohne Rahmen).
EN: The mapping original URL → Wayback address is in akkuvorlagen/archivlinks.toml (generated at build time,
    shipped in the package). The program NEVER accesses the network for it. The original is always shown, next to
    it "archived copy" if a mapping exists. For files the archive address is the id_ form (original bytes).
"""
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import html
import os
import tomllib

DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "akkuvorlagen", "archivlinks.toml")
WAYBACK = "https://web.archive.org/web/"
_CACHE = {}


def zuordnung(pfad=None, neu_laden=False):
   """{Original-URL: Archivadresse} aus der Zuordnungsdatei (fehlt sie oder ist sie kaputt: leer).
   {original URL: archive address} from the mapping file (missing or broken: empty)."""
   pfad = pfad or DATEI
   if pfad in _CACHE and not neu_laden:
      return _CACHE[pfad]
   d = {}
   try:
      with open(pfad, "rb") as fh:
         roh = tomllib.load(fh)
      d = {str(k): str(v) for k, v in (roh.get("links") or {}).items()
           if str(v).startswith(WAYBACK) and str(k).startswith(("http://", "https://"))}
   except (OSError, ValueError):
      d = {}
   _CACHE[pfad] = d
   return d


def archiv(url, pfad=None):
   """Archivadresse zu einer Quellen-URL oder "" (keine Zuordnung, kein Link, schon eine Archivadresse).
   archive address for a source URL or "" (no mapping, not a link, already an archive address)."""
   u = str(url or "").strip()
   if not u.startswith(("http://", "https://")) or u.startswith(WAYBACK):
      return ""
   return zuordnung(pfad).get(u, "")


# Mac-App 0.9.2: Zugang unklar – Kopien, bei denen nicht belegt ist, daß der Rechteinhaber sie frei angeboten hat,
# werden nirgends anklickbar gezeigt, nur als Angabe (gleiche Regel wie „bewußt nicht verlinkt“ in der Linkliste).
# 0.9.2: access unclear – copies not shown to be freely offered by the rights holder are never clickable, only text.
ZUGANG_UNKLAR = ("archive.org/download/manualsonline-id-",)


def zugang_unklar(url):
   """True, wenn die Adresse bewußt nicht verlinkt wird. / True if the address is deliberately not linked."""
   u = str(url or "")
   return any(k in u for k in ZUGANG_UNKLAR)


def api_felder(url, sprache=None):
   """Ergänzende API-Felder {quelle_url, quelle_archiv} zu einer Quellenangabe (nur echte Links, sonst leer). Bei
   unklarem Zugang statt des Links quelle_text (Adresse als Text) und quelle_hinweis.
   supplementary API fields {quelle_url, quelle_archiv} for a source (real links only, else empty); for unclear
   access quelle_text (address as text) and quelle_hinweis instead of the link."""
   u = str(url or "").strip()
   if not u.startswith(("http://", "https://")):
      return dict(quelle_url="", quelle_archiv="")
   if zugang_unklar(u):
      return dict(quelle_url="", quelle_archiv="", quelle_text=u, quelle_hinweis=_nicht_verlinkt(sprache))
   return dict(quelle_url=u, quelle_archiv=archiv(u))


def _nicht_verlinkt(sprache=None):
   """Text „bewußt nicht verlinkt“ aus dem Katalog. / text "deliberately not linked" from the catalogue."""
   try:
      from . import texte as T
      return T.t("unterlagen.nicht_verlinkt", sprache)
   except Exception:
      _plog.debug("_nicht_verlinkt: Textkatalog, fester Ersatztext", exc_info=True)
      return T.t("unterlagen.nicht_verlinkt", "de")


def link_html(url, text=None, sprache=None):
   """HTML für eine Quelle: Link mit Archivkopie, bei unklarem Zugang nur Text mit Hinweis, sonst Text.
   HTML for a source: link plus archived copy; for unclear access text with a note only; otherwise text."""
   u = str(url or "").strip()
   e = html.escape
   if not u.startswith(("http://", "https://")):
      return e(text or u)
   if zugang_unklar(u):
      return "%s <i>(%s)</i>" % (e(text or u), e(_nicht_verlinkt(sprache)))
   return "<a href='%s'>%s</a>%s" % (e(u, quote=True), e(text or u), html_zusatz(u, sprache))


def zeitstempel(archivadresse):
   """Zeitstempel (JJJJMMTThhmmss) aus einer Wayback-Adresse oder "". / timestamp from a Wayback address or ""."""
   a = str(archivadresse or "")
   if not a.startswith(WAYBACK):
      return ""
   z = a[len(WAYBACK):].split("/", 1)[0].removesuffix("id_")
   return z if z.isdigit() else ""


def html_zusatz(url, sprache=None, vorne=" · "):
   """HTML-Schnipsel „ · <a href=Archiv>Archivkopie</a>“ oder "" (Text aus dem Katalog, ueber.archiv).
   HTML snippet " · <a href=archive>archived copy</a>" or "" (text from the catalogue)."""
   a = archiv(url)
   if not a or zugang_unklar(url):
      return ""
   try:
      from . import texte as T
      wort = T.t("ueber.archiv", sprache)
   except Exception:
      _plog.debug("html_zusatz: Textkatalog, fester Ersatztext", exc_info=True)
      wort = T.t("ueber.archiv", "de")
   return "%s<a href='%s'>%s</a>" % (vorne, html.escape(a, quote=True), html.escape(wort))
