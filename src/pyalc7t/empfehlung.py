# -*- coding: utf-8 -*-
# Mac-App: Strom-Empfehlungen je Akkutyp, Profil und Kanal (inkl. Doppelkanal 3+4)
# Mac app: current recommendations per battery type, profile and channel (incl. shared channels 3+4)

from .alccore import *

PROFILE = [("schonend", "Automatisch – schonend"), ("normal", "Automatisch – normal"),
           ("schnell", "Automatisch – schnell"), ("maximal", "Automatisch – maximal"),
           ("fest", "Feste Werte (unten eingetragen)")]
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
   except Exception:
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
   return not (getattr(kan, "AkStatus", 0) == AKSTAT_KEIN_AKKU and not getattr(kan, "Aufz", False))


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
   name = getattr(n, "titel", "Kanal %d" % getattr(n, "kanalnummer", 0))
   if belegt(n):
      strom = max(getattr(n, "ILad", 0) or 0, getattr(n, "IEntl", 0) or 0)
      return strom, "%s läuft mit bis zu %s A" % (name, _z(strom))
   if getattr(n, "AkStatus", 0) in (AKSTAT_AKKU_ANG, AKSTAT_AKKU_VOLL, AKSTAT_AKKU_LEER):
      return gmax / 2, "an %s hängt ein Akku – Hälfte freigehalten" % name
   return 0.0, ""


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
         hinweise.append("Akku geschwächt – „%s“ gesperrt, normal geladen" % profil)
         profil = "normal"
   if profil == "fest" or c <= 0:
      ilad, ientl = v["ilad"], v["ientl"]
      grund = "feste Werte des Akkutyps"
   else:
      rl, re = _RATEN[familie(v)][profil]
      ilad, ientl = c * rl, c * re
      grund = "%s: Laden %s C, Entladen %s C" % (PROFILNAME[profil].split("– ")[-1], _z(rl), _z(re))
   if grenze_ges and c > 0 and ilad > 0.5 * c + 0.005:
      hinweise.append("Akku geschwächt – Ladestrom auf 0,5 C begrenzt"); ilad = 0.5 * c
   if profil == "maximal" and familie(v) != "blei":
      hinweise.append("Entladen mit 1 C: gemessene Kapazität fällt etwas niedriger aus als bei 0,2 C")
   grenze = kanalgrenze(v, kanal, alc7t)
   belegt, btext = nachbar_belegung(alc7t, kanal)
   frei = max(0.0, grenze - belegt) if geteilt(alc7t, kanal) else grenze
   if btext:
      hinweise.append(btext)
   if ilad > frei:
      kan = _kanal(alc7t, kanal)
      hinweise.append("Ladestrom auf %s A begrenzt (%s)" % (_z(frei), getattr(kan, "titel", "Kanal %d" % kanal))); ilad = frei
   if ientl > frei:
      hinweise.append("Entladestrom auf %s A begrenzt" % _z(frei)); ientl = frei
   ilad = round(ilad, 2); ientl = round(ientl, 2)
   if c > 0 and familie(v) in ("nimh", "nicd") and 0 < ilad < 0.3 * c:
      hinweise.append("unter 0,3 C ist die Voll-Erkennung (Delta-Peak) unsicher")
   if ilad < 0.05 or ientl < 0.05:
      hinweise.append("Strom zu klein – Kanal reicht nicht")
   return dict(ilad=ilad, ientl=ientl, profil=profil, grund=grund, hinweise=hinweise,
               frei=frei, belegt=belegt)


def _schluessel(alc7t):
   """Kanalschlüssel des Geräts, sonst die vier ALC-7000-Kanäle. / the channel keys of the device, else the four of the
   ALC 7000."""
   try:
      return sorted(alc7t.kanaele) if alc7t is not None else [KANAL1, KANAL2, KANAL3, KANAL4]
   except Exception:
      return [KANAL1, KANAL2, KANAL3, KANAL4]


def bester_kanal(v, alc7t=None, profil=None):
   """Freien Kanal vorschlagen (Schlüssel): zuerst einer mit eingelegtem Akku, dann ohne Stromkürzung,
   dann geteilte/schwache Kanäle vor den starken (hält die starken frei). Kanäle, deren Gerät
   die Akku-Chemie nicht kann, fallen weg.
   Suggest a free channel (key)."""
   kandidaten = []
   for k in _schluessel(alc7t):
      kan = _kanal(alc7t, k)
      if belegt(kan):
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
      name = getattr(kan, "titel", "Kanal %d" % k).replace("Kanal ", "K")
      if belegt(kan):
         teile.append("%s belegt" % name); continue
      e = empfehlen(v, k, alc7t, profil)
      t = "%s: %s / %s A" % (name, _z(e["ilad"]), _z(e["ientl"]))
      if k == best and html:
         t = "<b>%s ★</b>" % t
      teile.append(t)
   return " · ".join(teile)
