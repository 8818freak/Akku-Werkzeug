# -*- coding: utf-8 -*-
# Mac-App 0.4.0: kleine HTTP/JSON-Schnittstelle mit eingebauter Webseite – ohne Qt, ohne Fremdbibliotheken.
# Mac app 0.4.0: small HTTP/JSON interface with a built-in web page – no Qt, no third-party libraries.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Lauscht auf 127.0.0.1 (heimnetz = true: alle Adressen). Jede /api-Anfrage braucht das Token:
# „Authorization: Bearer <token>“, „X-Token: <token>“ oder „?token=<token>“ (für Geräte, die nur eine URL aufrufen
# können, z. B. AGFEO-HTTP-Ausgänge). Die Webseite selbst („/“) enthält keine Daten; sie fragt das Token ab.
#
# Stabile, versionierte Schnittstelle /api/v1 (die Kurzform /api/… bleibt gleichbedeutend). Antworten sind JSON;
# neue Felder können hinzukommen, bestehende ändern ihre Bedeutung innerhalb von v1 nicht.
# stable versioned interface /api/v1 (short form /api/… is equivalent); fields may be added, never changed in v1.
#   GET  /api/v1/info                   Version, API-Stand, Fähigkeiten (steuern, webseite) / version and features
#   GET  /api/v1/status                 Abbild aller Geräte und Kanäle / snapshot
#     seit/since 0.9.4: geraete[].merkmale [{schluessel, name, wert, wert_text, wirksam, sicherheitsrelevant, quelle,
#     seite, art}] (Merkmalskatalog, nur ergänzt / feature catalogue, added only)
#   GET  /api/v1/geraet/<g>             ein Gerät / one device
#   GET  /api/v1/kurve/<g>/<k>          Meßpunkte (ausgedünnt): [[s, V, A], …] / thinned points
#                                       ?achse=1 (ab 0.9.2): {"punkte": […], "achse": {u_min, u_max, umax, umin, …}}
#   GET  /api/v1/scan?text=<inhalt>     gescannten Inhalt auflösen (QR akkuwerkzeug://akku/<Nr>, alte Schemata,
#                                       Akkunummer, EAN/GTIN der Vorlagen) / resolve scanned content
#   POST /api/v1/<g>/k<n>/start|stopp   Steuern (nur wenn erlaubt und freigegeben); GET ebenso für reine URL-Aufrufe
#   GET  /api/v1/statuscodes            Tabelle der Zahlcodes / table of numeric codes
#   GET  /api/v1/erinnerungen           fällige (und bald fällige) Erinnerungen: Lagerladung, Pflege, Formierung,
#                                       Kapazitätstest, Selbstentladung, Alterung (ab 0.4.1; ?bald=0 nur fällige)
#   GET  /api/v1/drucker                eingerichtete Drucker (lpstat), nur mit Recht „drucken“ (ab 0.6.0)
#   Ab 0.6.0 im Dienst mit Einrichtung (Paßwort statt Token, nur Heimnetz): /einrichtung, /kiosk,
#   GET /api/v1/einrichtung/stand, POST /api/v1/anmelden, /api/v1/einrichtung/… (siehe einrichtung.py)
#   Ab 0.7.0 / from 0.7.0 (Ladelotse, Erstaufnahme, Gastakkus – siehe Schnittstellenanleitung):
#   GET  /api/v1/lotse/einstellungen | lotse/vorschlag?akku=<Nr>&zweck=<z> | lotse/plaene | lotse/meldungen
#   POST /api/v1/lotse/pruefen | lotse/start (bestaetigt: true) | lotse/warten | lotse/plan_entfernen
#     lotse/start seit/since 0.9.3.1: [plan_konflikt_bestaetigt] → Antwort/answer evtl. code "plan_konflikt", rueckfrage,
#     konflikte bzw./or partner_beendet, entnehmen
#   GET/POST /api/v1/lotse/erstaufnahme ; GET gast/liste, gast/papierkorb ; POST gast/anlegen|uebernehmen|entfernen|
#   wiederherstellen (Recht „akkus“)
#   POST /api/v1/etikett                {"akkus": ["12", …], "drucker": "<Name>", "vorlage": "<Medium>"|{…},
#                                        "kopien": 1} – Etiketten ohne Bildschirm drucken, nur mit Recht „drucken“
#                                        0.9.2: "ungerade": "sammeln", "sofort": true (Gesammelte gleich mitdrucken);
#                                        Antwort "stand": [{medium, wartend, plaetze}] („1 von 2 gesammelt“)
#                                        0.9.4: "drucker": "auto" (je Etikettenart), "rueckfrage": true → 409 code
#                                        "rolle_wechseln" + "rueckfragen"; "wechsel": {"Drucker|Rolle": "gewechselt"|
#                                        "ignorieren"|"abbrechen"}; Antwort zusätzlich "drucker_auftraege", "hinweise"
#                                        0.9.4 Schritt 7: Antwort zusätzlich "hinweis_id" (409) bzw. "hinweis_ids";
#                                        Anfrage optional "hinweis_id" (beantwortete Rückfrage schließen)
#   GET  /api/v1/etikett/hinweise[?alle=1&grenze=100]   (ab 0.9.4) zentrale Hinweisliste „Etiketten“: offen,
#                                        rueckfragen, fehler, hinweise [{id, zeit, art, zustand, text, rueckfragen …}]
#   POST /api/v1/etikett/hinweis_antwort {"id", "antwort": "ok"|"gewechselt"|"ignorieren"|"abbrechen", "frage"?}
#                                        Rückfrage beantworten → wartender Druck läuft weiter bzw. wird verworfen
#   POST /api/v1/etikett/hinweise_bestaetigen {"ids": [..]} | {"alle": true}   Hinweise/Fehler bestätigen
#                                        (alle drei: Recht „drucken“, auch Rolle „Einfach“) / right "drucken"
#   GET/POST /api/v1/etikett/einstellungen   (ab 0.9.4) Etikettenwahl, Tabelle je Bauform, Rollen je Drucker,
#                                        „Nummer immer“ – lesen: Recht „drucken“, ändern: zusätzlich „einstellungen“
#   Ab 0.8.5 / from 0.8.5:
#   GET  /api/v1/akkus?suche=&gast=0|1|nur&ausgemustert=0|1&typ=&grenze=&ab=   Akkuliste / battery list
#   GET  /api/v1/meldungen?seit=&geraet=&warten=<s>   Long-Poll (höchstens 55 s) / long poll (at most 55 s)
#   Englische Texte mit „Accept-Language: en“ oder ?lang=en / English texts with Accept-Language: en or ?lang=en
#   Lotse-Vorschlag mit „programmiert“ und „einstellen“ (was am Gerät einzustellen ist, wenn der Dienst nicht
#   selbst programmiert) / pilot suggestion with "programmiert" and "einstellen" (what to set on the device)
#   Benutzeranmeldung auch im Desktop-Programm (Schnittstellen → HTTP, ab Werk aus) / user sign-in in the desktop app
#   Ab 0.8.6 / from 0.8.6 (Geräte merken / remember devices):
#   GET  /api/v1/geraete                eingerichtete und gemerkte Ladegeräte mit Merk-Status / chargers with status
#   POST /api/v1/geraete/merken {"geraet": "g2"|"m…", "merken": "eigen"|"leih", "name"?}   Recht „einstellungen“
#   POST /api/v1/geraete/vergessen {"geraet": …} ; POST /api/v1/geraete/einstellungen {"ausgeschaltete_anbieten"}
#   Lotse-Vorschlag mit nicht_verbunden_besser, aufforderung(_en); lotse/warten mit "verbindung": true
#   POST /api/v1/lotse/abbrechen {"akku", "stoppen": true|false}   begonnenen Vorgang abbrechen / abort a process
#   Ab 0.8.9 / from 0.8.9:
#   GET  /api/v1/auswertung/lauf?…&y=p|e|ri   berechnete Kurven (Leistung W, Energie Wh, Ri mΩ) / computed curves
#   GET  /api/v1/auswertung/csv?vorgang=…&berechnet=1   CSV mit berechneten Spalten / CSV with computed columns
#   POST /api/v1/auswertung/beschneiden {"vorgang", "von_s", "bis_s"?, "start"?}   Recht „akkus“, Original bleibt
#   POST /api/v1/auswertung/zuruecksetzen {"vorgang"}   zurück auf das Original / back to the original
#   Ab 0.9.2 / from 0.9.2:
#   GET  /api/v1/ueber                  Dank und Ursprung, Beta-Hinweis, Prüfstand je Ladegerät / about content
#   GET  /api/v1/aktualisierung?app=<fassung>   letzter Stand der Updateprüfung (nie eine eigene Netzanfrage)
#                                       / last state of the update check (never a network request of its own)
#   GET  /api/v1/aktualisierung/app.apk am Mac geladene App-Fassung (404, wenn keine) / APK downloaded on the Mac
#   POST /api/v1/geraete/<g>/name {"anzeigename", "ort", "kanalnamen": {"1": "…"}}   eigener Name, Aufstellort,
#        Kanalnamen (Recht „steuern“; Token nur mit Schalter „steuern“) / own name, location, channel names
#   Geräte-, Zustands- und Geräteantworten zusätzlich mit anzeigename, ort, kanalnamen, anzeige, anzeige_zeile1,
#   anzeige_zeile2, hersteller, firmware (Kanäle: kanalname, kanal_anzeige) / additional display fields
#   Ab 0.9.3 / from 0.9.3:
#   Paßwortrichtlinie: einrichtung/stand, ich und benutzer liefern "passwortregeln" {laenge, ziffer, sonderzeichen,
#   gross_klein, hart, text}; POST benutzer/passwortregeln (Recht „benutzer“). Paßwort setzen (einrichtung/passwort,
#   ich/passwort, benutzer/anlegen|aendern) bei Verstoß: 400 mit code "passwort_warnung" (rueckfrage: true → mit
#   "trotzdem": true erneut senden) bzw. "passwort_regel" (hart, abgelehnt, mit Grund).
#   Benutzeranmeldung aus (Programm): POST anmelden → 403 code "benutzeranmeldung_aus"; einrichtung/stand ohne Token
#   mit benutzeranmeldung: false. / password policy, warn code + retry with "trotzdem"; sign-in off → 403.
#   GET  /api/v1/zugaenge               alle Zugänge (Kopplungen, Sitzungen, Token-Zugriffe), Recht „benutzer“
#   POST /api/v1/zugaenge/entziehen {"art": "kopplung"|"sitzung", "id"} ; POST zugaenge/token_neu {"bestaetigt": true}
#        (zusätzlich Recht „einstellungen“) / all accesses, revoke, create a new token
#   Rolle „Einfach“ (ab 0.9.3) / role "Simple" (from 0.9.3): ich und ich/sprache liefern "einfach": true|false.
#   Einfach-Benutzer bekommen 403 code "einfach" auf allem außer der Freigabeliste in einfach.py (Status, Ladelotse mit
#   dessen Programm, eigene Pläne abbrechen, Etikett, eigenes Konto). / simple users get 403 except the allow list.
#   GET  /api/v1/einfach/stand          Kanalkacheln mit Ampel (aus/frei/laeuft/fertig/problem), Symbol, Text,
#                                       Handlungsanweisung, Zusatzhinweis aus dem Kanal; eigene Pläne / tiles + plans
#   GET  /api/v1/einfach/vorschlag?akku=<Scan>   ein Kanal mit dem Programm des Lotsen, kurze Texte / one channel
#   POST /api/v1/einfach/start {akku, geraet, kanal[, plan_konflikt_bestaetigt]}   Spannung prüfen, dann Start wie lotse/start / check, then start
#   POST /api/v1/einfach/quittieren {geraet, kanal}    „Akku fertig – herausnehmen“ bestätigen / acknowledge "remove"

#   Ab 0.9.4 / from 0.9.4 (Handeingabe / manual entry, handeingabe.py):
#   GET  /api/v1/hand/geraete           Geräte für die Handeingabe (Treiber + Gerätebeschreibungen ohne Protokoll) mit
#                                       Programmen (Anzeige, Gerätename, endwert), Merkmalen, Ri-Verpolhinweis
#   GET  /api/v1/hand/vorgaenge?akku=<Nr>[&nur_hand=1]   Vorgänge mit Herkunft (geraet|hand) und Handfeldern
#   POST /api/v1/hand/vorgang {akku, treiber, programm, ende, start?, kanal?, geladen_mah?, entladen_mah?, aus_voll?,
#                             spannung_v?, strom_a?, bemerkung?, nur_pruefen?}   Recht „akkus“; Antwort warnungen
#   GET  /api/v1/hand/ri?akku=<Nr>      Innenwiderstand von Hand (Vierleiter), getrennt von Schätzwerten; anstieg
#   POST /api/v1/hand/ri {akku, mohm, treiber?, strom_a?, ladezustand (voll|halb|leer|unbekannt), temp_c?, zeit?,
#                         bemerkung?, nur_pruefen?}   Antwort mit verpol_ri {text, deutlich}; POST hand/ri_loeschen {id}
#   GET  /api/v1/hand/lotse?akku=&treiber=&zweck=[&kanal=]   Ladelotse ohne Steuerung: {ok, programm, einstellen,
#                                       ilad, ientl, dauer_s, hinweise} – „am Gerät einstellen: …“
#   GET  /api/v1/hand/eigene            eigene Geräte (handgeraete, steuerbare); POST hand/eigene {treiber, eigen}
#   GET  /api/v1/hand/funktion?schluessel=&chemie=   eigene Geräte mit dieser Funktion, steuerbare zuerst
#   GET  /api/v1/hand/offen[?akku=]     am Gerät gestartete, noch nicht eingetragene Vorgänge (Ladelotse ohne Steuerung)
#   POST /api/v1/hand/offen_anlegen {akku, treiber, programm, kanal?, start?, dauer_min?, erinnern?, strom_a?}
#   POST /api/v1/hand/offen_beenden {id, ende?, geladen_mah?, entladen_mah?, aus_voll?, spannung_v?, verwerfen?}
#   POST /api/v1/lotse/erstaufnahme mit ri_mohm: zusätzlich Ri-Vorgang, neues Antwortfeld „ri_vorgang“

API_VERSION = 1

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import hmac
import json
import os
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# DE: Mac-App 0.9.3 (Annahme): Zeitgrenzen je Verbindung. Ein Gegenüber, das verbindet und dann nichts (oder nur
#     halb) schickt, hält höchstens seinen eigenen Faden so lange auf – nie die Annahme neuer Verbindungen.
#     ZEIT_HANDSCHLAG gilt für den TLS-Handschlag, ZEIT_LESEN für jedes einzelne Lesen/Schreiben danach (Long-Polls
#     warten im Server, nicht im Socket, und sind davon nicht betroffen). WARTESCHLANGE: Länge der Annahme-
#     Warteschlange (Vorgabe von Python: 5 – zu knapp, wenn z. B. eine Firewall Verbindungen zurückhält).
# EN: 0.9.3 (accept): per-connection time limits. A peer that connects and then sends nothing (or only half) holds at
#     most its own thread that long – never the acceptance of new connections. ZEIT_HANDSCHLAG is for the TLS
#     handshake, ZEIT_LESEN for every single read/write afterwards (long polls wait in the server, not in the socket).
#     WARTESCHLANGE: length of the accept queue (Python's default 5 is too short, e.g. when a firewall holds
#     connections back).
ZEIT_HANDSCHLAG = 15.0
ZEIT_LESEN = 30.0
ZEIT_ANNAHME = 1.0
WARTESCHLANGE = 64
from . import texte as T
from . import zustand as Z


# Mac-App 0.9.3.1: Zwischenspeicher für /texte.json je (Sprache, englisch) → (Katalogobjekt, fertige Bytes)
# cache for /texte.json per (language, english) → (catalogue object, finished bytes)
_TEXTE_JSON = {}
_TEXTE_JSON_LOCK = threading.Lock()

class _Handler(BaseHTTPRequestHandler):
   server_version = "AkkuWerkzeug"
   sys_version = ""

   def setup(self):
      """Zeitgrenze je Verbindung setzen (zur Laufzeit gelesen, damit Tests sie verkürzen können).
      set the per-connection time limit (read at run time so tests can shorten it)."""
      self.timeout = ZEIT_LESEN
      super().setup()

   def handle(self):
      """Wie BaseHTTPRequestHandler, aber Zeitüberschreitung und abgebrochene Verbindungen still beenden.
      like BaseHTTPRequestHandler, but end quietly on time-outs and dropped connections."""
      try:
         super().handle()
      except (TimeoutError, ConnectionError):
         self.close_connection = True

   def log_message(self, fmt, *args):         # keine Ausgabe auf stderr / no stderr output
      pass

   # ------------------------------------------------------------------ Hilfen / helpers
   _en = False                 # Mac-App 0.8.5: englische Antworttexte / English answer texts
   _sp = "de"                  # Mac-App 0.9.1: Sprachcode (de, en, …); _en = nicht Deutsch / language code

   def _senden(self, code, daten, art="application/json; charset=utf-8"):
      """Antwort senden: dict als JSON (bei anderer Sprache übersetzt), nie zwischenspeichern (no-store).
         Send the answer: dict as JSON (translated for other languages), never cached (no-store)."""
      if self._en and isinstance(daten, dict):
         from . import api_texte as AT
         daten = AT.antwort_en(daten)
      roh = daten if isinstance(daten, bytes) else json.dumps(daten, ensure_ascii=False).encode("utf-8")
      self.send_response(code)
      self.send_header("Content-Type", art)
      self.send_header("Content-Length", str(len(roh)))
      self.send_header("Cache-Control", "no-store")
      if art.startswith("application/json"):
         self.send_header("Content-Language", self._sp)
         self.send_header("Vary", "Accept-Language")
      if getattr(self, "_dateiname", ""):            # Mac-App 0.8.10: PDF-Download / PDF download
         self.send_header("Content-Disposition", "inline; filename*=UTF-8''%s" % urllib.parse.quote(self._dateiname))
      self.send_header("X-Content-Type-Options", "nosniff")
      self.send_header("Referrer-Policy", "no-referrer")
      if art.startswith("text/html"):
         self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob: mediastream:")
      self.end_headers()
      if self.command != "HEAD":
         self.wfile.write(roh)
      self._fertig = True

   _body = b""

   def _token_ok(self, q):
      """Zugang prüfen: Benutzersitzung, dann Token (zeitkonstanter Vergleich gegen Timing-Angriffe), dann per Code
         gekoppeltes Handy. Ein Token unter 12 Zeichen gilt nie.
         Check access: user session, then token (constant-time compare against timing attacks), then a phone paired
         by code. A token shorter than 12 characters never counts."""
      soll = self.server.cfg.get("token") or ""
      if len(soll) < 12:
         return False
      ist = ""
      a = self.headers.get("Authorization", "")
      if a.lower().startswith("bearer "):
         ist = a[7:].strip()
      ist = ist or self.headers.get("X-Token", "") or (q.get("token") or [""])[0]
      e = self.server.einrichtung
      self._sitzung = None
      adr = self.client_address[0]
      if e is not None and ist:
         s = e.konto.sitzung(ist, adr)              # Mac-App 0.9.3: mit Adresse / with address
         if s:
            self._sitzung = s
            return True
      if hmac.compare_digest(ist.encode("utf-8"), soll.encode("utf-8")):
         # Mac-App 0.9.3: Token-Zugriff vermerken (Adresse, Programmkennung, Zeit – nie das Token)
         # 0.9.3: note the token access (address, user agent, time – never the token)
         from . import zugriffe
         zugriffe.vermerken(adr, self.headers.get("User-Agent", ""))
         return True
      # Mac-App 0.8.6: per Code gekoppeltes Handy ohne Benutzer – Rechte wie das Token
      # 0.8.6: phone paired by code without user – same rights as the token
      from . import kopplung
      return kopplung.geraet_pruefen(ist, adr)

   _sitzung = None

   def _benutzer(self):
      """Angemeldeter Benutzer oder "" (Maschinenzugang per Token). / signed-in user or "" (token)."""
      return (self._sitzung or {}).get("benutzer", "")

   def _darf(self, recht):
      """Mac-App 0.6.0: Recht des Aufrufers. Maschinenzugang (Token) darf lesen, steuern, drucken (jeweils wie in den
      Schnittstellen-Einstellungen erlaubt), aber weder einrichten noch Benutzer verwalten. Angemeldete Benutzer nach
      Rolle/Einzelrechten – die Schalter „steuern“/„drucken“ der Schnittstelle gelten zusätzlich.
      caller's right: token = read/control/print (as configured), never setup/users; users by role + switches."""
      e = self.server.einrichtung
      if self._sitzung is None or e is None:
         # Mac-App 0.8.8: Akkus anlegen mit dem Token nur mit eingeschaltetem Schalter „akkus“
         # 0.8.8: creating batteries with the token only with the "akkus" switch on
         return recht in ("lesen", "steuern", "drucken") or (recht == "akkus" and bool(self.server.cfg.get("akkus")))
      return recht in e.konto.rechte(self._benutzer())

   def _einfach(self):
      """Mac-App 0.9.3: angemeldeter Benutzer mit Rolle „Einfach“? / signed-in user with the role "Simple"?"""
      e = self.server.einrichtung
      return bool(self._sitzung) and e is not None and e.konto.einfach(self._benutzer())

   def _einfach_gesperrt(self):
      """Mac-App 0.9.3: 403 für Einfach-Benutzer mit Kennung „einfach“ und kurzer Erklärung.
      0.9.3: 403 for simple users with code "einfach" and a short explanation."""
      return self._senden(403, {"ok": False, "code": "einfach", "meldung": T.t("einfach.nicht_erlaubt", self._sp)})

   def _json(self):
      """Anfrage-Körper als JSON (leer = {}); ungültig → ValueError. / request body as JSON (empty = {});
         invalid → ValueError."""
      try:
         d = json.loads(self._body or b"{}")
      except ValueError:
         raise ValueError(T.KText("c_api_texte.ungueltiges_json"))
      return d

   def _schluessel(self, q):
      a = self.headers.get("Authorization", "")
      return a[7:].strip() if a.lower().startswith("bearer ") else (self.headers.get("X-Token", "") or "")

   def _einrichtung(self, methode, rest, q):
      """Mac-App 0.6.0: Anmeldung und Einrichtung im Dienst; None = nicht zuständig. / login and setup; None = not mine."""
      e = self.server.einrichtung
      adr = self.client_address[0]
      try:
         if rest == ["einrichtung", "stand"]:
            # Mac-App 0.9.3: Regeln vor der Eingabe zeigen; Zustand der Benutzeranmeldung / rules before input
            st = dict(e.stand())
            st.update(passwortregeln=self._regeln(e), benutzeranmeldung=self._benutzeranmeldung_an())
            return self._senden(200, st)
         if rest == ["anmelden"] and methode == "POST":
            if not self._benutzeranmeldung_an():               # Mac-App 0.9.3: Schalter durchsetzen / enforce
               return self._anmeldung_aus()
            d = self._json()
            s = e.konto.anmelden(str(d.get("benutzer") or ""), str(d.get("passwort") or ""), adr,
                                 d.get("name") or self.headers.get("User-Agent", "")[:60], bool(d.get("dauerhaft")))
            return self._senden(200, {"ok": True, "schluessel": s})
         # Mac-App 0.8.5: im Desktop-Programm nur Anmeldung, Konto und Benutzer – keine Einrichtung über den Browser
         # 0.8.5: in the desktop program only sign-in, account and users – no browser setup
         if getattr(e, "nur_anmeldung", False) and rest[:1] == ["einrichtung"]:
            if rest == ["einrichtung", "passwort"]:
               return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.benutzer_werden_im_desktop_programm", self._sp)})
            return self._senden(404, {"ok": False, "meldung": T.t("c_api_texte.im_desktop_programm_nicht_verfuegbar", self._sp)})
         if rest == ["einrichtung", "passwort"] and methode == "POST" and not e.konto.hat_passwort():
            d = self._json()
            name = str(d.get("benutzer") or "admin").strip()
            e.passwort_erst(str(d.get("passwort") or ""), name, trotzdem=bool(d.get("trotzdem")))
            s = e.konto.anmelden(name, str(d.get("passwort")), adr, T.t("w_einr.titel", "de"), False)
            return self._senden(200, {"ok": True, "schluessel": s, "meldung": T.t("c_api_texte.m_verwalter_angelegt", self._sp) % name})
         if rest[:1] not in (["einrichtung"], ["abmelden"], ["ich"], ["benutzer"], ["zugaenge"]):
            return None
         if not e.konto.hat_passwort():
            return self._senden(401, {"ok": False, "meldung": T.t("c_api_texte.zuerst_den_ersten_benutzer_anlegen", self._sp)})
         if not self._token_ok(q):
            return self._senden(401, {"ok": False, "meldung": T.t("web.bitte_anmelden", self._sp)})
         eigen = self._sitzung
         self._sprache_benutzer(q)                 # Mac-App 0.8.10
         # Mac-App 0.9.3: Rolle „Einfach“ – nur eigenes Konto (Sprache, Paßwort, Abmelden) / role "Simple": own account
         from . import einfach as EF
         if self._einfach() and not EF.erlaubt(methode, rest):
            return self._einfach_gesperrt()
         if rest == ["abmelden"] and methode == "POST":
            if eigen:
               e.konto.widerrufen(eigen["id"])
            return self._senden(200, {"ok": True, "meldung": T.t("c_api_texte.abgemeldet", self._sp)})
         if rest[:1] == ["ich"]:
            return self._ich(e, eigen, methode, rest[1:])
         if rest[:1] == ["benutzer"]:
            return self._benutzerverwaltung(e, eigen, methode, rest[1:])
         if rest[:1] == ["zugaenge"]:                     # Mac-App 0.9.3
            return self._zugaenge(e, methode, rest[1:])
         r = rest[1:]
         # Mac-App 0.9.3: alles unter einrichtung/aktualisierung/… (Stand, Einspielen, Rückweg, Updatesuche) nur mit
         # dem Recht „aktualisieren“ / 0.9.3: everything below einrichtung/aktualisierung/… needs "aktualisieren"
         if r[:1] == ["aktualisierung"]:
            if not self._darf("aktualisieren"):
               return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.recht_aktualisierung_einspielen_fehlt", self._sp)})
         elif not self._darf("einstellungen"):
            return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.recht_einrichten_fehlt", self._sp)})
         if methode == "GET":
            if r == ["konfig"]:
               return self._senden(200, e.konfig_anzeigen())
            if r == ["suche"]:
               return self._senden(200, e.suche(self._sp))
            if r == ["netz"]:
               return self._senden(200, e.netz())
            if r == ["sitzungen"]:
               return self._senden(200, {"sitzungen": e.konto.sitzungen(), "eigene": eigen["id"] if eigen else ""})
            if r == ["aktualisierung", "stand"]:
               return self._senden(200, e.aktualisierung_stand(self._sp))
            return self._senden(404, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})
         if methode != "POST":
            return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post", self._sp)})
         if r == ["aktualisierung"]:
            n = int(self.headers.get("Content-Length") or 0)
            self._body_gelesen = True
            return self._senden(200, e.aktualisierung_annehmen(self.rfile, n, self._sp))
         d = self._json()
         if r[:1] == ["aktualisierung"]:
            # Mac-App 0.9.3: Einspielen/Rückweg schreiben nur einen Auftrag für den root-Helfer; die Updatesuche
            # fragt nur mit Einwilligung im Netz nach / 0.9.3: install/roll-back only write an order for the root
            # helper; the update search goes online only with consent
            wer = self._benutzer() or T.kennung("Token")
            if r == ["aktualisierung", "einspielen"]:
               return self._senden(200, e.aktualisierung_einspielen(wer, self._sp))
            if r == ["aktualisierung", "verwerfen"]:
               return self._senden(200, e.aktualisierung_verwerfen(self._sp))
            if r == ["aktualisierung", "vormerkung_abbrechen"]:          # Mac-App 0.9.3
               return self._senden(200, e.vormerkung_abbrechen(self._sp))
            if r == ["aktualisierung", "zurueck"]:
               return self._senden(200, e.aktualisierung_zurueck(d.get("sicherung"), wer, self._sp))
            if r == ["aktualisierung", "suche"]:
               return self._senden(200, e.suche_einstellen(d, self._sp))
            if r == ["aktualisierung", "suchen"]:
               return self._senden(200, e.suche_jetzt(self._sp))
            if r == ["aktualisierung", "laden"]:
               return self._senden(200, e.suche_laden(self._sp))
            return self._senden(404, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})
         if r == ["passwort"]:
            e.konto.passwort_setzen(str(d.get("neu") or ""), str(d.get("alt") or ""), self._benutzer() or None,
                                    trotzdem=bool(d.get("trotzdem")))
            return self._senden(200, {"ok": True, "meldung": T.t("c_api_texte.passwort_geaendert_alle_geraete_bitte", self._sp)})
         if r == ["geraete"]:
            return self._senden(200, e.geraete_setzen(d.get("geraete")))
         if r == ["schnittstellen"]:
            return self._senden(200, e.schnittstellen_setzen(d))
         if r == ["drucker"]:
            return self._senden(200, e.drucker_einrichten(str(d.get("uri") or ""), str(d.get("name") or "")))
         if r == ["netz"]:
            return self._senden(200, e.netz_setzen(d))
         if r == ["netz", "bestaetigen"]:
            return self._senden(200, e.netz_bestaetigen())
         if r == ["widerrufen"]:
            ok = e.konto.widerrufen(str(d.get("id") or ""))
            return self._senden(200 if ok else 404, {"ok": ok, "meldung": T.t("c_api_texte.geraet_abgemeldet", self._sp) if ok else T.t("vm093k.da_055", self._sp)})
         if r == ["fertig"]:
            return self._senden(200, e.fertig())
         return self._senden(404, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})
      except ValueError as x:
         from . import konto
         if isinstance(x, konto.PasswortRegel):             # Mac-App 0.9.3: Warncode bzw. Grund / warn code or reason
            return self._senden(400, x.antwort(self._sp))
         return self._senden(400, {"ok": False, "meldung": str(x)})

   # ------------------------------------------------------------------ Mac-App 0.9.3: Richtlinie, Schalter, Zugänge
   def _regeln(self, e):
      """Paßwortregeln samt Text in der Sprache der Anfrage. / password rules with text in the request language."""
      from . import konto
      if e is None:                                # Programm ohne Anmeldung: Kontodatei / program: account file
         return konto.regeln_json(konto.richtlinie_aus_datei(konto.app_konto_pfad()), self._sp)
      return konto.regeln_json(e.konto.richtlinie(), self._sp)

   def _benutzeranmeldung_an(self):
      """Benutzeranmeldung wirksam? Im Dienst immer (normale Betriebsart, Erstverwalter im Browser); im Programm nur
      mit gespeichertem Schalter „Benutzeranmeldung“ und mindestens einem Benutzer.
      user sign-in effective? In the service always; in the program only with the saved switch and a user."""
      e = self.server.einrichtung
      if e is None:
         return False
      if getattr(e, "nur_anmeldung", False):
         return bool(self.server.cfg.get("benutzer", True))   # fehlt nur in Tests / missing only in tests
      return True

   def _anmeldung_aus(self):
      """403 mit klarer Meldung und Kennung für Webseite und App. / 403 with a clear message and code."""
      return self._senden(403, {"ok": False, "code": "benutzeranmeldung_aus",
                                "meldung": T.t("zugang.anmeldung_aus", self._sp)})

   def _zugaenge(self, e, methode, r):
      """Liste aller Zugänge (Recht „benutzer“), entziehen, Token neu (zusätzlich „einstellungen“).
      list of all accesses (right "benutzer"), revoke, new token (additionally "einstellungen")."""
      from . import zugriffe
      if not self._sitzung or not self._darf("benutzer"):
         return self._senden(403, {"ok": False, "meldung": T.t("zugang.recht_fehlt", self._sp)})
      if methode == "GET" and r == []:
         return self._senden(200, {"zugaenge": zugriffe.alle(e.konto, self._benutzeranmeldung_an()),
                                   "eigene": self._sitzung.get("id", ""), "token_max": zugriffe.MAX,
                                   "hinweis": T.t("zugang.token_hinweis", self._sp, n=zugriffe.MAX)})
      if methode != "POST":
         return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post", self._sp)})
      d = self._json()
      if r == ["entziehen"]:
         ok = zugriffe.entziehen(str(d.get("art") or ""), str(d.get("id") or ""), e.konto)
         return self._senden(200 if ok else 404, {"ok": ok, "meldung": T.t("zugang.entzogen" if ok else
                                                                            "zugang.unbekannt", self._sp)})
      if r == ["token_neu"]:
         if not self._darf("einstellungen"):
            return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.recht_einrichten_fehlt", self._sp)})
         if d.get("bestaetigt") is not True:
            return self._senden(400, {"ok": False, "rueckfrage": True, "meldung": T.t("zugang.frage_token", self._sp)})
         zugriffe.token_neu(self.server.cfg, e)
         return self._senden(200, {"ok": True, "meldung": T.t("zugang.token_neu_ok", self._sp)})
      return self._senden(404, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})

   _HILFE_ARTEN = {".html": "text/html; charset=utf-8", ".css": "text/css", ".png": "image/png",
                   ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".pdf": "application/pdf"}

   def _hilfe(self, rest):
      """Mac-App 0.6.0: Hilfe aus derselben Quelle wie im Programm (Manual/…), ohne Anmeldung, nur lesend.
      help from the same source as in the program, no login, read-only."""
      if not self.server.cfg.get("webseite", True):
         return self._senden(404, {"fehler": T.t("c_api_texte.webseite_ausgeschaltet", self._sp)})
      import os
      basis = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "Manual"))
      teil = [urllib.parse.unquote(t) for t in rest]
      # Mac-App 0.9.0: drei Handbücher je DE/EN; Sprache aus ?sprache=/?lang= oder Accept-Language (self._en)
      # 0.9.0: three manuals DE/EN each; language from ?sprache=/?lang= or Accept-Language (self._en)
      sp = "en" if getattr(self, "_en", False) else "de"
      ziel = {(): "/hilfe/bedienung/bedienung.%s.html" % sp,
              ("de",): "/hilfe/bedienung/bedienung.de.html", ("en",): "/hilfe/bedienung/bedienung.en.html",
              ("de", "anleitung.html"): "/hilfe/bedienung/bedienung.de.html",       # alte Verweise / old links
              ("bedienung",): "/hilfe/bedienung/bedienung.%s.html" % sp,
              ("einrichtung",): "/hilfe/einrichtung/einrichtung.%s.html" % sp,
              ("schnittstellen",): "/hilfe/schnittstellen/schnittstellen.%s.html" % sp,
              ("lexikon",): "/hilfe/lexikon/lexikon.%s.html" % sp,               # Mac-App 0.9.3
              ("treiber",): T.kennung("/hilfe/schnittstellen/schnittstellen.%s.html#treiber") % sp}.get(tuple(teil))
      if ziel:                                  # Umleitung, damit relative Bilder/Anker passen / redirect
         self.send_response(302)
         self.send_header("Location", ziel)
         self.send_header("Content-Length", "0")
         self.end_headers()
         self._fertig = True
         return
      if any(t in ("", ".", "..") or "/" in t or "\\" in t for t in teil):
         return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})
      pfad = os.path.realpath(os.path.join(basis, *teil))
      art = self._HILFE_ARTEN.get(os.path.splitext(pfad)[1].lower())
      if not pfad.startswith(basis + os.sep) or not art or not os.path.isfile(pfad):
         return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})
      with open(pfad, "rb") as f:
         roh = f.read()
      return self._senden(200, roh, art)

   def _ich(self, e, eigen, methode, r):
      """Eigenes Profil, eigene Sitzungen, eigenes Paßwort – nur mit Benutzeranmeldung, nicht per Token.
         Own profile, sessions and password – only with user sign-in, not with the token."""
      wer = self._benutzer()
      if not wer:
         return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.nur_mit_benutzeranmeldung_nicht_per", self._sp)})
      if methode == "GET":
         if r == ["sprache"]:                      # Mac-App 0.8.10; 0.9.3: mit Kennzeichen „einfach“ / with flag
            return self._senden(200, {"sprache": e.konto.sprache(wer), "einfach": e.konto.einfach(wer)})
         if r == []:
            d = e.konto.oeffentlich(wer, self._sp)          # Mac-App 0.9.3: Rollenname übersetzt / translated
            from . import konto
            d.update(rechte_texte=dict(konto.RECHTE), meldungsarten=dict(konto.MELDUNGEN), filter_arten=dict(konto.FILTER_NUR),
                     passwortregeln=self._regeln(e))      # Mac-App 0.9.3
            if self._en:                          # Mac-App 0.8.5
               from . import api_texte as AT
               d.update(rechte_texte={k: AT.RECHTE_EN.get(k, v) for k, v in d["rechte_texte"].items()},
                        meldungsarten={k: AT.ARTEN_EN.get(k, v) for k, v in d["meldungsarten"].items()},
                        filter_arten={k: AT.FILTER_EN.get(k, v) for k, v in d["filter_arten"].items()})
            return self._senden(200, d)
         if r == ["sitzungen"]:
            return self._senden(200, {"sitzungen": e.konto.sitzungen(wer), "eigene": eigen["id"]})
         if r == ["geraete"]:
            # Mac-App 0.8.0: eigene Handys mit Meldungseinstellungen / own phones with notification settings
            from . import meldungen as MZ
            return self._senden(200, {"geraete": MZ.geraete(wer), "arten": self._arten()})
         return self._senden(404, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})
      d = self._json()
      if r == ["sprache"]:                         # Mac-App 0.8.10: Sprache je Benutzerkonto / language per account
         try:
            s_neu = e.konto.sprache_setzen(wer, d.get("sprache"))
         except ValueError as x:
            return self._senden(400, {"ok": False, "meldung": str(x)})
         if s_neu:
            self._sp, self._en = s_neu, s_neu != "de"
         return self._senden(200, {"ok": True, "sprache": s_neu,
                                   "meldung": T.t("konto.sprache_gespeichert", self._sp)})
      if r == ["profil"]:
         return self._senden(200, dict(ok=True, profil=e.konto.profil_setzen(
            wer, d.get("telefone"), d.get("handys"), d.get("meldungen"), d.get("filter"), d.get("ruhe"))))
      if r == ["geraet"]:
         from . import meldungen as MZ
         return self._senden(200, dict(ok=True, geraet=MZ.geraet_setzen(wer, d.get("id"), d.get("name"), d.get("arten"),
                                                                          d.get("ruhe") or "")))
      if r == ["geraet_entfernen"]:
         from . import meldungen as MZ
         ok = MZ.geraet_entfernen(wer, str(d.get("id") or ""))
         return self._senden(200 if ok else 404, {"ok": ok, "meldung": "entfernt" if ok else T.t("c_api_texte.geraet_unbekannt", self._sp)})
      if r == ["passwort"]:
         e.konto.passwort_setzen(str(d.get("neu") or ""), str(d.get("alt") or ""), wer, trotzdem=bool(d.get("trotzdem")))
         return self._senden(200, {"ok": True, "meldung": T.t("c_api_texte.passwort_geaendert_alle_geraete_bitte", self._sp)})
      if r == ["widerrufen"]:
         ok = e.konto.widerrufen(str(d.get("id") or ""), wer)
         return self._senden(200 if ok else 404, {"ok": ok, "meldung": T.t("c_api_texte.geraet_abgemeldet", self._sp) if ok else T.t("vm093k.da_055", self._sp)})
      if r == ["kopplung"]:                        # Mac-App 0.8.6: Handy per Code verbinden / pair by code
         return self._kopplung_zeigen(wer)
      if r == ["abmelden_alle"]:
         n = e.konto.alle_abmelden(wer)
         return self._senden(200, {"ok": True, "meldung": T.t("c_api_texte.m_auf_geraeten_abgemeldet", self._sp) % n})
      return self._senden(404, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})

   def _benutzerverwaltung(self, e, eigen, methode, r):
      """Benutzer verwalten, nur mit Sitzung und Recht „benutzer“. / manage users, only with a session and the
         right "benutzer"."""
      if not self._sitzung or not self._darf("benutzer"):
         return self._senden(403, {"ok": False, "meldung": T.t("zugang.recht_fehlt", self._sp)})
      from . import konto
      if methode == "GET":
         if r == []:
            # Mac-App 0.9.3: Rollennamen in der Sprache der Anfrage / role names in the request's language
            return self._senden(200, dict(benutzer=e.konto.benutzer_liste(self._sp), rollen=konto.rollen_namen(self._sp),
                                          rechte=dict(konto.RECHTE), rollenrechte={k: sorted(v[1]) for k, v in konto.ROLLEN.items()},
                                          passwortregeln=self._regeln(e)))          # Mac-App 0.9.3
         if r == ["sitzungen"]:
            return self._senden(200, {"sitzungen": e.konto.sitzungen()})
         return self._senden(404, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})
      d = self._json()
      name = str(d.get("name") or "")
      if r == ["anlegen"]:
         return self._senden(200, dict(ok=True, benutzer=e.konto.benutzer_anlegen(
            name, str(d.get("passwort") or ""), str(d.get("rolle") or "bediener"), d.get("rechte"),
            trotzdem=bool(d.get("trotzdem")))))
      if r == ["aendern"]:
         pw = d.get("passwort")
         return self._senden(200, dict(ok=True, benutzer=e.konto.benutzer_aendern(
            name, d.get("rolle"), d.get("rechte"), d.get("aktiv"), str(pw) if pw else None,
            trotzdem=bool(d.get("trotzdem")))))
      if r == ["passwortregeln"]:                  # Mac-App 0.9.3: Richtlinie einstellen / set the policy
         e.konto.richtlinie_setzen({k: d[k] for k in konto.RICHTLINIE_STANDARD if k in d})
         return self._senden(200, dict(ok=True, passwortregeln=self._regeln(e), meldung=T.t("pw.gespeichert", self._sp)))
      if r == ["loeschen"]:
         if name.lower() == self._benutzer().lower():
            raise ValueError(T.KText("c_api_texte.sich_selbst_kann_man_nicht"))
         e.konto.benutzer_loeschen(name)
         return self._senden(200, {"ok": True, "meldung": T.t("c_api_texte.benutzer_geloescht", self._sp)})
      if r == ["abmelden"]:                       # name leer = alle Benutzer überall / empty = everybody
         n = e.konto.alle_abmelden(name or None)
         return self._senden(200, {"ok": True, "meldung": T.t("c_api_texte.m_sitzungen_beendet", self._sp) % n})
      if r == ["widerrufen"]:
         ok = e.konto.widerrufen(str(d.get("id") or ""))
         return self._senden(200 if ok else 404, {"ok": ok})
      if r == ["kopplung"]:                        # Mac-App 0.8.6: Code für einen Benutzer / code for a user
         if not e.konto.oeffentlich(name):
            return self._senden(404, {"ok": False, "meldung": T.t("vm093k.da_056", self._sp) % name})
         return self._kopplung_zeigen(e.konto.oeffentlich(name)["name"])
      return self._senden(404, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})

   def _kopplung_zeigen(self, benutzer):
      """Mac-App 0.8.6: Einmal-Kopplungscode erzeugen und als DataMatrix (SVG) zurückgeben.
      0.8.6: create a one-time pairing code and return it as DataMatrix (SVG)."""
      from . import kopplung
      ok, grund = kopplung.verfuegbar(self.server.cfg)
      if not ok:
         return self._senden(409, {"ok": False, "meldung": grund})
      # Mac-App 0.9.3: mit HTTPS https-Port und Pin der CA in den Code (rückwärtsverträglich, siehe kopplung)
      # 0.9.3: with HTTPS put the https port and the CA pin into the code (backwards compatible)
      hp, sp, pin = _kopplung_ports(self.server)
      k = kopplung.code_neu(hp, benutzer, T.t("c_webseiten.seite_webseite", "de"), https_port=sp, pin=pin)
      from .texte import KText as _KT                 # Mac-App 0.9.3.1: Katalog / catalogue
      k.update(ok=True, svg=kopplung.svg(k["inhalt"]), hinweis=_KT("aufr0931.api_kopplung_hinweis"))
      return self._senden(200, k)

   def _koppeln(self, methode):
      """Mac-App 0.8.6: POST /api/v1/koppeln {code, name} – ohne Anmeldung, nur aus dem Heimnetz, Fehlversuche
      gebremst. Antwort: eigener Schlüssel des Handys. / redeem a pairing code; home network only, throttled."""
      from . import kopplung, konto
      adr = self.client_address[0]
      if methode != "POST":
         return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post", self._sp)})
      if not konto.heimnetz(adr):
         return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.nur_aus_dem_heimnetz_erreichbar", self._sp)})
      ok, grund = kopplung.verfuegbar(self.server.cfg)
      if not ok and adr not in ("127.0.0.1", "::1"):
         return self._senden(409, {"ok": False, "meldung": grund})
      try:
         d = self._json()
      except ValueError as x:
         return self._senden(400, {"ok": False, "meldung": str(x)})
      name = (str(d.get("name") or "") or self.headers.get("User-Agent", "")[:40] or T.t("w_konto.handy", "de"))[:50]
      try:
         k = kopplung.einloesen(d.get("code"), adr)
      except PermissionError as x:
         return self._senden(429, {"ok": False, "meldung": str(x)})
      except ValueError as x:
         return self._senden(403, {"ok": False, "meldung": str(x)})
      e = self.server.einrichtung
      if k["benutzer"]:
         if e is None or not e.konto.hat_passwort():
            return self._senden(409, {"ok": False, "meldung": T.t("vm093k.da_057", self._sp)})
         try:
            s = e.konto.sitzung_gekoppelt(k["benutzer"], T.t("c_httpdienst.per_code_gekoppelt", "de", name=name), adr)
         except ValueError as x:
            return self._senden(403, {"ok": False, "meldung": str(x)})
         from .texte import KText as _KT              # Mac-App 0.9.3.1: Katalog / catalogue
         meldung = _KT("aufr0931.api_gekoppelt_als", benutzer=k["benutzer"])
         return self._senden(200, {"ok": True, "modus": "benutzer", "benutzer": k["benutzer"], "schluessel": s,
                                   "meldung": meldung})
      s = kopplung.geraet_neu(name)
      return self._senden(200, {"ok": True, "modus": "token", "benutzer": "", "schluessel": s,
                                "meldung": T.t("vm093k.da_058", self._sp)})

   def _arten(self):
      """Meldungsarten als dict, deutsch bzw. englisch. / notification kinds as a dict, German or English."""
      from . import meldungen as MZ
      if self._en:
         from . import api_texte as AT
         return {k: AT.ARTEN_EN.get(k, v) for k, v in MZ.ARTEN}
      return dict(MZ.ARTEN)

   def _bearbeiten(self, methode):
      """Zentrale Verteilung aller Anfragen: Sprache bestimmen, Einrichtung/Anmeldung, Token prüfen, dann je Pfad
         an die zuständige Methode weitergeben.
         Central dispatch of all requests: determine the language, setup/sign-in, check the token, then pass on to
         the method for the path."""
      self._fertig = False
      self._dateiname = ""
      u = urllib.parse.urlsplit(self.path)
      q = urllib.parse.parse_qs(u.query)
      teile = [t for t in u.path.split("/") if t]
      # Mac-App 0.8.5: Sprache der Antworttexte / language of answer texts
      from . import api_texte as AT
      # Mac-App 0.9.1: jede vorhandene Sprache; Freitexte ohne Katalogschlüssel kommen bei weiteren Sprachen englisch
      # any available language; free texts without catalogue key come in English for further languages
      # Mac-App 0.9.3: ohne Accept-Language/lang gilt die Programmsprache / without a language: the program's
      from . import texte as _TX
      self._sp = AT.sprache(self.headers.get("Accept-Language", ""), (q.get("lang") or q.get("sprache") or [""])[0],
                            _TX.sprache())
      self._en = self._sp != "de"
      e = self.server.einrichtung
      if e is not None:
         from . import konto
         if not konto.heimnetz(self.client_address[0]):           # nur Heimnetz / home network only
            return self._senden(403, {"fehler": T.t("c_api_texte.nur_aus_dem_heimnetz_erreichbar", self._sp)})
         if getattr(e, "nur_anmeldung", False) and teile == ["einrichtung"]:
            return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})
         if not getattr(e, "nur_anmeldung", False) and (
               teile == ["einrichtung"] or (not teile and not e.konto.einrichtung_fertig())):
            from . import webseiten
            return self._senden(200, webseiten.ausliefern(webseiten.EINRICHTUNG, self._sp), "text/html; charset=utf-8")
      if teile[:1] == ["hilfe"]:
         return self._hilfe(teile[1:])
      # Mac-App 0.8.10: gemeinsamer Textkatalog, Gestaltung (CSS) und Programmsymbol – ohne Anmeldung (keine Daten)
      # 0.8.10: shared text catalogue, design (CSS) and program icon – without sign-in (no data)
      if teile in (["texte.json"], ["stil.css"], ["favicon.ico"], ["favicon.png"], ["symbol.png"], ["lizenz"]):
         return self._gemeinsam(teile[0], q)
      # Mac-App 0.9.3: CA-Zertifikat zum Vertrauen (öffentlich, ohne Anmeldung; Fingerabdruck im Programm vergleichen)
      # 0.9.3: CA certificate to trust (public, no sign-in; compare the fingerprint shown in the program)
      if teile == ["ca.crt"]:
         return self._ca_ausliefern()
      if teile in (["api", "v1", "koppeln"], ["api", "koppeln"]):     # Mac-App 0.8.6
         return self._koppeln(methode)
      # Mac-App 0.8.10: alle Seiten über webseiten.ausliefern() (gemeinsames CSS und Zustandssymbole aus
      # gestaltung.toml eingesetzt); Konto-Seite auch beim reinen Token-Zugang (dort nur die Sprache, im Browser
      # gemerkt); neue Seiten /akkus, /akku?nr=…, /meldungen.
      # 0.8.10: all pages through webseiten.ausliefern() (shared CSS and state symbols from gestaltung.toml);
      # account page also with plain token access (language only, kept in the browser); new pages.
      seiten = {"konto": "KONTO", "kiosk": "KIOSK", "lotse": "LOTSE", "akku-neu": "AKKU_NEU",
                "auswertung": "AUSWERTUNG", "akkus": "AKKUS", "akku": "AKKU", "meldungen": "MELDUNGEN",
                "geraete": "GERAETE",      # Mac-App 0.9.2: Ladegeräte umbenennen / rename chargers
                "zugaenge": "ZUGAENGE",    # Mac-App 0.9.3: alle Zugänge (Verwalter) / all accesses (admins)
                "einfach": "EINFACH",      # Mac-App 0.9.3: Startseite der Rolle „Einfach“ / start page "Simple"
                "etiketten": "ETIKETTEN"}  # Mac-App 0.9.4: Etiketten-Hinweise / label notes
      if len(teile) == 1 and teile[0] in seiten:
         if not self.server.cfg.get("webseite", True) and not (teile == ["konto"] and e is not None):
            return self._senden(404, {"fehler": T.t("c_api_texte.webseite_ausgeschaltet", self._sp)})
         from . import webseiten
         return self._senden(200, webseiten.ausliefern(getattr(webseiten, seiten[teile[0]]), self._sp),
                             "text/html; charset=utf-8")
      # Mac-App 0.9.3: Programm ohne Benutzeranmeldung – Anmeldeversuch mit klarer Meldung statt „Token falsch“,
      # Stand ohne Token (die Webseite erkennt daran, daß nur das Token gilt).
      # 0.9.3: program without user sign-in – sign-in attempt gets a clear message instead of "token wrong"; state
      # without token (so the web page knows only the token works).
      if teile[:1] == ["api"] and e is None:
         rest0 = teile[2:] if teile[1:2] == ["v1"] else teile[1:]
         if rest0 == ["anmelden"]:
            return self._anmeldung_aus()
         if rest0 == ["einrichtung", "stand"]:
            from .alccore import MAC_VERSION
            return self._senden(200, dict(passwort_gesetzt=False, fertig=True, desktop=True, version=MAC_VERSION,
                                          benutzeranmeldung=False, meldung=T.t("zugang.anmeldung_aus", self._sp),
                                          passwortregeln=self._regeln(None)))
      if teile[:1] == ["api"] and e is not None:
         rest0 = teile[1:]
         if rest0[:1] == ["v1"]:
            rest0 = rest0[1:]
         if self._einrichtung(methode, rest0, q) is not None or getattr(self, "_fertig", False):
            return
      if not teile or teile == ["index.html"]:
         if not self.server.cfg.get("webseite", True):
            return self._senden(404, {"fehler": T.t("c_api_texte.webseite_ausgeschaltet", self._sp)})
         return self._senden(200, _W.ausliefern(_W.pi_einsetzen(WEBSEITE), self._sp), "text/html; charset=utf-8")  # 0.9.4
      if teile[0] != "api":
         return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})
      if not self._token_ok(q):
         return self._senden(401, {"fehler": T.t("c_api_texte.token_fehlt_oder_falsch", self._sp)})
      if not self._darf("lesen"):
         return self._senden(403, {"fehler": T.t("c_api_texte.recht_ansehen_fehlt", self._sp)})
      # Mac-App 0.8.10: Sprache des angemeldeten Benutzers gilt, außer ?lang=/?sprache= ist ausdrücklich gesetzt
      # 0.8.10: the signed-in user's language applies unless ?lang=/?sprache= is given explicitly
      self._sprache_benutzer(q)
      z = self.server.zustand
      rest = teile[1:]
      if rest[:1] == ["v1"]:
         rest = rest[1:]
      elif rest[:1] and rest[0].startswith("v") and rest[0][1:].isdigit():
         return self._senden(404, {"fehler": T.t("c_api_texte.m_api_version_gibt_es_nicht_vorhanden", self._sp) % rest[0]})
      # Mac-App 0.9.3: Rolle „Einfach“ – Freigabeliste (einfach.erlaubt); alles andere 403, auch neue Pfade
      # 0.9.3: role "Simple" – allow list (einfach.erlaubt); everything else 403, new paths too
      from . import einfach as _EF
      if self._einfach() and not _EF.erlaubt(methode, rest):
         return self._einfach_gesperrt()
      if rest[:1] == ["einfach"]:
         return self._einfach_api(methode, rest[1:], q)
      if rest == ["info"]:
         from .alccore import MAC_VERSION, APP_NAME
         return self._senden(200, {"app": APP_NAME, "version": MAC_VERSION, "api": API_VERSION,
                                   "steuern": bool(self.server.cfg.get("steuern")),
                                   "webseite": bool(self.server.cfg.get("webseite", True)),
                                   "drucken": bool(self.server.cfg.get("drucken")),
                                   "endpunkte": ["info", "status", "geraet/<g>", "kurve/<g>/<k>", T.kennung("scan?text="),
                                                 "<g>/k<n>/start", "<g>/k<n>/stopp", "statuscodes", "erinnerungen",
                                                 "drucker", "etikett", "etikett/warteschlange", "lotse/…", "gast/…",
                                                 T.kennung("meldungen?seit="), "auswertung/…", "fuehler",
                                                 "akkus", T.kennung("meldungen?warten="), "geraete",
                                                 "akkus/auswahl", "akkus/typ", "akkus/neu",
                                                 "ueber", "aktualisierung", "aktualisierung/app.apk",
                                                 "geraete/<g>/name", T.kennung("unterlagen?treiber=")],
                                   # Mac-App 0.8.8: Akkutyp und Akku anlegen / create battery type and battery
                                   "akku_anlegen": True,
                                   "lotse": _lotse_an(),
                                   # Mac-App 0.9.4: zentrale Etiketten-Hinweise / central label notes
                                   "etikett_hinweise": True,
                                   # Mac-App 0.8.5: Fähigkeiten für Handy-Apps / features for phone apps
                                   "meldungen_warten_max_s": _warten_max(),
                                   "sprachen": ["de", "en"],
                                   "benutzer": self.server.einrichtung is not None
                                               and self.server.einrichtung.konto.hat_passwort(),
                                   "lotse_programmiert": bool(getattr(getattr(self.server.zustand, "lotse", None),
                                                                      "programmiert", False))})
      # Mac-App 0.9.4: Raspberry Pi – Stromversorgung, USB-Laufwerke, sicher auswerfen (nur neue Pfade)
      # 0.9.4: Raspberry Pi – power supply, USB drives, safe eject (new paths only)
      if rest in (["system", "pi"], ["system", "laufwerke"], ["system", "auswerfen"]):
         return self._pi094(methode, rest[1])
      # Mac-App 0.9.2: Über-Inhalt (Dank und Ursprung, Beta, Prüfstand) und Stand der Updateprüfung. Die Schnittstelle
      # fragt NIE selbst im Internet nach; sie liefert nur, was das Programm (mit Einwilligung) zuletzt gefunden hat.
      # 0.9.2: about content and state of the update check. The interface NEVER queries the internet itself; it only
      # returns what the program (with consent) found last.
      if rest == ["ueber"] and methode == "GET":
         from . import ueber
         return self._senden(200, ueber.daten(self._sp))
      # Mac-App 0.9.2: Unterlagen und Artikel je Treiber (aus der mitgelieferten Datei, ohne Netzabfrage)
      # 0.9.2: documents and articles per driver (from the shipped file, no network access)
      if rest == ["unterlagen"] and methode == "GET":
         import re as _re092
         from . import unterlagen as _U092
         key = (q.get("treiber") or [""])[0][:40]
         if not _re092.fullmatch(r"[a-z0-9\-]+", key):
            return self._senden(400, {"fehler": T.t("vm093k.da_059", self._sp)})
         return self._senden(200, _U092.api(key, self._sp))
      if rest == ["aktualisierung"] and methode == "GET":
         from . import updatepruefung
         return self._senden(200, updatepruefung.api_stand((q.get("app") or [""])[0][:20]))
      if rest == ["aktualisierung", "app.apk"] and methode in ("GET", "HEAD"):
         from . import updatepruefung
         import os as _os
         p = updatepruefung.apk_pfad()
         if not p:
            return self._senden(404, {"fehler": T.t("vm093k.da_060", self._sp)})
         with open(p, "rb") as f:
            roh = f.read()
         self._dateiname = _os.path.basename(p)
         return self._senden(200, roh, "application/vnd.android.package-archive")
      # Mac-App 0.6.0: Etiketten drucken (Recht „drucken“, ab Werk aus) / print labels (right "drucken", off by default)
      if rest in (["drucker"], ["etikett"], ["etikett", "einstellungen"], ["etikett", "hinweise"],
                  ["etikett", "hinweis_antwort"], ["etikett", "hinweise_bestaetigen"]) \
            or rest[:2] == ["etikett", "warteschlange"]:
         if not self.server.cfg.get("drucken"):
            return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.drucken_ueber_die_schnittstelle_ist", self._sp)})
         if not self._darf("drucken"):
            return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.recht_etiketten_drucken_fehlt", self._sp)})
         from . import drucken
         if rest == ["drucker"]:
            # Mac-App 0.9.2: Vorwahl Etikettendrucker wie im Desktop / label printer preselection as on the desktop
            liste, vorwahl = drucken.drucker_liste_api()
            # je Druckart eigene Vorwahl: Etiketten → Etikettendrucker, Berichte/Listen → Standarddrucker
            # own preselection per kind: labels → label printer, reports/lists → default printer
            # Mac-App 0.9.4 (additiv): eingelegte Rollen je Drucker, „automatisch je Etikettenart“ möglich?
            # 0.9.4 (additive): loaded rolls per printer, is "automatic per label type" possible?
            from . import etiketten_einstellung as ES
            from . import etiketten_verteilen as EV
            for x in liste:
               x["rollen"] = ES.eingelegt(x["name"], x)
               x["rollen_namen"] = [EV.medium_name(m, self._sp) for m in x["rollen"]]
            return self._senden(200, {"drucker": liste, "etikettendrucker": vorwahl,
                                      "berichtsdrucker": next((d["name"] for d in liste if d.get("standard")), ""),
                                      "automatisch": ES.aktiv() and bool(liste)})
         # Mac-App 0.9.4 (Schritt 7): zentrale Hinweisliste – lesen, beantworten, bestätigen (Recht „drucken“)
         # 0.9.4 (step 7): central note list – read, answer, acknowledge (right "drucken")
         if rest[:2] in (["etikett", "hinweise"], ["etikett", "hinweis_antwort"], ["etikett", "hinweise_bestaetigen"]):
            return self._etikett_hinweise(methode, rest[1], q)
         # Mac-App 0.9.4: Etiketten-Einstellungen lesen (Recht „drucken“) und ändern (zusätzlich „einstellungen“)
         # 0.9.4: read label settings (right "drucken") and change them (additionally "einstellungen")
         if rest == ["etikett", "einstellungen"]:
            from . import etiketten_einstellung as ES
            if methode == "POST":
               if not self._darf("einstellungen"):
                  return self._senden(403, {"ok": False, "meldung": T.t("e094.recht_einstellungen", self._sp)})
               try:
                  ES.aus_api(json.loads(self._body or b"{}"))
               except (ValueError, TypeError) as e:
                  return self._senden(400, {"ok": False, "meldung": str(e)})
               return self._senden(200, dict(ES.als_api(), ok=True, meldung=T.t("e094.gespeichert", self._sp)))
            liste = drucken.drucker_liste()
            erg = ES.als_api()
            erg["eingerichtete_drucker"] = [dict(name=x["name"], rollen=ES.eingelegt(x["name"], x),
                                                 cups_vorgabe=drucken.medium_geladen(x) or "") for x in liste]
            erg["darf_aendern"] = self._darf("einstellungen")
            return self._senden(200, erg)
         # Mac-App 0.7.0: Sammel-Warteschlange (Rollen mit zwei Etiketten je Seite) / collect queue
         if rest[:2] == ["etikett", "warteschlange"]:
            from . import etiketten_wahl as EW
            if rest == ["etikett", "warteschlange"] and methode == "GET":
               from . import etiketten_einstellung as ES
               return self._senden(200, {"anzahl": EW.anzahl(), "regel": EW.ungerade_regel(),
                                         "eintraege": [dict(nummer=e["nummer"], medium=e["medium"], zeit=e["zeit"])
                                                       for e in EW.warteschlange()],
                                         # Mac-App 0.9.4 (additiv): Hinweise aus dem Druck ohne Bediener
                                         # 0.9.4 (additive): notes from unattended printing
                                         "hinweise": [dict(zeit=h["zeit"], text=ES.hinweis_text(h, self._sp))
                                                      for h in ES.hinweise()]})
            if methode != "POST":
               return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post_mit_json", self._sp)})
            d = self._daten(methode, q)
            if rest == ["etikett", "warteschlange", "drucken"]:
               erg = drucken.warteschlange_drucken(str(d.get("drucker") or ""), wer=self._benutzer())
               return self._senden(200 if erg.get("ok") else 400, erg)
            if rest == ["etikett", "warteschlange", "hinweise_leeren"]:
               # Mac-App 0.9.4: Hinweise gelesen / notes read
               from . import etiketten_einstellung as ES
               ES.hinweise_leeren(self._benutzer(), "schnittstelle")
               return self._senden(200, {"ok": True})
            if rest == ["etikett", "warteschlange", "leeren"]:
               EW.leeren()
               return self._senden(200, {"ok": True, "meldung": T.t("c_api_texte.warteschlange_geleert", self._sp)})
            return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})
         if methode != "POST":
            return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post_mit_json", self._sp)})
         try:
            d = json.loads(self._body or b"{}")
            akkus = d.get("akkus") or ([d["akku"]] if d.get("akku") else [])
            if not isinstance(akkus, list) or len(akkus) > 200:
               raise ValueError(T.KText("vm093k.da_061"))
            erg = drucken.etikett_drucken([str(a)[:40] for a in akkus], str(d.get("drucker") or ""), d.get("vorlage"),
                                          int(d.get("kopien") or 1), int(d.get("start") or 0),
                                          ungerade=(str(d.get("ungerade")) if d.get("ungerade") in
                                                    ("doppelt", "sammeln", "leer") else None),
                                          sofort=bool(d.get("sofort")),     # 0.9.2: Sammeln übergehen / force now
                                          # Mac-App 0.9.4: Rollenwechsel – Rückfrage bzw. Entscheidungen
                                          # 0.9.4: roll change – question or decisions
                                          wechsel=d.get("wechsel"), rueckfrage=bool(d.get("rueckfrage")),
                                          # Mac-App 0.9.4 Schritt 7: zentrale Hinweisliste / central note list
                                          wer=self._benutzer(), hinweis_id=d.get("hinweis_id"))
         except (ValueError, TypeError, KeyError) as e:
            return self._senden(400, {"ok": False, "meldung": str(e)})
         if erg.get("code") == "rolle_wechseln":
            return self._senden(409, erg)
         return self._senden(200 if erg.get("ok") else 400, erg)
      # Mac-App 0.7.0: Ladelotse, Erstaufnahme, Gastakkus / charging pilot, first check-in, guest batteries
      if rest[:1] == ["lotse"]:
         return self._lotse(methode, rest[1:], q)
      if rest[:1] == ["gast"]:
         return self._gast(methode, rest[1:], q)
      # Mac-App 0.9.4: Handeingabe (Vorgang von Hand, Innenwiderstand von Hand, offene Handvorgänge)
      # 0.9.4: manual entry (run by hand, internal resistance by hand, open manual runs)
      if rest[:1] == ["hand"]:
         return self._hand(methode, rest[1:], q)
      # Mac-App 0.9.3: Ereignisse für Browser-Mitteilungen, HTTPS-Zertifikat / browser notification events, HTTPS
      if rest[:1] in (["ereignisse"], ["zertifikat"]):
         return self._b10(methode, rest, q)
      # Mac-App 0.8.0: Meldungseingang (Handys), Auswertung, Temperaturfühler / inbox, analysis, sensors
      if rest == ["meldungen"] and methode == "GET":
         from . import meldungen as MZ
         wer = self._benutzer() or None
         try:
            seit = int((q.get("seit") or ["0"])[0] or 0)
         except ValueError:
            seit = 0
         # Mac-App 0.8.5: Long-Poll mit ?warten=<s> (höchstens 55 s, endet sofort beim Beenden)
         # 0.8.5: long poll with ?warten=<s> (at most 55 s, ends at once on shutdown)
         erg = MZ.eingang_warten(wer, seit, (q.get("geraet") or [""])[0], (q.get("warten") or ["0"])[0],
                                 getattr(self.server, "beenden", None))
         if self._en:
            from . import api_texte as AT
            erg = dict(erg, arten=self._arten(), meldungen=[
               dict(m, text=m.get("text_en") or AT.en(m.get("text", "")),
                    art_text=AT.ARTEN_EN.get(m.get("art"), m.get("art_text", ""))) for m in erg["meldungen"]])
         return self._senden(200, erg)
      if rest == ["akkus"] and methode == "GET":
         return self._akkus(q)
      # Mac-App 0.8.10: Akku-Detail, Ansicht je Benutzer, Einsatzort, Akkutyp-Suche, Texte
      # 0.8.10: battery detail, view per user, place of use, battery type search, texts
      if (rest[:1] == ["akkus"] and len(rest) >= 2 and rest[1] not in ("auswahl", "typ", "neu")) or \
            rest[:1] in (["einsatzorte"], ["wo"], ["texte"]) or rest[:2] == ["akkutypen", "suche"]:
         return self._akku_api(methode, rest, q)
      # Mac-App 0.8.8: Akkutyp und Akku anlegen (Handy/Webseite), danach „Etikett drucken?“
      # 0.8.8: create battery type and battery (phone/web page), then "print label?"
      if rest[:1] == ["akkus"] and len(rest) == 2:
         return self._akku_anlegen(methode, rest[1], q)
      # Mac-App 0.8.6: Geräte merken / remember devices
      if rest[:1] == ["geraete"]:
         return self._geraete(methode, rest[1:], q)
      if rest[:1] == ["auswertung"]:
         return self._auswertung(methode, rest[1:], q)
      if rest == ["fuehler"] and methode == "GET":
         from . import fuehler
         return self._senden(200, fuehler.api_liste())
      if rest == ["erinnerungen"]:
         from . import erinnerungen_api
         # Mac-App 0.9.0: Texte in der Sprache des Aufrufers / texts in the caller's language
         return self._senden(200, erinnerungen_api.erinnerungen(mit_bald=(q.get("bald") or ["1"])[0] != "0",
                                                                sprache="en" if self._en else "de"))
      if rest == ["scan"]:
         from . import scan
         return self._senden(200, scan.aufloesen((q.get("text") or [""])[0]))
      if rest == ["status"] and methode == "GET":
         d = dict(z.bild()); d["steuern"] = bool(self.server.cfg.get("steuern"))
         d["drucken"] = bool(self.server.cfg.get("drucken"))
         # Mac-App 0.8.5: Statustext auch englisch (status_en; bei lang=en ersetzt er status)
         # 0.8.5: status text in English too (status_en; with lang=en it replaces status)
         geraete = []
         for g in d.get("geraete", []):
            ks = []
            for k in g.get("kanaele", []):
               k = dict(k)
               # Mac-App 0.9.3: gemerktes Ergebnis bringt sein status_en mit / a remembered result brings its status_en
               k["status_en"] = k.get("status_en") or Z.STATUSCODES_EN.get(k.get("statuscode"), k.get("status", ""))
               # Mac-App 0.9.2: „Kanal 1 – Hochstrom“ in der Sprache des Aufrufers / in the caller's language
               try:
                  from . import geraetemerker as _GM092
                  k["kanal_anzeige"] = _GM092.kanal_name(g, k.get("nr"), self._sp)
               except Exception:
                  _plog.debug("_Handler._bearbeiten: Kanalname in der Webausgabe", exc_info=True)
               # Mac-App 0.9.4: herstellerneutraler Programmname + Bezeichnung am Gerät (nur ERGÄNZT: programm_…;
               # „programm“ bleibt der bisherige Wert). / 0.9.4: neutral program name + device name (ADDED only).
               try:
                  from . import programmnamen as _PN094
                  if k.get("programm"):
                     k.update(_PN094.api_felder(g.get("treiber"), k.get("programm"), self._sp))
               except Exception:
                  _plog.debug("_Handler._bearbeiten: Programmnamen in der Webausgabe", exc_info=True)
               if self._en:
                  from . import api_texte as AT
                  k["status"] = k["status_en"]
                  k["programm"] = AT.PROGRAMME_EN.get(k.get("programm"), k.get("programm"))
               ks.append(k)
            g = dict(g, kanaele=ks)
            if not g.get("schreiben_freigegeben"):
               # Mac-App 0.9.1: „Schreiben gesperrt bis Gerätetest – Lesen geht“ in der Sprache des Aufrufers
               g["schreibsperre"] = T.t("treiber.schreibsperre", self._sp)
            # Mac-App 0.9.2: Firmware-Hinweis in der Sprache des Aufrufers (nur zusätzlich, nie ein Update)
            # 0.9.2: firmware notice in the caller's language (additional only, never an update)
            try:
               from . import firmware as _FW092
               if g.get("treiber") and (g.get("version") or g.get("firmware")):
                  g["firmware_hinweis"] = _FW092.hinweis_fuer(g.get("treiber"), g.get("version") or g.get("firmware"),
                                                              self._sp)
                  # Mac-App 0.9.4: Firmware außerhalb „abgedeckt“ (neues Feld, nur Hinweis) / not covered (new field)
                  g["firmware_abdeckung"] = _FW092.abdeckung_fuer(g.get("treiber"),
                                                                  g.get("version") or g.get("firmware"), self._sp)
            except Exception:
               _plog.debug("_Handler._bearbeiten: Firmware-Hinweis in der Webausgabe", exc_info=True)
            # Mac-App 0.9.4: Gerätemerkmale aus dem Merkmalskatalog (nur ERGÄNZT, neues Feld „merkmale“) in der Sprache
            # des Aufrufers. / 0.9.4: device features from the feature catalogue (ADDED only, new field "merkmale").
            try:
               from . import merkmale as _MK094
               if g.get("treiber"):
                  g["merkmale"] = _MK094.api_liste(g.get("treiber"), self._sp)
            except Exception:
               _plog.debug("_Handler._bearbeiten: Gerätemerkmale in der Webausgabe", exc_info=True)
            # Mac-App 0.9.2: Anzeigezeilen (Firmware-Zusatz) ebenfalls in der Sprache des Aufrufers
            # 0.9.2: display lines (firmware suffix) also in the caller's language
            try:
               from . import geraetemerker as _GM092
               f = _GM092.anzeige_felder(g, self._sp)
               if f.get("anzeige_zeile1") or f.get("anzeige_zeile2"):
                  for s in ("anzeige", "anzeige_zeile1", "anzeige_zeile2"):
                     g[s] = f.get(s, g.get(s))
            except Exception:
               _plog.debug("_Handler._bearbeiten: Anzeigefelder in der Webausgabe", exc_info=True)
            geraete.append(g)
         d["geraete"] = geraete
         return self._senden(200, d)
      if rest == ["statuscodes"]:
         return self._senden(200, {str(k): dict(de=v, en=Z.STATUSCODES_EN[k]) for k, v in Z.STATUSCODES.items()})
      if len(rest) == 2 and rest[0] == "geraet":
         g = z.geraet(rest[1])
         return self._senden(200, g) if g else self._senden(404, {"fehler": T.t("c_api_texte.geraet_unbekannt", self._sp)})
      if len(rest) == 3 and rest[0] == "kurve":
         try:
            punkte = z.kurve(rest[1], int(rest[2]))
         except ValueError:
            return self._senden(400, {"fehler": T.t("c_api_texte.kanal_ungueltig", self._sp)})
         # Mac-App 0.9.2: mit ?achse=1 kommt {"punkte": […], "achse": {…}} (Achsbereich ohne Leerlaufspitzen, Regel
         # aus kurvenachse.py); ohne den Zusatz bleibt die Antwort die bisherige Liste – alte Apps merken nichts.
         # Mac app 0.9.2: with ?achse=1 the answer is {"punkte": […], "achse": {…}} (axis range without no-load
         # spikes, rule from kurvenachse.py); without it the answer stays the old list – old apps notice nothing.
         if (q.get("achse") or ["0"])[0] == "1":
            from . import kurvenachse
            return self._senden(200, {"punkte": punkte, "achse": kurvenachse.achse(punkte)})
         return self._senden(200, punkte)
      if len(rest) == 3 and rest[1].startswith("k") and rest[2] in ("start", "stopp", "stop"):
         try:
            nr = int(rest[1][1:])
         except ValueError:
            return self._senden(400, {"fehler": T.t("c_api_texte.kanal_ungueltig", self._sp)})
         if not self._darf("steuern"):
            return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.recht_kanaele_steuern_fehlt", self._sp)})
         aktion = "stopp" if rest[2] == "stop" else rest[2]
         try:
            d = json.loads(self._body or b"{}") if methode == "POST" else {}
         except ValueError:
            d = {}
         ok, text = z.ausfuehren(rest[0], nr, aktion, erlaubt=bool(self.server.cfg.get("steuern")))
         if ok and aktion == "start" and hasattr(z, "starter_setzen"):
            # Mac-App 0.6.0: Starter merken; „meldung_an“ je Vorgang (Vorgabe aus dem Profil) / remember the starter
            try:
               z.starter_setzen(rest[0], nr, self._benutzer(), str(d.get("meldung_an") or "profil"), d.get("ziel"))
            except ValueError as x:
               text += T.t("c_httpdienst.meldungsziel_ignoriert", "de") % x
         return self._senden(200 if ok else 403, {"ok": ok, "meldung": text})
      return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})

   # ------------------------------------------------------------------ Mac-App 0.7.0: Ladelotse / charging pilot
   def _daten(self, methode, q):
      """POST-JSON oder GET-Parameter als dict. / POST JSON or GET parameters as dict."""
      if methode == "POST":
         try:
            d = json.loads(self._body or b"{}")
            return d if isinstance(d, dict) else {}
         except ValueError:
            return {}
      return {k: v[0] for k, v in q.items() if v}

   def _geraete(self, methode, rest, q):
      """Mac-App 0.8.6: Geräteliste mit Merk-Status (Recht „ansehen“); Ändern und Vergessen mit Recht
      „einstellungen“ (Geräte einrichten – der Maschinenzugang per Token darf das nicht).
      0.8.6: device list with remembered status (right "lesen"); change/forget with right "einstellungen"."""
      from . import geraetemerker as GM
      bild = (self.server.zustand.bild() or {}).get("geraete", [])
      if rest == [] and methode == "GET":
         return self._senden(200, {"geraete": GM.api_liste(bild, self._en),
                                   "ausgeschaltete_anbieten": GM.ausgeschaltete_anbieten(),
                                   # Mac-App 0.9.2: Vorschläge Aufstellort, Recht zum Umbenennen, Höchstlänge
                                   # Mac app 0.9.2: location suggestions, right to rename, maximum length
                                   "orte": GM.orte()[:50], "umbenennen": self._darf_umbenennen(),
                                   "max_laenge": GM.MAX_NAME})
      if len(rest) == 2 and rest[1] == "name":
         return self._geraet_benennen(methode, rest[0], bild, q)
      if rest not in (["merken"], ["vergessen"], ["einstellungen"]):
         return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})
      if methode != "POST":
         return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post_mit_json", self._sp)})
      if self._sitzung is None or not self._darf("einstellungen"):
         return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.m_recht_geraete_einrichten_fehlt", self._sp)})
      d = self._daten(methode, q)
      if rest == ["einstellungen"]:
         if "ausgeschaltete_anbieten" in d:
            GM.ausgeschaltete_anbieten_setzen(bool(d.get("ausgeschaltete_anbieten")))
         return self._senden(200, {"ok": True, "ausgeschaltete_anbieten": GM.ausgeschaltete_anbieten()})
      wert = str(d.get("geraet") or "")[:40]
      mid = GM.merk_id_aufloesen(wert, bild)
      if rest == ["vergessen"]:
         g = GM.vergessen(mid) if mid else None
         if g is None:
            return self._senden(404, {"ok": False, "meldung": T.t("c_api_texte.geraet_unbekannt", self._sp)})
         return self._senden(200, {"ok": True, "vergessen": g})
      merken = d.get("merken")
      if merken not in GM.WERTE:
         return self._senden(400, {"ok": False, "meldung": T.t("c_api_texte.m_merken_muss_eigen_oder_leih_sein", self._sp)})
      name = d.get("name") if isinstance(d.get("name"), str) else None
      if mid:
         g = GM.setzen(mid, merken, name)
      else:
         # eingerichtet, aber noch nie verbunden: Eintrag anlegen / configured but never connected: create entry
         b = next((x for x in bild if x.get("id") == wert), None)
         if b is None:
            return self._senden(404, {"ok": False, "meldung": T.t("c_api_texte.geraet_unbekannt", self._sp)})
         g = GM.merken_fuer(b.get("treiber", ""), b.get("port", ""), "", merken, name=b.get("name", ""),
                            modellname=b.get("modell", ""))
         if name is not None:
            g = GM.setzen(g["id"], merken, name)
      return self._senden(200, {"ok": True, "geraet": g})

   def _darf_umbenennen(self):
      """Mac-App 0.9.2: Ladegeräte umbenennen – angemeldete Benutzer mit Recht „steuern“ (Verwalter haben es immer),
      der Maschinenzugang per Token nur bei eingeschaltetem Schalter „steuern“ der Schnittstelle.
      Mac app 0.9.2: rename chargers – signed-in users with the right "steuern" (administrators always have it), the
      token only with the interface switch "steuern" on."""
      if self._sitzung is not None and self.server.einrichtung is not None:
         return self._darf("steuern")
      return bool(self.server.cfg.get("steuern")) and self._darf("steuern")

   def _geraet_benennen(self, methode, wert, bild, q):
      """Mac-App 0.9.2: POST /api/v1/geraete/<g>/name {anzeigename?, ort?, kanalnamen?} – <g> = Merk-ID (m…) oder
      Geräte-ID (g1). Fehlende Felder bleiben, "" löscht; Steuerzeichen fallen weg, höchstens 40 Zeichen. Ein
      eingerichtetes, noch nie verbundenes Gerät wird dabei gemerkt (ohne Merk-Entscheidung).
      Mac app 0.9.2: rename a charger; missing fields stay, "" deletes; control characters removed, at most 40
      characters. A configured but never connected device gets an entry (without a remember decision)."""
      from . import geraetemerker as GM
      if methode != "POST":
         return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post_mit_json", self._sp)})
      if not self._darf_umbenennen():
         return self._senden(403, {"ok": False, "meldung": T.t("geraetename.recht_fehlt", self._sp)})
      d = self._daten(methode, q)
      wert = GM.bereinigen(wert, 40)
      mid = GM.merk_id_aufloesen(wert, bild)
      if not mid:
         b = next((x for x in bild if x.get("id") == wert), None)
         if b is None:
            return self._senden(404, {"ok": False, "meldung": T.t("geraetename.unbekannt", self._sp)})
         mid = GM.anlegen(b.get("treiber", ""), b.get("port", ""), b.get("name", ""), b.get("modell", ""))["id"]
      def feld(n):
         v = d.get(n)
         return None if v is None else (v if isinstance(v, str) else str(v))
      kn = d.get("kanalnamen")
      g = GM.benennen(mid, feld("anzeigename"), feld("ort"), kn if isinstance(kn, dict) else None)
      if g is None:
         return self._senden(404, {"ok": False, "meldung": T.t("geraetename.unbekannt", self._sp)})
      try:
         self.server.zustand.anzeige_auffrischen()
      except Exception:
         _plog.debug("_Handler._geraet_benennen: Anzeige auffrischen", exc_info=True)
      return self._senden(200, {"ok": True, "meldung": T.t("geraetename.gespeichert", self._sp),
                                "geraet": dict(g, **GM.anzeige_felder(g, self._sp))})

   def _plan_sprache(self, x):
      """Mac-App 0.9.3.1: Anzeigefelder eines Plans (plan_api) bei lang=en durch die _en-Felder ersetzen (wie bisher
      bei lotse/plaene, jetzt auch bei lotse/warten). Felder bleiben, nur Werte ändern sich.
      0.9.3.1: with lang=en replace a plan's display fields by the _en fields (as lotse/plaene did, now lotse/warten
      too). Fields stay, only values change."""
      if not self._en or not isinstance(x, dict):
         return x
      for f in ("status_text", "kanal_text", "zweck_name"):
         if x.get(f + "_en"):
            x[f] = x[f + "_en"]
      # Mac-App 0.9.2: Hinweis „am Ladegerät“ in der Sprache der Anfrage / "at the charger" in the language
      if x.get("am_geraet"):
         x["am_geraet_text"], x["am_geraet_werte"] = x.get("am_geraet_text_en"), x.get("am_geraet_werte_en")
      return x

   def _hand(self, methode, rest, q):
      """Mac-App 0.9.4: Handeingabe – nur neue Pfade unter /api/v1/hand/ (bestehende bleiben unverändert).
      Lesen: Recht „ansehen“; Schreiben: Recht „akkus“ (Token nur mit Schalter „akkus“). Prüffehler → 400 mit
      „meldung“; Plausibilitätshinweise → „warnungen“ (sperren nicht; mit "nur_pruefen": true wird nichts gespeichert).
      0.9.4: manual entry – only new paths under /api/v1/hand/. Read: right "lesen"; write: right "akkus"."""
      from . import handeingabe as H
      d = self._daten(methode, q)
      sp = self._sp

      def fehler(e):
         m = e.args[0] if e.args else e
         return self._senden(400, {"ok": False, "meldung": m.text(sp) if hasattr(m, "text") else str(m)})

      def warn(liste):
         return [x.text(sp) if hasattr(x, "text") else str(x) for x in liste]

      if methode == "GET" and rest == ["geraete"]:
         return self._senden(200, {"geraete": H.geraete_api(sp), "ladezustaende": list(H.LADEZUSTAENDE)})
      if methode == "GET" and rest == ["eigene"]:
         return self._senden(200, {"handgeraete": H.eigene_handgeraete(), "steuerbare": H.eigene_steuerbare()})
      if methode == "GET" and rest == ["funktion"]:
         return self._senden(200, {"geraete": H.geraete_mit_funktion(str(d.get("schluessel") or ""),
                                                                      str(d.get("chemie") or ""))})
      if methode == "GET" and rest in (["vorgaenge"], ["ri"], ["offen"], ["lotse"]):
         nummer = _nummer_aufloesen(str(d.get("akku") or "")[:40]) if d.get("akku") else ""
         if rest == ["offen"]:
            return self._senden(200, {"offen": H.offene(nummer or None)})
         if not nummer:
            return self._senden(400, {"ok": False, "meldung": T.t("c_api_texte.akku_unbekannt", sp)})
         if rest == ["lotse"]:
            # Ladelotse ohne Steuerung: „am Gerät einstellen: …“ / pilot without control: "set on the device: …"
            try:
               k = d.get("kanal")
               return self._senden(200, H.lotse_vorschlag(nummer, str(d.get("treiber") or ""),
                                                          str(d.get("zweck") or "voll"),
                                                          int(k) if str(k or "").isdigit() else None, sp))
            except H.Eingabefehler as e:
               return fehler(e)
         if rest == ["vorgaenge"]:
            nur = str(d.get("nur_hand") or "") in ("1", "true", "ja")
            return self._senden(200, {"akku": nummer, "vorgaenge": [H.vorgang_api(r, sp)
                                                                     for r in H.vorgaenge(nummer, nur)]})
         an = H.ri_anstieg(nummer)
         return self._senden(200, {"akku": nummer, "ri": [H.ri_api(r, sp) for r in H.ri_messungen(nummer)],
                                   "anstieg": (dict(erster_mohm=round(an[0], 1), aktuell_mohm=round(an[1], 1),
                                                    prozent=round(an[2], 1), anzahl=an[3]) if an else None)})
      if methode != "POST":
         return self._senden(405 if rest else 404, {"ok": False, "meldung": T.t("c_api_texte.bitte_post_mit_json", sp)})
      if not self._darf("akkus"):
         return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.recht_akkus_bearbeiten_fehlt", sp)})
      nur = bool(d.get("nur_pruefen"))
      nummer = _nummer_aufloesen(str(d.get("akku") or "")[:40]) if d.get("akku") else ""
      try:
         if rest == ["vorgang"]:
            werte, w = H.vorgang_pruefen(nummer, treiber=str(d.get("treiber") or ""),
                                         programm=str(d.get("programm") or ""), start=d.get("start"),
                                         ende=d.get("ende"), kanal=d.get("kanal"), geladen_mah=d.get("geladen_mah"),
                                         entladen_mah=d.get("entladen_mah"), aus_voll=d.get("aus_voll"),
                                         spannung_v=d.get("spannung_v"), strom_a=d.get("strom_a"),
                                         bemerkung=str(d.get("bemerkung") or ""))
            vid = None if nur else H.vorgang_eintragen(werte)
            return self._senden(200, {"ok": True, "vorgang": vid, "gespeichert": not nur, "warnungen": warn(w)})
         if rest == ["ri"]:
            werte, w = H.ri_pruefen(nummer, d.get("mohm"), treiber=str(d.get("treiber") or ""),
                                    strom_a=d.get("strom_a"), ladezustand=d.get("ladezustand") or "unbekannt",
                                    temp_c=d.get("temp_c"), bemerkung=str(d.get("bemerkung") or ""),
                                    zeit=d.get("zeit"))
            rid = None if nur else H.ri_eintragen(werte)
            from . import merkmale as M
            text, deutlich = M.verpol_ri_hinweis(werte.get("treiber") or None, sp)
            return self._senden(200, {"ok": True, "ri": rid, "gespeichert": not nur, "warnungen": warn(w),
                                      "mohm": werte["mohm"], "verpol_ri": dict(text=text, deutlich=deutlich)})
         if rest == ["eigene"]:
            return self._senden(200, {"ok": True, "handgeraete": H.eigenes_setzen(str(d.get("treiber") or ""),
                                                                                bool(d.get("eigen", True)))})
         if rest == ["ri_loeschen"]:
            return self._senden(200, {"ok": H.ri_loeschen(int(d.get("id")))})
         if rest == ["offen_anlegen"]:
            oid = H.offen_anlegen(nummer, str(d.get("treiber") or ""), str(d.get("programm") or ""),
                                  kanal=d.get("kanal"), start=d.get("start"), dauer_min=d.get("dauer_min"),
                                  erinnern=bool(d.get("erinnern")), strom_a=d.get("strom_a"),
                                  bemerkung=str(d.get("bemerkung") or ""), benutzer=self._benutzer())
            return self._senden(200, {"ok": True, "offen": oid})
         if rest == ["offen_beenden"]:
            vid, w = H.offen_beenden(int(d.get("id")), ende=d.get("ende"), verwerfen=bool(d.get("verwerfen")),
                                     geladen_mah=d.get("geladen_mah"), entladen_mah=d.get("entladen_mah"),
                                     aus_voll=d.get("aus_voll"), spannung_v=d.get("spannung_v"))
            return self._senden(200, {"ok": True, "vorgang": vid, "warnungen": warn(w)})
      except H.Eingabefehler as e:
         return fehler(e)
      except (TypeError, ValueError) as e:
         return self._senden(400, {"ok": False, "meldung": str(e)})
      return self._senden(404, {"fehler": T.t("allgemein.unbekannt", sp)})

   def _lotse(self, methode, rest, q):
      """API des Ladelotsen (Einstellungen, Vorschlag, Pläne, Start …); ausgeschaltet → 403 außer Einstellungen.
         API of the charging pilot (settings, suggestion, plans, start …); when off → 403 except settings."""
      from . import lotse as L
      from .akkudb import akku
      z = self.server.zustand
      quelle = getattr(z, "lotse", None)
      if rest == ["einstellungen"]:
         e = L.einstellungen()
         return self._senden(200, dict(e, name=L.NAME_EN if self._en else L.NAME, name_en=L.NAME_EN,
                                       zwecke={k: v[1 if self._en else 0] for k, v in L.ZWECKE.items()},
                                       zwecke_en={k: v[1] for k, v in L.ZWECKE.items()},
                                       programmiert=bool(getattr(quelle, "programmiert", False))))
      if not L.einstellungen()["an"]:
         return self._senden(403, {"ok": False, "meldung": T.t("vm093k.da_041", self._sp) % L.NAME})
      d = self._daten(methode, q)
      nummer = _nummer_aufloesen(str(d.get("akku") or "")[:40])
      # Mac-App 0.9.3: Rolle „Einfach“ – nur das Programm des Lotsen (eigene Ströme/Programm werden verworfen) und nur
      # „Voll machen“ bzw. der vom Lotsen geplante nächste Schritt.
      # 0.9.3: role "Simple" – only the pilot's program (own currents/program are dropped) and only "charge full" or
      # the next step planned by the pilot.
      if self._einfach():
         d = {k: v for k, v in d.items() if k not in ("ilad", "ientl", "programm")}
         if rest in (["pruefen"], ["start"], ["warten"], ["vorschlag"]) and \
               str(d.get("zweck") or "voll") not in _einfach_zwecke(L, nummer):
            return self._einfach_gesperrt()
      if rest == ["plaene"]:
         # Mac-App 0.8.7: mit Anzeigefeldern (Gerätename · Kanal, Zustand als Satz, DE und EN)
         # 0.8.7: with display fields (device name · channel, state as a sentence, DE and EN)
         L.namen_merken((z.bild() or {}).get("geraete", []))
         pl = [self._plan_sprache(L.plan_api(x)) for x in L.plaene()]
         return self._senden(200, {"plaene": pl})
      if rest == ["meldungen"]:
         ml = L.meldungen(int(d.get("n") or 50))
         # DE: Mac-App 0.9.3.1 (erster Windows-Test): bei lang=en der Text englisch, das Original bleibt in „text_de“
         #     (zusätzliches Feld) – wie bei „ereignisse“.
         # EN: 0.9.3.1 (first Windows test): with lang=en the text in English, the original stays in "text_de"
         #     (additional field) – like "ereignisse".
         if self._en:
            from . import api_texte as _AT
            ml = [dict(m, text=_AT.en(m.get("text")), text_de=m.get("text")) if isinstance(m, dict) else m
                  for m in ml]
         return self._senden(200, {"meldungen": ml})
      if rest == ["erstaufnahme"]:
         a = akku(nummer)
         if a is None:
            return self._senden(404, {"ok": False, "meldung": T.t("c_api_texte.akku_unbekannt", self._sp)})
         if methode != "POST":
            return self._senden(200, {"erstaufnahme": L.erstaufnahme_von(nummer)})
         if not self._darf("akkus"):
            return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.recht_akkus_bearbeiten_fehlt", self._sp)})
         try:
            werte = L.erstaufnahme_bewerten(a, _zahl(d.get("gemessen_ah")), _zahl(d.get("ri_mohm")),
                                            _zahl(d.get("u_leer")))
         except (TypeError, ValueError) as e:
            return self._senden(400, {"ok": False, "meldung": str(e)})
         erg = {"ok": True, "erstaufnahme": L.erstaufnahme_speichern(nummer, werte)}
         # Mac-App 0.9.4: Ri von Hand zusätzlich als Vorgang (neues Feld „ri_vorgang“, bestehende unverändert)
         # 0.9.4: manual Ri additionally as a run (new field "ri_vorgang", existing fields unchanged)
         if _zahl(d.get("ri_mohm")):
            try:
               from . import handeingabe as H
               erg["ri_vorgang"] = H.erstaufnahme_ri(nummer, _zahl(d.get("ri_mohm")))
            except (ValueError, TypeError) as e:
               _plog.warning("lotse/erstaufnahme: Ri-Vorgang nicht gespeichert: %s", e)
         return self._senden(200, erg)
      if rest == ["abbrechen"]:
         # Mac-App 0.8.6: braucht keine Lotse-Quelle, nur Plan und Zustand / needs no pilot source
         if methode != "POST":
            return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post_mit_json", self._sp)})
         if not self._darf("steuern"):
            return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.recht_kanaele_steuern_fehlt", self._sp)})
         return self._lotse_abbrechen(L, z, nummer, d)
      if quelle is None:
         return self._senden(503, {"ok": False, "meldung": T.t("vm093k.da_043", self._sp) % L.NAME})
      if rest == ["vorschlag"]:
         a = akku(nummer)
         if a is None:
            return self._senden(404, {"ok": False, "meldung": T.t("c_api_texte.akku_unbekannt", self._sp)})
         if a["vorlage_id"] is None or a["vname"] is None:
            return self._senden(400, {"ok": False, "meldung": T.t("c_api_texte.dem_akku_ist_kein_akkutyp", self._sp)})
         zweck = str(d.get("zweck") or "voll")
         if zweck not in L.ZWECKE:
            return self._senden(400, {"ok": False, "meldung": T.t("c_api_texte.zweck_unbekannt", self._sp)})
         try:
            e = quelle.bewerten(a, zweck)
         except Exception as x:
            return self._senden(500, {"ok": False, "meldung": str(x)})
         hinweis, bestaetigen = L.leer_voll_hinweis(a) if zweck == "leer_voll" else ("", False)
         erg = dict(_ohne_objekte(e), ok=True, akku=nummer, vorschlaege=L.vorschlaege(a),
                    hinweis=hinweis, bestaetigen=bestaetigen)
         # Mac-App 0.9.2: der Vorschlag steht nicht noch einmal unter den Alternativen (App zeigte ihn doppelt)
         # 0.9.2: the suggestion is not repeated among the alternatives (the app showed it twice)
         v0 = erg.get("vorschlag")
         if isinstance(v0, dict):
            erg["alternativen"] = [x for x in (erg.get("alternativen") or [])
                                   if not (isinstance(x, dict) and x.get("gid") == v0.get("gid")
                                           and x.get("kanal") == v0.get("kanal"))]
         if self._en:
            erg["zweck_name"] = L.ZWECKE.get(zweck, (zweck, zweck))[1]
            from . import api_texte as _AT
            _AT.lotse_en(erg)                    # Mac-App 0.9.2: Kanäle, Programme, Gründe englisch / in English
            # DE: Mac-App 0.9.3.1 (erster Windows-Test): auch die Zweck-Vorschläge (name, grund) englisch
            # EN: 0.9.3.1 (first Windows test): the purpose suggestions (name, grund) in English too
            for v_ in erg.get("vorschlaege") or []:
               if isinstance(v_, dict):
                  v_["name"] = L.ZWECKE.get(v_.get("zweck"), (v_.get("name"), v_.get("name")))[1]
                  v_["grund"] = _AT.en(v_.get("grund"))
         # Mac-App 0.8.5: Kann der Dienst nicht selbst programmieren, steht je Kanal dabei, was am Gerät einzustellen
         # ist („einstellen“), dazu ein fertiger Satz für den Vorschlag („einstellen_hinweis“).
         # 0.8.5: if the service cannot program, each channel lists what to set on the device ("einstellen").
         programmiert = bool(getattr(quelle, "programmiert", True))
         erg["programmiert"] = programmiert
         erg["einstellen"], erg["einstellen_hinweis"] = [], ""
         if not programmiert and hasattr(quelle, "einstellen"):
            def einst(x):
               """Was an dem Gerät einzustellen wäre (Fehler → None). / what would have to be set on the device
                  (error → None)."""
               if not isinstance(x, dict) or "gid" not in x:
                  return None
               try:
                  return quelle.einstellen(nummer, x["gid"], x["kanal"], x.get("programm"), x.get("ilad"),
                                           x.get("ientl"))
               except Exception:
                  _plog.warning("_Handler._lotse.einst: Einstellen des Geräts fehlgeschlagen, Aufrufer", exc_info=True)
                  return None
            for x in [erg.get("vorschlag"), erg.get("belegt_besser"), erg.get("nicht_verbunden_besser")] + \
                  list(erg.get("alternativen") or []):
               if isinstance(x, dict):
                  x["einstellen"] = einst(x) or []
            v = erg.get("vorschlag")
            if isinstance(v, dict):
               erg["einstellen"] = v["einstellen"]
               erg["einstellen_hinweis"] = L.einstellen_text(v["einstellen"], self._en)
         # Mac-App 0.9.3: Flachkopf-Hinweis schon beim Einlegen (Webseite/App zeigen ihn beim Schritt „Einlegen“)
         # 0.9.3: flat-top hint already when inserting (web page/app show it at the "insert" step)
         from . import flachkopf as _FK
         erg["flachkopf_hinweis"] = _FK.einlegen_hinweis(nummer, self._sp)
         return self._senden(200, erg)
      if rest in (["pruefen"], ["start"], ["warten"], ["plan_entfernen"], ["abbrechen"]):
         if methode != "POST":
            return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post_mit_json", self._sp)})
         if not self._darf("steuern"):
            return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.recht_kanaele_steuern_fehlt", self._sp)})
         if rest == ["plan_entfernen"]:
            L.plan_entfernen(nummer)
            return self._senden(200, {"ok": True})
         if rest == ["abbrechen"]:
            return self._lotse_abbrechen(L, z, nummer, d)
         try:
            gid, kanal = str(d.get("geraet") or ""), int(d.get("kanal"))
         except (TypeError, ValueError):
            return self._senden(400, {"ok": False, "meldung": T.t("c_api_texte.geraet_und_kanal_angeben", self._sp)})
         zweck = str(d.get("zweck") or "voll")
         if zweck not in L.ZWECKE:
            return self._senden(400, {"ok": False, "meldung": T.t("c_api_texte.zweck_unbekannt", self._sp)})
         if akku(nummer) is None:
            return self._senden(404, {"ok": False, "meldung": T.t("c_api_texte.akku_unbekannt", self._sp)})
         if rest == ["warten"]:
            # Mac-App 0.8.6: "verbindung": true → warten, bis das ausgeschaltete Gerät verbunden ist
            # 0.8.6: "verbindung": true → wait until the switched-off device is connected
            verb = d.get("verbindung") in (True, 1, "1", "true")
            name = ""
            if verb:
               g = next((x for x in (z.bild() or {}).get("geraete", []) if x.get("id") == gid), None)
               if g is None:
                  return self._senden(404, {"ok": False, "meldung": T.t("c_api_texte.geraet_unbekannt", self._sp)})
               name = g.get("name") or gid
            try:
               plan = L.warten_anlegen(nummer, zweck, gid, kanal, verb, name, self._benutzer())
            except L.PlanVorhanden as x:
               # Mac-App 0.8.7: zweiter offener Plan für denselben Akku → 409 mit verständlichem Text
               # 0.8.7: second open plan for the same battery → 409 with a clear text
               return self._senden(409, {"ok": False, "meldung": x.text_en if self._en else x.text,
                                         "plan": self._plan_sprache(L.plan_api(x.plan))})
            # Mac-App 0.9.3.1 (erster Windows-Test): Anzeigefelder des Plans in der Sprache der Anfrage
            # 0.9.3.1 (first Windows test): display fields of the plan in the language of the request
            return self._senden(200, {"ok": True, "plan": self._plan_sprache(L.plan_api(plan))})
         if rest == ["pruefen"]:
            from . import lotse_quelle as LQ
            try:
               x, fehler, abw = quelle._im_gui(lambda: LQ.plan_pruefen(
                  nummer, zweck, gid, kanal, quelle.geraete(), _zahl(d.get("ilad")), _zahl(d.get("ientl")),
                  d.get("programm"))) if hasattr(quelle, "_im_gui") else LQ.plan_pruefen(
                  nummer, zweck, gid, kanal, quelle.geraete(), _zahl(d.get("ilad")), _zahl(d.get("ientl")),
                  d.get("programm"))
               u = quelle.spannung(gid, kanal)
            except Exception as ex:
               return self._senden(500, {"ok": False, "meldung": str(ex)})
            ok_u, stufe, text_u = L.spannung_pruefen(akku(nummer), u, _zahl(d.get("u_vorher")))
            return self._senden(200, {"ok": x is not None and ok_u, "kanal": _ohne_objekte(x) if x else None,
                                      "fehler": fehler, "abweichung": abw, "spannung": u,
                                      "spannung_stufe": stufe, "spannung_text": text_u})
         # start: nur auf ausdrücklichen Auftrag (bestaetigt) und wenn Steuern erlaubt / only on explicit request
         if not self.server.cfg.get("steuern"):
            return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.steuern_ueber_die_schnittstelle_ist", self._sp)})
         if d.get("bestaetigt") is not True:
            return self._senden(400, {"ok": False, "meldung": T.t("c_api_texte.leg_los_muss_ausdruecklich_bestaetigt", self._sp)})
         # Mac-App 0.9.3: Rolle „Einfach“ – auch über lotse/start Spannung prüfen; Warnung sperrt (wie einfach/start)
         # 0.9.3: role "Simple" – check the voltage via lotse/start too; a warning blocks (like einfach/start)
         if self._einfach():
            from . import texte as _T
            try:
               u_e = quelle.spannung(gid, kanal)
            except Exception:
               _plog.debug("_Handler._lotse: Spannung optional", exc_info=True)
               u_e = None
            if self._einfach_spannung_sperre(L, _T, nummer, u_e):
               return None                    # Ablehnung ist gesendet / refusal has been sent
         # Mac-App 0.8.7: Doppeltipp-Schutz – läuft für den Akku schon ein Plan oder gerade ein Start, 409
         # 0.8.7: double-tap guard – if a plan is already running or a start is in progress for the battery, 409
         lauf = next((x for x in L.plaene() if x.get("nummer") == nummer and x.get("zustand") == "laeuft"), None)
         if lauf is not None:
            return self._senden(409, {"ok": False, "meldung": L.PlanVorhanden(lauf).text_en if self._en
                                      else L.PlanVorhanden(lauf).text, "plan": L.plan_api(lauf)})
         with _STARTS_LOCK:
            if nummer in _STARTS:
               return self._senden(409, {"ok": False, "meldung": T.t("c_api_texte.m_fuer_akku_laeuft_gerade_schon_ein", self._sp)
                                         % nummer})
            _STARTS.add(nummer)
         # Mac-App 0.9.3.1: "plan_konflikt_bestaetigt": true = Rückfrage zum Plan-Konflikt mit Ja beantwortet
         # 0.9.3.1: "plan_konflikt_bestaetigt": true = the plan conflict question was answered with yes
         kw = {"plan_konflikt_ok": True} if d.get("plan_konflikt_bestaetigt") in (True, 1, "1", "true") else {}
         try:
            erg = quelle.starten(nummer, zweck, gid, kanal, _zahl(d.get("ilad")), _zahl(d.get("ientl")),
                                 d.get("programm"), self._benutzer(), **kw)
         except Exception as ex:
            _plog.exception("_Handler._lotse: Lotse-Start")
            return self._senden(500, {"ok": False, "meldung": str(ex)})
         finally:
            with _STARTS_LOCK:
               _STARTS.discard(nummer)
         ok, text = erg[0], erg[1]
         zusatz = dict(erg[2]) if len(erg) > 2 and erg[2] else {}
         if ok and hasattr(z, "starter_setzen"):
            try:
               z.starter_setzen(gid, kanal, self._benutzer(), str(d.get("meldung_an") or "profil"), d.get("ziel"))
            except ValueError:
               pass
         antwort = {"ok": ok, "meldung": text}
         # DE: Mac-App 0.9.3.1: neue Felder (bestehende bleiben): Plan-Konflikt (code, rueckfrage, konflikte) bzw.
         #     beendeter Endstufen-Partner (partner_beendet, entnehmen).
         # EN: 0.9.3.1: new fields (existing ones stay): plan conflict (code, rueckfrage, konflikte) or ended
         #     output-stage partner (partner_beendet, entnehmen).
         liste = zusatz.pop("konflikt_liste", None)
         if liste:
            antwort.update(code="plan_konflikt", rueckfrage=L.konflikt_text(liste, self._sp),
                           konflikte=L.konflikt_api(liste, self._sp))
            antwort["meldung"] = L.konflikt_text(liste, self._sp, "plan0931.konflikt_api")
         from . import texte as _TX
         antwort.update({k_: (v_.text(self._sp) if isinstance(v_, _TX.KText) else v_) for k_, v_ in zusatz.items()})
         return self._senden(200 if ok else 409, antwort)
      return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})

   def _lotse_abbrechen(self, L, z, nummer, d):
      """Mac-App 0.8.6: begonnenen Lotse-Vorgang abbrechen. {"akku", "stoppen": true|false}. stoppen = laufenden
      Kanal stoppen (Schalter „steuern“ muß an sein, sonst 403 mit Hinweis – der Plan bleibt dann bestehen);
      false = nur den Plan beenden, der Kanal läuft weiter.
      0.8.6: abort a started pilot process; stoppen = stop the running channel (needs the control switch, else 403
      and the plan stays); false = end the plan only, the channel keeps running."""
      p = next((x for x in L.plaene() if x.get("nummer") == nummer), None)
      if p is None:
         return self._senden(404, {"ok": False, "meldung": T.t("c_api_texte.m_kein_plan_fuer_akku", self._sp) % nummer})
      # Mac-App 0.9.3: Rolle „Einfach“ bricht nur eigene Vorgänge ab / role "Simple" aborts only own processes
      if self._einfach() and str(p.get("benutzer") or "").lower() != self._benutzer().lower():
         return self._senden(403, {"ok": False, "code": "einfach", "meldung": T.t("einfach.nur_eigene", self._sp)})
      stoppen = d.get("stoppen") in (True, 1, "1", "true")
      gestoppt = False
      if stoppen and p.get("zustand") == "laeuft":
         if not self.server.cfg.get("steuern"):
            return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.m_steuern_ueber_die_schnittstelle_ist_ausgeschaltet", self._sp)})
         try:
            ok, text = z.ausfuehren(p.get("gid"), int(p.get("kanal", 0)), "stopp", erlaubt=True)
         except Exception as ex:
            ok, text = False, str(ex)
         if not ok:
            from .texte import KText as _KT           # Mac-App 0.9.3.1: Katalog / catalogue
            return self._senden(409, {"ok": False, "meldung": text or _KT("aufr0931.api_stoppen_fehlgeschlagen")})
         gestoppt = True
      L.plan_entfernen(nummer)
      # gespeichert deutsch (die Ladelotse-Liste übersetzt bei der Anzeige) / stored in German (translated on display)
      L.melden(T.t("c_api_texte.m_ladelotse_akku_vorgang_abgebrochen_kanal_gestoppt" if gestoppt else (
         "c_api_texte.m_ladelotse_akku_vorgang_abgebrochen_kanal_laeuft" if p.get("zustand") == "laeuft"
         else "vm093j.ll_02"), "de") % nummer, nummer)
      return self._senden(200, {"ok": True, "gestoppt": gestoppt,
                                "meldung": T.t("c_api_texte.m_vorgang_abgebrochen_kanal_gestoppt" if gestoppt
                                               else "c_api_texte.m_vorgang_abgebrochen", self._sp)})

   # ------------------------------------------------------------------ Mac-App 0.9.3: Rolle „Einfach“ / role "Simple"
   def _einfach_api(self, methode, r, q):
      """Startseite der Rolle „Einfach“ (Webseite und App): GET einfach/stand (Kacheln mit Ampel, eigene Pläne),
      GET einfach/vorschlag?akku=<Scan> (ein Kanal mit dem Programm des Lotsen, kurze Texte), POST einfach/start
      {akku, geraet, kanal} (Spannung prüfen, dann Start wie lotse/start), POST einfach/quittieren {geraet, kanal}.
      Auch für andere Benutzer und das Token nutzbar (z. B. Bedienfeld); die Rechte gelten wie sonst.
      start page of the role "Simple" (web page and app): stand, vorschlag, start, quittieren. Usable by other users
      and the token too (e.g. kiosk); rights apply as usual."""
      from . import einfach as EF, lotse as L
      from .akkudb import akku
      sp = self._sp
      z = self.server.zustand
      quelle = getattr(z, "lotse", None)
      if methode in ("GET", "HEAD") and r in ([], ["stand"]):
         L.namen_merken((z.bild() or {}).get("geraete", []))
         pl = []
         for x in L.plaene():
            x = L.plan_api(x)
            if self._en:
               x["status_text"], x["kanal_text"], x["zweck_name"] = x["status_text_en"], x["kanal_text_en"], \
                  x["zweck_name_en"]
               if x.get("am_geraet"):
                  x["am_geraet_text"] = x["am_geraet_text_en"]
            pl.append(x)
         wer = self._benutzer() if self._einfach() else None
         d = EF.stand(z, sp, wer, pl)
         d.update(einfach=self._einfach(), benutzer=self._benutzer(),
                  drucken=bool(self.server.cfg.get("drucken")) and self._darf("drucken"),
                  steuern=bool(self.server.cfg.get("steuern")) and self._darf("steuern"),
                  lotse=bool(L.einstellungen()["an"]) and quelle is not None)
         if not d["steuern"]:
            d["steuern_hinweis"] = T.t("einfach.steuern_aus", sp)
         return self._senden(200, d)
      if methode in ("GET", "HEAD") and r == ["vorschlag"]:
         return self._einfach_vorschlag(L, EF, T, akku, quelle, q)
      if methode != "POST":
         return self._senden(405 if r in (["start"], ["quittieren"]) else 404, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})
      d = self._daten(methode, q)
      if r == ["quittieren"]:
         if not self._darf("steuern"):
            return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.recht_kanaele_steuern_fehlt", self._sp)})
         ok, k = EF.quittieren(z, str(d.get("geraet") or ""), d.get("kanal"), self._benutzer())
         return self._senden(200 if ok else 409, {"ok": ok, "meldung": T.t(k, sp)})
      if r == ["start"]:
         nummer = _nummer_aufloesen(str(d.get("akku") or "")[:40])
         try:
            gid, kanal = str(d.get("geraet") or ""), int(d.get("kanal"))
         except (TypeError, ValueError):
            return self._senden(400, {"ok": False, "meldung": T.t("c_api_texte.geraet_und_kanal_angeben", self._sp)})
         if akku(nummer) is None:
            return self._senden(404, {"ok": False, "code": "nicht_im_bestand",
                                      "meldung": T.t("einfach.nicht_im_bestand", sp)})
         if quelle is None or not L.einstellungen()["an"]:
            return self._senden(503, {"ok": False, "meldung": T.t("einfach.lotse_fehlt", sp)})
         if not self._darf("steuern"):
            return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.recht_kanaele_steuern_fehlt", self._sp)})
         if not self.server.cfg.get("steuern"):
            return self._senden(403, {"ok": False, "meldung": T.t("einfach.steuern_aus", sp)})
         zweck = _einfach_zwecke(L, nummer)[-1]
         # Spannung prüfen wie „Liegt drin – Spannung prüfen“: Fehler → kein Start, klare Handlungsanweisung
         # check the voltage like "it's in – check voltage": error → no start, clear instruction
         try:
            u = quelle.spannung(gid, kanal)
         except Exception:
            _plog.debug("_Handler._einfach_api: Spannung optional", exc_info=True)
            u = None
         if self._einfach_spannung_sperre(L, T, nummer, u):
            return None                       # Ablehnung ist gesendet / refusal has been sent
         auftrag = dict(akku=nummer, zweck=zweck, geraet=gid, kanal=kanal, bestaetigt=True)
         # Mac-App 0.9.3.1: Rückfrage zum Plan-Konflikt (409 code „plan_konflikt“) wie bei lotse/start bestätigbar
         # 0.9.3.1: the plan conflict question (409 code "plan_konflikt") can be confirmed as with lotse/start
         if d.get("plan_konflikt_bestaetigt") in (True, 1, "1", "true"):
            auftrag["plan_konflikt_bestaetigt"] = True
         self._body = json.dumps(auftrag).encode()
         return self._lotse("POST", ["start"], {})
      return self._senden(404, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})

   def _einfach_spannung_sperre(self, L, T, nummer, u):
      """Mac-App 0.9.3: Spannungsprüfung vor dem Start für die Rolle „Einfach“. „fehler“ → 409 code „spannung“ (Akku
      sitzt nicht richtig); „warnung“ (z. B. sehr leer, tiefentladen) SPERRT bei dieser Rolle ebenfalls → 409 code
      „spannung_warnung“ mit dem Grund und „bitte einen Verwalter fragen“. Andere Rollen werden nur gewarnt.
      Rückgabe True, wenn die Ablehnung schon gesendet ist, sonst None (Start erlaubt).
      0.9.3: voltage check before the start for the role "Simple". "fehler" → 409 code "spannung"; "warnung" also
      BLOCKS for this role → 409 code "spannung_warnung" with the reason and "please ask an administrator". Other
      roles are only warned. Returns True if the refusal has been sent, otherwise None (start allowed)."""
      from .akkudb import akku
      ok_u, stufe, text_u = L.spannung_pruefen(akku(nummer), u)
      if stufe not in ("fehler", "warnung"):
         return None
      if self._en:
         from . import api_texte as AT
         text_u = AT.en(text_u)
      sp = self._sp
      if stufe == "fehler":
         self._senden(409, {"ok": False, "code": "spannung", "spannung_stufe": stufe, "spannung_text": text_u,
                            "meldung": T.t("einfach.sitzt_nicht", sp), "anweisung": text_u})
      else:
         self._senden(409, {"ok": False, "code": "spannung_warnung", "spannung_stufe": stufe,
                            "spannung_text": text_u, "anweisung": "",
                            "meldung": T.t("einfach.spannung_gesperrt", sp, text=text_u)})
      return True

   def _einfach_vorschlag(self, L, EF, T, akku, quelle, q):
      """Mac-App 0.9.3: Vorschlag für die einfache Oberfläche – Scan auflösen, Zweck festlegen („Voll machen“ oder
      geplanter nächster Schritt), EIN Kanal mit dem Programm des Lotsen, kurze Texte mit Handlungsanweisung.
      0.9.3: suggestion for the simple UI – resolve the scan, fix the purpose, ONE channel with the pilot's program,
      short texts with an instruction."""
      from . import scan
      sp = self._sp
      tx = (q.get("akku") or [""])[0][:200].strip()
      if not tx:
         return self._senden(400, {"ok": False, "meldung": T.t("einfach.scan_leer", sp)})
      s = scan.aufloesen(tx)
      if s.get("art") != "akku":
         return self._senden(404, {"ok": False, "code": "nicht_im_bestand", "meldung": T.t("einfach.nicht_im_bestand", sp)})
      nummer = s["nummer"]
      a = akku(nummer)
      if a is None or a["vorlage_id"] is None or a["vname"] is None:
         return self._senden(400, {"ok": False, "code": "kein_akkutyp", "meldung": T.t("einfach.kein_akkutyp", sp)})
      if quelle is None or not L.einstellungen()["an"]:
         return self._senden(503, {"ok": False, "meldung": T.t("einfach.lotse_fehlt", sp)})
      lauf = next((x for x in L.plaene() if x.get("nummer") == nummer and x.get("zustand") == "laeuft"), None)
      bez = (s.get("akku") or {}).get("bezeichnung") or a["vname"] or ""
      from . import flachkopf as _FK
      # Mac-App 0.9.3: Flachkopf-Hinweis schon beim Schritt „Akku einlegen“ / flat-top hint at the "insert" step
      erg = dict(ok=True, akku=nummer, bezeichnung=bez, kanal=None, warten=None, einstellen_hinweis="",
                 flachkopf_hinweis=_FK.einlegen_hinweis(nummer, sp))
      if lauf is not None:
         erg.update(meldung=T.t("einfach.laeuft_schon", sp, titel=L.kanal_text(lauf.get("gid"), lauf.get("kanal"),
                                                                               self._en)), laeuft=True)
         return self._senden(200, erg)
      zweck = _einfach_zwecke(L, nummer)[-1]
      erg.update(zweck=zweck, zweck_name=L.ZWECKE.get(zweck, (zweck, zweck))[1 if self._en else 0])
      try:
         e = quelle.bewerten(a, zweck)
      except Exception as x:
         return self._senden(500, {"ok": False, "meldung": str(x)})
      v = e.get("vorschlag")
      tit = (lambda x: x.get("titel_en") or x.get("titel")) if self._en else (lambda x: x.get("titel"))
      if isinstance(v, dict):
         erg["kanal"] = dict(gid=v["gid"], kanal=v["kanal"], titel=tit(v), dauer_s=v.get("dauer_s"),
                             programm_name=v.get("programm_name"), dauer_text=EF._dauer(v.get("dauer_s"), sp))
         erg["meldung"] = T.t("einfach.einlegen", sp, titel=tit(v))
         if not bool(getattr(quelle, "programmiert", True)) and hasattr(quelle, "einstellen"):
            try:
               erg["einstellen_hinweis"] = L.einstellen_text(quelle.einstellen(
                  nummer, v["gid"], v["kanal"], v.get("programm"), v.get("ilad"), v.get("ientl")) or [], self._en)
            except Exception:
               _plog.warning("_Handler._einfach_vorschlag: Einstellhinweis fehlt, Fehler beim", exc_info=True)
      elif isinstance(e.get("belegt_besser"), dict) or (e.get("alle") or []):
         b = e.get("belegt_besser") or (e.get("alle") or [None])[0]
         erg["warten"] = dict(gid=b["gid"], kanal=b["kanal"], titel=tit(b), restzeit_s=b.get("restzeit_s"),
                              zweck=zweck)
         erg["meldung"] = T.t("einfach.kein_frei", sp)
      elif isinstance(e.get("nicht_verbunden_besser"), dict):
         nv = e["nicht_verbunden_besser"]
         erg["meldung"] = T.t("einfach.geraet_aus", sp, titel=tit(nv))
      else:
         erg["meldung"] = T.t("einfach.kein_kanal_passt", sp)
      return self._senden(200, erg)

   def _auswertung(self, methode, rest, q):
      """Mac-App 0.8.0: Auswertung lesen (Recht „ansehen“): Läufe eines Akkus, Statistik/Reihe/Zweipunkt/CSV je
      Vorgang, Kapazitätstrend. Nur GET. / analysis (read only): runs, statistics, series, two-point, CSV, trend."""
      from . import auswertung as AW
      # Mac-App 0.8.9: Beschneiden und Zurücksetzen (POST, Recht „akkus“) / trimming and reset (POST, right "akkus")
      if rest in (["beschneiden"], ["zuruecksetzen"]):
         return self._beschneiden(methode, rest[0], q)
      if methode != "GET":
         return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.nur_get", self._sp)})

      def p(n, v=""):
         return (q.get(n) or [v])[0]

      def zahl(n, v=None):
         """Abfragewert als float, sonst die Vorgabe. / query value as float, otherwise the default."""
         try:
            return float(p(n)) if p(n) != "" else v
         except ValueError:
            return v
      from .akkudb import nummer_belegt
      if rest == ["laeufe"]:
         nr = nummer_belegt(p("akku")) or p("akku")
         return self._senden(200, {"akku": nr, "laeufe": [dict(vorgang=v["id"], akku=v["nummer"], ende=v["ende"],
                                                                programm=v["programm"])
                                                           for v in AW.laeufe_fuer(nr, p("gleiche") == "1")]})
      if rest == ["trend"]:
         from . import verlauf
         nr = nummer_belegt(p("akku")) or p("akku")
         d = verlauf.daten(nr)
         if not d:
            return self._senden(404, {"ok": False, "meldung": T.t("c_api_texte.akku_unbekannt", self._sp)})
         tr = AW.trend(d["kap"], d["cnenn"], zahl("schwelle", 80.0), p("ausreisser", "1") != "0")
         if tr:
            tr = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in tr.items() if k not in ("a", "b")}
         return self._senden(200, {"akku": nr, "cnenn": d["cnenn"], "kapazitaeten": [
            dict(zeit=t.isoformat(), ah=ah, prozent=pr) for t, ah, pr in d["kap"]], "trend": tr})
      if rest in (["lauf"], ["csv"], ["zweipunkt"]):
         try:
            vid = int(p("vorgang"))
         except ValueError:
            return self._senden(400, {"ok": False, "meldung": T.t("c_api_texte.vorgang_fehlt", self._sp)})
         from .akkudb import db
         with db() as c:
            r = c.execute("SELECT messdatei, nummer FROM vorgaenge WHERE id=?", (vid,)).fetchone()
         l = AW.lauf_lesen(r["messdatei"]) if r else None
         if l is None:
            return self._senden(404, {"ok": False, "meldung": T.t("c_api_texte.vorgang_oder_messdatei_nicht_gefunden", self._sp)})
         if rest == ["csv"]:
            # Mac-App 0.8.9: berechnet=1 hängt Leistung, Energie und Ri-Schätzwert an / adds computed columns
            return self._senden(200, AW.csv_text(l, mit_berechnet=p("berechnet") == "1").encode("utf-8"),
                                "text/csv; charset=utf-8")
         x = p("x", "zeit") if p("x", "zeit") in ("zeit", "ladung") else "zeit"
         if rest == ["zweipunkt"]:
            m = AW.zweipunkt(l, zahl("x1", 0.0), zahl("x2", 0.0), x)
            return self._senden(200, {"vorgang": vid, "messung": m})
         y = p("y", "u") if p("y", "u") in dict(AW.ALLE_REIHEN) else "u"      # 0.8.9: auch p, e, ri
         werte = AW.reihe(l, x, y, p("je_zelle") == "1")
         schritt = max(1, len(werte) // 600)          # höchstens ~600 Punkte / at most ~600 points
         grenzen = {k: zahl(k) for k in ("u_max", "u_min", "i_max", "t_max", "dauer_max_h")}
         from . import beschneiden as BS
         return self._senden(200, {"vorgang": vid, "akku": r["nummer"], "programm": l["programm"],
                                   "start": l["start"].isoformat() if l.get("start") else None,
                                   "beschnitten": BS.original_von(r["messdatei"]) is not None,
                                   "statistik": AW.statistik(l, grenzen), "x": x, "y": y,
                                   "reihe": [[round(a, 3), round(b, 4)] for a, b in werte[::schritt]]})
      return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})

   def _beschneiden(self, methode, was, q):
      """Mac-App 0.8.9: POST auswertung/beschneiden {"vorgang", "von_s", "bis_s" (fehlt = bis zum Ende), "start"
      ("JJJJ-MM-TT HH:MM[:SS]", fehlt = alte Startzeit + von_s)} bzw. POST auswertung/zuruecksetzen {"vorgang"}.
      Recht „akkus“ (Token nur mit Schalter „akkus“). Das Original bleibt immer erhalten.
      0.8.9: trim a run's measurement file / reset to the original; right "akkus"; the original is always kept."""
      import os
      from . import beschneiden as BS
      if methode != "POST":
         return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post_mit_json", self._sp)})
      if not self._darf("akkus"):
         return self._senden(403, {"ok": False, "meldung": T.t("vm093k.da_044", self._sp)})
      d = self._daten(methode, q)
      try:
         vid = int(d.get("vorgang"))
      except (TypeError, ValueError):
         return self._senden(400, {"ok": False, "meldung": T.t("c_api_texte.vorgang_fehlt", self._sp)})
      try:
         if was == "beschneiden":
            erg = BS.vorgang_beschneiden(vid, d.get("von_s") or 0, d.get("bis_s"), d.get("start") or None)
         else:
            erg = BS.vorgang_zuruecksetzen(vid)
      except (BS.Fehler, TypeError, ValueError) as e:
         return self._senden(400, {"ok": False, "meldung": str(e)})
      except OSError as e:
         return self._senden(500, {"ok": False, "meldung": str(e)})
      antwort = {"ok": True, "vorgang": vid, "datei": os.path.basename(erg["pfad"]),
                 "start": erg["start"].isoformat() if erg.get("start") else None}
      if was == "beschneiden":
         antwort.update(punkte=erg["punkte"], dauer_s=erg["dauer_s"], von_s=erg["von_s"], bis_s=erg["bis_s"],
                        original=os.path.basename(erg["original"]))
      return self._senden(200, antwort)

   def _akku_anlegen(self, methode, was, q):
      """Mac-App 0.8.8: GET akkus/auswahl (Recht „ansehen“) – Formularwerte; POST akkus/typ und akkus/neu (Recht
      „akkus“, beim Token zusätzlich Schalter „akkus“). akkus/neu mit "etikett": true druckt gleich (Recht „drucken“,
      Schalter „drucken“; "ungerade": doppelt|sammeln|leer, "drucker"). Antwort enthält "etikett" (frage = fragen |
      immer | nie, moeglich, grund, ungerade, warteschlange).
      0.8.8: form values; create type / battery; optionally print the label right away."""
      from . import akku_anlegen as AN
      from . import api_texte as AT
      tr = (lambda x: AT.en(x)) if self._en else (lambda x: x)
      if was == "auswahl" and methode == "GET":
         # Mac-App 0.9.2: Vorlagen „schnell anlegen“ in der Sprache des Aufrufers, gesperrt nach den bekannten Geräten
         # 0.9.2: quick templates in the caller's language, locked depending on the known devices
         from . import schnellvorlagen as _SV092
         try:
            bild = (self.server.zustand.bild() or {}).get("geraete") or []
         except Exception:
            _plog.debug("_Handler._akku_anlegen: Gerätebild optional", exc_info=True)
            bild = []
         d = AN.auswahl(self._sp, _SV092.bekannte_treiber(bild))
         # DE: Mac-App 0.9.3.1 (erster Windows-Test): Anzeigenamen (Akkutypen, Profile) in der Sprache der Anfrage;
         #     die Bauformen sind gespeicherte Werte und bleiben, ihre Anzeige steht zusätzlich in „bauformen_text“.
         # EN: 0.9.3.1 (first Windows test): display names (battery types, profiles) in the language of the request;
         #     the form factors are stored values and stay, their display is added in "bauformen_text".
         if self._en:
            d["akkutypen"] = {k: T.uebersetzen(n, "en") for k, n in d["akkutypen"].items()}
            d["profile"] = {k: T.uebersetzen(n, "en") for k, n in d["profile"].items()}
            for t_ in d.get("typen") or []:
               t_["akkutyp_name"] = T.uebersetzen(t_.get("akkutyp_name"), "en")
         d["bauformen_text"] = {b_: T.uebersetzen(b_, self._sp) for b_ in d.get("bauformen") or []}
         d["darf_anlegen"] = self._darf("akkus")
         d["etikett"].update(AN.etikett_info(self._darf("drucken"), bool(self.server.cfg.get("drucken"))))
         return self._senden(200, d)
      if was not in ("typ", "neu"):
         return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})
      if methode != "POST":
         return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post_mit_json", self._sp)})
      if not self._darf("akkus"):
         from .texte import KText as _KT              # Mac-App 0.9.3.1: Katalog / catalogue
         return self._senden(403, {"ok": False, "meldung": tr(_KT("aufr0931.api_recht_akkus"))})
      d = self._daten(methode, q)
      wer = self._benutzer() or "Handy/Webseite"
      try:
         if was == "typ":
            # Mac-App 0.9.2: aus einer gesperrten Vorlage „schnell anlegen“ wird kein Akkutyp (Einweg, kein Gerät)
            # 0.9.2: no battery type from a locked quick template (primary cell, no suitable device)
            if d.get("schnellvorlage"):
               from . import schnellvorlagen as _SV092
               v = _SV092.vorlage(str(d.get("schnellvorlage")))
               try:
                  bild = (self.server.zustand.bild() or {}).get("geraete") or []
               except Exception:
                  _plog.debug("_Handler._akku_anlegen: Gerätebild optional", exc_info=True)
                  bild = []
               if v is not None:
                  grund = _SV092.sperrgrund(v, _SV092.familien_der_treiber(_SV092.bekannte_treiber(bild)), self._sp)
                  if grund:
                     return self._senden(400, {"ok": False, "meldung": grund})
                  # Mac-App 0.9.3: Flachkopf-Variante setzt das Merkmal, auch wenn der Aufrufer es nicht mitschickt
                  # 0.9.3: a flat-top variant sets the attribute even if the caller does not send it
                  if v.get("flachkopf") and "flachkopf" not in d:
                     d["flachkopf"] = True
            t = AN.typ_anlegen(d)
            from .texte import KText as _KT           # Mac-App 0.9.3.1: Katalog / catalogue
            return self._senden(200, dict(ok=True, meldung=tr(_KT("aufr0931.api_typ_angelegt")), typ=t))
         a = AN.akku_anlegen(d, wer)
      except (ValueError, TypeError) as x:
         return self._senden(400, {"ok": False, "meldung": tr(str(x))})
      et = AN.etikett_info(self._darf("drucken"), bool(self.server.cfg.get("drucken")))
      erg = dict(ok=True, meldung=T.t("c_httpdienst.akku_angelegt", self._sp) % a["nummer"],
                 nummer=a["nummer"], vorlage=a["vorlage"], etikett=et, flachkopf=a.get("flachkopf", False))
      if d.get("etikett") and et["moeglich"]:
         from . import drucken
         ung = str(d.get("ungerade") or "") if d.get("ungerade") in ("doppelt", "sammeln", "leer") else None
         try:
            # Mac-App 0.9.4: ohne "rueckfrage" ohne Bediener (eingelegte Rolle, Hinweis); "drucker": "auto" möglich
            # 0.9.4: without "rueckfrage" unattended (loaded roll, note); "drucker": "auto" allowed
            erg["druck"] = drucken.etikett_drucken([a["nummer"]], str(d.get("drucker") or ""), None, 1, 0, ungerade=ung,
                                                   wechsel=d.get("wechsel"), rueckfrage=bool(d.get("rueckfrage")),
                                                   wer=self._benutzer(), hinweis_id=d.get("hinweis_id"))
         except (ValueError, TypeError, OSError) as x:
            erg["druck"] = dict(ok=False, meldung=str(x))
      return self._senden(200, erg)

   # ------------------------------------------------------------------ Mac-App 0.8.10: aus einem Guß / unified
   def _sprache_benutzer(self, q):
      """Sprache des angemeldeten Benutzers übernehmen (außer ?lang=/?sprache=). / take the user's language."""
      if (q.get("lang") or q.get("sprache") or [""])[0]:
         return
      e = self.server.einrichtung
      wer = self._benutzer()
      if e is not None and wer:
         try:
            s = e.konto.sprache(wer)
         except Exception:
            _plog.debug("_Handler._sprache_benutzer: Benutzersprache", exc_info=True)
            s = ""
         if s and s in T.sprachen():                  # Mac-App 0.9.1
            self._sp, self._en = s, s != "de"

   # ------------------------------------------------------------------ Mac-App 0.9.3: HTTPS + Browser-Mitteilungen
   def _ca_ausliefern(self):
      """GET /ca.crt – CA-Zertifikat (PEM) zum Herunterladen, 404 solange keins erzeugt ist. Öffentlich: enthält
      nur den öffentlichen Schlüssel. / CA certificate (PEM) for download, 404 until one exists. Public."""
      from . import zertifikat
      pem = zertifikat.ca_pem() if zertifikat.vorhanden() else ""
      if not pem:
         return self._senden(404, {"fehler": T.t("c_httpdienst.kein_zertifikat", self._sp)})
      roh = pem.encode("ascii")
      self.send_response(200)
      self.send_header("Content-Type", "application/x-x509-ca-cert")
      self.send_header("Content-Length", str(len(roh)))
      self.send_header("Content-Disposition", "attachment; filename=\"Akku-Werkzeug-CA.crt\"")
      self.send_header("Cache-Control", "no-store")
      self.send_header("X-Content-Type-Options", "nosniff")
      self.send_header("X-Fingerabdruck-SHA256", zertifikat.zustand().get("fingerabdruck", ""))
      self.end_headers()
      if self.command != "HEAD":
         self.wfile.write(roh)
      self._fertig = True

   def _b10(self, methode, rest, q):
      """Mac-App 0.9.3: GET ereignisse?seit=&lauf= (Browser-Mitteilungen, je Benutzer nach Schalter „im Browser“),
      GET/POST ereignisse/arten, GET zertifikat, POST zertifikat/einstellungen (Dienst) und zertifikat/neu (Recht
      „einstellungen“).
      0.9.3: events for browser notifications (per user after the "in the browser" switch), kinds, certificate info,
      HTTPS settings (service) and new certificate (right "einstellungen")."""
      from . import ereignisse, konto, zertifikat, kopplung
      e = self.server.einrichtung
      wer = self._benutzer()
      if rest == ["ereignisse"] and methode == "GET":
         arten, geraete = None, None
         if wer and e is not None:
            arten = e.konto.browser_arten(wer)
            geraete = ((e.konto.oeffentlich(wer) or {}).get("filter") or {}).get("geraete") or None
         seit = (q.get("seit") or ["0"])[0]
         if (q.get("lauf") or [""])[0] not in ("", ereignisse.LAUF):
            seit = 0                         # Programm neu gestartet: neu zählen / program restarted: count anew
         erg = ereignisse.liste(seit, arten, geraete, self._en)
         erg["arten"] = sorted(arten) if arten is not None else None
         return self._senden(200, erg)
      if rest == ["ereignisse", "arten"]:
         namen = dict(konto.MELDUNGEN)
         if self._en:
            from . import api_texte as AT
            namen = {k: AT.ARTEN_EN.get(k, v) for k, v in namen.items()}
         if methode == "POST":
            if not (wer and e is not None):
               return self._senden(409, {"ok": False, "code": "nur_browser",
                                         "meldung": T.t("vm093k.da_045", self._sp)})
            try:
               b = e.konto.browser_setzen(wer, self._json().get("browser"))
            except ValueError as x:
               return self._senden(400, {"ok": False, "meldung": str(x)})
            return self._senden(200, {"ok": True, "browser": b, "meldung": T.t("vm093k.da_046", self._sp)})
         b = (e.konto.oeffentlich(wer) or {}).get("browser") if (wer and e is not None) else None
         return self._senden(200, {"arten": namen, "browser": b, "standard": dict(konto.BROWSER_STANDARD),
                                   "benutzer": bool(wer and e is not None)})
      if rest == ["zertifikat"] and methode == "GET":
         c = self.server.cfg
         d = zertifikat.zustand()
         d.update(https=bool(c.get("https")), https_port=int(c.get("https_port") or 8658),
                  nur_https=bool(c.get("nur_https")), http_port=int(c.get("port") or 8657),
                  dienst=hasattr(e, "https_setzen"), adressen=self._b10_adressen(),
                  darf_einstellen=self._darf("einstellungen"))
         return self._senden(200, d)
      if rest[:1] == ["zertifikat"] and methode == "POST":
         if not self._darf("einstellungen"):
            return self._senden(403, {"ok": False, "meldung": T.t("vm093k.da_047", self._sp)})
         d = self._json()
         if rest == ["zertifikat", "einstellungen"]:
            if not hasattr(e, "https_setzen"):
               return self._senden(409, {"ok": False, "meldung": T.t("vm093k.da_048", self._sp)})
            try:
               return self._senden(200, e.https_setzen(d))
            except ValueError as x:
               return self._senden(400, {"ok": False, "meldung": str(x)})
         if rest == ["zertifikat", "neu"]:
            if not d.get("bestaetigt"):
               return self._senden(400, {"ok": False, "meldung": T.t("vm093k.da_049", self._sp)})
            erg = zertifikat.neu_erzeugen_alles() if d.get("alles") else zertifikat.sicherstellen(erzwingen=True)
            tls = getattr(self.server.dienst_server, "httpd_tls", None) if hasattr(self.server, "dienst_server") else None
            if tls is not None:
               # DE: 0.9.3 (B4): neuen Kontext bauen und austauschen – einen Kontext, mit dem andere Fäden gerade
               #     Handschläge machen, nie verändern (OpenSSL erlaubt das nicht gleichzeitig)
               # EN: 0.9.3 (B4): build a new context and swap it – never modify a context other threads are using
               try:
                  tls.kontext = _tls_kontext(self.server.einrichtung)
               except (OSError, ValueError):
                  pass
            from .texte import KText as _KT           # Mac-App 0.9.3.1: Katalog / catalogue
            erg.update(ok=True, meldung=_KT("aufr0931.api_neue_ca" if d.get("alles") else "aufr0931.api_neues_zertifikat"))
            return self._senden(200, erg)
      return self._senden(404, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})

   def _b10_adressen(self):
      """Webadressen mit den tatsächlich laufenden Ports (http/https). / web addresses with the ports actually used."""
      from . import kopplung
      c = dict(self.server.cfg)
      ds = getattr(self.server, "dienst_server", None)
      if ds is not None:
         hp, sp = ds.port_http(), ds.port_https()
         c.update(https=bool(sp), https_port=sp or c.get("https_port"), nur_https=bool(sp) and not hp,
                  port=hp or c.get("port"))
      return kopplung.webadressen(c)["adressen"]

   def _gemeinsam(self, was, q):
      """/texte.json (Katalog einer Sprache bzw. ?alle=1 beide), /stil.css, /favicon.png. Keine Daten, ohne Token.
      catalogue, CSS, favicon – no data, no token."""
      import os
      if was == "texte.json":
         if (q.get("alle") or ["0"])[0] == "1":
            return self._senden(200, T.katalog_json())
         s = self._sp
         # Mac-App 0.9.3.1: fertige Antwort je Sprache zwischenspeichern, solange der Katalog derselbe ist (seit der
         # Text-Runde ~6000 Schlüssel; 200 gleichzeitige Abrufe liefen sonst in die Zeitgrenze). Inhalt unverändert.
         # 0.9.3.1: keep the finished answer per language while the catalogue is the same object (~6000 keys since
         # the text round; 200 concurrent requests otherwise ran into the time limit). Content unchanged.
         T._laden()
         kat, sch = T._K, (s, bool(self._en))
         # nur EIN Abruf baut, die anderen warten auf ihn (sonst rechnen 100 gleichzeitig) / only ONE request builds
         with _TEXTE_JSON_LOCK:
            fertig = _TEXTE_JSON.get(sch)
            if fertig is None or fertig[0] is not kat:
               daten = {"sprache": s, "version": T.version(), "texte": T.alle(s),
                        "sprachen": T.sprachen_liste(s), "dezimal": T.info(s).get("dezimal", ".")}
               if self._en:
                  from . import api_texte as AT
                  daten = AT.antwort_en(daten)
               fertig = (kat, json.dumps(daten, ensure_ascii=False).encode("utf-8"))
               _TEXTE_JSON[sch] = fertig
         return self._senden(200, fertig[1])
      if was == "stil.css":
         from . import gestaltung
         return self._senden(200, gestaltung.css().encode("utf-8"), "text/css; charset=utf-8")
      if was == "lizenz":                     # GPL-Text als reiner Text / GPL text as plain text
         return self._senden(200, T.lizenz_text().encode("utf-8"), "text/plain; charset=utf-8")
      ordner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
      pfad = os.path.join(ordner, "favicon.png" if was != "symbol.png" else "programmsymbol.png")
      if not os.path.exists(pfad):
         pfad = os.path.join(ordner, "programmsymbol.png")
      try:
         with open(pfad, "rb") as f:
            return self._senden(200, f.read(), "image/png")
      except OSError:
         return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})

   def _akku_filter_aus(self, q):
      """Sortierung/Filter aus den Parametern (neu: sort, richtung, filter=…; alt: suche, gast, ausgemustert, typ).
      sorting/filters from the parameters (new and legacy)."""
      from . import akkuliste as AL

      def p(n, v=""):
         return (q.get(n) or [v])[0]
      f = AL.filter_lesen(p("filter"))
      for k in AL.FILTER:
         if p(k):
            f[k] = p(k)[:80]
      gast = p("gast")
      if gast and "herkunft" not in f:
         f["herkunft"] = {"1": "alle", "nur": "gast"}.get(gast, "eigen")
      if p("typ") and "chemie" not in f:
         f["chemie"] = p("typ")
      return p("sort"), p("richtung"), f

   def _akkus(self, q):
      """Akkuliste (Recht „ansehen“), seit 0.8.10 im Mac-Dienst sortiert und gefiltert (akkuliste.py):
      sort=nummer|name|akkutyp|chemie|kapazitaet|zustand|ri|zyklen|alter|letzter|faellig|einsatzort, richtung=auf|ab,
      filter=chemie:NiMH;zustand:g2;… bzw. einzeln chemie=, akkutyp=, zustand=, faellig=, im_geraet=, herkunft=,
      einsatzort=, suche=, ausgemustert=; alt weiter gültig: gast=0|1|nur, typ=; grenze, ab, gesundheit=0.
      ansicht=1: ohne eigene Angaben die gemerkte Ansicht des Benutzers; merken=1: diese Ansicht merken.
      Felder wie bisher (akkutyp = Chemie-Zahl, vorlage = Akkutyp-Name) plus chemie, zustand_prozent, ri_mohm, zyklen,
      alter_jahre, faellig, einsatzort, einsatzgeraet, im_geraet.
      battery list, sorted and filtered in the Mac service; legacy parameters still valid."""
      from . import akkuliste as AL
      from . import api_texte as AT

      def p(n, v=""):
         return (q.get(n) or [v])[0]
      try:
         grenze = max(1, min(int(p("grenze", "500") or 500), 2000))
         ab = max(0, int(p("ab", "0") or 0))
      except ValueError:
         return self._senden(400, {"ok": False, "meldung": T.t("c_api_texte.grenze_ab_ungueltig", self._sp)})
      sort, richtung, f = self._akku_filter_aus(q)
      konto = getattr(self.server.einrichtung, "konto", None)
      wer = self._benutzer()
      if p("ansicht") == "1" and not sort and not f:
         a = AL.ansicht_lesen(konto, wer)
         sort, richtung, f = a["sort"], a["richtung"], dict(a["filter"])
      if p("merken") == "1":
         AL.ansicht_setzen(konto, wer, dict(sort=sort, richtung=richtung, filter=f))
      bild = None
      try:
         bild = self.server.zustand.bild()
      except Exception:
         _plog.debug("_Handler._akkus: Gerätebild optional", exc_info=True)
      erg = AL.liste(sort or "nummer", richtung or "auf", f, grenze, ab, bild, p("gesundheit", "1") != "0")
      liste = []
      for x in erg["akkus"]:
         y = dict(x)
         # alte Feldnamen beibehalten (Android 0.85–0.89) / keep the legacy field names
         y.update(vorlage=x["akkutyp"], vorlage_id=x["akkutyp_id"], akkutyp=x["chemie_code"], akkutyp_name=x["chemie"],
                  cnenn_ah=x["cnenn_ah"])
         if self._en:
            y["letztes_programm"] = AT.PROGRAMME_EN.get(y["letztes_programm"], y["letztes_programm"])
            # Mac-App 0.9.4: neutraler Name in der Sprache des Aufrufers / 0.9.4: neutral name in the caller's language
            from . import programmnamen as _PN094
            y["letztes_programm_neutral"] = _PN094.gespeichert_anzeige(x.get("letztes_programm"), "en")
            if y.get("gesundheit"):
               y["gesundheit"] = dict(y["gesundheit"], wort=T.uebersetzen(y["gesundheit"]["wort"], "en"))
            if y.get("faellig"):
               y["faellig"] = dict(y["faellig"], aufgabe=T.uebersetzen(y["faellig"]["aufgabe"], "en"),
                                   text=T.uebersetzen(y["faellig"]["text"], "en"))
         liste.append(y)
      erg["akkus"] = liste
      return self._senden(200, erg)

   def _akku_api(self, methode, rest, q):
      """Mac-App 0.8.10: GET akkus/ansicht | POST akkus/ansicht {sort, richtung, filter};
      GET akkus/<nr> (Detail) | akkus/<nr>/kurve?vorgang= | akkus/<nr>/bericht (PDF);
      POST akkus/<nr>/einsatzort {einsatzort} | akkus/<nr>/bearbeiten {bezeichnung, notiz, herkunft, kaufdatum,
      haendler, preis, einsatzort} (Recht „akkus“); GET einsatzorte | wo?text= | akkutypen/suche?… | texte.
      Akku-API für die Liste, das Detail, die Kurve, den PDF-Bericht und das Bearbeiten.
      Battery API: list view, details, curve, PDF report, editing (right "akkus"), places of use and type search."""
      from . import akkuliste as AL
      # Pfadteile dekodieren (Akkunummern mit Leerzeichen, Umlauten, „:“) / decode path segments
      rest = [urllib.parse.unquote(t) for t in rest]
      sp = self._sp                                   # Mac-App 0.9.1: Sprachcode / language code
      konto = getattr(self.server.einrichtung, "konto", None)
      wer = self._benutzer()

      def p(n, v=""):
         return (q.get(n) or [v])[0]
      try:
         bild = self.server.zustand.bild()
      except Exception:
         _plog.debug("_Handler._akku_api: Gerätebild optional", exc_info=True)
         bild = None
      if rest == ["texte"]:
         if p("alle") == "1":
            return self._senden(200, T.katalog_json())
         return self._senden(200, {"sprache": sp, "version": T.version(), "texte": T.alle(sp),
                                   "sprachen": T.sprachen_liste(sp)})
      if rest == ["einsatzorte"]:
         return self._senden(200, {"einsatzorte": AL.einsatzorte()})
      if rest == ["wo"]:
         return self._senden(200, AL.wo(p("text"), bild))
      if rest[:2] == ["akkutypen", "suche"]:
         from . import typsuche as TS
         merkmale = {k: p(k) for k in TS.MERKMALE + ("kapazitaet_von", "kapazitaet_bis") if p(k)}
         erg = TS.suchen(merkmale, p("quelle", "alle"), p("grenze", "100"), sp)
         if erg.get("fehlt"):
            erg["meldung"] = T.t("typsuche.mindestens_ein", sp)
         return self._senden(200, erg)
      if rest == ["akkus", "ansicht"]:
         if methode == "POST":
            d = self._daten(methode, q)
            return self._senden(200, dict(ok=True, ansicht=AL.ansicht_setzen(konto, wer, d)))
         return self._senden(200, AL.ansicht_lesen(konto, wer))
      nr = _nummer_aufloesen(rest[1])
      if len(rest) == 2 and methode == "GET":
         d = AL.detail(nr, bild, sp)
         if d is None:
            return self._senden(404, {"ok": False, "meldung": T.t("c_api_texte.akku_unbekannt", self._sp)})
         d["darf_aendern"] = self._darf("akkus")
         d["darf_drucken"] = self._darf("drucken") and bool(self.server.cfg.get("drucken"))
         d["einsatzorte"] = AL.einsatzorte()[:50]
         return self._senden(200, d)
      if rest[2:] == ["kurve"] and methode == "GET":
         vid = p("vorgang")
         if not vid:
            d = AL.detail(nr, bild, sp)
            vid = (d or {}).get("letzter_vorgang")
         try:
            k = AL.kurve(int(vid), mit_achse=True) if vid else None
         except ValueError:
            return self._senden(400, {"ok": False, "meldung": T.t("vm093k.da_050", self._sp)})
         # Mac-App 0.9.1: „achse“ = Achsbereich und Umax/Umin ohne Leerlaufspitzen / axis without no-load spikes
         return self._senden(200, {"vorgang": vid, "punkte": (k[0] if k else []), "achse": (k[1] if k else None),
                                   "vorhanden": k is not None})
      if rest[2:] == ["bericht"] and methode == "GET":
         return self._bericht_pdf(nr)
      if methode != "POST":
         return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post_mit_json", self._sp)})
      if not self._darf("akkus"):
         return self._senden(403, {"ok": False, "meldung": T.t("detail.kein_recht", sp)})
      d = self._daten(methode, q)
      try:
         if rest[2:] == ["einsatzort"]:
            ort = AL.einsatzort_setzen(nr, d.get("einsatzort"), wer or "Handy/Webseite")
            return self._senden(200, {"ok": True, "einsatzort": ort, "meldung": T.t("einsatzort.geaendert", sp)})
         if rest[2:] == ["bearbeiten"]:
            neu = _akku_bearbeiten(nr, d, wer or "Handy/Webseite")
            return self._senden(200, {"ok": True, "akku": neu, "meldung": T.t("detail.gespeichert", sp)})
      except ValueError as x:
         return self._senden(400, {"ok": False, "meldung": str(x)})
      return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})

   def _bericht_pdf(self, nr):
      """Akkubericht/Prüfprotokoll als PDF (braucht Qt; im Programm im GUI-Faden). / battery report as PDF."""
      import os
      import tempfile
      from .akkudb import akku
      if akku(nr) is None:
         return self._senden(404, {"ok": False, "meldung": T.t("c_api_texte.akku_unbekannt", self._sp)})
      try:
         from . import bericht, drucken
      except ImportError:
         return self._senden(501, {"ok": False, "meldung": T.t("vm093k.da_051", self._sp)})
      fd, pfad = tempfile.mkstemp(suffix=".pdf", prefix="akkubericht-")
      os.close(fd)
      try:
         # Mac-App 0.9.1: Bericht in der Sprache des Aufrufers / report in the caller's language
         sp = self._sp
         drucken._im_qt_faden(lambda: bericht.erzeugen([nr], pfad, sprache=sp), 120)
         with open(pfad, "rb") as f:
            roh = f.read()
      except Exception as x:
         return self._senden(500, {"ok": False, "meldung": T.t("vm093k.da_052", self._sp) % x})
      finally:
         try:
            os.remove(pfad)
         except OSError:
            pass
      from . import texte as _T                     # Mac-App 0.9.1: Dateiname in Aufrufersprache / file name
      self._dateiname = T.t("c_httpdienst.akkubericht", self._sp) % nr + ".pdf"
      return self._senden(200, roh, "application/pdf")

   def _gast(self, methode, rest, q):
      """API der Gastakkus: Liste und Typen für alle, Ändern nur mit Recht „akkus“.
         API for guest batteries: list and types for everyone, changes only with the right "akkus"."""
      from . import gast as G
      if rest == ["liste"]:
         return self._senden(200, {"gaeste": [dict(r) for r in G.liste()],
                                   "nachfrage": [dict(r) for r in G.nachfrage_faellig()]})
      if rest == ["typen"]:
         # Auswahl fürs Anlegen: Akkutypen (Chemie) und Vorlagen / choices for creating: chemistries and templates
         from .akkudb import vorlagen
         from .alccore import dict_akku_typ
         # Mac-App 0.9.3.1 (zweiter Windows-Test): Anzeigenamen mit lang=en englisch, Schlüssel bleiben die Codes
         # 0.9.3.1 (second Windows test): display names in English with lang=en, keys stay the codes
         return self._senden(200, {"akkutypen": {str(k): (T.uebersetzen(v, "en") if self._en else v)
                                                 for k, v in dict_akku_typ.items()},
                                   "vorlagen": [dict(id=v["id"], name=v["name"]) for v in vorlagen()
                                                if not str(v["name"]).startswith("Gast:")]})
      if not self._darf("akkus"):
         return self._senden(403, {"ok": False, "meldung": T.t("c_api_texte.recht_akkus_bearbeiten_fehlt", self._sp)})
      if rest == ["papierkorb"]:
         return self._senden(200, {"papierkorb": [dict(r) for r in G.papierkorb()]})
      if methode != "POST":
         return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post_mit_json", self._sp)})
      d = self._daten(methode, q)
      try:
         if rest == ["anlegen"]:
            nr = G.anlegen(d.get("vorlage_id"), d.get("akkutyp"), d.get("zellen"), _zahl(d.get("cnenn")),
                           str(d.get("besitzer") or "")[:80], str(d.get("notiz") or "")[:400],
                           str(d.get("bezeichnung") or "")[:80])
            return self._senden(200, {"ok": True, "nummer": nr})
         if rest == ["uebernehmen"]:
            nr = G.uebernehmen(str(d.get("akku") or ""), d.get("neue_nummer") or None)
            return self._senden(200, {"ok": True, "nummer": nr})
         if rest == ["entfernen"]:
            G.entfernen(str(d.get("akku") or ""))
            return self._senden(200, {"ok": True})
         if rest == ["wiederherstellen"]:
            nr = G.wiederherstellen(int(d.get("id")))
            return self._senden(200, {"ok": True, "nummer": nr})
      except (ValueError, TypeError, KeyError) as e:
         return self._senden(400, {"ok": False, "meldung": str(e)})
      return self._senden(404, {"fehler": T.t("allgemein.unbekannt", self._sp)})

   def _etikett_hinweise(self, methode, was, q):
      """Mac-App 0.9.4 (Schritt 7): GET etikett/hinweise (offene, mit ?alle=1 auch erledigte), POST
      etikett/hinweis_antwort {id, antwort, frage?} und POST etikett/hinweise_bestaetigen {ids | alle}. Rechte wie
      beim Etikettendruck (Recht „drucken“, Schalter „drucken“ – vorher geprüft).
      0.9.4 (step 7): read, answer and acknowledge the central label notes; rights as for label printing."""
      from . import etiketten_hinweise as EH
      if was == "hinweise":
         if methode != "GET":
            return self._senden(405, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})
         alle = (q.get("alle") or [""])[0] in ("1", "true", "ja")
         try:
            grenze = int((q.get("grenze") or ["100"])[0])
         except ValueError:
            grenze = 100
         return self._senden(200, EH.liste_api(self._sp, alle, grenze))
      if methode != "POST":
         return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post_mit_json", self._sp)})
      try:
         d = self._json()
      except ValueError as x:
         return self._senden(400, {"ok": False, "meldung": str(x)})
      if was == "hinweise_bestaetigen":
         ids = d.get("ids") if isinstance(d.get("ids"), list) else ([d["id"]] if d.get("id") is not None else [])
         n = EH.quittieren(ids, self._benutzer(), "schnittstelle", alle_=bool(d.get("alle")))
         return self._senden(200, dict(EH.zaehlen(), ok=True, bestaetigt=n,
                                       meldung=T.t("e094h.alle_bestaetigt", self._sp, n=n)))
      e = EH.beantworten(d.get("id"), str(d.get("antwort") or ""), str(d.get("frage") or "") or None,
                         self._benutzer(), "schnittstelle")
      aus = dict(ok=bool(e.get("ok")), meldung=T.uebersetzen(e.get("meldung") or "", self._sp))
      if e.get("code"):
         aus["code"] = e["code"]
      if e.get("hinweis"):
         aus["hinweis"] = EH.als_api(e["hinweis"], self._sp)
      if e.get("druck") is not None:
         aus["druck"] = e["druck"]
      aus.update(EH.zaehlen())
      status = 200 if e.get("ok") else (404 if e.get("code") == "unbekannt" else
                                        409 if e.get("code") in ("erledigt", "frage") else 400)
      return self._senden(status, aus)

   def _pi094(self, methode, was):
      """Mac-App 0.9.4: GET system/pi (Zustand, jeder mit „lesen“), GET system/laufwerke und POST system/auswerfen
      (nur Recht „einstellungen“, nie per Token). Auf Nicht-Pi-Systemen leer. Ausgeworfen wird nur ein Gerät aus der
      selbst ermittelten Liste (pisystem.auswerfen prüft das).
      0.9.4: GET system/pi (state, anyone with "lesen"), GET system/laufwerke and POST system/auswerfen (right
      "einstellungen" only, never by token). Empty on non-Pi systems. Only a device from the self-determined list is
      ejected (checked by pisystem.auswerfen)."""
      from . import pisystem as PS
      darf = self._darf("einstellungen") and self._sitzung is not None
      if was == "pi":
         if methode != "GET":
            return self._senden(405, {"ok": False, "meldung": T.t("allgemein.unbekannt", self._sp)})
         d = PS.zustand()
         if d.get("pi"):
            kurz, hinweis, stufe = PS.anzeige(d, self._sp)
            d.update(anzeige=kurz, hinweis=hinweis, darf_auswerfen=darf)
         return self._senden(200, d)
      if not PS.ist_pi():
         if methode == "GET" and was == "laufwerke":
            return self._senden(200, {"pi": False, "laufwerke": []})
         return self._senden(404, {"ok": False, "pi": False, "meldung": T.t("pi094.kein_pi", self._sp)})
      if not darf:
         return self._senden(403, {"ok": False, "meldung": T.t("pi094.recht_fehlt", self._sp)})
      if was == "laufwerke" and methode == "GET":
         return self._senden(200, {"pi": True, "laufwerke": PS.laufwerke(self._sp)})
      if was == "auswerfen" and methode == "POST":
         try:
            d = self._json()
         except ValueError as x:
            return self._senden(400, {"ok": False, "meldung": str(x)})
         geraet = d.get("geraet")
         if not isinstance(geraet, str) or not geraet.startswith("/dev/") or len(geraet) > 64:
            return self._senden(400, {"ok": False, "meldung": T.t("pi094.unbekanntes_laufwerk", self._sp)})
         e = PS.auswerfen(geraet, self._sp)
         return self._senden(200 if e.get("ok") else 409, e)
      return self._senden(405, {"ok": False, "meldung": T.t("c_api_texte.bitte_post", self._sp)})

   def do_GET(self):
      """GET bearbeiten; ist die Gegenstelle weg (z. B. abgebrochener Long-Poll), still beenden.
         Handle GET; if the peer has gone (e.g. an aborted long poll), end quietly."""
      try:
         self._bearbeiten("GET")
      except (BrokenPipeError, ConnectionResetError):   # Gegenstelle weg (z. B. Long-Poll) / peer gone
         self.close_connection = True

   def do_HEAD(self):
      self._bearbeiten("GET")

   def do_POST(self):
      n = int(self.headers.get("Content-Length") or 0)
      if self.path.split("?")[0].rstrip("/").endswith("/einrichtung/aktualisierung"):
         self._body = b""                       # wird streamend gelesen / read as a stream
      elif n > 65536:
         self.close_connection = True
         return self._senden(413, {"fehler": T.t("c_api_texte.anfrage_zu_gross", self._sp)})
      else:
         self._body = self.rfile.read(n) if n else b""
      self._bearbeiten("POST")


def _zahl(x):
   """Zahl oder None (auch "1,5"). / number or None."""
   if x is None or x == "":
      return None
   return float(str(x).replace(",", "."))


def _ohne_objekte(x):
   """JSON-taugliche Kopie (Tupel werden zu Listen, Fremdobjekte zu Text). / JSON-safe copy (tuples become
   lists, other objects become text)."""
   if isinstance(x, dict):
      return {str(k): _ohne_objekte(v) for k, v in x.items()}
   if isinstance(x, (list, tuple)):
      return [_ohne_objekte(v) for v in x]
   if x is None or isinstance(x, (str, int, float, bool)):
      return x
   return str(x)


def _warten_max():
   from . import meldungen as MZ
   return MZ.WARTEN_MAX_S


# Mac-App 0.9.3: dazu flachkopf (ja/nein/None = wie Akkutyp; eigener Weg über flachkopf.akku_setzen)
# 0.9.3: plus flachkopf (yes/no/None = like the type; own path via flachkopf.akku_setzen)
_BEARBEITBAR = ("bezeichnung", "notiz", "herkunft", "kaufdatum", "haendler", "preis", "einsatzort", "flachkopf")


def _akku_bearbeiten(nr, d, wer):
   """Mac-App 0.8.10: Stammdaten eines Akkus von Webseite/App ändern (nur die Felder in _BEARBEITBAR).
   0.8.10: change basic data of a battery from web page/app (only the fields in _BEARBEITBAR)."""
   import datetime
   import re as _re
   from .akkudb import db, akku, ereignis
   a = akku(nr)
   if a is None:
      raise ValueError(T.KText("c_api_texte.akku_unbekannt"))
   neu = {}
   fk = "-"
   for k in _BEARBEITBAR:
      if k not in d:
         continue
      v = d.get(k)
      if k == "flachkopf":
         from . import flachkopf as FK
         fk = FK.eingabe(v)          # ValueError bei Unsinn / ValueError on nonsense
         continue
      if k == "preis":
         v = _zahl(v)
         if v is not None and not (0 <= v < 100000):
            raise ValueError(T.KText("vm093k.da_053"))
      elif k == "kaufdatum":
         v = str(v or "").strip()[:10]
         if v and not _re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            raise ValueError(T.KText("vm093k.da_054"))
         if v:
            datetime.date.fromisoformat(v)
      else:
         v = " ".join(str(v or "").split()) if k != "notiz" else str(v or "").strip()
         v = v[:400 if k == "notiz" else 120]
      neu[k] = v
   if fk != "-":
      from . import flachkopf as FK
      alt = a["flachkopf"] if "flachkopf" in a.keys() else None
      FK.akku_setzen(nr, fk, wer)
      if alt != fk:
         neu["flachkopf"] = fk
   if not neu:
      return dict(nummer=nr)
   if set(neu) == {"flachkopf"}:
      return dict(nummer=nr, **neu)          # Logbuch schrieb akku_setzen / logged by akku_setzen
   with db() as c:
      sp = {r[1] for r in c.execute("PRAGMA table_info(akkus)")}
      felder = [k for k in neu if k in sp and k != "flachkopf"]
      if felder:
         c.execute("UPDATE akkus SET %s WHERE nummer=?" % ", ".join("%s=?" % k for k in felder),
                   [neu[k] for k in felder] + [nr])
   try:
      ereignis(nr, None, "notiz", T.t("vm093f.lb_geaendert_web", "de") % (wer, ", ".join(sorted(k for k in neu if k != "flachkopf"))))
   except Exception:
      _plog.exception("_akku_bearbeiten: Änderungsnotiz geht im Logbuch verloren")
   return dict(nummer=nr, **neu)


def _nummer_aufloesen(nr):
   """Mac-App 0.8.5: Akkunummer auch in Etiketten-/Gastschreibweise („AW:12“, „AW:G001“, „G1“) auf die Nummer in der
   Datenbank bringen; unbekannt → unverändert. / map label/guest spellings to the database number."""
   if not nr:
      return nr
   try:
      from .akkudb import akku
      if akku(nr) is not None:
         return nr
      from . import scan
      r = scan.aufloesen(nr)
      return r["nummer"] if r.get("art") == "akku" and r.get("nummer") else nr
   except Exception:
      _plog.debug("_nummer_aufloesen: Nummernauflösung, Rückfall auf Eingabe", exc_info=True)
      return nr


# Mac-App 0.8.7: Akkus, für die gerade ein Start läuft (Doppeltipp-Schutz) / batteries with a start in progress
_STARTS = set()
_STARTS_LOCK = threading.Lock()


def _einfach_zwecke(L, nummer):
   """Mac-App 0.9.3: Zwecke, die die Rolle „Einfach“ für diesen Akku starten darf – „voll“ und (als letzter Eintrag,
   dann bevorzugt) der vom Lotsen geplante nächste Schritt.
   0.9.3: purposes the role "Simple" may start for this battery – "voll" and (as last entry, then preferred) the next
   step planned by the pilot."""
   z = ["voll"]
   try:
      o = L.offener_schritt(nummer)
      if o and o[0] in L.ZWECKE and o[0] != "voll":
         z.append(o[0])
   except Exception:
      _plog.debug("_einfach_zwecke: Zweck wird nicht angeboten", exc_info=True)
   return z


def _lotse_an():
   """Ist der Ladelotse eingeschaltet? Fehler gelten als aus. / is the charging pilot on? Errors count as off."""
   try:
      from . import lotse as L
      return L.einstellungen()["an"]
   except Exception:
      _plog.debug("_lotse_an: Lotse gilt als aus", exc_info=True)
      return False


# --------------------------------------------------------------------------- Mac-App 0.9.3: HTTPS
def _kopplung_ports(httpd):
   """(http-Port, https-Port, Pin) für den Kopplungscode – aus dem laufenden Server. / ports and pin for pairing."""
   ds = getattr(httpd, "dienst_server", None)
   if ds is None:
      return httpd.server_address[1], 0, ""
   return kopplung_angaben(ds)


def kopplung_angaben(ds):
   """(http-Port, https-Port, Pin) eines laufenden Server-Objekts (auch für den Desktop-Dialog).
   (http port, https port, pin) of a running Server object (also for the desktop dialog)."""
   from . import zertifikat
   sp = ds.port_https()
   return ds.port_http(), sp, (zertifikat.zustand().get("pin", "") if sp else "")


class _FadenMerker(object):
   """Mac-App 0.9.3 (B4): merkt sich die Fäden der Anfragen, damit stoppen() auf sie warten kann (Python verfolgt
   Fäden mit daemon_threads nicht). Ein Faden je Anfrage wie bisher, weiter als Daemon.
   0.9.3 (B4): remembers the request threads so stoppen() can wait for them (Python does not track daemon threads)."""
   daemon_threads = True
   request_queue_size = WARTESCHLANGE

   def server_activate(self):
      """Lauschen mit größerer Warteschlange; accept() mit kurzer Zeitgrenze, damit eine zwischen poll() und accept()
      verschwundene Verbindung den Annahme-Faden nie blockiert (serve_forever ignoriert den OSError).
      listen with a longer queue; accept() with a short time limit so a connection that vanished between poll() and
      accept() never blocks the accept thread (serve_forever ignores the OSError)."""
      self.request_queue_size = WARTESCHLANGE
      super().server_activate()
      self.socket.settimeout(ZEIT_ANNAHME)

   def get_request(self):
      """Annehmen; die neue Verbindung bekommt sofort die Handschlag-Zeitgrenze (nie ohne Grenze).
      accept; the new connection immediately gets the handshake time limit (never unlimited)."""
      verbindung, adresse = self.socket.accept()
      verbindung.settimeout(ZEIT_HANDSCHLAG)
      return verbindung, adresse

   def handle_error(self, request, client_address):
      pass                               # keine Ausgabe auf stderr (im App-Bündel evtl. None) / no stderr output

   def process_request(self, request, client_address):
      """Wie ThreadingMixIn, aber mit gemerktem Faden. / like ThreadingMixIn, but the thread is remembered."""
      t = threading.Thread(target=self.process_request_thread, args=(request, client_address), daemon=True)
      with self._faeden_sperre():
         self._faeden = [x for x in getattr(self, "_faeden", []) if x.is_alive()] + [t]
      t.start()

   def _faeden_sperre(self):
      """Sperre für die Fadenliste, beim ersten Aufruf angelegt. / lock for the thread list, created on first use."""
      s = self.__dict__.get("_fs")
      if s is None:
         s = self.__dict__.setdefault("_fs", threading.Lock())
      return s

   def faeden_abwarten(self, frist=3.0):
      """Wartet höchstens frist Sekunden auf laufende Anfragen; liefert die Zahl der noch laufenden.
      waits at most frist seconds for running requests; returns how many are still running."""
      import time
      ende = time.monotonic() + frist
      with self._faeden_sperre():
         liste = list(getattr(self, "_faeden", []))
      for t in liste:
         if t is not threading.current_thread():
            t.join(max(0.0, ende - time.monotonic()))
      return sum(1 for t in liste if t.is_alive() and t is not threading.current_thread())


class _HttpServer(_FadenMerker, ThreadingHTTPServer):
   """http-Server mit gemerkten Anfrage-Fäden. / http server with remembered request threads."""


class _TlsServer(_FadenMerker, ThreadingHTTPServer):
   """HTTPS-Server: der TLS-Handschlag läuft im Faden der Anfrage (nie im Annahme-Faden, ein langsamer Gegenüber hält
   so niemanden auf); mißlungene Handschläge (http auf den https-Port, nicht vertrautes Zertifikat) still verwerfen.
   HTTPS server: the TLS handshake runs in the request's thread (never in the accept thread, so a slow peer blocks
   nobody); failed handshakes (http on the https port, untrusted certificate) are dropped silently."""
   daemon_threads = True

   def __init__(self, adresse, handler, kontext):
      self.kontext = kontext
      super().__init__(adresse, handler)

   def finish_request(self, request, client_address):
      import ssl
      kontext = self.kontext                  # einmal lesen (kann ausgetauscht werden) / read once (may be swapped)
      # DE: Handschlag hier im Faden der Anfrage, mit Zeitgrenze; danach gilt ZEIT_LESEN (setzt der Handler).
      # EN: handshake here in the request's thread, with a time limit; afterwards ZEIT_LESEN applies (set by handler).
      try:
         request.settimeout(ZEIT_HANDSCHLAG)
         tls = kontext.wrap_socket(request, server_side=True)
      except (OSError, ssl.SSLError, ValueError):
         return
      try:
         tls.settimeout(ZEIT_LESEN)
         self.RequestHandlerClass(tls, client_address, self)
      finally:
         try:
            tls.close()
         except OSError:
            pass


def _tls_kontext(einrichtung=None):
   """SSL-Kontext mit dem eigenen Zertifikat; im Dienst (Pi) zusätzlich „akkuwerkzeug.local“ im Zertifikat.
   SSL context with the own certificate; in the service (Pi) additionally "akkuwerkzeug.local"."""
   from . import zertifikat, plattform
   extra = ("akkuwerkzeug.local",) if (einrichtung is not None and hasattr(einrichtung, "konfig_pfad")
                                        and plattform.ist_linux()) else ()
   return zertifikat.ssl_kontext(extra)


class Server(object):
   """HTTP-Schnittstelle als eigener Faden (ein Faden je Anfrage). / HTTP interface in its own thread (one
   thread per request)."""

   def __init__(self, zustand, cfg, einrichtung=None):
      """Merkt Zustandsbild, Einstellungen und Einrichtung; gestartet wird mit starten().
         Stores the snapshot, settings and setup; it starts with starten()."""
      self.zustand = zustand
      self.einrichtung = einrichtung          # Mac-App 0.6.0: einrichtung.Einrichtung im Dienst / in the service
      self.cfg = dict(cfg)
      self.httpd = None
      self.faden = None

   def starten(self):
      """Lauscht nur auf 127.0.0.1, außer das Heimnetz ist ausdrücklich erlaubt (dann alle Adressen); Port 8657.
         Mac-App 0.9.3: mit HTTPS zusätzlich (bzw. bei „nur HTTPS“ allein) ein TLS-Server auf https_port (8658)
         mit dem eigenen Zertifikat (zertifikat.py); beide teilen sich Zustand, Einstellungen und Ereignisse.
         Listens on 127.0.0.1 only, unless the home network is explicitly allowed (then all addresses); port 8657.
         0.9.3: with HTTPS additionally (or alone with "https only") a TLS server on https_port with the own
         certificate; both share state, settings and events."""
      host = "0.0.0.0" if self.cfg.get("heimnetz") else "127.0.0.1"
      p = self.cfg.get("port"); p = 8657 if p in (None, "") else int(p)
      beenden = threading.Event()             # Mac-App 0.8.5: beendet wartende Long-Polls / ends waiting long polls
      tls = None
      if self.cfg.get("https"):
         sp = self.cfg.get("https_port"); sp = 8658 if sp in (None, "") else int(sp)
         tls = _TlsServer((host, sp), _Handler, _tls_kontext(self.einrichtung))
         self._einrichten(tls, beenden)
         self.httpd_tls = tls
      if not (tls is not None and self.cfg.get("nur_https")):
         try:
            self.httpd = _HttpServer((host, p), _Handler)
         except OSError:
            if tls is not None:
               tls.server_close()
               self.httpd_tls = None
            raise
         self.httpd.daemon_threads = True
         self._einrichten(self.httpd, beenden)
      else:
         self.httpd = tls                     # „nur HTTPS“: Hauptserver ist der TLS-Server / https only
      self.faden = threading.Thread(target=self.httpd.serve_forever, name="HTTP-Schnittstelle", daemon=True)
      self.faden.start()
      self.faden_tls = None
      if tls is not None and tls is not self.httpd:
         self.faden_tls = threading.Thread(target=tls.serve_forever, name="HTTPS-Schnittstelle", daemon=True)
         self.faden_tls.start()
      # Mac-App 0.9.3: Kanal-Übergänge für Browser-Mitteilungen beobachten / watch transitions for browser notices
      from . import ereignisse
      self._beobachter = ereignisse.Beobachter(self.zustand)
      self._beobachter.starten()

   httpd_tls = None
   faden_tls = None
   _beobachter = None

   def _einrichten(self, httpd, beenden):
      """Gemeinsame Angaben je Server (http und https). / shared attributes per server (http and https)."""
      httpd.zustand = self.zustand
      httpd.cfg = self.cfg
      httpd.einrichtung = self.einrichtung
      httpd.beenden = beenden
      httpd.dienst_server = self              # Mac-App 0.9.3: Ports beider Server / ports of both servers

   def port_http(self):
      """Mac-App 0.9.3: Port des http-Servers (0, wenn nur HTTPS). / port of the http server (0 with https only)."""
      h = self.httpd
      return h.server_address[1] if h is not None and h is not self.httpd_tls else 0

   def port_https(self):
      """Mac-App 0.9.3: Port des https-Servers (0, wenn aus). / port of the https server (0 if off)."""
      return self.httpd_tls.server_address[1] if self.httpd_tls is not None else 0

   def adresse(self):
      """Anzeigbare Adresse der Webseite (leer, wenn aus). / displayable address of the web page (empty if off)."""
      if not self.httpd:
         return ""
      h, p = self.httpd.server_address[:2]
      # Mac-App 0.9.3: im Heimnetz die bevorzugte Heimnetz-Adresse zeigen (einmal ermittelt, gemeinsame Funktion)
      # 0.9.3: with home network access show the preferred home address (determined once, shared function)
      if self.cfg.get("heimnetz"):
         if self._lan is None:
            from . import kopplung
            self._lan = next((x for x in kopplung.adressen(1) if not x.endswith(".local")), "")
         if self._lan:
            h = self._lan
      h = "127.0.0.1" if h in ("0.0.0.0", "") else h
      # Mac-App 0.9.3: https-Adresse zuerst, bei „beides“ dazu die http-Adresse / https address first, then http
      teile = ["%s://%s:%d/" % (x, h, y) for x, y in (("https", self.port_https()), ("http", self.port_http())) if y]
      return " · ".join(teile) + (T.t("c_httpdienst.auch_im_heimnetz") if self.cfg.get("heimnetz") else "")

   _lan = None

   def port(self):
      return self.httpd.server_address[1] if self.httpd else 0

   def stoppen(self):
      """Beenden: erst wartende Long-Polls wecken, sonst blockiert shutdown() bis zu 55 s.
         Stop: wake waiting long polls first, otherwise shutdown() blocks for up to 55 s."""
      if self.httpd:
         self.httpd.beenden.set()
         try:
            from . import meldungen as MZ
            MZ.wecken()
         except Exception:
            pass
         # Mac-App 0.9.3: auch den https-Server und den Ereignis-Beobachter beenden / also stop https and watcher
         if self._beobachter is not None:
            self._beobachter.stoppen()
            self._beobachter = None
         # DE: 0.9.3 (B4): geordnet – Annahme beenden, Lauscher schließen, auf die Annahme-Fäden und die laufenden
         #     Anfragen warten (höchstens 3 s), erst dann gilt der Server als gestoppt; jeder Server genau einmal.
         # EN: 0.9.3 (B4): in order – stop accepting, close the listener, wait for the accept threads and the
         #     running requests (at most 3 s); each server exactly once.
         server = [x for x in (self.httpd_tls, self.httpd) if x is not None]
         server = [x for i, x in enumerate(server) if x not in server[:i]]
         self.httpd = None
         self.httpd_tls = None
         for h in server:
            h.shutdown()
            h.server_close()
         for f in (self.faden, self.faden_tls):
            if f is not None and f is not threading.current_thread():
               f.join(5)
         self.faden = self.faden_tls = None
         for h in server:
            if hasattr(h, "faeden_abwarten"):
               h.faeden_abwarten(3.0)


# Mac-App 0.8.10: Übersicht mit gemeinsamer Kopfleiste/Gliederung, Texten aus dem Katalog und Gestaltung aus
# gestaltung.toml (Bausteine aus webseiten.py); Akku-Nummer der Kanal-Karten und Scan-Ergebnis öffnen das Akku-Detail.
# 0.8.10: overview with shared header/navigation, catalogue texts and shared design (building blocks from
# webseiten.py); battery number on channel cards and the scan result open the battery detail.
from . import webseiten as _W                      # noqa: E402

WEBSEITE = _W.seitenkopf("nav.uebersicht", r"""
/* Mac-App 0.9.3: Kanalkacheln wie im Programm (Rand und Kopfband in der Zustandsfarbe), gleichmäßiges Raster
   0.9.3: channel tiles as in the program (border and header band in the state colour), even grid */
main{max-width:1400px}
#scan{display:flex;flex-wrap:wrap;gap:8px;align-items:center}#scan input[type=text]{flex:1;min-width:160px}
#video{width:100%;max-width:420px;display:none;border-radius:6px}#scanerg{width:100%}
.kachel .werte{display:flex;justify-content:space-between;gap:12px;font-weight:700}
#anmeldung{max-width:420px;margin:40px auto}
svg{width:100%;height:70px;background:var(--hg);border:1px solid var(--rand);border-radius:4px;margin-top:4px}
""") + r"""<body data-titel="nav.uebersicht">
""" + _W.kopf("uebersicht", "begriffe.programmname", "/hilfe",
              '<a href="/kiosk" data-t="nav.bedienfeld"></a><button onclick="vollbild()" title="" '
              'data-tt="web.vollbild">⛶</button>') + r"""
""" + _W.ANMELDEKARTE + r"""
<main id="oben"><div class="karte" id="scan_karte"><h2 data-t="w_start.scannen"></h2><div id="scan">
<input id="scantext" type="text" placeholder="" data-tp="w_start.scan_eingabe" autocomplete="off" onkeydown="if(event.key==='Enter')scanFragen(this.value)">
<button onclick="scanFragen(document.getElementById('scantext').value)" data-t="knopf.suchen"></button>
<button id="kamera" hidden onclick="kameraStart()" data-t="web.kamera"></button>
<span id="fotoknopf" hidden><button onclick="document.getElementById('foto').click()" data-t="w_start.foto"></button></span>
<input id="foto" type="file" accept="image/*" capture="environment" hidden onchange="fotoLesen(this)">
<video id="video" playsinline muted></video><div id="scanerg" class="klein"></div></div></div>
<!--PI094K--><div id="haupt" class="raster"></div></main>
<script>
""" + _W._STRENG + _W.ANMELDEN_JS + _W.GEMEINSAM_JS + r"""
const SEITENNAME = "c_webseiten.seite_webseite";
""" + _W.ANMELDEKARTE_JS + r"""
async function kurve(g, k, el){ try { const r = await api("kurve/" + g + "/" + k + "?achse=1");
  /* Mac-App 0.9.2: neue Form {punkte, achse} (Achse ohne Leerlaufspitzen), alte Form = Liste / new form or old list */
  const p = Array.isArray(r) ? r : (r && r.punkte) || [], a = Array.isArray(r) ? null : (r && r.achse);
  if (!Array.isArray(p) || p.length < 2) { el.innerHTML = ""; return; }
  const t0 = p[0][0], t1 = p[p.length-1][0] || 1; let lo, hi;
  if (a && a.u_max > a.u_min) { lo = a.u_min; hi = a.u_max; } else { lo = Math.min(...p.map(x=>x[1])); hi = Math.max(...p.map(x=>x[1])); if (hi - lo < 0.01) { hi += 0.01; lo -= 0.01; } }
  const pts = p.map(x => ((x[0]-t0)/(t1-t0||1)*300).toFixed(1) + "," + Math.min(70, Math.max(2, 68 - (x[1]-lo)/(hi-lo)*64)).toFixed(1)).join(" ");
  el.innerHTML = '<polyline fill="none" style="stroke:var(--k-u)" stroke-width="1.5" points="' + pts + '"/>'; } catch(e) {} }
let drucken = false, druckerListe = null;
let druckerAntwort = null;
async function druckerLaden(){ if (druckerListe !== null || !drucken) return; try { druckerAntwort = await api("drucker"); druckerListe = druckerAntwort.drucker || []; } catch(e) { druckerListe = []; } }
// Mac-App 0.9.2: Vorwahl Etikettendrucker; 0.9.4: mit „automatisch“ und eingelegten Rollen
// 0.9.2: label printer preselection; 0.9.4: with "automatic" and loaded rolls
function druckerAuswahl(){ if (!druckerListe || !druckerListe.length) return '<span class="klein">' + esc(t("w_start.kein_drucker")) + '</span>';
  return '<select id="druckerwahl" onchange="etDruckerMerken(this)">' + etDruckerOptionen(druckerAntwort) + '</select>'; }
async function etikettDrucken(nr){ const s = document.getElementById("druckerwahl"); if (!s) return;
  try { const r = await etikettApi({akkus: [nr], drucker: s.value}); alert(r.meldung); } catch(e) { alert(t("allgemein.fehler", {text: e.message})); } }
async function steuern(g, k, a){ try { const r = await api(g + "/k" + k + "/" + a, {}); alert(r.meldung); laden(); } catch(e) { alert(t("allgemein.fehler", {text: e.message})); } }
function start(){ laden(); }
async function laden(){
  if (!schluessel()) { zeige("anmeldung", true); zeige("oben", false); return; }
  let d; try { d = await api("status"); } catch(e) { if (e.anmelden) { vergessen(); zeige("anmeldung", true); zeige("oben", false); document.getElementById("am").textContent = e.message; }
    else document.getElementById("stand").textContent = t("allgemein.keine_verbindung"); return; }
  drucken = !!d.drucken; await druckerLaden();
  zeige("anmeldung", false); zeige("oben", true);
  document.getElementById("stand").textContent = t("allgemein.stand", {zeit: zeit(d.zeit)}) + " · " + t("allgemein.version", {version: d.app});
  const h = document.getElementById("haupt"); let html = "";
  for (const g of d.geraete) for (const k of g.kanaele) {
    const knoepfe = (d.steuern && g.schreiben_freigegeben) ? '<div class="knoepfe"><button onclick="steuern(\'' + g.id + '\',' + k.nr + ',\'start\')">' + esc(t("knopf.start")) + '</button><button onclick="steuern(\'' + g.id + '\',' + k.nr + ',\'stopp\')">' + esc(t("knopf.stopp")) + '</button></div>' : (g.schreibsperre ? '<div class="klein fehler">\u26a0 ' + esc(g.schreibsperre) + '</div>' : "");
    /* Mac-App 0.9.2: Zeile 1 eigener Name · Aufstellort, Zeile 2 Hersteller · Typ · Firmware, Kanalname; ✎ = umbenennen / own name, device data, channel name; ✎ = rename */
    /* Mac-App 0.9.3: Kachel wie im Programm – Kopfband mit Kanal links und Zustand rechts / tile as in the program */
    const code = Number(k.anzeige_code || k.statuscode || 0);  /* Mac-App 0.9.3: Farbe des letzten Ergebnisses / colour of the last result */
    html += '<div class="kachel zs' + code + '"><div class="band"><span class="titel">' + esc(k.kanal_anzeige || t("w_start.kanal", {kanal: k.nr})) + ' <a href="/geraete#' + encodeURIComponent(g.id) + '" title="' + esc(t("geraetename.namen_ort")) + '">\u270e</a></span><span class="zst">' + esc(SYM["s" + code] || "") + " " + esc(k.status == null ? t("zustand." + "s" + code) : k.status) + '</span></div>' +
      '<div><b>' + esc(g.anzeige_zeile1 || g.name) + '</b></div>' +
      '<div class="klein">' + esc((g.anzeige_zeile1 ? g.anzeige_zeile2 : g.modell) || g.modell) + (k.akku ? ' · <a href="/akku?nr=' + encodeURIComponent(k.akku) + '">' + esc(t("detail.titel", {nummer: k.akku})) + '</a>' : '') + ' · ' + esc(k.programm_anzeige || k.programm) + ' · ' + esc(k.akkutyp) + ' ' + esc(t("w_start.zellen_kurz", {zellen: k.zellen})) + ' · ' + z(k.kapazitaet_nenn_ah, 2) + ' Ah</div>' +
      '<div class="werte"><span class="wert">' + z(k.spannung_v, 3) + ' V</span><span class="wert">' + z(k.strom_a, 3) + ' A</span></div>' +
      '<div class="klein">' + z(k.kapazitaet_mah, 0) + ' mAh · ' + esc(t("w_start.dauer_rest", {dauer: dauer(k.dauer_s), rest: dauer(k.restzeit_s)})) + (k.temperatur_c !== null ? ' · ' + z(k.temperatur_c, 1) + ' °C' : '') + '</div>' +
      /* Mac-App 0.9.3: Kontakt-Hinweis bei Flachkopf-Akkus und „kein Akku“ / contact hint for flat-top cells */
      (k.flachkopf_hinweis ? '<div class="klein fehler">' + esc(t("flachkopf.hinweis")) + '</div>' : '') +
      '<svg viewBox="0 0 300 70" preserveAspectRatio="none" id="kv_' + g.id + '_' + k.nr + '"></svg>' + knoepfe + '</div>';
  }
  h.innerHTML = html || '<p>' + esc(t("w_start.keine_geraete")) + '</p>';
  for (const g of d.geraete) for (const k of g.kanaele) kurve(g.id, k.nr, document.getElementById("kv_" + g.id + "_" + k.nr));
}
// Scannen: BarcodeDetector (Android-Chrome u. a.; nur über https oder 127.0.0.1), sonst Eingabefeld/Handscanner
// scanning: BarcodeDetector (Android Chrome etc.; https or 127.0.0.1 only), else input field/hand scanner
const kannErkennen = ("BarcodeDetector" in window);
function scanVorbereiten(){ if (kannErkennen && navigator.mediaDevices && navigator.mediaDevices.getUserMedia) zeige("kamera", true);
  if (kannErkennen) zeige("fotoknopf", true);
  if (!kannErkennen) document.getElementById("scanerg").textContent = t("w_start.kein_kamerascan"); }
async function scanFragen(tx){ tx = (tx || "").trim(); if (!tx) return; const e = document.getElementById("scanerg");
  try { const r = await api("scan?text=" + encodeURIComponent(tx)); let h = "<b>" + esc(r.meldung) + "</b>";
    if (r.akku) h += "<br>" + esc(r.akku.bezeichnung) + (r.akku.vorlage ? " · " + esc(t("w_start.vorlage", {name: r.akku.vorlage})) : "") + (r.akku.cnenn_ah ? " · " + z(r.akku.cnenn_ah, 2) + " Ah" : "");
    for (const v of r.vorlagen || []) h += "<br>" + esc(v.hersteller) + " " + esc(v.modell) + " " + esc(v.bezeichnung) + (v.c_typ_mah ? " · " + v.c_typ_mah + " mAh" : "");
    if (r.art === "akku") h += '<br><a href="/akku?nr=' + encodeURIComponent(r.nummer) + '" style="font-weight:bold">' + esc(t("w_start.akku_oeffnen")) + '</a> · <a href="/lotse?akku=' + encodeURIComponent(r.nummer) + '" style="font-weight:bold">' + esc(t("nav.ladelotse")) + '</a>';
    if (drucken && r.nummer) { await druckerLaden(); h += '<br>' + druckerAuswahl() + ' <button onclick="etikettDrucken(\'' + esc(r.nummer).replace(/'/g, "") + '\')">' + esc(t("knopf.etikett_drucken")) + '</button>'; }
    e.innerHTML = h; } catch(x) { e.textContent = t("allgemein.fehler", {text: x.message}); } }
let strom = null;
async function kameraStart(){ const v = document.getElementById("video");
  if (strom) { strom.getTracks().forEach(x => x.stop()); strom = null; v.style.display = "none"; return; }
  try { strom = await navigator.mediaDevices.getUserMedia({video: {facingMode: "environment"}}); } catch(x) { document.getElementById("scanerg").textContent = t("web.kamera_fehlt", {text: x.message}); return; }
  v.srcObject = strom; v.style.display = "block"; await v.play();
  const d = new BarcodeDetector();
  const runde = async () => { if (!strom) return; try { const c = await d.detect(v); if (c.length) { const tx = c[0].rawValue; document.getElementById("scantext").value = tx; kameraStart(); scanFragen(tx); return; } } catch(x) {} setTimeout(runde, 250); };
  runde(); }
async function fotoLesen(el){ if (!el.files.length) return; try { const b = await createImageBitmap(el.files[0]); const c = await new BarcodeDetector().detect(b);
  if (c.length) { document.getElementById("scantext").value = c[0].rawValue; scanFragen(c[0].rawValue); } else document.getElementById("scanerg").textContent = t("w_start.kein_code"); } catch(x) { document.getElementById("scanerg").textContent = t("allgemein.fehler", {text: x.message}); } el.value = ""; }
spracheLaden().then(() => { scanVorbereiten(); laden(); setInterval(() => { if (schluessel()) laden(); }, 5000); });
</script><!--PI094S--></body></html>
"""
