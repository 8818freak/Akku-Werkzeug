# -*- coding: utf-8 -*-
# Mac-App: Ladeerinnerung – gelagerte Akkus rechtzeitig nachladen.
# Abstand je Zellchemie, Ladezustand (zuletzt geladen oder leer) und Gesundheit;
# je Akku einstellbar (automatisch / alle N Monate / aus), insgesamt im Menü Akkus abschaltbar.
# Dazu die Gesamtansicht „Fällig“: Lagerladung, Pflege, Formierung und Kapazitätstest mit Intervallen
# je Zellchemie (Standard), je Akkutyp (vorlagen.intervalle) und je Akku (akkus.intervalle), sowie
# Mitteilungen je Aufgabenart.
# Mac app: storage-charge reminder plus the overall "due" view (storage charge, care, forming, capacity
# test) with intervals per chemistry (default), per battery type and per battery; notifications per task.
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from .alcconfig import AlcConfigError as _AlcConfigError
import datetime
import json
# Mac-App 0.4.1: ohne Bildschirm (AKKUWERKZEUG_OHNE_QT=1 oder ohne PySide6) nur Platzhalter, die Berechnungen
# arbeiten trotzdem (z. B. für /api/v1/erinnerungen im Dienst). / headless: placeholders; calculations still work.
import os as _os
if _os.environ.get("AKKUWERKZEUG_OHNE_QT") == "1":
   from .qtersatz import QtCore, QtWidgets, QtGui
else:
   try:
      from PySide6 import QtCore, QtWidgets, QtGui
   except ImportError:
      from .qtersatz import QtCore, QtWidgets, QtGui
from .alccore import *
from . import texte as _T          # Mac-App 0.9.3.1: früh, für Kennungen unten / early, for identifiers below

NAME = "pyalc7t"            # Schlüssel-Präfix in der App-Konfiguration (ALCCONFIG)
BALD_TAGE = 14              # „bald fällig“: innerhalb dieser Tage
PRUEF_STUNDEN = 6           # Prüfabstand, solange die App läuft
MONAT = 30.44               # Tage je Monat (für „alle N Monate“)

# Stichwörter für NiMH mit geringer Selbstentladung (LSD); gesucht wird ohne Groß/klein
# in Zellchemie, Typname, Typbezeichnung, Hersteller und Bezeichnung des Akkus.
LSD_WOERTER = _T.kennung(("eneloop", "lsd", "ready to use", "ready 2 use", "ready2use", "ready-to-use",
               "precharged", "pre-charged", "vorgeladen", "sofort einsatzbereit", "geringe selbstentladung",
               "low self", "recyko", "hybrio", "ladda", "infinium", "endless energy", "eneready", "imedion"))  # Suchwörter / search words

# Ladeprogramme, nach denen der Akku voll ist (wenn nicht abgebrochen)
LADEND = _T.kennung(("Laden", "Entladen/Laden", "Test", "Zyklisch", "Auffrischen"))   # gespeicherte Programmnamen / stored

# (Familie, leer?) → (Tage, Grund)
# Mac-App 0.9.0: Gründe als Katalog-Bausteine (texte/katalog.toml [erinnerung]; str-Wert = bisheriger deutscher Text).
# reasons as catalogue blocks (str value = the German text as before).
from .texte import KText as _K, Datum as _D, Wort as _W
from . import texte as _T
INTERVALLE = {
   ("nimh", False): (91, _K("erinnerung.iv_nimh_voll")),
   ("lsd", False): (365, _K("erinnerung.iv_lsd_voll")),
   ("nicd", False): (182, _K("erinnerung.iv_nicd_voll")),
   ("blei", False): (91, _K("erinnerung.iv_blei_voll")),
   ("nimh", True): (30, _K("erinnerung.iv_nimh_leer")),
   ("lsd", True): (30, _K("erinnerung.iv_nimh_leer")),
   ("nicd", True): (182, _K("erinnerung.iv_nicd_leer")),
   ("blei", True): (1, _K("erinnerung.iv_blei_leer")),
   # Lithium: geringe Selbstentladung (2–3 %/Monat), aber nicht voll und nicht leer lagern
   # lithium: low self-discharge (2–3 %/month), but store neither full nor empty
   ("liion", False): (182, _K("erinnerung.iv_liion_voll")),
   ("lipo", False): (182, _K("erinnerung.iv_lipo_voll")),
   ("lifepo4", False): (182, _K("erinnerung.iv_lifepo4_voll")),
   ("liion", True): (30, _K("erinnerung.iv_liion_leer")),
   ("lipo", True): (30, _K("erinnerung.iv_lipo_leer")),
   ("lifepo4", True): (30, _K("erinnerung.iv_lifepo4_leer")),
   # Mac-App 3.5: LTO (Lithiumtitanat) – sehr geringe Selbstentladung, Entladeschluß um 1,5–1,8 V/Zelle
   # LTO – very low self-discharge, end of discharge around 1.5–1.8 V/cell
   ("lto", False): (182, _K("erinnerung.iv_lto_voll")),
   ("lto", True): (30, _K("erinnerung.iv_lto_leer")),
   # Mac-App 3.3: NiZn (bisher wie NiMH behandelt) / NiZn (so far treated like NiMH)
   ("nizn", False): (91, _K("erinnerung.iv_nizn_voll")),
   ("nizn", True): (14, _K("erinnerung.iv_nizn_leer")),
}
CHEMIE = {"nimh": "NiMH", "lsd": _T.t("c_restzeit.c_lsd", "de"), "nicd": "NiCd", "blei": _T.t("c_restzeit.c_blei", "de"), "liion": "Li-Ion", "lipo": "LiPo",
          "lifepo4": "LiFePO4", "nizn": "NiZn", "lto": "LTO"}
LITHIUM = ("liion", "lipo", "lifepo4", "lto")
NICKEL = ("nimh", "lsd", "nicd")


# --------------------------------------------------------------------------- Einstellungen
def eingeschaltet():
   """Globaler Schalter (Menü Akkus → Ladeerinnerungen). / global switch, on by default."""
   from .alcconfig import ALCCONFIG
   try:
      return bool(ALCCONFIG.get(NAME, "erinnerungen", True))
   except _AlcConfigError:
      return True


def einschalten(an):
   """Globalen Schalter setzen und speichern. / set and store the global switch."""
   from .alcconfig import ALCCONFIG
   ALCCONFIG.put(NAME, "erinnerungen", bool(an))
   _speichern()


def _speichern():
   """Konfiguration sichern, Fehler still übergehen. / save the configuration, ignore errors silently."""
   from .alcconfig import ALCCONFIG
   try:
      ALCCONFIG.save()
   except (_AlcConfigError, AttributeError):
      _plog.debug("_speichern", exc_info=True)


def einstellung_lesen(wert):
   """DB-Wert → ('auto'|'aus'|'monate', Monate). / DB value → (mode, months); invalid → 'auto'."""
   w = (wert or "auto").strip().lower()
   if w == "aus":
      return "aus", 0
   if w.isdigit() and 1 <= int(w) <= 24:
      return "monate", int(w)
   return "auto", 0


def einstellung_setzen(nummer, wert):
   """Ladeerinnerung eines Akkus speichern ('auto'|'aus'|Monate). / store a battery's reminder setting."""
   from .akkudb import db
   with db() as c:
      c.execute("UPDATE akkus SET erinnerung=? WHERE nummer=?", (wert, nummer))


# --------------------------------------------------------------------------- Berechnung
def _zeit(s):
   """Datumstext (mit/ohne Uhrzeit) → datetime oder None. / date text (with/without time) → datetime or None."""
   for f in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
      try:
         return datetime.datetime.strptime(s, f)
      except (ValueError, TypeError):
         pass
   return None


def _tag(d):
   return d.strftime("%d.%m.%Y") if d else ""


def familie(a):
   """nimh / lsd / nicd / blei / liion / lipo / lifepo4 aus Akkutyp (AKKU_TYP_*), Zellchemie und
   Stichwörtern; ohne Akkutyp: NiMH. Funktioniert mit Akku- (akkudb.akku) und Vorlagen-Zeilen.
   Family from battery type, chemistry text and keywords; without type: NiMH. Works for battery and template rows."""
   if a is None:
      return "nimh"
   k = a.keys()
   t = a["akkutyp"] if "akkutyp" in k else None
   chem = (a["chemie"] or "").lower().replace(" ", "") if "chemie" in k else ""
   # Mac-App 3.5: LTO vor den Li-Regeln (sonst als NiMH/Li-Ion behandelt) / LTO before the Li rules
   if t == AKKU_TYP_LTO or chem.startswith("lto") or "titanat" in chem:
      return "lto"
   if t == AKKU_TYP_LIFEPO4 or "lifepo" in chem or "lfp" == chem:
      return "lifepo4"
   if t == AKKU_TYP_LIPO or "lipo" in chem or "li-po" in chem or "polymer" in chem:
      return "lipo"
   if t in (AKKU_TYP_LIION, AKKU_TYP_LI435) or "li-ion" in chem or "liion" in chem or chem.startswith("li"):
      return "liion"
   if t in AKKU_TYPEN_BLEI or "blei" in chem or chem.startswith("pb") or "agm" in chem:
      return "blei"
   if t == AKKU_TYP_NICD or "nicd" in chem:
      return "nicd"
   if t == AKKU_TYP_NIZN or "nizn" in chem:
      return "nizn"
   if "lsd" in k and a["lsd"]:
      return "lsd"
   text = " ".join(str(a[f] or "") for f in ("chemie", "vname", "name", "typbez", "hersteller", "bezeichnung")
                   if f in k).lower()
   if any(w in text for w in LSD_WOERTER):
      return "lsd"
   return "nimh"


def ladezustand(nummer):
   """(zuletzt_geladen, bezug, leer): Ende der letzten vollständigen Ladung, Bezugszeitpunkt
   (Ende des letzten Vorgangs) und ob der Akku danach vermutlich leer ist. Ohne Vorgang: (None, None, None).
   (last full charge, reference time, empty?): a later manual "charged elsewhere" entry wins."""
   from .akkudb import db
   with db() as c:
      rows = c.execute("SELECT programm, ende, ergebnis FROM vorgaenge WHERE nummer=? ORDER BY id DESC", (nummer,)).fetchall()
      try:
         n = c.execute("SELECT geladen_nachtrag FROM akkus WHERE nummer=?", (nummer,)).fetchone()
         nachtrag = _zeit((n[0] or "") + " 12:00") if n and n[0] else None
      except Exception:
         nachtrag = None
   def voll(r):
      return r["programm"] in LADEND and not (r["ergebnis"] or "").startswith("Abbruch")
   geladen = next((_zeit(r["ende"]) for r in rows if voll(r) and _zeit(r["ende"])), None)
   bezug = (_zeit(rows[0]["ende"]) or geladen) if rows else None
   leer = (not voll(rows[0])) if rows else None
   # außerhalb der App geladen: zählt, wenn es neuer ist als der letzte erfaßte Vorgang
   if nachtrag and (bezug is None or nachtrag > bezug):
      return nachtrag, nachtrag, False
   if not rows:
      return None, None, None
   return geladen, bezug, leer


def _laufende_akkus():
   """Akkunummern, die gerade in einem Kanal aufgezeichnet werden.
   Battery numbers currently being recorded in a channel."""
   try:
      from .akkudb import _ALC
      alc = _ALC[0]
      return {k.akku_nr for k in alc.kanaele.values() if getattr(k, "akku_nr", "") and getattr(k, _T.kennung("Aufz"), False)}
   except Exception:
      return set()


def status(nummer, jetzt=None, a=None, laufend=None):
   """Erinnerungsstand eines Akkus als dict:
   art: 'faellig' | 'bald' | 'ok' | 'aus' | 'ausgemustert' | 'unbekannt' | 'laeuft' | 'fehlt' | 'lsd' (LSD-Prüfung läuft)
   faellig (datetime), zuletzt (datetime der letzten Ladung), leer, tage, quelle, familie, grund, empfehlung, text."""
   from .akkudb import akku
   from . import gesundheit as GES
   jetzt = jetzt or datetime.datetime.now()
   a = a if a is not None else akku(nummer)
   s = dict(art="fehlt", faellig=None, zuletzt=None, leer=None, tage=None, quelle="auto", familie="nimh",
            grund="", empfehlung="", text="")
   if a is None:
      return s
   s["familie"] = fam = familie(a)
   art, monate = einstellung_lesen(a["erinnerung"] if "erinnerung" in a.keys() else "auto")
   s["quelle"] = art
   if a["ausgemustert"]:
      s.update(art="ausgemustert", text=_K("erinnerung.st_ausgemustert")); return s
   if art == "aus":
      s.update(art="aus", text=_K("erinnerung.st_aus")); return s
   # laufende LSD-Prüfung: der Akku soll unberührt liegen – nicht erinnern
   try:
      from . import lsd as LSD
      l = LSD.erinnerung_text(nummer)
   except Exception:
      _plog.debug("status: Zusatzzeile", exc_info=True)
      l = None
   if l:
      s.update(art="lsd", text=l[0], faellig=l[1], grund=_K("erinnerung.st_lsd_grund"))
      return s
   zuletzt, bezug, leer = ladezustand(nummer)
   s.update(zuletzt=zuletzt, leer=leer)
   if bezug is None:
      s.update(art="unbekannt", text=_K("erinnerung.st_unbekannt")); return s
   if nummer in (laufend if laufend is not None else _laufende_akkus()):
      s.update(art="laeuft", text=_K("erinnerung.st_laeuft")); return s
   tage, grund = INTERVALLE.get((fam, bool(leer)), INTERVALLE[("nimh", bool(leer))])
   # Mac-App 3.3: Tage je Zellchemie einstellbar (Einstellungen → Mitteilungen und Erinnerungen); leer bleibt kürzer
   # days per chemistry configurable; an empty battery keeps the shorter default
   try:
      from . import hinweise
      eig = hinweise.lager_tage(fam)
   except Exception:
      _plog.debug("status: Zusatzwert", exc_info=True)
      eig = 0
   if eig:
      tage = min(eig, tage) if leer else eig
      grund = _K.verbinden([_K("erinnerung.eingestellt_chemie", chemie=_W(CHEMIE.get(fam, fam)), tage=eig),
                            _K("erinnerung.eingestellt_leer", tage=tage) if leer and tage < eig else None])
   prog = _T.kennung("Entladen/Laden") if fam == "nicd" else _T.kennung("Laden")
   empf = [_K("erinnerung.empf_sofort") if (fam == "blei" and leer) else _W(prog)]
   if fam in LITHIUM:
      empf = [_K("erinnerung.empf_lithium")]
   # Intervall „Lagerladung“ je Akku/Akkutyp (Dialog „Intervalle“) – nur bei „automatisch“
   # storage-charge interval per battery/type (dialog "Intervalle") – only when set to automatic
   iv = intervalle(a).get("lager") if art == "auto" else None
   if iv and iv[1] in ("akku", "typ"):
      if not iv[0]:
         s.update(art="aus", text=_K("erinnerung.st_aus_iv_akku" if iv[1] == "akku" else "erinnerung.st_aus_iv_typ"))
         return s
      art, monate = "monate", iv[0]
   if art == "monate":
      tage = max(1, round(monate * MONAT))
      grund = _K.verbinden([_K("erinnerung.eingestellt_monat" if monate == 1 else "erinnerung.eingestellt_monate",
                               monate=int(monate)), _K("erinnerung.vermutlich_leer") if leer else None])
   else:
      try:
         st, wort, farbe, e = GES.kurzbewertung(nummer)
      except Exception:
         _plog.debug("status: Kurzbewertung", exc_info=True)
         st, wort, e = 0, "", None
      if st >= 2:
         tage = max(1, tage // 2)
         grund = _K.verbinden([grund, _K("erinnerung.abstand_halbiert", wort=_W(wort))])
         try:
            from . import pflege as PFL
            p = PFL.empfehlung(nummer, e)
            if p["kette"] or p["aussortieren"]:
               empf.append(_K("erinnerung.empf_pflege", titel=_W(p["titel"])))
         except Exception:
            _plog.debug("status: Empfehlung", exc_info=True)
   faellig = bezug + datetime.timedelta(days=tage)
   bis = _zeit(a["erinnert_bis"] if "erinnert_bis" in a.keys() else "")
   if bis and bis > faellig:
      faellig = bis
      grund = _K.verbinden([grund, _K("erinnerung.spaeter_bis", datum=_D(bis))])
   s.update(faellig=faellig, tage=tage, grund=grund, empfehlung=_K.verbinden(empf, "; "), programm=prog)
   if faellig <= jetzt:
      s.update(art="faellig", text=_K("erinnerung.faellig_seit", datum=_D(faellig)))
   elif faellig <= jetzt + datetime.timedelta(days=BALD_TAGE):
      s.update(art="bald", text=_K("erinnerung.faellig_am", datum=_D(faellig)))
   else:
      s.update(art="ok", text=_K("erinnerung.datum", datum=_D(faellig)))
   return s


def alle(jetzt=None, mit_ausgemusterten=False):
   """[(akku-Zeile, status)] aller Akkus (ohne Gastakkus).
   [(battery row, status)] of all batteries (without guest batteries)."""
   from .akkudb import db
   with db() as c:
      rows = c.execute("""SELECT a.*, v.name AS vname, v.akkutyp, v.zellen, v.cnenn, v.ilad, v.ientl,
                                 v.hersteller, v.typbez, v.bauform, v.chemie, v.profil, v.lsd
                          FROM akkus a LEFT JOIN vorlagen v ON v.id=a.vorlage_id
                          WHERE COALESCE(a.gast,0)=0""").fetchall()     # Mac-App 0.7.0: ohne Gastakkus / no guests
   laufend = _laufende_akkus()
   return [(r, status(r["nummer"], jetzt, r, laufend)) for r in rows
           if mit_ausgemusterten or not r["ausgemustert"]]


def spaeter(nummer, jetzt=None):
   """„Später erinnern“: 7 Tage, bei leerem Bleiakku 1 Tag.
   "Remind later": 7 days, 1 day for an empty lead battery (sulphation risk)."""
   from .akkudb import db, ereignis
   jetzt = jetzt or datetime.datetime.now()
   s = status(nummer, jetzt)
   tage = 1 if (s["familie"] == "blei" and s["leer"]) else 7
   bis = jetzt + datetime.timedelta(days=tage)
   with db() as c:
      c.execute("UPDATE akkus SET erinnert_bis=? WHERE nummer=?", (bis.strftime("%Y-%m-%d %H:%M"), nummer))
   ereignis(nummer, None, "notiz", _T.t("c_erinnerung.lb_verschoben", "de") % bis.strftime("%d.%m.%Y %H:%M"))
   return bis


# --------------------------------------------------------------------------- Prüfen und Mitteilung
def pruefen(mitteilen=True, jetzt=None):
   """Fällige Akkus ermitteln; höchstens einmal je Kalendertag eine Mitteilung. Liefert die fälligen Nummern.
   Find due batteries; at most one notification per calendar day. Returns the due numbers."""
   if not eingeschaltet():
      return []
   from .akkudb import _nr_sort
   jetzt = jetzt or datetime.datetime.now()
   try:
      faellig = sorted((r["nummer"] for r, s in alle(jetzt) if s["art"] == "faellig"), key=_nr_sort)
   except Exception:
      _plog.exception("pruefen: Fälligkeitsprüfung liefert still „nichts fällig“")
      return []
   if faellig and mitteilen:
      from .alcconfig import ALCCONFIG
      heute = jetzt.strftime("%Y-%m-%d")
      if ALCCONFIG.get(NAME, "erinnerung_mitgeteilt", "") != heute:
         from . import kachel
         # Mac-App 0.9.1: Mitteilung in der Programmsprache, Zustellung deutsch + englisch (deutsche Vorlagen
         # bleiben, Englisch über die Übersetzungstabelle) / notification in the program language, delivery in
         # German + English (German templates stay, English via the translation table)
         def _text(sp):
            if len(faellig) == 1:
               return _T.t("c_erinnerung.akku_laden", sp) % faellig[0]
            return _T.t("c_erinnerung.akkus_laden", sp) % (len(faellig), ", ".join(faellig[:8]),
                                                                    " …" if len(faellig) > 8 else "")
         sp = _T.sprache()
         kachel.mitteilung(_T.t("c_erinnerung.ladeerinnerung", sp), _text(sp), "erinnerung")
         _zustellen(_text("de"), _text("en"))
         ALCCONFIG.put(NAME, "erinnerung_mitgeteilt", heute)
         _speichern()
   return faellig


def pruefen_aufgaben(mitteilen=True, jetzt=None):
   """Fällige Pflege/Formierung/Kapazitätstests (je Art abschaltbar); höchstens einmal je Kalendertag eine
   Mitteilung. Liefert {aufgabe: [Nummern]}.
   Due care/forming/capacity tests (switchable per task); at most one notification per day."""
   from .akkudb import _nr_sort
   jetzt = jetzt or datetime.datetime.now()
   arten = [a for a, _ in INTERVALL_ARTEN if a != "lager" and mitteilung_an(a)]
   if not arten:
      return {}
   try:
      liste = faellige(jetzt)
   except Exception:
      _plog.exception("pruefen_aufgaben: Aufgabenprüfung liefert still nichts")
      return {}
   erg = {}
   for f in liste:
      if f["aufgabe"] in arten and f["art"] == "faellig":
         erg.setdefault(f["aufgabe"], []).append(f["nummer"])
   if erg and mitteilen:
      from .alcconfig import ALCCONFIG
      heute = jetzt.strftime("%Y-%m-%d")
      if ALCCONFIG.get(NAME, "aufgaben_mitgeteilt", "") != heute:
         from . import kachel
         # Mac-App 0.9.1: Mitteilung in der Programmsprache, Zustellung deutsch + englisch
         # notification in the program language, delivery in German + English
         def _teile(sp):
            teile = []
            for a in arten:
               nrn = sorted(set(erg.get(a, [])), key=_nr_sort)
               if nrn:
                  teile.append("%s: %s%s" % (_T.uebersetzen(ARTNAME[a], sp), ", ".join(nrn[:6]),
                                             " …" if len(nrn) > 6 else ""))
            return " · ".join(teile)
         sp = _T.sprache()
         kachel.mitteilung(_T.t("c_erinnerung.faellige", sp), _teile(sp), "erinnerung")
         _zustellen(_T.t("c_erinnerung.faellige_text", "de") % _teile("de"),
                    _T.t("c_erinnerung.faellige_text", "en") % _teile("en"))
         ALCCONFIG.put(NAME, "aufgaben_mitgeteilt", heute)
         _speichern()
   return erg


def _zustellen(text, text_en=None):
   """Mac-App 0.8.0: auch an die Meldungszustellung (nur wenn eingeschaltet). 0.9.1: text_en = fertige englische
   Fassung. / also to notification delivery. 0.9.1: text_en = ready English version."""
   try:
      from . import meldungen
      meldungen.melden("erinnerung", text, text_en=text_en)
   except Exception:
      _plog.exception("_zustellen: Erinnerung wird nicht zugestellt")


def mitteilung_an(aufgabe):
   """Mitteilung je Aufgabenart ein? „lager“ = bisheriger Schalter „Ladeerinnerungen“.
   Notification per task on? "lager" = the existing "Ladeerinnerungen" switch."""
   if aufgabe == "lager":
      return eingeschaltet()
   from .alcconfig import ALCCONFIG
   try:
      return bool(ALCCONFIG.get(NAME, "mitteilung_" + aufgabe, True))
   except _AlcConfigError:
      return True


def mitteilung_setzen(aufgabe, an):
   """Mitteilung je Aufgabenart ein/aus speichern. / store notification on/off per task kind."""
   if aufgabe == "lager":
      return einschalten(an)
   from .alcconfig import ALCCONFIG
   ALCCONFIG.put(NAME, "mitteilung_" + aufgabe, bool(an))
   _speichern()


def einrichten(alc, menu):
   """Menüpunkte und Zeitgeber im Hauptprogramm anlegen.
   Create menu entries and the timer in the main program (check every PRUEF_STUNDEN, first after 8 s)."""
   menu.addSeparator()
   a = menu.addAction(_T.t("c_erinnerung.menue_faellig"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.setToolTip(_T.t("c_erinnerung.menue_faellig_tip"))
   a.triggered.connect(lambda: __import__("pyalc7t.fenster", fromlist=["x"]).zeigen("faellig", lambda: FaelligDialog(alc.ui)))
   schalter = menu.addAction(_T.t("c_erinnerung.menue_ladeerinnerungen"))
   schalter.setMenuRole(QtGui.QAction.NoRole)
   schalter.setCheckable(True)
   schalter.setChecked(eingeschaltet())
   schalter.setToolTip(_T.t("c_erinnerung.menue_ladeerinnerungen_tip"))
   def umschalten(an):
      # DE: beim Einschalten gleich prüfen. / EN: check right away when switched on.
      einschalten(an)
      if an:
         pruefen()
   schalter.toggled.connect(umschalten)
   alc.erinnerung_schalter = schalter
   # Mitteilungen für die übrigen Aufgaben, je Art abschaltbar / notifications for the other tasks
   um = menu.addMenu(_T.t("c_erinnerung.menue_pflege"))
   alc.aufgaben_schalter = {}
   for art, name in INTERVALL_ARTEN:
      if art == "lager":
         continue
      s = um.addAction(name)
      s.setMenuRole(QtGui.QAction.NoRole)
      s.setCheckable(True)
      s.setChecked(mitteilung_an(art))
      s.toggled.connect(lambda an, art=art: (mitteilung_setzen(art, an), an and pruefen_aufgaben()))
      alc.aufgaben_schalter[art] = s
   alc.erinnerung_timer = QtCore.QTimer(alc)
   alc.erinnerung_timer.timeout.connect(lambda: (pruefen(), pruefen_aufgaben()))
   alc.erinnerung_timer.start(PRUEF_STUNDEN * 3600 * 1000)
   QtCore.QTimer.singleShot(8000, lambda: (pruefen(), pruefen_aufgaben()))


def html(nummer, sprache=None):
   """Zeile für die Gesundheitsseite (Mac-App 0.9.0: in der Programmsprache). / line for the health page."""
   from . import texte as T
   sp = T.sprache_pruefen(sprache) if sprache else T.sprache()
   tr = lambda x: T.uebersetzen(x, sp)          # noqa: E731
   if not eingeschaltet():
      return "<p style='margin:6px 0 2px 0;color:gray'><b>%s</b> %s</p>" % (
         T.t("erinnerung.html_titel", sp), T.t("erinnerung.html_ausgeschaltet", sp))
   s = status(nummer)
   farbe = {"faellig": "#d22", "bald": "#d80"}.get(s["art"], "gray" if s["art"] in ("aus", "unbekannt", "ausgemustert") else "#222")
   t = "<p style='margin:6px 0 2px 0'><b>%s</b> <span style='color:%s'>%s</span>" % (
      T.t("erinnerung.html_titel", sp), farbe,
      tr(s["text"]) if s["art"] != "ok" else T.t("erinnerung.html_naechste", sp, datum=_D(s["faellig"]).text(sp)))
   if s["zuletzt"]:
      t += T.t("erinnerung.html_zuletzt", sp, datum=_D(s["zuletzt"]).text(sp))
   if s["leer"]:
      t += T.t("erinnerung.html_leer", sp)
   t += "</p>"
   if s["grund"]:
      t += "<p style='margin:0;color:gray'>%s%s</p>" % (tr(s["grund"]), T.t("erinnerung.html_empfehlung", sp,
                                                                         text=tr(s["empfehlung"])) if s["empfehlung"] else "")
   return t + html_aufgaben(nummer, sprache=sp)


def html_aufgaben(nummer, jetzt=None, sprache=None):
   """Zeile „Weitere Aufgaben“ (Pflege, Formierung, Kapazitätstest) für die Akku-Detailansicht.
   Line "further tasks" for the battery detail view."""
   from . import texte as T
   sp = T.sprache_pruefen(sprache) if sprache else T.sprache()
   try:
      liste = [f for f in aufgaben(jetzt, nummer=nummer) if f["aufgabe"] != "lager"]
   except Exception:
      _plog.exception("html_aufgaben: Aufgabenliste verschwindet still")
      return ""
   if not liste:
      return ""
   farbe = {"faellig": "#d22", "bald": "#d80"}
   teile = []
   for f in sorted(liste, key=lambda f: f["faellig"]):
      teile.append("<span style='color:%s'>%s %s</span>" % (farbe.get(f["art"], "#222"),
                                                            T.uebersetzen(ARTNAME[f["aufgabe"]], sp), T.uebersetzen(f["text"], sp)))
   return "<p style='margin:4px 0 2px 0'><b>%s</b> %s</p>" % (T.t("erinnerung.html_weitere", sp), " · ".join(teile))


# --------------------------------------------------------------------------- Aufgaben und Intervalle
# Aufgabenarten der Gesamtansicht „Fällig“ / task kinds of the overall "due" view
# Mac-App 0.9.3.1: Namen aus dem Katalog (deutsch, Anzeige über uebersetzen) / names from the catalogue (German)
INTERVALL_ARTEN = tuple((k, _T.t("c_erinnerung.art_" + k, "de")) for k in ("lager", "pflege", "formierung", "kaptest"))
ARTNAME = dict(INTERVALL_ARTEN)

# Standard-Intervalle in Monaten je Zellchemie (0 = Aufgabe entfällt).
# Default intervals in months per chemistry (0 = task does not apply).
#  lager      – Lagerladung; die genaue Logik (leer/voll, Gesundheit) steht in status()/INTERVALLE,
#               der Wert hier dient nur der Anzeige als „Standard“.
#  pflege     – vollständiges Entladen/Laden bzw. Wartungsprogramm.
#               NiMH 3 Mon.: hält die Zellen beweglich, macht schleichenden Kapazitätsverlust sichtbar
#               („Lazy-Battery“-Effekt bei Dauerladung/Teilentladung);
#               NiMH-LSD 6 Mon.: altert langsamer, jeder Zyklus kostet Lebensdauer;
#               NiCd 1 Mon.: Memory-Effekt – regelmäßig vollständig entladen;
#               Blei 0: Tiefentladen schadet (Sulfatierung), daher keine Pflegezyklen;
#               Li-Ion/LiPo/LiFePO4 0: kein Memory-Effekt, Vollzyklen verschleißen nur.
#  formierung – Neu-Akku ohne Vorgänge oder nach so vielen Monaten ohne Benutzung: mehrere langsame
#               Lade-/Entladezyklen (Formieren bzw. Auffrischen) bringen Nickel-Zellen auf volle Kapazität.
#               Blei und Lithium werden nicht vom Benutzer formiert (0).
#  kaptest    – Kapazitätstest (Test: Laden – Entladen – Laden) einmal im Jahr für alle Chemien; zeigt
#               Alterung rechtzeitig (Ausmusterungs-Vorschlag im Lebenslauf).
# NiMH: care 3 months, capacity test 12; LSD-NiMH storage 12; NiCd care 1 month (memory); lead no deep
# discharge; lithium no care cycles, storage charge every 6 months to about 50–60 %, capacity test 12.
STANDARD_INTERVALLE = {
   "nimh":    dict(lager=3, pflege=3, formierung=12, kaptest=12),
   "lsd":     dict(lager=12, pflege=6, formierung=24, kaptest=12),
   "nicd":    dict(lager=6, pflege=1, formierung=12, kaptest=12),
   "blei":    dict(lager=3, pflege=0, formierung=0, kaptest=12),
   "liion":   dict(lager=6, pflege=0, formierung=0, kaptest=12),
   "lipo":    dict(lager=6, pflege=0, formierung=0, kaptest=12),
   "lifepo4": dict(lager=6, pflege=0, formierung=0, kaptest=12),
   "nizn":    dict(lager=3, pflege=0, formierung=0, kaptest=12),
   "lto":     dict(lager=6, pflege=0, formierung=0, kaptest=12),
}

# Programme, die als „ausgeführt“ zählen (Namen wie vorgaenge.programm / akkudb.PROGRAMME)
# programs that count as "done" (names as in vorgaenge.programm)
PFLEGE_PROG = _T.kennung(("Entladen/Laden", "Entladen", "Wartung", "Zyklisch", "Auffrischen", "Test", "Formieren"))
KAPTEST_PROG = _T.kennung(("Test", "Entladen/Laden", "Entladen", "Zyklisch", "Formieren"))
FORMIER_PROG = _T.kennung(("Formieren", "Auffrischen", "Zyklisch"))


def _json(text):
   """JSON-Text → dict; leer oder kaputt → {}. / JSON text → dict; empty or broken → {}."""
   try:
      d = json.loads(text) if text else {}
      return d if isinstance(d, dict) else {}
   except Exception:
      return {}


def _monate(x):
   """Gültiger Monatswert (0–120) oder None. / valid month value or None."""
   try:
      x = int(x)
   except (TypeError, ValueError):
      return None
   return x if 0 <= x <= 120 else None


def intervalle(a):
   """Wirksame Intervalle eines Akkus: {art: (Monate, Quelle)} mit Quelle 'akku' | 'typ' | 'standard'.
   Effective intervals of a battery: {kind: (months, source)}."""
   fam = familie(a)
   eigen = _json(a["intervalle"]) if a is not None and "intervalle" in a.keys() else {}
   typ = _json(a["vintervalle"]) if a is not None and "vintervalle" in a.keys() else {}
   erg = {}
   for art, _ in INTERVALL_ARTEN:
      if _monate(eigen.get(art)) is not None:
         erg[art] = (_monate(eigen[art]), "akku")
      elif _monate(typ.get(art)) is not None:
         erg[art] = (_monate(typ[art]), "typ")
      else:
         erg[art] = (STANDARD_INTERVALLE.get(fam, STANDARD_INTERVALLE["nimh"])[art], "standard")
   return erg


def intervalle_lesen(nummer=None, vorlage_id=None):
   """Eigene (überschreibende) Werte als dict {art: Monate} eines Akkus bzw. Akkutyps.
   Own (overriding) values as dict {kind: months} of a battery or battery type."""
   from .akkudb import db
   with db() as c:
      if nummer is not None:
         r = c.execute("SELECT intervalle FROM akkus WHERE nummer=?", (nummer,)).fetchone()
      else:
         r = c.execute("SELECT intervalle FROM vorlagen WHERE id=?", (vorlage_id,)).fetchone()
   d = _json(r[0]) if r else {}
   return {art: _monate(d[art]) for art, _ in INTERVALL_ARTEN if _monate(d.get(art)) is not None}


def intervalle_setzen(werte, nummer=None, vorlage_id=None):
   """Eigene Werte speichern ({art: Monate oder None = Standard}); andere JSON-Schlüssel bleiben erhalten.
   Store own values ({kind: months or None = default}); other JSON keys are kept."""
   from .akkudb import db
   with db() as c:
      if nummer is not None:
         r = c.execute("SELECT intervalle FROM akkus WHERE nummer=?", (nummer,)).fetchone()
      else:
         r = c.execute("SELECT intervalle FROM vorlagen WHERE id=?", (vorlage_id,)).fetchone()
      d = _json(r[0]) if r else {}
      for art, m in werte.items():
         if m is None or _monate(m) is None:
            d.pop(art, None)
         else:
            d[art] = _monate(m)
      text = json.dumps(d, ensure_ascii=False) if d else ""
      if nummer is not None:
         c.execute("UPDATE akkus SET intervalle=? WHERE nummer=?", (text, nummer))
      else:
         c.execute("UPDATE vorlagen SET intervalle=? WHERE id=?", (text, vorlage_id))


def spaeter_aufgabe(nummer, aufgabe, jetzt=None, tage=7):
   """„Später erinnern“ für Pflege/Formierung/Kapazitätstest (im Akku-JSON unter „spaeter“).
   "Remind later" for the other tasks (stored in the battery JSON under "spaeter")."""
   from .akkudb import db, ereignis
   if aufgabe == "lager":
      return spaeter(nummer, jetzt)
   jetzt = jetzt or datetime.datetime.now()
   bis = jetzt + datetime.timedelta(days=tage)
   with db() as c:
      r = c.execute("SELECT intervalle FROM akkus WHERE nummer=?", (nummer,)).fetchone()
      d = _json(r[0]) if r else {}
      sp = d.get("spaeter") if isinstance(d.get("spaeter"), dict) else {}
      sp[aufgabe] = bis.strftime("%Y-%m-%d %H:%M")
      d["spaeter"] = sp
      c.execute("UPDATE akkus SET intervalle=? WHERE nummer=?", (json.dumps(d, ensure_ascii=False), nummer))
   ereignis(nummer, None, "notiz", _T.t("c_erinnerung.lb_aufgabe_verschoben", "de") % (ARTNAME.get(aufgabe, aufgabe),
                                                                            bis.strftime("%d.%m.%Y %H:%M")))
   return bis


def _plus_monate(t, m):
   return t + datetime.timedelta(days=round(m * MONAT))


def _einordnen(f, jetzt):
   """Art (fällig/bald/ok) und Anzeigetext nach Fälligkeit setzen. / set kind (due/soon/ok) and text by due date."""
   if f["faellig"] <= jetzt:
      f.update(art="faellig", text=_K("erinnerung.faellig_seit", datum=_D(f["faellig"])))
   elif f["faellig"] <= jetzt + datetime.timedelta(days=BALD_TAGE):
      f.update(art="bald", text=_K("erinnerung.faellig_am", datum=_D(f["faellig"])))
   else:
      f.update(art="ok", text=_K("erinnerung.am", datum=_D(f["faellig"])))
   return f


def _akku_aufgaben(r, vorgaenge, jetzt, laufend, mit_lager=True):
   """Alle Aufgaben eines Akkus (Zeile mit vintervalle, Vorgänge aufsteigend) als Liste von dicts.
   All tasks of one battery (row with vintervalle, operations ascending) as a list of dicts."""
   nr = r["nummer"]
   fam = familie(r)
   iv = intervalle(r)
   bez = (r["bezeichnung"] or "") + ((" (%s)" % r["vname"]) if r["vname"] else "")
   spaeter_d = _json(r["intervalle"]).get("spaeter", {}) if "intervalle" in r.keys() else {}
   if not isinstance(spaeter_d, dict):
      spaeter_d = {}
   erg = []

   def neu(aufgabe, faellig, zuletzt, grund, programm):
      # DE: Eintrag anlegen; ein „Später erinnern“-Datum verschiebt die Fälligkeit nach hinten.
      # EN: add an entry; a "remind later" date pushes the due date back.
      bis = _zeit(spaeter_d.get(aufgabe, "") or "")
      if bis and bis > faellig:
         faellig = bis
         grund = _K.verbinden([grund, _K("erinnerung.spaeter_bis", datum=_D(bis))])
      erg.append(_einordnen(dict(nummer=nr, bezeichnung=bez, familie=fam, chemie=CHEMIE.get(fam, ""),
                                 aufgabe=aufgabe, aufgabe_name=ARTNAME[aufgabe], faellig=faellig, zuletzt=zuletzt,
                                 grund=grund, programm=programm, quelle=iv[aufgabe][1], monate=iv[aufgabe][0]),
                            jetzt))

   # Lagerladung: bisherige Ladeerinnerung (status) / storage charge: existing reminder logic
   if mit_lager:
      s = status(nr, jetzt, r, laufend)
      if s["art"] in ("faellig", "bald", "ok") and s["faellig"]:
         f = dict(nummer=nr, bezeichnung=bez, familie=fam, chemie=CHEMIE.get(fam, ""), aufgabe="lager",
                  aufgabe_name=ARTNAME["lager"], faellig=s["faellig"], zuletzt=s["zuletzt"], grund=s["grund"],
                  programm=s.get("programm", _T.kennung("Laden")), empfehlung=s["empfehlung"], art=s["art"],
                  quelle=iv["lager"][1], monate=iv["lager"][0])
         f["text"] = s["text"] if s["art"] != "ok" else _K("erinnerung.am", datum=_D(s["faellig"]))
         erg.append(f)
   if nr in laufend:
      return erg
   ok = [v for v in vorgaenge if not (v["ergebnis"] or "").startswith("Abbruch") and _zeit(v["ende"] or "")]
   basis = _zeit((r["kaufdatum"] if "kaufdatum" in r.keys() else "") or "") or _zeit(r["datum"] or "") or jetzt
   ende = lambda v: _zeit(v["ende"])

   # Formierung / forming
   m_f = iv["formierung"][0]
   formier_offen = False
   if m_f and not vorgaenge:
      formier_offen = True
      neu("formierung", min(basis, jetzt), None, _K("erinnerung.formierung_neu"), _T.kennung("Formieren"))
   elif m_f and ok:
      letzt = ende(ok[-1])
      neu("formierung", _plus_monate(letzt, m_f), letzt,
          _K("erinnerung.formierung_wieder", monate=int(m_f)), _T.kennung("Formieren"))
   # Kapazitätstest / capacity test
   m_k = iv["kaptest"][0]
   if m_k and not formier_offen:
      tests = [v for v in ok if v["programm"] in KAPTEST_PROG]
      if tests:
         letzt = ende(tests[-1])
         neu("kaptest", _plus_monate(letzt, m_k), letzt, _K("erinnerung.kaptest_alle", monate=int(m_k)), _T.kennung("Test"))
      elif ok:
         neu("kaptest", ende(ok[0]), None, _K("erinnerung.kaptest_nie"), _T.kennung("Test"))
      elif not vorgaenge:
         neu("kaptest", min(basis, jetzt), None, _K("erinnerung.kaptest_keine"), _T.kennung("Test"))
   # Pflege / care
   m_p = iv["pflege"][0]
   if m_p and ok:
      pfl = [v for v in ok if v["programm"] in PFLEGE_PROG]
      letzt = ende(pfl[-1]) if pfl else None
      grund = _K.verbinden([_K("erinnerung.pflege_nicd" if fam == "nicd" else "erinnerung.pflege_allgemein"),
                            _K("erinnerung.pflege_monat" if m_p == 1 else "erinnerung.pflege_monate", monate=int(m_p))])
      neu("pflege", _plus_monate(letzt or ende(ok[0]), m_p), letzt, grund, "Entladen/Laden")
   return erg


def aufgaben(jetzt=None, nummer=None, mit_lager=True):
   """Alle Aufgaben aller nicht ausgemusterten Akkus (bzw. eines Akkus), ohne Qt; je Eintrag dict mit
   nummer, bezeichnung, familie, chemie, aufgabe, aufgabe_name, faellig, zuletzt, art ('faellig'|'bald'|'ok'),
   text, grund, programm, quelle, monate. Sortiert nach Fälligkeit (überfällig zuerst).
   All tasks of all batteries in use (or one battery), without Qt; sorted by due date (overdue first)."""
   from .akkudb import db, _nr_sort
   jetzt = jetzt or datetime.datetime.now()
   with db() as c:
      sql = """SELECT a.*, v.name AS vname, v.akkutyp, v.zellen, v.cnenn, v.ilad, v.ientl, v.hersteller, v.typbez,
                      v.bauform, v.chemie, v.profil, v.lsd, v.intervalle AS vintervalle
               FROM akkus a LEFT JOIN vorlagen v ON v.id=a.vorlage_id WHERE COALESCE(a.ausgemustert,0)=0
               AND COALESCE(a.gast,0)=0"""
      if nummer is not None:
         rows = c.execute(sql + " AND a.nummer=?", (nummer,)).fetchall()
         vrows = c.execute("SELECT nummer, programm, ende, ergebnis FROM vorgaenge WHERE nummer=? ORDER BY id",
                           (nummer,)).fetchall()
      else:
         rows = c.execute(sql).fetchall()
         vrows = c.execute("SELECT nummer, programm, ende, ergebnis FROM vorgaenge ORDER BY id").fetchall()
   je = {}
   for v in vrows:
      je.setdefault(v["nummer"], []).append(v)
   laufend = _laufende_akkus()
   erg = []
   for r in rows:
      try:
         erg += _akku_aufgaben(r, je.get(r["nummer"], []), jetzt, laufend, mit_lager)
      except Exception:
         _plog.exception("aufgaben: Akku fällt still aus der Fälligkeitsliste")
         continue
   rang = {"faellig": 0, "bald": 1, "ok": 2}
   erg.sort(key=lambda f: (rang[f["art"]], f["faellig"], _nr_sort(f["nummer"]), f["aufgabe"]))
   return erg


def faellige(jetzt=None):
   """Fällige und bald fällige Aufgaben (überfällig zuerst), ohne Qt – testbar.
   Due and soon-due tasks (overdue first), without Qt – testable."""
   return [f for f in aufgaben(jetzt) if f["art"] in ("faellig", "bald")]


# --------------------------------------------------------------------------- Dialog
class _SortItem(QtWidgets.QTableWidgetItem):
   """Sortiert nach UserRole-Schlüssel statt nach Text (Datum, Nummer).
   Sorts by the UserRole key instead of the text (date, number)."""
   def __lt__(self, other):
      # DE: ohne Schlüssel auf einer Seite gilt der Textvergleich. / EN: without a key on one side, compare text.
      a, b = self.data(QtCore.Qt.UserRole), other.data(QtCore.Qt.UserRole)
      if a is None or b is None:
         return super().__lt__(other)
      return a < b


class FaelligDialog(QtWidgets.QDialog):
   """Fällig – wer braucht als nächstes was: Lagerladung, Pflege, Formierung, Kapazitätstest.
   Due – who needs what next."""

   def __init__(self, parent=None):
      """Suche, Aufgabenfilter, Tabelle und Knöpfe aufbauen. / build search, task filter, table and buttons."""
      super().__init__(parent)
      from .akkudb import hilfeknopf
      self.setWindowTitle(_T.t("c_erinnerung.faellig_titel"))
      self.resize(1180, 520)
      self.ergebnis = None
      lay = QtWidgets.QVBoxLayout(self)
      self.aus_hinweis = QtWidgets.QLabel(_T.t("c_erinnerung.aus_hinweis"))
      self.aus_hinweis.setStyleSheet("color: #c60")
      self.aus_hinweis.setWordWrap(True)
      self.aus_hinweis.setVisible(not eingeschaltet())
      lay.addWidget(self.aus_hinweis)
      oben = QtWidgets.QHBoxLayout()
      self.suche = QtWidgets.QLineEdit(); self.suche.setPlaceholderText(_T.t("c_erinnerung.suchen_tip"))
      self.suche.setClearButtonEnabled(True)
      self.suche.textChanged.connect(self.laden)
      oben.addWidget(self.suche, 1)
      self.art = QtWidgets.QComboBox()
      self.art.addItem(_T.t("c_erinnerung.alle_aufgaben"), None)
      for a, n in INTERVALL_ARTEN:
         self.art.addItem(_T.uebersetzen(n), a)
      self.art.currentIndexChanged.connect(self.laden)
      oben.addWidget(self.art)
      self.alle = QtWidgets.QCheckBox(_T.t("c_erinnerung.nicht_faellige"))
      self.alle.toggled.connect(self.laden)
      oben.addWidget(self.alle)
      lay.addLayout(oben)
      self.tab = QtWidgets.QTableWidget(0, 8)
      self.tab.setHorizontalHeaderLabels([_T.t("c_erinnerung.sp_" + k) for k in (
         "nummer", "bezeichnung", "chemie", "aufgabe", "zuletzt", "faellig", "grund", "programm")])
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.verticalHeader().setVisible(False)
      self.tab.horizontalHeader().setStretchLastSection(True)
      self.tab.setWordWrap(True)
      self.tab.doubleClicked.connect(lambda *a: self.akku_oeffnen())
      lay.addWidget(self.tab, 1)
      self.anzahl = QtWidgets.QLabel(); self.anzahl.setStyleSheet("color: gray"); lay.addWidget(self.anzahl)
      knopf = QtWidgets.QHBoxLayout()
      for text, fn in ((_T.t("c_erinnerung.k_schnellstart"), self.schnellstart), (_T.t("c_erinnerung.k_oeffnen"), self.akku_oeffnen),
                       (_T.t("c_erinnerung.k_spaeter"), self.spaeter), (_T.t("c_erinnerung.k_aus"), self.aus),
                       (_T.t("c_erinnerung.k_intervalle"), self.intervalle)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); knopf.addWidget(b)
      knopf.addStretch(1)
      knopf.addWidget(hilfeknopf(self, "faellig", _T.t("c_erinnerung.hilfe")))
      zu = QtWidgets.QPushButton(_T.t("knopf.schliessen")); zu.clicked.connect(self.reject); knopf.addWidget(zu)
      lay.addLayout(knopf)
      unten = QtWidgets.QLabel(_T.t("c_erinnerung.unten"))
      unten.setStyleSheet("color: gray"); lay.addWidget(unten)
      self.laden()

   def laden(self, *a):
      """Tabelle nach Suche, Aufgabenart und „auch nicht fällige“ neu füllen.
      Refill the table according to search, task kind and "also not due"."""
      from .akkudb import _passt, _NrItem
      jetzt = datetime.datetime.now()
      t = self.suche.text().strip()
      art = self.art.currentData()
      try:
         liste = aufgaben(jetzt)
      except Exception:
         _plog.exception("FaelligDialog.laden: Dialog zeigt leere Fälligkeiten statt Fehler")
         liste = []
      daten = [f for f in liste if (self.alle.isChecked() or f["art"] in ("faellig", "bald"))
               and (art is None or f["aufgabe"] == art)
               and _passt(t, f["nummer"], f["bezeichnung"], f["chemie"], f["aufgabe_name"], f["grund"], f["text"])]
      self.daten = daten
      self.tab.setSortingEnabled(False)
      self.tab.setRowCount(len(daten))
      farben = {"faellig": QtGui.QColor("#d22"), "bald": QtGui.QColor("#d80")}
      for i, f in enumerate(daten):
         # Mac-App 0.9.0: Anzeige in der Programmsprache (gelesen wird nur Spalte 0 und UserRole)
         # display in the program language (only column 0 and UserRole are read back)
         tr = _T.uebersetzen
         prog = tr(_W(f["programm"])) + ((" – " + tr(f["empfehlung"])) if f.get("empfehlung")
                                         and f["empfehlung"] != f["programm"] else "")
         werte = (f["nummer"], f["bezeichnung"], tr(_W(f["chemie"])), tr(f["aufgabe_name"]), _tag(f["zuletzt"]) or "–",
                  tr(f["text"]), tr(f["grund"]), prog)
         for j, w in enumerate(werte):
            it = _NrItem(w) if j == 0 else _SortItem(w)
            if j == 0:
               it.setData(QtCore.Qt.UserRole + 1, f["aufgabe"])
            if j == 4:
               it.setData(QtCore.Qt.UserRole, f["zuletzt"].strftime("%Y%m%d%H%M") if f["zuletzt"] else "0")
            if j == 5:
               it.setData(QtCore.Qt.UserRole, f["faellig"].strftime("%Y%m%d%H%M"))
               if f["art"] in farben:
                  it.setForeground(farben[f["art"]])
            if j in (6, 7):
               it.setToolTip(w)
            self.tab.setItem(i, j, it)
      self.tab.setSortingEnabled(True)
      self.tab.resizeColumnsToContents()
      for j in (6, 7):
         self.tab.setColumnWidth(j, min(self.tab.columnWidth(j), 380))
      self.tab.resizeRowsToContents()
      if daten:
         self.tab.selectRow(0)
      nf = sum(1 for f in daten if f["art"] == "faellig")
      nb = sum(1 for f in daten if f["art"] == "bald")
      self.anzahl.setText(_T.t("c_erinnerung.anzahl", faellig=nf, bald=nb, tage=BALD_TAGE) if (nf or nb)
                          else _T.t("c_erinnerung.nichts_faellig"))

   def gewaehlt(self):
      """(Nummer, Aufgabe) der markierten Zeile oder (None, None).
      (number, task) of the selected row or (None, None)."""
      r = self.tab.currentRow()
      if r < 0 or not self.tab.selectedItems():
         return None, None
      it = self.tab.item(r, 0)
      return it.text(), it.data(QtCore.Qt.UserRole + 1)

   def _programm(self, nr, aufgabe):
      """Empfohlenes Programm der Aufgabe (sonst „Laden“). / recommended program of the task (else "Laden")."""
      for f in self.daten:
         if f["nummer"] == nr and f["aufgabe"] == aufgabe:
            return f["programm"]
      return _T.kennung("Laden")

   def schnellstart(self):
      """Akku und passendes Programm in den Schnellstart übernehmen und den Dialog schließen.
      Put the battery and the matching program into the quick start and close the dialog."""
      nr, aufgabe = self.gewaehlt()
      if not nr:
         return
      from .akkudb import _ALC
      alc = _ALC[0]
      ss = getattr(alc, "schnellstart", None)
      if ss is None:
         QtWidgets.QMessageBox.information(self, _T.t("c_erinnerung.schnellstart"), _T.t("c_erinnerung.schnellstart_fehlt")); return
      prog = self._programm(nr, aufgabe)
      ss.kanal_auto = True
      ss.nummer.setText(nr)
      # Formieren/Wartung können nicht alle Geräte – dann Ersatzprogramm / fallback if the device lacks it
      for p in _T.kennung({"Formieren": ("Formieren", "Auffrischen", "Zyklisch"),
                           "Entladen/Laden": ("Entladen/Laden", "Wartung")}).get(prog, (prog,)):
         idx = ss.funktion.findText(p)
         if idx >= 0:
            break
      ss.funktion.setCurrentIndex(idx if idx >= 0 else ss.funktion.findData(PROG_LADEN))
      ss.info()
      self.ergebnis = "schnellstart"
      self.accept()
      try:
         alc.ui.raise_(); alc.ui.activateWindow(); ss.start.setFocus()
      except Exception:
         pass

   def akku_oeffnen(self):
      """Gewählten Akku in der Akkuliste zeigen. / show the selected battery in the battery list."""
      nr, _ = self.gewaehlt()
      if not nr:
         return
      from .akkudb import AkkusDialog
      p = self.parent()
      if isinstance(p, AkkusDialog):
         # aus der Akkuliste geöffnet: dort auswählen / opened from the battery list: select there
         self.ergebnis = "akku:" + nr
         self.accept()
         return
      AkkusDialog(self, auswahl=nr).exec()
      self.laden()

   def spaeter(self):
      """Gewählte Aufgabe verschieben. / postpone the selected task."""
      nr, aufgabe = self.gewaehlt()
      if not nr:
         return
      spaeter_aufgabe(nr, aufgabe)
      self.laden()

   def aus(self):
      """Gewählte Aufgabe für diesen Akku nach Rückfrage abschalten (Lager: Einstellung „aus“, sonst 0 Monate).
      Switch the selected task off for this battery after asking (storage: setting "aus", else 0 months)."""
      nr, aufgabe = self.gewaehlt()
      if not nr:
         return
      name = ARTNAME.get(aufgabe, aufgabe)
      if QtWidgets.QMessageBox.question(self, _T.uebersetzen(name),
            _T.t("c_erinnerung.aus_frage", nr=nr, name=_T.uebersetzen(name))) != QtWidgets.QMessageBox.Yes:
         return
      from .akkudb import ereignis
      if aufgabe == "lager":
         einstellung_setzen(nr, "aus")
      else:
         intervalle_setzen({aufgabe: 0}, nummer=nr)
      ereignis(nr, None, "notiz", _T.t("c_erinnerung.lb_ausgeschaltet", "de") % name)
      self.laden()

   def intervalle(self):
      """Intervall-Dialog für den gewählten Akku öffnen. / open the interval dialog for the selected battery."""
      nr, _ = self.gewaehlt()
      if not nr:
         QtWidgets.QMessageBox.information(self, _T.t("c_erinnerung.intervalle"), _T.t("c_erinnerung.akku_waehlen")); return
      IntervalleDialog(self, nummer=nr).exec()
      self.laden()


class IntervalleDialog(QtWidgets.QDialog):
   """Intervalle der Aufgaben je Akku (nummer) oder je Akkutyp (vorlage_id) einstellen.
   Set task intervals per battery (nummer) or per battery type (vorlage_id)."""

   def __init__(self, parent=None, nummer=None, vorlage_id=None):
      """Je Aufgabenart Haken „eigener Wert“ + Monatsfeld, daneben der vererbte Wert.
      Per task kind a checkbox "own value" + month field, next to it the inherited value."""
      super().__init__(parent)
      from .akkudb import db, akku
      self.nummer, self.vorlage_id = nummer, vorlage_id
      if nummer is not None:
         a = akku(nummer)
         titel = _T.t("c_erinnerung.intervalle_akku", nr=nummer)
         eigen = intervalle_lesen(nummer=nummer)
         # geerbt: Akkutyp bzw. Standard / inherited: type or default
         geerbt = intervalle(_OhneEigene(a)) if a is not None else {}
         fam = familie(a)
      else:
         with db() as c:
            v = c.execute("SELECT * FROM vorlagen WHERE id=?", (vorlage_id,)).fetchone()
         titel = _T.t("c_erinnerung.intervalle_typ", name=v["name"] if v else "?")
         eigen = intervalle_lesen(vorlage_id=vorlage_id)
         fam = familie(v)
         geerbt = {art: (STANDARD_INTERVALLE.get(fam, STANDARD_INTERVALLE["nimh"])[art], "standard")
                   for art, _ in INTERVALL_ARTEN}
      self.setWindowTitle(titel)
      lay = QtWidgets.QVBoxLayout(self)
      kopf = QtWidgets.QLabel(_T.t("c_erinnerung.kopf", chemie=_T.uebersetzen(CHEMIE.get(fam, fam)),
                              # DE: 0.9.3: Zusatz in der Programmsprache / EN: 0.9.3: addition in the program language
                              quelle=_T.t("c_erinnerung.quelle_typ") if nummer is not None else _T.t("c_erinnerung.quelle_standard")))
      kopf.setWordWrap(True)
      lay.addWidget(kopf)
      form = QtWidgets.QFormLayout()
      self.felder = {}
      for art, name in INTERVALL_ARTEN:
         an = QtWidgets.QCheckBox(_T.t("c_erinnerung.eigener_wert"))
         sp = QtWidgets.QSpinBox(); sp.setRange(0, 120); sp.setSuffix(_T.t("c_erinnerung.monate_suffix")); sp.setSpecialValueText(_T.t("c_erinnerung.aus"))
         m, quelle = geerbt.get(art, (0, "standard"))
         sp.setValue(eigen.get(art, m))
         an.setChecked(art in eigen)
         sp.setEnabled(art in eigen)
         an.toggled.connect(sp.setEnabled)
         info = QtWidgets.QLabel(_T.t("c_erinnerung.vererbt", wert=_T.t("c_erinnerung.alle_monate", n=m) if m else _T.t("c_erinnerung.aus"),
                                      quelle={"typ": _T.t("c_erinnerung.q_akkutyp"), "standard": _T.t("c_erinnerung.q_standard")}.get(quelle, quelle)))
         info.setStyleSheet("color: gray")
         w = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
         h.addWidget(an); h.addWidget(sp); h.addWidget(info); h.addStretch(1)
         form.addRow(_T.uebersetzen(name) + ":", w)
         self.felder[art] = (an, sp)
      lay.addLayout(form)
      hinweis = QtWidgets.QLabel(_T.t("c_erinnerung.intervall_hinweis"))
      hinweis.setWordWrap(True); hinweis.setStyleSheet("color: gray")
      lay.addWidget(hinweis)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
      bb.accepted.connect(self.speichern); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self.setMinimumWidth(620)

   def speichern(self):
      """Eigene Werte speichern; ohne Haken gilt wieder der vererbte Wert.
      Store own values; unticked means the inherited value applies again."""
      werte = {art: (sp.value() if an.isChecked() else None) for art, (an, sp) in self.felder.items()}
      intervalle_setzen(werte, nummer=self.nummer, vorlage_id=self.vorlage_id)
      self.accept()


class _OhneEigene(object):
   """Akku-Zeile ohne eigene Intervalle (für die Anzeige des vererbten Werts).
   Battery row without its own intervals (to show the inherited value)."""
   def __init__(self, a):
      self._a = a
   def keys(self):
      return [k for k in self._a.keys() if k != "intervalle"]
   def __getitem__(self, k):
      return self._a[k]
