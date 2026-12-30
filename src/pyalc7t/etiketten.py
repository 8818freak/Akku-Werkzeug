# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später):
# QR-Etiketten für Akkus als PDF und das Öffnen eines Akkus über seine Kennung (akkuwerkzeug://akku/<nummer>;
# ältere Etiketten mit alc://akku/… oder de.mathias.alc7000://akku/… werden weiter erkannt).
# Mac app extension to pyalc7t (GPLv2 or later):
# QR labels for batteries as PDF and opening a battery via its identifier (akkuwerkzeug://akku/<number>;
# older labels with alc:// or de.mathias.alc7000:// are still recognised).
#
# Der QR-Code kommt aus qrcode_mini und wird als Vektor-Rechtecke gezeichnet (Ruhezone 4 Module).
# Die Fehlerkorrektur wird je Etikett so hoch gewählt, wie es die Modulgröße erlaubt.
# The QR code comes from qrcode_mini and is drawn as vector rectangles (quiet zone 4 modules).
# The error correction is chosen per label as high as the module size permits.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import re
import urllib.parse

from PySide6 import QtCore, QtGui, QtWidgets

from . import qrcode_mini

NAME = "pyalc7t"
# Mac-App 3.4: neues URL-Schema ohne Gerätenamen; die beiden älteren bleiben lesbar (gedruckte Etiketten)
# new URL scheme without device names; the two older ones stay readable (printed labels)
PRAEFIX_NEU = "akkuwerkzeug://akku/"
PRAEFIX = "alc://akku/"                    # bis 3.3 / up to 3.3
PRAEFIX_APP = "de.mathias.alc7000://akku/"  # 3.3
SCHEMATA = (("akkuwerkzeug", T.kennung("akkuwerkzeug://akku/<Nr>")),)
URL_SCHEMATA = ("akkuwerkzeug", "alc", "de.mathias.alc7000")
RUHEZONE = 4               # Module / modules
MIN_MODUL_MM = 0.5         # ab dieser Modulgröße höhere Fehlerkorrektur / from this module size higher ECC
A4 = (210.0, 297.0)

# Mac-App 0.4.1: Formate in etiketten_formate (ohne Qt) / formats moved to etiketten_formate (no Qt)
from .etiketten_formate import FORMATE, STD_FORMAT, format_frei  # noqa: F401


def _fmt(fmt):
   """Format als dict: übergebenes dict, Schlüssel aus FORMATE oder Vorgabe.
      Format as a dict: the given dict, a key from FORMATE or the default."""
   if isinstance(fmt, dict):
      return fmt
   if fmt in FORMATE:
      return FORMATE[fmt]
   raise ValueError("%s / %s: %%r" % T.beide("c_etiketten.format_unbekannt") % (fmt,))


def je_seite(fmt):
   """Anzahl der Etiketten je Seite (Etikettendrucker ohne Bogen: 1). / number of labels per page (label printer: 1)."""
   f = _fmt(fmt)
   return f["spalten"] * f["zeilen"] if f["papier"] else 1


# --------------------------------------------------------------------------- Kennung / identifier
def schema():
   """URL-Schema neuer Etiketten: seit 3.4 immer „akkuwerkzeug“ (frühere Einstellung „alc“/„app“ wird
   übergangen). / URL scheme of new labels: since 3.4 always "akkuwerkzeug"."""
   return "akkuwerkzeug"


def kennung(nummer, schema_=None):
   """QR-Inhalt eines Akkus: akkuwerkzeug://akku/<nummer URL-kodiert> (ältere Schemata „alc“/„app“ nur noch
   auf Wunsch, z. B. für Tests). Enthält nur die lokale Akkunummer. / QR content: only the local battery number."""
   s = schema_ or schema()
   p = {"app": PRAEFIX_APP, "alc": PRAEFIX}.get(s, PRAEFIX_NEU)
   return p + urllib.parse.quote(str(nummer).strip(), safe="")


def ist_kennung_url(text):
   """True, wenn text eine Akku-URL eines der Schemata ist. / True for a battery URL of one of the schemes."""
   t = (text or "").strip().lower()
   return any(t.startswith(x + ":") for x in URL_SCHEMATA)


# alc://akku/…; auch Handscanner mit US-Belegung an deutscher Tastatur („alcÖ--akku-12“)
# also hand scanners with US layout on a German keyboard ("alcÖ--akku-12")
_RE_KENNUNG = re.compile(r"^(?:akkuwerkzeug|de\.mathias\.alc7000|alc)\s*(?::|ö)\s*(?://|--|/-|-/)?\s*akku\s*[/-]\s*(.+?)\s*$", re.I)


def kennung_parsen(text):
   """Akkunummer aus einer Kennung lesen: „alc://akku/12“ (Groß/klein egal, URL-kodiert) oder nackte Nummer.
   Liefert die Nummer (Text, nicht gegen die Datenbank geprüft) oder None.
   Read the battery number from an identifier: "alc://akku/12" (case-insensitive, URL-encoded) or a bare
   number.  Returns the number (text, not checked against the database) or None."""
   if text is None:
      return None
   t = str(text).strip().strip("\x00\r\n\t ")
   if not t:
      return None
   k = re.match(r"^AW\s*(?::|ö)\s*(\S.*?)\s*$", t, re.I)       # Mac-App 0.6.0: Kurzformat / short format
   if k:
      return k.group(1)
   m = _RE_KENNUNG.match(t)
   if m:
      rest = m.group(1)
      rest = re.split(r"[?#]", rest, 1)[0].rstrip("/")
      nr = urllib.parse.unquote(rest).strip()
      return nr or None
   if "://" in t or ist_kennung_url(t):
      return None
   return t


# --------------------------------------------------------------------------- Zeichnen / drawing
def qr_waehlen(text, seite_mm):
   """Matrix mit der höchsten Fehlerkorrektur, deren Modul (inkl. Ruhezone) noch ≥ MIN_MODUL_MM ist;
   sonst die mit den größten Modulen.  Liefert (matrix, ecc, modul_mm).
   Matrix with the highest error correction whose module (incl. quiet zone) is still ≥ MIN_MODUL_MM;
   otherwise the one with the largest modules.  Returns (matrix, ecc, module_mm)."""
   bestes = None
   for ecc in "HQML":
      try:
         m = qrcode_mini.matrix(text, ecc)
      except ValueError:
         continue
      modul = seite_mm / (len(m) + 2 * RUHEZONE)
      if modul >= MIN_MODUL_MM:
         return m, ecc, modul
      if bestes is None or modul > bestes[2] + 1e-9:
         bestes = (m, ecc, modul)
   if bestes is None:
      raise ValueError("%s / %s" % T.beide("c_etiketten.kennung_zu_lang"))
   return bestes


def qr_zeichnen(p, x, y, seite, matrix):
   """QR-Matrix mit Ruhezone als Rechtecke (zeilenweise zusammengefaßt) ins Quadrat x,y,seite zeichnen.
   Draw QR matrix with quiet zone as rectangles (merged per row) into the square x,y,side."""
   n = len(matrix)
   modul = seite / (n + 2 * RUHEZONE)
   p.save()
   p.setPen(QtCore.Qt.NoPen)
   p.setBrush(QtGui.QColor("white"))
   p.drawRect(QtCore.QRectF(x, y, seite, seite))
   p.setBrush(QtGui.QColor("black"))
   x0, y0 = x + RUHEZONE * modul, y + RUHEZONE * modul
   for z in range(n):
      s = 0
      while s < n:
         if matrix[z][s]:
            e = s
            while e < n and matrix[z][e]:
               e += 1
            # minimal überlappend, damit keine Haarlinien zwischen den Zeilen entstehen
            # slightly overlapping so that no hairlines appear between rows
            p.drawRect(QtCore.QRectF(x0 + s * modul, y0 + z * modul, (e - s) * modul, modul * 1.02))
            s = e
         else:
            s += 1
   p.restore()


def _schrift_passend(p, text, breite, hoehe, fett=True, max_px=None):
   """Pixelgröße, bei der text in breite×hoehe paßt / pixel size at which text fits."""
   f = QtGui.QFont("Helvetica")
   f.setBold(fett)
   px = max(2, int(min(hoehe, max_px or hoehe)))
   while px > 2:
      f.setPixelSize(px)
      fm = QtGui.QFontMetricsF(f, p.device())
      if fm.horizontalAdvance(text) <= breite and fm.height() <= hoehe * 1.02:
         break
      px = int(px * 0.92)
   f.setPixelSize(px)
   return f


def etikett_zeichnen(p, rect, nummer, bezeichnung="", k=1.0, rahmen=False):
   """Ein Etikett in rect (Gerätepixel) zeichnen; k = Gerätepixel je mm.
   Draw one label into rect (device pixels); k = device pixels per mm."""
   b, h = rect.width(), rect.height()
   rand = min(1.5 * k, 0.07 * min(b, h))
   if rahmen:
      p.save(); pen = QtGui.QPen(QtGui.QColor(180, 180, 180)); pen.setWidthF(0.1 * k); p.setPen(pen)
      p.setBrush(QtCore.Qt.NoBrush); p.drawRect(rect); p.restore()
   hochkant = h > b * 1.3
   if hochkant:
      q = min(b - 2 * rand, h * 0.62)
      qx, qy = rect.x() + (b - q) / 2, rect.y() + rand
      tx, ty, tb, th = rect.x() + rand, qy + q, b - 2 * rand, h - q - 2 * rand
   else:
      q = min(h - 2 * rand, b * 0.58)
      qx, qy = rect.x() + rand, rect.y() + (h - q) / 2
      tx, ty = qx + q + rand * 0.5, rect.y() + rand
      tb, th = rect.right() - rand - tx, h - 2 * rand
   # Mac-App 0.6.0: ab Werk DataMatrix mit „AW:<Nummer>“ (wie die Bauform-Etiketten), QR nur per Einstellung
   # from 0.6.0 DataMatrix with "AW:<number>" by default, QR only by setting
   from . import etiketten_bauform as EB
   if EB.code_art() == "qr":
      m, ecc, _ = qr_waehlen(kennung(nummer), q / k)
      qr_zeichnen(p, qx, qy, q, m)
   else:
      c = EB.code_waehlen(nummer, q / k, "auto", "auto")
      punkte = int(c["modul"] * k + 1e-9)               # ganze Gerätepixel je Modul / whole device pixels per module
      q2 = punkte * (len(c["matrix"]) + 2 * c["ruhe"]) if punkte >= 1 else q
      EB._code_zeichnen(p, qx + (q - q2) / 2, qy + (q - q2) / 2, q2, c["matrix"], c["ruhe"])
      ecc = "DataMatrix"
   if tb <= 0 or th <= 0:
      return ecc
   p.save()
   p.setPen(QtGui.QColor("black"))
   nr = str(nummer)
   bez = (bezeichnung or "").strip()
   if bez and th >= 6 * k:
      h_nr = th * 0.5
   else:
      bez = ""
      h_nr = th * 0.7
   f = _schrift_passend(p, nr, tb, h_nr, True)
   p.setFont(f)
   fm = QtGui.QFontMetricsF(f, p.device())
   if bez:
      p.drawText(QtCore.QRectF(tx, ty, tb, h_nr), QtCore.Qt.AlignLeft | QtCore.Qt.AlignBottom, nr)
      fb = QtGui.QFont("Helvetica")
      fb.setPixelSize(max(2, int(min(th - h_nr, 3.2 * k) / 2.3)))
      p.setFont(fb)
      fmb = QtGui.QFontMetricsF(fb, p.device())
      zeilen = max(1, int((th - h_nr) / fmb.height()))
      # einfacher Umbruch mit Auslassung / simple wrapping with elision
      woerter, aus, akt = bez.split(), [], ""
      for w in woerter:
         neu = (akt + " " + w).strip()
         if fmb.horizontalAdvance(neu) <= tb or not akt:
            akt = neu
         else:
            aus.append(akt); akt = w
      if akt:
         aus.append(akt)
      if len(aus) > zeilen:
         aus = aus[:zeilen - 1] + [" ".join(aus[zeilen - 1:])]
      aus = [fmb.elidedText(z, QtCore.Qt.ElideRight, tb) for z in aus]
      p.drawText(QtCore.QRectF(tx, ty + h_nr + 0.15 * fmb.height(), tb, th - h_nr),
                 QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop, "\n".join(aus))
   else:
      p.drawText(QtCore.QRectF(tx, ty, tb, th), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, nr)
   p.restore()
   return ecc


def _app():
   """Vorhandene Qt-Anwendung oder eine neue (nötig für Bilder/Schriften auch ohne Fenster).
      The existing Qt application or a new one (needed for images/fonts even without a window)."""
   app = QtWidgets.QApplication.instance() or QtGui.QGuiApplication.instance()
   if app is None:
      app = QtWidgets.QApplication([])
   return app


def etikett_bild(nummer, bezeichnung="", fmt=STD_FORMAT, dpi=600, rahmen=False):
   """Ein Etikett als QImage (weißer Grund) – Vorschau und Test.
   One label as QImage (white background) – preview and test."""
   _app()
   f = _fmt(fmt)
   k = dpi / 25.4
   img = QtGui.QImage(int(round(f["b"] * k)), int(round(f["h"] * k)), QtGui.QImage.Format_RGB32)
   img.setDotsPerMeterX(int(dpi / 0.0254)); img.setDotsPerMeterY(int(dpi / 0.0254))
   img.fill(QtGui.QColor("white"))
   p = QtGui.QPainter(img)
   p.setRenderHint(QtGui.QPainter.Antialiasing, False)
   p.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
   etikett_zeichnen(p, QtCore.QRectF(0, 0, img.width(), img.height()), nummer, bezeichnung, k, rahmen)
   p.end()
   return img


def etiketten_pdf(eintraege, ziel, fmt=STD_FORMAT, start=0, kopien=1, rahmen=False):
   """Etiketten als PDF schreiben.
   Write labels as PDF.

   eintraege: Liste (nummer, bezeichnung) oder Nummern.  start: Anzahl schon verbrauchter Etiketten auf dem
   ersten Bogen (0 = oben links beginnen, Reihenfolge zeilenweise).  kopien: Etiketten je Akku.
   entries: list of (number, label text) or numbers.  start: number of labels already used on the first
   sheet (0 = start top left, row by row).  kopien: labels per battery.
   Liefert (ziel, seiten) / returns (target, pages)."""
   _app()
   f = _fmt(fmt)
   liste = []
   for e in eintraege:
      nr, bez = (e, "") if isinstance(e, str) or not isinstance(e, (tuple, list)) else (e[0], e[1] if len(e) > 1 else "")
      liste += [(str(nr), bez or "")] * max(1, int(kopien))
   if not liste:
      raise ValueError("%s / %s" % T.beide("c_etiketten_pdf.keine_etiketten"))
   if isinstance(ziel, str):
      w = QtGui.QPdfWriter(ziel)
      w.setResolution(1200)
      w.setCreator("Mathias Akku-Werkzeug")
      w.setTitle("Akku-Etiketten")
   else:
      w = ziel                       # Mac-App 3.3: QPrinter aus dem Druckdialog / QPrinter from the print dialog
   seite = f["papier"] or (f["b"], f["h"])
   w.setPageSize(QtGui.QPageSize(QtCore.QSizeF(seite[0], seite[1]), QtGui.QPageSize.Millimeter, T.KText("c_etiketten.titel"),
                                 QtGui.QPageSize.ExactMatch))
   w.setPageOrientation(QtGui.QPageLayout.Portrait)
   w.setPageMargins(QtCore.QMarginsF(0, 0, 0, 0), QtGui.QPageLayout.Millimeter)
   k = w.resolution() / 25.4
   n_seite = je_seite(f)
   pos = int(start) % n_seite if f["papier"] else 0
   p = QtGui.QPainter(w)
   p.setRenderHint(QtGui.QPainter.Antialiasing, False)
   seiten = 1
   for i, (nr, bez) in enumerate(liste):
      if i > 0 and pos == 0:
         w.newPage(); seiten += 1
      if f["papier"]:
         sp, ze = pos % f["spalten"], pos // f["spalten"]
         x = f["links"] + sp * (f["b"] + f["abstand_x"])
         y = f["oben"] + ze * (f["h"] + f["abstand_y"])
      else:
         x = y = 0.0
      etikett_zeichnen(p, QtCore.QRectF(x * k, y * k, f["b"] * k, f["h"] * k), nr, bez, k, rahmen)
      pos = (pos + 1) % n_seite
   p.end()
   return ziel, seiten


def daten_text(nr):
   """Akkudaten für das Etikett: Modell, Kaufdatum, letzte gemessene Kapazität. / battery data for the label."""
   try:
      from .akkudb import akku, gemessene_kapazitaet
      a = akku(nr)
   except Exception:
      return ""
   if a is None:
      return ""
   teile = []
   modell = " ".join(x for x in (a["hersteller"], a["typbez"]) if x) or (a["vname"] or "")
   if modell:
      teile.append(modell)
   # DE: Mac-App 0.9.3 (fünfter Windows-Test): Wort „Kauf“, Dezimalzeichen und Datumsform nach der Programmsprache
   #     (Deutsch unverändert; sonst „bought 2024-03“, „1.92 Ah (2026-12-05)“).
   # EN: 0.9.3 (fifth Windows test): word, decimal mark and date form per program language (German unchanged).
   from .etiketten_bauform import _englisch, _wort
   en = _englisch()
   kd = (a["kaufdatum"] if "kaufdatum" in a.keys() else "") or ""
   if kd:
      iso = len(kd) >= 7 and kd[4] == "-"
      teile.append(_wort(T.KText("vm093e.et_kauf")) + " " + ((kd[:7] if en else "%s.%s" % (kd[5:7],
                                                                                           kd[:4])) if iso else kd))
   try:
      g, am = gemessene_kapazitaet(nr)
      if g:
         zahl = "%.2f" % g
         tag = ""
         if am and len(am) >= 10:
            tag = am[:10] if en else "%s.%s.%s" % (am[8:10], am[5:7], am[2:4])
         teile.append("%s Ah (%s)" % (zahl if en else zahl.replace(".", ","), tag))
   except Exception:
      _plog.debug("daten_text: Meßwert fehlt still auf dem Etikett", exc_info=True)
   return " · ".join(teile)


def erzeugen(nummern, ziel, fmt=STD_FORMAT, start=0, kopien=1, mit_bezeichnung=True, rahmen=False, mit_daten=False):
   """Etiketten-PDF (ziel = Pfad) bzw. Druck (ziel = QPrinter) für Akkunummern; Bezeichnungen aus der Datenbank,
   wahlweise mit Modell, Kaufdatum und letzter gemessener Kapazität (mit_daten).
   Label PDF (target = path) or print (target = QPrinter) for battery numbers."""
   eintraege = []
   for nr in nummern:
      bez = ""
      if mit_bezeichnung:
         try:
            from .akkudb import akku
            a = akku(nr)
            if a is not None:
               bez = a["bezeichnung"] or a["vname"] or ""
         except Exception:
            bez = ""
      if mit_daten:
         d = daten_text(nr)
         if d:
            bez = (bez + " · " + d) if bez else d
      eintraege.append((nr, bez))
   return etiketten_pdf(eintraege, ziel, fmt, start, kopien, rahmen)


# --------------------------------------------------------------------------- Dialoge / dialogs
def _nummern_text(text):
   return [t for t in re.split(r"[,;\s]+", text or "") if t]


class EtikettenDialog(QtWidgets.QDialog):
   """Etiketten für einen oder mehrere Akkus als PDF.
   Labels for one or more batteries as PDF."""

   def __init__(self, parent=None, nummern=None):
      """Baut Akkunummern, Format, Optionen, Vorschau und Knöpfe auf. / builds numbers, format, options, preview, buttons."""
      super().__init__(parent)
      self.setWindowTitle("Akku-Etiketten")
      self.resize(720, 560)
      lay = QtWidgets.QVBoxLayout(self)
      form = QtWidgets.QFormLayout()
      zeile = QtWidgets.QHBoxLayout()
      self.nummern = QtWidgets.QLineEdit(", ".join(nummern or []))
      self.nummern.setPlaceholderText(T.t("c_etiketten.akkunummern_durch_komma_leerzeichen"))
      self.nummern.textChanged.connect(self._vorschau)
      zeile.addWidget(self.nummern, 1)
      b = QtWidgets.QPushButton(T.t("c_etiketten.hinzufuegen")); b.clicked.connect(self._hinzu); zeile.addWidget(b)
      b = QtWidgets.QPushButton(T.t("c_etiketten.alle_gebrauch")); b.clicked.connect(self._alle); zeile.addWidget(b)
      form.addRow(T.t("c_etiketten.akkus"), zeile)
      self.format = QtWidgets.QComboBox()
      for schl, f in FORMATE.items():
         self.format.addItem(f["name"], schl)
      self.format.addItem(T.t("c_etiketten.frei_format"), "frei")
      try:
         from .alcconfig import ALCCONFIG
         i = self.format.findData(ALCCONFIG.get(NAME, "etikett_format", STD_FORMAT))
         self.format.setCurrentIndex(max(0, i))
      except Exception:
         self.format.setCurrentIndex(self.format.findData(STD_FORMAT))
      self.format.currentIndexChanged.connect(self._format_gewechselt)
      form.addRow(T.t("c_etiketten.format"), self.format)
      # freies Format / free format
      self.frei = QtWidgets.QGroupBox(T.t("c_etiketten.freies_format_mm"))
      fl = QtWidgets.QGridLayout(self.frei)
      def zahl(lo, hi, wert, st=1):
         s = QtWidgets.QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(st); s.setValue(wert)
         s.valueChanged.connect(self._vorschau); return s
      self.fb, self.fh = zahl(5, 300, 50), zahl(5, 300, 20)
      self.fbogen = QtWidgets.QCheckBox(T.t("c_etiketten.a4_bogen")); self.fbogen.setChecked(True)
      self.fbogen.toggled.connect(self._vorschau)
      self.fsp = QtWidgets.QSpinBox(); self.fsp.setRange(1, 30); self.fsp.setValue(4)
      self.fze = QtWidgets.QSpinBox(); self.fze.setRange(1, 60); self.fze.setValue(13)
      for s in (self.fsp, self.fze):
         s.valueChanged.connect(self._vorschau)
      self.fl, self.fo = zahl(0, 100, 5), zahl(0, 100, 10)
      self.fax, self.fay = zahl(0, 50, 0), zahl(0, 50, 0)
      for r, (t1, w1, t2, w2) in enumerate(((T.KText("vm093c.et_breite"), self.fb, T.KText("vm093c.et_hoehe"), self.fh),
                                             (T.KText("vm093c.et_spalten"), self.fsp, T.KText("vm093c.et_zeilen"),
                                              self.fze),
                                             (T.KText("vm093c.et_rand_links"), self.fl, T.KText("vm093c.et_rand_oben"),
                                              self.fo),
                                             (T.KText("vm093c.et_abstand_w"), self.fax, T.KText("vm093c.et_abstand_s"),
                                              self.fay))):
         fl.addWidget(QtWidgets.QLabel(t1), r, 0); fl.addWidget(w1, r, 1)
         fl.addWidget(QtWidgets.QLabel(t2), r, 2); fl.addWidget(w2, r, 3)
      fl.addWidget(self.fbogen, 4, 0, 1, 4)
      form.addRow(self.frei)
      self.start = QtWidgets.QSpinBox(); self.start.setRange(1, 1000)
      self.start.setToolTip(T.t("c_etiketten.start_tip"))
      form.addRow(T.t("c_etiketten.beginnen_etikett"), self.start)
      self.kopien = QtWidgets.QSpinBox(); self.kopien.setRange(1, 50)
      form.addRow(T.t("c_etiketten.etiketten_je_akku"), self.kopien)
      self.mit_bez = QtWidgets.QCheckBox(T.t("c_etiketten.bezeichnung_aufdrucken_wenn_platz")); self.mit_bez.setChecked(True)
      self.mit_bez.toggled.connect(self._vorschau)
      form.addRow(self.mit_bez)
      self.mit_daten = QtWidgets.QCheckBox(T.t("c_etiketten.akkudaten_aufdrucken_modell_kaufdatum"))
      self.mit_daten.toggled.connect(self._vorschau)
      form.addRow(self.mit_daten)
      self.schema = QtWidgets.QComboBox()
      for k_, t_ in SCHEMATA:
         self.schema.addItem(t_, k_)
      self.schema.setCurrentIndex(max(0, self.schema.findData(schema())))
      self.schema.setToolTip(T.t("c_etiketten.qr_tip"))
      self.schema.currentIndexChanged.connect(self._schema_gewechselt)
      form.addRow("QR-Inhalt:", self.schema)
      self.rahmen = QtWidgets.QCheckBox(T.t("c_etiketten.umriss_etiketten_drucken_ausrichten"))
      form.addRow(self.rahmen)
      lay.addLayout(form)
      self.bild = QtWidgets.QLabel(); self.bild.setAlignment(QtCore.Qt.AlignCenter); self.bild.setMinimumHeight(140)
      self.bild.setStyleSheet("background: #ddd")
      lay.addWidget(self.bild, 1)
      self.info = QtWidgets.QLabel(); self.info.setStyleSheet("color: gray"); self.info.setWordWrap(True)
      lay.addWidget(self.info)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
      self.los = bb.addButton(T.t("c_etiketten.als_pdf_sichern"), QtWidgets.QDialogButtonBox.AcceptRole)
      dr = bb.addButton(T.t("c_etiketten.drucken"), QtWidgets.QDialogButtonBox.ActionRole)
      dr.clicked.connect(self.drucken)
      # Mac-App 0.4.1: Vorlagen je Bauform (Wickel/Fahne, DataMatrix, Etikettendrucker) / templates per cell size
      jb = bb.addButton(T.t("c_etiketten.je_bauform"), QtWidgets.QDialogButtonBox.ActionRole)
      jb.setToolTip(T.t("c_etiketten.bauform_tip"))
      jb.clicked.connect(self._je_bauform)
      bb.accepted.connect(self.speichern); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self._format_gewechselt()

   def _je_bauform(self):
      """Wechselt in den Dialog „Etiketten je Bauform“; schließt diesen, wenn dort gedruckt wurde.
         Switches to the dialog "labels per form factor"; closes this one if printing happened there."""
      from . import etiketten_bauform_dialog
      if etiketten_bauform_dialog.oeffnen(self, _nummern_text(self.nummern.text())):
         self.accept()

   def _schema_gewechselt(self, *a):
      """Gewähltes Etikett-Schema merken und die Vorschau auffrischen. / stores the chosen scheme and refreshes the preview."""
      try:
         from .alcconfig import ALCCONFIG
         ALCCONFIG.put(NAME, "etikett_schema", self.schema.currentData())
      except Exception:
         pass
      self._vorschau()

   def _liste(self):
      """Eingegebene Akkunummern prüfen; bei nicht erfaßten Nummern nachfragen. Liste oder None.
         Checks the entered battery numbers; asks about unknown ones. Returns a list or None."""
      from .akkudb import nummer_belegt
      liste = _nummern_text(self.nummern.text())
      if not liste:
         QtWidgets.QMessageBox.information(self, T.t("c_etiketten.titel"),
                                           T.t("c_etiketten.mindestens_akkunummer_angeben")); return None
      fehlt = [n for n in liste if not nummer_belegt(n)]
      if fehlt and QtWidgets.QMessageBox.question(
            self, T.t("c_etiketten.titel"), T.t("c_etiketten.erfasst_trotzdem_etiketten_drucken") % ", ".join(fehlt)) != QtWidgets.QMessageBox.Yes:
         return None
      return [nummer_belegt(n) or n for n in liste]

   def drucken(self):
      """Mac-App 3.3: direkt drucken (Druckdialog des Systems). / print directly (system print dialog)."""
      liste = self._liste()
      if not liste:
         return
      from PySide6 import QtPrintSupport
      pr = QtPrintSupport.QPrinter(QtPrintSupport.QPrinter.HighResolution)
      pr.setFullPage(True)
      pr.setDocName("Akku-Etiketten")
      d = QtPrintSupport.QPrintDialog(pr, self)
      if d.exec() != QtWidgets.QDialog.Accepted:
         return
      try:
         erzeugen(liste, pr, self.fmt(), self.start.value() - 1, self.kopien.value(),
                  self.mit_bez.isChecked(), self.rahmen.isChecked(), self.mit_daten.isChecked())
      except Exception as e:
         QtWidgets.QMessageBox.warning(self, T.t("c_etiketten.titel"),
                                       T.t("c_etiketten.drucken_fehlgeschlagen") % e); return
      self.accept()

   def fmt(self):
      """Gewähltes Format oder das freie Format aus den Eingabefeldern. / chosen format or the free one from the fields."""
      schl = self.format.currentData()
      if schl != "frei":
         return FORMATE[schl]
      return format_frei(self.fb.value(), self.fh.value(), A4 if self.fbogen.isChecked() else None,
                         self.fsp.value(), self.fze.value(), self.fl.value(), self.fo.value(),
                         self.fax.value(), self.fay.value())

   def _format_gewechselt(self, *a):
      self.frei.setVisible(self.format.currentData() == "frei")
      self._vorschau()

   def _hinzu(self):
      """Akku aus der Liste wählen und an die Nummern anhängen. / pick a battery and append it to the numbers."""
      from .akkudb import akku_waehlen
      nr = akku_waehlen(self, T.t("c_etiketten.etikett"), T.t("c_etiketten.welcher_akku"))
      if nr:
         liste = _nummern_text(self.nummern.text())
         if nr not in liste:
            self.nummern.setText(", ".join(liste + [nr]))

   def _alle(self):
      from .akkudb import _akkuliste, _nr_sort
      self.nummern.setText(", ".join(sorted((r["nummer"] for r in _akkuliste()), key=_nr_sort)))

   def _vorschau(self, *a):
      """Zeichnet die Vorschau des ersten Etiketts und warnt, wenn das Raster größer als der Bogen ist.
         Draws the preview of the first label and warns if the grid is larger than the sheet."""
      f = self.fmt()
      n = je_seite(f)
      self.start.setEnabled(bool(f["papier"]))
      self.start.setMaximum(max(1, n))
      from . import texte as _T
      if f["papier"]:
         ueber = f["links"] + f["spalten"] * f["b"] + (f["spalten"] - 1) * f["abstand_x"] > f["papier"][0] + 0.01 or \
                 f["oben"] + f["zeilen"] * f["h"] + (f["zeilen"] - 1) * f["abstand_y"] > f["papier"][1] + 0.01
         # DE: Mac-App 0.9.3: Teilstücke in der Programmsprache / EN: 0.9.3: pieces in the program language
         from . import texte as _T
         t = _T.uebersetzen(T.KText("vm093b.je_bogen") % n) + (
            " " + _T.uebersetzen(T.KText("vm093b.raster_gross")) if ueber else "")
      else:
         t = _T.uebersetzen(T.KText("vm093c.et_ein_je_seite"))
      liste = _nummern_text(self.nummern.text())
      nr = liste[0] if liste else "123"
      bez = ""
      if liste and self.mit_bez.isChecked():
         try:
            from .akkudb import akku
            a = akku(nr)
            bez = (a["bezeichnung"] or a["vname"] or "") if a is not None else ""
         except Exception:
            pass
      elif self.mit_bez.isChecked():
         bez = _T.uebersetzen("Beispiel-Akku")             # Mac-App 0.9.3: Programmsprache / program language
      if self.mit_daten.isChecked():
         d = daten_text(nr) if liste else _T.uebersetzen(T.KText("vm093e.et_beispiel_daten"))
         if d:
            bez = (bez + " · " + d) if bez else d
      img = etikett_bild(nr, bez, f, dpi=300, rahmen=True)
      from . import etiketten_bauform as EB
      if EB.code_art() == "qr":
         m, ecc, modul = qr_waehlen(kennung(nr), min(f["b"], f["h"]))
         t += _T.uebersetzen(T.KText("vm093c.et_qr_inhalt")) % (kennung(nr), ecc)
      else:
         t += _T.uebersetzen(" DataMatrix-Inhalt „%s“.") % EB.kennung_kurz(nr)   # 0.9.3: übersetzt / translated
      self.info.setText(t)
      pm = QtGui.QPixmap.fromImage(img)
      self.bild.setPixmap(pm.scaled(QtCore.QSize(640, 180), QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))

   def speichern(self):
      """Etiketten als PDF speichern (Vorschlag im Dokumente-Ordner), wahlweise danach öffnen.
         Saves the labels as PDF (suggested in the documents folder), optionally opening it afterwards."""
      liste = self._liste()
      if not liste:
         return
      try:
         from . import plattform
         ordner = plattform.dokumente_ordner()
      except Exception:
         import os
         ordner = os.path.expanduser("~")
      import os
      # Mac-App 0.9.3 (achter Windows-Test): vorgeschlagener Dateiname in der Programmsprache
      # 0.9.3 (eighth Windows test): suggested file name in the program language
      from . import texte as _TXT
      vorschlag = os.path.join(ordner, _TXT.t("dateiname.etiketten",
                                              akkus="-".join(liste[:3]) + ("…" if len(liste) > 3 else "")))
      # Mac-App 0.8.8: „Speichern“ / „Speichern und öffnen“ statt automatisch öffnen / two buttons instead of auto-open
      from .speichern import speichern_unter, oeffnen_falls
      pfad, oeffnen = speichern_unter(self, T.KText("vm093g.dlg_etiketten_sichern"), vorschlag, "PDF (*.pdf)", "pdf")
      if not pfad:
         return
      if not pfad.lower().endswith(".pdf"):
         pfad += ".pdf"
      try:
         _, seiten = erzeugen(liste, pfad, self.fmt(), self.start.value() - 1, self.kopien.value(),
                              self.mit_bez.isChecked(), self.rahmen.isChecked(), self.mit_daten.isChecked())
      except Exception as e:
         QtWidgets.QMessageBox.warning(self, T.t("c_etiketten.titel"),
                                       T.t("c_etiketten.pdf_konnte_erzeugt") % e); return
      try:
         from .alcconfig import ALCCONFIG
         ALCCONFIG.put(NAME, "etikett_format", self.format.currentData())
         ALCCONFIG.save()
      except Exception:
         pass
      oeffnen_falls(pfad, oeffnen)
      self.accept()


def etiketten_drucken(parent, nummern=None):
   """Etiketten-Dialog öffnen (nummern vorbelegt). Mac-App 0.7.0: es gibt nur noch EINEN Etikettendialog (früher
   „Je Bauform“, jetzt „Akku-Etiketten“ mit 11353, Bögen und allen Rollen); EtikettenDialog bleibt nur für ältere
   Aufrufer im Quelltext. / open the label dialog; since 0.7.0 there is only ONE label dialog."""
   from . import etiketten_bauform_dialog
   return etiketten_bauform_dialog.oeffnen(parent, nummern)


def oeffne_kennung(alc, text, parent=None):
   """Akku zu einer Kennung (alc://akku/…, nackte Nummer, Scanner-Eingabe) in der Akku-Liste öffnen.
   Open the battery for an identifier in the battery list.
   Liefert die gefundene Nummer oder None.  alc = Hauptobjekt (alc.ui = Hauptfenster) oder None.
   Returns the found number or None."""
   from . import akkudb
   if parent is None:
      parent = getattr(alc, "ui", None) if alc is not None else None
   nr = kennung_parsen(text)
   if not nr:
      QtWidgets.QMessageBox.information(parent, "Akku-Kennung",
                                        T.t("c_etiketten.keine_akku_kennung") % (text or "").strip())
      return None
   gefunden = akkudb.nummer_belegt(nr)
   if not gefunden:
      if QtWidgets.QMessageBox.question(parent, "Akku-Kennung",
            T.t("c_etiketten.akku_erfasst_jetzt_neu") % nr) == QtWidgets.QMessageBox.Yes:
         d = akkudb.AkkuBearbeiten(parent)
         try:
            d.nummer.setText(nr)       # Feldname laut akkudb.AkkuBearbeiten, falls vorhanden
         except (AttributeError, RuntimeError, TypeError):
            pass
         d.exec()
      return None
   # Mac-App 0.7.0: ist der Ladelotse eingeschaltet, übernimmt er nach dem Scannen
   # 0.7.0: if the charging pilot is on, it takes over after scanning
   try:
      from . import lotse_dialog
      if alc is not None and lotse_dialog.nach_scan(alc, gefunden, parent):
         return gefunden
   except Exception as e:
      import sys
      print(T.t("c_etiketten.lotse_nach_scan_fehler") % e, file=sys.stderr)
   akkudb.AkkusDialog(parent, auswahl=gefunden).exec()
   try:
      alc.schnellstart.info()
   except Exception:
      _plog.debug("oeffne_kennung: Anzeige nach Scan", exc_info=True)
   return gefunden


class KennungDialog(QtWidgets.QDialog):
   """„Akku-Kennung öffnen …“: Eingabefeld für Kennung oder Nummer; Handscanner tippen Text + Enter.
   "Open battery identifier …": input field; hand scanners type text + Enter."""

   def __init__(self, parent=None):
      """Ein Eingabefeld mit Erklärung; Enter (vom Handscanner) bestätigt. / one input field; Enter (from the scanner) confirms."""
      super().__init__(parent)
      self.setWindowTitle(T.t("c_etiketten.kennung_oeffnen_titel"))
      lay = QtWidgets.QVBoxLayout(self)
      t = QtWidgets.QLabel(T.t("c_etiketten.scanner_erklaerung"))
      t.setWordWrap(True)
      lay.addWidget(t)
      self.feld = QtWidgets.QLineEdit(); self.feld.setPlaceholderText(T.t("c_etiketten.akkuwerkzeug_akku_2"))
      self.feld.setClearButtonEnabled(True)
      self.feld.returnPressed.connect(self.accept)
      lay.addWidget(self.feld)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Open | QtWidgets.QDialogButtonBox.Cancel)
      bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self.setMinimumWidth(420)

   def text(self):
      return self.feld.text()


def kennung_dialog(alc, parent=None):
   """Fragt eine Kennung ab und öffnet den passenden Akku. / asks for an identifier and opens the matching battery."""
   parent = parent or getattr(alc, "ui", None)
   d = KennungDialog(parent)
   if d.exec() and d.text().strip():
      return oeffne_kennung(alc, d.text(), parent)
   return None


def einrichten(alc, menu):
   """Menüpunkte „Akku-Etiketten drucken …“ und „Akku-Kennung öffnen …“ einhängen.
      Adds the menu items "print battery labels" and "open battery identifier"."""
   a = menu.addAction(T.t("c_etiketten.akku_etiketten_drucken"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: etiketten_drucken(alc.ui))
   b = menu.addAction(T.t("c_etiketten.kennung_oeffnen_menue"))
   b.setMenuRole(QtGui.QAction.NoRole)
   b.setShortcut(QtGui.QKeySequence("Ctrl+Shift+K"))
   b.triggered.connect(lambda: kennung_dialog(alc))
   alc.etiketten_aktion, alc.kennung_aktion = a, b
   return a, b
