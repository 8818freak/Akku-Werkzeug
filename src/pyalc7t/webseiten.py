# -*- coding: utf-8 -*-
# Mac-App 0.6.0: Einrichtungsseite und Kiosk-Ansicht des Dienstes (touchfreundlich, Hell/Dunkel nach System)
# Mac app 0.6.0: setup page and kiosk view of the service (touch-friendly, light/dark follows the system)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Alle Seiten enthalten keine Daten und kein Paßwort; sie holen alles über /api/v1 mit dem Sitzungsschlüssel.
# „Angemeldet bleiben“ legt den Schlüssel in localStorage dieses Browsers (widerrufbar unter /konto).
# all pages hold no data; "stay signed in" keeps the session key in this browser's localStorage (revocable).
#
# Mac-App 0.8.10 (0.9 Teil 2, „wie aus einem Guß“):
#  - alle Texte zweisprachig aus dem gemeinsamen Textkatalog (/texte.json, Schlüssel in data-t / t("…")); die
#    deutschen Texte stehen weiter im HTML (Vorgabe, falls der Katalog nicht lädt);
#  - gemeinsame Gestaltung aus gestaltung.toml (gestaltung.css(), beim Ausliefern eingesetzt), Programmsymbol in der
#    Kopfleiste, Zustandssymbole aus gestaltung.toml (beim Ausliefern eingesetzt);
#  - gleiche Gliederung auf jeder Seite: Übersicht – Ladelotse – Akkus – Auswertung – Meldungen – Einstellungen/Konto;
#  - neue Seiten /akkus (Liste sortiert/gefiltert im Dienst, Einsatzort-Suche, Akkutyp-Suche), /akku?nr= (Detail),
#    /meldungen.
# 0.8.10 (0.9 part 2, "all of a piece"): all texts bilingual from the shared catalogue; shared design from
# gestaltung.toml; same navigation on every page; new pages /akkus, /akku?nr=, /meldungen.

import json
import re

from . import texte as T

# Platzhalter, die beim Ausliefern ersetzt werden (ausliefern()) / placeholders replaced on delivery
STIL_LINK = '<link rel="stylesheet" href="/stil.css">'
SYMBOLE_PLATZ = "/*SYMBOLE*/null"
# Mac-App 0.9.3.1: Sprachliste [[Code, Eigenname]] aus texte.sprachen_liste() / language list from the catalogue
SPRACHEN_PLATZ = "/*SPRACHEN*/null"

# Seitenspezifische Ergänzungen zu /stil.css (Farben nur über die Variablen aus gestaltung.toml)
# page additions to /stil.css (colours only through the variables from gestaltung.toml)
# Mac-App 0.9.3: Knöpfe, Gruppen, Eingaben und Tabellen stehen jetzt nur noch in gestaltung.css() (eine Quelle);
# hier bleibt nur, was keine Gestaltungswerte braucht. Knopf-Klassen: (keine) = normal, primaer, gefahr; Größen gross,
# riesig; rechts = abgesetzt am Zeilenende.
# 0.9.3: buttons, groups, inputs and tables now live only in gestaltung.css() (one source); only value-free rules stay
# here. Button classes: (none) = normal, primaer, gefahr; sizes gross, riesig; rechts = set apart at the row end.
GRUNDSTIL = r"""
:root{color-scheme:light dark}
[hidden]{display:none!important}
a{color:var(--primaer)}
@media (prefers-color-scheme: dark){a{color:#8db8e0}}
header.kopf a{color:var(--primaer-text)}
header.kopf h1 img{width:28px;height:28px;border-radius:6px}
header.kopf .stand{font-size:13px;opacity:.85;font-weight:normal}
a.hilfe{display:inline-block;min-width:28px;height:28px;line-height:28px;border-radius:14px;background:var(--primaer);color:var(--primaer-text);text-align:center;font-size:16px;text-decoration:none;margin-left:6px;vertical-align:middle}
textarea{width:100%;min-height:88px}
.fehler{color:var(--fehler);font-weight:bold}.gut{color:var(--gut);font-weight:bold}
"""

# Gliederung (verbindlich, gleiche Reihenfolge überall; Katalogschlüssel nav.*)
# structure (binding, same order everywhere; catalogue keys nav.*)
NAV = (("/", "nav.uebersicht", "uebersicht"),
       ("/lotse", "nav.ladelotse", "lotse"),
       ("/akkus", "nav.akkus", "akkus"),
       ("/auswertung", "nav.auswertung", "auswertung"),
       ("/meldungen", "nav.meldungen", "meldungen"),
       ("/konto", "nav.einstellungen_konto", "konto"))


def _kopf_anfang(titel_k, stand=True):
   return ('<header class="kopf"><h1><img src="/favicon.png" alt=""><span data-t="%s"></span>%s</h1>'
           % (titel_k, ' <span id="stand" class="stand"></span>' if stand else ""))


def kopf(aktiv, titel_k, hilfe="/hilfe", extra=""):
   """Kopfleiste mit Programmsymbol, voller Navigation, Hilfe „?“ und Sprachumschalter. Die Beschriftungen setzt
   ausliefern() aus dem Katalog (Mac-App 0.9.3.1: keine Texte mehr im Code).
   header with program icon, full navigation, help "?" and language switch. ausliefern() fills the labels from the
   catalogue (0.9.3.1: no more texts in the code)."""
   links = "".join('<a href="%s"%s data-t="%s"></a>' % (h, _AKTIV if n == aktiv else "", k)
                   for h, k, n in NAV)
   # Mac-App 0.9.3: Menüpunkt „Einrichtung“ – im Dienst zur Einrichtungsseite (Recht einstellungen oder
   # aktualisieren), im Desktop-Betrieb zum Hinweis auf /konto, wo das im Programm geht (navEinrichtung())
   # 0.9.3: menu item "setup" – in the service to the setup page (right einstellungen or aktualisieren), in desktop
   # mode to the hint on /konto where it is done in the program (navEinrichtung())
   einr = ('<a id="nav_einr" href="/einrichtung" hidden%s data-t="webg.nav_einrichtung"></a>'
           % (_AKTIV if aktiv == "einrichtung" else ""))
   return (_kopf_anfang(titel_k) + '<nav class="haupt">' + links + einr + LEXIKON_LINK +
           '<a href="%s" target="_blank" title="" data-tt="nav.hilfe">?</a>%s' % (hilfe, extra) + SPRACHKNOPF)


# Fehltreffer des Prüftests (HTML-Attribut, kein Text) / false hit of the check test (HTML attribute, no text)
_AKTIV = T.kennung(' class="aktiv"')
# Sprachknopf: Beschriftung „Sprache / Language“ ist in allen Sprachen gleich (Regel) / same in all languages (rule)
SPRACHKNOPF = ('<button id="sprachknopf" onclick="spracheUmschalten()" title="%s">EN</button></nav></header>'
               % "Sprache / Language")

# Mac-App 0.9.3: Link „Ladelexikon“ neben dem Hilfe-„?“ (alle Seiten außer der Einfach-Seite)
# 0.9.3: link "charging lexicon" next to the help "?" (all pages except the simple page)
LEXIKON_LINK = '<a href="/hilfe/lexikon" target="_blank" data-t="lexikon093.link"></a>'


def kopf_schlank(titel_k, links, extra="", lexikon=True):
   """Schlanke Kopfleiste (Bedienfeld, Einrichtung): nur wenige Ziele (href, Schlüssel) und der Sprachknopf.
   slim header (kiosk, setup): only a few links (href, key) and the language button."""
   a = "".join('<a href="%s" data-t="%s"></a>' % (h, k) for h, k in links)
   return (_kopf_anfang(titel_k) + '<nav class="haupt">' + a + (LEXIKON_LINK if lexikon else "") + extra +
           SPRACHKNOPF)


# Fehltreffer des Prüftests (Meta-Angabe, kein Text) / false hit of the check test (meta data, no text)
_VIEWPORT = T.kennung('<meta name="viewport" content="width=device-width, initial-scale=1">')


def seitenkopf(titel_k, mehr_stil=""):
   """<head> mit Favicon, gemeinsamem Stil und Seitenstil; den Titel setzt ausliefern() aus dem Katalog.
   <head> with favicon, shared and page style; ausliefern() sets the title from the catalogue."""
   return ('<!DOCTYPE html>\n<html lang="de"><head><meta charset="utf-8">' + _VIEWPORT +
           '\n<title data-t="' + titel_k + '"></title>'
           '<link rel="icon" href="/favicon.png">' + STIL_LINK + '<style>' + GRUNDSTIL + mehr_stil + '</style></head>')


# Mac-App 0.9.3.1: Elemente mit Katalogschlüssel (data-t = Text, data-tp = placeholder, data-tt = title) füllt der
# Dienst beim Ausliefern in der Sprache der Anfrage; die Seite setzt sie nach /texte.json noch einmal (texteSetzen).
# 0.9.3.1: elements with a catalogue key are filled by the service on delivery in the language of the request; the page
# sets them once more after /texte.json (texteSetzen).
_RE_SKRIPTTEIL = re.compile(r"(<script\b.*?</script>)", re.S | re.I)
_RE_DT_ELEMENT = re.compile(r'(<([a-zA-Z][a-zA-Z0-9]*)\b[^<>]*?\sdata-t="([^"]+)"[^<>]*>)[^<]*(?=</\2>)')
_RE_TAG_ATTR = re.compile(r'<[a-zA-Z][^<>]*\sdata-t[pt]="[^"]+"[^<>]*>')


def _attr_setzen(tag, name, wert):
   """Attribut name="wert" in einem Start-Tag setzen (ersetzen oder anhängen). / set an attribute in a start tag."""
   import html as _html
   w = _html.escape(wert, quote=True)
   rx = re.compile(r'(\s%s=)"[^"]*"' % name)
   if rx.search(tag):
      return rx.sub(lambda m: m.group(1) + '"' + w + '"', tag, count=1)
   ende = -2 if tag.endswith("/>") else -1
   return tag[:ende] + ' %s="%s"' % (name, w) + tag[ende:]


def texte_fuellen(html, sprache="de"):
   """data-t/data-tp/data-tt-Elemente (außerhalb von <script>) aus dem Katalog füllen, dazu <title> und lang.
   fills data-t/data-tp/data-tt elements (outside <script>) from the catalogue, plus <title> and lang."""
   import html as _html
   sp = T.sprache_pruefen(sprache or "de")

   def text(m):
      """Ersetzt den Inhalt eines data-t-Elements; beim <title> mit Programmnamen.
      replaces the content of a data-t element; for <title> with the program name."""
      k = m.group(3)
      w = T.t(k, sp)
      if m.group(2).lower() == "title":
         w = w + " – " + T.PROGRAMMNAME if w != T.PROGRAMMNAME else w
      return m.group(1) + _html.escape(w, quote=False)

   def attr(m):
      """Setzt placeholder/title aus data-tp/data-tt in einem Start-Tag.
      sets placeholder/title from data-tp/data-tt in a start tag."""
      tag = m.group(0)
      for a, name in (("data-tp", "placeholder"), ("data-tt", "title")):
         mk = re.search(r'\s%s="([^"]+)"' % a, tag)
         if mk:
            tag = _attr_setzen(tag, name, T.t(mk.group(1), sp))
      return tag

   teile = _RE_SKRIPTTEIL.split(html)
   for i in range(0, len(teile), 2):
      teile[i] = _RE_TAG_ATTR.sub(attr, _RE_DT_ELEMENT.sub(text, teile[i]))
   html = "".join(teile)
   return html.replace('<html lang="de">', '<html lang="%s">' % sp, 1)


def ausliefern(html, sprache="de"):
   """Seite zum Senden fertig machen: gemeinsames CSS aus gestaltung.toml und Zustandssymbole einsetzen (eine Quelle),
   seit 0.9.3.1 dazu alle Texte mit Katalogschlüssel in der Sprache der Anfrage (texte_fuellen).
   Das CSS wird eingebettet, weil die Content-Security-Policy des Dienstes nur eingebettete Stile erlaubt.
   prepare a page for sending: insert the shared CSS and the state symbols from gestaltung.toml (one source), since
   0.9.3.1 also all texts with a catalogue key in the language of the request (texte_fuellen). The CSS
   is embedded because the service's content security policy allows inline styles only."""
   from . import gestaltung
   html = texte_fuellen(html, sprache)
   html = html.replace(SYMBOLE_PLATZ, json.dumps(gestaltung.android_symbole(), ensure_ascii=False))
   html = html.replace(SPRACHEN_PLATZ, json.dumps([list(x) for x in T.sprachen_liste()], ensure_ascii=False))
   html = html.replace(STIL_LINK, '<style id="stil">' + gestaltung.css() + "</style>")
   return html.encode("utf-8")


ANMELDEN_JS = r"""
function schluessel(){ return localStorage.getItem("akkuschluessel") || sessionStorage.getItem("akkuschluessel") || sessionStorage.getItem("akkutoken") || ""; }
function merken(s, dauerhaft){ sessionStorage.removeItem("akkuschluessel"); localStorage.removeItem("akkuschluessel");
  (dauerhaft ? localStorage : sessionStorage).setItem("akkuschluessel", s); }
function vergessen(){ localStorage.removeItem("akkuschluessel"); sessionStorage.removeItem("akkuschluessel"); sessionStorage.removeItem("akkutoken"); }
// Mac-App 0.8.10: jeder API-Aufruf mit lang=<Sprache> / every API call with lang=<language>
function mitSprache(p){ return p + (p.indexOf("?") >= 0 ? "&" : "?") + "lang=" + SPRACHE; }
async function api(pfad, obj, roh){ const o = {headers: {"authorization": "Bearer " + schluessel()}, cache: "no-store"};
  if (obj !== undefined) { o.method = "POST"; if (roh) { o.body = obj; o.headers["Content-Type"] = "application/octet-stream"; } else { o.body = JSON.stringify(obj); o.headers["Content-Type"] = "application/json"; } }
  const r = await fetch("/api/v1/" + mitSprache(pfad), o); let d = {}; try { d = await r.json(); } catch(e) {}
  if (r.status === 401) { const x = new Error(d.meldung || t("web.bitte_anmelden")); x.anmelden = true; x.status = 401; throw x; }
  if (!r.ok) { const x = new Error(d.meldung || d.fehler || ("HTTP " + r.status)); x.status = r.status; x.daten = d; throw x; } return d; }
function esc(t){ const d = document.createElement("div"); d.textContent = t == null ? "" : String(t); return d.innerHTML; }
// Mac-App 0.9.2: Quellen-Link „Datenblatt“ mit Archivkopie (archive.org) daneben / source link with archived copy
// Mac-App 0.9.2: unklarer Zugang (tx, hw) nur als Text / unclear access (tx, hw) as text only
function quellLinks(u, a, tx, hw){ if (!u) return tx ? esc(tx) + (hw ? " <i>(" + esc(hw) + ")</i>" : "") : ""; const h = x => esc(x).replace(/"/g, "&quot;"), ziel = '" target="_blank" rel="noopener noreferrer">';
  return '<a href="' + h(u) + ziel + esc(t("quellen.datenblatt")) + "</a>" + (a ? ' · <a href="' + h(a) + ziel + esc(t("ueber.archiv")) + "</a>" : ""); }
// Mac-App 0.9.2: Etikettendrucker – Vorwahl wie im Desktop (vom Dienst: etikettendrucker), sonst Standard; gemerkt
// wird nur eine bewußte Umwahl (onchange), nie der beim Drucken vorgewählte Drucker.
// 0.9.2: label printer – preselection as on the desktop, else default; only a deliberate change is remembered.
function etDrucker(l, auto){ const g = localStorage.getItem("etikettdrucker_gewaehlt") || "";
  if (g && (l.some(d => d.name === g) || (auto && g === "auto"))) return g; if (auto) return "auto";
  return ((l.find(d => d.etikettendrucker) || l.find(d => d.standard) || l[0] || {}).name) || ""; }
function etDruckerMerken(s){ if (s && s.value) localStorage.setItem("etikettdrucker_gewaehlt", s.value); }
// Mac-App 0.9.4: Druckerwahl mit „Automatisch je Etikettenart“ und den eingelegten Rollen je Drucker
// 0.9.4: printer choice with "automatic per label type" and the loaded rolls per printer
function etDruckerOptionen(d){ const l = (d && d.drucker) || [], auto = !!(d && d.automatisch), g = etDrucker(l, auto);
  const o = (v, x) => '<option value="' + esc(v) + '"' + (v === g ? " selected" : "") + ">" + esc(x) + "</option>";
  return (auto ? o("auto", t("e094.automatisch")) : "") + l.map(x => o(x.name, x.name + (x.dymo ? " (Dymo)" : "")
    + ((x.rollen_namen || []).length ? " – " + x.rollen_namen.join(" + ") : ""))).join(""); }
// Mac-App 0.9.4: Rollen-Rückfrage wie am Mac: [Gewechselt] [Ignorieren] [Abbrechen]
// 0.9.4: roll question as on the Mac: [changed] [ignore] [cancel]
function rolleFragen(q){ return new Promise(fertig => { const d = document.createElement("dialog"); d.className = "karte";
  d.innerHTML = "<p><b>" + esc(t("e094.frage_titel")) + "</b></p><p>" + esc(q.text) + '</p><p class="klein">' + esc(t("e094.frage_akkus", {akkus: (q.akkus || []).join(", ")})) + "</p>";
  const z = document.createElement("div"); z.className = "zeile";
  for (const [w, k] of [["gewechselt", "e094.knopf_gewechselt"], ["ignorieren", "e094.knopf_ignorieren"], ["abbrechen", "e094.knopf_abbrechen"]]) {
    const b = document.createElement("button"); b.textContent = t(k); if (w === "gewechselt") b.className = "primaer";
    b.onclick = () => { d.close(); d.remove(); fertig(w); }; z.appendChild(b); }
  d.appendChild(z); d.addEventListener("cancel", () => { d.remove(); fertig("abbrechen"); });
  document.body.appendChild(d); d.showModal(); }); }
// Etikett drucken mit Rückfrage (409 code "rolle_wechseln" → fragen → mit Entscheidungen erneut senden)
// print a label with question (409 code "rolle_wechseln" → ask → send again with decisions)
async function etikettApi(obj){ const w = {};
  for (let i = 0; i < 4; i++) { try { return await api("etikett", Object.assign({}, obj, {rueckfrage: true, wechsel: w})); }
    catch(x) { if (!(x.status === 409 && x.daten && x.daten.code === "rolle_wechseln")) throw x;
      // Mac-App 0.9.4: die Rückfrage steht auch in der zentralen Liste – beim erneuten Senden schließen
      // 0.9.4: the question is also in the central list – close it when sending again
      if (x.daten.hinweis_id) obj = Object.assign({}, obj, {hinweis_id: x.daten.hinweis_id});
      for (const q of (x.daten.rueckfragen || [])) w[q.drucker + "|" + q.soll] = await rolleFragen(q);
      if (Object.values(w).every(e => e === "abbrechen")) { if (x.daten.hinweis_id) { try { await api("etikett/hinweis_antwort", {id: x.daten.hinweis_id, antwort: "abbrechen"}); } catch(e) {} }
        return {ok: false, meldung: t("e094.web_abgebrochen")}; } } }
  throw new Error(t("e094.web_abgebrochen")); }
function vollbild(){ if (document.fullscreenElement) document.exitFullscreen(); else if (document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(()=>{}); }
async function anmeldenMit(p, b, name, ben){ let st = {}; try { st = await (await fetch("/api/v1/" + mitSprache("einrichtung/stand"), {cache: "no-store"})).json(); } catch(e) {}
  // Mac-App 0.9.3: Benutzername eingegeben, aber Benutzeranmeldung am Rechner aus → klare Meldung statt „Token falsch“
  // 0.9.3: user name given but user sign-in is off on the computer → clear message instead of "token wrong"
  if (!st.passwort_gesetzt && ben && st.benutzeranmeldung === false) throw new Error(st.meldung || t("zugang.anmeldung_aus"));
  if (st.passwort_gesetzt) { const r = await fetch("/api/v1/" + mitSprache("anmelden"), {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({benutzer: ben || "", passwort: p, dauerhaft: b, name: name})});
    const d = await r.json(); if (!r.ok) throw new Error(d.meldung || t("web.anmeldung_fehlgeschlagen")); merken(d.schluessel, b); }
  else merken(p, b); }
"""

# Mac-App 0.8.10: Sprache, Textkatalog, Zahlen, Symbole – in jede Seite eingesetzt
# 0.8.10: language, text catalogue, numbers, symbols – inserted into every page
GEMEINSAM_JS = r"""
let SPRACHE = "de", TX = {}, MIT_KONTO = false, KONTO_SPRACHE = "", EINFACH = false, SPRACHEN = """ + SPRACHEN_PLATZ + r""", DEZ = ",";
const SYM = """ + SYMBOLE_PLATZ + r""" || {};
(function(){ const q = new URLSearchParams(location.hash.slice(1)); const tk = q.get("token");
  if (tk) { sessionStorage.setItem("akkutoken", tk); history.replaceState(null, "", location.pathname + location.search); } })();
function t(k, w){ let s = Object.prototype.hasOwnProperty.call(TX, k) ? TX[k] : k;
  if (w) for (const n of Object.keys(w)) s = s.split("{" + n + "}").join(w[n] == null ? "" : String(w[n])); return s; }
// wie t(), aber als HTML: Vorlage maskiert, Werte schon fertiges (maskiertes) HTML / like t() but HTML: template escaped, values ready HTML
function th(k, w){ let s = esc(t(k)); if (w) for (const n of Object.keys(w)) s = s.split("{" + n + "}").join(w[n] == null ? "" : String(w[n])); return s; }
function texteSetzen(w){ w = w || document;
  w.querySelectorAll("[data-t]").forEach(e => { const k = e.getAttribute("data-t"); if (k in TX) e.textContent = TX[k]; });
  w.querySelectorAll("[data-tp]").forEach(e => { const k = e.getAttribute("data-tp"); if (k in TX) e.placeholder = TX[k]; });
  w.querySelectorAll("[data-tt]").forEach(e => { const k = e.getAttribute("data-tt"); if (k in TX) e.title = TX[k]; }); }
// Sprache: Benutzerkonto (GET /api/v1/ich/sprache) > im Browser gemerkt > Browsersprache
// language: user account > remembered in this browser > browser language
async function spracheLaden(){ let s = ""; MIT_KONTO = false; KONTO_SPRACHE = "";
  if (schluessel()) { try { const r = await fetch("/api/v1/ich/sprache", {headers: {"authorization": "Bearer " + schluessel()}, cache: "no-store"});
      if (r.ok) { MIT_KONTO = true; const j = await r.json(); KONTO_SPRACHE = j.sprache || ""; s = KONTO_SPRACHE; EINFACH = !!j.einfach; } } catch(e) {} }
  // Mac-App 0.9.3: Rolle „Einfach“ → immer die einfache Startseite (der Dienst lehnt alles andere ohnehin ab)
  // 0.9.3: role "Simple" → always the simple start page (the service refuses everything else anyway)
  // Mac-App 0.9.4: Ausnahme /etiketten (Etiketten-Rückfragen beantworten) / exception /etiketten (answer label questions)
  if (EINFACH && location.pathname === "/etiketten") { /* bleibt / stays */ }
  else if (EINFACH && location.pathname !== "/einfach") { location.replace("/einfach"); await new Promise(() => {}); }
  if (!s) s = localStorage.getItem("akkusprache") || "";
  // Mac-App 0.9.1: der Dienst wählt die passende vorhandene Sprache und liefert die Sprachliste mit
  // 0.9.1: the service picks the matching available language and returns the language list
  if (!s) s = (navigator.languages && navigator.languages.length ? navigator.languages.join(",") : (navigator.language || "de"));
  try { const d = await (await fetch("/texte.json?sprache=" + encodeURIComponent(s.split(",")[0]), {cache: "no-store", headers: {"Accept-Language": s}})).json();
    TX = d.texte || {}; SPRACHE = d.sprache || "de"; if (d.sprachen && d.sprachen.length) SPRACHEN = d.sprachen; DEZ = d.dezimal || (SPRACHE === "de" ? "," : ".");
  } catch(e) { TX = {}; SPRACHE = "de"; }
  document.documentElement.lang = SPRACHE;
  const tk = document.body.getAttribute("data-titel"); if (tk && (tk in TX)) document.title = TX[tk] + " – " + t("begriffe.programmname");
  texteSetzen();
  const k = document.getElementById("sprachknopf"); if (k) k.textContent = naechsteSprache().toUpperCase();
  // Mac-App 0.9.0: Hilfe-Verweise in der Seitensprache / help links in the page language
  document.querySelectorAll('a[href^="/hilfe"]').forEach(a => { const h = a.getAttribute("href").replace(/[?]sprache=[a-z]+/, "");
    const i = h.indexOf("#"); a.setAttribute("href", (i < 0 ? h : h.slice(0, i)) + "?sprache=" + SPRACHE + (i < 0 ? "" : h.slice(i))); });
  navEinrichtung(); etiBannerStart(); }
// Mac-App 0.9.4: Banner „Etiketten: N offen“ auf jeder Seite (nur mit Recht „drucken“; sonst still), führt zu /etiketten
// 0.9.4: banner "labels: N open" on every page (only with the right "drucken"; otherwise silent), leads to /etiketten
let ETI_AN = true;
async function etiBanner(){ if (!schluessel() || !ETI_AN || location.pathname === "/etiketten") return; let d;
  try { d = await api("etikett/hinweise?grenze=1"); } catch(e) { if (e.anmelden || e.status === 403 || e.status === 404) ETI_AN = false; return; }
  let b = document.getElementById("eti_banner");
  if (!d.offen) { if (b) b.hidden = true; return; }
  if (!b) { b = document.createElement("a"); b.id = "eti_banner"; b.href = "/etiketten"; b.setAttribute("role", "status");
    b.style.display = "block"; b.style.textDecoration = "none"; const m = document.querySelector("main") || document.body; m.insertBefore(b, m.firstChild); }
  b.hidden = false; b.className = "karte" + (d.rueckfragen || d.fehler ? " fehler" : "");
  b.textContent = "🏷 " + (d.rueckfragen ? t("e094h.status_rueckfrage", {n: d.offen, r: d.rueckfragen}) : t("e094h.status_offen", {n: d.offen})) + " – " + t("e094h.banner_ansehen"); }
function etiBannerStart(){ etiBanner(); if (!window.etiTakt) window.etiTakt = setInterval(etiBanner, 20000); }
// Mac-App 0.9.3: Menüpunkt „Einrichtung“: Desktop-Betrieb → Hinweis auf /konto (eingerichtet wird im Programm);
// Dienst → /einrichtung für Benutzer mit Recht einstellungen oder aktualisieren (Token: alle Rechte)
// 0.9.3: menu item "setup": desktop mode → hint on /konto (set up in the program); service → /einrichtung for users
// with the right einstellungen or aktualisieren (token: all rights)
let DESKTOP = null;
async function navEinrichtung(){ const a = document.getElementById("nav_einr"); let st = {};
  try { st = await (await fetch("/api/v1/" + mitSprache("einrichtung/stand"), {cache: "no-store"})).json(); } catch(e) { return; }
  DESKTOP = !!st.desktop; if (!a || !schluessel()) return;
  if (DESKTOP) { a.href = "/konto#einrichtung"; a.title = t("webg.desktop_tt"); a.hidden = false; return; }
  try { const r = await fetch("/api/v1/ich", {headers: {"authorization": "Bearer " + schluessel()}, cache: "no-store"});
    if (r.status === 403) { a.hidden = false; return; }
    if (!r.ok) return; const re = (await r.json()).rechte || [];
    a.hidden = !(re.includes("einstellungen") || re.includes("aktualisieren")); } catch(e) {} }
function naechsteSprache(){ const c = SPRACHEN.map(x => x[0]); const i = c.indexOf(SPRACHE); return c[(i + 1) % c.length] || "de"; }
async function spracheSetzen(s){ s = SPRACHEN.some(x => x[0] === s) ? s : "";
  if (s) localStorage.setItem("akkusprache", s); else localStorage.removeItem("akkusprache");
  if (MIT_KONTO) { try { await api("ich/sprache", {sprache: s}); } catch(e) {} }
  location.reload(); }
function spracheUmschalten(){ spracheSetzen(naechsteSprache()); }
function z(x, n){ if (x === null || x === undefined || x === "" || isNaN(Number(x))) return "–"; const s = Number(x).toFixed(n); return s.replace(".", DEZ); }
function dauer(s){ if (s === null || s === undefined || s === "") return "–"; s = Math.round(s); return Math.floor(s/3600) + ":" + String(Math.floor(s%3600/60)).padStart(2,"0") + " h"; }
function zeit(x){ return x ? String(x).replace("T", " ").slice(0, 16) : ""; }
function datum(x){ return x ? String(x).slice(0, 10) : ""; }
function zeige(id, an){ const e = document.getElementById(id); if (e) e.hidden = !an; }
function zustandBadge(code, text){ return '<span class="st s' + Number(code || 0) + '">' + esc(SYM["s" + Number(code || 0)] || "") + " " + esc(text == null ? t("zustand." + "s" + Number(code || 0)) : text) + "</span>"; }
function nrPfad(n){ return encodeURIComponent(n).replace(/%3A/gi, ":"); }
async function gesperrt(knopf, f){ if (knopf && knopf.disabled) return; if (knopf) knopf.disabled = true;
  try { await f(); } finally { if (knopf) knopf.disabled = false; } }
"""

# Gemeinsame Anmeldekarte (Benutzer + Paßwort bzw. nur Token) / shared sign-in card (user + password or token only)
ANMELDEKARTE = r"""<div id="anmeldung" class="karte" hidden><h2 data-t="knopf.anmelden"></h2>
<p class="klein" data-t="web.anmelden_hinweis"></p>
<label for="ben" data-t="web.benutzername_token"></label><input id="ben" autocomplete="username" style="width:100%">
<label for="pw" data-t="web.passwort_token"></label><input id="pw" type="password" style="width:100%" onkeydown="if(event.key==='Enter')anmelden()">
<label><input id="bleiben" type="checkbox" checked style="width:28px"> <span data-t="web.angemeldet_bleiben"></span></label>
<p><button class="primaer" onclick="anmelden()" data-t="knopf.anmelden"></button></p><p id="am" class="fehler"></p></div>
"""

ANMELDEKARTE_JS = r"""
async function anmelden(){ try { await anmeldenMit(document.getElementById("pw").value, document.getElementById("bleiben").checked, t(SEITENNAME) + " " + navigator.platform, document.getElementById("ben").value.trim());
    zeige("anmeldung", false); await spracheLaden(); start(); } catch(e) { document.getElementById("am").textContent = e.message; } }
function anmeldungZeigen(){ zeige("anmeldung", true); }
"""


# Mac-App 0.9.3: Paßwortregeln VOR der Eingabe, Live-Hinweis beim Tippen, Rückfrage bei bloßer Empfehlung (Warncode
# „passwort_warnung“ → nach „OK“ erneut mit trotzdem=true); Ablehnung zeigt den Grund, die Eingabe bleibt stehen.
# 0.9.3: password rules BEFORE input, live hint while typing, question for a mere recommendation (warn code → resend
# with trotzdem=true after "OK"); a refusal shows the reason, the input stays.
PASSWORT_JS = r"""
function pwPruefen(pw, r){ if (!pw) return {v: ["leer"], rand: []}; const v = [];
  if (pw.length < r.laenge) v.push("laenge");
  if (r.ziffer && !/\p{Nd}/u.test(pw)) v.push("ziffer");
  if (r.sonderzeichen && !/[^\p{L}\p{N}\s]/u.test(pw)) v.push("sonderzeichen");
  if (r.gross_klein && !(/\p{Lu}/u.test(pw) && /\p{Ll}/u.test(pw))) v.push("gross_klein");
  return {v: v, rand: pw.trim() !== pw ? ["rand"] : []}; }
const PW_GRUND = {leer: "pw.grund_leer", laenge: "pw.grund_laenge", ziffer: "pw.grund_ziffer", sonderzeichen: "pw.grund_sonderzeichen",
  gross_klein: "pw.grund_gross_klein", rand: "pw.grund_rand"};
function pwGruende(l, r){ return l.map(k => t(PW_GRUND[k] || k, {n: r.laenge})).join(", "); }
function pwFeld(eingabe, regelnId, liveId, r){ const re = document.getElementById(regelnId); if (re && r) re.textContent = r.text;
  const e = document.getElementById(eingabe), l = document.getElementById(liveId); if (!e || !l || !r) return;
  e.oninput = () => { const p = e.value; if (!p) { l.textContent = ""; return; } const x = pwPruefen(p, r), alle = x.v.concat(x.rand);
    if (!alle.length) { l.textContent = t("pw.live_ok"); l.className = "klein gut"; }
    else if (x.v.length && r.hart) { l.textContent = t("pw.live_hart", {gruende: pwGruende(alle, r)}); l.className = "klein fehler"; }
    else { l.textContent = t("pw.live_warnung", {gruende: pwGruende(alle, r)}); l.className = "klein"; } }; }
async function pwSenden(pfad, d){ try { return await api(pfad, d); } catch(e) {
    if (e.daten && e.daten.code === "passwort_warnung" && e.daten.rueckfrage) {
      if (!confirm(e.message)) { const x = new Error(t("pw.nicht_gespeichert")); x.abbruch = true; throw x; }
      d.trotzdem = true; return await api(pfad, d); }
    throw e; } }
"""


# --------------------------------------------------------------------------- Mac-App 0.9.3: Mitteilungen + HTTPS
# Systemmitteilungen bei offenem Tab (Web-Notification-API): in JEDER Seite (an GEMEINSAM_JS angehängt), aber nur
# aktiv, wenn in diesem Browser mit „Mitteilungen erlauben“ eingeschaltet und vom Browser erlaubt (sichere Umgebung:
# https oder localhost). Ein Tab fragt (Leiter, alle 10 s GET ereignisse?seit=&lauf=), Kennung je Ereignis als
# Notification-tag – nichts doppelt; Klick holt den Tab nach vorn. Kein Push-Dienst, kein Service-Worker.
# 0.9.3: system notifications while a tab is open: in EVERY page, active only when switched on in this browser and
# permitted (secure context). One tab polls (leader, every 10 s), event id as notification tag – nothing twice; a click
# brings the tab to the front. No push service, no service worker.
# DE: 0.9.3 (Windows-Test, zwei Probe-Mitteilungen): „Mitteilungen erlauben“ zeigt die Probe nur noch beim
#     ERSTEN Einschalten (vorher bei jedem Druck, dazu „Probe-Mitteilung“ = zwei); die Probe hat einen festen tag
#     „akku-probe“ (ersetzt eine noch sichtbare Probe statt eine zweite daneben zu stellen, renotify meldet sie neu).
# EN: 0.9.3 (Windows test, two test notifications): "allow notifications" shows the test only when switching on for the
#     FIRST time; the test has a fixed tag "akku-probe" (replaces a still visible test instead of adding a second).
MITTEILUNGEN_JS = r"""
const MITT_TAB = Math.random().toString(36).slice(2);
let mittUhr = null;
function mittKann(){ return ("Notification" in window) && window.isSecureContext; }
function mittAn(){ return localStorage.getItem("akkumitt") === "an"; }
function mittJson(k){ try { return JSON.parse(localStorage.getItem(k) || "null") || {}; } catch(e) { return {}; } }
function mittLokal(){ const a = mittJson("akkumitt_arten"); return Object.keys(a).length ? a : {fertig: true, fehler: true, warnung: true, lotse: true, erinnerung: true, system: false}; }
function mittZeigen(e, lauf, tag){ try { const n = new Notification(t("mitt.titel_meldung", {art: t("meldungsart." + e.art)}), {body: e.text || "", tag: tag || ("akku-" + lauf + "-" + e.id), renotify: !!tag, icon: "/favicon.png"});
  n.onclick = () => { try { window.focus(); } catch(x) {} n.close(); }; } catch(x) {} }
async function mittRunde(){
  if (!schluessel() || !mittAn() || !mittKann() || Notification.permission !== "granted") return;
  const jetzt = Date.now(), l = mittJson("akkumitt_leiter");
  if (l.id && l.id !== MITT_TAB && jetzt - (l.t || 0) < 25000) return;          // anderer Tab fragt / other tab polls
  localStorage.setItem("akkumitt_leiter", JSON.stringify({id: MITT_TAB, t: jetzt}));
  const st = mittJson("akkumitt_stand"); let d;
  try { d = await api("ereignisse?seit=" + (st.lauf ? Number(st.letzte || 0) : 0) + "&lauf=" + encodeURIComponent(st.lauf || "")); }
  catch(e) { if (e.status === 401 || e.status === 403) { clearInterval(mittUhr); mittUhr = null; } return; }
  const st2 = mittJson("akkumitt_stand"), ab = (st2.lauf === d.lauf) ? Number(st2.letzte || 0) : 0;
  localStorage.setItem("akkumitt_stand", JSON.stringify({lauf: d.lauf, letzte: Math.max(d.letzte, st2.lauf === d.lauf ? Number(st2.letzte || 0) : 0)}));
  if (!st.lauf) return;                       // erster Abruf: nur merken, nichts Altes zeigen / first fetch: remember only
  const lok = (d.arten === null || d.arten === undefined) ? mittLokal() : null;
  for (const e of (d.ereignisse || []).slice(-5)) if (e.id > ab && (!lok || lok[e.art])) mittZeigen(e, d.lauf); }
function mittStarten(){ if (mittUhr) return; mittUhr = setInterval(mittRunde, 10000); setTimeout(mittRunde, 1500); }
mittStarten();
"""
GEMEINSAM_JS = GEMEINSAM_JS + MITTEILUNGEN_JS

# Karten „Mitteilungen im Browser“ und „HTTPS“ (Seite /konto; die HTTPS-Karte auch in der Pi-Einrichtung)
# cards "notifications in the browser" and "HTTPS" (page /konto; the HTTPS card also in the Pi setup)
B10_KARTEN = r"""<div class="karte" id="k_mitt" hidden><h2 data-t="mitt.titel"></h2>
<p class="klein" data-t="mitt.einleitung"></p><p id="mitt_zustand" class="klein"></p>
<p class="zeile"><button class="primaer" id="mitt_erlauben" onclick="mittErlauben()" data-t="mitt.erlauben"></button><button onclick="mittProbe()" data-t="mitt.probe"></button><button onclick="mittAus()" data-t="mitt.ausschalten"></button></p>
<h3 data-t="mitt.arten"></h3><div id="mitt_arten" class="rechte"></div><p id="mitt_lokal" class="klein" hidden data-t="mitt.arten_lokal"></p><p id="mitt_m"></p></div>
<div class="karte" id="k_https" hidden><h2 id="https" data-t="https.titel"></h2><div id="https_inhalt"></div><p id="https_m"></p></div>
"""

B10_JS = r"""
let HTTPS_ZIEL = "https_inhalt";
function b10Meld(id, tx, gut){ const e = document.getElementById(id); if (e) { e.textContent = tx; e.className = gut ? "gut" : "fehler"; } }
async function b10Start(){ if (!schluessel()) return; zeige("k_mitt", true); mittKarte(); await httpsKarte("https_inhalt"); }
function mittKarte(){ const z = document.getElementById("mitt_zustand"), k = document.getElementById("mitt_erlauben"); if (!z) return; let tx, gut = false;
  if (!("Notification" in window)) tx = t("mitt.nicht_unterstuetzt");
  else if (!window.isSecureContext) tx = t("mitt.unsicher");
  else if (Notification.permission === "denied") tx = t("mitt.zustand_verweigert");
  else if (mittAn() && Notification.permission === "granted") { tx = t("mitt.zustand_an"); gut = true; }
  else tx = t("mitt.zustand_aus");
  z.textContent = tx; z.className = gut ? "gut" : "klein"; if (k) k.disabled = !mittKann(); mittArtenZeigen(); }
async function mittArtenZeigen(){ let d; try { d = await api("ereignisse/arten"); } catch(e) { return; }
  const w = d.browser || mittLokal(); zeige("mitt_lokal", !d.benutzer);
  document.getElementById("mitt_arten").innerHTML = Object.entries(d.arten).map(([k, tx]) => '<label><input type="checkbox" data-a="' + esc(k) + '"' + (w[k] ? " checked" : "") + ' onchange="mittArtSetzen(' + (d.benutzer ? 1 : 0) + ')"> ' + esc(tx) + "</label>").join(""); }
async function mittArtSetzen(konto){ const a = {}; for (const c of document.querySelectorAll("#mitt_arten input")) a[c.dataset.a] = c.checked;
  if (!konto) { localStorage.setItem("akkumitt_arten", JSON.stringify(a)); return b10Meld("mitt_m", t("mitt.gespeichert"), 1); }
  try { await api("ereignisse/arten", {browser: a}); b10Meld("mitt_m", t("mitt.gespeichert"), 1); } catch(e) { b10Meld("mitt_m", e.message); } }
async function mittErlauben(){ if (!mittKann()) return mittKarte(); let p = Notification.permission;
  if (p !== "granted") { try { p = await Notification.requestPermission(); } catch(e) {} }
  if (p === "granted") { const warAn = mittAn(); localStorage.setItem("akkumitt", "an"); if (!warAn) { localStorage.removeItem("akkumitt_stand"); mittProbe(); } mittStarten(); }
  mittKarte(); }
function mittAus(){ localStorage.setItem("akkumitt", "aus"); mittKarte(); }
function mittProbe(){ if (mittKann() && Notification.permission === "granted") mittZeigen({id: Date.now(), art: "fertig", text: t("mitt.probe_text")}, "probe", "akku-probe"); else mittKarte(); }
async function httpsKarte(ziel){ HTTPS_ZIEL = ziel; const el = document.getElementById(ziel); if (!el) return; let d; try { d = await api("zertifikat"); } catch(e) { return; }
  zeige("k_https", true);
  let h = '<p class="klein">' + esc(t("https.einleitung")) + "</p><p><b>" + esc(d.https ? t("https.an", {port: d.https_port}) : t("https.aus")) + "</b>" + (d.https ? "" : " " + esc(t("https.heimnetz_hinweis"))) + "</p>";
  if (d.vorhanden) h += "<p>" + esc(t("https.ca_name", {name: d.ca_name, bis: datum(d.ca_bis)})) + '<br><span class="klein">' + esc(t("https.fingerabdruck")) + '</span><br><code style="word-break:break-all">' + esc(d.fingerabdruck) + '</code><br><span class="klein">' + esc(t("https.fingerabdruck_sha1")) + " " + esc(d.fingerabdruck_sha1) + "</span></p>"
    + '<p class="klein">' + esc(t("https.vergleichen")) + '</p><p><a href="/ca.crt" download="Akku-Werkzeug-CA.crt">' + esc(t("https.ca_laden")) + "</a></p>"
    + (d.server_bis ? '<p class="klein">' + esc(t("https.server_bis", {bis: datum(d.server_bis), namen: (d.namen || []).concat(d.ips || []).join(", ")})) + "</p>" : "");
  else h += '<p class="klein">' + esc(t("https.kein_zertifikat")) + "</p>";
  if (d.adressen && d.adressen.length) h += '<p class="klein">' + esc(t("https.adressen")) + " " + d.adressen.map(a => '<a href="' + esc(a) + '">' + esc(a) + "</a>").join(" · ") + "</p>";
  if (d.dienst && d.darf_einstellen) h += '<label><input type="checkbox" id="https_an"' + (d.https ? " checked" : "") + "> " + esc(t("https.schalter")) + "</label>"
    + '<div class="zeile"><label for="https_port">' + esc(t("https.port")) + '</label><input id="https_port" type="number" min="1024" max="65535" style="width:110px" value="' + Number(d.https_port) + '">'
    + '<label for="https_modus">' + esc(t("https.modus")) + '</label><select id="https_modus"><option value="beides">' + esc(t("https.modus_beides")) + '</option><option value="nur"' + (d.nur_https ? " selected" : "") + ">" + esc(t("https.modus_nur")) + "</option></select></div>"
    + '<p class="zeile"><button class="primaer" onclick="httpsSpeichern(this)">' + esc(t("knopf.speichern")) + "</button>"
    + '<button onclick="httpsNeu(this, false)">' + esc(t(d.vorhanden ? "https.neu_erzeugen" : "https.erzeugen")) + "</button>"
    + (d.vorhanden ? '<button class="gefahr" onclick="httpsNeu(this, true)">' + esc(t("https.ca_neu")) + "</button>" : "") + "</p>";
  else if (!d.dienst) h += '<p class="klein">' + esc(t("https.nur_programm")) + "</p>";
  h += "<details><summary>" + esc(t("https.anleitung_titel")) + "</summary>" + ["anl_mac", "anl_windows", "anl_android", "anl_ios", "anl_firefox", "anl_danach"].map(k => "<p>" + esc(t("https." + k)) + "</p>").join("") + "</details>";
  el.innerHTML = h; }
async function httpsSpeichern(k){ await gesperrt(k, async () => { const an = document.getElementById("https_an").checked, nur = document.getElementById("https_modus").value === "nur", port = Number(document.getElementById("https_port").value || 8658);
  if (an && nur && !confirm(t("https.nur_https_frage", {port: port}))) return;
  try { const r = await api("zertifikat/einstellungen", {https: an, nur_https: nur, https_port: port}); b10Meld("https_m", t("https.gespeichert_neustart", {adressen: (r.adressen || []).join(" · ")}), 1); } catch(e) { b10Meld("https_m", e.message); } }); }
async function httpsNeu(k, alles){ if (alles && !confirm(t("https.ca_neu_frage"))) return; await gesperrt(k, async () => {
  try { await api("zertifikat/neu", {bestaetigt: true, alles: alles}); b10Meld("https_m", t(alles ? "https.ca_neu_fertig" : "https.neu_erzeugt"), 1); await httpsKarte(HTTPS_ZIEL); } catch(e) { b10Meld("https_m", e.message); } }); }
"""


# Fehltreffer des Prüftests (JavaScript-Anweisung, kein Text) / false hit of the check test (JS directive, no text)
_STRENG = T.kennung('"use strict";\n')


def _skript(*teile):
   return ("<script>\n" + _STRENG + ANMELDEN_JS + GEMEINSAM_JS + PASSWORT_JS + B10_JS + "".join(teile) +
           "</script></body></html>\n")


# --------------------------------------------------------------------------- Einrichtung / setup (0.6.0)
# Schlanke Kopfleiste: Die Einrichtung läuft vor dem ersten Benutzer bzw. vor dem Ende der Einrichtung; die übrigen
# Seiten gehen dann noch nicht. / slim header: setup runs before the first user exists; other pages do not work yet.
EINRICHTUNG = seitenkopf("w_einr.titel", r"""
/* Mac-App 0.9.3: Schritte als Reiterleiste wie die Reiter im Programm / steps as a tab bar like the program's tabs */
.schritte{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:6px;margin:16px 0 0}
.schritte button.an{background:var(--primaer);border-color:var(--primaer);color:var(--primaer-text)}
""") + r"""<body data-titel="w_einr.titel">
""" + kopf_schlank("w_einr.titel", (("/", "nav.uebersicht"), ("/kiosk", "nav.bedienfeld"),
                                                   ("/konto", "nav.einstellungen_konto")),
                   '<a href="/hilfe" target="_blank" title="" data-tt="nav.hilfe">?</a><button onclick="vollbild()" title="" data-tt="web.vollbild">⛶</button>') + r"""
<main>
<div class="karte" id="k_pw" hidden><h2 data-t="w_einr.willkommen"></h2>
<p data-t="w_einr.willkommen_text"></p>
<label for="pw0" data-t="web.benutzername"></label><input id="pw0" value="admin" autocomplete="username" style="width:100%">
<p id="pw_regeln" class="klein"></p>
<label for="pw1" data-t="pw.neues"></label><input id="pw1" type="password" autocomplete="new-password" style="width:100%"><p id="pw_live" class="klein"></p>
<label for="pw2" data-t="w_einr.passwort_wiederholen"></label><input id="pw2" type="password" autocomplete="new-password" style="width:100%">
<p><button class="primaer" onclick="pwSetzen()" data-t="w_einr.passwort_festlegen"></button></p><p id="pw_m" class="fehler"></p></div>

<div class="karte" id="k_an" hidden><h2 data-t="knopf.anmelden"></h2>
<label for="an_ben" data-t="web.benutzername"></label><input id="an_ben" autocomplete="username" style="width:100%">
<label for="an_pw" data-t="konto.passwort"></label><input id="an_pw" type="password" autocomplete="current-password" style="width:100%" onkeydown="if(event.key==='Enter')anmelden()">
<label><input id="an_bleiben" type="checkbox"> <span data-t="w_einr.bleiben_bedienfeld"></span></label>
<p><button class="primaer" onclick="anmelden()" data-t="knopf.anmelden"></button></p><p id="an_m" class="fehler"></p></div>

<div id="assistent" hidden>
<div class="schritte" id="schritte"></div>
<div class="karte" id="s_geraete" hidden><h2><span data-t="w_einr.s1"></span> <a class="hilfe" href="/hilfe/einrichtung#anschluss" target="_blank" title="" data-tt="nav.hilfe">?</a></h2>
<p class="klein" data-t="w_einr.anschluesse"></p>
<table id="g_tab"><tr><th data-t="web.name"></th><th data-t="w_einr.modell"></th><th data-t="w_einr.anschluss"></th><th></th></tr></table>
<p class="zeile"><button onclick="gZeile()" data-t="w_einr.geraet_dazu"></button><button onclick="suchen().then(gTabelle)" data-t="w_einr.neu_suchen"></button><button class="primaer" onclick="gSpeichern()" data-t="knopf.speichern"></button></p><p id="g_m"></p></div>

<div class="karte" id="s_drucker" hidden><h2><span data-t="w_einr.s2"></span> <a class="hilfe" href="/hilfe/einrichtung#drucker" target="_blank" title="" data-tt="nav.hilfe">?</a></h2><div id="d_liste"></div><p id="d_m"></p>
<div id="et_karte" hidden><h3 data-t="e094.titel"></h3><p class="klein" data-t="e094.web_erklaerung"></p>
<label for="et_modus" data-t="e094.wahl"></label><select id="et_modus" onchange="etArtenZeigen()"></select>
<div class="zeile"><select id="et_art1"></select><select id="et_art2"></select></div>
<p><label><input type="checkbox" id="et_nummer"> <span data-t="e094.nummer_immer"></span></label></p>
<h3 data-t="e094.drucker_rollen"></h3><div id="et_drucker"></div>
<details><summary data-t="e094.je_bauform"></summary><div id="et_bauformen" style="overflow-x:auto"></div></details>
<p><button class="primaer" onclick="etSpeichern(this)" data-t="e094.speichern"></button></p><p id="et_m"></p></div></div>

<div class="karte" id="s_netz" hidden><h2 data-t="w_einr.s3"></h2><div id="n_info"></div>
<div id="n_form" hidden>
<p class="klein" data-t="w_einr.netz_hinweis"></p>
<h3 data-t="w_einr.wlan"></h3><div class="zeile"><input id="w_ssid" placeholder="" data-tp="w_einr.wlan_name"><input id="w_pw" type="password" placeholder="" data-tp="w_einr.wlan_passwort"><button onclick="netz({art:'wlan',ssid:v('w_ssid'),passwort:document.getElementById('w_pw').value})" data-t="knopf.verbinden"></button></div>
<h3 data-t="w_einr.feste_adresse"></h3><div class="zeile"><input id="f_adr" placeholder="192.168.1.50/24"><input id="f_gw" placeholder="" data-tp="c_webseiten.gateway_tp"><input id="f_dns" placeholder="" data-tp="w_einr.dns">
<button onclick="netz({art:'fest',adresse:v('f_adr'),gateway:v('f_gw'),dns:v('f_dns')})" data-t="w_einr.setzen"></button><button onclick="netz({art:'dhcp'})" data-t="w_einr.wieder_dhcp"></button>
<button onclick="api('einrichtung/netz/bestaetigen',{}).then(r=>meld('n_m',r.meldung,1))" data-t="w_einr.adresse_bestaetigen"></button></div>
<p class="klein" data-t="w_einr.adresse_frist"></p></div><p id="n_m"></p></div>

<div class="karte" id="s_schnitt" hidden><h2><span data-t="w_einr.s4"></span> <a class="hilfe" href="/hilfe/einrichtung#schnittstellen" target="_blank" title="" data-tt="nav.hilfe">?</a></h2>
<h3 data-t="w_einr.mqtt"></h3>
<label><input type="checkbox" id="m_an"> <span data-t="w_einr.mqtt_an"></span></label>
<div class="zeile"><input id="m_host" placeholder="" data-tp="w_einr.broker"><input id="m_port" type="number" placeholder="1883" style="width:110px"><input id="m_ben" placeholder="" data-tp="konto.benutzer"><input id="m_pw" type="password" placeholder="" data-tp="konto.passwort"></div>
<label><input type="checkbox" id="m_ha"> <span data-t="w_einr.discovery"></span></label><label><input type="checkbox" id="m_st"> <span data-t="w_einr.mqtt_steuern"></span></label>
<h3 data-t="w_einr.agfeo"></h3><label><input type="checkbox" id="a_an"> <span data-t="w_einr.agfeo_an"></span></label>
<div class="zeile"><input id="a_anl" placeholder="" data-tp="w_einr.anlage"><input id="a_ben" placeholder="" data-tp="konto.benutzer"><input id="a_pw" type="password" placeholder="" data-tp="konto.passwort"></div>
<h3 data-t="w_einr.rechte_web"></h3><label><input type="checkbox" id="h_st"> <span data-t="w_einr.web_steuern"></span></label><label><input type="checkbox" id="h_dr"> <span data-t="w_einr.web_drucken"></span></label>
<p><button class="primaer" onclick="sSpeichern()" data-t="knopf.speichern"></button></p><p id="s_m"></p><h3 data-t="https.titel"></h3><div id="https_einr"></div><p id="https_m"></p></div>

<div class="karte" id="s_fertig" hidden><h2 data-t="w_einr.s5"></h2><p data-t="w_einr.fertig_text"></p>
<p><button class="primaer" onclick="fertig()" data-t="w_einr.abschliessen"></button></p><p id="f_m"></p></div>

<div class="karte" id="s_konto" hidden><h2><span data-t="w_einr.sicherheit_titel"></span> <a class="hilfe" href="/hilfe/einrichtung#benutzer" target="_blank" title="" data-tt="nav.hilfe">?</a></h2>
<p><a href="/konto" data-t="w_einr.zum_konto"></a></p><div id="sitz"></div>
<h3 data-t="w_einr.token_titel"></h3><p class="klein"><span data-t="w_einr.token_text"></span> <input id="tok" type="password" readonly value="" style="width:22em;font-family:monospace">
<button onclick="tokZeigen()" id="tok_z" data-t="w_einr.token_anzeigen"></button> <button onclick="tokKopieren()" data-t="w_einr.token_kopieren"></button> <span id="tok_m" class="klein"></span></p>
<p><button onclick="api('abmelden',{}).then(()=>{vergessen();location.reload()})" data-t="web.hier_abmelden"></button></p><p id="k_m"></p></div>

<div class="karte" id="s_akt" hidden><h2 data-t="w_einr.akt_titel"></h2>
<p class="klein" data-t="w_einr.akt_text"></p>
<div class="zeile"><input type="file" id="akt_datei" accept=".akkuupdate"><button onclick="hochladen()" data-t="w_einr.pruefen_bereitlegen"></button></div><p id="akt_m"></p>
<div id="akt_stand"></div>
<h3 data-t="piupd.suche_titel"></h3><p class="klein" data-t="piupd.suche_text"></p>
<label><input type="checkbox" id="akt_such_an" onchange="aEinwilligung(this)"> <span data-t="piupd.suche_schalter"></span></label>
<label><input type="checkbox" id="akt_such_auto" onchange="aSuche({automatisch: this.checked})"> <span data-t="piupd.automatisch"></span></label>
<p><button id="akt_such_knopf" onclick="aSuchen()" data-t="piupd.jetzt_suchen"></button></p><div id="akt_such_erg"></div><p id="akt_such_m"></p></div>
</div></main>
""" + _skript(r"""
const SCHRITTE = [["s_geraete","w_einr.r_geraete"],["s_drucker","w_einr.r_drucker"],["s_netz","w_einr.r_netz"],["s_schnitt","w_einr.r_schnitt"],["s_fertig","w_einr.r_fertig"],["s_konto","w_einr.r_sicherheit"],["s_akt","w_einr.r_akt"]];
let suche = null, konfig = null;
function v(id){ return document.getElementById(id).value.trim(); }
function meld(id, tx, gut){ const e = document.getElementById(id); e.textContent = tx; e.className = gut ? "gut" : "fehler"; }
function zeigeSchritt(id){ for (const [s] of SCHRITTE) document.getElementById(s).hidden = (s !== id);
  for (const b of document.querySelectorAll("#schritte button")) b.classList.toggle("an", b.dataset.s === id); }
async function start(){ let st; try { st = await api("einrichtung/stand"); } catch(e) { document.body.textContent = t("allgemein.fehler", {text: e.message}); return; }
  document.getElementById("stand").textContent = st.rechner + " · " + t("allgemein.version", {version: st.version});
  if (!st.passwort_gesetzt) { document.getElementById("k_pw").hidden = false; pwFeld("pw1", "pw_regeln", "pw_live", st.passwortregeln); return; }
  // Mac-App 0.9.3: nur Recht „aktualisieren“ (ohne „einstellungen“) → nur der Schritt Aktualisierung (vorher war die
  // Karte dann gar nicht erreichbar) / 0.9.3: only the right "aktualisieren" → only the update step (unreachable before)
  let schritte = SCHRITTE;
  try { konfig = await api("einrichtung/konfig"); } catch(e) {
    let re = []; if (e.status === 403) { try { re = (await api("ich")).rechte || []; } catch(x) {} }
    if (!re.includes("aktualisieren")) { document.getElementById("k_an").hidden = false; return; }
    schritte = SCHRITTE.filter(x => x[0] === "s_akt"); const h = document.createElement("p"); h.className = "hinweis"; h.textContent = t("webg.nur_aktualisieren");
    document.getElementById("assistent").prepend(h); }
  document.getElementById("assistent").hidden = false;
  const sch = document.getElementById("schritte"); sch.innerHTML = "";
  for (const [s, k] of schritte) { const b = document.createElement("button"); b.textContent = t(k); b.dataset.s = s; b.onclick = () => { zeigeSchritt(s); laden(s); }; sch.appendChild(b); }
  zeigeSchritt(schritte[0][0]); laden(schritte[0][0]); }
async function pwSetzen(){ const a = document.getElementById("pw1").value, b = document.getElementById("pw2").value;
  if (a !== b) return meld("pw_m", t("w_einr.verschieden"));
  try { const r = await pwSenden("einrichtung/passwort", {benutzer: v("pw0"), passwort: a}); merken(r.schluessel, false); location.reload(); } catch(e) { meld("pw_m", e.message); } }
async function anmelden(){ const b = document.getElementById("an_bleiben").checked;
  try { await anmeldenMit(document.getElementById("an_pw").value, b, t("w_einr.titel") + " " + navigator.platform, v("an_ben")); location.reload(); } catch(e) { meld("an_m", e.message); } }
async function suchen(){ suche = await api("einrichtung/suche"); return suche; }
async function laden(s){ try {
  if (s === "s_geraete") { if (!suche) await suchen(); gTabelle(); }
  if (s === "s_drucker") { await suchen(); dListe(); etLaden(); }      // Mac-App 0.9.4: Etiketten und Rollen
  if (s === "s_netz") nInfo(await api("einrichtung/netz"));
  if (s === "s_schnitt") { sFuellen(); httpsKarte("https_einr"); }      // Mac-App 0.9.3: HTTPS
  if (s === "s_konto") await kLaden();
  if (s === "s_akt") await aLaden();
  } catch(e) { if (e.anmelden) { vergessen(); location.reload(); } } }
// Mac-App 0.9.3.1 (Pi-Test): ohne passenden Vorschlag (z. B. Bluetooth-Suchzeile) „Modell wählen …“ statt erstem Modell
// 0.9.3.1: without a matching suggestion (e.g. Bluetooth search row) "choose model …" instead of the first model
function modellAuswahl(w, vorschlag){ const leer = !w && !(vorschlag && vorschlag.length);
  return '<select>' + (leer ? '<option value="" selected>' + esc(t("w_einr.modell_waehlen")) + '</option>' : '') + suche.modelle.map(m => '<option value="' + esc(m.schluessel) + '"' + ((m.schluessel === w || (!w && vorschlag && vorschlag[0] === m.schluessel)) ? ' selected' : '') + '>' + esc(m.name) + '</option>').join("") + '</select>'; }
// Mac-App 0.9.3.1 (Pi-Test): API-Token verdeckt; Kopieren auch ohne HTTPS (execCommand) / token masked; copy without HTTPS
function tokZeigen(){ const e = document.getElementById("tok"), z = e.type === "password"; e.type = z ? "text" : "password";
  document.getElementById("tok_z").textContent = t(z ? "w_einr.token_verbergen" : "w_einr.token_anzeigen"); }
function tokKopieren(){ const e = document.getElementById("tok"), alt = e.type; let ok = false; e.type = "text"; e.select();
  try { ok = document.execCommand("copy"); } catch(x) {} e.type = alt; e.setSelectionRange(0, 0); e.blur();
  if (!ok && navigator.clipboard) { navigator.clipboard.writeText(e.value).then(() => tokMeld()); return; } if (ok) tokMeld(); }
function tokMeld(){ const m = document.getElementById("tok_m"); m.textContent = t("w_einr.token_kopiert"); setTimeout(() => m.textContent = "", 3000); }
function portAuswahl(w){ const l = suche.schnittstellen.map(p => p.port).filter(Boolean); if (w && !l.includes(w)) l.unshift(w);
  return '<input list="ports" value="' + esc(w || "") + '" style="width:100%"><datalist id="ports">' + l.map(p => '<option value="' + esc(p) + '">').join("") + '</datalist>'; }
function gZeile(g){ g = g || {}; const tb = document.getElementById("g_tab"); const r = tb.insertRow(-1);
  r.innerHTML = '<td><input value="' + esc(g.name || "") + '" placeholder="' + esc(t("web.name")) + '"></td><td>' + modellAuswahl(g.modell, g.vorschlag) + '</td><td>' + portAuswahl(g.port) + '</td><td><button title="' + esc(t("knopf.loeschen")) + '" onclick="this.closest(\'tr\').remove()">✕</button></td>'; }
function gTabelle(){ const tb = document.getElementById("g_tab"); while (tb.rows.length > 1) tb.deleteRow(1);
  if (konfig.geraete.length) for (const g of konfig.geraete) gZeile(g);
  else for (const p of suche.schnittstellen.filter(p => p.vorschlag && p.vorschlag.length)) gZeile({port: p.port, vorschlag: p.port.startsWith("ble:") ? [] : p.vorschlag, name: p.beschreibung});
  if (tb.rows.length === 1) gZeile(); }
async function gSpeichern(){ const l = []; for (const r of [...document.getElementById("g_tab").rows].slice(1)) { const i = r.querySelectorAll("input,select");
    if (i[2].value.trim()) { if (!i[1].value) { meld("g_m", t("w_einr.modell_fehlt")); return; }
      l.push({name: i[0].value, modell: i[1].value, port: i[2].value.trim()}); } }
  try { const r = await api("einrichtung/geraete", {geraete: l}); meld("g_m", r.meldung, 1); konfig = await api("einrichtung/konfig"); } catch(e) { meld("g_m", e.message); } }
function dListe(){ let h = suche.drucker.length ? "<p>" + esc(t("w_einr.eingerichtet")) + " " + suche.drucker.map(d => esc(d.name) + (d.dymo ? " (Dymo)" : "") + (d.standard ? " – " + esc(t("w_einr.standard")) : "")).join(", ") + "</p>" : "<p>" + esc(t("w_einr.kein_drucker")) + "</p>";
  for (const a of suche.druckeranschluesse) h += '<p class="zeile">' + esc(a.name) + ' <button class="primaer" onclick="dEinrichten(\'' + encodeURIComponent(a.uri) + '\')">' + esc(t("w_einr.einrichten")) + '</button></p>';
  if (!suche.druckeranschluesse.length) h += '<p class="klein">' + esc(t("w_einr.kein_usb_drucker")) + '</p>';
  document.getElementById("d_liste").innerHTML = h + '<button onclick="laden(\'s_drucker\')">' + esc(t("w_einr.neu_suchen")) + '</button>'; }
// Mac-App 0.9.4: Etiketten und Rollen (GET/POST etikett/einstellungen) – Etikettenwahl, Rollen je Drucker, je Bauform
// 0.9.4: labels and rolls – label choice, rolls per printer, per cell size
let ET = null;
function etSel(id, liste, wert, leer){ const e = document.getElementById(id); if (!e) return "";
  const o = (leer !== undefined ? [["", leer]] : []).concat(liste);
  e.innerHTML = o.map(([k, n]) => '<option value="' + esc(k) + '"' + (k === (wert || "") ? " selected" : "") + ">" + esc(n) + "</option>").join(""); }
function etSelHtml(id, liste, wert, leer){ const o = (leer !== undefined ? [["", leer]] : []).concat(liste);
  return '<select id="' + esc(id) + '">' + o.map(([k, n]) => '<option value="' + esc(k) + '"' + (k === (wert || "") ? " selected" : "") + ">" + esc(n) + "</option>").join("") + "</select>"; }
function etArtenZeigen(){ const m = document.getElementById("et_modus").value;
  zeige("et_art1", m !== "bauform"); zeige("et_art2", m === "zwei"); }
async function etLaden(){ try { ET = await api("etikett/einstellungen"); } catch(e) { zeige("et_karte", false); return; }
  const med = ET.medien.map(x => [x[0], x[1]]);
  etSel("et_modus", ET.modi, ET.modus); etSel("et_art1", med, ET.arten[0], t("e094.eingelegte_rolle")); etSel("et_art2", med, ET.arten[1], t("e094.keine"));
  document.getElementById("et_nummer").checked = !!ET.nummer_immer; etArtenZeigen();
  document.getElementById("et_drucker").innerHTML = (ET.eingerichtete_drucker || []).map((d, i) => {
    const e = ET.drucker[d.name] || {rollen: []}, cups = (ET.medien.find(x => x[0] === d.cups_vorgabe) || [0, t("e094.unbekannt")])[1];
    return '<p class="zeile"><b>' + esc(d.name) + "</b> " + etSelHtml("et_r1_" + i, med, (e.rollen || [])[0], t("e094.cups_vorgabe", {medium: cups}))
      + " " + etSelHtml("et_r2_" + i, med, (e.rollen || [])[1], t("e094.keine_zweite")) + "</p>"; }).join("") || "<p>" + esc(t("w_einr.kein_drucker")) + "</p>";
  const ab = ET.anbringungen, fn = ET.felder_namen;
  document.getElementById("et_bauformen").innerHTML = '<table><tr><th>' + [t("e094.sp_bauform"), t("e094.sp_etikett"), t("e094.sp_anbringung"), t("e094.sp_code"), t("e094.sp_felder"), t("e094.sp_vorgabe")].map(esc).join("</th><th>") + "</th></tr>"
    + Object.entries(ET.bauformen).map(([k, b]) => "<tr><td>" + esc(b.name) + "</td><td>" + etSelHtml("et_m_" + k, med, b.medium) + "</td><td>" + etSelHtml("et_a_" + k, ab, b.art) + "</td><td>"
      + '<input type="checkbox" id="et_c_' + esc(k) + '"' + (b.code !== "kein" ? " checked" : "") + "></td><td>"
      + fn.map(([f, n]) => '<label class="klein"><input type="checkbox" data-bf="' + esc(k) + '" data-f="' + esc(f) + '"' + (b.felder_wirksam.includes(f) ? " checked" : "") + "> " + esc(n) + "</label>").join(" ")
      + '</td><td><input type="checkbox" id="et_v_' + esc(k) + '"></td></tr>').join("") + "</table>";
  document.querySelectorAll("#et_bauformen select, #et_bauformen input").forEach(e => e.addEventListener("change", () => { const z = e.closest("tr"); if (z) z.dataset.geaendert = "1"; }));
  zeige("et_karte", true); }
async function etSpeichern(k){ await gesperrt(k, async () => { const m = document.getElementById("et_modus").value, a1 = document.getElementById("et_art1").value, a2 = document.getElementById("et_art2").value;
  const neu = {modus: m, arten: m === "bauform" ? [] : [a1, m === "zwei" ? a2 : ""].filter(x => x), nummer_immer: document.getElementById("et_nummer").checked, drucker: {}, bauformen: {}};
  (ET.eingerichtete_drucker || []).forEach((d, i) => { neu.drucker[d.name] = {rollen: [document.getElementById("et_r1_" + i).value, document.getElementById("et_r2_" + i).value].filter(x => x)}; });
  for (const [bf, b] of Object.entries(ET.bauformen)) { const z = document.getElementById("et_m_" + bf).closest("tr");
    if (document.getElementById("et_v_" + bf).checked) { neu.bauformen[bf] = {vorgabe: true}; continue; }
    if (!z.dataset.geaendert) continue;
    neu.bauformen[bf] = {medium: document.getElementById("et_m_" + bf).value, art: document.getElementById("et_a_" + bf).value,
      code: document.getElementById("et_c_" + bf).checked ? (b.code === "kein" ? "auto" : b.code) : "kein",
      felder: ET.felder_namen.map(x => x[0]).filter(f => document.querySelector('#et_bauformen input[data-bf="' + bf + '"][data-f="' + f + '"]').checked)}; }
  try { await api("etikett/einstellungen", neu); meld("et_m", t("e094.gespeichert"), 1); etLaden(); } catch(e) { meld("et_m", e.message); } }); }
async function dEinrichten(u){ try { const r = await api("einrichtung/drucker", {uri: decodeURIComponent(u), name: "DYMO_LabelWriter_320"}); meld("d_m", r.meldung, 1); laden("s_drucker"); } catch(e) { meld("d_m", e.message); } }
function nInfo(n){ document.getElementById("n_info").innerHTML = "<p>" + th("w_einr.rechner", {rechner: "<b>" + esc(n.rechner) + "</b>", lokal: "<code>" + esc(n.rechner) + ".local</code>"}) + "</p><p>" + n.adressen.map(a => esc(a.schnittstelle) + " " + esc(a.adresse) + (a.praefix ? "/" + a.praefix : "")).join("<br>") + "</p>";
  document.getElementById("n_form").hidden = !n.nmcli; if (!n.nmcli) document.getElementById("n_info").innerHTML += '<p class="klein">' + esc(t("w_einr.netz_os")) + '</p>'; }
async function netz(d){ try { const r = await api("einrichtung/netz", d); meld("n_m", r.meldung, r.ok); } catch(e) { meld("n_m", e.message); } }
function sFuellen(){ const m = konfig.mqtt, a = konfig.agfeo_http, h = konfig.http;
  document.getElementById("m_an").checked = m.an; document.getElementById("m_host").value = m.host; document.getElementById("m_port").value = m.port; document.getElementById("m_ben").value = m.benutzer; document.getElementById("m_pw").value = m.passwort;
  document.getElementById("m_ha").checked = m.ha_discovery; document.getElementById("m_st").checked = m.steuern;
  document.getElementById("a_an").checked = a.an; document.getElementById("a_anl").value = a.anlage; document.getElementById("a_ben").value = a.benutzer; document.getElementById("a_pw").value = a.passwort;
  document.getElementById("h_st").checked = h.steuern; document.getElementById("h_dr").checked = h.drucken; }
async function sSpeichern(){ const c = id => document.getElementById(id).checked;
  const d = {mqtt: {an: c("m_an"), host: v("m_host"), port: Number(v("m_port") || 1883), benutzer: v("m_ben"), passwort: document.getElementById("m_pw").value, ha_discovery: c("m_ha"), steuern: c("m_st")},
    agfeo_http: {an: c("a_an"), anlage: v("a_anl"), benutzer: v("a_ben"), passwort: document.getElementById("a_pw").value}, http: {steuern: c("h_st"), drucken: c("h_dr")}};
  try { const r = await api("einrichtung/schnittstellen", d); meld("s_m", r.meldung, 1); konfig = await api("einrichtung/konfig"); } catch(e) { meld("s_m", e.message); } }
async function fertig(){ try { const r = await api("einrichtung/fertig", {}); meld("f_m", r.meldung + " – " + t("w_einr.uebersicht_gleich"), 1); setTimeout(() => location.href = "/", 4000); } catch(e) { meld("f_m", e.message); } }
function sitzTabelle(s, mitKopplung){ return "<table><tr><th>" + esc(t("web.geraet")) + "</th><th>" + esc(t("web.angemeldet")) + "</th><th>" + esc(t("web.zuletzt")) + "</th><th></th></tr>" + s.sitzungen.map(x => "<tr><td>" + esc(x.name) + (x.id === s.eigene ? " <b>(" + esc(t("web.dieses")) + ")</b>" : "") + (x.dauerhaft ? " · " + esc(t("web.bleibt_angemeldet")) : "") + "</td><td>" + esc(zeit(x.angelegt)) + "</td><td>" + esc(zeit(x.zuletzt)) + '</td><td><button class="gefahr" onclick="widerrufen(\'' + esc(x.id) + '\')">' + esc(t("knopf.abmelden")) + '</button></td></tr>').join("") + "</table>"; }
async function kLaden(){ const s = await api("ich/sitzungen"); document.getElementById("tok").value = konfig.token;
  document.getElementById("sitz").innerHTML = sitzTabelle(s); }
async function widerrufen(id){ try { const r = await api("ich/widerrufen", {id: id}); meld("k_m", r.meldung, 1); await kLaden(); } catch(e) { if (e.anmelden) { vergessen(); location.reload(); } else meld("k_m", e.message); } }
async function hochladen(){ const f = document.getElementById("akt_datei").files[0]; if (!f) return meld("akt_m", t("w_einr.datei_waehlen"));
  meld("akt_m", t("w_einr.wird_geprueft"), 1); try { const r = await api("einrichtung/aktualisierung", f, true); meld("akt_m", r.meldung, 1); aLaden(); } catch(e) { meld("akt_m", e.message); } }
// Mac-App 0.9.3: sicher einspielen, Rückweg, Updatesuche (Recht „aktualisieren“) / safe install, roll-back, update search
let aSt = null, aUhr = null, aFehlversuche = 0;
async function aLaden(){ try { aSt = await api("einrichtung/aktualisierung/stand"); aFehlversuche = 0; } catch(e) {
    if (aSt && (aSt.lauf.laeuft || aSt.auftrag_wartet) && ++aFehlversuche < 120) { meld("akt_m", t("piupd.neustart"), 1); aUhr = setTimeout(aLaden, 3000); }
    else meld("akt_m", e.message); return; }
  const st = aSt, l = st.lauf || {}; let h = "<p>" + esc(t("piupd.laufend", {fassung: st.laufend})) + "</p>";
  // Mac-App 0.9.3: „SD-Karte schonen“ – Knopf gesperrt, Grund steht sichtbar daneben (auch als Tooltip); Vormerkung,
  // solange Ladevorgänge laufen (abbrechbar) / 0.9.3: SD protection – button disabled with the visible reason;
  // queued install while charging processes run (cancellable)
  const vm = st.vorgemerkt, sperre = l.laeuft || st.auftrag_wartet || st.nur_lesen || !!vm;
  if (st.nur_lesen) h += '<p class="fehler" id="akt_nur_lesen"><b>' + esc(t("piupd.einspielen_gesperrt")) + "</b> " + esc(t("piupd.nur_lesen")) + "</p>";
  if (st.bereit) { h += "<p><b>" + esc(t("piupd.bereit", {fassung: st.bereit.version, zeit: zeit(st.bereit.angenommen)})) + "</b></p>";
    h += st.helfer ? '<p class="zeile"><button class="primaer" onclick="aEinspielen()"' + (sperre ? " disabled" : "") + (st.nur_lesen ? ' title="' + esc(t("piupd.nur_lesen")) + '" aria-describedby="akt_nur_lesen"' : "") + ">" + esc(t("piupd.einspielen")) + "</button>" : '<p class="klein">' + esc(t("piupd.kein_helfer")) + '</p><p class="zeile">';
    h += '<button onclick="aVerwerfen()">' + esc(t("piupd.verwerfen")) + "</button></p>"; }
  if (vm) { h += '<div class="hinweis" id="akt_vorgemerkt"><p><b>' + esc(t("piupd.vorgemerkt_titel", {fassung: vm.version || "?"})) + "</b> "
      + esc(t("piupd.vorgemerkt_von", {zeit: zeit(vm.zeit), wer: vm.wer || "–"})) + "</p>"
      + (vm.fehler ? '<p class="fehler">' + esc(t("piupd.vormerkung_fehler", {text: vm.fehler})) + "</p>"
         : (st.belegt && st.belegt.length ? "<p>" + esc(t("piupd.vorgemerkt_belegt", {kanaele: st.belegt.join(", ")})) + "</p>"
            : '<p class="gut">' + esc(t("piupd.vorgemerkt_frei", {s: Math.max(0, (vm.ruhe_s || 60) - (vm.frei_seit_s || 0))})) + "</p>"))
      + '<p><button onclick="aAuftrag(\'vormerkung_abbrechen\')">' + esc(t("piupd.vormerkung_abbrechen")) + "</button></p></div>"; }
  if (st.auftrag_wartet && !l.laeuft) h += '<p class="gut">' + esc(t("piupd.wartet")) + "</p>";
  if (l.laeuft) h += '<p class="gut">' + esc(t("piupd.laeuft", {schritt: t("piupd.schritt_" + (l.schritt || "pruefen"))})) + "</p>";
  else if (l.ergebnis) h += '<p class="' + (l.ergebnis === "ok" ? "gut" : "fehler") + '">' + esc(t("piupd.ergebnis_" + l.ergebnis, {zeit: zeit(l.ende || l.aktualisiert), von: l.von || "–", nach: l.nach || "–", grund: l.meldung || ""})) + "</p>";
  if (st.helfer) { h += "<h3>" + esc(t("piupd.sicherungen")) + "</h3>";
    h += st.sicherungen.length ? "<table><tr><th>" + esc(t("piupd.sp_zeit")) + "</th><th>" + esc(t("piupd.sp_fassung")) + "</th><th>" + esc(t("piupd.sp_grund")) + "</th><th></th></tr>" + st.sicherungen.map(x => "<tr><td>" + esc(zeit(x.zeit)) + "</td><td>" + esc(x.fassung || "–") + (x.paket_da ? "" : " <span class=\"klein\">(" + esc(t("piupd.nur_daten")) + ")</span>") + "</td><td>" + esc(x.grund || "") + '</td><td><button class="gefahr" onclick="aZurueck(\'' + esc(x.id) + '\')"' + (l.laeuft ? " disabled" : "") + ">" + esc(t("piupd.zurueck_knopf", {fassung: x.fassung || "?"})) + "</button></td></tr>").join("") + "</table>" : '<p class="klein">' + esc(t("piupd.keine_sicherung")) + "</p>";
    if (st.protokoll.length) h += "<details><summary>" + esc(t("piupd.protokoll")) + "</summary><pre style=\"white-space:pre-wrap;font-size:12px\">" + esc(st.protokoll.join("\n")) + "</pre></details>"; }
  document.getElementById("akt_stand").innerHTML = h;
  const s = st.suche || {}; document.getElementById("akt_such_an").checked = !!s.einwilligung; const au = document.getElementById("akt_such_auto"); au.checked = !!s.automatisch; au.disabled = !s.einwilligung;
  document.getElementById("akt_such_knopf").disabled = !s.einwilligung; let g = "";
  if (s.geprueft) { if (s.fehler) g = "<p class=\"fehler\">" + esc(t("piupd.ergebnis_suche_fehler", {zeit: zeit(s.geprueft), text: s.fehler})) + "</p>";
    else if (s.neu) { g = "<p><b>" + esc(t("piupd.ergebnis_neu", {fassung: s.neueste, zeit: zeit(s.geprueft)})) + "</b>" + (s.seite ? ' <a href="' + esc(s.seite) + '" target="_blank" rel="noopener">' + esc(t("piupd.release_seite")) + "</a>" : "") + "</p>";
      g += s.paket ? '<p><button class="primaer" onclick="aHerunterladen()"' + (s.laedt ? " disabled" : "") + ">" + esc(t("piupd.laden_knopf")) + "</button></p>" : '<p class="klein">' + esc(t("piupd.kein_pi_paket", {asset: st.asset})) + "</p>"; }
    else g = "<p>" + esc(t("piupd.ergebnis_aktuell", {fassung: s.neueste || st.laufend, zeit: zeit(s.geprueft)})) + "</p>"; }
  else if (s.einwilligung) g = '<p class="klein">' + esc(t("piupd.nie_gesucht")) + "</p>";
  document.getElementById("akt_such_erg").innerHTML = g;
  clearTimeout(aUhr); if (l.laeuft || st.auftrag_wartet) aUhr = setTimeout(aLaden, 3000); else if (vm && !vm.fehler) aUhr = setTimeout(aLaden, 10000); }
async function aAuftrag(pfad, d, mid){ try { const r = await api("einrichtung/aktualisierung/" + pfad, d || {}); meld(mid || "akt_m", r.meldung, r.ok !== false); } catch(e) { meld(mid || "akt_m", e.message); } await aLaden(); }
function aEinspielen(){ if (!aSt || !aSt.bereit) return; const b = aSt.belegt || [];
  // Mac-App 0.9.3: laufen Ladevorgänge, wird vorgemerkt (Rückfrage sagt das) / 0.9.3: busy channels → queued
  if (confirm(b.length ? t("piupd.frage_vormerken", {fassung: aSt.bereit.version, anzahl: b.length, kanaele: b.join(", ")}) : t("piupd.frage_einspielen", {fassung: aSt.bereit.version}))) aAuftrag("einspielen"); }
function aVerwerfen(){ aAuftrag("verwerfen"); }
function aZurueck(id){ const x = aSt.sicherungen.find(s => s.id === id); if (x && confirm(t("piupd.frage_zurueck", {fassung: x.fassung, zeit: zeit(x.zeit)}))) aAuftrag("zurueck", {sicherung: id}); }
function aEinwilligung(cb){ if (cb.checked && !confirm(t("piupd.frage_einwilligung"))) { cb.checked = false; return; } aSuche({einwilligung: cb.checked}); }
function aSuche(d){ aAuftrag("suche", d, "akt_such_m"); }
function aSuchen(){ meld("akt_such_m", "…", 1); aAuftrag("suchen", {}, "akt_such_m"); }
function aHerunterladen(){ const p = aSt.suche.paket; if (!confirm(t("piupd.frage_laden", {fassung: aSt.suche.neueste, mb: z((p.groesse || 0) / 1e6, 1)}))) return;
  meld("akt_such_m", t("piupd.laedt"), 1); aAuftrag("laden", {}, "akt_such_m"); }
spracheLaden().then(start);
""")


# --------------------------------------------------------------------------- Bedienfeld / kiosk (0.6.0)
# Schlanke Kopfleiste: Das Bedienfeld läuft als feste Anzeige im Vollbild (Wand-/Tischgerät); volle Navigation würde
# dort nur vom Überblick wegführen. / slim header: the kiosk is a fixed full-screen display.
# Mac-App 0.9.3: Kacheln wie im Programm (Rand und Kopfband in der Zustandsfarbe), groß für das Bedienfeld
# 0.9.3: tiles as in the program (border and header band in the state colour), large for the kiosk
KIOSK = seitenkopf("nav.bedienfeld", r"""
#raster{padding:14px;--kachel-breite:320px}
.kachel .band .titel{font-size:21px}.kachel .band .zst{font-size:17px}
.gross{font-size:44px;font-variant-numeric:tabular-nums;font-weight:600}
.mittel{font-size:24px;font-variant-numeric:tabular-nums}
.kachel button{min-height:56px;font-size:20px;padding:6px 22px}
#anmeldung{max-width:520px;margin:40px auto}
""") + r"""<body data-titel="nav.bedienfeld">
""" + kopf_schlank("nav.bedienfeld", (("/", "nav.uebersicht"), ("/lotse", "nav.ladelotse")),
                   '<button onclick="vollbild()" title="" data-tt="web.vollbild">⛶</button>') + r"""
<div id="anmeldung" class="karte" hidden><h2 data-t="knopf.anmelden"></h2><p class="klein" data-t="w_kiosk.einmalig"></p>
<label for="ben" data-t="web.benutzername_token"></label><input id="ben" autocomplete="username" style="width:100%">
<label for="pw" data-t="web.passwort_token"></label><input id="pw" type="password" style="width:100%" onkeydown="if(event.key==='Enter')anmelden()">
<label><input id="bleiben" type="checkbox" checked> <span data-t="w_kiosk.bleiben"></span></label>
<p><button class="primaer" onclick="anmelden()" data-t="knopf.anmelden"></button></p><p id="am" class="fehler"></p></div>
<div id="raster" class="raster"></div>
""" + _skript(r"""
const SEITENNAME = "nav.bedienfeld";
""", ANMELDEKARTE_JS, r"""
async function steuern(g, k, a){ if (!confirm(t(a === "start" ? "w_kiosk.starten_frage" : "w_kiosk.stoppen_frage", {kanal: k}))) return;
  try { const r = await api(g + "/k" + k + "/" + a, {}); alert(r.meldung); } catch(e) { alert(e.message); } laden(); }
function start(){ laden(); }
async function laden(){ if (!schluessel()) { zeige("anmeldung", true); return; }
  let d; try { d = await api("status"); } catch(e) { if (e.anmelden) { vergessen(); zeige("anmeldung", true); } else document.getElementById("stand").textContent = t("allgemein.keine_verbindung"); return; }
  document.getElementById("stand").textContent = zeit(d.zeit);
  let h = "";
  for (const g of d.geraete) for (const k of g.kanaele) {
    const kn = (d.steuern && g.schreiben_freigegeben) ? '<div class="knoepfe"><button class="primaer" onclick="steuern(\'' + g.id + '\',' + k.nr + ',\'start\')">' + esc(t("knopf.start")) + '</button><button class="gefahr" onclick="steuern(\'' + g.id + '\',' + k.nr + ',\'stopp\')">' + esc(t("knopf.stopp")) + '</button></div>' : (g.schreibsperre ? '<div class="klein fehler">\u26a0 ' + esc(g.schreibsperre) + '</div>' : "");
    /* Mac-App 0.9.2: eigener Name (kurz) und Kanalname / own name (short) and channel name */
    const code = Number(k.anzeige_code || k.statuscode || 0);  /* Mac-App 0.9.3: Farbe des letzten Ergebnisses / colour of the last result */     /* Mac-App 0.9.3: Kopfband / header band */
    h += '<div class="kachel zs' + code + '"><div class="band"><span class="titel">' + esc(g.anzeige || g.name) + ' · ' + esc(k.kanal_anzeige || ('K' + k.nr)) + '</span><span class="zst">' + esc(SYM["s" + code] || "") + " " + esc(k.status == null ? t("zustand." + "s" + code) : k.status) + '</span></div>' +
      '<div class="klein">' + (k.akku ? '<a href="/akku?nr=' + encodeURIComponent(k.akku) + '">' + esc(t("detail.titel", {nummer: k.akku})) + '</a> · ' : '') + esc(k.programm_anzeige || k.programm) + ' · ' + esc(k.akkutyp) + ' · ' + z(k.kapazitaet_nenn_ah, 2) + ' Ah</div>' +
      '<div class="gross">' + z(k.spannung_v, 3) + ' V</div><div class="mittel">' + z(k.strom_a, 3) + ' A · ' + z(k.kapazitaet_mah, 0) + ' mAh</div>' +
      '<div class="klein">' + esc(t("w_start.dauer_rest", {dauer: dauer(k.dauer_s), rest: dauer(k.restzeit_s)})) + (k.temperatur_c !== null ? ' · ' + z(k.temperatur_c, 1) + ' °C' : '') + '</div>' +
      (k.flachkopf_hinweis ? '<div class="klein fehler">' + esc(t("flachkopf.hinweis")) + '</div>' : '') + kn + '</div>';   /* Mac-App 0.9.3 */
  }
  document.getElementById("raster").innerHTML = h || '<p class="karte">' + esc(t("w_start.keine_geraete")) + '</p>'; }
spracheLaden().then(() => { laden(); setInterval(laden, 5000); });
""")


# --------------------------------------------------------------------------- Konto / account (Mac-App 0.6.0)
# Mac-App 0.8.10: Sprache je Benutzerkonto (beim Token nur in diesem Browser) / language per account (token: browser)
KONTO = seitenkopf("nav.einstellungen_konto", r"""
/* Mac-App 0.9.3: Gruppen wie im Programm, Rechte-Matrix; schmal (Handy) Karten statt Tabelle, Rechte zweispaltig
   0.9.3: groups as in the program, rights matrix; narrow (phone) cards instead of a table, rights in two columns */
table.matrix .rn{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
table.matrix td.recht label{position:relative}
table.matrix td.recht.abw label{padding:4px 22px}
table.matrix .abwz{position:absolute;top:50%;right:5px;transform:translateY(-50%);font-size:15px}
table.matrix td.name{white-space:nowrap}
@media (max-width:820px){
 table.matrix,table.matrix>tbody{display:block;border:0;background:none;border-radius:0}
 table.matrix>thead{display:none}
 table.matrix>tbody.ben{display:grid;grid-template-columns:1fr 1fr;gap:4px 12px;background:var(--karte);border:1px solid var(--gruppe-rand);border-radius:var(--ecke);padding:10px 12px;margin:0 0 12px}
 table.matrix>tbody.ben>tr{display:contents}
 table.matrix td{display:block;border:0!important;padding:0!important;background:none}
 table.matrix td.name{grid-row:1;grid-column:1;align-self:center;font-size:17px}
 table.matrix td.aktiv{grid-row:1;grid-column:2;justify-self:end;align-self:center}
 table.matrix td.rolle{grid-column:1/-1}table.matrix .rolle select{max-width:none;width:100%}
 table.matrix td.recht{text-align:left}
 table.matrix td.recht label{display:flex;justify-content:flex-start;gap:8px;width:100%;min-height:36px}
 table.matrix .rn{position:static;width:auto;height:auto;overflow:visible;clip:auto}
 table.matrix td.recht.abw label{padding:4px 6px}table.matrix .abwz{position:static;transform:none}
 table.matrix tr.aktionen>td{grid-column:1/-1;padding-top:8px!important}
 table.matrix .aktionen .knoepfe{display:grid;grid-template-columns:1fr 1fr;gap:8px}
 table.matrix .aktionen button{width:100%}
 table.matrix label.schalterzeile{display:flex;align-items:center;gap:8px;margin:0}}
""") + r"""<body data-titel="nav.einstellungen_konto">
""" + kopf("konto", "nav.einstellungen_konto", "/hilfe/einrichtung#benutzer") + r"""
<main>
<div class="karte" id="k_sprache"><h2 data-t="konto.sprache"></h2>
<div class="zeile"><select id="sp_wahl"><option value="" data-t="w_konto.sprache_browser"></option></select>
<button class="primaer" onclick="spracheSpeichern(this)" data-t="knopf.speichern"></button></div>
<p class="klein" data-t="konto.sprache_hinweis"></p>
<p class="klein" id="sp_lokal" hidden data-t="w_konto.sprache_lokal"></p><p id="sp_m"></p></div>
<div class="karte" id="einrichtung" hidden><h2 id="einr_titel" data-t="webg.desktop_titel"></h2><div id="einr_inhalt"></div></div>
""" + B10_KARTEN + r"""
<div class="karte" id="k_an" hidden><h2 data-t="knopf.anmelden"></h2>
<label for="an_ben" data-t="web.benutzername"></label><input id="an_ben" autocomplete="username" style="width:100%">
<label for="an_pw" data-t="konto.passwort"></label><input id="an_pw" type="password" autocomplete="current-password" style="width:100%" onkeydown="if(event.key==='Enter')anmelden()">
<label><input id="an_bleiben" type="checkbox"> <span data-t="web.angemeldet_bleiben"></span></label>
<p><button class="primaer" onclick="anmelden()" data-t="knopf.anmelden"></button></p><p id="an_m" class="fehler"></p></div>

<div id="inhalt" hidden>
<div class="karte"><h2><span data-t="w_konto.profil"></span> <a class="hilfe" href="/hilfe#konto" target="_blank" title="" data-tt="nav.hilfe">?</a></h2><p id="p_rolle" class="klein"></p>
<div class="formular">
<label for="p_tel" data-t="w_konto.systemtelefon"></label><input id="p_tel" placeholder="" data-tp="w_konto.bsp_tel">
<label for="p_nur" data-t="w_konto.nur_zu"></label><select id="p_nur"></select>
<label for="p_ger" data-t="w_konto.nur_geraete"></label><input id="p_ger" placeholder="" data-tp="w_konto.bsp_geraete">
<label for="p_ruhe" data-t="w_konto.ruhezeit"></label><input id="p_ruhe" placeholder="22:00-07:00">
</div>
<p class="klein" data-t="w_konto.systemtelefon_text"></p>
<h3 data-t="w_konto.welche_meldungen"></h3><div id="p_meld" class="rechte"></div>
<p class="klein" data-t="w_konto.verwalter_immer"></p>
<p class="knoepfe"><button class="primaer" onclick="profil()" data-t="w_konto.profil_speichern"></button></p><p id="p_m"></p></div>
<div class="karte"><h2 data-t="w_konto.meine_handys"></h2><div id="p_handys" class="klein"></div><p id="h_m"></p>
<p class="knoepfe"><button onclick="koppeln('ich/kopplung', {})" data-t="w_konto.handy_code"></button> <span class="klein" data-t="w_konto.handy_code_text"></span></p>
<div id="kopplung" hidden style="text-align:center"><div id="k_bild"></div><p id="k_text" class="klein"></p><p><button onclick="kZu()" data-t="knopf.schliessen"></button></p></div></div>
<div class="karte"><h2 data-t="w_konto.passwort_aendern"></h2><p id="pn_regeln" class="klein"></p><div class="zeile"><input id="pa" type="password" placeholder="" data-tp="w_konto.bisheriges" autocomplete="current-password"><input id="pn" type="password" placeholder="" data-tp="pw.neues" autocomplete="new-password"><button class="primaer" onclick="pwAendern()" data-t="w_konto.aendern"></button></div><p id="pn_live" class="klein"></p></div>
<div class="karte"><h2 data-t="w_konto.meine_anmeldungen"></h2><div id="sitz"></div>
<p class="knoepfe"><button onclick="api('abmelden',{}).then(()=>{vergessen();location.reload()})" data-t="web.hier_abmelden"></button><button class="gefahr rechts" onclick="ueberall()" data-t="w_konto.ueberall_abmelden"></button></p><p id="s_m"></p></div>

<div class="karte" id="verw" hidden><h2><span data-t="w_konto.verwalten"></span> <a class="hilfe" href="/hilfe/einrichtung#benutzer" target="_blank" title="" data-tt="nav.hilfe">?</a></h2><div id="b_liste"></div>
<p class="klein" id="b_legende"></p><p id="b_m"></p>
<h3 data-t="w_konto.neuer_benutzer"></h3><p id="n_regeln" class="klein"></p><div class="zeile"><input id="n_name" placeholder="" data-tp="web.name"><input id="n_pw" type="password" placeholder="" data-tp="pw.neues" autocomplete="new-password"><select id="n_rolle"></select><button class="primaer" onclick="anlegen()" data-t="w_konto.anlegen"></button></div><p id="n_live" class="klein"></p>
<p class="klein" data-t="einfach.rollen_text"></p><p class="klein" id="n_rolle_erkl"></p>
<p class="knoepfe"><a href="/zugaenge" data-t="zugang.zur_seite"></a><button class="gefahr rechts" onclick="alleAbmelden()" data-t="w_konto.alle_abmelden"></button></p></div>
<div class="karte" id="verw_regeln" hidden><h2 data-t="pw.regeln_titel"></h2><p class="klein" data-t="pw.regeln_erklaerung"></p>
<div class="formular"><label for="r_laenge" data-t="pw.mindestlaenge"></label><input id="r_laenge" type="number" min="1" max="128" style="width:110px"></div>
<div class="rechte"><label><input type="checkbox" id="r_ziffer"> <span data-t="pw.verlangt_ziffer"></span></label><label><input type="checkbox" id="r_sonder"> <span data-t="pw.verlangt_sonderzeichen"></span></label><label><input type="checkbox" id="r_gk"> <span data-t="pw.verlangt_gross_klein"></span></label><label><input type="checkbox" id="r_hart"> <span data-t="pw.hart"></span></label></div>
<p class="knoepfe"><button class="primaer" onclick="regelnSpeichern(this)" data-t="knopf.speichern"></button></p><p id="r_m"></p></div>
</div>
<div class="karte" id="ueber_karte"><h2 data-t="allgemein.ueber"></h2><div id="ueber"></div>
<p class="klein"><span data-t="allgemein.lizenz_text"></span> <a href="/lizenz" target="_blank" data-t="allgemein.lizenz"></a> · <a href="/kiosk" data-t="nav.bedienfeld"></a></p></div>
</main>
""" + _skript(r"""
// Mac-App 0.9.2: Über-Inhalt (Dank und Ursprung mit Links, Beta, Prüfstand) aus GET /api/v1/ueber – gleicher
// Wortlaut wie im Programm und in der App. / about content from GET /api/v1/ueber – same wording as program and app.
async function ueberLaden(){ let d; try { d = await api("ueber"); } catch(e) { return; }
  const pr = d.pruefstand || [];
  const echt = pr.filter(p => p.stufe === "echt").map(p => esc(p.name)).join(", ");
  const rest = pr.filter(p => p.stufe !== "echt").map(p => esc(p.name)).join(", ");
  document.getElementById("ueber").innerHTML = "<p>" + esc(d.name) + " " + esc(d.version) + " – " + esc(d.kurz) + "</p>"
    + "<h3>" + esc(d.dank_titel) + "</h3><p>" + esc(d.dank) + "</p><p>"
    + (d.links || []).map(l => '<a href="' + esc(l.url) + '" target="_blank" rel="noopener noreferrer">' + esc(l.text) + "</a>"
        + (l.archiv ? ' (<a href="' + esc(l.archiv) + '" target="_blank" rel="noopener noreferrer">' + esc(d.archiv_text || t("c_webseiten.archiv")) + "</a>)" : "")).join(" · ")
    + "</p><p class=\"klein\">" + esc(d.lizenz) + "</p>"
    + "<h3>" + esc(d.beta_titel) + "</h3><p>" + esc(d.beta) + "</p>"
    + "<h3>" + esc(d.pruefstand_titel) + "</h3><p class=\"klein\"><b>" + esc(pr.length ? (pr.find(p => p.stufe === "echt") || {}).text || "" : "") + ":</b> " + echt
    + "<br><b>" + esc((pr.find(p => p.stufe !== "echt") || {}).text || "") + ":</b> " + rest + "</p><p>" + esc(d.rueckmeldung) + "</p>"; }
setTimeout(ueberLaden, 300);
let ich = null, verw = null;
function v(id){ return document.getElementById(id).value.trim(); }
function meld(id, tx, gut){ const e = document.getElementById(id); e.textContent = tx; e.className = gut ? "gut" : "fehler"; }
function spracheZeigen(){ const w = document.getElementById("sp_wahl");
  // Mac-App 0.9.1: Sprachliste aus den vorhandenen Sprachdateien / language list from the available language files
  if (w.options.length < 2) for (const [c, n] of SPRACHEN) { const o = document.createElement("option"); o.value = c; o.textContent = n; w.insertBefore(o, w.options[w.options.length - 1]); }
  w.value = MIT_KONTO ? KONTO_SPRACHE : (localStorage.getItem("akkusprache") || ""); zeige("sp_lokal", !MIT_KONTO); }
async function spracheSpeichern(k){ await gesperrt(k, async () => { const s = document.getElementById("sp_wahl").value;
  if (s) localStorage.setItem("akkusprache", s); else localStorage.removeItem("akkusprache");
  if (MIT_KONTO) { try { await api("ich/sprache", {sprache: s}); } catch(e) { meld("sp_m", e.message); return; } }
  meld("sp_m", t("konto.sprache_gespeichert"), 1); setTimeout(() => location.reload(), 600); }); }
// Mac-App 0.9.3: Karte „Einrichtung“ – Desktop-Betrieb: Hinweis, wo im Programm eingerichtet wird; Dienst: Link zur
// Einrichtungsseite (Recht einstellungen oder aktualisieren; Token: alle Rechte)
// 0.9.3: card "setup" – desktop mode: hint where to set up in the program; service: link to the setup page
async function einrKarte(rechte){ let st = {}; try { st = await (await fetch("/api/v1/" + mitSprache("einrichtung/stand"), {cache: "no-store"})).json(); } catch(e) { return; }
  const el = document.getElementById("einr_inhalt");
  if (st.desktop) { el.innerHTML = '<p class="hinweis">' + esc(t("webg.desktop_hinweis")) + "</p>"; zeige("einrichtung", true); }
  else if (!rechte || rechte.includes("einstellungen") || rechte.includes("aktualisieren")) {
    document.getElementById("einr_titel").textContent = t("webg.nav_einrichtung");
    el.innerHTML = '<p><a href="/einrichtung">' + esc(t("w_konto.zur_einrichtung")) + "</a></p>"; zeige("einrichtung", true); }
  if (location.hash === "#einrichtung") document.getElementById("einrichtung").scrollIntoView(); }
async function start(){ spracheZeigen(); if (!schluessel()) { zeige("k_an", true); return; }
  try { ich = await api("ich"); } catch(e) { if (e.anmelden) { zeige("k_an", true); } else { zeige("sp_lokal", true); einrKarte(null); } return; }
  einrKarte(ich.rechte);
  zeige("k_an", false); document.getElementById("inhalt").hidden = false;
  document.getElementById("stand").textContent = ich.name + " · " + ich.rolle_text;
  document.getElementById("p_rolle").textContent = t("w_konto.rolle_rechte", {rolle: ich.rolle_text, rechte: ich.rechte.map(r => ich.rechte_texte[r]).join(", ")});
  document.getElementById("p_tel").value = ich.telefone.join(", ");
  document.getElementById("p_meld").innerHTML = Object.entries(ich.meldungsarten).map(([k, tx]) => '<label><input type="checkbox" data-m="' + esc(k) + '"' + (ich.meldungen[k] ? " checked" : "") + "> " + esc(tx) + "</label>").join("");
  document.getElementById("p_nur").innerHTML = Object.entries(ich.filter_arten || {}).map(([k, tx]) => '<option value="' + esc(k) + '"' + ((ich.filter || {}).nur === k ? " selected" : "") + ">" + esc(tx) + "</option>").join("");
  document.getElementById("p_ger").value = ((ich.filter || {}).geraete || []).join(", ");
  document.getElementById("p_ruhe").value = ich.ruhe || "";
  pwFeld("pn", "pn_regeln", "pn_live", ich.passwortregeln);          // Mac-App 0.9.3
  await hLaden();
  await sLaden();
  if (ich.rechte.includes("benutzer")) { zeige("verw", true); zeige("verw_regeln", true); await bLaden(); } }
async function anmelden(){ try { await anmeldenMit(document.getElementById("an_pw").value, document.getElementById("an_bleiben").checked, t("nav.konto") + " " + navigator.platform, v("an_ben")); location.reload(); } catch(e) { meld("an_m", e.message); } }
async function profil(){ const m = {}; for (const c of document.querySelectorAll("#p_meld input")) m[c.dataset.m] = c.checked;
  try { await api("ich/profil", {telefone: v("p_tel").split(/[,;]/).map(x => x.trim()).filter(x => x), meldungen: m,
    filter: {nur: v("p_nur") || "alle", geraete: v("p_ger").split(/[,;]/).map(x => x.trim()).filter(x => x)}, ruhe: v("p_ruhe")}); meld("p_m", t("detail.gespeichert"), 1); } catch(e) { meld("p_m", e.message); } }
async function hLaden(){ try { const g = await api("ich/geraete");
  document.getElementById("p_handys").innerHTML = g.geraete.length ? "<table><tr><th>" + esc(t("w_konto.handy")) + "</th><th>" + esc(t("w_konto.arten")) + "</th><th>" + esc(t("w_konto.ruhe")) + "</th><th></th></tr>" + g.geraete.map(x => "<tr><td>" + esc(x.name) + "</td><td>" + Object.entries(x.arten).filter(([k, a]) => a).map(([k]) => esc((g.arten || {})[k] || k)).join(", ") + "</td><td>" + esc(x.ruhe || "–") + '</td><td class="knopf"><button class="gefahr" onclick="hWeg(\'' + esc(x.id) + '\')">' + esc(t("knopf.loeschen")) + '</button></td></tr>').join("") + "</table>" : esc(t("w_konto.kein_handy")); } catch(e) {} }
async function hWeg(id){ try { const r = await api("ich/geraet_entfernen", {id: id}); meld("h_m", r.meldung, 1); await hLaden(); } catch(e) { meld("h_m", e.message); } }
async function pwAendern(){ try { const r = await pwSenden("ich/passwort", {alt: document.getElementById("pa").value, neu: document.getElementById("pn").value}); meld("s_m", r.meldung, 1); vergessen(); setTimeout(() => location.reload(), 2500); } catch(e) { meld("s_m", e.message); } }
async function sLaden(){ const s = await api("ich/sitzungen");
  document.getElementById("sitz").innerHTML = '<div class="tabwrap"><table><tr><th>' + esc(t("web.geraet")) + "</th><th>" + esc(t("web.angemeldet")) + "</th><th>" + esc(t("web.zuletzt")) + "</th><th></th></tr>" + s.sitzungen.map(x => "<tr><td>" + esc(x.name) + (x.id === s.eigene ? " <b>(" + esc(t("web.dieses")) + ")</b>" : "") + (x.dauerhaft ? " · " + esc(t("web.bleibt_angemeldet")) : "") + (x.gekoppelt ? " · " + esc(t("w_konto.per_code")) : "") + "</td><td>" + esc(zeit(x.angelegt)) + "</td><td>" + esc(zeit(x.zuletzt)) + '</td><td class="knopf"><button onclick="widerrufen(\'' + esc(x.id) + '\')">' + esc(t("knopf.abmelden")) + '</button></td></tr>').join("") + "</table></div>"; }
async function widerrufen(id){ try { const r = await api("ich/widerrufen", {id: id}); meld("s_m", r.meldung, 1); await sLaden(); } catch(e) { if (e.anmelden) location.reload(); else meld("s_m", e.message); } }
async function ueberall(){ if (!confirm(t("w_konto.ueberall_frage"))) return; try { await api("ich/abmelden_alle", {}); } catch(e) {} vergessen(); location.reload(); }
async function bLaden(){ verw = await api("benutzer");
  const pr = verw.passwortregeln; if (pr) { pwFeld("n_pw", "n_regeln", "n_live", pr);           // Mac-App 0.9.3
    document.getElementById("r_laenge").value = pr.laenge; document.getElementById("r_ziffer").checked = pr.ziffer;
    document.getElementById("r_sonder").checked = pr.sonderzeichen; document.getElementById("r_gk").checked = pr.gross_klein; document.getElementById("r_hart").checked = pr.hart; }
  // Mac-App 0.9.3: Rolle „Einfach“ mit Erklärtext; bei ihr wirken zusätzliche Einzelrechte nicht (Kästchen gesperrt)
  // 0.9.3: role "Simple" with an explanation; additional single rights do not apply to it (boxes disabled)
  const rn = (k, tx) => k === "einfach" ? t("einfach.rolle") : tx;
  const nr = document.getElementById("n_rolle"); nr.innerHTML = Object.entries(verw.rollen).map(([k, tx]) => '<option value="' + esc(k) + '"' + (k === "bediener" ? " selected" : "") + ">" + esc(rn(k, tx)) + "</option>").join("");
  nr.onchange = () => { document.getElementById("n_rolle_erkl").textContent = nr.value === "einfach" ? t("einfach.rolle_erklaerung") : ""; }; nr.onchange();
  // Mac-App 0.9.3: Rechte-Matrix – eine Spalte je Recht (feste Reihenfolge, Überschrift aus dem Katalog), eine Zeile je
  // Benutzer, darunter die Aktionen in einer Zeile (gleich breit, Löschen abgesetzt rechts). Von der Rolle abweichende
  // Rechte: gelb mit ＋/− und Klartext für Bildschirmleser. Rolle „Einfach“: nur entziehen (übrige Kästchen gesperrt,
  // wie der Dienst es durchsetzt).
  // 0.9.3: rights matrix – one column per right, one row per user, actions below in one line (same width, delete set
  // apart on the right). Rights differing from the role: yellow with ＋/− plus text for screen readers. Role "Simple":
  // removal only (other boxes disabled, as the service enforces).
  const rl = RECHTE_REIHE.filter(r => r in verw.rechte).concat(Object.keys(verw.rechte).filter(r => !RECHTE_REIHE.includes(r)));
  const q = x => esc(x).replace(/'/g, "\\'");
  let h = '<table class="matrix"><thead><tr><th>' + esc(t("web.name")) + "</th><th>" + esc(t("w_konto.rolle")) + "</th>"
    + rl.map(r => '<th class="recht" title="' + esc(rechtTitel(r)) + '">' + esc(rechtName(r)) + "</th>").join("")
    + '<th class="recht">' + esc(t("webg.spalte_aktiv")) + "</th></tr></thead>";
  for (const b of verw.benutzer) { const rr = verw.rollenrechte[b.rolle] || [], einf = b.rolle === "einfach", n = q(b.name);
    h += '<tbody class="ben"><tr><td class="name"><b>' + esc(b.name) + "</b>" + (b.aktiv ? "" : ' <span class="marke">' + esc(t("webg.gesperrt")) + "</span>") + "</td>"
      + '<td class="rolle"><select aria-label="' + esc(t("w_konto.rolle")) + '" onchange="aendern(\'' + n + '\',{rolle:this.value})">' + Object.entries(verw.rollen).map(([k, tx]) => '<option value="' + esc(k) + '"' + (k === b.rolle ? " selected" : "") + ">" + esc(rn(k, tx)) + "</option>").join("") + "</select></td>"
      + rl.map(r => { const hat = b.rechte.includes(r), soll = rr.includes(r), abw = hat !== soll, gesp = einf && !soll;
          const grund = abw ? t(hat ? "webg.abw_plus" : "webg.abw_minus") : "";
          const tt = rechtTitel(r) + (grund ? " – " + grund : "") + (gesp ? " – " + t("webg.nur_entziehen") : "");
          return '<td class="recht' + (abw ? " abw" : "") + '"><label title="' + esc(tt) + '"><input type="checkbox"' + (hat ? " checked" : "") + (gesp ? " disabled" : "")
            + ' onchange="recht(\'' + n + "','" + q(r) + '\',this.checked)"><span class="rn">' + esc(rechtName(r)) + "</span>"
            + '<span class="abwz" aria-hidden="true">' + (abw ? (hat ? "＋" : "−") : "") + "</span>" + (abw ? '<span class="sr"> (' + esc(grund) + ")</span>" : "") + "</label></td>"; }).join("")
      + '<td class="recht aktiv"><label class="schalterzeile"><input type="checkbox" class="schalter" role="switch" aria-label="' + esc(t("webg.aktiv_schalter", {benutzer: b.name})) + '"' + (b.aktiv ? " checked" : "") + ' onchange="aendern(\'' + n + '\',{aktiv:this.checked})"><span class="rn">' + esc(t("webg.spalte_aktiv")) + "</span></label></td></tr>"
      + '<tr class="aktionen"><td colspan="' + (rl.length + 3) + '"><div class="knoepfe" role="group" aria-label="' + esc(t("webg.aktionen", {benutzer: b.name})) + '">'
      + '<button onclick="neuesPw(\'' + n + '\')">' + esc(t("webg.passwort_knopf")) + "</button>"
      + '<button onclick="koppeln(\'benutzer/kopplung\',{name:\'' + n + '\'})">' + esc(t("w_konto.handy_koppeln")) + "</button>"
      + '<button onclick="abmelden(\'' + n + '\')">' + esc(t("knopf.abmelden")) + "</button>"
      + '<button class="gefahr rechts" onclick="loeschen(\'' + n + '\')">' + esc(t("knopf.loeschen")) + "</button></div></td></tr></tbody>"; }
  document.getElementById("b_liste").innerHTML = h + "</table>";
  document.getElementById("b_legende").innerHTML = '<span class="abwlegende">＋ / −</span> ' + esc(t("webg.legende"))
    + (verw.benutzer.some(b => b.rolle === "einfach") ? "<br>" + esc(t("einfach.rolle_erklaerung")) : ""); }
const RECHTE_REIHE = ["lesen", "steuern", "drucken", "akkus", "einstellungen", "aktualisieren", "benutzer"];
function rechtName(r){ const k = "webg." + "recht_" + r; return (k in TX) ? TX[k] : r.charAt(0).toUpperCase() + r.slice(1); }
function rechtTitel(r){ return ("recht." + r) in TX ? TX["recht." + r] : ((verw && verw.rechte[r]) || r); }
let kUhr = null;
async function koppeln(pfad, d){ try { const r = await api(pfad, d); const el = document.getElementById("kopplung"); el.hidden = false;
  document.getElementById("k_bild").innerHTML = r.svg; let rest = r.gueltig_s;
  const zeigen = () => { document.getElementById("k_text").textContent = (r.benutzer ? t("w_konto.fuer", {benutzer: r.benutzer}) + " " : "") + r.hinweis + " " + t("w_konto.noch", {zeit: Math.floor(rest / 60) + ":" + String(rest % 60).padStart(2, "0")}) + " " + t("w_konto.adressen", {adressen: r.adressen.join(", "), port: r.port}); };
  zeigen(); clearInterval(kUhr); kUhr = setInterval(() => { rest--; if (rest <= 0) { kZu(); meld("h_m", t("w_konto.code_abgelaufen")); } else zeigen(); }, 1000);
  el.scrollIntoView(); } catch(e) { meld(pfad.startsWith("ich") ? "h_m" : "b_m", e.message); } }
function kZu(){ clearInterval(kUhr); document.getElementById("kopplung").hidden = true; document.getElementById("k_bild").innerHTML = ""; sLaden().catch(() => {}); if (verw) bLaden().catch(() => {}); }
// Mac-App 0.9.3: Paßwortregeln speichern (gekoppelte Handys stehen jetzt auf /zugaenge) / save password rules
async function regelnSpeichern(k){ await gesperrt(k, async () => { const c = id => document.getElementById(id).checked;
  try { const r = await api("benutzer/passwortregeln", {laenge: Number(document.getElementById("r_laenge").value || 1), ziffer: c("r_ziffer"), sonderzeichen: c("r_sonder"), gross_klein: c("r_gk"), hart: c("r_hart")});
    meld("r_m", r.meldung + " " + r.passwortregeln.text, 1); await bLaden(); } catch(e) { meld("r_m", e.message); } }); }
async function aendern(name, d){ try { d.name = name; await api("benutzer/aendern", d); meld("b_m", t("w_konto.geaendert"), 1); } catch(e) { meld("b_m", e.message); } await bLaden(); }
async function recht(name, r, an){ const b = verw.benutzer.find(x => x.name === name); const e = Object.assign({}, b.einzel);
  const rolle = verw.rollenrechte[b.rolle].includes(r); if (an === rolle) delete e[r]; else e[r] = an; await aendern(name, {rechte: e}); }
async function anlegen(){ try { await pwSenden("benutzer/anlegen", {name: v("n_name"), passwort: document.getElementById("n_pw").value, rolle: v("n_rolle")}); meld("b_m", t("w_konto.angelegt"), 1); document.getElementById("n_pw").value = ""; document.getElementById("n_live").textContent = ""; } catch(e) { meld("b_m", e.message); return; } await bLaden(); }
async function neuesPw(name){ const pr = verw.passwortregeln || {}; const p = prompt(t("pw.neues_fuer", {benutzer: name}) + "\n" + (pr.text || "")); if (!p) return;
  try { await pwSenden("benutzer/aendern", {name: name, passwort: p}); meld("b_m", t("w_konto.geaendert"), 1); } catch(e) { meld("b_m", e.message); } await bLaden(); }
async function abmelden(name){ try { const r = await api("benutzer/abmelden", {name: name}); meld("b_m", r.meldung, 1); } catch(e) { meld("b_m", e.message); } }
async function loeschen(name){ if (!confirm(t("w_konto.loeschen_frage", {benutzer: name}))) return; try { await api("benutzer/loeschen", {name: name}); meld("b_m", t("w_konto.geloescht"), 1); } catch(e) { meld("b_m", e.message); } await bLaden(); }
async function alleAbmelden(){ if (!confirm(t("w_konto.alle_frage"))) return; try { await api("benutzer/abmelden", {name: ""}); } catch(e) {} vergessen(); location.reload(); }
spracheLaden().then(start).then(b10Start);      // Mac-App 0.9.3: Mitteilungen + HTTPS / notifications + HTTPS
""")


# --------------------------------------------------------------------------- Ladelotse / charging pilot (0.7.0)
# Mac-App 0.7.0: touchfreundliche Seite /lotse – Akku eingeben/scannen, zwei große Knöpfe, Vorschläge, Kanal mit
# Begründung, warten oder nächstbester, Ströme überstimmen, „Liegt drin – prüfen“, „Leg los“ nur mit Bestätigung,
# Meldungen; dazu Gastakkus (Liste, anlegen) und die Etikett-Warteschlange. Gestartet wird NIE von selbst.
# 0.7.0: touch-friendly page /lotse; nothing ever starts by itself.
LOTSE = seitenkopf("nav.ladelotse", r"""

.gross{font-size:24px;min-height:72px;padding:10px 26px;font-weight:600;flex:1}
.vorschlag{display:block;width:100%;text-align:left;margin:6px 0}
#akku{flex:1;min-width:180px}.meld{font-size:15px;border-bottom:1px solid var(--rand);padding:6px 0}
.warnbox{border:2px solid var(--fehler);background:#fdecea;color:#222;padding:8px;border-radius:8px}
#video{width:100%;max-width:420px;display:none;border-radius:6px}
""") + r"""<body data-titel="nav.ladelotse">
""" + kopf("lotse", "nav.ladelotse", "/hilfe#lotse", '<button onclick="vollbild()" title="" data-tt="web.vollbild">⛶</button>') + r"""
<main>
""" + ANMELDEKARTE + r"""
<div id="aus" class="karte" hidden><p class="fehler" data-t="w_lotse.aus"></p></div>
<div class="karte" id="k_akku"><div class="zeile"><input id="akku" placeholder="" data-tp="w_lotse.akku_eingabe" autocomplete="off" onkeydown="if(event.key==='Enter')akkuLaden()">
<button class="primaer" onclick="akkuLaden()" data-t="knopf.uebernehmen"></button><button id="kamera" hidden onclick="kameraStart()" data-t="web.kamera"></button></div>
<video id="video" playsinline muted></video><p id="akkutext"></p>
<div class="zeile" id="schnell" hidden><button class="gross primaer" onclick="zweck('voll')" data-t="w_lotse.voll"></button><button class="gross" onclick="zweck('leer_voll')" data-t="w_lotse.leer_voll"></button></div>
<div id="vorschlaege"></div>
<p id="hand_link" hidden><a id="hand_link_a" href="/akkus"><button class="vorschlag" data-t="w_hand094.lotse_link"></button></a></p></div>
<div class="karte" id="k_kanal" hidden><h2 id="zweckname"></h2><p id="kanaltext"></p>
<div class="zeile" id="belegtknoepfe" hidden><button id="k_warten" onclick="warten(this)" data-t="w_lotse.warten_frei"></button><button onclick="naechster()" data-t="w_lotse.naechstbester"></button></div>
<div class="zeile" id="verbknoepfe" hidden><button id="k_wartenv" onclick="wartenVerbunden(this)" data-t="w_lotse.warten_verbunden"></button><button id="naechst2" onclick="naechster()" data-t="w_lotse.naechstbester_verbunden"></button></div>
<label for="andere" data-t="w_lotse.anderer_kanal"></label><select id="andere" onchange="andererKanal()" style="width:100%"></select>
<div class="zeile"><label><span data-t="w_lotse.laden_a"></span> <input id="ilad" type="number" step="0.01" min="0" style="width:120px" oninput="geaendert()"></label>
<label><span data-t="w_lotse.entladen_a"></span> <input id="ientl" type="number" step="0.01" min="0" style="width:120px" oninput="geaendert()"></label></div>
<p><button id="liegt" class="primaer" onclick="pruefen()" data-t="w_lotse.liegt_drin"></button></p><p id="prueftext"></p>
<p><button id="los" class="gross gefahr" disabled onclick="legLos()" data-t="w_lotse.leg_los"></button></p></div>
<div class="karte"><h2 data-t="w_lotse.plaene"></h2><div id="plaene" class="klein"></div></div>
<div class="karte"><h2 data-t="w_lotse.letzte_meldungen"></h2><div id="meldungen" class="klein"></div></div>
<div class="karte" id="k_gast"><h2 data-t="w_lotse.gastakkus"></h2><div id="gaeste" class="klein"></div>
<details><summary style="min-height:44px;line-height:44px" data-t="w_lotse.gast_anlegen"></summary>
<label for="g_vorlage" data-t="w_lotse.akkutyp_vorlage"></label><select id="g_vorlage" style="width:100%"></select>
<p class="klein" data-t="w_lotse.ohne_vorlage"></p><div class="zeile"><select id="g_typ"></select>
<label><span data-t="detail.zellen"></span> <input id="g_zellen" type="number" min="1" max="40" value="1" style="width:90px"></label>
<label>Ah <input id="g_cnenn" type="number" min="0.01" step="0.01" value="2" style="width:110px"></label></div>
<label for="g_besitzer" data-t="w_lotse.besitzer_optional"></label><input id="g_besitzer" style="width:100%">
<p><button class="primaer" onclick="gastAnlegen()" data-t="w_konto.anlegen"></button></p><p id="g_m"></p></details></div>
<div class="karte" id="k_ws" hidden><h2 data-t="w_lotse.warteschlange"></h2><p id="ws_text"></p>
<div id="ws_hinweise_k" hidden><p id="ws_hinweise" class="klein warnbox" style="white-space:pre-line"></p><button onclick="wsHinweiseLeeren()" data-t="e094.hinweise_gelesen"></button></div>
<div class="zeile"><select id="ws_drucker" onchange="etDruckerMerken(this)"></select><button class="primaer" onclick="wsDrucken()" data-t="w_lotse.jetzt_drucken"></button><button onclick="wsLeeren()" data-t="w_lotse.leeren"></button></div></div>
</main>
""" + _skript(r"""
const SEITENNAME = "nav.ladelotse";
""", ANMELDEKARTE_JS, r"""
let A = null, Z = null, E = null, W = null, X = null, U = null, ZWECKE = {};
async function start(){ if (!schluessel()) { zeige("anmeldung", true); return; }
  try { const e = await api("lotse/einstellungen"); ZWECKE = e.zwecke || {}; document.querySelector("header.kopf h1 span").textContent = e.name; zeige("aus", !e.an); zeige("k_akku", e.an); }
  catch(x) { if (x.anmelden) { vergessen(); zeige("anmeldung", true); } return; }
  const n = new URLSearchParams(location.search).get("akku"); if (n) { document.getElementById("akku").value = n; akkuLaden(); }
  meldungen(); gaeste(); warteschlange(); plaene(); }
async function akkuLaden(){ const tx = document.getElementById("akku").value.trim(); if (!tx) return;
  zeige("k_kanal", false); zeige("schnell", false); document.getElementById("vorschlaege").innerHTML = "";
  try { const s = await api("scan?text=" + encodeURIComponent(tx)); if (s.art !== "akku") { document.getElementById("akkutext").textContent = s.meldung || t("w_lotse.nicht_erfasst"); A = null; return; }
    A = s.nummer; const v = await api("lotse/vorschlag?akku=" + encodeURIComponent(A) + "&zweck=voll");
    document.getElementById("akkutext").innerHTML = '<a href="/akku?nr=' + encodeURIComponent(A) + '"><b>' + esc(t("detail.titel", {nummer: A})) + "</b></a>" + (A.startsWith("G-") ? " (" + esc(t("liste.gast")) + ")" : "") + (s.akku ? " – " + esc(s.akku.bezeichnung || s.akku.vorlage || "") : "");
    zeige("schnell", true);
    document.getElementById("vorschlaege").innerHTML = (v.vorschlaege || []).map(x => '<button class="vorschlag" onclick="zweck(\'' + x.zweck + '\')">' + esc(x.name) + ' – ' + esc(x.grund) + '</button>').join("");
    handLink();
  } catch(x) { document.getElementById("akkutext").textContent = x.message; A = null; } }
// Mac-App 0.9.4: eigene Geräte ohne Steuerung → Verweis auf „Am Gerät einstellen …“ auf der Akku-Seite
// 0.9.4: own devices without control → link to "set on the device …" on the battery page
async function handLink(){ zeige("hand_link", false); if (!A) return;
  try { const e = await api("hand/eigene"); if (!(e.handgeraete || []).length) return;
    document.getElementById("hand_link_a").href = "/akku?nr=" + encodeURIComponent(A) + "#hand_lotse"; zeige("hand_link", true); } catch(x) {} }
async function zweck(zw){ if (!A) return;
  try { const v = await api("lotse/vorschlag?akku=" + encodeURIComponent(A) + "&zweck=" + zw);
    if (v.bestaetigen && !confirm(v.hinweis)) return;
    Z = zw; E = v; W = v.vorschlag; besserWeg = false; vorschlagSig = null; kanalZeigen();
  } catch(x) { alert(x.message); } }
function kanalZeigen(){ zeige("k_kanal", true); document.getElementById("zweckname").textContent = ZWECKE[Z] || Z;
  const h = [], nv = E.nicht_verbunden_besser;
  if (nv) h.push('<span class="warnbox" style="display:block">' + th("w_lotse.nv_besser", {titel: "<b>" + esc(nv.titel) + "</b>", programm: esc(nv.programm_anzeige || nv.programm_name), dauer: esc(dauer(nv.dauer_s))}) + "<br><b>" + esc(E.aufforderung || nv.aufforderung) + "</b></span>");
  if (E.belegt_besser) h.push(th(E.belegt_besser.restzeit_s ? "w_lotse.belegt_besser_rest" : "w_lotse.belegt_besser", {titel: "<b>" + esc(E.belegt_besser.titel) + "</b>", dauer: esc(dauer(E.belegt_besser.restzeit_s))}));
  if (!W && nv) h.push(esc(t("w_lotse.kein_verbundener")));
  else if (!W) h.push((E.alle && E.alle.length) ? esc(t("w_lotse.kein_frei")) : esc(t("w_lotse.kein_passt", {gruende: (E.ungeeignet || []).slice(0, 6).map(u => u.titel + ": " + u.grund).join("; ")})));
  else { h.push(th("w_lotse.mit", {titel: "<b>" + esc(W.titel) + "</b>", programm: esc(W.programm_anzeige || W.programm_name), dauer: esc(dauer(W.dauer_s))}));
    if (W.gruende_schlechter && W.gruende_schlechter.length) h.push(esc(t("w_lotse.schlechter", {gruende: W.gruende_schlechter.join(", ")})));
    if (W.hinweise && W.hinweise.length) h.push(esc(t("w_lotse.hinweis", {text: W.hinweise.join("; ")})));
    // Mac-App 0.9.3: Flachkopf-Hinweis schon beim Einlegen / flat-top hint already when inserting
    if (E.flachkopf_hinweis) h.push('<span class="hinweis" style="display:block" id="fk_einlegen">' + esc(E.flachkopf_hinweis) + "</span>");
    document.getElementById("ilad").value = W.ilad; document.getElementById("ientl").value = W.ientl;
    document.getElementById("liegt").textContent = t("w_lotse.liegt_in", {titel: W.titel}); }
  document.getElementById("kanaltext").innerHTML = h.join("<br>");
  zeige("belegtknoepfe", !!E.belegt_besser); zeige("liegt", !!W); zeige("verbknoepfe", !!nv); zeige("naechst2", !!(nv && W));
  document.getElementById("andere").innerHTML = '<option value="">' + esc(t("w_lotse.waehlen")) + '</option>' + (E.alle || []).map((x, i) => '<option value="' + i + '">' + esc(x.titel) + ' – ' + esc(x.programm_anzeige || x.programm_name) + (x.belegt ? ' (' + esc(t("w_lotse.belegt")) + ')' : '') + '</option>').join("");
  X = null; stromGeaendert = false; document.getElementById("los").disabled = true; document.getElementById("prueftext").textContent = ""; }
function geaendert(){ stromGeaendert = true; X = null; document.getElementById("los").disabled = true; document.getElementById("prueftext").textContent = t("w_lotse.stroeme_geaendert"); }
function naechster(){ besserWeg = true; E = Object.assign({}, E, {belegt_besser: null, nicht_verbunden_besser: null}); kanalZeigen(); }
// Mac-App 0.8.7: Doppeltipp-Schutz (gesperrt()) – Knopf bis zur Antwort gesperrt; 409 (Plan gibt es schon) als Hinweis
// 0.8.7: double-tap guard – button disabled until the answer; 409 (plan exists) shown as a note
async function wartenVerbunden(knopf){ const b = E.nicht_verbunden_besser; await gesperrt(knopf, async () => { try { await api("lotse/warten", {akku: A, zweck: Z, geraet: b.gid, kanal: b.kanal, verbindung: true}); alert(t("w_lotse.meldung_verbunden", {titel: b.geraet_name || b.titel})); } catch(x) { alert(x.message); } meldungen(); plaene(); }); }
function andererKanal(){ const i = document.getElementById("andere").value; if (i === "") return; const x = E.alle[Number(i)];
  if (x.belegt) { alert(t("w_lotse.ist_belegt", {titel: x.titel})); return; } W = x; besserWeg = true; E = Object.assign({}, E, {belegt_besser: null, nicht_verbunden_besser: null}); kanalZeigen(); }
async function warten(knopf){ const b = E.belegt_besser; await gesperrt(knopf, async () => { try { await api("lotse/warten", {akku: A, zweck: Z, geraet: b.gid, kanal: b.kanal}); alert(t("w_lotse.meldung_frei", {titel: b.titel})); } catch(x) { alert(x.message); } meldungen(); plaene(); }); }
async function pruefen(){ if (!W) return; const p = document.getElementById("prueftext");
  try { const r = await api("lotse/pruefen", {akku: A, zweck: Z, geraet: W.gid, kanal: W.kanal, ilad: document.getElementById("ilad").value, ientl: document.getElementById("ientl").value});
    X = r.ok ? r.kanal : null; U = r.spannung;
    p.innerHTML = (r.kanal ? "" : '<span class="fehler">' + esc(t("w_lotse.nicht_moeglich", {text: r.fehler})) + '</span> ') + (r.spannung_text ? (r.spannung_stufe === "ok" ? "✔ " : r.spannung_stufe === "warnung" ? "⚠ " : "✖ ") + esc(r.spannung_text) : "");
    document.getElementById("los").disabled = !r.ok;
  } catch(x) { p.textContent = x.message; } }
let startLaeuft = false;
async function legLos(){ if (!X || startLaeuft) return;
  if (!confirm(t("w_lotse.jetzt_starten", {akku: A, zweck: ZWECKE[Z] || Z, titel: X.titel, programm: X.programm_anzeige || X.programm_name, ilad: z(X.ilad, 3), ientl: z(X.ientl, 3)}))) return;
  document.getElementById("los").disabled = true; startLaeuft = true;
  const auftrag = {akku: A, zweck: Z, geraet: X.gid, kanal: X.kanal, ilad: X.ilad, ientl: X.ientl, bestaetigt: true};
  try { let r;
    // Mac-App 0.9.3.1: Plan-Konflikt (409, code "plan_konflikt") → Rückfrage wie im Programm, dann bestätigt erneut
    // 0.9.3.1: plan conflict (409, code "plan_konflikt") → question as in the program, then again confirmed
    try { r = await api("lotse/start", auftrag); }
    catch(x) { if (!(x.daten && x.daten.code === "plan_konflikt" && confirm(x.daten.rueckfrage || x.message))) throw x;
      r = await api("lotse/start", Object.assign({}, auftrag, {plan_konflikt_bestaetigt: true})); }
    document.getElementById("prueftext").textContent = r.meldung; } catch(x) { document.getElementById("prueftext").textContent = x.message; }
  finally { startLaeuft = false; }
  X = null; meldungen(); plaene(); }
async function meldungen(){ try { const m = (await api("lotse/meldungen?n=12")).meldungen || [];
  document.getElementById("meldungen").innerHTML = m.reverse().map(x => '<div class="meld">' + esc((x.zeit || "").slice(11, 16)) + " " + esc(x.text) + '</div>').join("") || esc(t("w_konto.keine")); } catch(x) {} }
async function gaeste(){ try { const g = await api("gast/liste");
  document.getElementById("gaeste").innerHTML = (g.gaeste || []).map(x => '<div class="meld"><button onclick="document.getElementById(\'akku\').value=\'' + esc(x.nummer) + '\';akkuLaden();scrollTo(0,0)">' + esc(x.nummer) + '</button> ' + esc(x.besitzer) + ' · ' + esc(x.vname) + ' · ' + esc(t("w_lotse.zuletzt_am", {datum: x.zuletzt || x.gast_seit})) + '</div>').join("") || esc(t("w_lotse.keine_gaeste"));
  if ((g.nachfrage || []).length) document.getElementById("gaeste").innerHTML += '<p class="warnbox">' + esc(t("w_lotse.lange_nicht", {nummern: g.nachfrage.map(x => x.nummer).join(", ")})) + '</p>';
  const ty = await api("gast/typen"); document.getElementById("g_vorlage").innerHTML = '<option value="">' + esc(t("w_lotse.keine_vorlage")) + '</option>' + (ty.vorlagen || []).map(v => '<option value="' + v.id + '">' + esc(v.name) + '</option>').join("");
  document.getElementById("g_typ").innerHTML = Object.entries(ty.akkutypen || {}).map(([k, v]) => '<option value="' + k + '">' + esc(v) + '</option>').join("");
  } catch(x) { zeige("k_gast", false); } }
async function gastAnlegen(){ const v = document.getElementById("g_vorlage").value, m = document.getElementById("g_m");
  const d = {besitzer: document.getElementById("g_besitzer").value};
  if (v) d.vorlage_id = Number(v); else { d.akkutyp = Number(document.getElementById("g_typ").value); d.zellen = Number(document.getElementById("g_zellen").value); d.cnenn = document.getElementById("g_cnenn").value; }
  try { const r = await api("gast/anlegen", d); m.innerHTML = '<span class="gut">' + esc(t("w_lotse.angelegt_nr", {nummer: r.nummer})) + '</span>'; gaeste(); } catch(x) { m.innerHTML = '<span class="fehler">' + esc(x.message) + '</span>'; } }
async function warteschlange(){ try { const w = await api("etikett/warteschlange"); zeige("k_ws", w.anzahl > 0 || (w.hinweise || []).length > 0);
  document.getElementById("ws_text").textContent = t("w_lotse.gesammelt", {anzahl: w.anzahl, nummern: w.eintraege.map(e => e.nummer).join(", ")});
  document.getElementById("ws_drucker").innerHTML = etDruckerOptionen(await api("drucker"));   // 0.9.4: auch „automatisch“
  const hw = w.hinweise || []; zeige("ws_hinweise_k", hw.length > 0);   // Mac-App 0.9.4: Hinweise ohne Bediener / notes
  document.getElementById("ws_hinweise").textContent = hw.map(h => (h.zeit || "").slice(0, 16).replace("T", " ") + " " + h.text).join("\n");
  } catch(x) { zeige("k_ws", false); } }
async function wsDrucken(){ const s = document.getElementById("ws_drucker").value; if (!s) return;
  try { const r = await api("etikett/warteschlange/drucken", {drucker: s}); alert(r.meldung); } catch(x) { alert(x.message); } warteschlange(); }
async function wsHinweiseLeeren(){ try { await api("etikett/warteschlange/hinweise_leeren", {}); } catch(x) { alert(x.message); } warteschlange(); }
async function wsLeeren(){ if (!confirm(t("w_lotse.verwerfen_frage"))) return; try { await api("etikett/warteschlange/leeren", {}); } catch(x) { alert(x.message); } warteschlange(); }
let strom = null;
if (("BarcodeDetector" in window) && navigator.mediaDevices && navigator.mediaDevices.getUserMedia) zeige("kamera", true);
async function kameraStart(){ const v = document.getElementById("video");
  if (strom) { strom.getTracks().forEach(x => x.stop()); strom = null; v.style.display = "none"; return; }
  try { strom = await navigator.mediaDevices.getUserMedia({video: {facingMode: "environment"}}); } catch(x) { alert(t("web.kamera_fehlt", {text: x.message})); return; }
  v.srcObject = strom; v.style.display = "block"; await v.play(); const d = new BarcodeDetector();
  const runde = async () => { if (!strom) return; try { const c = await d.detect(v); if (c.length) { document.getElementById("akku").value = c[0].rawValue; kameraStart(); akkuLaden(); return; } } catch(x) {} setTimeout(runde, 250); };
  runde(); }
// Mac-App 0.8.7: Zustand als Satz vom Dienst (status_text, z. B. „wartet, bis ALC 7000 Expert · Kanal 1 frei ist“)
// 0.8.7: state as a sentence from the service (status_text)
// Mac-App 0.9.2: Schritt am Ladegerät (am_geraet) fett mit Symbol, Text aus dem Katalog (Schlüssel + Werte vom Dienst)
// Mac app 0.9.2: step at the charger (am_geraet) bold with a symbol, text from the catalogue (key + values from service)
function amGeraet(p){ if (!p.am_geraet) return "";
  const s = (p.am_geraet_schluessel && Object.prototype.hasOwnProperty.call(TX, p.am_geraet_schluessel)) ? t(p.am_geraet_schluessel, p.am_geraet_werte || {}) : (p.am_geraet_text || "");
  return '<br><b class="amgeraet" style="color:var(--warnung)" title="' + esc(t("lotse_geraet.hinweis")) + '">\u270b ' + esc(s) + '</b>'; }
async function plaene(){ try { const l = (await api("lotse/plaene")).plaene || [];
  document.getElementById("plaene").innerHTML = l.map((p, i) => '<div class="meld"><b>' + esc(t("detail.titel", {nummer: p.nummer})) + '</b> · ' + esc(p.zweck_name || ZWECKE[p.zweck] || p.zweck) + '<br>' + esc(p.status_text || p.zustand) + amGeraet(p) + ' <button onclick="abbrechen(this, \'' + esc(p.nummer) + '\', \'' + esc(p.zustand) + '\')">' + esc(t("knopf.abbrechen")) + ' …</button></div>').join("") || esc(t("w_konto.keine")); } catch(x) {} }
async function abbrechen(knopf, nr, zustand){ if (knopf.disabled) return;
  let stoppen = false;
  if (zustand === "laeuft") { if (!confirm(t("w_lotse.abbrechen_stoppen", {akku: nr}))) { if (!confirm(t("w_lotse.nur_plan"))) return; } else stoppen = true; }
  else if (!confirm(t("w_lotse.plan_beenden", {akku: nr}))) return;
  knopf.disabled = true;
  try { const r = await api("lotse/abbrechen", {akku: nr, stoppen: stoppen}); alert(r.meldung); } catch(x) { alert(x.message); }
  plaene(); meldungen(); }
// DE: Mac-App 0.9.3.1: im 5-s-Takt auch den Vorschlag erneuern – aber nur, wenn sich die Kanalzustände (status, billig)
//     geändert haben, keine Eingabe läuft (Ströme nicht überstimmt, kein Feld im Fokus), keine Prüfung bestanden und
//     kein Start im Gang ist. Auswahl bleibt (Gerät + Kanal); wird sie belegt, neuer Vorschlag mit Hinweis.
// EN: 0.9.3.1: every 5 s also renew the suggestion – but only if the channel states (status, cheap) changed, no input
//     is in progress (currents not overridden, no field focused), no check passed and no start running. The choice
//     stays (device + channel); if it becomes busy, a new suggestion with a note.
let stromGeaendert = false, besserWeg = false, vorschlagSig = null, vorschlagLaeuft = false;
async function vorschlagNeu(){ if (!A || !Z || !E || X || startLaeuft || stromGeaendert || vorschlagLaeuft) return;
  const fokus = document.activeElement; if (fokus && ["ilad", "ientl", "andere", "akku"].includes(fokus.id)) return;
  vorschlagLaeuft = true;
  try { const s = await api("status");
    const sig = (s.geraete || []).map(g => g.id + (g.verbunden === false ? "-" : "+") + (g.kanaele || []).map(k => k.nr + "/" + k.statuscode).join(",")).join(";");
    if (vorschlagSig === null || sig === vorschlagSig) { vorschlagSig = sig; return; }
    const a = A, zw = Z;
    let v = await api("lotse/vorschlag?akku=" + encodeURIComponent(a) + "&zweck=" + zw);
    if (a !== A || zw !== Z || X || startLaeuft || stromGeaendert) return;
    vorschlagSig = sig;
    if (besserWeg) v = Object.assign({}, v, {belegt_besser: null, nicht_verbunden_besser: null});
    let w = W ? (v.alle || []).find(x => x.gid === W.gid && x.kanal === W.kanal) : null, hinweis = "";
    if (W && (!w || w.belegt)) { hinweis = t("w_lotse.wahl_belegt", {titel: W.titel}); w = v.vorschlag; }
    else if (!W) w = v.vorschlag;
    E = v; W = w; kanalZeigen();
    if (hinweis) document.getElementById("kanaltext").innerHTML = '<span class="warnbox" style="display:block">' + esc(hinweis) + "</span>" + document.getElementById("kanaltext").innerHTML;
  } catch(x) {} finally { vorschlagLaeuft = false; } }
spracheLaden().then(() => { start(); setInterval(() => { if (schluessel()) { meldungen(); plaene(); vorschlagNeu(); } }, 5000); });
""")


# Mac-App 0.8.0: Auswertung im Browser – Läufe eines Akkus übereinander (SVG), Statistik mit Grenzwerten, CSV je Lauf,
# Kapazitätstrend mit Prognose, Temperaturfühler. Nur lesen.
# 0.8.0: analysis in the browser – overlay runs (SVG), statistics with limits, CSV per run, capacity trend, sensors.
# Mac-App 0.8.9: berechnete Kurven (Leistung, Energie, Ri) und CSV mit berechneten Spalten.
# 0.8.9: computed curves (power, energy, Ri) and CSV with computed columns.
AUSWERTUNG = seitenkopf("nav.auswertung", r"""
svg{width:100%;height:auto;background:var(--karte);border:1px solid var(--rand);border-radius:6px}
svg text{fill:var(--text)}.lauf{display:block;margin:3px 0}.stat td{padding:2px 8px}
""") + r"""<body data-titel="nav.auswertung">
""" + kopf("auswertung", "nav.auswertung", "/hilfe#auswertung") + r"""
<main>
""" + ANMELDEKARTE + r"""
<div class="karte" id="k_wahl"><div class="zeile"><input id="akku" placeholder="" data-tp="w_ausw.akkunummer" onkeydown="if(event.key==='Enter')laeufe()">
<label><input id="gleiche" type="checkbox"> <span data-t="w_ausw.gleiche"></span></label><button class="primaer" onclick="laeufe()" data-t="w_ausw.laeufe_zeigen"></button></div>
<div class="zeile"><select id="x"><option value="zeit" data-t="w_ausw.x_zeit"></option><option value="ladung" data-t="w_ausw.x_ladung"></option></select>
<select id="y"><option value="u" data-t="w_ausw.y_u"></option><option value="i" data-t="w_ausw.y_i"></option><option value="c" data-t="w_ausw.y_c"></option><option value="t" data-t="w_ausw.y_t"></option><option value="p" data-t="w_ausw.y_p"></option><option value="e" data-t="w_ausw.y_e"></option><option value="ri" data-t="w_ausw.y_ri"></option></select>
<label><input id="jz" type="checkbox"> <span data-t="w_ausw.je_zelle"></span></label><button onclick="zeichnen()" data-t="w_ausw.zeichnen"></button></div>
<div id="liste"></div><p id="w_m" class="fehler"></p></div>
<div class="karte"><h2 data-t="w_ausw.diagramm"></h2><div id="bild"></div><div id="stat"></div></div>
<div class="karte"><h2 data-t="w_ausw.trend_titel"></h2><div id="trend"></div></div>
<div class="karte" id="k_fu" hidden><h2 data-t="w_ausw.fuehler"></h2><div id="fuehler"></div></div>
</main>
""" + _skript(r"""
const SEITENNAME = "nav.auswertung";
""", ANMELDEKARTE_JS, r"""
const FARBEN = ["#1f5fbf", "#d2691e", "#2e8b3d", "#8b1fbf", "#c0392b", "#008b8b", "#b8860b", "#555555"];
async function start(){ if (!schluessel()) { zeige("anmeldung", true); return; }
  try { const f = await api("fuehler"); if (f.fuehler.length) { zeige("k_fu", true);
    document.getElementById("fuehler").innerHTML = "<table>" + f.fuehler.map(x => "<tr><td>" + esc(x.id) + "</td><td>" + (x.fehlt ? "<b class='fehler'>" + esc(t("w_ausw.fuehler_fehlt_seit", {zeit: zeit(x.zeit)})) + "</b>" : "<b>" + esc(z(x.temperatur_c, 1)) + " °C</b>") + "</td><td>" + esc(x.kanal || "") + "</td><td class='klein'>" + esc(zeit(x.zeit)) + "</td></tr>").join("") + "</table>"; } }
  catch(e) { if (e.anmelden) { vergessen(); zeige("anmeldung", true); } }
  const a = new URLSearchParams(location.search).get("akku"); if (a) { document.getElementById("akku").value = a; laeufe(); } }
async function laeufe(){ const a = document.getElementById("akku").value.trim(); if (!a) return;
  try { const d = await api("auswertung/laeufe?akku=" + encodeURIComponent(a) + (document.getElementById("gleiche").checked ? "&gleiche=1" : ""));
    document.getElementById("liste").innerHTML = d.laeufe.length ? d.laeufe.slice().reverse().map((l, n) => '<label class="lauf"><input type="checkbox" data-v="' + l.vorgang + '"' + (n === 0 ? " checked" : "") + "> " + esc(zeit(l.ende)) + " · " + esc(l.programm) + (l.akku !== d.akku ? " · " + esc(t("detail.titel", {nummer: l.akku})) : "") + ' · <a href="/api/v1/auswertung/csv?vorgang=' + l.vorgang + "&token=" + encodeURIComponent(schluessel()) + '" download>CSV</a> · <a href="/api/v1/auswertung/csv?berechnet=1&vorgang=' + l.vorgang + "&token=" + encodeURIComponent(schluessel()) + '" download>' + esc(t("w_ausw.csv_berechnet")) + '</a></label>').join("") : esc(t("w_ausw.keine_laeufe"));
    document.getElementById("w_m").textContent = ""; zeichnen(); trend(d.akku); }
  catch(e) { document.getElementById("w_m").textContent = e.message; } }
async function zeichnen(){ const ids = [...document.querySelectorAll("#liste input:checked")].map(c => c.dataset.v);
  const x = document.getElementById("x").value, y = document.getElementById("y").value, jz = document.getElementById("jz").checked ? "&je_zelle=1" : "";
  const reihen = []; let stat = "";
  for (const id of ids) { const d = await api("auswertung/lauf?vorgang=" + id + "&x=" + x + "&y=" + y + jz); reihen.push(d);
    const s = d.statistik; if (s) stat += "<tr><td>" + esc(d.programm) + "</td><td>" + z(s.dauer_s / 3600, 2) + " h</td><td>" + z(s.u_min, 3) + "–" + z(s.u_max, 3) + " V</td><td>" + z(s.i_max, 3) + " A</td><td>" + z(s.lade_mah, 0) + " / " + z(s.entl_mah, 0) + " mAh</td><td>" + z(s.e_wh, 2) + " Wh</td><td>" + (s.t_max == null ? "–" : z(s.t_max, 1) + " °C") + "</td></tr>"; }
  document.getElementById("bild").innerHTML = svg(reihen.map(r => r.reihe));
  document.getElementById("stat").innerHTML = stat ? "<table class='stat'><tr><th>" + esc(t("w_ausw.lauf")) + "</th><th>" + esc(t("w_ausw.dauer")) + "</th><th>" + esc(t("detail.spannung")) + "</th><th>" + esc(t("w_ausw.strom_max")) + "</th><th>" + esc(t("w_ausw.geladen_entladen")) + "</th><th>" + esc(t("w_ausw.energie")) + "</th><th>" + esc(t("w_ausw.temp_max")) + "</th></tr>" + stat + "</table>" : ""; }
function svg(reihen, punkte){ const B = 900, H = 340, R = 46; let xs = [], ys = [];
  reihen.forEach(r => r.forEach(p => { xs.push(p[0]); ys.push(p[1]); }));
  if (!xs.length) return "<p class='klein'>" + esc(t("w_ausw.keine_werte")) + "</p>";
  const x0 = Math.min(...xs), x1 = Math.max(...xs, x0 + 1), y0 = Math.min(...ys), y1 = Math.max(...ys, y0 + 0.01);
  const fx = v => R + (v - x0) / (x1 - x0) * (B - R - 10), fy = v => H - 24 - (v - y0) / (y1 - y0) * (H - 40);
  let s = '<svg viewBox="0 0 ' + B + " " + H + '">';
  for (let k = 0; k <= 4; k++) { const v = y0 + (y1 - y0) * k / 4; s += '<line x1="' + R + '" x2="' + (B - 10) + '" y1="' + fy(v) + '" y2="' + fy(v) + '" style="stroke:var(--rand)"/><text x="2" y="' + (fy(v) + 4) + '" font-size="11">' + z(v, 2) + "</text>"; }
  for (let k = 0; k <= 5; k++) { const v = x0 + (x1 - x0) * k / 5; s += '<text x="' + fx(v) + '" y="' + (H - 6) + '" font-size="11" text-anchor="middle">' + v.toFixed(0) + "</text>"; }
  reihen.forEach((r, n) => { s += '<polyline fill="none" stroke-width="2" stroke="' + FARBEN[n % FARBEN.length] + '" points="' + r.map(p => fx(p[0]).toFixed(1) + "," + fy(p[1]).toFixed(1)).join(" ") + '"/>'; });
  return s + "</svg>"; }
async function trend(akku){ try { const d = await api("auswertung/trend?akku=" + encodeURIComponent(akku));
  if (!d.kapazitaeten.length) { document.getElementById("trend").innerHTML = "<p class='klein'>" + esc(t("w_ausw.keine_messungen")) + "</p>"; return; }
  const t0 = new Date(d.kapazitaeten[0].zeit).getTime();
  let txt = t("w_ausw.messungen", {anzahl: d.kapazitaeten.length});
  if (d.trend) { txt = t("w_ausw.trend", {steigung: z(d.trend.steigung_ah_jahr, 3), anzahl: d.trend.punkte_genutzt}) + (d.trend.ausreisser.length ? " " + t("w_ausw.ausreisser", {anzahl: d.trend.ausreisser.length}) : "")
    + (d.trend.prognose ? " " + t("w_ausw.prognose", {schwelle: z(d.trend.schwelle_ah, 2), monat: d.trend.prognose.slice(0, 7)}) : ""); }
  document.getElementById("trend").innerHTML = svg([d.kapazitaeten.map(k => [(new Date(k.zeit).getTime() - t0) / 864e5, k.ah])]) + "<p>" + esc(txt) + " <span class='klein'>" + esc(t("w_ausw.trend_hinweis")) + "</span></p>"; }
  catch(e) { document.getElementById("trend").textContent = e.message; } }
spracheLaden().then(start);
""")


# Mac-App 0.8.8: Akkutyp und Akku anlegen – touchfreundlich, danach „Etikett drucken?“ (auch Sammeln bei 11353)
# 0.8.8: create battery type and battery – touch-friendly, then "print label?" (also collecting on 11353)
AKKU_NEU = seitenkopf("nav.akku_anlegen", r"""
main{max-width:760px;margin:0 auto}main input,main select{width:100%}.gross{font-size:21px;min-height:64px;flex:1}
.halb{flex:1;min-width:140px}main input[type=checkbox]{width:28px}
""") + r"""<body data-titel="nav.akku_anlegen">
""" + kopf("akkus", "nav.akku_anlegen", "/hilfe#akkuneu") + r"""
<main>
""" + ANMELDEKARTE + r"""
<div id="kein_recht" class="karte" hidden><p class="fehler" id="kr_text"></p></div>
<div class="karte" id="k_typ" hidden><h2 data-t="w_neu.s1"></h2>
<label for="typ" data-t="w_neu.typ_waehlen"></label><select id="typ"></select>
<details id="neu_typ"><summary style="min-height:44px;line-height:44px" data-t="w_neu.typ_neu"></summary>
<fieldset id="sv_feld"><legend data-t="schnellvorlage.titel"></legend>
<div class="zeile"><div class="halb"><label for="sv_suche" data-t="schnellvorlage.suchen"></label><input id="sv_suche" oninput="svListe()" autocomplete="off"></div>
<div class="halb"><label for="sv_gruppe" data-t="schnellvorlage.alle_gruppen"></label><select id="sv_gruppe" onchange="svListe()"></select></div></div>
<label for="sv_wahl" data-t="schnellvorlage.waehlen"></label><select id="sv_wahl" onchange="svWahl()"></select>
<p class="klein" id="sv_info" data-t="schnellvorlage.hinweis_allgemein"></p></fieldset>
<label for="t_name" data-t="web.name"></label><input id="t_name" placeholder="" data-tp="w_neu.bsp_name">
<label for="t_akkutyp" data-t="detail.chemie"></label><select id="t_akkutyp"></select>
<div class="zeile"><div class="halb"><label for="t_zellen" data-t="detail.zellen"></label><input id="t_zellen" type="number" min="1" max="40" value="1" inputmode="numeric"></div>
<div class="halb"><label for="t_cnenn" data-t="w_neu.kapazitaet_ah"></label><input id="t_cnenn" type="number" min="0.01" step="0.01" value="2" inputmode="decimal"></div></div>
<div class="zeile"><div class="halb"><label for="t_hersteller" data-t="detail.hersteller"></label><input id="t_hersteller"></div>
<div class="halb"><label for="t_typbez" data-t="w_neu.typbez"></label><input id="t_typbez"></div></div>
<label for="t_bauform" data-t="detail.bauform"></label><input id="t_bauform" list="bauformen"><datalist id="bauformen"></datalist>
<p><label><input type="checkbox" id="t_flachkopf"> <span data-t="flachkopf.merkmal"></span></label><br><span class="klein" data-t="flachkopf.typ_tip"></span></p>
<label for="t_profil" data-t="w_neu.ladeprofil"></label><select id="t_profil"></select>
<div class="zeile"><div class="halb"><label for="t_ilad" data-t="schnellvorlage.ilad"></label><input id="t_ilad" type="number" min="0.001" step="0.001" inputmode="decimal"></div>
<div class="halb"><label for="t_ientl" data-t="schnellvorlage.ientl"></label><input id="t_ientl" type="number" min="0.001" step="0.001" inputmode="decimal"></div></div>
<p><button class="primaer" id="t_knopf" onclick="typAnlegen(this)" data-t="w_neu.typ_anlegen"></button></p><p id="t_m"></p></details></div>
<div class="karte" id="k_akku" hidden><h2 data-t="w_neu.s2"></h2>
<label for="nummer" data-t="w_neu.nummer"></label><input id="nummer" autocomplete="off">
<label for="bez" data-t="w_neu.bez"></label><input id="bez">
<label for="a_flachkopf" data-t="flachkopf.feld"></label><select id="a_flachkopf"></select>
<div class="zeile"><div class="halb"><label for="herkunft" data-t="w_neu.herkunft"></label><input id="herkunft"></div>
<div class="halb"><label for="kauf" data-t="w_neu.kauf"></label><input id="kauf" type="date"></div></div>
<p><button class="gross primaer" id="a_knopf" onclick="akkuAnlegen(this)" data-t="nav.akku_anlegen"></button></p><p id="a_m"></p></div>
<div class="karte" id="k_etikett" hidden><h2 data-t="w_neu.s3"></h2><p id="e_text"></p>
<label for="drucker" data-t="web.drucker"></label><select id="drucker"></select>
<label for="ungerade" data-t="w_neu.ungerade"></label>
<select id="ungerade"><option value="doppelt" data-t="w_neu.u_doppelt"></option><option value="sammeln" data-t="w_neu.u_sammeln"></option><option value="leer" data-t="w_neu.u_leer"></option></select>
<div class="zeile"><button class="gross primaer" id="e_knopf" onclick="drucken(this)" data-t="knopf.etikett_drucken"></button><button class="gross" onclick="fertig()" data-t="w_neu.nicht_drucken"></button></div><p id="e_m"></p></div>
</main>
""" + _skript(r"""
const SEITENNAME = "nav.akku_anlegen";
""", ANMELDEKARTE_JS, r"""
let AUS = null, NR = null, SV = null;
// Mac-App 0.9.2: Vorlagen „schnell anlegen“ – Suche, Gruppe, Auswahl füllt das Formular (alles änderbar)
// 0.9.2: quick templates – search, group, choosing fills the form (everything editable)
function svListe(){ const sv = (AUS && AUS.schnellvorlagen) || {vorlagen: [], gruppen: []};
  const w = document.getElementById("sv_suche").value.toLowerCase().replace(/,/g, ".").split(/\s+/).filter(x => x);
  const g = document.getElementById("sv_gruppe").value;
  const l = sv.vorlagen.filter(v => (!g || v.gruppe === g) && w.every(x => v.suchtext.replace(/,/g, ".").includes(x)));
  let h = opt("", t("schnellvorlage.keine_wahl")), alt = null;
  for (const v of l) { if (v.gruppe !== alt) { if (alt !== null) h += "</optgroup>"; h += '<optgroup label="' + esc(v.gruppe_text) + '">'; alt = v.gruppe; }
    h += '<option value="' + esc(v.id) + '"' + (v.gesperrt ? " disabled" : "") + ">" + esc(v.name + (v.gesperrt ? " – " + t("schnellvorlage.gesperrt") : "")) + "</option>"; }
  document.getElementById("sv_wahl").innerHTML = h + (alt !== null ? "</optgroup>" : "");
  document.getElementById("sv_info").textContent = t("schnellvorlage.treffer", {anzahl: l.length}) + " · " + t("schnellvorlage.hinweis_allgemein"); }
function svWahl(){ const id = document.getElementById("sv_wahl").value; SV = null;
  const v = ((AUS && AUS.schnellvorlagen) || {vorlagen: []}).vorlagen.find(x => x.id === id); const info = document.getElementById("sv_info");
  if (!v) { info.textContent = t("schnellvorlage.hinweis_allgemein"); return; }
  if (v.gesperrt) { info.textContent = v.sperrgrund + (v.hinweise.length ? " " + v.hinweise.join(" ") : ""); return; }
  SV = v; const f = (k, x) => { document.getElementById(k).value = x; };
  f("t_name", v.name); f("t_akkutyp", String(v.akkutyp)); f("t_zellen", v.zellen); f("t_cnenn", v.cnenn);
  f("t_bauform", v.bauform); f("t_ilad", v.ilad); f("t_ientl", v.ientl); f("t_profil", "fest");
  document.getElementById("t_flachkopf").checked = !!v.flachkopf;   // Mac-App 0.9.3 / 0.9.3
  info.textContent = [t("schnellvorlage.hinweis_allgemein")].concat(v.hinweise).join(" "); }
// Mac-App 0.9.3: Flachkopf am Akku – „wie Akkutyp (ja/nein)“ nach dem gewählten Typ / flat top: like the chosen type
function fkErben(){ const s = document.getElementById("a_flachkopf"), alt = s.value;
  const ty = ((AUS && AUS.typen) || []).find(x => String(x.id) === document.getElementById("typ").value);
  s.innerHTML = opt("", t("flachkopf.erben", {wert: t(ty && ty.flachkopf ? "flachkopf.ja" : "flachkopf.nein")})) + opt("1", t("flachkopf.ja")) + opt("0", t("flachkopf.nein"));
  s.value = alt || ""; }
function opt(v, tx, sel){ return '<option value="' + esc(v) + '"' + (sel ? " selected" : "") + ">" + esc(tx) + "</option>"; }
async function start(waehle){ if (!schluessel()) { zeige("anmeldung", true); return; }
  try { AUS = await api("akkus/auswahl"); } catch(x) { if (x.anmelden) { vergessen(); zeige("anmeldung", true); } return; }
  if (!AUS.darf_anlegen) { document.getElementById("kr_text").textContent = t("w_neu.kein_recht"); zeige("kein_recht", true); return; }
  document.getElementById("typ").innerHTML = opt("", t("w_neu.typ_bitte")) + AUS.typen.map(ty => opt(ty.id, ty.name + " (" + ty.akkutyp_name + ", " + ty.zellen + " × " + z(ty.cnenn, 2) + " Ah)", String(ty.id) === String(waehle))).join("");
  const ts = document.getElementById("typ"); ts.onchange = fkErben; fkErben();
  document.getElementById("t_akkutyp").innerHTML = Object.entries(AUS.akkutypen).map(([k, v]) => opt(k, v)).join("");
  document.getElementById("t_profil").innerHTML = opt("", t("w_neu.profil_vorgabe")) + Object.entries(AUS.profile).map(([k, v]) => opt(k, v)).join("");
  document.getElementById("bauformen").innerHTML = AUS.bauformen.map(b => opt(b, b)).join("");
  const svg = ((AUS.schnellvorlagen || {}).gruppen || []);
  document.getElementById("sv_gruppe").innerHTML = opt("", t("schnellvorlage.alle_gruppen")) + svg.map(g => opt(g.id, g.text)).join(""); svListe();
  document.getElementById("nummer").placeholder = t("w_neu.bsp_nummer", {nummer: AUS.naechste_nummer});
  document.getElementById("ungerade").value = AUS.etikett.ungerade || "doppelt";
  zeige("k_typ", true); zeige("k_akku", true); }
async function typAnlegen(k){ await gesperrt(k, async () => { const m = document.getElementById("t_m"); m.className = ""; m.textContent = "";
  try { const d = await api("akkus/typ", {name: document.getElementById("t_name").value, akkutyp: document.getElementById("t_akkutyp").value,
      zellen: document.getElementById("t_zellen").value, cnenn: document.getElementById("t_cnenn").value, hersteller: document.getElementById("t_hersteller").value,
      typbez: document.getElementById("t_typbez").value, bauform: document.getElementById("t_bauform").value, profil: document.getElementById("t_profil").value,
      ilad: document.getElementById("t_ilad").value, ientl: document.getElementById("t_ientl").value, schnellvorlage: SV ? SV.id : "",
      flachkopf: document.getElementById("t_flachkopf").checked,
      chemie: SV ? SV.chemie : "", lsd: SV ? SV.lsd : false, notiz: SV ? [t("schnellvorlage.notiz")].concat(SV.hinweise).join(" ").slice(0, 400) : ""});
    await start(d.typ.id); document.getElementById("neu_typ").open = false; m.className = "gut"; m.textContent = t("w_neu.typ_angelegt", {name: d.typ.name});
    document.getElementById("a_m").className = "gut"; document.getElementById("a_m").textContent = t("w_neu.typ_gewaehlt", {name: d.typ.name});
  } catch(x) { m.className = "fehler"; m.textContent = x.message; } }); }
async function akkuAnlegen(k){ await gesperrt(k, async () => { const m = document.getElementById("a_m"); m.className = ""; m.textContent = "";
  const vid = document.getElementById("typ").value; if (!vid) { m.className = "fehler"; m.textContent = t("w_neu.zuerst_typ"); return; }
  try { const d = await api("akkus/neu", {vorlage_id: vid, nummer: document.getElementById("nummer").value.trim(), bezeichnung: document.getElementById("bez").value,
      herkunft: document.getElementById("herkunft").value, kaufdatum: document.getElementById("kauf").value, flachkopf: document.getElementById("a_flachkopf").value});
    NR = d.nummer; m.className = "gut"; m.innerHTML = esc(d.meldung + (d.vorlage ? " (" + d.vorlage + ")" : "") + ".") + ' <a href="/akku?nr=' + encodeURIComponent(NR) + '">' + esc(t("w_start.akku_oeffnen")) + '</a>';
    document.getElementById("nummer").value = ""; etikettFrage(d.etikett);
  } catch(x) { m.className = "fehler"; m.textContent = x.message; } }); }
async function etikettFrage(e){ if (!e || e.frage === "nie") return;
  if (!e.moeglich) { document.getElementById("e_text").textContent = t("w_neu.drucken_geht_nicht", {nummer: NR, grund: e.grund}); zeige("k_etikett", true); zeige("e_knopf", false); return; }
  zeige("e_knopf", true);
  try { const d = await api("drucker"), l = d.drucker || [], g = etDrucker(l); const s = document.getElementById("drucker"); s.innerHTML = etDruckerOptionen(d); s.onchange = () => etDruckerMerken(s); } catch(x) {}
  document.getElementById("e_text").textContent = t("w_neu.drucken_frage", {nummer: NR}) + (e.warteschlange ? " " + t("w_neu.in_warteschlange", {anzahl: e.warteschlange}) : "");
  zeige("k_etikett", true); if (e.frage === "immer") drucken(document.getElementById("e_knopf")); }
async function drucken(k){ await gesperrt(k, async () => { const m = document.getElementById("e_m"); m.className = ""; m.textContent = "";
  try { const d = await etikettApi({akkus: [NR], drucker: document.getElementById("drucker").value, ungerade: document.getElementById("ungerade").value});
    m.className = d.ok ? "gut" : "fehler"; m.textContent = d.meldung || t(d.ok ? "w_neu.gedruckt" : "w_neu.nicht_gedruckt");
  } catch(x) { m.className = "fehler"; m.textContent = x.message; } }); }
function fertig(){ zeige("k_etikett", false); document.getElementById("e_m").textContent = ""; }
spracheLaden().then(() => start());
""")


# --------------------------------------------------------------------------- Meldungen / notifications (0.8.10)
# Mac-App 0.8.10: eigene Seite für die Gliederung – Meldungseingang (in der Sprache des Aufrufers), neueste oben.
# 0.8.10: own page for the structure – notification inbox (in the caller's language), newest first.
MELDUNGEN = seitenkopf("nav.meldungen", r"""
.meld{border-bottom:1px solid var(--rand);padding:8px 0;min-height:32px}
.meld .art{display:inline-block;min-width:8em}
""") + r"""<body data-titel="nav.meldungen">
""" + kopf("meldungen", "nav.meldungen", "/hilfe#meldungen") + r"""
<main>
""" + ANMELDEKARTE + r"""
<div class="karte" id="k_meld" hidden><div class="zeile"><select id="art"><option value="" data-t="liste.alle"></option></select>
<button onclick="laden()" data-t="knopf.aktualisieren"></button></div><div id="liste"></div>
<p class="klein" data-t="w_meld.hinweis"></p></div>
</main>
""" + _skript(r"""
const SEITENNAME = "nav.meldungen";
""", ANMELDEKARTE_JS, r"""
let ALLE = [], ARTEN = {};
async function start(){ if (!schluessel()) { zeige("anmeldung", true); return; } await laden(); }
async function laden(){ let d; try { d = await api("meldungen?seit=0"); } catch(e) { if (e.anmelden) { vergessen(); zeige("anmeldung", true); } else document.getElementById("stand").textContent = e.message; return; }
  zeige("k_meld", true); ALLE = (d.meldungen || []).slice().reverse(); ARTEN = d.arten || ARTEN;
  const s = document.getElementById("art"), w = s.value; const arten = {};
  for (const m of ALLE) arten[m.art] = m.art_text || ARTEN[m.art] || m.art;
  s.innerHTML = '<option value="">' + esc(t("liste.alle")) + '</option>' + Object.entries(arten).map(([k, v]) => '<option value="' + esc(k) + '"' + (k === w ? " selected" : "") + '>' + esc(v) + '</option>').join("");
  s.onchange = zeigen; zeigen(); }
function zeigen(){ const w = document.getElementById("art").value; const l = ALLE.filter(m => !w || m.art === w);
  document.getElementById("liste").innerHTML = l.map(m => '<div class="meld"><span class="klein">' + esc(zeit(m.zeit)) + '</span> <b class="art">' + esc(m.art_text || "") + '</b> ' + esc(m.text) +
    (m.akku ? ' · <a href="/akku?nr=' + encodeURIComponent(m.akku) + '">' + esc(t("detail.titel", {nummer: m.akku})) + '</a>' : '') + '</div>').join("") || '<p class="klein">' + esc(t("w_meld.keine")) + '</p>'; }
spracheLaden().then(() => { start(); setInterval(() => { if (schluessel() && !document.getElementById("k_meld").hidden) laden(); }, 15000); });
""")


# --------------------------------------------------------------------------- Akkus / batteries (0.8.10)
# Mac-App 0.8.10: Akkuliste – Sortieren und Filtern rechnet der Dienst (gleiches Ergebnis in Desktop, Webseite, App),
# letzte Ansicht je Benutzer gemerkt (merken=1/ansicht=1); dazu „Wo steckt …?“ und die Akkutyp-Suche mit Rangfolge.
# 0.8.10: battery list – the service sorts and filters (same result everywhere), last view remembered per user;
# plus "where is …?" and the battery type search with ranking.
AKKUS = seitenkopf("nav.akkus", r"""
main{max-width:1300px;margin:0 auto}
.filter{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:8px 12px;align-items:end}
.filter label{margin:0 0 2px;min-height:0;font-size:13px;color:var(--leise)}.filter select,.filter input{width:100%}
.filter input[type=checkbox]{width:22px}.filter label:has(>input[type=checkbox]){min-height:var(--knopf);font-size:15px;color:var(--text)}
.tabwrap{overflow-x:auto}table.liste td{white-space:nowrap}table.liste td.n{white-space:normal;min-width:7em}
/* Mac-App 0.9.2: Kopf und Akkutyp umbrechen, Vorgang zweizeilig – die Tabelle paßt in 1300 px (vorher Einsatzort
   abgeschnitten); schmaler bleibt sie waagerecht rollbar. / 0.9.2: wrap header and type, two-line last process – fits
   into 1300 px (before: place of use clipped); narrower it stays horizontally scrollable. */
table.liste th{white-space:normal;vertical-align:bottom}table.liste td.l .klein{display:block}
table.liste tbody tr{cursor:pointer}table.liste th.an{text-decoration:underline}
.marke{display:inline-block;font-size:12px;border:1px solid var(--rand);border-radius:8px;padding:0 6px;margin-left:4px;color:var(--leise)}
.balken{height:10px;background:var(--rand);border-radius:5px;overflow:hidden;min-width:120px}.balken i{display:block;height:100%;background:var(--gut)}
.treffer{border-bottom:1px solid var(--rand);padding:8px 0}.treffer.exakt{border-left:4px solid var(--gut);padding-left:8px}
.ts{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:6px 12px}.ts label{margin:0;min-height:0;font-size:13px;color:var(--leise)}.ts input,.ts select{width:100%}
@media (max-width:760px){.filter,.ts{grid-template-columns:1fr 1fr}main .karte{margin:8px;padding:10px}
 table.liste thead{display:none}table.liste,table.liste tbody{display:block;width:100%}table.liste tr{display:block;border-bottom:2px solid var(--rand);padding:6px 0}
 table.liste td{display:flex;justify-content:space-between;gap:10px;border:0;padding:3px 6px;white-space:normal;min-width:0}
 table.liste td::before{content:attr(data-l);color:var(--leise);font-size:13px;flex:none}table.liste td>span.w{text-align:right;overflow-wrap:anywhere;min-width:0}
 table.liste td:empty,table.liste td.leer{display:none}}
""") + r"""<body data-titel="nav.akkus">
""" + kopf("akkus", "nav.akkus", "/hilfe#akkus") + r"""
<main>
""" + ANMELDEKARTE + r"""
<div id="inhalt" hidden>
<div class="karte"><div class="zeile"><input id="f_suche" type="search" style="flex:1;min-width:220px" placeholder="" data-tp="liste.suche" onkeydown="if(event.key==='Enter')neu()">
<button class="primaer" onclick="neu()" data-t="knopf.suchen"></button><a href="/akku-neu"><button data-t="nav.akku_anlegen"></button></a>
<a href="#typsuche"><button data-t="nav.typsuche"></button></a><a href="#wo"><button data-t="einsatzort.titel"></button></a></div>
<div class="filter" style="margin-top:10px">
<div><label for="sort" data-t="liste.sortieren"></label><select id="sort" onchange="neu()"></select></div>
<div><label for="richtung">&nbsp;</label><select id="richtung" onchange="neu()"><option value="auf" data-t="liste.aufsteigend"></option><option value="ab" data-t="liste.absteigend"></option></select></div>
<div><label for="f_chemie" data-t="liste.f_chemie"></label><select id="f_chemie" onchange="neu()"></select></div>
<div><label for="f_akkutyp" data-t="liste.f_akkutyp"></label><select id="f_akkutyp" onchange="neu()"></select></div>
<div><label for="f_zustand" data-t="liste.f_zustand"></label><select id="f_zustand" onchange="neu()"></select></div>
<div><label for="f_faellig" data-t="liste.f_faellig"></label><select id="f_faellig" onchange="neu()"></select></div>
<div><label for="f_im_geraet" data-t="liste.f_im_geraet"></label><select id="f_im_geraet" onchange="neu()"></select></div>
<div><label for="f_herkunft" data-t="liste.f_herkunft"></label><select id="f_herkunft" onchange="neu()"></select></div>
<div><label for="f_einsatzort" data-t="liste.f_einsatzort"></label><input id="f_einsatzort" list="orte" onchange="neu()"><datalist id="orte"></datalist></div>
<div><label><input id="f_ausgemustert" type="checkbox" onchange="neu()"> <span data-t="liste.f_ausgemustert"></span></label></div>
<div><button onclick="zuruecksetzen()" data-t="knopf.filter_zuruecksetzen" style="width:100%"></button></div>
</div>
<p class="klein"><span id="anzahl"></span> · <span data-t="liste.gemerkt"></span></p></div>
<div class="karte"><div class="tabwrap"><table class="liste" id="tab"><thead><tr id="kopfzeile"></tr></thead><tbody id="zeilen"></tbody></table></div>
<p id="leer" class="klein" hidden data-t="liste.leer"></p><p><button id="mehr" hidden onclick="laden(false)" data-t="knopf.mehr"></button></p><p id="l_m" class="fehler"></p></div>

<div class="karte" id="wo"><h2 data-t="einsatzort.titel"></h2>
<div class="zeile"><input id="wo_text" style="flex:1;min-width:220px" list="orte" placeholder="" data-tp="einsatzort.beispiel" onkeydown="if(event.key==='Enter')wo()">
<button class="primaer" onclick="wo()" data-t="knopf.suchen"></button></div>
<p class="klein"><span data-t="einsatzort.wo_ist"></span> · <span data-t="einsatzort.was_steckt"></span></p><div id="wo_erg"></div></div>

<div class="karte" id="typsuche"><h2 data-t="typsuche.titel"></h2>
<p class="klein" data-t="typsuche.erklaerung"></p>
<div class="ts">
<div><label for="ts_chemie" data-t="typsuche.chemie"></label><select id="ts_chemie"></select></div>
<div><label for="ts_spannung" data-t="typsuche.spannung"></label><input id="ts_spannung" type="number" step="0.01" min="0" inputmode="decimal"></div>
<div><label for="ts_zellen" data-t="typsuche.zellen"></label><input id="ts_zellen" type="number" min="1" max="40" inputmode="numeric"></div>
<div><label for="ts_kapazitaet_von" data-t="typsuche.kapazitaet_von"></label><input id="ts_kapazitaet_von" type="number" min="0" inputmode="numeric"></div>
<div><label for="ts_kapazitaet_bis" data-t="typsuche.kapazitaet_bis"></label><input id="ts_kapazitaet_bis" type="number" min="0" inputmode="numeric"></div>
<div><label for="ts_bauform" data-t="typsuche.bauform"></label><input id="ts_bauform" list="bauformen"><datalist id="bauformen"><option value="AA"><option value="AAA"><option value="C"><option value="D"><option value="9V"><option value="18650"><option value="21700"><option value="14500"><option value="CR123A"></datalist></div>
<div><label for="ts_laenge" data-t="typsuche.laenge"></label><input id="ts_laenge" type="number" step="0.1" min="0" inputmode="decimal"></div>
<div><label for="ts_durchmesser" data-t="typsuche.durchmesser"></label><input id="ts_durchmesser" type="number" step="0.1" min="0" inputmode="decimal"></div>
<div><label for="ts_gewicht" data-t="typsuche.gewicht"></label><input id="ts_gewicht" type="number" step="0.1" min="0" inputmode="decimal"></div>
<div><label for="ts_stecker" data-t="typsuche.stecker"></label><input id="ts_stecker"></div>
<div><label for="ts_hersteller" data-t="typsuche.hersteller"></label><input id="ts_hersteller"></div>
<div><label for="ts_freitext" data-t="typsuche.freitext"></label><input id="ts_freitext" onkeydown="if(event.key==='Enter')typSuchen()"></div>
<div><label for="ts_quelle" data-t="typsuche.quelle"></label><select id="ts_quelle"><option value="alle" data-t="typsuche.quelle_alle"></option><option value="eigene" data-t="typsuche.quelle_eigene"></option><option value="katalog" data-t="typsuche.quelle_katalog"></option></select></div>
</div>
<p class="zeile"><button onclick="typLeeren()" data-t="knopf.zuruecksetzen"></button><button class="primaer" onclick="typSuchen(this)" data-t="knopf.suchen"></button></p>
<div id="ts_erg"></div></div>
</div>
</main>
""" + _skript(r"""
const SEITENNAME = "nav.akkus";
const SPALTEN = [["nummer","liste.nummer"],["name","liste.name"],["akkutyp","liste.akkutyp"],["chemie","liste.chemie"],["kapazitaet","liste.kapazitaet"],["zustand","liste.zustand"],["ri","liste.ri"],["zyklen","liste.zyklen"],["alter","liste.alter"],["letzter","liste.letzter"],["faellig","liste.faellig"],["einsatzort","liste.einsatzort"]];
const FILTER = ["chemie","akkutyp","zustand","faellig","im_geraet","herkunft","einsatzort","suche","ausgemustert"];
let L = {sort: "nummer", richtung: "auf"}, GELADEN = 0, GESAMT = 0, AUSWAHL = null, ERST = true;
""", ANMELDEKARTE_JS, r"""
function opt(v, tx, sel){ return '<option value="' + esc(v) + '"' + (sel ? " selected" : "") + ">" + esc(tx) + "</option>"; }
function feste(){ document.getElementById("sort").innerHTML = SPALTEN.map(([k, tk]) => opt(k, t(tk))).join("");
  document.getElementById("f_zustand").innerHTML = opt("", t("liste.alle")) + ["g0","g1","g2","g3"].map(g => opt(g, (SYM[g] || "") + " " + t("gesundheit." + g))).join("") + opt("keine", t("gesundheit.keine_daten"));
  document.getElementById("f_faellig").innerHTML = opt("", t("liste.alle")) + opt("ja", t("liste.f_faellig_ja")) + opt("ueberfaellig", t("liste.f_ueberfaellig")) + opt("bald", t("liste.f_bald"));
  document.getElementById("f_im_geraet").innerHTML = opt("", t("liste.alle")) + opt("ja", t("w_akkus.in_benutzung")) + opt("ladegeraet", t("liste.f_im_ladegeraet")) + opt("einsatz", t("liste.f_im_einsatz")) + opt("frei", t("liste.f_frei"));
  document.getElementById("f_herkunft").innerHTML = opt("eigen", t("liste.f_eigen")) + opt("gast", t("liste.f_gast")) + opt("alle", t("liste.f_eigen_und_gast"));
  document.getElementById("kopfzeile").innerHTML = SPALTEN.map(([k, tk]) => '<th data-s="' + k + '" onclick="spalte(\'' + k + '\')">' + esc(t(tk)) + '<span class="pfeil"></span></th>').join(""); }
function auswahlSetzen(a){ if (!a) return; AUSWAHL = a;
  const c = document.getElementById("f_chemie"), w = c.value; c.innerHTML = opt("", t("liste.alle")) + (a.chemie || []).map(x => opt(x.code, x.name)).join(""); c.value = w;
  const ty = document.getElementById("f_akkutyp"), wt = ty.value; ty.innerHTML = opt("", t("liste.alle")) + (a.akkutypen || []).map(x => opt(x.id, x.name)).join(""); ty.value = wt;
  document.getElementById("orte").innerHTML = opt("-", t("liste.f_ohne_einsatzort")) + (a.einsatzorte || []).map(o => opt(o, o)).join("");
  const tc = document.getElementById("ts_chemie"), wc = tc.value; tc.innerHTML = opt("", "–") + (a.chemie || []).map(x => opt(x.code, x.name)).join(""); tc.value = wc; }
function formSetzen(d){ L.sort = d.sort || "nummer"; L.richtung = d.richtung || "auf"; const f = d.filter || {};
  document.getElementById("sort").value = L.sort; document.getElementById("richtung").value = L.richtung;
  for (const k of FILTER) { const e = document.getElementById("f_" + k); if (!e) continue;
    if (e.type === "checkbox") e.checked = String(f[k] || "") === "1"; else e.value = f[k] == null ? (k === "herkunft" ? "eigen" : "") : String(f[k]); } }
function formLesen(){ const f = {}; for (const k of FILTER) { const e = document.getElementById("f_" + k); if (!e) continue;
    const v = e.type === "checkbox" ? (e.checked ? "1" : "") : e.value.trim(); if (v) f[k] = v; } return f; }
function pfeile(){ for (const th of document.querySelectorAll("#kopfzeile th")) { const an = th.dataset.s === L.sort; th.classList.toggle("an", an); th.querySelector(".pfeil").textContent = an ? (L.richtung === "ab" ? "\u00a0▼" : "\u00a0▲") : ""; } }
function spalte(k){ if (L.sort === k) L.richtung = L.richtung === "ab" ? "auf" : "ab"; else { L.sort = k; L.richtung = "auf"; }
  document.getElementById("sort").value = L.sort; document.getElementById("richtung").value = L.richtung; laden(true, true); }
function neu(){ L.sort = document.getElementById("sort").value; L.richtung = document.getElementById("richtung").value; laden(true, true); }
function zuruecksetzen(){ formSetzen({sort: L.sort, richtung: L.richtung, filter: {}}); laden(true, true); }
function alter(j){ if (j === null || j === undefined) return "–"; return j < 1 ? t("liste.monate", {monate: Math.max(0, Math.round(j * 12))}) : t("liste.jahre", {jahre: z(j, 1)}); }
function imGeraet(g){ if (!g) return ""; if (g.art === "ladegeraet") return zustandBadge(g.statuscode, t("liste.im_ladegeraet", {ort: g.geraet + " K" + g.kanal}));
  return '<span class="marke">' + esc(t("liste.im_einsatzgeraet", {geraet: g.geraet + (g.standort ? " (" + g.standort + ")" : "")})) + '</span>'; }
function zustandZelle(a){ const g = a.gesundheit || {}; const k = g.klasse || "gx";
  if (a.zustand_prozent === null || a.zustand_prozent === undefined) return '<span class="gx" title="' + esc(g.wort || "") + '">' + esc(SYM[k] || "") + ' –</span>';
  return '<span class="' + esc(k) + '" title="' + esc(g.wort || "") + '">' + esc(SYM[k] || "") + " " + a.zustand_prozent + " %</span>"; }
function faelligZelle(f){ return f ? '<span class="' + esc(f.art) + '" title="' + esc(f.text || f.aufgabe || "") + '">' + esc(datum(f.datum)) + " " + esc(t(f.art === "ueberfaellig" ? "begriffe.ueberfaellig" : (f.art === "bald" ? "liste.f_bald" : "begriffe.faellig"))) + "</span>" : ""; }
function zeile(a){ const nr = esc(a.nummer), url = "/akku?nr=" + encodeURIComponent(a.nummer);
  const name = esc(a.bezeichnung || "") + (a.gast ? '<span class="marke">' + esc(t("liste.gast")) + (a.besitzer ? ": " + esc(a.besitzer) : "") + '</span>' : "") + (a.ausgemustert ? '<span class="marke">' + esc(t("liste.ausgemustert")) + '</span>' : "") + (a.im_geraet ? " " + imGeraet(a.im_geraet) : "");
  const zellen = [["nummer", '<a href="' + url + '"><b>' + nr + '</b></a>'], ["name", name], ["akkutyp", esc(a.vorlage || "") + (a.flachkopf ? ' <span class="marke" title="' + esc(t("flachkopf.marke_tip")) + '">' + esc(t("flachkopf.marke")) + '</span>' : "")], ["chemie", esc(a.chemie || a.akkutyp_name || "")],
    ["kapazitaet", a.cnenn_ah ? z(a.cnenn_ah, 2) + " Ah" : "–"], ["zustand", zustandZelle(a)], ["ri", a.ri_mohm ? z(a.ri_mohm, 0) + " mΩ" : "–"], ["zyklen", a.zyklen == null ? "–" : esc(a.zyklen)],
    ["alter", esc(alter(a.alter_jahre))], ["letzter", esc(datum(a.letzte_nutzung)) + ((a.letztes_programm_neutral || a.letztes_programm) ? ' <span class="klein">' + esc(a.letztes_programm_neutral || a.letztes_programm) + '</span>' : "")], ["faellig", faelligZelle(a.faellig)],
    ["einsatzort", esc(a.einsatzort || a.einsatzgeraet || "")]];
  const tk = {}; for (const [k, tx] of SPALTEN) tk[k] = t(tx);
  return '<tr onclick="if(event.target.tagName!==\'A\')location.href=\'' + url + '\'">' + zellen.map(([k, h]) => '<td data-l="' + esc(tk[k]) + '" class="' + (k === "name" || k === "einsatzort" || k === "akkutyp" ? "n" : (k === "letzter" ? "l" : "")) + (h === "" || h === "–" ? " leer" : "") + '"><span class="w">' + h + '</span></td>').join("") + '</tr>'; }
async function laden(vonVorn, merke){ const m = document.getElementById("l_m"); m.textContent = "";
  if (vonVorn) GELADEN = 0;
  let q = "akkus?grenze=100&ab=" + GELADEN;
  if (ERST) q += "&ansicht=1";
  else { q += "&sort=" + encodeURIComponent(L.sort) + "&richtung=" + encodeURIComponent(L.richtung); const f = formLesen();
    for (const k of Object.keys(f)) q += "&" + k + "=" + encodeURIComponent(f[k]); if (merke) q += "&merken=1"; }
  let d; try { d = await api(q); } catch(e) { if (e.anmelden) { vergessen(); zeige("inhalt", false); zeige("anmeldung", true); } else m.textContent = e.message; return; }
  if (ERST) { ERST = false; auswahlSetzen(d.auswahl); formSetzen(d); } else auswahlSetzen(d.auswahl);
  pfeile();
  const tb = document.getElementById("zeilen"); const h = (d.akkus || []).map(zeile).join("");
  if (vonVorn) tb.innerHTML = h; else tb.insertAdjacentHTML("beforeend", h);
  GELADEN += (d.akkus || []).length; GESAMT = d.gesamt || 0;
  document.getElementById("anzahl").textContent = t("liste.anzahl", {anzahl: GESAMT, gesamt: d.alle == null ? GESAMT : d.alle});
  zeige("leer", GELADEN === 0); zeige("mehr", GELADEN < GESAMT); }
async function wo(){ const tx = document.getElementById("wo_text").value.trim(), e = document.getElementById("wo_erg"); if (!tx) return;
  try { const d = await api("wo?text=" + encodeURIComponent(tx)); let h = "";
    if (d.akku) { const a = d.akku, ort = a.einsatzort || a.einsatzgeraet || "";
      h += "<p>" + (ort ? th("einsatzort.ort_von", {nummer: '<a href="/akku?nr=' + encodeURIComponent(a.nummer) + '"><b>' + esc(a.nummer) + '</b></a>', ort: "<b>" + esc(ort) + "</b>"}) : '<a href="/akku?nr=' + encodeURIComponent(a.nummer) + '"><b>' + esc(t("detail.titel", {nummer: a.nummer})) + '</b></a> – ' + esc(t("einsatzort.kein_ort"))) + (a.im_geraet ? " " + imGeraet(a.im_geraet) : "") + "</p>"; }
    for (const o of d.orte || []) h += "<p>" + esc(t("einsatzort.treffer", {ort: o.ort, anzahl: o.akkus.length})) + "<br>" + o.akkus.map(a => '<a href="/akku?nr=' + encodeURIComponent(a.nummer) + '">' + esc(a.nummer) + "</a>" + (a.bezeichnung ? " " + esc(a.bezeichnung) : "")).join(" · ") + "</p>";
    if (!h) h = "<p>" + esc(t("einsatzort.leer_ort", {ort: tx})) + "</p>";
    e.innerHTML = h; } catch(x) { e.innerHTML = '<p class="fehler">' + esc(x.message) + "</p>"; } }
const TS = ["chemie","spannung","zellen","kapazitaet_von","kapazitaet_bis","bauform","laenge","durchmesser","gewicht","stecker","hersteller","freitext"];
function typLeeren(){ for (const k of TS) document.getElementById("ts_" + k).value = ""; document.getElementById("ts_erg").innerHTML = ""; }
function merkmalText(m){ if (m.abweichung !== null && m.abweichung !== undefined && m.punkte < 1) return t("typsuche.abweichung", {merkmal: m.name, abweichung: z(m.abweichung, 0)});
  return t(m.punkte >= 1 ? "typsuche.passt" : "typsuche.passt_nicht", {merkmal: m.name}); }
async function typSuchen(k){ await gesperrt(k, async () => { const e = document.getElementById("ts_erg"); let q = "akkutypen/suche?quelle=" + encodeURIComponent(document.getElementById("ts_quelle").value);
  for (const n of TS) { const v = document.getElementById("ts_" + n).value.trim(); if (v) q += "&" + n + "=" + encodeURIComponent(v); }
  try { const d = await api(q);
    if (d.fehlt) { e.innerHTML = '<p class="fehler">' + esc(d.meldung || t("typsuche.mindestens_ein")) + "</p>"; return; }
    if (!d.treffer.length) { e.innerHTML = "<p>" + esc(t("typsuche.keine")) + "</p>"; return; }
    e.innerHTML = "<p><b>" + esc(t("typsuche.treffer", {anzahl: d.anzahl == null ? d.treffer.length : d.anzahl})) + "</b></p>" + d.treffer.map(x =>
      '<div class="treffer' + (x.exakt ? " exakt" : "") + '"><div class="zeile"><b>' + esc(x.name) + "</b>" + (x.hersteller ? " · " + esc(x.hersteller) : "") +
      '<span class="marke">' + esc(t(x.quelle === "eigen" ? "typsuche.eigen" : "typsuche.katalog")) + "</span>" + (x.exakt ? '<span class="marke gut">✓ ' + esc(t("typsuche.exakt")) + "</span>" : "") + "</div>" +
      '<div class="zeile"><div class="balken" style="flex:1;max-width:320px" title="' + esc(t("typsuche.trefferquote")) + '"><i style="width:' + Math.max(0, Math.min(100, Number(x.quote) || 0)) + '%"></i></div><b>' + z(x.quote, 0) + " %</b> <span class=\"klein\">" + esc(t("typsuche.trefferquote")) + "</span></div>" +
      '<div class="klein">' + [x.chemie_name || x.chemie, x.zellen ? x.zellen + " × " : "", x.spannung_v ? z(x.spannung_v, 2) + " V" : "", x.kapazitaet_mah ? z(x.kapazitaet_mah, 0) + " mAh" : "", x.bauform, x.gewicht_g ? z(x.gewicht_g, 1) + " g" : ""].filter(s => s).map(esc).join(" · ") + "</div>" +
      ((x.quelle_url || x.quelle_text) ? '<div class="klein">' + quellLinks(x.quelle_url, x.quelle_archiv, x.quelle_text, x.quelle_hinweis) + "</div>" : "") +
      '<div class="klein">' + (x.merkmale || []).map(m => '<span class="' + (m.punkte >= 1 ? "g0" : (m.punkte > 0 ? "g2" : "g3")) + '">' + esc(merkmalText(m)) + "</span>").join(" · ") + "</div></div>").join("");
  } catch(x) { e.innerHTML = '<p class="fehler">' + esc(x.message) + "</p>"; } }); }
// Vorbelegung über die Adresse (z. B. /akkus?ts_bauform=AA&ts_chemie=3 oder /akkus?wo=Küche) / prefill via the URL
function vorbelegen(){ const q = new URLSearchParams(location.search); let ts = false;
  for (const k of TS) { const v = q.get("ts_" + k); if (v) { document.getElementById("ts_" + k).value = v; ts = true; } }
  if (q.get("ts_quelle")) document.getElementById("ts_quelle").value = q.get("ts_quelle");
  if (ts) typSuchen();
  if (q.get("wo")) { document.getElementById("wo_text").value = q.get("wo"); wo(); } }
async function start(){ if (!schluessel()) { zeige("anmeldung", true); return; }
  zeige("inhalt", true); feste(); ERST = true; await laden(true, false); vorbelegen(); }
spracheLaden().then(start);
""")


# --------------------------------------------------------------------------- Akku-Detail / battery detail (0.8.10)
# Mac-App 0.8.10: alles zu einem Akku wie in der Desktop-Akkuverwaltung: Stammdaten, Zustand mit kleinen Verläufen,
# Vorgänge, Kurve (Spannung/Strom in den Kurvenfarben), Erinnerungen, Einsatz; Etikett, Prüfprotokoll, Bearbeiten.
# 0.8.10: everything about one battery like the desktop battery management.
# --------------------------------------------------------------------------- Handeingabe / manual entry (0.9.4)
# Mac-App 0.9.4: Weboberfläche der Handeingabe auf der Akku-Seite (nur neue Pfade /api/v1/hand/*): „Von Hand
# eintragen“ (erst nur_pruefen, Warnungen bestätigen, dann speichern), „Ri messen“ (Vierleiter, eine Nachkommastelle,
# deutliche rote Warnung ohne belegten Verpolschutz), Liste der Ri-Messungen mit Löschen (Rückfrage), offene
# Handvorgänge mit „Ergebnis eintragen“/„Verwerfen“ und der Ladelotse ohne Steuerung („Am Gerät einstellen: …“).
# Formulare und Knöpfe nur mit Recht „akkus“; die Rolle „Einfach“ kommt nie auf diese Seite (Umleitung, 403).
# 0.9.4: web interface of manual entry on the battery page (only new paths /api/v1/hand/*): "enter by hand" (first
# nur_pruefen, confirm warnings, then save), "measure Ri" (four-wire, one decimal, clear red warning without
# documented reverse-polarity protection), list of Ri readings with delete (question), open manual runs with
# "enter result"/"discard" and the pilot without control. Forms and buttons only with the right "akkus"; the role
# "Simple" never reaches this page (redirect, 403).
HAND_STIL = r"""
.hform{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr));gap:0 var(--abstand-g);align-items:end}
.hform .breit{grid-column:1/-1}.hform input:not([type=checkbox]),.hform select{width:100%}
.hteil{border-top:1px solid var(--rand);margin-top:12px;padding-top:4px}
label.haken{display:flex;gap:8px;align-items:center;min-height:var(--knopf);margin:4px 0}label.haken input{width:24px;height:24px}
.hverpol{color:var(--fehler);font-weight:bold}.hverpol.deutlich{border:3px solid var(--fehler);border-radius:8px;padding:10px;font-size:17px}
.hverpol.mild{color:var(--leise);font-weight:normal}
.heinst{font-size:19px;font-weight:600}
.hwarn{border:2px solid var(--warnung);border-radius:8px;padding:8px 12px;margin:10px 0}
#hand .knoepfe button{flex:1 1 200px}
@media (max-width:600px){#hand .knoepfe button{width:100%}}
"""

HAND_KARTE = r"""<div class="karte" id="hand"><h2 data-t="w_hand094.titel"></h2>
<div class="knoepfe" id="h_knoepfe" hidden><button class="gross" onclick="hvOeffnen()" data-t="w_hand094.knopf_vorgang"></button><button class="gross" onclick="hrOeffnen()" data-t="w_hand094.knopf_ri"></button><button class="gross" onclick="hlOeffnen()" data-t="w_hand094.knopf_lotse"></button></div>
<div id="hv" class="hteil" hidden><h3 id="hv_titel"></h3><p class="klein" data-t="c_hand094.erkl_vorgang"></p>
<div class="hform">
<div><label for="hv_geraet" data-t="c_hand094.f_geraet_feld"></label><select id="hv_geraet" onchange="hvGeraet()"></select></div>
<div><label for="hv_kanal" data-t="c_hand094.f_kanal_feld"></label><select id="hv_kanal"></select></div>
<p id="hv_hinweis" class="klein breit"></p>
<div class="breit"><label for="hv_prog" data-t="c_hand094.f_programm_feld"></label><select id="hv_prog" onchange="hvProgramm()"></select><p id="hv_prog_info" class="klein" style="white-space:pre-line"></p></div>
<div><label for="hv_start" data-t="c_hand094.f_start_feld"></label><input id="hv_start" type="datetime-local">
<label class="haken"><input id="hv_ohne_start" type="checkbox" onchange="document.getElementById('hv_start').disabled = this.checked || !!HOFFEN_ID"><span data-t="c_hand094.start_unbekannt"></span></label></div>
<div><label for="hv_ende" data-t="c_hand094.f_ende_feld"></label><input id="hv_ende" type="datetime-local"></div>
<div><label for="hv_geladen"><span data-t="c_hand094.f_geladen_feld"></span> (mAh)</label><input id="hv_geladen" type="number" min="0" step="1" inputmode="numeric"></div>
<div><label for="hv_entladen"><span data-t="c_hand094.f_entladen_feld"></span> (mAh)</label><input id="hv_entladen" type="number" min="0" step="1" inputmode="numeric"></div>
<div class="breit"><label class="haken" title="" data-tt="c_hand094.aus_voll_tip"><input id="hv_aus_voll" type="checkbox"><span data-t="c_hand094.aus_voll"></span></label></div>
<div><label for="hv_u"><span data-t="c_hand094.f_spannung_feld"></span> (V)</label><input id="hv_u" type="number" min="0" step="0.001" inputmode="decimal"></div>
<div><label for="hv_i"><span data-t="c_hand094.f_strom_feld"></span> (A)</label><input id="hv_i" type="number" min="0" step="0.001" inputmode="decimal"></div>
<div class="breit"><label for="hv_bem" data-t="c_hand094.f_bemerkung_feld"></label><input id="hv_bem" maxlength="500"></div>
</div>
<div id="hv_warn" class="hwarn" hidden></div>
<p class="knoepfe"><button class="gross" onclick="hZu('hv')" data-t="knopf.abbrechen"></button><button class="gross primaer" onclick="hvSenden(this, false)" data-t="w_hand094.pruefen_speichern"></button></p><p id="hv_m"></p></div>
<div id="hr" class="hteil" hidden><h3 data-t="c_hand094.titel_ri"></h3><p class="klein" data-t="c_hand094.erkl_ri"></p>
<p id="hr_verpol" class="hverpol" role="alert"></p>
<div class="hform">
<div class="breit"><label for="hr_geraet" data-t="c_hand094.f_messgeraet_feld"></label><select id="hr_geraet" onchange="hrVerpol()"></select></div>
<div><label for="hr_mohm"><span data-t="c_hand094.f_ri_feld"></span> (mΩ)</label><input id="hr_mohm" type="number" min="0" step="0.1" inputmode="decimal"></div>
<div><label for="hr_strom"><span data-t="c_hand094.f_impulsstrom_feld"></span> (A)</label><input id="hr_strom" type="number" min="0" step="0.01" inputmode="decimal"></div>
<div><label for="hr_lz" data-t="c_hand094.f_ladezustand_feld"></label><select id="hr_lz"></select></div>
<div><label for="hr_temp"><span data-t="c_hand094.f_temp_feld"></span> (°C)</label><input id="hr_temp" type="number" min="-40" max="120" step="0.1" inputmode="decimal"></div>
<div><label for="hr_zeit" data-t="c_hand094.f_zeit_feld"></label><input id="hr_zeit" type="datetime-local"></div>
<div class="breit"><label for="hr_bem" data-t="c_hand094.f_bemerkung_feld"></label><input id="hr_bem" maxlength="500"></div>
</div>
<div id="hr_warn" class="hwarn" hidden></div>
<p class="knoepfe"><button class="gross" onclick="hZu('hr')" data-t="knopf.abbrechen"></button><button class="gross primaer" onclick="hrSenden(this, false)" data-t="w_hand094.pruefen_speichern"></button></p><p id="hr_m"></p></div>
<div id="hl" class="hteil" hidden><h3 data-t="c_hand094.titel_lotse"></h3>
<div class="hform">
<div><label for="hl_geraet" data-t="c_hand094.f_geraet_feld"></label><select id="hl_geraet" onchange="hlZeigen()"></select></div>
<div><label for="hl_kanal" data-t="c_hand094.f_kanal_feld"></label><select id="hl_kanal" onchange="hlZeigen()"></select></div>
<div><label for="hl_zweck" data-t="c_hand094.f_zweck_feld"></label><select id="hl_zweck" onchange="hlZeigen()"></select></div>
</div>
<div id="hl_text" aria-live="polite"></div>
<label class="haken"><input id="hl_erinnern" type="checkbox"><span data-t="c_hand094.erinnern"></span></label>
<p class="knoepfe"><button id="hl_start" class="gross primaer" onclick="hlGestartet(this)" data-t="c_hand094.knopf_gestartet"></button><button id="hl_ende" class="gross" onclick="hlBeendet()" data-t="c_hand094.knopf_beendet"></button><button class="gross" onclick="hZu('hl')" data-t="knopf.schliessen"></button></p><p id="hl_m"></p>
<details><summary style="min-height:44px;line-height:44px" data-t="c_hand094.knopf_eigene"></summary><p class="klein" data-t="c_hand094.eigene_erkl"></p><div id="hl_eigene"></div></details></div>
<h3 data-t="c_hand094.offene_titel"></h3><div id="h_offen"></div>
<h3 data-t="c_hand094.reihe_ri_hand"></h3><div id="h_ri_anstieg" class="klein"></div><div class="tabwrap" style="overflow-x:auto"><table id="h_ri"></table></div><p id="h_m"></p></div>
"""

HAND_JS = r"""
// Mac-App 0.9.4: Handeingabe (Vorgang von Hand, Ri von Hand, offene Handvorgänge, Ladelotse ohne Steuerung)
// 0.9.4: manual entry (run by hand, Ri by hand, open manual runs, pilot without control)
let HG = [], HE = [], HLZ = [], HOFFEN = [], HOFFEN_ID = null, HDARF = false, HLV = null, HWEITER = {};
function hAttr(x){ return esc(x).replace(/"/g, "&quot;"); }
function hJetzt(){ const d = new Date(); d.setSeconds(0, 0); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16); }
function hZeitApi(v){ return v ? String(v).replace("T", " ").slice(0, 16) : null; }
function hZeitFeld(s){ return s ? String(s).replace(" ", "T").slice(0, 16) : ""; }
function hWert(id){ const v = document.getElementById(id).value.trim().replace(",", "."); return v === "" || isNaN(Number(v)) ? null : Number(v); }
function hG(s){ return HG.find(g => g.schluessel === s) || null; }
function hMeld(id, tx, gut){ const e = document.getElementById(id); e.textContent = tx || ""; e.className = gut ? "gut" : "fehler"; }
function hZu(id){ zeige(id, false); if (id === "hv") HOFFEN_ID = null; }
function hKanaele(sel, g, wert){ const n = Math.max(1, Number((g && g.kanaele) || 8));
  let h = '<option value="">' + esc(t("c_hand094.kanal_ohne")) + "</option>"; for (let i = 1; i <= n; i++) h += '<option value="' + i + '">' + i + "</option>";
  const e = document.getElementById(sel); e.innerHTML = h; e.value = wert ? String(wert) : ""; }
// Geräteauswahl: eigene Geräte ohne Schnittstelle zuerst, dann übrige ohne Schnittstelle, dann mit Schnittstelle
// device choice: own devices without interface first, then other ones without interface, then with interface
function hGeraeteOptionen(mitAnderem){ const o = g => '<option value="' + hAttr(g.schluessel) + '">' + esc(g.name) + "</option>";
  const gr = (k, l) => { l = mitAnderem ? l.filter(g => g.ri_messen) : l;
    return l.length ? '<optgroup label="' + hAttr(t(k)) + '">' + l.map(o).join("") + "</optgroup>" : ""; };
  return (mitAnderem ? '<option value="">' + esc(t("c_hand094.anderes_geraet")) + "</option>" : "") +
    gr("w_hand094.gruppe_eigene", HG.filter(g => HE.includes(g.schluessel))) +
    gr("w_hand094.gruppe_ohne", HG.filter(g => !HE.includes(g.schluessel) && g.ohne_protokoll)) +
    gr("w_hand094.gruppe_andere", HG.filter(g => !HE.includes(g.schluessel) && !g.ohne_protokoll)); }
function hProgName(tr, p){ const g = hG(tr), x = g && (g.programme || []).find(q => q.schluessel === p); return x ? x.anzeige : (p || "–"); }
// Warnungen anzeigen; „Trotzdem speichern“ ruft weiter() auf / show warnings; "save anyway" calls weiter()
function hWarnen(id, liste, weiter){ const e = document.getElementById(id); HWEITER[id] = weiter;
  e.innerHTML = "<p><b>" + esc(t("w_hand094.warnung_titel")) + "</b></p><ul>" + liste.map(w => "<li>" + esc(w) + "</li>").join("") + '</ul><p class="knoepfe"><button class="gross" onclick="zeige(\'' + id + '\', false)">' + esc(t("w_hand094.korrigieren")) + '</button><button class="gross primaer" onclick="hWeiter(this, \'' + id + '\')">' + esc(t("w_hand094.trotzdem")) + "</button></p>";
  zeige(id, true); e.scrollIntoView({block: "nearest"}); }
async function hWeiter(k, id){ const f = HWEITER[id]; HWEITER[id] = null; zeige(id, false); if (f) await f(k); }
// ---- Vorgang von Hand / run by hand
function hvGeraet(){ const g = hG(document.getElementById("hv_geraet").value), alt = document.getElementById("hv_prog").value;
  const hi = document.getElementById("hv_hinweis"); hi.textContent = (g && g.hinweis) || ""; hi.hidden = !hi.textContent;
  if (!HOFFEN_ID) hKanaele("hv_kanal", g, document.getElementById("hv_kanal").value);
  const pr = (g && g.programme) || [];
  document.getElementById("hv_prog").innerHTML = pr.map(p => '<option value="' + hAttr(p.schluessel) + '">' + esc(p.anzeige) + "</option>").join("");
  if (pr.some(p => p.schluessel === alt)) document.getElementById("hv_prog").value = alt;
  hvProgramm(); }
function hvProgramm(){ const g = hG(document.getElementById("hv_geraet").value), s = document.getElementById("hv_prog").value;
  const p = ((g && g.programme) || []).find(x => x.schluessel === s), info = document.getElementById("hv_prog_info");
  const av = document.getElementById("hv_aus_voll"), en = document.getElementById("hv_entladen");
  if (!p) { info.textContent = ""; return; }
  info.textContent = [p.beschreibung || "", p.endwert ? t("c_prog094." + "endwert_" + p.endwert) : t("c_hand094.endwert_offen")].filter(x => x).join("\n");
  const v = p.aus_voll_vorgabe; av.disabled = v === null || v === undefined; av.checked = !!v; en.disabled = av.disabled; if (en.disabled) en.value = ""; }
function hvOeffnen(offen){ HOFFEN_ID = offen ? offen.id : null; zeige("hv_warn", false); hMeld("hv_m", "");
  for (const id of ["hv_geladen", "hv_entladen", "hv_u", "hv_i", "hv_bem"]) document.getElementById(id).value = "";
  const sel = document.getElementById("hv_geraet"); sel.innerHTML = hGeraeteOptionen(false);
  if (offen) { sel.value = offen.treiber || ""; } else if (HE.length) sel.value = HE[0];
  hvGeraet();
  if (offen) { hKanaele("hv_kanal", hG(offen.treiber), offen.kanal); document.getElementById("hv_prog").value = offen.programm; hvProgramm(); }
  document.getElementById("hv_titel").textContent = offen ? t("w_hand094.ergebnis_titel", {programm: hProgName(offen.treiber, offen.programm), geraet: (hG(offen.treiber) || {}).name || "–"}) : t("c_hand094.titel_vorgang");
  document.getElementById("hv_start").value = offen ? hZeitFeld(offen.start) : hJetzt(); document.getElementById("hv_ende").value = hJetzt();
  document.getElementById("hv_ohne_start").checked = false;
  // offener Vorgang: Gerät, Schacht, Programm und Start stehen fest; Strom und Bemerkung kommen aus dem offenen Vorgang
  // open run: device, slot, program and start are fixed; current and remark come from the open run
  for (const id of ["hv_geraet", "hv_kanal", "hv_prog", "hv_start", "hv_ohne_start", "hv_i", "hv_bem"]) document.getElementById(id).disabled = !!offen;
  zeige("hv", true); zeige("hr", false); document.getElementById("hv").scrollIntoView(); }
function hvWerte(){ const av = document.getElementById("hv_aus_voll"), k = document.getElementById("hv_kanal").value;
  return {akku: NR, treiber: document.getElementById("hv_geraet").value, programm: document.getElementById("hv_prog").value,
    start: document.getElementById("hv_ohne_start").checked ? null : hZeitApi(document.getElementById("hv_start").value),
    ende: hZeitApi(document.getElementById("hv_ende").value), kanal: k ? Number(k) : null,
    geladen_mah: hWert("hv_geladen"), entladen_mah: document.getElementById("hv_entladen").disabled ? null : hWert("hv_entladen"),
    aus_voll: av.disabled ? null : av.checked, spannung_v: hWert("hv_u"), strom_a: hWert("hv_i"), bemerkung: document.getElementById("hv_bem").value.trim()}; }
async function hvSenden(k, bestaetigt){ await gesperrt(k, async () => { const w = hvWerte(), oid = HOFFEN_ID;
  if (oid) { const o = HOFFEN.find(x => x.id === oid) || {}; w.treiber = o.treiber || ""; w.programm = o.programm; w.start = o.start || null; w.kanal = o.kanal || null; w.strom_a = o.strom_a; w.bemerkung = o.bemerkung || ""; }
  try {
    if (!bestaetigt) { const p = await api("hand/vorgang", Object.assign({}, w, {nur_pruefen: true}));
      if ((p.warnungen || []).length) { hWarnen("hv_warn", p.warnungen, kk => hvSenden(kk, true)); return; } }
    if (oid) await api("hand/offen_beenden", {id: oid, ende: w.ende, geladen_mah: w.geladen_mah, entladen_mah: w.entladen_mah, aus_voll: w.aus_voll, spannung_v: w.spannung_v});
    else await api("hand/vorgang", w);
    HOFFEN_ID = null; zeige("hv", false); hMeld("h_m", t("detail.gespeichert"), 1); await neuLaden(); await handLaden();
  } catch(x) { hMeld("hv_m", x.message); } }); }
// ---- Innenwiderstand von Hand / Ri by hand
function hrVerpol(){ const s = document.getElementById("hr_geraet").value, g = hG(s), e = document.getElementById("hr_verpol");
  const v = g ? g.verpol_ri : {text: t("c_hand094.ri_verpol_unbelegt"), deutlich: true};
  e.textContent = v.text || ""; e.className = "hverpol " + (v.deutlich ? "deutlich" : "mild"); }
function hrOeffnen(){ zeige("hr_warn", false); hMeld("hr_m", "");
  document.getElementById("hr_geraet").innerHTML = hGeraeteOptionen(true);
  document.getElementById("hr_lz").innerHTML = HLZ.map(z => '<option value="' + hAttr(z) + '">' + esc(t("c_hand094." + "lz_" + z)) + "</option>").join("");
  document.getElementById("hr_lz").value = "unbekannt";
  for (const id of ["hr_mohm", "hr_strom", "hr_temp", "hr_bem"]) document.getElementById(id).value = "";
  document.getElementById("hr_zeit").value = hJetzt(); hrVerpol(); zeige("hr", true); zeige("hv", false); HOFFEN_ID = null; document.getElementById("hr").scrollIntoView(); }
async function hrSenden(k, bestaetigt){ await gesperrt(k, async () => { const m = hWert("hr_mohm");
  const w = {akku: NR, mohm: m === null ? null : Math.round(m * 10) / 10, treiber: document.getElementById("hr_geraet").value, strom_a: hWert("hr_strom"),
    ladezustand: document.getElementById("hr_lz").value, temp_c: hWert("hr_temp"), zeit: hZeitApi(document.getElementById("hr_zeit").value), bemerkung: document.getElementById("hr_bem").value.trim()};
  try {
    if (!bestaetigt) { const p = await api("hand/ri", Object.assign({}, w, {nur_pruefen: true}));
      if ((p.warnungen || []).length) { hWarnen("hr_warn", p.warnungen, kk => hrSenden(kk, true)); return; } }
    const r = await api("hand/ri", w);
    zeige("hr", false); hMeld("h_m", t("w_hand094.ri_gespeichert", {wert: z(r.mohm, 1)}), 1); await neuLaden(); await handLaden();
  } catch(x) { hMeld("hr_m", x.message); } }); }
async function hrLoeschen(k, id){ const r = (HRI || []).find(x => x.id === id); if (!r) return;
  if (!confirm(t("w_hand094.ri_loeschen_frage", {wert: z(r.mohm, 1), zeit: zeit(r.zeit)}))) return;
  await gesperrt(k, async () => { try { await api("hand/ri_loeschen", {id: id}); hMeld("h_m", t("w_hand094.ri_geloescht"), 1); await neuLaden(); await handLaden(); } catch(x) { hMeld("h_m", x.message); } }); }
let HRI = [];
function hRiZeigen(d){ HRI = d.ri || []; const a = d.anstieg;
  document.getElementById("h_ri_anstieg").textContent = a ? t("c_hand094.html_ri_anstieg", {erster: z(a.erster_mohm, 1), aktuell: z(a.aktuell_mohm, 1), prozent: z(a.prozent, 1), anzahl: a.anzahl}) : "";
  const tb = document.getElementById("h_ri"); if (!HRI.length) { tb.innerHTML = '<tr><td class="klein">' + esc(t("w_hand094.keine_ri")) + "</td></tr>"; return; }
  tb.innerHTML = "<tr><th>" + esc(t("w_hand094.sp_zeit")) + "</th><th>" + esc(t("c_hand094.f_ri_feld")) + "</th><th>" + esc(t("c_hand094.f_ladezustand_feld")) + "</th><th>" + esc(t("c_hand094.f_impulsstrom_feld")) + "</th><th>" + esc(t("c_hand094.f_temp_feld")) + "</th><th>" + esc(t("w_hand094.sp_geraet")) + "</th><th>" + esc(t("c_hand094.f_bemerkung_feld")) + "</th><th></th></tr>" +
    HRI.slice().reverse().map(r => "<tr><td>" + esc(zeit(r.zeit)) + "</td><td><b>" + esc(z(r.mohm, 1)) + " mΩ</b></td><td>" + esc(r.ladezustand_text) + "</td><td>" + (r.strom_a == null ? "–" : esc(z(r.strom_a, 2)) + " A") + "</td><td>" + (r.temp_c == null ? "–" : esc(z(r.temp_c, 1)) + " °C") + "</td><td>" + esc(r.geraet_name || (hG(r.treiber) || {}).name || "–") + "</td><td>" + esc(r.bemerkung) + "</td><td>" +
      (HDARF ? '<button class="gefahr" onclick="hrLoeschen(this, ' + Number(r.id) + ')">' + esc(t("knopf.loeschen")) + "</button>" : "") + "</td></tr>").join(""); }
// ---- offene Handvorgänge / open manual runs
function hOffenZeigen(){ const e = document.getElementById("h_offen");
  if (!HOFFEN.length) { e.innerHTML = '<p class="klein">' + esc(t("w_hand094.offen_keine")) + "</p>"; return; }
  e.innerHTML = HOFFEN.map(o => '<div class="karte"><p>' + esc(t("c_hand094.offen_zeile", {akku: o.nummer, geraet: (hG(o.treiber) || {}).name || "–", programm: hProgName(o.treiber, o.programm), start: zeit(o.start) || "–", erwartet: zeit(o.erwartet) || "–"})) + "</p>" +
    (HDARF ? '<p class="knoepfe"><button class="gross primaer" onclick="hOffenErgebnis(' + Number(o.id) + ')">' + esc(t("c_hand094.knopf_ergebnis")) + '</button><button class="gross" onclick="hOffenVerwerfen(this, ' + Number(o.id) + ')">' + esc(t("c_hand094.knopf_verwerfen")) + "</button></p>" : "") + "</div>").join(""); }
function hOffenErgebnis(id){ const o = HOFFEN.find(x => x.id === id); if (o) hvOeffnen(o); }
async function hOffenVerwerfen(k, id){ if (!confirm(t("c_hand094.verwerfen_frage"))) return;
  await gesperrt(k, async () => { try { await api("hand/offen_beenden", {id: id, verwerfen: true}); hMeld("h_m", t("w_hand094.offen_verworfen"), 1); await handLaden(); } catch(x) { hMeld("h_m", x.message); } }); }
// ---- Ladelotse ohne Steuerung / pilot without control
function hlGeraete(){ const sel = document.getElementById("hl_geraet"), alt = sel.value;
  sel.innerHTML = HG.filter(g => HE.includes(g.schluessel) && !g.angebunden).map(g => '<option value="' + hAttr(g.schluessel) + '">' + esc(g.name) + "</option>").join("");
  if (alt && [...sel.options].some(o => o.value === alt)) sel.value = alt;
  document.getElementById("hl_eigene").innerHTML = HG.filter(g => g.ohne_protokoll).map(g => '<label class="haken"><input type="checkbox" data-g="' + hAttr(g.schluessel) + '"' + (HE.includes(g.schluessel) ? " checked" : "") + ' onchange="hlEigen(this)"><span>' + esc(g.name) + "</span></label>").join(""); }
async function hlEigen(c){ try { const r = await api("hand/eigene", {treiber: c.dataset.g, eigen: c.checked}); HE = r.handgeraete || []; hlGeraete(); hlZeigen(); }
  catch(x) { c.checked = !c.checked; hMeld("hl_m", x.message); } }
function hlOeffnen(){ hMeld("hl_m", ""); hlGeraete();
  document.getElementById("hl_zweck").innerHTML = ["voll", "leer_voll", "messen", "lagern"].map(z_ => '<option value="' + z_ + '">' + esc(t("c_lotse." + "zweck_" + z_)) + "</option>").join("");
  hKanaele("hl_kanal", hG(document.getElementById("hl_geraet").value), ""); zeige("hl", true); document.getElementById("hl").scrollIntoView(); hlZeigen(); }
async function hlZeigen(){ const tr = document.getElementById("hl_geraet").value, e = document.getElementById("hl_text"); HLV = null;
  const an = x => { document.getElementById("hl_start").disabled = !x; document.getElementById("hl_ende").disabled = !x; };
  if (!tr) { e.innerHTML = "<p>" + esc(t("c_hand094.keine_eigenen")) + "</p>"; an(false); return; }
  const k = document.getElementById("hl_kanal"), g = hG(tr); if (k.options.length - 1 !== Math.max(1, Number((g && g.kanaele) || 8))) hKanaele("hl_kanal", g, k.value);
  try { const v = await api("hand/lotse?akku=" + encodeURIComponent(NR) + "&treiber=" + encodeURIComponent(tr) + "&zweck=" + encodeURIComponent(document.getElementById("hl_zweck").value) + (k.value ? "&kanal=" + k.value : ""));
    if (!v.ok) { e.innerHTML = "<p>" + esc(v.grund || "") + "</p>"; an(false); return; }
    HLV = v; e.innerHTML = '<p class="heinst">' + esc(v.einstellen) + "</p><p>" + esc(t("c_hand094.lotse_dauer", {dauer: v.dauer_text || "–"})) + "</p>" + (v.hinweise || []).map(h => '<p class="klein g2">' + esc(h) + "</p>").join(""); an(true);
  } catch(x) { e.innerHTML = '<p class="fehler">' + esc(x.message) + "</p>"; an(false); } }
async function hlGestartet(k){ if (!HLV) return; await gesperrt(k, async () => { const kn = document.getElementById("hl_kanal").value;
  try { await api("hand/offen_anlegen", {akku: NR, treiber: document.getElementById("hl_geraet").value, programm: HLV.programm, kanal: kn ? Number(kn) : null,
      dauer_min: HLV.dauer_s ? HLV.dauer_s / 60 : null, erinnern: document.getElementById("hl_erinnern").checked, strom_a: HLV.ilad});
    hMeld("hl_m", t("w_hand094.offen_gemerkt"), 1); await handLaden(); } catch(x) { hMeld("hl_m", x.message); } }); }
function hlBeendet(){ if (!HLV) return; const tr = document.getElementById("hl_geraet").value, kn = document.getElementById("hl_kanal").value, pr = HLV.programm;
  hvOeffnen(); const sel = document.getElementById("hv_geraet"); sel.value = tr; hvGeraet(); document.getElementById("hv_prog").value = pr; hvProgramm(); document.getElementById("hv_kanal").value = kn; }
// ---- Laden / load
async function handLaden(){ HDARF = !!(D && D.darf_aendern); zeige("h_knoepfe", HDARF);
  try { if (!HG.length) { const g = await api("hand/geraete"); HG = g.geraete || []; HLZ = g.ladezustaende || []; }
    const e = await api("hand/eigene"); HE = e.handgeraete || [];
    const o = await api("hand/offen?akku=" + encodeURIComponent(NR)); HOFFEN = o.offen || []; hOffenZeigen();
    hRiZeigen(await api("hand/ri?akku=" + encodeURIComponent(NR)));
    if (location.hash === "#hand_lotse" && HDARF && document.getElementById("hl").hidden) hlOeffnen();
  } catch(x) { hMeld("h_m", x.message); } }
"""


AKKU = seitenkopf("nav.akkus", r"""
main{max-width:1100px;margin:0 auto}
.raster{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:0 var(--abstand-g)}
dl.felder{display:grid;grid-template-columns:max-content 1fr;gap:4px 14px;margin:0}dl.felder dt{color:var(--leise)}dl.felder dd{margin:0}
.gross{font-size:26px;font-weight:600}.marke{display:inline-block;font-size:12px;border:1px solid var(--rand);border-radius:8px;padding:0 6px;margin-left:4px;color:var(--leise)}
svg.kurve{width:100%;height:auto;background:var(--karte);border:1px solid var(--rand);border-radius:6px}svg text{fill:var(--leise)}
svg.mini{width:100%;height:70px;background:var(--karte);border:1px solid var(--rand);border-radius:4px}
.knoepfe{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.knoepfe a{text-decoration:none}
.legende span{margin-right:12px}.legende i{display:inline-block;width:18px;height:3px;vertical-align:middle;margin-right:4px}
#vorg td{white-space:nowrap}#vorg tr.wahl td{background:#0001}
""" + HAND_STIL) + r"""<body data-titel="nav.akkus">
""" + kopf("akkus", "nav.akkus", "/hilfe#akkus") + r"""
<main>
""" + ANMELDEKARTE + r"""
<div id="nicht" class="karte" hidden><p class="fehler" id="nicht_text"></p><p><a href="/akkus" data-t="w_akku.zur_liste"></a></p></div>
<div id="inhalt" hidden>
<div class="karte"><p class="klein"><a href="/akkus" data-t="w_akku.zur_liste"></a></p>
<h2 id="titel" class="gross"></h2><p id="untertitel"></p>
<div class="knoepfe"><a id="l_lotse" href="/lotse"><button class="primaer" data-t="knopf.ladelotse"></button></a>
<a id="l_ausw" href="/auswertung"><button data-t="nav.auswertung"></button></a>
<button onclick="bericht(this)" data-t="knopf.pruefprotokoll"></button>
<span id="k_druck" hidden class="knoepfe"><select id="druckerwahl" onchange="etDruckerMerken(this)"></select><button onclick="etikett(this)" data-t="knopf.etikett_nachdrucken"></button></span>
<button id="k_bearb" hidden onclick="bearbeitenZeigen()" data-t="knopf.bearbeiten"></button></div><p id="k_m"></p></div>

<div class="karte" id="bearb" hidden><h2 id="bearb_titel"></h2>
<label for="e_bez" data-t="liste.name"></label><input id="e_bez" style="width:100%">
<label for="e_ort" data-t="detail.einsatzort"></label><input id="e_ort" list="orte" style="width:100%" placeholder="" data-tp="einsatzort.beispiel">
<div class="zeile"><div style="flex:1;min-width:160px"><label for="e_herkunft" data-t="detail.herkunft"></label><input id="e_herkunft" style="width:100%"></div>
<div style="flex:1;min-width:160px"><label for="e_haendler" data-t="detail.haendler"></label><input id="e_haendler" style="width:100%"></div></div>
<div class="zeile"><div style="flex:1;min-width:160px"><label for="e_kauf" data-t="detail.kaufdatum"></label><input id="e_kauf" type="date" style="width:100%"></div>
<div style="flex:1;min-width:160px"><label for="e_preis" data-t="w_akku.preis"></label><input id="e_preis" inputmode="decimal" style="width:100%"></div></div>
<label for="e_flachkopf" data-t="flachkopf.feld"></label><select id="e_flachkopf" style="width:100%"></select><p class="klein" data-t="flachkopf.akku_tip"></p>
<label for="e_notiz" data-t="detail.notiz"></label><textarea id="e_notiz"></textarea>
<p class="zeile"><button onclick="zeige('bearb', false)" data-t="knopf.abbrechen"></button><button class="primaer" onclick="speichern(this)" data-t="knopf.speichern"></button></p><p id="e_m"></p></div>

<div class="raster">
<div class="karte"><h2 data-t="detail.zustand"></h2><div id="zustand"></div></div>
<div class="karte"><h2 data-t="detail.stammdaten"></h2><dl class="felder" id="stamm"></dl></div>
</div>
<div class="karte"><h2 data-t="detail.kurve"></h2><div id="kurve"></div></div>
<div class="raster">
<div class="karte"><h2 data-t="detail.erinnerungen"></h2><div id="erinn"></div></div>
<div class="karte"><h2 data-t="detail.einsatz"></h2><div id="einsatz"></div>
<div id="ort_form" hidden><label for="ort_neu" data-t="einsatzort.aendern"></label>
<div class="zeile"><input id="ort_neu" list="orte" style="flex:1;min-width:200px" placeholder="" data-tp="einsatzort.beispiel"><datalist id="orte"></datalist>
<button onclick="ortSetzen(this, '')" data-t="einsatzort.entfernen"></button><button class="primaer" onclick="ortSetzen(this)" data-t="knopf.speichern"></button></div>
<p class="klein" data-t="einsatzort.vorschlaege"></p><p id="o_m"></p></div></div>
</div>
<div class="karte"><h2 data-t="detail.vorgaenge"></h2><div class="tabwrap" style="overflow-x:auto"><table id="vorg"></table></div></div>
""" + HAND_KARTE + r"""</div>
</main>
""" + _skript(r"""
const SEITENNAME = "begriffe.akku";
let NR = new URLSearchParams(location.search).get("nr") || "", D = null, KV = null;
""", ANMELDEKARTE_JS, r"""
function feld(k, w){ return (w === null || w === undefined || w === "") ? "" : "<dt>" + esc(t(k)) + "</dt><dd>" + w + "</dd>"; }
function alter(j){ if (j === null || j === undefined) return ""; return j < 1 ? t("liste.monate", {monate: Math.max(0, Math.round(j * 12))}) : t("liste.jahre", {jahre: z(j, 1)}); }
function mini(werte, einheit, n){ if (!werte.length) return ""; const B = 300, H = 70; const ys = werte.map(w => w[1]);
  let lo = Math.min(...ys), hi = Math.max(...ys); if (hi - lo < 1e-6) { hi += 0.5 * (Math.abs(hi) || 1) * 0.1; lo -= 0.5 * (Math.abs(lo) || 1) * 0.1; }
  const fx = i => werte.length < 2 ? B / 2 : 6 + i / (werte.length - 1) * (B - 12), fy = v => H - 8 - (v - lo) / (hi - lo) * (H - 22);
  const pts = werte.map((w, i) => fx(i).toFixed(1) + "," + fy(w[1]).toFixed(1)).join(" ");
  return '<svg class="mini" viewBox="0 0 ' + B + ' ' + H + '" preserveAspectRatio="none"><polyline fill="none" stroke-width="2" style="stroke:var(--k-u)" points="' + pts + '"/>' +
    werte.map((w, i) => '<circle r="2.5" cx="' + fx(i).toFixed(1) + '" cy="' + fy(w[1]).toFixed(1) + '" style="fill:var(--k-u)"><title>' + esc(datum(w[0])) + ": " + esc(z(w[1], n)) + " " + einheit + "</title></circle>").join("") +
    '<text x="4" y="11" font-size="10">' + esc(z(hi, n)) + " " + einheit + '</text><text x="4" y="' + (H - 1) + '" font-size="10">' + esc(z(lo, n)) + " " + einheit + "</text></svg>"; }
function zeichnen(){ const s = D.stamm, zu = D.zustand || {}, g = zu.gesundheit || {};
  NR = s.nummer || NR; document.getElementById("titel").textContent = t("detail.titel", {nummer: NR}) + (s.bezeichnung ? " · " + s.bezeichnung : "");
  document.title = t("detail.titel", {nummer: NR}) + " – " + t("begriffe.programmname");
  const gk = g.keine_daten ? "gx" : "g" + Number(g.stufe || 0);
  let u = '<span class="' + gk + '"><b>' + esc(SYM[gk] || "") + " " + esc(g.wort || (g.keine_daten ? t("gesundheit.keine_daten") : "")) + "</b></span>";
  if (s.flachkopf) u += '<span class="marke" title="' + esc(t("flachkopf.marke_tip")) + '">' + esc(t("flachkopf.marke")) + "</span>";   // Mac-App 0.9.3
  if (s.gast) u += '<span class="marke">' + esc(t("liste.gast")) + (s.besitzer ? ": " + esc(s.besitzer) : "") + "</span>";
  if (s.ausgemustert) u += '<span class="marke">' + esc(t("liste.ausgemustert")) + (s.ausgemustert_seit ? " " + esc(t("detail.seit", {datum: datum(s.ausgemustert_seit)})) : "") + (s.ausgemustert_grund ? " – " + esc(s.ausgemustert_grund) : "") + "</span>";
  const ig = D.im_geraet; if (ig) u += " " + (ig.art === "ladegeraet" ? zustandBadge(ig.statuscode, t("liste.im_ladegeraet", {ort: ig.geraet + " K" + ig.kanal})) : '<span class="marke">' + esc(t("liste.im_einsatzgeraet", {geraet: ig.geraet})) + "</span>");
  if (D.faellig) u += ' <span class="' + esc(D.faellig.art) + '">' + esc(datum(D.faellig.datum)) + " " + esc(D.faellig.text || "") + "</span>";
  document.getElementById("untertitel").innerHTML = u;
  document.getElementById("l_lotse").href = "/lotse?akku=" + encodeURIComponent(NR);
  document.getElementById("l_ausw").href = "/auswertung?akku=" + encodeURIComponent(NR);
  zeige("k_bearb", !!D.darf_aendern); zeige("k_druck", !!D.darf_drucken); zeige("ort_form", !!D.darf_aendern);
  document.getElementById("orte").innerHTML = (D.einsatzorte || []).map(o => '<option value="' + esc(o) + '">').join("");
  // Stammdaten / basic data
  document.getElementById("stamm").innerHTML = feld("detail.akkutyp", esc(s.akkutyp)) + feld("detail.hersteller", esc([s.hersteller, s.typbez].filter(x => x).join(" "))) + feld("detail.chemie", esc(s.chemie)) +
    feld("detail.zellen", esc(s.zellen)) + feld("detail.nennspannung", s.nennspannung_v ? esc(z(s.nennspannung_v, 2)) + " V" : "") + feld("detail.nennkapazitaet", s.cnenn_ah ? esc(z(s.cnenn_ah, 3)) + " Ah" : "") +
    feld("w_akku.stroeme", (s.ilad_a || s.ientl_a) ? esc(t("w_akku.laden_entladen", {laden: z(s.ilad_a, 3), entladen: z(s.ientl_a, 3)})) : "") + feld("detail.bauform", esc(s.bauform)) +
    feld("flachkopf.feld", s.flachkopf ? esc(t("flachkopf.merkmal")) + (s.flachkopf_akku == null ? ' <span class="klein">(' + esc(t("flachkopf.vom_typ")) + ")</span>" : "") : "") +
    feld("detail.kaufdatum", esc(s.kaufdatum)) + feld("detail.haendler", esc(s.haendler)) + feld("w_akku.preis", s.preis ? esc(z(s.preis, 2)) : "") + feld("detail.herkunft", esc(s.herkunft)) +
    feld("quellen.datenblatt", quellLinks(s.quelle_url, s.quelle_archiv, s.quelle_text, s.quelle_hinweis)) +
    feld("detail.angelegt", esc(datum(s.angelegt))) + feld("detail.besitzer", esc(s.besitzer)) + feld("detail.notiz", esc(s.notiz).replace(/\n/g, "<br>"));
  // Zustand / condition
  let h = '<dl class="felder">' + feld("detail.kapazitaet_gemessen", zu.kapazitaet_gemessen_ah ? "<b>" + esc(z(zu.kapazitaet_gemessen_ah, 3)) + " Ah</b>" + (zu.zustand_prozent != null ? " · " + '<span class="' + gk + '">' + esc(t("detail.prozent_nenn", {prozent: zu.zustand_prozent})) + "</span>" : "") : "–") +
    feld("detail.ri", zu.ri_mohm ? esc(z(zu.ri_mohm, 0)) + " mΩ" : "–") + feld("detail.zyklen", zu.zyklen == null ? "–" : esc(zu.zyklen)) + feld("detail.alter", esc(alter(zu.alter_jahre)) || "–") +
    feld("detail.bewertung", '<span class="' + gk + '">' + esc(SYM[gk] || "") + " " + esc(g.wort || t("gesundheit.keine_daten")) + "</span>") + "</dl>";
  if ((g.befunde || []).length) h += "<h3>" + esc(t("detail.befunde")) + "</h3><ul>" + g.befunde.map(b => '<li class="g' + Number(b.stufe || 0) + '">' + esc(b.text) + "</li>").join("") + "</ul>";
  if ((g.empfehlung || []).length) h += "<h3>" + esc(t("detail.empfehlung")) + "</h3><ul>" + g.empfehlung.map(e => "<li>" + esc(e) + "</li>").join("") + "</ul>";
  if ((g.kapazitaeten || []).length) h += '<p class="klein">' + esc(t("w_akku.kapazitaet_verlauf")) + "</p>" + mini(g.kapazitaeten.map(k => [k.datum, k.ah]), "Ah", 2);
  if ((g.ri || []).length) h += '<p class="klein">' + esc(t("detail.ri_verlauf")) + "</p>" + mini(g.ri.map(k => [k.datum, k.mohm]), "mΩ", 0);
  document.getElementById("zustand").innerHTML = h;
  // Erinnerungen / reminders – Mac-App 0.9.1: Datum nur, wenn der Text es nicht schon nennt / date only if the text lacks it
  const er = D.erinnerungen || [];
  document.getElementById("erinn").innerHTML = er.length ? "<table>" + er.map(e => '<tr><td class="' + esc(e.art) + '"><b>' + esc(e.name || e.aufgabe) + "</b></td><td>" + (e.text ? "" : esc(zeit(e.faellig))) + '</td><td class="klein">' + esc(e.text || "") + (e.grund ? " – " + esc(e.grund) : "") + "</td></tr>").join("") + "</table>" : '<p class="klein">' + esc(t("detail.keine_erinnerungen")) + "</p>";
  // Einsatz / use
  let ei = '<dl class="felder">' + feld("detail.einsatzort", s.einsatzort ? "<b>" + esc(s.einsatzort) + "</b>" : '<span class="klein">' + esc(t("einsatzort.kein_ort")) + "</span>") + feld("detail.einsatzgeraet", esc(D.einsatzgeraet || "")) + "</dl>";
  if ((D.einsatz || []).length) ei += "<table><tr><th>" + esc(t("detail.einsatzgeraet")) + "</th><th>" + esc(t("w_akku.standort")) + "</th><th>" + esc(t("w_akku.von")) + "</th><th>" + esc(t("w_akku.bis")) + "</th></tr>" + D.einsatz.map(e => "<tr><td>" + esc(e.geraet) + "</td><td>" + esc(e.standort) + "</td><td>" + esc(datum(e.von)) + "</td><td>" + esc(datum(e.bis) || "–") + "</td></tr>").join("") + "</table>";
  document.getElementById("einsatz").innerHTML = ei; document.getElementById("ort_neu").value = s.einsatzort || "";
  // Vorgänge / processes – Mac-App 0.9.1: mit Hinweis „vorzeitig voll – Innenwiderstand hoch“ / with early-full hint
  const vg = D.vorgaenge || [];
  document.getElementById("vorg").innerHTML = vg.length ? "<tr><th>" + esc(t("detail.v_ende")) + "</th><th>" + esc(t("detail.v_programm")) + "</th><th>" + esc(t("detail.v_kanal")) + "</th><th>" + esc(t("detail.v_geladen")) + "</th><th>" + esc(t("detail.v_entladen")) + "</th><th>" + esc(t("detail.v_ergebnis")) + "</th><th></th></tr>" +
    vg.map(v => '<tr id="v' + v.id + '"><td>' + esc(zeit(v.ende || v.start)) + "</td><td>" + esc(v.programm_neutral || v.programm) + "</td><td>" + esc(v.kanal == null ? "" : v.kanal) + "</td><td>" + (v.geladen_ah ? esc(z(v.geladen_ah, 3)) + " Ah" : "–") + "</td><td>" + (v.entladen_ah ? esc(z(v.entladen_ah, 3)) + " Ah" : "–") + "</td><td>" + esc(v.ergebnis) + (v.hinweis ? '<br><span class="klein g2">' + esc(v.hinweis) + "</span>" : "") + "</td><td>" + (v.kurve ? '<button onclick="kurve(' + v.id + ')" data-t="w_akku.kurve_zeigen">' + esc(t("w_akku.kurve_zeigen")) + "</button>" : "") + "</td></tr>").join("") : '<tr><td class="klein">' + esc(t("detail.keine_vorgaenge")) + "</td></tr>"; }
async function kurve(vid){ const e = document.getElementById("kurve");
  for (const r of document.querySelectorAll("#vorg tr")) r.classList.toggle("wahl", r.id === "v" + vid);
  let d; try { d = await api("akkus/" + nrPfad(NR) + "/kurve" + (vid ? "?vorgang=" + vid : "")); } catch(x) { e.innerHTML = '<p class="fehler">' + esc(x.message) + "</p>"; return; }
  const p = d.punkte || []; if (!d.vorhanden || p.length < 2) { e.innerHTML = '<p class="klein">' + esc(t("detail.keine_kurve")) + "</p>"; return; }
  const v = (D.vorgaenge || []).find(x => String(x.id) === String(d.vorgang));
  const B = 900, H = 300, L0 = 52, R0 = 52, O = 12, U0 = 28;
  const t1 = Math.max(p[p.length - 1][0], 1), us = p.map(x => x[1]), is = p.map(x => x[2]);
  // Mac-App 0.9.1: Spannungsachse aus der API (ohne Leerlauf-/Abklemmspitzen), Werte außerhalb an den Rand
  // geklemmt / voltage axis from the API (without no-load spikes), values outside clamped to the edge
  const A = d.achse || null;
  let u0 = A ? A.u_min : Math.min(...us), u1 = A ? A.u_max : Math.max(...us); if (u1 - u0 < 0.01) { u1 += 0.05; u0 -= 0.05; }
  let i0 = Math.min(0, ...is), i1 = Math.max(0, ...is); if (i1 - i0 < 0.01) { i1 += 0.05; i0 -= 0.05; }
  const fx = s => L0 + s / t1 * (B - L0 - R0), fu = x => H - U0 - (Math.min(u1, Math.max(u0, x)) - u0) / (u1 - u0) * (H - U0 - O), fi = x => H - U0 - (x - i0) / (i1 - i0) * (H - U0 - O);
  let s = '<svg class="kurve" viewBox="0 0 ' + B + " " + H + '">';
  for (let k = 0; k <= 4; k++) { const y = O + (H - U0 - O) * k / 4; s += '<line x1="' + L0 + '" x2="' + (B - R0) + '" y1="' + y + '" y2="' + y + '" style="stroke:var(--rand)"/>';
    s += '<text x="' + (L0 - 4) + '" y="' + (y + 4) + '" font-size="11" text-anchor="end" style="fill:var(--k-u)">' + z(u1 - (u1 - u0) * k / 4, 2) + "</text>";
    s += '<text x="' + (B - R0 + 4) + '" y="' + (y + 4) + '" font-size="11" style="fill:var(--k-i)">' + z(i1 - (i1 - i0) * k / 4, 2) + "</text>"; }
  const inMin = t1 < 7200;
  for (let k = 0; k <= 6; k++) { const sx = t1 * k / 6; s += '<text x="' + fx(sx) + '" y="' + (H - 8) + '" font-size="11" text-anchor="middle">' + (inMin ? Math.round(sx / 60) + " min" : z(sx / 3600, 1) + " h") + "</text>"; }
  s += '<polyline fill="none" stroke-width="2" style="stroke:var(--k-i)" points="' + p.map(x => fx(x[0]).toFixed(1) + "," + fi(x[2]).toFixed(1)).join(" ") + '"/>';
  s += '<polyline fill="none" stroke-width="2" style="stroke:var(--k-u)" points="' + p.map(x => fx(x[0]).toFixed(1) + "," + fu(x[1]).toFixed(1)).join(" ") + '"/></svg>';
  e.innerHTML = s + '<p class="legende klein"><span><i style="background:var(--k-u)"></i>' + esc(t("detail.spannung")) + " (V)</span><span><i style=\"background:var(--k-i)\"></i>" + esc(t("detail.strom")) + " (A)</span><span>" + esc(t("detail.zeit")) + (inMin ? " (min)" : " (h)") + "</span>" + (v ? " · " + esc(zeit(v.ende || v.start)) + " · " + esc(v.programm_neutral || v.programm) : "") + (A && A.n_last ? " · " + esc(t("c_webseiten.umax")) + " " + esc(z(A.umax, 3)) + " V" : "") + "</p>"; }
async function bericht(k){ await gesperrt(k, async () => { const m = document.getElementById("k_m"); m.className = "klein"; m.textContent = t("allgemein.laden");
  try { const r = await fetch("/api/v1/" + mitSprache("akkus/" + nrPfad(NR) + "/bericht"), {headers: {"authorization": "Bearer " + schluessel()}, cache: "no-store"});
    if (!r.ok) { let d = {}; try { d = await r.json(); } catch(e) {} throw new Error(d.meldung || d.fehler || ("HTTP " + r.status)); }
    const b = await r.blob(); const u = URL.createObjectURL(b); m.textContent = "";
    const w = window.open(u, "_blank"); if (!w) { m.innerHTML = '<a href="' + u + '" download="' + esc(t("w_akku.bericht_datei", {nummer: NR})) + '.pdf">' + esc(t("knopf.pruefprotokoll")) + "</a>"; }
  } catch(x) { m.className = "fehler"; m.textContent = x.message; } }); }
async function druckerLaden(){ try { const d = await api("drucker"), l = d.drucker || [];
  if (!l.length) { document.getElementById("k_druck").innerHTML = '<span class="klein">' + esc(t("w_start.kein_drucker")) + "</span>"; return; }
  document.getElementById("druckerwahl").innerHTML = etDruckerOptionen(d); } catch(e) { zeige("k_druck", false); } }
async function etikett(k){ await gesperrt(k, async () => { const s = document.getElementById("druckerwahl").value, m = document.getElementById("k_m"); if (!s) return;
  try { const r = await etikettApi({akkus: [NR], drucker: s}); m.className = r.ok === false ? "fehler" : "gut"; m.textContent = r.meldung || ""; } catch(x) { m.className = "fehler"; m.textContent = x.message; } }); }
function bearbeitenZeigen(){ const s = D.stamm; document.getElementById("bearb_titel").textContent = t("detail.bearbeiten_titel", {nummer: NR});
  document.getElementById("e_bez").value = s.bezeichnung || ""; document.getElementById("e_ort").value = s.einsatzort || ""; document.getElementById("e_herkunft").value = s.herkunft || "";
  document.getElementById("e_haendler").value = s.haendler || ""; document.getElementById("e_kauf").value = (s.kaufdatum || "").slice(0, 10); document.getElementById("e_preis").value = s.preis == null ? "" : z(s.preis, 2);
  document.getElementById("e_notiz").value = s.notiz || ""; document.getElementById("e_m").textContent = "";
  const fk = document.getElementById("e_flachkopf"), o = (v, x) => '<option value="' + v + '">' + esc(x) + "</option>";   // Mac-App 0.9.3
  fk.innerHTML = o("", t("flachkopf.erben", {wert: t(s.flachkopf_typ ? "flachkopf.ja" : "flachkopf.nein")})) + o("1", t("flachkopf.ja")) + o("0", t("flachkopf.nein"));
  fk.value = s.flachkopf_akku == null ? "" : String(s.flachkopf_akku); zeige("bearb", true); document.getElementById("bearb").scrollIntoView(); }
async function speichern(k){ await gesperrt(k, async () => { const m = document.getElementById("e_m");
  try { const r = await api("akkus/" + nrPfad(NR) + "/bearbeiten", {bezeichnung: document.getElementById("e_bez").value, einsatzort: document.getElementById("e_ort").value, herkunft: document.getElementById("e_herkunft").value,
      haendler: document.getElementById("e_haendler").value, kaufdatum: document.getElementById("e_kauf").value, preis: document.getElementById("e_preis").value, notiz: document.getElementById("e_notiz").value,
      flachkopf: document.getElementById("e_flachkopf").value});
    m.className = "gut"; m.textContent = r.meldung || t("detail.gespeichert"); await neuLaden(); setTimeout(() => zeige("bearb", false), 900);
  } catch(x) { m.className = "fehler"; m.textContent = x.message; } }); }
async function ortSetzen(k, wert){ await gesperrt(k, async () => { const m = document.getElementById("o_m"); const ort = wert === undefined ? document.getElementById("ort_neu").value.trim() : wert;
  try { const r = await api("akkus/" + nrPfad(NR) + "/einsatzort", {einsatzort: ort}); m.className = "gut"; m.textContent = r.meldung || t("einsatzort.geaendert"); await neuLaden(); }
  catch(x) { m.className = "fehler"; m.textContent = x.message; } }); }
async function neuLaden(){ D = await api("akkus/" + nrPfad(NR)); zeichnen(); }
async function start(){ if (!schluessel()) { zeige("anmeldung", true); return; }
  if (!NR) { document.getElementById("nicht_text").textContent = t("w_akku.keine_nummer"); zeige("nicht", true); return; }
  try { D = await api("akkus/" + nrPfad(NR)); } catch(e) { if (e.anmelden) { vergessen(); zeige("anmeldung", true); } else { document.getElementById("nicht_text").textContent = e.status === 404 ? t("w_akku.unbekannt", {nummer: NR}) : e.message; zeige("nicht", true); } return; }
  zeige("inhalt", true); zeichnen(); kurve(D.letzter_vorgang); if (D.darf_drucken) druckerLaden(); handLaden(); }
spracheLaden().then(start);
""", HAND_JS)


# --------------------------------------------------------------------------- Ladegeräte / chargers (0.9.2)
# Mac-App 0.9.2: Ladegeräte mit eigenem Namen, Aufstellort und Kanalnamen (Zeile 1 eigener Name · Aufstellort,
# Zeile 2 Hersteller · Typ · Firmware); Umbenennen mit Recht „steuern“ über POST /api/v1/geraete/<g>/name,
# Aufstellort mit Vorschlägen aus den bisherigen Orten (wie der Einsatzort der Akkus).
# Mac app 0.9.2: chargers with own name, location and channel names; renaming with the right "steuern" via
# POST /api/v1/geraete/<g>/name, location with suggestions from previous locations (like the batteries' place of use).
GERAETE = seitenkopf("geraetename.seite_titel", r"""
.gz2{color:var(--grau,#777)}
""") + r"""<body data-titel="geraetename.seite_titel">
""" + kopf("uebersicht", "geraetename.seite_titel", "/hilfe") + r"""
<main>
""" + ANMELDEKARTE + r"""
<div class="karte" id="k_ger" hidden><p class="klein" data-t="geraetename.seite_text"></p><div id="liste"></div></div>
<div class="karte" id="k_bearb" hidden><h2 data-t="geraetename.titel"></h2><p class="klein" id="b_kopf"></p>
<label for="b_name" data-t="geraetename.eigener_name"></label><input id="b_name" maxlength="40" style="width:100%" data-tp="geraetename.eigener_name_bsp">
<label for="b_ort" data-t="geraetename.aufstellort"></label><input id="b_ort" maxlength="40" list="orte" style="width:100%" data-tp="geraetename.aufstellort_bsp"><datalist id="orte"></datalist>
<div id="b_kanaele"></div><p class="klein" id="b_hinweis"></p>
<p><button class="primaer" id="b_ok" onclick="speichern(this)" data-t="knopf.speichern"></button> <button onclick="zeige('k_bearb', false)" data-t="knopf.abbrechen"></button></p><p id="b_m"></p></div>
</main>
""" + _skript(r"""
const SEITENNAME = "geraetename.seite_titel";
""", ANMELDEKARTE_JS, r"""
let D = null, G = null;
// Mac-App 0.9.2: Firmware-Hinweis (nur Hinweis + Herstellerlinks, nie ein Update) / firmware notice (never an update)
function fwHinweis(h){ if (!h || !h.text) return "";
  const lk = e => { if (!e) return ""; let s = esc(e.name || ""); if (e.link) s += ' – <a href="' + esc(e.link).replace(/"/g, "&quot;") + '" target="_blank" rel="noopener">' + esc(e.link) + '</a>';
    if (e.hinweis) s += " – " + esc(e.hinweis); return s; };
  const z = [esc(h.text)];
  if (h.art !== "neuer") [h.aenderungen, h.empfehlung, h.treiber_text].forEach(x => { if (x) z.push(esc(x)); });
  z.push(esc(h.update_text || ""));
  [["bezug", h.bezug], ["werkzeug", h.werkzeug], ["anleitung", h.anleitung]].forEach(([k, e]) => { if (e) z.push(esc(t("firmware_hinweis." + k)) + ": " + lk(e)); });
  if ((h.warnungen || []).length) z.push(esc(t("firmware_hinweis.warnungen")) + ": " + h.warnungen.map(esc).join(" · "));
  if (h.rat) z.push(esc(h.rat));
  return '<details class="klein"><summary>' + esc(t("firmware_hinweis.titel")) + " " + esc(h.zusatz || "") + '</summary>' + z.join("<br>") + '</details>'; }
// Mac-App 0.9.4: Warnhinweis, wenn die gemeldete Firmware nicht in „abgedeckt“ liegt (nur Hinweis, nichts gesperrt)
// 0.9.4: warning if the reported firmware is not covered by the driver (notice only, nothing blocked)
function fwAbdeckung(a){ if (!a || !a.text) return "";
  return '<div class="klein" style="color:#c60"><b>' + esc(t("c_fmt094.fw_titel")) + ':</b> ' + esc(a.text) + '</div>'; }
// Mac-App 0.9.4: Geräteinfo aus der Treiberdatei (Vertriebsnamen, Ausführungen, Firmware, Bezugsquellen)
// 0.9.4: device info from the driver file (sales names, versions, firmware, sources)
function geraeteinfoHtml(g, ti){ if (!g) return ""; let h = "";
  const lk = u => esc(u).replace(/"/g, "&quot;");
  if ((g.vertriebsnamen || []).length) h += '<b>' + esc(ti.vertriebsnamen || "") + '</b><ul>' + g.vertriebsnamen.map(v => '<li><b>' + esc(v.name) + '</b>' +
    ((v.hersteller || v.bestellnr) ? ' <span class="gz2">(' + esc([v.hersteller, v.bestellnr ? (ti.bestellnr || "") + " " + v.bestellnr : ""].filter(x => x).join(" · ")) + ')</span>' : '') +
    (v.quelle ? '<br><i>' + esc(v.quelle) + '</i>' : '') + '</li>').join("") + '</ul>';
  if ((g.ausfuehrungen || []).length) h += '<b>' + esc(ti.ausfuehrungen || "") + '</b><ul>' + g.ausfuehrungen.map(a => '<li><b>' + esc(a.name) + '</b>' +
    (a.bestellnr ? ' <span class="gz2">(' + esc((ti.bestellnr || "") + " " + a.bestellnr) + ')</span>' : '') + (a.anbindung_text ? ' – ' + esc(a.anbindung_text) : '') +
    (a.hinweis ? '<br><i>' + esc(a.hinweis) + '</i>' : '') + '</li>').join("") + '</ul>';
  const fw = g.firmware || {};
  if ((fw.bekannt || []).length || fw.abgedeckt) { h += '<b>' + esc(ti.firmware || "") + '</b>';
    if (fw.abgedeckt) h += '<div>' + esc(ti.abgedeckt || "") + ': ' + esc(fw.abgedeckt) + '</div>';
    if (fw.geprueft_text) h += '<div>' + esc(ti.geprueft || "") + ': ' + esc(fw.geprueft_text) + '</div>';
    if (fw.oem_hinweis) h += '<div><i>' + esc(fw.oem_hinweis) + '</i></div>';
    if (fw.eignung) h += '<div>' + esc(fw.eignung) + '</div>';
    if ((fw.bekannt || []).length) h += '<ul>' + fw.bekannt.map(v => '<li><b>' + esc(v.version) + '</b>' + (v.datum ? ' <span class="gz2">(' + esc(v.datum) + ')</span>' : '') +
      (v.neu ? ' – ' + esc(v.neu) : '') + (v.eignung ? ' <i>(' + esc(v.eignung) + ')</i>' : '') + (v.quelle ? '<br><i>' + esc(v.quelle) + '</i>' : '') + '</li>').join("") + '</ul>'; }
  if ((g.bezugsquellen || []).length) h += '<b>' + esc(ti.bezugsquellen || "") + '</b><ul>' + g.bezugsquellen.map(q => '<li><a href="' + lk(q.url) +
    '" target="_blank" rel="noopener noreferrer">' + esc(q.titel) + '</a> <span class="gz2">(' + esc(q.art_text) + ' · ' + esc(q.geprueft_text) + ')</span></li>').join("") + '</ul>';
  return h; }
// Mac-App 0.9.2: Unterlagen und Artikel je Gerät – erst beim Aufklappen vom eigenen Server geholt; die Links öffnen
// sich erst beim Anklicken. / documents and articles per device – fetched from the own server on expanding only.
function unterlagenKasten(g){ if (!g.treiber) return "";
  return '<details class="klein" ontoggle="unterlagenLaden(this)" data-treiber="' + esc(g.treiber).replace(/"/g, "&quot;") + '"><summary>' + esc(t("unterlagen.titel")) + '</summary><div>…</div></details>'; }
async function unterlagenLaden(el){ if (!el.open || el.dataset.geladen) return; el.dataset.geladen = "1"; const ziel = el.querySelector("div");
  try { const d = await api("unterlagen?treiber=" + encodeURIComponent(el.dataset.treiber));
    const eintrag = x => '<li><b>' + esc(x.titel) + '</b>' + (x.zusatz ? ' <span class="gz2">(' + esc(x.zusatz) + ')</span>' : '') +
      ((x.links || []).length ? '<br>' + x.links.map(l => '<a href="' + esc(l.url).replace(/"/g, "&quot;") + '" target="_blank" rel="noopener noreferrer">' + esc(l.text) + '</a>').join(" · ")
        : (x.hinweis ? '<br><i>' + esc(x.hinweis) + '</i>' : '')) + '</li>';
    let h = '<p>' + esc(d.erklaerung || "") + '</p>';
    if (!(d.dokumente || []).length && !(d.artikel || []).length) h += '<p><i>' + esc(d.keine || "") + '</i></p>';
    if ((d.dokumente || []).length) h += '<b>' + esc(d.dokumente_titel) + '</b><ul>' + d.dokumente.map(eintrag).join("") + '</ul>';
    if ((d.artikel || []).length) h += '<b>' + esc(d.artikel_titel) + '</b><ul>' + d.artikel.map(eintrag).join("") + '</ul>';
    h += geraeteinfoHtml(d.geraeteinfo, d.geraeteinfo_titel || {});
    ziel.innerHTML = h;
  } catch(e) { ziel.textContent = e.message; delete el.dataset.geladen; } }
async function start(){ if (!schluessel()) { zeige("anmeldung", true); return; } await laden(); }
async function laden(){ try { D = await api("geraete"); } catch(e) { if (e.anmelden) { vergessen(); zeige("anmeldung", true); } else document.getElementById("stand").textContent = e.message; return; }
  zeige("k_ger", true); const l = D.geraete || [];
  document.getElementById("orte").innerHTML = (D.orte || []).map(o => '<option value="' + esc(o).replace(/"/g, "&quot;") + '">').join("");
  document.getElementById("liste").innerHTML = l.map((g, i) => '<div class="karte" id="' + esc(g.id || g.merk_id || "") + '"><h2>' + esc(g.anzeige_zeile1 || g.name || g.modell) + '</h2>' +
    '<div class="klein gz2">' + esc(g.anzeige_zeile2 || g.modell || "") + '</div>' + fwHinweis(g.firmware_hinweis) + fwAbdeckung(g.firmware_abdeckung) + unterlagenKasten(g) +
    (Object.keys(g.kanalnamen || {}).length ? '<div class="klein">' + Object.entries(g.kanalnamen).map(([k, v]) => esc(t("geraetename.kanal_mit_name", {nr: k, name: v}))).join(" · ") + '</div>' : '') +
    (D.umbenennen ? '<p><button onclick="bearbeiten(' + i + ')">' + esc(t("geraetename.umbenennen")) + '</button></p>' : '') + '</div>').join("") || '<p class="klein">' + esc(t("geraetename.keine")) + '</p>';
  if (!D.umbenennen && l.length) document.getElementById("liste").insertAdjacentHTML("beforeend", '<p class="klein">' + esc(t("geraetename.recht_fehlt")) + '</p>');
  if (location.hash) { const e = document.getElementById(decodeURIComponent(location.hash.slice(1))); if (e) e.scrollIntoView(); } }
function bearbeiten(i){ G = D.geraete[i]; document.getElementById("b_kopf").textContent = (G.anzeige_zeile1 || G.name || "") + (G.anzeige_zeile2 ? " – " + G.anzeige_zeile2 : "");
  document.getElementById("b_name").value = G.anzeigename || ""; document.getElementById("b_ort").value = G.ort || "";
  const n = Math.max(Number(G.kanaele) || 0, ...Object.keys(G.kanalnamen || {}).map(Number)); let h = n ? '<label>' + esc(t("geraetename.kanalnamen")) + '</label>' : "";
  for (let k = 1; k <= n; k++) h += '<div class="zeile"><span style="min-width:7em">' + esc(t("geraetename.kanal", {nr: k})) + '</span><input class="b_kn" data-k="' + k + '" maxlength="40" value="' + esc((G.kanalnamen || {})[String(k)] || "").replace(/"/g, "&quot;") + '" placeholder="' + esc(t("geraetename.kanal_bsp")) + '"></div>';
  document.getElementById("b_kanaele").innerHTML = h; document.getElementById("b_hinweis").textContent = t("geraetename.hinweis", {max: D.max_laenge || 40});
  document.getElementById("b_m").textContent = ""; zeige("k_bearb", true); document.getElementById("k_bearb").scrollIntoView(); }
async function speichern(k){ await gesperrt(k, async () => { const m = document.getElementById("b_m"); const kn = {};
  document.querySelectorAll("input.b_kn").forEach(e => { kn[e.getAttribute("data-k")] = e.value; });
  try { const r = await api("geraete/" + encodeURIComponent(G.merk_id || G.id) + "/name", {anzeigename: document.getElementById("b_name").value, ort: document.getElementById("b_ort").value, kanalnamen: kn});
    m.className = "gut"; m.textContent = r.meldung || t("geraetename.gespeichert"); await laden(); setTimeout(() => zeige("k_bearb", false), 900);
  } catch(x) { m.className = "fehler"; m.textContent = x.message; } }); }
spracheLaden().then(start);
""")


# --------------------------------------------------------------------------- Zugänge / accesses (0.9.3)
# Mac-App 0.9.3: alle Zugänge für Verwalter (Recht „benutzer“): per Code gekoppelte Handys, Benutzer-Sitzungen,
# Zugriffe mit dem Token – je Eintrag entziehen/abmelden bzw. „Token neu erzeugen“ (mit Rückfrage). Jeder Benutzer
# sieht seine eigenen Sitzungen weiter auf /konto.
# 0.9.3: all accesses for administrators: code pairings, user sessions, token accesses – revoke / sign out per entry
# or "create new token" (with a question). Every user still sees his own sessions on /konto.
ZUGAENGE = seitenkopf("zugang.titel", r"""
td.knopf{text-align:right;white-space:nowrap}
""") + r"""<body data-titel="zugang.titel">
""" + kopf("konto", "zugang.titel", "/hilfe/einrichtung#benutzer") + r"""
<main>
""" + ANMELDEKARTE + r"""
<div class="karte" id="k_zug" hidden><h2 data-t="zugang.titel"></h2>
<p class="klein" data-t="zugang.einleitung"></p>
<div id="liste"></div><p id="z_hinweis" class="klein"></p>
<p class="knoepfe"><a href="/konto" data-t="nav.einstellungen_konto"></a><button class="gefahr rechts" onclick="tokenNeu(this)" data-t="zugang.token_neu_knopf"></button></p><p id="z_m"></p></div>
</main>
""" + _skript(ANMELDEKARTE_JS, r"""
const SEITENNAME = "c_webseiten.seite_zugaenge";
let Z = null;
function meld(tx, gut){ const e = document.getElementById("z_m"); e.textContent = tx; e.className = gut ? "gut" : "fehler"; }
function artText(x){ if (x.art === "kopplung") return t("zugang.art_kopplung");
  if (x.art === "token") return t("zugang.art_token") + (x.anzahl ? " (" + x.anzahl + "×)" : "");
  return t(x.gekoppelt ? "zugang.art_kopplung_benutzer" : "zugang.art_sitzung", {benutzer: x.benutzer}) + (x.ruht ? " – " + t("zugang.ruht") : ""); }
async function start(){ if (!schluessel()) { zeige("anmeldung", true); return; } await laden(); }
async function laden(){ try { Z = await api("zugaenge"); } catch(e) { if (e.anmelden) { vergessen(); zeige("anmeldung", true); } else { zeige("k_zug", true); meld(e.message); } return; }
  zeige("k_zug", true); const l = Z.zugaenge || [];
  document.getElementById("z_hinweis").textContent = Z.hinweis || "";
  document.getElementById("liste").innerHTML = l.length ? "<table><tr><th>" + esc(t("zugang.sp_name")) + "</th><th>" + esc(t("zugang.sp_art")) + "</th><th>" + esc(t("zugang.sp_adresse")) + "</th><th>" + esc(t("zugang.sp_angelegt")) + "</th><th>" + esc(t("zugang.sp_zuletzt")) + "</th><th></th></tr>"
    + l.map((x, i) => "<tr><td>" + esc(x.name) + (x.id === Z.eigene && x.art === "sitzung" ? " <b>(" + esc(t("web.dieses")) + ")</b>" : "") + "</td><td>" + esc(artText(x)) + "</td><td>" + esc(x.adresse || "") + "</td><td>" + esc(zeit(x.angelegt)) + "</td><td>" + esc(zeit(x.zuletzt)) + '</td><td class="knopf">'
      + (x.art === "token" ? '<button onclick="tokenNeu(this)">' + esc(t("zugang.token_neu_knopf")) + "</button>" : '<button onclick="entziehen(' + i + ')">' + esc(t("zugang.entziehen")) + "</button>") + "</td></tr>").join("") + "</table>"
    : "<p>" + esc(t("zugang.keine")) + "</p>"; }
async function entziehen(i){ const x = (Z.zugaenge || [])[i]; if (!x || !confirm(t("zugang.frage_entziehen", {name: x.name}))) return;
  try { const r = await api("zugaenge/entziehen", {art: x.art, id: x.id}); meld(r.meldung, 1); } catch(e) { if (e.anmelden) { location.reload(); return; } meld(e.message); } await laden(); }
async function tokenNeu(k){ if (!confirm(t("zugang.frage_token"))) return; await gesperrt(k, async () => {
  try { const r = await api("zugaenge/token_neu", {bestaetigt: true}); meld(r.meldung, 1); } catch(e) { meld(e.message); } await laden(); }); }
spracheLaden().then(start);
""")


# --------------------------------------------------------------------------- Mac-App 0.9.3: Rolle „Einfach“
# Startseite für Einfach-Benutzer (alle anderen Seiten leiten sie hierher um, siehe spracheLaden): Ladelotse groß in
# drei Schritten (scannen → einlegen → Start mit dem Programm des Lotsen), Kanalkacheln mit Ampel (Farbe UND Symbol UND
# Text), „Akku herausgenommen“, Etikett drucken, eigenes Konto (Sprache, Paßwort, Abmelden). Selbstaktualisierung alle
# fünf Sekunden. Texte und Ampel kommen vom Dienst (GET einfach/stand, einfach/vorschlag) – dieselben wie in der App.
# 0.9.3: start page for simple users (all other pages redirect them here, see spracheLaden): big pilot in three steps,
# channel tiles with a traffic light (colour AND symbol AND text), "battery removed", print label, own account.
# Refreshes every five seconds. Texts and traffic light come from the service – the same as in the app.
EINFACH = seitenkopf("w_einfach.titel", r"""
/* Mac-App 0.9.3: Kacheln im Rahmenstil des Programms (3-px-Rand in der Ampelfarbe, leicht getönt), Gruppen wie überall
   (Titel im Mac-Stil über dem Kasten, hier größer) / 0.9.3: tiles in the program's frame style (3 px border in the
   traffic-light colour, lightly tinted), groups as everywhere (Mac-style title above the box, larger here) */
.satz{font-size:22px;line-height:1.35}
.karte{margin-top:46px}
.karte>h2:first-child{font-size:20px;line-height:28px;margin-top:-50px}
.riesig{border-radius:14px;margin:6px 8px 6px 0}
#akku{font-size:24px;min-height:72px;flex:1;min-width:200px;border-radius:14px}
#video{width:100%;max-width:420px;display:none;border-radius:6px}
#ergebnis.gut,#ergebnis.fehler{display:block;padding:10px 14px;border-radius:10px;border:2px solid currentColor}
.raster{grid-template-columns:repeat(auto-fill,minmax(min(260px,100%),1fr))}
.kachel{padding:12px 16px}
.kachel .ktitel{font-size:17px;color:var(--leise)}
.kachel .ampel{font-size:24px;font-weight:700;margin:4px 0}
.kachel .sym{display:inline-block;min-width:1.3em;text-align:center}
.kachel .anw{font-size:18px;margin:6px 0}
.kachel .hinweis{font-weight:600}
.a-laeuft{--zf:var(--warnung);background:color-mix(in srgb,var(--warnung) 12%,var(--karte))}
.a-fertig{--zf:var(--gut);background:color-mix(in srgb,var(--gut) 14%,var(--karte))}
.a-problem{--zf:var(--fehler);background:color-mix(in srgb,var(--fehler) 12%,var(--karte))}
.a-frei,.a-aus{--zf:var(--gruppe-rand)}
.a-aus .ampel{color:var(--leise)}
.meld{font-size:18px;border-bottom:1px solid var(--rand);padding:8px 0}
#steuern_aus{border:2px solid var(--fehler)}
details.karte>summary:first-child{cursor:pointer;font-size:19px}
""") + r"""<body data-titel="w_einfach.titel">
""" + kopf_schlank("w_einfach.titel", (),
                   '<button onclick="vollbild()" title="" data-tt="web.vollbild">⛶</button>', lexikon=False) + r"""
<main>
""" + ANMELDEKARTE + r"""
<div id="inhalt" hidden>
<p id="steuern_aus" class="karte fehler" hidden></p>
<section class="karte" id="k_lotse"><h2 data-t="w_einfach.schritt1"></h2>
<div class="zeile"><input id="akku" placeholder="" data-tp="w_einfach.scan_platzhalter" autocomplete="off" onkeydown="if(event.key==='Enter')suchen()">
<button class="riesig primaer" onclick="suchen()" data-t="w_einfach.weiter"></button><button id="kamera" class="riesig" hidden onclick="kameraStart()" data-t="w_einfach.kamera" title="" data-tt="w_einfach.kamera_hinweis"></button></div>
<video id="video" playsinline muted></video><p id="a_text" class="satz"></p>
<div id="s2" hidden><h2 data-t="w_einfach.schritt2"></h2><p id="k_text" class="satz"></p><p id="k_fk" class="satz hinweis" hidden></p><p id="k_info" class="klein"></p>
<h2 id="s3titel" data-t="w_einfach.schritt3"></h2>
<button id="startknopf" class="riesig primaer" onclick="starten(this)">▶ <span data-t="w_einfach.start"></span></button><button id="wartenknopf" class="riesig" hidden onclick="warten(this)" data-t="w_einfach.warten"></button><button class="riesig" onclick="neu()" data-t="w_einfach.neu"></button></div>
<p id="ergebnis" class="satz" role="status" aria-live="polite"></p></section>
<section class="karte"><h2 data-t="w_einfach.kanaele"></h2><div id="kacheln" class="raster" aria-live="polite"></div></section>
<section class="karte" id="k_etikett" hidden><button class="riesig" onclick="etikett(this)">🏷 <span data-t="w_einfach.etikett"></span></button><p id="e_m" class="satz" role="status"></p></section>
<section class="karte"><h2 data-t="w_einfach.meine"></h2><div id="plaene"></div></section>
<details class="karte" id="k_konto" hidden><summary data-t="w_einfach.konto"></summary>
<label for="sp_wahl" data-t="konto.sprache"></label><select id="sp_wahl" onchange="spracheSetzen(this.value)"></select>
<h3 data-t="w_einfach.passwort"></h3><p id="pw_regeln" class="klein"></p>
<div class="zeile"><input id="pa" type="password" placeholder="" data-tp="w_konto.bisheriges" autocomplete="current-password"><input id="pn" type="password" placeholder="" data-tp="pw.neues" autocomplete="new-password"><button onclick="pwAendern(this)" data-t="w_einfach.passwort"></button></div><p id="pw_live" class="klein"></p><p id="pw_m"></p>
<p><button class="riesig" onclick="abmelden()" data-t="w_einfach.abmelden"></button></p></details>
</div>
</main>
""" + _skript(r"""
const SEITENNAME = "rollen.einfach";
""", ANMELDEKARTE_JS, r"""
let A = null, V = null, DRUCKEN = false;
function attr(x){ return esc(x).replace(/"/g, "&quot;"); }
function ergebnis(tx, gut){ const e = document.getElementById("ergebnis"); e.textContent = tx || ""; e.className = "satz" + (tx ? (gut ? " gut" : " fehler") : ""); }
async function start(){ if (!schluessel()) { zeige("anmeldung", true); zeige("inhalt", false); return; }
  zeige("inhalt", true); zeige("k_konto", MIT_KONTO);
  if (MIT_KONTO) { try { const ich = await api("ich"); pwFeld("pn", "pw_regeln", "pw_live", ich.passwortregeln); } catch(e) {}
    const w = document.getElementById("sp_wahl"); w.innerHTML = '<option value="">' + esc(t("w_konto.sprache_browser")) + "</option>" + SPRACHEN.map(x => '<option value="' + attr(x[0]) + '">' + esc(x[1]) + "</option>").join(""); w.value = KONTO_SPRACHE; }
  await laden(); document.getElementById("akku").focus(); }
async function laden(){ let d;
  try { d = await api("einfach/stand"); } catch(e) { if (e.anmelden) { vergessen(); location.reload(); return; } document.getElementById("stand").textContent = t("w_einfach.verbindung_weg"); return; }
  document.getElementById("stand").textContent = (d.benutzer ? d.benutzer + " · " : "") + zeit(d.zeit);
  const sa = document.getElementById("steuern_aus"); sa.textContent = d.steuern_hinweis || ""; sa.hidden = !!d.steuern;
  DRUCKEN = !!d.drucken; zeige("k_etikett", DRUCKEN);
  document.getElementById("kacheln").innerHTML = (d.kacheln || []).map(kachelHtml).join("") || '<p class="satz">' + esc(t("w_einfach.keine_geraete")) + "</p>";
  document.getElementById("plaene").innerHTML = (d.plaene || []).map(planHtml).join("") || esc(t("w_einfach.keine")); }
// Ampel: Farbe UND Symbol UND Text (barrierearm); Zusatzhinweis aus dem Kanal (z. B. Flachkopf-Zelle) fett darunter
// traffic light: colour AND symbol AND text (accessible); extra hint from the channel (e.g. flat-top cell) in bold
function kachelHtml(k){ return '<div class="kachel a-' + attr(k.ampel) + '" role="group" aria-label="' + attr(k.titel + ": " + k.text) + '"><div class="ktitel">' + esc(k.titel) + "</div>"
  + '<div class="ampel"><span class="sym" aria-hidden="true">' + esc(k.symbol) + "</span> " + esc(k.text) + "</div>"
  + (k.akku ? '<div class="klein">' + esc(t("detail.titel", {nummer: k.akku})) + "</div>" : "")
  + (k.anweisung && k.ampel !== "frei" ? '<div class="anw">' + esc(k.anweisung) + "</div>" : "")
  + (k.hinweis ? '<div class="anw hinweis">' + esc(t("w_einfach.hinweis", {text: k.hinweis})) + "</div>" : "")
  + (k.quittieren ? '<button class="riesig" data-gid="' + attr(k.gid) + '" data-kanal="' + Number(k.kanal) + '" onclick="quittieren(this)">✔ ' + esc(t("w_einfach.herausgenommen")) + "</button>" : "")
  + ((k.akku && DRUCKEN && k.ampel === "fertig") ? '<button data-akku="' + attr(k.akku) + '" onclick="etikett(this, this.dataset.akku)">🏷 ' + esc(t("w_einfach.etikett")) + "</button>" : "") + "</div>"; }
function planHtml(p){ return '<div class="meld"><b>' + esc(t("detail.titel", {nummer: p.nummer})) + "</b> · " + esc(p.status_text || p.zustand)
  + (p.am_geraet && p.am_geraet_text ? '<br><b style="color:var(--warnung)">\u270b ' + esc(p.am_geraet_text) + "</b>" : "")
  + ' <button data-nr="' + attr(p.nummer) + '" data-zustand="' + attr(p.zustand) + '" onclick="abbrechen(this)">' + esc(t("w_einfach.abbrechen")) + "</button></div>"; }
function neu(){ A = null; V = null; zeige("s2", false); document.getElementById("a_text").textContent = ""; ergebnis(""); const e = document.getElementById("akku"); e.value = ""; e.focus(); }
async function suchen(){ const tx = document.getElementById("akku").value.trim(), at = document.getElementById("a_text");
  ergebnis(""); zeige("s2", false); V = null; A = null;
  if (!tx) { at.textContent = t("einfach.scan_leer"); return; }
  try { V = await api("einfach/vorschlag?akku=" + encodeURIComponent(tx)); } catch(e) { at.innerHTML = '<span class="fehler">' + esc(e.message) + "</span>"; return; }
  A = V.akku; at.innerHTML = "<b>" + esc(t("detail.titel", {nummer: V.akku})) + "</b>" + (V.bezeichnung ? " – " + esc(V.bezeichnung) : "");
  zeige("s2", true); document.getElementById("k_text").textContent = V.meldung || "";
  // Mac-App 0.9.3: Flachkopf-Hinweis beim Einlegen / flat-top hint when inserting
  const fk = document.getElementById("k_fk"); fk.textContent = (V.kanal && V.flachkopf_hinweis) ? t("w_einfach.hinweis", {text: V.flachkopf_hinweis}) : ""; fk.hidden = !fk.textContent;
  const k = V.kanal; document.getElementById("k_info").textContent = k ? t("w_einfach.programm", {programm: k.programm_name || "", dauer: k.dauer_text || "–"}) + (V.einstellen_hinweis ? " · " + t("w_einfach.am_geraet", {text: V.einstellen_hinweis}) : "") : "";
  zeige("startknopf", !!k); zeige("s3titel", !!k); zeige("wartenknopf", !!V.warten); }
async function starten(knopf){ if (!V || !V.kanal) return; await gesperrt(knopf, async () => {
  const auftrag = {akku: A, geraet: V.kanal.gid, kanal: V.kanal.kanal};
  // Mac-App 0.9.3.1: Plan-Konflikt (409, code "plan_konflikt") → Rückfrage wie auf der normalen Seite, dann bestätigt
  // 0.9.3.1: plan conflict (409, code "plan_konflikt") → question as on the normal page, then confirmed
  try { try { await api("einfach/start", auftrag); }
    catch(x) { if (!(x.daten && x.daten.code === "plan_konflikt" && confirm(x.daten.rueckfrage || x.message))) throw x;
      await api("einfach/start", Object.assign({}, auftrag, {plan_konflikt_bestaetigt: true})); }
    ergebnis(t("w_einfach.gestartet"), true); zeige("s2", false); document.getElementById("akku").value = ""; }
  catch(e) { ergebnis(e.message + (e.daten && e.daten.anweisung ? " – " + e.daten.anweisung : ""), false); }
  await laden(); }); }
async function warten(knopf){ if (!V || !V.warten) return; const w = V.warten; await gesperrt(knopf, async () => {
  try { await api("lotse/warten", {akku: A, zweck: w.zweck, geraet: w.gid, kanal: w.kanal}); ergebnis(t("w_einfach.warten_ok", {titel: w.titel}), true); zeige("s2", false); }
  catch(e) { ergebnis(e.message, false); } await laden(); }); }
async function quittieren(knopf){ await gesperrt(knopf, async () => {
  try { await api("einfach/quittieren", {geraet: knopf.dataset.gid, kanal: Number(knopf.dataset.kanal)}); } catch(e) { alert(e.message); } await laden(); }); }
async function abbrechen(knopf){ const nr = knopf.dataset.nr; if (!confirm(t("w_einfach.abbrechen_frage", {akku: nr}))) return;
  await gesperrt(knopf, async () => { try { const r = await api("lotse/abbrechen", {akku: nr, stoppen: knopf.dataset.zustand === "laeuft"}); alert(r.meldung); } catch(e) { alert(e.message); } await laden(); }); }
async function etikett(knopf, nr){ const m = document.getElementById("e_m"); nr = nr || A || (prompt(t("w_einfach.etikett_frage")) || "").trim(); if (!nr) return;
  await gesperrt(knopf, async () => { try { const d = await api("drucker"); const dr = d.automatisch ? "auto" : (d.etikettendrucker || etDrucker(d.drucker || []));
      const r = await etikettApi({akkus: [nr], drucker: dr}); m.textContent = r.meldung || t("w_einfach.etikett_ok"); m.className = "satz gut"; }
    catch(e) { m.textContent = e.message; m.className = "satz fehler"; } }); }
async function pwAendern(knopf){ await gesperrt(knopf, async () => { const m = document.getElementById("pw_m");
  try { const r = await pwSenden("ich/passwort", {alt: document.getElementById("pa").value, neu: document.getElementById("pn").value}); m.textContent = r.meldung; m.className = "gut"; vergessen(); setTimeout(() => location.reload(), 2500); }
  catch(e) { m.textContent = e.message; m.className = "fehler"; } }); }
async function abmelden(){ try { await api("abmelden", {}); } catch(e) {} vergessen(); location.reload(); }
let strom = null;
if (("BarcodeDetector" in window) && navigator.mediaDevices && navigator.mediaDevices.getUserMedia) zeige("kamera", true);
async function kameraStart(){ const v = document.getElementById("video");
  if (strom) { strom.getTracks().forEach(x => x.stop()); strom = null; v.style.display = "none"; return; }
  try { strom = await navigator.mediaDevices.getUserMedia({video: {facingMode: "environment"}}); } catch(x) { alert(t("web.kamera_fehlt", {text: x.message})); return; }
  v.srcObject = strom; v.style.display = "block"; await v.play(); const d = new BarcodeDetector();
  const runde = async () => { if (!strom) return; try { const c = await d.detect(v); if (c.length) { document.getElementById("akku").value = c[0].rawValue; kameraStart(); suchen(); return; } } catch(x) {} setTimeout(runde, 250); };
  runde(); }
spracheLaden().then(() => { start(); setInterval(() => { if (schluessel()) laden(); }, 5000); });
""")


# ---------------------------------------------------------------------------------------------------------------------
# Mac-App 0.9.4 (Pi-Umzug): Kachel „Stromversorgung“ und Karte „USB-Laufwerke sicher auswerfen“ auf der Startseite.
# Der Dienst setzt beides nur auf einem Raspberry Pi ein (pi_einsetzen); sonst fehlen Kachel, Knopf und Skript ganz.
# Die Laufwerkskarte erscheint nur mit dem Recht „Einstellungen“ (darf_auswerfen aus /api/v1/system/pi).
# 0.9.4 (Pi move): tile "power supply" and card "safely eject USB drives" on the start page. The service inserts both
# only on a Raspberry Pi (pi_einsetzen); otherwise tile, button and script are missing entirely. The drive card only
# appears with the right "settings" (darf_auswerfen from /api/v1/system/pi).
PI_PLATZ_KARTE = "<!--PI094K-->"
PI_PLATZ_SKRIPT = "<!--PI094S-->"
PI_KARTE = r"""<div class="karte" id="pi_karte" hidden><h2 data-t="pi094.kachel_titel"></h2><div id="pi_zustand"></div></div>
<div class="karte" id="pi_lw_karte" hidden><h2 data-t="pi094.laufwerke_titel"></h2><div id="pi_lw"></div>
<p><button id="pi_lw_neu" data-t="pi094.knopf_neu_lesen"></button> <span id="pi_lw_m"></span></p></div>
"""
PI_SKRIPT = "<script>\n" + _STRENG + r"""let piLwGeladen = false;
async function piLaden(){ if (!schluessel()) return; let d; try { d = await api("system/pi"); } catch(e) { return; }
  const k = document.getElementById("pi_karte"); if (!d.pi) { k.hidden = true; zeige("pi_lw_karte", false); return; } k.hidden = false;
  document.getElementById("pi_zustand").innerHTML = '<div class="' + (d.stufe === "fehler" ? "fehler" : "") + '"><b>' + esc(d.anzeige || "") + '</b></div>' +
    (d.hinweis ? '<div class="fehler"><b>' + esc(d.hinweis) + '</b></div>' : '') +
    (d.lesbar ? '<div class="klein">' + esc(t("pi094.quelle", {quelle: d.quelle, wert: d.hex})) + '</div>' : '');
  zeige("pi_lw_karte", !!d.darf_auswerfen); if (d.darf_auswerfen && !piLwGeladen) { piLwGeladen = true; piLaufwerke(); } }
async function piLaufwerke(){ const e = document.getElementById("pi_lw"); try { const l = (await api("system/laufwerke")).laufwerke || [];
  if (!l.length) { e.innerHTML = '<p class="klein">' + esc(t("pi094.keine_laufwerke")) + '</p>'; return; }
  e.innerHTML = l.map((x, i) => '<p><b>' + esc(x.bezeichnung) + '</b> <span class="klein">' + esc(x.geraet) + ' · ' + esc(x.groesse) + ' · ' +
    esc(x.eingehaengt.length ? t("pi094.eingehaengt_unter", {punkte: x.eingehaengt.map(p => p.punkt).join(", ")}) : t("pi094.nicht_eingehaengt")) + '</span> ' +
    (x.auswerfbar ? '<button data-pi="' + i + '">' + esc(t("pi094.knopf_auswerfen")) + '</button>' : '<span class="fehler">' + esc(x.hinweis) + '</span>') + '</p>').join("");
  e.querySelectorAll("button[data-pi]").forEach(b => b.addEventListener("click", () => piAuswerfen(l[Number(b.dataset.pi)]))); }
  catch(x) { e.textContent = t("allgemein.fehler", {text: x.message}); } }
async function piAuswerfen(x){ if (!confirm(t("pi094.rueckfrage", {name: x.bezeichnung}))) return; const m = document.getElementById("pi_lw_m");
  try { const r = await api("system/auswerfen", {geraet: x.geraet}); m.className = "gut"; m.textContent = r.meldung; }
  catch(e) { m.className = "fehler"; m.textContent = e.message; } piLaufwerke(); }
document.getElementById("pi_lw_neu").addEventListener("click", () => { document.getElementById("pi_lw_m").textContent = ""; piLaufwerke(); });
window.addEventListener("load", () => { setTimeout(piLaden, 800); setInterval(piLaden, 30000); });
</script>"""


def pi_einsetzen(html, pi=None):
   """Startseite: Pi-Kachel und -Skript nur auf dem Raspberry Pi einsetzen, sonst die Platzhalter entfernen.
   start page: insert the Pi tile and script only on the Raspberry Pi, otherwise remove the placeholders."""
   if pi is None:
      from . import pisystem
      pi = pisystem.ist_pi()
   return html.replace(PI_PLATZ_KARTE, PI_KARTE if pi else "").replace(PI_PLATZ_SKRIPT, PI_SKRIPT if pi else "")


# ---------------------------------------------------------------------------------------------------------------------
# Mac-App 0.9.4 (Schritt 7): Seite /etiketten – zentrale Hinweisliste „Etiketten“ mit Knöpfen (Bestätigen bzw.
# Gewechselt / Ignorieren / Abbrechen), handytauglich; jede Seite zeigt das Banner „Etiketten: N offen“ (GEMEINSAM_JS).
# 0.9.4 (step 7): page /etiketten – central label note list with buttons, phone-friendly; every page shows the banner.
ETIKETTEN = seitenkopf("e094h.titel", r"""
.eh{border-bottom:1px solid var(--rand);padding:10px 0}.eh:last-child{border-bottom:0}
.eh .kopfzeile{font-size:13px;color:var(--leise)}.eh .text{font-size:17px;margin:4px 0}
.eh .frage{margin:8px 0 0;padding:8px;border-left:4px solid var(--primaer)}
.eh .zeile button{margin:4px 6px 0 0}.eh.erledigt{opacity:.7}
.marke{display:inline-block;font-size:12px;border:1px solid var(--rand);border-radius:8px;padding:0 6px;margin-right:6px}
""") + r"""<body data-titel="e094h.titel">
""" + kopf_schlank("e094h.titel", (("/", "nav.uebersicht"),)) + r"""
<main>
""" + ANMELDEKARTE + r"""
<div class="karte" id="k_eh" hidden><p class="klein" data-t="e094h.erklaerung"></p>
<div class="zeile"><label><input type="checkbox" id="eh_alle" onchange="laden()" style="width:28px"> <span data-t="e094h.erledigte_zeigen"></span></label>
<button onclick="laden()" data-t="knopf.aktualisieren"></button><button id="eh_quitt" onclick="alleBestaetigen(this)" data-t="e094h.knopf_alle"></button></div>
<p id="eh_m" role="status"></p><div id="eh_liste" aria-live="polite"></div></div>
</main>
""" + _skript(r"""
const SEITENNAME = "e094h.titel";
""", ANMELDEKARTE_JS, r"""
const ANTW = {gewechselt: "e094.knopf_gewechselt", ignorieren: "e094.knopf_ignorieren", abbrechen: "e094.knopf_abbrechen", ok: "e094h.antwort_ok"};
function meld(tx, gut){ const e = document.getElementById("eh_m"); e.textContent = tx || ""; e.className = tx ? (gut ? "gut" : "fehler") : ""; }
function antwortText(a){ return String(a || "").split(",").map(x => t(ANTW[x] || x)).join(", "); }
async function start(){ if (!schluessel()) { zeige("anmeldung", true); return; } await laden(); }
async function laden(){ let d; const alle = document.getElementById("eh_alle").checked;
  try { d = await api("etikett/hinweise" + (alle ? "?alle=1" : "")); } catch(e) { if (e.anmelden) { vergessen(); zeige("anmeldung", true); } else meld(e.message); return; }
  zeige("k_eh", true); const l = d.hinweise || [], el = document.getElementById("eh_liste");
  document.getElementById("eh_quitt").hidden = !l.some(h => h.zustand === "offen" && h.art !== "rueckfrage");
  if (!l.length) { el.innerHTML = '<p class="klein">' + esc(t("e094h.keine")) + "</p>"; return; }
  el.innerHTML = l.map(h => { const kl = h.art === "fehler" ? " fehler" : "";
    let x = '<div class="eh' + (h.zustand === "erledigt" ? " erledigt" : "") + '"><div class="kopfzeile"><span class="marke' + kl + '">' + esc(t("e094h.art_" + h.art)) + "</span>" + esc(zeit(h.zeit))
      + (h.anzahl > 1 ? " · " + esc(t("e094h.mal", {n: h.anzahl})) : "") + (h.quelle ? " · " + esc(t("e094h.quelle", {quelle: t("e094h.quelle_" + h.quelle)})) : "") + "</div>"
      + '<div class="text' + kl + '">' + esc(h.text) + "</div>";
    if (h.akkus && h.akkus.length) x += '<div class="klein">' + esc(t("e094h.akkus", {akkus: h.akkus.join(", ")})) + (h.drucker ? " · " + esc(t("e094h.drucker", {drucker: h.drucker})) : "") + "</div>";
    if (h.zustand === "laeuft") x += '<p class="klein">' + esc(t("e094h.zustand_laeuft")) + "</p>";
    if (h.zustand === "offen" && h.art === "rueckfrage") for (const q of (h.rueckfragen || [])) { if (q.entscheidung) continue;
      x += '<div class="frage"><b>' + esc(q.text) + '</b><div class="zeile">' + ["gewechselt", "ignorieren", "abbrechen"].map(a =>
        (a === "gewechselt" ? '<button class="gross primaer"' : '<button class="gross"') + ' data-id="' + h.id + '" data-a="' + a + '" data-f="' + esc(q.frage).replace(/"/g, "&quot;") + '">' + esc(t(ANTW[a])) + "</button>").join("") + "</div></div>"; }
    if (h.zustand === "offen" && h.art !== "rueckfrage") x += '<div class="zeile"><button class="gross" data-id="' + h.id + '" data-a="ok">' + esc(t("e094h.knopf_bestaetigen")) + "</button></div>";
    if (h.zustand === "erledigt") x += '<p class="klein">' + esc(h.erledigt_von ? t("e094h.erledigt_von", {zeit: zeit(h.erledigt_zeit), wer: h.erledigt_von, antwort: antwortText(h.antwort)}) : t("e094h.erledigt_text", {zeit: zeit(h.erledigt_zeit), antwort: antwortText(h.antwort)})) + (h.ergebnis ? " – " + esc(h.ergebnis) : "") + "</p>";
    return x + "</div>"; }).join("");
  el.querySelectorAll("button[data-id]").forEach(b => b.addEventListener("click", () => antworten(b))); }
async function antworten(b){ await gesperrt(b, async () => { try { const r = await api("etikett/hinweis_antwort", {id: Number(b.dataset.id), antwort: b.dataset.a, frage: b.dataset.f || ""});
    meld((r.druck && r.druck.meldung) || r.meldung, r.ok); } catch(e) { meld(e.message); } await laden(); }); }
async function alleBestaetigen(b){ await gesperrt(b, async () => { try { const r = await api("etikett/hinweise_bestaetigen", {alle: true}); meld(r.meldung, true); } catch(e) { meld(e.message); } await laden(); }); }
spracheLaden().then(() => { start(); setInterval(() => { if (schluessel() && !document.querySelector("button[data-id]:disabled")) laden(); }, 10000); });
""")
