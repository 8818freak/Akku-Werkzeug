# -*- coding: utf-8 -*-
# Mac-App 3.1: Gerätesuche – Schnittstellen mit USB-Kennung den Treiberdateien zuordnen,
# auf Wunsch die Gerätekennung abfragen.
# Mac app 3.1: device search – match ports with USB ids to driver files, optionally query the
# device identification.
#
# Die Liste der Schnittstellen öffnet nichts. Abgefragt wird nur auf Knopfdruck und nur an
# Schnittstellen, die kein verbundenes Gerät der App benutzt.
# Listing ports opens nothing. Querying happens only on request and only on ports that no
# connected device of the app uses.
#
from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
from . import treiberdatei


def schnittstellen(comports=None, hidliste=None, sprache_=None):
   """Liste dict(port, beschreibung, usb, hersteller, vorschlag=[Schlüssel …]).
   comports: für Tests eine Ersatzfunktion. / for tests a replacement function.
   Mac-App 0.5.0: dazu USB-HID-Geräte (SkyRC MC3000, nur aufgezählt) und ein Bluetooth-Eintrag.
   plus USB HID devices (SkyRC MC3000, enumerated only) and a Bluetooth entry."""
   if hidliste is None:
      hidliste = []
      if comports is None:
         try:
            from . import treiber_skyrc
            hidliste = treiber_skyrc.geraete_usb()
         except Exception:
            hidliste = []
   hid_erg = []
   mc = [b.schluessel for b in treiberdatei.nach_usb("0000:0001")]
   for h in hidliste:
      hid_erg.append(dict(port="hid:" + h["pfad"], beschreibung=h.get("produkt") or "USB-HID (VID 0000/PID 0001)",
                          usb="0000:0001", hersteller=h.get("hersteller", ""), vorschlag=mc))
   ble = [b.schluessel for b in treiberdatei.alle()[0] if b.erkennung.get("ble_namen")]
   if ble and comports is None:
      hid_erg.append(dict(port="ble:auto", beschreibung=_T.t("c_geraetesuche.ble_suche", sprache_, namen=", ".join(
         treiberdatei.beschreibung(ble[0]).erkennung["ble_namen"])), usb="", hersteller="", vorschlag=ble))
   if comports is None:
      try:
         from serial.tools import list_ports
         comports = list_ports.comports
      except Exception:
         return hid_erg
   erg = []
   for p in comports():
      dev = getattr(p, "device", "")
      if not dev or "bluetooth" in dev.lower() or "debug-console" in dev.lower():
         continue
      vid, pid = getattr(p, "vid", None), getattr(p, "pid", None)
      usb = "%04X:%04X" % (vid, pid) if vid is not None and pid is not None else ""
      vorschlag = [b.schluessel for b in treiberdatei.nach_usb(usb)] if usb else []
      erg.append(dict(port=dev, beschreibung=getattr(p, "description", "") or "", usb=usb,
                      hersteller=getattr(p, "manufacturer", "") or "", vorschlag=vorschlag))
   # passende zuerst / matching first
   erg.sort(key=lambda e: (not e["vorschlag"], e["port"]))
   return hid_erg + erg


def kennung_abfragen(port, schluessel, oeffnen=None):
   """Gerät an port mit dem Treiber schluessel ansprechen und Kennung lesen; schließt danach.
   Liefert dict(kennung, version, hinweis) oder wirft Rs232Error.
   Query the device at port with driver schluessel; closes afterwards."""
   from . import treiber
   t = (oeffnen or treiber.oeffnen)(schluessel, port)
   t.open()
   try:
      return t.verbinden()
   finally:
      try:
         t.close()
      except Exception:
         pass


def alm_abfragen(port, alm_modelle, oeffnen=None):
   """Mac-App 3.7: ALM an port erkennen („f“, dann „v“) und den passenden Treiber nennen.
   Liefert dict(kennung, version, schluessel). Nur auf Knopfdruck aufrufen, nie an belegten Schnittstellen.
   detect an ALM at port ("f", then "v") and name the matching driver; only on request."""
   k = kennung_abfragen(port, alm_modelle[0].schluessel, oeffnen)
   var = (k.get("version") or "").replace(_T.kennung("Kennung"), "").strip()
   k["schluessel"] = next((b.schluessel for b in alm_modelle if str(b.erkennung.get("variante", "")) == var), "")
   return k


def dialog(parent, belegt=()):
   """Suchdialog; liefert (port, schluessel) oder None. / search dialog; returns (port, key) or None."""
   from PySide6 import QtWidgets, QtCore
   d = QtWidgets.QDialog(parent)
   d.setWindowTitle(_T.t("c_geraetesuche.titel"))
   lay = QtWidgets.QVBoxLayout(d)
   lay.addWidget(QtWidgets.QLabel(_T.t("c_geraetesuche.hinweis")))
   tab = QtWidgets.QTableWidget(0, 4)
   tab.setHorizontalHeaderLabels([_T.t("c_geraetesuche.spalte_schnittstelle"), "USB",
                                  _T.t("c_geraetesuche.spalte_beschreibung"), _T.t("c_geraetesuche.spalte_treiber")])
   tab.horizontalHeader().setStretchLastSection(True)
   tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
   lay.addWidget(tab)
   modelle = [b for b in treiberdatei.alle()[0] if not b.nur_vorlage]
   zeilen = schnittstellen()
   for e in zeilen:
      r = tab.rowCount(); tab.insertRow(r)
      tab.setItem(r, 0, QtWidgets.QTableWidgetItem(_T.t("c_geraetesuche.port_verbunden", port=e["port"])
                                                  if e["port"] in belegt else e["port"]))
      tab.setItem(r, 1, QtWidgets.QTableWidgetItem(e["usb"]))
      tab.setItem(r, 2, QtWidgets.QTableWidgetItem(" ".join(x for x in (e["hersteller"], e["beschreibung"]) if x)))
      cb = QtWidgets.QComboBox()
      for b in modelle:
         cb.addItem(b.name if b.getestet else _T.t("c_geraetesuche.name_ungetestet", name=b.name), b.schluessel)
      if e["vorschlag"]:
         cb.setCurrentIndex(max(0, cb.findData(e["vorschlag"][0])))
      tab.setCellWidget(r, 3, cb)
   tab.resizeColumnsToContents()
   if zeilen:
      tab.selectRow(0)
   status = QtWidgets.QLabel(); status.setWordWrap(True); lay.addWidget(status)
   knz = QtWidgets.QHBoxLayout(); lay.addLayout(knz)
   frage = QtWidgets.QPushButton(_T.t("c_geraetesuche.kennung_knopf")); knz.addWidget(frage)
   # Mac-App 3.7: ALM-Geräte sprechen mit ungerader Parität (8O1) – nur auf Knopfdruck und nie an einer
   # Schnittstelle, an der schon ein Gerät eingetragen ist (z. B. das ALC 7000).
   # ALM units use odd parity – only on request and never on a port that already has a device.
   alm = [b for b in modelle if b.protokoll == "elv-alm"]
   almknopf = QtWidgets.QPushButton(_T.t("c_geraetesuche.alm_knopf")); knz.addWidget(almknopf)
   almknopf.setEnabled(bool(alm))
   knz.addStretch(1)
   bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
   knz.addWidget(bb)
   bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)

   def abfragen():
      """Fragt die Kennung des gewählten Anschlusses mit dem gewählten Treiber ab; belegte Anschlüsse nicht.
      asks the selected port for its identity with the chosen driver; ports already in use are skipped."""
      r = tab.currentRow()
      if r < 0:
         return
      port = zeilen[r]["port"]
      if port in belegt:
         status.setText(_T.t("c_geraetesuche.schon_verbunden", port=port)); return
      key = tab.cellWidget(r, 3).currentData()
      status.setText(_T.t("c_geraetesuche.frage", port=port)); QtWidgets.QApplication.processEvents()
      try:
         k = kennung_abfragen(port, key)
         status.setText("%s: %s, %s %s" % (port, k.get("kennung"), k.get("version"), k.get("hinweis", "")))
      except Exception as e:
         status.setText(_T.t("c_geraetesuche.keine_antwort", port=port, grund=_T.uebersetzen(str(getattr(e, "value", e)))))
   frage.clicked.connect(abfragen)

   def alm_erkennen():
      """Prüft den gewählten Anschluß mit 9600 Bd 8O1 auf ein ELV-ALM und wählt bei Erfolg den passenden Treiber.
      probes the selected port at 9600 Bd 8O1 for an ELV ALM and selects the matching driver on success."""
      r = tab.currentRow()
      if r < 0 or not alm:
         return
      port = zeilen[r]["port"]
      if port in belegt:
         status.setText(_T.t("c_geraetesuche.schon_zugeordnet", port=port)); return
      status.setText(_T.t("c_geraetesuche.frage_alm", port=port)); QtWidgets.QApplication.processEvents()
      try:
         k = alm_abfragen(port, alm)
      except Exception as e:
         status.setText(_T.t("c_geraetesuche.kein_alm", port=port, grund=_T.uebersetzen(str(getattr(e, "value", e))))); return
      status.setText(_T.t("c_geraetesuche.alm_erkannt", port=port, kennung=k["kennung"], version=k["version"]))
      if k.get("schluessel"):
         tab.cellWidget(r, 3).setCurrentIndex(max(0, tab.cellWidget(r, 3).findData(k["schluessel"])))
   almknopf.clicked.connect(alm_erkennen)
   d.resize(760, 360)
   if d.exec() and tab.currentRow() >= 0:
      r = tab.currentRow()
      return zeilen[r]["port"], tab.cellWidget(r, 3).currentData()
   return None
