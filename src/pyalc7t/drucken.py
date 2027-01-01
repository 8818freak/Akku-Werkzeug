# -*- coding: utf-8 -*-
# Mac-App 0.6.0: Etiketten ohne Bildschirm drucken (CUPS: lpstat/lp) – für Dienst, Webseite und Raspberry Pi
# Mac app 0.6.0: print labels without a screen (CUPS: lpstat/lp) – for the service, web page and Raspberry Pi
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Gedruckt wird nur auf ausdrücklichen Auftrag (Knopf „Etikett drucken“ bzw. POST /api/v1/etikett mit Recht „drucken“).
# Druckernamen kommen nur aus lpstat; Befehle laufen ohne Shell. Für Tests: ausfuehren ersetzen (nie echt drucken).
# printing only on explicit request; printer names only from lpstat; no shell. Tests replace ausfuehren.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import os
import queue
import re
import subprocess
import tempfile
import threading

from . import etiketten_bauform as EB
from . import plattform

# Mac-App 0.8.9: Texte des Windows-Drucks an einer Stelle (für eine spätere Übersetzung)
# 0.8.9: texts of the Windows printing in one place (for a later translation)
TXT_DOKUMENT = "Akku-Etiketten"
TXT_PROGRAMM = "Mathias Akku-Werkzeug"
TXT_WIN_UNBEKANNT = T.KText("c_drucken.win_unbekannt")
TXT_WIN_KEINER = "keinen"
TXT_WIN_UNGUELTIG = T.KText("c_drucken.win_ungueltig")
TXT_WIN_FEHLER = T.KText("vm093k.da_090")
TXT_WIN_ZEIT = T.KText("c_drucken.win_zeit")
TXT_WIN_KEIN_GUI = T.KText("c_drucken.win_kein_gui")
TXT_WIN_GESENDET = T.KText("vm093k.da_091")
TXT_WIN_PDF = T.KText("c_drucken.win_pdf")
TXT_WIN_ROH_FEHLER = T.KText("c_drucken.win_roh_fehler")
# Toleranz beim Zuordnen der Etikettengröße zu einem Papierformat des Treibers (mm)
# tolerance when matching the label size to a driver paper size (mm)
WIN_TOLERANZ_MM = 1.0
WIN_FRIST_DRUCK = 120.0
WIN_FRIST_LISTE = 30.0
# Mac-App 0.9.4: CUPS-Status nach dem Druck – so viele Sekunden nach lp prüfen, ob der Auftrag noch hängt bzw. der
# Drucker gestoppt ist (None = aus) / 0.9.4: CUPS state after printing – check this many seconds after lp (None = off)
CUPS_FRIST_S = 90.0


def _ist_windows():
   """Mac-App 0.8.9: Weiche für den Windows-Druck (in Tests ersetzbar). / switch for Windows printing (patchable)."""
   return plattform.ist_windows()

# Für Tests ersetzbar: (befehl_liste) → (rc, ausgabe) / replaceable for tests
def _ausfuehren_echt(befehl):
   try:
      r = subprocess.run(befehl, capture_output=True, text=True, timeout=20)
      return r.returncode, (r.stdout or "") + (r.stderr or "")
   except FileNotFoundError:
      return 127, T.KText("c_drucken.cups_fehlt") % befehl[0]
   except Exception as e:
      return 1, str(e)


ausfuehren = _ausfuehren_echt


def drucker_liste():
   """[dict(name, standard, dymo, profil)] aus lpstat (Windows: QPrinterInfo). / printers from lpstat (Windows: Qt)."""
   if _ist_windows():
      return _win_drucker_liste()
   rc, aus = ausfuehren(["lpstat", "-e"])
   if rc != 0:
      return []
   namen = [z.strip() for z in aus.splitlines() if z.strip() and " " not in z.strip()]
   rc, std = ausfuehren(["lpstat", "-d"])
   standard = std.split(":", 1)[1].strip() if rc == 0 and ":" in std else ""
   erg = []
   for n in namen:
      dymo = "dymo" in n.lower() or "labelwriter" in n.lower()
      erg.append(dict(name=n, standard=(n == standard), dymo=dymo, profil=profil_raten(n)))
   return erg


def etikettendrucker_vorwahl(liste=None):
   """Mac-App 0.9.2: Vorwahl für den Etikettendruck von Webseite und App – dieselbe Quelle wie der Desktop:
   (1) der im Programm zuletzt für Etiketten benutzte Drucker (etikett_lp_drucker), (2) ein Drucker passend zur
   gespeicherten Etiketten-Vorgabe (etikett_bauform → drucker), (3) ein als Etikettendrucker erkannter Drucker
   (Dymo, Zebra, Brother QL, P-touch), (4) der System-Standarddrucker. Liefert den Namen oder "".
   0.9.2: preselection for label printing from web page and app – same source as the desktop: last label printer
   used in the program, a printer matching the saved label preset, a detected label printer, the system default."""
   liste = drucker_liste() if liste is None else liste
   namen = [d.get("name") for d in liste]
   try:
      from .alcconfig import ALCCONFIG
      w = ALCCONFIG.get("pyalc7t", "etikett_lp_drucker", "") or ""
      if w in namen:
         return w
      import json as _json
      profil = (_json.loads(ALCCONFIG.get("pyalc7t", "etikett_bauform", "") or "{}") or {}).get("drucker") or ""
   except Exception:
      profil = ""
   if profil and profil != "a4":
      w = next((d["name"] for d in liste if d.get("profil") == profil), "")
      if w:
         return w
   return next((d["name"] for d in liste if d.get("profil") or d.get("dymo")), "") or \
      next((d["name"] for d in liste if d.get("standard")), "")


def drucker_liste_api():
   """Druckerliste für die Schnittstelle: je Drucker zusätzlich "etikettendrucker" (= Vorwahl für Etiketten).
   printer list for the interface: each printer additionally with "etikettendrucker" (= label preselection)."""
   liste = drucker_liste()
   v = etikettendrucker_vorwahl(liste)
   return [dict(d, etikettendrucker=(d.get("name") == v)) for d in liste], v


def profil_raten(name):
   """Mac-App 0.6.0: Drucker-Vorgabe aus dem Warteschlangennamen raten ("" = unbekannt → PPD-Größen bzw. A4).
   guess the printer preset from the queue name."""
   n = name.lower().replace("_", " ").replace("-", " ")
   if "labelwriter 5" in n or "lw5" in n or "labelwriter550" in n.replace(" ", ""):
      return "dymo5xx"
   if "labelwriter 4" in n or "labelwriter4" in n.replace(" ", ""):
      return "dymo4xx"
   if "dymo" in n or "labelwriter" in n:
      return "dymo320"
   if "zebra" in n or "zpl" in n or n.startswith(("zd", "gk420", "gx420", "zt")):
      return "zebra300" if "300" in n else "zebra203"
   if " ql" in " " + n or n.startswith("ql"):
      return "brother_ql"
   if "ptouch" in n.replace(" ", "") or " pt " in " " + n:
      return "ptouch"
   return ""


def ppd_seiten(drucker):
   """PageSize-Namen des Druckers (lpoptions -l), z. B. ["w72h72", …]. / page sizes from the PPD."""
   if _ist_windows():
      return _win_seiten(drucker)
   rc, aus = ausfuehren(["lpoptions", "-p", drucker, "-l"])
   if rc != 0:
      return []
   for z in aus.splitlines():
      if z.split("/", 1)[0].strip() == "PageSize" and ":" in z:
         return [w.lstrip("*") for w in z.split(":", 1)[1].split()]
   return []


def ppd_vorgabe(drucker):
   """Mac-App 0.9.2: voreingestellte Seite der Warteschlange (lpoptions -l, mit * markiert), z. B. "w72h72", sonst "".
   0.9.2: the queue's default page (lpoptions -l, marked with *), e.g. "w72h72", else ""."""
   if _ist_windows():
      return ""
   rc, aus = ausfuehren(["lpoptions", "-p", drucker, "-l"])
   if rc != 0:
      return ""
   for z in aus.splitlines():
      if z.split("/", 1)[0].strip() == "PageSize" and ":" in z:
         return next((w[1:] for w in z.split(":", 1)[1].split() if w.startswith("*")), "")
   return ""


def medium_geladen(drucker_info):
   """Mac-App 0.9.2: eingelegtes Etikett laut Drucker-Voreinstellung (PageSize der Warteschlange, z. B. w72h72 →
   dymo11353) oder None. Vorher wählte der Kopflos-Weg (Handy, Webseite) die Dymo-Vorgabe je Bauform (AA → 11355)
   und schickte 51-mm-Seiten an einen Drucker mit 11353-Rolle: Text lief über den Rand, die Seite wurde nie voll.
   0.9.2: loaded label according to the printer default (queue PageSize, e.g. w72h72 → dymo11353) or None. Before,
   the headless path picked the Dymo preset per cell size (AA → 11355) and sent 51 mm pages to a printer with an
   11353 roll: text ran over the edge, the page never filled."""
   if not drucker_info or not drucker_info.get("name"):
      return None
   ppd = ppd_vorgabe(drucker_info["name"])
   if not ppd:
      return None
   return next((k for k, m in EB.MEDIEN.items() if m.get("seite") and m.get("ppd") == ppd
                and not k.startswith("ppd:")), None)


def eingelegt_medium(drucker_info):
   """Mac-App 0.9.4: eingelegte (erste) Rolle eines Druckers: gemerkt/eingestellt (etiketten_einstellung), sonst die
   CUPS-Vorgabe (medium_geladen), sonst None. / 0.9.4: loaded (first) roll of a printer: remembered/set, else the
   CUPS default, else None."""
   if not drucker_info or not drucker_info.get("name"):
      return None
   from . import etiketten_einstellung as ES
   r = ES.eingelegt(drucker_info["name"], drucker_info)
   return r[0] if r else None


def vorlage_fuer(nummer, drucker_info, vorlage=None):
   """Etiketten-Einstellungen für einen Akku: vorgegebene Vorlage, sonst Dymo-Vorgabe je Bauform, sonst Std.
   label settings for one battery: given template, else Dymo preset by cell size, else default."""
   from . import etiketten_wahl as EW
   # Mac-App 0.9.2: Inhalt wie im Programm eingestellt (Felder, Code …) / content as set in the program
   cfg = dict(EB.STANDARD, **EW.gespeicherte_vorgaben())
   bf = EB.bauform_vorschlag(nummer) or cfg["bauform"]
   cfg["bauform"] = bf
   profil = (drucker_info or {}).get("profil") or ("dymo320" if (drucker_info or {}).get("dymo") else "")
   if isinstance(vorlage, dict) and vorlage.get("drucker") in EB.DRUCKER:
      profil = vorlage["drucker"]
   if profil:
      cfg["drucker"] = profil
      v = EB.drucker_vorgabe(profil, bf)
      if v:
         cfg["medium"], cfg["art"] = v
   elif drucker_info and drucker_info.get("name"):
      # beliebiger Drucker: erste Etikettengröße aus dem PPD, sonst A4-Bogen / any printer: PPD size, else A4 sheet
      seiten = ppd_seiten(drucker_info["name"])
      key = next((k for k in (EB.medium_aus_ppd(s) for s in seiten) if k), None)
      if key and not any(s.lower() in ("a4", "letter") for s in seiten[:1]):
         cfg["medium"], cfg["art"] = key, ("fahne" if bf in ("AAAA", "AAA") else "wickel")
      elif any(s.lower() == "a4" for s in seiten):
         cfg["drucker"] = "a4"
         cfg["medium"], cfg["art"] = EB.drucker_vorgabe("a4", bf) or ("bogen:3666", "wickel")
   # Mac-App 0.7.0: nur vorhandene Etiketten („immer diese“ hat Vorrang), solange keine Vorlage ausdrücklich
   # ein Etikett nennt / 0.7.0: only labels on hand ("always" wins) unless a template names a label explicitly
   if not (isinstance(vorlage, dict) and vorlage.get("medium")) and not (isinstance(vorlage, str) and vorlage):
      # Mac-App 0.9.2: das im Drucker eingelegte Etikett (Voreinstellung der Warteschlange) vor der Vorgabe je
      # Bauform, sofern es zu den vorhandenen gehört / 0.9.2: the label loaded in the printer before the preset per
      # cell size, if it is among the labels on hand
      # Mac-App 0.9.4: zuerst die gemerkte bzw. eingestellte Rolle des Druckers, dann die CUPS-Vorgabe
      # 0.9.4: first the printer's remembered or set roll, then the CUPS default
      geladen = eingelegt_medium(drucker_info)
      if geladen and EW.erlaubt(geladen):
         cfg["medium"] = geladen
      cfg["medium"], cfg["art"] = EW.passend(bf, cfg["medium"], cfg["art"])
   if isinstance(vorlage, str) and vorlage:
      if vorlage.startswith("ppd:"):
         vorlage = EB.medium_aus_ppd(vorlage[4:]) or vorlage
      if vorlage not in EB.MEDIEN:
         raise ValueError(T.KText("vm093k.da_087") % vorlage)
      cfg["medium"] = vorlage
   # Mac-App 0.9.4: Inhalt aus der Tabelle je Bauform (Felder je Etikettengröße, Code, „Nummer immer“) – wie im
   # Desktop-Dialog; eine Vorlage als Objekt geht vor / content from the table per cell size, as in the desktop
   # dialog; a template object wins
   from . import etiketten_einstellung as ES
   if cfg["medium"] in EB.MEDIEN and cfg["bauform"] in EB.BAUFORMEN:
      cfg = ES.cfg_fuer(cfg["bauform"], cfg["medium"], basis=cfg)
   if isinstance(vorlage, dict):
      for k, w in vorlage.items():
         if k in EB.STANDARD or k in ("bogen",):
            cfg[k] = w
   if cfg["medium"] not in EB.MEDIEN:
      raise ValueError(T.KText("vm093k.da_087") % cfg["medium"])
   if cfg["bauform"] not in EB.BAUFORMEN:
      raise ValueError(T.KText("vm093k.da_088") % cfg["bauform"])
   return cfg


def lp_befehl(drucker, cfg, ppd, pfad, kopien=1, fach=""):
   """Mac-App 0.6.1: lp-Aufruf für ein fertiges Etiketten-PDF in exakter Seitengröße. Seite über den PPD-Namen
   (PageSize=w72h72 …), wenn der Drucker ihn kennt – nie als „Custom“, das lehnen die Dymo-PPDs ab –, sonst
   media=Custom.<b>x<h>mm; immer fit-to-page=false (keine Skalierung).
   0.6.1: lp command for a finished label PDF in exact page size: PPD page name if the printer knows it (never
   "Custom", which the Dymo PPDs reject), else media=Custom.<w>x<h>mm; always fit-to-page=false."""
   befehl = ["lp", "-d", drucker, "-t", "Akku-Etiketten"]
   if int(kopien or 1) > 1:
      befehl += ["-n", str(max(1, min(50, int(kopien))))]
   seiten = ppd_seiten(drucker) if ppd else []
   if ppd and (not seiten or ppd in seiten):
      befehl += ["-o", "PageSize=%s" % ppd]
   else:
      m = EB.MEDIEN[cfg["medium"]]
      b, h = m.get("seite") or (m.get("b"), m.get("h"))
      if b and h:
         befehl += ["-o", T.kennung("media=Custom.%sx%smm") % (("%.1f" % b).rstrip("0").rstrip("."),
                                                    ("%.1f" % h).rstrip("0").rstrip("."))]
   if fach:
      # Mac-App 0.9.4: Drucker mit zwei Rollen (Twin) – Fach laut Einstellung, z. B. InputSlot=Left (ungetestet)
      # 0.9.4: printers with two rolls (twin) – input slot from the setting, e.g. InputSlot=Left (untested)
      befehl += ["-o", T.kennung("InputSlot=%s") % fach]
   befehl += ["-o", T.kennung("fit-to-page=false"), pfad]
   return befehl


def pdf_drucken(pfad, drucker, cfg, kopien=1, akkus=(), quelle="desktop"):
   """Mac-App 0.6.1: fertiges Etiketten-PDF (exakte Größe, z. B. aus dem Etikettendialog) per lp an eine
   CUPS-Warteschlange senden – ohne Qt-Druckdialog. Liefert dict(ok, meldung, auftrag).
   send a finished label PDF to a CUPS queue with lp – without the Qt print dialog."""
   if _ist_windows():
      # Mac-App 0.8.9: ohne QtPdf kein PDF-Druck unter Windows / no PDF printing on Windows without QtPdf
      return dict(ok=False, meldung=TXT_WIN_PDF)
   if drucker not in [d["name"] for d in drucker_liste()]:
      return dict(ok=False, meldung=T.KText("vm093k.da_089") % drucker)
   med = EB.MEDIEN.get(cfg.get("medium"), {})
   ppd = med.get("ppd") if med.get("seite") else None
   rc, aus = ausfuehren(lp_befehl(drucker, cfg, ppd, pfad, kopien))
   if rc != 0:
      return dict(ok=False, meldung=T.KText("vm093k.da_090") % aus.strip()[:300])
   _lp_gesendet(drucker, aus, akkus, dict(quelle=quelle))      # Mac-App 0.9.4: CUPS-Status / CUPS state
   return dict(ok=True, meldung=T.KText("vm093k.da_091") % drucker, auftrag=aus.strip())


# --------------------------------------------------------------------------- Mac-App 0.9.4: Hinweise / notes
def _lp_gesendet(drucker, aus, akkus=(), kontext=None):
   """Nach einem erfolgreichen lp: nach CUPS_FRIST_S im Hintergrund den CUPS-Status prüfen (cups_pruefen). Unter
   Windows und ohne Auftragsnummer nichts. Die Befehlsfunktion wird jetzt festgehalten (Tests: Attrappe).
   after a successful lp: check the CUPS state in the background after CUPS_FRIST_S; nothing on Windows."""
   if CUPS_FRIST_S is None or _ist_windows():
      return None
   # Deutsches lp schreibt „Anfrage-ID ist Drucker–298“ mit Halbgeviertstrich, lpstat -o dagegen mit „-“:
   # beide Striche annehmen und auf „-“ vereinheitlichen. / German lp prints an en dash, lpstat -o a hyphen.
   m = re.search(r"(\S+?)[-\u2013](\d+)\s*\(", aus or "")
   if not m:
      return None
   auftrag = m.group(1) + "-" + m.group(2)
   k = kontext or {}
   t = threading.Timer(float(CUPS_FRIST_S), cups_pruefen,
                       (drucker, auftrag, list(akkus or []), k.get("quelle") or "", k.get("wer") or "", ausfuehren))
   t.daemon = True
   t.start()
   return t


def cups_pruefen(drucker, auftrag, akkus=(), quelle="", wer="", fn=None):
   """CUPS-Status eines gesendeten Auftrags: noch in der Warteschlange (lpstat -o) oder Drucker gestoppt
   (lpstat -p) → Hinweis „Drucker meldet …“ bzw. „Auftrag hängt – möglicher Papierstau“. Liefert den Hinweis oder
   None. / CUPS state of a sent job: still queued or printer stopped → note; returns the note or None."""
   from . import etiketten_hinweise as EH
   fn = fn or ausfuehren
   try:
      rc, aus = fn(["lpstat", "-o", drucker])
      haengt = rc == 0 and auftrag in (aus or "").split()
      rc2, p = fn(["lpstat", "-p", drucker])
   except Exception:                       # noqa: BLE001 – nur Beobachtung / observation only
      _plog.debug("cups_pruefen", exc_info=True)
      return None
   zeilen = [z.strip() for z in (p or "").splitlines()]
   gestoppt = rc2 == 0 and bool(zeilen) and bool(re.search(
      T.kennung(r"\b(disabled|stopped|paused|deaktiviert|angehalten|gestoppt)\b"), zeilen[0], re.I))
   if not (haengt or gestoppt):
      return None
   grund = next((z for z in zeilen[1:] if z), "")
   frist = int(CUPS_FRIST_S or 0)
   if gestoppt:
      k = T.KText("e094h.cups_gestoppt", drucker=drucker, grund=grund or T.KText("e094.unbekannt"))
   else:
      k = T.KText("e094h.cups_haengt", drucker=drucker, auftrag=auftrag, sekunden=frist)
   return EH.anlegen("fehler", k, akkus, drucker, "", "cups", wer, zusammenfassen=True)


def _anordnung_hinweise(drucker, paare, daten, kontext):
   """Hinweise der Anordnung („Reicht nicht ganz herum“ …) je Bauform und Etikett in die Hinweisliste, nur beim
   Druck ohne Desktop (dort zeigt sie die Vorschau). / layout notes per cell size and label into the note list, only
   for prints not started on the desktop (the preview shows them there)."""
   if not kontext or kontext.get("quelle") == "desktop":
      return
   from . import etiketten_hinweise as EH
   gesehen = {}
   for n, cfg in paare:
      gesehen.setdefault((cfg.get("bauform"), cfg.get("medium")), (n, cfg, []))[2].append(n)
   for (_bf, medium), (n, cfg, nrn) in gesehen.items():
      try:
         lay = EB.anordnen(n, cfg, (daten or {}).get(n) if daten is not None else None)
      except Exception:                    # noqa: BLE001
         continue
      for x in lay.get("hinweise") or []:
         h = EH.anlegen("info", T.KText("e094h.anordnung", bauform=cfg.get("bauform") or "", text=x), nrn, drucker,
                        medium or "", kontext.get("quelle") or "", kontext.get("wer") or "", zusammenfassen=True,
                        melden=False)
         kontext.setdefault("ids", []).append(h["id"])


def etikett_drucken(nummern, drucker, vorlage=None, kopien=1, start=0, daten=None, ungerade=None, sofort=False,
                    wechsel=None, rueckfrage=False, quelle="schnittstelle", wer="", hinweis_id=None):
   """Mac-App 0.9.4 (Schritt 7): wie _etikett_drucken, dazu die zentrale Hinweisliste (etiketten_hinweise): eine
   Rückfrage (code "rolle_wechseln") wird mit dem wartenden Druck gemerkt und von jeder Oberfläche beantwortbar
   (Antwort zusätzlich "hinweis_id"); Druckfehler und „Drucker nicht erreichbar“ werden Fehler-Hinweise; ein erneutes
   Senden mit "wechsel" (oder hinweis_id) schließt die passende Rückfrage. Neue Hinweise: "hinweis_ids".
   0.9.4 (step 7): like _etikett_drucken plus the central note list: a question is stored with the waiting print and
   can be answered from any interface ("hinweis_id"); print errors become error notes; resending with "wechsel"
   closes the matching question. New notes: "hinweis_ids"."""
   from . import etiketten_hinweise as EH
   from . import etiketten_verteilen as EV
   kontext = dict(ids=[], quelle=quelle or "schnittstelle", wer=wer or "")
   erg = _etikett_drucken(nummern, drucker, vorlage, kopien, start, daten, ungerade, sofort, wechsel, rueckfrage,
                          kontext)
   art = erg.pop("_art", None)
   nrn = [str(n).strip() for n in (nummern or []) if str(n).strip()]
   try:
      if erg.get("code") == "rolle_wechseln":
         h = EH.rueckfrage_anlegen(erg.get("rueckfragen") or [], dict(
            nummern=nrn, drucker=str(drucker or ""), vorlage=vorlage, kopien=kopien, start=start, ungerade=ungerade,
            sofort=sofort), kontext["quelle"], kontext["wer"])
         erg["hinweis_id"] = h["id"]
         return erg
      ent = EV.entscheidungen_lesen(wechsel)
      if ent or hinweis_id:
         EH.durch_neuversand_erledigt(nrn, ent, hinweis_id, kontext["wer"], kontext["quelle"])
      if not erg.get("ok") and art:
         k = T.KText("e094h.nicht_erreichbar" if art == "nicht_erreichbar" else "e094h.druck_fehler",
                     drucker=str(drucker or ""), akkus=", ".join(nrn), meldung=erg.get("meldung") or "")
         h = EH.anlegen("fehler", k, nrn, erg.get("_drucker") or str(drucker or ""), "", kontext["quelle"],
                        kontext["wer"])
         kontext["ids"].append(h["id"])
   except Exception:                       # noqa: BLE001 – die Liste darf den Druck nie verhindern / never block
      _plog.warning("Etiketten-Hinweise", exc_info=True)
   erg.pop("_drucker", None)
   if kontext["ids"]:
      erg["hinweis_ids"] = list(dict.fromkeys(kontext["ids"]))
   return erg


def _etikett_drucken(nummern, drucker, vorlage=None, kopien=1, start=0, daten=None, ungerade=None, sofort=False,
                     wechsel=None, rueckfrage=False, kontext=None):
   """Etiketten als PDF (ohne Qt) erzeugen und mit lp drucken. Liefert dict(ok, meldung, seiten, auftrag,
   gesammelt). Mac-App 0.7.0: „start“ (angebrochener Bogen) gilt nur für A4-Bögen; auf Rollen mit zwei Etiketten je
   Seite (11353) regelt „ungerade“ (doppelt | sammeln | leer, sonst die Einstellung) die freie Hälfte.
   Mac-App 0.9.4: Etikettenart je Bauform (etiketten_einstellung), drucker "" oder "auto" = automatisch je
   Etikettenart auf den Drucker mit dieser Rolle (Aufträge je Drucker aufgeteilt). Paßt die eingelegte Rolle nicht:
   mit rueckfrage=True Antwort code "rolle_wechseln" + "rueckfragen" (nichts gedruckt), Entscheidungen in "wechsel"
   ({"Drucker|Rolle": "gewechselt"|"ignorieren"|"abbrechen"} oder Liste); ohne rueckfrage (Druck ohne Bediener) wird
   passend auf die eingelegte Rolle gedruckt und ein Hinweis gemerkt („hinweise“).
   create labels as PDF (no Qt) and print with lp. 0.7.0: "start" only for A4 sheets; "ungerade" handles the free
   half on rolls with two labels per page. 0.9.2: one page per roll for all cell sizes (entries (number, cfg)),
   "sofort" prints the collected ones right away, answer with "stand" = [dict(medium, wartend, plaetze)].
   0.9.4: label type per cell size, drucker "" or "auto" = automatic per label type; roll change questions with
   rueckfrage=True (code "rolle_wechseln"), decisions in "wechsel"; unattended: fit to the loaded roll plus a note."""
   from . import etiketten_einstellung as ES
   from . import etiketten_verteilen as EV
   from . import etiketten_wahl as EW
   nummern = [str(n).strip() for n in (nummern or []) if str(n).strip()]
   if not nummern:
      return dict(ok=False, meldung=T.KText("vm093k.da_092"))
   liste = drucker_liste()
   infos = {d["name"]: d for d in liste}
   automatisch = str(drucker or "").strip() in ("", EV.AUTOMATISCH) and bool(liste)
   if automatisch:
      drucker = etikettendrucker_vorwahl(liste) or liste[0]["name"]
   info = infos.get(drucker)
   if info is None and _ist_windows():
      return dict(ok=False, _art="nicht_erreichbar", meldung=TXT_WIN_UNBEKANNT % (
         drucker, ", ".join(d["name"] for d in liste) or TXT_WIN_KEINER))
   if info is None:
      return dict(ok=False, _art="nicht_erreichbar", meldung=T.KText("c_drucken.lpstat_kennt") % (
         drucker, ", ".join(d["name"] for d in liste) or "keinen"))
   kopien = max(1, min(50, int(kopien or 1)))
   if vorlage:
      # ausdrücklich genanntes Etikett: wie bisher alles auf diesen Drucker / explicit label: as before
      paare = [(n, vorlage_fuer(n, info, vorlage)) for n in nummern]
      erg = _auf_drucker(drucker, paare, kopien, start, daten, ungerade, kontext)
      return _abschluss([erg], drucker, sofort, [], [])
   d = ES.laden()
   eintraege = []
   for n in nummern:
      bf = EB.bauform_vorschlag(n) or EB.STANDARD["bauform"]
      eintraege.append((n, ES.soll(bf, d)[0]))
   auftraege = EV.plan(eintraege, [x["name"] for x in liste], drucker, automatisch, d,
                       info_von=lambda p: infos.get(p, {"name": p}))
   ent = EV.entscheidungen_lesen(wechsel)
   if rueckfrage:
      offen = [q for q in (EV.frage(a, d, infos.get(a["drucker"])) for a in auftraege)
               if q and (q["drucker"], q["soll"]) not in ent]
      if offen:
         # nichts drucken, erst fragen (Webseite: dieselbe Frage wie am Mac) / ask first, print nothing
         return dict(ok=False, code="rolle_wechseln", rueckfragen=offen, seiten=0,
                     meldung=T.t("e094.rueckfrage_meldung"))
   ergebnisse, abgebrochen, hinweise = [], [], []
   for a in auftraege:
      d = ES.laden()                      # nach „gewechselt“ frisch / fresh after "changed"
      ai = infos.get(a["drucker"], {"name": a["drucker"]})
      q = EV.frage(a, d, ai)
      medium = a["soll"]
      if q:
         e = ent.get((q["drucker"], q["soll"]))
         if e is None:
            # ohne Bediener: eingelegte Rolle nehmen, Hinweis merken / unattended: use the loaded roll, add a note
            e = "ignorieren"
            h = ES.hinweis("e094.hinweis_ignoriert", lambda sp, q=q: dict(
               soll=EV.medium_name(q["soll"], sp), ist=EV.medium_name(q["ist"], sp), drucker=q["drucker"],
               akkus=", ".join(q["akkus"])), q["akkus"], q["drucker"], q["soll"],
               (kontext or {}).get("quelle") or "automatisch", (kontext or {}).get("wer") or "")
            hinweise.append(h["de" if T.sprache() == "de" else "en"])
            if kontext is not None:
               kontext.setdefault("ids", []).append(h["id"])
         medium = EV.anwenden(a, e, q["ist"], d)
         if medium is None:
            abgebrochen += a["nummern"]
            continue
         d = ES.laden()
      paare = []
      for n in a["nummern"]:
         base = vorlage_fuer(n, ai, None)
         paare.append((n, ES.cfg_fuer(base["bauform"], medium or base["medium"], d, basis=base)))
      ergebnisse.append(_auf_drucker(a["drucker"], paare, kopien, start, daten, ungerade, kontext))
      if not ergebnisse[-1].get("ok"):
         break
   return _abschluss(ergebnisse, drucker, sofort, abgebrochen, hinweise)


def _abschluss(ergebnisse, drucker, sofort, abgebrochen, hinweise):
   """Mac-App 0.9.4: Teilergebnisse je Drucker zur bisherigen Antwort zusammenfassen (Felder wie bis 0.9.3, dazu
   "drucker_auftraege", "abgebrochen", "hinweise"). / merges the per-printer results into the usual answer."""
   from . import etiketten_wahl as EW
   seiten = sum(e.get("seiten", 0) for e in ergebnisse)
   fehler = next((e for e in ergebnisse if not e.get("ok")), None)
   if fehler is not None:
      return dict(ok=False, meldung=fehler["meldung"], seiten=seiten, _art=fehler.get("_art"),
                  _drucker=fehler.get("drucker"))
   gedruckt = sum(e["gedruckt"] for e in ergebnisse)
   gesammelt = [x for e in ergebnisse for x in e["gesammelt"]]
   stand = [x for e in ergebnisse for x in e["stand"]]
   auftraege = [x for e in ergebnisse for x in e["auftraege"]]
   ziele = [e["drucker"] for e in ergebnisse if e["gedruckt"]]
   if sofort and EW.anzahl():
      # Mac-App 0.9.2: Drucken sofort erzwingen – Gesammelte mitdrucken (Rest aufgefüllt) / force printing now
      erg = warteschlange_drucken(drucker, hinweis=False)
      if not erg.get("ok"):
         return dict(erg, seiten=seiten + erg.get("seiten", 0), _art="druckfehler")
      seiten += erg.get("seiten", 0); gedruckt += len(gesammelt); gesammelt = []; stand = []
   ziel = ", ".join(dict.fromkeys(ziele)) or drucker
   text = T.KText("c_drucken.gesendet") % (gedruckt, ziel) if gedruckt else T.KText("c_drucken.nichts")
   offen = [x for x in stand if x["wartend"]]
   if offen:
      # „1 von 2 gesammelt – jetzt drucken oder weiter sammeln“ / "1 of 2 collected – print now or keep collecting"
      text = (text + "; " if gedruckt else "") + "; ".join(
         T.KText("c_drucken.gesammelt") % (x["wartend"], x["plaetze"]) for x in offen)
   if abgebrochen:
      text = T.KText.verbinden([text, T.KText("e094.abgebrochen", akkus=", ".join(abgebrochen))], "; ")
   for h in hinweise:
      text = T.KText.verbinden([text, h], "; ")
   return dict(ok=True, meldung=text, seiten=seiten, auftrag="; ".join(a for a in auftraege if a),
               gesammelt=len(gesammelt), warteschlange=EW.anzahl(), stand=stand,
               drucker_auftraege=[dict(drucker=e["drucker"], gedruckt=e["gedruckt"], medien=e["medien"])
                                  for e in ergebnisse],
               abgebrochen=abgebrochen, hinweise=hinweise)


def _auf_drucker(drucker, paare, kopien, start, daten, ungerade, kontext=None):
   """Etiketten [(nummer, cfg)] auf EINEN Drucker drucken (bisheriger Kern von etikett_drucken). Liefert dict(ok,
   meldung, seiten, gedruckt, gesammelt, stand, auftraege, drucker, medien).
   prints labels [(number, cfg)] on ONE printer (the former core of etikett_drucken)."""
   from . import etiketten_einstellung as ES
   from . import etiketten_pdf
   from . import etiketten_wahl as EW
   # je Vorlage ein Auftrag (Akkus verschiedener Bauform → verschiedene Etikettengrößen)
   # one job per template (different cell sizes → different label sizes)
   # Mac-App 0.9.2: Rollen mit mehreren Etiketten je Seite (11353) nach der Seite gruppieren, nicht nach der ganzen
   # Einstellung – Akkus verschiedener Bauform teilen sich eine Seite (Einträge (nummer, cfg)).
   # 0.9.2: group two-up rolls by page, not by the whole setting – different cell sizes share a page.
   gruppen = {}
   for n, cfg in paare:
      if EW.plaetze(cfg) > 1:
         key = "seite:" + str(cfg.get("medium"))
      else:
         key = repr(sorted((k, repr(v)) for k, v in cfg.items()))
      g = gruppen.setdefault(key, (cfg, []))
      g[1].append(n if key[:6] != "seite:" else EW._eintrag(n, cfg, g[0]))
   seiten = 0; auftraege = []; gesammelt = []; gedruckt = 0; stand = []

   def fehler(meldung):
      return dict(ok=False, meldung=meldung, seiten=seiten, drucker=drucker, _art="druckfehler")
   try:
      _anordnung_hinweise(drucker, paare, daten, kontext)       # Mac-App 0.9.4 / 0.9.4
   except Exception:                       # noqa: BLE001
      _plog.debug("Anordnungshinweise", exc_info=True)
   akkus = list(dict.fromkeys(str(n) for n, _c in paare))
   for cfg, nrn in gruppen.values():
      kop = kopien
      st = int(start or 0) if EW.ist_bogen(cfg) else 0
      if EW.plaetze(cfg) > 1:
         t = EW.aufteilen(nrn, cfg, ungerade, kopien)
         nrn, kop = t["drucken"], 1
         gesammelt += t["gesammelt"]
         if t["regel"] == "sammeln":
            stand.append(dict(medium=cfg.get("medium"), wartend=t["wartend"], plaetze=t["plaetze"]))
         if not nrn:
            continue
      gedruckt += len(nrn) * kop
      if EB.DRUCKER.get(cfg.get("drucker") or "", {}).get("sprache") == "zpl":
         # Mac-App 0.6.0: Zebra roh (ZPL) / Zebra raw
         from . import etiketten_zpl
         if _ist_windows():
            # Mac-App 0.8.9: Windows – roh über die Druckwarteschlange (winspool, Datentyp RAW)
            # 0.8.9: Windows – raw through the print spooler (winspool, data type RAW)
            ok, aus = win_roh_senden(drucker, etiketten_zpl.zpl(nrn, cfg, daten, kopien=kop).encode("utf-8"))
            if not ok:
               return fehler(TXT_WIN_ROH_FEHLER % (drucker, aus))
            seiten += len(nrn) * kop; auftraege.append(aus)
            continue
         fd, pfad = tempfile.mkstemp(prefix="akku-etikett-", suffix=".zpl")
         try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
               f.write(etiketten_zpl.zpl(nrn, cfg, daten, kopien=kop))
            rc, aus = ausfuehren(["lp", "-d", drucker, "-t", "Akku-Etiketten", "-o", "raw", pfad])
            if rc != 0:
               return fehler(T.KText("vm093k.da_090") % aus.strip()[:300])
            seiten += len(nrn) * kop; auftraege.append(aus.strip())
            _lp_gesendet(drucker, aus, akkus, kontext)
         finally:
            try:
               os.unlink(pfad)
            except OSError:
               pass
         continue
      if _ist_windows():
         # Mac-App 0.8.9: Windows – direkt mit QPrinter zeichnen / Windows – draw directly with QPrinter
         erg = win_etiketten_drucken(nrn, drucker, cfg, st, kop, False, daten)
         if not erg["ok"]:
            return fehler(erg["meldung"])
         seiten += erg["seiten"]
         continue
      roh, n, ppd = etiketten_pdf.pdf_bytes(nrn, cfg, st, kop, False, daten)
      seiten += n
      fd, pfad = tempfile.mkstemp(prefix="akku-etikett-", suffix=".pdf")
      try:
         with os.fdopen(fd, "wb") as f:
            f.write(roh)
         rc, aus = ausfuehren(lp_befehl(drucker, cfg, ppd, pfad, fach=ES.fach(drucker, cfg.get("medium"))))
         if rc != 0:
            return fehler(T.KText("vm093k.da_090") % aus.strip()[:300])
         auftraege.append(aus.strip())
         _lp_gesendet(drucker, aus, akkus, kontext)
      finally:
         try:
            os.unlink(pfad)
         except OSError:
            pass
   return dict(ok=True, seiten=seiten, gedruckt=gedruckt, gesammelt=gesammelt, stand=stand, auftraege=auftraege,
               drucker=drucker, medien=sorted({str(c.get("medium")) for c, _n in gruppen.values()}))


def warteschlange_drucken(drucker, quelle="schnittstelle", wer="", hinweis=True, bediener=False):
   """Mac-App 0.9.4 (Schritt 7): wie _warteschlange_drucken; ein Fehler wird zusätzlich ein Hinweis der zentralen
   Liste (bediener=True: am Desktop schon gezeigt → gleich erledigt). hinweis=False: ohne (innerer Aufruf).
   0.9.4 (step 7): like _warteschlange_drucken; an error also becomes a note (bediener=True: already shown on the
   desktop → done at once). hinweis=False: none (inner call)."""
   erg = _warteschlange_drucken(drucker, dict(quelle=quelle, wer=wer))
   if not erg.get("ok") and hinweis:
      try:
         from . import etiketten_hinweise as EH
         h = EH.anlegen("fehler", T.KText("e094h.warteschlange_fehler", drucker=str(drucker or ""),
                                          meldung=erg.get("meldung") or ""), (), str(drucker or ""), "", quelle, wer,
                        erledigt=EH.QUITTUNG if bediener else None)
         erg["hinweis_ids"] = [h["id"]]
      except Exception:                    # noqa: BLE001
         _plog.warning("Etiketten-Hinweise", exc_info=True)
   return erg


def _warteschlange_drucken(drucker, kontext=None):
   """Mac-App 0.7.0: gesammelte Etiketten jetzt drucken (ungerader Rest mit einem zweiten Etikett aufgefüllt).
   Bei einem Fehler kommen sie zurück in die Warteschlange. Liefert dict(ok, meldung, seiten).
   print the collected labels now; on error they go back into the queue."""
   from . import etiketten_einstellung as ES
   from . import etiketten_pdf
   from . import etiketten_wahl as EW
   liste = drucker_liste()
   namen = [d["name"] for d in liste]
   # Mac-App 0.9.4: "auto" bzw. "" = je Rolle der Drucker, in dem sie liegt / per roll the printer holding it
   automatisch = str(drucker or "").strip() in ("", "auto") and bool(namen)
   if automatisch:
      drucker = etikettendrucker_vorwahl(liste) or namen[0]
   if drucker not in namen:
      return dict(ok=False, meldung=T.KText("vm093k.da_089") % drucker)
   gruppen = EW.entnehmen()
   if not gruppen:
      return dict(ok=True, meldung=T.KText("vm093k.da_093"), seiten=0)
   seiten = 0; offen = list(gruppen)
   for g in gruppen:
      cfg, druck, _orig = g
      ziel = drucker
      if automatisch:
         ziel = next((p for p in namen if cfg.get("medium") in ES.eingelegt(p)), drucker)
      if _ist_windows():
         # Mac-App 0.8.9: Windows – direkt mit QPrinter / Windows – directly with QPrinter
         erg = win_etiketten_drucken(druck, ziel, cfg, 0, 1, False, None)
         if not erg["ok"]:
            EW.zurueckstellen(offen)
            return dict(ok=False, meldung=erg["meldung"], seiten=seiten)
         seiten += erg["seiten"]; offen.remove(g)
         continue
      roh, n, ppd = etiketten_pdf.pdf_bytes(druck, cfg, 0, 1, False, None)
      fd, pfad = tempfile.mkstemp(prefix="akku-etikett-", suffix=".pdf")
      try:
         with os.fdopen(fd, "wb") as f:
            f.write(roh)
         rc, aus = ausfuehren(lp_befehl(ziel, cfg, ppd, pfad, fach=ES.fach(ziel, cfg.get("medium"))))
      finally:
         try:
            os.unlink(pfad)
         except OSError:
            pass
      if rc != 0:
         EW.zurueckstellen(offen)
         return dict(ok=False, meldung=T.KText("vm093k.da_090") % aus.strip()[:300], seiten=seiten)
      _lp_gesendet(ziel, aus, [str(x) for x in druck if isinstance(x, str)], kontext)
      seiten += n; offen.remove(g)
   return dict(ok=True, meldung=T.KText("vm093k.da_094") % seiten, seiten=seiten)


# --------------------------------------------------------------------------- Windows (0.8.9)
# Mac-App 0.8.9: Etikettendruck unter Windows ohne Zusatzpakete – Druckerliste aus QtPrintSupport.QPrinterInfo,
# Druck mit QPrinter (Seite = Etikett, randlos, volle Auflösung), gezeichnet von etiketten_bauform.pdf() aus
# denselben Daten wie das PDF; ZPL roh über winspool (ctypes, Standardbibliothek).
# Qt-Druck läuft immer in EINEM Faden: im Programm im GUI-Faden (Aufträge aus dem HTTP-Faden werden dorthin
# gereicht), im Konsolen-Dienst (ohne Qt) in einem eigenen Druckfaden mit eigener QGuiApplication.
# 0.8.9: label printing on Windows without extra packages – printer list from QPrinterInfo, printing with QPrinter
# (page = label, no margins, full resolution), drawn by etiketten_bauform.pdf() from the same data as the PDF; ZPL
# raw through winspool (ctypes, standard library). Qt printing always runs in ONE thread: in the program the GUI
# thread (jobs from the HTTP thread are handed over), in the console service (no Qt) an own print thread with its
# own QGuiApplication.

_SPERRE = threading.RLock()         # ein Qt-Druck zur Zeit / one Qt print at a time
_BOTE = None                        # Übergabe in den GUI-Faden / hand-over into the GUI thread
_DRUCKFADEN = None                  # eigener Faden im Konsolen-Dienst / own thread in the console service


def _qprinterinfo_echt():
   from PySide6.QtPrintSupport import QPrinterInfo
   return QPrinterInfo


# Für Tests ersetzbar: liefert die Klasse QPrinterInfo (oder eine Attrappe) / replaceable for tests
qprinterinfo = _qprinterinfo_echt


def _ausgabe_echt(drucker, name):
   """Ausgabe des QPrinters auf den Windows-Drucker stellen. Tests ersetzen das durch PDF-Ausgabe (nie echt drucken).
   point the QPrinter at the Windows printer. Tests replace this with PDF output (never real printing)."""
   drucker.setPrinterName(name)


ausgabe_einrichten = _ausgabe_echt


def _uebergeben(einreichen, arbeit, frist):
   """arbeit() über einreichen(job) in einem anderen Faden ausführen und höchstens frist Sekunden warten.
   run arbeit() in another thread via einreichen(job), waiting at most frist seconds."""
   erg = {}
   fertig = threading.Event()

   def job():
      """Läuft im fremden Faden; tut nichts mehr, wenn der Aufrufer schon aufgegeben hat.
      runs in the other thread; does nothing if the caller has already given up."""
      if erg.get("verfallen"):
         return
      try:
         erg["wert"] = arbeit()
      except BaseException as e:      # wird im aufrufenden Faden erneut ausgelöst / re-raised in the caller
         erg["fehler"] = e
      finally:
         fertig.set()

   einreichen(job)
   if not fertig.wait(frist):
      erg["verfallen"] = True
      raise TimeoutError(TXT_WIN_ZEIT)
   if "fehler" in erg:
      raise erg["fehler"]
   return erg.get("wert")


def _bote(app):
   """QObject im GUI-Faden, das übergebene Aufträge dort ausführt. / QObject in the GUI thread running handed-over jobs."""
   global _BOTE
   if _BOTE is None:
      from PySide6 import QtCore

      class _Bote(QtCore.QObject):
         """Reicht Aufträge per Signal (QueuedConnection) in den Qt-Hauptfaden. / hands jobs to the Qt main thread via a queued signal."""
         auftrag = QtCore.Signal(object)

         def __init__(self):
            super().__init__()
            self.auftrag.connect(self._ausfuehren, QtCore.Qt.QueuedConnection)

         @QtCore.Slot(object)
         def _ausfuehren(self, job):
            job()

      b = _Bote()
      if b.thread() is not app.thread():
         b.moveToThread(app.thread())
      _BOTE = b
   return _BOTE


class _Druckfaden(object):
   """Konsolen-Dienst ohne Qt: eigener Faden mit eigener QGuiApplication, arbeitet Aufträge nacheinander ab.
   console service without Qt: own thread with its own QGuiApplication, works through jobs one by one."""

   def __init__(self):
      """Startet den Druckfaden und wartet kurz, bis er bereit ist. / starts the print thread and waits briefly until it is ready."""
      self.schlange = queue.Queue()
      self.bereit = threading.Event()
      self.fehler = None
      self.faden = threading.Thread(target=self._lauf, name=T.kennung("Etikettendruck"), daemon=True)
      self.faden.start()
      self.bereit.wait(WIN_FRIST_LISTE)

   def _lauf(self):
      """Fadenschleife: legt die QGuiApplication an und arbeitet die Schlange ab. / thread loop: creates the QGuiApplication and works through the queue."""
      try:
         from PySide6 import QtGui
         self.app = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([TXT_PROGRAMM])
      except Exception as e:
         self.fehler = e
      self.bereit.set()
      while True:
         job = self.schlange.get()
         job()

   def einreichen(self, job):
      self.schlange.put(job)


def _im_qt_faden(arbeit, frist=WIN_FRIST_DRUCK):
   """arbeit() dort ausführen, wo Qt-Druck sicher ist (siehe Abschnittskopf). / run where Qt printing is safe."""
   global _DRUCKFADEN
   from PySide6 import QtCore, QtGui
   if _DRUCKFADEN is not None:
      if threading.current_thread() is _DRUCKFADEN.faden:
         return arbeit()
      return _uebergeben(_DRUCKFADEN.einreichen, arbeit, frist)
   app = QtCore.QCoreApplication.instance()
   if app is None:
      with _SPERRE:
         if _DRUCKFADEN is None:
            _DRUCKFADEN = _Druckfaden()
      if _DRUCKFADEN.fehler is not None:
         raise RuntimeError("%s: %s" % (TXT_WIN_KEIN_GUI, _DRUCKFADEN.fehler))
      return _uebergeben(_DRUCKFADEN.einreichen, arbeit, frist)
   if not isinstance(app, QtGui.QGuiApplication):
      raise RuntimeError(TXT_WIN_KEIN_GUI)
   if QtCore.QThread.currentThread() is app.thread():
      with _SPERRE:
         return arbeit()
   with _SPERRE:
      b = _bote(app)

   def gesperrt():
      with _SPERRE:
         return arbeit()

   return _uebergeben(b.auftrag.emit, gesperrt, frist)


def _win_drucker_liste():
   """Mac-App 0.8.9: Windows-Drucker aus QPrinterInfo; Profil aus dem Namen, sonst aus Hersteller/Modell.
   0.8.9: Windows printers from QPrinterInfo; preset from the name, else from make and model."""
   def arbeit():
      """Läuft im Druckfaden: liest die Drucker samt Profil. / runs in the print thread: reads the printers with their preset."""
      P = qprinterinfo()
      standard = P.defaultPrinterName() or ""
      erg = []
      for n in P.availablePrinterNames():
         try:
            modell = P.printerInfo(n).makeAndModel() or ""
         except Exception:
            _plog.debug("_win_drucker_liste.arbeit: Druckerdaten optional je Drucker", exc_info=True)
            modell = ""
         profil = profil_raten(n) or profil_raten(modell)
         gross = (n + " " + modell).lower()
         erg.append(dict(name=n, standard=(n == standard), dymo=("dymo" in gross or "labelwriter" in gross),
                         profil=profil, modell=modell))
      return erg
   try:
      return _im_qt_faden(arbeit, WIN_FRIST_LISTE)
   except Exception:
      _plog.warning("_win_drucker_liste: Druckerliste leer ohne Ursache", exc_info=True)
      return []


def _mm(x):
   return ("%.1f" % x).rstrip("0").rstrip(".")


def _win_seiten(drucker):
   """Mac-App 0.8.9: Papierformate des Windows-Treibers im Stil der PPD-Namen („A4“, „Letter“, „54x101mm“), damit
   vorlage_fuer() und medium_aus_ppd() sie verstehen. / driver paper sizes in PPD-name style."""
   def arbeit():
      """Läuft im Druckfaden: liest die Papierformate des Treibers. / runs in the print thread: reads the driver paper sizes."""
      from PySide6 import QtGui
      info = qprinterinfo().printerInfo(drucker)
      if info is None or info.isNull():
         return []
      aus = []
      for g in info.supportedPageSizes():
         if g.id() == QtGui.QPageSize.A4:
            aus.append("A4")
         elif g.id() == QtGui.QPageSize.Letter:
            aus.append(T.kennung("Letter"))
         else:
            s = g.size(QtGui.QPageSize.Millimeter)
            aus.append("%sx%smm" % (_mm(s.width()), _mm(s.height())))
      return aus
   try:
      return _im_qt_faden(arbeit, WIN_FRIST_LISTE)
   except Exception:
      _plog.warning("_win_seiten: Seitenformate leer ohne Ursache", exc_info=True)
      return []


_KLASSE = None


def _drucker_klasse():
   """QPrinter-Unterklasse, die die Etikettengröße auf ein passendes Papierformat des Treibers abbildet (auch quer);
   ohne Treffer bleibt die eigene Größe. Nötig, weil Etikettendrucker-Treiber freie Größen oft nicht annehmen.
   QPrinter subclass mapping the label size to a matching driver paper size (also rotated); without a match the own
   size stays. Needed because label printer drivers often reject custom sizes."""
   global _KLASSE
   if _KLASSE is None:
      from PySide6 import QtGui, QtPrintSupport

      class EtikettenDrucker(QtPrintSupport.QPrinter):
         """QPrinter, der freie Etikettengrößen auf Treiberformate abbildet. / QPrinter that maps custom label sizes to driver sizes."""
         def __init__(self, groessen):
            """Merkt die Papierformate des Treibers. / keeps the paper sizes of the driver."""
            super().__init__(QtPrintSupport.QPrinter.HighResolution)
            self.groessen = list(groessen or [])
            self.quer = False
            self.treffer = None

         def setPageSize(self, groesse):
            """Wählt das nächstliegende Treiberformat innerhalb WIN_TOLERANZ_MM (auch gedreht → quer).
            picks the closest driver size within WIN_TOLERANZ_MM (also rotated → landscape)."""
            ziel = groesse.size(QtGui.QPageSize.Millimeter)
            zb, zh = ziel.width(), ziel.height()
            beste = None
            for g in self.groessen:
               s = g.size(QtGui.QPageSize.Millimeter)
               for quer, (b, h) in ((False, (s.width(), s.height())), (True, (s.height(), s.width()))):
                  d = max(abs(b - zb), abs(h - zh))
                  if d <= WIN_TOLERANZ_MM and (beste is None or d < beste[0]):
                     beste = (d, g, quer)
            if beste is None:
               self.quer, self.treffer = False, None
               return super().setPageSize(groesse)
            self.quer, self.treffer = beste[2], beste[1]
            ok = super().setPageSize(beste[1])
            if self.quer:
               super().setPageOrientation(QtGui.QPageLayout.Landscape)
            return ok

         def setPageOrientation(self, ausrichtung):
            return super().setPageOrientation(QtGui.QPageLayout.Landscape if self.quer else ausrichtung)

      _KLASSE = EtikettenDrucker
   return _KLASSE


def win_etiketten_drucken(nummern, drucker, cfg, start=0, kopien=1, rahmen=False, daten=None):
   """Mac-App 0.8.9: Etiketten unter Windows direkt drucken (QPrinter, Seite = Etikett, randlos). Liefert
   dict(ok, meldung, seiten). / print labels directly on Windows; returns dict(ok, meldung, seiten)."""
   # 0.9.2: Einträge (nummer, cfg) unverändert lassen / keep (number, cfg) entries as they are
   nummern = [n if isinstance(n, (tuple, list)) else str(n) for n in (nummern or [])]

   def arbeit():
      """Läuft im Druckfaden: prüft den Drucker und druckt die Etiketten. / runs in the print thread: checks the printer and prints the labels."""
      from PySide6 import QtCore
      P = qprinterinfo()
      namen = list(P.availablePrinterNames())
      if drucker not in namen:
         return dict(ok=False, meldung=TXT_WIN_UNBEKANNT % (drucker, ", ".join(namen) or TXT_WIN_KEINER), seiten=0)
      info = P.printerInfo(drucker)
      if info is None or info.isNull():
         return dict(ok=False, meldung=TXT_WIN_UNGUELTIG % drucker, seiten=0)
      pr = _drucker_klasse()(info.supportedPageSizes())
      pr.setDocName(TXT_DOKUMENT)
      pr.setCreator(TXT_PROGRAMM)
      pr.setFullPage(True)
      pr.setCopyCount(1)                 # Kopien zeichnet etiketten_bauform.pdf / copies are drawn by pdf()
      ausgabe_einrichten(pr, drucker)
      _ziel, n = EB.pdf(nummern, pr, cfg, start, kopien, rahmen, daten)
      if pr.printerState() == pr.PrinterState.Error:
         return dict(ok=False, meldung=TXT_WIN_FEHLER % drucker, seiten=0)
      return dict(ok=True, meldung=TXT_WIN_GESENDET % drucker, seiten=n)

   try:
      return _im_qt_faden(arbeit)
   except Exception as e:
      return dict(ok=False, meldung=TXT_WIN_FEHLER % e, seiten=0)


def _roh_senden_echt(drucker, daten, titel=TXT_DOKUMENT):
   """ZPL/EPL unverändert an einen Windows-Drucker (winspool, Datentyp RAW; nur Standardbibliothek). Liefert
   (ok, text). / send ZPL/EPL unchanged to a Windows printer (winspool, RAW); returns (ok, text)."""
   import ctypes
   from ctypes import wintypes

   class DOC_INFO_1(ctypes.Structure):
      _fields_ = [("pDocName", wintypes.LPWSTR), ("pOutputFile", wintypes.LPWSTR), ("pDatatype", wintypes.LPWSTR)]

   ws = ctypes.WinDLL("winspool.drv", use_last_error=True)
   ws.OpenPrinterW.argtypes = [wintypes.LPWSTR, ctypes.POINTER(wintypes.HANDLE), ctypes.c_void_p]
   ws.StartDocPrinterW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(DOC_INFO_1)]
   ws.StartDocPrinterW.restype = wintypes.DWORD
   ws.WritePrinter.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
   for f in ("StartPagePrinter", "EndPagePrinter", "EndDocPrinter", "ClosePrinter"):
      getattr(ws, f).argtypes = [wintypes.HANDLE]
   h = wintypes.HANDLE()
   if not ws.OpenPrinterW(drucker, ctypes.byref(h), None):
      return False, ctypes.FormatError(ctypes.get_last_error())
   try:
      di = DOC_INFO_1(titel, None, "RAW")
      auftrag = ws.StartDocPrinterW(h, 1, ctypes.byref(di))
      if not auftrag:
         return False, ctypes.FormatError(ctypes.get_last_error())
      try:
         ws.StartPagePrinter(h)
         puffer = ctypes.create_string_buffer(daten, len(daten))
         geschrieben = wintypes.DWORD(0)
         ok = ws.WritePrinter(h, puffer, len(daten), ctypes.byref(geschrieben))
         ws.EndPagePrinter(h)
         if not ok or geschrieben.value != len(daten):
            return False, ctypes.FormatError(ctypes.get_last_error())
      finally:
         ws.EndDocPrinter(h)
      return True, TXT_WIN_GESENDET % drucker + " (#%d)" % auftrag
   finally:
      ws.ClosePrinter(h)


# Für Tests ersetzbar: (drucker, bytes) → (ok, text) / replaceable for tests
roh_senden = _roh_senden_echt


def win_roh_senden(drucker, daten):
   try:
      return roh_senden(drucker, daten)
   except Exception as e:
      return False, str(e)
