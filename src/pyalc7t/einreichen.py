# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später), Version 3.4:
# Einreichen, Teilen und Mailen von Akkuvorlagen (.akkuvorlage) und Ladetreibern (.ladetreiber).
#   * „Zur Prüfung einreichen …“: Datei prüfen, Pflichtangaben (Quelle/Datenblatt) erfragen, die GitHub-
#     Issue-Vorlage des Archivs als vorausgefüllte Adresse bauen und erst nach Rückfrage im Browser öffnen.
#     Das Programm lädt selbst nichts hoch; ist die Adresse zu lang, kommt der Text in die Zwischenablage.
#   * „Teilen …“: macOS-Teilen-Menü (NSSharingServicePicker: Mail mit Anhang, AirDrop, Nachrichten …).
#   * „Per Mail senden …“: Mail-Entwurf mit angehängter Datei (Mail.app); gesendet wird nur durch den Nutzer.
# Submitting, sharing and mailing battery templates and charger drivers. The program uploads nothing itself;
# the browser/mail program is only opened after asking.
import os
import subprocess
import sys
import urllib.parse

from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue

NAME = "pyalc7t"
URL_MAX = 7500                      # GitHub verträgt etwa 8 KB Adresse / GitHub accepts about 8 KB URLs
VORLAGEN = {"akkuvorlage": "akkuvorlage.yml", "ladetreiber": "ladetreiber.yml",
            "treibertest": "treibertest.yml"}     # Mac-App 3.9


def archiv():
   """owner/repo des Archivs (einstellbar, noch unveröffentlicht). / owner/repo of the archive (configurable)."""
   from . import sammlungen
   try:
      from .alcconfig import ALCCONFIG
      a = (ALCCONFIG.get(NAME, "sammlungen_archiv", sammlungen.ARCHIV) or "").strip()
   except Exception:
      a = ""
   return a or sammlungen.ARCHIV


def archiv_setzen(a):
   """Archiv (owner/repo) speichern; leer = Vorgabe. / stores the archive (owner/repo); empty = the default."""
   from . import sammlungen
   try:
      from .alcconfig import ALCCONFIG
      ALCCONFIG.put(NAME, "sammlungen_archiv", (a or "").strip() or sammlungen.ARCHIV)
      ALCCONFIG.save()
   except Exception:
      pass


def issue_url(art, titel, felder, basis=None):
   """Vorausgefüllte Adresse für die Issue-Vorlage. felder: id → Text (wie in der Vorlage). Liefert
   (url, zu_lang, weggelassen) – bei zu langer Adresse fehlt das Feld „datei“ (kommt in die Zwischenablage).
   prefilled issue form URL; if too long the "datei" field is left out (goes to the clipboard)."""
   basis = basis or "https://github.com/%s" % archiv()
   q = [("template", VORLAGEN[art]), ("title", titel)]
   q += [(k, v) for k, v in felder.items() if v not in (None, "")]
   url = basis.rstrip("/") + "/issues/new?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)
   if len(url) <= URL_MAX:
      return url, False, []
   q2 = [(k, v) for k, v in q if k != "datei"]
   # Mac-App 0.9.3.1: Feldinhalt für das Archiv wie bisher deutsch / englisch / field content German / English as before
   q2.append(("datei", "(%s / %s)" % (_T.t("c_einreichen.datei_zwischenablage", "de"),
                                      _T.t("c_einreichen.datei_zwischenablage", "en"))))
   return basis.rstrip("/") + "/issues/new?" + urllib.parse.urlencode(q2, quote_via=urllib.parse.quote), True, ["datei"]


def pruefen_text(art, text, name="eingereicht"):
   """(fehler, hinweise, titel) für einen Dateiinhalt. / errors, notes, title for a file content."""
   import tomllib
   from . import akkukatalog as K, treiberdatei as T
   if art == "akkuvorlage":
      s = K.sammlung_lesen(name, True, text=text)
      vs = s["vorlagen"]
      t = ", ".join("%s %s" % (v.get("hersteller", ""), v.get("bezeichnung", v["id"])) for v in vs[:3])
      if len(vs) > 3:
         t += " … (%d)" % len(vs)
      fehler = list(s["fehler"])
      if not vs and not fehler:
         fehler.append(_T.t("c_einreichen.keine_vorlage"))
      try:
         kopf = tomllib.loads(text)
         if kopf.get("lizenz") != "CC BY 4.0":
            fehler.append(_T.t("c_einreichen.lizenz_pflicht"))
      except Exception:
         pass
      # Mac-App 0.9.3.1: Titel für das (deutsche) Archiv / title for the (German) archive
      return fehler, s["hinweise"], _T.t("c_einreichen.titel_akkuvorlage", "de", name=t or name)
   try:
      d = tomllib.loads(text)
   except tomllib.TOMLDecodeError as e:
      return [_T.t("c_einreichen.kein_toml", fehler=e)], [], _T.t("c_einreichen.titel_ladetreiber", "de", name=name)
   try:
      erg = T._aufloesen(d, name, T._alle_roh()[0]) if d.get("basiert_auf") else d
      fehler = T.pruefen(erg, name)
   except T.TreiberdateiFehler as e:
      fehler = e.meldungen
   hinweise = []
   if not d.get("quelle"):
      hinweise.append(_T.t("c_einreichen.quelle_fehlt"))
   return fehler, hinweise, _T.t("c_einreichen.titel_ladetreiber", "de", name=d.get("name") or d.get("schluessel") or name)


# --------------------------------------------------------------------------- Teilen / share (macOS)
def _objc():
   """Objective-C-Laufzeit über ctypes laden (AppKit dazu), ohne PyObjC. / loads the Objective-C runtime via ctypes.
   EN: no PyObjC dependency; AppKit is loaded so that its classes are available."""
   import ctypes
   import ctypes.util
   objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
   ctypes.cdll.LoadLibrary("/System/Library/Frameworks/AppKit.framework/AppKit")
   objc.objc_getClass.restype = ctypes.c_void_p
   objc.sel_registerName.restype = ctypes.c_void_p
   return objc


def _msg(objc, obj, sel, *args, restype=None, argtypes=()):
   """Nachricht sel an obj senden (objc_msgSend mit passender Signatur je Aufruf, sonst stürzt arm64 ab).
   EN: sends the message sel to obj (objc_msgSend with a matching signature per call, else arm64 crashes)."""
   import ctypes
   f = ctypes.CFUNCTYPE(restype or ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, *argtypes)(
      ("objc_msgSend", objc))
   return f(obj, objc.sel_registerName(sel.encode()), *args)


def ns_urls(pfade):
   """NSArray aus NSURLs (für Tests ohne Oberfläche prüfbar). / NSArray of NSURLs."""
   import ctypes
   objc = _objc()
   NSString = objc.objc_getClass(b"NSString")
   NSURL = objc.objc_getClass(b"NSURL")
   NSMutableArray = objc.objc_getClass(b"NSMutableArray")
   arr = _msg(objc, NSMutableArray, "array")
   for p in pfade:
      s = _msg(objc, NSString, "stringWithUTF8String:", os.path.abspath(p).encode("utf-8"), argtypes=(ctypes.c_char_p,))
      u = _msg(objc, NSURL, "fileURLWithPath:", s, argtypes=(ctypes.c_void_p,))
      _msg(objc, arr, "addObject:", u, restype=ctypes.c_void_p, argtypes=(ctypes.c_void_p,))
   n = _msg(objc, arr, "count", restype=ctypes.c_ulong)
   return objc, arr, n


_PICKER = []


def teilen(widget, pfade):
   """macOS-Teilen-Menü am Widget zeigen; sonst Datei im Dateimanager zeigen. Liefert True bei Erfolg.
   show the macOS share menu at the widget; otherwise reveal the file."""
   if sys.platform == "darwin":
      try:
         import ctypes

         class NSRect(ctypes.Structure):
            _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double), ("w", ctypes.c_double), ("h", ctypes.c_double)]
         objc, arr, n = ns_urls(pfade)
         view = ctypes.c_void_p(int(widget.winId()))
         if not n or not view.value:
            raise RuntimeError(_T.kennung("keine Ansicht"))
         P = objc.objc_getClass(b"NSSharingServicePicker")
         picker = _msg(objc, _msg(objc, P, "alloc"), "initWithItems:", arr, argtypes=(ctypes.c_void_p,))
         _PICKER.append(picker)            # festhalten, solange das Menü offen ist / keep alive
         r = NSRect(0.0, 0.0, float(widget.width()), float(widget.height()))
         _msg(objc, picker, "showRelativeToRect:ofView:preferredEdge:", r, view, 1,
              restype=ctypes.c_void_p, argtypes=(NSRect, ctypes.c_void_p, ctypes.c_ulong))
         return True
      except Exception as e:
         print(_T.t("c_einreichen.teilen_fehlt", fehler=e), file=sys.stderr)
   zeigen_im_dateimanager(pfade[0])
   return False


def zeigen_im_dateimanager(pfad):
   """Datei im Finder markieren; auf anderen Systemen den Ordner öffnen. / reveals the file in the Finder, else opens
   the folder."""
   if sys.platform == "darwin":
      subprocess.Popen(["open", "-R", pfad])
   else:
      from PySide6 import QtGui, QtCore
      QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(os.path.dirname(pfad)))


# --------------------------------------------------------------------------- Mail / mail
def _as_text(t):
   return '"%s"' % str(t).replace("\\", "\\\\").replace('"', '\\"')


def mail_skript(pfade, betreff, text):
   """AppleScript für einen sichtbaren Mail-Entwurf mit Anhängen (ohne Empfänger, nicht gesendet).
   AppleScript for a visible draft with attachments (no recipient, not sent)."""
   z = ['tell application "Mail"',
        '   set m to make new outgoing message with properties {subject:%s, content:%s, visible:true}' % (
           _as_text(betreff), _as_text(text + "\n\n")),
        _T.kennung('   tell content of m')]
   for p in pfade:
      z.append(_T.kennung('      make new attachment with properties {file name:(POSIX file %s) as alias} at after the last '
                          'paragraph') % _as_text(os.path.abspath(p)))
   z += [_T.kennung('   end tell'), '   activate', _T.kennung('end tell')]
   return "\n".join(z)


def per_mail(pfade, betreff, text):
   """Mail-Entwurf mit Anhang öffnen (macOS: Mail.app; sonst mailto: ohne Anhang + Datei zeigen).
   open a mail draft with attachment."""
   from . import plattform as _P
   if not _P.nach_aussen("mail", betreff):     # Mac-App 0.9.3.1: nie im Testlauf / never in a test run
      return True
   if sys.platform == "darwin":
      r = subprocess.run(["osascript", "-e", mail_skript(pfade, betreff, text)], capture_output=True, text=True, timeout=60)
      if r.returncode == 0:
         return True
      print("Mail-Entwurf: %s" % r.stderr.strip(), file=sys.stderr)
   from PySide6 import QtGui, QtCore
   QtGui.QDesktopServices.openUrl(QtCore.QUrl("mailto:?subject=%s&body=%s" % (
      urllib.parse.quote(betreff), urllib.parse.quote(text + "\n\n" + _T.t("c_einreichen.mail_anhaengen", datei=pfade[0])))))
   zeigen_im_dateimanager(pfade[0])
   return False


# Mac-App 0.9.3.1: Katalogschlüssel (Betreff, Text) statt fester Texte / catalogue keys (subject, text)
MAILTEXT = {
   "akkuvorlage": ("c_einreichen.mail_akkuvorlage_betreff", "c_einreichen.mail_akkuvorlage_text"),
   "ladetreiber": ("c_einreichen.mail_ladetreiber_betreff", "c_einreichen.mail_ladetreiber_text"),
   # Mac-App 3.9
   "treibertest": ("c_einreichen.mail_treibertest_betreff", "c_einreichen.mail_treibertest_text"),
}


# --------------------------------------------------------------------------- Oberfläche / UI
def einreichen_dialog(parent, art, text, name):
   """„Zur Prüfung einreichen …“ – prüfen, Angaben erfragen, Browser erst nach Rückfrage öffnen.
   submit for review: check, ask for details, open the browser only after asking."""
   from PySide6 import QtWidgets, QtGui, QtCore
   fehler, hinweise, titel = pruefen_text(art, text, name)
   d = QtWidgets.QDialog(parent)
   art_text = _T.t("c_einreichen.art_akkuvorlage") if art == "akkuvorlage" else _T.t("c_einreichen.art_ladetreiber")
   d.setWindowTitle(_T.t("c_einreichen.titel", art=art_text))
   d.resize(640, 560)
   lay = QtWidgets.QVBoxLayout(d)
   info = QtWidgets.QLabel(_T.t("c_einreichen.info", art=art_text, archiv=archiv()))
   info.setWordWrap(True)
   lay.addWidget(info)
   pb = QtWidgets.QTextBrowser()
   z = []
   if fehler:
      z.append("<b style='color:#c00'>%s</b><ul>%s</ul>" % (_T.t("c_einreichen.fehler_kopf"), "".join(
         "<li>%s</li>" % _T.uebersetzen(str(f)).replace("<", "&lt;") for f in fehler)))
   else:
      z.append("<b style='color:#080'>%s</b>" % _T.t("c_einreichen.bestanden"))
   if hinweise:
      z.append("<b>%s</b><ul>%s</ul>" % (_T.t("c_einreichen.hinweise"), "".join(
         "<li>%s</li>" % _T.uebersetzen(str(h)).replace("<", "&lt;") for h in hinweise[:20])))
   pb.setHtml("".join(z)); pb.setMaximumHeight(160)
   lay.addWidget(pb)
   form = QtWidgets.QFormLayout()
   e_titel = QtWidgets.QLineEdit(titel); form.addRow(_T.t("c_einreichen.feld_titel"), e_titel)
   e_quelle = QtWidgets.QPlainTextEdit(); e_quelle.setPlaceholderText(
      _T.t("c_einreichen.quelle_tip_akku") if art == "akkuvorlage" else _T.t("c_einreichen.quelle_tip_treiber"))
   e_quelle.setMaximumHeight(70)
   form.addRow(_T.t("c_einreichen.feld_quelle"), e_quelle)
   e_ausgabe = QtWidgets.QLineEdit()
   form.addRow(_T.t("c_einreichen.feld_ausgabe") if art == "akkuvorlage" else _T.t("c_einreichen.feld_firmware"), e_ausgabe)
   if art == "akkuvorlage":
      c_herk = QtWidgets.QComboBox()
      # Mac-App 0.9.3.1: Anzeige in der Programmsprache, Wert fürs Archiv wie bisher „deutsch / englisch“
      # display in the program language, value for the archive "German / English" as before
      # (Werte = Auswahlpunkte der Issue-Vorlage im Archiv / values = options of the issue form in the archive)
      for t, w in (("herk_datenblatt", _T.kennung("Datenblatt / data sheet")),
                   ("herk_herstellerseite", _T.kennung("Herstellerseite / manufacturer page")),
                   ("herk_haendler", _T.kennung("Händlerangabe / dealer information")),
                   ("herk_messung", _T.kennung("eigene Messung / own measurement"))):
         c_herk.addItem(_T.t("c_einreichen." + t), w)
      form.addRow(_T.t("c_einreichen.feld_herkunft"), c_herk)
      try:
         from .alcconfig import ALCCONFIG
         nn = ALCCONFIG.get(NAME, "akkuvorlage_nennung", "")
      except Exception:
         nn = ""
      e_nenn = QtWidgets.QLineEdit(nn); form.addRow(_T.t("c_einreichen.feld_nennung"), e_nenn)
   else:
      c_herk = QtWidgets.QComboBox()
      # Mac-App 0.9.3.1: Anzeige in der Programmsprache, Wert = Auswahlpunkt der Issue-Vorlage wie bisher
      # display in the program language, value = option of the issue form as before
      for t, w in (("erprobt_nein", _T.kennung("nein / no")),
                   ("erprobt_lesen", _T.kennung("nur Lesen (Meßwerte, Einstellungen) / reading only")),
                   ("erprobt_schreiben", _T.kennung("Lesen und Schreiben (Einstellungen, Programme starten) / reading and writing"))):
         c_herk.addItem(_T.t("c_einreichen." + t), w)
      form.addRow(_T.t("c_einreichen.feld_erprobt"), c_herk)
      e_nenn = QtWidgets.QPlainTextEdit(); e_nenn.setMaximumHeight(60); form.addRow(_T.t("c_einreichen.hinweise"), e_nenn)
   lizenz = QtWidgets.QCheckBox(_T.t("c_einreichen.lizenz_haken"))
   form.addRow(lizenz)
   lay.addLayout(form)
   bb = QtWidgets.QDialogButtonBox()
   ok = bb.addButton(_T.t("c_einreichen.browser_knopf"), QtWidgets.QDialogButtonBox.AcceptRole)
   bb.addButton(_T.t("knopf.abbrechen"), QtWidgets.QDialogButtonBox.RejectRole)
   ok.setEnabled(not fehler)
   bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
   lay.addWidget(bb)
   while True:
      if d.exec() != QtWidgets.QDialog.Accepted:
         return None
      if not e_quelle.toPlainText().strip():
         QtWidgets.QMessageBox.information(d, _T.t("c_einreichen.einreichen_titel"), _T.t("c_einreichen.quelle_angeben")); continue
      if not lizenz.isChecked():
         QtWidgets.QMessageBox.information(d, _T.t("c_einreichen.einreichen_titel"), _T.t("c_einreichen.ohne_lizenz")); continue
      break
   if art == "akkuvorlage":
      felder = dict(modell=e_titel.text().replace(_T.t("c_einreichen.titel_akkuvorlage", "de", name=""), ""), quelle=e_quelle.toPlainText().strip(),
                    ausgabe=e_ausgabe.text().strip(), datei=text, namensnennung=e_nenn.text().strip(),
                    sicherheit=c_herk.currentData())
   else:
      felder = dict(geraet=e_titel.text().replace(_T.t("c_einreichen.titel_ladetreiber", "de", name=""), ""), quelle=e_quelle.toPlainText().strip(),
                    firmware=e_ausgabe.text().strip(), datei=text, hinweise=e_nenn.toPlainText().strip(),
                    erprobt=c_herk.currentData())
      try:
         import tomllib
         felder["basis"] = tomllib.loads(text).get("basiert_auf", "")
      except Exception:
         pass
   url, zu_lang, _w = issue_url(art, e_titel.text().strip(), felder)
   t = _T.t("c_einreichen.browser_frage", url=url[:200] + ("…" if len(url) > 200 else ""))
   if zu_lang:
      QtWidgets.QApplication.clipboard().setText(text)
      t += _T.t("c_einreichen.zu_gross")
   if QtWidgets.QMessageBox.question(parent, _T.t("c_einreichen.pruefung_titel"), t) != QtWidgets.QMessageBox.Yes:
      return None
   QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromEncoded(url.encode("ascii")))
   return url


def teilen_oder_mailen(parent, widget, art, pfade, wie):
   """wie: "teilen" | "mail". / share or mail exported files."""
   if wie == "teilen":
      return teilen(widget, pfade)
   betreff, text = (_T.t(x) for x in MAILTEXT[art])
   return per_mail(pfade, _T.t("c_einreichen.mail_betreff", art=betreff, datei=os.path.basename(pfade[0])), text)


def tauschordner():
   """Ablage für Dateien zum Teilen/Mailen. / folder for files to share or mail."""
   from . import plattform
   o = os.path.join(plattform.daten_ordner(), "Zum Teilen")
   os.makedirs(o, exist_ok=True)
   return o
