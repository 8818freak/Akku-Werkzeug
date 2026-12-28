# -*- coding: utf-8 -*-
# Mac-App 0.7.0: Ladelotse – geführte Bedienung ohne Qt (Programmfenster, Dienst, Webseite, API teilen diese Logik)
# Mac app 0.7.0: charging pilot – guided operation without Qt (window, service, web page and API share this logic)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Grundsätze / principles:
# - Der Lotse schlägt nur vor. Er startet NIE selbst; „Leg los“ ist immer eine eigene Handlung des Menschen, und davor
#   laufen Spannungsprüfung und die normale Startprüfung des Treibers.
#   The pilot only suggests. It NEVER starts by itself; "go" is always a human action, preceded by the voltage
#   check and the driver's normal start check.
# - Nur Werte innerhalb der Treibergrenzen; im Zweifel der kleinere Strom. Keine neuen Gerätebefehle: geprüft wird
#   mit start_pruefen() des Treibers an einem Abbild des Kanals mit den geplanten Werten.
#   Only values within the driver limits, the smaller current when in doubt. No new device commands: the check uses
#   the driver's start_pruefen() on a copy of the channel with the planned values.
# - Nur freigegebene Treiber (sammlungen.schreiben_freigegeben) und verbundene Geräte.
#   Only unlocked drivers and connected devices.
# - Mac-App 0.8.6: gemerkte eigene Geräte, die gerade nicht verbunden sind, bietet der Lotse nur an, wenn das
#   eingeschaltet ist (geraetemerker, ab Werk aus) – dann mit der Aufforderung „Bitte … einschalten und verbinden“
#   und dem nächstbesten verbundenen Kanal daneben. Leih- und Testgeräte bietet er nie an.
#   0.8.6: remembered own devices that are not connected are offered only if switched on (off by default) – with
#   the request "please switch on and connect …" and the next best connected channel. Loan devices never.
#
import datetime
import json
import os
import threading
import types

from .alccore import *
from . import empfehlung as EMP

# Anzeigename nur hier ändern (vorläufiger Name) / change the display name only here (provisional name)
NAME = "Ladelotse"
NAME_EN = "Charging pilot"

# Zwecke: Schlüssel → (Anzeige DE, Anzeige EN) / purposes: key → (display DE, display EN)
ZWECKE = {
   "voll": ("Voll machen", "Charge full"),
   "leer_voll": ("Leer und voll", "Discharge, then charge"),
   "erstaufnahme": ("Erstaufnahme", "First check-in"),
   "messen": ("Kapazität messen", "Measure capacity"),
   "pflege": ("Pflegekette", "Care chain"),
   "einlaufen": ("Einlaufen (Formieren)", "Break-in (forming)"),
   "lagern": ("Lagern", "Storage"),
   "auffrischen": ("Auffrischen", "Refresh"),
}
SCHNELL = ("voll", "leer_voll")          # die zwei großen Schnellknöpfe / the two big quick buttons

FAMILIE_TEXT = {"nimh": "NiMH", "nicd": "NiCd", "li": "Lithium", "blei": "Blei"}


# =========================================================================== Hilfen / helpers
def _z(x, n=2):
   """Zahl deutsch ohne überflüssige Nullen (für die Anzeige). / Number in German style without trailing zeros (for the display)."""
   t = "%.*f" % (n, float(x))
   if "." in t:
      t = t.rstrip("0").rstrip(".")
   return t.replace(".", ",")


def _get(a, k, vorgabe=None):
   """Feld aus sqlite3.Row oder dict. / field of a sqlite3.Row or dict."""
   try:
      if hasattr(a, "keys") and k in a.keys():
         v = a[k]
         return vorgabe if v is None else v
   except Exception:
      pass
   return vorgabe


def familie(a):
   return EMP.familie(a)


def protokoll_von(co):
   return getattr(getattr(co, "b", None), "protokoll", "") or "alc7000"


def ist_alc(co):
   """ELV-ALC-Geräte (ALC 7000 und ALC 8xxx/3000/5000). / ELV ALC chargers."""
   return protokoll_von(co) in ("alc7000", "elv-stx")


def je_zelle(co):
   """Mißt je Zelle (ein Akku je Schacht, z. B. SkyRC MC3000). / measures per cell (one cell per slot)."""
   return protokoll_von(co) == "skyrc-mc3000"


def dauer_text(sek):
   """Dauer in Sekunden als grober Text („ca. 2 h 05 min“, ab 48 h in Tagen).
   Duration in seconds as a rough text ("ca. 2 h 05 min", from 48 h on in days)."""
   if sek is None:
      return "?"
   m = int(round(sek / 60.0))
   if m < 60:
      return "ca. %d min" % max(1, m)
   h, m = divmod(m, 60)
   return "ca. %d h %02d min" % (h, m) if h < 48 else "ca. %d Tage" % int(round(h / 24.0))


# =========================================================================== Kanalsicht / channel view
class Geraetesicht(object):
   """Ein Gerät, wie es der Lotse sieht (aus dem Programmfenster oder dem Dienst).
   one device as the pilot sees it (from the window or from the service).
   kanaele: {lokale Nr.: Kanalobjekt} mit KanStatus, AkStatus, UMess, ILad, IEntl, alc7t (commobject, kanaele)."""

   def __init__(self, gid, nr, name, co, kanaele, verbunden, freigegeben, merken=None, merk_id=None):
      """Werte übernehmen und den Anzeigenamen merken. / Take over the values and remember the display name."""
      self.gid, self.nr, self.name, self.co = gid, int(nr), name or gid, co
      self.kanaele, self.verbunden, self.freigegeben = kanaele, bool(verbunden), bool(freigegeben)
      # Mac-App 0.8.6: Merk-Status ("eigen" | "leih" | None) / remembered status
      self.merken, self.merk_id = merken, merk_id
      namen_merken([self])         # Mac-App 0.8.7: Anzeigename merken / remember the display name


def aufforderung(name, en=False):
   """Mac-App 0.8.6: Aufforderung für ein gemerktes, nicht verbundenes Gerät. / request for a device that is off."""
   if en:
      return "Please switch on and connect %s." % name
   return "Bitte %s einschalten und verbinden." % name


# =========================================================================== Anzeigenamen / display names (0.8.7)
# Mac-App 0.8.7: Statt der internen Kennung „g1 K1“ zeigen App, Webseite, Programm und Meldungen den Gerätenamen und
# den Kanal („ALC 7000 Expert · Kanal 1“). Die Namen merkt sich der Lotse aus jedem Zustandsbild und jeder Gerätesicht.
# 0.8.7: instead of the internal id "g1 K1", app, web page, program and notes show the device name and the channel
# ("ALC 7000 Expert · channel 1"). The pilot remembers the names from every state snapshot and device view.
_NAMEN = {}


def namen_merken(geraete):
   """Namen aus einem Zustandsbild (Liste von dicts mit id/name/modell) oder aus Geraetesicht-Objekten merken.
   remember names from a snapshot (dicts with id/name/modell) or from Geraetesicht objects."""
   for g in geraete or []:
      if isinstance(g, dict):
         gid, name = g.get("id"), g.get("name") or g.get("modell")
      else:
         gid, name = getattr(g, "gid", None), getattr(g, "name", None)
      if gid and name and name != gid:
         _NAMEN[str(gid)] = str(name)


def geraet_name(gid, en=False):
   """Anzeigename eines Geräts; ist der Name nicht bekannt, „Gerät 1“ statt „g1“.
   Display name of a device; if the name is unknown, "device 1" instead of "g1"."""
   gid = str(gid or "")
   if gid in _NAMEN:
      return _NAMEN[gid]
   n = gid[1:] if gid[:1] == "g" and gid[1:].isdigit() else gid
   return ("Device %s" if en else "Gerät %s") % n if n else ("device" if en else "Gerät")


geraet_name_von = geraet_name          # Alias für Stellen mit gleichnamigem Parameter / alias where a parameter shadows it


def kanal_text(gid, kanal, en=False, name=None):
   """„ALC 7000 Expert · Kanal 1“ bzw. „ALC 7000 Expert · channel 1“. / device name and channel."""
   try:
      k = int(kanal)
   except (TypeError, ValueError):
      k = 0
   return "%s · %s %d" % (name or geraet_name(gid, en), "channel" if en else "Kanal", k)


# Planzustände als klare Sätze: wartende Pläne nennen die Wartebedingung („wartet, bis …“), nicht einen Zustand.
# plan states as clear sentences: waiting plans name the condition ("waiting until …"), not a state.
def plan_status(p, en=False):
   """Ein Satz zum Plan, z. B. „wartet, bis ALC 7000 Expert · Kanal 1 frei ist“. / one sentence about the plan."""
   zu = p.get("zustand", "")
   kt = kanal_text(p.get("gid"), p.get("kanal"), en)
   name = p.get("geraet_name") or geraet_name(p.get("gid"), en)
   if zu == "laeuft":
      return ("running on %s" if en else "läuft auf %s") % kt
   if zu == "wartet":
      return ("waiting until %s is free" if en else "wartet, bis %s frei ist") % kt
   if zu == "wartet_verbindung":
      return ("waiting for %s to be switched on and connected" if en else
              "wartet auf Einschalten und Verbinden von %s") % name
   if zu == "frei_gemeldet":
      if p.get("gemeldet") == "verbunden":
         return ("%s is connected – fetch the suggestion and press “Go”" if en else
                 "%s ist verbunden – Vorschlag holen und „Leg los“") % name
      return ("%s is free – insert the battery and press “Go”" if en else
              "%s ist frei – Akku einlegen und „Leg los“") % kt
   if zu == "naechster":
      try:
         zweck, _s = _zweck_und_schritt(p["schritte"][p["schritt"]])
      except (KeyError, IndexError, TypeError, ValueError):
         zweck = p.get("zweck", "")
      zn = ZWECKE.get(zweck, (zweck, zweck))[1 if en else 0]
      if p.get("wartet_auf"):
         wer = p.get("geraet_name") or geraet_name(p["wartet_auf"], en)
         return ("next step %s – waiting for %s to be switched on and connected" if en else
                 "nächster Schritt %s – wartet auf Einschalten und Verbinden von %s") % (zn, wer)
      return ("next step %s – fetch the suggestion and press “Go”" if en else
              "nächster Schritt %s – Vorschlag holen und „Leg los“") % zn
   if zu == "schritt_fertig":
      return "step finished" if en else "Schritt fertig"
   if zu == "fehler":
      return "ended with an error" if en else "mit Fehler beendet"
   return zu


# Mac-App 0.9.2: Schritte, die nur am Ladegerät gehen (Akku einlegen, umstecken, entnehmen), werden in Programm,
# Webseite und App deutlich gekennzeichnet („Am Ladegerät: Akku 55 in … Kanal 1 einlegen“), damit klar ist, warum
# ein Plan wartet. Texte nur aus dem Katalog (Bereich [lotse_geraet]).
# Mac app 0.9.2: steps that are only possible at the charger (insert, move, remove a battery) are marked clearly in
# program, web page and app ("At the charger: insert battery 55 in … channel 1"), so it is clear why a plan waits.
# Texts only from the catalogue (section [lotse_geraet]).
AM_GERAET_AKTIONEN = ("einlegen", "umstecken", "entnehmen")
AM_GERAET_SYMBOL = "\u270b"      # Hand: Handgriff am Gerät nötig (gleich in allen Oberflächen) / hand: manual step


def _ziel_merken(nummer, v):
   """Mac-App 0.9.2: vorgeschlagenen Kanal des anstehenden Folgeschritts am Plan merken (für „umstecken nach …“).
   Mac app 0.9.2: remember the suggested channel of the pending next step at the plan (for "move to …")."""
   try:
      with _LOCK:
         d = _lesen()
         for x in d["plaene"]:
            if x.get("nummer") == nummer and x.get("zustand") == "naechster":
               x["ziel_gid"], x["ziel_kanal"], x["ziel_schritt"] = v["gid"], int(v["kanal"]), x.get("schritt")
         _schreiben(d)
   except Exception:
      pass


def _geraet_anzeige(gid, rueckfall=None, en=False):
   """Mac-App 0.9.2: Anzeigename eines Ladegeräts (eigener Name und Aufstellort aus geraetemerker.anzeige, sobald es
   die gibt), sonst gemerkter Name bzw. Modellname. EINE Stelle für Lotse-Texte und das API-Feld geraet_anzeige.
   Mac app 0.9.2: display name of a charger (own name and location from geraetemerker.anzeige once it exists),
   else the stored name or model name. ONE place for pilot texts and the API field geraet_anzeige."""
   try:
      from .geraetemerker import anzeige
      n = anzeige(gid)
      if n:
         return str(n)
   except (ImportError, AttributeError):
      pass
   except Exception:
      pass
   return rueckfall or geraet_name(gid, en)


def am_geraet(p, sprache_=None):
   """Mac-App 0.9.2: was am Ladegerät zu tun ist, oder None. Liefert dict(aktion, schluessel, werte, text) mit
   aktion ∈ einlegen/umstecken/entnehmen, schluessel = Katalogschlüssel, werte = {geraet, akku, kanal, ziel_geraet,
   ziel} in der Sprache (kanal/ziel = Kanalnummer).
   Mac app 0.9.2: what has to be done at the charger, or None; dict(aktion, schluessel, werte, text) in the language."""
   from . import texte
   s = texte.sprache_pruefen(sprache_) if sprache_ else texte.sprache()
   en = s != "de"
   zu = p.get("zustand", "")
   werte = {"geraet": _geraet_anzeige(p.get("gid"), p.get("geraet_name"), en), "akku": str(p.get("nummer", "")),
            "kanal": str(int(p.get("kanal", 0) or 0)), "ziel_geraet": "", "ziel": ""}
   if zu == "frei_gemeldet":
      aktion, sch = "einlegen", "lotse_geraet.einlegen"
   elif zu == "naechster" and not p.get("wartet_auf"):
      aktion = "umstecken"
      ziel = None
      if p.get("ziel_gid") and p.get("ziel_schritt") == p.get("schritt"):
         ziel = (p["ziel_gid"], int(p.get("ziel_kanal", 0)))
      if ziel is None:
         sch = "lotse_geraet.umstecken_offen"
      elif ziel == (p.get("gid"), int(p.get("kanal", 0))):
         return None          # im selben Kanal bleiben – nichts am Gerät / stay in the same channel
      else:
         sch = "lotse_geraet.umstecken"
         werte["ziel_geraet"], werte["ziel"] = _geraet_anzeige(ziel[0], None, en), str(ziel[1])
   elif zu in ("schritt_fertig", "fehler"):
      aktion, sch = "entnehmen", "lotse_geraet.entnehmen"
   else:
      return None
   return dict(aktion=aktion, schluessel=sch, werte=werte, text=texte.t(sch, s, **werte))


def plan_api(p):
   """Plan mit Anzeigefeldern für API/Webseite/App (DE und EN). / plan with display fields (DE and EN)."""
   q = dict(p)
   # Mac-App 0.9.2: Kennzeichen „am Ladegerät“ (nur neue Felder, abwärtskompatibel)
   # Mac app 0.9.2: "at the charger" marker (new fields only, backwards compatible)
   ag, ag_en = am_geraet(p, "de"), am_geraet(p, "en")
   q["am_geraet"] = ag is not None
   if ag is not None:
      q["am_geraet_aktion"], q["am_geraet_schluessel"] = ag["aktion"], ag["schluessel"]
      q["am_geraet_werte"], q["am_geraet_werte_en"] = ag["werte"], ag_en["werte"]
      q["am_geraet_text"], q["am_geraet_text_en"] = ag["text"], ag_en["text"]
   q["geraet_anzeige"] = _geraet_anzeige(p.get("gid"), p.get("geraet_name"))   # 0.9.2: über die eine Hilfsfunktion / via the one helper
   q["kanal_text"] = kanal_text(p.get("gid"), p.get("kanal"))
   q["kanal_text_en"] = kanal_text(p.get("gid"), p.get("kanal"), True)
   q["zweck_name"], q["zweck_name_en"] = ZWECKE.get(p.get("zweck"), (p.get("zweck"), p.get("zweck")))
   q["status_text"] = plan_status(p)
   q["status_text_en"] = plan_status(p, True)
   return q


class PlanVorhanden(ValueError):
   """Mac-App 0.8.7: für diesen Akku gibt es schon einen offenen Plan (HTTP 409).
   0.8.7: this battery already has an open plan (HTTP 409)."""

   def __init__(self, p, gleich=False):
      """Meldetext DE+EN bilden (gleich = derselbe Plan liegt schon vor).
      Build the message text DE+EN (gleich = the same plan already exists)."""
      self.plan = p
      nr = p.get("nummer", "")
      if gleich:
         de = "Für Akku %s gibt es diesen Plan schon (%s)." % (nr, plan_status(p))
         en = "This plan already exists for battery %s (%s)." % (nr, plan_status(p, True))
      else:
         de = ("Für Akku %s gibt es schon einen offenen Plan (%s). Bitte den Plan zuerst abbrechen, wenn etwas "
               "anderes geschehen soll." % (nr, plan_status(p)))
         en = ("Battery %s already has an open plan (%s). Please abort that plan first if something else should "
               "happen." % (nr, plan_status(p, True)))
      self.text, self.text_en = de, en
      super().__init__(de)


def _merkstatus(modell, port, sn):
   """Merk-Status des Geräts aus dem Gerätemerker; bei Fehler (None, None).
   Remembered status of the device from the device memory; on error (None, None)."""
   try:
      from . import geraetemerker
      return geraetemerker.status(modell, port, sn)
   except Exception:
      return None, None


def _ersatzkanaele(co, n):
   """Kanal-Abbilder für ein nicht verbundenes Gerät (Dienst): Grenzen kommen aus dem Treiber.
   channel stand-ins for a device that is not connected (service): limits come from the driver."""
   kan = {k: types.SimpleNamespace(kanalnummer=k, KanStatus=KSTAT_UNKNOWN, AkStatus=AKSTAT_KEIN_AKKU,
                                   IRichtg=STRR_UNDEF, Progr=PROG_UNKNOWN, AKTyp=0, AnzZellen=0, CNenn=0.0, ILad=0.0,
                                   IEntl=0.0, UMess=0.0, IMess=0.0, CMess=0.0, UNenn=0.0, status=STAT_DISABLED,
                                   Aufz=False, TStart=None, messwerte=[], akku_nr="")
          for k in range(1, max(1, int(n or 1)) + 1)}
   eltern = types.SimpleNamespace(kanaele=kan, commobject=co)
   for w in kan.values():
      w.alc7t = eltern
   return kan


def schluessel(geraet_nr, kanal):
   """Geräteübergreifender Kanalschlüssel wie geraet.schluessel (ohne Qt). / cross-device key (no Qt)."""
   return kanal if int(geraet_nr) == 1 else 10 * int(geraet_nr) + int(kanal)


def aus_app(alc):
   """Geräte des Programmfensters (GUI-Thread). / devices of the window (GUI thread)."""
   from . import sammlungen
   erg = []
   for g in getattr(alc, "geraete", []) or []:
      co = getattr(g, "commobject", None)
      b = getattr(co, "b", None)
      verbunden = getattr(g, "status", STAT_DISABLED) == STAT_ENABLED and getattr(g, "commthread", None) is not None \
         and getattr(g, "treibertest", None) is None
      frei = bool(b is not None and sammlungen.schreiben_freigegeben(b, getattr(co, "seriennummer", "") or ""))
      merken, mid = _merkstatus(getattr(g, "modell", ""), getattr(g, "port", ""), getattr(co, "seriennummer", ""))
      erg.append(Geraetesicht("g%d" % int(g.nr), g.nr, getattr(g, "name", ""), co, g.kanaele, verbunden, frei,
                              merken, mid))
   return erg


def aus_dienst(dienst):
   """Geräte des Dienstes ohne Bildschirm (Gerätefäden). / devices of the headless service (device threads)."""
   from . import sammlungen
   erg = []
   for f in getattr(dienst, "faeden", []) or []:
      co = f.co
      kanaele = f.kanaele
      merken, mid = _merkstatus(f.eintrag.get("modell", ""), f.eintrag.get("port", ""),
                                getattr(co, "seriennummer", "") if co is not None else "")
      if f.eintrag.get("merken") in ("eigen", "leih"):
         merken = f.eintrag["merken"]          # Mac-App 0.8.6: Angabe in Dienst.toml geht vor / config wins
      if not f.verbunden and (co is None or not kanaele):
         # Mac-App 0.8.6: nicht verbunden – Treiber ungeöffnet (nur Grenzen) und Kanal-Abbilder
         # 0.8.6: not connected – driver unopened (limits only) and channel stand-ins
         co = getattr(f, "_co_ersatz", None) or co
         if co is None:
            try:
               from . import treiber
               co = f._co_ersatz = treiber.oeffnen(f.eintrag.get("modell", ""), f.eintrag.get("port", ""))
            except Exception:
               co = None
         if not kanaele:
            if getattr(f, "_kan_ersatz", None) is None:
               f._kan_ersatz = _ersatzkanaele(co, getattr(getattr(co, "b", None), "kanaele", 1))
            kanaele = f._kan_ersatz
      b = getattr(co, "b", None)
      frei = bool(b is not None and sammlungen.schreiben_freigegeben(b, getattr(co, "seriennummer", "") or ""))
      for k, w in kanaele.items():
         if not hasattr(w, "titel"):
            # Mac-App 0.8.7: Gerätename und Kanal statt „K1“ / device name and channel instead of "K1"
            w.titel = kanal_text(f.gid, k, name=f.eintrag.get("name") or None)
         w.schluessel = schluessel(f.nr, k)
      erg.append(Geraetesicht(f.gid, f.nr, f.eintrag.get("name") or "", co, kanaele, f.verbunden, frei, merken, mid))
   return erg


def _netz(geraete):
   """Hauptobjekt-Ersatz für empfehlung.py: kanaele = {Schlüssel: Kanal}. / stand-in main object for empfehlung."""
   kan = {}
   for g in geraete:
      for k, w in g.kanaele.items():
         kan[schluessel(g.nr, k)] = w
   return types.SimpleNamespace(kanaele=kan)


def belegt(w):
   return EMP.belegt(w)


def restzeit_s(w):
   """Geschätzte Restzeit eines Kanals in Sekunden (gesamt, sonst Schritt) oder None.
   Estimated remaining time of a channel in seconds (total, else step) or None."""
   try:
      from . import restzeit
      e = restzeit.fuer_kanal(w)
      if e and e.get("s_gesamt"):
         return int(e["s_gesamt"][1])
      if e and e.get("s_schritt"):
         return int(e["s_schritt"][1])
   except Exception:
      pass
   return None


# =========================================================================== Programme je Zweck / programs per purpose
def programm_fuer(zweck, a, co, schritt=0):
   """App-Programm (PROG_…) für Zweck und Gerät, oder (None, Grund). / app program for purpose and device."""
   b = getattr(co, "b", None)
   fam = familie(a)
   typ = _get(a, "akkutyp", AKKU_TYP_NIMH)
   try:
      erlaubt = set(b.erlaubte_programme(typ, _get(a, "chemie", ""))) if b is not None else \
         {PROG_LADEN, PROG_ENTLADEN, PROG_ENTLADEN_LADEN, PROG_TEST, PROG_REFRESH, PROG_ZYKLISCH}
   except Exception:
      erlaubt = set()

   def nimm(*kandidaten):
      """Erstes am Gerät erlaubte Programm der Kandidaten, sonst (None, Grund).
      First of the candidates that the device allows, else (None, reason)."""
      for p in kandidaten:
         if p in erlaubt:
            return p, ""
      return None, "Programm am Gerät nicht vorhanden"

   if zweck == "voll":
      return nimm(PROG_LADEN)
   if zweck == "leer_voll":
      if fam == "blei" and not ist_alc(co):
         return None, "Bleiakkus „leer und voll“ nur an ALC-Geräten (schonende Entladeschlußspannung)"
      if je_zelle(co):
         # MC3000: „Refresh“ (Laden–Entladen–Laden) ist als „test“ zugeordnet; Cycle D>C bräuchte Zyklus-Einstellungen
         # MC3000: "Refresh" is mapped to "test"; Cycle D>C would need cycle settings
         return nimm(PROG_TEST)
      return nimm(PROG_ENTLADEN_LADEN)
   if zweck in ("messen", "erstaufnahme"):
      if fam == "blei" and zweck == "erstaufnahme":
         return nimm(PROG_LADEN)                      # Blei: erst voll laden / lead: charge fully first
      return nimm(PROG_TEST, PROG_ENTLADEN_LADEN)
   if zweck == "auffrischen":
      if not ist_alc(co):
         return None, "Auffrischen nur an ALC-Geräten"
      if fam not in ("nimh", "nicd"):
         return None, "Auffrischen nur für NiCd/NiMH"
      return nimm(PROG_REFRESH)
   if zweck == "einlaufen":
      if fam not in ("nimh", "nicd"):
         return None, "Einlaufen nur für NiCd/NiMH"
      return nimm(PROG_FORMIEREN)
   if zweck == "lagern":
      if fam == "li":
         return nimm(PROG_LAGERN)
      return None, "Lagern als eigenes Programm nur für Lithium-Akkus (NiMH/Blei: voll laden)"
   if zweck == "pflege":
      kette = pflegekette(a)
      if not kette:
         return None, "keine Pflegekette empfohlen"
      p = kette[min(schritt, len(kette) - 1)]
      return nimm(p)
   return None, "unbekannter Zweck"


def pflegekette(a):
   """Erster Vorschlag der Pflegeempfehlung (Liste von Programmen) oder []. / care chain or []."""
   try:
      from . import pflege
      return list(pflege.empfehlung(_get(a, "nummer", "")).get("kette") or [])
   except Exception:
      return []


def profil_fuer(zweck, a):
   """Stromprofil je Zweck: messen/Erstaufnahme schonend (≤ 0,5 C), sonst das Profil des Akkutyps.
   current profile per purpose: gentle for measuring/first check-in, else the type's profile."""
   if zweck in ("messen", "erstaufnahme", "einlaufen", "lagern"):
      return "schonend"
   p = _get(a, "profil", "normal") or "normal"
   return "normal" if p in ("schnell", "maximal") and zweck == "leer_voll" else p


def dauer_schaetzen(prog, a, ilad, ientl):
   """Grobe Dauer in Sekunden (für die Rangfolge, nicht für die Anzeige im Lauf).
   Rough duration in seconds (for the ranking, not for the display while running)."""
   c = float(_get(a, "cnenn", 0) or 0)
   if c <= 0 or ilad <= 0:
      return None
   fam = familie(a)
   f = {"nimh": 1.4, "nicd": 1.4, "li": 1.25, "blei": 1.6}.get(fam, 1.4)
   laden = c * f / ilad * 3600.0
   entladen = (c / ientl * 3600.0) if ientl > 0 else 0.0
   if prog == PROG_LADEN:
      return laden
   if prog in (PROG_ENTLADEN,):
      return entladen
   if prog == PROG_ENTLADEN_LADEN:
      return entladen + laden
   if prog == PROG_TEST:
      return laden + entladen + laden
   if prog in (PROG_REFRESH, PROG_ZYKLISCH, PROG_FORMIEREN):
      return 3 * (laden + entladen)
   if prog == PROG_LAGERN:
      return 0.5 * max(laden, entladen)
   return laden


# =========================================================================== Bewertung / rating
def _abbild(w, a, prog, ilad, ientl):
   """Kopie des Kanals mit den geplanten Werten für start_pruefen. / channel copy with the planned values."""
   typ = _get(a, "akkutyp", AKKU_TYP_NIMH)
   zellen = int(_get(a, "zellen", 1) or 1)
   return types.SimpleNamespace(
      kanalnummer=w.kanalnummer, alc7t=getattr(w, "alc7t", None), schluessel=getattr(w, "schluessel", w.kanalnummer),
      titel=getattr(w, "titel", "Kanal %d" % w.kanalnummer), AKTyp=typ, AnzZellen=zellen,
      CNenn=float(_get(a, "cnenn", 0) or 0), ILad=float(ilad), IEntl=float(ientl),
      UMess=0.0, UNenn=zellen * dict_akku_spannung.get(typ, 1.2), Progr=prog, KanStatus=KSTAT_INAKTIV,
      AkStatus=AKSTAT_KEIN_AKKU, IRichtg=getattr(w, "IRichtg", 0), status=getattr(w, "status", STAT_ENABLED),
      Aufz=False, messwerte=[], akku_nr="")


def fuehler_sinnvoll(a):
   return familie(a) in ("nimh", "nicd") or _get(a, "akkutyp") == AKKU_TYP_LIFEPO4


def bewerten(a, zweck, geraete, schritt=0, profil=None, ausgeschaltete=None):
   """Alle Kanäle für Akku a und Zweck bewerten. Liefert dict(vorschlag, belegt_besser, alternativen, ungeeignet,
   nicht_verbunden_besser, aufforderung, aufforderung_en).
   rate all channels for battery a and purpose. Each entry: dict(gid, geraet, kanal, schluessel, titel, programm,
   programm_name, ilad, ientl, dauer_s, belegt, restzeit_s, gruende_schlechter, hinweise, nicht_verbunden,
   aufforderung, merken).
   ausgeschaltete: gemerkte eigene, nicht verbundene Geräte mitbewerten (None = Einstellung, ab Werk aus).
   ausgeschaltete: also rate remembered own devices that are not connected (None = setting, off by default)."""
   netz = _netz(geraete)
   profil = profil or profil_fuer(zweck, a)
   if ausgeschaltete is None:
      ausgeschaltete = einstellungen().get("ausgeschaltete", False)
   geeignet, ungeeignet = [], []
   for g in geraete:
      merken = getattr(g, "merken", None)
      aus = False                  # Mac-App 0.8.6: gemerktes, nicht verbundenes Gerät / remembered, not connected
      for k in sorted(g.kanaele):
         w = g.kanaele[k]
         # Mac-App 0.8.7: Titel immer „Gerätename · Kanal n“ (auch bei nur einem Gerät), dazu englisch
         # 0.8.7: title always "device name · channel n" (also with a single device), plus English
         nm = g.name if g.name and g.name != g.gid else None
         titel = kanal_text(g.gid, k, name=nm)
         eintrag = dict(gid=g.gid, geraet=g.nr, geraet_name=g.name, kanal=k, schluessel=schluessel(g.nr, k),
                        titel=titel, titel_en=kanal_text(g.gid, k, True, name=nm), hinweise=[], merken=merken,
                        nicht_verbunden=not g.verbunden)
         if merken == "leih":
            ungeeignet.append(dict(eintrag, grund="Leih- oder Testgerät (bietet der %s nicht an)" % NAME)); continue
         if not g.verbunden:
            if not (ausgeschaltete and merken == "eigen"):
               ungeeignet.append(dict(eintrag, grund="Gerät nicht verbunden")); continue
            aus = True
            eintrag.update(aufforderung=aufforderung(g.name), aufforderung_en=aufforderung(g.name, True))
         if not g.freigegeben:
            ungeeignet.append(dict(eintrag, grund="Treiber nicht freigegeben")); continue
         b = getattr(g.co, "b", None)
         typ = _get(a, "akkutyp", AKKU_TYP_NIMH)
         if b is not None and b.typ_nach_app(typ, _get(a, "chemie", "")) is None:
            ungeeignet.append(dict(eintrag, grund="Gerät kann %s nicht" % dict_akku_typ.get(typ, "?"))); continue
         prog, grund = programm_fuer(zweck, a, g.co, schritt)
         if prog is None:
            ungeeignet.append(dict(eintrag, grund=grund)); continue
         e = EMP.empfehlen(a, schluessel(g.nr, k), netz, profil)
         ilad, ientl = e["ilad"], e["ientl"]
         if ilad < 0.05 or (prog != PROG_LADEN and ientl < 0.05):
            ungeeignet.append(dict(eintrag, grund="zu wenig Strom frei (%s)" % "; ".join(e["hinweise"]))); continue
         # Startprüfung des Treibers mit den geplanten Werten; meldet sie einen zu großen Strom, den Strom in
         # kleinen Schritten senken (im Zweifel kleiner), höchstens auf 80 %.
         # driver start check with the planned values; if a current is too high, lower it in small steps (≥ 80 %).
         m = ""
         for _versuch in range(5):
            try:
               m = g.co.start_pruefen(_abbild(w, a, prog, ilad, ientl)) or ""
            except Exception as x:
               m = "Prüfung nicht möglich (%s)" % x
               break
            if not m.strip() or not any(t in m for t in ("Ladestrom", "Entladestrom", "Ladeleistung",
                                                           "Entladeleistung")) or "unter" in m:
               break
            ilad, ientl = round(ilad * 0.95 - 0.0005, 3), round(ientl * 0.95 - 0.0005, 3)
            e["hinweise"].append("Strom für die Gerätegrenze gesenkt")
         if m.strip():
            # Mac-App 0.9.3: Zeilen mit „; “ verbinden – so übersetzt der Katalog jede Zeile
            # 0.9.3: join lines with "; " so the catalogue translates each line
            ungeeignet.append(dict(eintrag, grund="; ".join(z_.strip() for z_ in m.strip().splitlines() if z_.strip()))); continue
         fuehler = k in [int(x) for x in (getattr(b, "daten", {}) or {}).get("kanaele", {}).get("fuehler", [])]
         d = dauer_schaetzen(prog, a, ilad, ientl)
         bel = False if aus else belegt(w)      # nicht verbunden: Belegung unbekannt / not connected: unknown
         eintrag.update(programm=prog, programm_name=dict_programme.get(prog, "?"), ilad=ilad, ientl=ientl,
                        profil=profil, dauer_s=d, belegt=bel, restzeit_s=restzeit_s(w) if bel else None,
                        fuehler=fuehler, je_zelle=je_zelle(g.co), alc=ist_alc(g.co),
                        akku_eingelegt=(not bel) and getattr(w, "AkStatus", 0) in (AKSTAT_AKKU_ANG, AKSTAT_AKKU_VOLL,
                                                                                  AKSTAT_AKKU_LEER),
                        u_mess=round(float(getattr(w, "UMess", 0) or 0), 3), hinweise=list(e["hinweise"]))
         geeignet.append(eintrag)

   messen = zweck in ("messen", "erstaufnahme")
   fs = fuehler_sinnvoll(a)

   def rang(x):
      # Reihenfolge der Kriterien wie im Plan: je Zelle (messen), Fühler, Dauer (auf 10 min), niedrigster Kanal;
      # Mac-App 0.8.6: bei Gleichstand geht ein verbundenes Gerät vor.
      # criteria order as planned: per cell (measuring), sensor, duration (10-min steps), lowest channel;
      # 0.8.6: on a tie a connected device wins.
      dauer = int((x["dauer_s"] or 9e9) // 600)
      return (0 if (not messen or x["je_zelle"]) else 1, 0 if (not fs or x["fuehler"]) else 1, dauer,
              1 if x.get("nicht_verbunden") else 0, x["geraet"], x["kanal"])

   geeignet.sort(key=rang)
   for x in geeignet:
      x["rang"] = rang(x)
   verb = [x for x in geeignet if not x.get("nicht_verbunden")]
   aus_liste = [x for x in geeignet if x.get("nicht_verbunden")]
   frei = [x for x in verb if not x["belegt"]]
   bester = verb[0] if verb else None
   vorschlag = frei[0] if frei else None
   erg = dict(zweck=zweck, zweck_name=ZWECKE.get(zweck, (zweck,))[0], profil=profil, vorschlag=vorschlag,
              belegt_besser=None, alternativen=[], ungeeignet=ungeeignet, alle=verb,
              nicht_verbunden_besser=None, aufforderung="", aufforderung_en="", nicht_verbunden=aus_liste)
   if bester is not None and bester["belegt"]:
      erg["belegt_besser"] = bester
   # Mac-App 0.8.6: bestes gemerktes, nicht verbundenes Gerät, wenn es besser ist als der Vorschlag (oder es gar
   # keinen gibt) / best remembered device that is off, if better than the suggestion (or there is none)
   if aus_liste and (vorschlag is None or aus_liste[0]["rang"] < vorschlag["rang"]):
      erg["nicht_verbunden_besser"] = aus_liste[0]
      erg["aufforderung"] = aus_liste[0]["aufforderung"]
      erg["aufforderung_en"] = aus_liste[0]["aufforderung_en"]
   bezug = bester or vorschlag
   if erg["nicht_verbunden_besser"] is not None and (bezug is None or erg["nicht_verbunden_besser"]["rang"] <
                                                      bezug["rang"]):
      bezug = erg["nicht_verbunden_besser"]
   for x in frei:
      if x is vorschlag and bezug is vorschlag:
         continue
      x["gruende_schlechter"] = gruende(x, bezug, messen, fs)
      erg["alternativen"].append(x)
   if vorschlag is not None and bezug is not vorschlag:
      vorschlag["gruende_schlechter"] = gruende(vorschlag, bezug, messen, fs)
   return erg


def gruende(x, bezug, messen, fs):
   """Warum ist Kanal x schlechter als bezug? / why is x worse than the reference?"""
   if bezug is None or x is bezug:
      return []
   t = []
   if messen and bezug["je_zelle"] and not x["je_zelle"]:
      t.append("mißt nicht je Zelle")
   if fs and bezug["fuehler"] and not x["fuehler"]:
      t.append("ohne Temperaturfühler")
   if x["dauer_s"] and bezug["dauer_s"] and x["dauer_s"] > bezug["dauer_s"] + 300:
      t.append("dauert %s länger" % dauer_text(x["dauer_s"] - bezug["dauer_s"]).replace("ca. ", "etwa "))
   if x["ilad"] + 1e-6 < bezug["ilad"]:
      t.append("kleinerer Ladestrom (%s statt %s A)" % (_z(x["ilad"]), _z(bezug["ilad"])))
   if not t and (x["geraet"], x["kanal"]) > (bezug["geraet"], bezug["kanal"]):
      t.append("gleichwertig, höhere Kanalnummer")
   return t


# =========================================================================== Vorschläge / suggestions
def vorschlaege(a):
   """Zwecke passend zum Akku (ohne die zwei Schnellknöpfe), mit Begründung: [dict(zweck, name, grund)].
   purposes that fit the battery (besides the two quick buttons), with reason."""
   fam = familie(a)
   nr = _get(a, "nummer", "")
   erg = []
   try:
      from .akkudb import db
      with db() as c:
         n_vorg = c.execute("SELECT COUNT(*) FROM vorgaenge WHERE nummer=?", (nr,)).fetchone()[0]
   except Exception:
      n_vorg = 0
   erst = erstaufnahme_von(nr)
   if not erst:
      erg.append(dict(zweck="erstaufnahme", grund="noch keine Erstaufnahme – Ausgangswert für die Alterung"
                      if n_vorg else "neuer Akku: Spannung, Kapazität und Vergleich mit der Herstellerangabe"))
   kette = pflegekette(a)
   if kette:
      erg.append(dict(zweck="pflege", grund="Pflegeempfehlung: " + " → ".join(dict_programme.get(p, "?") for p in kette)))
   if fam in ("nimh", "nicd") and n_vorg < 3:
      erg.append(dict(zweck="einlaufen", grund="neue NiCd/NiMH-Zellen erreichen nach dem Einlaufen ihre volle Kapazität"))
   if fam in ("nimh", "nicd"):
      erg.append(dict(zweck="auffrischen", grund="bei nachlassender Kapazität (nur ALC-Geräte)"))
   if fam == "li":
      erg.append(dict(zweck="lagern", grund="Lithium zum Lagern auf etwa 50–60 % bringen"))
   erg.append(dict(zweck="messen", grund="Kapazität schonend messen (≤ 0,5 C)"))
   for e in erg:
      e["name"] = ZWECKE[e["zweck"]][0]
   return erg


def leer_voll_hinweis(a):
   """Hinweis/Bestätigung vor „Leer und voll“: (text, bestaetigen_noetig). / note before "discharge, then charge"."""
   fam = familie(a)
   if fam == "li":
      return ("Lithium-Akkus brauchen kein Entladen – „Leer und voll“ ist nur zum Messen der Kapazität sinnvoll und "
              "kostet einen Zyklus. Trotzdem?", True)
   if fam == "blei":
      return ("Bleiakkus nicht tief entladen: das Gerät entlädt nur bis zur Entladeschlußspannung. Häufiges Entladen "
              "verkürzt die Lebensdauer.", True)
   return ("", False)


# =========================================================================== Einlegen / insertion
def spannung_pruefen(a, u, u_vorher=None):
   """Plausibilität der Leerlaufspannung vor dem Start. Liefert (ok, stufe, text); stufe "ok" | "warnung" | "fehler".
   plausibility of the rest voltage before the start; returns (ok, level, text)."""
   typ = _get(a, "akkutyp", AKKU_TYP_NIMH)
   zellen = max(1, int(_get(a, "zellen", 1) or 1))
   fam = familie(a)
   if u_vorher is not None and u_vorher > 0.3:
      return False, "fehler", "Der Kanal zeigte schon vor dem Einlegen %s V – liegt dort noch ein anderer Akku?" % _z(u_vorher)
   if u is None or u < 0.05:
      return False, "fehler", "Keine Spannung gemessen – Akku nicht eingelegt, Kontakt schlecht oder falscher Kanal."
   uz = u / zellen
   umax = dict_akku_uzelle_max.get(typ, 1.6)
   if uz > umax + 0.02:
      # andere Zellenzahl wahrscheinlicher? / different cell count more likely?
      tip = ""
      n = int(round(u / dict_akku_spannung.get(typ, 1.2)))
      if n != zellen and n > 0:
         tip = " Paßt eher zu %d Zellen – Zellenzahl prüfen." % n
      return False, "fehler", "Spannung %s V ist für %d Zelle(n) %s zu hoch (höchstens %s V).%s" % (
         _z(u), zellen, dict_akku_typ.get(typ, "?"), _z(umax * zellen), tip)
   unten = {"nimh": 0.9, "nicd": 0.9, "li": 3.0 if typ != AKKU_TYP_LIFEPO4 else 2.5, "blei": 1.9}.get(fam, 0.9)
   tief = {"nimh": 0.3, "nicd": 0.3, "li": 2.5 if typ != AKKU_TYP_LIFEPO4 else 2.0, "blei": 1.75}.get(fam, 0.3)
   if uz < tief:
      if fam == "li":
         return False, "fehler", ("Lithium-Akku tiefentladen (%s V je Zelle) – nicht laden, Brandgefahr. "
                                  "Akku aussortieren." % _z(uz))
      if fam == "blei":
         return True, "warnung", ("Bleiakku tiefentladen (%s V je Zelle) – nur mit kleinem Strom laden, "
                                  "Kapazität danach prüfen." % _z(uz))
      n = int(round(u / 1.2))
      return True, "warnung", ("Sehr niedrige Spannung (%s V je Zelle): tiefentladen oder eine Zelle defekt%s." % (
         _z(uz), "" if n == zellen else " – oder es sind weniger Zellen"))
   if uz < unten:
      return True, "warnung", "Akku ist ziemlich leer (%s V je Zelle)." % _z(uz)
   return True, "ok", "Spannung %s V paßt zu %d Zelle(n) %s." % (_z(u), zellen, dict_akku_typ.get(typ, "?"))


# =========================================================================== Erstaufnahme / first check-in
def erstaufnahme_von(nummer):
   """Gespeicherte Erstaufnahme (dict) oder None. / stored first check-in or None."""
   if not nummer:
      return None
   try:
      from .akkudb import db
      with db() as c:
         r = c.execute("SELECT erstaufnahme FROM akkus WHERE nummer=?", (nummer,)).fetchone()
      return json.loads(r[0]) if r and r[0] else None
   except Exception:
      return None


def erstaufnahme_bewerten(a, gemessen_ah=None, ri_mohm=None, u_leer=None):
   """Vergleich mit der Nennkapazität: dict(prozent, urteil, text, auffaellig). / compare with the rated capacity."""
   c = float(_get(a, "cnenn", 0) or 0)
   erg = dict(prozent=None, urteil="unbekannt", text="", auffaellig=False, gemessen_ah=gemessen_ah, ri_mohm=ri_mohm,
              u_leer=u_leer)
   if gemessen_ah and c > 0:
      p = round(100.0 * float(gemessen_ah) / c, 1)
      erg["prozent"] = p
      if p >= 90:
         erg.update(urteil="neu und gut", text="%s %% der Nennkapazität" % _z(p, 1))
      elif p >= 80:
         erg.update(urteil="in Ordnung", text="%s %% der Nennkapazität" % _z(p, 1))
      else:
         erg.update(urteil="auffällig", auffaellig=True,
                    text="nur %s %% der Nennkapazität – bei einem neuen Akku reklamieren" % _z(p, 1))
   return erg


def erstaufnahme_html(nummer):
   """Mac-App 0.7.0: Erstaufnahme als HTML-Kasten fürs Akkufenster; auffällig → gut sichtbarer Reklamationshinweis.
   "" wenn keine Erstaufnahme gespeichert ist. Mac-App 0.9.3: in der Sprache der Oberfläche.
   first check-in as an HTML box; needs attention → visible claim hint. 0.9.3: in the UI language."""
   import html as _h
   from .texte import uebersetzen as _tr
   e = erstaufnahme_von(nummer)
   if not e:
      return ""
   teile = []
   if e.get("gemessen_ah"):
      teile.append(_tr("gemessen %s Ah" % _z(e["gemessen_ah"], 3)))
   if e.get("prozent") is not None:
      teile.append(_tr("%s %% der Nennkapazität" % _z(e["prozent"], 1)))
   if e.get("ri_mohm"):
      teile.append("Ri %s mΩ" % _z(e["ri_mohm"], 0))
   if e.get("u_leer"):
      teile.append(_tr("Leerlauf %s V" % _z(e["u_leer"], 3)))
   zeit = (e.get("zeit") or "")[:10]
   if e.get("auffaellig"):
      return ("<div style='border:2px solid #d22;background:#fdecea;padding:6px;margin:4px 0'>"
              "<b style='color:#d22'>%s</b><br>%s<br><b>%s</b> %s</div>" % (
                 _h.escape(_tr("Erstaufnahme AUFFÄLLIG (%s)" % zeit)), _h.escape(" · ".join(teile)),
                 _h.escape(_tr("Bei einem neuen Akku reklamieren")),
                 _h.escape(_tr("– Rechnung und diese Messung aufheben."))))
   return ("<div style='border:1px solid #2a4;padding:6px;margin:4px 0'><b>%s</b>%s</div>"
           % (_h.escape(_tr("Erstaufnahme (%s): %s" % (zeit, e.get("urteil") or "gespeichert"))),
              ("<br>" + _h.escape(" · ".join(teile))) if teile else ""))


def erstaufnahme_speichern(nummer, werte):
   """Erstaufnahme als Ausgangswert am Akku speichern (JSON) und ins Logbuch. / store as baseline and log it."""
   from .akkudb import db, ereignis
   werte = dict(werte or {}, zeit=datetime.datetime.now().replace(microsecond=0).isoformat())
   with db() as c:
      c.execute("UPDATE akkus SET erstaufnahme=? WHERE nummer=?", (json.dumps(werte, ensure_ascii=False), nummer))
   ereignis(nummer, None, "erstaufnahme", "Erstaufnahme: %s" % (werte.get("text") or werte.get("urteil") or "gespeichert"))
   return werte


# =========================================================================== Pläne und Meldungen / plans and notes
_LOCK = threading.Lock()


def _datei():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "lotse.json")


def _lesen():
   """lotse.json lesen; fehlt oder ist sie kaputt, leerer Stand. / Read lotse.json; if missing or broken, an empty state."""
   try:
      with open(_datei(), encoding="utf-8") as f:
         d = json.load(f)
      if isinstance(d, dict):
         d.setdefault("plaene", []); d.setdefault("meldungen", [])
         return d
   except (OSError, ValueError):
      pass
   return dict(plaene=[], meldungen=[])


def _schreiben(d):
   """lotse.json schreiben – erst in eine .neu-Datei, dann umbenennen, damit ein Absturz nichts halb schreibt.
   Write lotse.json – first to a .neu file, then rename, so that a crash does not leave a half-written file."""
   p = _datei()
   os.makedirs(os.path.dirname(p), exist_ok=True)
   tmp = p + ".neu"
   with open(tmp, "w", encoding="utf-8") as f:
      json.dump(d, f, ensure_ascii=False, indent=1)
   os.replace(tmp, p)


# Mac-App 0.8.7: Rangfolge, wenn für einen Akku mehrere offene Pläne liegen (Altbestand bis 0.8.6) – der „weiteste“
# bleibt. / 0.8.7: ranking when a battery has several open plans (left over up to 0.8.6) – the most advanced stays.
_RANG = {"laeuft": 0, "frei_gemeldet": 1, "wartet_verbindung": 2, "wartet": 3}


def _aufraeumen(d):
   """Doppelte Pläne entfernen: je Akku höchstens ein offener Plan plus höchstens ein „nächster Schritt“ (der darf
   mit einem Warte-Eintrag zusammen bestehen). True, wenn etwas entfernt wurde.
   remove duplicate plans: per battery at most one open plan plus at most one "next step". True if changed."""
   alle = list(d.get("plaene") or [])
   behalten = {}
   for i, x in enumerate(alle):
      art = "naechster" if x.get("zustand") == "naechster" else "offen"
      sch = (str(x.get("nummer")), art)
      j = behalten.get(sch)
      if j is None:
         behalten[sch] = i; continue
      # besser = kleinerer Rang, bei Gleichstand der neuere (spätere) / better = lower rank, on a tie the newer one
      if _RANG.get(x.get("zustand"), 9) <= _RANG.get(alle[j].get("zustand"), 9):
         behalten[sch] = i
   neu = [x for i, x in enumerate(alle) if i in set(behalten.values())]
   if len(neu) != len(alle):
      d["plaene"] = neu
      return True
   return False


def plaene():
   """Alle gemerkten Pläne (Doppelte werden dabei aufgeräumt). / All stored plans (duplicates are cleaned up on the way)."""
   with _LOCK:
      d = _lesen()
      if _aufraeumen(d):
         _schreiben(d)
      return list(d["plaene"])


def offener_plan(nummer):
   """Mac-App 0.8.7: offener Plan eines Akkus (läuft, wartet, frei gemeldet) oder None; ein bloßer „nächster
   Schritt“ zählt nicht. / open plan of a battery or None; a mere "next step" does not count."""
   for x in plaene():
      if x.get("nummer") == nummer and x.get("zustand") not in ("naechster", "schritt_fertig", "fehler"):
         return x
   return None


def meldungen(n=50):
   with _LOCK:
      return list(_lesen()["meldungen"])[-n:]


def melden(text, nummer="", art="lotse"):
   """Meldung merken (Webseite/API/Handy) und ins Logbuch des Akkus. / store a note and log it at the battery."""
   with _LOCK:
      d = _lesen()
      d["meldungen"].append(dict(zeit=datetime.datetime.now().replace(microsecond=0).isoformat(), text=text,
                                 akku=nummer, art=art))
      d["meldungen"] = d["meldungen"][-200:]
      _schreiben(d)
   if nummer:
      try:
         from .akkudb import ereignis
         ereignis(nummer, None, "lotse", text)
      except Exception:
         pass
   for f in list(BEOBACHTER):
      try:
         f(text, nummer)
      except Exception:
         pass


BEOBACHTER = []        # fn(text, nummer) – z. B. Systemmitteilung im Programm / e.g. system notification


def schritte_fuer(zweck, a):
   """Schrittfolge eines Zwecks; Folgeschritte dürfen auf ein anderes Gerät („Umstecken“).
   step list of a purpose; follow-up steps may move to another device ("re-plug")."""
   fam = familie(a)
   if zweck == "erstaufnahme" and fam == "li":
      return ["erstaufnahme", "lagern"]
   if zweck == "pflege":
      return ["pflege:%d" % i for i in range(max(1, len(pflegekette(a))))]
   return [zweck]


def _zweck_und_schritt(s):
   """„pflege:2“ → („pflege“, 2), sonst (s, 0). / "pflege:2" → ("pflege", 2), else (s, 0) for the step."""
   if s.startswith("pflege:"):
      return "pflege", int(s.split(":")[1])
   return s, 0


def plan_anlegen(nummer, zweck, gid, kanal, benutzer="", abweichung=None, u_start=None, ri_mohm=None):
   """Plan nach „Leg los“ merken (Folgeschritte, Geschichte). u_start/ri_mohm: beim Einlegen gemessen (für die
   Erstaufnahme). / remember the plan after "go"; u_start/ri_mohm measured at insertion (for the first check-in)."""
   from .akkudb import akku
   a = akku(nummer)
   schritte = schritte_fuer(zweck, a) if a is not None else [zweck]
   p = dict(nummer=nummer, zweck=zweck, schritte=schritte, schritt=0, gid=gid, kanal=int(kanal), zustand="laeuft",
            benutzer=benutzer or "", start=datetime.datetime.now().replace(microsecond=0).isoformat(),
            abweichung=abweichung or {}, u_start=u_start, ri_mohm=ri_mohm)
   with _LOCK:
      d = _lesen()
      # Folgeschritt eines bestehenden Plans („nächster Schritt“, ggf. umgesteckt): Plan fortsetzen statt neu
      # next step of an existing plan (maybe re-plugged): continue the plan instead of starting anew
      alt = next((x for x in d["plaene"] if x.get("nummer") == nummer and x.get("zustand") == "naechster"), None)
      if alt is not None and _zweck_und_schritt(alt["schritte"][alt["schritt"]])[0] == zweck:
         p = dict(alt, gid=gid, kanal=int(kanal), zustand="laeuft", gesehen_laufen=False,
                  abweichung=abweichung or {}, schritt_start=p["start"])
         p.pop("start_neu", None)
      d["plaene"] = [x for x in d["plaene"] if x.get("nummer") != nummer] + [p]
      _schreiben(d)
   text = "%s: %s gestartet (%s)%s" % (NAME, ZWECKE.get(zweck, (zweck,))[0], kanal_text(gid, kanal),
                                           (" – abweichend vom Vorschlag: %s" % ", ".join(
                                              "%s %s" % (k, v) for k, v in abweichung.items())) if abweichung else "")
   melden(text, nummer)
   return p


def offener_schritt(nummer):
   """(zweck, schritt) des anstehenden Folgeschritts eines Plans oder None. / pending next step of a plan or None."""
   for x in plaene():
      if x.get("nummer") == nummer and x.get("zustand") == "naechster":
         return _zweck_und_schritt(x["schritte"][x["schritt"]])
   return None


def warten_anlegen(nummer, zweck, gid, kanal, verbindung=False, geraet_name="", benutzer=""):
   """„Warten mit Meldung, wenn frei“ merken. Mac-App 0.8.6: verbindung=True → warten, bis das (ausgeschaltete)
   Gerät verbunden ist; dann Meldung und der Plan geht weiter. Mac-App 0.9.3: benutzer = wer wartet (Rolle „Einfach“
   darf nur eigene Pläne abbrechen).
   remember "wait and notify when free"; 0.8.6: verbindung=True → wait until the device is connected; 0.9.3:
   benutzer = who waits (role "Simple" may abort only own plans)."""
   p = dict(nummer=nummer, zweck=zweck, schritte=[zweck], schritt=0, gid=gid, kanal=int(kanal),
            zustand="wartet_verbindung" if verbindung else "wartet",
            start=datetime.datetime.now().replace(microsecond=0).isoformat(), benutzer=benutzer or "")
   if geraet_name:
      p["geraet_name"] = geraet_name
   with _LOCK:
      d = _lesen()
      _aufraeumen(d)
      # Mac-App 0.8.7: kein zweiter offener Plan für denselben Akku (Doppeltipp, zweites Gerät) → PlanVorhanden
      # 0.8.7: no second open plan for the same battery (double tap, second device) → PlanVorhanden
      for x in d["plaene"]:
         if x.get("nummer") == nummer and x.get("zustand") not in ("naechster", "schritt_fertig", "fehler"):
            gleich = (x.get("zweck"), x.get("gid"), int(x.get("kanal", 0))) == (zweck, gid, int(kanal))
            raise PlanVorhanden(x, gleich)
      # ein Folgeschritt („nächster“) bleibt erhalten und wartet mit / a pending next step stays and waits too
      for x in d["plaene"]:
         if verbindung and x.get("nummer") == nummer and x.get("zustand") == "naechster":
            x["wartet_auf"] = gid
      d["plaene"] = [x for x in d["plaene"] if not (x.get("nummer") == nummer and x.get("zustand") in
                                                     ("wartet", "wartet_verbindung"))] + [p]
      _schreiben(d)
   if verbindung:
      wer = geraet_name or geraet_name_von(gid)
      melden("%s: Akku %s wartet, bis %s verbunden ist – %s" % (NAME, nummer, wer, aufforderung(wer)), nummer)
   else:
      melden("%s: Akku %s wartet, bis %s frei ist (Meldung, sobald frei)" % (NAME, nummer, kanal_text(gid, kanal)),
             nummer)
   return p


def plan_entfernen(nummer):
   """Alle Pläne des Akkus löschen. / Delete all plans of the battery."""
   with _LOCK:
      d = _lesen()
      d["plaene"] = [x for x in d["plaene"] if x.get("nummer") != nummer]
      _schreiben(d)


def beobachten(bild, geraete_fn=None):
   """Nach jeder Zustandsaktualisierung (zustand.Zustand.beobachter): wartende Kanäle frei → Meldung; laufender
   Schritt fertig → nächster Schritt mit Vorschlag (Umstecken) oder Ende. geraete_fn() liefert die Geräteliste für
   den Vorschlag des Folgeschritts.
   after every state update: waiting channel free → note; running step finished → next step with suggestion."""
   kan = {(g["id"], k["nr"]): k for g in bild.get("geraete", []) for k in g.get("kanaele", [])}
   verb = {g["id"]: bool(g.get("verbunden")) for g in bild.get("geraete", [])}
   # Mac-App 0.8.7: „frei“ heißt: Gerät verbunden (fehlt die Angabe, gilt es als verbunden) und Kanal läuft nicht.
   # Vorher galt ein nicht verbundenes Gerät (z. B. kurz nach dem Programmstart, Zustand 0) als frei – daher die
   # falsche Meldung „frei“, während der Kanal in Wahrheit lief.
   # 0.8.7: "free" means: device connected (missing flag = connected) and channel not running. Before, a device
   # that was not connected (e.g. right after program start, state 0) counted as free – hence the false "free".
   verb_frei = {g["id"]: g.get("verbunden", True) is not False for g in bild.get("geraete", [])}
   namen_merken(bild.get("geraete", []))
   _erst_offen_pruefen()
   with _LOCK:
      d = _lesen()
      geaendert, neu = _aufraeumen(d), []
      for p in d["plaene"]:
         # Mac-App 0.8.6: auf die Verbindung eines ausgeschalteten Geräts warten / wait for a device to connect
         if p.get("zustand") == "wartet_verbindung":
            if verb.get(p.get("gid")):
               p["zustand"] = "frei_gemeldet"; p["gemeldet"] = "verbunden"; geaendert = True
               neu.append(("verbunden", p))
            else:
               neu.append(p)
            continue
         if p.get("zustand") == "naechster" and p.get("wartet_auf") and verb.get(p["wartet_auf"]):
            p.pop("wartet_auf", None); geaendert = True
            neu.append(("verbunden_naechster", p))
            continue
         k = kan.get((p.get("gid"), int(p.get("kanal", 0))))
         if k is None:
            neu.append(p); continue
         angeschlossen = verb_frei.get(p.get("gid"), True) and k.get("statuscode", 1) != 0
         if p["zustand"] == "wartet" and angeschlossen and not k.get("laeuft"):
            p["zustand"] = "frei_gemeldet"; p["gemeldet"] = "frei"; geaendert = True
            neu.append(("frei", p))
            continue
         # Mac-App 0.8.7: gemeldeter freier Kanal ist wieder belegt – mit diesem Akku (am Gerät von Hand gestartet)
         # → der Plan läuft; mit einem anderen Akku → weiter warten.
         # 0.8.7: a channel reported free is busy again – with this battery (started by hand) → the plan runs;
         # with another battery → keep waiting.
         if p["zustand"] == "frei_gemeldet" and p.get("gemeldet") != "verbunden" and angeschlossen and k.get("laeuft"):
            geaendert = True
            if str(k.get("akku") or "") == str(p.get("nummer")):
               p["zustand"], p["gesehen_laufen"] = "laeuft", True
               neu.append(p)
            else:
               p["zustand"] = "wartet"
               neu.append(("wieder_belegt", p))
            continue
         # Mac-App 0.8.7: ohne Verbindung (Zustand 0) ist über das Ende nichts bekannt – nicht als fertig werten
         # 0.8.7: without a connection (state 0) nothing is known about the end – do not treat it as finished
         if p["zustand"] == "laeuft" and angeschlossen:
            if k.get("laeuft"):
               if not p.get("gesehen_laufen"):
                  p["gesehen_laufen"] = True; geaendert = True
            elif p.get("gesehen_laufen") and (k.get("fertig") or k.get("fehler") or not k.get("laeuft")):
               p["zustand"] = "fehler" if k.get("fehler") else "schritt_fertig"; geaendert = True
               neu.append(("fertig", p))
               continue
         neu.append(p)
      aktionen = [x for x in neu if isinstance(x, tuple)]
      d["plaene"] = [x if not isinstance(x, tuple) else x[1] for x in neu]
      if geaendert:
         _schreiben(d)
   for art, p in aktionen:
      if art in ("verbunden", "verbunden_naechster"):
         wer = p.get("geraet_name") or geraet_name(p.get("wartet_auf") or p.get("gid"))
         melden("%s: %s ist jetzt verbunden – Akku %s: Plan geht weiter, bitte im %s den Vorschlag holen und "
                "„Leg los“." % (NAME, wer, p["nummer"], NAME), p["nummer"])
         continue
      if art == "wieder_belegt":
         melden("%s: %s ist wieder belegt – Akku %s wartet weiter." % (NAME, kanal_text(p["gid"], p["kanal"]),
                                                                      p["nummer"]), p["nummer"])
         continue
      if art == "frei":
         melden("%s: %s ist frei – Akku %s kann jetzt eingelegt werden." % (NAME, kanal_text(p["gid"], p["kanal"]),
                                                                            p["nummer"]), p["nummer"])
      elif p["zustand"] == "fehler":
         melden("%s: Akku %s – Schritt mit Fehler beendet, keine Folgeschritte." % (NAME, p["nummer"]), p["nummer"])
         plan_entfernen(p["nummer"])
      else:
         _folgeschritt(p, geraete_fn)


def erstaufnahme_abschliessen(nummer, seit, u_start=None, ri_mohm=None):
   """Nach dem Meßschritt der Erstaufnahme: entnommene Kapazität aus dem letzten Vorgang seit „seit“ holen,
   bewerten, als Ausgangswert speichern und melden (auffällig → Reklamationshinweis). None, wenn der Vorgang noch
   nicht eingetragen ist. / after the measuring step: take the capacity from the latest process, rate, store, note."""
   try:
      from .akkudb import db, akku
      a = akku(nummer)
      if a is None:
         return {}
      with db() as c:
         r = c.execute("SELECT entladen FROM vorgaenge WHERE nummer=? AND ende>=? ORDER BY id DESC LIMIT 1",
                       (nummer, (seit or "")[:16].replace("T", " "))).fetchone()
   except Exception:
      return None
   if r is None:
      return None
   ah = float(r[0] or 0) or None
   w = erstaufnahme_bewerten(a, ah, ri_mohm, u_start)
   w = erstaufnahme_speichern(nummer, w)
   if w.get("auffaellig"):
      melden("%s: Akku %s – Erstaufnahme AUFFÄLLIG: %s." % (NAME, nummer, w.get("text")), nummer)
   else:
      melden("%s: Akku %s – Erstaufnahme gespeichert: %s%s." % (
         NAME, nummer, w.get("urteil"), (" (%s)" % w["text"]) if w.get("text") else ""), nummer)
   return w


def _erst_offen_pruefen():
   """Wartende Erstaufnahme-Auswertungen erneut versuchen (der Vorgang wird kurz nach dem Ende eingetragen).
   retry pending first check-in evaluations (the process is recorded shortly after the end)."""
   with _LOCK:
      d = _lesen()
      offen = d.get("erst_offen") or []
   if not offen:
      return
   rest = []
   for e in offen:
      if erstaufnahme_abschliessen(e["nummer"], e["seit"], e.get("u_start"), e.get("ri_mohm")) is None:
         e["versuche"] = int(e.get("versuche", 0)) + 1
         if e["versuche"] < 300:
            rest.append(e)
   with _LOCK:
      d = _lesen()
      d["erst_offen"] = rest
      _schreiben(d)


def _folgeschritt(p, geraete_fn):
   """Nach einem fertigen Schritt: Plan beenden oder auf den nächsten Schritt setzen und dazu einen Vorschlag melden.
   After a finished step: end the plan or move it to the next step and report a suggestion for it."""
   nr = p["nummer"]
   # Erstaufnahme-Schritt fertig → auswerten (sonst später erneut) / first check-in step done → evaluate
   if p["schritte"][p["schritt"]] == "erstaufnahme":
      if erstaufnahme_abschliessen(nr, p.get("start"), p.get("u_start"), p.get("ri_mohm")) is None:
         with _LOCK:
            d = _lesen()
            d.setdefault("erst_offen", []).append(dict(nummer=nr, seit=p.get("start"), u_start=p.get("u_start"),
                                                       ri_mohm=p.get("ri_mohm"), versuche=0))
            _schreiben(d)
   if p["schritt"] + 1 >= len(p["schritte"]):
      melden("%s: Akku %s – %s fertig." % (NAME, nr, ZWECKE.get(p["zweck"], (p["zweck"],))[0]), nr)
      plan_entfernen(nr)
      return
   # Mac-App 0.9.2: nur den eben fertigen Plan vorrücken, nicht jeden Plan derselben Akkunummer (z. B. einen
   # daneben wartenden oder schon „nächsten“ Plan – der stünde sonst einen Schritt zu weit bzw. außerhalb der Liste).
   # Mac app 0.9.2: advance only the plan that has just finished, not every plan with the same battery number
   # (e.g. a waiting or already "next" plan next to it – it would end up one step too far or beyond its list).
   with _LOCK:
      d = _lesen()
      fertig = [x for x in d["plaene"] if x.get("nummer") == nr and x.get("zustand") == "schritt_fertig"]
      gleich = [x for x in fertig if (x.get("start"), x.get("gid"), int(x.get("kanal", 0)), x.get("schritt")) ==
                (p.get("start"), p.get("gid"), int(p.get("kanal", 0)), p.get("schritt"))]
      x = (gleich or [None])[0]
      if x is None:      # inzwischen entfernt / removed meanwhile
         return
      x["schritt"] += 1; x["zustand"] = "naechster"
      p = x
      _schreiben(d)
   zweck, schritt = _zweck_und_schritt(p["schritte"][p["schritt"]])
   text = "%s: Akku %s – nächster Schritt %s." % (NAME, nr, ZWECKE.get(zweck, (zweck,))[0])
   try:
      from .akkudb import akku
      a = akku(nr)
      if a is not None and geraete_fn is not None:
         e = bewerten(a, zweck, geraete_fn(), schritt)
         v = e["vorschlag"]
         nv = e.get("nicht_verbunden_besser")
         if nv is not None:
            # Mac-App 0.8.6: besser wäre ein ausgeschaltetes eigenes Gerät – Meldung, sobald es verbunden ist
            # 0.8.6: an own device that is off would be better – note as soon as it is connected
            text += " Am besten %s: %s" % (nv["titel"], nv["aufforderung"])
            with _LOCK:
               d = _lesen()
               for x in d["plaene"]:
                  if x.get("nummer") == nr and x.get("zustand") == "naechster":
                     x["wartet_auf"], x["geraet_name"] = nv["gid"], nv.get("geraet_name") or geraet_name(nv["gid"])
               _schreiben(d)
            if v is not None:
               text += " Sonst:"
         if v is not None:
            _ziel_merken(nr, v)      # Mac-App 0.9.2: für „Am Ladegerät: … umstecken“ / for "at the charger: move"
            if (v["gid"], v["kanal"]) == (p["gid"], p["kanal"]):
               text += " Im selben Kanal bleiben (%s) und „Leg los“." % v["titel"]
            else:
               text += " Bitte umstecken nach %s (%s, %s)." % (v["titel"], v["programm_name"], dauer_text(v["dauer_s"]))
         elif nv is None:
            text += " Zur Zeit ist kein passender Kanal frei."
   except Exception:
      pass
   melden(text, nr)


# =========================================================================== Einstellungen / settings
def einstellungen():
   """dict(an, nach_scan) – Lotse ein/aus (ab Werk an, kein Netz), nach dem Scannen "vorschlaege" | "voll".
   pilot on/off (on by default, no network), after scanning "vorschlaege" | "voll"."""
   try:
      from .alcconfig import ALCCONFIG
      an = bool(ALCCONFIG.get("pyalc7t", "lotse_an", True))
      nach = ALCCONFIG.get("pyalc7t", "lotse_nach_scan", "vorschlaege")
   except Exception:
      an, nach = True, "vorschlaege"
   try:
      from . import geraetemerker
      aus = geraetemerker.ausgeschaltete_anbieten()
   except Exception:
      aus = False
   # Mac-App 0.8.6: „ausgeschaltete“ = auch gemerkte eigene, nicht verbundene Geräte anbieten (ab Werk aus)
   # 0.8.6: "ausgeschaltete" = also offer remembered own devices that are not connected (off by default)
   return dict(an=an, nach_scan=nach if nach in ("vorschlaege", "voll") else "vorschlaege", ausgeschaltete=aus)


# =========================================================================== Start im Dienst / start in the service
def einstellen_liste(w, a, prog, ilad, ientl):
   """Mac-App 0.8.5: Was am Gerät einzustellen ist, damit der Dienst (programmiert nichts) starten kann. Liste von
   dict(feld, name, name_en, wert, wert_en, text, text_en); leer = das Gerät ist schon passend eingestellt.
   0.8.5: what has to be set on the device so the service (which programs nothing) can start; empty = fits."""
   from . import api_texte as AT
   erg = []

   def dazu(feld, name, wert, wert_en=None):
      """Einen Einstellpunkt DE+EN an die Liste hängen. / Append one setting item DE+EN to the list."""
      wert_en = wert if wert_en is None else wert_en
      name_en = AT.FELDER_EN.get(name, name)
      erg.append(dict(feld=feld, name=name, name_en=name_en, wert=wert, wert_en=wert_en,
                      text="%s %s" % (name, wert), text_en="%s %s" % (name_en, wert_en)))
   s, i = _get(a, "akkutyp"), getattr(w, "AKTyp", None)
   if s != i and not (s in AKKU_TYPEN_NI and i in AKKU_TYPEN_NI):
      dazu("akkutyp", "Akkutyp", dict_akku_typ.get(s, "?"))
   s, i = int(_get(a, "zellen", 0) or 0), int(getattr(w, "AnzZellen", 0) or 0)
   if s != i:
      dazu("zellen", "Zellen", str(s))
   if prog != getattr(w, "Progr", None):
      name = dict_programme.get(prog, str(prog))
      dazu("programm", "Programm", name, AT.PROGRAMME_EN.get(name, name))
   c = float(_get(a, "cnenn", 0) or 0)
   if c and abs(float(getattr(w, "CNenn", 0) or 0) - c) > 0.01 * c + 0.001:
      dazu("cnenn", "Nennkapazität", "%s Ah" % _z(c, 3), "%.3f Ah" % c)
   if float(getattr(w, "ILad", 0) or 0) > ilad + 0.002:
      dazu("ilad", "Ladestrom höchstens", "%s A" % _z(ilad, 3), "%.3f A" % ilad)
   if prog != PROG_LADEN and float(getattr(w, "IEntl", 0) or 0) > ientl + 0.002:
      dazu("ientl", "Entladestrom höchstens", "%s A" % _z(ientl, 3), "%.3f A" % ientl)
   return erg


def einstellen_text(liste, en=False):
   """Liste aus einstellen_liste() als ein Satz ("" = nichts einzustellen). / list as one sentence."""
   if not liste:
      return ""
   if en:
      return "Please set on the device or in the program: " + ", ".join(x["text_en"] for x in liste) + "."
   return "Bitte am Gerät bzw. im Programm einstellen: " + ", ".join(x["text"] for x in liste) + "."


def dienst_start_pruefen(w, a, prog, ilad, ientl):
   """Dienst ohne Bildschirm programmiert keine Kanäle: Start nur, wenn das Gerät schon genau so eingestellt ist.
   Liefert "" (paßt) oder den Text, was am Gerät einzustellen ist.
   the headless service does not program channels: start only if the device is already set exactly like this."""
   return einstellen_text(einstellen_liste(w, a, prog, ilad, ientl))
