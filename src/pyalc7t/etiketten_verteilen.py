# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Druckerwahl je Etikettenart und Wechselaufforderung – ohne Qt, gemeinsam für Programm, Dienst und API.
# 0.9.4: printer choice per label type and roll change request – without Qt, shared by window, service and API.
#
# Ablauf / flow:
#   1. plan(): je Akku die gewünschte Etikettenart (etiketten_einstellung.soll) und der Drucker, in dem diese Rolle
#      liegt („automatisch“); gibt es keinen, der gewählte bzw. vorgewählte Drucker. Aufträge je (Drucker, Rolle).
#      per battery the wanted label type and the printer holding that roll ("automatic"); if none, the chosen or
#      preselected printer. Jobs per (printer, roll).
#   2. frage(): paßt die eingelegte Rolle (gemerkt, sonst CUPS-Vorgabe) nicht → „Bitte Rolle X in Drucker Y
#      einlegen (vermutlich eingelegt: Z)“ mit [Gewechselt] [Ignorieren] [Abbrechen]. Unbekannte Rolle → keine Frage.
#      if the loaded roll does not match → change request; unknown roll → no question.
#   3. anwenden(): „gewechselt“ merkt die neue Rolle und druckt darauf, „ignorieren“ druckt passend auf die eingelegte
#      Rolle, „abbrechen“ läßt den Auftrag weg. Ohne Bediener (kopflos) gilt „ignorieren“ mit Hinweis.
#      "changed" remembers the new roll, "ignore" prints to fit the loaded roll, "cancel" drops the job; unattended
#      means "ignore" with a note.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
from . import etiketten_bauform as EB
from . import etiketten_einstellung as ES
from . import texte as T                    # Texte aus dem Katalog / texts from the catalogue

ENTSCHEIDUNGEN = ("gewechselt", "ignorieren", "abbrechen")
AUTOMATISCH = "auto"                        # Druckername für „automatisch je Etikettenart“ / printer name for automatic


def medium_name(m, sprache_=None):
   """Anzeigename eines Etiketts (Programmsprache) oder „unbekannt“. / display name of a label."""
   if m in EB.MEDIEN:
      return T.uebersetzen(EB.MEDIEN[m]["name"], sprache_)
   return T.t("e094.unbekannt", sprache_)


def plan(eintraege, drucker_namen, gewaehlt="", automatisch=False, d=None, info_von=None):
   """Aufträge planen. eintraege: [(nummer, soll_medium oder None)]; drucker_namen: eingerichtete Drucker (Reihenfolge
   = Vorrang); gewaehlt: gewählter bzw. vorgewählter Drucker (Rückfall). automatisch: je Etikettenart den Drucker
   mit dieser Rolle suchen, sonst alles auf „gewaehlt“. Liefert [dict(drucker, soll, nummern)] in Eingabe-Reihenfolge.
   plans jobs; automatic: find the printer holding the roll per label type, else everything to "gewaehlt"."""
   d = d or ES.laden()
   info_von = info_von or (lambda n: {"name": n})
   rollen = {}

   def eingelegt(p):
      """Eingelegte Rollen eines Druckers (je Drucker nur einmal ermittelt).
      loaded rolls of a printer (looked up only once per printer)."""
      if p not in rollen:
         rollen[p] = ES.eingelegt(p, info_von(p), d)
      return rollen[p]

   auftraege, index = [], {}
   for nr, soll in eintraege:
      p = gewaehlt
      if automatisch and soll:
         mit = [x for x in drucker_namen if soll in eingelegt(x)]
         if mit:
            p = gewaehlt if gewaehlt in mit else mit[0]
      if not p and drucker_namen:
         p = drucker_namen[0]
      k = (p, soll)
      if k not in index:
         index[k] = len(auftraege)
         auftraege.append(dict(drucker=p, soll=soll, nummern=[]))
      auftraege[index[k]]["nummern"].append(nr)
   return auftraege


def frage(auftrag, d=None, info=None):
   """Wechselfrage eines Auftrags oder None: dict(drucker, soll, ist, soll_name, ist_name, akkus, text).
   change question of a job or None."""
   soll, p = auftrag.get("soll"), auftrag.get("drucker")
   if not soll or not p:
      return None
   ist = ES.eingelegt(p, info, d or ES.laden())
   if not ist or soll in ist:
      return None              # Rolle paßt oder ist unbekannt / roll matches or is unknown
   return dict(drucker=p, soll=soll, ist=ist[0], soll_name=medium_name(soll), ist_name=medium_name(ist[0]),
               akkus=list(auftrag["nummern"]),
               text=T.t("e094.frage_text", soll=medium_name(soll), drucker=p, ist=medium_name(ist[0])))


def schluessel(drucker, soll):
   """Schlüssel einer Entscheidung „Drucker|Rolle“ (Webseite/API). / key of a decision."""
   return "%s|%s" % (drucker, soll)


def entscheidungen_lesen(w):
   """Entscheidungen aus der API: [{drucker, soll, entscheidung}] oder {"Drucker|Rolle": "…"} → {(drucker, soll): e}.
   decisions from the API."""
   aus = {}
   if isinstance(w, dict):
      for k, e in w.items():
         if isinstance(k, str) and "|" in k and e in ENTSCHEIDUNGEN:
            p, s = k.rsplit("|", 1)
            aus[(p, s)] = e
   elif isinstance(w, list):
      for x in w:
         if isinstance(x, dict) and x.get("entscheidung") in ENTSCHEIDUNGEN:
            aus[(str(x.get("drucker") or ""), str(x.get("soll") or ""))] = x["entscheidung"]
   return aus


def anwenden(auftrag, entscheidung, ist, d=None):
   """Entscheidung auf einen Auftrag anwenden; liefert das zu druckende Etikett (medium) oder None (abbrechen).
   „gewechselt“ merkt die Rolle. / applies a decision; returns the label to print or None (cancel)."""
   if entscheidung == "abbrechen":
      return None
   if entscheidung == "gewechselt":
      ES.rolle_merken(auftrag["drucker"], auftrag["soll"], 0, d)
      return auftrag["soll"]
   return ist                                  # ignorieren: passend auf die eingelegte Rolle / fit the loaded roll
