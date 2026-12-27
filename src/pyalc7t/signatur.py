# -*- coding: utf-8 -*-
# Mac-App 0.6.0: Ed25519 (RFC 8032) in reinem Python – zum Prüfen signierter Offline-Aktualisierungen
# Mac app 0.6.0: Ed25519 (RFC 8032) in pure Python – to verify signed offline updates
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Eigene Umsetzung nach den Formeln in RFC 8032 (keine Fremdbibliothek, damit der Dienst auf dem Pi ohne Zusatzpakete
# prüfen kann). Langsam (≈ 0,1 s je Prüfung), aber nur für seltene Aktualisierungen gedacht. Nicht zeitkonstant –
# deshalb wird hier nur geprüft; signiert wird ausschließlich auf dem eigenen Rechner (werkzeuge/update_signieren.py).
# own implementation of the RFC 8032 formulas; slow, not constant-time – only verification runs on the device.
#
import hashlib
import json
import struct

P = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493
D = (-121665 * pow(121666, P - 2, P)) % P
I = pow(2, (P - 1) // 4, P)


def _xr(y):
   """x-Koordinate zu y auf der Kurve (Quadratwurzel mod P, RFC 8032 5.1.3), None wenn es keine gibt.
   x coordinate for y on the curve (square root mod P, RFC 8032 5.1.3), None if there is none."""
   xx = (y * y - 1) * pow(D * y * y + 1, P - 2, P)
   x = pow(xx, (P + 3) // 8, P)
   if (x * x - xx) % P != 0:
      x = (x * I) % P
   if (x * x - xx) % P != 0:
      return None
   return x


_BY = (4 * pow(5, P - 2, P)) % P
_BX = _xr(_BY)
if _BX % 2:
   _BX = P - _BX
B = (_BX, _BY, 1, (_BX * _BY) % P)


def _add(a, b):
   """Addiert die Punkte a und b (erweiterte Koordinaten X, Y, Z, T). / adds the points a and b (extended coordinates)."""
   x1, y1, z1, t1 = a; x2, y2, z2, t2 = b
   A = (y1 - x1) * (y2 - x2) % P; Bb = (y1 + x1) * (y2 + x2) % P
   C = 2 * t1 * t2 * D % P; Dd = 2 * z1 * z2 % P
   E, F, G, H = Bb - A, Dd - C, Dd + C, Bb + A
   return (E * F % P, G * H % P, F * G % P, E * H % P)


def _mul(s, pkt):
   """Skalarmultiplikation s·pkt (Verdoppeln und Addieren, nicht zeitkonstant).
   scalar multiplication s·pkt (double-and-add, not constant-time)."""
   q = (0, 1, 1, 0)
   while s > 0:
      if s & 1:
         q = _add(q, pkt)
      pkt = _add(pkt, pkt)
      s >>= 1
   return q


def _gleich(a, b):
   return (a[0] * b[2] - b[0] * a[2]) % P == 0 and (a[1] * b[2] - b[1] * a[2]) % P == 0


def _kodieren(pkt):
   """Punkt → 32 Byte (y little endian, das oberste Bit ist das Vorzeichen von x).
   point → 32 bytes (y little endian, the top bit is the sign of x)."""
   zi = pow(pkt[2], P - 2, P)
   x, y = pkt[0] * zi % P, pkt[1] * zi % P
   return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def _dekodieren(s):
   """32 Byte → Punkt; None bei ungültiger Kodierung (y >= P, keine Wurzel, falsches Vorzeichen).
   32 bytes → point; None for an invalid encoding (y >= P, no root, bad sign)."""
   if len(s) != 32:
      return None
   y = int.from_bytes(s, "little"); vz = y >> 255; y &= (1 << 255) - 1
   if y >= P:
      return None
   x = _xr(y)
   if x is None or (x == 0 and vz):
      return None
   if x & 1 != vz:
      x = P - x
   return (x, y, 1, x * y % P)


def _h(*teile):
   return int.from_bytes(hashlib.sha512(b"".join(teile)).digest(), "little")


def _geheim(sk):
   """Geheimen Skalar a und Präfix aus dem 32-Byte-Schlüssel ableiten (RFC 8032 5.1.5).
   derive the secret scalar a and the prefix from the 32-byte key (RFC 8032 5.1.5)."""
   h = hashlib.sha512(sk).digest()
   a = int.from_bytes(h[:32], "little")
   # DE: „Clamping“: untere 3 Bit löschen, Bit 254 setzen / EN: clamping: clear low 3 bits, set bit 254
   a &= (1 << 254) - 8; a |= 1 << 254
   return a, h[32:]


def oeffentlich(sk):
   """Öffentlicher Schlüssel (32 Byte) zum geheimen (32 Byte). / public key for a secret key."""
   a, _ = _geheim(sk)
   return _kodieren(_mul(a, B))


def signieren(sk, nachricht):
   """Signatur (64 Byte). Nur auf dem eigenen Rechner benutzen. / signature; use on your own machine only."""
   a, praefix = _geheim(sk)
   A = _kodieren(_mul(a, B))
   r = _h(praefix, nachricht) % L
   R = _kodieren(_mul(r, B))
   s = (r + _h(R, A, nachricht) * a) % L
   return R + int.to_bytes(s, 32, "little")


def pruefen(pk, nachricht, sig):
   """True, wenn sig eine gültige Signatur von nachricht unter pk ist.
   True if sig is a valid signature of the message under the public key pk."""
   if len(pk) != 32 or len(sig) != 64:
      return False
   A = _dekodieren(pk); R = _dekodieren(sig[:32])
   if A is None or R is None:
      return False
   s = int.from_bytes(sig[32:], "little")
   # DE: s >= L ablehnen (verhindert formbare Signaturen) / EN: reject s >= L (prevents malleable signatures)
   if s >= L:
      return False
   h = _h(sig[:32], pk, nachricht) % L
   return _gleich(_mul(s, B), _add(R, _mul(h, A)))


# --------------------------------------------------------------------------- Aktualisierungspaket / update package
# Aufbau: b"AWU1" + Signatur (64) + Länge Kopf (4, big endian) + Kopf (JSON) + Nutzlast (tar.gz)
# Die Signatur deckt alles hinter ihr ab (Länge, Kopf, Nutzlast). Kopf: {"version", "plattform", "sha256", "groesse"}.
# layout: magic + signature + header length + JSON header + payload; the signature covers everything after it.
MAGIE = b"AWU1"

# Öffentlicher Prüfschlüssel der Aktualisierungen (der geheime liegt nur beim Herausgeber, nie im Quelltext)
# public update key (the secret key stays with the publisher, never in the sources)
OEFFENTLICHER_SCHLUESSEL = bytes.fromhex("c18a3637e9ca74ca58129e9c33c57f2dfca5974c1ace278b9e6cdb508f35fce3")


def paket_bauen(sk, kopf, nutzlast):
   """Signiertes Aktualisierungspaket bauen (nur beim Herausgeber). Ergänzt sha256 und groesse im Kopf.
   build a signed update package (publisher only); adds sha256 and size to the header."""
   kopf = dict(kopf, sha256=hashlib.sha256(nutzlast).hexdigest(), groesse=len(nutzlast))
   k = json.dumps(kopf, ensure_ascii=False, sort_keys=True).encode("utf-8")
   rest = struct.pack(">I", len(k)) + k + nutzlast
   return MAGIE + signieren(sk, rest) + rest


def paket_pruefen(roh, pk=None):
   """(kopf, nutzlast) oder ValueError mit verständlicher Meldung. / (header, payload) or ValueError."""
   pk = pk or OEFFENTLICHER_SCHLUESSEL
   if pk == bytes(32):
      raise ValueError("Diese Fassung enthält noch keinen Prüfschlüssel – Aktualisierungen sind gesperrt")
   if len(roh) < 72 or roh[:4] != MAGIE:
      raise ValueError("Keine Aktualisierungsdatei des Akku-Werkzeugs")
   sig, rest = roh[4:68], roh[68:]
   if not pruefen(pk, rest, sig):
      raise ValueError("Signatur ungültig – Datei verändert oder nicht vom Herausgeber")
   n = struct.unpack(">I", rest[:4])[0]
   if n > 65536 or 4 + n > len(rest):
      raise ValueError("Kopf beschädigt")
   kopf = json.loads(rest[4:4 + n].decode("utf-8"))
   nutzlast = rest[4 + n:]
   if hashlib.sha256(nutzlast).hexdigest() != kopf.get("sha256") or len(nutzlast) != kopf.get("groesse"):
      raise ValueError("Prüfsumme stimmt nicht")
   return kopf, nutzlast


def paket_datei_pruefen(pfad, pk=None, max_kopf=65536):
   """Wie paket_pruefen, aber streamend aus einer Datei (wenig Speicher, z. B. Pi Zero 2 W).
   Liefert (kopf, lage_nutzlast). / like paket_pruefen but streaming from a file; returns (header, payload offset)."""
   pk = pk or OEFFENTLICHER_SCHLUESSEL
   if pk == bytes(32):
      raise ValueError("Diese Fassung enthält noch keinen Prüfschlüssel – Aktualisierungen sind gesperrt")
   with open(pfad, "rb") as f:
      anfang = f.read(72)
      if len(anfang) < 72 or anfang[:4] != MAGIE:
         raise ValueError("Keine Aktualisierungsdatei des Akku-Werkzeugs")
      sig = anfang[4:68]
      n = struct.unpack(">I", anfang[68:72])[0]
      if n > max_kopf:
         raise ValueError("Kopf beschädigt")
      kopf_roh = f.read(n)
      if len(kopf_roh) != n:
         raise ValueError("Datei unvollständig")
      # DE: Signatur wie in pruefen(), nur wird der SHA-512 über die Nutzlast blockweise gefüttert
      # EN: same check as pruefen(), but SHA-512 is fed with the payload block by block
      A = _dekodieren(pk); R = _dekodieren(sig[:32])
      s = int.from_bytes(sig[32:], "little")
      if A is None or R is None or s >= L:
         raise ValueError("Signatur ungültig – Datei verändert oder nicht vom Herausgeber")
      h512 = hashlib.sha512(sig[:32] + pk + anfang[68:72] + kopf_roh)
      h256 = hashlib.sha256(); groesse = 0
      while True:
         block = f.read(1 << 20)
         if not block:
            break
         h512.update(block); h256.update(block); groesse += len(block)
   h = int.from_bytes(h512.digest(), "little") % L
   if not _gleich(_mul(s, B), _add(R, _mul(h, A))):
      raise ValueError("Signatur ungültig – Datei verändert oder nicht vom Herausgeber")
   kopf = json.loads(kopf_roh.decode("utf-8"))
   if h256.hexdigest() != kopf.get("sha256") or groesse != kopf.get("groesse"):
      raise ValueError("Prüfsumme stimmt nicht")
   return kopf, 72 + n


def version_tupel(v):
   """Versionstext → Zahlentupel mit 4 Stellen zum Vergleichen ("1.2b" → (1, 2, 0, 0)).
   version string → 4-element number tuple for comparison ("1.2b" → (1, 2, 0, 0))."""
   aus = []
   for t in str(v).split("."):
      z = "".join(c for c in t if c.isdigit())
      aus.append(int(z) if z else 0)
   return tuple(aus + [0] * (4 - len(aus)))
