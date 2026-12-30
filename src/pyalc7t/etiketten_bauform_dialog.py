# -*- coding: utf-8 -*-
# Mac-App 0.4.1: Dialog „Etiketten je Bauform“ – Bauform, Art, Drucker/Etikett, Inhalt, Code, Serie, Vorschau,
# Ausgabe als PDF in exakter Größe oder über den Druckdialog.
# Mac app 0.4.1: dialog "labels per cell size" – cell size, kind, printer/media, content, code, series, preview,
# output as exact-size PDF or via the print dialog.
#
# Mac-App 0.7.0: der EINZIGE Etikettendialog („Akku-Etiketten“): der frühere Dialog (Bögen/Rolle ohne 11353) ist hier
# aufgegangen. Neu: „Vorhandene Etiketten“ (nur angehakte werden angeboten, „immer diese“), „Beginnen bei Etikett“
# nur für A4-Bögen, „Freie Hälfte bei ungerader Anzahl“ auf Rollen mit zwei Etiketten je Seite (Dymo 11353) mit
# Sammel-Warteschlange, „Etikett drucken?“ nach Anlegen/Erstaufnahme.
# Mac app 0.7.0: the ONLY label dialog; the former dialog merged into it. New: labels on hand, start position only
# for A4 sheets, free half with an odd count on two-up rolls with a collect queue, "print label?" after creating.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import json
import os

from PySide6 import QtCore, QtGui, QtWidgets

from . import etiketten_bauform as EB
from . import etiketten_wahl as EW

# Mac-App 0.8.9: Texte des Windows-Drucks im Dialog (für eine spätere Übersetzung)
# 0.8.9: texts of the Windows printing in the dialog (for a later translation)
TXT_WIN_INFO = T.KText("c_etiketten_bauform_dialog.win_info")
TXT_WIN_KEIN_DRUCKER = (T.KText("c_etiketten_bauform_dialog.win_kein_drucker"))
TXT_WIN_SYSTEMDIALOG = "Windows-Druckdialog …"
WIN_SYSTEMDIALOG = 2      # Rückgabe von LpDruckDialog.exec() / return value of LpDruckDialog.exec()

NAME = "pyalc7t"


class BauformDialog(QtWidgets.QDialog):
   """Der Etikettendialog „Akku-Etiketten“. / the label dialog "Akku-Etiketten"."""
   def __init__(self, parent=None, nummern=None):
      """Alle Felder aufbauen, gespeicherte Einstellungen vorbelegen. / build all fields, preset stored settings."""
      super().__init__(parent)
      self.setObjectName("etiketten")
      self.setWindowTitle("Akku-Etiketten")
      self.resize(820, 720)
      cfg = self._gespeichert(nummern)
      lay = QtWidgets.QVBoxLayout(self)
      form = QtWidgets.QFormLayout()
      # Akkus und Serie / batteries and series
      zeile = QtWidgets.QHBoxLayout()
      self.nummern = QtWidgets.QLineEdit(", ".join(nummern or []))
      self.nummern.setPlaceholderText(T.t("c_etiketten_bauform_dialog.akkunummern_durch_komma_leerzeichen"))
      self.nummern.textChanged.connect(self._nummern_geaendert)
      zeile.addWidget(self.nummern, 1)
      b = QtWidgets.QPushButton(T.t("c_etiketten_bauform_dialog.hinzufuegen")); b.clicked.connect(self._hinzu); zeile.addWidget(b)
      # Mac-App 0.7.0: aus dem früheren Etikettendialog übernommen / taken over from the former label dialog
      b = QtWidgets.QPushButton(T.t("c_etiketten_bauform_dialog.alle_gebrauch")); b.clicked.connect(self._alle); zeile.addWidget(b)
      form.addRow(T.t("c_etiketten_bauform_dialog.akkus"), zeile)
      sz = QtWidgets.QHBoxLayout()
      self.s_praefix = QtWidgets.QLineEdit(); self.s_praefix.setPlaceholderText(T.t("c_etiketten_bauform_dialog.praefix_z_b_e")); self.s_praefix.setMaximumWidth(110)
      self.s_start = QtWidgets.QSpinBox(); self.s_start.setRange(0, 999999); self.s_start.setValue(1)
      self.s_anz = QtWidgets.QSpinBox(); self.s_anz.setRange(1, 1000); self.s_anz.setValue(10)
      self.s_stellen = QtWidgets.QSpinBox(); self.s_stellen.setRange(0, 8); self.s_stellen.setValue(3)
      sz.addWidget(self.s_praefix)
      for t, w in (("ab", self.s_start), (T.KText("c_etiketten_bauform_dialog.anzahl"), self.s_anz),
                   (T.KText("c_etiketten_bauform_dialog.stellen"), self.s_stellen)):
         sz.addWidget(QtWidgets.QLabel(t)); sz.addWidget(w)
      b = QtWidgets.QPushButton(T.t("c_etiketten_bauform_dialog.serie_eintragen")); b.clicked.connect(self._serie); sz.addWidget(b); sz.addStretch(1)
      form.addRow(T.t("c_etiketten_bauform_dialog.serie_laufende_nummern"), sz)
      # Bauform, Art / cell size, kind
      self.bauform = QtWidgets.QComboBox()
      for k, v in EB.BAUFORMEN.items():
         self.bauform.addItem(v["name"], k)
      self.bauform.setCurrentIndex(max(0, self.bauform.findData(cfg["bauform"])))
      self.bauform.currentIndexChanged.connect(self._bauform_gewechselt)
      form.addRow(T.t("c_etiketten_bauform_dialog.bauform"), self.bauform)
      self.art = QtWidgets.QComboBox()
      self.art.currentIndexChanged.connect(self._vorschau)
      form.addRow(T.t("c_etiketten_bauform_dialog.art"), self.art)
      fz = QtWidgets.QHBoxLayout()
      self.fahne_b = self._zahl(5, 80, cfg["fahne_b"]); self.fahne_h = self._zahl(5, 60, cfg["fahne_h"])
      self.flach_b = self._zahl(5, 200, cfg["flach_b"]); self.flach_h = self._zahl(5, 200, cfg["flach_h"])
      for t, w in ((T.KText("c_etiketten_bauform_dialog.fahne_breit"), self.fahne_b), ("hoch", self.fahne_h),
                   (T.KText("c_etiketten_bauform_dialog.flach_breit"), self.flach_b), ("hoch", self.flach_h)):
         fz.addWidget(QtWidgets.QLabel(t)); fz.addWidget(w)
      fz.addStretch(1)
      form.addRow(T.t("c_etiketten_bauform_dialog.masse_mm"), fz)
      # Drucker / printer
      self.drucker = QtWidgets.QComboBox()
      self.drucker.addItem(T.t("c_etiketten_bauform_dialog.keine_etikett_selbst_waehlen"), "")
      for k, v in EB.DRUCKER.items():
         self.drucker.addItem(v["name"], k)
      self.drucker.setCurrentIndex(max(0, self.drucker.findData(cfg.get("drucker", ""))))
      self.drucker.setToolTip(T.t("c_etiketten_bauform_dialog.waehlt_je_bauform_passende"))
      self.drucker.currentIndexChanged.connect(self._drucker_anwenden)
      form.addRow("Drucker-Vorgabe:", self.drucker)
      self.medium = QtWidgets.QComboBox()
      mz = QtWidgets.QHBoxLayout()
      mz.addWidget(self.medium, 1)
      # Mac-App 0.7.0: nur vorhandene Etiketten anbieten / offer only labels on hand
      self.nur_vorhandene = QtWidgets.QCheckBox(T.t("c_etiketten_bauform_dialog.vorhandene"))
      self.nur_vorhandene.setToolTip(T.t("c_etiketten_bauform_dialog.unter_vorhandene_etiketten_angehakten"))
      self.nur_vorhandene.setChecked(bool(EW.vorhandene()))
      self.nur_vorhandene.setEnabled(bool(EW.vorhandene()))
      self.nur_vorhandene.toggled.connect(lambda *_: self._medien_fuellen(self.medium.currentData()))
      mz.addWidget(self.nur_vorhandene)
      vb = QtWidgets.QPushButton(T.t("c_etiketten_bauform_dialog.vorhandene_etiketten")); vb.clicked.connect(self._vorhandene)
      mz.addWidget(vb)
      self._medien_fuellen(cfg["medium"])
      self.medium.currentIndexChanged.connect(self._medium_gewechselt)
      form.addRow(T.t("c_etiketten_bauform_dialog.drucker_etikett"), mz)
      self.frei = QtWidgets.QWidget(); gl = QtWidgets.QGridLayout(self.frei); gl.setContentsMargins(0, 0, 0, 0)
      self.frei_b = self._zahl(5, 300, cfg["frei_b"]); self.frei_h = self._zahl(5, 300, cfg["frei_h"])
      g = cfg.get("bogen") or {}
      self.g_sp = QtWidgets.QSpinBox(); self.g_sp.setRange(1, 30); self.g_sp.setValue(int(g.get("spalten", 5)))
      self.g_ze = QtWidgets.QSpinBox(); self.g_ze.setRange(1, 60); self.g_ze.setValue(int(g.get("zeilen", 13)))
      for s in (self.g_sp, self.g_ze):
         s.valueChanged.connect(self._vorschau)
      self.g_l, self.g_o = self._zahl(0, 100, g.get("links", 10.0)), self._zahl(0, 100, g.get("oben", 10.7))
      self.g_ax, self.g_ay = self._zahl(0, 50, g.get("abstand_x", 0.0)), self._zahl(0, 50, g.get("abstand_y", 0.0))
      for r, (t1, w1, t2, w2) in enumerate(((T.KText("vm093c.et_breite"), self.frei_b, T.KText("vm093c.et_hoehe"), self.frei_h),
                                             (T.KText("vm093c.et_spalten"), self.g_sp, T.KText("vm093c.et_zeilen"),
                                              self.g_ze),
                                             (T.KText("vm093c.et_rand_links"), self.g_l,
                                              T.KText("vm093c.et_rand_oben"), self.g_o),
                                             (T.KText("vm093c.et_abstand_w"), self.g_ax,
                                              T.KText("vm093c.et_abstand_s"), self.g_ay))):
         gl.addWidget(QtWidgets.QLabel(t1), r, 0); gl.addWidget(w1, r, 1)
         gl.addWidget(QtWidgets.QLabel(t2), r, 2); gl.addWidget(w2, r, 3)
      form.addRow(self.frei)
      # Inhalt / content
      fl = QtWidgets.QHBoxLayout()
      self.felder = {}
      for k, t in EB.FELDER:
         c = QtWidgets.QCheckBox(t); c.setChecked(k in cfg["felder"]); c.toggled.connect(self._vorschau)
         self.felder[k] = c; fl.addWidget(c)
      fl.addStretch(1)
      form.addRow(T.t("c_etiketten_bauform_dialog.inhalt"), fl)
      cz = QtWidgets.QHBoxLayout()
      self.code = QtWidgets.QComboBox()
      for k, t in EB.CODES:
         self.code.addItem(t, k)
      self.code.setCurrentIndex(max(0, self.code.findData("qr" if cfg["code"] == "auto" and EB.code_art() == "qr"
                                                          else cfg["code"])))
      # Mac-App 0.6.0: Code-Art gilt für alle Etiketten (auch Bögen) / code type applies to all labels
      self.code.currentIndexChanged.connect(self._code_art_merken)
      self.inhalt = QtWidgets.QComboBox()
      for k, t in EB.INHALTE:
         self.inhalt.addItem(t, k)
      self.inhalt.setCurrentIndex(max(0, self.inhalt.findData(cfg["inhalt"])))
      self.inhalt.setToolTip(T.t("c_etiketten_bauform_dialog.nummer_ergibt_kleinsten_code"))
      for w in (self.code, self.inhalt):
         w.currentIndexChanged.connect(self._vorschau)
      cz.addWidget(self.code); cz.addWidget(QtWidgets.QLabel(T.t("c_etiketten_bauform_dialog.inhalt"))); cz.addWidget(self.inhalt); cz.addStretch(1)
      form.addRow(T.t("c_etiketten_bauform_dialog.code"), cz)
      oz = QtWidgets.QHBoxLayout()
      self.start = QtWidgets.QSpinBox(); self.start.setRange(1, 1000)
      self.start.setToolTip(T.t("c_etiketten_bauform_dialog.angebrochenen_bogen_nummer_ersten"))
      self.kopien = QtWidgets.QSpinBox(); self.kopien.setRange(1, 50)
      self.rahmen = QtWidgets.QCheckBox(T.t("c_etiketten_bauform_dialog.umriss_drucken"))
      self.falz = QtWidgets.QCheckBox(T.t("c_etiketten_bauform_dialog.falzlinien_fahne")); self.falz.setChecked(bool(cfg.get("falz", True)))
      self.falz.toggled.connect(self._vorschau)
      self.start_text = QtWidgets.QLabel(T.t("c_etiketten_bauform_dialog.beginnen_etikett"))
      self.start_text.setToolTip(T.t("c_etiketten_bauform_dialog.a4_boegen_angebrochener_bogen"))
      oz.addWidget(self.start_text); oz.addWidget(self.start)
      oz.addWidget(QtWidgets.QLabel(T.t("c_etiketten_bauform_dialog.je_akku"))); oz.addWidget(self.kopien)
      oz.addWidget(self.rahmen); oz.addWidget(self.falz)
      # Mac-App 0.9.3: „FT“ bei Flachkopf-Akkus (ab Werk an, nur bei markierten Akkus sichtbar)
      # 0.9.3: "FT" for flat-top batteries (on by default, visible on marked batteries only)
      from . import texte as _T093
      self.ft = QtWidgets.QCheckBox(_T093.t("flachkopf.etikett")); self.ft.setChecked(bool(cfg.get("ft", True)))
      self.ft.setToolTip(_T093.t("flachkopf.etikett_tip")); self.ft.toggled.connect(self._vorschau)
      oz.addWidget(self.ft); oz.addStretch(1)
      form.addRow(T.t("c_etiketten_bauform_dialog.ausgabe"), oz)
      # Mac-App 0.7.0: freie Hälfte bei ungerader Anzahl (Rollen mit zwei Etiketten je Seite) und Warteschlange
      # 0.7.0: free half with an odd count (two-up rolls) and collect queue
      self.ungerade_zeile = QtWidgets.QWidget(); uz = QtWidgets.QHBoxLayout(self.ungerade_zeile)
      uz.setContentsMargins(0, 0, 0, 0)
      self.ungerade = QtWidgets.QComboBox()
      for k, t in EW.UNGERADE:
         self.ungerade.addItem(t, k)
      self.ungerade.setCurrentIndex(max(0, self.ungerade.findData(EW.ungerade_regel())))
      self.ungerade.currentIndexChanged.connect(lambda *_: (EW.ungerade_setzen(self.ungerade.currentData()),
                                                            self._vorschau()))
      uz.addWidget(self.ungerade); uz.addStretch(1)
      form.addRow(T.t("c_etiketten_bauform_dialog.freie_haelfte_ungerader_anzahl"), self.ungerade_zeile)
      self.ws_zeile = QtWidgets.QWidget(); wz = QtWidgets.QHBoxLayout(self.ws_zeile); wz.setContentsMargins(0, 0, 0, 0)
      self.ws_text = QtWidgets.QLabel("")
      # Mac-App 0.9.3: ohne das Häkchen-Argument von clicked/triggered (sonst landet False im ersten Parameter)
      # 0.9.3: without the checked argument of clicked/triggered (otherwise False ends up in the first parameter)
      self.ws_drucken = QtWidgets.QPushButton(T.t("app_anlegen.jetzt_drucken")); self.ws_drucken.clicked.connect(lambda *_: self.warteschlange_drucken())
      self.ws_leeren = QtWidgets.QPushButton(T.t("app_anlegen.leeren_2")); self.ws_leeren.clicked.connect(self._warteschlange_leeren)
      wz.addWidget(self.ws_text); wz.addWidget(self.ws_drucken); wz.addWidget(self.ws_leeren); wz.addStretch(1)
      form.addRow(T.t("c_etiketten_bauform_dialog.gesammelt"), self.ws_zeile)
      lay.addLayout(form)
      self.bild = QtWidgets.QLabel(); self.bild.setAlignment(QtCore.Qt.AlignCenter); self.bild.setMinimumHeight(200)
      self.bild.setStyleSheet("background: #ddd")
      lay.addWidget(self.bild, 1)
      self.info = QtWidgets.QLabel(); self.info.setWordWrap(True); self.info.setStyleSheet("color: gray")
      lay.addWidget(self.info)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
      bb.addButton(T.t("c_etiketten_bauform_dialog.als_pdf_sichern"), QtWidgets.QDialogButtonBox.AcceptRole)
      dr = bb.addButton(T.t("c_etiketten_bauform_dialog.drucken"),
                        QtWidgets.QDialogButtonBox.ActionRole); dr.clicked.connect(self.drucken)
      bb.accepted.connect(self.speichern); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self._art_vorgabe = cfg["art"]
      self._nummern_geaendert(erstes_mal=True)
      self._bauform_gewechselt()
      self._medium_gewechselt()

   # ------------------------------------------------------------------ Hilfen / helpers

   def _code_art_merken(self, *a):
      """Code-Art (auto/QR) programmweit merken. / remember the code type (auto/QR) program-wide."""
      w = self.code.currentData()
      if w in ("auto", "qr"):
         try:
            from .alcconfig import ALCCONFIG
            ALCCONFIG.put("pyalc7t", "etiketten_code", w)
         except Exception:
            pass
   def _zahl(self, lo, hi, wert):
      """Zahlenfeld (mm, eine Nachkommastelle), das die Vorschau auffrischt. / number field that refreshes the preview."""
      s = QtWidgets.QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(1); s.setValue(float(wert))
      s.valueChanged.connect(self._vorschau)
      return s

   def _gespeichert(self, nummern=None):
      """Gespeicherte Einstellungen (JSON) über den Standard legen; ungültige Bauform/Etikett ersetzen. Ohne
      gespeicherte Einstellung dieselbe Vorauswahl wie der Weg über Handy/Webseite (Mac-App 0.9.2).
      Lay the stored settings (JSON) over the defaults; replace an invalid cell size/label. Without stored settings
      the same preselection as the phone/web path (0.9.2)."""
      cfg = dict(EB.STANDARD)
      self._geladen = None
      t = ""
      try:
         from .alcconfig import ALCCONFIG
         t = ALCCONFIG.get(NAME, "etikett_bauform", "")
         if t:
            cfg.update(json.loads(t))
      except Exception:
         pass
      if not t:
         cfg = self._vorauswahl(cfg, nummern)
      if cfg.get("bauform") not in EB.BAUFORMEN:
         cfg["bauform"] = "AA"
      if cfg.get("medium") not in EB.MEDIEN:
         cfg["medium"] = "ptouch12"
      # Mac-App 0.7.0: nur vorhandene Etiketten, „immer diese“ zuerst / only labels on hand, "always" first
      if EW.immer_diese() or not EW.erlaubt(cfg["medium"]):
         cfg["medium"], cfg["art"] = EW.passend(cfg["bauform"], cfg["medium"], cfg.get("art"))
      return cfg

   def _vorauswahl(self, cfg, nummern):
      """Mac-App 0.9.2: Vorauswahl wie drucken.vorlage_fuer (API-Weg): Etikettendrucker-Vorwahl, darin eingelegtes
      Etikett aus der Voreinstellung der Warteschlange (z. B. w72h72 → Dymo 11353), erst danach die Vorgabe je
      Bauform. Vorher öffnete der Dialog ohne gespeicherte Einstellung mit P-touch 12 mm.
      0.9.2: preselection like drucken.vorlage_fuer (API path): label printer preselection, the label loaded in it
      from the queue default (e.g. w72h72 → Dymo 11353), only then the preset per cell size. Before, the dialog
      opened with P-touch 12 mm when nothing was stored."""
      try:
         from . import drucken
         liste = drucken.drucker_liste()
         name = drucken.etikettendrucker_vorwahl(liste)
         info = next((d for d in liste if d.get("name") == name), None)
         nr = (nummern or [""])[0]
         neu = drucken.vorlage_fuer(nr, info)
         self._geladen = drucken.medium_geladen(info)
         return neu
      except Exception:
         # DE: ohne Drucker/CUPS bleibt der Standard. / EN: without printers/CUPS the default stays.
         _plog.debug("BauformDialog._vorauswahl: Druckervorauswahl", exc_info=True)
         return cfg

   def _medien_fuellen(self, wahl=None):
      """Etiketten-Auswahl füllen (nur vorhandene, wenn angehakt). / fill the label choice."""
      v = EW.vorhandene() if self.nur_vorhandene.isChecked() else []
      self.medium.blockSignals(True)
      self.medium.clear()
      for k, m in EB.MEDIEN.items():
         if not v or k in v:
            self.medium.addItem(m["name"], k)
      i = self.medium.findData(wahl)
      if i < 0 and v:
         i = self.medium.findData(EW.passend(self.bauform.currentData() if hasattr(self, "bauform") else "AA",
                                             wahl)[0])
      self.medium.setCurrentIndex(max(0, i))
      self.medium.blockSignals(False)
      if hasattr(self, "info"):
         self._medium_gewechselt()

   def _vorhandene(self):
      """Dialog „Vorhandene Etiketten“; danach Auswahl und Regel neu übernehmen.
      Dialog "labels on hand"; afterwards reload the choice and the rule."""
      d = VorhandeneDialog(self)
      if d.exec() == QtWidgets.QDialog.Accepted:
         v = EW.vorhandene()
         self.nur_vorhandene.setEnabled(bool(v))
         self.nur_vorhandene.setChecked(bool(v))
         alt = self.medium.currentData()
         self._medien_fuellen(EW.passend(self.bauform.currentData(), alt, self.art.currentData())[0])
         self.ungerade.blockSignals(True)
         self.ungerade.setCurrentIndex(max(0, self.ungerade.findData(EW.ungerade_regel())))
         self.ungerade.blockSignals(False)
         self._vorschau()

   def _alle(self):
      from .akkudb import _akkuliste, _nr_sort
      self.nummern.setText(", ".join(sorted((r["nummer"] for r in _akkuliste()), key=_nr_sort)))

   def _warteschlange_zeigen(self):
      """Zeile „Gesammelt“ nur zeigen, wenn etwas wartet. / show the "collected" row only if something waits."""
      n = EW.anzahl()
      self.ws_zeile.setVisible(n > 0)
      self.ws_text.setText(T.t("c_etiketten_bauform_dialog.etikett_en_warten_warteschlange") % n)

   def _warteschlange_leeren(self):
      """Gesammelte Etiketten nach Rückfrage verwerfen. / discard the collected labels after asking."""
      if QtWidgets.QMessageBox.question(self, T.t("c_etiketten_bauform_dialog.etiketten"),
                                        T.t("w_lotse.verwerfen_frage")) == QtWidgets.QMessageBox.Yes:
         EW.leeren()
      self._warteschlange_zeigen()

   def warteschlange_drucken(self, drucker=None):
      """Gesammelte Etiketten jetzt drucken (Druckerwahl wie beim Drucken). / print the collected labels now."""
      from . import drucken as DR
      ws = EW.warteschlange()
      if not ws:
         self._warteschlange_zeigen(); return None
      if drucker is None:
         cfg = dict(self.cfg(), medium=ws[0]["medium"] or self.cfg()["medium"])
         d = LpDruckDialog(self, None, cfg, len(ws), systemdialog=False)
         d.kopien.setEnabled(False)
         if d.exec() != QtWidgets.QDialog.Accepted:
            return None
         drucker = d.drucker.currentData()
      erg = DR.warteschlange_drucken(drucker)
      if not erg.get("ok"):
         QtWidgets.QMessageBox.warning(self, T.t("c_etiketten_bauform_dialog.etiketten"),
                                       T.t("c_etiketten_bauform_dialog.drucken_fehlgeschlagen") % erg.get("meldung"))
      else:
         _letzter_drucker_merken(drucker)
      self._warteschlange_zeigen()
      return erg

   def cfg(self):
      """Alle Einstellungen des Dialogs als dict (für Vorschau, Druck und Speichern).
      All dialog settings as a dict (for preview, printing and saving)."""
      return dict(bauform=self.bauform.currentData(), art=self.art.currentData() or "wickel",
                  medium=self.medium.currentData(), frei_b=self.frei_b.value(), frei_h=self.frei_h.value(),
                  fahne_b=self.fahne_b.value(), fahne_h=self.fahne_h.value(), flach_b=self.flach_b.value(),
                  flach_h=self.flach_h.value(), felder=[k for k, _ in EB.FELDER if self.felder[k].isChecked()],
                  code=self.code.currentData(), inhalt=self.inhalt.currentData(), falz=self.falz.isChecked(),
                  ft=self.ft.isChecked(),                       # Mac-App 0.9.3 / 0.9.3
                  drucker=self.drucker.currentData() or "",
                  bogen=dict(b=self.frei_b.value(), h=self.frei_h.value(), spalten=self.g_sp.value(),
                             zeilen=self.g_ze.value(), links=self.g_l.value(), oben=self.g_o.value(),
                             abstand_x=self.g_ax.value(), abstand_y=self.g_ay.value()))

   def _liste(self):
      return EB.nummern_text(self.nummern.text())

   # ------------------------------------------------------------------ Ereignisse / events
   def _nummern_geaendert(self, *a, erstes_mal=False):
      """Bei genau einem Akku (oder beim Öffnen) die Bauform aus seinen Daten vorschlagen.
      With exactly one battery (or on opening) suggest the cell size from its data."""
      liste = self._liste()
      if liste and (erstes_mal or len(liste) == 1):
         v = EB.bauform_vorschlag(liste[0])
         if v:
            self.bauform.setCurrentIndex(self.bauform.findData(v))
      self._vorschau()

   def _bauform_gewechselt(self, *a):
      """Arten der neuen Bauform anbieten (bisherige Art behalten, wenn möglich), dann Drucker-Vorgabe anwenden.
      Offer the kinds of the new cell size (keep the old kind if possible), then apply the printer preset."""
      alt = self.art.currentData() or self._art_vorgabe
      self.art.blockSignals(True)
      self.art.clear()
      namen = dict(EB.ARTEN)
      for k in EB.arten(self.bauform.currentData()):
         self.art.addItem(namen[k], k)
      i = self.art.findData(alt)
      self.art.setCurrentIndex(max(0, i))
      self.art.blockSignals(False)
      self._drucker_anwenden()

   def _drucker_anwenden(self, *a):
      """Drucker-Vorgabe auf Etikett und Art anwenden. / apply the printer preset to label and kind."""
      v = EB.drucker_vorgabe(self.drucker.currentData(), self.bauform.currentData())
      # Mac-App 0.9.2: das im Drucker eingelegte Etikett geht der Vorgabe je Bauform vor (wie der API-Weg).
      # 0.9.2: the label loaded in the printer wins over the preset per cell size (like the API path).
      geladen = getattr(self, "_geladen", None)
      if v and geladen and EW.erlaubt(geladen) and geladen in EB.MEDIEN:
         v = EW.passend(self.bauform.currentData(), geladen, v[1])
         if self.medium.findData(v[0]) < 0:
            self._medien_fuellen(v[0])
      if v and (EW.vorhandene() or EW.immer_diese()):
         # Mac-App 0.7.0: nie ein nicht vorhandenes Etikett vorschlagen / never suggest a label not on hand
         v = EW.passend(self.bauform.currentData(), v[0], v[1])
         if self.medium.findData(v[0]) < 0:
            self._medien_fuellen(v[0])
      if v:
         i = self.art.findData(v[1])
         if i >= 0:
            self.art.setCurrentIndex(i)
         # Mac-App 0.9.2: nur umschalten, wenn das Etikett in der Liste steht (findData -1 → leere Auswahl →
         # EB.MEDIEN[None] KeyError in _medium_gewechselt). / only switch if the label is in the list (findData -1
         # → empty selection → EB.MEDIEN[None] KeyError in _medium_gewechselt).
         j = self.medium.findData(v[0])
         if j >= 0:
            self.medium.setCurrentIndex(j)   # löst Vorschau aus / triggers preview
      self._vorschau()

   def _medium_gewechselt(self, *a):
      """Felder je Etikett ein-/ausblenden (freie Maße, Bogen-Raster, Startposition, freie Hälfte).
      Show/hide fields per label (free size, sheet grid, start position, free half)."""
      m = EB.MEDIEN[self.medium.currentData()]
      self.frei.setVisible(self.medium.currentData() in ("frei", "bogen:frei"))
      for w in (self.g_sp, self.g_ze, self.g_l, self.g_o, self.g_ax, self.g_ay):
         w.setEnabled(self.medium.currentData() == "bogen:frei")
      # Mac-App 0.7.0: „Beginnen bei“ nur für A4-Bögen; Rollen mit zwei Plätzen: Regel für die freie Hälfte
      # 0.7.0: start position only for A4 sheets; two-up rolls: rule for the free half
      self.start.setEnabled(m["art"] == "bogen")
      self.start_text.setEnabled(m["art"] == "bogen")
      if m["art"] != "bogen":
         self.start.setValue(1)
      self.ungerade_zeile.setVisible(EW.plaetze(self.cfg()) > 1)
      self._warteschlange_zeigen()
      self._vorschau()

   def _serie(self):
      liste = EB.serie(self.s_praefix.text().strip(), self.s_start.value(), self.s_anz.value(), self.s_stellen.value())
      self.nummern.setText(", ".join(liste))

   def _hinzu(self):
      """Einen Akku auswählen und an die Liste hängen. / pick a battery and append it to the list."""
      from .akkudb import akku_waehlen
      nr = akku_waehlen(self, T.t("c_etiketten_bauform_dialog.etikett"),
                        T.t("c_etiketten_bauform_dialog.etikett_welchen_akku"))
      if nr:
         liste = self._liste()
         if nr not in liste:
            self.nummern.setText(", ".join(liste + [nr]))

   def _vorschau(self, *a):
      """Vorschaubild und Infozeile (Größe, Code-Modul, Seite) neu berechnen; ohne Nummer mit Beispieldaten.
      Recompute the preview and info line (size, code module, page); without a number with sample data."""
      # DE: Während __init__ noch nicht alle Felder da sind, nichts tun. / EN: do nothing while __init__ is not done.
      if not hasattr(self, "info") or self.art.count() == 0:
         return
      cfg = self.cfg()
      liste = self._liste()
      nr = liste[0] if liste else "123"
      # Mac-App 0.9.3: Beispielname in der Programmsprache / sample name in the program language
      daten = None if liste else dict(name=EB._wort("Beispiel-Akku"), cnenn=2.0, gemessen=1.92, gemessen_am="12/26",
                                       kaufdatum="03/2024", typ="NiMH LSD")
      try:
         img, lay = EB.bild(nr, cfg, dpi=300, daten=daten, rahmen=True)
      except Exception as e:
         self.info.setText(T.t("c_etiketten_bauform_dialog.vorschau_moeglich") % e); return
      b, h, _, art = EB.groesse(cfg)
      # DE: Mac-App 0.9.3: Infozeilen Stück für Stück in der Programmsprache (Zahlen mit deren Dezimalzeichen)
      # EN: 0.9.3: info lines piece by piece in the program language (numbers with its decimal separator)
      from . import texte as _T
      u = _T.uebersetzen
      t = [T.KText("vm093b.etikett_mm") % (EB._z(b), EB._z(h))]
      ib, ih = EB.ideal(cfg["bauform"], cfg["art"], cfg)
      if ih:
         t.append(T.KText("vm093b.ideal_fuer") % (EB.BAUFORMEN[cfg["bauform"]]["name"], EB._z(ib), EB._z(ih)))
      c = lay["code"]
      if c:
         t.append(T.KText("vm093b.code_modul") % ("QR-Code" if c["typ"] == "qr" else "DataMatrix", c["text"],
                                           ("%.2f" % c["modul"]).replace(".", ",")))
      med = EB.MEDIEN[cfg["medium"]]
      if med.get("ppd"):
         t.append(u(T.KText("vm093b.seite_ppd") % (EB._z(med["seite"][0]), EB._z(med["seite"][1]), med["ppd"]))
                  + (u(T.KText("vm093b.zwei_je_seite")) if len(med.get("plaetze", [])) == 2 else "")
                  + (u(T.KText("vm093b.gedreht")) if med.get("drehen", True) else ""))
      if art == "endlos":
         t.append(T.KText("vm093b.endlos"))
      self.info.setText(" · ".join(u(x) for x in t)
                        + ("\n" + " ".join(u(x) for x in lay["hinweise"]) if lay["hinweise"] else ""))
      pm = QtGui.QPixmap.fromImage(img)
      self.bild.setPixmap(pm.scaled(QtCore.QSize(760, 260), QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))

   def _merken(self):
      """Aktuelle Einstellungen als JSON in der Konfiguration sichern. / store the current settings as JSON."""
      try:
         from .alcconfig import ALCCONFIG
         ALCCONFIG.put(NAME, "etikett_bauform", json.dumps(self.cfg()))
         ALCCONFIG.save()
      except Exception:
         pass

   def _pruefen(self):
      """Akkuliste oder None mit Hinweis, wenn leer. / battery list, or None with a message if empty."""
      liste = self._liste()
      if not liste:
         QtWidgets.QMessageBox.information(self, T.t("c_etiketten_bauform_dialog.etiketten"),
                                           T.t("c_etiketten_bauform_dialog.mindestens_akkunummer_serie_angeben"))
         return None
      return liste

   def _ueber_lp(self):
      """Mac-App 0.6.1: Etikettenrollen/-bänder (alles außer A4-Bögen) unter macOS und Linux per lp drucken statt
      über den Qt-Druckdialog – der setzt eine eigene Seitengröße „Custom“, die die Dymo-PPD ablehnt („unlösbarer
      Konflikt“). Mac-App 0.8.9: unter Windows derselbe kleine Dialog, gedruckt direkt mit QPrinter (drucken.py).
      0.6.1: label rolls/tapes (everything but A4 sheets) on macOS/Linux go through lp instead of the Qt print
      dialog, which sets a "Custom" page size the Dymo PPD rejects. 0.8.9: on Windows the same small dialog, printed
      directly with QPrinter (drucken.py)."""
      return EB.MEDIEN[self.cfg()["medium"]].get("art") != "bogen"

   def lp_drucken(self, liste, drucker, kopien=None):
      """PDF in exakter Größe mit dem Qt-freien PDF-Schreiber (etiketten_pdf, derselbe Weg wie der Kopflos-Druck –
      am Dymo LW 320 mit 11353 bestätigt) erzeugen und per lp senden. Liefert dict(ok, meldung).
      create the exact-size PDF with the Qt-free writer (same path as headless printing, confirmed on the LW 320)
      and send it with lp."""
      import tempfile
      from . import drucken as DR
      from . import etiketten_pdf
      cfg = self.cfg()
      start = self.start.value() - 1 if EW.ist_bogen(cfg) else 0
      if DR._ist_windows():
         # Mac-App 0.8.9: Windows – direkt mit QPrinter statt PDF+lp / Windows – directly with QPrinter
         return DR.win_etiketten_drucken(liste, drucker, cfg, start,
                                         self.kopien.value() if kopien is None else kopien, self.rahmen.isChecked())
      roh, _n, _ppd = etiketten_pdf.pdf_bytes(liste, cfg, start, self.kopien.value() if kopien is None else kopien,
                                              self.rahmen.isChecked())
      fd, pfad = tempfile.mkstemp(prefix="akku-etikett-", suffix=".pdf")
      try:
         with os.fdopen(fd, "wb") as f:
            f.write(roh)
         return DR.pdf_drucken(pfad, drucker, cfg)
      finally:
         try:
            os.unlink(pfad)
         except OSError:
            pass

   def aufteilen(self, liste, fuer_pdf=False):
      """Mac-App 0.7.0: Akkuliste × Kopien für Rollen mit zwei Plätzen je Seite nach der Regel „freie Hälfte“
      aufteilen. Liefert dict(drucken, gesammelt, aufgefuellt). / split for two-up rolls by the free-half rule."""
      cfg = self.cfg()
      if EW.plaetze(cfg) <= 1:
         return dict(drucken=[n for n in liste for _ in range(self.kopien.value())], gesammelt=[], aufgefuellt=0)
      regel = self.ungerade.currentData()
      if fuer_pdf and regel == "sammeln":
         regel = "leer"
      return EW.aufteilen(liste, cfg, regel, self.kopien.value())

   def drucken(self):
      """Drucken: Rollen/Bänder über den kleinen Druckdialog (lp bzw. Windows-QPrinter), A4-Bögen über den
      Systemdruckdialog. / print: rolls/tapes via the small print dialog, A4 sheets via the system print dialog."""
      liste = self._pruefen()
      if not liste:
         return
      if self._ueber_lp():
         d = LpDruckDialog(self, self.bild.pixmap(), self.cfg(), len(liste) * self.kopien.value())
         r = d.exec()
         if r == WIN_SYSTEMDIALOG:
            # Mac-App 0.8.9: Windows – doch über den Systemdruckdialog / Windows – system print dialog after all
            self.kopien.setValue(d.kopien.value())
            self._systemdialog(liste)
            return
         if r != QtWidgets.QDialog.Accepted:
            return
         self.kopien.setValue(d.kopien.value())
         t = self.aufteilen(liste)
         try:
            erg = self.lp_drucken(t["drucken"], d.drucker.currentData(), kopien=1) if t["drucken"] else \
                  dict(ok=True, meldung=T.KText("c_etiketten_bauform_dialog.nur_gesammelt"))
         except Exception as e:
            erg = dict(ok=False, meldung=str(e))
         if not erg.get("ok"):
            if t.get("regel") == "sammeln":
               # schon Gesammelte, die mitgedruckt werden sollten, zurück in die Warteschlange
               # previously collected labels that were to be printed go back into the queue
               EW.einreihen(t["drucken"], self.cfg())
            QtWidgets.QMessageBox.warning(self, T.t("c_etiketten_bauform_dialog.etiketten"),
                                          T.t("c_etiketten_bauform_dialog.drucken_fehlgeschlagen") % erg.get("meldung"))
            return
         if t["gesammelt"]:
            QtWidgets.QMessageBox.information(
               self, T.t("c_etiketten_bauform_dialog.etiketten"), T.t("c_etiketten_bauform_dialog.etikett_en_gesammelt_naechsten") % (len(t["gesammelt"]), EW.anzahl()))
         _letzter_drucker_merken(d.drucker.currentData())
         self._merken()
         self.accept()
         return
      self._systemdialog(liste)

   def _systemdialog(self, liste):
      """Drucken über den Qt-/Systemdruckdialog (A4-Bögen; Windows auf Wunsch). / print via the system dialog."""
      from PySide6 import QtPrintSupport
      pr = QtPrintSupport.QPrinter(QtPrintSupport.QPrinter.HighResolution)
      pr.setFullPage(True)
      pr.setDocName("Akku-Etiketten")
      med = EB.MEDIEN[self.cfg()["medium"]]
      if med.get("seite"):
         # Seite wie in der PPD schon im Druckdialog vorwählen / preselect the PPD page size in the print dialog
         from PySide6 import QtCore
         pr.setPageSize(QtGui.QPageSize(QtCore.QSizeF(*med["seite"]), QtGui.QPageSize.Millimeter, med.get("ppd", ""),
                                        QtGui.QPageSize.ExactMatch))
      if QtPrintSupport.QPrintDialog(pr, self).exec() != QtWidgets.QDialog.Accepted:
         return
      try:
         EB.pdf(liste, pr, self.cfg(), self.start.value() - 1, self.kopien.value(), self.rahmen.isChecked())
      except Exception as e:
         QtWidgets.QMessageBox.warning(self, T.t("c_etiketten_bauform_dialog.etiketten"),
                                       T.t("c_etiketten_bauform_dialog.drucken_fehlgeschlagen") % e); return
      self._merken()
      self.accept()

   def speichern(self):
      """Etiketten als PDF in exakter Größe sichern (bei zwei Plätzen je Seite schon aufgeteilt).
      Save the labels as an exact-size PDF (already split for two-up rolls)."""
      liste = self._pruefen()
      if not liste:
         return
      try:
         from . import plattform
         ordner = plattform.dokumente_ordner()
      except Exception:
         ordner = os.path.expanduser("~")
      # Mac-App 0.9.3 (achter Windows-Test): vorgeschlagener Dateiname in der Programmsprache
      # 0.9.3 (eighth Windows test): suggested file name in the program language
      from . import texte as _TXT
      vorschlag = os.path.join(ordner, _TXT.t("dateiname.etiketten_bauform", bauform=self.bauform.currentData(),
                                              akkus="-".join(liste[:3]) + ("…" if len(liste) > 3 else "")))
      # Mac-App 0.8.8: „Speichern“ / „Speichern und öffnen“ statt automatisch öffnen / two buttons instead of auto-open
      from .speichern import speichern_unter, oeffnen_falls
      pfad, oeffnen = speichern_unter(self, T.KText("vm093g.dlg_etiketten_sichern"), vorschlag, "PDF (*.pdf)", "pdf")
      if not pfad:
         return
      if not pfad.lower().endswith(".pdf"):
         pfad += ".pdf"
      try:
         if EW.plaetze(self.cfg()) > 1:
            EB.pdf(self.aufteilen(liste, fuer_pdf=True)["drucken"], pfad, self.cfg(), 0, 1, self.rahmen.isChecked())
         else:
            EB.pdf(liste, pfad, self.cfg(), self.start.value() - 1 if EW.ist_bogen(self.cfg()) else 0,
                   self.kopien.value(), self.rahmen.isChecked())
      except Exception as e:
         QtWidgets.QMessageBox.warning(self, T.t("c_etiketten_bauform_dialog.etiketten"),
                                       T.t("c_etiketten_bauform_dialog.pdf_konnte_erzeugt") % e); return
      self._merken()
      oeffnen_falls(pfad, oeffnen)
      self.accept()


def _letzter_drucker():
   """Name des zuletzt benutzten Druckers oder "". / name of the last used printer or ""."""
   try:
      from .alcconfig import ALCCONFIG
      return ALCCONFIG.get(NAME, "etikett_lp_drucker", "") or ""
   except Exception:
      return ""


def _letzter_drucker_merken(name):
   """Zuletzt benutzten Drucker merken. / remember the last used printer."""
   try:
      from .alcconfig import ALCCONFIG
      ALCCONFIG.put(NAME, "etikett_lp_drucker", name or "")
   except Exception:
      pass


class LpDruckDialog(QtWidgets.QDialog):
   """Mac-App 0.6.1: kleiner Druckdialog für Etikettendrucker (CUPS): Drucker aus lpstat, Kopien je Akku, Vorschau.
   Gedruckt wird erst nach „Drucken“. / small print dialog for label printers: queue from lpstat, copies, preview."""

   def __init__(self, parent, vorschau, cfg, anzahl, systemdialog=True):
      """Vorschau, Druckerwahl und Kopienzahl aufbauen; ohne Drucker bleibt „Drucken“ gesperrt.
      Build preview, printer choice and copies; without a printer "Drucken" stays disabled."""
      super().__init__(parent)
      from . import drucken as DR
      self.setWindowTitle(T.t("recht.drucken"))
      lay = QtWidgets.QVBoxLayout(self)
      if vorschau is not None and not vorschau.isNull():
         b = QtWidgets.QLabel()
         b.setPixmap(vorschau.scaled(QtCore.QSize(420, 160), QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))
         b.setAlignment(QtCore.Qt.AlignCenter); b.setStyleSheet("background: #ddd")
         lay.addWidget(b)
      form = QtWidgets.QFormLayout()
      self.drucker = QtWidgets.QComboBox()
      liste = DR.drucker_liste()
      med = EB.MEDIEN[cfg["medium"]]
      for d in liste:
         self.drucker.addItem(d["name"] + (T.t("c_etiketten_bauform_dialog.standard") if d["standard"] else ""),
                              d["name"])
      # Vorwahl: zuletzt benutzt, sonst ein Etikettendrucker passend zur Vorgabe, sonst der Standarddrucker
      # preselect: last used, else a label printer matching the preset, else the default printer
      wahl = _letzter_drucker()
      if not any(d["name"] == wahl for d in liste):
         p = cfg.get("drucker") or ""
         wahl = next((d["name"] for d in liste if p and d.get("profil") == p), "") or \
                next((d["name"] for d in liste if d.get("dymo") and med.get("ppd", "").startswith("w")), "") or \
                next((d["name"] for d in liste if d["standard"]), "")
      self.drucker.setCurrentIndex(max(0, self.drucker.findData(wahl)))
      form.addRow(T.t("app_allgemein.drucker"), self.drucker)
      self.kopien = QtWidgets.QSpinBox(); self.kopien.setRange(1, 50)
      self.kopien.setValue(max(1, parent.kopien.value() if hasattr(parent, "kopien") else 1))
      form.addRow(T.t("c_etiketten_bauform_dialog.etiketten_je_akku"), self.kopien)
      lay.addLayout(form)
      windows = DR._ist_windows()
      info = QtWidgets.QLabel(TXT_WIN_INFO if windows else (T.t("c_etiketten_bauform_dialog.seite_mm_ohne_skalierung") % (
         med.get("ppd") or T.t("c_etiketten_bauform_dialog.seite_frei"), EB._z(med["seite"][0]), EB._z(med["seite"][1]))
                               if med.get("seite") else T.t("c_etiketten_bauform_dialog.seite_etikettengroesse_ohne_skalierung")) +
                              T.t("c_etiketten_bauform_dialog.gesendet_pdf_lp_cups"))
      info.setWordWrap(True); info.setStyleSheet("color: gray")
      lay.addWidget(info)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
      self.ok = bb.addButton(T.t("app_anlegen.drucken"), QtWidgets.QDialogButtonBox.AcceptRole)
      bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
      if windows and systemdialog and getattr(parent, "_systemdialog", None) is not None:
         # Mac-App 0.8.9: der Windows-Systemdruckdialog bleibt erreichbar / the Windows system dialog stays reachable
         sd = bb.addButton(TXT_WIN_SYSTEMDIALOG, QtWidgets.QDialogButtonBox.ActionRole)
         sd.clicked.connect(lambda: self.done(WIN_SYSTEMDIALOG))
      lay.addWidget(bb)
      if not liste and windows:
         self.ok.setEnabled(False)
         info.setText(TXT_WIN_KEIN_DRUCKER)
      elif not liste:
         self.ok.setEnabled(False)
         info.setText(T.t("c_etiketten_bauform_dialog.kein_drucker_eingerichtet_lpstat"))


class VorhandeneDialog(QtWidgets.QDialog):
   """Mac-App 0.7.0: „Vorhandene Etiketten“ – Rollen/Bögen anhaken, „immer diese verwenden“, „Etikett drucken?“
   nach Anlegen/Erstaufnahme, freie Hälfte bei ungerader Anzahl.
   0.7.0: labels on hand, "always use this one", "print label?" after creating, free half with an odd count."""

   def __init__(self, parent=None):
      """Liste zum Anhaken (ohne reine PPD-Seiten) und die drei Auswahlfelder aufbauen.
      Build the tick list (without plain PPD pages) and the three choice fields."""
      super().__init__(parent)
      self.setObjectName("etiketten_vorhanden")
      self.setWindowTitle(T.t("c_etiketten_bauform_dialog.vorhandene_etiketten_2"))
      lay = QtWidgets.QVBoxLayout(self)
      t = QtWidgets.QLabel(T.t("c_etiketten_bauform_dialog.welche_etiketten_rollen_baender"))
      t.setWordWrap(True)
      lay.addWidget(t)
      self.liste = QtWidgets.QListWidget()
      v = EW.vorhandene()
      for k, m in EB.MEDIEN.items():
         if k.startswith("ppd:"):
            continue
         # Mac-App 0.9.3: Name in der Programmsprache (Schlüssel steht in UserRole) / name in the program language
         from . import texte as _T
         it = QtWidgets.QListWidgetItem(_T.uebersetzen(m["name"]))
         it.setData(QtCore.Qt.UserRole, k)
         it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
         it.setCheckState(QtCore.Qt.Checked if k in v else QtCore.Qt.Unchecked)
         self.liste.addItem(it)
      self.liste.itemChanged.connect(self._immer_fuellen)
      lay.addWidget(self.liste, 1)
      form = QtWidgets.QFormLayout()
      self.immer = QtWidgets.QComboBox()
      form.addRow(T.t("c_etiketten_bauform_dialog.immer_diese_verwenden"), self.immer)
      self.nach = QtWidgets.QComboBox()
      for k, t in EW.NACH_ANLEGEN:
         self.nach.addItem(t, k)
      self.nach.setCurrentIndex(max(0, self.nach.findData(EW.nach_anlegen())))
      form.addRow(T.t("c_etiketten_bauform_dialog.etikett_drucken_nach_anlegen"), self.nach)
      self.ungerade = QtWidgets.QComboBox()
      for k, t in EW.UNGERADE:
         self.ungerade.addItem(t, k)
      self.ungerade.setCurrentIndex(max(0, self.ungerade.findData(EW.ungerade_regel())))
      form.addRow(T.t("c_etiketten_bauform_dialog.freie_haelfte_ungerader_anzahl"), self.ungerade)
      lay.addLayout(form)
      hinweis = QtWidgets.QLabel(T.t("c_etiketten_bauform_dialog.immer_diese_gilt_alle"))
      hinweis.setWordWrap(True); hinweis.setStyleSheet("color: gray")
      lay.addWidget(hinweis)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
      bb.accepted.connect(self.speichern); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self._immer_fuellen()
      self.immer.setCurrentIndex(max(0, self.immer.findData(EW.immer_diese())))
      self.resize(560, 560)

   def angehakt(self):
      return [self.liste.item(i).data(QtCore.Qt.UserRole) for i in range(self.liste.count())
              if self.liste.item(i).checkState() == QtCore.Qt.Checked]

   def _immer_fuellen(self, *a):
      """Auswahl „Immer diese“ aus den angehakten Etiketten neu füllen, alte Wahl halten.
      Refill the "always this one" choice from the ticked labels, keep the old choice."""
      alt = self.immer.currentData()
      self.immer.blockSignals(True)
      self.immer.clear()
      self.immer.addItem(T.t("c_etiketten_bauform_dialog.nein_je_bauform_passend"), "")
      for k in self.angehakt():
         self.immer.addItem(EB.MEDIEN[k]["name"], k)
      self.immer.setCurrentIndex(max(0, self.immer.findData(alt)))
      self.immer.blockSignals(False)

   def speichern(self):
      """Alle Einstellungen des Dialogs übernehmen. / store all settings of the dialog."""
      EW.vorhandene_setzen(self.angehakt())
      EW.immer_setzen(self.immer.currentData() or "")
      EW.nach_anlegen_setzen(self.nach.currentData())
      EW.ungerade_setzen(self.ungerade.currentData())
      self.accept()


def oeffnen(parent, nummern=None):
   """Dialog öffnen (nummern vorbelegt). / open the dialog."""
   return BauformDialog(parent, nummern).exec()


def nach_anlegen(parent, nummer):
   """Mac-App 0.7.0: „Etikett drucken?“ nach Anlegen bzw. Erstaufnahme (Einstellung fragen/immer/nie). Liefert
   True, wenn der Etikettendialog geöffnet wurde. / "print label?" after creating or first check-in."""
   w = EW.nach_anlegen()
   if w == "nie" or not nummer:
      return False
   if w == "fragen":
      box = QtWidgets.QMessageBox(parent)
      box.setWindowTitle(T.t("c_etiketten_bauform_dialog.etikett"))
      box.setText(T.t("c_etiketten_bauform_dialog.etikett_akku_drucken") % nummer)
      ja = box.addButton(T.t("c_etiketten_bauform_dialog.drucken"), QtWidgets.QMessageBox.YesRole)
      box.addButton(T.t("knopf.nein"), QtWidgets.QMessageBox.NoRole)
      immer = box.addButton(T.t("c_etiketten_bauform_dialog.immer"), QtWidgets.QMessageBox.ActionRole)
      nie = box.addButton(T.t("c_etiketten_bauform_dialog.nie_fragen"), QtWidgets.QMessageBox.ActionRole)
      box.exec()
      k = box.clickedButton()
      if k is nie:
         EW.nach_anlegen_setzen("nie"); return False
      if k is immer:
         EW.nach_anlegen_setzen("immer")
      elif k is not ja:
         return False
   oeffnen(parent, [nummer])
   return True
