# -*- coding: utf-8 -*-
# Mac-App 0.8.10 (0.9 Teil 2): englische Desktop-Oberfläche aus dem gemeinsamen Textkatalog (texte/*.toml).
# Bewährtes bleibt unangetastet: Ist die Sprache Deutsch (Vorgabe bei deutschem System), passiert hier NICHTS.
# Bei Englisch werden nur ANZEIGE-Texte übersetzt – Fenstertitel, Beschriftungen, Knöpfe, Ankreuzfelder, Gruppen,
# Reiter, Menüs/Aktionen, Tabellenköpfe, Platzhalter, Tooltips, Meldungsfenster, Formularzeilen. Nicht übersetzt
# werden Eingabefelder; Auswahllisten (QComboBox) und freigegebene Tabellenspalten zeigen ab 0.9.0 Englisch, liefern
# dem Code aber weiter den deutschen Wert (siehe unten). Unbekannte Texte bleiben deutsch.
# Mac app 0.8.10 (0.9 part 2): English desktop UI from the shared text catalogue. With German nothing happens at all.
# With English only DISPLAY texts are translated; input fields, combo boxes and table cells are not, because the code
# partly reads their text back as a value. Unknown texts stay German.
#
# Weg: (1) die Setter der Anzeige-Klassen werden umhüllt, (2) ein Ereignisfilter übersetzt beim ersten „Polish“ eines
# Fensters die im Konstruktor übergebenen Texte. / way: (1) setters are wrapped, (2) an event filter translates texts
# given in constructors at the first "polish" of a widget.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from PySide6 import QtCore, QtGui, QtWidgets

from . import texte as T

_AKTIV = [False]
_FILTER = []


def _u(text):
   """Anzeige-Text übersetzen (nur Zeichenketten). / translate a display text (strings only)."""
   if not isinstance(text, str) or not text:
      return text
   w = T.en(text)
   return text if w is None else w


def _titel(text):
   """Mac-App 0.9.3 (siebter Windows-Test): Fenstertitel übersetzen und vorn groß schreiben. Manche Begriffe stehen im
   Katalog klein (Fachwortliste: „Ladelotse“ → „charging pilot“) – als Titel heißt es „Charging pilot“, auch hinter
   „Programmname – “.
   0.9.3 (seventh Windows test): translate a window title and capitalise its start. Some terms are lower case in the
   catalogue (glossary) – as a title it reads "Charging pilot", also after "program name – "."""
   w = _u(text)
   if not isinstance(w, str) or not w or w == text:
      return w
   kopf = T.PROGRAMMNAME + " – "
   i = len(kopf) if w.startswith(kopf) else 0
   if i < len(w) and w[i].islower():
      w = w[:i] + w[i].upper() + w[i + 1:]
   return w


def _filter(text):
   """Mac-App 0.9.3: Dateifilter „Name (*.x);;Name (*.y)“ übersetzen – als Ganzes, sonst je Teil nur den Namen.
   0.9.3: translate a file filter – as a whole, otherwise only the name of each part."""
   if not isinstance(text, str) or not text:
      return text
   w = _u(text)
   if w != text:
      return w
   import re
   teile = []
   for t in text.split(";;"):
      m = re.match(r"^(.*\S)\s+(\(.*\))$", t)
      teile.append(_u(m.group(1)) + " " + m.group(2) if m else _u(t))
   return ";;".join(teile)


def aktiv():
   return _AKTIV[0]


def _huelle(klasse, name, *positionen, wandler=None):
   """Methode so umhüllen, daß die Zeichenketten-Argumente an den Positionen übersetzt werden (wandler: eigene
   Übersetzung je Position, z. B. Fenstertitel).
   wrap a method so the string arguments at the given positions are translated (wandler: own function per position)."""
   wandler = wandler or {}
   alt = getattr(klasse, name, None)
   if alt is None or getattr(alt, "_uebersetzt", False):
      return

   def neu(self, *a, **k):
      """Ersatzmethode: übersetzt die Argumente, ruft dann das Original. / replacement: translates args, then calls the original."""
      if a:
         a = list(a)
         for p in positionen:
            if p < len(a) and isinstance(a[p], str):
               a[p] = wandler.get(p, _u)(a[p])
      return alt(self, *a, **k)
   neu._uebersetzt = True
   neu.__doc__ = getattr(alt, "__doc__", None)
   setattr(klasse, name, neu)


def _huelle_liste(klasse, name):
   """Methode mit Textliste als erstem Argument umhüllen (z. B. Tabellenköpfe). / wrap a method taking a text list first."""
   alt = getattr(klasse, name, None)
   if alt is None or getattr(alt, "_uebersetzt", False):
      return

   def neu(self, liste, *a, **k):
      """Übersetzt jede Zeichenkette der Liste; keine Liste → unverändert. / translates each list item; no list → unchanged."""
      try:
         liste = [_u(x) for x in liste]
      except TypeError:
         pass
      return alt(self, liste, *a, **k)
   neu._uebersetzt = True
   setattr(klasse, name, neu)


def _huelle_statisch(klasse, name, *positionen, wandler=None, namen=None):
   """Statische QMessageBox-/QInputDialog-/QFileDialog-Funktionen (parent, title, text, …) umhüllen; wandler: eigene
   Übersetzung je Position, namen: Schlüsselwort-Argument → Position.
   Wraps the static helpers (parent, title, text, …); wandler: own function per position, namen: keyword → position."""
   wandler = wandler or {}
   namen = namen or {}
   alt = getattr(klasse, name, None)
   if alt is None or getattr(alt, "_uebersetzt", False):
      return

   def neu(*a, **k):
      """Ohne self, da statisch; übersetzt die Texte an den Positionen. / no self as it is static; translates the texts."""
      a = list(a)
      for p in positionen:
         if p < len(a) and isinstance(a[p], str):
            a[p] = wandler.get(p, _u)(a[p])
      for kn, p in namen.items():
         if isinstance(k.get(kn), str):
            k[kn] = wandler.get(p, _u)(k[kn])
      return alt(*a, **k)
   neu._uebersetzt = True
   setattr(klasse, name, staticmethod(neu))


def _form_addrow(klasse, name):
   """QFormLayout.addRow/insertRow mit Text-Beschriftung. / with a text label."""
   alt = getattr(klasse, name)
   if getattr(alt, "_uebersetzt", False):
      return

   def neu(self, *a, **k):
      """Übersetzt Text in den ersten beiden Argumenten (Beschriftung). / translates text in the first two args (label)."""
      a = list(a)
      for i, x in enumerate(a[:2]):
         if isinstance(x, str):
            a[i] = _u(x)
      return alt(self, *a, **k)
   neu._uebersetzt = True
   setattr(klasse, name, neu)


class _Polierer(QtCore.QObject):
   """Übersetzt Konstruktor-Texte beim ersten Polish eines Widgets. / translates constructor texts at first polish."""

   def eventFilter(self, obj, ev):
      """Polish → Widget übersetzen, Show eines Menüs → seine Aktionen; gibt immer False (Ereignis läuft weiter).
      Polish → translate the widget, menu shown → its actions; always returns False (event goes on)."""
      try:
         if ev.type() == QtCore.QEvent.Polish and isinstance(obj, QtWidgets.QWidget):
            uebersetze_widget(obj)
         elif ev.type() == QtCore.QEvent.Show and isinstance(obj, QtWidgets.QMenu):
            for a in obj.actions():
               _aktion(a)
      except Exception:
         pass
      return False


def _aktion(a):
   """Text und Tooltip einer QAction einmalig übersetzen (Merker als Eigenschaft); setToolTip ist schon umhüllt.
   Translate text and tooltip of a QAction once (marker property); setToolTip is already wrapped."""
   if a.property("_akku_uebersetzt"):
      return
   a.setProperty("_akku_uebersetzt", True)
   t = a.text()
   if t:
      n = _u(t)
      if n != t:
         a.setText(n)
   tt = a.toolTip()
   if tt and tt != t:
      a.setToolTip(tt)


def _huelle_aktionen(klasse, name):
   """Mac-App 0.9.1: Aktionen und Untermenüs, die als fertige Objekte (QAction(text, parent), QMenu(text)) in ein Menü
   kommen, beim Einhängen übersetzen. Vorher geschah das erst beim Zeigen des Menüs – das native Mac-Menü zeigt keine
   Qt-Widgets, daher blieben z. B. „Gemerkte Ladegeräte …“ oder „Schnittstellen …“ deutsch.
   Mac app 0.9.1: translate actions and sub-menus that enter a menu as ready objects when they are inserted.
   Before, this only happened when the menu was shown – the native Mac menu shows no Qt widgets, so e.g.
   "Gemerkte Ladegeräte …" stayed German."""
   alt = getattr(klasse, name, None)
   if alt is None or getattr(alt, "_aktionen", False):
      return

   def neu(self, *a, **k):
      """Erst das Original einhängen lassen, dann Argumente und Ergebnis übersetzen. / insert first, then translate args and result."""
      erg = alt(self, *a, **k)
      for x in list(a) + [erg]:
         try:
            if isinstance(x, QtWidgets.QMenu):
               if x.title():
                  x.setTitle(x.title())
               _aktion(x.menuAction())
            elif isinstance(x, QtGui.QAction):
               _aktion(x)
         except Exception:
            pass
      return erg
   neu._aktionen = True
   neu._uebersetzt = getattr(alt, "_uebersetzt", False)
   neu.__doc__ = getattr(alt, "__doc__", None)
   setattr(klasse, name, neu)


def uebersetze_widget(w):
   """Texte eines Widgets (nicht rekursiv; jedes Kind poliert sich selbst). / texts of one widget."""
   if w.property("_akku_uebersetzt"):
      return
   w.setProperty("_akku_uebersetzt", True)
   if w.isWindow() and w.windowTitle():
      w.setWindowTitle(w.windowTitle())
   if w.toolTip():
      w.setToolTip(w.toolTip())
   if isinstance(w, QtWidgets.QLabel) and w.text():
      w.setText(w.text())
   elif isinstance(w, QtWidgets.QAbstractButton) and w.text():
      w.setText(w.text())
   elif isinstance(w, QtWidgets.QGroupBox) and w.title():
      w.setTitle(w.title())
   elif isinstance(w, QtWidgets.QLineEdit) and w.placeholderText():
      w.setPlaceholderText(w.placeholderText())
   elif isinstance(w, (QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)) and w.placeholderText():
      w.setPlaceholderText(w.placeholderText())
   elif isinstance(w, QtWidgets.QTabWidget):
      for i in range(w.count()):
         w.setTabText(i, w.tabText(i))
   elif isinstance(w, QtWidgets.QMenu):
      if w.title():
         w.setTitle(w.title())
      for a in w.actions():
         _aktion(a)
   elif isinstance(w, QtWidgets.QMenuBar):
      for a in w.actions():
         _aktion(a)
   elif isinstance(w, QtWidgets.QTableWidget):
      for i in range(w.columnCount()):
         it = w.horizontalHeaderItem(i)
         if it is not None and it.text():
            it.setText(_u(it.text()))
   elif isinstance(w, QtWidgets.QAbstractSpinBox):
      if isinstance(w, (QtWidgets.QSpinBox, QtWidgets.QDoubleSpinBox)):
         if w.suffix():
            w.setSuffix(w.suffix())
         if w.prefix():
            w.setPrefix(w.prefix())
         if w.specialValueText():
            w.setSpecialValueText(w.specialValueText())


# ----------------------------------------------------------------------------------------------------------------
# Mac-App 0.9.0 (0.9 Teil 3): Auswahllisten und Tabellenwerte. Angezeigt wird Englisch, der deutsche (interne) Text
# bleibt in einer eigenen Rolle stehen. Alle Python-Zugriffe (currentText, itemText, findText, setCurrentText bzw.
# QTableWidgetItem.text) liefern/erwarten weiter den DEUTSCHEN Wert – gespeichert wird also unverändert deutsch
# (Konfiguration, Datenbank, Meßdateien, Treiberdateien). Qt selbst (C++) zeichnet den englischen Text.
# Auswahllisten: alle, außer sie tragen die Eigenschaft „akku_roh“ (z. B. Schnittstellen-/Gerätenamen).
# Tabellen: nur ausdrücklich freigegebene Spalten (spalten_uebersetzen), weil Zellen oft Benutzerdaten enthalten.
# Mac app 0.9.0 (0.9 part 3): combo boxes and table values. English is displayed, the German (internal) text stays
# in its own role. All Python accesses (currentText, itemText, findText, setCurrentText or QTableWidgetItem.text)
# keep returning/expecting the GERMAN value – so storage stays German (config, database, measurement files, driver
# files). Qt itself (C++) paints the English text. Combo boxes: all, unless they carry the property "akku_roh"
# (e.g. port/device names). Tables: only explicitly released columns (spalten_uebersetzen), because cells often
# hold user data.
ROLLE_DE = int(QtCore.Qt.UserRole) + 0x5A70        # deutscher Originaltext / German original text
ROLLE_EN = int(QtCore.Qt.UserRole) + 0x5A71        # angezeigter englischer Text / displayed English text
_ALT = {}


def _orig(klasse, name):
   """Ursprüngliche (nicht umhüllte) Methode. / original (unwrapped) method."""
   return _ALT.get((klasse, name)) or getattr(klasse, name)


def _u_wert(text):
   """Wert in Auswahlliste/Tabelle: Programmnamen zuerst („Entladen“ → „Discharge“), sonst wie _u.
   value in a combo/table: program names first, else like _u."""
   if isinstance(text, str) and text:
      w = T.programm_en(text)
      if w:
         return w
   return _u(text)


def _cb_roh(cb):
   """True, wenn die Auswahlliste nicht übersetzt werden soll (Eigenschaft „akku_roh“; im Fehlerfall sicherheitshalber True).
   True if the combo box must stay untranslated ("akku_roh"; True on error to be safe)."""
   try:
      return bool(cb.property("akku_roh"))
   except (RuntimeError, AttributeError):
      return True


def _cb_markieren(cb, von, bis):
   """Einträge von..bis-1 übersetzen (Anzeige) und den deutschen Text merken. / translate items, keep German."""
   if _cb_roh(cb):
      return
   it_text = _orig(QtWidgets.QComboBox, "itemText")
   set_text = _orig(QtWidgets.QComboBox, "setItemText")
   for i in range(max(0, von), min(bis, cb.count())):
      de = it_text(cb, i)
      if not de:
         continue
      e = _u_wert(de)
      cb.setItemData(i, de, ROLLE_DE)
      if e != de:
         cb.setItemData(i, e, ROLLE_EN)
         set_text(cb, i, e)
      else:
         cb.setItemData(i, None, ROLLE_EN)


def _cb_de(cb, i):
   """Deutscher Text des Eintrags i (oder der angezeigte, wenn nie übersetzt). / German text of item i."""
   anz = _orig(QtWidgets.QComboBox, "itemText")(cb, i)
   de = cb.itemData(i, ROLLE_DE)
   if de is None:
      return anz
   en_ = cb.itemData(i, ROLLE_EN)
   return de if anz == (en_ if en_ is not None else de) else anz


def _combo_einrichten():
   """QComboBox-Methoden ersetzen: Anzeige englisch, Python-Zugriffe liefern/erwarten weiter Deutsch (nur einmal).
   Replace QComboBox methods: display English, Python accesses keep returning/expecting German (only once)."""
   K = QtWidgets.QComboBox
   for n in ("addItem", "addItems", "insertItem", "insertItems", "setItemText", "itemText", "currentText",
             "findText", "setCurrentText"):
      if getattr(getattr(K, n), "_uebersetzt", False):
         return
      _ALT[(K, n)] = getattr(K, n)

   def addItem(self, *a, **k):
      """Eintrag anhängen und neu hinzugekommene übersetzen. / add an item and translate the new ones."""
      vor = self.count()
      erg = _ALT[(K, "addItem")](self, *a, **k)
      _cb_markieren(self, vor, self.count())
      return erg

   def addItems(self, *a, **k):
      """Mehrere Einträge anhängen und übersetzen. / add several items and translate them."""
      vor = self.count()
      erg = _ALT[(K, "addItems")](self, *a, **k)
      _cb_markieren(self, vor, self.count())
      return erg

   def insertItem(self, index, *a, **k):
      """Einfügen; ungültiger Index heißt bei Qt „ans Ende“. / insert; an invalid index means "at the end" in Qt."""
      vor = self.count()
      erg = _ALT[(K, "insertItem")](self, index, *a, **k)
      if self.count() > vor:
         i = index if 0 <= index < vor else vor
         _cb_markieren(self, i, i + 1)
      return erg

   def insertItems(self, index, liste, *a, **k):
      """Mehrere einfügen und den neuen Bereich übersetzen. / insert several and translate the new range."""
      vor = self.count()
      erg = _ALT[(K, "insertItems")](self, index, liste, *a, **k)
      neu = self.count() - vor
      i = index if 0 <= index < vor else vor
      _cb_markieren(self, i, i + neu)
      return erg

   def setItemText(self, i, text):
      """Neuer deutscher Text: alte Rollen löschen, dann neu übersetzen. / new German text: clear old roles, translate again."""
      erg = _ALT[(K, "setItemText")](self, i, text)
      self.setItemData(i, None, ROLLE_DE)
      self.setItemData(i, None, ROLLE_EN)
      _cb_markieren(self, i, i + 1)
      return erg

   def itemText(self, i):
      return _cb_de(self, i)

   def currentText(self):
      """Deutscher Wert der Auswahl (auch bei getipptem englischem Text). / German value of the selection (also for typed English)."""
      anz = _ALT[(K, "currentText")](self)
      i = self.currentIndex()
      it_text = _ALT[(K, "itemText")]
      if i >= 0 and it_text(self, i) == anz:
         return _cb_de(self, i)
      if self.isEditable() and anz:
         # getippt/aus der Vervollständigung: englischer Eintragstext → deutscher Wert
         # typed/completed: English item text → German value
         for j in range(self.count()):
            if self.itemData(j, ROLLE_EN) is not None and it_text(self, j) == anz:
               return _cb_de(self, j)
      return anz

   def findText(self, text, *a, **k):
      """Sucht zuerst nach dem deutschen Originaltext, sonst wie Qt. / searches the German original first, else like Qt."""
      if isinstance(text, str) and text:
         if a or k:
            i = self.findData(text, ROLLE_DE, *a, **k)
         else:
            i = self.findData(text, ROLLE_DE, QtCore.Qt.MatchExactly | QtCore.Qt.MatchCaseSensitive)
         if i >= 0:
            return i
      return _ALT[(K, "findText")](self, text, *a, **k)

   def setCurrentText(self, text):
      """Wählt per deutschem Wert aus; im Eingabefeld steht dann der englische Text. / selects by German value; edit shows English."""
      i = findText(self, text) if isinstance(text, str) and text else -1
      if i >= 0:
         self.setCurrentIndex(i)
         if self.isEditable():
            self.setEditText(_ALT[(K, "itemText")](self, i))
         return None
      return _ALT[(K, "setCurrentText")](self, text)

   for f in (addItem, addItems, insertItem, insertItems, setItemText, itemText, currentText, findText, setCurrentText):
      f._uebersetzt = True
      setattr(K, f.__name__, f)


def spalten_uebersetzen(tabelle, spalten):
   """Mac-App 0.9.0: in diesen Spalten einer QTableWidget den Zellentext auf Englisch anzeigen (nur bei Englisch;
   item.text() liefert weiter Deutsch). / show these columns in English (item.text() still returns German)."""
   try:
      tabelle.setProperty("akku_spalten", ",".join(str(int(x)) for x in spalten))
   except (RuntimeError, TypeError, ValueError):
      pass


def _spalten(tw):
   """Freigegebene Spalten einer Tabelle als Tupel (leer = keine). / released columns of a table as tuple (empty = none)."""
   try:
      w = tw.property("akku_spalten") if tw is not None else None
   except (RuntimeError, AttributeError):
      return ()
   return tuple(int(x) for x in str(w).split(",") if x.strip().isdigit()) if w else ()


def _zelle_setzen(it, de):
   """Zelle englisch anzeigen und den deutschen Text merken; True, wenn übersetzt. / show cell in English, keep German; True if translated."""
   e = _u_wert(de) if isinstance(de, str) and de else de
   if isinstance(de, str) and de and e != de:
      it.setData(ROLLE_DE, de)
      it.setData(ROLLE_EN, e)
      _orig(QtWidgets.QTableWidgetItem, "setText")(it, e)
      return True
   return False


def _tabelle_einrichten():
   """QTableWidgetItem.text/setText und QTableWidget.setItem ersetzen (nur einmal). / replace table item methods (only once)."""
   I, W = QtWidgets.QTableWidgetItem, QtWidgets.QTableWidget
   if getattr(I.text, "_uebersetzt", False):
      return
   _ALT[(I, "text")], _ALT[(I, "setText")], _ALT[(W, "setItem")] = I.text, I.setText, W.setItem

   def text(self):
      """Liefert den deutschen Text, wenn die Zelle noch die Übersetzung zeigt. / returns German if the cell still shows the translation."""
      anz = _ALT[(I, "text")](self)
      de = self.data(ROLLE_DE)
      if de is not None and anz == self.data(ROLLE_EN):
         return de
      return anz

   def setText(self, t):
      """Alte Rollen löschen; in freigegebenen Spalten übersetzt anzeigen. / clear old roles; translate in released columns."""
      if self.data(ROLLE_DE) is not None:
         self.setData(ROLLE_DE, None)
         self.setData(ROLLE_EN, None)
      tw = self.tableWidget()
      if tw is not None and self.column() in _spalten(tw) and _zelle_setzen(self, t):
         return None
      return _ALT[(I, "setText")](self, t)

   def setItem(self, r, c, it):
      """Beim Einsetzen in eine freigegebene Spalte die Zelle übersetzen. / translate the cell when set into a released column."""
      erg = _ALT[(W, "setItem")](self, r, c, it)
      try:
         if it is not None and c in _spalten(self) and it.data(ROLLE_DE) is None:
            _zelle_setzen(it, _ALT[(I, "text")](it))
      except Exception:
         pass
      return erg

   text._uebersetzt = setText._uebersetzt = setItem._uebersetzt = True
   I.text, I.setText, W.setItem = text, setText, setItem


def einrichten(app=None, sprache=None):
   """Englisch einschalten, wenn die Desktop-Sprache Englisch ist. Liefert True, wenn aktiv.
   switch English on if the desktop language is English. Returns True if active."""
   s = T.sprache_pruefen(sprache) if sprache else T.sprache()
   if s != "en" or _AKTIV[0]:
      return _AKTIV[0]
   W, G = QtWidgets, QtGui
   _huelle(W.QWidget, "setWindowTitle", 0, wandler={0: _titel})
   _huelle(W.QWidget, "setToolTip", 0)
   _huelle(W.QWidget, "setStatusTip", 0)
   _huelle(W.QWidget, "setWhatsThis", 0)
   _huelle(W.QLabel, "setText", 0)
   _huelle(W.QAbstractButton, "setText", 0)
   _huelle(W.QAbstractButton, "setToolTip", 0)
   _huelle(W.QGroupBox, "setTitle", 0)
   _huelle(W.QLineEdit, "setPlaceholderText", 0)
   _huelle(W.QTextEdit, "setPlaceholderText", 0)
   _huelle(W.QPlainTextEdit, "setPlaceholderText", 0)
   _huelle(W.QTabWidget, "addTab", 1, 2)
   _huelle(W.QTabWidget, "insertTab", 2, 3)
   _huelle(W.QTabWidget, "setTabText", 1)
   _huelle(W.QTabWidget, "setTabToolTip", 1)
   _huelle(W.QMenu, "addAction", 0, 1)
   _huelle(W.QMenu, "addMenu", 0, 1)
   _huelle(W.QMenu, "addSection", 0, 1)
   _huelle(W.QMenu, "setTitle", 0)
   _huelle(W.QMenuBar, "addMenu", 0, 1)
   _huelle(W.QToolBar, "addAction", 0, 1)
   _huelle(G.QAction, "setText", 0)
   _huelle(G.QAction, "setToolTip", 0)
   _huelle(G.QAction, "setStatusTip", 0)
   _huelle_liste(W.QTableWidget, "setHorizontalHeaderLabels")
   _huelle_liste(W.QTreeWidget, "setHeaderLabels")
   _huelle_liste(W.QFileDialog, "setNameFilters")      # Mac-App 0.9.3: Dateifilter / file filters
   _huelle(W.QSpinBox, "setSuffix", 0)
   _huelle(W.QSpinBox, "setPrefix", 0)
   _huelle(W.QSpinBox, "setSpecialValueText", 0)
   _huelle(W.QDoubleSpinBox, "setSuffix", 0)
   _huelle(W.QDoubleSpinBox, "setPrefix", 0)
   _huelle(W.QDoubleSpinBox, "setSpecialValueText", 0)
   # DE: Mac-App 0.9.3 (B2): QMessageBox hat ein eigenes setWindowTitle (an QWidget vorbei) – Titel wie „Neues
   #     Ladegerät“ blieben deutsch; ebenso QInputDialog.setLabelText.
   # EN: 0.9.3 (B2): QMessageBox has its own setWindowTitle (bypassing QWidget) – titles stayed German; same for
   #     QInputDialog.setLabelText.
   _huelle(W.QMessageBox, "setWindowTitle", 0, wandler={0: _titel})
   _huelle(W.QInputDialog, "setLabelText", 0)
   _huelle(W.QMessageBox, "setText", 0)
   _huelle(W.QMessageBox, "setInformativeText", 0)
   _huelle(W.QMessageBox, "setDetailedText", 0)
   _huelle(W.QMessageBox, "addButton", 0)
   _huelle(W.QProgressDialog, "setLabelText", 0)
   _huelle(W.QStatusBar, "showMessage", 0)
   _huelle(W.QDialogButtonBox, "addButton", 0)
   _huelle(W.QFileDialog, "setLabelText", 1)
   # Mac-App 0.9.3 (siebter Windows-Test): Dateifilter / file filters
   _huelle(W.QFileDialog, "setNameFilter", 0, wandler={0: _filter})
   _huelle(W.QFileDialog, "selectNameFilter", 0, wandler={0: _filter})
   # DE: Mac-App 0.9.3 (B5, Windows-Test): Spaltenköpfe in Modellen (Meßwerttabelle) und Diagrammtitel/Achsen
   #     (QtCharts) blieben deutsch – „Zeit/Spannung/Strom“, „Spannung (V)“, „Minuten“.
   # EN: 0.9.3 (B5): column heads in item models and chart titles/axes (QtCharts) stayed German.
   _huelle(G.QStandardItemModel, "setHeaderData", 2)
   _huelle_liste(G.QStandardItemModel, "setHorizontalHeaderLabels")
   try:
      from PySide6 import QtCharts as C
      _huelle(C.QChart, "setTitle", 0)
      _huelle(C.QAbstractAxis, "setTitleText", 0)
      _huelle(C.QAbstractSeries, "setName", 0)
   except Exception:                       # ohne QtCharts / without QtCharts
      pass
   _form_addrow(W.QFormLayout, "addRow")
   _form_addrow(W.QFormLayout, "insertRow")
   for n in ("information", "warning", "question", "critical", "about"):
      _huelle_statisch(W.QMessageBox, n, 1, 2, wandler={1: _titel})
   for n in ("getText", "getInt", "getDouble", "getItem", "getMultiLineText"):
      _huelle_statisch(W.QInputDialog, n, 1, 2, wandler={1: _titel})
   for n in ("getOpenFileName", "getSaveFileName", "getExistingDirectory", "getOpenFileNames"):
      # Mac-App 0.9.3 (siebter Windows-Test): Titel groß, Filter übersetzt (Position 3 bzw. „filter“)
      # 0.9.3 (seventh Windows test): title capitalised, filter translated (position 3 or "filter")
      _huelle_statisch(W.QFileDialog, n, 1, 3, wandler={1: _titel, 3: _filter},
                       namen={"caption": 1, "filter": 3})
   # Mac-App 0.9.1: fertige Aktionen/Untermenüs beim Einhängen übersetzen / translate ready actions on insert
   for _k, _n in ((W.QMenu, "addAction"), (W.QMenu, "insertAction"), (W.QMenu, "addMenu"), (W.QMenu, "insertMenu"),
                  (W.QMenuBar, "addAction"), (W.QMenuBar, "insertAction"), (W.QMenuBar, "addMenu"),
                  (W.QMenuBar, "insertMenu"), (W.QWidget, "addAction"), (W.QWidget, "insertAction")):
      _huelle_aktionen(_k, _n)
   _combo_einrichten()                     # Mac-App 0.9.0
   _tabelle_einrichten()                   # Mac-App 0.9.0
   app = app or QtWidgets.QApplication.instance()
   if app is not None:
      f = _Polierer(app)
      app.installEventFilter(f)
      _FILTER.append(f)
   _AKTIV[0] = True
   return True


def zahlformat_setzen(sprache=None):
   """Mac-App 0.9.3 (vierter Windows-Test): Zahlenformat der Eingabefelder (QDoubleSpinBox …) nach der Sprache der
   Oberfläche statt nach dem System – Englisch mit Dezimalpunkt, Deutsch mit Komma; ohne Tausendertrennzeichen.
   Gilt für alle danach angelegten Widgets; liefert das gesetzte QLocale.
   0.9.3 (fourth Windows test): number format of input fields after the UI language instead of the system –
   English with a decimal point, German with a comma; no group separator. Applies to all widgets created
   afterwards; returns the QLocale set."""
   s = sprache or T.sprache()
   if s == "de":
      loc = QtCore.QLocale(QtCore.QLocale.German, QtCore.QLocale.Germany)
   elif s == "en":
      loc = QtCore.QLocale(QtCore.QLocale.English, QtCore.QLocale.UnitedStates)
   else:
      loc = QtCore.QLocale(s)
   loc.setNumberOptions(QtCore.QLocale.OmitGroupSeparator | QtCore.QLocale.RejectGroupSeparator)
   QtCore.QLocale.setDefault(loc)
   return loc
