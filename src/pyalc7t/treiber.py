# -*- coding: utf-8 -*-
# Mac-App 3.0: Geräteschicht – austauschbare Treiber je Ladegerät
# Mac app 3.0: device layer – interchangeable drivers per charger
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Jeder Treiber bietet dieselbe Schnittstelle wie die ursprüngliche ALC-7000-Klasse cls_rs232
# (read_Progr, read_Mess, write_KanAktivieren …), damit die Kanallogik (alckanal.py) unverändert
# für alle Geräte arbeitet. Gerätefremde Zustände werden in die ALC-7000-Begriffe übersetzt
# (Kanalstatus aktiv/inaktiv, Akkustatus, Stromrichtung).
# Every driver offers the same interface as the original ALC 7000 class cls_rs232 (read_Progr,
# read_Mess, write_KanAktivieren …) so the channel logic (alckanal.py) works unchanged for all
# devices. Device-specific states are translated into the ALC 7000 vocabulary (channel status
# active/inactive, battery status, current direction).
#
# Zusätzlich je Treiber / additionally per driver:
#   verbinden()            -> dict(kennung, version, modell, kanaele, hinweis)   (im Mess-Thread / in the poll thread)
#   start_pruefen(kanal)   -> Liste von Meldungen / list of messages (leer = in Ordnung / empty = ok)
#   kanalgrenze(k, unenn, laden=True) -> Höchststrom in A / maximum current in A
#   nachbar(k)             -> (Nachbarkanal, gemeinsamer Höchststrom) oder None / (neighbour, shared max) or None
#   endstufen_paar(k)      -> Kanal, mit dem k nacheinander bedient wird, oder None / channel served alternately, or None
#   temperaturen()         -> dict oder None / dict or None
#   korrektur_text(k)      -> Text, falls das Gerät Werte beim Programmieren korrigiert hat / text if the device corrected values
#
from .alccore import *
from .alcrs232 import cls_rs232, Rs232Error
from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
from . import treiberdatei


class TreiberInfo(object):
   """Beschreibung eines Gerätemodells für Auswahl und Anzeige.
   Description of a device model for selection and display."""

   def __init__(self, schluessel, name, klasse, kanaele, getestet, quelle, programme, akkutypen,
                schnittstelle, hinweis="", beschreibung=None):
      """Angaben zum Modell übernehmen. / stores the data of the model."""
      self.schluessel = schluessel      # z. B. / e.g. "alc7000", "alc8500-2"
      self.name = name                  # Anzeigename / display name
      self.klasse = klasse              # Treiberklasse / driver class
      self.kanaele = kanaele            # Zahl der Kanäle / number of channels
      self.getestet = getestet          # am echten Gerät erprobt? / tried on a real device?
      self.quelle = quelle              # Protokollquelle / protocol source
      self.programme = programme        # unterstützte Programme (PROG_…) / supported programs
      self.akkutypen = akkutypen        # unterstützte Chemien (AKKU_TYP_…) / supported chemistries
      self.schnittstelle = schnittstelle
      self.hinweis = hinweis
      self.beschreibung = beschreibung  # Mac-App 3.1: Treiberdatei / driver file (treiberdatei.Beschreibung)

   def kann(self, faehigkeit):
      return bool(self.beschreibung and self.beschreibung.kann(faehigkeit))

   def anzeigename(self):
      return self.name if self.getestet else _T.KText("c_treiber.ungetestet", name=self.name)


def quelle_text(quelle, sprache_=None):
   """Mac-App 0.9.3: Protokollquelle für die Anzeige in der Programmsprache. Übersetzt wird nur der feste Zusatz
   „(nur gelesen)“; Titel von Unterlagen (z. B. „Bedienungsanleitung ALC 8500-2 Expert Kap. 18“) bleiben, wie sie in
   der Treiberdatei stehen – es gibt sie nur auf deutsch.
   0.9.3: protocol source for display in the program language. Only the fixed addition "(nur gelesen)" is
   translated; titles of documents stay as written in the driver file – they exist in German only."""
   T = _T
   q = quelle or ""
   nur = T.t("desktop093.nur_gelesen", "de")         # Zusatz in der Treiberdatei / addition in the driver file
   if nur in q and T.sprache_pruefen(sprache_ or T.sprache()) != "de":
      q = q.replace(nur, T.t("desktop093.nur_gelesen", sprache_))
   return q


def _schreibsperre(fn):
   """Mac-App 3.4: Schreibbefehl nur mit geprüftem oder freigegebenem Treiber. / write only with an
   unverified driver after the per-device unlock."""
   def gesperrt(self, *a, **k):
      # DE: Sicherheitsprüfung vor jedem Schreibbefehl: ungeprüfter Treiber ohne Freigabe → Rs232Error.
      # EN: safety check before every write command: an unverified driver without unlock → Rs232Error.
      if getattr(self.b, "ungeprueft", False):
         from . import sammlungen
         if not sammlungen.schreiben_freigegeben(self.b, getattr(self, "seriennummer", "")):
            raise Rs232Error(sammlungen.sperrtext(self.b, getattr(self, "seriennummer", "")))
      return fn(self, *a, **k)
   gesperrt.__name__ = fn.__name__
   gesperrt.__doc__ = fn.__doc__
   return gesperrt


# ---------------------------------------------------------------------------- ALC 7000
class Alc7000Treiber(cls_rs232):
   """ALC 7000 Expert über RS-232 (9600 Bd 8E1). Protokoll aus alc7t.bas (Frank Steinberg 2006),
   in Python von Joachim Siebold (pyalc7t, GPLv2) – die Klasse cls_rs232 ist dessen Code.
   ALC 7000 Expert via RS-232 (9600 Bd 8E1). Protocol from alc7t.bas (Frank Steinberg 2006),
   ported to Python by Joachim Siebold (pyalc7t, GPLv2) – cls_rs232 is his code."""

   MODELL = "alc7000"
   # Mac-App 0.9.2: „f“ liefert auch während eines Laufs das eingestellte Programm (Gerätebefund 27.12.2026) – die
   # Kanallogik liest es nach und erkennt so ein am Gerät umgestelltes Programm. / "f" returns the set program also
   # during a run (device finding 2026-12-27) – the channel logic re-reads it to detect a program changed on the device.
   PROGRAMM_IM_LAUF = True

   def __init__(self, device, modell="alc7000", beschreibung=None):
      """Treiber mit Treiberdatei anlegen (noch nicht geöffnet). / creates the driver with its driver file (not open)."""
      super().__init__(device)
      from . import treiberdatei
      self.b = beschreibung or treiberdatei.beschreibung(modell)
      self.modell = modell

   def verbinden(self):
      """Kennung „ALC7000“ und Firmwarestand lesen; ein anderes Gerät wird abgewiesen.
      EN: reads the id "ALC7000" and the firmware version; any other device is refused."""
      kennung = self.read_ident()
      version = self.read_version()
      if kennung != "ALC7000":
         raise Rs232Error(_T.t("vm093j.fe_017", "de") % kennung)
      return dict(kennung=kennung, version=version, modell=self.b.name if self.b else _T.kennung("ALC 7000 Expert"), kanaele=4, hinweis="")

   # Grenzen laut pyalc7t (Kanal 1/2: 3,5 A bzw. 28,8 W; Kanal 3+4 zusammen 1 A)
   # limits as in pyalc7t (channel 1/2: 3.5 A or 28.8 W; channels 3+4 together 1 A)
   # Mac-App 3.1: Werte aus der Treiberdatei alc7000.toml, ohne Datei wie bisher fest
   # values from the driver file alc7000.toml, without file fixed as before
   def kanalgrenze(self, k, unenn, laden=True):
      g = self.b.grenzen.get(k) if self.b else None
      if g:
         return treiberdatei.kanal_hoechststrom(g, unenn, laden)     # Mac-App 3.6: mit Stromstufen / with steps
      if k in (KANAL1, KANAL2):
         return min(3.5, 28.8 / unenn) if unenn > 0 else 3.5
      return 1.0

   def nachbar(self, k):
      """(Nachbarkanal, gemeinsamer Höchststrom) – beim ALC 7000 teilen sich Kanal 3 und 4 zusammen 1 A.
      EN: (neighbour channel, shared maximum current) – on the ALC 7000 channels 3 and 4 share 1 A."""
      if self.b:
         return self.b.geteilt.get(k)
      if k == KANAL3:
         return KANAL4, 1.0
      if k == KANAL4:
         return KANAL3, 1.0
      return None

   def endstufen_paar(self, k):
      # Kanal 1 und 2 teilen sich eine Endstufe (Relais RE 200, ELVjournal 6/2000)
      # channels 1 and 2 share one power stage (relay RE 200, ELVjournal 6/2000)
      if self.b:
         return self.b.endstufen.get(k)
      return {KANAL1: KANAL2, KANAL2: KANAL1}.get(k)

   def temperaturen(self):
      return None

   def vorgang_fertig(self, kanal, progr, akstatus):
      """DE: Mac-App 0.9.3.1: Ist der Vorgang trotz „aktiv“ sicher zu Ende? Das ALC 7000 meldet weder Schritt noch
      Zyklus, nur Programm und Akkuzustand; „voll“/„leer“ kommt in Test, Auffrischen und Zyklisch auch zwischen den
      Schritten. Darum nur bei Programmen, deren einziger bzw. letzter Schritt „voll“/„leer“ meldet: Laden und
      Entladen/Laden mit „voll“, Entladen mit „leer“ (empfehlung.ENDE_SICHER). Liest nichts vom Gerät.
      EN: 0.9.3.1: has the run surely ended although "active"? The ALC 7000 reports neither step nor cycle, only
      program and battery state; "full"/"empty" also comes between the steps of test, refresh and cycle. So only for
      programs whose single or last step reports it: charge and discharge/charge with "full", discharge with
      "empty" (empfehlung.ENDE_SICHER). Reads nothing from the device."""
      from .empfehlung import ende_nach_programm
      return ende_nach_programm(progr, akstatus)

   def write_AKTyp(self, kanal, typ, chemie=""):
      # Das ALC 7000 kennt nur NiCd/NiMH (0) und Blei (1) / the ALC 7000 only knows NiCd/NiMH and lead
      return super().write_AKTyp(kanal, AKKU_TYP_BLEI if typ == AKKU_TYP_BLEI else AKKU_TYP_NICD_NIMH)

   def korrektur_text(self, k):
      return ""

   def start_pruefen(self, kanal):
      """Die Plausibilitätsprüfung aus pyalc7t (cls_kanal.do_start), unverändert im Verhalten.
      The plausibility check from pyalc7t (cls_kanal.do_start), behaviour unchanged."""
      meldungen = ""
      if kanal.ILad > kanal.CNenn * 2:
         meldungen += _T.t("vm093j.fe_081", "de") + "\n"
      # Mac-App 0.8.8: höchstens lade_c_max (ALC 7000: 1 C, Testbericht FMT 4/2002) aus der Treiberdatei
      # 0.8.8: at most lade_c_max (ALC 7000: 1 C) from the driver file
      elif self.b and kanal.CNenn:
         c0 = self.b.typ_nach_app(kanal.AKTyp)
         t0 = self.b.typ_nach_code(c0) if c0 is not None else None
         lc = (t0 or {}).get("lade_c_max")
         if lc and kanal.ILad > kanal.CNenn * float(lc) + 0.0005:
            meldungen += _T.t("vm093j.fe_082", "de") % ("%g" % float(lc)).replace(".", ",") + "\n"
      if kanal.AKTyp not in (AKKU_TYP_NICD_NIMH, AKKU_TYP_BLEI, AKKU_TYP_NICD, AKKU_TYP_NIMH):
         meldungen += _T.t("vm093j.fe_029", "de") + "\n"
      MaxZellenspannung = dict_akku_uzelle_max.get(kanal.AKTyp, 1.6)
      if kanal.UMess > MaxZellenspannung * kanal.AnzZellen:
         meldungen += _T.t("vm093j.fe_011", "de") + "\n"
      nr = kanal.kanalnummer
      # Mac-App 3.6: zusätzliche, belegte Grenzen aus der Treiberdatei (Zellen Kanal 3/4, Stromstufen Kanal 1/2,
      # Mindeststrom, Kapazität; Doku/Protokolle_PMess4Win_ALMWIN.md Abschnitt 3) – nur Verschärfungen.
      # additional documented limits from the driver file (only stricter than before).
      kd = self.b.daten.get("kanaele", {}) if self.b else {}
      code = self.b.typ_nach_app(kanal.AKTyp) if self.b else None
      t = self.b.typ_nach_code(code) if code is not None else None
      zm = (t or {}).get("zellen_max")
      if isinstance(zm, list) and zm:
         zm = zm[min(nr, len(zm)) - 1]
      if zm and kanal.AnzZellen and kanal.AnzZellen > int(zm):
         meldungen += _T.t("vm093j.fe_049", "de") % (int(zm), t["name"], nr) + "\n"
      smin = kd.get("strom_min")
      if smin:
         s_min = smin[min(nr, len(smin)) - 1]
         for wert, art in ((kanal.ILad, _T.t("c_treiber.ladestrom", "de")), (kanal.IEntl, _T.t("c_treiber.entladestrom", "de"))):
            if wert and wert < s_min - 1e-6:
               meldungen += _T.t("vm093j.fe_002", "de") % (art, ("%g" % s_min).replace(".", ",")) + "\n"
      kap = kd.get("kapazitaet")
      if kap and kanal.CNenn:
         lo, hi = kap[min(nr, len(kap)) - 1]
         if not lo - 1e-9 <= kanal.CNenn <= hi + 1e-9:
            meldungen += _T.t("vm093j.fe_089", "de") % ("%g" % lo, "%g" % hi) + "\n"
      if nr in (KANAL1, KANAL2):
         if kanal.UNenn > 0:
            IMax = (28.8 / kanal.UNenn) + 0.0004
            if IMax > 3.5:
               IMax = 3.5
            g = self.b.grenzen.get(nr) if self.b else None
            if g and g.get("i_stufen"):
               IMax = min(IMax, treiberdatei.kanal_hoechststrom(g, kanal.UNenn, True) + 0.0004)
            if kanal.ILad > IMax:
               kanal.ILad = IMax
               meldungen += _T.t("vm093j.fe_079", "de") % _T.Zahl(IMax, 2).text("de") + "\n"
            if kanal.IEntl > IMax:
               kanal.IEntl = IMax
               meldungen += _T.t("vm093j.fe_040", "de") % _T.Zahl(IMax, 2).text("de") + "\n"
      if nr in (KANAL3, KANAL4):
         andere = kanal.alc7t.kanaele[KANAL4 if nr == KANAL3 else KANAL3]
         if kanal.ILad + andere.ILad > 1.004:
            meldungen += _T.t("vm093j.fe_080", "de") + "\n"
         if kanal.IEntl + andere.IEntl > 1.004:
            meldungen += _T.t("vm093j.fe_041", "de") + "\n"
      return meldungen


# ---------------------------------------------------------------------------- Verzeichnis / registry
# Mac-App 3.1: Die Modelle kommen aus den Treiberdateien (treiberdatei.py); die Protokollfamilie
# bestimmt die Treiberklasse. / models come from the driver files; the protocol family selects the class.
def klasse_fuer(protokoll):
   if protokoll == "alc7000":
      return Alc7000Treiber
   if protokoll == "elv-alm":
      from . import treiber_alm          # Mac-App 3.7: ELV ALM 7004/7006/7010/9010
      return treiber_alm.AlmTreiber
   if protokoll == "skyrc-mc3000":
      from . import treiber_skyrc        # Mac-App 0.5.0: SkyRC MC3000 (USB-HID / Bluetooth LE)
      return treiber_skyrc.Mc3000Treiber
   from . import treiber_alc8xxx as A8
   return A8.Alc8xxxTreiber


for _n in [n for n in dir(Alc7000Treiber) if n.startswith("write_")]:
   setattr(Alc7000Treiber, _n, _schreibsperre(getattr(Alc7000Treiber, _n)))
del _n


def info_aus(b):
   """TreiberInfo aus einer Treiberdatei bauen (Hinweis auf eigene/ungeprüfte Herkunft angehängt).
   EN: builds a TreiberInfo from a driver file (a note on own/unverified origin is appended)."""
   return TreiberInfo(b.schluessel, b.name, klasse_fuer(b.protokoll), b.kanaele, b.getestet, b.quelle,
                      b.app_programme(), b.app_typen(), b.schnittstelle_text(),
                      b.hinweis + (_T.KText("c_treiber.eigene_datei", datei=b.datei) if b.eigen else "") +
                      (_T.KText("c_treiber.ungeprueft") if getattr(b, "ungeprueft", False) else ""), beschreibung=b)


MODELLE = None


def modelle(neu_laden=False):
   """Alle bekannten Gerätemodelle (Reihenfolge = Auswahlliste). / All known device models."""
   global MODELLE
   if MODELLE is None or neu_laden:
      from . import treiberdatei
      # Mac-App 3.7: reine Vorlagen (nur_vorlage, z. B. alm-basis) erscheinen nicht in der Geräteauswahl
      # templates only (nur_vorlage, e.g. alm-basis) do not appear in the device selection
      MODELLE = [info_aus(b) for b in treiberdatei.alle(neu_laden)[0] if not b.nur_vorlage]
   return MODELLE


def ladefehler():
   """Fehler beim Laden der Treiberdateien (für die Einstellungen). / errors loading driver files."""
   from . import treiberdatei
   return treiberdatei.alle()[1]


def modell(schluessel):
   """Modell zum Schlüssel; unbekannt → das erste Modell der Liste. / the model for a key; unknown → the first one."""
   for m in modelle():
      if m.schluessel == schluessel:
         return m
   # Mac-App 0.9.2 (geprüft): Rückfall bleibt – geraet.py braucht immer ein Modell, sonst startet das Programmfenster
   # nicht (z. B. Treiberdatei gelöscht); der Dienst prüft unbekannte Schlüssel schon vorher (dienst.py). Neu: Warnung,
   # damit der stille Wechsel auf ein anderes Modell auffällt.
   # Mac app 0.9.2 (checked): the fallback stays – geraet.py always needs a model, else the window would not start
   # (e.g. driver file deleted); the service checks unknown keys beforehand. New: a warning so the switch is noticed.
   import sys
   print(_T.t("c_treiber.modell_unbekannt", modell=schluessel, ersatz=modelle()[0].schluessel), file=sys.stderr)
   return modelle()[0]


def oeffnen(schluessel, port):
   """Treiberobjekt für ein Modell erzeugen (noch nicht geöffnet). / Create driver object (not opened yet)."""
   m = modell(schluessel)
   return m.klasse(port, m.schluessel, beschreibung=m.beschreibung)
