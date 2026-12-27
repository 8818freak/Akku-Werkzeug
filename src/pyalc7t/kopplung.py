# -*- coding: utf-8 -*-
# Mac-App 0.8.6: Android-App per Codescan verbinden („koppeln“).
#
# Ablauf: Programm, Webseite /konto oder Benutzerverwaltung erzeugen einen KURZLEBIGEN EINMAL-Kopplungscode
# (10 Minuten gültig, einmal einlösbar) und zeigen ihn als DataMatrix-Symbol (die Android-App hat dafür schon einen
# eigenen Dekoder; einen QR-Dekoder gibt es dort nicht). Inhalt:  AWV1:<adresse>[,<adresse>…]:<port>:<einmalcode>
# Adressen = Heimnetz-IPv4-Adressen des Rechners (mehrere Netzschnittstellen: die bevorzugte zuerst), zuletzt
# <rechnername>.local. Das Haupt-Token steht NIE im Code. Beim Einlösen (POST /api/v1/koppeln, ohne Anmeldung,
# nur aus dem Heimnetz, Fehlversuche gebremst) bekommt das Handy einen eigenen, gerätegebundenen Schlüssel:
#   - Code für einen Benutzer  → dauerhafte Sitzung dieses Benutzers (in der Sitzungsliste als „per Code gekoppelt“,
#                                 widerrufbar wie jede Sitzung),
#   - Code ohne Benutzer (Programm, Schnittstellen → HTTP) → eigener Geräteschlüssel mit den Rechten des Tokens
#                                 (Kopplungen.json im Datenordner, nur als Prüfsumme; einzeln widerrufbar).
# Offene Codes liegen nur im Speicher: Programm- bzw. Dienstende macht sie ungültig.
# Ab Werk nur verfügbar, wenn HTTP an und „auch aus dem Heimnetz erreichbar“ an ist – sonst erreicht das Handy den
# Rechner gar nicht.
#
# 0.8.6: connect the Android app by scanning a code ("pairing"). A short-lived one-time pairing code (10 minutes,
# single use) is shown as DataMatrix; content AWV1:<addresses>:<port>:<code>. The main token is never in the code.
# Redeeming (POST /api/v1/koppeln, no login, home network only, throttled) yields a device-bound key: a permanent
# session of the user, or (code without user) an own device key with the token's rights (Kopplungen.json, hashes
# only, revocable). Open codes live in memory only. Available only with HTTP on and home network access on.

import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
import datetime

GUELTIG_S = 600                      # 10 Minuten / 10 minutes
PRAEFIX = "AWV1"
_ZEICHEN = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # ohne 0/O/1/I / without look-alikes
_SPERRE = threading.Lock()
_OFFEN = {}                          # hash(code) -> {benutzer, ablauf, name}
_FEHL = {}                           # adresse -> [zeitpunkte] / address -> [timestamps]
_DATEI_CACHE = {}


def _jetzt():
   return datetime.datetime.now().isoformat(timespec="seconds")


def _h(s):
   return hashlib.sha256(s.encode("utf-8")).hexdigest()


def verfuegbar(cfg_http):
   """(ok, grund): Koppeln geht nur mit HTTP an und Heimnetz an. / pairing needs HTTP on and home network on."""
   c = cfg_http or {}
   if not c.get("an", True):
      return False, "Die HTTP-Schnittstelle ist aus (Schnittstellen → HTTP / Webseite)."
   if not c.get("heimnetz"):
      return False, ("„Auch aus dem Heimnetz erreichbar“ ist aus – so erreicht das Handy den Rechner nicht "
                     "(Schnittstellen → HTTP / Webseite).")
   return True, ""


# ------------------------------------------------------------------ Adressen / addresses
def _privat(ip):
   from . import konto
   return konto.heimnetz(ip) and not ip.startswith("127.") and not ip.startswith("169.254.")


def adressen(hoechstens=3):
   """Heimnetz-IPv4-Adressen dieses Rechners, die bevorzugte (Standardroute) zuerst, dazu <rechner>.local.
   home-network IPv4 addresses of this computer, the preferred one (default route) first, plus <host>.local."""
   liste = []
   try:
      s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
      s.connect(("192.0.2.1", 9))                  # sendet nichts (UDP ohne Daten) / sends nothing
      liste.append(s.getsockname()[0])
      s.close()
   except OSError:
      pass
   for befehl in (["ifconfig"], ["ip", "-4", "-o", "addr"]):
      try:
         aus = subprocess.run(befehl, capture_output=True, text=True, timeout=3).stdout
      except (OSError, subprocess.SubprocessError):
         continue
      # virtuelle Netze (VMs, VPN, Docker) überspringen / skip virtual networks (VMs, VPN, Docker)
      schnittstelle = ""
      for z in aus.splitlines():
         m = re.match(r"^(?:\d+:\s*)?([A-Za-z0-9_.@-]+?):?\s", z)
         if m and not z.startswith((" ", "\t")):
            schnittstelle = m.group(1)
         if re.match(r"(vmnet|vboxnet|bridge|utun|docker|br-|veth|virbr|tun|tap|awdl|llw)", schnittstelle):
            continue
         liste += re.findall(r"inet (?:addr:)?(\d+\.\d+\.\d+\.\d+)", z)
      break
   ergebnis = []
   for ip in liste:
      if _privat(ip) and ip not in ergebnis:
         ergebnis.append(ip)
   ergebnis = ergebnis[:hoechstens]
   name = socket.gethostname().split(".")[0].strip().lower()
   if name and re.fullmatch(r"[a-z0-9-]{1,40}", name):
      ergebnis.append(name + ".local")
   return ergebnis


# ------------------------------------------------------------------ Codes
def code_neu(port, benutzer="", name="", adr=None):
   """Neuen Einmal-Code anlegen → dict(code, inhalt, adressen, port, gueltig_s, gueltig_bis, benutzer).
   create a new one-time code."""
   code = "".join(secrets.choice(_ZEICHEN) for _ in range(10))
   ablauf = time.time() + GUELTIG_S
   with _SPERRE:
      for k in [k for k, v in _OFFEN.items() if v["ablauf"] < time.time()]:
         del _OFFEN[k]
      _OFFEN[_h(code)] = dict(benutzer=benutzer or "", ablauf=ablauf, name=name or "")
   a = list(adr) if adr is not None else adressen()
   inhalt = "%s:%s:%d:%s" % (PRAEFIX, ",".join(a), int(port), code)
   return dict(code=code, inhalt=inhalt, adressen=a, port=int(port), gueltig_s=GUELTIG_S, benutzer=benutzer or "",
               gueltig_bis=datetime.datetime.fromtimestamp(ablauf).isoformat(timespec="seconds"))


def zerlegen(inhalt):
   """AWV1-Inhalt → (adressen, port, code) oder None. / parse the content."""
   t = (inhalt or "").strip().split(":")
   if len(t) != 4 or t[0] != PRAEFIX or not t[2].isdigit():
      return None
   return [a for a in t[1].split(",") if a], int(t[2]), t[3]


def gesperrt(adresse):
   """Mehr als 5 Fehlversuche in einer Minute → gesperrt. / more than 5 failures per minute → blocked."""
   with _SPERRE:
      z = [x for x in _FEHL.get(adresse, []) if x > time.time() - 60]
      _FEHL[adresse] = z
      return len(z) >= 5


def einloesen(code, adresse):
   """Code einlösen (einmalig) → dict(benutzer, name) oder ValueError.
   Redeems the code (only once) → dict(user, name) or ValueError; too many failures from one address → PermissionError."""
   if gesperrt(adresse):
      raise PermissionError("Zu viele Fehlversuche – bitte eine Minute warten")
   with _SPERRE:
      e = _OFFEN.pop(_h(str(code or "").strip().upper()), None)
      if e is None or e["ablauf"] < time.time():
         _FEHL.setdefault(adresse, []).append(time.time())
         raise ValueError("Kopplungscode unbekannt, schon benutzt oder abgelaufen – bitte einen neuen anzeigen")
   return e


def offene():
   with _SPERRE:
      return sum(1 for v in _OFFEN.values() if v["ablauf"] >= time.time())


# ------------------------------------------------------------------ Geräteschlüssel ohne Benutzer / device keys
def _pfad():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Kopplungen.json")


def _laden():
   """Liest die Liste der gekoppelten Geräte (zwischengespeichert, solange sich die Datei nicht ändert).
      Reads the list of paired devices (cached as long as the file does not change)."""
   p = _pfad()
   try:
      m = os.path.getmtime(p)
   except OSError:
      return {"version": 1, "geraete": []}
   if _DATEI_CACHE.get("p") == p and _DATEI_CACHE.get("m") == m:
      return _DATEI_CACHE["d"]
   try:
      with open(p, encoding="utf-8") as f:
         d = json.load(f)
   except (OSError, ValueError):
      d = {"version": 1, "geraete": []}
   d.setdefault("geraete", [])
   _DATEI_CACHE.update(p=p, m=m, d=d)
   return d


def _speichern(d):
   """Schreibt atomar und nur für den Besitzer lesbar (0600), da die Datei Gerätezugänge enthält.
      Writes atomically and readable for the owner only (0600), because the file holds device credentials."""
   p = _pfad()
   os.makedirs(os.path.dirname(p), exist_ok=True)
   tmp = p + ".neu"
   # Mac-App 0.9.2: die .neu-Datei gleich mit 0600 anlegen (bisher erst nach os.replace – kurz für andere lesbar)
   # Mac app 0.9.2: create the .neu file with 0600 right away (so far only after os.replace – briefly readable)
   fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
   try:
      os.fchmod(fd, 0o600)      # falls die Datei schon da war / in case the file already existed
   except (OSError, AttributeError):
      pass
   with os.fdopen(fd, "w", encoding="utf-8") as f:
      json.dump(d, f, ensure_ascii=False, indent=1)
   os.replace(tmp, p)
   try:
      os.chmod(p, 0o600)
   except OSError:
      pass
   _DATEI_CACHE.clear()


def geraet_neu(name):
   """Geräteschlüssel für ein Handy ohne Benutzer anlegen → Schlüssel (nur einmal im Klartext). / new device key."""
   s = secrets.token_urlsafe(24)
   with _SPERRE:
      d = _laden()
      d["geraete"].append(dict(id=secrets.token_hex(4), name=str(name or "Handy")[:60], hash=_h(s),
                               angelegt=_jetzt(), zuletzt=_jetzt()))
      _speichern(d)
   return s


def geraet_pruefen(schluessel):
   """True, wenn der Schlüssel zu einem gekoppelten Handy gehört. / key belongs to a paired phone."""
   if not schluessel or len(schluessel) < 20:
      return False
   h = _h(schluessel)
   d = _laden()
   for g in d["geraete"]:
      if hmac.compare_digest(g["hash"], h):
         jetzt = _jetzt()
         if g.get("zuletzt", "")[:16] != jetzt[:16]:       # höchstens einmal je Minute schreiben / ≤ 1/min
            with _SPERRE:
               g["zuletzt"] = jetzt
               try:
                  _speichern(d)
               except OSError:
                  pass
         return True
   return False


def geraete():
   return [{k: v for k, v in g.items() if k != "hash"} for g in _laden()["geraete"]]


def widerrufen(gid):
   """Entfernt ein gekoppeltes Gerät; True, wenn es eines gab. / removes a paired device; True if it existed."""
   with _SPERRE:
      d = _laden()
      n = len(d["geraete"])
      d["geraete"] = [g for g in d["geraete"] if g["id"] != gid]
      if len(d["geraete"]) == n:
         return False
      _speichern(d)
      return True


# ------------------------------------------------------------------ Darstellung / rendering
def svg(inhalt, modul=6):
   """DataMatrix als SVG (mit Ruhezone). / DataMatrix as SVG with quiet zone."""
   from . import datamatrix_mini
   m = datamatrix_mini.matrix(inhalt)
   rand = 2
   n = len(m) + 2 * rand
   teile = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" '
            'shape-rendering="crispEdges"><rect width="%d" height="%d" fill="#fff"/>' % (n, n, n * modul, n * modul, n, n)]
   for y, zeile in enumerate(m):
      for x, v in enumerate(zeile):
         if v:
            teile.append('<rect x="%d" y="%d" width="1" height="1"/>' % (x + rand, y + rand))
   teile.append("</svg>")
   return "".join(teile)
