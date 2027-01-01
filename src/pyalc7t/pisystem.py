# -*- coding: utf-8 -*-
# Mac-App 0.9.4 (Pi-Umzug): Zustand des Raspberry Pi – Stromversorgung (Unterspannung/Drosselung), SoC-Temperatur –
# und USB-Laufwerke sicher auswerfen. Ohne Qt (läuft im Dienst auf dem Pi und im Desktop-Programm auf dem Pi).
# Mac app 0.9.4 (Pi move): state of the Raspberry Pi – power supply (under-voltage/throttling), SoC temperature – and
# safely ejecting USB drives. No Qt (runs in the Pi service and in the desktop program on the Pi).
#
# DE: Auf anderen Systemen (Mac, Windows, Linux ohne Pi) liefert alles „kein Pi“ bzw. leere Listen; die Webseite zeigt
#     dann weder Kachel noch Knopf. Abgefragt wird höchstens alle 30 s (ABSTAND_S), auch wenn mehrere Seiten offen
#     sind. Ein Übergang (Unterspannung kommt/geht, Drosselung/Temperaturgrenze ändert sich) kommt einmal ins
#     Programmprotokoll; Unterspannung zusätzlich als Mitteilung der Art „system“ (wie andere Warnungen).
#     Auswerfen: nur Laufwerke aus der selbst ermittelten Liste (lsblk), nie das Systemlaufwerk (/, /boot,
#     /boot/firmware, Overlay-Unterbau, Auslagerung), nie das Laufwerk mit dem Datenordner. Befehle nur als Liste an
#     subprocess (keine Shell), keine Freitexteingaben: der Aufrufer nennt nur ein Gerät, das in der Liste stehen muß.
# EN: On other systems (Mac, Windows, Linux without Pi) everything returns "no Pi" or empty lists; the web page then
#     shows neither tile nor button. Read at most every 30 s (ABSTAND_S), even with several pages open. A transition
#     (under-voltage appears/disappears, throttling/temperature limit changes) is written to the program log once;
#     under-voltage additionally as a notification of kind "system" (like other warnings).
#     Ejecting: only drives from the self-determined list (lsblk), never the system drive (/, /boot, /boot/firmware,
#     overlay lower layer, swap), never the drive holding the data folder. Commands only as a list to subprocess (no
#     shell), no free-text input: the caller only names a device that must be in the list.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import glob
import json
import logging
import os
import subprocess
import sys
import threading
import time

from . import texte as T

_plog = logging.getLogger(__name__)

MODELL_DATEI = "/proc/device-tree/model"
SYSFS_DROSSEL = T.kennung("/sys/devices/platform/soc/soc:firmware/get_throttled")
HWMON_MUSTER = "/sys/class/hwmon/hwmon*"
THERMAL_DATEI = "/sys/class/thermal/thermal_zone0/temp"
ABSTAND_S = 30.0

# DE: Bits von get_throttled (Raspberry-Pi-Firmware); „seit Start“ = dieselben Bits 16 Stellen höher.
# EN: bits of get_throttled (Raspberry Pi firmware); "since boot" = the same bits 16 places higher.
BITS = ((0x1, "unterspannung"), (0x2, "frequenz_gedeckelt"), (0x4, "gedrosselt"), (0x8, "temperatur_grenze"))
SEIT_START = 16

# DE: Einhängepunkte, deren Laufwerk nie ausgeworfen werden darf (Systemlaufwerk samt Overlay-Unterbau der
#     SD-Schonung und Auslagerung). / EN: mount points whose drive may never be ejected (system drive incl. the overlay
#     lower layer of the SD protection and swap).
SYSTEM_PUNKTE = ("/", "/boot", "/boot/firmware", "/media/root-ro", "/media/root-rw", "/usr", "/var", "/home",
                 "[SWAP]")
PI_DATEN = "/var/lib/akkuwerkzeug"          # Dienstordner auf dem Pi (pi-gemeinsam.sh) / service folder on the Pi
LSBLK = ["lsblk", "-J", "-o", T.kennung("NAME,PATH,MOUNTPOINT,LABEL,SIZE,TRAN,RM,HOTPLUG,TYPE")]

_ERZWINGEN = [None]          # Tests: True/False statt Erkennung / tests: True/False instead of detection
_SPERRE = threading.Lock()
_STAND = {"zeit": 0.0, "daten": None}
_LETZT = {}                  # letzter gemeldeter Zustand (Übergänge) / last reported state (transitions)


# ----------------------------------------------------------------------------------- Zugriffe (ersetzbar) / access
def _ausfuehren_echt(befehl, frist=60):
   """Befehl (Liste, keine Shell) ausführen → (Rückgabecode, Ausgabe); 127 = Programm fehlt. Im Testlauf wird nichts
   ausgeführt. / run a command (list, no shell) → (exit code, output); 127 = program missing. Nothing runs in a test."""
   from . import plattform
   if not plattform.nach_aussen("pisystem", *befehl):
      return 1, ""
   try:
      r = subprocess.run(list(befehl), capture_output=True, text=True, timeout=frist, shell=False)
      return r.returncode, (r.stdout or "") + (r.stderr or "")
   except FileNotFoundError:
      return 127, ""
   except Exception as e:                    # noqa: BLE001 – Zeitüberschreitung u. a. / timeout etc.
      return 1, str(e)


def _lesen_echt(pfad):
   """Kleine Systemdatei lesen (None = fehlt/nicht lesbar). / read a small system file (None = missing/unreadable)."""
   try:
      with open(pfad, "rb") as f:
         return f.read(4096).decode("utf-8", "replace")
   except OSError:
      return None


ausfuehren = _ausfuehren_echt      # für Tests ersetzbar / replaceable for tests
lesen = _lesen_echt                # für Tests ersetzbar / replaceable for tests


def ist_pi():
   """True auf einem Raspberry Pi (Linux, Gerätebaum-Modell „Raspberry Pi …“). / True on a Raspberry Pi."""
   if _ERZWINGEN[0] is not None:
      return bool(_ERZWINGEN[0])
   if not sys.platform.startswith("linux"):
      return False
   m = lesen(MODELL_DATEI)
   return bool(m) and "Raspberry Pi" in m


def modell():
   """Modellname aus dem Gerätebaum (ohne Nullbyte). / model name from the device tree."""
   return (lesen(MODELL_DATEI) or "").replace("\x00", "").strip()


# ----------------------------------------------------------------------------------- Stromversorgung / power supply
def auswerten(wert, nur_jetzt=False):
   """get_throttled-Wert (Zahl) in Bits jetzt/seit Start zerlegen, mit Stufe ok/warnung/fehler.
   split a get_throttled value into bits now/since boot, with level ok/warnung/fehler."""
   wert = int(wert or 0)
   jetzt = {n: bool(wert & b) for b, n in BITS}
   seit = {n: (None if nur_jetzt else bool(wert & (b << SEIT_START))) for b, n in BITS}
   if jetzt["unterspannung"]:
      stufe = "fehler"
   elif any(jetzt.values()) or any(v for v in seit.values()):
      stufe = "warnung"
   else:
      stufe = "ok"
   return dict(wert=wert, hex="0x%x" % wert, jetzt=jetzt, seit_start=seit, stufe=stufe,
               unterspannung_jetzt=jetzt["unterspannung"], unterspannung_seit_start=bool(seit["unterspannung"]))


def _zahl_aus(text):
   """„throttled=0x50005“, „0x50005“ oder „50005“ (sysfs, hexadezimal) → Zahl; None bei Unsinn.
   "throttled=0x50005", "0x50005" or "50005" (sysfs, hex) → number; None on nonsense."""
   s = (text or "").strip().split("=")[-1].strip()
   if not s:
      return None
   try:
      return int(s, 16)
   except ValueError:
      return None


def drossel_lesen():
   """(Wert, Quelle, nur_jetzt) – vcgencmd, sonst sysfs der Firmware, sonst hwmon „rpi_volt“ (nur Unterspannung jetzt);
   (None, "", False) wenn nichts lesbar ist.
   (value, source, now_only) – vcgencmd, else the firmware's sysfs, else hwmon "rpi_volt" (under-voltage now only)."""
   rc, aus = ausfuehren(["vcgencmd", "get_throttled"], 10)
   if rc == 0 and "throttled=" in (aus or ""):
      w = _zahl_aus(aus.strip().splitlines()[0])
      if w is not None:
         return w, "vcgencmd", False
   w = _zahl_aus(lesen(SYSFS_DROSSEL))
   if w is not None:
      return w, "sysfs", False
   for d in sorted(glob.glob(HWMON_MUSTER)):
      if (lesen(os.path.join(d, "name")) or "").strip() != "rpi_volt":
         continue
      a = (lesen(os.path.join(d, "in0_lcrit_alarm")) or "").strip()
      if a in ("0", "1"):
         return (1 if a == "1" else 0), "hwmon", True
   return None, "", False


def temperatur_c():
   """SoC-Temperatur in °C (eine Nachkommastelle) oder None. / SoC temperature in °C or None."""
   s = (lesen(THERMAL_DATEI) or "").strip()
   try:
      return round(int(s) / 1000.0, 1)
   except ValueError:
      return None


def _uebergaenge(d):
   """Übergänge einmal melden (Protokoll; Unterspannung zusätzlich als Mitteilung). / report transitions once."""
   alt = dict(_LETZT)
   neu = {"jetzt": tuple(sorted(k for k, v in d["jetzt"].items() if v)),
          "seit_unterspannung": d["unterspannung_seit_start"]}
   _LETZT.clear()
   _LETZT.update(neu)
   if not alt:
      if neu["jetzt"] or neu["seit_unterspannung"]:
         _plog.warning(T.t("pi094.lb_zustand", "de") % (d["hex"], ", ".join(neu["jetzt"]) or "-"))
      if d["unterspannung_jetzt"]:
         _melden(d)
      return
   if alt.get("jetzt") != neu["jetzt"]:
      if neu["jetzt"]:
         _plog.warning(T.t("pi094.lb_zustand", "de") % (d["hex"], ", ".join(neu["jetzt"])))
      else:
         _plog.info(T.t("pi094.lb_wieder_ok", "de") % d["hex"])
      if d["unterspannung_jetzt"] and "unterspannung" not in (alt.get("jetzt") or ()):
         _melden(d)


def _melden(d):
   """Unterspannung als Mitteilung (Art „system“, geht immer auch an Verwalter). / under-voltage as a notification."""
   try:
      from . import meldungen
      meldungen.melden("system", T.t("pi094.unterspannung_hinweis", "de"),
                       text_en=T.t("pi094.unterspannung_hinweis", "en"))
   except Exception:
      _plog.warning("pisystem: Mitteilung Unterspannung", exc_info=True)


def zustand(jetzt=None):
   """Zustand für Webseite/Programm (höchstens alle ABSTAND_S neu gelesen, auch bei mehreren offenen Seiten).
   Nicht-Pi → {"pi": False}. / state for web page/program (re-read at most every ABSTAND_S, even with several open
   pages). Not a Pi → {"pi": False}."""
   if not ist_pi():
      return {"pi": False}
   jetzt = time.monotonic() if jetzt is None else jetzt
   with _SPERRE:
      if _STAND["daten"] is not None and jetzt - _STAND["zeit"] < ABSTAND_S:
         return dict(_STAND["daten"])
      w, quelle, nur_jetzt = drossel_lesen()
      d = {"pi": True, "modell": modell(), "temperatur_c": temperatur_c(), "quelle": quelle,
           "zeit": time.strftime("%Y-%m-%d %H:%M:%S")}
      if w is None:
         d.update(lesbar=False, stufe="unbekannt", unterspannung_jetzt=False, unterspannung_seit_start=False)
      else:
         d.update(auswerten(w, nur_jetzt), lesbar=True, nur_jetzt=nur_jetzt)
         try:
            _uebergaenge(d)
         except Exception:
            _plog.warning("pisystem: Übergang", exc_info=True)
      _STAND.update(zeit=jetzt, daten=d)
      return dict(d)


def tick():
   """Für Hauptschleifen (Dienst, Desktop-Zeitgeber): liest höchstens alle ABSTAND_S; auf Nicht-Pi nichts.
   for main loops: reads at most every ABSTAND_S; nothing on a non-Pi."""
   if ist_pi():
      return zustand()
   return None


def anzeige(d, sprache="de"):
   """Texte für Kachel/Statuszeile: (kurz, hinweis, stufe); hinweis leer, wenn alles in Ordnung ist.
   texts for tile/status line: (short, hint, level); hint empty when all is fine."""
   if not d or not d.get("pi"):
      return "", "", ""
   temp = d.get("temperatur_c")
   teile = []
   if temp is not None:
      teile.append(T.t("pi094.temperatur_kurz", sprache, wert=T.Zahl(temp, 1).text(sprache)))
   if not d.get("lesbar"):
      teile.append(T.t("pi094.nicht_lesbar", sprache))
      return " · ".join(teile), "", "unbekannt"
   jetzt = [T.t("pi094.bit_" + k, sprache) for k, v in d["jetzt"].items() if v]
   seit = [T.t("pi094.bit_" + k, sprache) for k, v in d["seit_start"].items() if v]
   teile.append(T.t("pi094.jetzt", sprache, liste=", ".join(jetzt)) if jetzt else T.t("pi094.versorgung_ok", sprache))
   hinweis = ""
   if d.get("unterspannung_jetzt"):
      hinweis = T.t("pi094.unterspannung_hinweis", sprache)
   elif d.get("unterspannung_seit_start"):
      hinweis = T.t("pi094.seit_start_hinweis", sprache)
   if seit:
      teile.append(T.t("pi094.seit_start", sprache, liste=", ".join(seit)))
   return " · ".join(teile), hinweis, d.get("stufe") or ""


# ----------------------------------------------------------------------------------- Laufwerke / drives
def _ja(x):
   """lsblk-Wahrheitswert (true/"1"/1). / lsblk truth value."""
   return x is True or x == 1 or str(x).strip().lower() in ("1", "true")


def geschuetzte_ordner():
   """Ordner, deren Laufwerk nicht ausgeworfen werden darf (Daten, Protokoll, Zertifikate, Ablage des Pi-Dienstes).
   folders whose drive may not be ejected (data, log, certificates, storage of the Pi service)."""
   from . import plattform
   o = []
   for f in (plattform.daten_ordner, plattform.log_ordner):
      try:
         o.append(f())
      except Exception:
         _plog.debug("geschuetzte_ordner", exc_info=True)
   for v in ("AKKUWERKZEUG_ZERTIFIKATE_ORDNER", "AKKUWERKZEUG_PROTOKOLL_ORDNER", "AKKUWERKZEUG_AKTUALISIERUNG_ORDNER",
             "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME"):
      if os.environ.get(v):
         o.append(os.environ[v])
   o.append(os.path.join(PI_DATEN, "ablage"))
   return [x for x in o if x]


def _liegt_auf(ordner, punkt):
   """Liegt der Ordner auf dem Dateisystem, das unter punkt eingehängt ist? / is the folder on the file system at punkt?"""
   try:
      r, p = os.path.realpath(ordner), os.path.realpath(punkt)
   except (OSError, ValueError):
      return False
   if r == p or r.startswith(p.rstrip("/") + "/"):
      return True
   try:
      return os.path.exists(ordner) and os.path.exists(punkt) and os.stat(ordner).st_dev == os.stat(punkt).st_dev
   except OSError:
      return False


def _punkte(knoten):
   """Alle Einhängepunkte eines Knotens samt Kindern. / all mount points of a node and its children."""
   aus = []
   if knoten.get("mountpoint"):
      aus.append(knoten["mountpoint"])
   for k in knoten.get("children") or []:
      aus.extend(_punkte(k))
   return aus


def _partitionen(knoten):
   """Eingehängte Teile (Partitionen oder das Laufwerk selbst) als Liste von dict(pfad, punkt, label).
   mounted parts (partitions or the drive itself)."""
   aus = []
   if knoten.get("mountpoint"):
      aus.append(dict(pfad=knoten.get("path") or "/dev/" + knoten.get("name", ""), punkt=knoten["mountpoint"],
                      label=knoten.get("label") or ""))
   for k in knoten.get("children") or []:
      aus.extend(_partitionen(k))
   return aus


def laufwerke_aus(lsblk_json, geschuetzt=None, sprache="de"):
   """lsblk-JSON → Liste der Wechsel-/USB-Laufwerke (Systemlaufwerk nie dabei); auswerfbar=False mit Hinweis, wenn
   der Datenordner darauf liegt. / lsblk JSON → list of removable/USB drives (never the system drive); auswerfbar=False
   with a hint when the data folder is on it."""
   try:
      d = json.loads(lsblk_json) if isinstance(lsblk_json, str) else (lsblk_json or {})
   except ValueError:
      return []
   geschuetzt = geschuetzte_ordner() if geschuetzt is None else geschuetzt
   aus = []
   for k in d.get("blockdevices") or []:
      if (k.get("type") or "disk") != "disk":
         continue
      name = k.get("name") or ""
      pfad = k.get("path") or ("/dev/" + name if name else "")
      usb = k.get("tran") == "usb"
      if not pfad.startswith("/dev/") or (name.startswith(("mmcblk", "zram", "loop", "ram", "nvme")) and not usb):
         continue          # SD-Karte, RAM-Laufwerke, eingebaute NVMe: nie / SD card, RAM disks, built-in NVMe: never
      if not (usb or _ja(k.get("rm")) or _ja(k.get("hotplug"))):
         continue
      punkte = _punkte(k)
      if any(p in SYSTEM_PUNKTE for p in punkte):
         continue          # Systemlaufwerk (z. B. Start von USB-SSD) / system drive (e.g. booting from USB SSD)
      teile = _partitionen(k)
      daten = any(_liegt_auf(o, t["punkt"]) for o in geschuetzt for t in teile)
      labels = [t["label"] for t in teile if t["label"]] or [c.get("label") for c in k.get("children") or []
                                                             if c.get("label")]
      e = dict(geraet=pfad, name=name, bezeichnung=", ".join(labels) or name, groesse=k.get("size") or "",
               anbindung=k.get("tran") or "", eingehaengt=teile, auswerfbar=not daten,
               grund="datenordner" if daten else "")
      e["hinweis"] = T.t("pi094.datenordner_hier", sprache) if daten else ""
      aus.append(e)
   return aus


def laufwerke(sprache="de"):
   """Liste der USB-/Wechsellaufwerke dieses Pi; Nicht-Pi oder ohne lsblk → []. / list of USB drives; else []."""
   if not ist_pi():
      return []
   rc, aus = ausfuehren(LSBLK, 20)
   if rc != 0:
      _plog.warning("pisystem: lsblk rc=%s %s", rc, (aus or "")[:200])
      return []
   return laufwerke_aus(aus, sprache=sprache)


def _grund(aus, sprache):
   """Fehlerausgabe von udisksctl/umount in einen verständlichen Grund. / error output → understandable reason."""
   a = (aus or "").lower()
   if "busy" in a or "beschäftigt" in a or "wird benutzt" in a:
      return T.t("pi094.grund_benutzt", sprache)
   if "not authorized" in a or "notauthorized" in a or "permission" in a or "nicht autorisiert" in a:
      return T.t("pi094.grund_recht", sprache)
   kurz = " ".join((aus or "").split())[:200]
   return kurz or T.t("pi094.grund_unbekannt", sprache)


def auswerfen(geraet, sprache="de"):
   """Laufwerk sicher auswerfen: sync, jede eingehängte Partition aushängen (udisksctl, sonst umount), dann das
   Laufwerk abschalten (udisksctl power-off). Nur Geräte aus laufwerke() mit auswerfbar=True.
   → dict(ok, meldung[, abgeschaltet]).
   safely eject: sync, unmount every mounted partition (udisksctl, else umount), then power off the drive. Only devices
   from laufwerke() with auswerfbar=True."""
   if not ist_pi():
      return dict(ok=False, meldung=T.t("pi094.kein_pi", sprache))
   geraet = str(geraet or "")
   liste = {d["geraet"]: d for d in laufwerke(sprache)}
   d = liste.get(geraet)
   if d is None:
      return dict(ok=False, meldung=T.t("pi094.unbekanntes_laufwerk", sprache))
   name = d["bezeichnung"]
   if not d["auswerfbar"]:
      return dict(ok=False, meldung=d["hinweis"] or T.t("pi094.unbekanntes_laufwerk", sprache))
   ausfuehren(["sync"], 120)
   for t in d["eingehaengt"]:
      rc, aus = ausfuehren(["udisksctl", "unmount", "--no-user-interaction", "-b", t["pfad"]], 120)
      if rc == 127:                         # udisks2 fehlt → umount (nur wenn erlaubt) / missing → umount
         rc, aus = ausfuehren(["umount", t["punkt"]], 120)
      if rc != 0:
         _plog.warning("pisystem: aushängen %s: %s", t["pfad"], (aus or "")[:300])
         return dict(ok=False, meldung=T.t("pi094.fehler", sprache, name=name, grund=_grund(aus, sprache)))
   rc, aus = ausfuehren(["udisksctl", "power-off", "--no-user-interaction", "-b", d["geraet"]], 120)
   if rc != 0:
      _plog.info("pisystem: abschalten %s: %s", d["geraet"], (aus or "")[:300])
      return dict(ok=True, abgeschaltet=False,
                  meldung=T.t("pi094.ok_ohne_abschalten", sprache, name=name, grund=_grund(aus, sprache)))
   _plog.info("pisystem: %s ausgeworfen", d["geraet"])
   return dict(ok=True, abgeschaltet=True, meldung=T.t("pi094.ok", sprache, name=name))


def zuruecksetzen():
   """Für Tests: Zwischenspeicher und Übergänge vergessen. / for tests: forget cache and transitions."""
   with _SPERRE:
      _STAND.update(zeit=0.0, daten=None)
      _LETZT.clear()
