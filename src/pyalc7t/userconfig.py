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
# Low level Klasse für Programmkonfiguration --------------------------------
#
# Changelog
# 28.02.2017 jsi
# - von pyILPER übernommen
# 22.04.2017 jsi
# - Fehlermeldungen eingedeutscht
#
# Mac-App: liest und schreibt die JSON-Konfigurationsdatei des Programms im üblichen Ordner des Betriebssystems.
# Mac app: reads and writes the program's JSON configuration file in the usual folder of the operating system.

import json
import os
import platform

# Fehler beim Lesen/Schreiben der Konfiguration (Meldung + Zusatztext).
# Error while reading/writing the configuration (message + additional text).
class ConfigError(Exception):
   def __init__(self,msg,add_msg= None):
      self.msg= msg
      self.add_msg = add_msg


# Konfigurationsdatei eines Programms (Name aus Dateiname, Instanz und Version ohne Punkte).
# Configuration file of a program (name from file name, instance and version without dots).
class cls_userconfig:

   # Bestimmt Dateiname und Ordner je nach Betriebssystem. / Determines file name and folder per operating system.
   def __init__(self,progname,filename,version,instance):
#
#  determine config file name
#
      self.__configfilename__=filename+instance
      for i in range(0,len(version)):
         if version[i]!=".":
            self.__configfilename__+= version[i]
#
#  determine path (os dependend)
#
      self.__userhome__=os.path.expanduser("~")

      if platform.system()=="Linux":
#
#        LINUX
#        
         self.__configpath__=os.path.join(self.__userhome__,".config",progname)
      elif platform.system()=="Windows":
#
#        Windows
#
         self.__configpath__=os.path.join(os.environ['APPDATA'],progname)
      elif platform.system()=="Darwin":
#
#        Mac OS X
#
         self.__configpath__=os.path.join(self.__userhome__,"Library","Application Support",progname)
#
      else:
#
#        Fallback
#
         self.__configpath__=os.path.join(self.__userhome__,progname)

      self.__configfile__=os.path.join(self.__configpath__,self.__configfilename__)

#
#  read configuration, if no configuration exists write default configuration
#  Liest die Konfiguration; fehlt sie, wird die Vorgabe geschrieben und zurückgegeben.
   def read(self,default):
      from . import texte as T     # Mac-App 0.9.3.1: hier, sonst Kreisimport (texte → alcconfig → userconfig)
      f=None
      if not os.path.isfile(self.__configfile__):
         if not os.path.exists(self.__configpath__):
            try:
               os.makedirs(self.__configpath__)
            except OSError as e:
               raise ConfigError(T.KText("vm093j.fe_202"), e.strerror)
         try:
            self.write(default)
         except OSError as e:
            raise ConfigError(T.KText("vm093j.fe_203"), e.strerror)
         return default
      try:
         f=None
         f= open(self.__configfile__,"r")
         config= json.load(f)
      except json.JSONDecodeError as e:
         raise ConfigError(T.KText("vm093j.fe_204"))
      except OSError as e:
         raise ConfigError(T.KText("vm093j.fe_205"), e.strerror)
      finally:
         if f is not None:
            f.close()

      return config
#
#  Store configuration, create file if it does not exist
#  Speichert die Konfiguration als JSON; die Datei wird bei Bedarf angelegt.
#  Mac-App 0.9.3.1: atomar – erst in <datei>.tmp schreiben (mit fsync), dann os.replace. Ein Absturz oder Stromausfall
#  (Pi!) mitten im Schreiben hinterläßt so keine halbe Datei mehr. JSON-Fehler beim Schreiben sind TypeError/ValueError
#  (JSONDecodeError gibt es nur beim Lesen); dann bleibt die alte Datei unverändert.
#  0.9.3.1: atomic – write <file>.tmp first (with fsync), then os.replace. A crash or power cut (Pi!) while writing
#  no longer leaves half a file. JSON errors when writing are TypeError/ValueError; the old file stays unchanged.
   def write(self,config):
      from .texte import KText
      tmp= self.__configfile__+".tmp"
      try:
         text= json.dumps(config,sort_keys=True,indent=3)
      except (TypeError, ValueError) as e:
         raise ConfigError(KText("aufr0931.konfig_json"), str(e))
      try:
         with open(tmp,"w") as f:
            f.write(text)
            f.flush()
            try:
               os.fsync(f.fileno())
            except OSError:
               pass
         os.replace(tmp,self.__configfile__)
      except OSError as e:
         try:
            os.remove(tmp)
         except OSError:
            pass
         raise ConfigError(KText("aufr0931.konfig_schreiben"), e.strerror)

