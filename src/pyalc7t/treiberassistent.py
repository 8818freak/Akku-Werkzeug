# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später), Version 3.4:
# Treiber-Assistent – kleiner Helfer für Abwandlungen vorhandener Ladetreiber (Vererbung „basiert_auf“):
# Basistreiber wählen → Name/Hersteller/Quelle, Kanalzahl, Stromgrenzen je Kanal und Akkutypen ändern →
# Plausibilitätsprüfung → Test gegen den Emulator (der Emulator nutzt den neuen Treiber) → speichern als
# eigener Treiber, exportieren oder einreichen. Kein Protokoll-Designer von Null. Neue Treiber tragen
# status = "ungeprüft": Schreibbefehle erst nach Bestätigung je Gerät.
# Driver assistant – small helper for variants of existing drivers (inheritance "basiert_auf"): choose a base,
# change name/maker/source, channel count, current limits and battery types → check → test against the
# emulator → save/export/submit. No protocol designer from scratch. New drivers are marked "ungeprüft".
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import copy
import re

from . import treiberdatei as T
from . import tomlschreiber
from . import texte as _TX   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue


def schluessel_aus(name):
   """Name → Treiberschlüssel (Kleinbuchstaben, Umlaute ausgeschrieben, nur a–z 0–9 . _ -).
   name → driver key (lower case, umlauts spelled out, only a–z 0–9 . _ -)."""
   t = (name or "").lower()
   for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
      t = t.replace(a, b)
   return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9._-]+", "-", t)).strip("-.") or "eigener-treiber"


def entwurf(basis, schluessel, name, hersteller="", quelle="", hinweis="", anzahl=None, grenzen=None, akkutypen=None):
   """Kind-Treiber als dict (nur die Abweichungen + Pflichtangaben). basis: Beschreibung des Basistreibers.
   grenzen: {kanal: (i_laden, i_entladen)}; akkutypen: Liste der behaltenen Codes (None = alle).
   child driver as dict (only the differences + required items)."""
   d = {"basiert_auf": basis.schluessel, "schluessel": schluessel, "name": name, "getestet": False,
        "status": _TX.kennung("ungeprüft"), "reihenfolge": 200}
   if hersteller:
      d["hersteller"] = hersteller
   d["quelle"] = quelle or _TX.t("c_treiberassistent.quelle_abwandlung", "de", name=basis.name, kenn=basis.schluessel)
   d["hinweis"] = hinweis or _TX.t("c_treiberassistent.hinweis_vorgabe", "de")
   k_basis = basis.daten.get("kanaele", {})
   n = int(anzahl or basis.kanaele)
   if not 1 <= n <= basis.kanaele:
      raise ValueError(_TX.t("c_treiberassistent.kanalzahl", n=basis.kanaele))
   kan = {}
   if n != basis.kanaele:
      kan["anzahl"] = n
      kan["geteilt"] = [g for g in k_basis.get("geteilt", []) if int(g["kanal"]) <= n and int(g["mit"]) <= n]
      kan["endstufen_paare"] = [p for p in k_basis.get("endstufen_paare", []) if max(p) <= n]
      # Mac-App 3.6: Gruppen gemeinsamer Ladeleistung nur, wenn alle Kanäle bleiben / shared-power groups only if complete
      kan["leistung_gemeinsam"] = [g for g in k_basis.get("leistung_gemeinsam", []) if max(g["kanaele"]) <= n]
      kan["aktivator"] = [k for k in k_basis.get("aktivator", []) if k <= n]
      schritte = basis.daten.get("pruefung", {}).get("schritte")
      if schritte:
         neu = []
         for st in schritte:
            st = dict(st)
            if st.get("kanaele"):
               st["kanaele"] = [k for k in st["kanaele"] if k <= n]
               if not st["kanaele"]:
                  continue
            neu.append(st)
         d["pruefung"] = {"schritte": neu}
   gr = [dict(g) for g in k_basis.get("grenzen", []) if int(g["kanal"]) <= n]
   geaendert = n != basis.kanaele
   for g in gr:
      w = (grenzen or {}).get(int(g["kanal"]))
      if w and (float(w[0]) != g.get("i_laden") or float(w[1]) != g.get("i_entladen")):
         g["i_laden"], g["i_entladen"] = float(w[0]), float(w[1])
         geaendert = True
   if geaendert:
      kan["grenzen"] = gr
   if kan:
      d["kanaele"] = kan
   if akkutypen is not None:
      behalten = [copy.deepcopy(t) for t in basis.akkutypen if t.get("code") in set(akkutypen)]
      if len(behalten) != len(basis.akkutypen):
         d["akkutypen"] = behalten
   return d


def pruefen(d):
   """Prüft einen Entwurf auf Plausibilität; liefert (aufgelöstes dict | None, Fehlerliste, Hinweise).
   checks a draft for plausibility; returns (resolved dict | None, errors, notes)."""
   hinweise = []
   if not re.match(r"^[a-z0-9][a-z0-9._-]*$", d.get("schluessel", "")):
      return None, [_TX.t("c_treiberassistent.schluessel_zeichen")], []
   vorhanden = T.beschreibung(d["schluessel"])
   if vorhanden is not None and vorhanden.herkunft != "eigen":
      return None, [_TX.t("c_treiberassistent.schluessel_vorhanden", kenn=d["schluessel"], name=vorhanden.name)], []
   if vorhanden is not None:
      hinweise.append(_TX.t("c_treiberassistent.ersetzt_eigenen", name=vorhanden.name))
   try:
      erg = T._aufloesen(d, "<Entwurf>", T._alle_roh()[0])
   except T.TreiberdateiFehler as e:
      return None, e.meldungen, hinweise
   fehler = T.pruefen(erg, "<Entwurf>")
   basis = T.beschreibung(d["basiert_auf"])
   if basis is not None and not fehler:
      for k, g in {int(g["kanal"]): g for g in erg.get("kanaele", {}).get("grenzen", [])}.items():
         gb = basis.grenzen.get(k)
         if gb and (g["i_laden"] > gb["i_laden"] or g["i_entladen"] > gb["i_entladen"]):
            hinweise.append(_TX.t("c_treiberassistent.strom_ueber_basis", kanal=k, laden=_zahl(g["i_laden"]),
                                 entladen=_zahl(g["i_entladen"]), basis_laden=_zahl(gb["i_laden"]),
                                 basis_entladen=_zahl(gb["i_entladen"])))
   return erg, fehler, hinweise


def _zahl(x, n=2):
   """Mac-App 0.9.4: Stromwert für die Anzeige mit dem Dezimalzeichen der Programmsprache (Deutsch Komma, Englisch
   Punkt). / 0.9.4: current value for display with the decimal mark of the program language (German comma, English
   point)."""
   return _TX.Zahl(x, n).text(_TX.sprache())


def text(d):
   """Entwurf als TOML-Text mit Kopfkommentar. / the draft as TOML text with a header comment."""
   # Mac-App 0.9.3.1: Kopf der Treiberdatei wie bisher deutsch + englisch / file header German + English as before
   kopf = [_TX.t("c_treiberassistent.kopf_name", "de", name=d.get("name", "")),
           _TX.t("c_treiberassistent.kopf_basis", "de", basis=d.get("basiert_auf", "")),
           _TX.t("c_treiberassistent.kopf_en", "en")]
   return tomlschreiber.dumps(d, kopf)


def emulator_test(d):
   """Entwurf gegen den Emulator testen (Lesen, Grenzen, Schreiben eines Stroms). Liefert (ok, Zeilen).
   Nur Emulator – nie eine echte Schnittstelle. / test against the emulator only."""
   from . import emulator as E, treiber_alc8xxx as A8
   erg, fehler, _h = pruefen(d)
   if fehler:
      return False, [_TX.t("c_treiberassistent.pruefung", fehler=f) for f in fehler]
   b = T.Beschreibung(erg, "<Entwurf>", True, "eigen")
   b.ungeprueft = False                 # Emulator ist kein Gerät / the emulator is no device
   z = []
   if b.protokoll not in ("elv-stx", "elv-alm"):
      return True, [_TX.t("c_treiberassistent.protokoll_ohne_emulator", protokoll=b.protokoll)]
   emu = E.aus_beschreibung(b, 3000)
   if b.protokoll == "elv-alm":
      from . import treiber_alm                   # Mac-App 3.7
      t = treiber_alm.AlmTreiber("emulator", b.schluessel, seriell=E.FakeSeriell(emu), beschreibung=b)
   else:
      t = A8.Alc8xxxTreiber("emulator", b.schluessel, seriell=E.FakeSeriell(emu), beschreibung=b)
   try:
      # kein open(): das Treiberobjekt bekommt den Emulator direkt (FakeSeriell), nie eine Schnittstelle
      # no open(): the driver gets the emulator directly, never a port
      v = t.verbinden()
      z.append(_TX.t("c_treiberassistent.verbunden", modell=v.get("modell", v.get("kennung")), version=_TX.uebersetzen(v.get("version", ""))))
      for k in range(1, b.kanaele + 1):
         u = t.read_Mess(k)
         g = b.grenzen.get(k, {})
         z.append(_TX.t("c_treiberassistent.kanal_messung", kanal=k, ok="ok" if u is not None else "–",
                        laden=_zahl(g.get("i_laden", 0)), entladen=_zahl(g.get("i_entladen", 0))))
      k = 1
      il = min(0.1, b.grenzen.get(k, {}).get("i_laden", 0.1))
      t.write_ILad(k, il)
      z.append(_TX.t("c_treiberassistent.ladestrom_vorgemerkt", strom=_zahl(il)))
      z.append(_TX.t("c_treiberassistent.akkutypen", liste=", ".join("%s (%s)" % (a.get("name"), a.get("app")) for a in b.akkutypen)))
      ok = True
   except Exception as e:
      z.append(_TX.t("c_treiberassistent.fehler_zeile", fehler=_TX.uebersetzen(str(e))))
      ok = False
   finally:
      try:
         t.close()
      except Exception:
         pass
   return ok, z


def speichern(d):
   """Als eigenen Treiber speichern. / save as own driver."""
   import os
   o = T.eigener_ordner()
   os.makedirs(o, exist_ok=True)
   p = os.path.join(o, d["schluessel"] + T.ENDUNG)
   with open(p, "w", encoding="utf-8") as f:
      f.write(text(d))
   T.alle(True)
   try:
      from . import treiber
      treiber.modelle(True)
   except Exception:
      _plog.warning("speichern: Treiberliste neu lesen", exc_info=True)
   return p


# --------------------------------------------------------------------------- Oberfläche / UI
def _klasse():
   """Baut die Dialogklasse erst bei Bedarf, damit das Modul ohne Qt importierbar bleibt.
   builds the dialog class only when needed so the module stays importable without Qt."""
   from PySide6 import QtWidgets, QtCore

   class Assistent(QtWidgets.QDialog):
      """Dialog des Treiber-Assistenten. / the driver assistant dialog."""
      def __init__(self, parent=None):
         """Baut Basiswahl, Angaben, Kanaltabelle, Akkutypen, Bericht und Knöpfe auf.
         builds base choice, details, channel table, battery types, report and buttons."""
         super().__init__(parent)
         self.setWindowTitle(_TX.t("c_treiberassistent.titel"))
         self.resize(760, 680)
         lay = QtWidgets.QVBoxLayout(self)
         l = QtWidgets.QLabel(_TX.t("c_treiberassistent.einleitung"))
         l.setWordWrap(True); lay.addWidget(l)
         form = QtWidgets.QFormLayout()
         self.basis = QtWidgets.QComboBox()
         for b in T.alle()[0]:
            self.basis.addItem("%s (%s)" % (b.name, b.schluessel), b.schluessel)
         form.addRow(_TX.t("c_treiberassistent.basistreiber"), self.basis)
         self.name = QtWidgets.QLineEdit(); form.addRow(_TX.t("c_treiberassistent.name"), self.name)
         self.schl = QtWidgets.QLineEdit(); form.addRow(_TX.t("c_treiberassistent.schluessel"), self.schl)
         self.name.textEdited.connect(lambda t: self.schl.setText(schluessel_aus(t)))
         self.herst = QtWidgets.QLineEdit(); form.addRow(_TX.t("c_treiberassistent.hersteller"), self.herst)
         self.quelle = QtWidgets.QLineEdit(); self.quelle.setPlaceholderText(_TX.t("c_treiberassistent.quelle_tip"))
         form.addRow(_TX.t("c_treiberassistent.quelle"), self.quelle)
         self.hinweis = QtWidgets.QLineEdit(); form.addRow(_TX.t("c_treiberassistent.hinweis"), self.hinweis)
         self.anzahl = QtWidgets.QSpinBox(); form.addRow(_TX.t("c_treiberassistent.kanaele"), self.anzahl)
         lay.addLayout(form)
         self.tab = QtWidgets.QTableWidget(0, 3)
         self.tab.setHorizontalHeaderLabels([_TX.t("c_treiberassistent.spalte_kanal"), _TX.t("c_treiberassistent.spalte_laden"),
                                             _TX.t("c_treiberassistent.spalte_entladen")])
         self.tab.horizontalHeader().setStretchLastSection(True)
         lay.addWidget(self.tab, 1)
         self.typen = QtWidgets.QListWidget(); self.typen.setMaximumHeight(130)
         lay.addWidget(QtWidgets.QLabel(_TX.t("c_treiberassistent.akkutypen_wahl"))); lay.addWidget(self.typen)
         self.bericht = QtWidgets.QTextBrowser(); self.bericht.setMaximumHeight(150); lay.addWidget(self.bericht)
         hb = QtWidgets.QHBoxLayout()
         for t, fn in ((_TX.t("c_treiberassistent.pruefen_knopf"), self._pruefen), (_TX.t("c_treiberassistent.emulator_knopf"), self._emu),
                       (_TX.t("c_treiberassistent.speichern_knopf"), self._speichern),
                       (_TX.t("c_treiberassistent.export_knopf"), self._export), (_TX.t("c_treiberassistent.einreichen_knopf"), self._einreichen)):
            b = QtWidgets.QPushButton(t); b.clicked.connect(fn); hb.addWidget(b)
         hb.addStretch(1)
         zu = QtWidgets.QPushButton(_TX.t("c_treiberassistent.schliessen_knopf")); zu.clicked.connect(self.reject); hb.addWidget(zu)
         lay.addLayout(hb)
         self.basis.currentIndexChanged.connect(self._basis_gewechselt)
         self.anzahl.valueChanged.connect(self._kanaele)
         self._basis_gewechselt()
         self.gespeichert = False

      def _b(self):
         return T.beschreibung(self.basis.currentData())

      def _basis_gewechselt(self, *a):
         """Neuer Basistreiber: Name, Schlüssel, Hersteller und Kanalzahl daraus vorbelegen.
         new base driver: preset name, key, maker and channel count from it."""
         b = self._b()
         self.name.setText(_TX.t("c_treiberassistent.eigene_fassung", name=b.name)); self.schl.setText(schluessel_aus(b.schluessel + "-eigen"))
         self.herst.setText(b.hersteller)
         self.anzahl.blockSignals(True); self.anzahl.setRange(1, b.kanaele); self.anzahl.setValue(b.kanaele)
         self.anzahl.blockSignals(False)
         self._kanaele()
         self.typen.clear()
         for t in b.akkutypen:
            it = QtWidgets.QListWidgetItem(_TX.t("c_treiberassistent.typ_zeile", name=t.get("name"), code=t.get("code"), app=t.get("app")))
            it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable); it.setCheckState(QtCore.Qt.Checked)
            it.setData(QtCore.Qt.UserRole, t.get("code")); self.typen.addItem(it)

      def _kanaele(self, *a):
         """Kanaltabelle auf die gewählte Anzahl bringen, Stromgrenzen vom Basistreiber.
         sizes the channel table to the chosen count, current limits from the base driver."""
         b = self._b()
         n = self.anzahl.value()
         self.tab.setRowCount(n)
         for k in range(1, n + 1):
            g = b.grenzen.get(k, {"i_laden": 1.0, "i_entladen": 1.0})
            self.tab.setItem(k - 1, 0, QtWidgets.QTableWidgetItem(str(k)))
            self.tab.item(k - 1, 0).setFlags(QtCore.Qt.ItemIsEnabled)
            for sp, f in ((1, "i_laden"), (2, "i_entladen")):
               if self.tab.item(k - 1, sp) is None:
                  self.tab.setItem(k - 1, sp, QtWidgets.QTableWidgetItem(("%g" % g[f]).replace(".", ",")))

      def entwurf(self):
         """Eingaben des Dialogs → Treiberentwurf; Komma als Dezimalzeichen wird angenommen.
         dialog inputs → driver draft; a comma as decimal separator is accepted."""
         gr = {}
         for r in range(self.tab.rowCount()):
            try:
               gr[r + 1] = (float(self.tab.item(r, 1).text().replace(",", ".")), float(self.tab.item(r, 2).text().replace(",", ".")))
            except (AttributeError, ValueError):
               raise ValueError(_TX.t("c_treiberassistent.strom_keine_zahl", kanal=r + 1))
         codes = [self.typen.item(i).data(QtCore.Qt.UserRole) for i in range(self.typen.count())
                  if self.typen.item(i).checkState() == QtCore.Qt.Checked]
         return entwurf(self._b(), self.schl.text().strip(), self.name.text().strip(), self.herst.text().strip(),
                        self.quelle.text().strip(), self.hinweis.text().strip(), self.anzahl.value(), gr, codes)

      def _zeigen(self, zeilen, ok):
         """Bericht grün (ok) oder rot zeigen, Text HTML-sicher. / shows the report green (ok) or red, HTML-escaped."""
         farbe = "#080" if ok else "#c00"
         self.bericht.setHtml("<div style='color:%s'>%s</div>" % (farbe, "<br>".join(
            str(z).replace("&", "&amp;").replace("<", "&lt;") for z in zeilen)))

      def _gepruefter_entwurf(self):
         """Entwurf bauen und prüfen; bei Fehlern Bericht zeigen und None liefern.
         builds and checks the draft; on errors shows the report and returns None."""
         try:
            d = self.entwurf()
         except ValueError as e:
            self._zeigen([str(e)], False); return None
         erg, fehler, hinweise = pruefen(d)
         if fehler:
            self._zeigen([_TX.t("c_treiberassistent.fehler")] + [_TX.uebersetzen(str(f)) for f in fehler], False); return None
         self._zeigen([_TX.t("c_treiberassistent.bestanden")] + [_TX.t("c_treiberassistent.hinweis_zeile", hinweis=h) for h in hinweise], True)
         return d

      def _pruefen(self):
         self._gepruefter_entwurf()

      def _emu(self):
         """Entwurf gegen den Emulator testen (keine echte Schnittstelle). / tests the draft against the emulator."""
         d = self._gepruefter_entwurf()
         if d is not None:
            ok, z = emulator_test(d)
            self._zeigen([_TX.t("c_treiberassistent.emulator_kopf")] + z, ok)

      def _speichern(self):
         """Geprüften Entwurf als eigenen Treiber speichern. / saves the checked draft as an own driver."""
         d = self._gepruefter_entwurf()
         if d is not None:
            p = speichern(d)
            self.gespeichert = True
            QtWidgets.QMessageBox.information(self, _TX.t("c_treiberassistent.titel_kurz"),
                                              _TX.t("c_treiberassistent.gespeichert", pfad=p))

      def _export(self):
         """Geprüften Entwurf in eine frei gewählte Datei schreiben. / writes the checked draft to a chosen file."""
         d = self._gepruefter_entwurf()
         if d is None:
            return
         import os
         p, _f = QtWidgets.QFileDialog.getSaveFileName(self, _TX.t("c_treiberassistent.export_titel"),
                                                       os.path.join(os.path.expanduser("~"), d["schluessel"] + T.ENDUNG),
                                                       _TX.t("c_treiberassistent.filter"))
         if p:
            if not p.endswith(T.ENDUNG):
               p += T.ENDUNG
            with open(p, "w", encoding="utf-8") as f:
               f.write(text(d))

      def _einreichen(self):
         """Geprüften Entwurf über den Einreichen-Dialog weitergeben. / passes the checked draft to the submit dialog."""
         d = self._gepruefter_entwurf()
         if d is not None:
            from . import einreichen
            einreichen.einreichen_dialog(self, "ladetreiber", text(d), d["schluessel"])

      def reject(self):
         """Schließen nach dem Speichern gilt als Erfolg, damit die Treiberliste neu geladen wird.
         closing after saving counts as success so the driver list gets reloaded."""
         if self.gespeichert:
            self.accept()
         else:
            super().reject()

   return Assistent


class _Lazy(object):
   def __call__(self, *a, **k):
      return _klasse()(*a, **k)


Assistent = _Lazy()
