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
import datetime
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import tomllib

from . import konto as K


def _ausfuehren_echt(befehl, eingabe=None):
   """Führt einen Befehl aus (höchstens 60 s) und liefert (Rückgabecode, Ausgabe); 127 = Programm fehlt.
   runs a command (at most 60 s) and returns (exit code, output); 127 = program missing."""
   try:
      r = subprocess.run(befehl, capture_output=True, text=True, timeout=60, input=eingabe)
      return r.returncode, (r.stdout or "") + (r.stderr or "")
   except FileNotFoundError:
      return 127, "%s nicht vorhanden" % befehl[0]
   except Exception as e:
      return 1, str(e)


ausfuehren = _ausfuehren_echt      # für Tests ersetzbar / replaceable for tests
VERDECKT = "••••••"
NETZ_PROBEZEIT_S = 120
MAX_AKTUALISIERUNG = 300 * 1024 * 1024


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
   def suche(self):
      from . import geraetesuche, treiber, drucken
      try:
         ports = geraetesuche.schnittstellen()
      except Exception as e:
         ports = [dict(port="", beschreibung="Suche fehlgeschlagen: %s" % e, usb="", hersteller="", vorschlag=[])]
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
         raise ValueError("Diesen Druckeranschluß kennt CUPS nicht")
      name = re.sub(r"[^A-Za-z0-9_-]", "_", name or "DYMO_LabelWriter")[:40] or "Etikettendrucker"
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
         raise ValueError("Kein Dymo-Treiber gefunden – bitte das Paket printer-driver-dymo installieren")
      rc, aus = ausfuehren(["lpadmin", "-p", name, "-E", "-v", uri, "-m", modell])
      if rc != 0:
         raise ValueError("Einrichten fehlgeschlagen: %s" % aus.strip()[:300])
      return dict(ok=True, meldung="Drucker %s eingerichtet (%s)" % (name, modell),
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
      rc, aus = ausfuehren(["nmcli", "-t", "-f", "NAME,TYPE,DEVICE", "connection", "show", "--active"])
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
      raise ValueError("Keine aktive LAN-Verbindung gefunden")

   def netz_setzen(self, d):
      """WLAN anlegen, feste Adresse oder DHCP (nur mit nmcli). Feste Adresse mit Probezeit: ohne Bestätigung
      innerhalb von 120 s wird auf DHCP zurückgestellt. / Wi-Fi, fixed address or DHCP; fixed address with trial."""
      art = d.get("art")
      if not self.netz()["nmcli"]:
         raise ValueError("Netzwerkeinstellungen gehen hier nur mit NetworkManager (Raspberry-Pi-Abbild)")
      if art == "wlan":
         ssid = str(d.get("ssid") or "").strip()
         pw = str(d.get("passwort") or "")
         if not ssid or len(ssid) > 32:
            raise ValueError("WLAN-Name fehlt oder ist zu lang")
         if pw and not 8 <= len(pw) <= 63:
            raise ValueError("WLAN-Paßwort: 8 bis 63 Zeichen")
         ausfuehren(["nmcli", "connection", "delete", "akkuwerkzeug-wlan"])
         befehl = ["nmcli", "connection", "add", "type", "wifi", "con-name", "akkuwerkzeug-wlan", "ifname", "*",
                   "ssid", ssid, "connection.autoconnect", "yes"]
         if pw:
            befehl += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", pw]
         rc, aus = ausfuehren(befehl)
         if rc != 0:
            raise ValueError("WLAN anlegen fehlgeschlagen: %s" % aus.strip()[:300])
         rc, aus = ausfuehren(["nmcli", "connection", "up", "akkuwerkzeug-wlan"])
         return dict(ok=rc == 0, meldung="WLAN „%s“ verbunden" % ssid if rc == 0 else
                     "WLAN gespeichert, Verbindung noch nicht möglich: %s" % aus.strip()[:200])
      name = self._lan_verbindung()
      if art == "dhcp":
         rc, aus = ausfuehren(["nmcli", "connection", "modify", name, "ipv4.method", "auto", "ipv4.addresses", "",
                               "ipv4.gateway", "", "ipv4.dns", ""])
         if rc == 0:
            ausfuehren(["nmcli", "connection", "up", name])
         return dict(ok=rc == 0, meldung="Adresse kommt wieder vom Router (DHCP)" if rc == 0 else aus.strip()[:300])
      if art == "fest":
         import ipaddress
         try:
            schnitt = ipaddress.ip_interface(str(d.get("adresse") or "").strip())
            gw = ipaddress.ip_address(str(d.get("gateway") or "").strip())
            dns = [str(ipaddress.ip_address(x.strip())) for x in str(d.get("dns") or d.get("gateway")).split(",") if x.strip()]
         except ValueError:
            raise ValueError("Adresse (z. B. 192.168.1.50/24), Gateway und DNS bitte vollständig angeben")
         if schnitt.network.prefixlen in (32, 128) or gw not in schnitt.network:
            raise ValueError("Das Gateway muß im selben Netz liegen (Präfix angeben, z. B. /24)")
         if not K.heimnetz(str(schnitt.ip)):
            raise ValueError("Bitte eine Adresse aus dem Heimnetz wählen")
         rc, aus = ausfuehren(["nmcli", "connection", "modify", name, "ipv4.method", "manual", "ipv4.addresses",
                               str(schnitt), "ipv4.gateway", str(gw), "ipv4.dns", ",".join(dns)])
         if rc != 0:
            raise ValueError("Feste Adresse setzen fehlgeschlagen: %s" % aus.strip()[:300])
         ausfuehren(["nmcli", "connection", "up", name])
         self._probe_starten(name)
         return dict(ok=True, meldung="Feste Adresse %s gesetzt. Bitte innerhalb von %d s unter http://%s:%s/einrichtung "
                     "bestätigen, sonst stellt der Dienst auf DHCP zurück." % (schnitt.ip, NETZ_PROBEZEIT_S, schnitt.ip,
                                                                          self.port()), neue_adresse=str(schnitt.ip))
      raise ValueError("Unbekannte Netzwerkeinstellung")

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
      return dict(ok=True, meldung="Feste Adresse bestätigt" if war else "Nichts zu bestätigen")

   # ------------------------------------------------------------------ Speichern / saving
   def geraete_setzen(self, liste):
      """Prüft und speichert die Geräteliste (höchstens 32, nur bekannte Modelle). / checks and saves the device list."""
      from . import treiber
      schl = {m.schluessel for m in treiber.modelle()}
      if not isinstance(liste, list) or len(liste) > 32:
         raise ValueError("Geräteliste ungültig")
      neu = []
      for i, g in enumerate(liste, 1):
         modell = str(g.get("modell") or ""); port = str(g.get("port") or "").strip()
         if modell not in schl:
            raise ValueError("Gerät %d: Modell „%s“ unbekannt" % (i, modell))
         if not port or len(port) > 200 or "\n" in port:
            raise ValueError("Gerät %d: Anschluß fehlt" % i)
         e = dict(name=str(g.get("name") or modell)[:60], modell=modell, port=port)
         akkus = g.get("akkus")
         if isinstance(akkus, list) and any(str(a).strip() for a in akkus):
            e["akkus"] = [str(a)[:40] for a in akkus][:16]
         neu.append(e)
      with self.sperre:
         d = self.grundkonfig(); d["geraet"] = neu
         self.konfig_schreiben(d)
      return dict(ok=True, meldung="%d Gerät(e) gespeichert" % len(neu))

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
               if k not in S.STANDARD[teil] or (teil == "http" and k in ("token", "an", "heimnetz", "port")):
                  continue                         # Zugang zur Einrichtung bleibt / setup access stays
               if v == VERDECKT:
                  continue                         # unverändertes Paßwort / unchanged password
               typ = type(S.STANDARD[teil][k])
               try:
                  alt[k] = typ(v) if typ is not bool else bool(v)
               except (TypeError, ValueError):
                  raise ValueError("%s.%s: ungültiger Wert" % (teil, k))
            d[teil] = alt
         if "intervall_s" in (neu.get("dienst") or {}):
            d.setdefault("dienst", {})["intervall_s"] = max(0.5, float(neu["dienst"]["intervall_s"]))
         cfg = S._mischen(S.STANDARD, {k: d[k] for k in S.STANDARD if k in d})
         fehler = [f for f in S.pruefen(cfg) if not f.startswith("Ohne Einwilligung")]
         if fehler:
            raise ValueError("; ".join(fehler))
         self.konfig_schreiben(d)
      return dict(ok=True, meldung="Schnittstellen gespeichert")

   def passwort_erst(self, pw, name="admin"):
      """Erster Benutzer (Verwalter) im Assistenten; gleichzeitig die Einwilligung, daß der Dienst im Heimnetz
      erreichbar ist. / first user (administrator); at the same time consent to home-network reachability."""
      if self.konto.hat_passwort():
         raise ValueError("Es gibt schon einen Benutzer – bitte anmelden")
      self.konto.benutzer_anlegen(name or "admin", pw, "verwalter")
      with self.sperre:
         d = self.grundkonfig()
         d.setdefault("einwilligung", datetime.date.today().isoformat())
         self.konfig_schreiben(d)

   def fertig(self):
      """Schließt die Einrichtung ab; Neuladen kurz verzögert, damit die Antwort noch ankommt.
      finishes the setup; reload slightly delayed so the reply still reaches the browser."""
      self.konto.einrichtung_abschliessen()
      threading.Timer(0.5, self.neu_laden).start()
      return dict(ok=True, meldung="Einrichtung abgeschlossen – der Dienst lädt die Einstellungen neu")

   # ------------------------------------------------------------------ Offline-Aktualisierung / offline update
   def aktualisierung_ordner(self):
      return os.path.join(self.ordner, "Aktualisierung")

   def aktualisierung_annehmen(self, quelle, laenge):
      """Hochgeladene Datei streamend speichern, Signatur und Version prüfen, bereitlegen.
      stream the upload to disk, verify signature and version, stage it."""
      from . import signatur
      from .alccore import MAC_VERSION
      if laenge <= 0 or laenge > MAX_AKTUALISIERUNG:
         raise ValueError("Datei fehlt oder ist zu groß (höchstens %d MB)" % (MAX_AKTUALISIERUNG // 2 ** 20))
      o = self.aktualisierung_ordner()
      os.makedirs(o, exist_ok=True)
      tmp = os.path.join(o, "eingang.tmp")
      rest = laenge
      with open(tmp, "wb") as f:
         while rest > 0:
            b = quelle.read(min(rest, 1 << 20))
            if not b:
               break
            f.write(b); rest -= len(b)
      try:
         if rest:
            raise ValueError("Übertragung abgebrochen")
         kopf, lage = signatur.paket_datei_pruefen(tmp)
         v = str(kopf.get("version") or "")
         if signatur.version_tupel(v) <= signatur.version_tupel(MAC_VERSION):
            raise ValueError("Fassung %s ist nicht neuer als die laufende %s" % (v, MAC_VERSION))
         ziel = os.path.join(o, "akkuwerkzeug-%s.akkuupdate" % re.sub(r"[^0-9A-Za-z._-]", "_", v))
         os.replace(tmp, ziel)
         with open(os.path.join(o, "bereit.json"), "w", encoding="utf-8") as f:
            json.dump(dict(datei=ziel, version=v, plattform=kopf.get("plattform", ""), nutzlast_ab=lage,
                           angenommen=datetime.datetime.now().replace(microsecond=0).isoformat()), f, ensure_ascii=False)
      finally:
         if os.path.exists(tmp):
            os.unlink(tmp)
      helfer = os.environ.get("AKKUWERKZEUG_AKTUALISIEREN") or "/usr/lib/akkuwerkzeug/aktualisieren"
      return dict(ok=True, version=v, meldung="Fassung %s geprüft und bereitgelegt. " % v + (
         "Sie wird beim nächsten Neustart des Dienstes eingespielt." if os.path.exists(helfer) else
         "Einspielen hier bitte von Hand (kein Aktualisierungshelfer installiert)."))
