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
   q2.append(("datei", "(Inhalt ist in der Zwischenablage bzw. als Datei angehängt – bitte hier einfügen / "
                       "content is on the clipboard – please paste here)"))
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
         fehler.append("keine Vorlage in der Datei")
      try:
         kopf = tomllib.loads(text)
         if kopf.get("lizenz") != "CC BY 4.0":
            fehler.append("lizenz muß „CC BY 4.0“ sein (beim Export aus dem Programm automatisch)")
      except Exception:
         pass
      return fehler, s["hinweise"], "Akkuvorlage: " + (t or name)
   try:
      d = tomllib.loads(text)
   except tomllib.TOMLDecodeError as e:
      return ["kein gültiges TOML: %s" % e], [], "Ladetreiber: " + name
   try:
      erg = T._aufloesen(d, name, T._alle_roh()[0]) if d.get("basiert_auf") else d
      fehler = T.pruefen(erg, name)
   except T.TreiberdateiFehler as e:
      fehler = e.meldungen
   hinweise = []
   if not d.get("quelle"):
      hinweise.append("Feld „quelle“ (Protokollquelle) fehlt in der Datei – bitte im Formular angeben")
   return fehler, hinweise, "Ladetreiber: %s" % (d.get("name") or d.get("schluessel") or name)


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
            raise RuntimeError("keine Ansicht")
         P = objc.objc_getClass(b"NSSharingServicePicker")
         picker = _msg(objc, _msg(objc, P, "alloc"), "initWithItems:", arr, argtypes=(ctypes.c_void_p,))
         _PICKER.append(picker)            # festhalten, solange das Menü offen ist / keep alive
         r = NSRect(0.0, 0.0, float(widget.width()), float(widget.height()))
         _msg(objc, picker, "showRelativeToRect:ofView:preferredEdge:", r, view, 1,
              restype=ctypes.c_void_p, argtypes=(NSRect, ctypes.c_void_p, ctypes.c_ulong))
         return True
      except Exception as e:
         print("Teilen-Menü nicht verfügbar: %s" % e, file=sys.stderr)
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
        '   tell content of m']
   for p in pfade:
      z.append('      make new attachment with properties {file name:(POSIX file %s) as alias} at after the last paragraph'
               % _as_text(os.path.abspath(p)))
   z += ['   end tell', '   activate', 'end tell']
   return "\n".join(z)


def per_mail(pfade, betreff, text):
   """Mail-Entwurf mit Anhang öffnen (macOS: Mail.app; sonst mailto: ohne Anhang + Datei zeigen).
   open a mail draft with attachment."""
   if sys.platform == "darwin":
      r = subprocess.run(["osascript", "-e", mail_skript(pfade, betreff, text)], capture_output=True, text=True, timeout=60)
      if r.returncode == 0:
         return True
      print("Mail-Entwurf: %s" % r.stderr.strip(), file=sys.stderr)
   from PySide6 import QtGui, QtCore
   QtGui.QDesktopServices.openUrl(QtCore.QUrl("mailto:?subject=%s&body=%s" % (
      urllib.parse.quote(betreff), urllib.parse.quote(text + "\n\n(Datei bitte anhängen: %s)" % pfade[0]))))
   zeigen_im_dateimanager(pfade[0])
   return False


MAILTEXT = {
   "akkuvorlage": ("Akkuvorlage", "Anbei eine Akkuvorlage für „Mathias Akku-Werkzeug“ (CC BY 4.0).\n"
                   "Öffnen: Doppelklick auf die Datei oder ins Programmfenster ziehen – es erscheint eine Vorschau."),
   "ladetreiber": ("Ladetreiber", "Anbei ein Ladetreiber für „Mathias Akku-Werkzeug“.\n"
                   "Öffnen: Doppelklick auf die Datei oder ins Programmfenster ziehen – es erscheint eine Vorschau.\n"
                   "Neue Treiber gelten als ungeprüft: Schreibbefehle erst nach Freigabe je Gerät."),
   # Mac-App 3.9
   "treibertest": ("Treibertest", "Anbei ein Treibertest-Bericht aus „Mathias Akku-Werkzeug“ (ohne persönliche "
                   "Daten, Seriennummer nur als Hash).\nEr zeigt, welche Werte des Ladetreibers am echten Gerät stimmen."),
}


# --------------------------------------------------------------------------- Oberfläche / UI
def einreichen_dialog(parent, art, text, name):
   """„Zur Prüfung einreichen …“ – prüfen, Angaben erfragen, Browser erst nach Rückfrage öffnen.
   submit for review: check, ask for details, open the browser only after asking."""
   from PySide6 import QtWidgets, QtGui, QtCore
   fehler, hinweise, titel = pruefen_text(art, text, name)
   d = QtWidgets.QDialog(parent)
   d.setWindowTitle("Zur Prüfung einreichen – %s" % ("Akkuvorlage" if art == "akkuvorlage" else "Ladetreiber"))
   d.resize(640, 560)
   lay = QtWidgets.QVBoxLayout(d)
   info = QtWidgets.QLabel(
      "Das Programm lädt nichts hoch. Es füllt das Formular „%s einreichen“ des Archivs <code>%s</code> vor und "
      "öffnet es nach Rückfrage im Browser; dort schicken Sie es selbst ab (GitHub-Konto nötig). "
      "Bitte keine Mailadresse eintragen." % ("Akkuvorlage" if art == "akkuvorlage" else "Ladetreiber", archiv()))
   info.setWordWrap(True)
   lay.addWidget(info)
   pb = QtWidgets.QTextBrowser()
   z = []
   if fehler:
      z.append("<b style='color:#c00'>Fehler – so nicht einreichbar:</b><ul>%s</ul>" % "".join(
         "<li>%s</li>" % str(f).replace("<", "&lt;") for f in fehler))
   else:
      z.append("<b style='color:#080'>Prüfung bestanden.</b>")
   if hinweise:
      z.append("<b>Hinweise:</b><ul>%s</ul>" % "".join("<li>%s</li>" % str(h).replace("<", "&lt;") for h in hinweise[:20]))
   pb.setHtml("".join(z)); pb.setMaximumHeight(160)
   lay.addWidget(pb)
   form = QtWidgets.QFormLayout()
   e_titel = QtWidgets.QLineEdit(titel); form.addRow("Titel:", e_titel)
   e_quelle = QtWidgets.QPlainTextEdit(); e_quelle.setPlaceholderText(
      "Link zum Datenblatt / zur Herstellerseite" if art == "akkuvorlage" else "Anleitung, Protokollbeschreibung, eigene Mitschnitte")
   e_quelle.setMaximumHeight(70)
   form.addRow("Quelle/Datenblatt (Pflicht):", e_quelle)
   e_ausgabe = QtWidgets.QLineEdit()
   form.addRow("Ausgabe/Datum:" if art == "akkuvorlage" else "Firmware:", e_ausgabe)
   if art == "akkuvorlage":
      c_herk = QtWidgets.QComboBox()
      for t in ("Datenblatt / data sheet", "Herstellerseite / manufacturer page", "Händlerangabe / dealer information",
                "eigene Messung / own measurement"):
         c_herk.addItem(t)
      form.addRow("Herkunft der Werte:", c_herk)
      try:
         from .alcconfig import ALCCONFIG
         nn = ALCCONFIG.get(NAME, "akkuvorlage_nennung", "")
      except Exception:
         nn = ""
      e_nenn = QtWidgets.QLineEdit(nn); form.addRow("Namensnennung:", e_nenn)
   else:
      c_herk = QtWidgets.QComboBox()
      for t in ("nein / no", "nur Lesen (Meßwerte, Einstellungen) / reading only",
                "Lesen und Schreiben (Einstellungen, Programme starten) / reading and writing"):
         c_herk.addItem(t)
      form.addRow("Am echten Gerät erprobt:", c_herk)
      e_nenn = QtWidgets.QPlainTextEdit(); e_nenn.setMaximumHeight(60); form.addRow("Hinweise:", e_nenn)
   lizenz = QtWidgets.QCheckBox("Ich stelle die Datei unter CC BY 4.0 zur Verfügung.")
   form.addRow(lizenz)
   lay.addLayout(form)
   bb = QtWidgets.QDialogButtonBox()
   ok = bb.addButton("Formular im Browser öffnen …", QtWidgets.QDialogButtonBox.AcceptRole)
   bb.addButton("Abbrechen", QtWidgets.QDialogButtonBox.RejectRole)
   ok.setEnabled(not fehler)
   bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
   lay.addWidget(bb)
   while True:
      if d.exec() != QtWidgets.QDialog.Accepted:
         return None
      if not e_quelle.toPlainText().strip():
         QtWidgets.QMessageBox.information(d, "Einreichen", "Bitte die Quelle angeben (Datenblatt, Anleitung …)."); continue
      if not lizenz.isChecked():
         QtWidgets.QMessageBox.information(d, "Einreichen", "Ohne CC BY 4.0 kann die Datei nicht ins Archiv."); continue
      break
   if art == "akkuvorlage":
      felder = dict(modell=e_titel.text().replace("Akkuvorlage: ", ""), quelle=e_quelle.toPlainText().strip(),
                    ausgabe=e_ausgabe.text().strip(), datei=text, namensnennung=e_nenn.text().strip(),
                    sicherheit=c_herk.currentText())
   else:
      felder = dict(geraet=e_titel.text().replace("Ladetreiber: ", ""), quelle=e_quelle.toPlainText().strip(),
                    firmware=e_ausgabe.text().strip(), datei=text, hinweise=e_nenn.toPlainText().strip(),
                    erprobt=c_herk.currentText())
      try:
         import tomllib
         felder["basis"] = tomllib.loads(text).get("basiert_auf", "")
      except Exception:
         pass
   url, zu_lang, _w = issue_url(art, e_titel.text().strip(), felder)
   t = "Jetzt den Browser mit dem vorausgefüllten Formular öffnen?\n\n%s" % (url[:200] + ("…" if len(url) > 200 else ""))
   if zu_lang:
      QtWidgets.QApplication.clipboard().setText(text)
      t += ("\n\nDie Datei ist zu groß für die Adresse: Ihr Inhalt liegt jetzt in der Zwischenablage – im Formular "
            "beim Feld „Datei“ einfügen (oder die Datei anhängen).")
   if QtWidgets.QMessageBox.question(parent, "Zur Prüfung einreichen", t) != QtWidgets.QMessageBox.Yes:
      return None
   QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromEncoded(url.encode("ascii")))
   return url


def teilen_oder_mailen(parent, widget, art, pfade, wie):
   """wie: "teilen" | "mail". / share or mail exported files."""
   if wie == "teilen":
      return teilen(widget, pfade)
   betreff, text = MAILTEXT[art]
   return per_mail(pfade, "%s: %s" % (betreff, os.path.basename(pfade[0])), text)


def tauschordner():
   """Ablage für Dateien zum Teilen/Mailen. / folder for files to share or mail."""
   from . import plattform
   o = os.path.join(plattform.daten_ordner(), "Zum Teilen")
   os.makedirs(o, exist_ok=True)
   return o
