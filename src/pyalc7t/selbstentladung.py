# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später):
# Menüpunkt „Selbstentladung messen …“ – geführter Ablauf für alle Zellchemien (laden → ruhen → Rest messen →
# % je Monat). Der Ablauf selbst steckt in lsd.py (art = "selbstentladung"), damit Erinnerung, Kalender,
# Schnellstart-Warnung und Verwaltung für beide Prüfungen gleich funktionieren.
# Menu item "measure self-discharge" – a guided procedure for all cell chemistries (charge → rest → measure
# what is left → % per month). The procedure itself lives in lsd.py (art = "selbstentladung"), so that reminder,
# calendar, quick-start warning and management work the same for both tests.
#
from PySide6 import QtGui, QtWidgets

from . import texte as T


def akku_waehlen(parent=None):
   """Akku aus der Liste der nicht ausgemusterten Akkus mit Akkutyp wählen; Nummer oder None.
      Lets the user pick a battery (not retired, with a battery type); returns its number or None."""
   from .akkudb import db
   with db() as c:
      rows = c.execute("""SELECT a.nummer, a.bezeichnung, v.name AS vname FROM akkus a JOIN vorlagen v ON v.id=a.vorlage_id
                          WHERE COALESCE(a.ausgemustert,0)=0 ORDER BY a.nummer""").fetchall()
   if not rows:
      QtWidgets.QMessageBox.information(parent, T.t("c_selbstentladung.titel"), T.t("c_selbstentladung.kein_akku"))
      return None
   eintraege = ["%s – %s" % (r["nummer"], " · ".join(x for x in (r["bezeichnung"], r["vname"]) if x)) for r in rows]
   t, ok = QtWidgets.QInputDialog.getItem(parent, T.t("c_selbstentladung.titel"), T.t("c_selbstentladung.akku"), eintraege, 0, False)
   if not ok:
      return None
   return rows[eintraege.index(t)]["nummer"]


def starten(parent=None, nummer=None):
   """Startet die Selbstentladungsmessung (fragt nach dem Akku, wenn keine Nummer kommt).
      Starts the self-discharge measurement (asks for the battery if no number is given)."""
   from . import lsd
   nummer = nummer or akku_waehlen(parent)
   if nummer:
      return lsd.start_dialog(nummer, parent, "selbstentladung")
   return False


def einrichten(alc, menu):
   """Hängt den Menüpunkt ein; danach wird die Schnellstart-Anzeige aufgefrischt.
      Adds the menu item; afterwards the quick-start display is refreshed."""
   a = menu.addAction(T.t("c_selbstentladung.menue"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: (starten(alc.ui), alc.schnellstart.info() if hasattr(alc, "schnellstart") else None))
   return a
