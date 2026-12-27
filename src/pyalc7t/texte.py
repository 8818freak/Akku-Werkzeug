# -*- coding: utf-8 -*-
# Mac-App 0.8.10 (0.9 Teil 2): gemeinsamer Textkatalog DE/EN – eine Quelle für Desktop, Webseite und Android-App.
# Ohne Qt (läuft auch im Dienst auf dem Raspberry Pi).
# Mac app 0.8.10 (0.9 part 2): shared text catalogue DE/EN – one source for desktop, web page and Android app.
# No Qt (also runs in the service on the Raspberry Pi).
#
# Mac-App 0.9.1: je Sprache ein Ordner texte/<code>/ (de, en, …) mit denselben Dateinamen; neue Sprache = neuer Ordner.
# Mac app 0.9.1: one folder per language texte/<code>/ (de, en, …) with the same file names; new language = new folder.
#   <code>/sprache.toml                [sprache] code, name, name_de, name_en, dezimal, datum (Pflicht / required)
#   <code>/katalog.toml, web.toml, app.toml   [bereich] schluessel = "Text"  → t("bereich.schluessel")
#   <code>/uebersetzung_*.toml         [uebersetzung] "Deutscher Text" = "Text in dieser Sprache" → uebersetzen(text, code)
#                                      (bestehende deutsche Texte von Desktop und Schnittstelle; Platzhalter %s/%d/%.3f
#                                      werden als Muster verglichen; nur Fremdsprachen / existing German texts;
#                                      %-placeholders are matched as patterns; foreign languages only)
# Fehlt ein Schlüssel in einer Sprache: Rückfall Englisch, dann Deutsch. Ordner mit „_“ vorne (z. B. _vorlage) zählen
# nicht als Sprache. Prüfen: werkzeuge/sprachen_pruefen.py.
# A key missing in a language falls back to English, then German. Folders starting with "_" (e.g. _vorlage) are not
# languages. Check: werkzeuge/sprachen_pruefen.py.
# Die App bekommt beim Bau texte.json (werkzeuge/gemeinsam_erzeugen.py), die Webseite holt /texte.json vom Dienst.
# The app gets texte.json at build time, the web page fetches /texte.json from the service.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import hashlib
import json
import locale
import os
import re
import threading

try:
   import tomllib
except ImportError:                    # Python < 3.11 (alte Pi-Systeme) / old Pi systems
   tomllib = None

SPRACHEN = ("de", "en")             # Grundsprachen, immer vorhanden / base languages, always present
ORDNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "texte")
_RE_CODE = re.compile(r"^[a-z]{2,3}$")
PROGRAMMNAME = "Mathias Akku-Werkzeug"   # bleibt in allen Sprachen deutsch / stays German in all languages

_LOCK = threading.RLock()
_K = None              # dict: schluessel → {sprache: text} / key → {language: text}
_UE = None             # dict: sprache → {deutsch: text} (Übersetzungen) / language → {German: text}
_U = None              # = _UE["en"] (bisheriger Name, Tests) / former name
_MUSTER = None         # sprache → [(regex, Vorlage, platzhalter)] für %-Texte / for %-texts
_HERKUNFT = None       # (sprache, schluessel) → Dateiname / (language, key) → file name
_DOPPELT = None        # [(schluessel, datei1, datei2)]
_INFO = None           # sprache → {code, name, name_de, name_en, dezimal, datum, rueckfall}
_SPRACHE = None        # Desktop-Sprache (None = noch nicht bestimmt) / desktop language


# ----------------------------------------------------------------------------------------------- Laden / loading
def _toml(pfad):
   """TOML-Datei lesen, mit tomllib oder dem eigenen einfachen Leser als Rückfall.
   reads a TOML file with tomllib or the own simple reader as fallback."""
   with open(pfad, "rb") as f:
      roh = f.read()
   if tomllib is not None:
      return tomllib.loads(roh.decode("utf-8"))
   from . import tomlschreiber                         # einfacher Rückfall-Leser / simple fallback reader
   return tomlschreiber.lesen(roh.decode("utf-8"))


def _sprachordner():
   """Codes der vorhandenen Sprachordner (mit sprache.toml), de und en zuerst. / codes of the language folders."""
   try:
      namen = os.listdir(ORDNER)
   except OSError:
      namen = []
   codes = [n for n in namen if _RE_CODE.match(n) and os.path.isfile(os.path.join(ORDNER, n, "sprache.toml"))]
   return sorted(codes, key=lambda c: (c not in SPRACHEN, SPRACHEN.index(c) if c in SPRACHEN else 0, c))


def _laden():
   """Lädt einmalig alle Sprachordner (unter Sperre, da mehrere Threads Texte holen) und merkt Doppelte.
   loads all language folders once (under a lock, as several threads fetch texts) and notes duplicates."""
   global _K, _U, _UE, _MUSTER, _HERKUNFT, _DOPPELT, _INFO
   with _LOCK:
      if _K is not None:
         return
      k, ue, herkunft, doppelt, info = {}, {}, {}, [], {}
      for code in _sprachordner():
         ue[code] = {}
         pfad = os.path.join(ORDNER, code)
         for n in sorted(os.listdir(pfad)):
            if not n.endswith(".toml"):
               continue
            try:
               d = _toml(os.path.join(pfad, n))
            except (OSError, ValueError) as e:
               doppelt.append(("<datei>", "%s/%s" % (code, n), str(e)))
               continue
            if n == "sprache.toml":
               s = dict(d.get("sprache") or {})
               s["code"] = code
               info[code] = s
               continue
            if n.startswith("uebersetzung"):
               for de, w in (d.get("uebersetzung") or {}).items():
                  if isinstance(w, str) and w:
                     ue[code][de] = w
               continue
            for bereich, eintraege in d.items():
               if not isinstance(eintraege, dict):
                  continue
               for sch, wert in eintraege.items():
                  if not isinstance(wert, str):
                     continue
                  voll = "%s.%s" % (bereich, sch)
                  if (code, voll) in herkunft:
                     doppelt.append(("%s:%s" % (code, voll), herkunft[(code, voll)], n))
                  k.setdefault(voll, {})[code] = wert
                  herkunft[(code, voll)] = n
      for code in SPRACHEN:                            # Grundsprachen immer da / base languages always there
         ue.setdefault(code, {})
         info.setdefault(code, {"code": code, "name": {"de": "Deutsch", "en": "English"}[code]})
      # Auch jeder Katalogtext ist eine Übersetzung DE → Sprache (Rückwärtssuche für alte deutsche Texte).
      # every catalogue text is a DE → language translation too (reverse lookup for old German texts).
      for texte_ in k.values():
         de = texte_.get("de")
         if de is None:
            continue
         for code, w in texte_.items():
            if code != "de":
               ue[code].setdefault(de, w)
      muster = {}
      for code, u in ue.items():
         m_ = []
         for de, w in u.items():
            if "%" in de:
               rx, n_pl = _muster(de)
               if rx is not None and n_pl:
                  m_.append((rx, w, n_pl))
         m_.sort(key=lambda m: -len(m[0].pattern))
         muster[code] = m_
      _K, _UE, _U, _MUSTER, _HERKUNFT, _DOPPELT, _INFO = k, ue, ue["en"], muster, herkunft, doppelt, info


_RE_PL = re.compile(r"%(?:\([a-z_]+\))?[-+0#]*\d*(?:\.\d+)?[sdif]|%%")


def _muster(de):
   """%-Vorlage → Regex (Platzhalter als Gruppen). / %-template → regex (placeholders as groups)."""
   teile, n, pos = [], 0, 0
   for m in _RE_PL.finditer(de):
      teile.append(re.escape(de[pos:m.start()]))
      if m.group(0) == "%%":
         teile.append("%")
      else:
         teile.append("(.+?)" if m.group(0).endswith("s") else r"([-+]?[\d.,]+)")
         n += 1
      pos = m.end()
   teile.append(re.escape(de[pos:]))
   try:
      return re.compile("^" + "".join(teile) + "$", re.S), n
   except re.error:
      return None, 0


def neu_laden():
   """Katalog neu einlesen (Tests, nach Änderungen). / reload the catalogue."""
   global _K
   with _LOCK:
      _K = None
   _laden()


# ----------------------------------------------------------------------------------------------- Sprache / language
def sprachen():
   """Vorhandene Sprachen (Codes), de und en zuerst; ergibt sich aus den Ordnern in texte/.
   available languages (codes), de and en first; follows from the folders in texte/."""
   _laden()
   return list(_INFO.keys())


def sprachen_liste(anzeige=None):
   """[(code, Anzeigename)] für Auswahllisten: Eigenname, dahinter der Name in der Anzeigesprache.
   [(code, display name)] for selection lists: native name, followed by the name in the display language."""
   _laden()
   anzeige = sprache_pruefen(anzeige) if anzeige else None
   out = []
   for code, i in _INFO.items():
      eigen = i.get("name") or code
      fremd = i.get("name_en" if anzeige != "de" else "name_de") if anzeige else None
      out.append((code, eigen if not fremd or fremd == eigen else "%s (%s)" % (eigen, fremd)))
   return out


def info(code):
   """Angaben aus <code>/sprache.toml (Name, Dezimalzeichen, Datumsform). / details of a language."""
   _laden()
   return dict(_INFO.get(code) or _INFO.get("de") or {})


def rueckfall(code):
   """Reihenfolge der Sprachen für einen Text: gewählte → (eigener Rückfall) → en → de.
   order of languages for a text: chosen → (own fallback) → en → de."""
   kette = [code]
   r = (_INFO or {}).get(code, {}).get("rueckfall")
   for c in ([r] if r else []) + ["en", "de"]:
      if c and c not in kette:
         kette.append(c)
   return kette


def sprache_pruefen(s):
   """Sprachcode aus beliebiger Angabe (de_DE, en-GB, English, fr …); nur vorhandene Sprachen, sonst „de“.
   language code from any tag; only available languages, otherwise "de"."""
   s = str(s or "").strip().lower()
   if not s:
      return "de"
   if s.startswith("en"):                           # auch „English“ / also "English"
      return "en"
   if s.startswith("de"):
      return "de"
   _laden()
   kurz = re.split(r"[-_.@ ]", s)[0]
   if kurz in _INFO:
      return kurz
   for code, i in _INFO.items():                    # „Français“, „french“ … / native or English names
      if s in (str(i.get("name", "")).lower(), str(i.get("name_en", "")).lower(), str(i.get("name_de", "")).lower()):
         return code
   return "de"


def systemsprache():
   """Sprache des Betriebssystems (Vorgabe für den Desktop). / language of the operating system."""
   for v in ("LC_ALL", "LC_MESSAGES", "LANG"):
      w = os.environ.get(v, "")
      if w and w not in ("C", "POSIX") and not w.startswith("C."):
         return sprache_pruefen(w)
   try:
      import sys
      if sys.platform == "darwin":
         import subprocess
         r = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True, timeout=3)
         m = re.search(r'"?([a-zA-Z]{2})[-_"]', r.stdout or "")
         if m:
            return sprache_pruefen(m.group(1))
   except Exception:
      pass
   try:
      loc = locale.getlocale()[0] or ""
      if loc:
         return sprache_pruefen(loc)
   except Exception:
      pass
   return "de"


def sprache():
   """Sprache der Desktop-Oberfläche: Einstellung „sprache“ (de/en/system), Vorgabe = Systemsprache.
   language of the desktop UI: setting "sprache" (de/en/system), default = system language."""
   global _SPRACHE
   if _SPRACHE is None:
      w = einstellung()
      _SPRACHE = sprache_pruefen(w) if w != "system" else systemsprache()
   return _SPRACHE


def einstellung():
   """Gespeicherte Desktop-Einstellung: "de", "en" oder "system".
   the stored desktop setting: "de", "en" or "system"."""
   try:
      from .alcconfig import ALCCONFIG
      w = ALCCONFIG.get("pyalc7t", "sprache")
   except Exception:
      w = None
   return w if w == "system" or (isinstance(w, str) and w in sprachen()) else "system"


def einstellung_setzen(wert):
   """Desktop-Sprache speichern (gilt nach dem Neustart). / store the desktop language (applies after restart)."""
   wert = wert if wert == "system" or wert in sprachen() else "system"
   try:
      from .alcconfig import ALCCONFIG
      ALCCONFIG.put("pyalc7t", "sprache", wert)
      try:
         ALCCONFIG.save()
      except Exception:
         pass
   except Exception:
      pass
   return wert


def sprache_setzen(s):
   """Sprache für diesen Programmlauf festlegen (Tests, Dienst). / set the language for this run."""
   global _SPRACHE
   _SPRACHE = sprache_pruefen(s) if s else None


# ----------------------------------------------------------------------------------------------- Nachschlagen / lookup
def _format(text, werte):
   """Platzhalter {name} füllen; fehlt ein Wert, bleibt der Rest trotzdem lesbar statt Fehler.
   fills {name} placeholders; if a value is missing the rest stays readable instead of an error."""
   if not werte:
      return text
   try:
      return text.format(**werte)
   except (KeyError, IndexError, ValueError):
      out = text
      for k, v in werte.items():
         out = out.replace("{%s}" % k, str(v))
      return out


def _text(p, s):
   """Text aus {sprache: text} mit Rückfallkette. / text from {language: text} with fallback chain."""
   for c in rueckfall(s):
      w = p.get(c)
      if w is not None:
         return w
   return next(iter(p.values()))


def t(schluessel, sprache_=None, **werte):
   """Katalogtext in der Sprache (Vorgabe: Desktop-Sprache); fehlt er dort → Englisch → Deutsch; unbekannter Schlüssel
   → Schlüssel selbst. / catalogue text in the language (default: desktop language); missing → English → German;
   unknown key → the key itself."""
   _laden()
   s = sprache_pruefen(sprache_) if sprache_ else sprache()
   p = _K.get(schluessel)
   if not p:
      return _format(schluessel, werte)
   return _format(_text(p, s), werte)


def beide(schluessel, **werte):
   """(deutsch, englisch) eines Schlüssels. / (German, English) of a key."""
   return t(schluessel, "de", **werte), t(schluessel, "en", **werte)


def hat(schluessel):
   _laden()
   return schluessel in _K


def en(text):
   """Deutschen Text ins Englische (exakt, sonst %-Muster); unbekannt → None.
   German text to English (exact, else %-pattern); unknown → None."""
   return ueber(text, "en")


def ueber(text, code):
   """Mac-App 0.9.1: deutschen Text in die Sprache „code“ (exakt, sonst %-Muster); unbekannt → None.
   German text into language "code" (exact, else %-pattern); unknown → None."""
   _laden()
   if not isinstance(text, str) or not text or code == "de":
      return None
   # Mac-App 0.9.0: Bausteintext (auch nach Umwandlung in str, über das Merkbuch) / building-block text
   k = text if isinstance(text, KText) else _MERK.get(text)
   if k is not None:
      w = k.text(code)
      return w if w != text else None
   u = _UE.get(code)
   if not u:
      return None
   w = u.get(text)
   if w is not None:
      return w
   # Zeilenenden/Leerraum am Rand erhalten / keep surrounding whitespace
   kern = text.strip()
   if kern != text and kern:
      w = u.get(kern)
      if w is not None:
         return text.replace(kern, w)
   if "&" in text:                                   # Qt-Kürzel / Qt mnemonics
      w = u.get(text.replace("&", ""))
      if w is not None:
         return w
   # DE: Mac-App 0.9.2: Fenstertitel „Programmname – Zusatz“: der Programmname bleibt deutsch, der Zusatz wird
   #     übersetzt (z. B. „… – Hilfe“ → „… – Help“).
   # EN: Mac app 0.9.2: window title "program name – suffix": the program name stays German, the suffix is
   #     translated (e.g. "… – Hilfe" → "… – Help").
   if text.startswith(PROGRAMMNAME + " – ") and len(text) > len(PROGRAMMNAME) + 3:
      rest = text[len(PROGRAMMNAME):]
      w = u.get(rest)
      if w is None:
         w2 = ueber(rest[3:], code)
         w = None if w2 is None else " – " + w2
      if w is not None:
         return PROGRAMMNAME + w
   for rx, vorlage, _n in _MUSTER.get(code, ()):
      m = rx.match(text)
      if m:
         werte = tuple(m.groups())
         try:
            return vorlage % werte
         except (TypeError, ValueError):
            try:
               return re.sub(_RE_PL, lambda _x, it=iter(werte): next(it, ""), vorlage)
            except Exception:
               return None
   return None


def uebersetzen(text, sprache_=None):
   """Text in die Sprache bringen: Deutsch → unverändert; sonst Übersetzung (Rückfall Englisch) oder unverändert.
   Bausteintexte (KText, Mac-App 0.9.0) werden aus ihrem Katalogschlüssel neu gesetzt.
   bring a text into the language: German → unchanged; otherwise translation (fallback English) or unchanged.
   building-block texts (KText, Mac app 0.9.0) are rebuilt from their catalogue key."""
   s = sprache_pruefen(sprache_) if sprache_ else sprache()
   if isinstance(text, (KText, Wort)):
      return text.text(s)
   if s == "de":
      return text
   for c in rueckfall(s):
      if c == "de":
         break
      w = ueber(text, c)
      if w is not None:
         return w
   return text


# ----------------------------------------------------------------------------------------------- Bausteine / blocks
# Mac-App 0.9.0 (0.9 Teil 3): zusammengesetzte Texte (Befunde, Empfehlungen, Erinnerungsgründe) als Bausteine aus
# Katalogschlüssel + Werten. Der str-Wert ist der deutsche Text (bisheriger Wortlaut, alle Vergleiche im Code bleiben
# gültig); text("en") setzt ihn auf Englisch neu. Zahlen (Zahl) und Datumsangaben (Datum) werden je Sprache
# formatiert, Wort() wird übersetzt, verschachtelte KText-Werte ebenso. Gemerkt wird der deutsche Text, damit auch
# eine schon in str umgewandelte Fassung (Qt-Anzeige, JSON) über en() ins Englische findet.
# Mac app 0.9.0 (0.9 part 3): composed texts (findings, recommendations, reminder reasons) as building blocks made of
# catalogue key + values. The str value is the German text (unchanged wording, all comparisons in the code stay
# valid); text("en") rebuilds it in English. Numbers (Zahl) and dates (Datum) are formatted per language, Wort() is
# translated, nested KText values too. The German text is remembered so that a copy already converted to str (Qt
# display, JSON) still finds its English form via en().
_MERK = {}
_MERK_MAX = 20000


def _sprachwert(sprache_, feld, vorgabe):
   """Mac-App 0.9.1: Wert aus sprache.toml (dezimal, datum) für eine Sprache. / value from sprache.toml."""
   _laden()
   s = sprache_pruefen(sprache_)
   w = (_INFO.get(s) or {}).get(feld)
   if w:
      return w
   return {"dezimal": ",", "datum": "%d.%m.%Y"}[feld] if s == "de" else vorgabe


class Zahl(object):
   """Zahl mit Nachkommastellen: Deutsch mit Komma, Englisch mit Punkt. / number: German comma, English point."""
   __slots__ = ("wert", "stellen")

   def __init__(self, wert, stellen=0):
      self.wert, self.stellen = wert, stellen

   def text(self, sprache_="de"):
      """Zahl mit dem Dezimalzeichen der Sprache. / number with the decimal separator of the language."""
      try:
         s = "%.*f" % (self.stellen, self.wert)
      except (TypeError, ValueError):
         return str(self.wert)
      return s.replace(".", _sprachwert(sprache_, "dezimal", "."))

   def __str__(self):
      return self.text("de")


class Datum(object):
   """Datum, das je nach Sprache formatiert wird: Deutsch TT.MM.JJJJ, Englisch JJJJ-MM-TT.
   date formatted per language: German DD.MM.YYYY, English YYYY-MM-DD."""
   __slots__ = ("wert",)

   def __init__(self, wert):
      self.wert = wert

   def text(self, sprache_="de"):
      """Datum im Format der Sprache, leer ohne Wert. / date in the language's format, empty without a value."""
      if not self.wert:
         return ""
      return self.wert.strftime(_sprachwert(sprache_, "datum", "%Y-%m-%d"))

   def __str__(self):
      return self.text("de")


class Wort(str):
   """Einzelwort/Name, der beim Englischen über die Übersetzungen läuft (z. B. „Blei“, „beobachten“, Programmnamen).
   single word/name translated for English via the translations (e.g. "Blei", program names)."""

   def text(self, sprache_="de"):
      """Wort in der Sprache; Programmnamen werden zuerst nachgeschlagen. / word in the language; program names first."""
      s = sprache_pruefen(sprache_)
      if s == "de":
         return str(self)
      w = programm_en(str(self)) if s == "en" else None    # Programmnamen zuerst / program names first
      return w or uebersetzen(str(self), s)


def programm_en(name):
   """Englischer Programmname („Entladen“ → „Discharge“, nicht „Discharged“) oder None.
   English program name ("Entladen" → "Discharge", not "Discharged") or None."""
   try:
      from .api_texte import PROGRAMME_EN
   except Exception:
      return None
   return PROGRAMME_EN.get(name)


def _wert_text(v, sprache_):
   """Baustein-Wert als Text der Sprache (None wird leer). / building-block value as text of the language (None is empty)."""
   if isinstance(v, (KText, Zahl, Datum, Wort)):
      return v.text(sprache_)
   return "" if v is None else str(v)


class KText(str):
   """Bausteintext: KText("befund.x", a=1) oder KText.verbinden([..], "; "). str-Wert = Deutsch.
   building-block text: KText("befund.x", a=1) or KText.verbinden([..], "; "). str value = German."""

   def __new__(cls, schluessel, **werte):
      """Der str-Wert ist der deutsche Text; Schlüssel und Werte bleiben für andere Sprachen erhalten.
      the str value is the German text; key and values are kept for other languages."""
      o = str.__new__(cls, cls._setzen(schluessel, werte, None, "", "de"))
      o.schluessel, o.werte, o.teile, o.trenner = schluessel, werte, None, ""
      o._merken()
      return o

   @classmethod
   def verbinden(cls, teile, trenner=""):
      """Teile (KText oder str) mit Trenner verbinden; Trenner darf selbst ein KText sein.
      join parts (KText or str) with a separator; the separator may itself be a KText."""
      teile = [x for x in teile if x is not None and str(x) != ""]
      o = str.__new__(cls, cls._setzen(None, None, teile, trenner, "de"))
      o.schluessel, o.werte, o.teile, o.trenner = None, None, teile, trenner
      o._merken()
      return o

   @staticmethod
   def _setzen(schluessel, werte, teile, trenner, sprache_):
      """Text in einer Sprache zusammensetzen (verbundene Teile oder Schlüssel mit Werten).
      builds the text in one language (joined parts or key with values)."""
      if teile is not None:
         return _wert_text(trenner, sprache_).join(_wert_text(x, sprache_) for x in teile)
      return t(schluessel, sprache_, **{k: _wert_text(v, sprache_) for k, v in (werte or {}).items()})

   def text(self, sprache_=None):
      """Text in der gewünschten bzw. aktuellen Sprache. / text in the requested or current language."""
      s = sprache_pruefen(sprache_) if sprache_ else sprache()
      if s == "de":
         return str.__str__(self)
      return self._setzen(self.schluessel, self.werte, self.teile, self.trenner, s)

   def __add__(self, other):
      # Mac-App 0.9.0: „KText + str“ bleibt ein Baustein / stays a building block
      return KText.verbinden([self, other])

   def __radd__(self, other):
      return KText.verbinden([other, self])

   def __reduce__(self):
      return (str, (str.__str__(self),))

   def _merken(self):
      """Merkt den Baustein unter seinem deutschen Text, damit er später übersetzt werden kann; die Tabelle wird
      bei Überlauf geleert. / remembers the block under its German text so it can be translated later; the table
      is cleared when full."""
      with _LOCK:
         if len(_MERK) >= _MERK_MAX:
            _MERK.clear()
         _MERK[str.__str__(self)] = self


def alle(sprache_):
   """Alle Schlüssel → Text in einer Sprache, fehlende mit Rückfall gefüllt (für die Webseite).
   all keys → text in one language, missing ones filled by fallback (for the web page)."""
   _laden()
   s = sprache_pruefen(sprache_)
   return {k: _text(v, s) for k, v in _K.items()}


def roh(sprache_):
   """Nur die Schlüssel, die die Sprache selbst hat (ohne Rückfall). / only the keys the language itself has."""
   _laden()
   return {k: v[sprache_] for k, v in _K.items() if sprache_ in v}


def katalog_json(mit_uebersetzung=False):
   """Ganzer Katalog als JSON-fähiges dict (für die App beim Bau und zum Nachladen). Seit 0.9.1 mit allen Sprachen:
   "sprachen" = [{code, name, name_de, name_en}], je Sprache ein dict (de und en vollständig, weitere nur ihre
   eigenen Schlüssel – der Leser fällt auf en, dann de zurück).
   whole catalogue as a JSON-able dict (for the app at build time and for reloading). Since 0.9.1 with all
   languages: "sprachen" list, one dict per language (de and en complete, others only their own keys – the reader
   falls back to en, then de)."""
   _laden()
   d = {"version": version(), "sprachen": [
      {"code": c, "name": i.get("name", c), "name_de": i.get("name_de", i.get("name", c)),
       "name_en": i.get("name_en", i.get("name", c))} for c, i in _INFO.items()]}
   for c in _INFO:
      d[c] = alle(c) if c in SPRACHEN else roh(c)
   if mit_uebersetzung:
      d["uebersetzung"] = dict(_UE["en"])
   return d


def version():
   """Prüfsumme des Katalogs aller Sprachen (App lädt nur bei Änderung nach). / checksum of the catalogue."""
   _laden()
   h = hashlib.sha256()
   for k in sorted(_K):
      p = _K[k]
      h.update(("%s\0%s\0%s" % (k, p.get("de", ""), p.get("en", ""))).encode("utf-8"))
      for c in sorted(x for x in p if x not in SPRACHEN):
         h.update(("\0%s=%s" % (c, p[c])).encode("utf-8"))
      h.update(b"\n")
   return h.hexdigest()[:16]


# ----------------------------------------------------------------------------------------------- Prüfung / checks
_RE_PLATZ = re.compile(r"\{([a-z_]+)\}")


def glossar(code="en"):
   """[(deutsch, fremd)] aus [begriffe] (ohne Programmname) für eine Sprache. / glossary pairs for a language."""
   _laden()
   return [(v["de"], v[code]) for k, v in _K.items()
           if k.startswith("begriffe.") and not k.startswith("begriffe.programmname") and "de" in v and code in v]


# Ausnahmen: deutsche Wörter, die den Begriff nur enthalten, aber etwas anderes meinen
# exceptions: German words that merely contain the term but mean something else
_GLOSSAR_AUSNAHMEN = {
   "Kanal": ("Kanäle",),            # Plural wird gesondert geprüft / plural checked separately
   "Akku": ("Akkus", "Akkutyp", "Akkuwerkzeug", "Akku-Werkzeug", "Gastakku", "Akkuliste", "Akkunummer", "Akkuspannung"),
   "Meldung": ("Meldungsart", "Meldungen"),
   "Vorgang": ("Vorgänge",),
   "Recht": ("Rechte", "rechts", "Rechteck", "richtig", "Rechtschreibung"),
   "Zustand": ("Zustände",),
   "Benutzer": ("Benutzerkonto",),
}


def sprachbericht():
   """Mac-App 0.9.1: je Sprache {fehlend, ueberzaehlig, platzhalter, leer} gegenüber Deutsch (für das Prüfwerkzeug).
   per language {missing, surplus, placeholders, empty} compared with German (for the checking tool)."""
   _laden()
   erg = {}
   de_keys = {k for k, v in _K.items() if "de" in v}
   for code in _INFO:
      eigen = {k for k, v in _K.items() if code in v}
      r = {"fehlend": sorted(de_keys - eigen), "ueberzaehlig": sorted(eigen - de_keys), "platzhalter": [], "leer": []}
      for k in sorted(eigen & de_keys):
         w = _K[k][code]
         if not w.strip():
            r["leer"].append(k)
         if set(_RE_PLATZ.findall(_K[k]["de"])) != set(_RE_PLATZ.findall(w)):
            r["platzhalter"].append(k)
      if code != "de":
         for de, w in _UE.get(code, {}).items():
            if len(_RE_PL.findall(de)) != len(_RE_PL.findall(w)):
               r["platzhalter"].append("uebersetzung: %r" % de[:60])
      erg[code] = r
   return erg


def pruefen(nur_keyed=True):
   """Fehlerliste des Katalogs: doppelte Schlüssel, leere Texte, ungleiche Platzhalter, überzählige Schlüssel,
   Deutsch und Englisch vollständig, Begriffsverzeichnis je Sprache. Fehlende Schlüssel weiterer Sprachen sind KEIN
   Fehler (Rückfall), das Prüfwerkzeug listet sie. / list of catalogue problems; missing keys of further languages
   are NOT an error (fallback), the checking tool lists them."""
   _laden()
   f = []
   for sch, a, b in _DOPPELT:
      f.append("doppelt: %s (%s, %s)" % (sch, a, b))
   for code, r in sprachbericht().items():
      if code in SPRACHEN:
         for k in r["fehlend"]:
            f.append("fehlt in %s: %s" % (code, k))
      for k in r["ueberzaehlig"]:
         f.append("überzählig in %s (nicht im Deutschen): %s" % (code, k))
      for k in r["leer"]:
         f.append("leer (%s): %s" % (code, k))
      for k in r["platzhalter"]:
         if k.startswith("uebersetzung: "):
            if not nur_keyed:
               f.append("Platzhalter ungleich (Übersetzung %s): %s" % (code, k[14:]))
         else:
            f.append("Platzhalter ungleich (%s): %s" % (code, k))
   for code in _INFO:
      if code == "de":
         continue
      gl = glossar(code)
      for k, v in _K.items():
         if k.startswith("begriffe.") or "de" not in v or code not in v:
            continue
         for g_de, g_x in gl:
            if _enthaelt_begriff(v["de"], g_de) and g_x.lower().split()[0] not in v[code].lower():
               f.append("Begriff „%s“ → „%s“ fehlt (%s): %s" % (g_de, g_x, code, k))
   return f


def _enthaelt_begriff(text, begriff):
   """Begriff als eigenes Wort bzw. Wortanfang (nicht in einer Ausnahme). / term as a word (not an exception)."""
   aus = _GLOSSAR_AUSNAHMEN.get(begriff, ())
   text = _RE_PLATZ.sub("", text)                    # Platzhalter zählen nicht / placeholders do not count
   for m in re.finditer(re.escape(begriff), text, re.I):
      vor = text[m.start() - 1] if m.start() else " "
      if vor.isalpha():
         continue
      # Mac-App 0.9.0: „des Akkus“ ist Genitiv Einzahl (= „of the battery“) / genitive singular
      if begriff == "Akkus" and text[max(0, m.start() - 4):m.start()].lower() == "des ":
         continue
      wort = re.match(r"[\wÄÖÜäöüß-]+", text[m.start():])
      w = wort.group(0) if wort else begriff
      if any(w.lower().startswith(a.lower()) for a in aus):
         continue
      nach = text[m.end():m.end() + 1]
      if nach and (nach.isalpha() and nach not in "es"):
         continue
      return True
   return False


def lizenz_pfad():
   """Mac-App 0.8.10: Pfad des GPL-Texts (im Paket pyalc7t/LICENSE, im Quelltext src/LICENSE); ohne Qt.
   path of the GPL text (bundle pyalc7t/LICENSE, source src/LICENSE); no Qt."""
   hier = os.path.dirname(os.path.abspath(__file__))
   for p in (os.path.join(hier, "LICENSE"), os.path.join(os.path.dirname(hier), "LICENSE")):
      if os.path.isfile(p):
         return p
   return ""


def lizenz_text():
   """GPL-Text oder ein kurzer Verweis, wenn die Datei fehlt. / GPL text or a short pointer if missing."""
   p = lizenz_pfad()
   try:
      with open(p, encoding="utf-8", errors="replace") as f:
         return f.read()
   except OSError:
      return "GNU General Public License, Version 2 – https://www.gnu.org/licenses/old-licenses/gpl-2.0.html\n"
