# Mathias Akku-Werkzeug

[English](README.md) | **Deutsch**

Stand: 31.12.2026

**Herunterladen:** [github.com/8818freak/Akku-Werkzeug/releases](https://github.com/8818freak/Akku-Werkzeug/releases)

Steuerung, Datenlogger und Akkuverwaltung für Ladegeräte – Programm für macOS, Windows und Linux, eine Webseite,
die das Programm selbst bereitstellt, eine Android-App und ein Dienst ohne Bildschirm für den Raspberry Pi.

Für Telefonsammler besonders nützlich: Pufferakkus aus Telefonanlagen und alten Telefonen, DECT-Akkupacks und Notstromakkus lassen sich mit fertigen Vorlagen anlegen, schonend prüfen, auffrischen und beschriften – damit Speicher- und Notstromversorgung nicht unbemerkt ausfallen und kein auslaufender Akku eine Platine zerfrißt.

Fassung **0.9.4 ist eine Beta** (Vorabversion). Bitte vor dem Anschließen eines Ladegeräts den
[Prüfstand](#prüfstand-was-wie-weit-geprüft-ist) lesen.

## Dank und Ursprung

Dieses Programm ist aus **pyALC7T** von **Joachim Siebold** (2017) hervorgegangen, das auf **ALC7t** von
**Frank Steinberg** (2006, Datenlogger für das ELV ALC 7000 unter DOS) beruht. **Die beiden waren der Grund für
alles Weitere – herzlichen Dank!**

- Frank Steinberg – ALC7t: <https://www.franksteinberg.de/fstAlt/alc7t.html> ([Archivkopie](https://web.archive.org/web/20250328031852/https://www.franksteinberg.de/fstAlt/alc7t.html))
- Joachim Siebold – pyALC7T: <https://github.com/bug400/pyalc7t> ([Archivkopie](https://web.archive.org/web/20250419223915/https://github.com/bug400/pyalc7t))

Die Urhebervermerke des Originals bleiben in den Quelldateien erhalten. Wie das Original ist dieses Programm freie
Software unter der GNU General Public License, Version 2 oder später.

## Beta – und eine Bitte

Fassung 0.9 ist eine Beta. Am echten Gerät geprüft sind bisher nur das **ELV ALC 7000 Expert** (Firmware 1.6,
mit NiMH- und NiCd-Akkus: Lesen; Laden, Entladen, Entladen/Laden, Test und Auffrischen vom Programm gestartet;
Abbruch am Gerät wird erkannt) und der **Dymo LabelWriter 320** mit Etikett 11353. Alle anderen Ladegeräte sind mit dem eingebauten
Emulator und vielen Unterlagen geprüft – **ihr Schreiben bleibt bis zum Gerätetest gesperrt, Lesen geht.**

Wer eines der unterstützten Ladegeräte besitzt, hilft sehr mit einer Rückmeldung: den Treibertest laufen lassen
(Menü **Gerät → Treibertest …**) und mit dem erzeugten Bericht ein
[Issue auf GitHub](https://github.com/8818freak/Akku-Werkzeug/issues) anlegen. Der Bericht enthält Gerät,
Firmware, Programmfassung und einen Ausschnitt der Rohdaten – **keine persönlichen Daten**. Bitte keine
Mailadressen in Issues oder Dateien schreiben.

## Unterlagen und Dateien gesucht

Zu einigen Geräten fehlen uns noch Unterlagen. Wer Bedienungsanleitungen, Software, Firmware-Dateien,
Meßmitschnitte oder Erfahrungen hat, hilft sehr – besonders zu:

- **ELV ALC 9000** (auch die Datenlogger-Software),
- **ELV ALC 5000** mit Firmware 1.x,
- **ELV ALC 8000 / 8500** mit Firmware 1.2 bis 1.4,
- **ELV ALC 8000-2 / 8500-2** mit Firmware 1.00 bis 1.03.

Bitte per **E-Mail** an telefonmann (at) telefonanleitungen (Punkt) de. Alles wird ausschließlich zur Auswertung
genutzt, um die Treiber sicherer zu machen, und **nicht weitergegeben oder veröffentlicht**. Bitte nur schicken,
was man rechtmäßig besitzt. **Dateien bitte nicht als GitHub-Issue** anhängen (Issues sind öffentlich) – dort nur
Hinweise und Treibertest-Ergebnisse.

## Was es kann

- **Ladegeräte:** liest Werte und Kurven live, mehrere Ladegeräte gleichzeitig, programmiert und startet sie (wo
  freigegeben), Schnellstart je Kanal, Restzeit, Sicherheitsprüfung vor jedem Start (z. B. höchstens 1 C).
- **Akkuverwaltung:** jeder Akku mit Nummer und Etikett (DataMatrix/QR, Etikettendruck), Lebenslauf, Kapazität und
  Innenwiderstand über alle Vorgänge, Zustandsbewertung mit Befunden und Empfehlungen, Erinnerungen (Lagerladung,
  Pflege, Kapazitätstest), Einsatzort, Gastakkus, Akkutyp-Suche nach Eigenschaften mit Rangfolge, Merkmal
  „Flachkopf“ (ohne Pluspol-Nippel) mit Kontakt-Hinweis bei „kein Akku“ und „FT“ auf dem Etikett.
- **Ladelotse:** Akkunummer scannen oder eingeben, Zweck wählen („Voll machen“, „Leer und voll“ …) – das Programm
  schlägt Programm und Ströme vor und wartet auf einen freien Kanal.
- **Auswertung:** Läufe übereinander, Statistik, Kapazitätstrend mit Prognose, Ausgabe als CSV/PNG/PDF,
  Prüfprotokoll als PDF.
- **Webseite und Dienst:** dieselben Ansichten im Browser (Übersicht, Ladelotse, Akkus, Auswertung, Meldungen,
  Einstellungen/Konto) mit Benutzerkonten und Rechten (Rollen Betrachter, Einfach, Bediener, Verwalter; einstellbare
  Paßwortregeln, ab Werk nur als Empfehlung; „Zugänge und Handys“ zeigt und entzieht jeden Zugang); läuft auch ohne
  Bildschirm als Dienst.
- **Rolle „Einfach“:** stark vereinfachte Oberfläche auf Webseite und App für Gelegenheitsnutzer – Akku scannen,
  einlegen, Start mit dem Vorschlag des Ladelotsen, Ampelkacheln, „Akku herausgenommen“, Etikett.
- **Android-App:** Übersicht, Ladelotse, Akkuliste und -Detail, Meldungen – spricht nur mit dem eigenen Rechner im
  Heimnetz (keine Google-Dienste, kein Internet).
- **Ladegeräte ohne Schnittstelle (Handeingabe):** Vorgänge von Hand eintragen – Gerät, Schacht, Programm mit dem
  Namen am Gerät, Menge und was der angezeigte Endwert laut Anleitung bedeutet; der Ladelotse sagt, was am Gerät
  einzustellen ist. Zwanzig solche Geräte sind beschrieben (u. a. ELV ALC 9000, ALC 1000/1010/2000 Expert,
  ALM 7000/7002/7003, RIM 1000, Powerex MH-C9000, XTAR VC8, Opus BT-C3100); an sie wird nie etwas gesendet.
- **Innenwiderstand von Hand (Vierleiter):** mit Impulsstrom, Ladezustand und Temperatur, getrennt von den
  Schätzwerten; deutliche Warnung, solange kein Verpolschutz der Ri-Meßbuchsen belegt ist.
- **Gerätebeschreibungen:** Frontplatte und Anzeige fast aller Geräte, Vertriebsnamen mit Bestellnummer, geprüfte
  Bezugsquellen, Verpolschutz je Gerät belegt; Programme einheitlich benannt mit der Bezeichnung am Gerät
  („Kapazität messen (am Gerät: Refresh)“).
- **Etiketten:** Drucker je Etikettenart, Rückfrage „Bitte Rolle X einlegen“, Tabelle je Bauform mit Vorschau,
  Akkunummer immer in Klarschrift; alle Etiketten-Hinweise in einer Liste, beantwortbar von jeder Oberfläche.
- **Eigene Namen und Aufstellort** je Ladegerät und Kanal; angezeigt mit Hersteller · Typ · Firmware darunter.
- **Firmware-Hinweis:** Ist die Geräte-Firmware älter als die neueste bekannte, nennt das Programm Bezugsquelle
  (Archivkopie und Herstelleradresse), Update-Werkzeug und Warnhinweise; deckt der Treiber die gemeldete Firmware
  nicht ab, warnt es – eingespielt oder gesperrt wird nie etwas.
- **Vorsicht eingebaut:** Schreiben bei nicht am Gerät geprüften Treibern gesperrt, bis man es je Gerät freigibt; vor
  dem ersten Start mit einem solchen Treiber zeigt das Programm die Werte und fragt einmal nach.
- **Raspberry Pi:** Debian-Paket und Testabbild für den Dienst ohne Bildschirm; ab Paket 0.9.3 Aktualisierung über die
  Einrichtungsseite ohne neue SD-Karte, mit Sicherung vorher und selbsttätigem Rückweg (Updatesuche ab Werk aus);
  Anzeige der Stromversorgung (Unterspannung, Drosselung) und USB-Laufwerke sicher auswerfen.
- **Anbindungen (ab Werk aus):** MQTT, Home Assistant, IP-Symcon, AGFEO, Webhook; Temperaturfühler.
- Deutsch und Englisch (Zahlen mit dem Dezimalzeichen der Sprache); weitere Sprachen lassen sich als einfache
  Textdateien ergänzen.

### Programm (macOS)

![Hauptfenster mit vier Kanälen eines ALC 7000 Expert](bilder/desktop_hauptfenster_de.png)

### Webseite

![Akkuliste in der Webseite, sortier- und filterbar](bilder/web_akkus_de.png)

![Akku-Detail in der Webseite mit Zustand, Befunden, Kurve und Erinnerungen](bilder/web_akku_detail_de.png)

### Android-App

<img src="bilder/app_uebersicht_de.png" alt="App: Übersicht mit Live-Kanälen" width="240"> <img src="bilder/app_akkus_de.png" alt="App: Akkuliste" width="240"> <img src="bilder/app_akku_detail_de.png" alt="App: Akku-Detail mit Befunden" width="240">

## Prüfstand: was wie weit geprüft ist

Drei Stufen:

- **Am echten Gerät geprüft.**
- **Nur im Emulator bzw. mit Testdaten geprüft** – mit dem eingebauten Emulator, automatischen Tests oder
  Testdaten (und den Unterlagen, siehe nächster Abschnitt), nie am echten Gerät.
- **Gar nicht geprüft.**

**Gesperrt** heißt: Das Programm sendet diese Befehle nicht (oder erst nach ausdrücklicher Freigabe je Gerät).

### Ladegeräte

| Gerät | Lesen | Schreiben / Starten | Gesperrt |
|---|---|---|---|
| ELV ALC 7000 Expert | **am echten Gerät** (Firmware 1.6, 43 Prüfungen bestanden, 26.12.2026) | am echten Gerät (FW 1.6) mit NiMH und NiCd: Laden, Entladen, Entladen/Laden, Test und Auffrischen vom Programm gestartet, Abbruch am Gerät wird erkannt; Blei nicht geprüft. Noch offen: förmlicher Schreibtest im Treibertest, Zyklen/Formieren, Hochstrom an Kanal 1/2, Akku abziehen (Fehlerfall), Stromausfall/Wiederanlauf | nicht gesperrt |
| ELV ALC 8500-2 Expert, Voltcraft ALC 8500 Expert, robbe ALC 8500-2 Expert | Emulator / Testdaten | Emulator / Testdaten | Schreiben gesperrt bis Gerätetest; Lagerspannung zusätzlich gesperrt |
| ELV ALC 8500 Expert (1. Generation) | Emulator / Testdaten | Emulator / Testdaten | Schreiben gesperrt bis Gerätetest |
| ELV ALC 8000 / 8000 Plus | Emulator / Testdaten | Emulator / Testdaten | Schreiben gesperrt bis Gerätetest (Kanalzählung in den Quellen unklar) |
| ELV ALC 5000 Mobile | Emulator / Testdaten | Emulator / Testdaten | Schreiben gesperrt bis Gerätetest; Uhr stellen zusätzlich gesperrt |
| ELV ALC 3000 PC | Emulator / Testdaten | Emulator / Testdaten | Schreiben gesperrt bis Gerätetest; Transponder-Befehle zusätzlich gesperrt |
| ELV ALM 7004 / 7006 / 7010 / 9010 M | Emulator / Testdaten | Emulator / Testdaten | Schreiben gesperrt bis Gerätetest; ALM 7010 Li-Ion schreiben dauerhaft gesperrt |
| SkyRC MC3000 (USB und Bluetooth LE) | Emulator / Testdaten | Emulator / Testdaten | Schreiben gesperrt bis Gerätetest; Befehle für Firmware-Update und Kalibrierung löschen werden nie gesendet; Werksreset nur nach Rückfrage |

Datenlogger, Gerätespeicher, Temperatur und Einstellungssicherung der ALC 8500-2/8500/8000/5000/3000 stehen ebenfalls
auf der Stufe „Emulator / Testdaten“.

### Weitere Teile

| Teil | Stufe | Bemerkung |
|---|---|---|
| Programm unter macOS | **am echten Gerät** | mit dem ALC 7000 Expert |
| Dymo LabelWriter 320 mit Etikett 11353 | **am echten Gerät** | gedruckte DataMatrix mit einer Scanner-App zurückgelesen |
| Android-App | **am echten Gerät** (Pixel 9 Pro) | auf einem echten Handy (Pixel 9 Pro, GrapheneOS) mit echten Daten vom Mac: alle Reiter, Akku-Detail, Typsuche, Sprache, Akkus anlegen, Start vom Handy; Scannen echter Etiketten mit der Kamera ungeprüft |
| Webseite und Dienst | Emulator / Testdaten | auf dem Mac |
| Windows | Emulator / Testdaten | in einer virtuellen Maschine mit nachgebildetem Ladegerät; noch kein echtes Ladegerät |
| Linux | Emulator / Testdaten | nur auf dem Mac nachgestellt |
| Raspberry Pi (Paket, Abbild) | Emulator / Testdaten | auf dem Mac gebaut und geprüft; echte Pi-Hardware ungeprüft |
| Handeingabe, Ri von Hand, Geräte ohne Schnittstelle (0.9.4) | Emulator / Testdaten | Bedientest am Mac; Gerätebeschreibungen nur aus Anleitungen und Belegen |
| MQTT, Home Assistant, IP-Symcon, AGFEO, Webhook | Emulator / Testdaten | mit eigenem Testbroker; an echten Anlagen ungeprüft |
| andere Etikettendrucker und -formate (Dymo 400/450/550, Brother, Zebra, A4-Bögen) | **gar nicht geprüft** | nur Vorschau und PDF |
| Drucken unter Windows | **gar nicht geprüft** | nur Druckdialog und PDF |
| Temperaturfühler (TEMPer-USB, DS18B20) | **gar nicht geprüft** | kein Gerät vorhanden |

## Wie wir sichergestellt haben, daß die Treiber stimmen

Von den unterstützten Ladegeräten stand uns nur eines zur Verfügung. Für alle anderen haben wir alles
zusammengetragen, was wir finden konnten, und es je Gerät miteinander verglichen:

- **Andere Programme:** Wir haben mindestens 30 andere Programme ausgewertet – die Software der Gerätehersteller in
  mehreren Fassungen und mindestens 25 freie Programme und Projekte von mindestens zwanzig verschiedenen Autoren.
  Ausgeführt wurde keines davon; übernommen wurden nur Schnittstellenfakten, kein fremder Code.
- **Foren:** Dazu kommen mindestens fünfzehn Forenthemen aus mehreren Fachforen – darunter Mitschnitte der Schnittstelle
  an echten Geräten – sowie die FAQ-Sammlungen des Herstellers.
- **Anleitungen, Artikel, Datenblätter:** Ausgewertet wurden außerdem mindestens 40 Bedienungs-, Bau- und
  Softwareanleitungen – oft in mehreren Ausgaben, die wir miteinander verglichen haben –, mindestens 35
  Fachzeitschriftenartikel samt einem unabhängigen Testbericht sowie mindestens zehn Datenblätter und technische
  Datenseiten in verschiedenen Ständen.
- **Firmware-Analyse:** Wo die Firmware unverschlüsselt vorliegt, haben wir sie statisch analysiert (ein Gerät,
  zwei Firmwarestände). Wo sie verschlüsselt ist, haben wir nur Aufbau und Verhalten ausgewertet (ein Gerät in fünf
  Ständen, ein weiteres mit denselben Dateien). Geflasht oder verändert wurde keine Firmware.
- **Abgleich:** Alle Ergebnisse haben wir je Gerät gegeneinander abgeglichen – insgesamt 161 Einzelbefunde (Stand der Erstveröffentlichung 0.9.2). 121
  davon stimmen mit dem Treiber überein oder sind bewußt mit dem vorsichtigeren Wert berücksichtigt; 40 waren
  abweichend oder offen und wurden nachgearbeitet, nachrecherchiert oder als Prüfpunkt in den Treibertest
  übernommen. Bei Widersprüchen gilt immer der vorsichtigere Wert, bis ein Gerätetest ihn bestätigt. Daraus folgen
  eine Schreibsperre für alle nicht am echten Gerät geprüften Treiber (12 von 13 Modellen mit Schnittstelle), mindestens zwölf
  gesonderte Sperren oder Rückfragen für heikle Befehle und 44 Prüfpunkte im Treibertest.

<details>
<summary>Je Gerät</summary>

- **ALC 7000 Expert:** Hersteller-Programm, zwei freie Programme, Anleitung in mindestens acht Ausgaben, vier
  Zeitschriftenartikel (einer davon ein unabhängiger Testbericht); acht Befunde, davon sieben übereinstimmend bzw.
  vorsichtiger umgesetzt. Lesen am echten Gerät bestätigt.
- **ALC 8500-2 Expert (mit Voltcraft und robbe):** Hersteller-Programm in drei Fassungen, mehrere freie Programme
  (zwei davon mit Mitschnitten an echten Geräten), Anleitung in vier Hersteller-Ausgaben plus Fassungen der
  Vertriebspartner in mehreren Sprachen, drei Protokoll-Artikel, Datenblätter, mindestens neun Forenthemen;
  Firmware verschlüsselt (nur Aufbau ausgewertet). 42 gerätebezogene Befunde, davon 34 übereinstimmend bzw.
  vorsichtiger umgesetzt, der Rest als Prüfpunkt offen. Schreiben bis zum Gerätetest gesperrt.
- **ALC 8500 Expert, 1. Generation:** Anleitung in zwei Ausgaben, achtteilige Artikelserie mit
  Protokollbeschreibung, ein Forenmitschnitt am echten Gerät; drei gerätebezogene Befunde, offene Satzlängen werden
  beim Verbinden geprüft. Schreiben gesperrt.
- **ALC 8000 / 8000 Plus:** Anleitung in drei Ausgaben samt Schaltbild, Artikel, Datenblatt; der Kanalindex war
  widersprüchlich belegt und wird erst am Gerät lesend geprüft. Schreiben gesperrt.
- **ALC 5000 Mobile:** Anleitung in drei Ausgaben, mindestens fünf Artikel, zwei Forenthemen; Protokoll nur aus
  einer Quellenlinie, deshalb sieben Prüfpunkte im Treibertest und der vorsichtigere Spannungswert für Kanal 2.
  Schreiben gesperrt.
- **ALC 3000 PC:** Ein freies Programm, Anleitung, mindestens fünf Artikel mit Protokollbeschreibung; fünf
  Prüfpunkte, Sonderbefehle gesondert gesperrt. Schreiben gesperrt.
- **ALM 7004 / 7006 / 7010 / 9010 M:** Drei voneinander unabhängige Programme (zwei vom Hersteller, eins frei),
  Anleitungen in mehreren Ausgaben, mindestens elf Zeitschriftenartikel, Forenberichte von Besitzern; 32 Befunde,
  davon 24 übereinstimmend bzw. vorsichtiger umgesetzt; zehn Prüfpunkte. Schreiben gesperrt, ein unklarer Akkutyp
  sogar dauerhaft.
- **SkyRC MC3000:** Hersteller-Software in drei Teilen, mindestens siebzehn freie Programme (mindestens fünf mit Tests an
  echten Geräten in vier Firmwareständen), Handbuch in vier Ausgaben, statische Analyse der Firmware in zwei
  Ständen; 33 Befunde, davon 25 übereinstimmend bzw. vorsichtiger umgesetzt, alle übrigen nachgezogen oder als
  Prüfpunkt offen. Gefährliche Befehle sind dauerhaft gesperrt, Schreiben bis zum Gerätetest.

</details>

**Ehrlich gesagt:** Die Quellenlage ersetzt keinen Test am echten Gerät. Deshalb kann das Programm bei allen
Geräten, die wir noch nicht selbst angeschlossen hatten, nur lesen – Schreiben und Starten bleiben gesperrt, bis ein
Treibertest am Gerät bestanden ist. Ladende Akkus nie unbeaufsichtigt lassen.

## Herunterladen

Bei den [GitHub-Releases](https://github.com/8818freak/Akku-Werkzeug/releases) (Fassung 0.9.4, Vorabversion):

| Datei | Inhalt |
|---|---|
| `Mathias Akku-Werkzeug Ver. 0.9.4 Mac.dmg` | Programm für macOS 11 oder neuer |
| `Mathias Akku-Werkzeug Ver. 0.9.4 Win.zip` | Programm für Windows 10/11 (64 Bit) |
| `Akku-Werkzeug-0.9.4.apk` | Android-App |
| `…Bedienungsanleitung-DE/EN.pdf` | Bedienungsanleitung (Programm, Webseite, App), deutsch / englisch |
| `…Einrichtung-und-Verwaltung-DE/EN.pdf` | Einrichtung und Verwaltung, deutsch / englisch |
| `…Schnittstellen-und-Treiber-DE/EN.pdf` | Schnittstellen und Treiber, mit Prüfstand je Gerät, deutsch / englisch |
| `…Kurzbeschreibung-DE/EN.pdf` | Kurzbeschreibung, deutsch / englisch |
| `…Ladelexikon-DE/EN.pdf` | Ladelexikon (Begriffe rund ums Laden), deutsch / englisch |
| `Mathias Akku-Werkzeug Ver. 0.9.4 Pi.akkuupdate` | Aktualisierung für den Dienst auf dem Raspberry Pi (ab Pi-Paket 0.9.3 über die Einrichtungsseite) |

Auf telefonanleitungen.de gibt es die [Programmseite](https://www.telefonanleitungen.de/akku-werkzeug) (Programm nach Anmeldung) und die Handbücher als PDF
(frei) bei den GitHub-Releases und im [Downloadbereich `Verschiedenes/Mathias Akku-Werkzeug`](https://www.telefonanleitungen.de/downloads/Verschiedenes/Mathias%20Akku-Werkzeug). Linux und das Raspberry-Pi-Paket entstehen aus dem Quelltext (siehe
unten). Alle Änderungen stehen im [Changelog](CHANGELOG.md) ([English](CHANGELOG.en.md)).

## Installation

- **macOS:** die `.dmg` öffnen und die App in *Programme* ziehen. Die App ist selbst signiert, aber nicht
  notarisiert: beim ersten Start unter *Systemeinstellungen → Datenschutz & Sicherheit* „Dennoch öffnen“ wählen.
- **Windows:** das ZIP in einen beliebigen Ordner auspacken und `Mathias Akku-Werkzeug.exe` starten
  (`Akku-Werkzeug-Konsole.exe` ist dasselbe mit Konsolenfenster, z. B. für den Dienst). Bei einer
  SmartScreen-Warnung „Weitere Informationen → Trotzdem ausführen“. USB-Seriell-Adapter brauchen ggf. den Treiber
  ihres Herstellers; die Schnittstelle heißt dann `COM3`, `COM4` …
- **Android:** die APK aufs Handy kopieren und öffnen; Android fragt, ob „Unbekannte Apps installieren“ für den
  Dateimanager bzw. Browser erlaubt werden soll. Die App braucht das Programm (oder den Dienst) auf einem Rechner im
  Heimnetz.
- **Linux / Raspberry Pi:** aus dem Quelltext, siehe unten.

Alles Weitere – erster Start, Ladegeräte verbinden, Benutzer und Rechte, Dienst, App koppeln – steht in den
Handbüchern.

## Updateprüfung

Hilfe → *Nach Aktualisierungen suchen …* kann bei GitHub nachsehen, ob es eine neuere Fassung gibt. **Ab Werk ist das
ausgeschaltet** und geht nur nach ausdrücklicher Einwilligung. Für die Prüfung stellt das Programm eine einzige
Anfrage an GitHub (api.github.com) und fragt nur die Liste der veröffentlichten Fassungen ab – Daten über Deinen
Rechner, Deine Akkus oder Deine Ladegeräte werden nicht gesendet. Was gesucht wird, ist einzeln einstellbar: das
Programm, die Android-App und jedes Anleitungs-PDF je Sprache. Gefundenes wird **nur gemeldet**; geladen wird erst
nach Bestätigung, und installiert wird nie von selbst. Die Android-App bekommt den Hinweis über den Rechner;
installiert wird dort nur nach Bestätigung am Handy.

## Bauen aus dem Quelltext

Voraussetzung: Python 3.12. Gebaut wird immer auf dem jeweiligen System.

```sh
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python src/start.py                      # ohne Bauen starten
venv/bin/pyinstaller --noconfirm ALC7000.spec     # macOS -> dist/Mathias Akku-Werkzeug.app
```

- **Windows:** `windows\bauen.bat` doppelklicken (Python 3.12 x64 mit Häkchen „Add python.exe to PATH“); es baut mit
  festen Paketfassungen aus `windows/requirements-win.txt` und `ALC7000-win.spec`. Einzelheiten:
  [windows/LIESMICH.md](windows/LIESMICH.md).
- **Linux:** `./alc7000-linux.sh` startet direkt aus dem Quelltext (legt eine eigene venv an); einen Ordner zum
  Weitergeben baut `ALC7000-linux.spec`. Für serielle Schnittstellen muß der Benutzer in der Gruppe `dialout` sein.
- **Android:** `android/build.sh` – Bau mit dem Android-SDK ohne Gradle. Ab Werk signiert es mit einem
  Testschlüssel; für einen eigenen Schlüssel `KEYSTORE=… KS_PASS=…` mitgeben. Einzelheiten:
  [android/LIESMICH.md](android/LIESMICH.md).
- **Raspberry Pi:** `pi/deb/bauen.py` baut das Debian-Paket für den Dienst ohne Bildschirm (reines Python,
  Architektur „all“), `pi/abbild/abbild_bauen.sh` ein Testabbild. Einzelheiten: [pi/LIESMICH.md](pi/LIESMICH.md).
- **Tests:** `tests/` – sie brauchen keine Hardware (Emulatoren und Testdaten).

Ohne Ladegerät läßt sich alles mit dem eingebauten Emulator ausprobieren (z. B.
`venv/bin/python -m pyalc7t.emulator alc8500-2 /tmp/tty.txt`, aus `src/` heraus).

## Lizenz

Freie Software unter der [GNU General Public License, Version 2 oder später](src/LICENSE) – wie das Original.

© 2026 Mathias Herbers (8818freak), [Telefonanleitungen.de](https://www.telefonanleitungen.de) ·
Teile aus dem Original © Joachim Siebold (pyALC7T) und Frank Steinberg (ALC7t).
PySide6/Qt stehen unter der LGPL-3.0, pyserial, hidapi und bleak unter ihren eigenen freien Lizenzen.
Der Text des Ladelexikons (`src/pyalc7t/Manual/lexikon/`: lexikon.toml und die daraus erzeugten Seiten und PDFs)
steht unter [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.de), © 2026 Mathias Herbers (8818freak).

Fragen und Fehlermeldungen bitte als [Issue auf GitHub](https://github.com/8818freak/Akku-Werkzeug/issues), am besten
mit dem Bericht aus dem Treibertest.
