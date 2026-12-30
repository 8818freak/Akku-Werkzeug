# -*- coding: utf-8 -*-
# Kleiner, eigenständiger QR-Code-Kodierer in reinem Python (ohne fremde Pakete).
# Small, self-contained QR code encoder in pure Python (no third-party packages).
#
# Eigene Implementierung nach ISO/IEC 18004 (Byte-Modus, Versionen 1–20,
# Fehlerkorrektur L/M/Q/H, Maskenwahl nach den Strafpunktregeln).
# Own implementation following ISO/IEC 18004 (byte mode, versions 1–20,
# error correction L/M/Q/H, mask selection by the penalty rules).
#
# Lizenz: GPL v2 oder später / License: GPL v2 or later
#
# Benutzung / usage:
#     m = matrix("alc://akku/1", "M")   # list[list[bool]], True = dunkel / dark
#     print(als_text(m))

__all__ = ["matrix", "als_text"]

MAX_VERSION = 20

# Fehlerkorrektur-Tabelle je Version und Stufe:
# (EC-Codewörter je Block, Blöcke Gruppe 1, Datenwörter je Block G1, Blöcke G2, Datenwörter je Block G2)
# Error-correction table per version and level:
# (EC codewords per block, blocks group 1, data codewords per block G1, blocks G2, data codewords per block G2)
_EC_TABELLE = {
    1:  {"L": (7, 1, 19, 0, 0),    "M": (10, 1, 16, 0, 0),   "Q": (13, 1, 13, 0, 0),   "H": (17, 1, 9, 0, 0)},
    2:  {"L": (10, 1, 34, 0, 0),   "M": (16, 1, 28, 0, 0),   "Q": (22, 1, 22, 0, 0),   "H": (28, 1, 16, 0, 0)},
    3:  {"L": (15, 1, 55, 0, 0),   "M": (26, 1, 44, 0, 0),   "Q": (18, 2, 17, 0, 0),   "H": (22, 2, 13, 0, 0)},
    4:  {"L": (20, 1, 80, 0, 0),   "M": (18, 2, 32, 0, 0),   "Q": (26, 2, 24, 0, 0),   "H": (16, 4, 9, 0, 0)},
    5:  {"L": (26, 1, 108, 0, 0),  "M": (24, 2, 43, 0, 0),   "Q": (18, 2, 15, 2, 16),  "H": (22, 2, 11, 2, 12)},
    6:  {"L": (18, 2, 68, 0, 0),   "M": (16, 4, 27, 0, 0),   "Q": (24, 4, 19, 0, 0),   "H": (28, 4, 15, 0, 0)},
    7:  {"L": (20, 2, 78, 0, 0),   "M": (18, 4, 31, 0, 0),   "Q": (18, 2, 14, 4, 15),  "H": (26, 4, 13, 1, 14)},
    8:  {"L": (24, 2, 97, 0, 0),   "M": (22, 2, 38, 2, 39),  "Q": (22, 4, 18, 2, 19),  "H": (26, 4, 14, 2, 15)},
    9:  {"L": (30, 2, 116, 0, 0),  "M": (22, 3, 36, 2, 37),  "Q": (20, 4, 16, 4, 17),  "H": (24, 4, 12, 4, 13)},
    10: {"L": (18, 2, 68, 2, 69),  "M": (26, 4, 43, 1, 44),  "Q": (24, 6, 19, 2, 20),  "H": (28, 6, 15, 2, 16)},
    11: {"L": (20, 4, 81, 0, 0),   "M": (30, 1, 50, 4, 51),  "Q": (28, 4, 22, 4, 23),  "H": (24, 3, 12, 8, 13)},
    12: {"L": (24, 2, 92, 2, 93),  "M": (22, 6, 36, 2, 37),  "Q": (26, 4, 20, 6, 21),  "H": (28, 7, 14, 4, 15)},
    13: {"L": (26, 4, 107, 0, 0),  "M": (22, 8, 37, 1, 38),  "Q": (24, 8, 20, 4, 21),  "H": (22, 12, 11, 4, 12)},
    14: {"L": (30, 3, 115, 1, 116), "M": (24, 4, 40, 5, 41), "Q": (20, 11, 16, 5, 17), "H": (24, 11, 12, 5, 13)},
    15: {"L": (22, 5, 87, 1, 88),  "M": (24, 5, 41, 5, 42),  "Q": (30, 5, 24, 7, 25),  "H": (24, 11, 12, 7, 13)},
    16: {"L": (24, 5, 98, 1, 99),  "M": (28, 7, 45, 3, 46),  "Q": (24, 15, 19, 2, 20), "H": (30, 3, 15, 13, 16)},
    17: {"L": (28, 1, 107, 5, 108), "M": (28, 10, 46, 1, 47), "Q": (28, 1, 22, 15, 23), "H": (28, 2, 14, 17, 15)},
    18: {"L": (30, 5, 120, 1, 121), "M": (26, 9, 43, 4, 44), "Q": (28, 17, 22, 1, 23), "H": (28, 2, 14, 19, 15)},
    19: {"L": (28, 3, 113, 4, 114), "M": (26, 3, 44, 11, 45), "Q": (26, 17, 21, 4, 22), "H": (26, 9, 13, 16, 14)},
    20: {"L": (28, 3, 107, 5, 108), "M": (26, 3, 41, 13, 42), "Q": (30, 15, 24, 5, 25), "H": (28, 15, 15, 10, 16)},
}

# Mittelpunkte der Ausrichtungsmuster je Version / alignment pattern centre coordinates per version
_AUSRICHTUNG = {
    1: (), 2: (6, 18), 3: (6, 22), 4: (6, 26), 5: (6, 30), 6: (6, 34),
    7: (6, 22, 38), 8: (6, 24, 42), 9: (6, 26, 46), 10: (6, 28, 50),
    11: (6, 30, 54), 12: (6, 32, 58), 13: (6, 34, 62),
    14: (6, 26, 46, 66), 15: (6, 26, 48, 70), 16: (6, 26, 50, 74),
    17: (6, 30, 54, 78), 18: (6, 30, 56, 82), 19: (6, 30, 58, 86), 20: (6, 34, 62, 90),
}

# Bits der Fehlerkorrekturstufe in der Formatinformation / level bits in the format information
_ECC_BITS = {"L": 1, "M": 0, "Q": 3, "H": 2}


# ---------------------------------------------------------------------------
# Galois-Feld GF(256) mit Polynom 0x11D / Galois field GF(256) with polynomial 0x11D
# ---------------------------------------------------------------------------
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]
del _x, _i


def _gf_mul(a, b):
    """Multiplikation in GF(256) über die Log-/Exp-Tafeln. / multiplication in GF(256) via the log/exp tables."""
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _generator(grad):
    """Fehlerkorrektur-Polynom (Generator) vom Grad `grad`, höchster Koeffizient zuerst.
    Error-correction (generator) polynomial of degree `grad`, highest coefficient first."""
    g = [1]
    for i in range(grad):
        # mit (x - α^i) multiplizieren / multiply by (x - α^i)
        neu = [0] * (len(g) + 1)
        for j, k in enumerate(g):
            neu[j] ^= k
            neu[j + 1] ^= _gf_mul(k, _EXP[i])
        g = neu
    return g


def _rs_rest(daten, grad):
    """Reed-Solomon-Rest (EC-Codewörter) der Datenwörter / Reed-Solomon remainder (EC codewords) of the data."""
    gen = _generator(grad)
    rest = [0] * grad
    for b in daten:
        faktor = b ^ rest[0]
        rest = rest[1:] + [0]
        if faktor:
            for i in range(grad):
                rest[i] ^= _gf_mul(gen[i + 1], faktor)
    return rest


# ---------------------------------------------------------------------------
# Daten kodieren / encode data
# ---------------------------------------------------------------------------
def _datenwoerter(version, ecc):
    """Anzahl der Datenwörter einer Version/Stufe / number of data codewords for a version/level."""
    _, b1, d1, b2, d2 = _EC_TABELLE[version][ecc]
    return b1 * d1 + b2 * d2


def _bitstrom(nutzdaten, version, ecc):
    """Bitstrom im Byte-Modus inkl. Endekennung und Füllbytes, als Liste von Datenwörtern.
    Byte-mode bit stream incl. terminator and pad bytes, as list of data codewords."""
    bits = []

    def anhaengen(wert, laenge):
        # Wert mit fester Bitlänge anhängen (MSB zuerst) / append value with fixed bit length (MSB first)
        for i in range(laenge - 1, -1, -1):
            bits.append((wert >> i) & 1)

    anhaengen(0b0100, 4)                                  # Modus Byte / mode byte
    anhaengen(len(nutzdaten), 8 if version <= 9 else 16)  # Zeichenzahl / character count
    for b in nutzdaten:
        anhaengen(b, 8)
    kapazitaet = _datenwoerter(version, ecc) * 8
    anhaengen(0, min(4, kapazitaet - len(bits)))          # Endekennung / terminator
    anhaengen(0, (-len(bits)) % 8)                        # auf Bytegrenze / to byte boundary
    woerter = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    fuell = (0xEC, 0x11)                                  # Füllbytes / pad bytes
    i = 0
    while len(woerter) < kapazitaet // 8:
        woerter.append(fuell[i % 2])
        i += 1
    return woerter


def _verschraenken(daten, version, ecc):
    """Daten in Blöcke teilen, EC berechnen und verschränken / split into blocks, add EC, interleave."""
    ec, b1, d1, b2, d2 = _EC_TABELLE[version][ecc]
    bloecke = []
    pos = 0
    for anzahl, laenge in ((b1, d1), (b2, d2)):
        for _ in range(anzahl):
            bloecke.append(daten[pos:pos + laenge])
            pos += laenge
    ec_bloecke = [_rs_rest(b, ec) for b in bloecke]
    ergebnis = []
    for i in range(max(len(b) for b in bloecke)):
        for b in bloecke:
            if i < len(b):
                ergebnis.append(b[i])
    for i in range(ec):
        for b in ec_bloecke:
            ergebnis.append(b[i])
    return ergebnis


# ---------------------------------------------------------------------------
# Matrix aufbauen / build the matrix
# ---------------------------------------------------------------------------
class _Raster:
    """Modulraster mit Merker für Funktionsmuster / module grid with function-pattern flags."""

    def __init__(self, version):
        """Leeres Raster der Größe 17 + 4·Version anlegen. / create an empty grid of size 17 + 4·version."""
        self.version = version
        self.groesse = 17 + 4 * version
        n = self.groesse
        self.dunkel = [[False] * n for _ in range(n)]
        self.funktion = [[False] * n for _ in range(n)]

    def setze(self, zeile, spalte, dunkel):
        """Funktionsmodul setzen und als belegt markieren. / set a function module and mark it as used."""
        self.dunkel[zeile][spalte] = dunkel
        self.funktion[zeile][spalte] = True

    def funktionsmuster(self):
        """Setzt Finder, Trennlinien, Taktlinien, Ausrichtung und die Plätze für Format/Version.
        Sets finders, separators, timing, alignment and the reserved format/version areas."""
        n = self.groesse
        # Taktlinien / timing patterns
        for i in range(n):
            self.setze(6, i, i % 2 == 0)
            self.setze(i, 6, i % 2 == 0)
        # Finder-Muster samt Trennlinie / finder patterns incl. separator
        for zm, sm in ((3, 3), (3, n - 4), (n - 4, 3)):
            for dz in range(-4, 5):
                for ds in range(-4, 5):
                    z, s = zm + dz, sm + ds
                    if 0 <= z < n and 0 <= s < n:
                        d = max(abs(dz), abs(ds))
                        self.setze(z, s, d not in (2, 4))
        # Ausrichtungsmuster (nicht über Findern) / alignment patterns (not over finders)
        pos = _AUSRICHTUNG[self.version]
        letzte = len(pos) - 1
        for i, z in enumerate(pos):
            for j, s in enumerate(pos):
                if (i == 0 and j == 0) or (i == 0 and j == letzte) or (i == letzte and j == 0):
                    continue
                for dz in range(-2, 3):
                    for ds in range(-2, 3):
                        self.setze(z + dz, s + ds, max(abs(dz), abs(ds)) != 1)
        # Platz für Format- und Versionsinformation reservieren / reserve format and version areas
        self.formatinfo(0, 0)
        self.versionsinfo()

    def formatinfo(self, ecc_bits, maske):
        """Formatinformation (15 Bit, BCH-geschützt) an beiden Stellen eintragen.
        Write the format information (15 bits, BCH protected) at both locations."""
        n = self.groesse
        daten = (ecc_bits << 3) | maske
        rest = daten
        for _ in range(10):
            rest = (rest << 1) ^ ((rest >> 9) * 0x537)
        bits = ((daten << 10) | rest) ^ 0x5412

        def bit(i):
            return (bits >> i) & 1 == 1

        # Erste Kopie um den Finder oben links / first copy around the top-left finder
        for i in range(6):
            self.setze(i, 8, bit(i))
        self.setze(7, 8, bit(6))
        self.setze(8, 8, bit(7))
        self.setze(8, 7, bit(8))
        for i in range(9, 15):
            self.setze(8, 14 - i, bit(i))
        # Zweite Kopie unten links / oben rechts / second copy bottom-left / top-right
        for i in range(8):
            self.setze(8, n - 1 - i, bit(i))
        for i in range(8, 15):
            self.setze(n - 15 + i, 8, bit(i))
        self.setze(n - 8, 8, True)  # immer dunkles Modul / always-dark module

    def versionsinfo(self):
        """Versionsinformation (18 Bit, ab Version 7) / version information (18 bits, version 7+)."""
        if self.version < 7:
            return
        n = self.groesse
        rest = self.version
        for _ in range(12):
            rest = (rest << 1) ^ ((rest >> 11) * 0x1F25)
        bits = (self.version << 12) | rest
        for i in range(18):
            d = (bits >> i) & 1 == 1
            a, b = n - 11 + i % 3, i // 3
            self.setze(b, a, d)   # oben rechts / top right
            self.setze(a, b, d)   # unten links / bottom left

    def codewoerter(self, woerter):
        """Codewörter im Zickzack von unten rechts eintragen, Funktionsmodule werden übersprungen.
        Place codewords in zig-zag from the bottom right; function modules are skipped."""
        n = self.groesse
        i = 0
        anzahl_bits = len(woerter) * 8
        rechts = n - 1
        while rechts >= 1:
            if rechts == 6:          # senkrechte Taktlinie überspringen / skip vertical timing column
                rechts = 5
            aufwaerts = ((rechts + 1) & 2) == 0
            for v in range(n):
                zeile = n - 1 - v if aufwaerts else v
                for j in range(2):
                    spalte = rechts - j
                    if self.funktion[zeile][spalte]:
                        continue
                    if i < anzahl_bits:
                        self.dunkel[zeile][spalte] = (woerter[i >> 3] >> (7 - (i & 7))) & 1 == 1
                        i += 1
                    # Restbits bleiben hell (0) / remainder bits stay light (0)
            rechts -= 2

    def maskieren(self, maske):
        """Maske auf Datenmodule anwenden (XOR, daher umkehrbar) / apply mask to data modules (XOR, reversible)."""
        n = self.groesse
        for z in range(n):
            for s in range(n):
                if self.funktion[z][s]:
                    continue
                if maske == 0:
                    k = (z + s) % 2 == 0
                elif maske == 1:
                    k = z % 2 == 0
                elif maske == 2:
                    k = s % 3 == 0
                elif maske == 3:
                    k = (z + s) % 3 == 0
                elif maske == 4:
                    k = (z // 2 + s // 3) % 2 == 0
                elif maske == 5:
                    k = (z * s) % 2 + (z * s) % 3 == 0
                elif maske == 6:
                    k = ((z * s) % 2 + (z * s) % 3) % 2 == 0
                else:
                    k = ((z + s) % 2 + (z * s) % 3) % 2 == 0
                if k:
                    self.dunkel[z][s] = not self.dunkel[z][s]

    def strafpunkte(self):
        """Strafpunkte nach den vier Regeln des Standards / penalty score by the standard's four rules."""
        m = self.dunkel
        n = self.groesse
        punkte = 0
        spalten = [[m[z][s] for z in range(n)] for s in range(n)]
        muster_a = [True, False, True, True, True, False, True, False, False, False, False]
        muster_b = muster_a[::-1]
        for linie in list(m) + spalten:
            # Regel 1: ≥5 gleichfarbige in Folge / rule 1: runs of ≥5 same colour
            lauf = 1
            for i in range(1, n):
                if linie[i] == linie[i - 1]:
                    lauf += 1
                else:
                    if lauf >= 5:
                        punkte += 3 + (lauf - 5)
                    lauf = 1
            if lauf >= 5:
                punkte += 3 + (lauf - 5)
            # Regel 3: Finder-ähnliches Muster 1:1:3:1:1 mit 4 hellen Modulen
            # rule 3: finder-like 1:1:3:1:1 pattern with 4 light modules
            for i in range(n - 10):
                stueck = linie[i:i + 11]
                if stueck == muster_a or stueck == muster_b:
                    punkte += 40
        # Regel 2: 2×2-Blöcke gleicher Farbe / rule 2: 2×2 blocks of same colour
        for z in range(n - 1):
            for s in range(n - 1):
                c = m[z][s]
                if c == m[z][s + 1] == m[z + 1][s] == m[z + 1][s + 1]:
                    punkte += 3
        # Regel 4: Anteil dunkler Module / rule 4: proportion of dark modules
        dunkel = sum(sum(1 for x in zeile if x) for zeile in m)
        gesamt = n * n
        k = abs(dunkel * 100 - gesamt * 50) // (gesamt * 5)
        punkte += 10 * k
        return punkte


def _fehler(schluessel, **werte):
    """Mac-App 0.9.3.1: ValueError mit Text aus dem Katalog; eigenständig geladen (ohne Paket, z. B. im Test)
    bleibt es beim Schlüssel samt Werten. / ValueError with a text from the catalogue; loaded standalone (without
    the package, e.g. in the test) it carries the key and the values."""
    try:
        from . import texte as _T
    except ImportError:
        return ValueError(schluessel, werte)
    return ValueError(_T.KText(schluessel, **werte))


def _version_waehlen(laenge, ecc):
    """Kleinste Version, in die der Text samt Kopf paßt; sonst ValueError.
    Smallest version that fits the text plus header; otherwise ValueError."""
    for v in range(1, MAX_VERSION + 1):
        kopf = 4 + (8 if v <= 9 else 16)
        if kopf + 8 * laenge <= _datenwoerter(v, ecc) * 8:
            return v
    raise _fehler("c_qrcode_mini.zu_lang", version=MAX_VERSION, stufe=ecc, laenge=laenge)


def matrix(text: str, ecc: str = "M") -> list[list[bool]]:
    """QR-Code-Matrix für `text` (Byte-Modus, UTF-8); True = dunkles Modul, ohne Ruhezone.
    `ecc` ist eine der Stufen "L", "M", "Q", "H". ValueError bei zu langem Text.
    QR code matrix for `text` (byte mode, UTF-8); True = dark module, without quiet zone.
    `ecc` is one of the levels "L", "M", "Q", "H". ValueError if the text is too long."""
    ecc = str(ecc).upper()
    if ecc not in _ECC_BITS:
        raise _fehler("c_qrcode_mini.stufe_unbekannt", stufe=repr(ecc))
    nutzdaten = text.encode("utf-8")
    version = _version_waehlen(len(nutzdaten), ecc)
    woerter = _verschraenken(_bitstrom(nutzdaten, version, ecc), version, ecc)

    raster = _Raster(version)
    raster.funktionsmuster()
    raster.codewoerter(woerter)

    # Beste Maske nach Strafpunkten wählen / choose the best mask by penalty score
    beste, beste_punkte = 0, None
    for maske in range(8):
        raster.maskieren(maske)
        raster.formatinfo(_ECC_BITS[ecc], maske)
        p = raster.strafpunkte()
        if beste_punkte is None or p < beste_punkte:
            beste, beste_punkte = maske, p
        raster.maskieren(maske)  # rückgängig (XOR) / undo (XOR)
    raster.maskieren(beste)
    raster.formatinfo(_ECC_BITS[ecc], beste)
    return [list(zeile) for zeile in raster.dunkel]


def als_text(m) -> str:
    """Matrix als Text ("##" dunkel, "  " hell), zum Debuggen.
    Matrix as text ("##" dark, "  " light), for debugging."""
    return "\n".join("".join("##" if x else "  " for x in zeile) for zeile in m)


if __name__ == "__main__":
    import sys
    print(als_text(matrix(" ".join(sys.argv[1:]) or "alc://akku/1")))
