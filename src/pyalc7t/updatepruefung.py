# -*- coding: utf-8 -*-
"""
updatepruefung.py – Mac-App 0.9.2: Updateprüfung über die öffentlichen GitHub-Releases (ohne Qt).
updatepruefung.py – Mac app 0.9.2: update check via the public GitHub releases (no Qt).

Lizenz / licence: GPL v2 oder später / GPL v2 or later.

DE: Grundsätze (Mathias' Regel „kein Netz ohne Einwilligung“):
    - Ab Werk AUS. Ohne gespeicherte Einwilligung stellt dieses Modul KEINE Netzanfrage – auch nicht bei
      „Jetzt prüfen“ (der Dialog fragt vorher).
    - Eine Prüfung ist EINE unangemeldete HTTPS-Anfrage an die GitHub-API (Liste der Releases). Es werden keine
      Daten über den Rechner, die Akkus oder die Geräte gesendet.
    - Programm, Android-App und jedes Anleitungs-PDF je Sprache sind einzeln einstellbar. Gefundenes wird nur
      GEMELDET; geladen wird erst nach Rückfrage (herunterladen()), installiert wird nie selbst.
    - Automatisch höchstens einmal je 24 Stunden (faellig()).
    - Die Android-App fragt nicht selbst im Internet nach: Sie erfährt über GET /api/v1/aktualisierung vom Mac,
      ob es eine neue App-Fassung gibt, und kann eine am Mac geladene APK abholen (Installation nur mit Bestätigung
      am Handy).
    - Für die Tests läßt sich die Adresse über die Umgebungsvariable AKKU_WERKZEUG_UPDATE_URL auf einen lokalen
      Testserver umbiegen (nie ins echte Netz in Tests).
EN: Principles ("no network without consent"): OFF by default; without stored consent this module makes NO network
    request. A check is ONE unauthenticated HTTPS request to the GitHub API (list of releases); no data about the
    computer, batteries or devices is sent. Program, Android app and every manual PDF per language can be chosen
    individually; findings are only REPORTED, downloading happens only after asking, nothing is ever installed
    automatically. Automatic checks at most once per 24 hours. The Android app learns about new versions from the
    Mac (GET /api/v1/aktualisierung). For tests the URL can be redirected to a local server via the environment
    variable AKKU_WERKZEUG_UPDATE_URL.

Datei „Aktualisierung.json“ im Datenordner / file "Aktualisierung.json" in the data folder:
    {"version": 1, "einwilligung": null|"2026-12-26T23:00:00", "automatisch": false,
     "teile": {"programm": true, "app": true, "bedienung_de": false, …},
     "letzte_pruefung": null|"…", "ergebnis": {…}, "geladen": {"app": "/Pfad/zur.apk", …}}
"""
from . import texte as T
import datetime
import json
import os
import re
import ssl
import threading
import urllib.parse
import urllib.request

# DE: Repository-Adresse (bestätigt am 26.12.2026).
# EN: repository address (confirmed on 26.12.2026).
REPO = T.kennung("8818freak/Akku-Werkzeug")
API_URL = "https://api.github.com/repos/%s/releases?per_page=10" % REPO
SEITE_URL = "https://github.com/%s/releases" % REPO
UMGEBUNG_URL = "AKKU_WERKZEUG_UPDATE_URL"          # nur für Tests / for tests only
ZEITLIMIT_S = 8
ABSTAND_S = 24 * 3600                               # automatisch höchstens täglich / automatic at most daily
# DE: Erlaubte Server für Downloads (GitHub liefert Assets über eine Weiterleitung auf seinen Objektspeicher).
# EN: allowed hosts for downloads (GitHub serves assets via a redirect to its object storage).
ERLAUBTE_HOSTS = ("github.com", "api.github.com", "objects.githubusercontent.com",
                  "release-assets.githubusercontent.com", "github-releases.githubusercontent.com")

# DE: Einstellbare Teile: Schlüssel → (Text DE, Text EN, Muster für den Asset-Namen, Vorgabe).
#     Asset-Namen ohne Leerzeichen (GitHub ersetzt Leerzeichen durch Punkte), z. B.
#     „Akku-Werkzeug-0.9.2-Bedienungsanleitung-DE.pdf“; die Anzeigenamen setzt das Release.
# EN: selectable parts: key → (German text, English text, asset name pattern, default). Asset names without
#     spaces (GitHub turns spaces into dots).
TEILE = (
   ("programm", T.t("c_updatepruefung.teil_programm", "de"), T.t("c_updatepruefung.teil_programm", "en"),
    None, True),
   ("app", T.t("c_updatepruefung.teil_app", "de"), T.t("c_updatepruefung.teil_app", "en"),
    r"\.apk$", True),
   ("bedienung_de", T.t("c_updatepruefung.teil_bedienung_de", "de"), T.t("c_updatepruefung.teil_bedienung_de", "en"),
    r"Bedienungsanleitung-DE\.pdf$", False),
   ("bedienung_en", T.t("c_updatepruefung.teil_bedienung_en", "de"), T.t("c_updatepruefung.teil_bedienung_en", "en"),
    r"Bedienungsanleitung-EN\.pdf$", False),
   ("einrichtung_de", T.t("c_updatepruefung.teil_einrichtung_de", "de"), T.t("c_updatepruefung.teil_einrichtung_de", "en"),
    r"Einrichtung-und-Verwaltung-DE\.pdf$", False),
   ("einrichtung_en", T.t("c_updatepruefung.teil_einrichtung_en", "de"), T.t("c_updatepruefung.teil_einrichtung_en", "en"),
    r"Einrichtung-und-Verwaltung-EN\.pdf$", False),
   ("schnittstellen_de", T.t("c_updatepruefung.teil_schnittstellen_de", "de"), T.t("c_updatepruefung.teil_schnittstellen_de", "en"),
    r"Schnittstellen-und-Treiber-DE\.pdf$", False),
   ("schnittstellen_en", T.t("c_updatepruefung.teil_schnittstellen_en", "de"), T.t("c_updatepruefung.teil_schnittstellen_en", "en"),
    r"Schnittstellen-und-Treiber-EN\.pdf$", False),
   ("kurz_de", T.t("c_updatepruefung.teil_kurz_de", "de"), T.t("c_updatepruefung.teil_kurz_de", "en"),
    r"Kurzbeschreibung-DE\.pdf$", False),
   ("kurz_en", T.t("c_updatepruefung.teil_kurz_en", "de"), T.t("c_updatepruefung.teil_kurz_en", "en"),
    r"Kurzbeschreibung-EN\.pdf$", False),
)
SCHLUESSEL = tuple(t[0] for t in TEILE)

_LOCK = threading.RLock()


# =========================================================================== Hilfen / helpers
def _datei():
   """Pfad der Einstellungsdatei im Datenordner. / path of the settings file in the data folder."""
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Aktualisierung.json")


def _jetzt():
   """Jetzt als ISO-Text ohne Sekundenbruchteile. / now as ISO text without fractions."""
   return datetime.datetime.now().replace(microsecond=0).isoformat()


def _leer():
   """Werkseinstellung: alles aus, keine Einwilligung. / factory default: everything off, no consent."""
   return {"version": 1, "einwilligung": None, "automatisch": False,
           "teile": {t[0]: t[4] for t in TEILE}, "letzte_pruefung": None, "ergebnis": None, "geladen": {}}


def lesen():
   """Einstellungen lesen (fehlende Schlüssel mit Werkseinstellung ergänzt).
      Reads the settings (missing keys filled with factory defaults)."""
   d = _leer()
   with _LOCK:
      try:
         with open(_datei(), encoding="utf-8") as f:
            x = json.load(f)
         if isinstance(x, dict):
            teile = dict(d["teile"])
            teile.update({k: bool(v) for k, v in (x.get("teile") or {}).items() if k in SCHLUESSEL})
            d.update({k: v for k, v in x.items() if k in d})
            d["teile"] = teile
            if not isinstance(d.get("geladen"), dict):
               d["geladen"] = {}
      except (OSError, ValueError):
         pass
   return d


def schreiben(d):
   """Schreibt atomar (erst *.neu, dann os.replace). / writes atomically (first *.neu, then os.replace)."""
   p = _datei()
   with _LOCK:
      os.makedirs(os.path.dirname(p), exist_ok=True)
      tmp = p + ".neu"
      with open(tmp, "w", encoding="utf-8") as f:
         json.dump(d, f, ensure_ascii=False, indent=1)
      os.replace(tmp, p)


def einwilligen(ja=True):
   """Einwilligung speichern (mit Datum) oder zurücknehmen; Zurücknehmen schaltet auch die Automatik aus.
      Stores consent (with date) or withdraws it; withdrawing also switches the automatic check off."""
   d = lesen()
   d["einwilligung"] = _jetzt() if ja else None
   if not ja:
      d["automatisch"] = False
   schreiben(d)
   return d


def einstellen(automatisch=None, teile=None):
   """Automatik und Teile setzen. Automatik einschalten geht nur mit Einwilligung (sonst ValueError).
      Sets automatic mode and parts. Switching the automatic check on requires consent (else ValueError)."""
   d = lesen()
   if automatisch is not None:
      if automatisch and not d.get("einwilligung"):
         raise ValueError("%s / %s" % T.beide("c_updatepruefung.einwilligung_fehlt"))
      d["automatisch"] = bool(automatisch)
   if teile:
      for k, v in teile.items():
         if k in SCHLUESSEL:
            d["teile"][k] = bool(v)
   schreiben(d)
   return d


def text(schluessel, sprache="de"):
   """Anzeigetext eines Teils in der Sprache. / display text of a part in the language."""
   for t in TEILE:
      if t[0] == schluessel:
         return t[1] if sprache == "de" else t[2]
   return schluessel


def fassung_tupel(v):
   """„v0.9.2“ → (0, 9, 2); fehlende Stellen zählen als 0, damit 0.9 == 0.9.0.
      "v0.9.2" → (0, 9, 2); missing places count as 0 so that 0.9 == 0.9.0."""
   z = [int(x) for x in re.findall(r"\d+", str(v or ""))][:4] or [0]
   return tuple(z + [0] * (4 - len(z)))


def neuer(a, b):
   """True, wenn Fassung a neuer als b ist. / True if version a is newer than b."""
   return fassung_tupel(a) > fassung_tupel(b)


def _ssl_kontext():
   """TLS-Kontext mit Zertifikaten: System; fehlen sie (python.org-Python auf dem Mac), /etc/ssl/cert.pem.
      TLS context with certificates: system store; if empty (python.org Python on macOS), /etc/ssl/cert.pem."""
   k = ssl.create_default_context()
   try:
      if not k.cert_store_stats().get("x509_ca") and os.path.exists("/etc/ssl/cert.pem"):
         k.load_verify_locations("/etc/ssl/cert.pem")
   except (ssl.SSLError, OSError):
      pass
   return k


def _adresse():
   """Abfrage-Adresse; in Tests über AKKU_WERKZEUG_UPDATE_URL umgebogen. / query URL; redirected in tests."""
   return os.environ.get(UMGEBUNG_URL) or API_URL


def _host_erlaubt(url):
   """Downloads nur von GitHub (bzw. vom Testserver der Umgebungsvariable).
      downloads only from GitHub (or the test server of the environment variable)."""
   u = urllib.parse.urlparse(url)
   test = os.environ.get(UMGEBUNG_URL)
   if test:
      t = urllib.parse.urlparse(test)
      if (u.scheme, u.hostname, u.port) == (t.scheme, t.hostname, t.port):
         return True
   return u.scheme == "https" and (u.hostname or "") in ERLAUBTE_HOSTS


def _holen(url, oeffnen=None):
   """Eine GET-Anfrage; liefert die Antwort als Bytes. / one GET request; returns the body as bytes."""
   r = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                            "User-Agent": "akku-werkzeug-update-check"})
   oe = oeffnen or (lambda req, timeout: urllib.request.urlopen(req, timeout=timeout, context=_ssl_kontext()))
   with oe(r, timeout=ZEITLIMIT_S) as a:
      return a.read(4 * 1024 * 1024)


# =========================================================================== Prüfen / check
def _auswerten(releases, eigene, teile):
   """Neuestes Release (ohne Entwürfe) gegen die eigene Fassung; je gewähltem Teil das passende Asset.
      newest release (no drafts) versus the own version; the matching asset per selected part."""
   gueltig = [r for r in releases if isinstance(r, dict) and not r.get("draft") and r.get("tag_name")]
   if not gueltig:
      return {"neueste": None, "neu": False, "seite": SEITE_URL, "teile": []}
   bestes = max(gueltig, key=lambda r: fassung_tupel(r.get("tag_name")))
   fassung = str(bestes.get("tag_name")).lstrip("vV")
   assets = [a for a in (bestes.get("assets") or []) if isinstance(a, dict) and a.get("name")]
   gefunden = []
   if neuer(fassung, eigene):
      from . import plattform
      for k, _de, _en, muster, _v in TEILE:
         if not teile.get(k):
            continue
         if k == "programm":
            # DE: Programmpaket passend zum System: Mac → .dmg, Windows → Win.zip, Raspberry-Pi-Paket (mit
            #     Aktualisierungshelfer, Mac-App 0.9.3) → „… Pi.akkuupdate“, sonst Quelltext-Seite.
            # EN: program package matching the OS: Mac → .dmg, Windows → Win.zip, Raspberry Pi package (with the
            #     update helper, 0.9.3) → "… Pi.akkuupdate", otherwise the release page.
            from . import piaktualisierung
            muster = r"Mac\.dmg$" if plattform.ist_mac() else (r"Win\.zip$" if plattform.ist_windows() else None)
            if piaktualisierung.helfer_da():
               muster = piaktualisierung.ASSET_MUSTER
            if muster is None:
               gefunden.append({"teil": k, "name": "", "url": bestes.get("html_url") or SEITE_URL, "groesse": 0})
               continue
         for a in assets:
            if re.search(muster, a["name"]):
               gefunden.append({"teil": k, "name": a["name"], "url": a.get("browser_download_url") or "",
                                "groesse": int(a.get("size") or 0)})
               break
   return {"neueste": fassung, "neu": neuer(fassung, eigene), "seite": bestes.get("html_url") or SEITE_URL,
           "vorabversion": bool(bestes.get("prerelease")), "teile": gefunden}


def pruefen(oeffnen=None):
   """Fragt EINMAL die Release-Liste ab (nur mit Einwilligung) und speichert das Ergebnis.
      Liefert {"ok", "fehler", "neueste", "neu", "teile", …}. Wirft nie; Fehler stehen in "fehler".
      Queries the release list ONCE (only with consent) and stores the result. Never raises."""
   from .alccore import MAC_VERSION
   d = lesen()
   if not d.get("einwilligung"):
      return {"ok": False, "fehler": "%s / %s" % T.beide("c_updatepruefung.keine_einwilligung"), "neu": False, "teile": []}
   try:
      roh = _holen(_adresse(), oeffnen)
      releases = json.loads(roh.decode("utf-8"))
      if isinstance(releases, dict):          # /releases/latest liefert ein Objekt / returns one object
         releases = [releases]
      erg = dict(_auswerten(releases, MAC_VERSION, d["teile"]), ok=True, fehler=None)
   except Exception as e:                     # noqa: BLE001 – darf das Programm nie stören / never disturb
      erg = {"ok": False, "fehler": "%s" % (e.__class__.__name__ if not str(e) else str(e)[:200]),
             "neu": False, "teile": []}
   erg["geprueft"] = _jetzt()
   erg["eigene"] = MAC_VERSION
   d = lesen()
   d["letzte_pruefung"] = erg["geprueft"]
   d["ergebnis"] = erg
   schreiben(d)
   return erg


def faellig(jetzt=None):
   """True, wenn automatisch geprüft werden soll (Automatik an, Einwilligung da, letzte Prüfung > 24 h).
      True if an automatic check is due (automatic on, consent given, last check older than 24 h)."""
   d = lesen()
   if not (d.get("automatisch") and d.get("einwilligung")):
      return False
   letzte = d.get("letzte_pruefung")
   if not letzte:
      return True
   try:
      alt = datetime.datetime.fromisoformat(letzte)
   except ValueError:
      return True
   return ((jetzt or datetime.datetime.now()) - alt).total_seconds() >= ABSTAND_S


# =========================================================================== Laden / download
def herunterladen(eintrag, ordner, oeffnen=None, fortschritt=None):
   """Lädt EIN gefundenes Asset (Eintrag aus ergebnis["teile"]) nach Rückfrage in den Ordner.
      Prüft Server und Größe; schreibt erst *.teil, dann umbenennen. Liefert den Pfad.
      Downloads ONE found asset (entry of ergebnis["teile"]) into the folder after the user agreed.
      Checks host and size; writes *.teil first, then renames. Returns the path."""
   d = lesen()
   if not d.get("einwilligung"):
      raise PermissionError("%s / %s" % T.beide("c_updatepruefung.keine_einwilligung"))
   url, name = eintrag.get("url") or "", os.path.basename(eintrag.get("name") or "")
   if not name or not _host_erlaubt(url):
      raise ValueError("%s / %s: %s" % (T.beide("c_updatepruefung.adresse_nicht_erlaubt") + (url,)))
   os.makedirs(ordner, exist_ok=True)
   ziel = os.path.join(ordner, name)
   tmp = ziel + ".teil"
   r = urllib.request.Request(url, headers={"User-Agent": "akku-werkzeug-update-check",
                                            "Accept": "application/octet-stream"})
   oe = oeffnen or (lambda req, timeout: urllib.request.urlopen(req, timeout=timeout, context=_ssl_kontext()))
   n = 0
   with oe(r, timeout=60) as a, open(tmp, "wb") as f:
      # DE: Nach einer Weiterleitung muß auch das Ziel ein erlaubter Server sein.
      # EN: after a redirect the final host must be allowed as well.
      end_url = a.geturl() if hasattr(a, "geturl") else url
      if not _host_erlaubt(end_url):
         raise ValueError("%s / %s: %s" % (T.beide("c_updatepruefung.weiterleitung_nicht_erlaubt") + (end_url,)))
      while True:
         b = a.read(65536)
         if not b:
            break
         n += len(b)
         if n > 400 * 1024 * 1024:
            raise ValueError("%s / %s" % T.beide("c_updatepruefung.datei_zu_gross"))
         f.write(b)
         if fortschritt:
            fortschritt(n, eintrag.get("groesse") or 0)
   soll = int(eintrag.get("groesse") or 0)
   if soll and n != soll:
      os.remove(tmp)
      raise ValueError("%s / %s (%d != %d)" % (T.beide("c_updatepruefung.groesse_stimmt_nicht") + (n, soll)))
   os.replace(tmp, ziel)
   d = lesen()
   d["geladen"][eintrag.get("teil") or name] = ziel
   schreiben(d)
   return ziel


# =========================================================================== Schnittstelle / API
def api_stand(app_fassung=""):
   """Antwort für GET /api/v1/aktualisierung – nur der gespeicherte Stand, NIE eine Netzanfrage.
      Answer for GET /api/v1/aktualisierung – only the stored state, NEVER a network request."""
   from .alccore import MAC_VERSION
   d = lesen()
   e = d.get("ergebnis") or {}
   app = next((t for t in e.get("teile") or [] if t.get("teil") == "app"), None)
   apk = (d.get("geladen") or {}).get("app") or ""
   apk_da = bool(apk and os.path.isfile(apk) and app and os.path.basename(apk) == app.get("name"))
   app_neu = bool(app and e.get("neueste") and (not app_fassung or neuer(e.get("neueste"), app_fassung)))
   return {"eingeschaltet": bool(d.get("einwilligung") and d.get("automatisch")),
           "geprueft": d.get("letzte_pruefung"), "programm": MAC_VERSION,
           "neueste": e.get("neueste"), "neu": bool(e.get("neu")), "seite": e.get("seite"),
           "app": {"neu": app_neu, "fassung": e.get("neueste") if app else None, "apk": apk_da,
                   "groesse": os.path.getsize(apk) if apk_da else 0}}


def apk_pfad():
   """Pfad der am Mac geladenen APK (oder None), nur wenn sie zum letzten Ergebnis paßt.
      path of the APK downloaded on the Mac (or None), only if it matches the last result."""
   return (lesen().get("geladen") or {}).get("app") if api_stand()["app"]["apk"] else None
