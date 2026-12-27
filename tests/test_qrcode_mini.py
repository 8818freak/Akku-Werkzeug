# -*- coding: utf-8 -*-
# Tests für den QR-Code-Kodierer qrcode_mini / tests for the QR code encoder qrcode_mini.
# Lizenz: GPL v2 oder später / License: GPL v2 or later
#
# Aufruf / usage:
#   cd ALC7000-Mac && ./venv/bin/python -m unittest tests.test_qrcode_mini -v
#
# Der Rundlauf-Test rendert die Matrix als PNG (PySide6, offscreen) und dekodiert sie
# mit macOS Vision über tests/qr_dekodieren.swift; ohne `swift` wird er übersprungen.
# The round-trip test renders the matrix as PNG (PySide6, offscreen) and decodes it
# with macOS Vision via tests/qr_dekodieren.swift; skipped when `swift` is missing.
import base64
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HIER), "src")
SWIFT_SKRIPT = os.path.join(HIER, "qr_dekodieren.swift")

# Modul über sys.path auf src/ finden, aber direkt laden, ohne das Paket pyalc7t
# (und damit die ganze App) zu initialisieren.
# Locate the module via sys.path on src/, but load it directly without initialising
# the pyalc7t package (and thus the whole app).
if SRC not in sys.path:
    sys.path.insert(0, SRC)
_spec = importlib.util.spec_from_file_location(
    "qrcode_mini", os.path.join(SRC, "pyalc7t", "qrcode_mini.py"))
qr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(qr)


def _version(m):
    """Version aus der Kantenlänge / version from the side length."""
    return (len(m) - 17) // 4


def _als_png(m, pfad, px=8, rand=4):
    """Matrix als PNG speichern (px je Modul, `rand` Module Ruhezone).
    Save the matrix as PNG (px per module, `rand` modules quiet zone)."""
    from PySide6.QtGui import QImage, QColor
    n = len(m)
    kante = (n + 2 * rand) * px
    bild = QImage(kante, kante, QImage.Format_RGB32)
    bild.fill(QColor(255, 255, 255))
    schwarz = QColor(0, 0, 0).rgb()
    for z in range(n):
        for s in range(n):
            if m[z][s]:
                for dy in range(px):
                    y = (z + rand) * px + dy
                    for dx in range(px):
                        bild.setPixel((s + rand) * px + dx, y, schwarz)
    if not bild.save(pfad, "PNG"):
        raise RuntimeError("PNG nicht gespeichert / PNG not saved: " + pfad)


def _gelesen(stdout):
    """Markierte Ergebnisse "QR:<Base64>" aus der Swift-Ausgabe holen. Vision schreibt
    gelegentlich eigene Meldungen ohne Zeilenende auf stdout, daher Suche per Regex.
    Extract marked results "QR:<base64>" from the Swift output. Vision occasionally writes
    its own messages without newline to stdout, hence the regex search."""
    return [base64.b64decode(b).decode("utf-8")
            for b in re.findall(r"QR:([A-Za-z0-9+/=]+)", stdout.decode("utf-8", "replace"))]


class TestAufbau(unittest.TestCase):
    """Struktur der Matrix / matrix structure."""

    def test_groesse(self):
        # Größe = 17 + 4·Version / size = 17 + 4·version
        for text in ("a", "alc://akku/1", "x" * 100, "y" * 300):
            m = qr.matrix(text, "M")
            n = len(m)
            self.assertTrue(all(len(z) == n for z in m))
            self.assertEqual((n - 17) % 4, 0)
            self.assertTrue(1 <= _version(m) <= 20)
        self.assertEqual(len(qr.matrix("alc://akku/1", "L")), 21)   # Version 1

    def test_kleinste_version(self):
        # Version 1-M fasst 14 Byte, 15 Byte brauchen Version 2
        # Version 1-M holds 14 bytes, 15 bytes need version 2
        self.assertEqual(_version(qr.matrix("x" * 14, "M")), 1)
        self.assertEqual(_version(qr.matrix("x" * 15, "M")), 2)
        # Version 20-L: 861 Datenwörter, Kopf 20 Bit → 858 Byte / 861 data codewords, 20-bit header → 858 bytes
        self.assertEqual(_version(qr.matrix("x" * 858, "L")), 20)

    def test_finder(self):
        # Finder-Muster an drei Ecken / finder patterns at three corners
        m = qr.matrix("alc://akku/0815", "Q")
        n = len(m)
        for z0, s0 in ((0, 0), (0, n - 7), (n - 7, 0)):
            for dz in range(7):
                for ds in range(7):
                    d = max(abs(dz - 3), abs(ds - 3))
                    self.assertEqual(m[z0 + dz][s0 + ds], d != 2, (z0, s0, dz, ds))
        # unten rechts kein Finder / no finder bottom right
        ecke = [m[z][s] for z in range(n - 7, n) for s in range(n - 7, n)]
        self.assertNotEqual(ecke, [max(abs(i // 7 - 3), abs(i % 7 - 3)) != 2 for i in range(49)])

    def test_kapazitaet_tabelle(self):
        # Selbstprüfung: freie Module = Codewörter·8 + Restbits (0…7)
        # self-check: free modules = codewords·8 + remainder bits (0…7)
        for v in range(1, 21):
            r = qr._Raster(v)
            r.funktionsmuster()
            frei = sum(1 for z in r.funktion for f in z if not f)
            for ecc in "LMQH":
                ec, b1, d1, b2, d2 = qr._EC_TABELLE[v][ecc]
                woerter = b1 * (d1 + ec) + b2 * (d2 + ec)
                self.assertEqual(frei // 8, woerter, (v, ecc))
                self.assertLess(frei - woerter * 8, 8)

    def test_zu_lang(self):
        with self.assertRaises(ValueError):
            qr.matrix("x" * 859, "L")
        with self.assertRaises(ValueError):
            qr.matrix("x", "Z")

    def test_als_text(self):
        t = qr.als_text(qr.matrix("a"))
        zeilen = t.split("\n")
        self.assertEqual(len(zeilen), 21)
        self.assertTrue(all(len(z) == 42 for z in zeilen))
        self.assertTrue(zeilen[0].startswith("#" * 14))


@unittest.skipUnless(shutil.which("swift"), "swift fehlt / swift missing")
class TestRundlauf(unittest.TestCase):
    """Echter Dekodier-Rundlauf über macOS Vision / real decode round trip via macOS Vision."""

    FAELLE = [
        ("alc://akku/1", "M"),
        ("alc://akku/0815", "M"),
        ("alc://akku/Ä-12 Test", "M"),
        ("alc://akku/1", "L"),
        ("alc://akku/1", "Q"),
        ("alc://akku/1", "H"),
        ("".join(chr(ord("A") + i % 26) for i in range(100)), "M"),   # 100 Zeichen / chars
        ("Akku Nr. 4711 – NiMH 2500 mAh, geladen am 25.12.2026 " * 3, "H"),  # Version ≥ 7
        ("alc://akku/" + "0123456789" * 30, "Q"),                       # Version ≥ 10 (16-Bit-Zähler)
    ]

    def test_rundlauf(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i, (text, ecc) in enumerate(self.FAELLE):
                with self.subTest(i=i, ecc=ecc, laenge=len(text)):
                    m = qr.matrix(text, ecc)
                    pfad = os.path.join(tmp, "qr%d.png" % i)
                    _als_png(m, pfad)
                    erg = subprocess.run(["swift", SWIFT_SKRIPT, pfad],
                                         capture_output=True, timeout=180)
                    self.assertEqual(erg.returncode, 0,
                                     "Version %d: %s" % (_version(m), erg.stderr.decode("utf-8", "replace")))
                    gelesen = _gelesen(erg.stdout)
                    self.assertEqual(gelesen, [text], "Version %d" % _version(m))

    def test_alle_masken(self):
        # jede der 8 Masken einzeln erzwingen und dekodieren (Version 7 mit Versionsinfo)
        # force each of the 8 masks and decode (version 7 with version information)
        text, ecc = "alc://akku/Maskentest-" + "x" * 93, "M"
        daten = text.encode("utf-8")
        v = qr._version_waehlen(len(daten), ecc)
        self.assertEqual(v, 7)
        woerter = qr._verschraenken(qr._bitstrom(daten, v, ecc), v, ecc)
        with tempfile.TemporaryDirectory() as tmp:
            for maske in range(8):
                with self.subTest(maske=maske):
                    r = qr._Raster(v)
                    r.funktionsmuster()
                    r.codewoerter(woerter)
                    r.maskieren(maske)
                    r.formatinfo(qr._ECC_BITS[ecc], maske)
                    pfad = os.path.join(tmp, "maske%d.png" % maske)
                    _als_png(r.dunkel, pfad)
                    erg = subprocess.run(["swift", SWIFT_SKRIPT, pfad],
                                         capture_output=True, timeout=180)
                    gelesen = _gelesen(erg.stdout)
                    self.assertEqual(gelesen, [text])

    def test_versionen_abgedeckt(self):
        # sicherstellen, dass die Fälle Version ≥ 7 enthalten / ensure cases include version ≥ 7
        versionen = [_version(qr.matrix(t, e)) for t, e in self.FAELLE]
        self.assertTrue(any(v >= 7 for v in versionen), versionen)
        self.assertTrue(any(v >= 10 for v in versionen), versionen)


if __name__ == "__main__":
    unittest.main()
