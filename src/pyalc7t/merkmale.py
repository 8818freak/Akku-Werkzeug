# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Merkmalskatalog – zentrale Liste aller Gerätemerkmale (Grundlage für Verpolschutz je Gerät,
# herstellerneutrale Programmnamen und Handeingabe). Ohne Qt (läuft auch im Dienst auf dem Raspberry Pi).
# Mac app 0.9.4: feature catalogue – central list of all device features (basis for reverse-polarity protection per
# device, manufacturer-neutral program names and manual entry). No Qt (also runs in the service on the Raspberry Pi).
#
# Aufbau / structure:
#   KATALOG          Schlüssel → Beschreibung des Merkmals (Typ, sicherheitsrelevant, vorsichtiger Wert, je Kanal,
#                    eingetragen oder abgeleitet). Neues Merkmal = Eintrag hier + Texte in texte/{de,en}/
#                    code094_merkmale.toml ([merkmal] Name und Erklärung) + Werte in den Treibern; Code nur für
#                    das VERHALTEN, das sich daraus ergibt.
#                    key → description of the feature (type, safety-relevant, cautious value, per channel, entered or
#                    derived). New feature = entry here + texts + values in the drivers; code only for the BEHAVIOUR.
#   Treiberdatei     Abschnitt [merkmale], je Merkmal eine Zeile:
#                      verpolschutz = { wert = "ja", quelle = "Bedienungsanleitung Kap. 3", seite = "12" }
#                    optional je Kanal: kanaele = { 3 = "nein" } (nur bei Merkmalen mit je_kanal). Fehlt ein Merkmal,
#                    gilt „unbekannt“. Vererbung über basiert_auf: je Merkmal ersetzt der Kind-Treiber den ganzen
#                    Eintrag (wert, quelle und seite gehören zusammen und werden nicht gemischt).
#                    driver file section [merkmale], one line per feature; optional per channel. A missing feature is
#                    "unknown". Inheritance: the child driver replaces the whole entry per feature (never mixed).
#   Abfrage          merkmal(geraet, schluessel, kanal=None) → Merkmalwert (wert, wirksam, quelle, seite …);
#                    wirksam(…) → der Wert, nach dem das Programm handeln soll („unbekannt“ → vorsichtiger Wert).
#                    query; wirksam() is the value the program acts on ("unknown" → cautious value).
#
# Fehler im Abschnitt [merkmale] sperren den Treiber NICHT: Unbekannte Merkmale (z. B. aus einer neueren
# Programmfassung) werden übergangen, ungültige Werte gelten als „unbekannt“ – beides wird gemeldet
# (Beschreibung.merkmal_hinweise, Programmprotokoll, werkzeuge/merkmale_pruefen.py). So bleibt ein Treiber aus einer
# neueren Sammlung lesbar, und es gilt immer der vorsichtige Fall.
# Errors in [merkmale] do NOT block the driver: unknown features (e.g. from a newer program version) are skipped,
# invalid values count as "unknown" – both are reported. A driver from a newer collection stays usable and the cautious
# case always applies.
#
# Der Abschnitt zählt NICHT zur Treiber-Prüfsumme (sammlungen._kanonisch), wie [firmware]: er ändert nichts an dem,
# was das Programm an das Gerät schickt; neue Merkmalswerte dürfen Freigaben ungeprüfter Treiber nicht ungültig machen.
# The section is NOT part of the driver checksum (like [firmware]): it changes nothing sent to the device.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Programmprotokoll (protokoll.py) / program log
from collections import namedtuple

from . import texte as _T

# ------------------------------------------------------------------------------------------- Werte / values
JA = _T.kennung("ja")
NEIN = _T.kennung("nein")
UNBEKANNT = _T.kennung("unbekannt")

# Typen und ihre erlaubten Werte (gespeicherte Bezeichner; angezeigt über merkmal_wert.<wert>)
# types and their allowed values (stored identifiers; shown via merkmal_wert.<value>)
TYPEN = {
   "ja_nein": (JA, NEIN, UNBEKANNT),
   # Mac-App 0.9.4 (Handeingabe): „auswahl“ – die erlaubten Werte nennt der Katalogeintrag selbst (Merkmal.auswahl),
   # „unbekannt“ kommt immer dazu. / "auswahl": the allowed values are listed by the catalogue entry itself
   # (Merkmal.auswahl), "unbekannt" is always added.
   "auswahl": None,
}

# Zulässige Felder eines Eintrags / allowed fields of an entry
FELDER = ("wert", "quelle", "seite", "kanaele")

# Art eines Merkmals / kind of a feature
EINGETRAGEN = "eingetragen"     # steht im Abschnitt [merkmale] / entered in the [merkmale] section
ABGELEITET = "abgeleitet"       # aus vorhandenen Treiberangaben berechnet / computed from existing driver data


class Merkmal(namedtuple("Merkmal", "schluessel typ sicherheitsrelevant vorsichtig je_kanal art quelle_pflicht auswahl",
                         defaults=(None,))):
   """Ein Eintrag des Merkmalskatalogs. / one entry of the feature catalogue.
      schluessel          Name im Abschnitt [merkmale] und in den Textschlüsseln merkmal.<schluessel>(_erklaerung)
                          name in the [merkmale] section and in the text keys
      typ                 Schlüssel in TYPEN / key in TYPEN
      sicherheitsrelevant True: falsche Angabe kann Akku oder Gerät gefährden – „ja“ nur mit Quelle
                          True: a wrong value can endanger battery or device – "ja" only with a source
      vorsichtig          Wert, nach dem das Programm bei „unbekannt“ handelt / value acted on when "unknown"
      je_kanal            darf je Kanal abweichen (Feld kanaele) / may differ per channel
      art                 EINGETRAGEN oder ABGELEITET / entered or derived
      quelle_pflicht      Werte außer dem vorsichtigen brauchen eine Quelle / values other than the cautious one need
                          a source
      auswahl             nur bei typ „auswahl“: erlaubte Werte (ohne „unbekannt“, das immer gilt)
                          only for type "auswahl": allowed values (without "unbekannt", which always applies)"""

   def name(self, sprache=None):
      """Anzeigename in der Sprache. / display name in the language."""
      return _T.t("merkmal." + self.schluessel, sprache)

   def erklaerung(self, sprache=None):
      """Kurze Erklärung in der Sprache. / short explanation in the language."""
      return _T.t("merkmal." + self.schluessel + "_erklaerung", sprache)

   def werte(self):
      """Erlaubte Werte (bei „auswahl“ die eigene Liste plus „unbekannt“). / allowed values (for "auswahl" the own
      list plus "unbekannt")."""
      if self.typ == "auswahl":
         return tuple(self.auswahl or ()) + (UNBEKANNT,)
      return TYPEN[self.typ]


# ------------------------------------------------------------------------------------------- Katalog / catalogue
# Reihenfolge = Anzeigereihenfolge. / order = display order.
KATALOG = {}


def _eintragen(m):
   """Merkmal in den Katalog aufnehmen (prüft die Angaben gleich mit). / adds a feature to the catalogue (checked)."""
   assert m.typ in TYPEN, m
   assert (m.typ == "auswahl") == bool(m.auswahl), m
   assert m.vorsichtig in m.werte() and m.vorsichtig != UNBEKANNT, m
   assert m.art in (EINGETRAGEN, ABGELEITET), m
   KATALOG[m.schluessel] = m


# Verpolschutz (Fahrplan 0.9.4, WUENSCHE „Verpolschutz je Gerät“): schützt sich das Gerät (bzw. der Kanal) selbst
# gegen einen verkehrt herum angeschlossenen Akku? Unbekannt → wie „nein“ (harte Warnung). Warntexte folgen im
# nächsten Schritt; hier nur das Merkmal.
# reverse-polarity protection: does the device (channel) protect itself against a battery connected the wrong way
# round? Unknown → like "no" (hard warning). Warning texts follow in the next step; here only the feature.
_eintragen(Merkmal("verpolschutz", "ja_nein", sicherheitsrelevant=True, vorsichtig=NEIN, je_kanal=True,
                   art=EINGETRAGEN, quelle_pflicht=True))

# Gemeinsame Endstufe: abgeleitet aus kanaele.endstufen_paare (bleibt dort, Lotse/Kachel/Datenbank lesen es weiter
# über Beschreibung.endstufen). Fehlt die Angabe im Treiber → unbekannt. Nur Anzeige, kein Verhalten.
# shared output stage: derived from kanaele.endstufen_paare (stays there; behaviour keeps using it). Display only.
_eintragen(Merkmal("gemeinsame_endstufe", "ja_nein", sicherheitsrelevant=False, vorsichtig=JA, je_kanal=True,
                   art=ABGELEITET, quelle_pflicht=False))


# ------------------------------------------------------------------- Mac-App 0.9.4: Handeingabe / manual entry
# Werte der neuen Merkmale (gespeicherte Bezeichner; angezeigt über merkmal_wert.<wert>)
# values of the new features (stored identifiers; shown via merkmal_wert.<value>)
ANB_KEINE = _T.kennung("keine")           # Programm kann das Gerät weder lesen noch steuern / neither read nor control
ANB_LESEN = _T.kennung("nur_lesen")       # nur Meßwerte lesen / read measurements only
ANB_STEUERN = _T.kennung("steuern")       # lesen und steuern / read and control
FUEHLER_JA = _T.kennung("vorhanden")
FUEHLER_FEHLT = _T.kennung("fehlt")

# PC-Schnittstelle vorhanden? Sagt nichts darüber, ob das Programm sie nutzen kann (ALC 9000: USB vorhanden, Protokoll
# unbekannt) – dafür „anbindung“ (WUENSCHE „Merkmale/Handeingabe – Hinweise Zwilling Nr. 189“). Nur Anzeige.
# PC interface present? Says nothing about whether the program can use it – see "anbindung". Display only.
_eintragen(Merkmal("pc_schnittstelle", "ja_nein", sicherheitsrelevant=False, vorsichtig=NEIN, je_kanal=False,
                   art=EINGETRAGEN, quelle_pflicht=False))

# Anbindung an dieses Programm: keine (Handeingabe, Ladelotse zeigt „am Gerät einstellen“), nur_lesen, steuern.
# Unbekannt → wie „keine“ (das Programm verläßt sich nicht auf eine Verbindung).
# connection to this program: none (manual entry, pilot shows "set on the device"), read only, control.
# Unknown → like "none" (the program does not rely on a connection).
_eintragen(Merkmal("anbindung", "auswahl", sicherheitsrelevant=False, vorsichtig=ANB_KEINE, je_kanal=False,
                   art=EINGETRAGEN, quelle_pflicht=False, auswahl=(ANB_KEINE, ANB_LESEN, ANB_STEUERN)))

# Temperaturfühler je Kanal (Eigenschaft des einzelnen Geräts, z. B. ALC 8500 Expert-2 ohne Fühler gekauft).
# Unbekannt → wie „fehlt“: eine Übertemperatur-Grenze am Gerät wird dann nicht als wirksam angezeigt.
# temperature sensor per channel; unknown → like "missing": an over-temperature limit is then not shown as effective.
_eintragen(Merkmal("temperaturfuehler", "auswahl", sicherheitsrelevant=True, vorsichtig=FUEHLER_FEHLT, je_kanal=True,
                   art=EINGETRAGEN, quelle_pflicht=False, auswahl=(FUEHLER_JA, FUEHLER_FEHLT)))

# Verpolschutz der Ri-Meßbuchsen (eigene Vierleiter-Meßleitungen, kein Ladekanal). ALC 8500-2 und Ableger: „Systembedingt
# ist bei der Akku-Ri-Messfunktion kein Verpolungsschutz möglich“. Unbekannt → wie „nein“ (deutliche Warnung im
# Ri-Dialog). / reverse-polarity protection of the Ri measuring sockets; unknown → like "no" (clear warning).
_eintragen(Merkmal("verpolschutz_ri", "ja_nein", sicherheitsrelevant=True, vorsichtig=NEIN, je_kanal=False,
                   art=EINGETRAGEN, quelle_pflicht=True))


def angebunden(geraet):
   """Kann das Programm das Gerät steuern (Merkmal „anbindung“ wirksam = steuern)? Ohne Angabe gilt bei Treibern MIT
   Protokoll „steuern“ (so verhielten sie sich immer), bei Gerätebeschreibungen ohne Protokoll „keine“.
   can the program control the device? Without a value drivers WITH a protocol count as "steuern" (as they always
   did), descriptions without a protocol as "keine"."""
   b = _beschreibung(geraet)
   if b is None:
      return False
   w = merkmal(b, "anbindung")
   if not w.bekannt:
      return bool(getattr(b, "protokoll", "") and getattr(b, "protokoll", "") != "keine")
   return w.wert == ANB_STEUERN


def temperaturgrenze_wirksam(geraet, kanal=None):
   """Darf eine Übertemperatur-Grenze AM GERÄT als wirksam angezeigt werden? Nur mit Temperaturfühler (wirksam
   „vorhanden“); „fehlt“ und „unbekannt“ → False. / may an over-temperature limit ON THE DEVICE be shown as effective?
   Only with a sensor; "missing" and "unknown" → False."""
   return wirksam(geraet, "temperaturfuehler", kanal) == FUEHLER_JA


VERPOL_RI_MILD = "mild"
VERPOL_RI_WARNUNG = "warnung"


def verpol_ri_hinweis(geraet, sprache=None):
   """(Text, deutlich) für den Ri-Dialog: belegtes „ja“ → milder Hinweis; „nein“/„unbekannt“/kein Gerät → deutliche
   Warnung („Ri-Meßbuchsen haben keinen Verpolungsschutz – falscher Anschluß kann das Gerät zerstören“).
   (text, prominent) for the Ri dialog: documented "yes" → mild note; otherwise a clear warning."""
   b = _beschreibung(geraet)
   w = merkmal(b, "verpolschutz_ri") if b is not None else None
   if w is not None and w.wirksam == JA:
      return _T.t("c_hand094.ri_verpol_mild", sprache), False
   if w is not None and w.wert == NEIN:
      q = _T.t("c_merkmale.quelle_seite", sprache, quelle=w.quelle, seite=w.seite) if w.seite else w.quelle
      return _T.t("c_hand094.ri_verpol_nein", sprache, quelle=q or "–"), True
   return _T.t("c_hand094.ri_verpol_unbelegt", sprache), True


def _ableiten_endstufe(daten, kanal):
   """gemeinsame_endstufe aus kanaele.endstufen_paare: (wert, quelle). / derived value and source."""
   k = (daten or {}).get("kanaele") or {}
   if "endstufen_paare" not in k:
      return UNBEKANNT, ""
   paare = k.get("endstufen_paare") or []
   im_paar = set()
   for p in paare:
      try:
         im_paar.update(int(x) for x in p)
      except (TypeError, ValueError):
         return UNBEKANNT, ""
   if kanal is None:
      wert = JA if im_paar else NEIN
   else:
      wert = JA if int(kanal) in im_paar else NEIN
   return wert, _T.kennung("kanaele.endstufen_paare")


ABLEITUNGEN = {"gemeinsame_endstufe": _ableiten_endstufe}


# ------------------------------------------------------------------------------------------- Prüfen / validation
def _hinweis(schluessel, **werte):
   """Meldung als Baustein (deutsch, in der Anzeige übersetzbar). / message as building block (German, translatable)."""
   return _T.KText("c_merkmale." + schluessel, **werte)


def _wert_gueltig(m, w):
   """Ist w ein erlaubter Wert des Merkmals m? / is w an allowed value of feature m?"""
   return isinstance(w, str) and w in m.werte()


def auswerten(abschnitt):
   """Abschnitt [merkmale] eines (aufgelösten) Treibers prüfen und vereinheitlichen.
   Liefert (merkmale, hinweise): merkmale = {schluessel: {wert, quelle, seite, kanaele {int: wert}}} nur mit gültigen
   Angaben (ungültige Werte → „unbekannt“), hinweise = Liste der Meldungen (KText, leer = in Ordnung).
   checks and normalises the [merkmale] section of a (resolved) driver. Returns (features, notes): only valid data
   (invalid values → "unknown") and the list of messages (empty = fine)."""
   hinweise = []
   erg = {}
   if abschnitt is None:
      return erg, hinweise
   if not isinstance(abschnitt, dict):
      return erg, [_hinweis("p_abschnitt")]
   for schl, eintrag in abschnitt.items():
      m = KATALOG.get(schl)
      if m is None:
         hinweise.append(_hinweis("p_unbekannt", merkmal=schl))
         continue
      if m.art == ABGELEITET:
         hinweise.append(_hinweis("p_abgeleitet", merkmal=schl))
         continue
      if isinstance(eintrag, str):
         eintrag = {"wert": eintrag}
      if not isinstance(eintrag, dict):
         hinweise.append(_hinweis("p_form", merkmal=schl))
         continue
      for f in eintrag:
         if f not in FELDER:
            hinweise.append(_hinweis("p_feld", merkmal=schl, feld=f, erlaubt=", ".join(FELDER)))
      quelle = str(eintrag.get("quelle", "") or "").strip()
      seite = str(eintrag.get("seite", "") or "").strip()
      wert = eintrag.get("wert", UNBEKANNT)
      if not _wert_gueltig(m, wert):
         hinweise.append(_hinweis("p_wert", merkmal=schl, wert=wert, erlaubt=", ".join(m.werte())))
         wert = UNBEKANNT
      elif m.quelle_pflicht and wert not in (UNBEKANNT, m.vorsichtig) and not quelle:
         # Ein sicherheitsrelevantes „ja“ ohne Beleg gilt nicht. / an unsupported safety-relevant claim does not count.
         hinweise.append(_hinweis("p_quelle", merkmal=schl, wert=wert))
         wert = UNBEKANNT
      kanaele = {}
      kroh = eintrag.get("kanaele")
      if kroh is not None:
         if not m.je_kanal:
            hinweise.append(_hinweis("p_kein_kanal", merkmal=schl))
         elif not isinstance(kroh, dict):
            hinweise.append(_hinweis("p_kanaele", merkmal=schl))
         else:
            for k, w in kroh.items():
               try:
                  kn = int(k)
                  if kn < 1:
                     raise ValueError(k)
               except (TypeError, ValueError):
                  hinweise.append(_hinweis("p_kanal", merkmal=schl, kanal=k))
                  continue
               if not _wert_gueltig(m, w):
                  hinweise.append(_hinweis("p_wert", merkmal="%s/%s" % (schl, kn), wert=w,
                                           erlaubt=", ".join(m.werte())))
                  continue
               if m.quelle_pflicht and w not in (UNBEKANNT, m.vorsichtig) and not quelle:
                  hinweise.append(_hinweis("p_quelle", merkmal="%s/%s" % (schl, kn), wert=w))
                  continue
               kanaele[kn] = w
      erg[schl] = dict(wert=wert, quelle=quelle, seite=seite, kanaele=kanaele)
   return erg, hinweise


def kanaele_pruefen(merkmale, anzahl):
   """Kanalnummern über der Kanalzahl des Geräts melden. / reports channel numbers above the device's channel count."""
   h = []
   for schl, e in (merkmale or {}).items():
      for kn in sorted(e.get("kanaele") or {}):
         if kn > anzahl:
            h.append(_hinweis("p_kanal", merkmal=schl, kanal=kn))
   return h


# ------------------------------------------------------------------------------------------- Abfrage / query
class Merkmalwert(namedtuple("Merkmalwert", "schluessel wert wirksam quelle seite sicherheitsrelevant art")):
   """Ergebnis einer Abfrage. wert = Angabe (ja/nein/unbekannt); wirksam = Wert, nach dem das Programm handelt
   (bei „unbekannt“ der vorsichtige Wert des Katalogs). / result of a query. wert = stated value; wirksam = value the
   program acts on (the catalogue's cautious value when unknown)."""

   @property
   def bekannt(self):
      """Angabe vorhanden (nicht „unbekannt“)? / value stated (not "unknown")?"""
      return self.wert != UNBEKANNT

   def wert_text(self, sprache=None):
      """Wert als Anzeigetext. / value as display text."""
      return _T.t("merkmal_wert." + self.wert, sprache)

   def name(self, sprache=None):
      """Anzeigename des Merkmals. / display name of the feature."""
      return KATALOG[self.schluessel].name(sprache)


def _beschreibung(geraet):
   """Beschreibung aus Beschreibung | Treiberschlüssel | dict mit „treiber“/„modell“ | None.
   description from a description, driver key, dict with "treiber"/"modell", or None."""
   if geraet is None:
      return None
   if hasattr(geraet, "daten") and hasattr(geraet, "schluessel"):
      return geraet
   schl = geraet
   if isinstance(geraet, dict):
      schl = geraet.get("treiber") or geraet.get("modell") or ""
   if not isinstance(schl, str) or not schl:
      return None
   try:
      from . import treiberdatei
      return treiberdatei.beschreibung(schl)
   except Exception:
      _plog.debug("merkmale._beschreibung: Treiber nicht ladbar – gilt als unbekannt", exc_info=True)
      return None


def merkmal(geraet, schluessel, kanal=None):
   """Merkmal eines Geräts abfragen (vorsichtiger Rückfall: kein/unbekannter Treiber, fehlende oder ungültige Angabe →
   „unbekannt“, wirksam = vorsichtiger Wert). geraet: Beschreibung, Treiberschlüssel oder dict mit „treiber“.
   kanal: Kanalnummer (1 …) für je-Kanal-Angaben. Ein Schlüssel außerhalb des Katalogs ist ein Programmierfehler
   (KeyError). / query a device feature (cautious fallback). A key outside the catalogue is a programming error."""
   m = KATALOG[schluessel]
   b = _beschreibung(geraet)
   wert, quelle, seite = UNBEKANNT, "", ""
   if b is not None:
      if m.art == ABGELEITET:
         try:
            wert, quelle = ABLEITUNGEN[schluessel](b.daten, kanal)
         except Exception:
            _plog.debug("merkmale.merkmal: Ableitung %s fehlgeschlagen – unbekannt", schluessel, exc_info=True)
            wert, quelle = UNBEKANNT, ""
      else:
         e = (getattr(b, "merkmale", None) or {}).get(schluessel)
         if e:
            wert, quelle, seite = e["wert"], e["quelle"], e["seite"]
            if kanal is not None and m.je_kanal:
               try:
                  wert = e["kanaele"].get(int(kanal), wert)
               except (TypeError, ValueError):
                  wert = UNBEKANNT
   wirk = m.vorsichtig if wert == UNBEKANNT else wert
   return Merkmalwert(schluessel, wert, wirk, quelle, seite, m.sicherheitsrelevant, m.art)


def wirksam(geraet, schluessel, kanal=None):
   """Nur der Wert, nach dem das Programm handeln soll (unbekannt → vorsichtig). / only the value to act on."""
   return merkmal(geraet, schluessel, kanal).wirksam


def alle_merkmale(geraet, kanal=None):
   """Alle Katalogmerkmale eines Geräts in Katalogreihenfolge. / all catalogue features of a device, in order."""
   return [merkmal(geraet, s, kanal) for s in KATALOG]


def luecken(geraet):
   """Eingetragene Merkmale, die für dieses Gerät noch „unbekannt“ sind (Lückenliste). Ein Merkmal mit Angaben je
   Kanal zählt als Lücke, solange der Gerätewert unbekannt ist und nicht jeder Kanal einen Wert hat.
   entered features still "unknown" for this device (gap list)."""
   b = _beschreibung(geraet)
   erg = []
   for s, m in KATALOG.items():
      if m.art != EINGETRAGEN:
         continue
      w = merkmal(b, s)
      if w.bekannt:
         continue
      e = (getattr(b, "merkmale", None) or {}).get(s) or {}
      n = int(getattr(b, "kanaele", 0) or 0)
      if m.je_kanal and n and all(e.get("kanaele", {}).get(k, UNBEKANNT) != UNBEKANNT for k in range(1, n + 1)):
         continue
      erg.append(s)
   return erg


def api_liste(geraet, sprache="de"):
   """Merkmale für die Schnittstelle (nur ergänzend, z. B. GET /api/v1/status → geraete[].merkmale): Liste von
   {schluessel, name, wert, wert_text, wirksam, sicherheitsrelevant, quelle, seite, art} in der Sprache des Aufrufers.
   features for the interface (additional only), in the caller's language."""
   erg = []
   for w in alle_merkmale(geraet):
      erg.append(dict(schluessel=w.schluessel, name=w.name(sprache), wert=w.wert, wert_text=w.wert_text(sprache),
                      wirksam=w.wirksam, sicherheitsrelevant=w.sicherheitsrelevant, quelle=w.quelle, seite=w.seite,
                      art=w.art))
   return erg


def anzeige_zeilen(geraet, sprache=None):
   """Merkmale als Anzeigezeilen „Name: Wert“ (mit Quelle, falls angegeben) – für Geräteinfo, Webseite, Anleitung.
   features as display lines "name: value" (with source if given)."""
   z = []
   for w in alle_merkmale(geraet):
      if w.quelle and w.art == EINGETRAGEN:
         q = _T.t("c_merkmale.quelle_seite", sprache, quelle=w.quelle, seite=w.seite) if w.seite else w.quelle
         z.append(_T.t("c_merkmale.zeile_quelle", sprache, name=w.name(sprache), wert=w.wert_text(sprache), quelle=q))
      else:
         z.append(_T.t("c_merkmale.zeile", sprache, name=w.name(sprache), wert=w.wert_text(sprache)))
   # Mac-App 0.9.4: ohne (belegten) Temperaturfühler ist eine Übertemperatur-Grenze am Gerät nicht wirksam
   # 0.9.4: without a (documented) temperature sensor an over-temperature limit on the device is not effective
   if _beschreibung(geraet) is not None and not temperaturgrenze_wirksam(geraet):
      z.append(_T.t("c_hand094.temp_grenze_unwirksam", sprache))
   return z


# ------------------------------------------------------------------------------------------- Verpolung / reverse polarity
# Mac-App 0.9.4 (Schritt 2): Warntext vor Verpolung nach dem Merkmal „verpolschutz“ des Geräts (je Kanal). Nur mit
# BELEGTEM „ja“ gibt es den milden Hinweis; „nein“ und „unbekannt“ warnen deutlich (bei „nein“ mit der Aussage, daß der
# Kanal sofort zerstört wird – beim ALC 7000 aus der Praxis bekannt). Ohne Gerät/Kanal: die bisherige allgemeine
# Warnung (c_akkudb.polung). Texte in texte/{de,en}/code094_verpol.toml, Abschnitt [c_verpol].
# 0.9.4 (step 2): warning text about reverse polarity according to the device's "verpolschutz" feature (per channel).
# Only a DOCUMENTED "yes" gives the mild note; "no" and "unknown" warn clearly. Without device/channel: the previous
# general warning. Texts in texte/{de,en}/code094_verpol.toml, section [c_verpol].
VERPOL_MILD = "mild"            # belegter Verpolschutz / documented protection
VERPOL_HART = "hart"            # belegt ohne Schutz / documented as unprotected
VERPOL_UNBELEGT = "unbelegt"    # nicht belegt (unbekannt) / not documented
VERPOL_ALLGEMEIN = "allgemein"  # kein Gerät bekannt / no device known


def verpol_stufe(geraet, kanal=None):
   """Warnstufe vor Verpolung: VERPOL_MILD | VERPOL_HART | VERPOL_UNBELEGT | VERPOL_ALLGEMEIN (kein Gerät).
   Gehandelt wird nach merkmal(…).wirksam: nur ein wirksames „ja“ ist mild.
   warning level for reverse polarity; acts on merkmal(…).wirksam: only an effective "yes" is mild."""
   if _beschreibung(geraet) is None:
      return VERPOL_ALLGEMEIN
   w = merkmal(geraet, "verpolschutz", kanal)
   if w.wirksam == JA:
      return VERPOL_MILD
   return VERPOL_HART if w.wert == NEIN else VERPOL_UNBELEGT


def verpol_hinweis(geraet, kanal=None, sprache=None):
   """(Text, deutlich) – Hinweis vor Verpolung für Gerät/Kanal in der Sprache; deutlich=False nur beim milden Hinweis
   (Anzeige dann nicht rot). / (text, prominent) – note about reverse polarity for device/channel; prominent=False only
   for the mild note (then not shown in red)."""
   stufe = verpol_stufe(geraet, kanal)
   if stufe == VERPOL_MILD:
      w = merkmal(geraet, "verpolschutz", kanal)
      q = _T.t("c_merkmale.quelle_seite", sprache, quelle=w.quelle, seite=w.seite) if w.seite else w.quelle
      return _T.t("c_verpol.mild", sprache, quelle=q), False
   if stufe == VERPOL_ALLGEMEIN:
      return _T.t("c_akkudb.polung", sprache), True       # bisherige allgemeine Warnung / previous general warning
   return _T.t("c_verpol." + stufe, sprache), True
