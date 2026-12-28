# -*- coding: utf-8 -*-
# Mac-App 0.9.3: eigene kleine Zertifizierungsstelle (CA) für HTTPS im eingebauten Webserver.
#
# Schlüssel und Zertifikate erzeugt das bewährte Paket „cryptography“ (Apache-2.0/BSD, nutzt OpenSSL) – keine
# selbstgeschriebene Kryptographie. Erzeugt wird nur:
#   - je ein Schlüsselpaar ECDSA P-256 (Zufall des Betriebssystems),
#   - zwei Zertifikate (X.509 v3, Signatur ECDSA mit SHA-256).
# Die eigentliche Verschlüsselung (TLS) macht das ssl-Modul von Python (OpenSSL) – daran ändert sich nichts.
#
# Dateien im Zertifikatsordner (Ordner 0700, Schlüssel 0600, nie in Logs oder Sicherungen):
#   ca.key / ca.crt          Zertifizierungsstelle, zehn Jahre gültig, nur für eigene Namen (Namenseinschränkung:
#                            *.local, localhost und private IPv4-Netze – selbst ein gestohlener CA-Schlüssel taugt so
#                            nicht für fremde Webseiten)
#   server.key / server.crt  Serverzertifikat, 800 Tage (Apple: höchstens 825), SAN = alle eigenen Adressen;
#                            wird neu erzeugt, wenn sich die Adressen ändern oder es in 30 Tagen abläuft
#   kette.pem                server.crt + ca.crt (so sieht die Android-App die CA in der Kette und kann sie pinnen)
#   info.json                Namen/Adressen, Fingerabdrücke, Laufzeiten
# Zertifikatsordner: <Datenordner>/Zertifikate; auf dem Raspberry Pi setzt der Dienst AKKUWERKZEUG_ZERTIFIKATE_ORDNER
# (/var/lib/akkuwerkzeug/zertifikate, SD-Karte) – der private CA-Schlüssel kommt so nie in den RAM-Puffer und nie
# auf die Netzablage. Schlüssel werden als SEC1 („EC PRIVATE KEY“) geschrieben wie in den ersten 0.9.3-Proben;
# solche Dateien bleiben lesbar.
#
# 0.9.3: own small certificate authority (CA) for HTTPS in the built-in web server. Keys and certificates are made by
# the proven "cryptography" package (Apache-2.0/BSD, uses OpenSSL) – no hand-written cryptography. Only key generation
# (ECDSA P-256, OS randomness) and two X.509 v3 certificates (ECDSA-SHA256) happen here; TLS itself is Python's ssl
# module. Files in the certificate folder (folder 0700, keys 0600, never in logs or backups): CA (ten years, name
# constraints: *.local, localhost, private IPv4), server certificate (800 days, Apple max 825, SAN = all own addresses,
# renewed on address change or 30 days before expiry), chain (server + CA, so the Android app can pin the CA),
# info.json. Folder: <data folder>/Zertifikate; on the Raspberry Pi the service sets AKKUWERKZEUG_ZERTIFIKATE_ORDNER
# (on the SD card) so the private CA key never enters the RAM buffer or the network share. Keys are written as SEC1
# like the first 0.9.3 trials; such files stay readable.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import base64
import datetime
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import threading

CA_TAGE = 3650                       # zehn Jahre / ten years
SERVER_TAGE = 800                    # Apple: höchstens 825 Tage / Apple: at most 825 days
ERNEUERN_TAGE = 30                   # so lange vor dem Ablauf neu erzeugen / renew this long before expiry
_SPERRE = threading.Lock()
DATEIEN = ("ca.key", "ca.crt", "server.key", "server.crt", "kette.pem", "info.json")

# Erlaubte Namen der CA (Namenseinschränkung) / names the CA may sign for (name constraints)
ERLAUBT_DNS = ("local", "localhost")
ERLAUBT_NETZE = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16")


# =========================================================================== cryptography
def _krypto():
   """Die nötigen Teile von „cryptography“ (erst bei Bedarf geladen, damit Programme ohne HTTPS auch ohne das Paket
   starten); fehlt es, gibt es eine verständliche Meldung.
   the needed parts of "cryptography" (loaded on demand so programs without HTTPS start without it); a clear
   message if it is missing."""
   try:
      from cryptography import x509
      from cryptography.hazmat.primitives import hashes, serialization
      from cryptography.hazmat.primitives.asymmetric import ec
      from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
   except ImportError as x:
      raise RuntimeError("Für HTTPS fehlt das Paket „cryptography“ (Pi: sudo apt install python3-cryptography) / "
                         "HTTPS needs the package \"cryptography\": %s" % x)
   return x509, hashes, serialization, ec, ExtendedKeyUsageOID, NameOID


def schluessel_neu():
   """Neuer privater Schlüssel ECDSA P-256 (Zufall des Betriebssystems). / new private P-256 key (OS randomness)."""
   _x509, _h, _s, ec, _e, _n = _krypto()
   return ec.generate_private_key(ec.SECP256R1())


def _name(cn, o):
   """X.509-Name aus Organisation und Common Name (UTF8String). / X.509 name with the organisation and the common name."""
   x509, _h, _s, _ec, _e, NameOID = _krypto()
   return x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, o), x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def _zertifikat(schl_aussteller, aussteller, schl_inhaber_oeff, inhaber, tage, ca, namen=(), ips=()):
   """Ein X.509-v3-Zertifikat (cryptography-Objekt) und sein Ablauf. schl_aussteller = privater Schlüssel der CA,
   schl_inhaber_oeff = öffentlicher Schlüssel des Inhabers.
   one X.509 v3 certificate (cryptography object) and its expiry; issuer private key, holder public key."""
   x509, hashes, _s, _ec, ExtendedKeyUsageOID, _n = _krypto()
   jetzt = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
   von = jetzt - datetime.timedelta(hours=1)                # kleine Uhrabweichungen / small clock skew
   bis = jetzt + datetime.timedelta(days=tage)
   serie = int.from_bytes(secrets.token_bytes(16), "big") >> 1 | 1
   b = (x509.CertificateBuilder().subject_name(inhaber).issuer_name(aussteller).public_key(schl_inhaber_oeff)
        .serial_number(serie).not_valid_before(von).not_valid_after(bis))
   ku = dict(content_commitment=False, key_encipherment=False, data_encipherment=False, key_agreement=False,
             encipher_only=False, decipher_only=False)
   if ca:
      b = b.add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
      b = b.add_extension(x509.KeyUsage(digital_signature=False, key_cert_sign=True, crl_sign=True, **ku), critical=True)
      erlaubt = [x509.DNSName(x) for x in ERLAUBT_DNS] + \
                [x509.IPAddress(ipaddress.ip_network(x)) for x in ERLAUBT_NETZE]
      # Namenseinschränkung nicht kritisch: wer sie nicht kennt, ignoriert sie (statt abzulehnen)
      # name constraints non-critical: clients that do not know them ignore them (instead of rejecting)
      b = b.add_extension(x509.NameConstraints(permitted_subtrees=erlaubt, excluded_subtrees=None), critical=False)
   else:
      b = b.add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
      b = b.add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=False, crl_sign=False, **ku), critical=True)
      b = b.add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
      san = [x509.DNSName(n) for n in namen] + [x509.IPAddress(ipaddress.ip_address(i)) for i in ips]
      b = b.add_extension(x509.SubjectAlternativeName(san), critical=False)
      b = b.add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(schl_aussteller.public_key()),
                          critical=False)
   b = b.add_extension(x509.SubjectKeyIdentifier.from_public_key(schl_inhaber_oeff), critical=False)
   return b.sign(schl_aussteller, hashes.SHA256()), bis


def _schluessel_pem(schl):
   """Privater Schlüssel als PEM „EC PRIVATE KEY“ (SEC1, unverschlüsselt – geschützt durch 0600).
   private key as SEC1 PEM (unencrypted – protected by mode 0600)."""
   _x, _h, serialization, _ec, _e, _n = _krypto()
   return schl.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                             serialization.NoEncryption()).decode("ascii")


def _schluessel_laden(pem):
   """Privaten Schlüssel aus PEM laden (SEC1 oder PKCS#8); None, wenn unbrauchbar oder kein P-256.
   load a private key from PEM (SEC1 or PKCS#8); None if unusable or not P-256."""
   _x, _h, serialization, ec, _e, _n = _krypto()
   if not pem:
      return None
   try:
      k = serialization.load_pem_private_key(pem.encode("ascii"), password=None)
   except (ValueError, TypeError, UnicodeError):
      return None
   if not isinstance(k, ec.EllipticCurvePrivateKey) or k.curve.name != "secp256r1":
      return None
   return k


def _zert_pem(zert):
   """Zertifikat als PEM-Text. / certificate as PEM text."""
   _x, _h, serialization, _ec, _e, _n = _krypto()
   return zert.public_bytes(serialization.Encoding.PEM).decode("ascii")


def _zert_laden(pem):
   """Zertifikat aus PEM (oder None). / certificate from PEM (or None)."""
   x509 = _krypto()[0]
   der = _pem_lesen(pem, "CERTIFICATE")
   if not der:
      return None
   try:
      return x509.load_der_x509_certificate(der)
   except ValueError:
      return None


def _pem_lesen(text, art):
   """Ersten PEM-Block der Art als DER (oder None). / first PEM block as DER (or None)."""
   m = re.search(r"-----BEGIN %s-----(.*?)-----END %s-----" % (art, art), text or "", re.S)
   try:
      return base64.b64decode("".join(m.group(1).split())) if m else None
   except ValueError:
      return None


# =========================================================================== Dateien / files
def _datenordner_zertifikate():
   """Bisheriger Ort im Datenordner. / the usual place in the data folder."""
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Zertifikate")


def ordner():
   """Ordner der Zertifikate: AKKUWERKZEUG_ZERTIFIKATE_ORDNER (Pi-Dienst: dauerhaft auf der SD-Karte, außerhalb von
   RAM-Puffer und Netzablage), sonst <Datenordner>/Zertifikate.
   certificate folder: AKKUWERKZEUG_ZERTIFIKATE_ORDNER (Pi service: persistent on the SD card, outside RAM buffer and
   network share), else <data folder>/Zertifikate."""
   eigen = os.environ.get("AKKUWERKZEUG_ZERTIFIKATE_ORDNER", "").strip()
   return eigen or _datenordner_zertifikate()


def _umziehen():
   """Pi (0.9.3): Zertifikate, die noch im Datenordner liegen (RAM-Puffer/Netzablage!), an den eigenen Ort holen
   und im Datenordner löschen – die CA bleibt dieselbe, niemand muß ihr neu vertrauen.
   Pi (0.9.3): move certificates still in the data folder (RAM buffer/network share!) to their own place and delete
   them in the data folder – the CA stays the same, nobody has to trust it again."""
   neu = ordner()
   alt = _datenordner_zertifikate()
   if not os.path.isdir(alt) or os.path.realpath(alt) == os.path.realpath(neu):
      return False
   if not os.path.isfile(os.path.join(neu, "ca.key")) and os.path.isfile(os.path.join(alt, "ca.key")):
      os.makedirs(neu, mode=0o700, exist_ok=True)
      for n in DATEIEN:
         q = os.path.join(alt, n)
         if os.path.isfile(q):
            with open(q, encoding="utf-8") as f:
               _schreiben(n, f.read(), geheim=n.endswith(".key"))
   shutil.rmtree(alt, ignore_errors=True)
   return True


def _pfad(name):
   """Pfad einer Datei im Zertifikatsordner. / path of a file in the certificate folder."""
   return os.path.join(ordner(), name)


def _schreiben(name, text, geheim=False):
   """Atomar schreiben; Schlüssel gleich mit 0600 anlegen (nie kurz für andere lesbar).
   write atomically; keys created with 0600 right away (never briefly readable by others)."""
   os.makedirs(ordner(), mode=0o700, exist_ok=True)
   try:
      os.chmod(ordner(), 0o700)
   except OSError:
      pass
   p = _pfad(name)
   tmp = p + ".neu"
   fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if geheim else 0o644)
   try:
      os.fchmod(fd, 0o600 if geheim else 0o644)
   except (OSError, AttributeError):
      pass
   with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
      f.write(text)
   os.replace(tmp, p)
   if geheim:
      try:
         os.chmod(p, 0o600)
      except OSError:
         pass


def _lesen(name):
   """Datei als Text oder "". / file as text or ""."""
   try:
      with open(_pfad(name), encoding="utf-8") as f:
         return f.read()
   except OSError:
      return ""


def info():
   """Gespeicherte Angaben (leer, wenn noch nichts erzeugt). / stored info (empty if nothing created yet)."""
   try:
      return json.loads(_lesen("info.json") or "{}")
   except ValueError:
      return {}


def fingerabdruck(der, trenner=":"):
   """SHA-256 als „AB:CD:…“ (zum Vergleichen am Bildschirm). / SHA-256 as "AB:CD:…" for comparing on screen."""
   h = hashlib.sha256(der).hexdigest().upper()
   return trenner.join(h[i:i + 2] for i in range(0, len(h), 2))


def pin(der):
   """SHA-256 als base64url ohne „=“ (43 Zeichen, für den Kopplungscode). / SHA-256 as base64url (pairing code)."""
   return base64.urlsafe_b64encode(hashlib.sha256(der).digest()).decode("ascii").rstrip("=")


def ca_pem():
   """CA-Zertifikat als PEM oder "" (öffentlich, darf weitergegeben werden). / CA certificate as PEM or ""."""
   return _lesen("ca.crt")


def ca_der():
   """CA-Zertifikat als DER oder None. / CA certificate as DER or None."""
   return _pem_lesen(ca_pem(), "CERTIFICATE")


def vorhanden():
   """Sind CA und Serverzertifikat da? / do CA and server certificate exist?"""
   return all(os.path.isfile(_pfad(n)) for n in ("ca.key", "ca.crt", "server.key", "kette.pem"))


def eigene_namen(extra=()):
   """(DNS-Namen, IPv4-Adressen) für das Serverzertifikat: alle eigenen privaten IPv4-Adressen, 127.0.0.1, localhost,
   <rechner>.local und Zusatznamen (Pi: akkuwerkzeug.local). Nur, was die Namenseinschränkung der CA erlaubt.
   (DNS names, IPv4 addresses) for the server certificate, limited to what the CA's name constraints allow."""
   from . import kopplung
   namen, ips = ["localhost"], ["127.0.0.1"]
   try:
      gefunden = kopplung.adressen(hoechstens=8)
   except Exception:
      gefunden = []
   h = socket.gethostname().split(".")[0].strip().lower()
   if h and re.fullmatch(r"[a-z0-9-]{1,40}", h):
      gefunden.append(h + ".local")
   for x in list(gefunden) + list(extra or ()):
      x = str(x or "").strip().lower()
      if not x:
         continue
      try:
         a = ipaddress.ip_address(x)
      except ValueError:
         if x.endswith(".local") and re.fullmatch(r"[a-z0-9.-]{1,80}", x) and x not in namen:
            namen.append(x)
         continue
      if a.version == 4 and any(a in ipaddress.ip_network(n) for n in ERLAUBT_NETZE) and x not in ips:
         ips.append(x)
   return namen, ips


def _ablauf(info_d, schluessel):
   """Zeitpunkt aus info.json oder None. / timestamp from info.json or None."""
   try:
      return datetime.datetime.fromisoformat(info_d[schluessel])
   except (KeyError, ValueError, TypeError):
      return None


def sicherstellen(extra=(), namen_ips=None, erzwingen=False):
   """CA (falls nötig) und Serverzertifikat (falls fehlend, abgelaufen/bald fällig oder Adressen geändert) erzeugen.
   → dict wie zustand(); erzeugt=True, wenn neu geschrieben. Nichts wird an das System übergeben.
   create the CA (if needed) and the server certificate (if missing, expiring or addresses changed). Nothing is
   installed into the system."""
   x509, _h, serialization, _ec, _e, _n = _krypto()
   with _SPERRE:
      _umziehen()
      namen, ips = namen_ips if namen_ips is not None else eigene_namen(extra)
      i = info()
      jetzt = datetime.datetime.now(datetime.timezone.utc)
      ca_key = _schluessel_laden(_lesen("ca.key"))
      ca_zert = _zert_laden(_lesen("ca.crt"))
      ca_ab = _ablauf(i, "ca_bis")         # unbekannt (info.json fehlt) = behalten / unknown = keep
      # Schlüssel und Zertifikat müssen zusammengehören / key and certificate must belong together
      paar = bool(ca_key and ca_zert) and ca_zert.public_key().public_bytes(
         serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo) == ca_key.public_key().public_bytes(
         serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
      ca_ok = paar and (ca_ab is None or ca_ab > jetzt + datetime.timedelta(days=ERNEUERN_TAGE))
      erzeugt = False
      if not ca_ok:
         ca_key = schluessel_neu()
         kennung = "%s %s" % (socket.gethostname().split(".")[0][:30] or "Rechner", secrets.token_hex(2).upper())
         name_ca = _name("Akku-Werkzeug CA %s" % kennung, "Mathias Akku-Werkzeug")
         ca_zert, ca_bis = _zertifikat(ca_key, name_ca, ca_key.public_key(), name_ca, CA_TAGE, True)
         _schreiben("ca.key", _schluessel_pem(ca_key), geheim=True)
         _schreiben("ca.crt", _zert_pem(ca_zert))
         i = dict(ca_bis=ca_bis.isoformat(), ca_name="Akku-Werkzeug CA %s" % kennung)
         erzeugt = True
      fp_ca = fingerabdruck(ca_zert.public_bytes(serialization.Encoding.DER))
      srv_ok = (not erzeugt and not erzwingen and os.path.isfile(_pfad("server.key")) and os.path.isfile(_pfad("kette.pem"))
                and i.get("namen") == namen and i.get("ips") == ips and i.get("ca_fingerabdruck") == fp_ca
                and (_ablauf(i, "server_bis") or jetzt) > jetzt + datetime.timedelta(days=ERNEUERN_TAGE))
      if not srv_ok:
         srv_key = schluessel_neu()
         srv_zert, srv_bis = _zertifikat(ca_key, ca_zert.subject, srv_key.public_key(),
                                         _name("Mathias Akku-Werkzeug", "Mathias Akku-Werkzeug"),
                                         SERVER_TAGE, False, namen, ips)
         _schreiben("server.key", _schluessel_pem(srv_key), geheim=True)
         _schreiben("server.crt", _zert_pem(srv_zert))
         _schreiben("kette.pem", _zert_pem(srv_zert) + _zert_pem(ca_zert))
         i.update(namen=namen, ips=ips, server_bis=srv_bis.isoformat(), ca_fingerabdruck=fp_ca,
                  ca_pin=pin(ca_zert.public_bytes(serialization.Encoding.DER)),
                  erzeugt=datetime.datetime.now().replace(microsecond=0).isoformat())
         _schreiben("info.json", json.dumps(i, ensure_ascii=False, indent=1))
         erzeugt = True
   d = zustand()
   d["erzeugt_neu"] = erzeugt
   return d


def zustand():
   """Anzeige: vorhanden, Fingerabdrücke (SHA-256, SHA-1), Pin, Laufzeiten, Namen. / display info with the fingerprints, the pin and the validity."""
   i = info()
   da = vorhanden()
   der = ca_der() if da else None
   return dict(vorhanden=bool(der), fingerabdruck=fingerabdruck(der) if der else "",
               fingerabdruck_sha1=":".join("%02X" % b for b in hashlib.sha1(der).digest()) if der else "",
               pin=pin(der) if der else "", ca_name=i.get("ca_name", ""), ca_bis=i.get("ca_bis", ""),
               server_bis=i.get("server_bis", ""), namen=list(i.get("namen") or []), ips=list(i.get("ips") or []),
               erzeugt=i.get("erzeugt", ""))


def neu_erzeugen_alles():
   """CA UND Serverzertifikat neu (danach muß man der neuen CA wieder vertrauen). / new CA and server certificate."""
   with _SPERRE:
      for n in DATEIEN:
         try:
            os.remove(_pfad(n))
         except OSError:
            pass
   return sicherstellen()


def ssl_kontext(extra=()):
   """Server-SSL-Kontext (TLS 1.2 und neuer), das Zertifikat wird vorher sichergestellt. / server SSL context (TLS 1.2 and newer), the certificate is ensured first."""
   import ssl
   sicherstellen(extra)
   k = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
   k.minimum_version = ssl.TLSVersion.TLSv1_2
   k.load_cert_chain(_pfad("kette.pem"), _pfad("server.key"))
   return k
