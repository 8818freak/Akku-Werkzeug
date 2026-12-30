# -*- coding: utf-8 -*-
# Mac-App: Strom-Empfehlungen je Akkutyp, Profil und Kanal (inkl. Doppelkanal 3+4)
# Mac app: current recommendations per battery type, profile and channel (incl. shared channels 3+4)

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from .alccore import *
from . import texte as T

# Mac-App 0.9.3.1: Namen aus dem Katalog [vm093c] (deutsch wie bisher) / names from the catalogue (German as before)
PROFILE = [("schonend", T.t("vm093c.auto_schonend", "de")), ("normal", T.t("vm093c.auto_normal", "de")),
           ("schnell", T.t("vm093c.auto_schnell", "de")), ("maximal", T.t("vm093c.auto_maximal", "de")),
           ("fest", T.t("vm093c.feste_werte", "de"))]
PROFILNAME = dict(PROFILE)

# C-Raten (Laden, Entladen) je Zellchemie und Profil
# C rates (charge, discharge) per chemistry and profile
_RATEN = {
   "nimh": {"schonend": (0.25, 0.2), "normal": (0.5, 0.2), "schnell": (1.0, 0.5), "maximal": (1.0, 1.0)},
   "nicd": {"schonend": (0.3, 0.2),  "normal": (0.5, 0.2), "schnell": (1.0, 0.5), "maximal": (1.0, 1.0)},
   "blei": {"schonend": (0.1, 0.05), "normal": (0.15, 0.1), "schnell": (0.25, 0.2), "maximal": (0.3, 0.25)},
   # Mac-App 3.0: Lithium (ALC 8xxx) – höchstens 1 C laden / lithium – charge at most 1 C
   "li":   {"schonend": (0.3, 0.2),  "normal": (0.5, 0.2), "schnell": (0.8, 0.5), "maximal": (1.0, 1.0)},
}
DOPPEL_MAX = 1.0       # Kanal 3 + 4 zusammen / channels 3 + 4 combined
K12_MAX_A = 3.5
K12_MAX_W = 28.8


def familie(v):
   """Zellfamilie für die C-Raten: "blei", "li" (auch Na-Ion), "nicd" oder "nimh".
   EN: cell family for the C rates: "blei", "li" (also sodium-ion), "nicd" or "nimh"."""
   chem = (v["chemie"] or "").lower() if "chemie" in v.keys() else ""
   if v["akkutyp"] in AKKU_TYPEN_BLEI or "blei" in chem or "agm" in chem:
      return "blei"
   if v["akkutyp"] in AKKU_TYPEN_LI or any(x in chem for x in ("li-ion", "lipo", "lifepo", "lithium")):
      return "li"
   # Mac-App 0.8.8: Na-Ion wie Lithium schonend behandeln / treat sodium-ion gently like lithium
   if v["akkutyp"] == AKKU_TYP_NAION or "natrium" in chem or "na-ion" in chem:
      return "li"
   if v["akkutyp"] == AKKU_TYP_NICD or "nicd" in chem:
      return "nicd"
   return "nimh"


def unenn(v):
   return v["zellen"] * dict_akku_spannung.get(v["akkutyp"], 1.2)


# Mac-App 3.0: Kanäle werden über den geräteübergreifenden Schlüssel angesprochen (geraet.schluessel);
# Grenzen und Nachbarkanäle liefert der Treiber des jeweiligen Geräts. Ohne Hauptobjekt gelten
# die ALC-7000-Werte wie bisher.
# channels are addressed by the cross-device key; limits and neighbours come from each device's driver.
def _kanal(alc7t, schluessel):
   try:
      return alc7t.kanaele.get(schluessel) if alc7t is not None else None
   except AttributeError:
      return None


def kanalgrenze(v, kanal, alc7t=None, laden=True):
   """Höchststrom des Kanals für sich allein (Treiber fragen, sonst ALC-7000-Werte: K1/2 3,5 A bzw. 28,8 W).
   EN: the maximum current of the channel on its own (asks the driver, else the ALC 7000 values)."""
   kan = _kanal(alc7t, kanal)
   if kan is not None and hasattr(getattr(kan.alc7t, "commobject", None), "kanalgrenze"):
      return kan.alc7t.commobject.kanalgrenze(kan.kanalnummer, unenn(v), laden)
   if kanal in (KANAL1, KANAL2):
      u = unenn(v)
      return min(K12_MAX_A, K12_MAX_W / u) if u > 0 else K12_MAX_A
   return DOPPEL_MAX


def belegt(kan):
   """Kanal arbeitet wirklich: aktiv, und nicht bloß „aktiv ohne Akku“ ohne laufende Aufzeichnung.
   EN: the channel is really working: active, and not just "active without battery" with no recording."""
   if kan is None or getattr(kan, "KanStatus", 0) != KSTAT_AKTIV:
      return False
   return not (getattr(kan, "AkStatus", 0) == AKSTAT_KEIN_AKKU and not getattr(kan, T.kennung("Aufz"), False))


# DE: Mac-App 0.9.3.1: Programme, deren Ende der Akkuzustand allein sicher anzeigt (einstufig bzw. nur ein einziger
#     Schritt, nach dem das Gerät „voll“/„leer“ meldet). Mehrstufige Programme (Test, Auffrischen, Zyklisch, Wartung,
#     Formieren, Lagern …) melden „voll“/„leer“ zeitweise auch mitten im Ablauf – dort sagt der Akkuzustand nichts.
# EN: 0.9.3.1: programs whose end is shown reliably by the battery state alone (single step, or only one step after
#     which the device reports "full"/"empty"). Multi-step programs (test, refresh, cycle, maintenance, forming,
#     storage …) report "full"/"empty" now and then in mid-run too – there the battery state tells nothing.
ENDE_SICHER = {AKSTAT_AKKU_VOLL: (PROG_LADEN, PROG_ENTLADEN_LADEN), AKSTAT_AKKU_LEER: (PROG_ENTLADEN,)}


def ende_nach_programm(progr, akstatus):
   """DE: True, wenn der Akkuzustand bei diesem Programm sicher das Ende meldet (siehe ENDE_SICHER).
   EN: True if the battery state reliably reports the end for this program (see ENDE_SICHER)."""
   return progr in ENDE_SICHER.get(akstatus, ())


def fertig(kan):
   """DE: Mac-App 0.9.3.1: Kanal ist zwar aktiv, sein Vorgang aber sicher zu Ende – Erhaltungsladung nach „voll“
   bzw. Entladeende nach „leer“, keine Aufzeichnung mehr. Ob der letzte Schritt erreicht ist, entscheidet der Treiber
   (vorgang_fertig); kennt er das nicht (ALM, MC3000, unbekannte Treiber), gilt der Kanal weiter als belegt. Läuft
   auf dem Kanal eine Pflege, steuert die App den Ablauf → nie fertig. Im Zweifel False (= belegt wie bisher).
   EN: 0.9.3.1: the channel is active but its run has surely ended – trickle charge after "full" or end of
   discharge after "empty", no recording any more. Whether the last step has been reached is decided by the driver
   (vorgang_fertig); if it cannot tell (ALM, MC3000, unknown drivers) the channel stays busy. A running care chain is
   steered by the app → never finished. When in doubt False (= busy as before)."""
   if kan is None or getattr(kan, "KanStatus", 0) != KSTAT_AKTIV or getattr(kan, T.kennung("Aufz"), False):
      return False
   ak = getattr(kan, "AkStatus", 0)
   if ak not in (AKSTAT_AKKU_VOLL, AKSTAT_AKKU_LEER):
      return False
   co = getattr(getattr(kan, "alc7t", None), "commobject", None)
   pruef = getattr(co, "vorgang_fertig", None)
   if pruef is None:
      return False
   try:
      if not pruef(getattr(kan, "kanalnummer", 1), getattr(kan, T.kennung("Progr"), PROG_UNKNOWN), ak):
         return False
   except Exception:
      _plog.debug("fertig: Treiberregel vorgang_fertig", exc_info=True)
      return False
   # Pflege-Kette auf dem Kanal: die App startet gleich den nächsten Schritt / care chain: the app starts the next step
   sch = getattr(kan, "schluessel", None)
   if sch is not None:
      try:
         from .pflege import zustand
         if zustand(sch):
            return False
      except Exception:
         _plog.debug("fertig: Pflegezustand", exc_info=True)
         return False
   return True


def _nachbar(alc7t, kanal):
   """(Nachbar-Kanalobjekt, gemeinsamer Höchststrom) oder (None, None).
   EN: (neighbour channel object, shared maximum current) or (None, None)."""
   kan = _kanal(alc7t, kanal)
   if kan is not None and hasattr(getattr(kan.alc7t, "commobject", None), "nachbar"):
      nb = kan.alc7t.commobject.nachbar(kan.kanalnummer)
      if not nb:
         return None, None
      return kan.alc7t.kanaele.get(nb[0]), nb[1]
   if kanal not in (KANAL3, KANAL4) or alc7t is None:
      return None, None
   return _kanal(alc7t, KANAL4 if kanal == KANAL3 else KANAL3), DOPPEL_MAX


def geteilt(alc7t, kanal):
   """Teilt sich der Kanal den Strom mit einem Nachbarn? / does the channel share its current?"""
   kan = _kanal(alc7t, kanal)
   if kan is not None and hasattr(getattr(kan.alc7t, "commobject", None), "nachbar"):
      return bool(kan.alc7t.commobject.nachbar(kan.kanalnummer))
   return kanal in (KANAL3, KANAL4)


def nachbar_belegung(alc7t, kanal):
   """Für geteilte Kanäle: (Strom, den der Nachbar braucht, Text). Sonst (0, "")."""
   n, gmax = _nachbar(alc7t, kanal)
   if n is None:
      return 0.0, ""
   name = getattr(n, "titel", T.t("c_alckanal.kanal_n", "de") % getattr(n, "kanalnummer", 0))
   if belegt(n):
      strom = max(getattr(n, "ILad", 0) or 0, getattr(n, "IEntl", 0) or 0)
      return strom, T.t("lotse0931.nb_laeuft", "de") % (name, _z(strom))
   if getattr(n, "AkStatus", 0) in (AKSTAT_AKKU_ANG, AKSTAT_AKKU_VOLL, AKSTAT_AKKU_LEER):
      return gmax / 2, T.t("lotse0931.nb_haelfte", "de") % name
   return 0.0, ""


# DE: Mac-App 0.9.3.1: Kanäle mit gemeinsamer Endstufe (umgeschaltet, nie gleichzeitig) – welche, steht in der
#     Gerätebeschreibung (Treiberdatei kanaele.endstufen_paare, Treiber endstufen_paar): ALC 7000 Kanal 1/2 (Relais
#     RE 200), ALM 7010/9010 Kanal 1/2 (nacheinander). Kein Sonderfall je Gerät. Regeln (Mathias 28.12.2026):
#       - Partner lädt wirklich → dieser Kanal wartet (das Gerät startet ihn von selbst, sobald der Partner fertig ist;
#         Lotse: belegt mit der Restzeit des Partners).
#       - Partner ist fertig (Erhaltungsladung/Entladeende) → kein Warten (der Kanal rückt NICHT nach, am Gerät
#         bestätigt), sondern Rückfrage „Erhaltungsladung auf dem Partner beenden und hier starten?“, danach Hinweis
#         „Akku aus dem Partner entnehmen“. Über die Schnittstelle: Ablehnung (409) wie bisher.
#       - Beide fertig → nur einer wird angeboten, die Erhaltungsladung auf beiden wird beendet.
#     Im Zweifel gekoppelt (fertig() kennt nicht jeder Treiber → Partner gilt dann als ladend = vorsichtig).
#     Kanäle, die sich nur Strom/Leistung teilen (kanaele.geteilt, z. B. ALC 7000 Kanal 3/4), laufen gleichzeitig
#     (_nachbar, empfehlen() kürzt den Strom).
# EN: 0.9.3.1: channels with a shared output stage (switched, never at the same time) – which ones is stated in the
#     device description (driver file kanaele.endstufen_paare, driver endstufen_paar): ALC 7000 channels 1/2 (relay
#     RE 200), ALM 7010/9010 channels 1/2 (one after the other). No per-device special case. Rules (Mathias):
#       - partner really charging → this channel waits (the device starts it by itself once the partner is done;
#         pilot: busy with the partner's remaining time).
#       - partner finished (trickle charge/end of discharge) → no waiting (the channel does NOT move up, confirmed at
#         the device), but the question "end the trickle charge on the partner and start here?", then the note
#         "remove the battery from the partner". Via the interface: refusal (409) as before.
#       - both finished → only one is offered, the trickle charge on both is ended.
#     When in doubt coupled (not every driver knows fertig() → the partner then counts as charging = cautious).
#     Channels that only share current/power (kanaele.geteilt, e.g. ALC 7000 channels 3/4) run at the same time.
# Mac-App 0.9.3.1: Wortlaut im Katalog [lotse0931] ladeteil_* (deutsch gespeichert, Englisch über die Rückwärtssuche)
# 0.9.3.1: wording in the catalogue [lotse0931] ladeteil_* (stored in German, English via reverse lookup)
#   laeuft, h_erhaltung, h_entladen, beide, beide_anderer: Hinweise im Lotsen / notes in the pilot
#   erhaltung, entladen: Ablehnungen (Schnittstelle, 409) / refusals (interface, 409)
LADETEIL_TEXT = {k: T.t("lotse0931.ladeteil_" + k, "de") for k in (
   "laeuft", "h_erhaltung", "h_entladen", "beide", "beide_anderer", "erhaltung", "entladen")}


def _titel(w):
   """Kanaltitel („Kanal 2“). / channel title."""
   return getattr(w, "titel", None) or T.t("c_alckanal.kanal_n", "de") % getattr(w, "kanalnummer", 0)


def ladeteil_partner(kan, co=None, kanaele=None):
   """DE: Mac-App 0.9.3.1: Kanalobjekt, mit dem kan sich eine Endstufe teilt (Treiber endstufen_paar aus der
   Gerätebeschreibung, z. B. ALC 7000 und ALM 7010/9010: 1 ↔ 2), sonst None. co/kanaele: Treiber und Kanäle des
   Geräts (ohne Angabe aus kan.alc7t).
   EN: 0.9.3.1: channel object kan shares an output stage with (driver endstufen_paar from the device description,
   e.g. ALC 7000 and ALM 7010/9010: 1 ↔ 2), else None. co/kanaele: driver and channels of the device."""
   if kan is None:
      return None
   geraet = getattr(kan, "alc7t", None)
   co = co if co is not None else getattr(geraet, "commobject", None)
   kanaele = kanaele if kanaele is not None else getattr(geraet, "kanaele", None)
   f = getattr(co, "endstufen_paar", None)
   if f is None or kanaele is None:
      return None
   try:
      p = f(getattr(kan, "kanalnummer", 0))
      w = kanaele.get(p) if p else None
      return w if w is not kan else None
   except Exception:
      _plog.debug("ladeteil_partner: Endstufenpartner", exc_info=True)
      return None


def ladeteil_sperre(kan, co=None, kanaele=None):
   """DE: Mac-App 0.9.3.1: Partnerkanal, der kan gerade blockiert (aktiv, auch fertig in Erhaltungsladung), sonst None.
   EN: 0.9.3.1: partner channel currently blocking kan (active, also finished in trickle charge), else None."""
   p = ladeteil_partner(kan, co, kanaele)
   return p if p is not None and belegt(p) else None


def ladeteil_lage(kan, co=None, kanaele=None):
   """DE: Mac-App 0.9.3.1: (Partner, Art) für kan: Art None (Partner frei oder keiner), "laeuft" (Partner lädt
   wirklich → kan wartet) oder "fertig" (Partner fertig → vor dem Start beenden, Rückfrage).
   EN: 0.9.3.1: (partner, kind) for kan: kind None (partner free or none), "laeuft" (partner really charging → kan
   waits) or "fertig" (partner finished → end it before the start, with a question)."""
   p = ladeteil_sperre(kan, co, kanaele)
   if p is None:
      return None, None
   return p, ("fertig" if fertig(p) else "laeuft")


def ladeteil_text(kan, partner, art=None):
   """DE: Mac-App 0.9.3.1: Text „Kanal X teilt sich eine Endstufe mit Kanal Y …“ (Katalog [lotse0931], Englisch über
   die Rückwärtssuche). art: None = passend zum Partner (lädt → wartet, fertig → Ablehnung „erst beenden“), sonst ein
   Schlüssel aus LADETEIL_TEXT ("h" = Lotsen-Hinweis bei fertigem Partner).
   EN: 0.9.3.1: text "channel X shares an output stage with channel Y …" (catalogue [lotse0931], English via
   reverse lookup). art: None = matching the partner (charging → waits, finished → refusal "end first"), else a key
   of LADETEIL_TEXT ("h" = pilot note for a finished partner)."""
   leer = getattr(partner, "AkStatus", 0) == AKSTAT_AKKU_LEER
   if art is None:
      art = ("entladen" if leer else "erhaltung") if fertig(partner) else "laeuft"
   elif art == "h":
      art = "h_entladen" if leer else "h_erhaltung"
   t = LADETEIL_TEXT[art]
   if art in ("erhaltung", "entladen"):
      return t % (_titel(kan), _titel(partner))
   return t % (_titel(kan), _titel(partner), _titel(partner))


def _z(x, n=2):
   return ("%.*f" % (n, x)).replace(".", ",")


def empfehlen(v, kanal, alc7t=None, profil=None):
   """Liefert dict(ilad, ientl, profil, text, hinweise) für Vorlage v auf Kanal kanal."""
   profil = profil or (v["profil"] if "profil" in v.keys() and v["profil"] else "normal")
   c = v["cnenn"] or 0
   hinweise = []
   # Mac-App: geschwächte Akkus nicht schnell laden (Pflegeempfehlung)
   grenze_ges = None
   if "nummer" in v.keys() and v["nummer"]:
      from .pflege import ladegrenze
      grenze_ges = ladegrenze(v["nummer"])
      if grenze_ges and profil in ("schnell", "maximal"):
         hinweise.append(T.t("vm093b.empf_gesperrt", "de") % profil)
         profil = "normal"
   if profil == "fest" or c <= 0:
      ilad, ientl = v["ilad"], v["ientl"]
      grund = T.t("vm093b.empf_fest", "de")
   else:
      rl, re = _RATEN[familie(v)][profil]
      ilad, ientl = c * rl, c * re
      grund = T.t("vm093b.empf_grund", "de") % (PROFILNAME[profil].split("– ")[-1], _z(rl), _z(re))
   if grenze_ges and c > 0 and ilad > 0.5 * c + 0.005:
      hinweise.append(T.t("vm093b.empf_05c", "de")); ilad = 0.5 * c
   if profil == "maximal" and familie(v) != "blei":
      hinweise.append(T.t("vm093b.empf_1c", "de"))
   grenze = kanalgrenze(v, kanal, alc7t)
   belegt, btext = nachbar_belegung(alc7t, kanal)
   frei = max(0.0, grenze - belegt) if geteilt(alc7t, kanal) else grenze
   if btext:
      hinweise.append(btext)
   # DE: Mac-App 0.9.3.1: hat der Nachbar den Strom gekürzt? (für die Reihenfolge im Lotsen)
   # EN: 0.9.3.1: did the neighbour cut the current? (for the order in the pilot)
   gekuerzt = frei < grenze - 0.005 and (ilad > frei + 0.005 or ientl > frei + 0.005)
   if ilad > frei:
      kan = _kanal(alc7t, kanal)
      hinweise.append(T.t("vm093b.empf_lad_grenze", "de") % (_z(frei), getattr(kan, "titel", T.t("c_alckanal.kanal_n", "de") % kanal))); ilad = frei
   if ientl > frei:
      hinweise.append(T.t("vm093b.empf_entl_grenze", "de") % _z(frei)); ientl = frei
   ilad = round(ilad, 2); ientl = round(ientl, 2)
   if c > 0 and familie(v) in ("nimh", "nicd") and 0 < ilad < 0.3 * c:
      hinweise.append(T.t("vm093b.empf_03c", "de"))
   if ilad < 0.05 or ientl < 0.05:
      hinweise.append(T.t("vm093b.empf_zu_klein", "de"))
   return dict(ilad=ilad, ientl=ientl, profil=profil, grund=grund, hinweise=hinweise,
               frei=frei, belegt=belegt, gekuerzt=gekuerzt)


def _schluessel(alc7t):
   """Kanalschlüssel des Geräts, sonst die vier ALC-7000-Kanäle. / the channel keys of the device, else the four of the
   ALC 7000."""
   try:
      return sorted(alc7t.kanaele) if alc7t is not None else [KANAL1, KANAL2, KANAL3, KANAL4]
   except (AttributeError, TypeError):
      return [KANAL1, KANAL2, KANAL3, KANAL4]


def bester_kanal(v, alc7t=None, profil=None):
   """Freien Kanal vorschlagen (Schlüssel): zuerst einer mit eingelegtem Akku, dann ohne Stromkürzung,
   dann geteilte/schwache Kanäle vor den starken (hält die starken frei). Kanäle, deren Gerät
   die Akku-Chemie nicht kann, fallen weg.
   Suggest a free channel (key)."""
   kandidaten = []
   for k in _schluessel(alc7t):
      kan = _kanal(alc7t, k)
      if belegt(kan) or ladeteil_sperre(kan):     # Mac-App 0.9.3.1: Partner 1/2 läuft / partner 1/2 running
         continue
      info = getattr(getattr(kan, "alc7t", None), "info", None)
      if info is not None and v["akkutyp"] not in info.akkutypen:
         continue
      e = empfehlen(v, k, alc7t, profil)
      soll = empfehlen(v, KANAL1, None, profil)["ilad"]
      verlust = max(0.0, soll - e["ilad"])
      # Kanal mit frisch eingelegtem (noch nicht gestartetem) Akku zuerst
      eingelegt = kan is not None and getattr(kan, "AkStatus", 0) in (AKSTAT_AKKU_ANG, AKSTAT_AKKU_VOLL, AKSTAT_AKKU_LEER)
      kandidaten.append((not eingelegt, verlust > 0.005, 0 if geteilt(alc7t, k) else 1, k))
   if not kandidaten:
      return None
   kandidaten.sort()
   return kandidaten[0][3]


def uebersicht(v, alc7t=None, profil=None, html=True):
   """Kurze Zeile mit der Empfehlung für alle Kanäle. / a short line with the recommendation for all channels."""
   teile = []
   best = bester_kanal(v, alc7t, profil)
   for k in _schluessel(alc7t):
      kan = _kanal(alc7t, k)
      name = getattr(kan, "titel", T.t("c_alckanal.kanal_n", "de") % k).replace(T.kennung("Kanal "), "K")
      if belegt(kan) or ladeteil_sperre(kan):     # Mac-App 0.9.3.1: auch über den Partner 1/2 / also via partner
         teile.append(T.t("c_empfehlung.belegt", "de") % name); continue
      e = empfehlen(v, k, alc7t, profil)
      t = "%s: %s / %s A" % (name, _z(e["ilad"]), _z(e["ientl"]))
      if k == best and html:
         t = "<b>%s ★</b>" % t
      teile.append(t)
   return " · ".join(teile)
