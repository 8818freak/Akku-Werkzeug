# -*- coding: utf-8 -*-
# Mac-App 0.6.0: Ed25519 (RFC 8032) – zum Prüfen signierter Offline-Aktualisierungen
# Mac app 0.6.0: Ed25519 (RFC 8032) – to verify signed offline updates
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Mac-App 0.9.3: Signieren und Prüfen macht das bewährte Paket „cryptography“ (Apache-2.0/BSD, OpenSSL) statt der
# bisherigen eigenen Umsetzung in reinem Python. Format der Signaturen und Schlüssel bleibt gleich (Ed25519 nach
# RFC 8032: geheimer Schlüssel = 32 Byte, öffentlicher = 32 Byte, Signatur = 64 Byte). Auf dem Pi bringt das Paket
# python3-cryptography mit (Depends). Signiert wird ausschließlich auf dem Rechner des Herausgebers
# (werkzeuge/akkuupdate_bauen.py).
# Mac app 0.9.3: signing and verifying is done by the proven "cryptography" package (Apache-2.0/BSD, OpenSSL) instead
# of the former own pure-Python code. Signature and key format unchanged (Ed25519, RFC 8032). On the Pi the package
# depends on python3-cryptography. Signing only happens on the publisher's machine (werkzeuge/akkuupdate_bauen.py).
#
from . import texte as T
import hashlib
import json
import mmap
import struct


def _ed25519():
   """Ed25519-Klassen von „cryptography“ (erst bei Bedarf geladen); fehlt das Paket, eine verständliche Meldung.
   Ed25519 classes of "cryptography" (loaded on demand); a clear message if the package is missing."""
   try:
      from cryptography.exceptions import InvalidSignature
      from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
   except ImportError as x:
      raise ValueError("%s / %s: %s" % (T.beide("c_signatur.paket_fehlt") + (x,)))
   return Ed25519PrivateKey, Ed25519PublicKey, InvalidSignature


def oeffentlich(sk):
   """Öffentlicher Schlüssel (32 Byte) zum geheimen (32 Byte). / public key for a secret key."""
   priv, _pub, _f = _ed25519()
   return priv.from_private_bytes(bytes(sk)).public_key().public_bytes_raw()


def signieren(sk, nachricht):
   """Signatur (64 Byte). Nur auf dem eigenen Rechner benutzen. / signature; use on your own machine only."""
   priv, _pub, _f = _ed25519()
   return priv.from_private_bytes(bytes(sk)).sign(bytes(nachricht))


def pruefen(pk, nachricht, sig):
   """True, wenn sig eine gültige Signatur von nachricht unter pk ist (nachricht darf auch ein memoryview sein).
   True if sig is a valid signature of the message under the public key pk (the message may be a memoryview)."""
   _priv, pub, ungueltig = _ed25519()
   if len(pk) != 32 or len(sig) != 64:
      return False
   try:
      schl = pub.from_public_bytes(bytes(pk))
   except ValueError:
      return False
   try:
      try:
         schl.verify(bytes(sig), nachricht)
      except TypeError:
         # ältere cryptography-Fassungen nehmen nur bytes / older cryptography versions only take bytes
         schl.verify(bytes(sig), bytes(nachricht))
      return True
   except ungueltig:
      return False


# --------------------------------------------------------------------------- Aktualisierungspaket / update package
# Aufbau: b"AWU1" + Signatur (64) + Länge Kopf (4, big endian) + Kopf (JSON) + Nutzlast (tar.gz)
# Die Signatur deckt alles hinter ihr ab (Länge, Kopf, Nutzlast). Kopf: {"version", "plattform", "sha256", "groesse"}.
# layout: magic + signature + header length + JSON header + payload; the signature covers everything after it.
MAGIE = b"AWU1"

# Öffentlicher Prüfschlüssel der Aktualisierungen (der geheime liegt nur beim Herausgeber, nie im Quelltext)
# public update key (the secret key stays with the publisher, never in the sources)
OEFFENTLICHER_SCHLUESSEL = bytes.fromhex("344c0456b7e9b1a8f263926976856b74208f0f965e8221acb0d746808f2c54a9")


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
      raise ValueError(T.t("c_signatur.diese_fassung_enthaelt_noch_keinen", "de"))
   if len(roh) < 72 or roh[:4] != MAGIE:
      raise ValueError(T.t("c_signatur.keine_aktualisierungsdatei_des_akku_werkzeugs", "de"))
   sig, rest = roh[4:68], roh[68:]
   if not pruefen(pk, rest, sig):
      raise ValueError(T.t("c_signatur.signatur_ungueltig_datei_veraendert_oder", "de"))
   n = struct.unpack(">I", rest[:4])[0]
   if n > 65536 or 4 + n > len(rest):
      raise ValueError(T.t("c_signatur.kopf_beschaedigt", "de"))
   kopf = json.loads(rest[4:4 + n].decode("utf-8"))
   nutzlast = rest[4 + n:]
   if hashlib.sha256(nutzlast).hexdigest() != kopf.get("sha256") or len(nutzlast) != kopf.get("groesse"):
      raise ValueError(T.t("c_signatur.pruefsumme_stimmt_nicht", "de"))
   return kopf, nutzlast


def paket_datei_pruefen(pfad, pk=None, max_kopf=65536):
   """Wie paket_pruefen, aber direkt aus der Datei (per mmap, ohne die Nutzlast ins RAM zu kopieren – wichtig auf
   dem Pi Zero 2 W). Liefert (kopf, lage_nutzlast).
   like paket_pruefen but straight from the file (via mmap, without copying the payload into RAM); returns
   (header, payload offset)."""
   pk = pk or OEFFENTLICHER_SCHLUESSEL
   if pk == bytes(32):
      raise ValueError(T.t("c_signatur.diese_fassung_enthaelt_noch_keinen", "de"))
   with open(pfad, "rb") as f:
      anfang = f.read(72)
      if len(anfang) < 72 or anfang[:4] != MAGIE:
         raise ValueError(T.t("c_signatur.keine_aktualisierungsdatei_des_akku_werkzeugs", "de"))
      sig = anfang[4:68]
      n = struct.unpack(">I", anfang[68:72])[0]
      if n > max_kopf:
         raise ValueError(T.t("c_signatur.kopf_beschaedigt", "de"))
      kopf_roh = f.read(n)
      if len(kopf_roh) != n:
         raise ValueError(T.t("c_signatur.datei_unvollstaendig", "de"))
      # Alle Sichten vor dem Schließen freigeben (sonst BufferError) / release all views before closing
      with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m, memoryview(m) as mv:
         # Signatur über alles hinter ihr (Länge, Kopf, Nutzlast) / signature over everything after it
         with mv[68:] as rest:
            gut = pruefen(pk, rest, sig)
         if gut:
            with mv[72 + n:] as nutzlast:
               h256 = hashlib.sha256(nutzlast).hexdigest()
               groesse = len(nutzlast)
   if not gut:
      raise ValueError(T.t("c_signatur.signatur_ungueltig_datei_veraendert_oder", "de"))
   kopf = json.loads(kopf_roh.decode("utf-8"))
   if h256 != kopf.get("sha256") or groesse != kopf.get("groesse"):
      raise ValueError(T.t("c_signatur.pruefsumme_stimmt_nicht", "de"))
   return kopf, 72 + n


def version_tupel(v):
   """Versionstext → Zahlentupel mit 4 Stellen zum Vergleichen ("1.2b" → (1, 2, 0, 0)).
   version string → 4-element number tuple for comparison ("1.2b" → (1, 2, 0, 0))."""
   aus = []
   for t in str(v).split("."):
      z = "".join(c for c in t if c.isdigit())
      aus.append(int(z) if z else 0)
   return tuple(aus + [0] * (4 - len(aus)))
