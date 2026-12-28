# -*- coding: utf-8 -*-
# Mac-App 0.8.5: englische Texte für die HTTP-API (Accept-Language: en bzw. ?lang=en). Ohne Qt.
# Übersetzt werden feste Meldungen und Fehlertexte der Schnittstelle, Meldungsarten, Zwecke des Ladelotsen und die
# häufigen Meldungstexte (Kanal fertig/fehlgeschlagen, Ladelotse, Erstaufnahme). Unbekannte Texte bleiben deutsch.
# Mac app 0.8.5: English texts for the HTTP API (Accept-Language: en or ?lang=en). No Qt.
# Fixed messages and error texts, notification kinds, pilot purposes and the frequent notification texts are
# translated; unknown texts stay German.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import re

# Meldungsarten / notification kinds (Gegenstück zu meldungen.ARTEN / counterpart of meldungen.ARTEN)
ARTEN_EN = {"fertig": "Process finished", "fehler": "Process failed / error",
            "warnung": "Warnings (temperature, deviation)", "lotse": "Charging pilot: re-plug, next step",
            "erinnerung": "Charging reminders", "system": "System messages (storage, network drive, update)"}

# Rechte und Filter (für /ich) / rights and filters (for /ich)
RECHTE_EN = {"lesen": "View status, curves and batteries", "steuern": "Start and stop channels",
             "drucken": "Print labels", "akkus": "Create and edit batteries",
             "einstellungen": "Set up devices, interfaces, network and printers",
             "aktualisieren": "Install program updates", "benutzer": "Manage users"}
FILTER_EN = {"alle": "all processes", "eigene": "only started by me", "ohne_gast": "without guest batteries",
             "gast": "only guest batteries"}

# Felder, die am Gerät einzustellen sind (Ladelotse im Dienst) / fields to set on the device (pilot in the service)
FELDER_EN = {"Akkutyp": "Battery type", "Zellen": "Cells", "Programm": "Program", "Nennkapazität": "Nominal capacity",
             "Ladestrom höchstens": "Charge current at most", "Entladestrom höchstens": "Discharge current at most"}

# Programmnamen / program names (alccore.dict_programme, PROGRAMME)
PROGRAMME_EN = {"Laden": "Charge", "Entladen": "Discharge", "Entladen/Laden": "Discharge/charge",
                "Entladen-Laden": "Discharge/charge", "Test": "Test", "Auffrischen": "Refresh",
                "Zyklisch": "Cycle", "Wartung": "Maintenance", "Formieren": "Forming", "Lagern": "Storage",
                # Mac-App 0.9.2: Kurzname des Geräts (dict_programme) und Platzhalter / device short name and placeholder
                "Entl./Laden": "Disch./Charge", "----": "----"}

# feste Texte / fixed texts
FEST = {
   "Anfrage zu groß": "Request too large",
   "Gerät unbekannt": "Unknown device",
   "Kanal ungültig": "Invalid channel",
   "Nur aus dem Heimnetz erreichbar": "Only reachable from the home network",
   "Recht „ansehen“ fehlt": "Right “view” missing",
   "Token fehlt oder falsch": "Token missing or wrong",
   "unbekannt": "unknown",
   "Webseite ausgeschaltet": "Web page switched off",
   "Abgemeldet": "Signed out",
   "Akku unbekannt": "Unknown battery",
   "Benutzer gelöscht": "User deleted",
   "Bitte anmelden": "Please sign in",
   "Bitte POST mit JSON": "Please use POST with JSON",
   "Bitte POST": "Please use POST",
   "Dem Akku ist kein Akkutyp zugeordnet": "No battery type is assigned to this battery",
   "Drucken über die Schnittstelle ist ausgeschaltet": "Printing via the interface is switched off",
   "entfernt": "removed",
   "geraet und kanal angeben": "give geraet and kanal",
   "Gerät abgemeldet": "Device signed out",
   "„Leg los“ muß ausdrücklich bestätigt werden (bestaetigt: true)": "“Go” must be confirmed explicitly "
                                                                       "(bestaetigt: true)",
   "Nur GET": "GET only",
   "Nur mit Benutzeranmeldung (nicht per Token)": "Only with user sign-in (not with the token)",
   "Paßwort geändert – alle Geräte bitte neu anmelden": "Password changed – please sign in again on all devices",
   "Recht „Akkus bearbeiten“ fehlt": "Right “edit batteries” missing",
   "Recht „Aktualisierung einspielen“ fehlt": "Right “install update” missing",
   "Recht „Benutzer verwalten“ fehlt": "Right “manage users” missing",
   "Recht „Einrichten“ fehlt": "Right “set up” missing",
   "Recht „Etiketten drucken“ fehlt": "Right “print labels” missing",
   "Recht „Kanäle steuern“ fehlt": "Right “control channels” missing",
   "Steuern über die Schnittstelle ist ausgeschaltet": "Control via the interface is switched off",
   "Steuern ist in den Schnittstellen-Einstellungen nicht erlaubt": "Control is not allowed in the interface settings",
   "Der Treiber dieses Geräts ist nicht freigegeben": "The driver of this device is not released",
   "vorgang fehlt": "vorgang missing",
   "Vorgang oder Meßdatei nicht gefunden": "Process or measurement file not found",
   "Warteschlange geleert": "Queue cleared",
   "Zuerst den ersten Benutzer anlegen": "Create the first user first",
   "Zweck unbekannt": "Unknown purpose",
   "Keine Akku-Kennung": "No battery identifier",
   "Ungültiges JSON": "Invalid JSON",
   "Zeitüberschreitung": "Timeout",
   "nicht begonnen": "not started",
   "Diesen Benutzer gibt es schon": "This user already exists",
   "Unbekannte Rolle": "Unknown role",
   "Der erste Benutzer muß Benutzer verwalten dürfen": "The first user must be allowed to manage users",
   "Geräte-ID und Anmeldung nötig": "Device ID and sign-in required",
   "Benutzer unbekannt": "Unknown user",
   "Höchstens 8 Handys je Benutzer": "At most 8 phones per user",
   "Mindestens ein aktiver Benutzer muß Benutzer verwalten dürfen": "At least one active user must be allowed to "
                                                                     "manage users",
   "Der letzte Verwalter kann nicht gelöscht werden": "The last administrator cannot be deleted",
   "Bisheriges Paßwort falsch": "Current password wrong",
   "Zu viele Fehlversuche – bitte eine Minute warten": "Too many failed attempts – please wait one minute",
   "Benutzername oder Paßwort falsch": "User name or password wrong",
   "Dieser Benutzer ist gesperrt": "This user is locked",
   "Sich selbst kann man nicht löschen": "You cannot delete yourself",
   "Ruhezeit bitte als „22:00-07:00“": "Quiet time please as “22:00-07:00”",
   "Bitte keine Leerzeichen am Anfang oder Ende": "Please no spaces at the beginning or end",
   "Eintrag nicht im Papierkorb": "Entry not in the trash",
   "Vorlage unbekannt": "Unknown template",
   "Akkutyp, Zellen und Kapazität oder eine Vorlage angeben": "Give battery type, cells and capacity or a template",
   "Filter: alle, eigene, ohne_gast oder gast": "Filter: alle, eigene, ohne_gast or gast",
   "Benutzername: 1–32 Zeichen, Buchstaben, Ziffern, Punkt, Strich, Leerzeichen":
      "User name: 1–32 characters, letters, digits, dot, dash, space",
   "Programm am Gerät für diesen Akkutyp nicht erlaubt": "Program not allowed on the device for this battery type",
   "Im Desktop-Programm nicht verfügbar (nur im Dienst)": "Not available in the desktop program (service only)",
   "Benutzer werden im Desktop-Programm angelegt": "Users are created in the desktop program",
   "Bitte am Gerät bzw. im Programm einstellen": "Please set on the device or in the program",
   "grenze/ab ungültig": "grenze/ab invalid",
}

# Texte mit Platzhaltern (Regex → Vorlage) / texts with placeholders (regex → template)
_MUSTER = [
   (r"API-Version (.+) gibt es nicht \(vorhanden: v1\)", r"API version \1 does not exist (available: v1)"),
   (r"(\d+) Sitzungen beendet", r"\1 sessions ended"),
   (r"Auf (\d+) Geräten abgemeldet", r"Signed out on \1 devices"),
   (r"Verwalter „(.*)“ angelegt", r"Administrator “\1” created"),
   (r"Ladelotse ist ausgeschaltet", r"Charging pilot is switched off"),
   (r"Ladelotse hier nicht verfügbar", r"Charging pilot not available here"),
   (r"Akku (.+) ist nicht erfaßt", r"Battery \1 is not registered"),
   (r"Dem Akku (.+) ist kein Akkutyp zugeordnet", r"No battery type is assigned to battery \1"),
   (r"(\d+) passende Vorlage\(n\)", r"\1 matching template(s)"),
   (r"Strichcode (.+) ist keiner Vorlage zugeordnet", r"Barcode \1 is not assigned to any template"),
   (r"Gastakku (.+)", r"Guest battery \1"),
   (r"Akku (\S+)", r"Battery \1"),
   (r"Kanal ungeeignet: (.*)", r"Channel unsuitable: \1"),
   # Mac-App 0.9.2: Begründungen und Hinweise des Ladelotsen (lotse.gruende, empfehlung.empfehlen, lotse.bewerten)
   # 0.9.2: reasons and hints of the charging pilot
   (r"dauert (?:etwa |ca\. |approx\. )?(.+) länger", r"takes about \1 longer"),
   (r"kleinerer Ladestrom \((.+) statt (.+) A\)", r"smaller charge current (\1 instead of \2 A)"),
   (r"mißt nicht je Zelle", r"does not measure per cell"),
   (r"ohne Temperaturfühler", r"without temperature sensor"),
   (r"gleichwertig, höhere Kanalnummer", r"equivalent, higher channel number"),
   (r"Strom für die Gerätegrenze gesenkt", r"current lowered for the device limit"),
   (r"(.+) läuft mit bis zu (.+) A", r"\1 is running with up to \2 A"),
   (r"an (.+) hängt ein Akku – Hälfte freigehalten", r"a battery is connected to \1 – half kept free"),
   (r"Akku geschwächt – „(.+)“ gesperrt, normal geladen", r"battery weakened – “\1” locked, charged normally"),
   (r"Akku geschwächt – Ladestrom auf 0,5 C begrenzt", r"battery weakened – charge current limited to 0.5 C"),
   (r"Entladen mit 1 C: gemessene Kapazität fällt etwas niedriger aus als bei 0,2 C",
    r"discharging at 1 C: the measured capacity comes out slightly lower than at 0.2 C"),
   (r"Ladestrom auf (.+) A begrenzt \((.+)\)", r"charge current limited to \1 A (\2)"),
   (r"Entladestrom auf (.+) A begrenzt", r"discharge current limited to \1 A"),
   (r"unter 0,3 C ist die Voll-Erkennung \(Delta-Peak\) unsicher",
    r"below 0.3 C the full detection (delta peak) is unreliable"),
   (r"Strom zu klein – Kanal reicht nicht", r"current too small – the channel is not sufficient"),
   (r"Gerät nicht verbunden", r"device not connected"),
   (r"Treiber nicht freigegeben", r"driver not unlocked"),
   (r"Gerät kann (.+) nicht", r"the device cannot handle \1"),
   (r"Programm am Gerät nicht vorhanden", r"program not available on the device"),
   (r"zu wenig Strom frei \((.*)\)", r"too little current available (\1)"),
   (r"Kein Akku zugeordnet – bitte zuerst über den Ladelotsen oder im Programm zuordnen",
    r"No battery assigned – please assign one first via the charging pilot or in the program"),
   (r"(.+) ist belegt \(frei in (.+)\)", r"\1 is busy (free in \2)"),
   (r"(.+) ist belegt", r"\1 is busy"),
   # Mac-App 0.9.3: „Startprüfung: …“ übernimmt der Katalog (übersetzt auch die Treiberzeilen dahinter)
   # 0.9.3: "Startprüfung: …" is handled by the catalogue (it also translates the driver lines behind it)
   (r"unbekannte Aktion „(.*)“", r"unknown action “\1”"),
   (r"Gerät „(.*)“ unbekannt", r"Device “\1” unknown"),
   (r"Kanal (\S+) unbekannt", r"Channel \1 unknown"),
   (r"(.+) ist kein Gastakku", r"\1 is not a guest battery"),
   (r"Nummer (.+) ist schon vergeben", r"Number \1 is already taken"),
   (r"Nummer (.+) ist inzwischen wieder vergeben", r"Number \1 has been taken again meanwhile"),
   (r"Das Paßwort braucht mindestens (\d+) Zeichen", r"The password needs at least \1 characters"),
   # Meldungen der Zustellung / delivered notifications
   # Mac-App 0.8.7: Kanal als „Gerätename · Kanal n“ (ältere Texte „… K1“ weiterhin); „ · Kanal “ wird am Ende von
   # en() zu „ · channel “. / 0.8.7: channel as "device name · Kanal n" (older "… K1" still); en() turns it into
   # " · channel " at the end.
   (r"(.+ (?:K\d+|· Kanal \d+)): fertig – Akku (\S+), (\d+) mAh", r"\1: finished – battery \2, \3 mAh"),
   (r"(.+ (?:K\d+|· Kanal \d+)): fertig – Akku (\S+)", r"\1: finished – battery \2"),
   (r"(.+ (?:K\d+|· Kanal \d+)): fertig, (\d+) mAh", r"\1: finished, \2 mAh"),
   (r"(.+ (?:K\d+|· Kanal \d+)): fertig", r"\1: finished"),
   (r"(.+ (?:K\d+|· Kanal \d+)): fehlgeschlagen – Akku (\S+)", r"\1: failed – battery \2"),
   (r"(.+ (?:K\d+|· Kanal \d+)): fehlgeschlagen", r"\1: failed"),
   (r"Ladelotse: Akku (\S+) wartet auf (\S+) K(\d+) \(Meldung, sobald frei\)",
    r"Charging pilot: battery \1 waits for \2 K\3 (notification when free)"),
   (r"Ladelotse: Akku (\S+) wartet, bis (.+) frei ist \(Meldung, sobald frei\)",
    r"Charging pilot: battery \1 waits until \2 is free (notification when free)"),
   (r"Ladelotse: (.+) ist frei – Akku (\S+) kann jetzt eingelegt werden\.",
    r"Charging pilot: \1 is free – battery \2 can be inserted now."),
   (r"Ladelotse: (.+) ist wieder belegt – Akku (\S+) wartet weiter\.",
    r"Charging pilot: \1 is busy again – battery \2 keeps waiting."),
   (r"Ladelotse: (.+) gestartet \((.+)\)( – abweichend vom Vorschlag: .*)?", None),   # Zweck, s. u. / see below
   (r"Für Akku (\S+) läuft gerade schon ein Start\.", r"A start for battery \1 is already in progress."),
   # Mac-App 0.8.6: Geräte merken / remember devices
   (r"Kein Plan für Akku (.+)", r"No plan for battery \1"),
   (r"Steuern über die Schnittstelle ist ausgeschaltet – Kanal bitte am Gerät oder im Programm stoppen \(der Plan "
    r"bleibt bestehen\)", r"Control via the interface is switched off – please stop the channel on the device or in "
                          r"the program (the plan stays)"),
   (r"Vorgang abgebrochen – Kanal gestoppt", r"Process cancelled – channel stopped"),
   (r"Vorgang abgebrochen", r"Process cancelled"),
   (r"Ladelotse: Akku (\S+) – Vorgang abgebrochen \(Kanal gestoppt\)", r"Charging pilot: battery \1 – process "
                                                                          r"cancelled (channel stopped)"),
   (r"Ladelotse: Akku (\S+) – Vorgang abgebrochen \(Kanal läuft weiter\)", r"Charging pilot: battery \1 – process "
                                                                             r"cancelled (channel keeps running)"),
   (r"Ladelotse: Akku (\S+) – Vorgang abgebrochen", r"Charging pilot: battery \1 – process cancelled"),
   (r"Bitte (.+) einschalten und verbinden\.", r"Please switch on and connect \1."),
   (r"Ladelotse: Akku (\S+) wartet, bis (.+) verbunden ist – Bitte (.+) einschalten und verbinden\.",
    r"Charging pilot: battery \1 waits until \2 is connected – please switch on and connect \3."),
   (r"Ladelotse: (.+) ist jetzt verbunden – Akku (\S+): Plan geht weiter, bitte im Ladelotse den Vorschlag holen "
    r"und „Leg los“\.", r"Charging pilot: \1 is connected now – battery \2: the plan continues, please fetch the "
                       r"suggestion in the charging pilot and “go”."),
   (r"Leih- oder Testgerät \(bietet der Ladelotse nicht an\)", r"Loan or test device (not offered by the charging "
                                                                  r"pilot)"),
   (r"Gerät nicht verbunden", r"Device not connected"),
   (r"Gerät unbekannt", r"Device unknown"),
   (r"Recht „Geräte einrichten“ fehlt", r"Right “set up devices” missing"),
   (r"merken muß „eigen“ oder „leih“ sein", r"merken must be “eigen” (own) or “leih” (loan/test)"),
   (r"(.+): neues Gerät – als eigenes Gerät merken oder Leih-/Testgerät\? .*",
    r"\1: new device – remember as own device or loan/test device?"),
   (r"(.+): Leih-/Testgerät vergessen", r"\1: loan/test device forgotten"),
   (r"Ladelotse: Akku (\S+) – Schritt mit Fehler beendet, keine Folgeschritte\.",
    r"Charging pilot: battery \1 – step ended with an error, no further steps."),
   (r"Ladelotse: Akku (\S+) – Erstaufnahme AUFFÄLLIG: (.*)\.", r"Charging pilot: battery \1 – first check-in "
                                                                r"NEEDS ATTENTION: \2."),
   (r"Ladelotse: Akku (\S+) – Erstaufnahme gespeichert: (.*)\.", r"Charging pilot: battery \1 – first check-in "
                                                                 r"saved: \2."),
   (r"Ladelotse: Akku (\S+) – (.+) fertig\.(.*)", None),            # Zweck übersetzen, s. u. / purpose, see below
   (r"Ladelotse: (.*)", None),
]
_MUSTER = [(re.compile("^" + m + "$", re.S), v) for m, v in _MUSTER]


# Mac-App 0.9.3: Texte der Spannungsprüfung vor dem Start (lotse.spannung_pruefen) – bisher nur deutsch; die Rolle
# „Einfach“ zeigt sie jetzt als Sperrgrund, daher englisch (Dezimalpunkt).
# 0.9.3: texts of the voltage check before the start – previously German only; the role "Simple" now shows them as
# the blocking reason, hence English (decimal point).
_SPANNUNG = [(re.compile("^" + m + "$", re.S), v) for m, v in [
   (r"Der Kanal zeigte schon vor dem Einlegen (\S+) V – liegt dort noch ein anderer Akku\?",
    r"The channel already showed \1 V before inserting – is another battery still in there?"),
   (r"Keine Spannung gemessen – Akku nicht eingelegt, Kontakt schlecht oder falscher Kanal\.",
    r"No voltage measured – battery not inserted, poor contact or wrong channel."),
   (r"Spannung (\S+) V ist für (\d+) Zelle\(n\) (.*) zu hoch \(höchstens (\S+) V\)\. Paßt eher zu (\d+) Zellen – "
    r"Zellenzahl prüfen\.",
    r"Voltage \1 V is too high for \2 cell(s) \3 (at most \4 V). More likely \5 cells – check the cell count."),
   (r"Spannung (\S+) V ist für (\d+) Zelle\(n\) (.*) zu hoch \(höchstens (\S+) V\)\.",
    r"Voltage \1 V is too high for \2 cell(s) \3 (at most \4 V)."),
   (r"Lithium-Akku tiefentladen \((\S+) V je Zelle\) – nicht laden, Brandgefahr\. Akku aussortieren\.",
    r"Lithium battery deeply discharged (\1 V per cell) – do not charge, fire hazard. Discard the battery."),
   (r"Bleiakku tiefentladen \((\S+) V je Zelle\) – nur mit kleinem Strom laden, Kapazität danach prüfen\.",
    r"Lead battery deeply discharged (\1 V per cell) – charge only with a small current, check the capacity "
    r"afterwards."),
   (r"Sehr niedrige Spannung \((\S+) V je Zelle\): tiefentladen oder eine Zelle defekt – oder es sind weniger "
    r"Zellen\.",
    r"Very low voltage (\1 V per cell): deeply discharged or a cell defective – or there are fewer cells."),
   (r"Sehr niedrige Spannung \((\S+) V je Zelle\): tiefentladen oder eine Zelle defekt\.",
    r"Very low voltage (\1 V per cell): deeply discharged or a cell defective."),
   (r"Akku ist ziemlich leer \((\S+) V je Zelle\)\.", r"Battery is fairly empty (\1 V per cell)."),
   (r"Spannung (\S+) V paßt zu (\d+) Zelle\(n\) (.*)\.", r"Voltage \1 V fits \2 cell(s) \3."),
]]


def spannung_en(text):
   """Mac-App 0.9.3: Text der Spannungsprüfung → englisch (Dezimalpunkt); None, wenn kein solcher Text.
   0.9.3: voltage check text → English (decimal point); None if it is not such a text."""
   for rx, vorlage in _SPANNUNG:
      m = rx.match(text)
      if m:
         return re.sub(r"(\d),(\d)", r"\1.\2", m.expand(vorlage))
   return None


def zweck_en(name_de):
   """Zweckname (deutsch) → englisch über lotse.ZWECKE; unbekannt bleibt er deutsch.
   purpose name German → English via lotse.ZWECKE; an unknown name stays German."""
   try:
      from . import lotse as L
      for de, en in L.ZWECKE.values():
         if de == name_de:
            return en
   except Exception:
      pass
   return name_de


def einstellen_en(text):
   """„Bitte am Gerät bzw. im Programm einstellen: Akkutyp NiMH, Zellen 4.“ → englisch; None, wenn kein solcher Hinweis.
   settings hint → English; None if the text is not such a hint."""
   kopf = "Bitte am Gerät bzw. im Programm einstellen: "
   if not text.startswith(kopf):
      return None
   teile = []
   for t in text[len(kopf):].rstrip(".").split(", "):
      for de in sorted(FELDER_EN, key=len, reverse=True):
         if t.startswith(de + " "):
            wert = re.sub(r"(\d),(\d)", r"\1.\2", t[len(de) + 1:])     # 1,000 A → 1.000 A
            teile.append("%s %s" % (FELDER_EN[de], PROGRAMME_EN.get(wert, wert)))
            break
      else:
         teile.append(t)
   return "Please set on the device or in the program: " + ", ".join(teile) + "."


def en(text):
   """Deutschen API-Text ins Englische, sonst unverändert. / German API text to English, otherwise unchanged."""
   if not isinstance(text, str) or not text:
      return text
   if text in FEST:
      return FEST[text]
   e = einstellen_en(text) or spannung_en(text)          # Mac-App 0.9.3: auch Spannungsprüfung / voltage check too
   if e:
      return e
   for rx, vorlage in _MUSTER:
      m = rx.match(text)
      if not m:
         continue
      if vorlage is not None:
         return _kanal_en(m.expand(vorlage))
      if rx.pattern.startswith("^Ladelotse: Akku (\\S+) – (.+) fertig"):
         return _kanal_en("Charging pilot: battery %s – %s finished.%s" % (m.group(1), zweck_en(m.group(2)),
                                                                          m.group(3)))
      if rx.pattern.startswith("^Ladelotse: (.+) gestartet"):
         return _kanal_en("Charging pilot: %s started (%s)%s" % (zweck_en(m.group(1)), m.group(2), (
            " – differs from the suggestion: " + m.group(3)[len(" – abweichend vom Vorschlag: "):]) if m.group(3)
            else ""))
      rest = en(m.group(1))                     # „Ladelotse: <Text>“ / "Charging pilot: <text>"
      return "Charging pilot: " + rest
   # DE: Mac-App 0.9.3 (elfter Windows-Test): sonst der gemeinsame Textkatalog (Treiber-Fehlertexte, Antworten des
   #     Dienstes, Einrichtung …) – dieselbe Übersetzung wie im Programmfenster.
   # EN: 0.9.3 (eleventh Windows test): otherwise the shared text catalogue (driver error texts, service answers,
   #     setup …) – the same translation as in the program window.
   try:
      from . import texte as T
      w = T.ueber(text, "en")
   except Exception:
      w = None
   return w if w is not None else text


def lotse_en(erg):
   """Mac-App 0.9.2: Ergebnis von lotse.bewerten() für englische Antworten übersetzen (an Ort und Stelle): Kanaltitel,
   Programmname, Begründungen, Hinweise, Gründe „ungeeignet“. Vorher kamen „Laden“, „Kanal 3 läuft …“ und „dauert
   etwa … länger“ deutsch bei Webseite und App an.
   0.9.2: translate the result of lotse.bewerten() for English answers (in place): channel title, program name,
   reasons, hints, "unsuitable" reasons. Before, "Laden", "Kanal 3 läuft …" etc. reached web page and app in German."""
   def t(x):
      # DE: einen Text übersetzen, Dezimalkomma → Punkt, „Kanal n“ → „channel n“.
      # EN: translate one text, decimal comma → point, "Kanal n" → "channel n".
      if not isinstance(x, str):
         return x
      x = en(x)
      x = re.sub(r"(\d),(\d)", r"\1.\2", x)                    # 0,95 → 0.95
      return re.sub(r"\bKanal (\d+)", r"channel \1", x)
   def kanal(x):
      # DE: einen Kanal-Eintrag an Ort und Stelle übersetzen (Titel, Programmname, Gründe, Hinweise).
      # EN: translate one channel entry in place (title, program name, reasons, hints).
      if not isinstance(x, dict):
         return
      if x.get("titel_en"):
         x["titel"] = x["titel_en"]
      if x.get("programm_name"):
         x["programm_name"] = PROGRAMME_EN.get(x["programm_name"], x["programm_name"])
      for f in ("gruende_schlechter", "hinweise"):
         if isinstance(x.get(f), list):
            x[f] = [t(y) for y in x[f]]
      if isinstance(x.get("grund"), str):
         x["grund"] = t(x["grund"])
   for f in ("vorschlag", "belegt_besser", "nicht_verbunden_besser"):
      kanal(erg.get(f))
   for f in ("alternativen", "ungeeignet", "alle", "nicht_verbunden"):
      for x in erg.get(f) or []:
         kanal(x)
   return erg


def _kanal_en(t):
   """„ · Kanal 1“ → „ · channel 1“. / channel word in English."""
   return re.sub(r" · Kanal (\d+)", r" · channel \1", t) if isinstance(t, str) else t


def sprache(accept_language="", parameter="", vorgabe="de"):
   """Sprachcode aus ?lang=/?sprache= oder Accept-Language (erste vorhandene Sprache nach q-Wert); seit 0.9.1 jede
   Sprache mit Ordner texte/<code>/, sonst „de“.
   language code from ?lang=/?sprache= or Accept-Language (first available language by q value); since 0.9.1 any
   language with a folder texte/<code>/, otherwise "de"."""
   from . import texte as T
   vorhanden = T.sprachen()

   def code(tag):
      """Sprachkennung → vorhandener Sprachcode oder None. / language tag → available code or None."""
      tag = str(tag or "").strip().lower()
      if tag.startswith("en"):
         return "en"
      if tag.startswith("de") or tag == "*":
         return "de"
      kurz = re.split(r"[-_]", tag)[0]
      return kurz if kurz in vorhanden else None

   p = str(parameter or "").strip().lower()[:8]
   if p and code(p):
      return code(p)
   beste = []
   for i, teil in enumerate(str(accept_language or "")[:200].split(",")):
      stuecke = teil.strip().split(";")
      tag = stuecke[0].strip().lower()
      q = 1.0
      for s in stuecke[1:]:
         s = s.strip()
         if s.startswith("q="):
            try:
               q = float(s[2:])
            except ValueError:
               q = 0.0
      if tag:
         beste.append((-q, i, tag))
   for _, _, tag in sorted(beste):
      c = code(tag)
      if c:
         return c
   # DE: Mac-App 0.9.3 (zwölfter Windows-Test): ohne Sprachangabe die Programmsprache (vorgabe) statt immer Deutsch.
   # EN: 0.9.3 (twelfth Windows test): without a language the program language (vorgabe) instead of always German.
   return code(vorgabe) or "de"


def antwort_en(d, felder=("meldung", "fehler", "spannung_text", "hinweis")):
   """Text-Felder einer JSON-Antwort (flach) übersetzen. / translate text fields of a (flat) JSON answer."""
   if not isinstance(d, dict):
      return d
   d = dict(d)
   for f in felder:
      if isinstance(d.get(f), str):
         d[f] = en(d[f])
   if isinstance(d.get("einstellen_hinweis"), str):
      d["einstellen_hinweis"] = en(d["einstellen_hinweis"])
   # Mac-App 0.8.6: Aufforderung „einschalten und verbinden“ / request "switch on and connect"
   if isinstance(d.get("aufforderung"), str) and d.get("aufforderung"):
      d["aufforderung"] = d.get("aufforderung_en") or en(d["aufforderung"])
   return d
