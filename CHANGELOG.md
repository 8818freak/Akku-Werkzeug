# Mathias Akku-Werkzeug – Änderungen · Ver. 0.9.2 · Stand 27.12.2026

[English](CHANGELOG.en.md)

## 0.9.2 – 27.12.2026 – Erstveröffentlichung (Beta)

Erste öffentliche Fassung (Programmname früher: Mathias kleines Akku-Werkzeug). Das Programm ist aus pyALC7T von Joachim Siebold hervorgegangen, das auf ALC7t von Frank
Steinberg beruht (siehe README, „Dank und Ursprung“).

- **Ladegeräte:** Werte und Kurven live lesen, mehrere Ladegeräte gleichzeitig, programmieren und starten (wo
  freigegeben), Schnellstart je Kanal, Restzeit, Sicherheitsprüfung vor jedem Start. Treiber als Textdateien für
  ELV ALC 7000, ALC 8000, ALC 8500, ALC 8500-2, ALC 3000, ALC 5000, ALM 7004/7006/7010/9010, robbe und Voltcraft
  ALC 8500 sowie SkyRC MC3000.
- **Vorsicht eingebaut:** Am echten Gerät geprüft ist bisher das ELV ALC 7000 Expert (Firmware 1.6, mit NiMH
  und NiCd: Laden, Entladen, Entladen/Laden, Test und Auffrischen vom Programm gestartet, Abbruch am Gerät wird
  erkannt; Blei nicht geprüft). Bei allen anderen Ladegeräten ist das Schreiben bis zum Gerätetest gesperrt, Lesen geht. Vor dem ersten
  Start mit einem nicht am Gerät erprobten Treiber zeigt das Programm die Werte und fragt einmal nach.
- **Akkuverwaltung:** jeder Akku mit Nummer und Etikett (DataMatrix/QR, Etikettendruck), Lebenslauf, Kapazität und
  Innenwiderstand über alle Vorgänge, Zustandsbewertung mit Befunden und Empfehlungen, Erinnerungen, Einsatzort,
  Gastakkus, Akkutyp-Suche nach Eigenschaften.
- **Ladelotse:** Akkunummer scannen oder eingeben, Zweck wählen – das Programm schlägt Programm und Ströme vor, wartet
  auf einen freien Kanal und nennt Schritte, die nur am Gerät gehen, in einer eigenen Zeile.
- **Auswertung:** Läufe übereinander, Statistik, Kapazitätstrend, Ausgabe als CSV, PNG und PDF, Prüfprotokoll.
- **Webseite und Dienst:** dieselben Ansichten im Browser mit Benutzerkonten und Rechten; läuft auch ohne Bildschirm
  als Dienst, auf Wunsch auf dem Raspberry Pi (Debian-Paket).
- **Android-App:** Übersicht, Ladelotse, Akkus und Meldungen – spricht nur mit dem eigenen Rechner im Heimnetz.
- **Eigene Namen und Aufstellort** je Ladegerät und Kanal.
- **Firmware-Hinweis:** Bezugsquelle (Archivkopie und Herstelleradresse), Update-Werkzeug, Anleitung und Warnhinweise,
  wenn die Geräte-Firmware älter ist als die neueste bekannte; eingespielt wird nie etwas.
- **Treibertest** mit Bericht zum Kopieren (ohne persönliche Daten) – Rückmeldungen sind sehr willkommen. Neu der
  geführte **Praxistest**: je Programm ein kurzer Vorgang mit kleinem Strom, automatische Prüfung, Abbruch durch das
  Programm und am Gerät, auf Wunsch Akku abziehen; jeder Schritt überspringbar, bei gesperrtem Treiber nur beobachtend.
- **Akkutyp schnell anlegen:** fertige, vorsichtige Vorlagen für 9-V-Blöcke, Rundzellen, DECT-, Modellbau-, Werkzeug-
  und Notlicht-Packs, Knopfzellen- und Pufferakkus, Blei-Gel/AGM; Einwegbatterien nur als Hinweis. Desktop, Webseite
  und App.
- **Etikettendruck von Webseite und App:** vorgewählt ist der im Programm benutzte Etikettendrucker (sonst ein
  erkannter Etikettendrucker, sonst der Standarddrucker); gemerkt wird nur eine bewußte Umwahl.
- **Etiketten vom Handy wie am Desktop:** Webseite und App nehmen das im Drucker eingelegte Etikett (z. B. Dymo
  11353) und dieselben Felder wie das Programm; „sammeln, bis die Seite voll ist“ füllt die Seite auch über mehrere
  Aufträge und Bauformen („1 von 2 gesammelt – jetzt drucken oder weiter sammeln“). Vorher kam bei AA-Akkus ein
  51-mm-Etikett auf die 11353-Rolle (Text über den Rand, Nachbaretikett leer).
  Der Etikettendialog am Rechner wählt ohne gespeicherte Einstellung genauso vor (vorher P-touch 12 mm).
- **Unterlagen und Artikel** je Ladegerät: Anleitungen aller Fassungen, Firmware/Software und ELVjournal-Artikel mit
  Heftangabe, je mit Archivkopie und Original; Links öffnen sich erst beim Anklicken.
- **Updateprüfung** über GitHub-Releases: ab Werk aus, nur nach Einwilligung, Programm und jedes Handbuch einzeln.
- **Anbindungen (ab Werk aus):** MQTT, Home Assistant, IP-Symcon, AGFEO, Webhook; Temperaturfühler.
- Deutsch und Englisch; weitere Sprachen als einfache Textdateien.
- Drei Handbücher (Bedienungsanleitung, Einrichtung und Verwaltung, Schnittstellen und Treiber) und eine
  Kurzbeschreibung, jeweils deutsch und englisch.
- **Kleine Bildschirme:** Die Kanalkacheln rollen, statt die Werte-Tabelle zu quetschen; ist eine Kachel schmal,
  steht „Gemessen“ unter „Eingestellt“. Einstellungsdialog und „Gemerkte Ladegeräte“ passen sich an Inhalt und
  Bildschirm an, nichts wird abgeschnitten. Englische Oberfläche: Fenstertitel, Statuszeile, Gerätekopf und
  Kachelbeschriftungen vollständig übersetzt.
- **Sicherungsordner:** Die Vorgabe liegt unter dem Benutzerordner aus der Umgebung (HOME, unter Windows
  USERPROFILE) und folgt damit einer Umlenkung; ein in den Einstellungen gewählter Ordner hat Vorrang.
- **Feinschliff nach dem Windows-Test:** Ein gesperrter Treiber wird beim Start sofort abgelehnt (keine Rückfrage
  vorher); die Handbuch-PDFs im Hilfe-Menü werden nach Titel, Fassung und Sprache gefunden und tragen den richtigen
  Titel; nach „Umbenennen“ zeigt die Liste der gemerkten Ladegeräte den eigenen Namen; Prüfassistent und
  Prüfprotokoll vollständig englisch (Datum, Seriennummer, Ergebnis).
- **Aktualisieren ohne Verlust:** Ein Upgrade-Test startet die neue Fassung auf einem Datenstand der Vorgängerfassung
  (Einstellungen, Schnittstellen, Akkudatenbank, Gerätenamen, Druckervorwahl) und prüft, daß nichts verlorengeht
  oder zurückgesetzt wird; die Handbücher tragen ihre Fassung automatisch aus der Programmfassung.
- **Jeder laufende Vorgang wird erkannt:** auch am Gerät gestartete, umgestellte oder beim Verbinden vorgefundene
  Vorgänge – selbst mit kaum Strom (z. B. Auffrischen mit Pulsen) – werden live gezeigt, aufgezeichnet und mit Start
  („am Gerät gestartet“) und Ende ins Logbuch geschrieben. Akku ist die Kanalzuordnung; fehlt sie, fragt das Programm
  „Akku zuordnen?“ (Vorschlag: der zuletzt gezeigte Akku), die Kachel zeigt „nicht zugeordnet“. Meldet das Gerät
  gleich nach dem Start „kein Akku“, kommt sofort eine Meldung mit Spannung und Strom; jeder Start bekommt ein Ende,
  auch wenn der Vorgang nie anlief. Läuft nach einem Neustart ein Vorgang ohne Zuordnung weiter, wird der eindeutig
  angezeigte Akku still übernommen (Logbuch-Vermerk), nur bei Mehrdeutigkeit wird gefragt; Kachel und Schnittstelle
  starten nie ohne Akku, und ein mißlungener Schnellstart nimmt auch die Akku-Anzeige zurück.
- **Umax, Umin und Delta-Peak ohne Leerlaufspitzen:** Meßpunkte ohne Strom oder mit der Leerlaufspannung des
  Ausgangs (z. B. 17,9 V bei einer NiMH-Zelle) zählen nicht mehr für die gespeicherten Kennwerte und Befunde; die
  Rohdaten der Meßdatei bleiben unverändert.
- **Englisch und Darstellung nachgebessert:** Restzeiten mit Dezimalpunkt, „Entl./Laden“ auch im Dienst übersetzt,
  Ladelotsen-Vorschlag in Webseite und App vollständig englisch (Programm, Kanal, Begründungen, Hinweise) mit Lade- und
  Entladestrom statt „Geladen/Entladen“ und ohne doppelten Kanal; Akkutabelle der Webseite paßt in die Seite (sonst
  waagerecht rollbar); die Stromachse der Minikurve wird nicht mehr abgeschnitten und zeigt keine negativen Werte für
  einen Strom, der nie negativ ist. Die Sprachprüfung findet deutsche Reste in englischen Ausgaben.
