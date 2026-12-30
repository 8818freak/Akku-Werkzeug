#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mathias Akku-Werkzeug 0.9.3.1: „Keine Texte mehr im Code!“ – Prüftest.
# Mathias Akku-Werkzeug 0.9.3.1: "No more texts in the code!" – checking test.
#
# Sucht per AST in allen Modulen unter src/pyalc7t (und src/start.py) jede Zeichenkette, die wie ein Text für
# Benutzer aussieht (Wörter, Satz, großgeschriebenes Wort, HTML-Text, JavaScript-Text in Webseiten). Solche Texte
# gehören in die Katalogdateien src/pyalc7t/texte/{de,en}/*.toml und werden im Code nur über ihren Schlüssel
# abgerufen (texte.t / KText / data-t). Ziel: 0 Treffer. Es gibt KEINE Altlast-Liste.
# searches via AST all modules under src/pyalc7t (and src/start.py) for every string that looks like a user text.
# Such texts belong in the catalogue files and are fetched in code only by key. Goal: 0 hits. NO legacy list.
#
# Ausnahmen nur nach Kategorie (siehe AUSNAHMEN unten und Doku/Texte_Konvention_0931.md), nie je Zeile; je Datei nur
# die ganz wenigen, einzeln begründeten Fälle in DATEI_AUSNAHMEN.
# exceptions only by category, never per line; per file only the very few, individually justified DATEI_AUSNAHMEN.
#
# Umgebung / environment:
#   PYALC7T_TEXTE_ZAEHLEN=1   nur zählen und Liste ausgeben, nicht scheitern (gilt bis zum Ende der Text-Runde)
#                             count and list only, do not fail (valid until the end of the text round)
#   PYALC7T_TEXTE_LISTE=pfad  vollständige Trefferliste (TSV: datei, zeile, art, text) dorthin schreiben
#                             write the full hit list (TSV) there
#   PYALC7T_TEXTE_DATEI=a.py,b.py   nur diese Dateien prüfen (für die Umsetzer je Gruppe)
#                                   check only these files (for the implementers of each group)
#
# Aufruf / call:  venv/bin/python3 -m unittest tests/test_keine_texte0931.py
#                 python3 tests/test_keine_texte0931.py --zaehlen     Zählung je Datei / count per file
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import ast
import collections
import os
import re
import sys
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(WURZEL, "src", "pyalc7t")

# ---------------------------------------------------------------------------------------------------------------------
# Ausnahmen je Datei – nur ganz wenige, jede einzeln begründet.
# per-file exceptions – very few, each individually justified.
DATEI_AUSNAHMEN = {
   # Die Textmaschine selbst: Programmname und „Sprache / Language“ bleiben laut Regel in allen Sprachen gleich,
   # die übrigen Zeichenketten sind Prüfmeldungen für Übersetzer/Entwickler (werkzeuge/sprachen_pruefen.py).
   # the text engine itself: program name and "Sprache / Language" stay identical in all languages by rule; the
   # other strings are check messages for translators/developers.
   "texte.py",
   # Geräte-Emulatoren: Entwicklerwerkzeuge ohne Oberfläche, antworten im Geräteprotokoll.
   # device emulators: developer tools without UI, answer in the device protocol.
   "emulator.py",
   "emulator_skyrc.py",
}

# ---------------------------------------------------------------------------------------------------------------------
# Kategorie-Ausnahmen über den Zusammenhang (Aufrufe, deren Zeichenketten-Argumente keine Anzeigetexte sind).
# category exceptions by context (calls whose string arguments are not display texts).

# Kategorie „Schlüssel/Bezeichner“: Katalogabruf und Zugriff über Schlüssel – das Argument IST der Schlüssel.
# category "keys/identifiers": catalogue access and access by key – the argument IS the key.
KATALOG_AUFRUFE = {"t", "_t", "tt", "KText", "beide", "hat", "t_", "text_key", "schluessel"}
# Kategorie „Kennung“: deutsches Wort als gespeicherter Bezeichner (Datenbankwert, Dateiformat, Geräteprotokoll),
# ausdrücklich markiert mit texte.kennung("…"); angezeigt wird es nur über einen Katalogschlüssel.
# category "identifier": German word as stored identifier, explicitly marked with texte.kennung("…"); it is shown only
# through a catalogue key.
KENNUNG_AUFRUFE = {"kennung"}
# Kategorie „nur für Entwickler“: assert-Meldungen und NotImplementedError. / developer-only: assert, NotImplementedError.
ENTWICKLER_FEHLER = {"NotImplementedError", "AssertionError"}
SCHLUESSEL_AUFRUFE = {
   "get", "pop", "setdefault", "getattr", "setattr", "hasattr", "delattr", "getenv", "putenv", "index", "count",
   "startswith", "endswith", "find", "rfind", "rindex", "split", "rsplit", "partition", "rpartition", "strip",
   "lstrip", "rstrip", "removeprefix", "removesuffix", "isinstance", "issubclass", "fromkeys", "has_section",
   "setObjectName", "objectName", "setProperty", "property", "findChild", "findChildren", "value", "setValue",
   "contains", "remove", "beginGroup", "QSettings", "attrib", "getint", "getfloat", "getboolean", "getheader",
   "send_header", "add_header", "getheaders", "header", "namedtuple", "Enum", "field", "cookie", "SimpleCookie",
   "set_cookie", "dest", "metavar", "register", "Signal", "Slot", "Property",
   "hexdigest", "new", "pbkdf2_hmac", "sha256", "md5", "hmac", "translate", "maketrans",
}
# Kategorie „Daten-Formate“: Kodierung, Zeit-/Zahlformate, Strukturen, Dateien, Pfade, Regex, SQL, JSON, CSV.
# category "data formats": encodings, date/number formats, structures, files, paths, regex, SQL, JSON, CSV.
FORMAT_AUFRUFE = {
   "encode", "decode", "strftime", "strptime", "fromisoformat", "pack", "unpack", "unpack_from", "pack_into",
   "Struct", "calcsize", "compile", "match", "fullmatch", "search", "sub", "subn", "findall", "finditer", "escape",
   "execute", "executemany", "executescript", "open", "join", "exists", "isfile", "isdir", "makedirs", "mkdir",
   "listdir", "glob", "iglob", "expanduser", "expandvars", "abspath", "realpath", "dirname", "basename",
   "splitext", "relpath", "normpath", "Path", "joinpath", "with_suffix", "with_name", "rename", "replace_file",
   "unlink", "rmtree", "copy", "copy2", "copyfile", "move", "chmod", "stat", "utime", "loads", "dumps", "load",
   "dump", "reader", "writer", "DictReader", "DictWriter", "urlopen", "Request", "urlparse", "urlencode", "quote",
   "unquote", "parse_qs", "urljoin", "QUrl", "fromLocalFile", "QColor", "QFont", "QFontDatabase", "QIcon",
   "QPixmap", "QImage", "fromTheme", "setStyleSheet", "setFamily", "setFamilies", "QKeySequence", "setShortcut",
   "QRegularExpression", "setInputMask", "setDisplayFormat", "fromString", "toString", "Decimal", "int", "float",
   "bytes", "bytearray", "fromhex", "b64decode", "b64encode", "zfill", "ljust", "rjust", "center", "format_map",
   "time_ns", "datetime", "date", "getLogger", "getChild", "setLevel", "Formatter", "FileHandler",
   "RotatingFileHandler", "import_module", "__import__", "find_spec", "resource", "files", "load_source",
   "setApplicationName", "setOrganizationName", "setOrganizationDomain", "setDesktopFileName",
   "setApplicationDisplayName", "Popen", "run", "call", "check_call", "check_output", "system", "spawn",
   "execv", "execvp", "osascript", "setData", "mimeData", "setUrls", "hasFormat", "addLibraryPath",
   "setAttribute", "setEnabled", "connect", "emit", "socket", "bind", "inet_aton", "inet_pton",
   "getaddrinfo", "gethostbyname", "Serial", "serial_for_url", "hid", "open_path", "device", "tomllib",
   "setDefaultSuffix", "setNameFilter", "setMimeTypeFilters", "selectFile", "setDirectory", "QFileInfo", "QDir",
   "QFile", "QStandardPaths", "writableLocation", "environ", "setenv", "unsetenv", "QProcess", "start",
   "startDetached", "setProgram", "setArguments", "QLocale", "setFormat", "readEntry", "writeEntry",
}
# Kategorie „Protokoll-/Konsolenausgaben nur für Entwickler“: Logger-Aufrufe (protokoll.py) und warnings.
# category "log/console output for developers only": logger calls and warnings.
PROTOKOLL_METHODEN = {"debug", "info", "warning", "warn", "error", "exception", "critical", "log", "fatal"}
PROTOKOLL_EMPFAENGER = re.compile(r"(^|_)(p?log|logger|logging|protokoll|warnings|LOG|_plog|plog)$", re.I)

# Kategorie „AppleScript/Shell“: Befehlszeilen und Skripte für das Betriebssystem.
# category "AppleScript/shell": command lines and scripts for the operating system.
_RE_SKRIPT = re.compile(r"^\s*(tell application|osascript|display (dialog|notification)|do shell script|"
                        r"#!/|set -e|powershell|cmd /c|sudo |systemctl |apt(-get)? |launchctl |reg (add|query)|"
                        r"schtasks|defaults (read|write)|open -a |"
                        # AppleScript-Folgezeilen (mehrzeilige Skripte als Liste von Zeilen) / AppleScript follow lines
                        r"end (tell|if|repeat|try)\b|tell [\w\" ]+ of |make new |set [\w ]+ to |"
                        r"(keystroke|click) [\w\"]|activate$|delay \d)", re.I)
# Kategorie „Quellenangaben“: Literatur/Daten mit Link oder DOI (Namen der Urheber bleiben, wie sie sind).
# category "sources": references with link or DOI (author names stay as they are).
# Lizenzkürzel (CC BY, CC0) allein machen noch keine Quellenangabe – nur zusammen mit Link oder DOI; ein Satz wie
# „Daten unter CC BY frei nutzbar“ ist ein Text. / licence tags alone are no source reference – only with link/DOI.
_RE_QUELLE = re.compile(r"(doi\.org/|\bdoi:|zenodo\.|https?://\S+.*\(\d{4}\)|\(\d{4}\).*https?://|"
                        r"\bCC([- ]BY|0)\b.*(https?://|\bdoi)|(https?://|\bdoi).*\bCC([- ]BY|0)\b|Fraunhofer|ISBN)",
                        re.I)
# Kategorie „Code statt Text“: SQL, CSS, reguläre Ausdrücke, Format-Vorlagen ohne Wörter.
# category "code instead of text": SQL, CSS, regular expressions, format templates without words.
_RE_SQL = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|CREATE|DROP|ALTER|PRAGMA|BEGIN|COMMIT|REPLACE|WITH|VACUUM|"
                     r"ATTACH|DETACH|ANALYZE|REINDEX)\b|\b(FROM|WHERE|VALUES|INTEGER|PRIMARY KEY|NOT NULL|DEFAULT|TEXT|REAL|"
                     r"BLOB|ORDER BY|GROUP BY|LIMIT|JOIN|AND|OR|IS NULL|LIKE|ESCAPE|COLLATE|ASC|DESC)\b")
# Kategorie „Daten-Formate“: MIME-Typen und Dateinamen-Muster. / category "data formats": MIME types, file names.
_RE_MIME = re.compile(r"^(text|application|image|audio|video|multipart|font)/[\w.+-]+(\s*;.*)?$")
_RE_DATEINAME = re.compile(r"^[\w%{}().\-*?]+\.[A-Za-z0-9]{2,5}$")
_RE_CSS = re.compile(r"[a-z-]+\s*:\s*[^;{}]+;|^\s*[.#@:a-zA-Z][^{}]*\{[^}]*\}\s*$|\{[^}]*(color|margin|padding|"
                     r"font|border|display|background)[^}]*\}")
_RE_REGEX = re.compile(r"(\\[dswbDSWB]|\(\?[:P!=<]|\[\^|\.\*|\.\+|\\\.|\|\(|\)\?|\{\d+,?\d*\}|^\^|\$$)")

# Kategorie „Zahl + Einheit“: Einheiten und Kurzzeichen, die in allen Sprachen gleich sind.
# category "number + unit": units and symbols identical in all languages.
EINHEITEN = {"mAh", "Ah", "mA", "A", "µA", "uA", "V", "mV", "µV", "W", "mW", "kW", "Wh", "mWh", "kWh", "Ω", "mΩ",
             "mOhm", "Ohm", "kΩ", "°C", "°F", "K", "C", "s", "ms", "µs", "min", "h", "d", "Hz", "kHz", "MHz",
             "B", "kB", "KB", "MB", "GB", "KiB", "MiB", "GiB", "bit", "Bit", "bps", "Bd", "baud", "Baud", "dpi", "mm",
             "cm", "m", "g", "kg", "mg", "pt", "px", "%", "x", "×", "V/Zelle", "mV/K", "mV/Zelle", "C-Rate", "dB",
             "rpm", "mAh/g", "Wh/kg", "mΩ/Zelle", "A/h", "V/h", "mV/min", "°", "ppm", "rel."}

# Bezeichner, Marken, Abkürzungen und Fremdnamen, die keine Übersetzung brauchen (Eigennamen).
# identifiers, brands, abbreviations and foreign names that need no translation (proper names).
EIGENNAMEN = {
   "ALC", "ALM", "SkyRC", "ELV", "Voltcraft", "Robbe", "MC3000", "ChargeProfessional", "BatteryView", "Android",
   "Windows", "Linux", "macOS", "Darwin", "Mac", "Raspberry", "Pi", "MQTT", "HTTP", "HTTPS", "JSON", "TOML", "CSV",
   "PDF", "ZPL", "USB", "HID", "RS232", "RS-232", "COM", "Bluetooth", "WLAN", "LAN", "QR", "DataMatrix", "GitHub",
   "Python", "PySide6", "Qt", "SQLite", "Brother", "Zebra", "Dymo", "NiMH", "NiCd", "NiZn", "LiPo", "LiFePO4",
   "LiHV", "LTO", "Li-Ion", "AGM", "EFB", "TPPL", "Pb", "CC", "CV", "CCCV", "BMS", "EAN", "GTIN", "UTF-8", "OK",
   "API", "URL", "IP", "IPv4", "IPv6", "TLS", "SSL", "CA", "UID", "PID", "VID", "ID", "Unix", "Ubuntu", "Debian",
   "Homebrew", "Finder", "Explorer", "Gatekeeper", "Fraunhofer", "ISI", "TUM", "Zenodo", "Mathias", "Helvetica",
   "Arial", "Menlo", "Monaco", "Consolas", "Courier", "Segoe", "UI", "Sans", "Serif", "Mono", "DejaVu", "Liberation",
   "Noto", "Inter", "Roboto", "Ubuntu", "Cantarell", "JetBrains", "SF", "Pro", "Display", "Text", "Lucida", "Grande",
   "Tahoma", "Verdana", "Inc", "GmbH", "Co", "KG", "AG", "Ltd", "CE", "RoHS", "IEC", "DIN", "EN", "JIS", "ANSI",
   "Bearer", "Basic", "pyalc7t", "Expert", "None", "True", "False", "Null", "NaN", "Sony", "Panasonic", "Eneloop", "Varta", "Duracell", "Energizer", "Yuasa", "Samsung", "LG", "Molicel",
}

# ---------------------------------------------------------------------------------------------------------------------
# Kategorie „in allen Sprachen gleich“ (Regel Mathias): Programmname und Beschriftung der Sprachwahl.
# category "identical in all languages" (rule): program name and the language-choice label.
FEST_GLEICH = {"Mathias Akku-Werkzeug", "Sprache / Language"}

# Kleingeschriebene deutsche Wörter, die (fast) nie Bezeichner sind: Zeit-/Funktionswörter und Zustandswörter, die im
# Programm angezeigt werden. Ein solches Wort allein („heute“, „ seit “, „am“) oder großgeschrieben („AUSGEMUSTERT“)
# ist ein Text. Wird so ein Wort als gespeicherter Wert gebraucht, gehört es in texte.kennung("…").
# lower-case German words that are (almost) never identifiers; alone or in capitals they are a text. Used as a stored
# value, such a word belongs in texte.kennung("…").
KLEINWOERTER = {
   "heute", "gestern", "morgen", "seit", "am", "um", "bis", "vom", "zum", "zur", "beim", "auf", "bei", "mit",
   "ohne", "für", "über", "unter", "nach", "vor", "und", "oder", "nicht", "kein", "keine", "noch", "schon", "jetzt",
   "nie", "immer", "bitte", "unbekannt", "bekannt", "ausgemustert", "aus", "etwa", "gesamt", "insgesamt", "zuletzt",
   "zuerst", "danach", "dann", "läuft", "fällig", "gestoppt", "abgebrochen", "gesperrt", "gelöscht", "fehlt",
   "geladen", "entladen", "beendet", "verbunden", "getrennt", "ja", "nein", "alle", "keiner", "neu", "frei", "an",
   "laden", "fertig", "voll", "leer", "dauert", "weiter", "zurück", "erledigt", "offen",
}

_RE_PLATZ = re.compile(r"%(?:\([A-Za-z_0-9]+\))?[-+0# ]*\*?\d*(?:\.\*?\d+)?[sdifgexXrc%]|\{[^{}]*\}")
_RE_TAG = re.compile(r"<[^<>]*>")
_RE_ENTITY = re.compile(r"&(#\d+|#x[0-9a-fA-F]+|[a-zA-Z]+);")
_RE_URL = re.compile(r"(https?|file|mailto|ftp)://\S+|www\.\S+|\b[\w.-]+@[\w.-]+\.\w+")
_RE_PFAD = re.compile(r"(^|\s)(~?/[\w.\-/*~#?&=%]*|[A-Za-z]:\\[\w.\\ -]*|\.{0,2}/[\w.\-/]+|[\w-]+(\.[\w-]+)*\.(py|toml|json|"
                      r"csv|txt|md|pdf|png|svg|ico|icns|db|sqlite|log|lnk|app|exe|zip|tsv|html|css|js|xml|ini|plist|"
                      r"desktop|service|sh|bat|ps1|cfg|bak|tmp|lck|lock|jsonl|ttf|otf|zpl|bin|hex|bmp|jpg|jpeg|gif))"
                      r"(?=\s|$)")
_RE_WORT = re.compile(r"[A-Za-zÄÖÜäöüßÀ-ÿ][A-Za-zÄÖÜäöüßÀ-ÿ'’-]*")
_RE_UMLAUT = re.compile(r"[ÄÖÜäöüß]")
_RE_BEZEICHNER = re.compile(r"^[A-Za-z_][\w.\-:/+#@]*$")
_RE_ZAHLWORT = re.compile(r"^[\d\s.,:;+\-±–/()%×x*=<>≤≥~≈°]*$")


def _woerter(s):
   """Wörter eines Textes nach Abzug von Platzhaltern, HTML, Links, Pfaden, Einheiten und Eigennamen.
   words of a text after removing placeholders, HTML, links, paths, units and proper names."""
   s = _RE_URL.sub(" ", s)
   s = _RE_TAG.sub(" ", s)
   # angeschnittene Tags am Anfang/Ende – nur echte Tag-Syntax, sonst schluckte „… Zahl > 0 sein“ den Satz davor
   # cut-off tags at start/end – real tag syntax only, otherwise "… number > 0" swallowed the sentence before it
   s = re.sub(r"<[A-Za-z/][^<>]*$|^\s*(/?[A-Za-z][\w-]*)?(\s+[\w:-]+(\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]*))?)*\s*/?>",
              " ", s)
   s = _RE_ENTITY.sub(" ", s)
   s = _RE_PLATZ.sub(" ", s)
   s = _RE_PFAD.sub(" ", s)
   return [w for w in _RE_WORT.findall(s) if w.strip("'’-") and w not in EINHEITEN and w not in EIGENNAMEN]


def textart(s):
   """Liefert eine Kurzbezeichnung, wenn s wie ein Text für Benutzer aussieht, sonst None.
   returns a short label if s looks like a user text, else None."""
   if not isinstance(s, str):
      return None
   roh = s.strip()
   if roh in FEST_GLEICH:                          # Regel: in allen Sprachen gleich / rule: same in all languages
      return None
   if len(roh) < 2 or _RE_ZAHLWORT.match(roh):
      return None
   if all(z.lstrip().startswith("#") for z in roh.splitlines() if z.strip()):
      return None                                  # Kopfzeilen der Meßdateien = Dateiformat / measurement file header
   if _RE_SKRIPT.search(roh):                      # AppleScript/Shell
      return None
   if _RE_QUELLE.search(roh):                      # Quellenangabe / source reference
      return None
   if _RE_SQL.search(roh) and re.search(r"\b[A-Z]{3,}\b", roh) and not _RE_UMLAUT.search(roh):
      return None
   if _RE_MIME.match(roh) or _RE_DATEINAME.match(roh):
      return None
   if _RE_CSS.search(roh) and not re.search(r"[.!?]\s|\s(und|oder|der|die|das|the|and|or)\s", roh):
      return None
   if re.match(r"^\.[\w-]+$", roh):                # Dateiendung („.neu“, „.bak“) / file extension
      return None
   kern = roh.strip(" .:!?…·,;()–-")
   if kern.lower() in KLEINWOERTER and (kern.islower() or kern.isupper()):
      return "kleinwort"                           # „heute“, „ seit “, „am“, „AUSGEMUSTERT“
   if _RE_BEZEICHNER.match(roh) and not _RE_UMLAUT.search(roh):
      # ein Wort ohne Leerzeichen: nur Text, wenn es wie ein großgeschriebenes Wort aussieht („Starter“, „Marke“)
      # one token without spaces: text only if it looks like a capitalised word
      if not re.match(r"^[A-ZÄÖÜ][a-zäöüß]+(-[A-ZÄÖÜa-zäöüß][a-zäöüß]+)*[.:!?…]?$", roh) or roh in EIGENNAMEN \
            or len(roh.rstrip(".:!?…")) < 3:
         return None
   if _RE_REGEX.search(roh) and " " not in roh.strip():
      return None
   w = _woerter(roh)
   if not w:
      return None
   # deutsches Kleinwort allein oder in Großbuchstaben (AUSGEMUSTERT) / German small word alone or in capitals
   if len(w) == 1 and w[0].lower() in KLEINWOERTER and (w[0].islower() or w[0].isupper()):
      return "kleinwort"
   lang = [x for x in w if len(x) >= 3]
   if not lang:
      return None
   # mehrere Wörter oder ein Wort mit Großbuchstaben/Umlaut → Text
   # several words or one word with capital/umlaut → text
   if len(lang) >= 2:
      return "satz"
   x = lang[0]
   if x[:1].isupper() and not x.isupper() and not re.search(r"[A-Z]", x[1:]):
      return "wort"
   if _RE_UMLAUT.search(x):
      return "wort"
   # kleines Einzelwort mit Satzzeichen/Leerzeichen drumherum („· gesamt“, „, ausgemustert“) – kein Schlüssel
   # small single word with punctuation/space around it – not a key
   if len(x) >= 4 and x.isalpha() and x.islower() and re.search(r"[\s·,;:()–]", roh) \
         and not _RE_BEZEICHNER.match(roh) and not re.search(r"[=<>\"'_]|\w:\S|^:", roh):
      return "wort"
   return None


# ---------------------------------------------------------------------------------------------------------------------
# HTML/JavaScript in Zeichenketten (Webseiten): Textknoten und sichtbare Attribute sowie JS-Zeichenketten.
# HTML/JavaScript inside strings (web pages): text nodes and visible attributes as well as JS strings.
_RE_SCRIPT = re.compile(r"<script\b[^>]*>(.*?)</script>", re.S | re.I)
_RE_STYLE = re.compile(r"<style\b[^>]*>.*?</style>", re.S | re.I)
_RE_ATTR = re.compile(r"\b(title|placeholder|alt|aria-label|label|value|content)\s*=\s*(\"[^\"]*\"|'[^']*')", re.I)
_RE_JS_STR = re.compile(r"(?<![\w$])(\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\]|\\.)*`)")
_RE_JS_SCHL = re.compile(r"(?:\bt|\btp|\btt|getElementById|querySelector(?:All)?|addEventListener|"
                         r"classList\.\w+|setAttribute|getAttribute|removeAttribute|fetch|api|holen|senden|"
                         r"localStorage\.\w+|sessionStorage\.\w+|createElement|dataset\.\w+|style\.\w+|"
                         r"\bin\b|===?|!==?|case|split|join|replace|startsWith|endsWith|includes|indexOf|"
                         r"toFixed|toLocaleString|padStart|matchMedia|URLSearchParams|encodeURIComponent)\s*\(?\s*$")
_RE_HTML_MARKER = re.compile(r"<(/?)(div|span|p|a|h[1-6]|li|ul|ol|table|tr|td|th|button|label|input|select|option|"
                             r"form|section|header|footer|nav|main|b|i|em|strong|small|br|hr|img|details|summary|"
                             r"dl|dt|dd|code|pre|html|head|body|title|meta|link|script|style|textarea|fieldset|"
                             r"legend|svg|caption|thead|tbody|kbd|sup|sub|figure|figcaption|dialog|template)\b", re.I)
_RE_JS_MARKER = re.compile(r"\b(function|const|let|var|=>|document\.|window\.|return)\b")


def _js_zeichenketten(js):
   """Zeichenketten eines JavaScript-Stücks der Reihe nach (Kommentare, Regex-Literale und ${…} beachtet):
   [(inhalt, davor)]. / strings of a JavaScript snippet in order (comments, regex literals and ${…} respected)."""
   erg, i, n = [], 0, len(js)
   letzt = ""                                       # letztes bedeutsames Zeichen / last significant char
   while i < n:
      c = js[i]
      if js.startswith("//", i):
         j = js.find("\n", i)
         i = n if j < 0 else j
         continue
      if js.startswith("/*", i):
         j = js.find("*/", i + 2)
         i = n if j < 0 else j + 2
         continue
      if c == "/" and (letzt == "" or letzt in "(,=:[!&|?{};+-*%<>~^"):
         j, klasse = i + 1, False                  # Regex-Literal überspringen / skip regex literal
         while j < n and js[j] != "\n":
            if js[j] == "\\":
               j += 2
               continue
            if js[j] == "[":
               klasse = True
            elif js[j] == "]":
               klasse = False
            elif js[j] == "/" and not klasse:
               break
            j += 1
         i, letzt = j + 1, "x"
         continue
      if c in "\"'`":
         j, teile, tiefe = i + 1, [], 0
         while j < n:
            d = js[j]
            if d == "\\":
               teile.append(js[j:j + 2])
               j += 2
               continue
            if c == "`" and js.startswith("${", j):
               k, tiefe = j + 2, 1                     # eingebetteter Ausdruck / embedded expression
               while k < n and tiefe:
                  tiefe += {"{": 1, "}": -1}.get(js[k], 0)
                  k += 1
               erg.extend(_js_zeichenketten(js[j + 2:k - 1]))
               teile.append("{}")
               j = k
               continue
            if d == c or (d == "\n" and c != "`"):
               break
            teile.append(d)
            j += 1
         erg.append(("".join(teile), js[max(0, i - 40):i]))
         i, letzt = j + 1, "x"
         continue
      if not c.isspace():
         letzt = c
      i += 1
   return erg


# Kategorie „Daten-Formate“ in Webseiten: Abfrageteile einer URL („akkus?grenze=100&ab=“, „&zweck=voll“).
# category "data formats" in web pages: query parts of a URL.
_RE_URL_TEIL = re.compile(r"^[\w/.-]*[?&][\w.%-]+=[\w.%-]*(&[\w.%-]+=[\w.%-]*)*&?$")
# Kategorie „Schlüssel/Bezeichner“: CSS-Klassen, die per className/classList gesetzt werden („klein gut“).
# category "keys/identifiers": CSS classes set via className/classList.
_RE_CSS_KLASSE_ZUWEISUNG = re.compile(r"(className\s*\+?=|classList\.\w+\(|class=)\s*[^;]*$")
_CSS_KLASSEN = None


def css_klassen():
   """Alle CSS-Klassen, die in den Stilblöcken der Webseiten definiert sind (.name{…}, .a,.b{…}, #x.name{…}).
   all CSS classes defined in the style blocks of the web pages."""
   global _CSS_KLASSEN
   if _CSS_KLASSEN is None:
      erg = set()
      for n in ("webseiten.py", "httpdienst.py"):
         p = os.path.join(SRC, n)
         if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
               q = f.read()
            for m in re.finditer(r"([^{}]*)\{[^{}]*\}", q):
               erg.update(re.findall(r"\.([a-z][\w-]*)", m.group(1)))
      _CSS_KLASSEN = erg
   return _CSS_KLASSEN


def _ist_klassenliste(s, davor=""):
   """True für „klein gut“, „satz fehler“: nur Wörter, die als CSS-Klassen definiert sind (oder className-Zuweisung).
   True for a plain list of defined CSS classes (or a className assignment)."""
   w = s.split()
   if not w or not all(re.match(r"^[a-z][\w-]*$", x) for x in w):
      return False
   return bool(_RE_CSS_KLASSE_ZUWEISUNG.search(davor)) or (len(w) >= 2 and all(x in css_klassen() for x in w))


# Bruchstücke von HTML-Attributen, wie sie beim Zusammensetzen in JavaScript/Python entstehen:
# ' onchange="aendern(\'', '" maxlength="40" value="', '" role="group" aria-label="', '" style="…">✔ '.
# HTML attribute fragments as produced when assembling markup in JavaScript/Python.
_RE_ATTR_GANZ = re.compile(r"""[\w:-]+\s*=\s*("[^"]*"|'[^']*')""")
_RE_ATTR_OFFEN = re.compile(r"""[\w:-]+\s*=\s*["'].*$""", re.S)
_RE_ATTR_FORTSETZUNG = re.compile(r"""^([^"<>]*?)["'](?=[\s>/]|$)""")


def _bruchstueck_teile(s):
   """Kandidaten für sichtbaren Text in einem HTML-Bruchstück: sichtbare Attributwerte und Textknoten; Attributsyntax
   und Code in Attributen (onclick="…") fallen weg. Kein Bruchstück → [s].
   candidates for visible text in an HTML fragment: visible attribute values and text nodes; attribute syntax and code
   in attributes are dropped. No fragment → [s]."""
   if not (_RE_ATTR_GANZ.search(s) or _RE_ATTR_OFFEN.search(s) or re.search(r"""^[^"'<>]*["']\s*[\w:-]+\s*=|>""",
                                                                               s)):
      return [s]
   erg = []
   for m in _RE_ATTR.finditer(s):                       # title="…", placeholder="…" … bleiben Text / stay text
      v = m.group(2)[1:-1]
      if not (m.group(1).lower() in ("value", "content") and not re.search(r"\s", v)):
         erg.append(v)
   r = _RE_ATTR_GANZ.sub(" ", s)
   r = _RE_ATTR_OFFEN.sub(" ", r)
   m = _RE_ATTR_FORTSETZUNG.match(r)                    # Rest eines Attributwerts vom vorigen Stück / continuation
   if m:
      vorn, r = m.group(1), r[m.end():]
      if not re.search(r"[(){};=]", vorn):            # Code im Attribut fällt weg / code in an attribute is dropped
         erg.append(vorn)
   erg.extend(re.split(r"[<>]", r))
   return [x.strip() for x in erg if x.strip() and x.strip() not in ("\"", "'", "/")]


def _js_texte(js):
   """Zeichenketten in JavaScript, die wie Text aussehen (ohne Schlüssel-Zusammenhänge wie t("…")).
   strings in JavaScript that look like text (without key contexts such as t("…"))."""
   for inhalt, davor in _js_zeichenketten(js):
      if _RE_JS_SCHL.search(davor) or (inhalt + "\" in") in js or (inhalt + "' in") in js:
         continue
      if inhalt.startswith(("/", "#", ".", "data-", "http")):
         continue
      if _RE_URL_TEIL.match(inhalt.strip()) or _ist_klassenliste(inhalt, davor):
         continue
      if _RE_HTML_MARKER.search(inhalt):
         for x in _html_texte(inhalt, auch_js=False):
            yield x
         continue
      for teil in _bruchstueck_teile(inhalt):
         art = textart(teil)
         # ein Kleinwort allein ist in JavaScript ein Wert („aus“, „alle“, „auf“); Texte kommen dort nur über t()
         # a lone small word is a value in JavaScript; texts come only through t() there
         if art and not (art == "kleinwort" and teil.strip().lower() in KLEINWOERTER):
            yield teil


def _html_texte(s, auch_js=True):
   """Sichtbare Texte in einem HTML-Stück: Textknoten, title/placeholder/alt/… und (auf Wunsch) JS-Zeichenketten.
   visible texts in an HTML snippet: text nodes, title/placeholder/alt/… and (optionally) JS strings."""
   if auch_js:
      for m in _RE_SCRIPT.finditer(s):
         for x in _js_texte(m.group(1)):
            yield x
   s = _RE_SCRIPT.sub(" ", s)
   s = _RE_STYLE.sub(" ", s)
   for m in _RE_ATTR.finditer(s):
      v = m.group(2)[1:-1]
      if m.group(1).lower() in ("value", "content") and not re.search(r"\s", v):
         continue
      if textart(v):
         yield v
   for teil in re.split(r"<[^<>]*>", s):
      teil = _RE_ENTITY.sub(" ", teil).strip()
      for x in (_bruchstueck_teile(teil) if teil else []):
         if textart(x):
            yield x


# ---------------------------------------------------------------------------------------------------------------------
def _name(f):
   """Letzter Namensteil eines Aufrufs. / last name part of a call."""
   if isinstance(f, ast.Attribute):
      return f.attr
   if isinstance(f, ast.Name):
      return f.id
   return ""


def _empfaenger(f):
   """Name des Empfängers bei obj.methode(…). / receiver name for obj.method(…)."""
   if isinstance(f, ast.Attribute):
      v = f.value
      if isinstance(v, ast.Name):
         return v.id
      if isinstance(v, ast.Attribute):
         return v.attr
      if isinstance(v, ast.Call):
         return _name(v.func)
   return ""


def _vorlage(n):
   """Text einer f-Zeichenkette mit {} für eingesetzte Werte. / text of an f-string with {} for inserted values."""
   return "".join(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else "{}" for v in n.values)


def _docstring_knoten(baum):
   """Alle Docstring-Konstanten (Modul, Klasse, Funktion). / all docstring constants."""
   erg = set()
   for n in ast.walk(baum):
      if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body:
         k = n.body[0]
         if isinstance(k, ast.Expr) and isinstance(k.value, ast.Constant) and isinstance(k.value.value, str):
            erg.add(id(k.value))
   return erg


# Knoten, durch die ein Text unverändert „hindurchgeht“ (Verkettung, Auswahl, Sammlung).
# nodes a text passes through unchanged (concatenation, choice, collection).
_DURCHLAESSIG = (ast.BinOp, ast.JoinedStr, ast.FormattedValue, ast.IfExp, ast.BoolOp, ast.Tuple, ast.List, ast.Set,
                 ast.Starred)
# Aufrufe, bei denen nur das erste Argument ein Schlüssel ist (weitere = Vorgabewert, kann Text sein).
# calls where only the first argument is a key (further ones = default value, may be text).
_ERSTES_ARG_SCHLUESSEL = {"get", "pop", "setdefault", "value", "getenv", "property"}
# getattr/setattr/hasattr/delattr(obj, "name", …): der Attributname ist Argument 2 (Stelle 1); ein Vorgabewert
# (getattr Stelle 2) bzw. der gesetzte Wert (setattr Stelle 2) kann ein Text sein.
# the attribute name is argument 2 (index 1); a default (getattr) or the value set (setattr) may be a text.
_ATTRIBUT_AUFRUFE = {"getattr", "setattr", "hasattr", "delattr"}
_SCHLUESSEL_KW = {"encoding", "errors", "sep", "end", "mode", "newline", "dialect", "objectName", "delimiter",
                  "quotechar", "lineterminator", "format", "datefmt", "style", "fmt", "dest", "metavar", "key",
                  "schluessel", "art", "typ", "kennung", "family", "action", "choices", "type", "nargs"}


def _ausgenommen(knoten, eltern):
   """True, wenn eine Zeichenkette nach ihrem Zusammenhang kein Anzeigetext ist (Kategorie-Ausnahmen).
   True if a string is not a display text by its context (category exceptions)."""
   # 1. Ganze Teilbäume: Protokoll, Kennung, Entwickler-Fehler, assert (beliebig tief).
   #    whole subtrees: log, identifier, developer errors, assert (any depth).
   kind, n = knoten, eltern.get(id(knoten))
   while n is not None:
      if isinstance(n, ast.Assert) and kind is n.msg:
         return True
      if isinstance(n, ast.Call):
         f, emp = _name(n.func), _empfaenger(n.func)
         if f in KENNUNG_AUFRUFE or f in ENTWICKLER_FEHLER:
            return True
         if f in PROTOKOLL_METHODEN and PROTOKOLL_EMPFAENGER.search(emp or ""):
            return True
      if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module, ast.Lambda)):
         break
      kind, n = n, eltern.get(id(n))
   # 2. Unmittelbarer Zusammenhang (nur durch durchlässige Knoten hindurch).
   #    immediate context (only through pass-through nodes).
   kind, n = knoten, eltern.get(id(knoten))
   while isinstance(n, _DURCHLAESSIG):
      if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod) and kind is n.right:
         pass                                                 # Werte einer %-Vorlage / values of a %-template
      kind, n = n, eltern.get(id(n))
   if n is None:
      return False
   if isinstance(n, ast.Expr):                                # freistehend (Kommentar) / bare string
      return True
   if isinstance(n, ast.Compare):                             # Vergleich mit Schlüssel / comparison with a key
      return True
   if isinstance(n, ast.Subscript) and kind is n.slice:       # d["schluessel"]
      return True
   if isinstance(n, ast.Dict) and any(kind is k for k in n.keys):
      return True
   if isinstance(n, ast.keyword):
      if n.arg in _SCHLUESSEL_KW:
         return True
      n_call = eltern.get(id(n))
      f = _name(n_call.func) if isinstance(n_call, ast.Call) else ""
      return f in FORMAT_AUFRUFE or (f in SCHLUESSEL_AUFRUFE and f not in _ERSTES_ARG_SCHLUESSEL)
   if isinstance(n, ast.Attribute) and kind is n.value:      # "…".methode(…)
      return n.attr != "format"                               # nur .format ist eine Textvorlage / only .format is a template
   if isinstance(n, ast.Call):
      f = _name(n.func)
      if kind in n.args:
         i = n.args.index(kind)
         if f in KATALOG_AUFRUFE and i == 0:
            return True
         if f in _ATTRIBUT_AUFRUFE:
            return i == 1
         if f in _ERSTES_ARG_SCHLUESSEL:
            return i == 0
         if f in SCHLUESSEL_AUFRUFE or f in FORMAT_AUFRUFE:
            return True
   return False


# Kleinwörter allein („aus“, „unbekannt“, „alle“) sind im Programm oft gespeicherte Werte. Als Text zählen sie nur
# dort, wo sie sichtbar werden: als Argument einer Anzeige-Methode (Qt), als Wert in einem zusammengesetzten Text
# (+, %, f-Zeichenkette), als Antworttext (meldung/fehler/hinweis) oder als Argument eines eigenen Parameters namens
# text/titel/label. / small words alone are often stored values; they count as text only where they become visible.
ANZEIGE_AUFRUFE = {
   # Name → Argumentstellen mit Anzeigetext (None = alle) / name → argument positions holding display text
   "QLabel": {0}, "QPushButton": {0}, "QCheckBox": {0}, "QRadioButton": {0}, "QToolButton": {0}, "QGroupBox": {0},
   "QAction": {0}, "QTableWidgetItem": {0}, "QListWidgetItem": {0}, "QTreeWidgetItem": None, "QStandardItem": {0},
   "setText": {0}, "setTitle": {0}, "setToolTip": {0}, "setStatusTip": {0}, "setWhatsThis": {0},
   "setPlaceholderText": {0}, "setSpecialValueText": {0}, "setSuffix": {0}, "setPrefix": {0},
   "setHorizontalHeaderLabels": {0}, "setVerticalHeaderLabels": {0}, "setHeaderLabels": {0}, "setWindowTitle": {0},
   "setTabText": {1}, "addTab": {1}, "addRow": {0}, "addItem": {0}, "insertItem": {1}, "setItemText": {1},
   "information": {1, 2}, "warning": {1, 2}, "question": {1, 2}, "critical": {1, 2}, "showMessage": {0},
   "setLabelText": {0}, "addAction": {0}, "addMenu": {0}, "mitteilung": {0, 1}, "_mitteilung": {0, 1},
   "melden": {0}, "uebersetzen": {0}, "setHtml": {0}, "setPlainText": {0}, "drawText": None,
}
_RE_TEXT_PARAM = re.compile(r"text|titel|label|beschrift|hinweis|meldung|anzeige|caption", re.I)
_ANTWORT_SCHLUESSEL = {"meldung", "fehler", "hinweis", "text", "titel"}


def _parameter(baum):
   """Funktionsname → Parameternamen (ohne self/cls) der Funktionen einer Datei. / function name → parameter names."""
   erg = {}
   for n in ast.walk(baum):
      if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
         p = [a.arg for a in n.args.posonlyargs + n.args.args]
         erg[n.name] = p[1:] if p[:1] in (["self"], ["cls"]) else p
   return erg


def _kleinwort_sichtbar(knoten, eltern, parameter):
   """True, wenn ein Kleinwort allein an einer sichtbaren Stelle steht (siehe ANZEIGE_AUFRUFE).
   True if a lone small word sits at a visible place."""
   kind, n = knoten, eltern.get(id(knoten))
   while isinstance(n, _DURCHLAESSIG):
      if isinstance(n, ast.JoinedStr) or (isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Mod))):
         return True                                   # Teil eines zusammengesetzten Textes / part of a text
      kind, n = n, eltern.get(id(n))
   if isinstance(n, ast.Dict):
      return any(v is kind and isinstance(k, ast.Constant) and k.value in _ANTWORT_SCHLUESSEL
                 for k, v in zip(n.keys, n.values))
   if isinstance(n, ast.keyword):
      return n.arg in _ANTWORT_SCHLUESSEL
   if isinstance(n, ast.Call) and kind in n.args:
      f, i = _name(n.func), n.args.index(kind)
      if f in ANZEIGE_AUFRUFE:
         return ANZEIGE_AUFRUFE[f] is None or i in ANZEIGE_AUFRUFE[f]
      p = parameter.get(f)
      return bool(p and i < len(p) and _RE_TEXT_PARAM.search(p[i]))
   return False


def _ist_html(s):
   return bool(_RE_HTML_MARKER.search(s))


def _ist_js(s):
   return bool(re.search(r"(^|\n)\s*(const|let|var|function|async function)\s", s)) or (
      len(_RE_JS_MARKER.findall(s)) >= 2 and ("{" in s or ";" in s))


def funde_datei(pfad):
   """[(zeile, art, text)] einer Datei. / hits of one file."""
   with open(pfad, encoding="utf-8") as f:
      quelle = f.read()
   baum = ast.parse(quelle, pfad)
   eltern = {}
   for n in ast.walk(baum):
      for c in ast.iter_child_nodes(n):
         eltern[id(c)] = n
   doc = _docstring_knoten(baum)
   parameter = _parameter(baum)
   erg = []
   gesehen = set()
   for n in ast.walk(baum):
      if isinstance(n, ast.JoinedStr):
         s = _vorlage(n)
         for v in n.values:
            gesehen.add(id(v))
      elif isinstance(n, ast.Constant) and isinstance(n.value, str):
         if id(n) in gesehen or id(n) in doc:
            continue
         s = n.value
      else:
         continue
      if _ausgenommen(n, eltern):
         continue
      if _ist_html(s) or _ist_js(s):
         js = _ist_js(s) and not s.lstrip().startswith("<")
         texte_ = list(_js_texte(s)) if js else list(_html_texte(s))
         for x in texte_:
            erg.append((n.lineno, "web", x))
         continue
      art = textart(s)
      if art == "kleinwort" and s.strip().lower() in KLEINWOERTER and not _kleinwort_sichtbar(n, eltern, parameter):
         continue                                    # gespeicherter Wert / stored value
      if art:
         erg.append((n.lineno, art, s))
   return erg


def dateien():
   """Alle zu prüfenden Python-Dateien (ohne Sicherungen *.vor-*). / all Python files to check (without backups)."""
   wahl = [x.strip() for x in os.environ.get("PYALC7T_TEXTE_DATEI", "").split(",") if x.strip()]
   erg = []
   for n in sorted(os.listdir(SRC)):
      if n.endswith(".py") and n not in DATEI_AUSNAHMEN and (not wahl or n in wahl):
         erg.append((n, os.path.join(SRC, n)))
   start = os.path.join(WURZEL, "src", "start.py")
   if os.path.exists(start) and (not wahl or "start.py" in wahl):
      erg.append(("start.py", start))
   return erg


def alle_funde():
   """{datei: [(zeile, art, text)]}"""
   return {n: f for n, f in ((n, funde_datei(p)) for n, p in dateien()) if f}


def zaehlung(funde=None):
   """[(datei, anzahl)] absteigend. / per-file counts, descending."""
   funde = alle_funde() if funde is None else funde
   return sorted(((d, len(f)) for d, f in funde.items()), key=lambda x: (-x[1], x[0]))


def _liste_schreiben(funde, pfad):
   with open(pfad, "w", encoding="utf-8") as f:
      f.write("datei\tzeile\tart\ttext\n")
      for d in sorted(funde):
         for z, a, s in funde[d]:
            f.write("%s\t%d\t%s\t%s\n" % (d, z, a, s.replace("\t", " ").replace("\n", "⏎")[:200]))


class TestKeineTexte0931(unittest.TestCase):
   """Mac-App 0.9.3.1: feste Texte im Code = 0 (keine Altlast-Liste). / fixed texts in code = 0 (no legacy list)."""

   def test_erkennung(self):
      # Die Erkennung selbst: Texte ja, Nicht-Texte nein. / detection itself: texts yes, non-texts no.
      for s in ("Kanal 2", "Akkutyp angelegt", "Starter", "Charge full", "Battery %s created", "läuft gerade",
                "{text} · Akku zugeordnet (laufende Messung seit {wert})", "Blei AGM/CA",
                # 0.9.3.1 geschärft / sharpened: Kleinwörter, Satz mit „>“, CC BY ohne Link
                "heute", " seit ", "am", "AUSGEMUSTERT%s", "%s am %s: %s", "%s: toleranz muß eine Zahl > 0 sein",
                "Namensnennung (CC BY 4.0)"):
         self.assertTrue(textart(s), s)
      for s in ("lipo", "akku_nr", "utf-8", "{}:{} min", "%d mAh", "SELECT id FROM akkus WHERE nr=?",
                "color: #c33;", "%Y-%m-%d", "^\\d+(,\\d+)?$", "3_kanal%d.amw", "TEXT DEFAULT ''", "text/html; charset=utf-8", "ALC 7000",
                "tell application \"Finder\" to activate", "/api/akkus", "LiFePO4", "%.2f V", "K1", "Qt",
                # 0.9.3.1: Dateiendung, AppleScript-Folgezeilen, Quelle mit Link, Gerätename
                ".neu", "end tell", "make new folder", "ALC 7000 Expert",
                "Daten: CC BY 4.0, https://doi.org/10.5281/zenodo.1"):
         self.assertIsNone(textart(s), s)
      # JavaScript: Attributbruchstücke, CSS-Klassenlisten, URL-Abfrageteile, Kleinwort-Werte sind kein Text
      # JavaScript: attribute fragments, CSS class lists, URL query parts, small-word values are no text
      js = ('h += \'" maxlength="40" value="\' + v + \'" onchange="aendern(\\\'\' + k + \'\\\',this.checked)">\';'
            'l.className = "klein gut"; x = api("akkus?grenze=100&ab=" + n); y = "&zweck=voll"; f = "aus";'
            'z = \'" role="group" aria-label="\' + t("a.b") + \'">\';')
      self.assertEqual(list(_js_texte(js)), [])
      self.assertEqual(list(_js_texte('h = \'" title="Akku laden">\';')), ["Akku laden"])
      self.assertEqual(list(_js_texte('h = \'">Akku laden</b>\';')), ["Akku laden"])
      self.assertEqual(list(_html_texte('<span data-t="a.b"></span><b>%s</b>')), [])
      self.assertEqual(list(_html_texte('<span data-t="a.b">Akku laden</span>')), ["Akku laden"])
      self.assertEqual(list(_html_texte('<script>x=t("a.b");alert("Fehler beim Laden")</script>')),
                       ["Fehler beim Laden"])

   def test_keine_texte_im_code(self):
      funde = alle_funde()
      gesamt = sum(len(f) for f in funde.values())
      if os.environ.get("PYALC7T_TEXTE_LISTE"):
         _liste_schreiben(funde, os.environ["PYALC7T_TEXTE_LISTE"])
      if os.environ.get("PYALC7T_TEXTE_ZAEHLEN") == "1":
         # Übergang während der Text-Runde: nur zählen. / transition during the text round: count only.
         print("\nfeste Texte im Code / fixed texts in code: %d in %d Dateien / files" % (gesamt, len(funde)))
         for d, a in zaehlung(funde)[:15]:
            print("  %5d  %s" % (a, d))
         return
      beispiele = ["%s:%d [%s] %r" % (d, z, a, s[:80]) for d in sorted(funde) for z, a, s in funde[d][:3]]
      self.assertEqual(gesamt, 0, "Feste Texte im Code / fixed texts in code: %d in %d Dateien – in die Kataloge "
                       "texte/{de,en}/code0931_<gruppe>.toml verschieben (Doku/Texte_Konvention_0931.md).\n%s"
                       % (gesamt, len(funde), "\n".join(beispiele[:60])))


if __name__ == "__main__":
   if "--zaehlen" in sys.argv:
      f_ = alle_funde()
      for d_, a_ in zaehlung(f_):
         print("%5d  %s" % (a_, d_))
      print("%5d  GESAMT / TOTAL in %d Dateien / files" % (sum(len(x) for x in f_.values()), len(f_)))
      if len(sys.argv) > 2:
         _liste_schreiben(f_, sys.argv[-1])
   else:
      unittest.main()
