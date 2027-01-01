# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Handeingabe – Vorgänge von Hand eintragen (Geräte ohne nutzbare Schnittstelle) und Innenwiderstand
# von Hand (Vierleiter). Ohne Qt (läuft auch im Dienst auf dem Raspberry Pi); Dialoge in handeingabe_dialog.py,
# Schnittstelle in httpdienst.py (/api/v1/hand/…).
# Mac app 0.9.4: manual entry – enter runs by hand (devices without a usable interface) and internal resistance by
# hand (four-wire). No Qt (also runs in the Pi service); dialogs in handeingabe_dialog.py, interface in httpdienst.py.
#
# Datenmodell / data model (akkudb._TABELLEN/_SPALTEN, Umbau mit Sicherung wie jede Schemaänderung):
#   vorgaenge      zusätzliche Spalten herkunft (geraet | hand | foto), treiber, geraeteprogramm, endwert, aus_voll,
#                  u_ende, strom, bemerkung, eingetragen. Altdaten bleiben „geraet“, aus_voll NULL (zählt wie bisher).
#                  Ein Handvorgang steht wie jeder andere Vorgang in der Tabelle: programm = gespeicherter deutscher
#                  App-Name („Entladen/Laden“ …), geladen/entladen in Ah, messdatei leer, geraet = 0 (kein verbundenes
#                  Gerät). Als Kapazität (Alterung, Paarung, Gesundheit) zählt ein Handvorgang NUR mit aus_voll = 1
#                  („aus vollem Akku entladen“); die angezeigte Entlademenge bleibt trotzdem gespeichert (z. B. für die
#                  Selbstentladungsprüfung).
#                  additional columns; old rows stay "geraet". A manual run counts as capacity ONLY with aus_voll = 1;
#                  the discharged amount is still stored.
#   ri_messungen   Innenwiderstand von Hand (Vierleiter): mΩ mit einer Nachkommastelle, Impulsstrom, Ladezustand,
#                  Temperatur, Bemerkung; Herkunft „hand_vierleiter“. Eigene Tabelle – nie mit den Schätzwerten aus
#                  Stromsprüngen (gesundheit.innenwiderstaende) gemischt.
#                  internal resistance by hand: own table – never mixed with the estimates from current steps.
#   hand_offen     am Gerät gestartete, noch nicht beendete Handvorgänge (Ladelotse „am Gerät einstellen“), mit
#                  erwartetem Ende und optionaler Erinnerung. / runs started on the device, not yet finished.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import datetime
import logging as _logging
import re
_plog = _logging.getLogger(__name__)   # Programmprotokoll (protokoll.py) / program log

from . import texte as T

# ------------------------------------------------------------------------------------------- Konstanten / constants
HERKUNFT_GERAET = T.kennung("geraet")
HERKUNFT_HAND = T.kennung("hand")
HERKUNFT_FOTO = T.kennung("foto")            # vorbereitet für den Fotobeleg (0.9.6) / prepared for the photo record
RI_HAND = T.kennung("hand_vierleiter")
LADEZUSTAENDE = (T.kennung("voll"), T.kennung("halb"), T.kennung("leer"), T.kennung("unbekannt"))
ZEITFORMAT = "%Y-%m-%d %H:%M"
# Programme, die vor dem Entladen selbst voll laden: „aus vollem Akku“ ist dort von selbst erfüllt
# programs that charge fully before discharging by themselves: "from full" holds automatically
VOLL_VORHER = ("test", "zyklisch", "formieren")
# Programme ohne Entladen: aus_voll ist dort bedeutungslos / programs without discharge: aus_voll is meaningless
OHNE_ENTLADEN = ("laden", "lagern")
# Grenzen der Plausibilitätsprüfung / limits of the plausibility check
RI_MAX_MOHM = 100000.0
KAP_MAX_MAH = 500000.0
KAP_FAKTOR_WARNUNG = 1.3       # Kapazität über 130 % der Nennkapazität → Rückfrage / above 130 % → question


class Eingabefehler(ValueError):
   """Ungültige Eingabe; Text als Baustein (KText, in jeder Sprache darstellbar). / invalid input (KText)."""


def _f(schluessel, **werte):
   return T.KText("c_hand094." + schluessel, **werte)


def _zeit(text, feld):
   """„JJJJ-MM-TT HH:MM“ (auch mit Sekunden, „T“ oder nur Datum) → datetime; leer → None. / parse a time."""
   if text is None or str(text).strip() == "":
      return None
   if isinstance(text, datetime.datetime):
      return text.replace(second=0, microsecond=0)
   s = str(text).strip().replace("T", " ")
   for fmt in ("%Y-%m-%d %H:%M:%S", ZEITFORMAT, "%Y-%m-%d"):
      try:
         return datetime.datetime.strptime(s[:19], fmt)
      except ValueError:
         pass
   raise Eingabefehler(_f("f_zeit", feld=feld, wert=s))


def _zahl(x, feld, null_ok=True):
   """Zahl (auch mit Dezimalkomma) oder None. / number (also with decimal comma) or None."""
   if x is None or (isinstance(x, str) and x.strip() == ""):
      return None
   try:
      v = float(str(x).replace(",", ".")) if isinstance(x, str) else float(x)
   except (TypeError, ValueError):
      raise Eingabefehler(_f("f_zahl", feld=feld, wert=x))
   if v != v or v < 0 or (v == 0 and not null_ok):
      raise Eingabefehler(_f("f_zahl", feld=feld, wert=x))
   return v


# ------------------------------------------------------------------------------------------- Geräte / devices
def _b(geraet):
   from . import merkmale as M
   return M._beschreibung(geraet)


def geraete():
   """Alle Geräte für die Handeingabe: Treiber (ohne Vorlagen) und Gerätebeschreibungen ohne Protokoll.
   all devices for manual entry: drivers (without templates) and descriptions without a protocol."""
   from . import treiberdatei
   return treiberdatei.alle_geraete()


def geraet_hinweis(b, sprache=None):
   """Hinweis der Gerätebeschreibung in der Sprache (Mac-App 0.9.4: hinweis_en bei Beschreibungen ohne Protokoll,
   sonst Katalog-Übersetzung). / the description's note in the language (hinweis_en, else catalogue)."""
   if b is None or not b.hinweis:
      return ""
   if (sprache or T.sprache()) == "en":
      en = str(b.daten.get("hinweis_en") or "")
      if en:
         return en
   return T.uebersetzen(b.hinweis, sprache)


def geraete_sortiert():
   """Mac-App 0.9.4 (Mac-Bedientest): Geräte der Handeingabe alphabetisch nach Anzeigename (Groß-/Kleinschreibung
   egal) – für Dialoge und Schnittstelle gleich. / 0.9.4: manual-entry devices sorted alphabetically by display name
   (case-insensitive) – the same for dialogs and the interface."""
   return sorted(geraete(), key=lambda b: geraet_name(b).casefold())


def _marke(hersteller):
   """Mac-App 0.9.4: Markenname = erstes Wort des Herstellerfelds ohne Zusätze, z. B. „Voltcraft (Conrad; …)“ →
   „Voltcraft“. / 0.9.4: brand = first word of the maker field without additions, e.g. "Voltcraft (Conrad; …)"."""
   return re.split(r"[\s(,;/]", hersteller.strip(), maxsplit=1)[0]


def geraet_name(b):
   """„Hersteller Name“ einer Beschreibung (Eigenname, nicht übersetzt). Beginnt der Name schon mit der Marke
   („Voltcraft ALC 8500 Expert“ beim Hersteller „Voltcraft (Conrad; Entwicklung ELV/eQ-3)“), steht nur der Name.
   "maker name" of a description; if the name already starts with the brand, the name alone."""
   if b is None:
      return ""
   h = (getattr(b, "hersteller", "") or "").strip()
   n = (getattr(b, "name", "") or "").strip()
   m = _marke(h)
   if h and not (n.casefold().startswith(h.casefold()) or (m and re.match(re.escape(m) + r"\b", n, re.I))):
      n = ("%s %s" % (h, n)).strip()
   # Mac-App 0.9.4 (nach der Testfassung): Ausführung ohne Anbindung (treiberdatei._ausfuehrung_ohne_anbindung), z. B.
   # „ELV ALC 7000 Expert (422-51, ohne Schnittstelle)“ / version without a connection, e.g. ALC 7000 Expert 422-51
   a = (getattr(b, "daten", None) or {}).get("ausfuehrung")
   if isinstance(a, dict) and (getattr(b, "daten", None) or {}).get("ausfuehrung_von"):
      n = T.t("c_fmt094.ausfuehrung_name", name=n, bestellnr=str(a.get("bestellnr") or a.get("name") or ""))
   return n


def programme(geraet, sprache=None):
   """Programme eines Geräts für die Handeingabe: Liste dict(schluessel, anzeige, geraet, endwert, beschreibung,
   aus_voll_vorgabe). Ohne Gerät: alle neutralen Programme. / programs of a device for manual entry."""
   from . import programmnamen as PN
   b = _b(geraet)
   if b is not None and b.programme:
      liste = PN.geraete_liste(b, sprache)
   else:
      liste = [dict(schluessel=s, neutral=PN.neutral(s, sprache), geraet="", anzeige=PN.neutral(s, sprache),
                    beschreibung=PN.erklaerung(s, sprache), endwert="", quelle="") for s in PN.REIHENFOLGE]
   for p in liste:
      p["aus_voll_vorgabe"] = aus_voll_vorgabe(p["schluessel"])
   return liste


def aus_voll_vorgabe(programm):
   """True: Programm lädt vor dem Entladen selbst voll; None: kein Entladen; False: vom Benutzer anzugeben.
   True: the program charges fully first; None: no discharge; False: to be stated by the user."""
   from . import programmnamen as PN
   s = PN.schluessel(programm)
   if s in VOLL_VORHER:
      return True
   if s in OHNE_ENTLADEN:
      return None
   return False


def ri_messgeraet(b):
   """Mac-App 0.9.4: Hat der Treiber eine Ri-Messung (Funktion ri_messen)? Nur solche Geräte stehen in der Ri-Auswahl.
   0.9.4: does the driver measure Ri (function ri_messen)? Only such devices appear in the Ri choice."""
   from . import funktionen as F
   try:
      return F.funktion(b, "ri_messen") is not None
   except Exception:
      _plog.debug("ri_messgeraet: Funktionen nicht lesbar – kein Ri-Meßgerät", exc_info=True)
      return False


def geraete_api(sprache="de"):
   """Geräteliste für /api/v1/hand/geraete. / device list for the interface."""
   from . import merkmale as M
   erg = []
   for b in geraete_sortiert():                        # Mac-App 0.9.4: alphabetisch / alphabetical
      text, deutlich = M.verpol_ri_hinweis(b, sprache)
      erg.append(dict(schluessel=b.schluessel, name=geraet_name(b), hersteller=b.hersteller, kanaele=b.kanaele,
                      ohne_protokoll=bool(getattr(b, "ohne_protokoll", False)), angebunden=M.angebunden(b),
                      hinweis=geraet_hinweis(b, sprache), programme=programme(b, sprache),
                      akkutypen=[t.get("name", "") for t in (b.akkutypen or [])],
                      verpol_ri=dict(text=text, deutlich=deutlich), ri_messen=ri_messgeraet(b),
                      merkmale=M.api_liste(b, sprache)))
   return erg


# ------------------------------------------------------------------------------------------- Vorgang / run
def vorgang_pruefen(nummer, treiber="", programm="", start=None, ende=None, kanal=None, geladen_mah=None,
                    entladen_mah=None, aus_voll=None, spannung_v=None, strom_a=None, bemerkung="", jetzt=None):
   """Eingaben prüfen und vereinheitlichen. Liefert (werte, warnungen): werte = dict für vorgang_eintragen,
   warnungen = Liste von KText (Plausibilität, nicht sperrend – der Dialog fragt nach). Fehler → Eingabefehler.
   checks and normalises the input; returns (values, warnings). Errors → Eingabefehler."""
   from .akkudb import akku
   from . import programmnamen as PN
   jetzt = jetzt or datetime.datetime.now()
   a = akku(str(nummer or "").strip())
   if a is None:
      raise Eingabefehler(_f("f_akku", nummer=nummer or "–"))
   b = _b(treiber) if treiber else None
   if treiber and b is None:
      raise Eingabefehler(_f("f_geraet", geraet=treiber))
   s = PN.schluessel(programm, b)
   if s is None:
      raise Eingabefehler(_f("f_programm", programm=programm or "–"))
   t0, t1 = _zeit(start, "start"), _zeit(ende, "ende")
   if t1 is None:
      raise Eingabefehler(_f("f_ende_fehlt"))
   if t0 is not None and t1 < t0:
      raise Eingabefehler(_f("f_ende_vor_start"))
   if t1 > jetzt + datetime.timedelta(minutes=5):
      raise Eingabefehler(_f("f_zukunft"))
   if kanal not in (None, "", 0, "0"):
      try:
         kanal = int(kanal)
      except (TypeError, ValueError):
         raise Eingabefehler(_f("f_kanal", kanal=kanal))
      if kanal < 1 or (b is not None and kanal > int(b.kanaele or 1)):
         raise Eingabefehler(_f("f_kanal", kanal=kanal))
   else:
      kanal = None
   gl = _zahl(geladen_mah, "geladen_mah")
   en = _zahl(entladen_mah, "entladen_mah")
   u = _zahl(spannung_v, "spannung_v")
   i = _zahl(strom_a, "strom_a")
   for v, feld in ((gl, "geladen_mah"), (en, "entladen_mah")):
      if v is not None and v > KAP_MAX_MAH:
         raise Eingabefehler(_f("f_zahl", feld=feld, wert=v))
   ew = PN.endwert(b, s) if b is not None else ""
   vorgabe = aus_voll_vorgabe(s)
   if s in OHNE_ENTLADEN:
      aus_voll = None
   elif aus_voll is None or aus_voll == "":
      aus_voll = vorgabe
   else:
      aus_voll = str(aus_voll).lower() in ("1", "true", "ja", "yes", "on")
   warn = []
   cnenn = float(a["cnenn"] or 0) * 1000.0           # mAh
   # Nur die Entlademenge gegen die Nennkapazität prüfen (eingeladen wird ohnehin mehr, Ladefaktor 1,2–1,6)
   # check only the discharged amount against the rated capacity (more is always charged in)
   if en and cnenn and en > KAP_FAKTOR_WARNUNG * cnenn:
      warn.append(_f("w_kap_hoch", wert=T.Zahl(en, 0), nenn=T.Zahl(cnenn, 0), prozent=int(round(100 * en / cnenn))))
   if en and cnenn and en < 0.05 * cnenn and aus_voll:
      warn.append(_f("w_kap_niedrig", wert=T.Zahl(en, 0), nenn=T.Zahl(cnenn, 0)))
   if ew == PN.ENDWERT_GELADEN and en and not gl:
      warn.append(_f("w_endwert_geladen"))
   if ew == PN.ENDWERT_ENTLADEN and gl and not en:
      warn.append(_f("w_endwert_entladen"))
   if u is not None and a["zellen"]:
      je = u / max(int(a["zellen"] or 1), 1)
      if je > 4.5 or (je < 0.5 and u > 0):
         warn.append(_f("w_spannung", wert=T.Zahl(u, 3), zellen=int(a["zellen"] or 1)))
   if gl is None and en is None and u is None:
      warn.append(_f("w_keine_werte"))
   # Mac-App 0.9.4: Grenzen je Schacht, Bauform und Chemie beachten (nur Rückfrage, sperrt nicht)
   # 0.9.4: per-slot limits by form factor and chemistry (question only)
   if b is not None and kanal:
      from .treiberdatei import kanal_grenze
      g = kanal_grenze(b, kanal, _feld(a, "bauform"), vorsichtig=True, chemie=_chemie_grenze(a))
      if g is None:
         warn.append(_f("w_bauform_schacht", kanal=kanal))
      elif g and i:
         grenze = float(g["i_laden"]) if s in OHNE_ENTLADEN else float(g["i_entladen"]) if s == "entladen" else \
            max(float(g["i_laden"]), float(g["i_entladen"]))
         if i > grenze + 1e-9:
            warn.append(_f("w_strom_grenze", wert=T.Zahl(i, 3), grenze=T.Zahl(grenze, 3), kanal=kanal))
   werte = dict(nummer=a["nummer"], treiber=(b.schluessel if b is not None else ""), programm=s,
                geraeteprogramm=(PN.geraetename(b, s) if b is not None else ""), endwert=ew,
                start=t0.strftime(ZEITFORMAT) if t0 else "", ende=t1.strftime(ZEITFORMAT), kanal=kanal,
                geladen_ah=(gl / 1000.0) if gl is not None else None,
                entladen_ah=(en / 1000.0) if en is not None else None,
                aus_voll=aus_voll, u_ende=u, strom=i, bemerkung=str(bemerkung or "").strip()[:500])
   return werte, warn


def vorgang_eintragen(werte, ereignis=True):
   """Geprüften Handvorgang (vorgang_pruefen) in die Datenbank schreiben; liefert die Vorgangsnummer (id).
   writes a checked manual run to the database; returns its id."""
   from .akkudb import db, PROGNAME, ereignis as _ereignis, _cache
   from . import programmnamen as PN
   prog = PROGNAME.get(PN.PROG[werte["programm"]], werte["programm"])
   av = werte.get("aus_voll")
   with db() as c:
      cur = c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,ergebnis,messdatei,
                         geraet,herkunft,treiber,geraeteprogramm,endwert,aus_voll,u_ende,strom,bemerkung,eingetragen)
                         VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (werte["nummer"], werte.get("kanal"), prog, werte.get("start") or "", werte["ende"],
                       round(werte["geladen_ah"], 4) if werte.get("geladen_ah") is not None else None,
                       round(werte["entladen_ah"], 4) if werte.get("entladen_ah") is not None else None,
                       "", "", 0, HERKUNFT_HAND, werte.get("treiber") or "", werte.get("geraeteprogramm") or "",
                       werte.get("endwert") or "", None if av is None else (1 if av else 0), werte.get("u_ende"),
                       werte.get("strom"), werte.get("bemerkung") or "",
                       datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
      vid = cur.lastrowid
   try:
      _cache.pop(werte["nummer"], None)
   except Exception:
      _plog.debug("vorgang_eintragen: Zwischenspeicher", exc_info=True)
   if ereignis:
      # Logbuch deutsch gespeichert (Rückwärtssuche übersetzt) / log stored in German (reverse lookup translates)
      teile = [T.t("c_hand094.lb_vorgang", "de") % (PN.meldungsname(werte.get("treiber") or None, werte["programm"]),
                                                    geraet_name(_b(werte.get("treiber"))) or "–")]
      if werte.get("entladen_ah") is not None:
         teile.append(T.t("c_hand094.lb_entladen", "de") % ("%.0f" % (werte["entladen_ah"] * 1000)))
      if werte.get("geladen_ah") is not None:
         teile.append(T.t("c_hand094.lb_geladen", "de") % ("%.0f" % (werte["geladen_ah"] * 1000)))
      _ereignis(werte["nummer"], werte.get("kanal"), "info", " · ".join(teile), 0)
   return vid


def vorgang_von_hand(nummer, **kw):
   """Prüfen und eintragen in einem Schritt (warnungen werden nur zurückgegeben). Liefert (id, warnungen).
   check and store in one step (warnings are only returned). Returns (id, warnings)."""
   werte, warn = vorgang_pruefen(nummer, **kw)
   return vorgang_eintragen(werte), warn


def ist_hand(r):
   """Ist die Vorgangszeile ein Handvorgang? / is the run row a manual run?"""
   try:
      return (r["herkunft"] or HERKUNFT_GERAET) == HERKUNFT_HAND
   except (KeyError, IndexError, TypeError):
      return False


def kapazitaet_zaehlt(r):
   """Zählt der Vorgang als Kapazitätsmessung (Gerätelauf wie bisher; Handvorgang nur aus vollem Akku)?
   does the run count as a capacity measurement?"""
   try:
      av = r["aus_voll"]
   except (KeyError, IndexError, TypeError):
      av = None
   return av is None or bool(av)


def vorgang_api(r, sprache="de"):
   """Vorgangszeile als dict für die Schnittstelle (Handvorgänge und Gerätevorgänge). / run row as dict."""
   from . import programmnamen as PN
   k = r.keys()
   hand = ist_hand(r)
   tr = r["treiber"] if "treiber" in k else ""
   d = dict(id=r["id"], nummer=r["nummer"], herkunft=(r["herkunft"] if "herkunft" in k else "") or HERKUNFT_GERAET,
            kanal=r["kanal"], programm=r["programm"], programm_anzeige=PN.gespeichert_anzeige(r["programm"], sprache),
            start=r["start"] or "", ende=r["ende"] or "",
            geladen_mah=round(r["geladen"] * 1000, 1) if r["geladen"] is not None else None,
            entladen_mah=round(r["entladen"] * 1000, 1) if r["entladen"] is not None else None,
            ergebnis=r["ergebnis"] or "")
   if hand:
      b = _b(tr) if tr else None
      d.update(treiber=tr, geraet_name=geraet_name(b), geraeteprogramm=r["geraeteprogramm"] or "",
               programm_anzeige=PN.anzeige(b, r["programm"], sprache) if b is not None else d["programm_anzeige"],
               endwert=r["endwert"] or "", aus_voll=None if r["aus_voll"] is None else bool(r["aus_voll"]),
               kapazitaet_zaehlt=kapazitaet_zaehlt(r), spannung_v=r["u_ende"], strom_a=r["strom"],
               bemerkung=r["bemerkung"] or "", eingetragen=r["eingetragen"] or "",
               kennzeichen=T.t("c_hand094.kennzeichen", sprache))
   return d


def vorgaenge(nummer, nur_hand=False):
   """Vorgangszeilen eines Akkus (neueste zuerst), wahlweise nur Handvorgänge. / run rows of a battery."""
   from .akkudb import db
   with db() as c:
      if nur_hand:
         return c.execute("SELECT * FROM vorgaenge WHERE nummer=? AND herkunft=? ORDER BY id DESC",
                          (nummer, HERKUNFT_HAND)).fetchall()
      return c.execute("SELECT * FROM vorgaenge WHERE nummer=? ORDER BY id DESC", (nummer,)).fetchall()


def anzeige_geraet(r, sprache=None):
   """Spalte „Kanal“ im Verlauf: bei Handvorgängen „von Hand · Gerät (Schacht n)“. / channel column for manual runs."""
   tr = r["treiber"] if "treiber" in r.keys() else ""
   g = geraet_name(_b(tr)) if tr else ""
   if r["kanal"]:
      return T.t("c_hand094.spalte_kanal", sprache, geraet=g or "–", kanal=r["kanal"])
   return T.t("c_hand094.spalte", sprache, geraet=g or "–")


def anzeige_ergebnis(r, sprache=None):
   """Spalte „Ergebnis“ im Verlauf für Handvorgänge: Kennzeichen, Hinweis „zählt nicht als Kapazität“, Bemerkung.
   result column for manual runs."""
   teile = [T.t("c_hand094.kennzeichen", sprache)]
   if r["entladen"] and not kapazitaet_zaehlt(r):
      teile.append(T.t("c_hand094.nicht_kapazitaet", sprache))
   if r["u_ende"]:
      teile.append("%s V" % T.Zahl(r["u_ende"], 3).text(sprache))
   if r["bemerkung"]:
      teile.append(r["bemerkung"])
   return " · ".join(teile)


# ------------------------------------------------------------------------------------------- Innenwiderstand / Ri
def ri_pruefen(nummer, mohm, treiber="", strom_a=None, ladezustand="unbekannt", temp_c=None, bemerkung="",
               zeit=None, jetzt=None):
   """Ri-Eingabe prüfen: (werte, warnungen). mΩ wird auf eine Nachkommastelle gerundet. / check an Ri entry."""
   from .akkudb import akku
   jetzt = jetzt or datetime.datetime.now()
   a = akku(str(nummer or "").strip())
   if a is None:
      raise Eingabefehler(_f("f_akku", nummer=nummer or "–"))
   b = _b(treiber) if treiber else None
   if treiber and b is None:
      raise Eingabefehler(_f("f_geraet", geraet=treiber))
   m = _zahl(mohm, "mohm", null_ok=False)
   if m is None or m > RI_MAX_MOHM:
      raise Eingabefehler(_f("f_ri", wert=mohm if mohm not in (None, "") else "–"))
   m = round(m, 1)
   lz = str(ladezustand or "unbekannt").strip().lower()
   if lz not in LADEZUSTAENDE:
      raise Eingabefehler(_f("f_ladezustand", wert=ladezustand, erlaubt=", ".join(LADEZUSTAENDE)))
   i = _zahl(strom_a, "strom_a")
   tc = None
   if temp_c not in (None, ""):
      try:
         tc = float(str(temp_c).replace(",", "."))
      except (TypeError, ValueError):
         raise Eingabefehler(_f("f_zahl", feld="temp_c", wert=temp_c))
      if not -40 <= tc <= 120:
         raise Eingabefehler(_f("f_zahl", feld="temp_c", wert=temp_c))
   z = _zeit(zeit, "zeit") or jetzt.replace(second=0, microsecond=0)
   if z > jetzt + datetime.timedelta(minutes=5):
      raise Eingabefehler(_f("f_zukunft"))
   warn = []
   zellen = max(int(a["zellen"] or 1), 1)
   if m / zellen > 1000:
      warn.append(_f("w_ri_hoch", wert=T.Zahl(m, 1)))
   if m / zellen < 1:
      warn.append(_f("w_ri_niedrig", wert=T.Zahl(m, 1)))
   return dict(nummer=a["nummer"], zeit=z.strftime(ZEITFORMAT), treiber=(b.schluessel if b is not None else ""),
               geraet_name=geraet_name(b), mohm=m, strom_a=i, ladezustand=lz, temp_c=tc,
               bemerkung=str(bemerkung or "").strip()[:500]), warn


def ri_eintragen(werte, ereignis=True):
   """Geprüfte Ri-Messung speichern; liefert die id. / stores a checked Ri measurement; returns the id."""
   from .akkudb import db, ereignis as _ereignis
   with db() as c:
      cur = c.execute("""INSERT INTO ri_messungen(nummer,zeit,treiber,geraet_name,mohm,strom_a,ladezustand,temp_c,
                         bemerkung,herkunft,eingetragen) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                      (werte["nummer"], werte["zeit"], werte.get("treiber") or "", werte.get("geraet_name") or "",
                       werte["mohm"], werte.get("strom_a"), werte.get("ladezustand") or "unbekannt",
                       werte.get("temp_c"), werte.get("bemerkung") or "", RI_HAND,
                       datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
      rid = cur.lastrowid
   if ereignis:
      _ereignis(werte["nummer"], None, "info", T.t("c_hand094.lb_ri", "de") % (
         ("%.1f" % werte["mohm"]).replace(".", ","), T.t("c_hand094.lz_" + (werte.get("ladezustand") or "unbekannt"),
                                                         "de")), 0)
   return rid


def ri_von_hand(nummer, mohm, **kw):
   """Prüfen und speichern; liefert (id, warnungen). / check and store; returns (id, warnings)."""
   werte, warn = ri_pruefen(nummer, mohm, **kw)
   return ri_eintragen(werte), warn


def ri_messungen(nummer):
   """Alle Ri-Messungen von Hand eines Akkus, älteste zuerst (Liste von sqlite3.Row). / all manual Ri readings."""
   from .akkudb import db
   with db() as c:
      return c.execute("SELECT * FROM ri_messungen WHERE nummer=? ORDER BY zeit, id", (nummer,)).fetchall()


def ri_api(r, sprache="de"):
   """Ri-Zeile als dict für die Schnittstelle. / Ri row as dict for the interface."""
   return dict(id=r["id"], nummer=r["nummer"], zeit=r["zeit"], treiber=r["treiber"] or "",
               geraet_name=r["geraet_name"] or "", mohm=r["mohm"], strom_a=r["strom_a"],
               ladezustand=r["ladezustand"] or "unbekannt",
               ladezustand_text=T.t("c_hand094.lz_" + (r["ladezustand"] or "unbekannt"), sprache),
               temp_c=r["temp_c"], bemerkung=r["bemerkung"] or "", herkunft=r["herkunft"] or RI_HAND,
               herkunft_text=T.t("c_hand094.ri_herkunft", sprache))


def ri_loeschen(rid):
   """Eine Ri-Messung löschen (Fehleingabe). / delete one Ri reading (wrong entry)."""
   from .akkudb import db
   with db() as c:
      return c.execute("DELETE FROM ri_messungen WHERE id=?", (int(rid),)).rowcount > 0


def _datum(s):
   """Zeittext (erste 16 Zeichen, ZEITFORMAT) → datetime, sonst None.
   time text (first 16 characters, ZEITFORMAT) → datetime, else None."""
   try:
      return datetime.datetime.strptime((s or "")[:16], ZEITFORMAT)
   except ValueError:
      return None


def ri_verlauf(nummer, je_zelle=True):
   """[(datetime, mΩ, ladezustand)] der Ri-Messungen von Hand – je Zelle geteilt, wenn je_zelle (wie die Schätzwerte
   „je Zelle“). / [(datetime, mΩ, state)] of the manual readings, per cell if je_zelle."""
   from .akkudb import akku
   a = akku(nummer)
   zellen = max(int((a["zellen"] if a is not None else 1) or 1), 1) if je_zelle else 1
   erg = []
   for r in ri_messungen(nummer):
      t = _datum(r["zeit"])
      if t is not None and r["mohm"]:
         erg.append((t, float(r["mohm"]) / zellen, r["ladezustand"] or "unbekannt"))
   return erg


def ri_anstieg(nummer, werte=None):
   """Anstieg des Innenwiderstands von Hand: (erster, aktueller, Prozent, Anzahl) in mΩ je Zelle oder None. Verglichen
   werden nur Messungen beim selben Ladezustand wie die jüngste (Ri hängt vom Ladezustand ab); aktuell = Median der
   letzten bis zu drei ohne die erste. / rise of the manual Ri: compares only readings at the same state of charge as
   the latest; current = median of the last up to three without the first."""
   w = werte if werte is not None else ri_verlauf(nummer)
   if not w:
      return None
   lz = w[-1][2]
   gleich = [x[1] for x in w if x[2] == lz]
   if len(gleich) < 2 or gleich[0] <= 0:
      return None
   rest = sorted(gleich[1:][-3:])
   akt = rest[len(rest) // 2]
   return gleich[0], akt, 100.0 * (akt / gleich[0] - 1.0), len(gleich)


def ri_aktuell(nummer):
   """Jüngste Ri-Messung von Hand in Ω je Zelle oder None (für die Paarung). / latest manual Ri in Ω per cell."""
   w = ri_verlauf(nummer)
   return (w[-1][1] / 1000.0) if w else None


def ri_html(nummer, sprache=None):
   """HTML-Baustein für Akkuansicht und Bericht: Innenwiderstand von Hand (getrennt von den Schätzwerten).
   HTML snippet: manual internal resistance (separate from the estimates)."""
   import html as _h
   rows = ri_messungen(nummer)
   if not rows:
      return ""
   r = rows[-1]
   teile = ["%s mΩ" % T.Zahl(r["mohm"], 1).text(sprache), T.t("c_hand094.lz_" + (r["ladezustand"] or "unbekannt"),
                                                              sprache)]
   if r["strom_a"]:
      teile.append("%s A" % T.Zahl(r["strom_a"], 2).text(sprache))
   if r["temp_c"] is not None:
      teile.append("%s °C" % T.Zahl(r["temp_c"], 1).text(sprache))
   z = ["<p style='margin:2px 0'>%s</p>" % _h.escape(T.t("c_hand094.html_ri", sprache, anzahl=len(rows),
                                                          zeit=(r["zeit"] or "")[:10], werte=" · ".join(teile)))]
   an = ri_anstieg(nummer)
   if an is not None:
      z.append("<p style='margin:2px 0'>%s</p>" % _h.escape(T.t(
         "c_hand094.html_ri_anstieg", sprache, erster=T.Zahl(an[0], 1).text(sprache),
         aktuell=T.Zahl(an[1], 1).text(sprache), prozent="%+d" % round(an[2]), anzahl=an[3])))
   return "".join(z)


class ri_teil(object):
   """Baustein für die Akkuansicht (akkudb.AkkusDialog.verlauf_laden ruft modul.html(nr)). / snippet for the view."""
   html = staticmethod(lambda nummer: ri_html(nummer))


def erstaufnahme_ri(nummer, mohm, ladezustand="unbekannt", treiber=""):
   """Mac-App 0.9.4: Ri-Feld der Erstaufnahme → Ri-Vorgang (Herkunft „von Hand, Vierleiter“, Bemerkung
   „Erstaufnahme“). Liefert die id oder None (kein Wert). / first check-in Ri field → Ri run; returns the id or None."""
   if mohm in (None, "", 0, 0.0):
      return None
   werte, _w = ri_pruefen(nummer, mohm, treiber=treiber, ladezustand=ladezustand,
                          bemerkung=T.t("c_hand094.bem_erstaufnahme", "de"))
   return ri_eintragen(werte)


# ------------------------------------------------------------------------------------------- offen / open runs
def offen_anlegen(nummer, treiber, programm, kanal=None, start=None, dauer_min=None, erinnern=False, strom_a=None,
                  bemerkung="", benutzer=""):
   """Am Gerät gestarteten Vorgang merken (Ladelotse ohne Steuerung). dauer_min: voraussichtliche Dauer → erwartetes
   Ende; erinnern: Erinnerung zum erwarteten Ende. Liefert die id. / remember a run started on the device."""
   from .akkudb import akku, db
   from . import programmnamen as PN
   a = akku(str(nummer or "").strip())
   if a is None:
      raise Eingabefehler(_f("f_akku", nummer=nummer or "–"))
   b = _b(treiber) if treiber else None
   s = PN.schluessel(programm, b)
   if s is None:
      raise Eingabefehler(_f("f_programm", programm=programm or "–"))
   t0 = _zeit(start, "start") or datetime.datetime.now().replace(second=0, microsecond=0)
   erw = ""
   d = _zahl(dauer_min, "dauer_min")
   if d:
      erw = (t0 + datetime.timedelta(minutes=d)).strftime(ZEITFORMAT)
   with db() as c:
      cur = c.execute("""INSERT INTO hand_offen(nummer,treiber,kanal,programm,start,erwartet,erinnern,strom_a,bemerkung,
                         benutzer,angelegt) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                      (a["nummer"], b.schluessel if b is not None else "", int(kanal) if kanal else None, s,
                       t0.strftime(ZEITFORMAT), erw, 1 if (erinnern and erw) else 0, _zahl(strom_a, "strom_a"),
                       str(bemerkung or "")[:500], str(benutzer or "")[:80],
                       datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
      return cur.lastrowid


def offene(nummer=None):
   """Offene Handvorgänge (dict), wahlweise eines Akkus. / open manual runs, optionally of one battery."""
   from .akkudb import db
   with db() as c:
      if nummer:
         rows = c.execute("SELECT * FROM hand_offen WHERE nummer=? ORDER BY id", (nummer,)).fetchall()
      else:
         rows = c.execute("SELECT * FROM hand_offen ORDER BY id").fetchall()
   return [dict(r) for r in rows]


def offen_beenden(oid, ende=None, verwerfen=False, **kw):
   """Offenen Handvorgang abschließen: mit Ergebniswerten (kw wie vorgang_pruefen) als Vorgang eintragen oder
   verwerfen. Liefert (vorgang_id | None, warnungen). / finish an open run: store as a run or discard."""
   from .akkudb import db
   with db() as c:
      r = c.execute("SELECT * FROM hand_offen WHERE id=?", (int(oid),)).fetchone()
   if r is None:
      raise Eingabefehler(_f("f_offen", id=oid))
   vid, warn = None, []
   if not verwerfen:
      werte, warn = vorgang_pruefen(r["nummer"], treiber=r["treiber"], programm=r["programm"], start=r["start"],
                                    ende=ende or datetime.datetime.now(), kanal=r["kanal"],
                                    strom_a=kw.pop("strom_a", r["strom_a"]),
                                    bemerkung=kw.pop("bemerkung", r["bemerkung"]), **kw)
      vid = vorgang_eintragen(werte)
   with db() as c:
      c.execute("DELETE FROM hand_offen WHERE id=?", (int(oid),))
   return vid, warn


def faellige_erinnerungen(jetzt=None, markieren=True):
   """Offene Handvorgänge mit Erinnerung, deren erwartetes Ende erreicht ist und die noch nicht erinnert wurden.
   Mit markieren=True gelten sie danach als erinnert (je Vorgang eine Erinnerung). / due reminders of open runs."""
   from .akkudb import db
   jetzt = (jetzt or datetime.datetime.now()).strftime(ZEITFORMAT)
   with db() as c:
      rows = [dict(r) for r in c.execute("SELECT * FROM hand_offen WHERE erinnern=1 AND erinnert=0 AND erwartet<>'' "
                                         "AND erwartet<=?", (jetzt,)).fetchall()]
      if markieren and rows:
         c.executemany("UPDATE hand_offen SET erinnert=1 WHERE id=?", [(r["id"],) for r in rows])
   return rows


def erinnerung_text(r, sprache=None):
   """Text der Erinnerung „Akku X am Gerät Y: voraussichtlich fertig – bitte nachsehen und Ergebnis eintragen“.
   reminder text."""
   from . import programmnamen as PN
   b = _b(r.get("treiber")) if r.get("treiber") else None
   return T.t("c_hand094.erinnerung", sprache, akku=r["nummer"], geraet=geraet_name(b) or "–",
              programm=PN.anzeige(b, r["programm"], sprache) if b is not None else PN.neutral(r["programm"], sprache))


def erinnerungen_pruefen():
   """Fällige Erinnerungen über die vorhandenen Hinweiswege melden (Lotse-Meldungen → Mitteilung, Webseite, App).
   Liefert die Zahl. Im Dienst und im Programm regelmäßig aufrufbar. / report due reminders; returns the count."""
   from . import programmnamen as PN
   n = 0
   for r in faellige_erinnerungen():
      try:
         from . import lotse as L
         L.melden(T.KText("c_hand094.erinnerung", akku=r["nummer"], geraet=geraet_name(_b(r.get("treiber"))) or "–",
                          programm=PN.neutral(r["programm"], "de")), r["nummer"])
         n += 1
      except Exception:
         _plog.exception("Erinnerung Handvorgang %s nicht gemeldet / reminder not reported", r.get("id"))
   return n


# ------------------------------------------------------------------------------------------- Ladelotse ohne Steuerung
# Mac-App 0.9.4: Der Lotse empfiehlt Programm und Ströme wie sonst, kann sie aber nicht schreiben: Er zeigt „am Gerät
# einstellen: …“ (Gerätename aus programmnamen) und bietet „Vorgang gestartet/beendet von Hand eintragen“ an. Ströme:
# Rate des Akkutyps (empfehlung._RATEN) für den Zweck, begrenzt durch die Kanalgrenzen der Gerätebeschreibung – bei
# unbekannter Grenze bleibt die Rate stehen, bei mehreren Kanälen gilt der kleinste (vorsichtig). „Nicht überwacht –
# das Gerät schützt selbst, das Programm nicht.“
# 0.9.4: the pilot recommends program and currents as usual but cannot write them: it shows "set on the device: …"
# and offers "enter run started/finished by hand". Currents: the type's rate for the purpose, limited by the channel
# limits of the description (smallest of all channels if none is chosen – cautious). "Not monitored."
def lotse_vorschlag(nummer, treiber, zweck="voll", kanal=None, sprache=None):
   """Empfehlung für ein Gerät ohne Steuerung: dict(ok, programm, anzeige, geraetename, ilad, ientl, dauer_s,
   dauer_text, einstellen (Text „am Gerät einstellen: …“), hinweise [Texte], grund (bei ok=False)).
   recommendation for a device without control."""
   import types
   from .akkudb import akku
   from . import lotse as L, empfehlung as EMP, programmnamen as PN
   a = akku(str(nummer or "").strip())
   if a is None:
      raise Eingabefehler(_f("f_akku", nummer=nummer or "–"))
   b = _b(treiber)
   if b is None:
      raise Eingabefehler(_f("f_geraet", geraet=treiber or "–"))
   # Nur Geräte, die der Nutzer wirklich hat – nie bloß, weil es einen Treiber gibt. / own devices only.
   if b.schluessel not in eigene_handgeraete():
      raise Eingabefehler(_f("nicht_eigen", geraet=geraet_name(b)))
   prog, grund = L.programm_fuer(zweck, a, types.SimpleNamespace(b=b))
   if prog is None:
      return dict(ok=False, grund=T.uebersetzen(grund, sprache) if grund else "")
   s = PN.SCHLUESSEL.get(prog)
   from . import funktionen as FN
   if not FN.fuer_lotse(b, s, _chemie_app(a)):
      return dict(ok=False, grund="")
   profil = L.profil_fuer(zweck, a)
   fam = L.familie(a)
   c = float(a["cnenn"] or 0)
   raten = EMP._RATEN.get(fam) or EMP._RATEN["nimh"]
   rl, re_ = raten.get(profil) or raten["normal"]
   ilad, ientl = c * rl, c * re_
   hinweise = []
   # Mac-App 0.9.4: Grenzen je Schacht und Bauform (treiberdatei.kanal_grenze): mit gewähltem Schacht vorsichtig (der
   # kleinere Wert, wenn die Bauform des Akkus unbekannt ist), ohne Schacht über alle passenden Schächte. Laden bzw.
   # Entladen nur begrenzen, wenn das Programm es braucht; Grenze 0 = das Gerät kann es nicht.
   # 0.9.4: limits per slot and form factor: with a chosen slot cautiously, without a slot over all fitting slots.
   # Mac-App 0.9.4: dazu Grenzen je Chemie (unbekannte Chemie → der kleinere Wert) / plus per-chemistry limits
   from .treiberdatei import kanal_grenze, bauform_schluessel
   bf = bauform_schluessel(_feld(a, "bauform"))
   ch = _chemie_grenze(a)
   if kanal:
      gl = [kanal_grenze(b, int(kanal), bf, vorsichtig=True, chemie=ch)]
      if gl[0] is None:
         return dict(ok=False, grund=T.t("c_hand094.lotse_bauform_schacht", sprache, kanal=int(kanal)))
   else:
      ks = sorted(set(b.grenzen) | set(getattr(b, "grenzen_bauform", {})) | set(getattr(b, "grenzen_chemie", {})))
      gl = [kanal_grenze(b, k, bf, vorsichtig=False, chemie=ch) for k in ks]
      if ks and all(g is None for g in gl):
         return dict(ok=False, grund=T.t("c_hand094.lotse_bauform_keiner", sprache))
   gl = [g for g in gl if g]
   laedt, entlaedt = s not in ("entladen",), s not in ("laden", "lagern")
   if gl:
      ml = min(float(g["i_laden"]) for g in gl)
      me = min(float(g["i_entladen"]) for g in gl)
      if (laedt and ml <= 0) or (entlaedt and me <= 0):
         return dict(ok=False, grund=T.t("c_hand094.lotse_kann_nicht", sprache))
      if laedt and ilad > ml:
         ilad = ml; hinweise.append(T.t("c_hand094.lotse_grenze_laden", sprache, wert=T.Zahl(ml, 2).text(sprache)))
      if entlaedt and ientl > me:
         ientl = me; hinweise.append(T.t("c_hand094.lotse_grenze_entladen", sprache, wert=T.Zahl(me, 2).text(sprache)))
   if not bf and not kanal:
      for k, spez in sorted(getattr(b, "grenzen_bauform", {}).items()):
         for name, g in sorted(spez.items()):
            hinweise.append(T.t("c_hand094.lotse_bauform_hinweis", sprache, kanal=k,
                                bauform=T.t("c_fn094.bf_" + name, sprache),
                                laden=T.Zahl(float(g["i_laden"]) * 1000, 0).text(sprache),
                                entladen=T.Zahl(float(g["i_entladen"]) * 1000, 0).text(sprache)))
   ilad, ientl = round(ilad, 2), round(ientl, 2)
   d = L.dauer_schaetzen(prog, a, ilad, ientl)
   anz = PN.anzeige(b, s, sprache)
   gname = PN.geraetename(b, s) or anz
   teile = [T.t("c_hand094.lotse_programm", sprache, programm=gname)]
   if s not in ("entladen",):
      teile.append(T.t("c_hand094.lotse_ladestrom", sprache, wert=T.Zahl(ilad, 2).text(sprache)))
   if s not in ("laden", "lagern"):
      teile.append(T.t("c_hand094.lotse_entladestrom", sprache, wert=T.Zahl(ientl, 2).text(sprache)))
   if c > 0:
      teile.append(T.t("c_hand094.lotse_kapazitaet", sprache, wert=T.Zahl(c * 1000, 0).text(sprache)))
   besser = [x["name"] for x in geraete_mit_funktion(s, _chemie_app(a)) if x["angebunden"]]
   if besser:
      hinweise.insert(0, T.t("c_hand094.lotse_steuerbar_besser", sprache, geraete=", ".join(besser)))
   hinweise.append(T.t("c_hand094.lotse_stufe", sprache))
   if b.hinweis:
      hinweise.append(geraet_hinweis(b, sprache))
   hinweise.append(T.t("c_hand094.lotse_nicht_ueberwacht", sprache))
   return dict(ok=True, programm=s, anzeige=anz, geraetename=gname, ilad=ilad, ientl=ientl, dauer_s=d,
               dauer_text=L.dauer_text(d), endwert=PN.endwert(b, s),
               einstellen=T.t("c_hand094.lotse_einstellen", sprache, werte=", ".join(teile)),
               hinweise=hinweise, grund="")


_LETZTE_PRUEFUNG = [0.0]


def erinnerungen_takt(abstand_s=60.0):
   """erinnerungen_pruefen höchstens einmal je abstand_s (aus lotse.beobachten, also im Programm und im Dienst).
   calls erinnerungen_pruefen at most once per abstand_s (from lotse.beobachten, program and service)."""
   import time
   jetzt = time.monotonic()
   if jetzt - _LETZTE_PRUEFUNG[0] < abstand_s:
      return 0
   _LETZTE_PRUEFUNG[0] = jetzt
   try:
      return erinnerungen_pruefen()
   except Exception:
      _plog.debug("erinnerungen_takt", exc_info=True)
      return 0


# ------------------------------------------------------------------------------------------- eigene Geräte
# Mac-App 0.9.4: Der Lotse plant nur mit Geräten, die der Nutzer TATSÄCHLICH hat: steuerbare aus der Geräteliste
# (geraetemerker, „eigenes Gerät“), Geräte ohne Schnittstelle aus Handgeraete.json (vom Nutzer angehakt). Innerhalb
# dieser Geräte nutzt er jede passende Funktion, auch geräteübergreifend; steuerbare zuerst.
# 0.9.4: the pilot only plans with devices the user really owns: controllable ones from the device list, devices
# without interface from Handgeraete.json (ticked by the user). Within these it uses every fitting function.
def _eigene_datei():
   import os
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Handgeraete.json")


def eigene_handgeraete():
   """Schlüssel der eigenen Geräte ohne Schnittstelle (Liste, Reihenfolge wie eingetragen). / own manual devices."""
   import json
   try:
      with open(_eigene_datei(), encoding="utf-8") as f:
         d = json.load(f)
      return [str(x) for x in d.get("geraete", []) if isinstance(x, str)]
   except (OSError, ValueError, AttributeError):
      return []


def eigenes_setzen(treiber, eigen=True):
   """Gerät als eigenes Gerät ohne Schnittstelle ein-/austragen (atomar geschrieben). / tick or untick an own device."""
   import json, os, tempfile
   if eigen and _b(treiber) is None:
      raise Eingabefehler(_f("f_geraet", geraet=treiber or "–"))
   l = [x for x in eigene_handgeraete() if x != treiber] + ([treiber] if eigen else [])
   p = _eigene_datei()
   os.makedirs(os.path.dirname(p), exist_ok=True)
   fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p), suffix=".tmp")
   with os.fdopen(fd, "w", encoding="utf-8") as f:
      json.dump({"version": 1, "geraete": l}, f, ensure_ascii=False, indent=1)
   os.replace(tmp, p)
   return l


def eigene_steuerbare():
   """Treiberschlüssel der eigenen steuerbaren Geräte aus der Geräteliste (merken = eigen). / own controllable ones."""
   try:
      from . import geraetemerker as GM
      return sorted({g.get("modell") for g in GM.liste() if g.get("merken") == GM.EIGEN and g.get("modell")})
   except Exception:
      _plog.debug("eigene_steuerbare", exc_info=True)
      return []


def _feld(a, name):
   """Feld einer Datenbankzeile oder "" (fehlende Spalte). / field of a database row or ""."""
   try:
      return a[name] or ""
   except (KeyError, IndexError, TypeError):
      return ""


def _chemie_app(a):
   """App-Akkutyp-Schlüssel (nimh, liion …) des Akkus oder "". / the battery's app type key."""
   try:
      from .treiberdatei import AKKUTYP_APP
      typ = a["akkutyp"]
      return next((k for k, v in AKKUTYP_APP.items() if v == typ and k != "nicd_nimh"), "")
   except (KeyError, IndexError, TypeError):
      return ""


def _chemie_grenze(a):
   """Mac-App 0.9.4: App-Akkutyp-Schlüssel des Akkus für Grenzen je Chemie, auch „nicd_nimh“, sonst "" (unbekannt).
   0.9.4: the battery's app type key for per-chemistry limits, including "nicd_nimh", else "" (unknown)."""
   try:
      from .treiberdatei import AKKUTYP_APP
      typ = a["akkutyp"]
      return next((k for k, v in AKKUTYP_APP.items() if v == typ), "")
   except (KeyError, IndexError, TypeError):
      return ""


def geraete_mit_funktion(schluessel, chemie=""):
   """Eigene Geräte, die die Funktion (Programm- oder Meßschlüssel) bieten: [dict(treiber, name, angebunden,
   verpolschutz_ri, temperaturgrenze)] – steuerbare zuerst; Funktionen mit unbekanntem Schlüssel nie.
   own devices offering the function, controllable first; unknown function keys never."""
   from . import funktionen as FN, merkmale as M
   erg = []
   for t in eigene_steuerbare() + eigene_handgeraete():
      b = _b(t)
      if b is None or any(x["treiber"] == b.schluessel for x in erg) or not FN.fuer_lotse(b, schluessel, chemie):
         continue
      # Mac-App 0.9.4: nur_am_geraet → für DIESE Funktion nicht angebunden (nur Handeingabe), auch bei steuerbaren
      # Geräten. / 0.9.4: nur_am_geraet → not connected for THIS function (manual entry only).
      erg.append(dict(treiber=b.schluessel, name=geraet_name(b), angebunden=FN.steuerbar(b, schluessel),
                      verpolschutz_ri=M.merkmal(b, "verpolschutz_ri").wirksam,
                      temperaturgrenze=M.temperaturgrenze_wirksam(b)))
   erg.sort(key=lambda x: not x["angebunden"])          # stabil: steuerbare zuerst / stable: controllable first
   return erg
