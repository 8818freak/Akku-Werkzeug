# -*- coding: utf-8 -*-
# Mac-App 0.4.1: fällige Erinnerungen als JSON für /api/v1/erinnerungen – Vorbereitung für Handy-Mitteilungen
# (spätere Android-App): Lagerladung, Pflege, Formierung, Kapazitätstest, Selbstentladungsprüfung, Alterung
# (Ausmusterungs-Vorschlag). „Fertig“ steht wie bisher im Status (statuscode 5). Ohne Qt, nur lesend.
# Mac app 0.4.1: due reminders as JSON for /api/v1/erinnerungen – preparation for phone notifications. No Qt, read-only.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
from . import texte as T
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime


def _iso(d):
   """datetime → „JJJJ-MM-TTTHH:MM“, sonst der Wert selbst (leer → None). / datetime → ISO text, else the value."""
   if isinstance(d, datetime.datetime):
      return d.strftime("%Y-%m-%dT%H:%M")
   return d or None


def erinnerungen(jetzt=None, mit_bald=True, sprache="de"):
   """{"stand", "eintraege": [{art, nummer, bezeichnung, faellig, zustand ('faellig'|'bald'|'laeuft'), text}]}.
   Jeder Eintrag hat eine stabile id (art:nummer), damit eine App Mitteilungen nicht doppelt zeigt.
   Mac-App 0.9.0: art_name, text und grund in der Sprache des Aufrufers (sprache="de"|"en").
   each entry has a stable id (kind:number) so an app does not notify twice. Texts in the caller's language."""
   tr = lambda x: T.uebersetzen(x, sprache) if x else ""      # noqa: E731
   jetzt = jetzt or datetime.datetime.now()
   aus = []
   try:
      from . import erinnerung as ERI
      for f in ERI.faellige(jetzt):
         if f["art"] == "bald" and not mit_bald:
            continue
         aus.append(dict(id="%s:%s" % (f["aufgabe"], f["nummer"]), art=f["aufgabe"], art_name=tr(f["aufgabe_name"]),
                         nummer=f["nummer"], bezeichnung=f.get("bezeichnung") or "", faellig=_iso(f.get("faellig")),
                         zustand=f["art"], text=tr(f.get("text")), grund=tr(f.get("grund"))))
   except Exception as e:
      aus.append(dict(id="fehler:aufgaben", art="fehler", text=T.t("erinnerung.api_fehler", sprache, fehler=e)))
   try:
      from .akkudb import db
      with db() as c:
         rows = c.execute("""SELECT p.nummer, p.phase, p.faellig_am, a.bezeichnung FROM lsd_pruefung p
                             LEFT JOIN akkus a ON a.nummer=p.nummer WHERE p.aktiv=1""").fetchall()
      for r in rows:
         messen = r["phase"] == "messen"
         aus.append(dict(id="selbstentladung:%s" % r["nummer"], art="selbstentladung",
                         art_name=T.t("erinnerung.api_selbstentladung", sprache),
                         nummer=r["nummer"], bezeichnung=r["bezeichnung"] or "", faellig=r["faellig_am"] or None,
                         zustand="faellig" if messen else "laeuft",
                         text=T.t("erinnerung.api_wartezeit_vorbei" if messen else "erinnerung.api_wartezeit_laeuft", sprache)))
   except Exception:
      _plog.exception("erinnerungen: Selbstentladungsprüfungen fehlen still in der Schnittstelle")
   try:
      from . import lebenslauf as LL
      for nr, bez, grund in LL.alle_vorschlaege(jetzt):
         aus.append(dict(id="alterung:%s" % nr, art="alterung", art_name=T.t("erinnerung.api_alterung", sprache), nummer=nr, bezeichnung=bez,
                         faellig=None, zustand="faellig", text=T.t("erinnerung.api_ausmustern", sprache), grund=str(tr(grund))))
   except Exception:
      _plog.exception("erinnerungen: Alterungsvorschläge fehlen still")
   return {"stand": _iso(jetzt), "eintraege": aus}
