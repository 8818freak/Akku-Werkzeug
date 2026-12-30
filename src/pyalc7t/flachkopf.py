# -*- coding: utf-8 -*-
"""
flachkopf.py – Mac-App 0.9.3: Merkmal „Flachkopf (ohne Pluspol-Nippel)“ an Akkutyp und Akku.
flachkopf.py – Mac app 0.9.3: attribute "flat top (no positive nub)" on battery type and battery.

Lizenz / licence: GPL v2 oder später / GPL v2 or later.

DE: Zellen ohne Pluspol-Nippel („Flat Top“) erreichen den versenkten Pluskontakt mancher Ladeschalen schlecht; das
    Gerät meldet dann „kein Akku“ (so am 27.12.2026 im ALC 7000, Kanal 1). Das Merkmal steht am Akkutyp
    (vorlagen.flachkopf, 0/1) und kann am Akku abweichend gesetzt werden (akkus.flachkopf: NULL = wie der Akkutyp,
    0 = nein, 1 = ja). Bei markierten Akkus ergänzen Kachel, Logbuch, Meldungen, Webseite und App einen
    Kontakt-Hinweis, wenn das Gerät „kein Akku“ meldet; bei allen anderen Akkus bleibt alles wie bisher.
EN: Cells without a positive nub reach the recessed positive contact of some charger bays poorly; the device then
    reports "no battery". The attribute lives on the battery type (0/1) and can be overridden per battery
    (NULL = like the type, 0 = no, 1 = yes). For marked batteries tile, log, notifications, web page and app add a
    contact hint when the device reports "no battery"; for all other batteries nothing changes.
"""

from . import texte as T
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
MARKE = "FT"          # kleines Kennzeichen in Listen und auf Etiketten / small mark in lists and on labels


def _wert(x):
   """0/1/None aus Datenbank- oder Formularwert (None/""/"erben" = erbt). / 0/1/None from a db or form value."""
   if x is None:
      return None
   if isinstance(x, bool):
      return 1 if x else 0
   s = str(x).strip().lower()
   if s in ("", "none", "null", "erben", "typ", "inherit", "auto"):
      return None
   if s in ("1", "true", "ja", "yes", "an", "on"):
      return 1
   if s in ("0", "false", "nein", "no", "aus", "off"):
      return 0
   raise ValueError(T.t("c_flachkopf.flachkopf_ungueltig_ja_nein_erben", "de") % x)


def eingabe(x):
   """Öffentlich: Formular-/API-Wert prüfen → 1, 0 oder None (erbt vom Akkutyp); sonst ValueError.
   public: check a form/API value → 1, 0 or None (inherits from the type); otherwise ValueError."""
   return _wert(x)


def _feld(r, name):
   """Feld einer sqlite3.Row oder eines dict (fehlt es: None). / field of a sqlite3.Row or dict (missing: None)."""
   if r is None:
      return None
   try:
      keys = r.keys()
   except AttributeError:
      return None
   return r[name] if name in keys else None


def von_zeile(r):
   """Wirksamer Wert (bool) einer Akku-Zeile aus akkudb.akku() (a.flachkopf + v.flachkopf AS vflachkopf).
   effective value (bool) of a battery row from akkudb.akku()."""
   eigen = _feld(r, "flachkopf")
   if eigen is not None and str(eigen) != "":
      return bool(int(eigen))
   return bool(int(_feld(r, "vflachkopf") or 0))


def quelle(r):
   """„akku“, wenn am Akku gesetzt, sonst „typ“. / "akku" if set on the battery, else "typ"."""
   eigen = _feld(r, "flachkopf")
   return "akku" if eigen is not None and str(eigen) != "" else "typ"


_CACHE = {}           # Nummer → (Zeit, Wert); Kachel und Zustandsbild fragen oft / tile and snapshot ask often
CACHE_S = 5.0


def ist(nummer, frisch=False):
   """Ist der Akku (Nummer) als Flachkopf markiert? Fehler/unbekannt → False; 5 s zwischengespeichert.
   is the battery marked as flat top? errors/unknown → False; cached for 5 s."""
   if not nummer:
      return False
   import time
   jetzt = time.monotonic()
   z = _CACHE.get(str(nummer))
   if z and not frisch and jetzt - z[0] < CACHE_S:
      return z[1]
   try:
      from .akkudb import akku
      w = von_zeile(akku(str(nummer)))
   except Exception:
      _plog.exception("ist: Flachkopf-Kennzeichen gilt bei Fehler als „nein“ (sicherheitsrelevant)")
      w = False
   _CACHE[str(nummer)] = (jetzt, w)
   return w


def vergessen():
   """Zwischenspeicher leeren (nach Änderungen am Akku oder Akkutyp). / clear the cache (after changes)."""
   _CACHE.clear()


def api_felder(r):
   """Felder für API/Webseite/App: flachkopf (wirksam), flachkopf_akku (None/0/1), flachkopf_typ (bool).
   fields for API/web page/app: effective value, own value (None/0/1), value of the type."""
   eigen = _feld(r, "flachkopf")
   return dict(flachkopf=von_zeile(r), flachkopf_akku=None if eigen is None or str(eigen) == "" else int(eigen),
               flachkopf_typ=bool(int(_feld(r, "vflachkopf") or 0)))


def akku_setzen(nummer, wert, wer="", c=None):
   """Merkmal am Akku setzen (None = wie Akkutyp); Änderung kommt ins Logbuch (deutsch, wie alle Logbuchtexte).
   set the attribute on a battery (None = like type); the change is logged (German, like all log texts)."""
   from . import akkudb
   w = _wert(wert)
   alt = akkudb.akku(nummer)
   if alt is None:
      raise ValueError(T.t("c_api_texte.akku_unbekannt", "de"))
   vorher = _feld(alt, "flachkopf")
   vorher = None if vorher is None or str(vorher) == "" else int(vorher)
   if vorher == w:
      return w
   vergessen()
   if c is None:
      with akkudb.db() as c2:
         c2.execute("UPDATE akkus SET flachkopf=? WHERE nummer=?", (w, nummer))
   else:
      c.execute("UPDATE akkus SET flachkopf=? WHERE nummer=?", (w, nummer))
   text = {None: T.t("flachkopf.log_erben", "de"), 1: T.t("flachkopf.log_ja", "de"),
           0: T.t("flachkopf.log_nein", "de")}[w]
   akkudb.ereignis(nummer, None, "notiz", text + ((" (%s)" % wer) if wer else ""))
   return w


def hinweis(sprache_=None):
   """Der Kontakt-Hinweis (Magnet/Messing-Aufsatz, nicht auflöten). / the contact hint (magnet/brass cap, no solder)."""
   return T.t("flachkopf.hinweis", sprache_)


def einlegen_hinweis(akku_nr, sprache_=None):
   """Mac-App 0.9.3: Hinweis für den Ladelotsen beim Schritt „Akku einlegen“ – nur bei Flachkopf-Akkus, sonst "".
   0.9.3: hint for the charging pilot at the step "insert the battery" – only for flat-top batteries, else ""."""
   if not akku_nr or not ist(akku_nr):
      return ""
   return T.t("flachkopf.einlegen", sprache_)


def kanal_hinweis(akku_nr, kein_akku, sprache_=None):
   """Hinweis für einen Kanal: nur wenn das Gerät „kein Akku“ meldet bzw. abgebrochen hat (kein_akku) UND der Akku
   als Flachkopf markiert ist – sonst "". / hint for a channel: only with "no battery" AND a flat-top battery."""
   if not kein_akku or not akku_nr:
      return ""
   return hinweis(sprache_) if ist(akku_nr) else ""


def kanal_feld(k, verbunden=True):
   """Feld „flachkopf_hinweis“ fürs Zustandsbild (Webseite/App) aus einem Kanalobjekt (alckanal oder Dienst):
   gemerkter Hinweis, sonst aktiv + „kein Akku“ bzw. vom Gerät abgelehnt bei einem Flachkopf-Akku; sonst "".
   field for the state snapshot from a channel object: remembered hint, else active + "no battery" or rejected by
   the device for a flat-top battery; else ""."""
   try:
      fk = getattr(k, "flachkopf_hinweis", "") or ""
      if fk or not verbunden:
         return fk
      from .alccore import KSTAT_AKTIV, AKSTAT_KEIN_AKKU
      kein = getattr(k, "AkStatus", None) == AKSTAT_KEIN_AKKU and (
         getattr(k, "KanStatus", None) == KSTAT_AKTIV or bool(getattr(k, "start_abgelehnt", "")))
      return kanal_hinweis(getattr(k, "akku_nr", "") or getattr(k, "akku_anzeige", ""), kein)
   except Exception:
      _plog.exception("kanal_feld: Flachkopf-Warnhinweis entfällt still (sicherheitsrelevant)")
      return ""


def text_mit_hinweis(text, akku_nr, sprache_="de"):
   """Meldungs-/Logbuchtext um den Hinweis ergänzen, wenn der Akku Flachkopf ist (sonst unverändert).
   append the hint to a notification/log text if the battery is flat top (otherwise unchanged)."""
   if akku_nr and ist(akku_nr):
      return "%s %s" % (text, hinweis(sprache_))
   return text


def melden(text_de, akku_nr, geraet="", kanal=None):
   """Meldung „fehler“ an die üblichen Ziele (meldungen.py; ab Werk aus) – nur für Flachkopf-Akkus.
   notification "fehler" to the usual targets (off by default) – flat-top batteries only."""
   if not (akku_nr and ist(akku_nr)):
      return False
   try:
      from . import meldungen as MZ
      en = T.uebersetzen(text_de, "en")
      en = "%s %s" % (en if en != text_de else text_de, hinweis("en"))
      MZ.melden("fehler", "%s %s" % (text_de, hinweis("de")), akku=str(akku_nr), geraet=geraet, kanal=kanal,
                text_en=en)
      return True
   except Exception:
      _plog.exception("melden: Flachkopf-Meldung wird nicht zugestellt")
      return False


def name_schnellvorlage(name, sprache_=None):
   """„… Flachkopf“ an einen Vorlagennamen hängen. / append "… flat top" to a template name."""
   return T.t("flachkopf.vorlage_name", sprache_, name=name)
