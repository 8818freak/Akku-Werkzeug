# -*- coding: utf-8 -*-
# Mac-App 0.4.0: Menüpunkt „Schnittstellen …“ – Einwilligung, HTTP/Webseite, MQTT/Home Assistant, AGFEO-Hilfe – und
# die Anbindung des Programmfensters an das gemeinsame Zustandsbild (zustand.py).
# Mac app 0.4.0: "Schnittstellen …" menu item and connection of the window to the common snapshot.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import datetime

from PySide6 import QtCore, QtGui, QtWidgets

from . import schnittstellen as S, zustand as Z, mqttdienst as M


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
         lambda bild: L.beobachten(bild, lambda: L.aus_app(self.alc)) if L.einstellungen()["an"] else None)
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
         print("Schnittstellen: Zustandsbild: %s" % e, file=sys.stderr)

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
      return self.verwaltung.zustand_text() if self.verwaltung else "alle Schnittstellen aus"


def einrichten(alc):
   """Menüpunkt im Datei-Menü und Start der eingeschalteten Schnittstellen. / menu item and start."""
   alc.schnittstellen = Anbindung(alc)
   a = QtGui.QAction("Schnittstellen (HTTP, MQTT, Home Assistant, AGFEO) …", alc.ui)
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: __import__("pyalc7t.fenster", fromlist=["x"]).zeigen("schnittstellen", lambda: SchnittstellenDialog(alc, alc.ui)))
   alc.ui.menuFile.insertAction(alc.ui.actionExit, a)
   alc.ui.menuFile.insertSeparator(alc.ui.actionExit)
   try:
      for m in alc.schnittstellen.starten():
         import sys
         print("Schnittstellen: %s" % m, file=sys.stderr)
   except Exception as e:
      import sys
      print("Schnittstellen nicht gestartet: %s" % e, file=sys.stderr)


EINWILLIGUNG = (
   "<b>Bevor Sie Schnittstellen einschalten</b><br>"
   "Die Schnittstellen geben Meßwerte und Zustände Ihrer Ladegeräte an andere Programme weiter (Home Assistant, "
   "IP-Symcon, AGFEO SmartHome, Browser, spätere Handy-App). Ab Werk ist alles aus.<ul>"
   "<li>HTTP lauscht nur auf diesem Rechner (127.0.0.1); das Heimnetz nur, wenn Sie es ausdrücklich erlauben. "
   "Jeder Zugriff braucht das Token.</li>"
   "<li>MQTT verbindet sich nur mit dem Broker, den Sie eintragen. Das Programm geht nie von sich aus ins Internet.</li>"
   "<li>Steuern (Start/Stopp) ist je Schnittstelle getrennt abschaltbar, ab Werk aus, und wirkt nur bei "
   "freigegebenen Treibern. Gestartet wird nur das am Gerät eingestellte Programm mit erkanntem Akku; Stopp geht immer.</li>"
   "<li>Keine Schnittstelle ersetzt die Abschaltung des Ladegeräts. Laden Sie nie unbeaufsichtigt, nur weil es eine "
   "Fernanzeige gibt.</li></ul>")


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


class SchnittstellenDialog(QtWidgets.QDialog):
   """Einstellungsdialog für alle Schnittstellen (Einwilligung, HTTP, MQTT, AGFEO, Meldungen, Fühler).
      Settings dialog for all interfaces (consent, HTTP, MQTT, AGFEO, notifications, sensors)."""

   def __init__(self, alc, parent=None):
      """Baut die Reiter aus der gespeicherten Konfiguration. / builds the tabs from the stored configuration."""
      super().__init__(parent)
      self.alc = alc
      self.setWindowTitle("Schnittstellen")
      self.cfg = S.laden()
      c = self.cfg
      lay = QtWidgets.QVBoxLayout(self)
      tabs = QtWidgets.QTabWidget()
      lay.addWidget(tabs)

      # --- Einwilligung / consent
      w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
      t = QtWidgets.QLabel(EINWILLIGUNG); t.setWordWrap(True); v.addWidget(t)
      self.einw = QtWidgets.QCheckBox("Ich habe das gelesen und möchte Schnittstellen nutzen")
      self.einw.setChecked(bool(c.get("einwilligung"))); v.addWidget(self.einw)
      self.status = QtWidgets.QLabel(); self.status.setWordWrap(True); v.addWidget(self.status)
      v.addStretch(); tabs.addTab(w, "Allgemein")

      # --- HTTP
      h = c["http"]
      w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
      self.h_an = QtWidgets.QCheckBox("HTTP/JSON-Schnittstelle und Webseite einschalten"); self.h_an.setChecked(h["an"])
      self.h_heim = QtWidgets.QCheckBox("auch aus dem Heimnetz erreichbar (sonst nur dieser Rechner)"); self.h_heim.setChecked(h["heimnetz"])
      self.h_port = QtWidgets.QSpinBox(); self.h_port.setRange(1024, 65535); self.h_port.setValue(int(h["port"] or 8657))
      self.h_token = QtWidgets.QLineEdit(h["token"]); self.h_token.setMinimumWidth(260)
      neu = QtWidgets.QPushButton("Neues Token"); neu.clicked.connect(lambda: self.h_token.setText(S.neues_token()))
      zeile = QtWidgets.QHBoxLayout(); zeile.addWidget(self.h_token); zeile.addWidget(neu)
      self.h_web = QtWidgets.QCheckBox("eingebaute Webseite anbieten"); self.h_web.setChecked(h["webseite"])
      self.h_steuern = QtWidgets.QCheckBox("Start/Stopp über HTTP erlauben"); self.h_steuern.setChecked(h["steuern"])
      # Mac-App 0.6.0: Recht „drucken“ getrennt / separate right "drucken"
      self.h_drucken = QtWidgets.QCheckBox("Etiketten über HTTP/Webseite drucken erlauben (CUPS)")
      self.h_drucken.setChecked(bool(h.get("drucken", False)))
      # Mac-App 0.8.8: Akkus am Handy/auf der Webseite anlegen (Token-Zugang) / create batteries with the token
      self.h_akkus = QtWidgets.QCheckBox("Akkus und Akkutypen über HTTP/Webseite/Handy anlegen erlauben "
                                         "(Token; angemeldete Benutzer brauchen das Recht „Akkus“)")
      self.h_akkus.setChecked(bool(h.get("akkus", False)))
      oeffnen = QtWidgets.QPushButton("Webseite im Browser öffnen")
      oeffnen.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl(
         "http://127.0.0.1:%d/#token=%s" % (self.h_port.value(), self.h_token.text().strip()))))
      # Mac-App 0.8.5: Benutzeranmeldung (Benutzer und Paßwort, z. B. für die Android-App), ab Werk aus
      # 0.8.5: user sign-in (user and password, e.g. for the Android app), off by default
      self.h_benutzer = QtWidgets.QCheckBox("Benutzeranmeldung (Benutzer und Paßwort, z. B. für die Android-App; "
                                            "das Token gilt weiter)")
      self.h_benutzer.setChecked(bool(h.get("benutzer", False)))
      bknopf = QtWidgets.QPushButton("Benutzer …"); bknopf.clicked.connect(lambda: BenutzerDialog(self).exec())
      bzeile = QtWidgets.QHBoxLayout(); bzeile.addWidget(self.h_benutzer); bzeile.addWidget(bknopf); bzeile.addStretch()
      for x in (self.h_an, self.h_heim):
         f.addRow(x)
      f.addRow("Port:", self.h_port); f.addRow("Token:", zeile)
      # Mac-App 0.8.6: Android-App per Codescan verbinden (Zugang wie das Token) / pair the Android app by code
      kz = QtWidgets.QHBoxLayout()
      kk = QtWidgets.QPushButton("Handy per Code verbinden …"); kk.setObjectName("k_koppeln")
      kk.clicked.connect(lambda: kopplung_zeigen(self, ""))
      kg = QtWidgets.QPushButton("Gekoppelte Handys …"); kg.clicked.connect(lambda: GekoppelteHandys(self).exec())
      kz.addWidget(kk); kz.addWidget(kg); kz.addStretch()
      f.addRow(self.h_web); f.addRow(self.h_steuern); f.addRow(self.h_drucken); f.addRow(self.h_akkus); f.addRow(bzeile); f.addRow(kz); f.addRow(oeffnen)
      tabs.addTab(w, "HTTP / Webseite")

      # --- MQTT
      m = c["mqtt"]
      w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
      self.m_an = QtWidgets.QCheckBox("MQTT einschalten"); self.m_an.setChecked(m["an"]); f.addRow(self.m_an)
      self.m_host = QtWidgets.QLineEdit(m["host"]); self.m_host.setPlaceholderText("z. B. 192.168.1.10 (AGFEO-Anlage oder Mosquitto)")
      self.m_port = QtWidgets.QSpinBox(); self.m_port.setRange(1, 65535); self.m_port.setValue(int(m["port"] or 1883))
      self.m_user = QtWidgets.QLineEdit(m["benutzer"])
      self.m_pw = QtWidgets.QLineEdit(m["passwort"]); self.m_pw.setEchoMode(QtWidgets.QLineEdit.Password)
      self.m_tls = QtWidgets.QCheckBox("TLS (verschlüsselt, meist Port 8883)"); self.m_tls.setChecked(m["tls"])
      self.m_praefix = QtWidgets.QLineEdit(m["praefix"])
      self.m_ha = QtWidgets.QCheckBox("Home-Assistant-Discovery senden"); self.m_ha.setChecked(m["ha_discovery"])
      self.m_milli = QtWidgets.QCheckBox("Spannung/Strom in mV/mA statt V/A"); self.m_milli.setChecked(m["einheiten"] == "milli")
      self.m_steuern = QtWidgets.QCheckBox("Start/Stopp über MQTT erlauben (…/k<n>/set)"); self.m_steuern.setChecked(m["steuern"])
      self.m_json = QtWidgets.QLineEdit(m["json_schluessel"])
      f.addRow("Broker:", self.m_host); f.addRow("Port:", self.m_port); f.addRow("Benutzer:", self.m_user)
      f.addRow("Paßwort:", self.m_pw); f.addRow(self.m_tls); f.addRow("Topic-Präfix:", self.m_praefix); f.addRow(self.m_ha)
      f.addRow(self.m_milli); f.addRow(self.m_steuern); f.addRow("JSON-Schlüssel für Befehle:", self.m_json)
      tabs.addTab(w, "MQTT / Home Assistant")

      # --- AGFEO
      a = c["agfeo_http"]
      w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
      hinweis = QtWidgets.QLabel(
         "AGFEO SmartHome (ES 5xx/6xx/7xx, HyperVoice) liest die Werte über MQTT: In der Anlage einen MQTT-Client "
         "anlegen (einfachster Fall ab Firmware 3.3: interner Broker, Adresse = Anlage, Port 1883, anonym, ohne TLS), "
         "Abo-Topic <tt>akkuwerkzeug/#</tt>, dann je Wert ein MQTT-Gerät nach der Tabelle unten. "
         "Ohne Zusatzlizenz sind 3 Eingänge und 3 Ausgänge frei – zuerst die Sammelmeldungen anlegen.")
      hinweis.setWordWrap(True); v.addWidget(hinweis)
      self.ag_tab = QtWidgets.QPlainTextEdit(); self.ag_tab.setReadOnly(True); self.ag_tab.setMinimumHeight(160)
      v.addWidget(self.ag_tab)
      kn = QtWidgets.QPushButton("Tabelle kopieren"); kn.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(self.ag_tab.toPlainText()))
      v.addWidget(kn)
      g = QtWidgets.QGroupBox("Rückfallweg ohne MQTT: HTTP-Eingang der Anlage (nur fertig/Fehler/läuft)")
      f = QtWidgets.QFormLayout(g)
      self.ag_an = QtWidgets.QCheckBox("Meldungen per HTTP an die Anlage senden"); self.ag_an.setChecked(a["an"])
      self.ag_anlage = QtWidgets.QLineEdit(a["anlage"]); self.ag_anlage.setPlaceholderText("z. B. 192.168.1.2")
      self.ag_user = QtWidgets.QLineEdit(a["benutzer"])
      self.ag_pw = QtWidgets.QLineEdit(a["passwort"]); self.ag_pw.setEchoMode(QtWidgets.QLineEdit.Password)
      self.ag_s = []
      f.addRow(self.ag_an); f.addRow("Anlage:", self.ag_anlage); f.addRow("Benutzer:", self.ag_user); f.addRow("Paßwort:", self.ag_pw)
      for name, key in (("HTTP-Sensor „fertig“:", "sensor_fertig"), ("HTTP-Sensor „Fehler“:", "sensor_fehler"),
                        ("HTTP-Sensor „läuft“ (0 = aus):", "sensor_laeuft")):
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
      t = QtWidgets.QLabel("Meldungen (fertig, fehlgeschlagen, Warnungen, Ladelotse, Erinnerungen, System) an MQTT, "
                           "die AGFEO-Anlage, einen Webhook und – wenn es Benutzer gibt – an deren Systemtelefon und "
                           "Handys. Wer einen Vorgang startet, wählt, wohin dessen Meldung geht. Ab Werk aus.")
      t.setWordWrap(True); v.addWidget(t)
      f = QtWidgets.QFormLayout()
      self.mz_an = QtWidgets.QCheckBox("Meldungen zustellen"); self.mz_an.setChecked(bool(mz["an"])); f.addRow(self.mz_an)
      self.mz_mqtt = QtWidgets.QCheckBox("je Meldungsart ein MQTT-Topic <praefix>/meldungen/<art> (JSON)")
      self.mz_mqtt.setChecked(bool(mz["mqtt_topics"])); f.addRow(self.mz_mqtt)
      self.mz_weg = QtWidgets.QComboBox()
      for k, txt in (("mqtt", "über MQTT (<praefix>/meldungen/telefon/<Nebenstelle>/<art> 1→0)"),
                     ("agfeo", "über den HTTP-Eingang der AGFEO-Anlage (Sensor je Nebenstelle)"), ("aus", "aus")):
         self.mz_weg.addItem(txt, k)
      self.mz_weg.setCurrentIndex(max(0, self.mz_weg.findData(mz["telefon_weg"])))
      f.addRow("Weg zum Systemtelefon:", self.mz_weg)
      self.mz_nst = QtWidgets.QLineEdit(", ".join("%s=%s" % kv for kv in (mz.get("nebenstellen_sensoren") or {}).items()))
      self.mz_nst.setPlaceholderText("z. B. 21=11, 22=12  (Nebenstelle=HTTP-Sensor)")
      f.addRow("AGFEO-Sensoren je Nebenstelle:", self.mz_nst)
      self.mz_dauer = QtWidgets.QSpinBox(); self.mz_dauer.setRange(5, 3600); self.mz_dauer.setSuffix(" s")
      self.mz_dauer.setValue(int(mz.get("telefon_dauer_s") or 60)); f.addRow("Meldung steht am Telefon:", self.mz_dauer)
      self.mz_hook = QtWidgets.QLineEdit(mz.get("webhook") or "")
      self.mz_hook.setPlaceholderText("z. B. http://192.168.1.5:3777/hook/akku (IP-Symcon), leer = aus")
      f.addRow("Webhook (POST JSON):", self.mz_hook)
      # Mac-App 0.8.10: Sprache für MQTT-Text und Webhook (text_de/text_en stehen immer beide dabei)
      # 0.8.10: language of MQTT text and webhook (text_de/text_en are always included)
      self.mz_sprache = QtWidgets.QComboBox()
      from . import texte as _T                        # Mac-App 0.9.1: Sprachen aus texte/<code>/ / from folders
      for _code, _name in _T.sprachen_liste(_T.sprache()):
         self.mz_sprache.addItem(_name, _code)
      self.mz_sprache.setCurrentIndex(max(0, self.mz_sprache.findData(mz.get("sprache") or "de")))
      self.mz_sprache.setToolTip("Feld „text“ in MQTT und Webhook; „text_de“ und „text_en“ stehen immer beide dabei. "
                                 "Handys und Webseite bekommen die Sprache ihres Benutzerkontos.")
      f.addRow("Sprache der Meldungstexte:", self.mz_sprache)
      v.addLayout(f)
      g = QtWidgets.QGroupBox("AGFEO-HTTP-Sensor je Meldungsart (0 = keiner)")
      gf = QtWidgets.QFormLayout(g)
      self.mz_sens = []
      for k, txt in MZ.ARTEN:
         sb = QtWidgets.QSpinBox(); sb.setRange(0, 999); sb.setValue(int((mz.get("agfeo_sensoren") or {}).get(k) or 0))
         self.mz_sens.append((k, sb)); gf.addRow(txt + ":", sb)
      v.addWidget(g); v.addStretch(1)
      tabs.addTab(w, "Meldungen")

      # --- Mac-App 0.8.0: Temperaturfühler / temperature sensors
      fu = c["fuehler"]
      w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
      t = QtWidgets.QLabel("Externe Temperaturfühler: USB-TEMPer (ungetestet), DS18B20 am 1-Wire-Bus (Raspberry Pi) "
                           "oder Werte aus einem MQTT-Topic. Über der Grenze kommt eine Warnung. Ab Werk aus.")
      t.setWordWrap(True); f.addRow(t)
      self.fu_an = QtWidgets.QCheckBox("Temperaturfühler abfragen"); self.fu_an.setChecked(bool(fu["an"])); f.addRow(self.fu_an)
      self.fu_temper = QtWidgets.QCheckBox("USB-TEMPer"); self.fu_temper.setChecked(bool(fu["temper"])); f.addRow(self.fu_temper)
      self.fu_ds = QtWidgets.QCheckBox("DS18B20 (1-Wire, /sys/bus/w1)"); self.fu_ds.setChecked(bool(fu["ds18b20"])); f.addRow(self.fu_ds)
      self.fu_topic = QtWidgets.QLineEdit(fu.get("mqtt_topic") or "")
      self.fu_topic.setPlaceholderText("z. B. zigbee2mqtt/werkstatt_temp (mehrere mit Komma)")
      f.addRow("MQTT-Topic(s):", self.fu_topic)
      self.fu_grenze = QtWidgets.QDoubleSpinBox(); self.fu_grenze.setRange(0, 120); self.fu_grenze.setSuffix(" °C")
      self.fu_grenze.setSpecialValueText("keine"); self.fu_grenze.setValue(float(fu.get("grenze_c") or 0))
      f.addRow("Warnung über:", self.fu_grenze)
      self.fu_zu = QtWidgets.QLineEdit(", ".join("%s=%s" % kv for kv in (fu.get("zuordnung") or {}).items()))
      self.fu_zu.setPlaceholderText("Fühler-ID=Gerät/Kanal, z. B. ds18b20:28-0123=g1/k2")
      f.addRow("Zuordnung zu Kanälen:", self.fu_zu)
      self.fu_werte = QtWidgets.QLabel(""); self.fu_werte.setWordWrap(True); f.addRow("Zuletzt gelesen:", self.fu_werte)
      tabs.addTab(w, "Temperaturfühler")
      try:
         from . import fuehler
         self.fu_werte.setText("; ".join("%s %.1f °C" % (x["id"], x["temperatur_c"]) for x in fuehler.liste()) or "–")
      except Exception:
         pass

      kn = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Close)
      kn.accepted.connect(self.speichern); kn.rejected.connect(self.reject)
      lay.addWidget(kn)
      self._status()

   def _status(self):
      self.status.setText("Zustand: %s" % self.alc.schnittstellen.text())

   def _agfeo_tabelle(self):
      """Zeigt die MQTT-Topic-Tabelle für die AGFEO-Einrichtung mit den aktuellen Geräten.
         Shows the MQTT topic table for the AGFEO setup with the current devices."""
      g, _k = Z.aus_app(self.alc, mit_kurven=False)
      z = M.agfeo_tabelle(
         dict(geraete=g), self.m_praefix.text().strip() or "akkuwerkzeug", self.m_host.text().strip() or "<Broker>",
         self.m_milli.isChecked(), self.m_steuern.isChecked())
      self.ag_tab.setPlainText(M.agfeo_text(z, self.m_praefix.text().strip() or "akkuwerkzeug"))

   def _sammeln(self):
      """Formularwerte in eine frisch geladene Konfiguration übernehmen; das Einwilligungsdatum bleibt erhalten.
         Copy the form values into a freshly loaded configuration; the consent date is kept."""
      c = S.laden()
      c["einwilligung"] = (c.get("einwilligung") or datetime.date.today().isoformat()) if self.einw.isChecked() else ""
      c["http"].update(an=self.h_an.isChecked(), heimnetz=self.h_heim.isChecked(), port=self.h_port.value(),
                       token=self.h_token.text().strip(), webseite=self.h_web.isChecked(), steuern=self.h_steuern.isChecked(),
                       drucken=self.h_drucken.isChecked(), benutzer=self.h_benutzer.isChecked(),
                       akkus=self.h_akkus.isChecked())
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
         QtWidgets.QMessageBox.information(self, "Schnittstellen", "Bitte zuerst unter „Allgemein“ die Einwilligung "
                                           "bestätigen – ohne sie bleiben alle Schnittstellen aus.")
         return
      if fehler:
         QtWidgets.QMessageBox.warning(self, "Schnittstellen", "\n".join(fehler))
         return
      if c["http"]["heimnetz"] and c["http"]["an"] and not self.cfg["http"].get("heimnetz"):
         if QtWidgets.QMessageBox.question(self, "Heimnetz", "Die HTTP-Schnittstelle wird für alle Geräte im Heimnetz "
               "erreichbar (mit Token, unverschlüsselt). Nur in einem vertrauenswürdigen Netz verwenden.\n\nFortfahren?") \
               != QtWidgets.QMessageBox.Yes:
            return
      if c["http"]["an"] and c["http"].get("benutzer") and not self.cfg["http"].get("benutzer"):
         from . import konto as K
         if not K.Konto(K.app_konto_pfad()).hat_passwort():
            QtWidgets.QMessageBox.information(self, "Benutzeranmeldung", "Es gibt noch keinen Benutzer. Bitte mit "
                                              "„Benutzer …“ den ersten Verwalter anlegen – bis dahin gilt nur das Token.")
      S.speichern(c)
      self.cfg = c
      m = self.alc.schnittstellen.starten(c)
      self._status()
      if m:
         QtWidgets.QMessageBox.information(self, "Schnittstellen", "\n".join(m))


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
      self.setWindowTitle("Benutzer der Anmeldung")
      v = QtWidgets.QVBoxLayout(self)
      v.addWidget(QtWidgets.QLabel("Benutzer für die Anmeldung an Webseite und Android-App. Der erste Benutzer ist "
                                   "Verwalter. Rollen: Betrachter (nur ansehen), Bediener (starten, drucken, Akkus), "
                                   "Verwalter (alles, auch Benutzer)."))
      v.itemAt(0).widget().setWordWrap(True)
      self.liste = QtWidgets.QListWidget(); v.addWidget(self.liste)
      z = QtWidgets.QHBoxLayout()
      for text, fn in (("Anlegen …", self.anlegen), ("Paßwort …", self.passwort), ("Rolle …", self.rolle),
                       ("Löschen", self.loeschen), ("Überall abmelden", self.abmelden)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); z.addWidget(b)
      v.addLayout(z)
      # Mac-App 0.8.6: Handy für den gewählten Benutzer per Code koppeln / pair a phone for the selected user
      z2 = QtWidgets.QHBoxLayout()
      b = QtWidgets.QPushButton("Handy per Code koppeln …"); b.setObjectName("b_koppeln"); b.clicked.connect(self.koppeln)
      z2.addWidget(b)
      b = QtWidgets.QPushButton("Gekoppelte Handys …"); b.clicked.connect(lambda: GekoppelteHandys(self, self.konto).exec())
      z2.addWidget(b); z2.addStretch(); v.addLayout(z2)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close); bb.rejected.connect(self.reject)
      v.addWidget(bb)
      self.laden()

   def laden(self):
      """Benutzerliste neu füllen (ohne laufende Schnittstelle die Datei frisch lesen).
         Refill the user list (without a running interface the file is read fresh)."""
      if self.live is None:
         self.konto = self.K.Konto(self.K.app_konto_pfad())  # frisch lesen / read fresh
      self.liste.clear()
      for b in self.konto.benutzer_liste():
         it = QtWidgets.QListWidgetItem("%s – %s%s" % (b["name"], b["rolle_text"], "" if b["aktiv"] else " (gesperrt)"))
         it.setData(QtCore.Qt.UserRole, b["name"])
         self.liste.addItem(it)

   def _gewaehlt(self):
      it = self.liste.currentItem()
      return it.data(QtCore.Qt.UserRole) if it else None

   def _fehler(self, x):
      QtWidgets.QMessageBox.warning(self, "Benutzer", str(x))

   def _rolle_waehlen(self, vorgabe="bediener"):
      """Rolle per Auswahlliste; liefert den Schlüssel oder None. / role via a choice list; returns the key or None."""
      namen = [(k, v[0]) for k, v in self.K.ROLLEN.items()]
      texte = [t for _, t in namen]
      i = next((n for n, (k, _) in enumerate(namen) if k == vorgabe), 0)
      t, ok = QtWidgets.QInputDialog.getItem(self, "Rolle", "Rolle:", texte, i, False)
      return next((k for k, tt in namen if tt == t), None) if ok else None

   def _pw_fragen(self, titel):
      """Paßwort zweimal abfragen; None bei Abbruch oder Abweichung. / ask for the password twice; None on cancel
         or mismatch."""
      pw, ok = QtWidgets.QInputDialog.getText(self, titel, "Paßwort (mindestens %d Zeichen):" % self.K.MIN_LAENGE,
                                              QtWidgets.QLineEdit.Password)
      if not ok:
         return None
      pw2, ok = QtWidgets.QInputDialog.getText(self, titel, "Paßwort wiederholen:", QtWidgets.QLineEdit.Password)
      if not ok:
         return None
      if pw != pw2:
         self._fehler("Die Paßwörter stimmen nicht überein.")
         return None
      return pw

   def anlegen(self):
      """Benutzer anlegen; der erste wird immer Verwalter und schließt die Einrichtung ab.
         Create a user; the first one always becomes administrator and completes the setup."""
      erst = not self.konto.hat_passwort()
      name, ok = QtWidgets.QInputDialog.getText(self, "Benutzer anlegen", "Benutzername:")
      if not ok or not name.strip():
         return
      rolle = "verwalter" if erst else self._rolle_waehlen()
      if rolle is None:
         return
      pw = self._pw_fragen("Benutzer anlegen")
      if pw is None:
         return
      try:
         self.konto.benutzer_anlegen(name.strip(), pw, rolle)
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
            pass
      super().done(r)

   def passwort(self):
      """Neues Paßwort für den gewählten Benutzer. / new password for the selected user."""
      n = self._gewaehlt()
      if not n:
         return
      pw = self._pw_fragen("Paßwort für %s" % n)
      if pw is None:
         return
      try:
         self.konto.benutzer_aendern(n, None, None, None, pw)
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
      if not n or QtWidgets.QMessageBox.question(self, "Benutzer", "Benutzer „%s“ löschen?" % n) != \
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
         return self._fehler("Bitte zuerst einen Benutzer wählen.")
      if self.live is None:
         return self._fehler("Die Benutzeranmeldung läuft noch nicht – bitte „Benutzeranmeldung“ anhaken, speichern "
                             "und dann koppeln.")
      kopplung_zeigen(self, n)

   def abmelden(self):
      """Alle Sitzungen des gewählten Benutzers beenden. Mac-App 0.9.2: ohne Auswahl werden ALLE Benutzer erst nach
         Rückfrage abgemeldet (bisher ohne Rückfrage).
         End all sessions of the selected user. Mac app 0.9.2: with no selection ALL users are signed out only after
         confirmation (so far without)."""
      n = self._gewaehlt()
      if n is None:
         a = QtWidgets.QMessageBox.question(
            self, "Benutzer", "Kein Benutzer gewählt.\n\nALLE Benutzer überall abmelden?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
         if a != QtWidgets.QMessageBox.Yes:
            return
      k = self.konto.alle_abmelden(n)
      QtWidgets.QMessageBox.information(self, "Benutzer", "%d Sitzungen beendet." % k)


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
      return 0, "Die HTTP-Schnittstelle läuft gerade nicht – bitte Einstellungen speichern (Schnittstellen einschalten)."
   return port, ""


class KopplungAnzeige(QtWidgets.QDialog):
   """Zeigt einen Einmal-Kopplungscode als DataMatrix mit Restzeit. / shows a one-time pairing code with countdown."""

   def __init__(self, k, parent=None):
      """Zeichnet den Code als DataMatrix-Bild und startet die Sekunden-Uhr für die Restzeit.
         Draws the code as a DataMatrix image and starts the one-second clock for the remaining time."""
      super().__init__(parent)
      from . import datamatrix_mini
      self.setObjectName("kopplung_anzeige")
      self.setWindowTitle("Handy per Code verbinden")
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
      wer = ("für Benutzer „%s“" % k["benutzer"]) if k["benutzer"] else "Zugang wie mit dem Token"
      t = QtWidgets.QLabel("In der Android-App unter „Verbindung“ → „Mit Code verbinden“ scannen (%s).\n"
                           "Der Code gilt 10 Minuten und nur einmal; das Token steht nicht darin.\n"
                           "Adressen: %s, Port %d" % (wer, ", ".join(k["adressen"]) or "–", k["port"]))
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
         self.rest.setText("Abgelaufen – bitte einen neuen Code anzeigen.")
      else:
         self.rest.setText("Noch %d:%02d min gültig." % (r // 60, r % 60))


def kopplung_zeigen(w, benutzer):
   """Code erzeugen und anzeigen (benutzer "" = Zugang wie das Token). / create and show a code."""
   from . import kopplung
   port, grund = _http_laeuft(w)
   if not port:
      QtWidgets.QMessageBox.information(w, "Handy per Code verbinden", grund)
      return None
   d = KopplungAnzeige(kopplung.code_neu(port, benutzer, "Programm"), w)
   d.setAttribute(QtCore.Qt.WA_DeleteOnClose)
   d.show()
   return d


class GekoppelteHandys(QtWidgets.QDialog):
   """Per Code gekoppelte Handys ansehen und widerrufen. / view and revoke phones paired by code."""

   def __init__(self, parent=None, konto_obj=None):
      """Tabelle der Kopplungen (Token- und Benutzer-Kopplungen) mit Widerrufen-Knopf.
         Table of pairings (token and user pairings) with a revoke button."""
      super().__init__(parent)
      self.setObjectName("gekoppelte_handys")
      self.setWindowTitle("Gekoppelte Handys")
      self.konto = konto_obj
      if self.konto is None:
         anb = getattr(getattr(parent, "alc", None), "schnittstellen", None)
         self.konto = getattr(getattr(anb, "verwaltung", None), "konto_obj", None)
      v = QtWidgets.QVBoxLayout(self)
      self.tab = QtWidgets.QTableWidget(0, 4)
      self.tab.setHorizontalHeaderLabels(["Handy", "Zugang", "gekoppelt", "zuletzt"])
      self.tab.horizontalHeader().setStretchLastSection(True)
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      v.addWidget(self.tab)
      z = QtWidgets.QHBoxLayout()
      b = QtWidgets.QPushButton("Widerrufen …"); b.setObjectName("k_widerrufen"); b.clicked.connect(self.widerrufen)
      z.addWidget(b); z.addStretch(); v.addLayout(z)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close); bb.rejected.connect(self.reject)
      v.addWidget(bb)
      self.resize(620, 300)
      self.laden()

   def eintraege(self):
      """Alle gekoppelten Handys: Token-Geräte und per Code gekoppelte Benutzersitzungen.
         All paired phones: token devices and user sessions paired by code."""
      from . import kopplung
      e = [dict(art="token", id=g["id"], name=g["name"], zugang="wie Token", angelegt=g["angelegt"],
                zuletzt=g.get("zuletzt", "")) for g in kopplung.geraete()]
      if self.konto is not None:
         e += [dict(art="benutzer", id=s["id"], name=s["name"], zugang="Benutzer " + s.get("benutzer", ""),
                    angelegt=s["angelegt"], zuletzt=s.get("zuletzt", ""))
               for s in self.konto.sitzungen() if s.get("gekoppelt")]
      return e

   def laden(self):
      """Die Tabelle neu füllen. / refill the table."""
      self.liste = self.eintraege()
      self.tab.setRowCount(len(self.liste))
      for i, x in enumerate(self.liste):
         for j, t in enumerate((x["name"], x["zugang"], x["angelegt"].replace("T", " "), x["zuletzt"].replace("T", " "))):
            self.tab.setItem(i, j, QtWidgets.QTableWidgetItem(t))

   def widerrufen(self, frage=True):
      """Gewählte Kopplung (nach Rückfrage) widerrufen; das Handy muß sich neu verbinden.
         Revoke the selected pairing (after confirmation); the phone has to connect again."""
      from . import kopplung
      i = self.tab.currentRow()
      if i < 0 or i >= len(self.liste):
         return
      x = self.liste[i]
      if frage and QtWidgets.QMessageBox.question(self, "Gekoppelte Handys", "Kopplung von „%s“ widerrufen? Das Handy "
                                                  "muß sich danach neu verbinden." % x["name"]) != QtWidgets.QMessageBox.Yes:
         return
      if x["art"] == "token":
         kopplung.widerrufen(x["id"])
      elif self.konto is not None:
         self.konto.widerrufen(x["id"])
      self.laden()
