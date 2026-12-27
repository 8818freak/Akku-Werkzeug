# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später), Version 3.4:
# Dateiaustausch: .akkuvorlage (eine oder mehrere Akkuvorlagen) und .ladetreiber (Gerätetreiber), Inhalt TOML.
# Doppelklick im Finder, Hineinziehen ins Fenster oder „Öffnen mit“ → Vorschau mit Prüfung → „Übernehmen“
# kopiert in den eigenen Ordner. Ältere .toml-Dateien werden am Inhalt erkannt.
# File exchange: .akkuvorlage (battery templates) and .ladetreiber (charger drivers), content TOML.
# Double click, drag into the window or "open with" → preview with check → "install" copies into the own folder.
import os
import tomllib

ENDUNGEN = (".akkuvorlage", ".ladetreiber", ".toml")


def art_von(pfad):
   """"akkuvorlage" | "ladetreiber" | None – nach Endung, bei .toml nach Inhalt.
   kind by extension, for .toml by content."""
   n = pfad.lower()
   if n.endswith(".akkuvorlage"):
      return "akkuvorlage"
   if n.endswith(".ladetreiber"):
      return "ladetreiber"
   if n.endswith(".toml"):
      try:
         with open(pfad, "rb") as f:
            d = tomllib.load(f)
      except (OSError, tomllib.TOMLDecodeError):
         return None
      from . import akkukatalog
      if d.get("format") == akkukatalog.FORMAT or "vorlage" in d:
         return "akkuvorlage"
      if "schluessel" in d and ("protokoll" in d or "basiert_auf" in d):
         return "ladetreiber"
   return None


def ist_austauschdatei(pfad):
   return os.path.isfile(pfad) and pfad.lower().endswith(ENDUNGEN) and art_von(pfad) is not None


def vorschau(pfad):
   """dict(art, titel, html, fehler[], ok) zur Anzeige vor der Übernahme.
   returns the preview data (kind, title, html, errors, ok) to show before installing."""
   from . import akkukatalog as K, treiberdatei as T
   art = art_von(pfad)
   esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
   if art == "akkuvorlage":
      s = K.sammlung_lesen(pfad, True)
      vorh = K.alle()["vorlagen"]
      z = ["<b>Akkuvorlagen: %s</b> (%d Vorlagen)<br>" % (esc(s["kopf"].get("sammlung") or os.path.basename(pfad)), len(s["vorlagen"]))]
      if s["kopf"].get("lizenz"):
         z.append("Lizenz: %s · Namensnennung: %s<br>" % (esc(s["kopf"].get("lizenz")), esc(s["kopf"].get("namensnennung", "–"))))
      z.append("<ul>")
      for v in s["vorlagen"]:
         alt = vorh.get(v["id"])
         zus = "neu" if alt is None else ("ersetzt eigene Fassung" if alt.get("_eigen") else "überdeckt mitgelieferte Fassung")
         z.append("<li>%s – %s, %s mAh <i>(%s)</i></li>" % (esc(v.get("bezeichnung") or v["id"]), esc(K.TYP_LANG.get(v["akkutyp"], v["akkutyp"])),
                                                         esc(K.kapazitaet_mah(v) or "?"), zus))
      z.append("</ul>")
      fehler = s["fehler"] + ["Hinweis: " + h for h in s["hinweise"]]
      return dict(art=art, titel="Akkuvorlagen übernehmen", html="".join(z), fehler=fehler, ok=bool(s["vorlagen"]))
   if art == "ladetreiber":
      b, f = T.vorschau(pfad)
      if b is None:
         return dict(art=art, titel="Ladetreiber übernehmen", html="<b>Ladetreiber %s</b>" % esc(os.path.basename(pfad)),
                     fehler=[f], ok=False)
      alt = T.beschreibung(b.schluessel)
      z = ["<b>Ladetreiber: %s</b> (<code>%s</code>)<br>" % (esc(b.name), esc(b.schluessel)),
           "Hersteller: %s · Kanäle: %d · Protokoll: %s · %s<br>" % (esc(b.hersteller or "–"), b.kanaele, esc(b.protokoll),
                                                                  "am Gerät erprobt" if b.getestet else "ungetestet"),
           "Quelle: %s<br>" % esc(b.quelle or "–")]
      if b.daten.get("basis"):
         z.append("Basiert auf: <code>%s</code><br>" % esc(b.daten["basis"]))
      if alt is not None:
         z.append("<br><i>Ersetzt den vorhandenen Treiber mit diesem Schlüssel (%s).</i>" % ("eigene Datei" if alt.eigen else "eingebaut/Sammlung"))
      return dict(art=art, titel="Ladetreiber übernehmen", html="".join(z), fehler=[], ok=True)
   return dict(art=None, titel="Datei öffnen", html="Unbekannter Dateityp: %s" % esc(os.path.basename(pfad)),
               fehler=[], ok=False)


def uebernehmen(pfad):
   """Datei in den eigenen Ordner übernehmen. Liefert den Zielpfad. / install into the own folder."""
   from . import akkukatalog as K, treiberdatei as T
   art = art_von(pfad)
   if art == "akkuvorlage":
      e = K.import_toml(pfad)
      return e["pfad"]
   if art == "ladetreiber":
      ziel = T.uebernehmen(pfad)
      try:
         from . import treiber
         treiber.modelle(True)
      except Exception:
         pass
      return ziel
   raise ValueError("Unbekannter Dateityp")


def oeffnen(parent, pfad):
   """Vorschau-Dialog zeigen und auf Wunsch übernehmen. / show preview dialog, install on request."""
   from PySide6 import QtWidgets
   v = vorschau(pfad)
   d = QtWidgets.QDialog(parent)
   d.setWindowTitle(v["titel"])
   d.resize(640, 460)
   lay = QtWidgets.QVBoxLayout(d)
   lay.addWidget(QtWidgets.QLabel("Datei: <code>%s</code>" % pfad.replace("&", "&amp;").replace("<", "&lt;")))
   tb = QtWidgets.QTextBrowser()
   html = v["html"]
   if v["fehler"]:
      html += "<br><b style='color:#c00'>Fehler/Hinweise:</b><ul>%s</ul>" % "".join(
         "<li><pre>%s</pre></li>" % str(f).replace("&", "&amp;").replace("<", "&lt;") for f in v["fehler"])
   tb.setHtml(html)
   lay.addWidget(tb, 1)
   bb = QtWidgets.QDialogButtonBox()
   ok = bb.addButton("Übernehmen", QtWidgets.QDialogButtonBox.AcceptRole)
   ok.setEnabled(v["ok"])
   bb.addButton("Abbrechen", QtWidgets.QDialogButtonBox.RejectRole)
   bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
   lay.addWidget(bb)
   if d.exec() != QtWidgets.QDialog.Accepted:
      return None
   try:
      ziel = uebernehmen(pfad)
   except Exception as e:
      QtWidgets.QMessageBox.warning(parent, v["titel"], "Übernahme fehlgeschlagen: %s" % e)
      return None
   QtWidgets.QMessageBox.information(parent, v["titel"], "Übernommen nach\n%s" % ziel)
   return ziel


def ziehen_einrichten(fenster, parent_fn=None):
   """Hineinziehen von .akkuvorlage/.ladetreiber ins Hauptfenster erlauben.
   allows drag & drop of template and driver files onto the main window."""
   from PySide6 import QtCore

   class _Zieh(QtCore.QObject):
      """Ereignisfilter für das Fenster: nimmt nur passende lokale Dateien an.
      event filter for the window: accepts only matching local files."""
      def eventFilter(self, obj, ev):
         """Ziehen nur bei passender Endung annehmen; beim Loslassen die Dateien öffnen.
         accept the drag only for a matching extension; on drop open the files."""
         t = ev.type()
         if t in (QtCore.QEvent.DragEnter, QtCore.QEvent.DragMove):
            md = ev.mimeData()
            if md.hasUrls() and any(u.isLocalFile() and u.toLocalFile().lower().endswith(ENDUNGEN) for u in md.urls()):
               ev.acceptProposedAction()
               return True
         elif t == QtCore.QEvent.Drop:
            md = ev.mimeData()
            pfade = [u.toLocalFile() for u in md.urls() if u.isLocalFile() and u.toLocalFile().lower().endswith(ENDUNGEN)]
            if pfade:
               ev.acceptProposedAction()
               for p in pfade:
                  QtCore.QTimer.singleShot(0, lambda p=p: oeffnen(parent_fn() if parent_fn else fenster, p))
               return True
         return False

   fenster.setAcceptDrops(True)
   f = _Zieh(fenster)
   fenster.installEventFilter(f)
   fenster._austausch_filter = f
   return f
