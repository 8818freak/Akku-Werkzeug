# -*- coding: utf-8 -*-
# Mac-App 0.4.0: Menüpunkt „Schnittstellen …“ – Einwilligung, HTTP/Webseite, MQTT/Home Assistant, AGFEO-Hilfe – und
# die Anbindung des Programmfensters an das gemeinsame Zustandsbild (zustand.py).
# Mac app 0.4.0: "Schnittstellen …" menu item and connection of the window to the common snapshot.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime

from PySide6 import QtCore, QtGui, QtWidgets

from . import schnittstellen as S, zustand as Z, mqttdienst as M, texte as T


def _lebt(obj):
   """Mac-App 0.9.3 (B4): True, solange das Qt-Objekt hinter obj noch besteht (shiboken6.isValid).
   0.9.3 (B4): True while the Qt object behind obj still exists (shiboken6.isValid)."""
   try:
      import shiboken6
      return obj is not None and shiboken6.isValid(obj)
   except Exception:
      return False


class _Bote(QtCore.QObject):
   """Führt Funktionen aus anderen Fäden im GUI-Thread aus. / runs functions from other threads in the GUI thread."""
   sig = QtCore.Signal(object)

   def __init__(self):
      super().__init__()
      self.sig.connect(lambda f: f(), QtCore.Qt.QueuedConnection)

   def __call__(self, f):
      self.sig.emit(f)


class Anbindung(object):
   """Zustandsbild des Programmfensters (Timer im GUI-Thread, 1 s) und Schnittstellen-Verwaltung.
   snapshot of the window (GUI-thread timer, 1 s) and interface management."""

   def __init__(self, alc):
      """Zustandsbild, Boten für den GUI-Thread und Ladelotsen-Beobachtung anlegen; nichts startet hier.
         Create the snapshot, the GUI-thread messenger and the charging-pilot watcher; nothing starts here."""
      self.alc = alc
      self.zustand = Z.Zustand()
      self.bote = _Bote()
      self.zustand.befehl = Z.befehl_in_app(alc, self.bote)
      # Mac-App 0.7.0: Ladelotse für die Schnittstellen und Beobachtung der Pläne (Folgeschritte, „frei“-Meldung)
      # 0.7.0: charging pilot for the interfaces and watching the plans (next steps, "free" note)
      from . import lotse as L, lotse_quelle as LQ
      self.zustand.lotse = LQ.AppQuelle(alc, self.bote)
      self.zustand.beobachter.append(
         lambda bild: L.beobachten(bild, lambda: L.aus_app(self.alc),
                                   # Mac-App 0.9.3.1: Partner fertig → beenden und wartenden Plan starten
                                   # 0.9.3.1: partner finished → end it and start the waiting plan
                                   lambda nr, zw, gid, kn: LQ.partner_beenden_und_starten(self.alc, nr, zw, gid, kn))
         if L.einstellungen()["an"] else None)
      self.verwaltung = None
      self.timer = QtCore.QTimer()
      self.timer.timeout.connect(self.aktualisieren)

   def aktualisieren(self):
      """Zustandsbild aus dem Programmfenster neu setzen (jede Sekunde); Fehler nur protokollieren.
         Refresh the snapshot from the window (every second); errors are only logged."""
      try:
         g, k = Z.aus_app(self.alc)
         self.zustand.setzen(g, k)
      except Exception as e:
         import sys
         print(T.t("c_schnittstellendialog.schnittstellen_zustandsbild") % e, file=sys.stderr)

   def starten(self, cfg=None):
      """Schnittstellen (neu) starten – nur mit Einwilligung und mindestens einer eingeschalteten; liefert Meldungen.
         (Re)start the interfaces – only with consent and at least one enabled; returns messages."""
      self.stoppen()
      cfg = cfg or S.laden()
      if not cfg.get("einwilligung") or not (cfg["http"]["an"] or cfg["mqtt"]["an"] or cfg["agfeo_http"]["an"]):
         return []
      self.aktualisieren()
      self.verwaltung = S.Verwaltung(self.zustand, cfg)
      m = self.verwaltung.starten()
      self.timer.start(1000)
      return m

   def stoppen(self):
      """Alle Schnittstellen beenden; vorher ein letztes Zustandsbild setzen.
         Stop all interfaces; a last snapshot is set first."""
      self.timer.stop()
      if self.verwaltung:
         self.aktualisieren()
         self.verwaltung.stoppen()
         self.verwaltung = None

   def text(self):
      return self.verwaltung.zustand_text() if self.verwaltung else T.t("c_schnittstellendialog.alle_schnittstellen_aus")


def einrichten(alc):
   """Menüpunkt im Datei-Menü und Start der eingeschalteten Schnittstellen. / menu item and start."""
   alc.schnittstellen = Anbindung(alc)
   a = QtGui.QAction(T.t("c_schnittstellendialog.schnittstellen_http_mqtt_home_assistant"), alc.ui)
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: __import__("pyalc7t.fenster", fromlist=["x"]).zeigen("schnittstellen", lambda: SchnittstellenDialog(alc, alc.ui)))
   alc.ui.menuFile.insertAction(alc.ui.actionExit, a)
   alc.ui.menuFile.insertSeparator(alc.ui.actionExit)
   try:
      for m in alc.schnittstellen.starten():
         import sys
         print(T.t("c_schnittstellendialog.schnittstellen") % m, file=sys.stderr)
   except Exception as e:
      import sys
      print(T.t("c_schnittstellendialog.schnittstellen_nicht_gestartet") % e, file=sys.stderr)


# Einwilligungstext (HTML-Absatz) steht im Katalog: c_schnittstellendialog.einwilligung_html
# consent text (HTML paragraph) lives in the catalogue


def paare(text, art=str):
   """„a=b, c=d“ → {a: art(b)}; unlesbare Einträge entfallen, auch „;“ trennt.
   "a=b, c=d" → dict; unreadable entries are dropped, ";" also separates."""
   erg = {}
   for t in str(text or "").replace(";", ",").split(","):
      if "=" in t:
         k, v = [x.strip() for x in t.split("=", 1)]
         try:
            if k:
               erg[k] = art(v)
         except ValueError:
            pass
   return erg


def fuehler_text(liste, sprache=None):
   """Mac-App 0.9.4 (Mac-Bedientest): zuletzt gelesene Fühlerwerte für den Reiter Temperaturfühler, mit dem
   Dezimalzeichen der Sprache (Deutsch Komma, Englisch Punkt); leer → „–“.
   0.9.4 (Mac operating test): last read sensor values for the temperature sensor tab, with the decimal mark of the
   language (German comma, English point); empty → "–"."""
   s = sprache or T.sprache()
   return "; ".join(_fuehler_eintrag(x, s) for x in liste) or "–"


def _fuehler_eintrag(x, s):
   """Mac-App 0.9.4: ein Fühler für „Zuletzt gelesen“; veraltet (fehlt) → „fehlt seit …“ statt eines Werts.
   one sensor for "Last read"; stale (fehlt) → "missing since …" instead of a value."""
   if x.get("fehlt") or x.get("temperatur_c") is None:
      seit = str(x.get("zeit") or "–").replace("T", " ")[:16]
      return "%s %s" % (x["id"], T.t("c_fuehler.fehlt_seit", s, zeit=seit))
   return "%s %s °C" % (x["id"], T.Zahl(x["temperatur_c"], 1).text(s))


class SchnittstellenDialog(QtWidgets.QDialog):
   """Einstellungsdialog für alle Schnittstellen (Einwilligung, HTTP, MQTT, AGFEO, Meldungen, Fühler).
      Settings dialog for all interfaces (consent, HTTP, MQTT, AGFEO, notifications, sensors)."""

   def __init__(self, alc, parent=None):
      """Baut die Reiter aus der gespeicherten Konfiguration. / builds the tabs from the stored configuration."""
      super().__init__(parent)
      self.alc = alc
      self.setWindowTitle(T.t("w_einr.r_schnitt"))
      self.cfg = S.laden()
      c = self.cfg
      lay = QtWidgets.QVBoxLayout(self)
      tabs = QtWidgets.QTabWidget()

      # --- Einwilligung / consent
      w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
      t = QtWidgets.QLabel(T.t("c_schnittstellendialog.einwilligung_html")); t.setWordWrap(True); v.addWidget(t)
      self.einw = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.ich_habe_das_gelesen_und"))
      self.einw.setChecked(bool(c.get("einwilligung"))); v.addWidget(self.einw)
      self.status = QtWidgets.QLabel(); self.status.setWordWrap(True); v.addWidget(self.status)
      v.addStretch(); tabs.addTab(w, T.t("c_schnittstellendialog.allgemein"))

      # --- HTTP
      h = c["http"]
      w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
      self.h_an = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.http_json_schnittstelle_und_webseite")); self.h_an.setChecked(h["an"])
      self.h_heim = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.auch_aus_dem_heimnetz_erreichbar")); self.h_heim.setChecked(h["heimnetz"])
      self.h_port = QtWidgets.QSpinBox(); self.h_port.setRange(1024, 65535); self.h_port.setValue(int(h["port"] or 8657))
      self.h_token = QtWidgets.QLineEdit(h["token"]); self.h_token.setMinimumWidth(260)
      neu = QtWidgets.QPushButton(T.t("c_schnittstellendialog.neues_token")); neu.clicked.connect(lambda: self.h_token.setText(S.neues_token()))
      zeile = QtWidgets.QHBoxLayout(); zeile.addWidget(self.h_token); zeile.addWidget(neu)
      self.h_web = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.eingebaute_webseite_anbieten")); self.h_web.setChecked(h["webseite"])
      self.h_steuern = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.start_stopp_ueber_http_erlauben")); self.h_steuern.setChecked(h["steuern"])
      # Mac-App 0.6.0: Recht „drucken“ getrennt / separate right "drucken"
      self.h_drucken = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.etiketten_ueber_http_webseite_drucken"))
      self.h_drucken.setChecked(bool(h.get("drucken", False)))
      # Mac-App 0.8.8: Akkus am Handy/auf der Webseite anlegen (Token-Zugang) / create batteries with the token
      self.h_akkus = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.akkus_und_akkutypen_ueber_http"))
      self.h_akkus.setChecked(bool(h.get("akkus", False)))
      oeffnen = QtWidgets.QPushButton(T.t("c_schnittstellendialog.webseite_im_browser_oeffnen"))
      oeffnen.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl(self._lokale_url())))
      # Mac-App 0.8.5: Benutzeranmeldung (Benutzer und Paßwort, z. B. für die Android-App), ab Werk aus
      # 0.8.5: user sign-in (user and password, e.g. for the Android app), off by default
      self.h_benutzer = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.benutzeranmeldung_benutzer_und_passwort_z"))
      self.h_benutzer.setChecked(bool(h.get("benutzer", False)))
      bknopf = QtWidgets.QPushButton(T.t("c_schnittstellendialog.benutzer")); bknopf.clicked.connect(lambda: BenutzerDialog(self).exec())
      bzeile = QtWidgets.QHBoxLayout(); bzeile.addWidget(self.h_benutzer); bzeile.addWidget(bknopf); bzeile.addStretch()
      for x in (self.h_an, self.h_heim):
         f.addRow(x)
      f.addRow(T.t("c_schnittstellendialog.port"), self.h_port); f.addRow(T.t("c_schnittstellendialog.token"), zeile)
      # Mac-App 0.8.6: Android-App per Codescan verbinden (Zugang wie das Token) / pair the Android app by code
      kz = QtWidgets.QHBoxLayout()
      kk = QtWidgets.QPushButton(T.t("c_schnittstellendialog.handy_per_code_verbinden")); kk.setObjectName("k_koppeln")
      kk.clicked.connect(lambda: kopplung_zeigen(self, ""))
      # Mac-App 0.9.3: „Zugänge und Handys …“ zeigt alle Zugänge (bisher nur per Code gekoppelte)
      # 0.9.3: "accesses and phones …" shows all accesses (so far only phones paired by code)
      kg = QtWidgets.QPushButton(T.t("zugang.knopf")); kg.setObjectName("k_zugaenge")
      kg.setToolTip(T.t("zugang.einleitung")); kg.clicked.connect(lambda: GekoppelteHandys(self).exec())
      kz.addWidget(kk); kz.addWidget(kg); kz.addStretch()
      # Mac-App 0.9.3: Hinweis, daß der Schalter erst nach „Speichern“ wirkt / switch applies only after "Save"
      bhinweis = QtWidgets.QLabel(T.t("zugang.schalter_hinweis")); bhinweis.setObjectName("h_benutzer_hinweis")
      bhinweis.setWordWrap(True); bhinweis.setStyleSheet("color: palette(placeholder-text);")
      f.addRow(self.h_web); f.addRow(self.h_steuern); f.addRow(self.h_drucken); f.addRow(self.h_akkus); f.addRow(bzeile)
      f.addRow(bhinweis); f.addRow(kz); f.addRow(oeffnen)
      self._https_gruppe(f, h)                # Mac-App 0.9.3: HTTPS mit eigenem Zertifikat / HTTPS, own certificate
      # Mac-App 0.9.3: eigene Webadressen mit „kopieren“ und „im Browser öffnen“ / own web addresses
      self.adr_gruppe = QtWidgets.QGroupBox(T.t("webadr.titel")); self.adr_gruppe.setObjectName("h_adressen")
      self._adressen_bauen()
      f.addRow(self.adr_gruppe)
      self._adressen_zeigen()
      tabs.addTab(w, T.t("c_schnittstellendialog.http_webseite"))

      # --- MQTT
      m = c["mqtt"]
      w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
      self.m_an = QtWidgets.QCheckBox(T.t("w_einr.mqtt_an")); self.m_an.setChecked(m["an"]); f.addRow(self.m_an)
      self.m_host = QtWidgets.QLineEdit(m["host"]); self.m_host.setPlaceholderText(T.t("c_schnittstellendialog.z_b_192_168_1"))
      self.m_port = QtWidgets.QSpinBox(); self.m_port.setRange(1, 65535); self.m_port.setValue(int(m["port"] or 1883))
      self.m_user = QtWidgets.QLineEdit(m["benutzer"])
      self.m_pw = QtWidgets.QLineEdit(m["passwort"]); self.m_pw.setEchoMode(QtWidgets.QLineEdit.Password)
      self.m_tls = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.tls_verschluesselt_meist_port_8883")); self.m_tls.setChecked(m["tls"])
      self.m_praefix = QtWidgets.QLineEdit(m["praefix"])
      self.m_ha = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.home_assistant_discovery_senden")); self.m_ha.setChecked(m["ha_discovery"])
      self.m_milli = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.spannung_strom_in_mv_ma")); self.m_milli.setChecked(m["einheiten"] == "milli")
      self.m_steuern = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.start_stopp_ueber_mqtt_erlauben")); self.m_steuern.setChecked(m["steuern"])
      self.m_json = QtWidgets.QLineEdit(m["json_schluessel"])
      f.addRow(T.t("c_schnittstellendialog.broker"), self.m_host); f.addRow(T.t("c_schnittstellendialog.port"), self.m_port); f.addRow(T.t("c_schnittstellendialog.benutzer_2"), self.m_user)
      f.addRow(T.t("c_schnittstellendialog.passwort"), self.m_pw); f.addRow(self.m_tls); f.addRow(T.t("c_schnittstellendialog.topic_praefix"), self.m_praefix); f.addRow(self.m_ha)
      f.addRow(self.m_milli); f.addRow(self.m_steuern); f.addRow(T.t("c_schnittstellendialog.json_schluessel_fuer_befehle"), self.m_json)
      tabs.addTab(w, T.t("c_schnittstellendialog.mqtt_home_assistant"))

      # --- AGFEO
      a = c["agfeo_http"]
      w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
      hinweis = QtWidgets.QLabel(
         T.t("c_schnittstellendialog.agfeo_smarthome_es_5xx_6xx"))
      hinweis.setWordWrap(True); v.addWidget(hinweis)
      self.ag_tab = QtWidgets.QPlainTextEdit(); self.ag_tab.setReadOnly(True); self.ag_tab.setMinimumHeight(160)
      v.addWidget(self.ag_tab)
      kn = QtWidgets.QPushButton(T.t("c_schnittstellendialog.tabelle_kopieren")); kn.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(self.ag_tab.toPlainText()))
      v.addWidget(kn)
      g = QtWidgets.QGroupBox(T.t("c_schnittstellendialog.rueckfallweg_ohne_mqtt_http_eingang"))
      f = QtWidgets.QFormLayout(g)
      self.ag_an = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.meldungen_per_http_an_die")); self.ag_an.setChecked(a["an"])
      self.ag_anlage = QtWidgets.QLineEdit(a["anlage"]); self.ag_anlage.setPlaceholderText(T.t("kosm0931b.beispiel_anlage"))
      self.ag_user = QtWidgets.QLineEdit(a["benutzer"])
      self.ag_pw = QtWidgets.QLineEdit(a["passwort"]); self.ag_pw.setEchoMode(QtWidgets.QLineEdit.Password)
      self.ag_s = []
      f.addRow(self.ag_an); f.addRow(T.t("c_schnittstellendialog.anlage"), self.ag_anlage); f.addRow(T.t("c_schnittstellendialog.benutzer_2"), self.ag_user); f.addRow(T.t("c_schnittstellendialog.passwort"), self.ag_pw)
      for name, key in ((T.t("c_schnittstellendialog.http_sensor_fertig"), "sensor_fertig"), (T.t("c_schnittstellendialog.http_sensor_fehler"), "sensor_fehler"),
                        (T.t("c_schnittstellendialog.http_sensor_laeuft_0_aus"), "sensor_laeuft")):
         sb = QtWidgets.QSpinBox(); sb.setRange(0, 999); sb.setValue(int(a.get(key) or 0)); self.ag_s.append((key, sb))
         f.addRow(name, sb)
      v.addWidget(g)
      tabs.addTab(w, "AGFEO")
      self.m_host.textChanged.connect(self._agfeo_tabelle); self.m_praefix.textChanged.connect(self._agfeo_tabelle)
      self.m_milli.toggled.connect(self._agfeo_tabelle); self.m_steuern.toggled.connect(self._agfeo_tabelle)
      self._agfeo_tabelle()

      # --- Mac-App 0.8.0: Meldungen / notifications
      from . import meldungen as MZ
      mz = c["meldungen"]
      w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
      t = QtWidgets.QLabel(T.t("c_schnittstellendialog.meldungen_fertig_fehlgeschlagen_warnungen_ladelotse"))
      t.setWordWrap(True); v.addWidget(t)
      f = QtWidgets.QFormLayout()
      self.mz_an = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.meldungen_zustellen")); self.mz_an.setChecked(bool(mz["an"])); f.addRow(self.mz_an)
      self.mz_mqtt = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.je_meldungsart_ein_mqtt_topic"))
      self.mz_mqtt.setChecked(bool(mz["mqtt_topics"])); f.addRow(self.mz_mqtt)
      self.mz_weg = QtWidgets.QComboBox()
      for k, txt in (("mqtt", T.t("c_schnittstellendialog.ueber_mqtt_praefix_meldungen_telefon")),
                     ("agfeo", T.t("c_schnittstellendialog.ueber_den_http_eingang_der")), ("aus", "aus")):
         self.mz_weg.addItem(txt, k)
      self.mz_weg.setCurrentIndex(max(0, self.mz_weg.findData(mz["telefon_weg"])))
      f.addRow(T.t("c_schnittstellendialog.weg_zum_systemtelefon"), self.mz_weg)
      self.mz_nst = QtWidgets.QLineEdit(", ".join("%s=%s" % kv for kv in (mz.get("nebenstellen_sensoren") or {}).items()))
      self.mz_nst.setPlaceholderText(T.t("c_schnittstellendialog.z_b_21_11_22"))
      f.addRow(T.t("c_schnittstellendialog.agfeo_sensoren_je_nebenstelle"), self.mz_nst)
      self.mz_dauer = QtWidgets.QSpinBox(); self.mz_dauer.setRange(5, 3600); self.mz_dauer.setSuffix(" s")
      self.mz_dauer.setValue(int(mz.get("telefon_dauer_s") or 60)); f.addRow(T.t("c_schnittstellendialog.meldung_steht_am_telefon"), self.mz_dauer)
      self.mz_hook = QtWidgets.QLineEdit(mz.get("webhook") or "")
      self.mz_hook.setPlaceholderText(T.t("c_schnittstellendialog.z_b_http_192_168"))
      f.addRow(T.t("c_schnittstellendialog.webhook_post_json"), self.mz_hook)
      # Mac-App 0.8.10: Sprache für MQTT-Text und Webhook (text_de/text_en stehen immer beide dabei)
      # 0.8.10: language of MQTT text and webhook (text_de/text_en are always included)
      self.mz_sprache = QtWidgets.QComboBox()
      from . import texte as _T                        # Mac-App 0.9.1: Sprachen aus texte/<code>/ / from folders
      for _code, _name in _T.sprachen_liste(_T.sprache()):
         self.mz_sprache.addItem(_name, _code)
      self.mz_sprache.setCurrentIndex(max(0, self.mz_sprache.findData(mz.get("sprache") or "de")))
      self.mz_sprache.setToolTip(T.t("c_schnittstellendialog.feld_text_in_mqtt_und"))
      f.addRow(T.t("c_schnittstellendialog.sprache_der_meldungstexte"), self.mz_sprache)
      v.addLayout(f)
      g = QtWidgets.QGroupBox(T.t("c_schnittstellendialog.agfeo_http_sensor_je_meldungsart"))
      gf = QtWidgets.QFormLayout(g)
      self.mz_sens = []
      for k, txt in MZ.ARTEN:
         sb = QtWidgets.QSpinBox(); sb.setRange(0, 999); sb.setValue(int((mz.get("agfeo_sensoren") or {}).get(k) or 0))
         self.mz_sens.append((k, sb)); gf.addRow(txt + ":", sb)
      v.addWidget(g); v.addStretch(1)
      tabs.addTab(w, T.t("nav.meldungen"))

      # --- Mac-App 0.8.0: Temperaturfühler / temperature sensors
      fu = c["fuehler"]
      w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
      t = QtWidgets.QLabel(T.t("c_schnittstellendialog.externe_temperaturfuehler_usb_temper_ungetestet"))
      t.setWordWrap(True); f.addRow(t)
      self.fu_an = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.temperaturfuehler_abfragen")); self.fu_an.setChecked(bool(fu["an"])); f.addRow(self.fu_an)
      self.fu_temper = QtWidgets.QCheckBox("USB-TEMPer"); self.fu_temper.setChecked(bool(fu["temper"])); f.addRow(self.fu_temper)
      self.fu_ds = QtWidgets.QCheckBox(T.t("c_schnittstellendialog.ds18b20_1_wire_sys_bus")); self.fu_ds.setChecked(bool(fu["ds18b20"])); f.addRow(self.fu_ds)
      self.fu_topic = QtWidgets.QLineEdit(fu.get("mqtt_topic") or "")
      self.fu_topic.setPlaceholderText(T.t("c_schnittstellendialog.z_b_zigbee2mqtt_werkstatt_temp"))
      f.addRow("MQTT-Topic(s):", self.fu_topic)
      self.fu_grenze = QtWidgets.QDoubleSpinBox(); self.fu_grenze.setRange(0, 120); self.fu_grenze.setSuffix(" °C")
      self.fu_grenze.setSpecialValueText(T.t("c_schnittstellendialog.grenze_keine")); self.fu_grenze.setValue(float(fu.get("grenze_c") or 0))
      f.addRow(T.t("c_schnittstellendialog.warnung_ueber"), self.fu_grenze)
      self.fu_zu = QtWidgets.QLineEdit(", ".join("%s=%s" % kv for kv in (fu.get("zuordnung") or {}).items()))
      self.fu_zu.setPlaceholderText(T.t("c_schnittstellendialog.fuehler_id_geraet_kanal_z"))
      f.addRow(T.t("c_schnittstellendialog.zuordnung_zu_kanaelen"), self.fu_zu)
      self.fu_werte = QtWidgets.QLabel(""); self.fu_werte.setWordWrap(True); f.addRow(T.t("c_schnittstellendialog.zuletzt_gelesen"), self.fu_werte)
      tabs.addTab(w, T.t("w_ausw.fuehler"))
      try:
         from . import fuehler
         self.fu_werte.setText(fuehler_text(fuehler.liste()))
      except Exception:
         _plog.debug("SchnittstellenDialog.__init__: Fühleranzeige", exc_info=True)

      # Mac-App 0.9.4 (Mac-Bedientest): Reiter rollbar, Knöpfe darunter – auf kleinen Schirmen ragte der Dialog
      # (~870 × 952) unten hinaus und Speichern/Schließen waren unerreichbar.
      # 0.9.4: tabs scrollable, buttons below – on small screens the dialog stuck out and the buttons were unreachable.
      from . import fenster as FE
      lay.addWidget(FE.rollbar(tabs), 1)
      kn = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Close)
      kn.accepted.connect(self.speichern); kn.rejected.connect(self.reject)
      lay.addWidget(kn)
      FE.startgroesse(self)          # so groß wie der Inhalt, höchstens 90 % des Schirms / content size, ≤ 90 % of screen
      self._status()

   def _status(self):
      self.status.setText(T.t("c_schnittstellendialog.zustand") % self.alc.schnittstellen.text())

   # ------------------------------------------------------------------ Mac-App 0.9.3: HTTPS
   def _lokale_url(self):
      """Adresse für „Webseite im Browser öffnen“: bei „nur https“ die https-Adresse. / local URL (https only → https)."""
      if self.h_https.isChecked() and self.h_https_modus.currentData() == "nur":
         return "https://127.0.0.1:%d/#token=%s" % (self.h_https_port.value(), self.h_token.text().strip())
      return "http://127.0.0.1:%d/#token=%s" % (self.h_port.value(), self.h_token.text().strip())

   def _https_gruppe(self, f, h):
      """Gruppe „HTTPS“: Schalter, Port, Verbindungsart, Fingerabdruck, Zertifikat erzeugen/neu, CA sichern, Anleitung.
      Nichts wird am System installiert; „Zertifikat sichern …“ schreibt nur die öffentliche CA-Datei.
      "HTTPS" group: switch, port, connection type, fingerprint, create/renew, save CA, guide. Nothing is installed
      into the system; "save certificate" only writes the public CA file."""
      g = QtWidgets.QGroupBox(T.t("https.titel")); g.setObjectName("h_https")
      v = QtWidgets.QFormLayout(g)
      self.h_https = QtWidgets.QCheckBox(T.t("https.schalter")); self.h_https.setObjectName("h_https_an")
      self.h_https.setChecked(bool(h.get("https")))
      hilfe = QtWidgets.QPushButton("?"); hilfe.setObjectName("h_https_hilfe"); hilfe.setFixedWidth(32)
      hilfe.setToolTip(T.t("https.anleitung_knopf")); hilfe.clicked.connect(self._https_anleitung)
      z = QtWidgets.QHBoxLayout(); z.addWidget(self.h_https); z.addWidget(hilfe); z.addStretch()
      v.addRow(z)
      self.h_https_port = QtWidgets.QSpinBox(); self.h_https_port.setRange(1024, 65535)
      self.h_https_port.setValue(int(h.get("https_port") or 8658))
      self.h_https_modus = QtWidgets.QComboBox()
      self.h_https_modus.addItem(T.t("https.modus_beides"), "beides"); self.h_https_modus.addItem(T.t("https.modus_nur"), "nur")
      self.h_https_modus.setCurrentIndex(1 if h.get("nur_https") else 0)
      v.addRow(T.t("https.port"), self.h_https_port); v.addRow(T.t("https.modus"), self.h_https_modus)
      self.h_https_info = QtWidgets.QLabel(); self.h_https_info.setObjectName("h_https_info"); self.h_https_info.setWordWrap(True)
      self.h_https_info.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
      v.addRow(self.h_https_info)
      kz = QtWidgets.QHBoxLayout()
      self.h_https_erzeugen = QtWidgets.QPushButton(); self.h_https_erzeugen.setObjectName("h_https_erzeugen")
      self.h_https_erzeugen.clicked.connect(lambda: self._https_erzeugen(False))
      self.h_https_ca_neu = QtWidgets.QPushButton(T.t("https.ca_neu")); self.h_https_ca_neu.setObjectName("h_https_ca_neu")
      self.h_https_ca_neu.clicked.connect(lambda: self._https_erzeugen(True))
      self.h_https_sichern = QtWidgets.QPushButton(T.t("https.ca_sichern")); self.h_https_sichern.setObjectName("h_https_sichern")
      # Mac-App 0.9.3: ohne das Häkchen-Argument von clicked/triggered (sonst landet False im ersten Parameter)
      # 0.9.3: without the checked argument of clicked/triggered (otherwise False ends up in the first parameter)
      self.h_https_sichern.clicked.connect(lambda *_: self._https_sichern())
      for k in (self.h_https_erzeugen, self.h_https_ca_neu, self.h_https_sichern):
         kz.addWidget(k)
      kz.addStretch(); v.addRow(kz)
      f.addRow(g)
      self._https_zeigen()

   def _https_zeigen(self):
      """Fingerabdruck und Laufzeiten anzeigen. / show fingerprint and validity."""
      from . import zertifikat
      d = zertifikat.zustand()
      if d["vorhanden"]:
         t = [T.t("https.ca_name", name=d["ca_name"], bis=d["ca_bis"][:10]), T.t("https.fingerabdruck"),
              d["fingerabdruck"], "%s %s" % (T.t("https.fingerabdruck_sha1"), d["fingerabdruck_sha1"]),
              T.t("https.vergleichen")]
         if d["server_bis"]:
            t.append(T.t("https.server_bis", bis=d["server_bis"][:10], namen=", ".join(d["namen"] + d["ips"])))
      else:
         t = [T.t("https.kein_zertifikat")]
      self.h_https_info.setText("\n".join(t))
      self.h_https_erzeugen.setText(T.t("https.neu_erzeugen" if d["vorhanden"] else "https.erzeugen"))
      self.h_https_ca_neu.setEnabled(d["vorhanden"]); self.h_https_sichern.setEnabled(d["vorhanden"])

   def _https_erzeugen(self, alles, frage=True):
      """Serverzertifikat (bzw. mit alles=True auch die CA, nach Rückfrage) neu erzeugen; läuft HTTPS, gilt das neue
      Zertifikat nach dem Neustart der Schnittstelle (Speichern). / create a new server certificate (or CA)."""
      from . import zertifikat
      if alles and frage and QtWidgets.QMessageBox.question(self, T.t("https.titel"), T.t("https.ca_neu_frage")) \
            != QtWidgets.QMessageBox.Yes:
         return False
      if alles:
         zertifikat.neu_erzeugen_alles()
      else:
         zertifikat.sicherstellen(erzwingen=zertifikat.vorhanden())
      self._https_zeigen()
      self.status.setText(T.t("https.ca_neu_fertig" if alles else "https.neu_erzeugt"))
      return True

   def _https_sichern(self, pfad=None):
      """CA-Zertifikat (öffentlich) als Datei sichern, zum Weitergeben an andere Geräte. / save the public CA file."""
      from . import zertifikat
      pem = zertifikat.ca_pem()
      if not pem:
         return ""
      if pfad is None:
         import os
         pfad, _ = QtWidgets.QFileDialog.getSaveFileName(self, T.t("https.ca_sichern"),
                                                         os.path.expanduser("~/Akku-Werkzeug-CA.crt"),
                                                         T.t("c_schnittstellendialog.zertifikat_crt_pem"))
      if not pfad:
         return ""
      with open(pfad, "w", encoding="ascii", newline="\n") as d:
         d.write(pem)
      self.status.setText(T.t("https.gesichert", pfad=pfad))
      return pfad

   def _https_anleitung(self):
      """Anleitung zum Vertrauen (nur Text, nichts wird ausgeführt). / guide to trust (text only, nothing is run)."""
      text = "\n\n".join([T.t("https.einleitung")] + [T.t("https." + k) for k in
                           ("anl_mac", "anl_windows", "anl_android", "anl_ios", "anl_firefox", "anl_danach")])
      d = QtWidgets.QDialog(self); d.setObjectName("https_anleitung"); d.setWindowTitle(T.t("https.anleitung_titel"))
      lay = QtWidgets.QVBoxLayout(d)
      tx = QtWidgets.QPlainTextEdit(text); tx.setReadOnly(True); tx.setMinimumSize(560, 420); lay.addWidget(tx)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close); bb.rejected.connect(d.reject); lay.addWidget(bb)
      d.setAttribute(QtCore.Qt.WA_DeleteOnClose)
      d.show()
      self._anleitung = d
      return d

   def _adressen_bauen(self):
      """Mac-App 0.9.3 (B4): feste Anordnung der Adreßgruppe, einmal gebaut. Beim Aktualisieren werden nur Texte gesetzt
      und Zeilen ein-/ausgeblendet – nie Widgets gelöscht oder umgehängt (kein setParent(None)/deleteLater, keine
      Lambdas mit self je Zeile). Fehlen Zeilen, kommen welche dazu; sie bleiben bis zum Schließen des Fensters.
      0.9.3 (B4): fixed layout of the address group, built once. Updates only set texts and show/hide rows – widgets
      are never deleted or re-parented (no setParent(None)/deleteLater, no per-row lambdas holding self). Missing
      rows are added and stay until the window closes."""
      v = QtWidgets.QVBoxLayout(self.adr_gruppe)
      self.adr_aus = QtWidgets.QLabel(T.t("webadr.aus")); self.adr_aus.setWordWrap(True)
      self.adr_aus.setObjectName("adr_aus"); v.addWidget(self.adr_aus)
      self.adr_lay = QtWidgets.QGridLayout(); v.addLayout(self.adr_lay)
      self.adr_hinweis = QtWidgets.QLabel(); self.adr_hinweis.setWordWrap(True)
      self.adr_hinweis.setObjectName("adr_hinweis"); v.addWidget(self.adr_hinweis)
      self.adr_fuss = QtWidgets.QLabel(); self.adr_fuss.setWordWrap(True); self.adr_fuss.setObjectName("adr_fuss")
      self.adr_fuss.setStyleSheet("color: palette(placeholder-text);"); v.addWidget(self.adr_fuss)
      self._adr_zeilen = []                   # [(Beschriftung, kopieren, öffnen)] / [(label, copy, open)]
      self.adressen = []

   def _adr_zeile(self, i):
      """Zeile i der Adreßtabelle (bei Bedarf neu angelegt, nie gelöscht). Die Knöpfe rufen gebundene Methoden mit
      der Zeilennummer; die Adresse wird erst beim Klick aus self.adressen gelesen.
      row i of the address table (created when needed, never deleted). The buttons call bound methods with the row
      number; the address is read from self.adressen only when clicked."""
      import functools
      while len(self._adr_zeilen) <= i:
         n = len(self._adr_zeilen)
         l = QtWidgets.QLabel(); l.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); l.setObjectName("adr_url")
         k = QtWidgets.QPushButton(T.t("webadr.kopieren")); k.setObjectName("adr_kopieren")
         k.clicked.connect(functools.partial(self._adr_kopieren_nr, n))
         o = QtWidgets.QPushButton(T.t("webadr.oeffnen")); o.setObjectName("adr_oeffnen")
         o.clicked.connect(functools.partial(self._adr_oeffnen_nr, n))
         self.adr_lay.addWidget(l, n, 0); self.adr_lay.addWidget(k, n, 1); self.adr_lay.addWidget(o, n, 2)
         self._adr_zeilen.append((l, k, o))
      return self._adr_zeilen[i]

   def _adr_url(self, nr):
      """Adresse der Zeile nr oder "". / address of row nr or ""."""
      return self.adressen[nr] if 0 <= nr < len(self.adressen) else ""

   def _adr_kopieren_nr(self, nr, *_a):
      """Knopf „kopieren“ der Zeile nr. / "copy" button of row nr."""
      u = self._adr_url(nr)
      if u:
         self._adresse_kopieren(u)

   def _adr_oeffnen_nr(self, nr, *_a):
      """Knopf „im Browser öffnen“ der Zeile nr (öffnet nur auf Knopfdruck). / "open in browser" of row nr."""
      u = self._adr_url(nr)
      if u:
         QtGui.QDesktopServices.openUrl(QtCore.QUrl(u))

   def adressknoepfe(self, art):
      """Sichtbare Knöpfe einer Art („adr_kopieren“/„adr_oeffnen“) in Zeilenfolge – für Tests und Bedienhilfen.
      visible buttons of one kind in row order – for tests and accessibility helpers."""
      j = 1 if art == "adr_kopieren" else 2
      return [z[j] for z in self._adr_zeilen[:len(self.adressen)]]

   def _adressen_zeigen(self, adr=None):
      """Mac-App 0.9.3: Adressen der Webseite nach den GESPEICHERTEN Einstellungen (gemeinsame Funktion
      kopplung.webadressen); je Adresse „kopieren“ und „im Browser öffnen“ (öffnet nur auf Knopfdruck). Setzt nur
      Texte in der festen Anordnung (B4).
      0.9.3: web page addresses after the SAVED settings (shared function); per address "copy" and "open in browser"
      (opens only when the button is pressed). Only sets texts in the fixed layout (B4)."""
      from . import kopplung
      h = self.cfg["http"]
      wa = kopplung.webadressen(h, adr)
      self.adressen = list(wa["adressen"])
      self.adr_aus.setVisible(not h.get("an"))
      for i, url in enumerate(self.adressen):
         l, k, o = self._adr_zeile(i)
         l.setText(url)
         for w_ in (l, k, o):
            w_.setVisible(True)
      for l, k, o in self._adr_zeilen[len(self.adressen):]:
         l.setText("")
         for w_ in (l, k, o):
            w_.setVisible(False)
      if wa["nur_lokal"]:
         self.adr_hinweis.setText(T.t("webadr.nur_lokal")); self.adr_hinweis.setVisible(True)
      elif len(wa["adressen"]) <= 1:
         self.adr_hinweis.setText(T.t("webadr.keine")); self.adr_hinweis.setVisible(True)
      else:
         self.adr_hinweis.setText(""); self.adr_hinweis.setVisible(False)
      self.adr_fuss.setText(T.t("webadr.gespeichert_gilt", port=wa["port"]))

   def _adresse_kopieren(self, url):
      QtWidgets.QApplication.clipboard().setText(url)
      self.status.setText(T.t("webadr.kopiert", adresse=url))

   def _agfeo_tabelle(self):
      """Zeigt die MQTT-Topic-Tabelle für die AGFEO-Einrichtung mit den aktuellen Geräten.
         Shows the MQTT topic table for the AGFEO setup with the current devices."""
      g, _k = Z.aus_app(self.alc, mit_kurven=False)
      z = M.agfeo_tabelle(
         dict(geraete=g), self.m_praefix.text().strip() or "akkuwerkzeug", self.m_host.text().strip() or "<Broker>",
         self.m_milli.isChecked(), self.m_steuern.isChecked(), T.sprache())   # 0.9.3.1: Programmsprache / language
      self.ag_tab.setPlainText(M.agfeo_text(z, self.m_praefix.text().strip() or "akkuwerkzeug", T.sprache()))

   def _sammeln(self):
      """Formularwerte in eine frisch geladene Konfiguration übernehmen; das Einwilligungsdatum bleibt erhalten.
         Copy the form values into a freshly loaded configuration; the consent date is kept."""
      c = S.laden()
      c["einwilligung"] = (c.get("einwilligung") or datetime.date.today().isoformat()) if self.einw.isChecked() else ""
      c["http"].update(an=self.h_an.isChecked(), heimnetz=self.h_heim.isChecked(), port=self.h_port.value(),
                       token=self.h_token.text().strip(), webseite=self.h_web.isChecked(), steuern=self.h_steuern.isChecked(),
                       drucken=self.h_drucken.isChecked(), benutzer=self.h_benutzer.isChecked(),
                       akkus=self.h_akkus.isChecked(),
                       # Mac-App 0.9.3: HTTPS / HTTPS
                       https=self.h_https.isChecked(), https_port=self.h_https_port.value(),
                       nur_https=self.h_https_modus.currentData() == "nur")
      c["mqtt"].update(an=self.m_an.isChecked(), host=self.m_host.text().strip(), port=self.m_port.value(),
                       benutzer=self.m_user.text(), passwort=self.m_pw.text(), tls=self.m_tls.isChecked(),
                       praefix=self.m_praefix.text().strip(), ha_discovery=self.m_ha.isChecked(),
                       einheiten="milli" if self.m_milli.isChecked() else "si", steuern=self.m_steuern.isChecked(),
                       json_schluessel=self.m_json.text().strip() or "value")
      c["agfeo_http"].update(an=self.ag_an.isChecked(), anlage=self.ag_anlage.text().strip(), benutzer=self.ag_user.text(),
                             passwort=self.ag_pw.text(), **{k: sb.value() for k, sb in self.ag_s})
      c["meldungen"].update(an=self.mz_an.isChecked(), mqtt_topics=self.mz_mqtt.isChecked(),
                            telefon_weg=self.mz_weg.currentData(), telefon_dauer_s=self.mz_dauer.value(),
                            webhook=self.mz_hook.text().strip(), sprache=self.mz_sprache.currentData() or "de",
                            nebenstellen_sensoren=paare(self.mz_nst.text(), int),
                            agfeo_sensoren={k: sb.value() for k, sb in self.mz_sens})
      c["fuehler"].update(an=self.fu_an.isChecked(), temper=self.fu_temper.isChecked(), ds18b20=self.fu_ds.isChecked(),
                          mqtt_topic=self.fu_topic.text().strip(), grenze_c=self.fu_grenze.value(),
                          zuordnung=paare(self.fu_zu.text(), str))
      return c

   def speichern(self):
      """Prüfen, speichern und neu starten. Zu kurzes Token wird ersetzt; ohne Einwilligung bleibt alles aus;
         Heimnetz-Freigabe nur nach eigener Rückfrage.
         Check, save and restart. A too short token is replaced; without consent everything stays off; opening to
         the home network only after a separate confirmation."""
      c = self._sammeln()
      if c["http"]["an"] and len(c["http"]["token"]) < 12:
         c["http"]["token"] = S.neues_token(); self.h_token.setText(c["http"]["token"])
      fehler = [x for x in S.pruefen(c)]
      if (c["http"]["an"] or c["mqtt"]["an"] or c["agfeo_http"]["an"] or c["meldungen"]["an"] or c["fuehler"]["an"]) \
            and not c["einwilligung"]:
         QtWidgets.QMessageBox.information(self, T.t("w_einr.r_schnitt"), T.t("c_schnittstellendialog.bitte_zuerst_unter_allgemein_die"))
         return
      if fehler:
         QtWidgets.QMessageBox.warning(self, T.t("w_einr.r_schnitt"), "\n".join(fehler))
         return
      if c["http"]["heimnetz"] and c["http"]["an"] and not self.cfg["http"].get("heimnetz"):
         if QtWidgets.QMessageBox.question(self, T.t("c_schnittstellendialog.heimnetz"), T.t("c_schnittstellendialog.die_http_schnittstelle_wird_fuer")) \
               != QtWidgets.QMessageBox.Yes:
            return
      # Mac-App 0.9.3: „nur https“ neu → Rückfrage (Adressen ändern sich, ältere App-Fassungen verbinden nicht)
      # 0.9.3: newly "https only" → question (addresses change, older app versions do not connect)
      if c["http"]["an"] and c["http"].get("https") and c["http"].get("nur_https") and not (
            self.cfg["http"].get("https") and self.cfg["http"].get("nur_https")):
         if QtWidgets.QMessageBox.question(self, T.t("https.titel"), T.t("https.nur_https_frage",
                                           port=c["http"]["https_port"])) != QtWidgets.QMessageBox.Yes:
            return
      if c["http"]["an"] and c["http"].get("benutzer") and not self.cfg["http"].get("benutzer"):
         from . import konto as K
         if not K.Konto(K.app_konto_pfad()).hat_passwort():
            QtWidgets.QMessageBox.information(self, T.t("c_schnittstellendialog.benutzeranmeldung"), T.t("c_schnittstellendialog.es_gibt_noch_keinen_benutzer"))
      # Mac-App 0.9.3: Benutzeranmeldung ausgeschaltet → Paßwort-Sitzungen beenden (Gekoppelte ruhen)
      # 0.9.3: user sign-in switched off → end password sessions (paired phones stay dormant)
      beendet = 0
      if self.cfg["http"].get("benutzer") and not c["http"].get("benutzer"):
         import os
         from . import konto as K
         ko = getattr(getattr(self.alc.schnittstellen, "verwaltung", None), "konto_obj", None)
         if ko is None and os.path.isfile(K.app_konto_pfad()):
            ko = K.Konto(K.app_konto_pfad())
         beendet = S.benutzeranmeldung_umstellen(self.cfg["http"], c["http"], ko)
      S.speichern(c)
      self.cfg = c
      m = self.alc.schnittstellen.starten(c)
      if beendet:
         m = list(m) + [T.t("zugang.sitzungen_beendet", n=beendet)]
      self._status()
      self._adressen_zeigen()
      self._https_zeigen()                     # Mac-App 0.9.3: Zertifikat entsteht beim Start / created at start
      if m:
         self._meldung_zeigen("\n".join(m))

   def _meldung_zeigen(self, text):
      """Mac-App 0.9.3 (B4): Ergebnis des (Neu-)Starts als nicht blockierendes Meldungsfenster (Kind dieses Fensters,
      wird mit ihm abgebaut) – keine verschachtelte Ereignisschleife direkt nach dem Start des Webservers.
      0.9.3 (B4): result of the (re)start as a non-blocking message box (child of this window, destroyed with it) –
      no nested event loop right after the web server started."""
      alt = getattr(self, "_meldung", None)
      if alt is not None and _lebt(alt):
         alt.close()
      b = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Information, T.t("w_einr.r_schnitt"), text,
                                QtWidgets.QMessageBox.Ok, self)
      b.setObjectName("schnittstellen_meldung")
      b.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
      self._meldung = b
      b.open()

   def done(self, r):
      """Mac-App 0.9.3 (B4): beim Schließen Meldungsfenster schließen und die Signale der Adreßknöpfe trennen, damit
      nach dem Schließen nichts mehr in dieses Fenster zurückruft; dann wie gewohnt schließen.
      0.9.3 (B4): on close, close the message box and disconnect the address buttons, so nothing calls back into this
      window after it closed; then close as usual."""
      self._zu = True
      m = getattr(self, "_meldung", None)
      if m is not None and _lebt(m):
         m.close()
      self._meldung = None
      for z in getattr(self, "_adr_zeilen", []):
         for knopf in z[1:]:
            try:
               if _lebt(knopf):
                  knopf.clicked.disconnect()
            except (RuntimeError, TypeError):
               pass
      super().done(r)


class BenutzerDialog(QtWidgets.QDialog):
   """Mac-App 0.8.5: Benutzer der Anmeldung im Programm anlegen, Paßwort setzen, löschen, überall abmelden.
   Dieselbe Kontodatei (Konto.json im Datenordner) liest auch die Meldungs-Zustellung; Profil, Handys und Ruhezeit
   pflegt jeder Benutzer selbst auf der Webseite /konto bzw. in der Android-App.
   0.8.5: create users, set password, delete, sign out everywhere. Same account file as the notification delivery;
   profile, phones and quiet time are set by each user on /konto or in the Android app."""

   def __init__(self, parent=None):
      """Liste der Benutzer und Knöpfe für Anlegen, Paßwort, Rolle, Löschen, Abmelden und Koppeln.
         List of users and buttons for create, password, role, delete, sign out and pairing."""
      super().__init__(parent)
      from . import konto as K
      self.K = K
      # Läuft die Schnittstelle schon mit Konto, dasselbe Objekt nehmen – zwei Objekte auf einer Datei würden sich
      # gegenseitig überschreiben. / use the live account object if the interface runs – two objects would clash.
      anb = getattr(getattr(parent, "alc", None), "schnittstellen", None)
      self.verwaltung = getattr(anb, "verwaltung", None)
      self.anbindung = anb
      self.live = getattr(self.verwaltung, "konto_obj", None)
      self.geaendert = False
      self.konto = self.live or K.Konto(K.app_konto_pfad())
      self.setWindowTitle(T.t("c_schnittstellendialog.benutzer_der_anmeldung"))
      v = QtWidgets.QVBoxLayout(self)
      # Mac-App 0.9.3: mit der Rolle „Einfach“ (Text aus dem Katalog) / with the role "Simple" (catalogue text)
      v.addWidget(QtWidgets.QLabel(T.t("einfach.rollen_desktop")))
      v.itemAt(0).widget().setWordWrap(True)
      # Mac-App 0.9.3: sagen, was sofort wirkt und was erst nach „Speichern“ / say what applies at once and what later
      h = QtWidgets.QLabel(T.t("zugang.benutzer_hinweis")); h.setObjectName("b_hinweis"); h.setWordWrap(True)
      v.addWidget(h)
      self.regeln = QtWidgets.QLabel(""); self.regeln.setObjectName("b_regeln"); self.regeln.setWordWrap(True)
      v.addWidget(self.regeln)
      self.liste = QtWidgets.QListWidget(); v.addWidget(self.liste)
      z = QtWidgets.QHBoxLayout()
      for text, fn in ((T.t("c_schnittstellendialog.anlegen"), self.anlegen), (T.t("webg.passwort_knopf"), self.passwort), (T.t("c_schnittstellendialog.rolle"), self.rolle),
                       (T.t("knopf.loeschen"), self.loeschen), (T.t("w_konto.ueberall_abmelden"), self.abmelden)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); z.addWidget(b)
      v.addLayout(z)
      # Mac-App 0.8.6: Handy für den gewählten Benutzer per Code koppeln / pair a phone for the selected user
      z2 = QtWidgets.QHBoxLayout()
      b = QtWidgets.QPushButton(T.t("c_schnittstellendialog.handy_per_code_koppeln")); b.setObjectName("b_koppeln"); b.clicked.connect(self.koppeln)
      z2.addWidget(b)
      # Mac-App 0.9.3: „Zugänge und Handys …“ (bisher „Gekoppelte Handys …“) und Paßwortregeln
      # 0.9.3: "accesses and phones …" (formerly "paired phones …") and password rules
      b = QtWidgets.QPushButton(T.t("zugang.knopf")); b.setObjectName("b_zugaenge")
      b.clicked.connect(lambda: GekoppelteHandys(self, self.konto).exec())
      z2.addWidget(b)
      b = QtWidgets.QPushButton(T.t("pw.regeln_knopf")); b.setObjectName("b_pwregeln"); b.clicked.connect(self.pwregeln)
      z2.addWidget(b); z2.addStretch(); v.addLayout(z2)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close); bb.rejected.connect(self.reject)
      v.addWidget(bb)
      self.laden()

   def laden(self):
      """Benutzerliste neu füllen (ohne laufende Schnittstelle die Datei frisch lesen).
         Refill the user list (without a running interface the file is read fresh)."""
      if self.live is None:
         self.konto = self.K.Konto(self.K.app_konto_pfad())  # frisch lesen / read fresh
      self.regeln.setText(self.K.regeln_text(self.konto.richtlinie(), T.sprache()))
      self.liste.clear()
      for b in self.konto.benutzer_liste(T.sprache()):           # Mac-App 0.9.3: Rollenname übersetzt / translated
         it = QtWidgets.QListWidgetItem("%s – %s%s" % (b["name"], b["rolle_text"], "" if b["aktiv"] else T.t("c_schnittstellendialog.gesperrt")))
         it.setData(QtCore.Qt.UserRole, b["name"])
         self.liste.addItem(it)

   def _gewaehlt(self):
      it = self.liste.currentItem()
      return it.data(QtCore.Qt.UserRole) if it else None

   def _fehler(self, x):
      QtWidgets.QMessageBox.warning(self, T.t("begriffe.benutzer"), str(x))

   def _rolle_waehlen(self, vorgabe="bediener"):
      """Rolle per Auswahlliste; liefert den Schlüssel oder None. / role via a choice list; returns the key or None."""
      # Mac-App 0.9.3: „Einfach“ mit Erklärtext unter der Frage / "Simple" with an explanation under the question
      # Mac-App 0.9.3: alle Rollennamen aus dem Katalog (englische Oberfläche englisch) / all role names translated
      namen = list(self.K.rollen_namen(T.sprache()).items())
      texte = [t for _, t in namen]
      i = next((n for n, (k, _) in enumerate(namen) if k == vorgabe), 0)
      t, ok = QtWidgets.QInputDialog.getItem(self, T.t("w_konto.rolle"), T.t("einfach.rolle_waehlen") + "\n\n" +
                                             T.t("einfach.rolle_erklaerung"), texte, i, False)
      return next((k for k, tt in namen if tt == t), None) if ok else None

   def _pw_fragen(self, titel):
      """Paßwort zweimal abfragen → (paßwort, trotzdem) oder None bei Abbruch. Mac-App 0.9.3: Regeln stehen vor der
         Eingabe, Live-Hinweis, Ablehnung mit Grund bei offenem Fenster, Empfehlung nur mit Rückfrage.
         Ask for the password twice → (password, anyway) or None on cancel. 0.9.3: rules shown before input, live
         hint, refusal with reason while the window stays open, recommendation only with a question."""
      from . import passwortdialog
      return passwortdialog.fragen(self, titel, self.konto.richtlinie())

   def pwregeln(self):
      """Mac-App 0.9.3: Paßwortregeln einstellen (gilt sofort für neue Paßwörter). / set the password rules."""
      from . import passwortdialog
      if passwortdialog.richtlinie_einstellen(self, self.konto) is not None:
         self.laden()

   def anlegen(self):
      """Benutzer anlegen; der erste wird immer Verwalter und schließt die Einrichtung ab.
         Create a user; the first one always becomes administrator and completes the setup."""
      erst = not self.konto.hat_passwort()
      name, ok = QtWidgets.QInputDialog.getText(self, T.t("c_schnittstellendialog.benutzer_anlegen"), T.t("c_schnittstellendialog.benutzername"))
      if not ok or not name.strip():
         return
      rolle = "verwalter" if erst else self._rolle_waehlen()
      if rolle is None:
         return
      erg = self._pw_fragen(T.t("c_schnittstellendialog.benutzer_anlegen"))
      if erg is None:
         return
      pw, trotzdem = erg
      try:
         self.konto.benutzer_anlegen(name.strip(), pw, rolle, trotzdem=trotzdem)
         if erst:
            self.konto.einrichtung_abschliessen()
      except ValueError as x:
         return self._fehler(x)
      self.geaendert = True
      self.laden()

   def done(self, r):
      # Erster Benutzer bei laufender Schnittstelle ohne Konto: neu starten, damit die Anmeldung greift.
      # first user while the interface runs without an account: restart so sign-in takes effect.
      if self.geaendert and self.live is None and self.verwaltung is not None and self.anbindung is not None:
         try:
            self.anbindung.starten(S.laden())
         except Exception:
            _plog.exception("BenutzerDialog.done: Schnittstellen starten nach dem Dialog nicht neu, ohne Meldung")
      super().done(r)

   def passwort(self):
      """Neues Paßwort für den gewählten Benutzer. / new password for the selected user."""
      n = self._gewaehlt()
      if not n:
         return
      erg = self._pw_fragen(T.t("c_schnittstellendialog.passwort_fuer") % n)
      if erg is None:
         return
      pw, trotzdem = erg
      try:
         self.konto.benutzer_aendern(n, None, None, None, pw, trotzdem=trotzdem)
      except ValueError as x:
         return self._fehler(x)
      self.laden()

   def rolle(self):
      """Rolle des gewählten Benutzers ändern. / change the role of the selected user."""
      n = self._gewaehlt()
      if not n:
         return
      r = self._rolle_waehlen((self.konto.oeffentlich(n) or {}).get("rolle", "bediener"))
      if r is None:
         return
      try:
         self.konto.benutzer_aendern(n, r, None, None, None)
      except ValueError as x:
         return self._fehler(x)
      self.laden()

   def loeschen(self):
      """Gewählten Benutzer nach Rückfrage löschen. / delete the selected user after confirmation."""
      n = self._gewaehlt()
      if not n or QtWidgets.QMessageBox.question(self, T.t("begriffe.benutzer"), T.t("c_schnittstellendialog.benutzer_loeschen") % n) != \
            QtWidgets.QMessageBox.Yes:
         return
      try:
         self.konto.benutzer_loeschen(n)
      except ValueError as x:
         return self._fehler(x)
      self.laden()

   def koppeln(self):
      """Kopplungscode für den gewählten Benutzer zeigen (nur bei laufender Benutzeranmeldung).
         Show a pairing code for the selected user (only while user sign-in is running)."""
      n = self._gewaehlt()
      if not n:
         return self._fehler(T.t("c_schnittstellendialog.bitte_zuerst_einen_benutzer_waehlen"))
      if self.live is None:
         return self._fehler(T.t("c_schnittstellendialog.die_benutzeranmeldung_laeuft_noch_nicht"))
      kopplung_zeigen(self, n)

   def abmelden(self):
      """Alle Sitzungen des gewählten Benutzers beenden. Mac-App 0.9.2: ohne Auswahl werden ALLE Benutzer erst nach
         Rückfrage abgemeldet (bisher ohne Rückfrage).
         End all sessions of the selected user. Mac app 0.9.2: with no selection ALL users are signed out only after
         confirmation (so far without)."""
      n = self._gewaehlt()
      if n is None:
         a = QtWidgets.QMessageBox.question(
            self, T.t("begriffe.benutzer"), T.t("c_schnittstellendialog.kein_benutzer_gewaehlt_alle_benutzer"),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
         if a != QtWidgets.QMessageBox.Yes:
            return
      k = self.konto.alle_abmelden(n)
      QtWidgets.QMessageBox.information(self, T.t("begriffe.benutzer"), T.t("c_schnittstellendialog.sitzungen_beendet") % k)


# --------------------------------------------------------------------------- Mac-App 0.8.6: Koppeln per Code
def _http_laeuft(w):
   """(port, grund) des laufenden HTTP-Dienstes im Programm. / port of the running HTTP service, or reason."""
   from . import kopplung
   ok, grund = kopplung.verfuegbar(S.laden()["http"])
   if not ok:
      return 0, grund
   p = w
   while p is not None and getattr(p, "alc", None) is None:
      p = p.parent()
   anb = getattr(getattr(p, "alc", None), "schnittstellen", None)
   http = getattr(getattr(anb, "verwaltung", None), "http", None)
   port = http.port() if http is not None else 0
   if not port:
      return 0, T.t("c_schnittstellendialog.die_http_schnittstelle_laeuft_gerade")
   # Mac-App 0.9.3: (http-Port, https-Port, Pin) statt nur des Ports / ports and pin instead of the port only
   from . import httpdienst
   return httpdienst.kopplung_angaben(http), ""


class KopplungAnzeige(QtWidgets.QDialog):
   """Zeigt einen Einmal-Kopplungscode als DataMatrix mit Restzeit. / shows a one-time pairing code with countdown."""

   def __init__(self, k, parent=None):
      """Zeichnet den Code als DataMatrix-Bild und startet die Sekunden-Uhr für die Restzeit.
         Draws the code as a DataMatrix image and starts the one-second clock for the remaining time."""
      super().__init__(parent)
      from . import datamatrix_mini
      self.setObjectName("kopplung_anzeige")
      self.setWindowTitle(T.t("w_konto.handy_code"))
      self.k = k
      v = QtWidgets.QVBoxLayout(self)
      m = datamatrix_mini.matrix(k["inhalt"])
      modul, rand = 8, 2
      n = (len(m) + 2 * rand) * modul
      bild = QtGui.QImage(n, n, QtGui.QImage.Format_RGB32); bild.fill(QtGui.QColor("white"))
      p = QtGui.QPainter(bild)
      for y, zeile in enumerate(m):
         for x, d in enumerate(zeile):
            if d:
               p.fillRect((x + rand) * modul, (y + rand) * modul, modul, modul, QtGui.QColor("black"))
      p.end()
      self.bild = QtWidgets.QLabel(); self.bild.setPixmap(QtGui.QPixmap.fromImage(bild))
      self.bild.setAlignment(QtCore.Qt.AlignCenter); v.addWidget(self.bild)
      wer = (T.t("c_schnittstellendialog.fuer_benutzer") % k["benutzer"]) if k["benutzer"] else T.t("c_schnittstellendialog.zugang_wie_mit_dem_token")
      t = QtWidgets.QLabel(T.t("c_schnittstellendialog.in_der_android_app_unter") % (wer, ", ".join(k["adressen"]) or "–", k["port"]) +
                           ((T.t("c_schnittstellendialog.https_port") % k["https_port"]) if k.get("https_port") else ""))
      t.setWordWrap(True); v.addWidget(t)
      self.rest = QtWidgets.QLabel(); v.addWidget(self.rest)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close); bb.rejected.connect(self.reject)
      v.addWidget(bb)
      import time
      self.ende = time.time() + k["gueltig_s"]
      self.uhr = QtCore.QTimer(self); self.uhr.timeout.connect(self._takt); self.uhr.start(1000)
      self._takt()

   def _takt(self):
      """Restzeit anzeigen; nach Ablauf wird das Bild gelöscht, damit niemand einen alten Code scannt.
         Show the remaining time; when it expires the image is cleared so nobody scans an old code."""
      import time
      r = int(self.ende - time.time())
      if r <= 0:
         self.uhr.stop()
         self.bild.clear()
         self.rest.setText(T.t("c_schnittstellendialog.abgelaufen_bitte_einen_neuen_code"))
      else:
         self.rest.setText(T.t("c_schnittstellendialog.noch_min_gueltig") % (r // 60, r % 60))


def kopplung_zeigen(w, benutzer):
   """Code erzeugen und anzeigen (benutzer "" = Zugang wie das Token). / create and show a code."""
   from . import kopplung
   angaben, grund = _http_laeuft(w)
   if not angaben:
      QtWidgets.QMessageBox.information(w, T.t("w_konto.handy_code"), grund)
      return None
   d = KopplungAnzeige(kopplung.code_neu(angaben[0], benutzer, T.t("detail.v_programm"), https_port=angaben[1], pin=angaben[2]), w)
   d.setAttribute(QtCore.Qt.WA_DeleteOnClose)
   d.show()
   return d


class GekoppelteHandys(QtWidgets.QDialog):
   """Mac-App 0.9.3: „Zugänge und Handys“ (bisher „Gekoppelte Handys“, nur per Code gekoppelte): ALLE Zugänge –
   Code-Kopplungen, Konto-Sitzungen und Zugriffe mit dem Token – mit Entziehen/Abmelden bzw. „Token neu erzeugen“.
   0.9.3: "accesses and phones" (formerly only phones paired by code): ALL accesses with revoke / new token."""

   def __init__(self, parent=None, konto_obj=None):
      """Tabelle aller Zugänge mit Knöpfen „Entziehen / abmelden …“ und „Token neu erzeugen …“.
         Table of all accesses with buttons "revoke / sign out …" and "create new token …"."""
      super().__init__(parent)
      self.setObjectName("gekoppelte_handys")
      self.setWindowTitle(T.t("zugang.titel"))
      self.konto = konto_obj
      self.anbindung = self._anbindung()
      if self.konto is None:
         self.konto = getattr(getattr(self.anbindung, "verwaltung", None), "konto_obj", None)
      if self.konto is None:
         import os
         from . import konto as K
         if os.path.isfile(K.app_konto_pfad()):
            self.konto = K.Konto(K.app_konto_pfad())
      v = QtWidgets.QVBoxLayout(self)
      t = QtWidgets.QLabel(T.t("zugang.einleitung")); t.setWordWrap(True); v.addWidget(t)
      self.tab = QtWidgets.QTableWidget(0, 5)
      self.tab.setHorizontalHeaderLabels([T.t("zugang.sp_name"), T.t("zugang.sp_art"), T.t("zugang.sp_adresse"),
                                          T.t("zugang.sp_angelegt"), T.t("zugang.sp_zuletzt")])
      self.tab.horizontalHeader().setStretchLastSection(True)
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      v.addWidget(self.tab)
      from . import zugriffe
      h = QtWidgets.QLabel(T.t("zugang.token_hinweis", n=zugriffe.MAX)); h.setWordWrap(True)
      h.setStyleSheet("color: palette(placeholder-text);"); v.addWidget(h)
      z = QtWidgets.QHBoxLayout()
      # Mac-App 0.9.3: ohne das Häkchen-Argument von clicked/triggered (sonst landet False im ersten Parameter)
      # 0.9.3: without the checked argument of clicked/triggered (otherwise False ends up in the first parameter)
      b = QtWidgets.QPushButton(T.t("zugang.entziehen")); b.setObjectName("k_widerrufen"); b.clicked.connect(lambda *_: self.widerrufen())
      z.addWidget(b)
      b = QtWidgets.QPushButton(T.t("zugang.token_neu_knopf")); b.setObjectName("k_token_neu")
      b.clicked.connect(lambda: self.token_neu())
      z.addWidget(b); z.addStretch(); v.addLayout(z)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close); bb.rejected.connect(self.reject)
      v.addWidget(bb)
      self.resize(820, 360)
      self.laden()

   def _anbindung(self):
      """Sucht in den Eltern das Hauptobjekt und liefert dessen Schnittstellen (oder None).
      searches the parents for the main object and returns its interfaces (or None)."""
      p = self.parent()
      while p is not None and getattr(p, "alc", None) is None:
         p = p.parent()
      return getattr(getattr(p, "alc", None), "schnittstellen", None)

   def _benutzeranmeldung_an(self):
      """Wirkt die Benutzeranmeldung gerade (laufender Dienst mit Konto)? / is user sign-in in effect right now?"""
      http = getattr(getattr(self.anbindung, "verwaltung", None), "http", None)
      if http is not None:
         return getattr(http, "einrichtung", None) is not None
      return bool(S.laden()["http"].get("benutzer")) and self.konto is not None and self.konto.hat_passwort()

   def eintraege(self):
      """Alle Zugänge (zugriffe.alle) mit Anzeigetext „zugang“. / all accesses with display text."""
      from . import zugriffe
      e = zugriffe.alle(self.konto, self._benutzeranmeldung_an())
      for x in e:
         if x["art"] == "kopplung":
            x["zugang"] = T.t("zugang.art_kopplung")
         elif x["art"] == "sitzung":
            x["zugang"] = T.t("zugang.art_kopplung_benutzer" if x["gekoppelt"] else "zugang.art_sitzung",
                              benutzer=x["benutzer"]) + (" – " + T.t("zugang.ruht") if x["ruht"] else "")
         else:
            x["zugang"] = T.t("zugang.art_token")
      return e

   def laden(self):
      """Die Tabelle neu füllen. / refill the table."""
      self.liste = self.eintraege()
      self.tab.setRowCount(len(self.liste))
      for i, x in enumerate(self.liste):
         for j, t in enumerate((x["name"], x["zugang"], x.get("adresse", ""), x["angelegt"].replace("T", " "),
                                x["zuletzt"].replace("T", " "))):
            self.tab.setItem(i, j, QtWidgets.QTableWidgetItem(t))

   def widerrufen(self, frage=True):
      """Gewählten Zugang (nach Rückfrage) entziehen; Token-Zeile → „Token neu erzeugen“ (immer mit Rückfrage,
         außer frage=False). / revoke the selected access; a token row → create a new token."""
      from . import zugriffe
      i = self.tab.currentRow()
      if i < 0 or i >= len(self.liste):
         return
      x = self.liste[i]
      if x["art"] == "token":
         return self.token_neu(frage)
      if frage and QtWidgets.QMessageBox.question(self, T.t("zugang.titel"), T.t("zugang.frage_entziehen", name=x["name"])) \
            != QtWidgets.QMessageBox.Yes:
         return
      zugriffe.entziehen(x["art"], x["id"], self.konto)
      self.laden()

   def token_neu(self, frage=True):
      """Es gibt nur ein Token: nach Rückfrage ein neues erzeugen, speichern, im laufenden Dienst sofort gültig;
         ein offenes Schnittstellen-Fenster bekommt es ins Feld. / there is only one token: create a new one."""
      from . import zugriffe
      if frage and QtWidgets.QMessageBox.question(self, T.t("zugang.titel"), T.t("zugang.frage_token")) \
            != QtWidgets.QMessageBox.Yes:
         return None
      http = getattr(getattr(self.anbindung, "verwaltung", None), "http", None)
      neu = zugriffe.token_neu(getattr(http, "cfg", None))
      p = self.parent()
      while p is not None and not hasattr(p, "h_token"):
         p = p.parent()
      if p is not None:
         p.h_token.setText(neu)
         p.cfg["http"]["token"] = neu
      if frage:
         QtWidgets.QMessageBox.information(self, T.t("zugang.titel"), T.t("zugang.token_neu_ok"))
      self.laden()
      return neu
