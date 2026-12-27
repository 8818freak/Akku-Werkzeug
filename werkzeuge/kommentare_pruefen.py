#!/usr/bin/env python3
"""
kommentare_pruefen.py – Prüft, ob die Quelltexte zweisprachig (Deutsch + Englisch) kommentiert sind.
kommentare_pruefen.py – checks that the source files carry bilingual (German + English) comments.

DE: Für jede Datei wird geprüft:
      1. Datei-Kopf: In den ersten 40 Zeilen steht eine Erklärung (Kommentar oder Docstring) mit deutschem UND
         englischem Text (Zweck der Datei).
      2. Funktionen/Klassen (Python, Java): Jede Funktion bzw. Klasse ab 4 Zeilen Länge hat eine Erklärung
         (Docstring oder Kommentar direkt darüber/darunter), die Deutsch und Englisch enthält. Verlangt sind
         mindestens 85 % (kleine Helfer zählen nicht mit).
      3. Gesamtbild: Die englischen Kommentarwörter machen mindestens 30 % der deutschen aus (sonst ist die
         Datei „kaum englisch“).
    Sprache wird grob über häufige Füllwörter erkannt (der/die/und … bzw. the/and/of …) – das reicht, um
    „schwach englisch“ zuverlässig zu finden. Es ändert nichts an den Dateien.
EN: For each file the script checks: 1. header (purpose in German AND English within the first 40 lines);
    2. functions/classes of 4+ lines have a bilingual explanation (docstring or adjacent comment), at least 85 %;
    3. English comment words are at least 30 % of the German ones. Language is detected roughly by common
    function words. The script never modifies files.

Aufruf / usage:
    venv/bin/python3 werkzeuge/kommentare_pruefen.py            # Übersicht aller Dateien / overview
    venv/bin/python3 werkzeuge/kommentare_pruefen.py --nur-fehler
    venv/bin/python3 werkzeuge/kommentare_pruefen.py datei.py …  # einzelne Dateien / single files (Details)
    venv/bin/python3 werkzeuge/kommentare_pruefen.py --vergleich Sicherungen/Quelle-0.9.1 [dateien …]
        # nur Kommentare geändert? / only comments changed?
Rückgabe / exit code: 0 = alle „ok“ / all ok, 1 = mindestens eine Datei schwach / at least one weak file.
"""
from __future__ import annotations

import ast
import io
import re
import sys
import tokenize
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent

# DE: Welche Dateien geprüft werden (Muster relativ zum Projekt). Erzeugte Dateien und Tests sind ausgenommen.
# EN: which files are checked (globs relative to the project). Generated files and tests are excluded.
MUSTER = [
    "src/pyalc7t/*.py", "src/start.py", "src/setup.py",
    "werkzeuge/*.py", "build_icon/*.py",
    "android/src/**/*.java", "android/test/*.java", "android/*.sh", "android/test/*.sh", "android/test/*.py",
    "pi/**/*.py", "pi/**/*.sh", "windows/*.py", "windows/*.bat", "windows/*.ps1",
]
AUSNAHMEN = {"__init__.py"}          # leere Paketdatei / empty package file

DE_WOERTER = set("""der die das und ist nicht für mit wenn bei auf ein eine einen dem den des oder auch nur wird
werden sind noch nach aus vom zum zur über sonst dann damit weil wie als wird kein keine hier diese dieser dieses
schon immer bleibt gibt mehr liefert prüft zeigt liest schreibt öffnet setzt holt baut legt neue neuen alle jede
jeder jedes einem einer""".split())
EN_WOERTER = set("""the and is not for with if when on a an of to or also only will are still after from it its
this that these else then so because as no here which into returns return already always stays gives more by be
was can must returns checks shows reads writes opens sets gets builds creates new all each every per
battery batteries channel channels device devices driver drivers window dialog value values file files text list
number current voltage charger charging label labels""".split())
MIN_FUNK_ZEILEN = 4
MIN_FUNK_ANTEIL = 0.85
MIN_EN_ANTEIL = 0.30


def sprachen(text: str) -> tuple[int, int]:
    """Zählt deutsche und englische Füllwörter. / counts German and English function words."""
    woerter = re.findall(r"[A-Za-zÄÖÜäöüß]+", text.lower())
    return sum(w in DE_WOERTER for w in woerter), sum(w in EN_WOERTER for w in woerter)


def zweisprachig(text: str) -> bool:
    """True, wenn der Text erkennbar Deutsch UND Englisch enthält. / True if the text has German AND English."""
    de, en = sprachen(text)
    # DE: Bei sehr kurzen Texten reicht je ein Treffer; „DE:“/„EN:“-Marken zählen ebenfalls.
    # EN: for very short texts one hit each is enough; "DE:"/"EN:" markers count as well.
    if re.search(r"\bEN:", text) and re.search(r"\bDE:", text):
        return True
    return de >= 1 and en >= 1


# --------------------------------------------------------------------------------------------- Python
def python_kommentare(quelle: str) -> dict[int, str]:
    """Zeilennummer → Kommentartext (# …) einer Python-Datei. / line number → comment text."""
    erg: dict[int, str] = {}
    try:
        for tok in tokenize.generate_tokens(io.StringIO(quelle).readline):
            if tok.type == tokenize.COMMENT:
                erg[tok.start[0]] = tok.string.lstrip("#").strip()
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return erg


def pruefe_python(pfad: Path) -> dict:
    """Prüft eine Python-Datei; liefert Kennzahlen und Befund. / checks one Python file, returns figures."""
    quelle = pfad.read_text(encoding="utf-8", errors="replace")
    zeilen = quelle.splitlines()
    kom = python_kommentare(quelle)
    try:
        baum = ast.parse(quelle)
    except SyntaxError as e:
        return {"fehler": f"Syntaxfehler / syntax error: {e}"}
    # DE: Kopf = Modul-Docstring + Kommentare der ersten 40 Zeilen.
    # EN: header = module docstring + comments of the first 40 lines.
    kopf = (ast.get_docstring(baum) or "") + " " + " ".join(t for n, t in kom.items() if n <= 40)
    kopf_ok = zweisprachig(kopf)
    alle_texte = [t for t in kom.values()]
    funks = []
    for knoten in ast.walk(baum):
        if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            laenge = (getattr(knoten, "end_lineno", knoten.lineno) or knoten.lineno) - knoten.lineno + 1
            doc = ast.get_docstring(knoten) or ""
            if doc:
                alle_texte.append(doc)
            if laenge < MIN_FUNK_ZEILEN:
                continue
            # DE: Kommentare bis 4 Zeilen über der Definition (Dekoratoren eingeschlossen) und die ersten
            #     4 Zeilen im Rumpf zählen als Erklärung.
            # EN: comments up to 4 lines above the definition (decorators included) and the first 4 body
            #     lines count as explanation.
            start = min([knoten.lineno] + [d.lineno for d in getattr(knoten, "decorator_list", [])])
            nah = [kom[n] for n in range(start - 4, knoten.lineno + 5) if n in kom]
            text = doc + " " + " ".join(nah)
            funks.append((knoten.name, knoten.lineno, zweisprachig(text)))
    alle_texte.append(ast.get_docstring(baum) or "")
    de, en = sprachen(" ".join(alle_texte))
    return auswerten(kopf_ok, funks, de, en, len(zeilen))


# --------------------------------------------------------------------------------------------- Java
JAVA_METHODE = re.compile(r"^\s*(?:(?:public|private|protected|static|final|synchronized|abstract|native)\s+)+"
                          r"(?:[\w<>\[\],.? ]+\s+)?(\w+)\s*\([^;]*$")
JAVA_KLASSE = re.compile(r"^\s*(?:(?:public|private|protected|static|final|abstract)\s+)*(?:class|interface|enum)\s+(\w+)")


def java_kommentare(zeilen: list[str]) -> dict[int, str]:
    """Zeilennummer → Kommentartext (// und /* */). / line number → comment text."""
    erg: dict[int, str] = {}
    im_block = False
    for i, z in enumerate(zeilen, 1):
        s = z
        if im_block:
            ende = s.find("*/")
            erg[i] = s[:ende if ende >= 0 else None].strip(" *")
            if ende >= 0:
                im_block = False
            continue
        # DE: Zeichenketten grob ausblenden, damit "//" in URLs nicht als Kommentar zählt.
        # EN: roughly blank out strings so "//" inside URLs does not count as a comment.
        ohne = re.sub(r'"(?:\\.|[^"\\])*"', '""', s)
        if "/*" in ohne:
            teil = ohne[ohne.find("/*") + 2:]
            if "*/" in teil:
                erg[i] = teil[:teil.find("*/")].strip(" *")
            else:
                erg[i] = teil.strip(" *")
                im_block = True
        elif "//" in ohne:
            erg[i] = ohne[ohne.find("//") + 2:].strip()
    return erg


def pruefe_java(pfad: Path) -> dict:
    """Prüft eine Java-Datei. / checks one Java file."""
    zeilen = pfad.read_text(encoding="utf-8", errors="replace").splitlines()
    kom = java_kommentare(zeilen)
    kopf_ok = zweisprachig(" ".join(t for n, t in kom.items() if n <= 40))
    funks = []
    for i, z in enumerate(zeilen, 1):
        m = JAVA_KLASSE.match(z) or JAVA_METHODE.match(z)
        if not m or z.strip().startswith(("return", "new ", "else", "if", "for", "while")):
            continue
        # DE: Länge grob über Klammerzählung. EN: length roughly by counting braces.
        tiefe, laenge, gesehen = 0, 0, False
        for z2 in zeilen[i - 1:]:
            laenge += 1
            tiefe += z2.count("{") - z2.count("}")
            gesehen = gesehen or "{" in z2
            if gesehen and tiefe <= 0:
                break
        if laenge < MIN_FUNK_ZEILEN:
            continue
        nah = [kom[n] for n in range(i - 8, i + 4) if n in kom]
        funks.append((m.group(1), i, zweisprachig(" ".join(nah))))
    de, en = sprachen(" ".join(kom.values()))
    return auswerten(kopf_ok, funks, de, en, len(zeilen))


# --------------------------------------------------------------------------------------------- Skripte
def pruefe_skript(pfad: Path) -> dict:
    """Shell/Batch/PowerShell: nur Kopf und Gesamtbild. / shell/batch/PowerShell: header and overall only."""
    zeilen = pfad.read_text(encoding="utf-8", errors="replace").splitlines()
    kom: dict[int, str] = {}
    for i, z in enumerate(zeilen, 1):
        s = z.strip()
        m = re.match(r"^(?:#|::|rem\s|REM\s|@rem\s|<#|#>)(.*)$", s)
        if m and not s.startswith("#!"):
            kom[i] = m.group(1).strip()
        elif " # " in z and pfad.suffix in (".sh", ".ps1"):
            kom[i] = z.split(" # ", 1)[1]
    kopf_ok = zweisprachig(" ".join(t for n, t in kom.items() if n <= 40))
    de, en = sprachen(" ".join(kom.values()))
    return auswerten(kopf_ok, [], de, en, len(zeilen))


def auswerten(kopf_ok: bool, funks: list, de: int, en: int, zeilen: int) -> dict:
    """Fasst die Kennzahlen zu „ok“/„schwach“ zusammen. / turns the figures into "ok"/"weak"."""
    mit = sum(1 for _, _, ok in funks if ok)
    anteil = mit / len(funks) if funks else 1.0
    en_anteil = en / de if de else (1.0 if en else 0.0)
    gruende = []
    if not kopf_ok:
        gruende.append("Kopf nicht DE+EN / header not DE+EN")
    if anteil < MIN_FUNK_ANTEIL:
        gruende.append(f"Funktionen erklärt / functions explained {mit}/{len(funks)}")
    if en_anteil < MIN_EN_ANTEIL and zeilen > 15:
        gruende.append(f"kaum englisch / hardly English (EN/DE {en_anteil:.0%})")
    return {"ok": not gruende, "gruende": gruende, "funks": funks, "anteil": anteil, "en_anteil": en_anteil,
            "zeilen": zeilen}


def dateien(argumente: list[str]) -> list[Path]:
    """Dateiliste aus den Argumenten oder den Mustern. / file list from arguments or patterns."""
    if argumente:
        return [Path(a).resolve() for a in argumente]
    erg: set[Path] = set()
    for m in MUSTER:
        erg.update(p for p in WURZEL.glob(m) if p.is_file() and p.name not in AUSNAHMEN
                   and "__pycache__" not in p.parts and "build" not in p.relative_to(WURZEL).parts)
    return sorted(erg)


def pruefe(pfad: Path) -> dict:
    """Wählt die Prüfung nach Dateiart. / picks the check by file type."""
    if pfad.suffix == ".py":
        return pruefe_python(pfad)
    if pfad.suffix == ".java":
        return pruefe_java(pfad)
    return pruefe_skript(pfad)


def _ohne_docstrings(quelle: str) -> str:
    """AST-Abbild ohne Docstrings (Logikvergleich). / AST dump without docstrings (logic comparison)."""
    baum = ast.parse(quelle)
    for k in ast.walk(baum):
        rumpf = getattr(k, "body", None)
        if isinstance(rumpf, list) and rumpf and isinstance(rumpf[0], ast.Expr) \
                and isinstance(getattr(rumpf[0], "value", None), ast.Constant) and isinstance(rumpf[0].value.value, str):
            k.body = rumpf[1:] or [ast.Pass()]
    return ast.dump(baum, include_attributes=False)


def _java_ohne_kommentare(quelle: str) -> str:
    """Java-Quelle ohne Kommentare und Leerraum. / Java source without comments and whitespace."""
    # DE: Zeichenliterale ('"', '\\'') zuerst, damit ein '"' nicht als Zeichenkettenanfang zählt.
    # EN: char literals first so that '"' does not count as the start of a string.
    teile = re.findall(r"'(?:\\.|[^'\\])'|\"(?:\\.|[^\"\\])*\"|//[^\n]*|/\*.*?\*/|\S", quelle, re.S)
    return "".join(t for t in teile if not t.startswith(("//", "/*")))


def vergleich(sicherung: Path, liste: list[Path]) -> int:
    """Prüft, daß sich nur Kommentare/Docstrings geändert haben (gegen eine Sicherung).
    checks that only comments/docstrings changed (against a backup copy)."""
    abweichend = 0
    for p in liste:
        alt = sicherung / p.relative_to(WURZEL)
        if not alt.exists():
            continue
        a, n = alt.read_text(encoding="utf-8", errors="replace"), p.read_text(encoding="utf-8", errors="replace")
        if p.suffix == ".py":
            gleich = _ohne_docstrings(a) == _ohne_docstrings(n)
        elif p.suffix == ".java":
            gleich = _java_ohne_kommentare(a) == _java_ohne_kommentare(n)
        else:
            continue
        if not gleich:
            abweichend += 1
            print(f"LOGIK GEÄNDERT / logic changed: {p.relative_to(WURZEL)}")
    print(f"Logikvergleich / logic comparison: {abweichend} Datei(en) mit Codeänderung / file(s) with code change.")
    return 1 if abweichend else 0


def main(argv: list[str]) -> int:
    """Einstieg: Übersicht drucken, Rückgabe 0/1. / entry point: print overview, return 0/1."""
    nur_fehler = "--nur-fehler" in argv
    if "--vergleich" in argv:
        # DE: --vergleich ORDNER [dateien …]: nur Logikvergleich gegen die Sicherung.
        # EN: --vergleich FOLDER [files …]: logic comparison against the backup only.
        i = argv.index("--vergleich")
        sicherung = Path(argv[i + 1]).resolve()
        rest = [a for a in argv[:i] + argv[i + 2:] if not a.startswith("--")]
        return vergleich(sicherung, dateien(rest))
    argumente = [a for a in argv if not a.startswith("--")]
    liste = dateien(argumente)
    schwach = 0
    for p in liste:
        e = pruefe(p)
        name = str(p.relative_to(WURZEL)) if p.is_relative_to(WURZEL) else str(p)
        if "fehler" in e:
            schwach += 1
            print(f"FEHLER   {name}: {e['fehler']}")
            continue
        if not e["ok"]:
            schwach += 1
        if e["ok"] and nur_fehler:
            continue
        print(f"{'ok     ' if e['ok'] else 'SCHWACH'}  {name}  (EN/DE {e['en_anteil']:.0%}, Funktionen "
              f"{e['anteil']:.0%})" + ("" if e["ok"] else "  – " + "; ".join(e["gruende"])))
        if argumente and not e["ok"]:
            for n, z, ok in e["funks"]:
                if not ok:
                    print(f"         ohne DE+EN-Erklärung / without DE+EN explanation: {n} (Zeile/line {z})")
    print(f"\n{len(liste) - schwach} von {len(liste)} Dateien ok / files ok; {schwach} schwach / weak.")
    return 1 if schwach else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
