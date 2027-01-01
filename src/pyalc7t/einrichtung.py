# -*- coding: utf-8 -*-
# Mac-App 0.6.0: Einrichtung des Dienstes im Browser (Raspberry Pi, Server ohne Bildschirm)
# Mac app 0.6.0: browser setup of the headless service (Raspberry Pi, servers without screen)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Ablauf: 1. eigenes Paßwort (vorher geht nichts anderes; nur aus dem Heimnetz) → 2. Ladegeräte → 3. Drucker →
# 4. Netzwerk → 5. Schnittstellen (MQTT, AGFEO, Home Assistant, Rechte) → 6. fertig (Dienst lädt neu).
# Danach bleibt /einrichtung als Einstellungsseite: Sitzungen widerrufen, Paßwort ändern, Offline-Aktualisierung.
# Der Dienst geht dabei nie ins Internet. Gesucht wird nur lokal (Schnittstellen aufzählen, lpstat/lpinfo, nmcli).
# steps: password first (home network only) → chargers → printers → network → interfaces → done.
#
from . import texte as T
import datetime
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import tomllib

from . import konto as K

_plog = logging.getLogger(__name__)    # Mac-App 0.9.3.1: Programmprotokoll / program log
from .protokoll import Drossel as _Drossel
_BELEGT_DROSSEL = _Drossel(600)


def _ausfuehren_echt(befehl, eingabe=None):
   """Führt einen Befehl aus (höchstens 60 s) und liefert (Rückgabecode, Ausgabe); 127 = Programm fehlt.
   runs a command (at most 60 s) and returns (exit code, output); 127 = program missing."""
   try:
      r = subprocess.run(befehl, capture_output=True, text=True, timeout=60, input=eingabe)
      return r.returncode, (r.stdout or "") + (r.stderr or "")
   except FileNotFoundError:
      return 127, T.t("c_einrichtung.nicht_vorhanden", "de") % befehl[0]
   except Exception as e:
      return 1, str(e)


ausfuehren = _ausfuehren_echt      # für Tests ersetzbar / replaceable for tests
VERDECKT = "••••••"
NETZ_PROBEZEIT_S = 120
MAX_AKTUALISIERUNG = 300 * 1024 * 1024
# Mac-App 0.9.3: Einspielen wird vorgemerkt, solange Ladevorgänge laufen, und beginnt erst, wenn alle Kanäle so lange
# frei sind (kurze Ruhezeit, damit ein gerade umgesteckter Akku nicht mitten im Start getroffen wird).
# 0.9.3: installing is queued while charging processes run and only begins once all channels have been free this long
# (short quiet time so a battery that was just re-plugged is not hit in the middle of its start).
VORMERKUNG_RUHE_S = 60


def belegte_kanaele(bild):
   """Mac-App 0.9.3: laufende Kanäle eines Zustandsbilds als kurze Titel („Gerät · Kanal 2“).
   0.9.3: running channels of a snapshot as short titles ("device · channel 2")."""
   aus = []
   for g in (bild or {}).get("geraete", []) or []:
      for k in g.get("kanaele", []) or []:
         if k.get("laeuft") or k.get("statuscode") in (2, 3, 4):
            aus.append("%s · %d" % (g.get("anzeige") or g.get("name") or g.get("modell") or g.get("id") or "?",
                                    int(k.get("nr") or 0)))
   return aus


def hat(programm):
   return shutil.which(programm) is not None or ausfuehren is not _ausfuehren_echt


class Einrichtung(object):
   """Hält Konto, Konfigurationspfad und den Neuladen-Rückruf des Dienstes. / setup context of the service."""

   def __init__(self, konfig_pfad, konto_pfad=None, neu_laden=None, daten_ordner=None):
      """Konto liegt ohne Angabe neben der Konfiguration. / the account file sits next to the configuration."""
      self.konfig_pfad = konfig_pfad
      self.ordner = daten_ordner or os.path.dirname(os.path.abspath(konfig_pfad))
      self.konto = K.Konto(konto_pfad or os.path.join(self.ordner, "Konto.json"))
      self.neu_laden = neu_laden or (lambda: None)
      self.sperre = threading.Lock()
      self.netz_probe = None          # (zeitpunkt, rueckgaengig-befehle)

   # ------------------------------------------------------------------ Konfiguration / configuration
   def konfig(self):
      """Liest die TOML-Konfiguration; leer, wenn sie fehlt oder kaputt ist. / reads the config; empty if missing."""
      try:
         with open(self.konfig_pfad, "rb") as f:
            return tomllib.load(f)
      except (OSError, tomllib.TOMLDecodeError):
         return {}

   def konfig_schreiben(self, d):
      """Schreibt die Konfiguration atomar (erst .neu, dann umbenennen) mit Rechten 0600, da Paßwörter drinstehen.
      writes the config atomically (.neu first, then rename) with mode 0600 because it holds passwords."""
      from . import tomlschreiber
      reihenfolge = {}
      for k in ("einwilligung", "dienst", "geraet", "http", "mqtt", "agfeo_http"):
         if k in d:
            reihenfolge[k] = d[k]
      for k, v in d.items():
         reihenfolge.setdefault(k, v)
      text = tomlschreiber.dumps(reihenfolge, kopf=[
         "Dienst-Konfiguration – Mathias Akku-Werkzeug (headless service configuration)",
         "Geschrieben von der Einrichtung im Browser (%s). Änderungen von Hand sind möglich." % datetime.date.today(),
         "Written by the browser setup. Manual edits are possible."])
      os.makedirs(os.path.dirname(os.path.abspath(self.konfig_pfad)), exist_ok=True)
      neu = self.konfig_pfad + ".neu"
      fd = os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
      with os.fdopen(fd, "w", encoding="utf-8") as f:
         f.write(text)
      os.replace(neu, self.konfig_pfad)

   def grundkonfig(self):
      """Konfiguration für den ersten Start ohne Datei: nur die Einrichtungsseite im Heimnetz.
      first-start configuration: only the setup page in the home network."""
      from . import schnittstellen as S
      d = self.konfig()
      if not d:
         d = dict(dienst=dict(intervall_s=2, ordner=""), geraet=[],
                  http=dict(S.STANDARD["http"], an=True, heimnetz=True, token=S.neues_token()))
      return d

   # ------------------------------------------------------------------ Hilfen / helpers
   @staticmethod
   def _gekuerzt(cfg_teil):
      """Kopie mit verdecktem Paßwort und Token für die Anzeige. / copy with password and token masked for display."""
      aus = dict(cfg_teil)
      for k in ("passwort", "token"):
         if aus.get(k):
            aus[k] = VERDECKT
      return aus

   def stand(self):
      """Stand der Einrichtung für die Seite (Paßwort, fertig, Werkzeuge). / setup state for the page."""
      from .alccore import MAC_VERSION
      return dict(passwort_gesetzt=self.konto.hat_passwort(), fertig=self.konto.einrichtung_fertig(),
                  version=MAC_VERSION, rechner=socket.gethostname(), nmcli=hat("nmcli"), cups=hat("lpstat"))

   def konfig_anzeigen(self):
      """Konfiguration mit Vorgaben gemischt, Geheimnisse verdeckt. / config merged with defaults, secrets masked."""
      from . import schnittstellen as S
      d = self.konfig()
      sch = S._mischen(S.STANDARD, {k: d[k] for k in S.STANDARD if k in d})
      return dict(geraete=d.get("geraet", []), dienst=d.get("dienst", {}),
                  http=self._gekuerzt(sch["http"]), mqtt=self._gekuerzt(sch["mqtt"]),
                  agfeo_http=self._gekuerzt(sch["agfeo_http"]), token=sch["http"].get("token", ""))

   # ------------------------------------------------------------------ Suche / search (nur lokal / local only)
   def suche(self, sp="de"):
      # 0.9.3.1 (Pi-Test): Texte in der Sprache der Webseite, sonst stand auf der deutschen Seite Englisch
      # 0.9.3.1 (Pi test): texts in the web page's language, the German page showed English before
      from . import geraetesuche, treiber, drucken
      try:
         ports = geraetesuche.schnittstellen(sprache_=sp)
      except Exception as e:
         ports = [dict(port="", beschreibung=T.t("c_einrichtung.suche_fehlgeschlagen", sp) % e, usb="", hersteller="", vorschlag=[])]
      modelle = [dict(schluessel=m.schluessel, name=m.name) for m in treiber.modelle()]
      return dict(schnittstellen=ports, modelle=modelle, drucker=drucken.drucker_liste(),
                  druckeranschluesse=self.drucker_anschluesse(), netz=self.netz())

   def drucker_anschluesse(self):
      """USB-Etikettendrucker, die CUPS sieht, aber noch nicht eingerichtet sind. / USB label printers seen by CUPS."""
      rc, aus = ausfuehren(["lpinfo", "-v"])
      if rc != 0:
         return []
      erg = []
      for z in aus.splitlines():
         t = z.split(None, 1)
         if len(t) == 2 and t[1].startswith("usb://") and ("dymo" in t[1].lower() or "labelwriter" in t[1].lower()):
            erg.append(dict(uri=t[1].strip(), name=t[1].split("/")[3].split("?")[0].replace("%20", " ")
                            if t[1].count("/") >= 3 else t[1]))
      return erg

   def drucker_einrichten(self, uri, name=""):
      """Richtet einen erkannten Dymo per lpadmin ein; nur URIs, die CUPS selbst gemeldet hat (keine fremden Werte).
      sets up a detected Dymo via lpadmin; only URIs reported by CUPS itself are accepted."""
      from . import drucken
      if uri not in [d["uri"] for d in self.drucker_anschluesse()]:
         raise ValueError(T.t("vm093k.da_008", "de"))
      # CUPS-Warteschlangenname (Kennung) / CUPS queue name (identifier)
      name = re.sub(r"[^A-Za-z0-9_-]", "_", name or T.kennung("DYMO_LabelWriter"))[:40] or T.kennung("Etikettendrucker")
      rc, modelle = ausfuehren(["lpinfo", "-m"])
      modell = ""
      for z in modelle.splitlines():
         if "labelwriter 320" in z.lower() or "lw320" in z.lower():
            modell = z.split()[0]; break
      if not modell:
         for z in modelle.splitlines():
            if "labelwriter" in z.lower():
               modell = z.split()[0]; break
      if not modell:
         raise ValueError(T.t("vm093k.da_009", "de"))
      rc, aus = ausfuehren(["lpadmin", "-p", name, "-E", "-v", uri, "-m", modell])
      if rc != 0:
         raise ValueError(T.t("vm093k.da_010", "de") % aus.strip()[:300])
      return dict(ok=True, meldung=T.t("vm093k.da_011", "de") % (name, modell),
                  drucker=drucken.drucker_liste())

   # ------------------------------------------------------------------ Netz / network
   def netz(self):
      """Adressen (ip -j addr, sonst UDP-Trick) und aktive nmcli-Verbindungen. / addresses and active connections."""
      adressen = []
      rc, aus = ausfuehren(["ip", "-j", "addr"])
      if rc == 0:
         try:
            for i in json.loads(aus):
               for a in i.get("addr_info", []):
                  if i.get("ifname") != "lo":
                     adressen.append(dict(schnittstelle=i.get("ifname"), adresse=a.get("local"),
                                          praefix=a.get("prefixlen"), art=a.get("family")))
         except ValueError:
            pass
      if not adressen:
         try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("192.0.2.1", 9))              # sendet nichts (UDP ohne Daten) / sends nothing
            adressen.append(dict(schnittstelle="", adresse=s.getsockname()[0], praefix=None, art="inet"))
            s.close()
         except OSError:
            pass
      verbindungen = []
      rc, aus = ausfuehren(["nmcli", "-t", "-f", T.kennung("NAME,TYPE,DEVICE"), "connection", "show", "--active"])
      if rc == 0:
         for z in aus.splitlines():
            t = z.split(":")
            if len(t) >= 3:
               verbindungen.append(dict(name=t[0], art=t[1], geraet=t[2]))
      return dict(rechner=socket.gethostname(), adressen=adressen, verbindungen=verbindungen,
                  nmcli=rc == 0, probe=bool(self.netz_probe))

   def _lan_verbindung(self):
      """Name der aktiven Ethernet-Verbindung oder ValueError. / name of the active Ethernet connection."""
      for v in self.netz()["verbindungen"]:
         if "ethernet" in v["art"]:
            return v["name"]
      raise ValueError(T.t("vm093k.da_012", "de"))

   def netz_setzen(self, d):
      """WLAN anlegen, feste Adresse oder DHCP (nur mit nmcli). Feste Adresse mit Probezeit: ohne Bestätigung
      innerhalb von 120 s wird auf DHCP zurückgestellt. / Wi-Fi, fixed address or DHCP; fixed address with trial."""
      art = d.get("art")
      if not self.netz()["nmcli"]:
         raise ValueError(T.t("vm093k.da_013", "de"))
      if art == "wlan":
         ssid = str(d.get("ssid") or "").strip()
         pw = str(d.get("passwort") or "")
         if not ssid or len(ssid) > 32:
            raise ValueError(T.t("vm093k.da_014", "de"))
         if pw and not 8 <= len(pw) <= 63:
            raise ValueError(T.t("vm093k.da_015", "de"))
         ausfuehren(["nmcli", "connection", "delete", "akkuwerkzeug-wlan"])
         befehl = ["nmcli", "connection", "add", "type", "wifi", "con-name", "akkuwerkzeug-wlan", "ifname", "*",
                   "ssid", ssid, "connection.autoconnect", "yes"]
         if pw:
            befehl += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", pw]
         rc, aus = ausfuehren(befehl)
         if rc != 0:
            raise ValueError(T.t("vm093k.da_016", "de") % aus.strip()[:300])
         rc, aus = ausfuehren(["nmcli", "connection", "up", "akkuwerkzeug-wlan"])
         return dict(ok=rc == 0, meldung=T.t("vm093k.da_018", "de") % ssid if rc == 0 else
                     T.t("vm093k.da_017", "de") % aus.strip()[:200])
      name = self._lan_verbindung()
      if art == "dhcp":
         rc, aus = ausfuehren(["nmcli", "connection", "modify", name, "ipv4.method", "auto", "ipv4.addresses", "",
                               "ipv4.gateway", "", "ipv4.dns", ""])
         if rc == 0:
            ausfuehren(["nmcli", "connection", "up", name])
         return dict(ok=rc == 0, meldung=T.t("vm093k.da_019", "de") if rc == 0 else aus.strip()[:300])
      if art == "fest":
         import ipaddress
         try:
            schnitt = ipaddress.ip_interface(str(d.get("adresse") or "").strip())
            gw = ipaddress.ip_address(str(d.get("gateway") or "").strip())
            dns = [str(ipaddress.ip_address(x.strip())) for x in str(d.get("dns") or d.get("gateway")).split(",") if x.strip()]
         except ValueError:
            raise ValueError(T.t("vm093k.da_020", "de"))
         if schnitt.network.prefixlen in (32, 128) or gw not in schnitt.network:
            raise ValueError(T.t("vm093k.da_021", "de"))
         if not K.heimnetz(str(schnitt.ip)):
            raise ValueError(T.t("vm093k.da_022", "de"))
         rc, aus = ausfuehren(["nmcli", "connection", "modify", name, "ipv4.method", "manual", "ipv4.addresses",
                               str(schnitt), "ipv4.gateway", str(gw), "ipv4.dns", ",".join(dns)])
         if rc != 0:
            raise ValueError(T.t("vm093k.da_023", "de") % aus.strip()[:300])
         ausfuehren(["nmcli", "connection", "up", name])
         self._probe_starten(name)
         return dict(ok=True, meldung=T.t("vm093k.da_024", "de") % (schnitt.ip, NETZ_PROBEZEIT_S, schnitt.ip,
                                                                          self.port()), neue_adresse=str(schnitt.ip))
      raise ValueError(T.t("vm093k.da_025", "de"))

   def port(self):
      return (self.konfig().get("http") or {}).get("port", 8657)

   def _probe_starten(self, name):
      """Probezeit für die feste Adresse: ohne Bestätigung nach NETZ_PROBEZEIT_S zurück auf DHCP.
      trial period for the fixed address: without confirmation back to DHCP after NETZ_PROBEZEIT_S."""
      # DE: Die Marke verhindert, daß ein älterer Faden eine neuere Probe zurückstellt.
      # EN: the marker keeps an older thread from reverting a newer trial.
      marke = time.monotonic()
      self.netz_probe = marke

      def zurueck():
         """Wartet die Probezeit ab und stellt ggf. auf DHCP zurück. / waits for the trial, then reverts to DHCP."""
         time.sleep(NETZ_PROBEZEIT_S)
         if self.netz_probe == marke:
            self.netz_probe = None
            ausfuehren(["nmcli", "connection", "modify", name, "ipv4.method", "auto", "ipv4.addresses", "",
                        "ipv4.gateway", "", "ipv4.dns", ""])
            ausfuehren(["nmcli", "connection", "up", name])
      threading.Thread(target=zurueck, name="Netz-Probezeit", daemon=True).start()

   def netz_bestaetigen(self):
      """Bestätigt die feste Adresse, die Probe endet. / confirms the fixed address, the trial ends."""
      war = bool(self.netz_probe)
      self.netz_probe = None
      return dict(ok=True, meldung=T.t("vm093k.da_026", "de") if war else T.t("vm093k.da_027", "de"))

   # ------------------------------------------------------------------ Speichern / saving
   def geraete_setzen(self, liste):
      """Prüft und speichert die Geräteliste (höchstens 32, nur bekannte Modelle). / checks and saves the device list."""
      from . import treiber
      schl = {m.schluessel for m in treiber.modelle()}
      if not isinstance(liste, list) or len(liste) > 32:
         raise ValueError(T.t("vm093k.da_028", "de"))
      neu = []
      for i, g in enumerate(liste, 1):
         modell = str(g.get("modell") or ""); port = str(g.get("port") or "").strip()
         if modell not in schl:
            raise ValueError(T.t("vm093k.da_029", "de") % (i, modell))
         if not port or len(port) > 200 or "\n" in port:
            raise ValueError(T.t("vm093k.da_030", "de") % i)
         e = dict(name=str(g.get("name") or modell)[:60], modell=modell, port=port)
         akkus = g.get("akkus")
         if isinstance(akkus, list) and any(str(a).strip() for a in akkus):
            e["akkus"] = [str(a)[:40] for a in akkus][:16]
         neu.append(e)
      with self.sperre:
         d = self.grundkonfig(); d["geraet"] = neu
         self.konfig_schreiben(d)
      return dict(ok=True, meldung=T.t("vm093k.da_031", "de") % len(neu))

   def schnittstellen_setzen(self, neu):
      """Übernimmt nur bekannte Schlüssel mit dem Typ der Vorgabe; der Zugang zur Einrichtung (Token, Port …)
      bleibt unverändert. / takes only known keys with the default's type; setup access (token, port …) stays."""
      from . import schnittstellen as S
      with self.sperre:
         d = self.grundkonfig()
         for teil in ("mqtt", "agfeo_http", "http"):
            if not isinstance(neu.get(teil), dict):
               continue
            alt = dict(S.STANDARD[teil], **(d.get(teil) or {}))
            for k, v in neu[teil].items():
               # Mac-App 0.9.3: HTTPS nur über https_setzen (eigene Prüfung) / HTTPS only via https_setzen
               if k not in S.STANDARD[teil] or (teil == "http" and k in ("token", "an", "heimnetz", "port", "https",
                                                                          "https_port", "nur_https")):
                  continue                         # Zugang zur Einrichtung bleibt / setup access stays
               if v == VERDECKT:
                  continue                         # unverändertes Paßwort / unchanged password
               typ = type(S.STANDARD[teil][k])
               try:
                  alt[k] = typ(v) if typ is not bool else bool(v)
               except (TypeError, ValueError):
                  raise ValueError(T.t("vm093k.da_032", "de") % (teil, k))
            d[teil] = alt
         if "intervall_s" in (neu.get("dienst") or {}):
            d.setdefault("dienst", {})["intervall_s"] = max(0.5, float(neu["dienst"]["intervall_s"]))
         cfg = S._mischen(S.STANDARD, {k: d[k] for k in S.STANDARD if k in d})
         fehler = [f for f in S.pruefen(cfg) if not f.startswith("Ohne Einwilligung")]
         if fehler:
            raise ValueError("; ".join(fehler))
         self.konfig_schreiben(d)
      return dict(ok=True, meldung=T.t("vm093k.da_033", "de"))

   def https_setzen(self, neu):
      """Mac-App 0.9.3: HTTPS ein/aus, Port und „nur HTTPS“ speichern; der Dienst lädt danach neu (verzögert, damit die
      Antwort noch ankommt). Das Zertifikat erzeugt der Webserver beim Start. → dict(ok, meldung, adressen).
      0.9.3: store HTTPS on/off, port and "https only"; the service reloads afterwards (delayed so the reply still
      arrives). The web server creates the certificate when it starts."""
      from . import schnittstellen as S, kopplung
      with self.sperre:
         d = self.grundkonfig()
         h = dict(S.STANDARD["http"], **(d.get("http") or {}))
         if "https" in neu:
            h["https"] = bool(neu.get("https"))
         if "nur_https" in neu:
            h["nur_https"] = bool(neu.get("nur_https"))
         if "https_port" in neu:
            try:
               h["https_port"] = int(neu.get("https_port"))
            except (TypeError, ValueError):
               raise ValueError(T.t("vm093k.da_034", "de"))
         f = S.https_pruefen(h)
         if f:
            raise ValueError("; ".join(f))
         d["http"] = h
         self.konfig_schreiben(d)
      threading.Timer(0.5, self.neu_laden).start()
      return dict(ok=True, meldung=T.t("vm093k.da_035", "de"),
                  adressen=kopplung.webadressen(h)["adressen"])

   def passwort_erst(self, pw, name="admin", trotzdem=False):
      """Erster Benutzer (Verwalter) im Assistenten; gleichzeitig die Einwilligung, daß der Dienst im Heimnetz
      erreichbar ist. Mac-App 0.9.3: Paßwortrichtlinie mit Rückfrage (trotzdem=True nach „trotzdem verwenden“).
      first user (administrator); at the same time consent to home-network reachability. 0.9.3: password policy with
      a question (trotzdem=True after "use anyway")."""
      if self.konto.hat_passwort():
         raise ValueError(T.t("vm093k.da_036", "de"))
      self.konto.benutzer_anlegen(name or "admin", pw, "verwalter", trotzdem=trotzdem)
      with self.sperre:
         d = self.grundkonfig()
         d.setdefault("einwilligung", datetime.date.today().isoformat())
         self.konfig_schreiben(d)

   def fertig(self):
      """Schließt die Einrichtung ab; Neuladen kurz verzögert, damit die Antwort noch ankommt.
      finishes the setup; reload slightly delayed so the reply still reaches the browser."""
      self.konto.einrichtung_abschliessen()
      threading.Timer(0.5, self.neu_laden).start()
      return dict(ok=True, meldung=T.t("vm093k.da_037", "de"))

   # ------------------------------------------------------------------ Offline-Aktualisierung / offline update
   def aktualisierung_ordner(self):
      """Eingang für Aktualisierungen. Mac-App 0.9.3: auf dem Pi fest /var/lib/akkuwerkzeug/aktualisierung (Umgebung
      aus der systemd-Einheit, nicht im RAM-Puffer), sonst wie bisher im Datenordner.
      inbox for updates; 0.9.3: on the Pi fixed via the systemd unit's environment, otherwise in the data folder."""
      return os.environ.get("AKKUWERKZEUG_AKTUALISIERUNG_ORDNER") or os.path.join(self.ordner, "Aktualisierung")

   def _pi_orte(self):
      """Orte des Pi-Aktualisierungswegs mit dem Eingang dieses Dienstes. / Pi update locations with this inbox."""
      from . import piaktualisierung as PA
      o = getattr(self, "pi_orte", None) or PA.Orte()
      o.eingang = self.aktualisierung_ordner()
      return o

   def aktualisierung_annehmen(self, quelle, laenge, sp="de"):
      """Hochgeladene Datei streamend speichern, Signatur und Version prüfen, bereitlegen.
      stream the upload to disk, verify signature and version, stage it."""
      if laenge <= 0 or laenge > MAX_AKTUALISIERUNG:
         raise ValueError(T.t("vm093k.da_038", "de") % (MAX_AKTUALISIERUNG // 2 ** 20))
      o = self.aktualisierung_ordner()
      os.makedirs(o, exist_ok=True)
      tmp = os.path.join(o, "eingang.tmp")
      rest = laenge
      with open(tmp, "wb") as f:
         while rest > 0:
            try:
               b = quelle.read(min(rest, 1 << 20))
            except OSError:              # Mac-App 0.9.3: Zeitgrenze/Abbruch → „abgebrochen“ / time-out → aborted
               b = b""
            if not b:
               break
            f.write(b); rest -= len(b)
      if rest:
         os.unlink(tmp)
         raise ValueError(T.t("vm093k.da_039", "de"))
      return self._bereitlegen(tmp, sp)

   def _bereitlegen(self, tmp, sp="de"):
      """Mac-App 0.9.3: gemeinsamer Prüfweg für Upload und Download: Signatur, Prüfsumme, Fassung und (mit
      Aktualisierungshelfer) Paketname/Plattform prüfen, dann als einzige bereitgelegte Datei ablegen.
      0.9.3: common check for upload and download: signature, checksum, version and (with the helper) package
      name/platform, then stage it as the only staged file."""
      from . import signatur, piaktualisierung as PA
      from .alccore import MAC_VERSION
      o = self.aktualisierung_ordner()
      try:
         kopf, lage = signatur.paket_datei_pruefen(tmp)
         v = PA.kopf_pruefen(kopf, MAC_VERSION, streng=PA.helfer_da())
         for n in os.listdir(o):                       # ältere bereitgelegte Dateien weg / drop older staged files
            if n.endswith(".akkuupdate") and os.path.join(o, n) != tmp:
               os.unlink(os.path.join(o, n))
         ziel = os.path.join(o, "akkuwerkzeug-%s.akkuupdate" % re.sub(r"[^0-9A-Za-z._-]", "_", v))
         os.replace(tmp, ziel)
         with open(os.path.join(o, "bereit.json"), "w", encoding="utf-8") as f:
            json.dump(dict(datei=ziel, version=v, plattform=kopf.get("plattform", ""), nutzlast_ab=lage,
                           paket=kopf.get("deb_version", ""), sha256=kopf.get("sha256", ""),
                           groesse=kopf.get("groesse", 0),
                           angenommen=datetime.datetime.now().replace(microsecond=0).isoformat()), f, ensure_ascii=False)
      finally:
         if os.path.exists(tmp):
            os.unlink(tmp)
      if PA.helfer_da():
         m = T.t("piupd.bereit_helfer", sp, fassung=v)
      else:
         m = T.t("piupd.bereit_hand", sp, fassung=v)
      return dict(ok=True, version=v, meldung=m)

   def aktualisierung_stand(self, sp="de"):
      """Mac-App 0.9.3: Stand für die Einrichtungsseite (laufende Fassung, bereitgelegt, letzter Lauf, Sicherungen,
      Protokoll, Updatesuche). / 0.9.3: state for the setup page (running version, staged file, last run, backups,
      protocol, update search)."""
      from . import piaktualisierung as PA, updatepruefung as U
      from .alccore import MAC_VERSION
      d = PA.stand_lesen(self._pi_orte())
      u = U.lesen()
      e = u.get("ergebnis") or {}
      pi = next((t for t in e.get("teile") or [] if t.get("teil") == "programm" and t.get("name")), None)
      # Mac-App 0.9.3: Vormerkung (wartet auf freie Kanäle) und belegte Kanäle für die Anzeige
      # 0.9.3: queued install (waiting for free channels) and busy channels for the display
      v = self.vormerkung()
      if v is not None and self._frei_seit is not None and not v.get("fehler"):
         v = dict(v, frei_seit_s=int(time.monotonic() - self._frei_seit), ruhe_s=VORMERKUNG_RUHE_S)
      d.update(vorgemerkt=v, belegt=self._belegt())
      d.update(laufend=MAC_VERSION, asset=PA.ASSET_NAME % "X",
               suche=dict(einwilligung=u.get("einwilligung"), automatisch=bool(u.get("automatisch")),
                          geprueft=u.get("letzte_pruefung"), neueste=e.get("neueste"), neu=bool(e.get("neu")),
                          fehler=e.get("fehler"), seite=e.get("seite"), paket=pi, laedt=bool(self._laedt)))
      return d

   _laedt = False
   _automatik_zuletzt = -1e9

   # Mac-App 0.9.3: belegte Kanäle (vom Dienst gesetzt: lambda → Liste kurzer Titel; ohne Dienst nie belegt)
   # 0.9.3: busy channels (set by the service: lambda → list of short titles; without a service never busy)
   belegt = None

   def _belegt(self):
      # Mac-App 0.9.3.1: Läßt sich die Belegung nicht feststellen, gilt vorsichtig „belegt“ (["?"]) – sonst könnte das
      # vorgemerkte Einspielen mitten in einen Ladevorgang fallen. / if the occupancy cannot be determined, assume
      # "busy" (["?"]) – otherwise the queued install could start in the middle of a charge.
      try:
         return list(self.belegt() or []) if callable(self.belegt) else []
      except Exception as e:     # noqa: BLE001 – jede Fehlerart heißt „unbekannt = belegt“ / any error = busy
         if _BELEGT_DROSSEL.erlaubt(repr(e)):          # sekündlich gerufen / called every second
            _plog.exception("Kanalbelegung nicht feststellbar – gilt als belegt / channel occupancy unknown – busy")
         return ["?"]

   def _vormerkung_pfad(self):
      return os.path.join(self.aktualisierung_ordner(), "vorgemerkt.json")

   def vormerkung(self):
      """Mac-App 0.9.3: vorgemerktes Einspielen (dict) oder None. / 0.9.3: queued install (dict) or None."""
      try:
         with open(self._vormerkung_pfad(), encoding="utf-8") as f:
            v = json.load(f)
         return v if isinstance(v, dict) else None
      except (OSError, ValueError):
         return None

   def _vormerkung_weg(self):
      """Vormerkung löschen; True, wenn eine Datei entfernt wurde.
      delete the queued install; True if a file was removed."""
      try:
         os.unlink(self._vormerkung_pfad())
         return True
      except OSError:
         return False

   def aktualisierung_einspielen(self, wer="", sp="de"):
      """Mac-App 0.9.3: Auftrag „einspielen“ für den root-Helfer schreiben (nur mit bereitgelegter Datei). Bei
      „SD-Karte schonen“ gesperrt (mit Grund). Laufen noch Ladevorgänge, wird das Einspielen nur VORGEMERKT und
      beginnt selbsttätig, sobald alle Kanäle VORMERKUNG_RUHE_S Sekunden frei sind (vormerkung_tick); abbrechbar.
      0.9.3: write the "install" order for the root helper (only with a staged file). Blocked with "protect the SD
      card" (with reason). While charging processes run, installing is only QUEUED and starts by itself once all
      channels have been free for VORMERKUNG_RUHE_S seconds (vormerkung_tick); can be cancelled."""
      from . import piaktualisierung as PA
      o = self._pi_orte()
      b = PA.eingang_bereit(o)
      if not b:
         raise ValueError(T.t("piupd.nichts_bereit", sp))
      if PA.wurzel_nur_lesen(o):
         raise ValueError(T.t("piupd.nur_lesen", sp))
      belegt = self._belegt()
      if belegt:
         if not PA.helfer_da():
            raise ValueError(T.t("piupd.kein_helfer", sp))
         v = dict(version=b.get("version"), datei=os.path.basename(b["datei"]), wer=str(wer or "")[:60],
                  zeit=datetime.datetime.now().replace(microsecond=0).isoformat())
         with open(self._vormerkung_pfad(), "w", encoding="utf-8") as f:
            json.dump(v, f, ensure_ascii=False)
         self._frei_seit = None
         return dict(ok=True, vorgemerkt=True, belegt=belegt,
                     meldung=T.t("piupd.vorgemerkt", sp, fassung=b.get("version"), anzahl=len(belegt)))
      self._vormerkung_weg()
      PA.auftrag_schreiben(o, "einspielen", datei=os.path.basename(b["datei"]), version=b.get("version"),
                           wer=str(wer or "")[:60])
      return dict(ok=True, meldung=T.t("piupd.auftrag_einspielen", sp, fassung=b.get("version")))

   def vormerkung_abbrechen(self, sp="de"):
      """Mac-App 0.9.3: vorgemerktes Einspielen aufheben (die bereitgelegte Datei bleibt).
      0.9.3: cancel the queued install (the staged file stays)."""
      ok = self._vormerkung_weg()
      self._frei_seit = None
      return dict(ok=True, meldung=T.t("piupd.vormerkung_aufgehoben" if ok else "piupd.keine_vormerkung", sp))

   _frei_seit = None

   def vormerkung_tick(self, jetzt=None):
      """Mac-App 0.9.3: vom Dienst etwa sekündlich gerufen. Ist etwas vorgemerkt und sind alle Kanäle seit
      VORMERKUNG_RUHE_S Sekunden frei, wird der Auftrag für den Helfer geschrieben. Ist die Datei weg oder eine andere
      bereitgelegt, verfällt die Vormerkung. Ein Fehler (z. B. „SD-Karte schonen“ inzwischen an) bleibt in der
      Vormerkung sichtbar, es wird dann nicht weiter versucht. Rückgabe: True, wenn der Auftrag geschrieben wurde.
      0.9.3: called by the service about every second. If something is queued and all channels have been free for
      VORMERKUNG_RUHE_S seconds, the order for the helper is written. If the file is gone or another one is staged,
      the queue entry lapses. An error stays visible in the entry and is not retried. Returns True when written."""
      v = self.vormerkung()
      if not v or v.get("fehler"):
         return False
      from . import piaktualisierung as PA
      o = self._pi_orte()
      b = PA.eingang_bereit(o)
      if not b or os.path.basename(b["datei"]) != v.get("datei"):
         self._vormerkung_weg()
         return False
      jetzt = time.monotonic() if jetzt is None else jetzt
      if self._belegt():
         self._frei_seit = None
         return False
      if self._frei_seit is None:
         self._frei_seit = jetzt
      if jetzt - self._frei_seit < VORMERKUNG_RUHE_S:
         return False
      try:
         PA.auftrag_schreiben(o, "einspielen", datei=v.get("datei"), version=v.get("version"),
                              wer=(str(v.get("wer") or "") + T.t("c_einrichtung.vorgemerkt", "de"))[:60])
      except Exception as x:                      # noqa: BLE001 – Grund anzeigen statt Dienst stören / show reason
         v["fehler"] = str(x)[:300]
         try:
            with open(self._vormerkung_pfad(), "w", encoding="utf-8") as f:
               json.dump(v, f, ensure_ascii=False)
         except OSError:
            pass
         return False
      self._vormerkung_weg()
      self._frei_seit = None
      return True

   def aktualisierung_verwerfen(self, sp="de"):
      """Mac-App 0.9.3: bereitgelegte Datei wieder entfernen (auch eine Vormerkung). / 0.9.3: remove the staged file
      again (and a queued install)."""
      o = self.aktualisierung_ordner()
      n = 0
      for x in (os.listdir(o) if os.path.isdir(o) else []):
         if x.endswith(".akkuupdate") or x in ("bereit.json", "vorgemerkt.json"):
            os.unlink(os.path.join(o, x)); n += 1
      return dict(ok=True, meldung=T.t("piupd.verworfen", sp) if n else T.t("piupd.nichts_bereit", sp))

   def aktualisierung_zurueck(self, sicherung, wer="", sp="de"):
      """Mac-App 0.9.3: Auftrag „zurück auf die Fassung dieser Sicherung“ schreiben. / 0.9.3: order a roll-back."""
      from . import piaktualisierung as PA
      o = self._pi_orte()
      sicherung = str(sicherung or "")
      if not PA.SICHERUNG_ID.match(sicherung) or not os.path.isfile(os.path.join(o.sicherungen, sicherung + ".json")):
         raise ValueError(T.t("piupd.sicherung_unbekannt", sp))
      PA.auftrag_schreiben(o, "zurueck", sicherung=sicherung, wer=str(wer or "")[:60])
      return dict(ok=True, meldung=T.t("piupd.auftrag_zurueck", sp))

   # ------------------------------------------------------------------ Updatesuche / update search (0.9.3)
   def suche_einstellen(self, d, sp="de"):
      """Mac-App 0.9.3: Einwilligung zur Updatesuche geben/zurücknehmen bzw. die tägliche Suche schalten (ab Werk aus).
      0.9.3: give/withdraw consent to the update search or switch the daily search (off by default)."""
      from . import updatepruefung as U
      if "einwilligung" in d:
         U.einwilligen(bool(d["einwilligung"]))
      if "automatisch" in d:
         U.einstellen(automatisch=bool(d["automatisch"]))
      u = U.lesen()
      return dict(ok=True, meldung=T.t("piupd.suche_an" if u.get("einwilligung") else "piupd.suche_aus", sp),
                  einwilligung=u.get("einwilligung"), automatisch=bool(u.get("automatisch")))

   def suche_jetzt(self, sp="de"):
      """Mac-App 0.9.3: EINE Abfrage der Release-Liste (nur mit Einwilligung). / 0.9.3: ONE query (consent only)."""
      from . import updatepruefung as U
      if not U.lesen().get("einwilligung"):
         raise ValueError(T.t("piupd.keine_einwilligung", sp))
      erg = U.pruefen()
      if not erg.get("ok"):
         return dict(ok=False, meldung=T.t("piupd.suche_fehler", sp, text=erg.get("fehler") or ""), ergebnis=erg)
      if erg.get("neu"):
         return dict(ok=True, meldung=T.t("piupd.suche_neu", sp, fassung=erg.get("neueste")), ergebnis=erg)
      return dict(ok=True, meldung=T.t("piupd.suche_aktuell", sp), ergebnis=erg)

   def suche_laden(self, sp="de"):
      """Mac-App 0.9.3: das gefundene Pi-Paket auf Knopfdruck laden und denselben Prüfweg wie beim Upload gehen;
      eingespielt wird erst nach einer weiteren Rückfrage. / 0.9.3: download the found Pi package on request and
      run the same checks as for an upload; installing needs another confirmation."""
      from . import updatepruefung as U
      u = U.lesen()
      e = u.get("ergebnis") or {}
      pi = next((t for t in e.get("teile") or [] if t.get("teil") == "programm" and t.get("name")), None)
      if not u.get("einwilligung"):
         raise ValueError(T.t("piupd.keine_einwilligung", sp))
      if not pi or not str(pi.get("name")).endswith(".akkuupdate"):
         raise ValueError(T.t("piupd.kein_paket", sp))
      if self._laedt:
         raise ValueError(T.t("piupd.laedt_schon", sp))
      self._laedt = True
      try:
         o = self.aktualisierung_ordner()
         ordner = os.path.join(o, "laden")
         try:
            pfad = U.herunterladen(dict(pi, name="download.akkuupdate"), ordner)
         except (OSError, PermissionError) as x:
            raise ValueError(T.t("piupd.laden_fehler", sp, text=str(x)[:200]))
         tmp = os.path.join(o, "eingang.tmp")
         os.replace(pfad, tmp)
         return self._bereitlegen(tmp, sp)
      finally:
         self._laedt = False

   def automatik_tick(self):
      """Mac-App 0.9.3: vom Dienst etwa sekündlich gerufen; höchstens alle zehn Minuten nachsehen, ob die tägliche
      Suche fällig ist (nur mit Einwilligung UND eingeschalteter Automatik), dann im Hintergrund suchen.
      0.9.3: called by the service about every second; at most every ten minutes check whether the daily search
      is due (consent AND automatic on only), then search in the background."""
      jetzt = time.monotonic()
      if jetzt - self._automatik_zuletzt < 600:
         return False
      self._automatik_zuletzt = jetzt
      from . import updatepruefung as U
      if not U.faellig():
         return False
      threading.Thread(target=U.pruefen, name=T.kennung("Updatesuche"), daemon=True).start()
      return True
