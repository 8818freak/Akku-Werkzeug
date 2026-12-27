# -*- coding: utf-8 -*-
# Mac-App 0.6.0: optionale Programmsperre für das Programmfenster (ab Werk AUS)
# Mac app 0.6.0: optional program lock for the desktop window (OFF by default)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Ist sie eingeschaltet, fragt das Programm beim Start (und auf Wunsch nach Leerlauf) nach einem Paßwort, bevor das
# Hauptfenster bedienbar ist. Gespeichert wird nur ein scrypt-Hash in „Programmsperre.json“ (Rechte 0600) im
# Datenordner. Das ist ein Schutz gegen Neugierige am gemeinsam genutzten Rechner, KEIN Schutz gegen jemanden mit
# Zugriff auf das Benutzerkonto: Notweg (steht in der Anleitung) = diese Datei löschen, dann startet das Programm
# ohne Sperre. Die Ladegeräte laufen während der Sperre weiter; Meßdaten werden weiter aufgezeichnet.
# when enabled, the program asks for a password at start before the window can be used. Only a scrypt hash is
# stored in "Programmsperre.json" (0600). Protection against the curious, NOT against someone with account access:
# emergency path (in the manual) = delete this file. Chargers keep running and data keeps being recorded.
#
import json
import os

from . import konto

DATEI = "Programmsperre.json"


def pfad():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), DATEI)


def laden():
   """Gespeicherte Sperrdaten; {} wenn keine Sperre (oder Datei kaputt).
      Stored lock data; {} if there is no lock (or the file is broken)."""
   try:
      with open(pfad(), "r", encoding="utf-8") as f:
         d = json.load(f)
      return d if d.get("hash") else {}
   except (OSError, ValueError):
      return {}


def aktiv():
   return bool(laden())


def einschalten(passwort, leerlauf_min=0):
   """Sperre setzen: nur der Hash wird gespeichert, Datei mit Rechten 0600, atomar über „.neu“ ersetzt.
      Enable the lock: only the hash is stored, file with mode 0600, replaced atomically via ".neu"."""
   f = konto.passwort_fehler(passwort)
   if f:
      raise ValueError(f)
   d = dict(hash=konto.hash_bilden(passwort), leerlauf_min=max(0, int(leerlauf_min or 0)))
   p = pfad()
   os.makedirs(os.path.dirname(p), exist_ok=True)
   fd = os.open(p + ".neu", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
   with os.fdopen(fd, "w", encoding="utf-8") as fh:
      json.dump(d, fh)
   os.replace(p + ".neu", p)


def ausschalten(passwort):
   """Sperre aufheben, nur mit dem richtigen Paßwort. / Disable the lock, only with the correct password."""
   if not pruefen(passwort):
      raise ValueError("Paßwort falsch")
   try:
      os.remove(pfad())
   except FileNotFoundError:
      pass


def pruefen(passwort):
   d = laden()
   return (not d) or konto.hash_pruefen(passwort or "", d["hash"])


# ------------------------------------------------------------------------------------------------ Oberfläche / UI
def abfragen(parent=None, titel="Programmsperre"):
   """Paßwort abfragen, bis es stimmt oder abgebrochen wird. True = frei. / ask until correct or cancelled."""
   if not aktiv():
      return True
   from PySide6 import QtWidgets
   fehl = 0
   while True:
      pw, ok = QtWidgets.QInputDialog.getText(
         parent, titel, ("Paßwort falsch. " if fehl else "") +
         "Das Akku-Werkzeug ist gesperrt. Bitte das Paßwort der Programmsperre eingeben.\n"
         "(Die Ladegeräte laufen weiter.)", QtWidgets.QLineEdit.Password)
      if not ok:
         return False
      if pruefen(pw):
         return True
      fehl += 1
      if fehl >= 5:
         import time
         time.sleep(min(30, 2 ** (fehl - 4)))                # bremst Raten / slows guessing


def einstellen(parent=None):
   """Menü „Programmsperre …“: ein- oder ausschalten, je nach aktuellem Zustand.
      Menu "Programmsperre …": enable or disable the lock, depending on the current state."""
   from PySide6 import QtWidgets
   if aktiv():
      pw, ok = QtWidgets.QInputDialog.getText(parent, "Programmsperre ausschalten",
                                              "Zum Ausschalten bitte das bisherige Paßwort eingeben:",
                                              QtWidgets.QLineEdit.Password)
      if not ok:
         return
      try:
         ausschalten(pw)
         QtWidgets.QMessageBox.information(parent, "Programmsperre", "Die Programmsperre ist ausgeschaltet.")
      except ValueError as e:
         QtWidgets.QMessageBox.warning(parent, "Programmsperre", str(e))
      return
   if QtWidgets.QMessageBox.question(
         parent, "Programmsperre einschalten",
         "Mit Programmsperre fragt das Akku-Werkzeug beim Start nach einem Paßwort.\n\n"
         "Das schützt vor neugierigen Mitbenutzern, nicht vor jemandem mit Zugriff auf Dein Benutzerkonto. "
         "Paßwort vergessen? Notweg: Programm beenden und die Datei\n%s\nlöschen (steht auch in der Anleitung).\n\n"
         "Jetzt einschalten?" % pfad()) != QtWidgets.QMessageBox.Yes:
      return
   pw, ok = QtWidgets.QInputDialog.getText(parent, "Programmsperre", "Neues Paßwort (mindestens %d Zeichen):"
                                           % konto.MIN_LAENGE, QtWidgets.QLineEdit.Password)
   if not ok:
      return
   pw2, ok = QtWidgets.QInputDialog.getText(parent, "Programmsperre", "Paßwort wiederholen:", QtWidgets.QLineEdit.Password)
   if not ok:
      return
   if pw != pw2:
      QtWidgets.QMessageBox.warning(parent, "Programmsperre", "Die beiden Eingaben sind verschieden.")
      return
   try:
      einschalten(pw)
      QtWidgets.QMessageBox.information(parent, "Programmsperre", "Die Programmsperre ist eingeschaltet. "
                                        "Ab dem nächsten Start fragt das Programm nach dem Paßwort.")
   except ValueError as e:
      QtWidgets.QMessageBox.warning(parent, "Programmsperre", str(e))
