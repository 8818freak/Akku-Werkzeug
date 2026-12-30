#!/usr/bin/python3
# -*- coding: utf-8 -*-
# pyalc7t 1.0.0
#
# Steuerprogramm und Datenlogger für das Ladegerät ALC 7000 von ELV-Elektronik
# Das Kommunikationsprotokoll und die Messwertverarbeitung wurden aus dem
# Programm alc7t.bas von Frank Steinberg (www.FrankSteinberg.de) entnommen.
# (c) Frank Steinberg 2006
# (c) Joachim Siebold (Python version) 2017
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU General Public License
# as published by the Free Software Foundation; either version 2
# of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA  02111-1307, USA.
#
# Konstanten und Hilfsfunktionen --------------------------------------------
#
# Changelog
# 05.02.17 jsi
# - erste Version
# 06.10.2018 jsi
# - Version 1.0.1
# 30.11.2018 jsi
# - PYTHON_REQUIRED_MAJOR, PYTHON_REQUIRED_MINOR eingefügt
# 24.02.2019 jsi
# - Version 1.0.2
# - Grenzwerte für max. Lade-/Entladestrom
# 24.02.2021 jsi
# - Version 1.0.3
# - Ladestrombegrenzung in den ersten 120 Sekunden des Ladevorgangs entfernt
# 30.11.2022 jsi
# - Qt Bindings ermitteln
# - Version 1.1.0
# 05.02.2024 jsi
# - Version 1.1.1
#
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import platform
import sys
import os

from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
#
#  Plattform bestimmen
#
def isLINUX():
   return platform.system()=="Linux"
def isWINDOWS():
   return platform.system()=="Windows"
def isMACOS():
   return platform.system()=="Darwin"
#
# encode/decode version number 
#
def decode_version(version_number):
   # DE: Versionszahl MNNSS (z. B. 10203) → Text „1.2.3“; setzt eine einstellige Hauptnummer voraus.
   # EN: version number MNNSS (e.g. 10203) → text "1.2.3"; assumes a single-digit major number.
   version=str(version_number)
   major=int(version[0])
   minor=int(version[1:3])
   subversion=int(version[3:5])
   return "{:d}.{:d}.{:d}".format(major,minor,subversion)

def encode_version(version_string):
   # DE: Text „1.2.3“ → Zahl 10203 (Nicht-Ziffern wie „b“ werden ignoriert); Gegenstück zu decode_version.
   # EN: text "1.2.3" → number 10203 (non-digits like "b" are ignored); the counterpart of decode_version.
   v=version_string.split(".")
   major="".join(filter(lambda x: x.isdigit(),v[0]))
   minor="".join(filter(lambda x: x.isdigit(),v[1]))
   subversion="".join(filter(lambda x: x.isdigit(),v[2]))
   return int(major)*10000+ int(minor)*100 + int(subversion)


#
# Programmkonstanten ----------------------------------------------------------------
#
PRODUCION= True       # Production/Development Version
VERSION="1.1.1"       # pyalc7t version number
MAC_VERSION="0.9.3.1"
# Mac-App 3.0: Programmname (deutsch, auch in englischen Texten; beim ersten Vorkommen mit Übersetzung)
# program name (stays German in English texts; first occurrence with translation in brackets)
APP_NAME = "Mathias Akku-Werkzeug"
APP_NAME_EN = _T.t("c_alccore.app_name_en", "en")     # Mac-App: Version der Mac-Fassung
MAC_STAND=_T.KText("c_alccore.mac_stand")   # Mac-App 0.9.3.1: str-Wert deutsch / str value German


def version_tupel(v):
   """Mac-App 0.3.9: Versionsschema mit führender „0.“ (3.9 → 0.3.9, 4.0 → 0.4.0). Alte Angaben „3.x“ zählen wie
   „0.3.x“, damit kein Vergleich neuer/älter falsch ausfällt. Liefert ein Zahlentupel zum Vergleichen.
   version scheme with leading "0."; old "3.x" equals "0.3.x"; returns a comparable tuple."""
   import re
   teile = [int(x) for x in re.findall(r"\d+", str(v or ""))]
   if not teile:
      return (0,)
   if teile[0] != 0:
      teile = [0] + teile
   while len(teile) > 1 and teile[-1] == 0 and len(teile) > 3:
      teile.pop()
   return tuple(teile + [0] * (3 - len(teile)))


def version_vergleich(a, b):
   """-1, 0 oder 1 (a älter, gleich, neuer als b). / -1, 0 or 1."""
   ta, tb = version_tupel(a), version_tupel(b)
   n = max(len(ta), len(tb))
   ta, tb = ta + (0,) * (n - len(ta)), tb + (0,) * (n - len(tb))
   return (ta > tb) - (ta < tb)
CONFIG_VERSION="1"    # Version number of alc7t config file, must be string
#
# Python minimum version
#
PYTHON_REQUIRED_MAJOR=3
PYTHON_REQUIRED_MINOR=4

#
# bei Entwicklungsversionen "(Development)" an Versionsnummer und "d" an config file anfügen
#
if not PRODUCION:
   VERSION=VERSION+_T.kennung(" (Development)")
   CONFIG_VERSION= CONFIG_VERSION+"d"

# Programme
PROG_LADEN = 0
PROG_ENTLADEN = 1
PROG_ENTLADEN_LADEN = 2
PROG_TEST = 3
PROG_ZYKLISCH = 4
PROG_REFRESH = 5
PROG_UNKNOWN = 6
# Mac-App 3.0: weitere Programme der ALC-8xxx-Familie (Wartung, Formieren) – nur dort verfügbar
# Mac app 3.0: further programs of the ALC 8xxx family (maintain, forming) – only available there
PROG_WARTUNG = 7
PROG_FORMIEREN = 8
# Mac-App 0.5.0: Lagern (Storage, SkyRC MC3000, nur Li-Typen) / storage (SkyRC MC3000, Li types only)
PROG_LAGERN = 9
# Mac-App 0.9.3.1: gespeicherte Programmnamen (Kennung, Anzeige über die Übersetzung) / stored program names
dict_programme = { PROG_LADEN : _T.kennung('Laden'), PROG_ENTLADEN_LADEN : 'Entl./Laden',
                   PROG_ENTLADEN : _T.kennung('Entladen'), PROG_TEST : _T.kennung('Test'),
                   PROG_REFRESH : _T.kennung('Auffrischen'), PROG_ZYKLISCH : _T.kennung('Zyklisch'), PROG_UNKNOWN: '----',
                   PROG_WARTUNG: _T.kennung('Wartung'), PROG_FORMIEREN: _T.kennung('Formieren'),
                   PROG_LAGERN: _T.kennung('Lagern')}

# Kanäle
KANAL1 = 1
KANAL2 = 2
KANAL3 = 3
KANAL4 = 4

# Akkutypen
AKKU_TYP_NICD_NIMH = 0
AKKU_TYP_BLEI = 1
# Mac-App 3.0: Chemien der ALC-8xxx-Familie (das ALC 7000 kennt nur NiCd/NiMH und Blei)
# Mac app 3.0: chemistries of the ALC 8xxx family (the ALC 7000 only knows NiCd/NiMH and lead)
AKKU_TYP_NICD = 2
AKKU_TYP_NIMH = 3
AKKU_TYP_LIION = 4
AKKU_TYP_LIPO = 5
AKKU_TYP_LIFEPO4 = 6
# Mac-App 3.1: Akkutypen der Firmware 2.08 (ALC 8500-2) / battery types of firmware 2.08
AKKU_TYP_LI435 = 7     # Li-Ion/LiPo mit 4,35 V Ladeschluß (LiHV) / with 4.35 V end of charge
AKKU_TYP_NIZN = 8      # Nickel-Zink
AKKU_TYP_AGM = 9       # Blei-AGM / Blei-Calcium
# Mac-App 3.5: Typen für künftige Geräte – kein ALC-Gerät hat dafür ein Ladeverfahren
# types for future devices – no ALC device has a charge method for them
AKKU_TYP_LTO = 10      # Lithiumtitanat, Ladeschluß 2,70–2,80 V / lithium titanate, end of charge 2.70–2.80 V
AKKU_TYP_NAION = 11    # Natrium-Ionen: nur vorbereitet – Werte erst mit Herstellerblättern festlegen
                       # sodium-ion: prepared only – set values only with manufacturer data sheets
# Mac-App 0.5.0: SkyRC MC3000 – Eneloop (NiMH mit eigenen Vorgaben) und RAM (wiederaufladbares Alkali)
# SkyRC MC3000 – Eneloop (NiMH with own defaults) and RAM (rechargeable alkaline)
AKKU_TYP_ENELOOP = 12
AKKU_TYP_RAM = 13
# Mac-App 0.9.3.1: gespeicherte Kurznamen (Kennung) / stored short names (identifier)
dict_akku_typ = { AKKU_TYP_NICD_NIMH: 'NiCd/NiMH', AKKU_TYP_BLEI: _T.kennung('Blei'),
                  AKKU_TYP_NICD: 'NiCd', AKKU_TYP_NIMH: 'NiMH', AKKU_TYP_LIION: 'Li-Ion',
                  AKKU_TYP_LIPO: 'LiPo', AKKU_TYP_LIFEPO4: 'LiFePO4',
                  AKKU_TYP_LI435: _T.kennung('Li-4,35 V'), AKKU_TYP_NIZN: 'NiZn', AKKU_TYP_AGM: 'AGM/CA',
                  AKKU_TYP_LTO: 'LTO', AKKU_TYP_NAION: 'Na-Ion',
                  AKKU_TYP_ENELOOP: 'Eneloop', AKKU_TYP_RAM: 'RAM'}
dict_akku_spannung = { AKKU_TYP_NICD_NIMH : 1.2, AKKU_TYP_BLEI: 2, AKKU_TYP_NICD: 1.2, AKKU_TYP_NIMH: 1.2,
                       AKKU_TYP_LIION: 3.6, AKKU_TYP_LIPO: 3.7, AKKU_TYP_LIFEPO4: 3.2,
                       AKKU_TYP_LI435: 3.8, AKKU_TYP_NIZN: 1.6, AKKU_TYP_AGM: 2, AKKU_TYP_LTO: 2.3,
                       AKKU_TYP_ENELOOP: 1.2, AKKU_TYP_RAM: 1.5,
                       AKKU_TYP_NAION: 3.0 }      # Mac-App 0.8.8: Na-Ion (MC3000 ab FW 1.25) / sodium-ion
# höchste plausible Ruhespannung je Zelle vor dem Start / highest plausible rest voltage per cell before start
dict_akku_uzelle_max = { AKKU_TYP_NICD_NIMH: 1.6, AKKU_TYP_BLEI: 2.4, AKKU_TYP_NICD: 1.6, AKKU_TYP_NIMH: 1.6,
                         AKKU_TYP_LIION: 4.25, AKKU_TYP_LIPO: 4.3, AKKU_TYP_LIFEPO4: 3.7,
                         AKKU_TYP_LI435: 4.45, AKKU_TYP_NIZN: 1.95, AKKU_TYP_AGM: 2.5, AKKU_TYP_LTO: 2.9,
                         AKKU_TYP_ENELOOP: 1.6, AKKU_TYP_RAM: 1.75,
                         AKKU_TYP_NAION: 4.05 }
# Mac-App 0.8.8: Na-Ion mit den vorsichtigen Werten aus der MC3000-Firmware 1.25 (Ladeschluß 4,00 V)
# 0.8.8: sodium-ion with the cautious values from MC3000 firmware 1.25 (charge end 4.00 V)
# Mac-App 3.3: Klarnamen für Auswahllisten – 4,20-V-Zellen sind „Li-4.2“ (LiPo), nicht Li-4.1
# clear names for selection lists – 4.20 V cells are "Li-4.2" (LiPo), not Li-4.1
dict_akku_typ_lang = dict(dict_akku_typ)
# Mac-App 0.9.3.1: Katalogtexte (str-Wert deutsch, Anzeige übersetzt) / catalogue texts (str value German)
dict_akku_typ_lang.update({AKKU_TYP_LIION: _T.KText('c_alccore.typ_liion'),
                           AKKU_TYP_LIPO: _T.KText('c_alccore.typ_lipo'),
                           AKKU_TYP_LI435: _T.KText('c_alccore.typ_li435'),
                           AKKU_TYP_LTO: _T.KText('c_alccore.typ_lto'),
                           AKKU_TYP_NAION: _T.KText('c_alccore.typ_naion'),
                           AKKU_TYP_ENELOOP: _T.KText('c_alccore.typ_eneloop'),
                           AKKU_TYP_RAM: _T.KText('c_alccore.typ_ram')})
AKKU_TYPEN_NI = (AKKU_TYP_NICD_NIMH, AKKU_TYP_NICD, AKKU_TYP_NIMH, AKKU_TYP_ENELOOP)
AKKU_TYPEN_LI = (AKKU_TYP_LIION, AKKU_TYP_LIPO, AKKU_TYP_LIFEPO4, AKKU_TYP_LI435)
AKKU_TYPEN_BLEI = (AKKU_TYP_BLEI, AKKU_TYP_AGM)

# Kanalstatus
KSTAT_INAKTIV = 0
KSTAT_AKTIV = 1
KSTAT_UNKNOWN = 6
dict_kstat = { KSTAT_INAKTIV: 'inaktiv', KSTAT_AKTIV: 'aktiv', KSTAT_UNKNOWN: '-' }

# Akkustatus
AKSTAT_KEIN_AKKU = 0
AKSTAT_AKKU_ANG = 1
AKSTAT_AKKU_VOLL = 2
AKSTAT_AKKU_LEER = 3
# Mac-App 3.0: Notabschaltung (ALC 8xxx meldet sie als eigene Ladestufe) / emergency stop (ALC 8xxx stage)
AKSTAT_FEHLER = 4
# Mac-App 0.9.3.1: Katalogtexte, str-Wert deutsch (wird gespeichert und verglichen) / str value German (stored)
dict_akku_status = { AKSTAT_KEIN_AKKU: _T.KText('c_alccore.status_kein_akku'),
                     AKSTAT_AKKU_ANG: _T.KText('c_alccore.status_akku_ang'),
                     AKSTAT_AKKU_VOLL: _T.KText('c_alccore.status_akku_voll'),
                     AKSTAT_AKKU_LEER: _T.KText('c_alccore.status_akku_leer'),
                     AKSTAT_FEHLER: _T.KText('c_alccore.status_notabschaltung') }

# Stromrichtung
STRR_UNDEF = 0
STRR_LADEN = 1
STRR_ENTLADEN = 2
dict_strr= { STRR_UNDEF : '-', STRR_LADEN : 'laden', STRR_ENTLADEN : 'entladen' }

# Status Kanäle, Gerät
STAT_DISABLED = 0
STAT_ENABLED = 1
UMIN_INIT = 99.999

# Max Ladekapazität (120%)
CGRENZ=1.2
# Max Lade-/Entladestrom (120%)
IGRENZ=1.2
# Zeitdauer seit Beginn der Aufzeichnung, in dem die Lade-/Entladestromüberprüfung ausgesetzt wird (Sek)
TCHECKDELAY=120

# DE: Fehler eines Kanals (Meldung + Zusatztext), wird in der Kanallogik abgefangen und angezeigt.
# EN: error of a channel (message + additional text), caught and shown by the channel logic.
class KanalError(Exception):
   def __init__(self,msg,add_msg= None):
      self.msg= msg
      self.add_msg = add_msg


# DE: Mac-App 0.9.3.1 (zweiter Windows-Test): Fehler an der Meßdatei EINES Kanals – betrifft nur diesen Kanal, die
#     Abfrage der übrigen Kanäle läuft weiter (alcthread).
# EN: 0.9.3.1 (second Windows test): error with ONE channel's measurement file – affects only that channel, polling of
#     the other channels continues (alcthread).
class KanalDateiError(KanalError):
   pass

#
# QT Bindings bestimmen
#
QTBINDINGS="None"
HAS_WEBENGINE=False
HAS_WEBKIT=False
# already loaded
for _b in('PyQt5',):   # Mac-App: PySide6 ist evtl. schon vorgeladen, dann trotzdem unten QtGui importieren
   if _b+'.QtCore' in sys.modules:
      QTBINDINGS=_b
      break
else:
   # Mac-App 0.4.0: Dienst ohne Bildschirm ohne Qt (z. B. Raspberry Pi) – keine Schriften, keine Fenster
   # headless service without Qt (e.g. Raspberry Pi) – no fonts, no windows
   if os.environ.get("AKKUWERKZEUG_OHNE_QT") == "1":
      QTBINDINGS="None"
   else:
      try:
         import PySide6.QtCore
      except ImportError:
         if "PySide6" in sys.modules:
            del sys.modules["Pyside6"]
         try:
            import PyQt5.QtCore
         except ImportError:
            if "PyQt5" in sys.modules:
               del sys.modules["Pyside6"]
            raise ImportError(_T.kennung("No Qt bindings found"))
         else:
            QTBINDINGS="PyQt5"
            from PyQt5 import QtPrintSupport,QtGui
            QT_FORM_A4=QtPrintSupport.QPrinter.A4
            QT_FORM_LETTER=QtPrintSupport.QPrinter.Letter
            try:
               from PyQt5 import QtWebKitWidgets
               HAS_WEBKIT=True
            except Exception:
               pass
            try:
               from PyQt5 import QtWebEngineWidgets
               HAS_WEBENGINE=True
            except Exception:
               pass
            if HAS_WEBKIT and HAS_WEBENGINE:
              HAS_WEBENGINE=False
      else:
         QTBINDINGS="PySide6"
         from PySide6 import QtGui
         QT_FORM_A4=QtGui.QPageSize.A4
         QT_FORM_LETTER=QtGui.QPageSize.Letter
         try:
            from PySide6 import QtWebEngineWidgets
            HAS_WEBENGINE=True
         except Exception:
            pass

#
# Fonts, wird in cls_ui initialisiert
#
if QTBINDINGS != "None":
   FONT_NORMAL=QtGui.QFont()
   FONT_BOLD=QtGui.QFont()
   FONT_BOLD.setBold(True)
   FONT_BIG=QtGui.QFont()
   fontinfo= QtGui.QFontInfo(FONT_NORMAL)
   FONT_BIG.setBold(True)
