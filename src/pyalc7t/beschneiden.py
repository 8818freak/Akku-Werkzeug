# -*- coding: utf-8 -*-
# Mac-App 0.8.9: Datensatz (Meßdatei .amw) beschneiden – Anfang/Ende abschneiden und Startzeit korrigieren. Das Original
# bleibt unverändert erhalten; es entsteht eine neue Datei „<Name> (beschnitten).amw“ daneben, die auf das Original
# verweist („# Original: …“). Ein Vorgang der Akku-Datenbank kann auf die beschnittene Datei umgestellt und jederzeit auf
# das Original zurückgesetzt werden. Ohne Qt (Desktop, Dienst, API). Grundlage: Doku/Funktionsvergleich_Ladeprogramme.md
# Punkt 9.
# Mac app 0.8.9: trim a data set (measurement file .amw) – cut start/end and correct the start time. The original stays
# untouched; a new file "<name> (beschnitten).amw" is written next to it that refers to the original ("# Original: …").
# A run in the battery database can be switched to the trimmed file and reset to the original at any time. No Qt.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import os
import re

# Zentrale Texte (später übersetzbar) / central texts (translatable later)
TEXTE = dict(
   zusatz="beschnitten",
   kopf_aus="# Beschnitten aus: %s (von %d s bis %d s, Startzeit %s)\n",
   kopf_original="# Original: %s\n",
   fehlt=T.KText("c_beschneiden.fehlt"),
   leer=T.KText("c_beschneiden.leer"),
   bereich=T.KText("c_beschneiden.bereich"),
   negativ=T.KText("c_beschneiden.negativ"),
   startzeit=T.KText("c_beschneiden.startzeit"),
   vorgang_fehlt=T.KText("c_beschneiden.vorgang_fehlt"),
   kein_original=T.KText("c_beschneiden.kein_original"),
   original_fehlt=T.KText("c_beschneiden.original_fehlt"),
)

_RE_KOPF_ZEIT = re.compile(r"(angelegt )(\d\d-\d\d-\d{4}) (\d\d:\d\d:\d\d)")
_RE_DATEN = re.compile(r"^(\s*)(\d+)(\s+[\d.]+\s+[\d.]+.*)$")
_RE_NOTIZ = re.compile(r"^#\s+(\d{6})(\s+.*)$")
_RE_ORIGINAL = re.compile(r"^# Original: (.+)$")
# Fußzeilen, die aus den verbleibenden Meßwerten neu berechnet werden / footer lines recomputed from the kept values
_FUSS_NEU = (T.kennung("Zuletzt geladen"), T.kennung("Zuletzt entladen"), T.kennung("Maximalspannung"),
             T.kennung("Minimalspannung"), "Delta-Peak")


class Fehler(ValueError):
   """Verständlicher Fehler beim Beschneiden. / understandable trimming error."""


def startzeit_lesen(text):
   """'JJJJ-MM-TT HH:MM[:SS]' oder 'TT.MM.JJJJ HH:MM[:SS]' → datetime; leer → None.
   parse a start time; empty → None."""
   text = (text or "").strip()
   if not text:
      return None
   for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M",
             "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M"):
      try:
         return datetime.datetime.strptime(text, f)
      except ValueError:
         pass
   raise Fehler(TEXTE["startzeit"])


def original_von(pfad):
   """Pfad des Originals, wenn pfad eine beschnittene Datei ist, sonst None. / original path of a trimmed file."""
   try:
      with open(pfad, encoding="utf-8", errors="replace") as f:
         for z in f:
            if not z.startswith("#"):
               break
            m = _RE_ORIGINAL.match(z.rstrip("\n"))
            if m:
               return m.group(1).strip()
   except OSError:
      return None
   return None


def _zielname(pfad):
   """Freier Name „<Name> (beschnitten[ n]).amw“ neben dem Original; ein vorhandener Zusatz wird nicht verdoppelt.
   free name "<name> (beschnitten[ n]).amw" next to the original; an existing suffix is not doubled."""
   stamm, endung = os.path.splitext(pfad)
   stamm = re.sub(r" \(%s( \d+)?\)$" % TEXTE["zusatz"], "", stamm)
   n = 1
   while True:
      ziel = "%s (%s%s)%s" % (stamm, TEXTE["zusatz"], "" if n == 1 else " %d" % n, endung or ".amw")
      if not os.path.exists(ziel):
         return ziel
      n += 1


def _zerlegen(zeilen):
   """Kopf, Rumpf (Meßwerte und Notizen) und Fuß einer Meßdatei. / header, body and footer of a measurement file."""
   erste = letzte = None
   for k, z in enumerate(zeilen):
      if _RE_DATEN.match(z) or _RE_NOTIZ.match(z):
         if erste is None:
            erste = k
         letzte = k
   if erste is None:
      return zeilen, [], []
   return zeilen[:erste], zeilen[erste:letzte + 1], zeilen[letzte + 1:]


def vorschau(pfad):
   """Eckdaten für den Dialog: dict(start, dauer_s, punkte, beschnitten, original). / key data for the dialog."""
   if not pfad or not os.path.isfile(pfad):
      raise Fehler(TEXTE["fehlt"])
   from . import gesundheit as GES
   d = GES.amw_lesen(pfad) or {"punkte": [], "start": None}
   p = d["punkte"]
   return dict(start=d.get("start"), dauer_s=(p[-1][0] - p[0][0]) if p else 0, punkte=len(p),
               t_erster=p[0][0] if p else 0, t_letzter=p[-1][0] if p else 0,
               beschnitten=original_von(pfad) is not None, original=original_von(pfad))


def beschneiden(pfad, von_s=0, bis_s=None, start=None, ziel=None):
   """Neue, beschnittene Meßdatei schreiben (Original bleibt). von_s/bis_s: Sekunden ab Dateibeginn (bis_s None = bis
   zum Ende), Zeiten werden auf den neuen Anfang verschoben. start: neue Startzeit (datetime oder Text); ohne Angabe
   alte Startzeit + von_s. Rückgabe dict(pfad, original, start, punkte, dauer_s).
   write a new trimmed file (original kept); times are shifted to the new start; start defaults to old start + von_s."""
   if not pfad or not os.path.isfile(pfad):
      raise Fehler(TEXTE["fehlt"])
   von_s = int(round(float(von_s or 0)))
   bis_s = None if bis_s in (None, "") else int(round(float(bis_s)))
   if von_s < 0:
      raise Fehler(TEXTE["negativ"])
   if bis_s is not None and bis_s <= von_s:
      raise Fehler(TEXTE["bereich"])
   if isinstance(start, str):
      start = startzeit_lesen(start)
   with open(pfad, encoding="utf-8", errors="replace") as f:
      zeilen = f.read().splitlines()
   kopf, rumpf, fuss = _zerlegen(zeilen)
   alle_t = [int(m.group(2)) for m in (_RE_DATEN.match(z) for z in rumpf) if m]
   if not alle_t:
      raise Fehler(TEXTE["leer"])
   ende_original = alle_t[-1]
   ende_gekappt = bis_s is not None and bis_s < ende_original
   obergrenze = bis_s if bis_s is not None else ende_original

   # Rumpf: Meßwerte und Notizen im Bereich, Zeiten verschoben / body: values and notes in range, times shifted
   neu_rumpf, punkte = [], []
   for z in rumpf:
      m = _RE_DATEN.match(z)
      if m:
         t = int(m.group(2))
         if von_s <= t <= obergrenze:
            neu_rumpf.append("%s%06d%s" % (m.group(1), t - von_s, m.group(3)))
            punkte.append(z)
         continue
      m = _RE_NOTIZ.match(z)
      if m:
         t = int(m.group(1))
         if von_s <= t <= obergrenze:
            neu_rumpf.append("# %06d%s" % (t - von_s, m.group(2)))
         continue
      neu_rumpf.append(z)
   if not punkte:
      raise Fehler(TEXTE["leer"])

   # Kopf: Startzeit anpassen, Herkunft vermerken / header: adjust start time, note the origin
   alt_start = None
   for z in kopf:
      m = _RE_KOPF_ZEIT.search(z)
      if m:
         try:
            alt_start = datetime.datetime.strptime(m.group(2) + " " + m.group(3), "%d-%m-%Y %H:%M:%S")
         except ValueError:
            pass
         break
   if start is None:
      start = (alt_start + datetime.timedelta(seconds=von_s)) if alt_start else None
   original = original_von(pfad) or os.path.abspath(pfad)
   neu_kopf = []
   for z in kopf:
      if _RE_ORIGINAL.match(z) or z.startswith("# Beschnitten aus:"):
         continue
      if start is not None and _RE_KOPF_ZEIT.search(z):
         z = _RE_KOPF_ZEIT.sub(lambda m: m.group(1) + start.strftime("%d-%m-%Y %H:%M:%S"), z, count=1)
      neu_kopf.append(z)
   if start is not None and not any(_RE_KOPF_ZEIT.search(z) for z in neu_kopf):
      neu_kopf.insert(0, "# Messdatendatei des Programms pyalc7t angelegt " + start.strftime("%d-%m-%Y %H:%M:%S"))
   herkunft = [(TEXTE["kopf_aus"] % (os.path.basename(pfad), von_s, obergrenze,
                                     start.strftime("%Y-%m-%d %H:%M:%S") if start else "–")).rstrip("\n"),
               (TEXTE["kopf_original"] % original).rstrip("\n")]
   # nach der ersten Zeile einfügen, damit „angelegt …“ oben bleibt / insert after line 1 so "angelegt" stays on top
   neu_kopf = neu_kopf[:1] + herkunft + neu_kopf[1:]

   # Fuß: Kennzahlen neu, „Programmende“/Abbruch nur, wenn das Ende nicht gekappt wurde
   # footer: figures recomputed, "Programmende"/abort only if the end was not cut
   neu_fuss = [z for z in fuss if not any(k in z for k in _FUSS_NEU)
               and not (ende_gekappt and ("Programmende" in z or "Abbruch" in z))]
   while neu_fuss and neu_fuss[-1].strip() in ("", "#"):
      neu_fuss.pop()
   tmp = "\n".join(neu_kopf + neu_rumpf) + "\n"
   from . import gesundheit as GES
   kenn = _kennzahlen(GES, tmp)
   dp = None
   if not ende_gekappt:
      for z in fuss:
         m = re.search(r"Delta-Peak Spannung:\s+([\d.]+)", z)
         if m:
            dp = float(m.group(1))
   neu_fuss += ["#",
                "# Zuletzt geladen:     %6.3f Ah" % kenn["geladen"],
                "# Zuletzt entladen:    %6.3f Ah" % kenn["entladen"],
                "# Maximalspannung:     %6.3f V " % kenn["umax"],
                "# Minimalspannung:     %6.3f V " % kenn["umin"],
                "# Delta-Peak Spannung: %6.3f V " % (dp or 0.0)]
   ziel = ziel or _zielname(original if original_von(pfad) else pfad)
   with open(ziel, "w", encoding="utf-8") as f:
      f.write("\n".join(neu_kopf + neu_rumpf + neu_fuss) + "\n")
   ts = [int(_RE_DATEN.match(z).group(2)) for z in punkte]
   return dict(pfad=ziel, original=original, start=start, punkte=len(punkte), dauer_s=ts[-1] - ts[0],
               von_s=von_s, bis_s=obergrenze, kennzahlen=kenn)


def _kennzahlen(GES, text):
   """Zuletzt geladen/entladen (Ah, letzte Lade- bzw. Entladephase), Max/Min-Spannung aus dem neuen Rumpf.
   last charge/discharge phase (Ah), max/min voltage of the new body."""
   import tempfile
   fd, tmp = tempfile.mkstemp(suffix=".amw")
   try:
      with os.fdopen(fd, "w", encoding="utf-8") as f:
         f.write(text)
      d = GES.amw_lesen(tmp) or {"punkte": []}
   finally:
      try:
         os.remove(tmp)
      except OSError:
         pass
   p = d["punkte"]
   us = [q[1] for q in p] or [0.0]
   phasen = {"L": 0.0, "E": 0.0}
   letzte = None
   for a, b in zip(p, p[1:]):
      if b[3] != letzte:
         # neue Phase beginnt: Zähler dieser Richtung neu / new phase: restart the counter for this direction
         letzte = b[3]
         phasen[letzte] = 0.0
      dt = b[0] - a[0]
      if dt > 0 and b[3] in phasen:
         phasen[b[3]] += (a[2] + b[2]) / 2.0 * dt / 3600.0
   return dict(geladen=phasen["L"], entladen=phasen["E"], umax=max(us), umin=min(us))


# --------------------------------------------------------------------------- Akku-Datenbank / battery database
def _vorgang(c, vid):
   """Vorgang mit vorhandener Meßdatei holen, sonst Fehler. / fetch the run with an existing measurement file, else error."""
   r = c.execute("SELECT id, nummer, messdatei, start FROM vorgaenge WHERE id=?", (int(vid),)).fetchone()
   if r is None or not r["messdatei"] or not os.path.isfile(r["messdatei"]):
      raise Fehler(TEXTE["vorgang_fehlt"])
   return r


def vorgang_beschneiden(vid, von_s=0, bis_s=None, start=None):
   """Meßdatei eines Vorgangs beschneiden und den Vorgang auf die neue Datei umstellen (Startzeit mit). Logbucheintrag.
   Die vom Gerät gemeldeten Kapazitäten des Vorgangs bleiben unverändert.
   trim the file of a run and switch the run to it (start time too); device-reported capacities stay unchanged."""
   from .akkudb import db, ereignis
   with db() as c:
      r = _vorgang(c, vid)
   erg = beschneiden(r["messdatei"], von_s, bis_s, start)
   alt = r["messdatei"]
   with db() as c:
      c.execute("UPDATE vorgaenge SET messdatei=?, start=? WHERE id=?",
                (erg["pfad"], erg["start"].strftime("%Y-%m-%d %H:%M") if erg["start"] else r["start"], int(vid)))
      c.commit()
   # eine frühere beschnittene Fassung (nicht das Original) aufräumen / remove an earlier trimmed copy (never the original)
   if alt != erg["original"] and original_von(alt) and os.path.abspath(alt) != os.path.abspath(erg["pfad"]):
      try:
         os.remove(alt)
      except OSError:
         pass
   try:
      ereignis(r["nummer"], 0, "info", T.KText("c_beschneiden.lb_beschnitten") % (
         erg["von_s"], erg["bis_s"], os.path.basename(erg["original"])))
   except Exception:
      _plog.exception("vorgang_beschneiden: Logbucheintrag zum Beschneiden geht verloren")
   erg["vorgang"] = int(vid)
   return erg


def vorgang_zuruecksetzen(vid):
   """Vorgang wieder auf das Original stellen (Startzeit aus dessen Kopf); die beschnittene Datei wird gelöscht.
   reset a run to the original file (start time from its header); the trimmed copy is deleted."""
   from .akkudb import db, ereignis
   with db() as c:
      r = _vorgang(c, vid)
   original = original_von(r["messdatei"])
   if not original:
      raise Fehler(TEXTE["kein_original"])
   if not os.path.isfile(original):
      raise Fehler(TEXTE["original_fehlt"] % original)
   v = vorschau(original)
   with db() as c:
      c.execute("UPDATE vorgaenge SET messdatei=?, start=? WHERE id=?",
                (original, v["start"].strftime("%Y-%m-%d %H:%M") if v["start"] else r["start"], int(vid)))
      c.commit()
   try:
      os.remove(r["messdatei"])
   except OSError:
      pass
   try:
      ereignis(r["nummer"], 0, "info", T.KText("vm093f.lb_beschn_zurueck") % os.path.basename(original))
   except Exception:
      _plog.exception("vorgang_zuruecksetzen: Logbucheintrag geht verloren")
   return dict(vorgang=int(vid), pfad=original, start=v["start"])
