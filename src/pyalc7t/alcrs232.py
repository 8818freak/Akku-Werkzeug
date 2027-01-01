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
# Klasse für die Kommunikation mit ALC 7000 ---------------------------------
#
# Changelog
# 06.02.17 - jsi:
# - erste Version
#
# DE: Serielle Grundschicht für ALC 7000 und Verwandte: Rahmen 0x02 … 0x03, Escape 0x05 (+0x10) für 0x02/0x03/0x05,
#     9600 Bd, gerade Parität. Die Mac-App ergänzt Mitschnitt (Rohdaten-Log, Datenmonitor) und Zeitmessung.
# EN: serial base layer for the ALC 7000 and relatives: frame 0x02 … 0x03, escape 0x05 (+0x10) for 0x02/0x03/0x05,
#     9600 baud, even parity. The Mac app adds capture (raw log, data monitor) and timing.

import logging as _logging
from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import serial
import time

MAX_TIMEOUT_RETRY=6
TIMEOUT=2

# DE: Mac-App 0.9.3 (elfter Windows-Test): Lebenszeichen der Schnittstelle je Faden – jeder zurückgekehrte Lese-
#     oder Schreibaufruf (auch ein Timeout) setzt die Zeit. Hängt ein Aufruf (angehaltenes Gegenüber, Treiber), bleibt
#     sie stehen; die Wache in geraet.py meldet dann den Verbindungsverlust. Schreiben hat zusätzlich eine Frist
#     (write_timeout), damit es nie endlos blockiert.
# EN: 0.9.3 (eleventh Windows test): sign of life of the port per thread – every returned read or write call (even a
#     timeout) sets the time. If a call hangs (stopped peer, driver) it stands still; the watchdog in geraet.py then
#     reports the lost connection. Writing also has a deadline (write_timeout) so it never blocks endlessly.
WRITE_TIMEOUT=2
LEBEN= {}


def _leben():
   """Lebenszeichen des aufrufenden Fadens setzen. / set the sign of life of the calling thread."""
   LEBEN[_threading_ident()]= time.monotonic()


def lebenszeichen(ident):
   """Zeitpunkt (monotonic) des letzten zurückgekehrten Schnittstellenaufrufs im Faden ident, sonst 0.
   time (monotonic) of the last returned port call in thread ident, else 0."""
   return LEBEN.get(ident, 0.0)


def io_beobachten(ser):
   """read/write eines pyserial-Objekts so umhüllen, daß jeder zurückgekehrte Aufruf das Lebenszeichen setzt
   (für Treiber ohne _Mitschnitt: ALC 8xxx, ALM). Liefert das Objekt.
   wraps read/write of a pyserial object so every returned call sets the sign of life (for drivers without
   _Mitschnitt: ALC 8xxx, ALM). Returns the object."""
   les, schr= ser.read, ser.write
   def read(*a, **k):
      """Liest wie das Original und setzt danach immer das Lebenszeichen.
      reads like the original and always sets the sign of life afterwards."""
      try:
         return les(*a, **k)
      finally:
         _leben()
   def write(*a, **k):
      """Schreibt wie das Original und setzt danach immer das Lebenszeichen.
      writes like the original and always sets the sign of life afterwards."""
      try:
         return schr(*a, **k)
      finally:
         _leben()
   ser.read, ser.write= read, write
   return ser


def _threading_ident():
   """Kennung des laufenden Fadens. / id of the running thread."""
   import threading
   return threading.get_ident()

class Rs232Error(Exception):
   """Fehler der seriellen Verbindung (Text in value). / error of the serial connection (text in value)."""
   def __init__(self,value):
      self.value=value
   def __str__(self):
      return repr(self.value)
#
# RS232 Klasse -----------------------------------------------------------------
#
class _Mitschnitt(object):
   """Mac-App: zeichnet gesendete und empfangene Bytes je Befehl auf; alles andere geht an die echte Schnittstelle.
   Mac app: records sent and received bytes per command; everything else is passed to the real port."""
   def __init__(self, ser):
      self.ser= ser
      self.tx= bytearray(); self.rx= bytearray()
   def write(self, b):
      """Schreibt b und merkt es im Mitschnitt; setzt danach das Lebenszeichen (Mac-App 0.9.3).
      writes b and keeps it in the capture; sets the sign of life afterwards (0.9.3)."""
      self.tx+= bytes(b)
      try:
         return self.ser.write(b)
      finally:
         _leben()
   def read(self, n=1):
      """Liest n Bytes und merkt sie im Mitschnitt. / reads n bytes and keeps them in the capture."""
      try:
         r= self.ser.read(n)
      finally:
         _leben()
      self.rx+= r
      return r
   def __getattr__(self, name):
      return getattr(self.ser, name)

ROHLOG= None
# Mac-App 0.4.0: Rohdaten gepuffert schreiben (höchstens alle 2 s bzw. je 200 Zeilen) statt je Zeile Datei öffnen –
# bei vielen Geräten spürbar. / raw log buffered (at most every 2 s or per 200 lines) instead of opening per line.
_ROH_PUFFER= []
_ROH_ZEIT= [0.0]
import threading as _threading
_ROH_LOCK= _threading.Lock()
# Mac-App 0.8.0: Mithörer für den Datenmonitor – fn(zeile), nur lesend / listeners for the data monitor (read only)
MITHOERER = []


def _rohlog(zeile):
   """Gibt die Zeile an die Mithörer und puffert sie fürs Rohdaten-Log. / passes the line to the listeners and buffers it for the raw log."""
   import time as _t
   for _f in list(MITHOERER):
      try:
         _f(zeile)
      except Exception:
         pass
   _ROH_PUFFER.append(zeile)
   if len(_ROH_PUFFER) >= 200 or _t.monotonic() - _ROH_ZEIT[0] >= 2.0:
      rohlog_schreiben()

def rohlog_schreiben():
   """Schreibt den Puffer ins Rohdaten-Log (ab 3 MB wird die Datei zu „.alt“); Fehler werden verschluckt.
   writes the buffer to the raw log (from 3 MB the file becomes ".alt"); errors are swallowed."""
   import os, time as _t
   global ROHLOG
   with _ROH_LOCK:
      _ROH_ZEIT[0]= _t.monotonic()
      if not _ROH_PUFFER:
         return
      zeilen= _ROH_PUFFER[:]
      del _ROH_PUFFER[:len(zeilen)]
      if ROHLOG is None:
         from . import plattform   # Mac-App: Mac ~/Library/Logs, sonst Log-Ordner je System / Mac ~/Library/Logs, else per-OS log folder
         ROHLOG= os.path.join(plattform.log_ordner(), "ALC7000-rohdaten.log")
      try:
         if os.path.exists(ROHLOG) and os.path.getsize(ROHLOG) > 3000000:
            os.replace(ROHLOG, ROHLOG + ".alt")
         with open(ROHLOG, "a") as f:
            f.write("\n".join(zeilen) + "\n")
      except Exception:
         pass

import atexit as _atexit
_atexit.register(rohlog_schreiben)

class cls_rs232(object):
   """Verbindung zum Ladegerät über eine serielle Schnittstelle (ALC-7000-Protokoll).
   connection to the charger over a serial port (ALC 7000 protocol)."""

   def __init__(self,device,parent=None):
      self.__device__= device
      self.__isOpen__= False

   def isOpen(self):
      return self.__isOpen__
#
# Kommunikation aufbauen
#
   def open(self):
      """Öffnet die Schnittstelle (9600 Bd, gerade Parität, ohne Handshake); 0,5 s Pause, bis das Gerät bereit ist.
      opens the port (9600 baud, even parity, no handshake); 0.5 s pause until the device is ready."""
      try:
         self.__ser__= _Mitschnitt(serial.Serial(port=self.__device__,baudrate=9600,parity=serial.PARITY_EVEN,timeout=TIMEOUT,write_timeout=WRITE_TIMEOUT,rtscts=False,dsrdtr=False))
         self.__isOpen__= True
         time.sleep(0.5)
      except Exception as e:
          # Mac-App 0.9.2: Port vor dem Leeren merken, damit die Meldung ihn nennt (bisher stand dort nichts)
          # Mac app 0.9.2: keep the port before clearing it so the message names it (so far it was empty)
          port= self.__device__
          self.__device__=""
          raise Rs232Error(_T.t("vm093j.fe_208", "de") % port) from e
#
#  Kommunikation abbauen
#
   def close(self):
      """Schließt die Schnittstelle. / closes the port."""
      try:
         self.__ser__.close()
         self.__isOpen__=False
      except Exception as e:
         raise Rs232Error(_T.t("vm093j.fe_070", "de")) from e
      self.__device__=""
#
#  Kommunikation für das Lesen von Strings (Kommando 'V' und 'v')
#
   def __com_string__(self,befehl):
      """Sendet 0x02 Befehl 0x03 und liest Text bis 0x03 (höchstens 20 Zeichen, Steuerzeichen werden übergangen).
      sends 0x02 command 0x03 and reads text up to 0x03 (at most 20 characters, control characters are skipped)."""
      b=bytearray(3)
      b[0]=0x02
      b[1]=ord(befehl)
      b[2]=0x03

      try:
         self.__ser__.write(b)
      except Exception as e:
         raise Rs232Error(_T.t("vm093j.fe_068", "de")) from e
      identifier=""
      count=0
      timeout_retry=0
      while True :
         try:
            c=self.__ser__.read(1)
         except Exception as e:
            raise Rs232Error(_T.t("vm093j.fe_069", "de")) from e
         if c == b'' :
            timeout_retry= timeout_retry+1
            if timeout_retry > MAX_TIMEOUT_RETRY:
               raise Rs232Error(_T.t("vm093j.fe_100", "de"))
            continue
         timeout_retry=0
         if c == b'\x03' :
            break
         if(ord(c) < 32) :
            continue
         identifier+=chr(ord(c))
         count=count+1
         if count > 20:
            raise Rs232Error(_T.t("vm093j.fe_075", "de"))
      return identifier 

#
#  Encode Befehl mit den Escape Sequencen für 0x02, 0x03 und 0x05
#

   def __encode__ (self,b):
      """Ein Byte, bei 0x02/0x03/0x05 als 0x05 + (Byte+0x10) maskiert. / one byte, escaped as 0x05 + (byte+0x10) for 0x02/0x03/0x05."""
      r=bytearray()
      if b == 2 or b == 3 or b == 5 :
         r.append(0x05)
         r.append(b+0x10)
      else:
         r.append(b)
      return r
#
#  Kommunikation mit ALC 7000 für alle anderen Befehle
#
   def __com_data__ (self,befehl, kanal, param, param_len,ack):
      """Hülle um __com_data_innen__: Mitschnitt ins Rohdaten-Log, Befehle über 0,3 s ins Seriell-Log.
      wrapper around __com_data_innen__: capture into the raw log, commands over 0.3 s into the serial log."""
      # Mac-App: Antwortzeiten messen, langsame Befehle protokollieren
      # Mac app: measure response times, log slow commands
      t0=time.monotonic()
      ergebnis="FEHLER"
      try:
         self.__ser__.tx= bytearray(); self.__ser__.rx= bytearray()
      except Exception:
         pass
      try:
         ergebnis= self.__com_data_innen__(befehl, kanal, param, param_len,ack)
         return ergebnis
      finally:
         dauer=time.monotonic()-t0
         try:
            _rohlog("%s K%d %s par=%s -> %s  [tx %s | rx %s] %.2fs" % (time.strftime("%H:%M:%S"), kanal, befehl, param,
                    ergebnis, self.__ser__.tx.hex(" "), self.__ser__.rx.hex(" "), dauer))
         except Exception:
            _plog.debug("cls_rs232.__com_data__: Rohprotokoll (heißer Pfad)", exc_info=True)
         if dauer > 0.3:
            try:
               import os
               from . import plattform   # Mac-App: Log-Ordner je System / per-OS log folder
               with open(os.path.join(plattform.log_ordner(), "ALC7000-seriell.log"),"a") as f:
                  f.write(_T.kennung("%s Befehl %s Kanal %d: %.2f s\n") % (time.strftime("%Y-%m-%d %H:%M:%S"), befehl, kanal, dauer))
            except Exception:
               pass

   def __com_data_innen__ (self,befehl, kanal, param, param_len,ack):
      """Rahmen 0x02 Befehl Kanal(0-basiert) P1 P2 0x03 senden; mit ack nur auf 0x06 warten (bis 3 Wiederholungen),
      sonst Antwort 0x02 … 0x03 lesen: 1 Byte, 2 Byte oder 3×2 Byte (Meßwerte).
      sends frame 0x02 command channel(0-based) P1 P2 0x03; with ack only waits for 0x06 (up to 3 resends),
      otherwise reads the reply 0x02 … 0x03: 1 byte, 2 bytes or 3×2 bytes (measurements)."""
#
#  Befehl und ggf zusätzlichen 1-Byte oder 2-Byte Parameter hinzufügen
#  add command and an optional 1-byte or 2-byte parameter
#
      try:
         self.__ser__.flushInput()
      except Exception as e:
         raise Rs232Error(_T.t("vm093j.fe_044", "de")) from e
      kanal=kanal-1
      b=bytearray()
      s=bytearray()
      b.append(0x02)
      b.append(ord(befehl))
      b=b+self.__encode__(kanal)
      if param_len == 0 :
         b.append(0x00)
         b.append(0x00)
      if param_len == 1:
         b=b+self.__encode__(param)
         b.append(0x00)
      if param_len == 2:
         hibyte= param >> 8
         lobyte= param % 256
         b=b+self.__encode__(hibyte)
         b=b+self.__encode__(lobyte)
      b.append(0x03)
      try:
         self.__ser__.write(b)
      except Exception as e:
         raise Rs232Error(_T.t("vm093j.fe_068", "de")) from e

#
#     Kein Rückgabewert, nur ack
#
      if ack:
         retry=0
         timeout_retry=0
         while True:
            try:
               c=self.__ser__.read(1)
            except Exception as e:
               raise Rs232Error(_T.t("vm093j.fe_069", "de")) from e
            if c == b'' :
               timeout_retry=timeout_retry+1
               if timeout_retry > MAX_TIMEOUT_RETRY:
                  raise Rs232Error(_T.t("vm093j.fe_100", "de"))
               continue
            timeout_retry=0
            if c == b'\x02' :
               continue
            if c == b'\x03' :
               continue
            if c == b'\x06' :
               return 
            try:
               self.__ser__.write(b)
            except Exception as e:
               # Mac-App 0.9.3.1: Schreibfehler als „schreiben“ melden (stand hier als „lesen“) / report as a write error
               raise Rs232Error(_T.t("vm093j.fe_068", "de")) from e
            retry=retry+1
            if retry > 3 :
               raise Rs232Error(_T.t("vm093j.fe_026", "de"))
         return
#
#     Rückgabewert, auf Anfangskennung warten
#

      retry=0
      timeout_retry=0
      while True:
         try:
            c=self.__ser__.read(1)
         except Exception as e:
               raise Rs232Error(_T.t("vm093j.fe_069", "de")) from e
         if c == b'':
            timeout_retry=timeout_retry+1
            if timeout_retry > MAX_TIMEOUT_RETRY:
               raise Rs232Error(_T.t("vm093j.fe_100", "de"))
            continue
         timeout_retry=0

         if c == b'\x02' :
            break
         retry=retry+1
         if retry > MAX_TIMEOUT_RETRY :
            raise Rs232Error(_T.t("vm093j.fe_026", "de"))
#
#     Werte bis Endekennung lesen
#
      count=0
      timeout_retry=0
      escape= False
      while True:
         try:
            c=self.__ser__.read(1)
         except Exception as e:
            raise Rs232Error(_T.t("vm093j.fe_069", "de")) from e
         if c == b'':
            timeout_retry=timeout_retry+1
            if timeout_retry > MAX_TIMEOUT_RETRY:
               raise Rs232Error(_T.t("vm093j.fe_100", "de"))
            continue
         timeout_retry=0
         if escape:
            c= chr(ord(c)-0x10)
            escape = False
         if c == b'\x03' :
            break
         if c == b'\x05':
            escape= True
            continue
         s.append(ord(c)) 
         count=count+1
         if count > 6:
            raise Rs232Error(_T.t("vm093j.fe_026", "de"))
#
#     Rückgabewerte erzeugen, 1 Byte, 2 Byte und 3* 2 Byte
#
#     Mac-App 0.9.2 (geprüft, bewußt unverändert): 0 oder 3–5 Nutzbytes liefern wie im Original None – so läuft es
#     seit Jahren am echten ALC 7000 (solche Antworten kommen dort nicht vor), das Protokollverhalten bleibt.
#     Mac app 0.9.2 (checked, deliberately unchanged): 0 or 3–5 payload bytes return None as in the original – that
#     is how it has run on the real ALC 7000 for years (such replies do not occur there); protocol behaviour stays.
      if count == 1:
         return(int(s[0]))
      elif count == 2:
         return(int(s[0])*256+ int(s[1]))
      elif count == 6:
         r=[]
         r.append(int(s[0])*256+ int(s[1]))
         r.append(int(s[2])*256+ int(s[3]))
         r.append(int(s[4])*256+ int(s[5]))
         return r
#
# high level funktionen
#
   def read_ident(self):
      return(self.__com_string__('v'))

   def read_version(self):
      return(self.__com_string__('V'))

   def read_Progr(self,kanal):
      return(self.__com_data__('f',kanal,0,0,0))

   def read_AnzZellen(self,kanal):
      return(self.__com_data__('u',kanal,0,0,0))

   def read_ILad(self,kanal):
      return(self.__com_data__('i',kanal,0,0,0)/1000)

   def read_IEntl(self,kanal):
      return(self.__com_data__('e',kanal,0,0,0)/1000)

   def read_CNenn(self,kanal):
      return(self.__com_data__('k',kanal,0,0,0)/100)

   def read_AKTyp(self,kanal):
      return(self.__com_data__('t',kanal,0,0,0))
      
   def read_Mess(self,kanal):
      return(self.__com_data__('w',kanal,0,0,0))
      
   def read_KanStatus(self,kanal):
      return(self.__com_data__('a',kanal,0,0,0))
      
   def read_AkStatus(self,kanal):
      return(self.__com_data__('s',kanal,0,0,0))
      
   def read_IRichtg(self,kanal):
      return(self.__com_data__('h',kanal,0,0,0))
      
   def write_Progr(self,kanal,programm):
      self.__com_data__('F',kanal,programm,1,1)

   def write_AnzZellen(self,kanal,AnzZellen):
      self.__com_data__('U',kanal,AnzZellen,1,1)

   def write_AKTyp(self,kanal,AkTyp):
      self.__com_data__('T',kanal,AkTyp,1,1)

   def write_KanAktivieren(self,kanal,aktion):
      self.__com_data__('A',kanal,aktion,1,1)

   def write_ILad(self,kanal,ILad):
      self.__com_data__('I',kanal,int(round(ILad*1000)),2,1)

   def write_IEntl(self,kanal,IEntl):
      self.__com_data__('E',kanal,int(round(IEntl*1000)),2,1)

   def write_CNenn(self,kanal,CNenn):
      self.__com_data__('K',kanal,int(round(CNenn*100)),2,1)

