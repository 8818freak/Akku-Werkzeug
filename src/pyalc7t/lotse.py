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
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import json
import os
import threading
import time
import types

from .alccore import *
from . import empfehlung as EMP
from . import texte as T   # Mac-App 0.9.3.1: Texte aus dem Katalog [c_lotse] / texts from the catalogue


def _sp(en):
   """Mac-App 0.9.3.1: Sprachcode zum Schalter en. / language code for the en switch."""
   return "en" if en else "de"


# Anzeigename (Katalog c_lotse.name) / display name (catalogue c_lotse.name)
NAME = T.t("c_lotse.name", "de")
NAME_EN = T.t("c_lotse.name", "en")

# Zwecke: Schlüssel → (Anzeige DE, Anzeige EN), Texte aus dem Katalog c_lotse.zweck_<schlüssel>
# purposes: key → (display DE, display EN), texts from the catalogue c_lotse.zweck_<key>
ZWECKE = {z_: T.beide("c_lotse.zweck_" + z_) for z_ in ("voll", "leer_voll", "erstaufnahme", "messen", "pflege",
                                                        "einlaufen", "lagern", "auffrischen")}
SCHNELL = ("voll", "leer_voll")          # die zwei großen Schnellknöpfe / the two big quick buttons

FAMILIE_TEXT = {"nimh": "NiMH", "nicd": "NiCd", "li": T.t("c_lotse.familie_li", "de"),
                "blei": T.t("c_lotse.familie_blei", "de")}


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
   return "ca. %d h %02d min" % (h, m) if h < 48 else T.t("c_lotse.dauer_tage", "de") % int(round(h / 24.0))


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
   return T.t("c_lotse.aufforderung", _sp(en)) % name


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
   return T.t("c_lotse.geraet_n", _sp(en)) % n if n else T.t("c_lotse.geraet", _sp(en))


geraet_name_von = geraet_name          # Alias für Stellen mit gleichnamigem Parameter / alias where a parameter shadows it


def kanal_text(gid, kanal, en=False, name=None):
   """„ALC 7000 Expert · Kanal 1“ bzw. „ALC 7000 Expert · channel 1“. / device name and channel."""
   try:
      k = int(kanal)
   except (TypeError, ValueError):
      k = 0
   return T.t("c_lotse.kanal_text", _sp(en)) % (name or geraet_name(gid, en), k)


# Planzustände als klare Sätze: wartende Pläne nennen die Wartebedingung („wartet, bis …“), nicht einen Zustand.
# plan states as clear sentences: waiting plans name the condition ("waiting until …"), not a state.
def plan_status(p, en=False):
   """Ein Satz zum Plan, z. B. „wartet, bis ALC 7000 Expert · Kanal 1 frei ist“. / one sentence about the plan."""
   zu = p.get("zustand", "")
   kt = kanal_text(p.get("gid"), p.get("kanal"), en)
   name = p.get("geraet_name") or geraet_name(p.get("gid"), en)
   sp = _sp(en)
   if zu == "laeuft":
      return T.t("c_lotse.st_laeuft", sp) % kt
   if zu == "wartet":
      return T.t("c_lotse.st_wartet", sp) % kt
   if zu == "wartet_verbindung":
      return T.t("c_lotse.st_wartet_verbindung", sp) % name
   if zu == "frei_gemeldet":
      if p.get("gemeldet") == "verbunden":
         return T.t("c_lotse.st_verbunden", sp) % name
      return T.t("c_lotse.st_frei", sp) % kt
   if zu == "naechster":
      try:
         zweck, _s = _zweck_und_schritt(p["schritte"][p["schritt"]])
      except (KeyError, IndexError, TypeError, ValueError):
         zweck = p.get("zweck", "")
      zn = ZWECKE.get(zweck, (zweck, zweck))[1 if en else 0]
      if p.get("wartet_auf"):
         wer = p.get("geraet_name") or geraet_name(p["wartet_auf"], en)
         return T.t("c_lotse.st_naechster_verbindung", sp) % (zn, wer)
      if p.get("ziel_belegt"):
         # Mac-App 0.9.3.1: vorgesehener Zielkanal belegt, kein anderer frei / target busy, no other free
         return T.t("c_lotse.st_naechster_belegt", sp) % zn
      return T.t("c_lotse.st_naechster", sp) % zn
   if zu == "schritt_fertig":
      return T.t("c_lotse.st_schritt_fertig", sp)
   if zu == "fehler":
      return T.t("c_lotse.st_fehler", sp)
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
               x.pop("ziel_belegt", None)      # Mac-App 0.9.3.1
         _schreiben(d)
   except Exception:
      _plog.exception("_ziel_merken: Ziel im Ladeplan wird nicht gespeichert")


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
      _plog.debug("_geraet_anzeige: Anzeigename, Rückfall auf gid", exc_info=True)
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
   elif zu == "naechster" and p.get("ziel_belegt"):
      return None          # Mac-App 0.9.3.1: noch kein freier Zielkanal – nichts am Gerät / no free target yet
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
   # Mac-App 0.9.3.1: Tiefentlade-/Kontakt-Hinweis (neue Felder) / deep-discharge note (new fields)
   if p.get("spannung_hinweis") and p["spannung_hinweis"] != "einlegen":
      try:
         from . import texte as _TX
         q["spannung_hinweis_en"] = _TX.uebersetzen(p["spannung_hinweis"], "en")
         if p.get("auffrischen_alternative"):
            q["auffrischen_alternative_en"] = _TX.uebersetzen(p["auffrischen_alternative"], "en")
      except Exception:
         _plog.debug("plan_api: Plantexte", exc_info=True)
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
      schl = "c_lotse.plan_gleich" if gleich else "c_lotse.plan_offen"
      de = T.t(schl, "de") % (nr, plan_status(p))
      en = T.t(schl, "en") % (nr, plan_status(p, True))
      self.text, self.text_en = de, en
      super().__init__(de)


def _merkstatus(modell, port, sn):
   """Merk-Status des Geräts aus dem Gerätemerker; bei Fehler (None, None).
   Remembered status of the device from the device memory; on error (None, None)."""
   try:
      from . import geraetemerker
      return geraetemerker.status(modell, port, sn)
   except Exception:
      _plog.debug("_merkstatus: Merkstatus", exc_info=True)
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
               _plog.warning("aus_dienst: Gerät lässt sich nicht öffnen, ohne Hinweis", exc_info=True)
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


def fertig(w):
   """DE: Mac-App 0.9.3.1: aktiver Kanal mit sicher beendetem Vorgang (Erhaltungsladung/Entladeende), siehe
   empfehlung.fertig – gilt für den Lotsen als frei, der Start muß ihn aber erst beenden.
   EN: 0.9.3.1: active channel whose run has surely ended (trickle charge/end of discharge), see empfehlung.fertig –
   free for the pilot, but the start has to end it first."""
   return EMP.fertig(w)


# DE: Mac-App 0.9.3.1: Hinweis am Kanaleintrag, wenn der Vorgang fertig ist, der Kanal aber noch läuft (Katalog
#     [lotse0931], Englisch über die Rückwärtssuche bzw. api_texte). / EN: note on the channel entry when the run has
#     finished but the channel is still active (catalogue [lotse0931], English via reverse lookup or api_texte).
FERTIG_HINWEIS = {AKSTAT_AKKU_VOLL: T.t("lotse0931.h_erhaltung", "de"),
                  AKSTAT_AKKU_LEER: T.t("lotse0931.h_entladen", "de")}


def fertig_ablehnung(w):
   """DE: Mac-App 0.9.3.1: Ablehnungstext für einen Start über die Schnittstelle auf einem fertigen, noch aktiven
   Kanal – dort wird nicht von selbst gestoppt. / EN: 0.9.3.1: refusal text for a start via the interface on a
   finished but still active channel – nothing is stopped there by itself."""
   titel = getattr(w, "titel", None) or T.t("c_alckanal.kanal_n", "de") % getattr(w, "kanalnummer", 0)
   if getattr(w, "AkStatus", 0) == AKSTAT_AKKU_LEER:
      return T.t("lotse0931.ab_entladen", "de") % titel
   return T.t("lotse0931.ab_erhaltung", "de") % titel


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
      _plog.debug("restzeit_s: Restzeit, im Takt", exc_info=True)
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
      _plog.warning("programm_fuer: erlaubte Programme leer", exc_info=True)
      erlaubt = set()
   # Mac-App 0.9.4: an einem steuerbaren Gerät nie ein Programm mit nur_am_geraet = true (geht nur am Gerät; dafür
   # bietet der Lotse ausschließlich die Handeingabe an). / 0.9.4: on a controllable device never a program marked
   # nur_am_geraet (works on the device only; the pilot offers manual entry only).
   if b is not None and erlaubt:
      try:
         from . import funktionen as _FN, merkmale as _MK, programmnamen as _PN
         if _MK.angebunden(b):
            erlaubt = {p for p in erlaubt if not _FN.nur_am_geraet(b, _PN.SCHLUESSEL.get(p))}
      except Exception:
         _plog.warning("programm_fuer: nur_am_geraet nicht geprüft", exc_info=True)

   def nimm(*kandidaten):
      """Erstes am Gerät erlaubte Programm der Kandidaten, sonst (None, Grund).
      First of the candidates that the device allows, else (None, reason)."""
      for p in kandidaten:
         if p in erlaubt:
            return p, ""
      return None, T.t("c_lotse.programm_fehlt", "de")

   if zweck == "voll":
      return nimm(PROG_LADEN)
   if zweck == "leer_voll":
      if fam == "blei" and not ist_alc(co):
         return None, T.t("c_lotse.blei_nur_alc", "de")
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
         return None, T.t("c_lotse.auffrischen_nur_alc", "de")
      if fam not in ("nimh", "nicd"):
         return None, T.t("c_lotse.auffrischen_nur_ni", "de")
      return nimm(PROG_REFRESH)
   if zweck == "einlaufen":
      if fam not in ("nimh", "nicd"):
         return None, T.t("c_lotse.einlaufen_nur_ni", "de")
      return nimm(PROG_FORMIEREN)
   if zweck == "lagern":
      if fam == "li":
         return nimm(PROG_LAGERN)
      return None, T.t("c_lotse.lagern_nur_li", "de")
   if zweck == "pflege":
      kette = pflegekette(a)
      if not kette:
         return None, T.t("c_lotse.keine_pflegekette", "de")
      p = kette[min(schritt, len(kette) - 1)]
      return nimm(p)
   return None, T.t("c_lotse.zweck_unbekannt", "de")


def pflegekette(a):
   """Erster Vorschlag der Pflegeempfehlung (Liste von Programmen) oder []. / care chain or []."""
   try:
      from . import pflege
      return list(pflege.empfehlung(_get(a, "nummer", "")).get("kette") or [])
   except Exception:
      _plog.debug("pflegekette: Pflegekette leer", exc_info=True)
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
      titel=getattr(w, "titel", T.t("c_alckanal.kanal_n", "de") % w.kanalnummer), AKTyp=typ, AnzZellen=zellen,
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
   _STUFE = {}           # Mac-App 0.9.3.1: id(eintrag) → Stufe, kein neues Feld / no new field
   _PAAR = {}            # Mac-App 0.9.3.1: id(eintrag) → (gid, Kanalpaar, Titel, Partnertitel), beide fertig / both finished
   _W = {}               # Mac-App 0.9.3.1: id(eintrag) → (Kanalobjekt, Gerät, fertig) / (channel object, device, finished)
   _VORZUG = {}          # Mac-App 0.9.3.1: id(eintrag) → Sortierschlüssel im gleichwertigen Paar / key in an equal pair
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
            ungeeignet.append(dict(eintrag, grund=T.t("c_lotse.leihgeraet", "de") % NAME)); continue
         if not g.verbunden:
            if not (ausgeschaltete and merken == "eigen"):
               ungeeignet.append(dict(eintrag, grund=T.t("c_lotse.nicht_verbunden", "de"))); continue
            aus = True
            eintrag.update(aufforderung=aufforderung(g.name), aufforderung_en=aufforderung(g.name, True))
         if not g.freigegeben:
            ungeeignet.append(dict(eintrag, grund=T.t("c_lotse.treiber_gesperrt", "de"))); continue
         b = getattr(g.co, "b", None)
         typ = _get(a, "akkutyp", AKKU_TYP_NIMH)
         if b is not None and b.typ_nach_app(typ, _get(a, "chemie", "")) is None:
            ungeeignet.append(dict(eintrag, grund=T.t("c_lotse.geraet_kann_nicht", "de") % dict_akku_typ.get(typ, "?")))
            continue
         prog, grund = programm_fuer(zweck, a, g.co, schritt)
         if prog is None:
            ungeeignet.append(dict(eintrag, grund=grund)); continue
         e = EMP.empfehlen(a, schluessel(g.nr, k), netz, profil)
         ilad, ientl = e["ilad"], e["ientl"]
         if ilad < 0.05 or (prog != PROG_LADEN and ientl < 0.05):
            ungeeignet.append(dict(eintrag, grund=T.t("c_lotse.zu_wenig_strom", "de") % "; ".join(e["hinweise"])))
            continue
         # Startprüfung des Treibers mit den geplanten Werten; meldet sie einen zu großen Strom, den Strom in
         # kleinen Schritten senken (im Zweifel kleiner), höchstens auf 80 %.
         # driver start check with the planned values; if a current is too high, lower it in small steps (≥ 80 %).
         m = ""
         for _versuch in range(5):
            try:
               m = g.co.start_pruefen(_abbild(w, a, prog, ilad, ientl)) or ""
            except Exception as x:
               m = T.t("c_lotse.pruefung_unmoeglich", "de") % x
               break
            # Suchwörter in der (deutschen) Meldung der Treiberprüfung / search words in the driver check message
            if not m.strip() or not ("Ladestrom" in m or "Entladestrom" in m or "Ladeleistung" in m
                                     or "Entladeleistung" in m) or "unter" in m:
               break
            ilad, ientl = round(ilad * 0.95 - 0.0005, 3), round(ientl * 0.95 - 0.0005, 3)
            e["hinweise"].append(T.t("c_lotse.strom_gesenkt", "de"))
         if m.strip():
            # Mac-App 0.9.3: Zeilen mit „; “ verbinden – so übersetzt der Katalog jede Zeile
            # 0.9.3: join lines with "; " so the catalogue translates each line
            ungeeignet.append(dict(eintrag, grund="; ".join(z_.strip() for z_ in m.strip().splitlines() if z_.strip()))); continue
         fuehler = k in [int(x) for x in (getattr(b, "daten", {}) or {}).get("kanaele", {}).get("fuehler", [])]
         d = dauer_schaetzen(prog, a, ilad, ientl)
         # DE: Mac-App 0.9.3.1: ein fertiger Kanal (Erhaltungsladung/Entladeende) ist nicht belegt – der alte Akku
         #     steckt aber noch: Hinweis statt „Akku eingelegt“. / EN: 0.9.3.1: a finished channel (trickle charge/
         #     end of discharge) is not busy – but the old battery is still inserted: a note instead of "inserted".
         fe = False if aus else fertig(w)
         bel = False if aus else (belegt(w) and not fe)   # nicht verbunden: Belegung unbekannt / not connected: unknown
         if fe:
            e["hinweise"].append(FERTIG_HINWEIS.get(getattr(w, "AkStatus", 0), FERTIG_HINWEIS[AKSTAT_AKKU_VOLL]))
         # DE: Mac-App 0.9.3.1: gemeinsame Endstufe (Gerätebeschreibung endstufen_paare, z. B. ALC 7000 1/2):
         #     lädt der Partner wirklich, wartet dieser Kanal (belegt, frei mit der Restzeit des Partners). Ist der
         #     Partner fertig, wird er vor dem Start beendet (Rückfrage im Fenster) – der Kanal ist dann frei, aber
         #     hinten eingereiht. Stufe für die Reihenfolge: 0 frei, 1 selbst fertig (erst beenden), 2 Partner fertig
         #     bzw. beide fertig bzw. vom fertigen Nachbarn im Strom gekürzt.
         # EN: 0.9.3.1: shared output stage (device description endstufen_paare, e.g. ALC 7000 1/2): if the partner
         #     really charges, this channel waits (busy, free with the partner's remaining time). If the partner has
         #     finished, it is ended before the start (question in the window) – the channel is then free but ranked
         #     behind. Level for the order: 0 free, 1 finished itself (end first), 2 partner finished or both
         #     finished or current cut by a finished neighbour.
         partner, part_art = (None, None) if aus else EMP.ladeteil_lage(w, g.co, g.kanaele)
         rest = restzeit_s(w) if bel else None
         stufe = 1 if fe else 0
         if part_art == "laeuft":
            e["hinweise"].append(EMP.ladeteil_text(w, partner, "laeuft"))
            rest = rest if bel else restzeit_s(partner)
            bel = True
         elif part_art == "fertig":
            stufe = 2
            if fe:
               e["hinweise"].append(EMP.LADETEIL_TEXT["beide"] % ((EMP._titel(w),) + (EMP._titel(partner),) * 2))
               _PAAR[id(eintrag)] = (g.gid, tuple(sorted((k, getattr(partner, "kanalnummer", 0)))),
                                     EMP._titel(w), EMP._titel(partner))
            else:
               e["hinweise"].append(EMP.ladeteil_text(w, partner, "h"))
         elif not aus and e.get("gekuerzt"):
            nb = EMP._nachbar(netz, schluessel(g.nr, k))[0]
            if nb is not None and fertig(nb):
               stufe = 2
         # Mac-App 0.9.3.1: dieser Akku steckt laut Zuordnung hier, Spannung auffällig niedrig → Hinweis je Chemie
         # 0.9.3.1: this battery is assigned here and its voltage is conspicuously low → note per chemistry
         if not aus and _kanal_akku(w) == str(_get(a, "nummer", "") or "") and _kanal_akku(w):
            try:
               h = tiefentladen_hinweis(a, float(getattr(w, "UMess", 0) or 0), zweck)
            except Exception:
               _plog.debug("bewerten: Tiefentlade-Hinweis", exc_info=True)
               h = None
            if h is not None:
               e["hinweise"].append(h[1])
         _STUFE[id(eintrag)] = stufe
         _W[id(eintrag)] = (w, g, fe)       # Mac-App 0.9.3.1: für gleichwertige Paare / for equivalent pairs
         eintrag.update(programm=prog, programm_name=dict_programme.get(prog, "?"), ilad=ilad, ientl=ientl,
                        profil=profil, dauer_s=d, belegt=bel, restzeit_s=rest, vorgang_fertig=bool(fe),
                        fuehler=fuehler, je_zelle=je_zelle(g.co), alc=ist_alc(g.co),
                        akku_eingelegt=(not bel) and (not fe) and getattr(w, "AkStatus", 0) in (AKSTAT_AKKU_ANG, AKSTAT_AKKU_VOLL,
                                                                                  AKSTAT_AKKU_LEER),
                        u_mess=round(float(getattr(w, "UMess", 0) or 0), 3), hinweise=list(e["hinweise"]))
         # Mac-App 0.9.4: neutraler Programmname mit Bezeichnung am Gerät (DE + EN, nur ergänzt)
         # 0.9.4: neutral program name with the device's name (DE + EN, added only)
         try:
            from . import programmnamen as _PN094
            _b094 = getattr(g.co, "b", None)
            eintrag.update(programm_anzeige=_PN094.anzeige(_b094, prog, "de"),
                           programm_anzeige_en=_PN094.anzeige(_b094, prog, "en"))
         except Exception:
            _plog.debug("bewerten: Programmname", exc_info=True)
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

   def ordnung(x):
      # DE: Mac-App 0.9.3.1: zuerst die Stufe (frei vor fertig vor dem dadurch blockierten/gekürzten Partner), dann
      #     der Rang wie bisher; ohne fertige Kanäle ist die Stufe überall 0. Das Feld „rang“ bleibt unverändert.
      # EN: 0.9.3.1: the level first (free before finished before the partner blocked/limited by it), then the rank
      #     as before; without finished channels the level is 0 everywhere. The field "rang" stays unchanged.
      if id(x) in _VORZUG:
         return _VORZUG[id(x)]
      return (_STUFE.get(id(x), 0),) + tuple(x["rang"]) + (0,)

   for x in geeignet:
      x["rang"] = rang(x)
   _gleichwertig(a, geeignet, _W, _STUFE, _VORZUG)
   geeignet.sort(key=ordnung)
   # DE: Mac-App 0.9.3.1: sind beide Kanäle einer Endstufe fertig, wird nur der erste (bessere) angeboten; der andere
   #     gilt als belegt mit Hinweis. / EN: 0.9.3.1: if both channels of an output stage are finished, only the first
   #     (better) one is offered; the other counts as busy, with a note.
   angeboten = {}
   for x in geeignet:
      p = _PAAR.get(id(x))
      if p is None:
         continue
      if p[:2] not in angeboten:
         angeboten[p[:2]] = x
         continue
      x["belegt"], x["restzeit_s"], x["akku_eingelegt"] = True, None, False
      x["hinweise"] = [h for h in x["hinweise"] if not h.startswith(p[2] + " und ")] + [
         EMP.LADETEIL_TEXT["beide_anderer"] % (p[2], p[3], p[3])]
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
   # Mac-App 0.9.3.1 (Mathias): immer der beste Kanal für die Aufgabe zuerst, egal ob das Gerät an oder aus ist – der
   #   Vergleich mit dem ausgeschalteten Gerät geht nur nach dem Rang (nicht nach frei/fertig, das ist dort unbekannt).
   # 0.9.3.1: always the best channel for the task first, whether the device is on or off – the comparison with the
   #   switched-off device goes by rank only (not free/finished, which is unknown there).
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


# DE: Mac-App 0.9.3.1 (Mathias 28.12.2026): Kanäle mit gemeinsamer Endstufe (endstufen_paare) bzw. gemeinsamer
#     Stromgrenze (Treiber nachbar, z. B. ALC 7000 Kanal 3/4) sind gleichwertig. Ist einer davon fertig (Erhaltungs-
#     ladung) oder steckt der Akku schon in einem davon, bekommen beide dieselbe Stufe, und es gewinnt: der Kanal, in
#     dem der Akku laut Zuordnung schon steckt, sonst der fertige Kanal (dann wird nichts unnötig umgesteckt). Der
#     Vorschlag nennt beide und gleich den Entnahmehinweis. Texte im Katalog [lotse0931] (Rückwärtssuche).
# EN: 0.9.3.1: channels sharing an output stage (endstufen_paare) or a current limit (driver nachbar, e.g. ALC 7000
#     channels 3/4) are equivalent. If one of them has finished (trickle charge) or the battery already sits in one of
#     them, both get the same level and the winner is: the channel holding the battery according to the assignment,
#     else the finished channel (nothing is re-plugged needlessly). The suggestion names both and gives the removal
#     note right away. Texts in the catalogue [lotse0931] (reverse lookup).
# Mac-App 0.9.3.1: (art, fall) → deutsche Vorlage aus dem Katalog lotse0931.paar_<art>_<fall> / German template
PAAR_TEXT = {(a_, f_): T.t("lotse0931.paar_" + a_ + "_" + f_, "de") for a_ in ("endstufe", "strom")
             for f_ in ("voll", "leer", "voll_ohne", "leer_ohne", "steckt")}


def _kanal_akku(w):
   """DE: Akku, der laut Zuordnung bzw. Anzeige im Kanal steckt, oder "". / EN: battery in the channel or ""."""
   return str(getattr(w, "akku_nr", "") or getattr(w, "akku_anzeige", "") or "")


def _partnerkanal(g, k):
   """DE: (Partnerkanal, Art "endstufe"/"strom") oder (None, None). / EN: (partner channel, kind) or (None, None)."""
   co = getattr(g, "co", None)
   try:
      f = getattr(co, "endstufen_paar", None)
      p = f(k) if f is not None else None
      if p and p != k:
         return int(p), "endstufe"
      f = getattr(co, "nachbar", None)
      nb = f(k) if f is not None else None
      if nb and nb[0] and nb[0] != k:
         return int(nb[0]), "strom"
   except Exception:
      _plog.debug("_partnerkanal: Endstufenpaar", exc_info=True)
   return None, None


def _gleichwertig(a, geeignet, W, STUFE, VORZUG):
   """DE: Gleichwertige Paare ordnen und beschriften (siehe PAAR_TEXT). Ändert VORZUG (Sortierschlüssel) und die
   Hinweise des bevorzugten Eintrags; keine neuen Felder. / EN: order and label equivalent pairs (see PAAR_TEXT).
   Changes VORZUG (sort keys) and the notes of the preferred entry; no new fields."""
   nummer = str(_get(a, "nummer", "") or "")
   nach = {(x["gid"], int(x["kanal"])): x for x in geeignet if not x.get("nicht_verbunden") and id(x) in W}
   erledigt = set()
   for (gid, k), x in sorted(nach.items()):
      if (gid, k) in erledigt:
         continue
      w, g, fe = W[id(x)]
      pk, art = _partnerkanal(g, k)
      y = nach.get((gid, pk)) if pk else None
      if y is None:
         continue
      erledigt.update({(gid, k), (gid, pk)})
      wy, _gy, fey = W[id(y)]
      if x["belegt"] and y["belegt"]:
         continue
      steckt = [z for z, ww in ((x, w), (y, wy)) if nummer and _kanal_akku(ww) == nummer]
      fertige = [(z, ww) for z, ww, f_ in ((x, w, fe), (y, wy, fey)) if f_]
      if not steckt and not fertige:
         continue
      # Stromgrenze (gleichzeitig): den fertigen Nachbarn nur vorziehen, wenn er den anderen wirklich kürzt (Stufe 2)
      # current limit (simultaneous): prefer the finished neighbour only if it really cuts the other one (level 2)
      if art == "strom" and not steckt and max(STUFE.get(id(x), 0), STUFE.get(id(y), 0)) < 2:
         continue
      if steckt:
         bevorzugt = steckt[0]
      else:
         bevorzugt = fertige[0][0]
      anderer = y if bevorzugt is x else x
      if bevorzugt["belegt"] and not anderer["belegt"]:
         continue       # bevorzugter Kanal läuft wirklich – nichts umstellen / preferred one really runs
      stufe = min(STUFE.get(id(x), 0), STUFE.get(id(y), 0))
      rg = tuple(min(x["rang"], y["rang"]))
      VORZUG[id(bevorzugt)] = (stufe,) + rg + (0,)
      VORZUG[id(anderer)] = (stufe,) + rg + (1,)
      t1, t2 = sorted((EMP._titel(w), EMP._titel(wy)), key=lambda t: t)
      if fertige:
         zf, wf = fertige[0]
         leer = getattr(wf, "AkStatus", 0) == AKSTAT_AKKU_LEER
         akk = _kanal_akku(wf)
         if akk:
            text = PAAR_TEXT[(art, "leer" if leer else "voll")] % (t1, t2, EMP._titel(wf), akk)
         else:
            text = PAAR_TEXT[(art, "leer_ohne" if leer else "voll_ohne")] % (t1, t2, EMP._titel(wf))
      else:
         text = PAAR_TEXT[(art, "steckt")] % (t1, t2, nummer, EMP._titel(W[id(bevorzugt)][0]))
      bevorzugt["hinweise"] = [text] + [h for h in bevorzugt["hinweise"] if h != text]   # Paarhinweis zuerst / first


def gruende(x, bezug, messen, fs):
   """Warum ist Kanal x schlechter als bezug? / why is x worse than the reference?"""
   if bezug is None or x is bezug:
      return []
   t = []
   if messen and bezug["je_zelle"] and not x["je_zelle"]:
      t.append(T.t("c_lotse.nicht_je_zelle", "de"))
   if fs and bezug["fuehler"] and not x["fuehler"]:
      t.append(T.t("c_lotse.ohne_fuehler", "de"))
   if x["dauer_s"] and bezug["dauer_s"] and x["dauer_s"] > bezug["dauer_s"] + 300:
      t.append(T.t("c_lotse.dauert_laenger", "de") % dauer_text(x["dauer_s"] - bezug["dauer_s"]).replace("ca. ", "etwa "))
   if x["ilad"] + 1e-6 < bezug["ilad"]:
      t.append(T.t("c_lotse.kleinerer_strom", "de") % (_z(x["ilad"]), _z(bezug["ilad"])))
   if not t and (x["geraet"], x["kanal"]) > (bezug["geraet"], bezug["kanal"]):
      t.append(T.t("c_lotse.hoehere_nummer", "de"))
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
      erg.append(dict(zweck="erstaufnahme", grund=T.t("c_lotse.grund_erstaufnahme" if n_vorg
                                                      else "c_lotse.grund_neuer_akku", "de")))
   kette = pflegekette(a)
   from . import programmnamen as _PN094     # Mac-App 0.9.4: neutrale Programmnamen / neutral program names
   if kette:
      erg.append(dict(zweck="pflege", grund=T.t("c_lotse.grund_pflege", "de") % " → ".join(
         _PN094.neutral(p, "de") for p in kette)))     # Mac-App 0.9.4: neutrale Namen / neutral names
   if fam in ("nimh", "nicd") and n_vorg < 3:
      erg.append(dict(zweck="einlaufen", grund=T.t("c_lotse.grund_einlaufen", "de")))
   if fam in ("nimh", "nicd"):
      erg.append(dict(zweck="auffrischen", grund=T.t("c_lotse.grund_auffrischen", "de")))
   if fam == "li":
      erg.append(dict(zweck="lagern", grund=T.t("c_lotse.grund_lagern", "de")))
   erg.append(dict(zweck="messen", grund=T.t("c_lotse.grund_messen", "de")))
   for e in erg:
      e["name"] = ZWECKE[e["zweck"]][0]
   return erg


def leer_voll_hinweis(a):
   """Hinweis/Bestätigung vor „Leer und voll“: (text, bestaetigen_noetig). / note before "discharge, then charge"."""
   fam = familie(a)
   if fam == "li":
      return (T.t("c_lotse.leer_voll_li", "de"), True)
   if fam == "blei":
      return (T.t("c_lotse.leer_voll_blei", "de"), True)
   return ("", False)


# =========================================================================== Einlegen / insertion
def tief_grenze(a):
   """DE: Spannung je Zelle, unter der ein Akku als tiefentladen gilt (eine Stelle für spannung_pruefen und den
   Tiefentlade-Hinweis). / EN: voltage per cell below which a battery counts as deeply discharged."""
   typ = _get(a, "akkutyp", AKKU_TYP_NIMH)
   return {"nimh": 0.3, "nicd": 0.3, "li": 2.5 if typ != AKKU_TYP_LIFEPO4 else 2.0, "blei": 1.75}.get(familie(a), 0.3)


# DE: Mac-App 0.9.3.1 (Mathias 28.12.2026): kein Akku erkannt bzw. Spannung unter der Tiefentlade-Grenze – Hinweis je
#     Chemie. NiCd/NiMH: vielleicht tiefentladen oder schlechter Kontakt → prüfen; steckt er, wäre Auffrischen besser
#     (Plan umstellbar). Lithium und Blei: nie zum Laden raten. Texte im Katalog [lotse0931] (Rückwärtssuche).
# EN: 0.9.3.1: no battery detected or voltage below the deep-discharge limit – note per chemistry. NiCd/NiMH: maybe
#     deeply discharged or bad contact → check; if inserted, refreshing would be better (plan can be switched).
#     Lithium and lead: never advise charging. Texts in the catalogue [lotse0931] (reverse lookup).
# Mac-App 0.9.3.1: art → deutsche Vorlage aus dem Katalog lotse0931.tief_<art> / kind → German template
TIEF_TEXT = {a_: T.t("lotse0931.tief_" + a_, "de") for a_ in ("auffrischen", "kontakt", "nicht_laden", "blei")}


def tiefentladen_hinweis(a, u, zweck=""):
   """DE: (art, text) oder None, wenn die Spannung u (V, ganzer Akku; None = nichts gemessen) unter der Tiefentlade-
   Grenze liegt. art: "auffrischen" (NiCd/NiMH, Plan auf Auffrischen umstellbar), "kontakt" (NiCd/NiMH, Zweck ist
   schon Auffrischen), "nicht_laden" (Lithium), "blei" (Blei).
   EN: (kind, text) or None if voltage u is below the deep-discharge limit (see kinds above)."""
   if a is None:
      return None
   zellen = max(1, int(_get(a, "zellen", 1) or 1))
   if u is not None and float(u) / zellen >= tief_grenze(a):
      return None
   nr = str(_get(a, "nummer", "") or "?")
   fam = familie(a)
   if fam == "li":
      return "nicht_laden", TIEF_TEXT["nicht_laden"] % nr
   if fam == "blei":
      return "blei", TIEF_TEXT["blei"] % nr
   if zweck == "auffrischen":
      return "kontakt", TIEF_TEXT["kontakt"] % nr
   return "auffrischen", TIEF_TEXT["auffrischen"] % (nr, ZWECKE.get(zweck, (zweck or "?",))[0])


def auffrischen_alternativen(a, geraete, gid=None, kanal=None):
   """DE: Mac-App 0.9.3.1 (Mathias): welcher Kanal fürs Auffrischen paßt – normale Lotse-Bewertung über alle Geräte
   (auch gemerkte, ausgeschaltete: „Gerät aus“). Der jetzige Kanal heißt „hier“; kann er das Programm nicht, stehen
   nur die anderen da. Satz „Besser Auffrischen – geht auf … oder …“ bzw. „… – zur Zeit kein passender Kanal“.
   EN: 0.9.3.1: which channel suits refreshing – normal pilot rating over all devices (also remembered switched-off
   ones: "device off"). The current channel is called "here"; if it cannot run the program only the others are
   listed."""
   try:
      e = bewerten(a, "auffrischen", geraete, ausgeschaltete=True)
   except Exception:
      _plog.debug("auffrischen_alternativen: Auffrischen-Alternativen", exc_info=True)
      e = None
   teile, gesehen = [], set()
   kandidaten = []
   if e is not None:
      kandidaten = [x for x in list(e.get("alle") or []) + list(e.get("nicht_verbunden") or [])]
   hier = next((x for x in kandidaten if x["gid"] == gid and int(x["kanal"]) == int(kanal or 0)), None)
   reihe = ([hier] if hier is not None else []) + [x for x in kandidaten if x is not hier]
   for x in reihe:
      sch = (x["gid"], int(x["kanal"]))
      if sch in gesehen:
         continue
      gesehen.add(sch)
      if x is hier:
         zusatz = "z_hier"
      elif x.get("nicht_verbunden"):
         zusatz = "z_aus"
      elif x.get("belegt"):
         zusatz = "z_belegt"
      elif x.get("vorgang_fertig"):
         zusatz = "z_fertig"    # Mac-App 0.9.3.1: fertiger Kanal (Erhaltungsladung) heißt nicht „frei“ / not "free"
      else:
         zusatz = "z_frei"
      teile.extend((x["titel"], T.t("lotse0931." + zusatz, "de")))
      if len(teile) >= 6:
         break
   # Mac-App 0.9.3.1: ganze Sätze je Anzahl (Katalog lotse0931.alt_*) / whole sentences per count
   schl = {0: "keiner", 2: "eins", 4: "zwei", 6: "drei"}[len(teile)]
   return T.t("lotse0931.alt_" + schl, "de") % tuple(teile)


def plan_zweck_aendern(nummer, zweck="auffrischen"):
   """DE: Mac-App 0.9.3.1: Zweck eines wartenden Plans ändern (Tiefentlade-Hinweis → Auffrischen). True, wenn
   geändert. Der Start folgt wie sonst (Leg los bzw. selbst, wenn der Partner fertig wird).
   EN: 0.9.3.1: change the purpose of a waiting plan (deep-discharge note → refresh). True if changed."""
   geaendert = False
   with _LOCK:
      d = _lesen()
      for x in d["plaene"]:
         if str(x.get("nummer")) == str(nummer) and x.get("zustand") in ("wartet", "frei_gemeldet",
                                                                        "wartet_verbindung"):
            x["zweck"], x["schritte"], x["schritt"] = zweck, [zweck], 0
            for f_ in ("spannung_hinweis", "vorschlag_zweck", "einlegen_gemeldet", "auffrischen_alternative"):
               x.pop(f_, None)
            geaendert = True
      if geaendert:
         _schreiben(d)
   if geaendert:
      _AUTO_VERSUCH.pop(str(nummer), None)
      melden(T.t("lotse0931.plan_umgestellt", "de") % (nummer, ZWECKE.get(zweck, (zweck,))[0]), nummer)
   return geaendert


def spannung_pruefen(a, u, u_vorher=None):
   """Plausibilität der Leerlaufspannung vor dem Start. Liefert (ok, stufe, text); stufe "ok" | "warnung" | "fehler".
   plausibility of the rest voltage before the start; returns (ok, level, text)."""
   typ = _get(a, "akkutyp", AKKU_TYP_NIMH)
   zellen = max(1, int(_get(a, "zellen", 1) or 1))
   fam = familie(a)
   if u_vorher is not None and u_vorher > 0.3:
      return False, "fehler", T.t("c_lotse.u_vorher", "de") % _z(u_vorher)
   if u is None or u < 0.05:
      return False, "fehler", T.t("c_lotse.u_keine", "de")
   uz = u / zellen
   umax = dict_akku_uzelle_max.get(typ, 1.6)
   if uz > umax + 0.02:
      # andere Zellenzahl wahrscheinlicher? / different cell count more likely?
      n = int(round(u / dict_akku_spannung.get(typ, 1.2)))
      werte = (_z(u), zellen, dict_akku_typ.get(typ, "?"), _z(umax * zellen))
      if n != zellen and n > 0:
         return False, "fehler", T.t("c_lotse.u_zu_hoch_zellen", "de") % (werte + (n,))
      return False, "fehler", T.t("c_lotse.u_zu_hoch", "de") % werte
   unten = {"nimh": 0.9, "nicd": 0.9, "li": 3.0 if typ != AKKU_TYP_LIFEPO4 else 2.5, "blei": 1.9}.get(fam, 0.9)
   tief = tief_grenze(a)
   if uz < tief:
      if fam == "li":
         return False, "fehler", T.t("c_lotse.u_tief_li", "de") % _z(uz)
      if fam == "blei":
         return True, "warnung", T.t("c_lotse.u_tief_blei", "de") % _z(uz)
      n = int(round(u / 1.2))
      return True, "warnung", T.t("c_lotse.u_sehr_niedrig" if n == zellen else "c_lotse.u_sehr_niedrig_weniger",
                                  "de") % _z(uz)
   if uz < unten:
      return True, "warnung", T.t("c_lotse.u_ziemlich_leer", "de") % _z(uz)
   return True, "ok", T.t("c_lotse.u_passt", "de") % (_z(u), zellen, dict_akku_typ.get(typ, "?"))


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
   erg = dict(prozent=None, urteil=T.t("c_lotse.urteil_unbekannt", "de"), text="", auffaellig=False, gemessen_ah=gemessen_ah, ri_mohm=ri_mohm,
              u_leer=u_leer)
   if gemessen_ah and c > 0:
      p = round(100.0 * float(gemessen_ah) / c, 1)
      erg["prozent"] = p
      if p >= 90:
         erg.update(urteil=T.t("c_lotse.urteil_gut", "de"), text=T.t("c_lotse.prozent_nenn", "de") % _z(p, 1))
      elif p >= 80:
         erg.update(urteil=T.t("c_lotse.urteil_ok", "de"), text=T.t("c_lotse.prozent_nenn", "de") % _z(p, 1))
      else:
         erg.update(urteil=T.t("c_lotse.urteil_auffaellig", "de"), auffaellig=True,
                    text=T.t("c_lotse.prozent_reklamieren", "de") % _z(p, 1))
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
      teile.append(_tr(T.t("c_lotse.gemessen_ah", "de") % _z(e["gemessen_ah"], 3)))
   if e.get("prozent") is not None:
      teile.append(_tr(T.t("c_lotse.prozent_nenn", "de") % _z(e["prozent"], 1)))
   if e.get("ri_mohm"):
      # Mac-App 0.9.4: eine Nachkommastelle, wenn vorhanden (Altwerte ganze mΩ bleiben so lesbar)
      # 0.9.4: one decimal if present (old whole-mΩ values stay readable)
      r_ = float(e["ri_mohm"])
      teile.append("Ri %s mΩ" % _z(r_, 0 if r_ == int(r_) else 1))
   if e.get("u_leer"):
      teile.append(_tr(T.t("c_lotse.leerlauf_v", "de") % _z(e["u_leer"], 3)))
   zeit = (e.get("zeit") or "")[:10]
   if e.get("auffaellig"):
      return ("<div style='border:2px solid #d22;background:#fdecea;padding:6px;margin:4px 0'>"
              "<b style='color:#d22'>%s</b><br>%s<br><b>%s</b> %s</div>" % (
                 _h.escape(T.t("c_lotse.erst_auffaellig") % zeit), _h.escape(" · ".join(teile)),
                 _h.escape(T.t("c_lotse.erst_reklamieren")),
                 _h.escape(T.t("c_lotse.erst_aufheben"))))
   return ("<div style='border:1px solid #2a4;padding:6px;margin:4px 0'><b>%s</b>%s</div>"
           % (_h.escape(T.t("c_lotse.erst_urteil") % (zeit, _tr(e.get("urteil") or T.t("c_lotse.gespeichert", "de")))),
              ("<br>" + _h.escape(" · ".join(teile))) if teile else ""))


def erstaufnahme_speichern(nummer, werte):
   """Erstaufnahme als Ausgangswert am Akku speichern (JSON) und ins Logbuch. / store as baseline and log it."""
   from .akkudb import db, ereignis
   werte = dict(werte or {}, zeit=datetime.datetime.now().replace(microsecond=0).isoformat())
   with db() as c:
      c.execute("UPDATE akkus SET erstaufnahme=? WHERE nummer=?", (json.dumps(werte, ensure_ascii=False), nummer))
   ereignis(nummer, None, "erstaufnahme", T.t("c_lotse.erst_ereignis", "de") % (
      werte.get("text") or werte.get("urteil") or T.t("c_lotse.gespeichert", "de")))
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
         _plog.exception("melden: Logbucheintrag des Lotsen geht verloren")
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
         p.pop("ziel_belegt", None)          # Mac-App 0.9.3.1: neuer Schritt, neues Ziel / new step, new target
      d["plaene"] = [x for x in d["plaene"] if x.get("nummer") != nummer] + [p]
      _schreiben(d)
   if abweichung:
      text = T.t("c_lotse.m_gestartet_abweichend", "de") % (ZWECKE.get(zweck, (zweck,))[0], kanal_text(gid, kanal),
                                                           ", ".join("%s %s" % (k, v) for k, v in abweichung.items()))
   else:
      text = T.t("c_lotse.m_gestartet", "de") % (ZWECKE.get(zweck, (zweck,))[0], kanal_text(gid, kanal))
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
      melden(T.t("c_lotse.m_wartet_verbindung", "de") % (nummer, wer, wer), nummer)
   else:
      melden(T.t("c_lotse.m_wartet_frei", "de") % (nummer, kanal_text(gid, kanal)), nummer)
   return p


def plan_entfernen(nummer):
   """Alle Pläne des Akkus löschen. / Delete all plans of the battery."""
   with _LOCK:
      d = _lesen()
      d["plaene"] = [x for x in d["plaene"] if x.get("nummer") != nummer]
      _schreiben(d)


# Mac-App 0.9.3.1: seit wann ein Endstufen-Partner läuft (gid, kanal) → time / since when a partner runs
_PARTNER_SEIT = {}
PARTNER_BESTAETIGT_S = 20


def beobachten(bild, geraete_fn=None, starter=None):
   """Nach jeder Zustandsaktualisierung (zustand.Zustand.beobachter): wartende Kanäle frei → Meldung; laufender
   Schritt fertig → nächster Schritt mit Vorschlag (Umstecken) oder Ende. geraete_fn() liefert die Geräteliste für
   den Vorschlag des Folgeschritts.
   after every state update: waiting channel free → note; running step finished → next step with suggestion."""
   # Mac-App 0.9.4: Erinnerungen offener Handvorgänge (Geräte ohne Steuerung), höchstens einmal je Minute
   # 0.9.4: reminders of open manual runs (devices without control), at most once a minute
   try:
      from . import handeingabe as _HAND
      _HAND.erinnerungen_takt()
   except Exception:
      _plog.debug("beobachten: Erinnerung Handvorgang", exc_info=True)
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
   # DE: Mac-App 0.9.3.1: Endstufen-Partner (Gerätebeschreibung) – lädt der Partner eines wartenden Kanals, ist der
   #     Kanal nicht frei (das Gerät bedient ihn erst danach). Nur nachsehen, wenn ein Plan wartet.
   # EN: 0.9.3.1: output-stage partners (device description) – if the partner of a waiting channel charges, the
   #     channel is not free (the device serves it only afterwards). Only looked up if a plan waits.
   paare = {}
   if geraete_fn is not None and any(x.get("zustand") in ("wartet", "frei_gemeldet") for x in plaene()):
      try:
         paare = _paare(geraete_fn())
      except Exception:
         _plog.debug("beobachten: Endstufenpaare", exc_info=True)
         paare = {}

   jetzt_ = time.time()

   def _partner_laeuft(p, bestaetigt=False):
      pk = (paare.get(p.get("gid")) or {}).get(int(p.get("kanal", 0) or 0))
      q = kan.get((p.get("gid"), pk)) if pk else None
      # Partner in Erhaltungsladung (vorgang_fertig) blockiert nicht: Start mit Rückfrage möglich
      # partner in trickle charge (vorgang_fertig) does not block: start possible with a question
      ja = bool(q is not None and q.get("laeuft") and not q.get("vorgang_fertig")
                and str(q.get("akku") or "") != str(p.get("nummer")))
      # DE: Mac-App 0.9.3.1 (Installation 28.12., 13:31): Direkt nach dem App-Start ist „fertig“ des Partners noch
      #     unbekannt (Programm ungelesen) → „wieder belegt“ und eine Sekunde später „frei“. Ein gemeldeter freier
      #     Kanal fällt darum erst zurück, wenn der Partner mindestens PARTNER_BESTAETIGT_S lang läuft.
      # EN: 0.9.3.1: right after the app start the partner's "finished" is still unknown → "busy again" and a second
      #     later "free". A channel reported free therefore only falls back once the partner has run for at least
      #     PARTNER_BESTAETIGT_S.
      sch = (p.get("gid"), pk)
      if not ja:
         _PARTNER_SEIT.pop(sch, None)
         return False
      seit = _PARTNER_SEIT.setdefault(sch, jetzt_)
      return not bestaetigt or jetzt_ - seit >= PARTNER_BESTAETIGT_S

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
         # DE: Mac-App 0.9.3.1 (Gerätetest 28.12.2026, Pflegekette Akku 62): ein Schritt wurde fälschlich als fertig
         #     gewertet (App-Neustart, Kanal noch nicht gelesen), der Kanal arbeitet aber noch denselben Lauf ab →
         #     Plan zurück auf „läuft“ (Schritt zurück, Zielvorschlag weg). Derselbe Lauf: läuft mit diesem Akku, nicht
         #     fertig, und hat höchstens 10 min neben dem Schrittbeginn angefangen.
         # EN: 0.9.3.1 (device test, care chain battery 62): a step was wrongly taken as finished (app restart,
         #     channel not read yet) while the channel still runs the same run → plan back to "running" (step back,
         #     target suggestion dropped). Same run: runs with this battery, not finished, started within 10 min of
         #     the step start.
         if (p["zustand"] == "naechster" and int(p.get("schritt", 0) or 0) > 0 and angeschlossen and k.get("laeuft")
               and not k.get("vorgang_fertig") and str(k.get("akku") or "") == str(p.get("nummer"))
               and _gleicher_lauf(p, k)):
            p["schritt"] = int(p["schritt"]) - 1
            p["zustand"], p["gesehen_laufen"] = "laeuft", True
            for f_ in ("ziel_gid", "ziel_kanal", "ziel_schritt", "ziel_belegt", "wartet_auf"):
               p.pop(f_, None)
            geaendert = True
            neu.append(("zurueck", p))
            continue
         if p["zustand"] == "wartet" and angeschlossen and not k.get("laeuft") and not _partner_laeuft(p):
            p["zustand"] = "frei_gemeldet"; p["gemeldet"] = "frei"; geaendert = True
            neu.append(("frei", p))
            continue
         # Mac-App 0.8.7: gemeldeter freier Kanal ist wieder belegt – mit diesem Akku (am Gerät von Hand gestartet)
         # → der Plan läuft; mit einem anderen Akku → weiter warten.
         # 0.8.7: a channel reported free is busy again – with this battery (started by hand) → the plan runs;
         # with another battery → keep waiting.
         if p["zustand"] == "frei_gemeldet" and p.get("gemeldet") != "verbunden" and angeschlossen and (
               k.get("laeuft") or _partner_laeuft(p, bestaetigt=True)):
            geaendert = True
            if k.get("laeuft") and str(k.get("akku") or "") == str(p.get("nummer")):
               p["zustand"], p["gesehen_laufen"] = "laeuft", True
               neu.append(p)
            else:
               p["zustand"] = "wartet"
               neu.append(("wieder_belegt", p))
            continue
         # Mac-App 0.8.7: ohne Verbindung (Zustand 0) ist über das Ende nichts bekannt – nicht als fertig werten
         # 0.8.7: without a connection (state 0) nothing is known about the end – do not treat it as finished
         if p["zustand"] == "laeuft" and angeschlossen:
            if k.get("laeuft") and not k.get("vorgang_fertig"):
               if not p.get("gesehen_laufen"):
                  p["gesehen_laufen"] = True; geaendert = True
            # Mac-App 0.9.3.1: Erhaltungsladung nach sicher beendetem Vorgang (vorgang_fertig) = Schritt fertig
            # 0.9.3.1: trickle charge after a surely finished run (vorgang_fertig) = step finished
            elif p.get("gesehen_laufen") and (k.get("fertig") or k.get("fehler") or not k.get("laeuft")
                                              or k.get("vorgang_fertig")):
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
         melden(T.t("c_lotse.m_verbunden", "de") % (wer, p["nummer"]), p["nummer"])
         continue
      if art == "zurueck":
         melden(T.t("lotse0931.ziel_laeuft", "de") % (p["nummer"], kanal_text(p["gid"], p["kanal"])), p["nummer"])
         continue
      if art == "wieder_belegt":
         melden(T.t("c_lotse.m_wieder_belegt", "de") % (kanal_text(p["gid"], p["kanal"]), p["nummer"]), p["nummer"])
         continue
      if art == "frei":
         melden(T.t("c_lotse.m_frei", "de") % (kanal_text(p["gid"], p["kanal"]), p["nummer"]), p["nummer"])
      elif p["zustand"] == "fehler":
         melden(T.t("c_lotse.m_fehler", "de") % p["nummer"], p["nummer"])
         plan_entfernen(p["nummer"])
      else:
         _folgeschritt(p, geraete_fn)
   # DE: Mac-App 0.9.3.1: Folgeschritte mit inzwischen belegtem Zielkanal neu bewerten / EN: re-rate next steps
   #     whose target channel has become busy
   try:
      _ziele_pruefen(kan, geraete_fn)
   except Exception:
      _plog.exception("beobachten: Planziele prüfen")
   # DE: Mac-App 0.9.3.1: wartender Plan, Endstufen-Partner fertig → Partner beenden und Plan starten (starter)
   # EN: 0.9.3.1: waiting plan, output-stage partner finished → end the partner and start the plan (starter)
   if starter is not None and paare:
      try:
         _partner_fertig_starten(kan, paare, starter, geraete_fn)
      except Exception:
         _plog.exception("beobachten: Autostart nach fertigem Partner")


# DE: Mac-App 0.9.3.1 (Mathias 28.12.2026): Wartet ein Plan auf Kanal X (Zustand „wartet“ oder „frei gemeldet“) und
#     ist der Endstufen-Partner Y fertig (Erhaltungsladung, vorgang_fertig), fragt der Lotse nicht, sondern handelt:
#     Y beenden, X mit dem Plan starten, deutlich melden „Akku N aus Kanal Y entnehmen – er wird nicht mehr geladen“.
#     Sicherheit: nur wenn in X erkennbar ein Akku steckt (Spannung über ENTNAHME_U) – sonst einmal „Akku N in Kanal
#     X einlegen“ melden und warten; Y nie unterbrechen, solange er arbeitet (nur fertig); nur freigegebene,
#     verbundene Geräte (prüft der starter im Programmfenster erneut); ein Versuch höchstens alle fünf Minuten.
#     Gilt für alle Geräte mit endstufen_paare. Startet der Benutzer selbst, bleibt es bei der Rückfrage.
# EN: 0.9.3.1 (Mathias): if a plan waits for channel X ("waiting" or "reported free") and the output-stage partner Y
#     has finished (trickle charge), the pilot does not ask but acts: end Y, start X with the plan, report clearly
#     "remove battery N from channel Y – it is no longer being charged". Safety: only if a battery is detectably in X
#     (voltage above ENTNAHME_U) – otherwise report "insert battery N in channel X" once and wait; never interrupt Y
#     while it works (finished only); only unlocked, connected devices (the starter checks again in the window); one
#     attempt at most every five minutes. For all devices with endstufen_paare. A manual start keeps the question.
ENTNAHME_U = 0.05
AUTO_PAUSE_S = 300
_AUTO_VERSUCH = {}       # Nummer → Zeitpunkt des letzten Versuchs / number → time of the last attempt


def _partner_fertig_starten(kan, paare, starter, geraete_fn=None):
   """DE: siehe oben; starter(nummer, zweck, gid, kanal) → True, wenn begonnen. / EN: see above."""
   jetzt = datetime.datetime.now()
   for p in plaene():
      if p.get("zustand") not in ("wartet", "frei_gemeldet") or p.get("gemeldet") == "verbunden":
         continue
      gid, kx = p.get("gid"), int(p.get("kanal", 0) or 0)
      ky = (paare.get(gid) or {}).get(kx)
      x, y = kan.get((gid, kx)), kan.get((gid, ky)) if ky else None
      if x is None or y is None or x.get("statuscode", 0) == 0 or x.get("laeuft"):
         continue
      if not (y.get("laeuft") and y.get("vorgang_fertig")):
         continue
      nr = str(p.get("nummer"))
      u = float(x.get("spannung_v") or 0.0)
      # Tiefentlade-/Kontakt-Hinweis je Chemie (nicht starten) / deep-discharge/contact note per chemistry (no start)
      try:
         from .akkudb import akku
         a = akku(nr)
      except Exception:
         _plog.debug("_partner_fertig_starten: Akku lesen", exc_info=True)
         a = None
      h = tiefentladen_hinweis(a, u, p.get("zweck")) if a is not None else None
      if h is not None and h[0] == "kontakt" and u > ENTNAHME_U:
         h = None              # Auffrischen ist gewählt, ein Akku steckt → starten / refresh chosen, battery in
      if u <= ENTNAHME_U or h is not None:
         text = h[1] if h is not None else None
         alt_text = ""
         if h is not None and h[0] == "auffrischen" and geraete_fn is not None:
            try:
               alt_text = auffrischen_alternativen(a, geraete_fn(), gid, kx)
            except Exception:
               _plog.debug("_partner_fertig_starten: Alternativen", exc_info=True)
               alt_text = ""
         if p.get("spannung_hinweis") != (text or "einlegen"):
            with _LOCK:
               d = _lesen()
               for q in d["plaene"]:
                  if str(q.get("nummer")) == nr and q.get("zustand") == p.get("zustand"):
                     q["spannung_hinweis"] = text or "einlegen"
                     if h is not None and h[0] == "auffrischen":
                        q["vorschlag_zweck"] = "auffrischen"
                        if alt_text:
                           q["auffrischen_alternative"] = alt_text
               _schreiben(d)
            if text is None:
               melden(T.t("lotse0931.auto_einlegen", "de") % (nr, kanal_text(gid, kx), kanal_text(gid, ky)), nr)
            else:
               melden(T.t("c_lotse.m_hinweis", "de") % text, nr)
               if alt_text:
                  melden("%s: %s" % (NAME, alt_text), nr)
         continue
      letzt = _AUTO_VERSUCH.get(nr)
      if letzt is not None and (jetzt - letzt).total_seconds() < AUTO_PAUSE_S:
         continue
      _AUTO_VERSUCH[nr] = jetzt
      starter(nr, p.get("zweck"), gid, kx)


def _gleicher_lauf(p, k):
   """DE: Mac-App 0.9.3.1: Hat der laufende Vorgang des Kanals (dauer_s) etwa beim Schrittbeginn des Plans angefangen
   (±10 min)? Dann ist es derselbe Lauf. / EN: 0.9.3.1: did the channel's running process (dauer_s) start about at the
   plan's step start (±10 min)? Then it is the same run."""
   try:
      seit = datetime.datetime.fromisoformat(str(p.get("schritt_start") or p.get("start")))
      dauer = float(k.get("dauer_s") or 0)
      if dauer <= 0:
         return False
      lauf_start = datetime.datetime.now() - datetime.timedelta(seconds=dauer)
      return abs((lauf_start - seit).total_seconds()) <= 600
   except (TypeError, ValueError):
      return False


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
      melden(T.t("c_lotse.m_erst_auffaellig", "de") % (nummer, w.get("text")), nummer)
   elif w.get("text"):
      melden(T.t("c_lotse.m_erst_gespeichert_text", "de") % (nummer, w.get("urteil"), w["text"]), nummer)
   else:
      melden(T.t("c_lotse.m_erst_gespeichert", "de") % (nummer, w.get("urteil")), nummer)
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
      melden(T.t("c_lotse.m_fertig", "de") % (nr, ZWECKE.get(p["zweck"], (p["zweck"],))[0]), nr)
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
   # DE: Mac-App 0.9.3.1: ganze Sätze je Fall (Katalog c_lotse.m_naechster…), damit die gespeicherte deutsche
   #     Meldung auch nach einem Neustart übersetzt wird. am = (Titel, Aufforderung), ziel = (art, Werte).
   # EN: 0.9.3.1: whole sentences per case (catalogue c_lotse.m_naechster…) so the stored German note is translated
   #     after a restart too. am = (title, request), ziel = (kind, values).
   am, ziel = None, None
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
            am = (nv["titel"], nv["aufforderung"])
            with _LOCK:
               d = _lesen()
               for x in d["plaene"]:
                  if x.get("nummer") == nr and x.get("zustand") == "naechster":
                     x["wartet_auf"], x["geraet_name"] = nv["gid"], nv.get("geraet_name") or geraet_name(nv["gid"])
               _schreiben(d)
         if v is not None:
            _ziel_merken(nr, v)      # Mac-App 0.9.2: für „Am Ladegerät: … umstecken“ / for "at the charger: move"
            if (v["gid"], v["kanal"]) == (p["gid"], p["kanal"]):
               ziel = ("bleiben", (v["titel"],))
            else:
               ziel = ("umstecken", (v["titel"], v["programm_name"], dauer_text(v["dauer_s"])))
         elif nv is None:
            ziel = ("kein", ())
   except Exception:
      _plog.exception("_folgeschritt: Hinweis zum Folgeschritt entfällt still")
   schl = "c_lotse.m_naechster" + ("_am" if am else "") + ("_" + ziel[0] if ziel else "")
   werte = (nr, ZWECKE.get(zweck, (zweck,))[0]) + (am or ()) + (ziel[1] if ziel else ())
   melden(T.t(schl, "de") % werte, nr)


# =========================================================================== Planbelegung / plan reservations
# DE: Mac-App 0.9.3.1 (Gerätetest 28.12.2026): wartende Pläne „reservieren“ einen Kanal (Warten auf einen freien
#     Kanal, frei gemeldet, Folgeschritt mit vorgeschlagenem Zielkanal). Startet etwas anderes auf diesem Kanal oder
#     auf seinem Endstufen-Partner (Gerätebeschreibung endstufen_paare), fragt jeder Startweg im Programmfenster nach
#     (Kachel, Schnellstart, Pflege, Lotse), und beobachten() bewertet den Plan danach neu (anderer Kanal bzw. wartet).
# EN: 0.9.3.1 (device test): waiting plans "reserve" a channel (waiting for a free channel, reported free, next step
#     with a suggested target channel). If something else starts on that channel or on its output-stage partner
#     (device description endstufen_paare), every start path in the window asks first (tile, quick start, care,
#     pilot), and beobachten() re-rates the plan afterwards (another channel or waiting).
def plan_kanal(p):
   """DE: (gid, Kanal), den ein offener Plan vorgesehen hat, oder None (läuft schon, fertig, kein Ziel).
   EN: (gid, channel) an open plan has reserved, or None (already running, finished, no target)."""
   zu = p.get("zustand")
   try:
      if zu in ("wartet", "frei_gemeldet", "wartet_verbindung"):
         return p.get("gid"), int(p.get("kanal", 0) or 0)
      if (zu == "naechster" and p.get("ziel_gid") and p.get("ziel_schritt") == p.get("schritt")
            and not p.get("wartet_auf") and not p.get("ziel_belegt")):
         return p["ziel_gid"], int(p.get("ziel_kanal", 0) or 0)
   except (TypeError, ValueError):
      pass
   return None


def plaene_fuer_kanal(gid, kanaele, ausser=""):
   """DE: Liste (Plan, Kanal) der offenen Pläne anderer Akkus, die einen der Kanäle (gid, kanaele) vorgesehen haben.
   EN: list (plan, channel) of open plans of other batteries that reserved one of the channels (gid, kanaele)."""
   erg = []
   for p in plaene():
      if ausser and str(p.get("nummer")) == str(ausser):
         continue
      pk = plan_kanal(p)
      if pk is not None and pk[0] == gid and pk[1] in kanaele:
         erg.append((p, pk[1]))
   return erg


def _gid_von(k):
   """DE: gid („g1“) eines Kanalobjekts. / EN: gid ("g1") of a channel object."""
   try:
      return "g%d" % int(getattr(getattr(k, "alc7t", None), "nr", 1) or 1)
   except (TypeError, ValueError):
      return "g1"


def start_konflikte(k, nummer="", gid=None):
   """DE: Offene Pläne anderer Akkus, die Kanal k oder seinen Endstufen-Partner vorgesehen haben: Liste (Plan, Kanal).
   gid: Gerät („g1“), sonst aus k.alc7t.nr (Mac-App 0.9.3.1: der Dienst kennt die Nummer nur am Gerätefaden).
   EN: open plans of other batteries that reserved channel k or its output-stage partner: list (plan, channel).
   gid: device ("g1"), else from k.alc7t.nr (0.9.3.1: the service knows the number only at the device thread)."""
   if k is None:
      return []
   kn = [int(getattr(k, "kanalnummer", 0) or 0)]
   p = EMP.ladeteil_partner(k)
   if p is not None:
      kn.append(int(getattr(p, "kanalnummer", 0) or 0))
   try:
      return plaene_fuer_kanal(gid or _gid_von(k), kn, nummer)
   except Exception:
      _plog.warning("start_konflikte: Plan-Konflikte", exc_info=True)
      return []


def konflikt_text(liste, sprache_=None, schluessel="plan0931.konflikt_frage"):
   """DE: Mac-App 0.9.3.1: Text zu einer Konfliktliste (Plan, Kanal) – Rückfrage im Fenster (konflikt_frage) bzw.
   Antwort der Schnittstelle (konflikt_api); "" ohne Konflikt. EN: 0.9.3.1: text for a conflict list – question in
   the window or answer of the interface; "" without conflict."""
   if not liste:
      return ""
   from . import texte
   s = texte.sprache_pruefen(sprache_) if sprache_ else texte.sprache()
   en = s != "de"
   zeilen = []
   for p, kanal in liste:
      zn = ZWECKE.get(p.get("zweck"), (p.get("zweck"), p.get("zweck")))[1 if en else 0]
      zeilen.append(texte.t("plan0931.konflikt_eins", s, akku=p.get("nummer", "?"), zweck=zn,
                            kanal=kanal_text(p.get("gid"), kanal, en)))
   return texte.t(schluessel, s, liste="\n".join("• " + z for z in zeilen))


def konflikt_api(liste, sprache_=None):
   """DE: Mac-App 0.9.3.1: Konfliktliste als Antwortfelder (neu, /api/v1 sonst unverändert): Akku, Zweck, Gerät,
   Kanal, Zustand des Plans. EN: 0.9.3.1: conflict list as answer fields (new; /api/v1 otherwise unchanged)."""
   from . import texte
   s = texte.sprache_pruefen(sprache_) if sprache_ else texte.sprache()
   en = s != "de"
   return [dict(akku=str(p.get("nummer", "")), zweck=p.get("zweck"),
                zweck_name=ZWECKE.get(p.get("zweck"), (p.get("zweck"), p.get("zweck")))[1 if en else 0],
                geraet=p.get("gid"), kanal=int(kanal), kanal_text=kanal_text(p.get("gid"), kanal, en),
                zustand=p.get("zustand")) for p, kanal in liste]


def start_konflikt_frage(k, nummer="", sprache_=None, gid=None):
   """DE: Rückfragetext „Plan Akku 62 (Pflegekette) wollte Kanal 1 nutzen – trotzdem starten?“ oder "" (kein Konflikt).
   EN: question text "Plan battery 62 (care chain) wanted to use channel 1 – start anyway?" or "" (no conflict)."""
   return konflikt_text(start_konflikte(k, nummer, gid), sprache_)


def _paare(geraete):
   """DE: {gid: {Kanal: Endstufen-Partner}} aus den Gerätebeschreibungen. / EN: {gid: {channel: partner}}."""
   erg = {}
   for g in geraete or []:
      f = getattr(getattr(g, "co", None), "endstufen_paar", None)
      if f is None:
         continue
      m = {}
      for k in list(getattr(g, "kanaele", {}) or {}):
         try:
            pk = f(k)
         except Exception:
            _plog.debug("_paare: Endstufenpaar", exc_info=True)
            pk = None
         if pk and pk != k:
            m[int(k)] = int(pk)
      if m:
         erg[g.gid] = m
   return erg


_ZIEL_SIG = {}        # Nummer → Belegungsbild bei der letzten Neubewertung / number → occupancy at the last re-rating


def _ziel_belegt(p, kan, paare, plaene_):
   """DE: Ist der vorgesehene Zielkanal eines Folgeschritts inzwischen belegt (läuft mit anderem Akku, Endstufen-
   Partner lädt, ein anderer Plan wartet darauf)? Liefert "belegt", "plan" oder "".
   EN: has the target channel of a next step become busy (runs with another battery, output-stage partner charges,
   another plan waits for it)? Returns "belegt", "plan" or ""."""
   zg, zk = p.get("ziel_gid"), int(p.get("ziel_kanal", 0) or 0)
   nr = str(p.get("nummer"))
   gruppe = (zk, (paare.get(zg) or {}).get(zk))
   for kk in gruppe:
      if not kk:
         continue
      k = kan.get((zg, kk))
      if k is not None and k.get("laeuft") and not k.get("vorgang_fertig") and str(k.get("akku") or "") != nr:
         return "belegt"
   for q in plaene_:
      if str(q.get("nummer")) == nr or q.get("zustand") not in ("wartet", "frei_gemeldet", "wartet_verbindung"):
         continue
      if q.get("gid") == zg and int(q.get("kanal", 0) or 0) in gruppe:
         return "plan"
   return ""


def _ziele_pruefen(kan, geraete_fn):
   """DE: Folgeschritte, deren vorgesehener Zielkanal belegt wurde, neu bewerten: freien anderen Kanal vorschlagen
   (ohne von anderen Plänen reservierte), sonst als „wartet auf freien Kanal“ kennzeichnen (ziel_belegt). Ein so
   gekennzeichneter Plan wird erneut bewertet, sobald sich die Belegung ändert. Meldung bei jeder Änderung.
   EN: re-rate next steps whose target channel became busy: suggest another free channel (not reserved by other
   plans), else mark "waiting for a free channel" (ziel_belegt). Such a plan is re-rated when the occupancy changes.
   A note on every change."""
   alle = plaene()
   kandidaten = [p for p in alle if p.get("zustand") == "naechster" and not p.get("wartet_auf")]
   if not kandidaten or geraete_fn is None:
      return
   geraete = None
   sig = tuple(sorted((g, n, bool(k.get("laeuft")), str(k.get("akku") or "")) for (g, n), k in kan.items()))
   for p in kandidaten:
      nr = str(p.get("nummer"))
      # DE: Mac-App 0.9.3.1 (Installation 28.12., 12:58): Kurz nach dem App-Start sind Kanäle noch ungelesen
      #     (statuscode 0) – dann nichts neu bewerten, sonst kommen falsche „belegt – neuer Vorschlag“-Meldungen.
      # EN: 0.9.3.1: right after the app start channels are still unread (status code 0) – then re-rate nothing,
      #     else false "busy – new suggestion" notes appear.
      gids = {p.get("gid"), p.get("ziel_gid")}
      if any(g in gids and k.get("statuscode", 1) == 0 for (g, n), k in kan.items()):
         continue
      hat_ziel = p.get("ziel_gid") and p.get("ziel_schritt") == p.get("schritt")
      if p.get("ziel_belegt"):
         if _ZIEL_SIG.get(nr) == sig:
            continue
      elif hat_ziel:
         if geraete is None:
            geraete = geraete_fn()
         if not _ziel_belegt(p, kan, _paare(geraete), alle):
            continue
      else:
         continue
      _ZIEL_SIG[nr] = sig
      if geraete is None:
         geraete = geraete_fn()
      alt = (p.get("ziel_gid"), int(p.get("ziel_kanal", 0) or 0))
      neu = None
      try:
         from .akkudb import akku
         a = akku(nr)
         zweck, schritt = _zweck_und_schritt(p["schritte"][p["schritt"]])
         if a is not None:
            e = bewerten(a, zweck, geraete, schritt)
            reserviert = {plan_kanal(q) for q in alle if str(q.get("nummer")) != nr and plan_kanal(q) is not None}
            for v in ([e["vorschlag"]] if e.get("vorschlag") else []) + list(e.get("alternativen") or []):
               if (v["gid"], int(v["kanal"])) not in reserviert:
                  neu = v
                  break
      except Exception:
         _plog.debug("_ziele_pruefen: Akku lesen", exc_info=True)
         neu = None
      with _LOCK:
         d = _lesen()
         for x in d["plaene"]:
            if str(x.get("nummer")) == nr and x.get("zustand") == "naechster":
               if neu is not None:
                  x["ziel_gid"], x["ziel_kanal"], x["ziel_schritt"] = neu["gid"], int(neu["kanal"]), x.get("schritt")
                  x.pop("ziel_belegt", None)
               else:
                  x["ziel_belegt"] = True
         _schreiben(d)
      war = kanal_text(alt[0], alt[1]) if alt[0] else ""
      if neu is not None and (neu["gid"], int(neu["kanal"])) != alt:
         melden(T.t("lotse0931.ziel_neu", "de") % (nr, war, neu["titel"]), nr)
      elif neu is None and not p.get("ziel_belegt"):
         melden(T.t("lotse0931.ziel_wartet", "de") % (nr, war), nr)


def kanal_plan(gid, kanal):
   """DE: Offener Plan, der genau diesen Kanal vorgesehen hat (für die Kachel: „Ladelotse: Akku 64 vorgesehen“), sonst
   None. / EN: open plan that reserved exactly this channel (for the tile), else None."""
   try:
      for p in plaene():
         if plan_kanal(p) == (gid, int(kanal)):
            return p
   except Exception:
      _plog.debug("kanal_plan: Pläne lesen", exc_info=True)
   return None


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
      _plog.debug("einstellungen: Einstellung ausgeschaltete Geräte", exc_info=True)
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

   def dazu(feld, schl, wert, wert_en=None):
      """Einen Einstellpunkt DE+EN an die Liste hängen (schl = Katalogschlüssel des Feldnamens).
      Append one setting item DE+EN to the list (schl = catalogue key of the field name)."""
      wert_en = wert if wert_en is None else wert_en
      name, name_en = T.beide(schl)
      erg.append(dict(feld=feld, name=name, name_en=name_en, wert=wert, wert_en=wert_en,
                      text="%s %s" % (name, wert), text_en="%s %s" % (name_en, wert_en)))
   s, i = _get(a, "akkutyp"), getattr(w, "AKTyp", None)
   if s != i and not (s in AKKU_TYPEN_NI and i in AKKU_TYPEN_NI):
      dazu("akkutyp", "c_lotse.feld_akkutyp", dict_akku_typ.get(s, "?"))
   s, i = int(_get(a, "zellen", 0) or 0), int(getattr(w, "AnzZellen", 0) or 0)
   if s != i:
      dazu("zellen", "c_lotse.feld_zellen", str(s))
   if prog != getattr(w, T.kennung("Progr"), None):
      # Mac-App 0.9.4: neutraler Name mit Bezeichnung am Gerät – hier wird am Gerät eingestellt
      # 0.9.4: neutral name with the device's name – this is set on the device
      from . import programmnamen as _PN094
      _b094 = getattr(getattr(getattr(w, "alc7t", None), "commobject", None), "b", None)
      dazu("programm", "c_lotse.feld_programm", _PN094.anzeige(_b094, prog, "de"), _PN094.anzeige(_b094, prog, "en"))
   c = float(_get(a, "cnenn", 0) or 0)
   if c and abs(float(getattr(w, "CNenn", 0) or 0) - c) > 0.01 * c + 0.001:
      dazu("cnenn", "c_lotse.feld_nennkapazitaet", "%s Ah" % _z(c, 3), "%.3f Ah" % c)
   if float(getattr(w, "ILad", 0) or 0) > ilad + 0.002:
      dazu("ilad", "c_lotse.feld_ladestrom", "%s A" % _z(ilad, 3), "%.3f A" % ilad)
   if prog != PROG_LADEN and float(getattr(w, "IEntl", 0) or 0) > ientl + 0.002:
      dazu("ientl", "c_lotse.feld_entladestrom", "%s A" % _z(ientl, 3), "%.3f A" % ientl)
   return erg


def einstellen_text(liste, en=False):
   """Liste aus einstellen_liste() als ein Satz ("" = nichts einzustellen). / list as one sentence."""
   if not liste:
      return ""
   return T.t("c_lotse.einstellen", _sp(en)) % ", ".join(x["text_en" if en else "text"] for x in liste)


def dienst_start_pruefen(w, a, prog, ilad, ientl):
   """Dienst ohne Bildschirm programmiert keine Kanäle: Start nur, wenn das Gerät schon genau so eingestellt ist.
   Liefert "" (paßt) oder den Text, was am Gerät einzustellen ist.
   the headless service does not program channels: start only if the device is already set exactly like this."""
   return einstellen_text(einstellen_liste(w, a, prog, ilad, ientl))
