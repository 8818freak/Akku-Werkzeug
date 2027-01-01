# -*- coding: utf-8 -*-
# Mac-App 0.8.5: englische Texte für die HTTP-API (Accept-Language: en bzw. ?lang=en). Ohne Qt.
# Übersetzt werden feste Meldungen und Fehlertexte der Schnittstelle, Meldungsarten, Zwecke des Ladelotsen und die
# häufigen Meldungstexte (Kanal fertig/fehlgeschlagen, Ladelotse, Erstaufnahme). Unbekannte Texte bleiben deutsch.
# Mac app 0.8.5: English texts for the HTTP API (Accept-Language: en or ?lang=en). No Qt.
# Fixed messages and error texts, notification kinds, pilot purposes and the frequent notification texts are
# translated; unknown texts stay German.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import re

from . import texte as T

# DE: Mac-App 0.9.3.1 („Keine Texte mehr im Code!“): alle deutschen und englischen Texte stehen im Katalog
#     (texte/{de,en}/code0931_web.toml, Bereich [c_api_texte], dazu vorhandene Schlüssel anderer Dateien). Hier stehen
#     nur noch die Schlüssel und – für die Muster – die regulären Ausdrücke der Platzhalter (%s) in der Reihenfolge der
#     Prüfung. Die Wörterbücher (ARTEN_EN, PROGRAMME_EN …) werden beim Laden aus dem Katalog gebaut.
# EN: 0.9.3.1 ("no more texts in the code!"): all German and English texts live in the catalogue (section
#     [c_api_texte] of code0931_web.toml plus existing keys of other files). Only the keys remain here and – for the
#     patterns – the regular expressions of the placeholders (%s) in checking order. The dictionaries are built from
#     the catalogue on loading.

# Meldungsarten / notification kinds (Gegenstück zu meldungen.ARTEN / counterpart of meldungen.ARTEN)
ARTEN_EN = {k: T.t("meldungsart." + k, "en") for k in ("fertig", "fehler", "warnung", "lotse", "erinnerung", "system")}

# Rechte und Filter (für /ich) / rights and filters (for /ich)
RECHTE_EN = {k: T.t("recht." + k, "en") for k in ("lesen", "steuern", "drucken", "akkus", "einstellungen",
                                                  "aktualisieren", "benutzer")}
FILTER_EN = {k: T.t(s, "en") for k, s in (("alle", "c_konto.filter_alle"), ("eigene", "c_konto.filter_eigene"),
                                         ("ohne_gast", "c_konto.filter_ohne_gast"), ("gast", "liste.f_gast"))}

# Felder, die am Gerät einzustellen sind (Ladelotse im Dienst): deutscher Name → englisch
# fields to set on the device (pilot in the service): German name → English
_FELDER = ("liste.akkutyp", "detail.zellen", "detail.v_programm", "liste.kapazitaet", "c_api_texte.feld_ladestrom_hoechstens",
           "c_api_texte.feld_entladestrom_hoechstens")
FELDER_EN = {T.t(k, "de"): T.t(k, "en") for k in _FELDER}

# Programmnamen / program names (alccore.dict_programme, PROGRAMME): gespeicherter deutscher Name → englisch
_PROGRAMME = tuple("c_api_texte.prog_" + k for k in (
   "laden", "entladen", "entladen_laden", "entladen_laden_strich")) + ("vm093e.prog_test",) + tuple(
   "c_api_texte.prog_" + k for k in ("auffrischen", "zyklisch", "wartung", "formieren", "lagern", "entl_laden"))
PROGRAMME_EN = {T.t(k, "de"): T.t(k, "en") for k in _PROGRAMME}
PROGRAMME_EN["----"] = "----"          # Platzhalter des Geräts / device placeholder

# feste Texte (Schlüssel) / fixed texts (keys)
_FEST = (
   'c_api_texte.anfrage_zu_gross',
   'c_api_texte.geraet_unbekannt',
   'c_api_texte.kanal_ungueltig',
   'c_api_texte.nur_aus_dem_heimnetz_erreichbar',
   'c_api_texte.recht_ansehen_fehlt',
   'c_api_texte.token_fehlt_oder_falsch',
   'allgemein.unbekannt',
   'c_api_texte.webseite_ausgeschaltet',
   'c_api_texte.abgemeldet',
   'c_api_texte.akku_unbekannt',
   'c_api_texte.benutzer_geloescht',
   'web.bitte_anmelden',
   'c_api_texte.bitte_post_mit_json',
   'c_api_texte.bitte_post',
   'c_api_texte.dem_akku_ist_kein_akkutyp',
   'c_api_texte.drucken_ueber_die_schnittstelle_ist',
   'vm093f.lsd_entfernt',
   'c_api_texte.geraet_und_kanal_angeben',
   'c_api_texte.geraet_abgemeldet',
   'c_api_texte.leg_los_muss_ausdruecklich_bestaetigt',
   'c_api_texte.nur_get',
   'c_api_texte.nur_mit_benutzeranmeldung_nicht_per',
   'c_api_texte.passwort_geaendert_alle_geraete_bitte',
   'c_api_texte.recht_akkus_bearbeiten_fehlt',
   'c_api_texte.recht_aktualisierung_einspielen_fehlt',
   'zugang.recht_fehlt',
   'c_api_texte.recht_einrichten_fehlt',
   'c_api_texte.recht_etiketten_drucken_fehlt',
   'c_api_texte.recht_kanaele_steuern_fehlt',
   'c_api_texte.steuern_ueber_die_schnittstelle_ist',
   'c_api_texte.steuern_ist_in_den_schnittstellen',
   'c_api_texte.der_treiber_dieses_geraets_ist',
   'c_api_texte.vorgang_fehlt',
   'c_api_texte.vorgang_oder_messdatei_nicht_gefunden',
   'c_api_texte.warteschlange_geleert',
   'c_api_texte.zuerst_den_ersten_benutzer_anlegen',
   'c_api_texte.zweck_unbekannt',
   'c_api_texte.keine_akku_kennung',
   'c_api_texte.ungueltiges_json',
   'c_api_texte.zeitueberschreitung',
   'c_api_texte.nicht_begonnen',
   'c_api_texte.diesen_benutzer_gibt_es_schon',
   'c_api_texte.unbekannte_rolle',
   'c_api_texte.der_erste_benutzer_muss_benutzer',
   'c_api_texte.geraete_id_und_anmeldung_noetig',
   'c_api_texte.benutzer_unbekannt',
   'c_api_texte.hoechstens_8_handys_je_benutzer',
   'c_api_texte.mindestens_ein_aktiver_benutzer_muss',
   'c_api_texte.der_letzte_verwalter_kann_nicht',
   'c_api_texte.bisheriges_passwort_falsch',
   'c_api_texte.zu_viele_fehlversuche_bitte_eine',
   'c_api_texte.benutzername_oder_passwort_falsch',
   'c_api_texte.dieser_benutzer_ist_gesperrt',
   'c_api_texte.sich_selbst_kann_man_nicht',
   'c_api_texte.ruhezeit_bitte_als_22_00',
   'c_api_texte.bitte_keine_leerzeichen_am_anfang',
   'c_api_texte.eintrag_nicht_im_papierkorb',
   'c_api_texte.vorlage_unbekannt',
   'c_api_texte.akkutyp_zellen_und_kapazitaet_oder',
   'c_api_texte.filter_alle_eigene_ohne_gast',
   'c_api_texte.benutzername_1_32_zeichen_buchstaben',
   'vm093i.u_nicht_erlaubt',
   'c_api_texte.im_desktop_programm_nicht_verfuegbar',
   'c_api_texte.benutzer_werden_im_desktop_programm',
   'c_api_texte.bitte_am_geraet_bzw_im',
   'c_api_texte.grenze_ab_ungueltig',
)
FEST = {T.t(k, "de"): T.t(k, "en") for k in _FEST}

# Mac-App 0.8.7: Kanal als „Gerätename · Kanal n“ (ältere Texte „… K1“ weiterhin) – Platzhalterausdruck für
# gespeicherte deutsche Meldungen / channel as "device name · Kanal n" (older "… K1" still) – placeholder expression
KANAL = r".+ (?:K\d+|· " + T.kennung("Kanal") + r" \d+)"

# Texte mit Platzhaltern: (Schlüssel, Ausdrücke der %s-Platzhalter[, Umwandlung je Wert][, Anhang]). Reihenfolge =
# Prüfreihenfolge. Umwandlung: "zweck" = Zweckname des Ladelotsen, "en_roh" = Rest rekursiv übersetzen.
# texts with placeholders: (key, expressions of the %s placeholders[, conversion per value][, appendix]); order = order
# of checking. conversion: "zweck" = pilot purpose name, "en_roh" = translate the rest recursively.
_MUSTER_SCHLUESSEL = [
   ('c_api_texte.m_api_version_gibt_es_nicht_vorhanden', ('.+', )),
   ('c_api_texte.m_sitzungen_beendet', ('\\d+', )),
   ('c_api_texte.m_auf_geraeten_abgemeldet', ('\\d+', )),
   ('c_api_texte.m_verwalter_angelegt', ('.*', )),
   ('vm093k.da_040', ()),
   ('vm093k.da_042', ()),
   ('vm093i.u_nicht_erfasst', ('.+', )),
   ('vm093i.u_kein_typ', ('.+', )),
   ('c_api_texte.m_passende_vorlage_n', ('\\d+', )),
   ('c_api_texte.m_strichcode_ist_keiner_vorlage_zugeordnet', ('.+', )),
   ('c_api_texte.m_gastakku', ('.+', )),
   ('c_api_texte.m_akku', ('\\S+', )),
   ('vm093i.u_ungeeignet', ('.*', ), ('en_roh',)),
   ('vm093i.u_laenger', ('.+', )),
   ('c_api_texte.m_dauert_ca_laenger', ('.+', )),
   ('c_api_texte.m_dauert_approx_laenger', ('.+', )),
   ('vm093j.ll_09', ('.+', )),
   ('vm093i.u_kleiner', ('.+', '.+', )),
   ('vm093i.u_je_zelle', ()),
   ('vm093i.u_fuehler', ()),
   ('vm093i.u_gleichwertig', ()),
   ('vm093i.u_gesenkt', ()),
   ('lotse0931.nb_laeuft', ('.+', '.+', )),
   ('lotse0931.nb_haelfte', ('.+', )),
   ('vm093b.empf_gesperrt', ('.+', )),
   ('vm093b.empf_05c', ()),
   ('vm093b.empf_1c', ()),
   ('vm093b.empf_lad_grenze', ('.+', '.+', )),
   ('vm093b.empf_entl_grenze', ('.+', )),
   ('vm093b.empf_03c', ()),
   ('vm093b.empf_zu_klein', ()),
   ('vm093i.u_nicht_verb', ()),
   ('vm093i.u_treiber', ()),
   ('vm093i.u_kann_nicht', ('.+', )),
   ('vm093i.u_prog_fehlt', ()),
   ('vm093i.u_wenig_strom', ('.*', )),
   ('c_api_texte.m_kein_akku_zugeordnet_bitte_zuerst_ueber', ()),
   ('vm093i.u_belegt_frei', ('.+', '.+', )),
   ('vm093i.u_belegt', ('.+', )),
   ('c_api_texte.m_unbekannte_aktion', ('.*', )),
   ('c_api_texte.m_geraet_unbekannt', ('.*', )),
   ('vm093k.da_063', ('\\S+', )),
   ('c_api_texte.m_ist_kein_gastakku', ('.+', )),
   ('c_api_texte.m_nummer_ist_schon_vergeben', ('.+', )),
   ('c_api_texte.m_nummer_ist_inzwischen_wieder_vergeben', ('.+', )),
   ('c_api_texte.m_das_passwort_braucht_mindestens_zeichen', ('\\d+', )),
   ('c_api_texte.m_fertig_akku_mah', (KANAL, '\\S+', '\\d+', )),
   ('c_api_texte.m_fertig_akku', (KANAL, '\\S+', )),
   ('c_api_texte.m_fertig_mah', (KANAL, '\\d+', )),
   ('c_api_texte.m_fertig', (KANAL, )),
   ('c_api_texte.m_fehlgeschlagen_akku', (KANAL, '\\S+', )),
   ('c_api_texte.m_fehlgeschlagen', (KANAL, )),
   ('c_api_texte.m_ladelotse_akku_wartet_auf_k_meldung', ('\\S+', '\\S+', '\\d+', )),
   ('c_api_texte.m_ladelotse_akku_wartet_bis_frei_ist', ('\\S+', '.+', )),
   ('c_api_texte.m_ladelotse_ist_frei_akku_kann_jetzt', ('.+', '\\S+', )),
   ('c_api_texte.m_ladelotse_ist_wieder_belegt_akku_wartet', ('.+', '\\S+', )),
   ('c_api_texte.m_ladelotse_gestartet_abweichend_vom_vorschlag', ('.+', '.+', '.*', ), ('zweck', None, None)),
   ('c_api_texte.m_ladelotse_gestartet', ('.+', '.+', ), ('zweck', None)),
   ('c_api_texte.m_fuer_akku_laeuft_gerade_schon_ein', ('\\S+', )),
   ('c_api_texte.m_kein_plan_fuer_akku', ('.+', )),
   ('c_api_texte.m_steuern_ueber_die_schnittstelle_ist_ausgeschaltet', ()),
   ('c_api_texte.m_vorgang_abgebrochen_kanal_gestoppt', ()),
   ('c_api_texte.m_vorgang_abgebrochen', ()),
   ('c_api_texte.m_ladelotse_akku_vorgang_abgebrochen_kanal_gestoppt', ('\\S+', )),
   ('c_api_texte.m_ladelotse_akku_vorgang_abgebrochen_kanal_laeuft', ('\\S+', )),
   ('vm093j.ll_02', ('\\S+', )),
   ('vm093i.u_aufforderung', ('.+', )),
   ('vm093f.ll_wartet_verb', ('\\S+', '.+', '.+', )),
   ('vm093f.ll_verbunden', ('.+', '\\S+', )),
   ('c_api_texte.m_leih_oder_testgeraet_bietet_der_ladelotse', ()),
   ('c_api_texte.m_geraet_unbekannt_2', ()),
   ('c_api_texte.m_recht_geraete_einrichten_fehlt', ()),
   ('c_api_texte.m_merken_muss_eigen_oder_leih_sein', ()),
   ('c_api_texte.m_neues_geraet_als_eigenes_geraet_merken', ('.+', ), None, ' .*'),
   ('c_api_texte.m_leih_testgeraet_vergessen', ('.+', )),
   ('vm093f.ll_fehler', ('\\S+', )),
   ('vm093f.ll_erst_auff', ('\\S+', '.*', )),
   ('vm093f.ll_erst_gesp', ('\\S+', '.*', )),
   ('c_api_texte.m_ladelotse_akku_fertig', ('\\S+', '.+', '.*', ), (None, 'zweck', None)),
   ('vm093j.ll_01', ('.*', ), ('en_roh',)),
]

# Mac-App 0.9.3: Texte der Spannungsprüfung vor dem Start (lotse.spannung_pruefen) – bisher nur deutsch; die Rolle
# „Einfach“ zeigt sie jetzt als Sperrgrund, daher englisch (Dezimalpunkt).
# 0.9.3: texts of the voltage check before the start – previously German only; the role "Simple" now shows them as
# the blocking reason, hence English (decimal point).
_SPANNUNG_SCHLUESSEL = [
   ('vm093i.u_vorher', ('\\S+', )),
   ('vm093i.u_keine_spannung', ()),
   ('c_api_texte.s_spannung_v_ist_fuer_zelle_n', ('\\S+', '\\d+', '.*', '\\S+', '\\d+', )),
   ('c_api_texte.s_spannung_v_ist_fuer_zelle_n_2', ('\\S+', '\\d+', '.*', '\\S+', )),
   ('vm093i.u_li_tief', ('\\S+', )),
   ('vm093i.u_blei_tief', ('\\S+', )),
   ('c_api_texte.s_sehr_niedrige_spannung_v_je_zelle', ('\\S+', )),
   ('c_api_texte.s_sehr_niedrige_spannung_v_je_zelle_2', ('\\S+', )),
   ('vm093i.u_ziemlich_leer', ('\\S+', )),
   ('c_api_texte.s_spannung_v_passt_zu_zelle_n', ('\\S+', '\\d+', '.*', )),
]

_RE_PL_S = re.compile(r"%s|%%")


def _vorlage_regex(de, ausdruecke, anhang=""):
   """Deutsche %s-Vorlage → Regex: Text maskiert, jeder %s als Gruppe mit seinem Ausdruck.
   German %s template → regex: text escaped, each %s as a group with its expression."""
   teile, pos, it = [], 0, iter(ausdruecke)
   for m in _RE_PL_S.finditer(de):
      teile.append(re.escape(de[pos:m.start()]))
      teile.append("%" if m.group(0) == "%%" else "(" + next(it) + ")")
      pos = m.end()
   teile.append(re.escape(de[pos:]))
   return re.compile("^" + "".join(teile) + anhang + "$", re.S)


def _fuellen(vorlage, werte):
   """%s der Reihe nach mit den Werten füllen, %% → %. / fill %s in order with the values, %% → %."""
   it = iter(werte)
   return _RE_PL_S.sub(lambda m: "%" if m.group(0) == "%%" else str(next(it, "")), vorlage)


def _bauen(liste):
   """Musterliste → (Regex aus der deutschen Vorlage, Schlüssel, Umwandler je Platzhalter).
   pattern list → (regex from the German template, key, converter per placeholder)."""
   erg = []
   for e in liste:
      k, ausdruecke = e[0], e[1]
      umw = e[2] if len(e) > 2 and e[2] else (None,) * len(ausdruecke)
      erg.append((_vorlage_regex(T.t(k, "de"), ausdruecke, e[3] if len(e) > 3 else ""), k, umw))
   return erg


_MUSTER = _bauen(_MUSTER_SCHLUESSEL)
_SPANNUNG = _bauen(_SPANNUNG_SCHLUESSEL)


def spannung_en(text):
   """Mac-App 0.9.3: Text der Spannungsprüfung → englisch (Dezimalpunkt); None, wenn kein solcher Text.
   0.9.3: voltage check text → English (decimal point); None if it is not such a text."""
   for rx, k, _u in _SPANNUNG:
      m = rx.match(text)
      if m:
         return re.sub(r"(\d),(\d)", r"\1.\2", _fuellen(T.t(k, "en"), m.groups()))
   return None


def zweck_en(name_de):
   """Zweckname (deutsch) → englisch über lotse.ZWECKE; unbekannt bleibt er deutsch.
   purpose name German → English via lotse.ZWECKE; an unknown name stays German."""
   try:
      from . import lotse as L
      for de, en in L.ZWECKE.values():
         if de == name_de:
            return en
   except Exception:
      _plog.debug("zweck_en: Übersetzung, Rückfall deutsch", exc_info=True)
   return name_de


def einstellen_en(text):
   """„Bitte am Gerät bzw. im Programm einstellen: Akkutyp NiMH, Zellen 4.“ → englisch; None, wenn kein solcher Hinweis.
   settings hint → English; None if the text is not such a hint."""
   kopf = T.t("c_api_texte.einstellen_hinweis", "de").split("{felder}")[0]
   if not text.startswith(kopf):
      return None
   teile = []
   for t in text[len(kopf):].rstrip(".").split(", "):
      for de in sorted(FELDER_EN, key=len, reverse=True):
         if t.startswith(de + " "):
            wert = re.sub(r"(\d),(\d)", r"\1.\2", t[len(de) + 1:])     # 1,000 A → 1.000 A
            teile.append("%s %s" % (FELDER_EN[de], PROGRAMME_EN.get(wert, wert)))
            break
      else:
         teile.append(t)
   return T.t("c_api_texte.einstellen_hinweis", "en", felder=", ".join(teile))


def en(text):
   """Deutschen API-Text ins Englische, sonst unverändert. / German API text to English, otherwise unchanged."""
   if not isinstance(text, str) or not text:
      return text
   if text in FEST:
      return FEST[text]
   e = einstellen_en(text) or spannung_en(text)          # Mac-App 0.9.3: auch Spannungsprüfung / voltage check too
   if e:
      return e
   for rx, k, umw in _MUSTER:
      m = rx.match(text)
      if not m:
         continue
      werte = []
      for w, u in zip(m.groups(), umw):
         if u == "zweck":
            w = zweck_en(w)
         elif u == "en_roh":
            # „Ladelotse: <Text>“ – Rest rekursiv, ohne Kanal-Nachbearbeitung / rest recursively, no channel step
            return _fuellen(T.t(k, "en"), [en(w)])
         werte.append(w)
      return _kanal_en(_fuellen(T.t(k, "en"), werte))
   # DE: Mac-App 0.9.3 (elfter Windows-Test): sonst der gemeinsame Textkatalog (Treiber-Fehlertexte, Antworten des
   #     Dienstes, Einrichtung …) – dieselbe Übersetzung wie im Programmfenster.
   # EN: 0.9.3 (eleventh Windows test): otherwise the shared text catalogue (driver error texts, service answers,
   #     setup …) – the same translation as in the program window.
   try:
      w = T.ueber(text, "en")
   except Exception:
      _plog.debug("en: Übersetzung", exc_info=True)
      w = None
   return w if w is not None else text


def lotse_en(erg):
   """Mac-App 0.9.2: Ergebnis von lotse.bewerten() für englische Antworten übersetzen (an Ort und Stelle): Kanaltitel,
   Programmname, Begründungen, Hinweise, Gründe „ungeeignet“. Vorher kamen „Laden“, „Kanal 3 läuft …“ und „dauert
   etwa … länger“ deutsch bei Webseite und App an.
   0.9.2: translate the result of lotse.bewerten() for English answers (in place): channel title, program name,
   reasons, hints, "unsuitable" reasons. Before, "Laden", "Kanal 3 läuft …" etc. reached web page and app in German."""
   def t(x):
      # DE: einen Text übersetzen, Dezimalkomma → Punkt, „Kanal n“ → „channel n“.
      # EN: translate one text, decimal comma → point, "Kanal n" → "channel n".
      if not isinstance(x, str):
         return x
      x = en(x)
      x = re.sub(r"(\d),(\d)", r"\1.\2", x)                    # 0,95 → 0.95
      return _kanal_ersetzen(x, "c_api_texte.kanal_n", r"\b")
   def kanal(x):
      # DE: einen Kanal-Eintrag an Ort und Stelle übersetzen (Titel, Programmname, Gründe, Hinweise).
      # EN: translate one channel entry in place (title, program name, reasons, hints).
      if not isinstance(x, dict):
         return
      if x.get("titel_en"):
         x["titel"] = x["titel_en"]
      if x.get("programm_name"):
         x["programm_name"] = PROGRAMME_EN.get(x["programm_name"], x["programm_name"])
      if x.get("programm_anzeige_en"):          # Mac-App 0.9.4: neutraler Programmname / neutral program name
         x["programm_anzeige"] = x["programm_anzeige_en"]
      for f in ("gruende_schlechter", "hinweise"):
         if isinstance(x.get(f), list):
            x[f] = [t(y) for y in x[f]]
      if isinstance(x.get("grund"), str):
         x["grund"] = t(x["grund"])
   for f in ("vorschlag", "belegt_besser", "nicht_verbunden_besser"):
      kanal(erg.get(f))
   for f in ("alternativen", "ungeeignet", "alle", "nicht_verbunden"):
      for x in erg.get(f) or []:
         kanal(x)
   return erg


def _kanal_ersetzen(t, k, vorn=""):
   """Kanalangabe des Schlüssels k (Platzhalter {n}) deutsch → englisch. / channel phrase of key k German → English."""
   de, en_ = T.t(k, "de"), T.t(k, "en")
   rx = vorn + re.escape(de).replace(re.escape("{n}"), r"(\d+)")
   return re.sub(rx, lambda m: en_.replace("{n}", m.group(1)), t)


def _kanal_en(t):
   """„ · Kanal 1“ → „ · channel 1“. / channel word in English."""
   return _kanal_ersetzen(t, "c_api_texte.kanal_mitte") if isinstance(t, str) else t


def sprache(accept_language="", parameter="", vorgabe="de"):
   """Sprachcode aus ?lang=/?sprache= oder Accept-Language (erste vorhandene Sprache nach q-Wert); seit 0.9.1 jede
   Sprache mit Ordner texte/<code>/, sonst „de“.
   language code from ?lang=/?sprache= or Accept-Language (first available language by q value); since 0.9.1 any
   language with a folder texte/<code>/, otherwise "de"."""
   vorhanden = T.sprachen()

   def code(tag):
      """Sprachkennung → vorhandener Sprachcode oder None. / language tag → available code or None."""
      tag = str(tag or "").strip().lower()
      if tag.startswith("en"):
         return "en"
      if tag.startswith("de") or tag == "*":
         return "de"
      kurz = re.split(r"[-_]", tag)[0]
      return kurz if kurz in vorhanden else None

   p = str(parameter or "").strip().lower()[:8]
   if p and code(p):
      return code(p)
   beste = []
   for i, teil in enumerate(str(accept_language or "")[:200].split(",")):
      stuecke = teil.strip().split(";")
      tag = stuecke[0].strip().lower()
      q = 1.0
      for s in stuecke[1:]:
         s = s.strip()
         if s.startswith("q="):
            try:
               q = float(s[2:])
            except ValueError:
               q = 0.0
      if tag:
         beste.append((-q, i, tag))
   for _, _, tag in sorted(beste):
      c = code(tag)
      if c:
         return c
   # DE: Mac-App 0.9.3 (zwölfter Windows-Test): ohne Sprachangabe die Programmsprache (vorgabe) statt immer Deutsch.
   # EN: 0.9.3 (twelfth Windows test): without a language the program language (vorgabe) instead of always German.
   return code(vorgabe) or "de"


# DE: Mac-App 0.9.3.1: verschachtelte Antwortteile mit eigenen Textfeldern (akkus/neu, akkus/auswahl: „etikett“ mit
#     „grund“, „druck“ mit „meldung“) – bisher blieben sie deutsch. Nur Textwerte ändern sich, Felder nie.
# EN: 0.9.3.1: nested answer parts with their own text fields (akkus/neu, akkus/auswahl: "etikett" with "grund",
#     "druck" with "meldung") – they used to stay German. Only text values change, never fields.
VERSCHACHTELT = {"etikett": ("grund", "meldung", "hinweis"), "druck": ("meldung", "fehler", "hinweis")}


def antwort_en(d, felder=("meldung", "fehler", "spannung_text", "hinweis")):
   """Text-Felder einer JSON-Antwort übersetzen (oberste Ebene, dazu die Teile aus VERSCHACHTELT).
   translate text fields of a JSON answer (top level plus the parts in VERSCHACHTELT)."""
   if not isinstance(d, dict):
      return d
   d = dict(d)
   for f in felder:
      if isinstance(d.get(f), str):
         d[f] = en(d[f])
   for teil, tf in VERSCHACHTELT.items():
      if isinstance(d.get(teil), dict):
         d[teil] = antwort_en(d[teil], tf)
   if isinstance(d.get("einstellen_hinweis"), str):
      d["einstellen_hinweis"] = en(d["einstellen_hinweis"])
   # Mac-App 0.8.6: Aufforderung „einschalten und verbinden“ / request "switch on and connect"
   if isinstance(d.get("aufforderung"), str) and d.get("aufforderung"):
      d["aufforderung"] = d.get("aufforderung_en") or en(d["aufforderung"])
   return d
