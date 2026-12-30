# Mathias Akku-Werkzeug – Änderungen · Ver. 0.9.3.1 · Stand 29.12.2026

[English](CHANGELOG.en.md)

## 0.9.3.1 – 29.12.2026 – Aufräumversion

Keine neuen Funktionen: Fehler aus den Gerätetests und dem Dauerbetrieb behoben, Texte und Fehlerbehandlung aufgeräumt.

### Fehlerbehebungen: Ladelotse und Kanäle

- Ein Kanal, dessen Vorgang fertig ist und der nur noch die Erhaltungsladung hält (bzw. nach dem Entladen noch aktiv
  ist), gilt für den Ladelotsen nicht mehr als belegt. Der Lotse bietet ihn an und fragt vor dem Start, ob die
  Erhaltungsladung beendet werden soll; in den Alternativen heißt er „fertig“ statt „frei“. ALC 7000: fertig nach Laden
  bzw. Entladen/Laden mit „voll“ und nach Entladen mit „leer“ (Test, Auffrischen, Zyklisch, Wartung, Formieren und Lagern
  bleiben belegt); ALC 8xxx: Ladestufe „Erhaltung“.
- Das Ladelotse-Fenster und die Webseite bewerten die Kanäle laufend neu (vorher nur bei der Wahl des Zwecks); Auswahl
  und von Hand geänderte Ströme bleiben dabei erhalten.
- **Gemeinsame Endstufe** (ALC 7000, ALM 7010 und ALM 9010: Kanal 1 und 2) steht jetzt in der Gerätebeschreibung und
  gilt überall gleich: Lädt der Partner, wartet der Kanal mit deutlichem Hinweis und startet von selbst, sobald der
  Partner beendet wird. Ist der Partner fertig, fragt das Programm „Erhaltungsladung auf Kanal 1 beenden und Kanal 2
  starten?“; sind beide fertig, wird einer mit Hinweis angeboten.
- Vorschläge beginnen immer mit dem besten Kanal für die Aufgabe, auch wenn dessen Gerät ausgeschaltet ist – dann mit
  dem Hinweis „Gerät aus“ und dem besten Kanal an einem eingeschalteten Gerät.
- **„Akku aus Kanal X entnehmen“:** Wird ein Vorgang beendet, damit der Partnerkanal laufen kann, oder wird ein fertiger
  Akku nicht mehr geladen, steht dieser Hinweis deutlich in Kachel, Meldungen und Schnittstelle. Er läßt sich
  quittieren und verschwindet von selbst bei Entnahme, neuer Zuordnung oder einem anderen Akku im Plan.
- Wartende Pläne starten von selbst, sobald der Endstufen-Partner fertig ist – im Programm und im Dienst (Raspberry Pi).
- Startet man einen Kanal, den ein wartender Plan eines anderen Akkus vorgesehen hat, fragt das Programm nach
  (Ladelotse, Kachel, einfache Oberfläche und Schnittstelle).
- Kachel und Schnittstelle zeigen denselben Zustand, auch in den ersten Minuten eines Vorgangs ohne meßbaren Strom; eine
  Erhaltungsladung heißt nicht mehr „lädt“, sondern „Erhaltung/Pause“.
- Ein per Rückfrage aus dem Programm gestarteter Vorgang zeigt nicht mehr „am Gerät gestartet“.
- Nach einem Neustart des Programms hielt der Ladelotse einen noch nicht gelesenen, laufenden Kanal für fertig und
  meldete fälschlich „umstecken“. Ein ungelesener Kanal gilt jetzt als unbekannt.
- Wartet ein Plan und erkennt der Kanal keinen Akku (0 V), zeigt die Kachel „Kein Akku erkannt …“ bzw. einen
  Tiefentlade-Hinweis je Zellchemie mit einem anderen geeigneten Kanal und dem Knopf „Auf Auffrischen umstellen“.
- ALC 7000 im Programm „Auffrischen“: Das Gerät zählt beim Laden keine Ladung. Das Programm zählt den Strom jetzt selbst,
  Ladezähler und Restzeit laufen weiter.
- Kanal gestoppt und sofort neu gestartet: Die Aufzeichnung wird jetzt gleich beim Stopp abgeschlossen (bei einem Ende am
  Gerät spätestens vor dem neuen Start), immer im Abfragefaden. Der Lauf fehlt nicht mehr in der Akkudatenbank, und
  die Verbindung aller Kanäle bricht nicht mehr ab, auch nicht unter Last mit mehreren Kanälen.
- Stopp und gleich wieder Start in der Kachel: Der Akku bleibt zugeordnet, wie bei längerem Abstand. Vorher fragte das
  Programm nach dem Akku, und ohne Antwort fehlte der neue Lauf in Datenbank und Archiv.
- Ein Fehler an einem Kanal legt die anderen nicht mehr still. Bei einem Dateifehler (Meßdatei gesperrt oder nicht
  anzulegen) mißt der Kanal im Speicher weiter, Strom- und Kapazitätsgrenzen bleiben überwacht, und es kommt eine
  Meldung. Ist die Datei wieder frei, schreibt er weiter und trägt die fehlenden Meßwerte nach, ohne Neustart. Der
  Lauf wird in jedem Fall gespeichert. Ein unerwarteter Programmfehler eines Kanals wird einmal gemeldet und
  protokolliert, die übrigen Kanäle werden weiter überwacht.
- Akku-Archiv: Zwei Läufe mit gleichem Akku, Programm und Kanal in derselben Minute überschrieben die frühere Meßdatei.
  Die Namen enthalten jetzt die Sekunden und bekommen bei Gleichheit einen Zusatz wie „(2)“; nichts wird überschrieben.
  Das gilt auch für „Messung zuordnen“.

### Fehlerbehebungen: Daten und Betrieb

- Läßt sich ein Vorgang nicht in die Akkudatenbank schreiben, geht er nicht mehr still verloren: Er wird vorgemerkt und
  später nachgetragen.
- Umbau der Datenbank bei einer neuen Fassung nur noch mit Sicherung und in einem Schritt (bricht er ab, bleibt der alte
  Stand). Gesichert wird am ersten Ort mit genug Platz; mißlingt die Sicherung, fragt das Programm nach.
- Dienst: Nach einem Verbindungsabbruch versucht er es mit wachsender Pause (bis 60 s) statt in einer Dauerschleife.
- Benutzereinstellungen werden so gespeichert, daß ein Absturz keine halbe Datei hinterläßt.
- Vorgemerktes Einspielen einer Aktualisierung: Kann die Prüfung „laufen noch Vorgänge?“ nicht antworten, gilt das jetzt
  als belegt (vorher als frei).
- Neues Programmprotokoll (Datei, älteste Teile werden selbsttätig gelöscht): Fehler, die bisher still übergangen
  wurden, stehen jetzt dort.

### Raspberry Pi

- **Kein eigenes Abbild mehr:** Die Karte schreibt man mit dem offiziellen Raspberry Pi Imager (Raspberry Pi OS Lite,
  64 Bit, mit Anpassungen wie Benutzer und Rechnername). Danach kopiert ein Doppelklick auf „Auf Pi-Karte kopieren“
  (Mac und Windows, ohne Python) den Ordner „Akku-Werkzeug-Pi“ auf das Laufwerk „bootfs“, prüft die Prüfsummen und
  trägt die Ersteinrichtung in die Imager-Datei user-data ein, ohne deren Angaben zu überschreiben. Neu im Release:
  das Zip „Pi-Karte“. SSH schaltet die Ersteinrichtung nicht mehr selbst ein; es gilt die Einstellung aus dem Imager.
- **USB-Ablage:** Der Dienst arbeitet direkt auf dem Laufwerk. Fehlt es, arbeitet er mit Warnung in einer Notablage.
  Treffen beim ersten Start nach der Aktualisierung, beim Einrichten oder beim Rückweg Daten von SD-Karte und Laufwerk
  aufeinander, gewinnt der neuere Stand; der ältere wird mit Zeitstempel weggelegt, nie gelöscht. Vorher konnte
  „akkuwerkzeug-netzablage sd“ einen veralteten Stand zurückkopieren; jetzt nur noch, wenn die Ablage neuer ist (sonst
  Rückfrage bzw. bewußt mit `--trotzdem`).
- **SMB/NFS:** Sind die Daten größer als 25 % des Arbeitsspeichers, arbeitet der Dienst direkt auf dem Netzlaufwerk (mit
  Warnung) statt auf einem veralteten Stand der SD-Karte. Abgleich beim Start wie bei USB.
- Eine Aktualisierung sichert USB- bzw. Netzablage und Notablage nicht mehr mit – ein Wiederherstellen hätte sonst den
  Inhalt des Laufwerks löschen können.
- Das Fehlerprotokoll des Dienstes folgt den Daten: bei USB-Ablage auf das Laufwerk, sonst in den Arbeitsspeicher (bei
  SMB/NFS beim Abgleich mitgesichert); `akkuwerkzeug-dienst --orte` zeigt den Ort.
- Der Dienst baut die Datenbank geschützt in einem Schritt um und meldet es.
- Einrichtungsseite: Die Gerätesuche spricht die Sprache der Seite, die Bluetooth-Suchzeile hat kein vorgewähltes Modell
  mehr, und das API-Token steht verdeckt da (mit „Anzeigen“ und „Kopieren“).

### Sprache und Texte

- Alle sichtbaren Texte stehen jetzt in den Textdateien (deutsch und englisch), keine mehr im Quelltext; ein Test sorgt
  dafür, daß es so bleibt. Dabei wurden übriggebliebene deutsche Stellen der englischen Oberfläche übersetzt.
- Englische Oberfläche: „Fill up“ statt „Charge full“ im Ladelotsen; die englische Übersetzung von Fenstertexten ist
  etwa zehnmal schneller.
- Kachel ohne Akkunamen zeigt kein „– ·“ mehr; die Legende der kleinen Kurve paßt in die Kachel; ein Schreibfehler an der
  seriellen Schnittstelle heißt nicht mehr „Kann nicht … lesen“.
- ALC 8500 und ALC 8500-2 erkennt man sicher nur an Typenschild und Einschaltanzeige mit dem Firmwarestand; die Kanal-LEDs
  sind nur ein Hinweis. Firmware-Hilfe und Handbücher sind entsprechend berichtigt.
- Die in den Einstellungen gewählte Sprache wurde beim Start übergangen; es galt immer die Systemsprache (auch für die
  Schnittstelle ohne Sprachangabe). Jetzt gilt wieder die Einstellung.
- Kachel: Hinweise mit anklickbarem Verweis („Kanal 1 beenden …“, „erledigt (Akku entnommen)“) wurden bei normaler
  Fenstergröße abgeschnitten; die Hinweiszeile wächst jetzt mit dem Text.
- Englische Oberfläche, letzte deutsche Reste: rechte Hälfte des Akkuvorlagen-Katalogs (Feldnamen, Akkutyp, Sammlung,
  Einsatz, Bauform, Gerätehinweise), Hinweisspalte und Dezimalzeichen im Vergleich gleicher Modelle, Schreibtest und
  Prüfpunkte im Treibertest, Stand der Gegenprüfung in der Liste der Ladetreiber, Art und „ja/nein“ beim Wiederherstellen
  einer Sicherung, Namen und Spaltenköpfe der AGFEO-Liste (die Richtung bleibt das Wort der AGFEO-Oberfläche).
- Ladelotse: Nach einem Start aus dem Lotsen heißt es nicht mehr „Kanal … ist inzwischen belegt – neuer Vorschlag … kein
  passender Kanal frei“.
- Fenstertitel „Kanal-Konfiguration“ mit Bindestrich; LIESMICH der Pi-Karte nennt auch die Windows-Warnung „Datei öffnen –
  Sicherheitswarnung“ („Ausführen“).
- Akkuvorlagen-Katalog: Akkutyp, Blei-Technik und Herkunft der Werte erscheinen mit Namen statt als Kennung („agm“,
  „datenblatt“); Zahlen tragen das Dezimalzeichen der Programmsprache. Englische Oberfläche: Beispieltexte im Feld
  „System“ (Schnittstellen → AGFEO) und „Hersteller“ (Akkutyp anlegen) englisch; Größe und Datum in der Liste der
  Sicherungen in der Form der Programmsprache.
- Kachel: Die Restzeit-Zeile („Programm dauert ca. … (höchstens …, Ladezustand unbekannt)“) wurde abgeschnitten; sie
  wächst jetzt bis vier Zeilen, ohne bei jeder Aktualisierung zu springen. Die Hinweiszeile wird nach einem langen Text
  auch wieder niedriger.

### Schnittstelle

- Mit `?lang=en` kommen jetzt alle Antworttexte englisch. Dabei haben sich gut zwanzig englische Wortlaute geändert
  (z. B. „Permission “…” missing“ statt „Right “…” missing“); die Liste steht im Handbuch „Schnittstellen und Treiber“,
  Abschnitt 4.2.
- Neue Felder (bestehende Felder und Pfade von /api/v1 bleiben unverändert): `vorgang_fertig` je Kanal in `status` und
  in `lotse/vorschlag`; ein fertiger Kanal in Erhaltungsladung meldet Zahlcode 4 statt 2. `lotse/start` und
  `einfach/start`: Plan-Konflikt → 409 mit `code` „plan_konflikt“, `rueckfrage` und `konflikte`, Bestätigung mit
  `plan_konflikt_bestaetigt`; fertiger Endstufen-Partner wird beendet, die Antwort nennt ihn in `partner_beendet` und
  `entnehmen`; ein selbst fertiger Zielkanal wird abgelehnt („erst Erhaltungsladung beenden“).
- Mit `?lang=en` jetzt auch englisch: `lotse/vorschlag` (`vorschlaege[].name` und `grund`), `lotse/meldungen` (`text`,
  das Original zusätzlich in `text_de`), `lotse/warten` (`plan.kanal_text`, `zweck_name`, `status_text` wie bei
  `lotse/plaene`), `akkus/auswahl` (Namen der Akkutypen und Profile) und `akkus/<Nr>` (`faellig.aufgabe` und `text`).
  `akkus/auswahl` liefert zusätzlich `bauformen_text` (Anzeige je Bauform; die Werte in `bauformen` bleiben).
- Mit `?lang=en` außerdem englisch: der Grund in „Channel unsuitable: …“ (`lotse/start`), `akkutyp_name` der
  Schnellvorlagen in `akkus/auswahl`, `akkutypen` in `geraete` und in `gast/typen` (nur die Anzeigenamen, Codes und
  Schlüssel bleiben).

### Android

- Keine neue App-Fassung: Die vorhandene App 0.9.3 läuft weiter und übernimmt die neuen Texte vom Rechner.

## 0.9.3 – 27.12.2026

### Neu

- **Rolle „Einfach“:** eine stark vereinfachte Oberfläche (Webseite /einfach und Android-App) für Gelegenheitsnutzer.
  Akku scannen, in den vorgeschlagenen Kanal einlegen, Start – immer mit dem Programm des Ladelotsen. Kanalkacheln mit
  Ampel (Farbe, Symbol und Text), Knopf „Akku herausgenommen“, Etikett drucken. Alles andere (freie Programme,
  Einstellungen, Kurven, Akkus bearbeiten) lehnt der Dienst für diese Rolle ab. Einzelrechte lassen sich bei dieser Rolle
  nur entziehen. Neue Konten mit dieser Rolle bekommen die Meldungen „fertig“, „fehlgeschlagen“ und „Ladelotse“
  (bestehende Konten bleiben unverändert). Zeigt die Spannungsprüfung vor dem Start eine Warnung (z. B. sehr leer oder
  tiefentladen), startet der Akku in dieser Rolle nicht; die Meldung nennt den Grund und „bitte einen Verwalter fragen“.
  Andere Rollen werden wie bisher nur gewarnt.
- **Flachkopf-Zellen:** neues Merkmal „Flachkopf (ohne Pluspol-Nippel)“ am Akkutyp und am Akku (erbt, am Akku abweichend
  einstellbar) – Programm, Webseite, App und Schnittstelle; Schnellvorlagen „… Flachkopf“ für die gängigen Zellen
  (AA-NiMH 2000 mAh und AAA-NiMH 750 mAh).
- Ladelotse (Programm, Webseite, App, einfache Oberfläche): Bei Flachkopf-Akkus steht der Kontakt-Hinweis schon beim
  Schritt „Akku einlegen“.
- Meldet das Gerät bei einem Flachkopf-Akku „kein Akku“, erscheint ein Kontakt-Hinweis (Magnet oder Messing-Aufsatz,
  nicht auflöten) in Kachel, Logbuch, Mitteilungen, Meldungen, Webseite und App.
- Etiketten: kleines „FT“ vorn an der Kapazitätszeile bei Flachkopf-Akkus (abschaltbar, verdrängt auf kleinen Etiketten
  keine Zeile); „FT“-Marke in den Akkulisten.
- **Raspberry Pi: Aktualisierung ohne neue SD-Karte** – die geprüfte .akkuupdate-Datei wird mit „Jetzt einspielen“
  installiert; vorher werden Einstellungen, Akkudatenbank, Benutzer, Kopplungen und /etc mit Zeitstempel gesichert, das
  bisherige Paket bleibt liegen. Kommt der Dienst danach nicht hoch, wird die vorige Fassung samt Sicherung selbsttätig
  wiederhergestellt; „Zurück auf vorige Fassung“ geht auch von Hand. Von 0.9.0 aus einmal von Hand mit apt.
  Laufen noch Ladevorgänge, wird das Einspielen vorgemerkt („wartet, bis alle Vorgänge fertig sind“, abbrechbar) und
  beginnt selbsttätig, sobald alle Kanäle eine Minute frei sind. Bei „SD-Karte schonen“ ist der Knopf gesperrt, der Grund
  steht sichtbar daneben.
- Raspberry Pi: „Nach Updates suchen“ auf der Einrichtungsseite (ab Werk aus, nur mit Einwilligung, nie selbsttätig
  installieren); auch ein Update von Hand mit apt sichert jetzt vorher die Daten.
- **Paßwortregeln einstellbar** (Benutzer → „Paßwortregeln …“, Webseite „Benutzer verwalten“): Ab Werk nur eine
  Empfehlung (zehn Zeichen) mit Rückfrage statt Sperre, harte Regeln nur auf Wunsch. Die Regeln stehen vor jeder
  Paßworteingabe, beim Tippen erscheint ein Hinweis, eine Ablehnung nennt immer den Grund. Bestehende kurze Paßwörter
  funktionieren weiter.
- **„Gekoppelte Handys …“ heißt jetzt „Zugänge und Handys …“** und zeigt alle Zugänge: per Code gekoppelt, angemeldete
  Benutzer, Zugriffe mit dem Token (Adresse, Programm, Zeit). Jeder Eintrag läßt sich entziehen, das Token neu erzeugen.
  Auf der Webseite gibt es dafür die neue Seite /zugaenge.
- Im Reiter „HTTP / Webseite“ stehen die Adressen der Webseite mit „kopieren“ und „im Browser öffnen“.
- Handbücher: Kasten „Was heißt 1 C?“ (Formel, grobe Ladezeiten, ALM-Schreibweise C/10 … C/1); die Bezugsquelle
  (GitHub-Releases) steht jetzt gleich auf der ersten Seite aller Handbücher und der Kurzbeschreibung.
- Sprachwahl heißt in jeder Oberfläche „Sprache / Language“ (bei weiteren Sprachen zusätzlich deren Wort), die Sprachen
  stehen mit ihrem eigenen Namen („Deutsch“, „English“) – so findet man sie auch in einer unlesbaren Oberfläche.
- **HTTPS im eingebauten Webserver** (ab Werk aus): eigene Zertifizierungsstelle, die nur für eigene Heimnetz-Namen
  gilt; Serverzertifikat für alle eigenen Adressen; http und https parallel oder nur https; CA-Zertifikat zum
  Herunterladen mit Fingerabdruck und Anleitung zum Vertrauen (Mac, Windows, Android, iPhone, Firefox).
- **Systemmitteilungen aus der Webseite**, solange ein Tab offen ist: „Mitteilungen erlauben“, je Benutzer wählbare
  Meldungsarten, ohne Push-Dienste. Hat man einen Vorgang selbst gestoppt (Programm, Webseite, App, Ladelotse), heißt die
  Mitteilung „gestoppt“; nur ein Abbruch ohne eigenen Stopp gilt als Fehler.
- Android-App: Verbindung per HTTPS; beim Koppeln per Code wird das Zertifikat des Rechners gemerkt und bei jeder
  Verbindung geprüft.
- **Webseite im Erscheinungsbild des Programms:** Gruppen als Rahmen mit dem Titel darüber (wie am Mac), Kanalkacheln mit Rand und Kopfband in
  der Zustandsfarbe, einheitliche Knöpfe (normal, hervorgehoben, gefährlich in Rot), gleichmäßige Raster; Hell und Dunkel
  wie bisher.
- „Benutzer verwalten“ als Rechte-Matrix: eine Spalte je Recht, eine Zeile je Benutzer, von der Rolle abweichende Rechte
  gelb mit ＋/−, „aktiv“ als Schalter, Aktionen gleich breit mit „Löschen“ rechts abgesetzt; auf dem Handy Karten mit
  zweispaltigen Rechten.
- Menüpunkt „Einrichtung“ auf der Webseite: im Dienst für Benutzer mit Recht „Einstellungen“ oder „Aktualisieren“ (wer
  nur aktualisieren darf, sieht den Schritt Aktualisierung); im Programmbetrieb ein Hinweis, in welchem Menü des
  Programms Ladegeräte, Drucker und Schnittstellen eingerichtet werden.
- **Neues Ladelexikon** (Hilfe → Ladelexikon, als PDF deutsch und englisch, auf der Webseite unter /hilfe/lexikon und
  als Link „Ladelexikon“ im Kopf jeder Seite); Text unter CC BY-SA 4.0; die Bezugsquelle steht auf der ersten Seite.
- Rollennamen (Betrachter, Einfach, Bediener, Verwalter) erscheinen in der englischen Oberfläche englisch – im Programm,
  auf der Webseite und in der App.
- Handbücher, Kurzbeschreibung und Ladelexikon als PDF jetzt im Format A4 (vorher US Letter).

### Fehlerbehebungen

- Der Schalter „Benutzeranmeldung“ wirkt jetzt wirklich: Ist er aus, wird eine Anmeldung mit Paßwort mit klarer Meldung
  abgelehnt, und beim Ausschalten enden alle Paßwort-Anmeldungen. Das Fenster sagt, daß der Schalter erst nach
  „Speichern“ wirkt.
- Englische Oberfläche: Menü des Ladegeräts vollständig englisch; Statuszeile mit „serial no.“; Temperaturen mit
  Dezimalpunkt; „(nur gelesen)“ in der Protokollquelle übersetzt (EN „(read only, not run)“); Schlußseite des Prüfassistenten ohne „&#x27;“.
- Voltcraft- und robbe-Treiber zeigen nach dem Verbinden ihren eigenen Gerätenamen statt „ALC 8500-2 Expert“.
- Hauptfenster startet ohne gemerkte Größe so groß, daß die Kacheln ganz zu sehen sind (höchstens 90 % des
  Bildschirms); ein beschädigter gemerkter Fensterstand führt nicht mehr zu einem kleinen „maximierten“ Fenster.
- Etiketten: Die Bauform wird aus dem Akku abgeleitet (9-V-Block, AAA, C, D, Akkupack …), nur wenn unbekannt AA.
- Akku-Tabelle: Spalten mindestens so breit wie ihr Inhalt, Volltext als Tooltip.
- Windows-Bau: Die Kurzprobe legt keine Sicherung mehr im echten Dokumente-Ordner an.
- Windows: Beim Schließen stürzte das Programm gelegentlich ab (Fehlerbericht von Windows). Vor dem Beenden werden jetzt
  Zeitgeber angehalten und offene Fenster (Hilfe, Rückfragen, Vorschlagslisten) ausgeblendet; Windows beendet den
  Prozeß danach ohne den fehleranfälligen Abbau der Bibliotheken.
- Englische Oberfläche: Titel von Meldungsfenstern („Neues Ladegerät“ u. a.), „Serien-Nr.“, Meßwertfenster, Paarung,
  Energie-Summe und Erinnerungs-Intervalle jetzt englisch.
- Akku-Tabelle: Unter Windows 11 wurden Status und Gesundheit in der gewählten Zeile trotzdem gekürzt; jede Spalte hat
  jetzt einen kleinen Zuschlag.
- Webseite: „Mitteilungen erlauben“ zeigt die Probe-Mitteilung nur noch beim ersten Einschalten und nur einmal (vorher
  bis zu zwei).
- HTTPS-Zertifikate und die Signaturprüfung der Pi-Aktualisierungen nutzen das bewährte Paket „cryptography“ statt
  eigener Kryptographie (Formate unverändert, vorhandene Zertifikate bleiben gültig). Raspberry Pi: Der private
  Schlüssel der eigenen Zertifizierungsstelle bleibt auf der SD-Karte und wird nie in den RAM-Puffer oder auf eine
  Netzablage kopiert; das Paket braucht jetzt python3-cryptography und bringt eine kurze Anleitung (README) mit.
- Raspberry Pi: Aktualisierungsdateien werden mit einem neuen Schlüssel signiert. Pis mit 0.9.0 bekommen 0.9.3 daher
  einmal von Hand (sudo apt install ./akkuwerkzeug_0.9.3-1_all.deb), danach geht es über die Einrichtungsseite.
- Windows: Kurz nach dem ersten Einschalten von HTTPS konnte das Programm abstürzen (Heap-Fehler). Pythons
  Speicherbereinigung läuft jetzt nur noch im Programmfaden, damit Fenster-Objekte nie in einem Webserver-Faden abgebaut
  werden; beim Speichern der Schnittstellen wird der alte Webserver vollständig beendet (auch laufende Anfragen), bevor
  der neue startet, und ein neues Serverzertifikat tauscht die TLS-Einstellungen aus, statt sie im Betrieb zu ändern.
- Restzeit direkt nach dem Start: Der Anlaufstrom wurde als Ladestrom genommen (Einfach-Seite „noch etwa 58:46 h“
  statt gut zwei Stunden). Jetzt steht „Restzeit wird ermittelt …“, bis der Strom stabil ist, und eine Schätzung ist nie
  länger als doppelt so lang wie mit dem eingestellten Strom.
- Englische Oberfläche: Meßwertfenster (Spaltenköpfe, Diagramme, Achse, Zusatzkurve), Intervall-Dialog,
  Zusammenfassung im Vorlagen-Fenster, Programmname in der Laufzeitzeile, Etiketten-Infozeilen, Kopfzeile im
  Treibertest, Parameternamen aus den Treiberdateien und der Hinweis im Uhr- und Transponder-Fenster jetzt englisch;
  Zahlen in Paarung und Energiekosten mit Dezimalpunkt. Im Prüfprotokoll steht die Seriennummer nur noch einmal.
- Windows: Nach „Speichern“ mit eingeschaltetem Webserver und anschließendem „Schließen“ des Schnittstellenfensters
  konnte das Programm abstürzen. Die Adreßliste im Fenster hat jetzt eine feste Anordnung (nur Texte werden
  aktualisiert, nichts wird abgebaut), die Ergebnismeldung blockiert nicht mehr, und beim Schließen werden Meldung und
  Knöpfe sauber getrennt. Bei einem harten Absturz schreibt das Programm die Stapel aller Fäden in die Datei
  „Akku-Werkzeug-absturz.log“ im Protokollordner (nur lokal). Dort landet nur, was zu einem wirklich abgebrochenen
  Lauf gehört: Das Programm schreibt zunächst in eine Sitzungsdatei, die beim normalen Beenden gelöscht wird; abgefangene,
  harmlose Windows-Meldungen (etwa wenn ein Bildschirmleser das Fenster abfragt) werden herausgefiltert.
- Englische Oberfläche: alle Fenster durchgesehen – unter anderem Einheit „V/cell“ und Hinweise in den
  Akku-Typ-Parametern, Etikettenfenster (Maße, Drucker, Bögen, Inhalte), Bauform in der Typenliste, Zellchemien und
  „Fixed values“, Lauf beschneiden, Selbstentladungs-Prüfung, Transponder- und Uhr-Fenster. Eingabefelder zeigen
  Zahlen in der Form der Oberflächensprache (Englisch mit Dezimalpunkt), Datum und Uhrzeit im Uhr-Fenster ebenso.
- Uhr-Fenster: „Mac-Uhr“ nur noch auf dem Mac, unter Windows und Linux „Rechneruhr“.
- Restzeit: In den ersten 30 Sekunden eines Schritts steht immer „Restzeit wird ermittelt …“ (vorher erschien kurz
  eine zu kleine Zahl) – auch auf der Einfach-Seite und in der App, solange die Aufzeichnung noch nicht begonnen hat.
- Englische Oberfläche mit Daten: Logbucheinträge (auch ältere), Gesundheit und Pflegeempfehlung, Spalte Kapazität im
  Akkus-Fenster, Laufliste und Laufdaten der Auswertung, Restzeit-Hinweis, Etikettenformate und Beispieldaten der
  Etikettvorschau jetzt englisch, Zahlen mit Dezimalpunkt (auch im Kanaldialog). Etiketten tragen „gem.“/„Kauf“ bzw.
  „meas.“/„bought“ in der Programmsprache. Beim Start der LSD-Prüfung fehlte das „&“ in „Thunderbird & Co.“.
- Englische Oberfläche: Logbucheinträge des Ladelotsen (Start, fertig, nächster Schritt, Warten, Erstaufnahme) und
  der übrigen Erzeuger (Pflege, Einsatzort, Erinnerungen, Gastakkus, LSD-Prüfung, Ausmustern) jetzt englisch – auch
  ältere Einträge –, ebenso die Meldungsliste im Ladelotse-Fenster und der Erstaufnahme-Kasten.
- Auswertung und Kurvenfenster: Die Zeitachse beschriftet kurze Läufe nicht mehr doppelt („0, 0, 1, 1, 1“), die Teilung
  ist rund und die Nachkommastellen passen dazu.
- Englische Oberfläche: Dateidialoge mit englischem Titel und Dateifilter (z. B. „Datei hinzufügen …“ in der
  Auswertung); Fenstertitel beginnen groß („Charging pilot“).
- Auswertung: Eine mit „Datei hinzufügen …“ aufgenommene Meßdatei wird sofort mitgezeichnet (vorher erst nach dem
  Abwählen eines anderen Laufs).
- Ladelotse-Fenster: Die Liste „Laufende und wartende Pläne“ zeigt ihre Zeilen in der Programmsprache (alle
  Planzustände) und füllt ihre Gruppe statt mittig mit Leerraum zu stehen.
- Knöpfe wie „Lauf als CSV …“ (Auswertung) öffneten keinen Dateidialog, „Zugang entziehen“ fragte nicht nach:
  Das Häkchen-Argument des Knopfes landete im ersten Parameter. Alle solchen Verbindungen geprüft und behoben.
- Vorgeschlagene Dateinamen in Speichern-Dialogen in der Programmsprache (z. B. „Analysis 2026-12-27.png“).
- Kachel zeigt nach dem Ende eines Vorgangs dessen Ergebnis statt „bereit“ (z. B. „fertig – voll“, „Abbruch –
  Kapazitätsgrenze“, „vom Gerät beendet“, „von Hand beendet“, passende Farbe) – dauerhaft gemerkt, auch nach einem
  Neustart, bis der Akku entnommen wird oder ein neuer Vorgang beginnt. Webseite, Einfach-Seite, API und Dienst
  ohne Bildschirm (Pi) ebenso, in beiden Sprachen; Gerätemeldungen (voll/leer/aktiv) haben Vorrang.
- Endursache: „von Hand beendet“ nur noch, wenn das Programm (Fenster, Webseite, API, Lotse, Pflege) den Kanal
  selbst abgeschaltet hat; beendet das Gerät den Vorgang selbst, heißt es „vom Gerät beendet“ – auch in
  Akku-Datenbank, Mitteilung und Pflegekette (die dann nicht mehr abbricht).
- Ladelotse-Fenster ganz in der Programmsprache: Akkuzeile, Vorschlagsknöpfe, Kanaltext und -liste, Spannungsprüfung,
  Hinweise und Startmeldung (Typnamen bleiben, wie eingegeben). Im Deutschen kein doppeltes „etwa ca.“ mehr.
- Absturz behoben (Windows): Wurde das Ladelotse-Fenster geschlossen, während ein Hinweis offen war, konnte das
  Programm abstürzen. Hinweise des Lotsen sind jetzt nicht modal; allgemein werden Fenster, die sich beim Schließen
  löschen, erst nach dem Schließen einer offenen Meldung gelöscht.
- „Lauf als CSV …“ schlägt den Dateinamen in der Programmsprache vor (z. B. „… Charge Channel 1.csv“).
- Webseite, Einfach-Seite und API zeigen denselben Zustand wie die Kachel: „voll“/„leer“ statt „fertig“, „von Hand
  beendet“ grau statt grün, „kein Akku“; der Akku bleibt nach dem Ende genannt.
- Rückfrage „Akku zuordnen?“ und der Kachelhinweis „Unbekannter Akku – zuordnen?“ in der Programmsprache.
- Fehlertexte der Gerätetreiber (Startprüfung wie „Ladestrom größer 1A.“, Schnittstellenfehler wie „Kann nicht von
  serieller Schnittstelle lesen“, Kanal-, Konfigurations- und Sammlungsfehler aller Geräte) erscheinen in der
  Programmsprache, auch mehrzeilig; die Logdateien bleiben deutsch.
- Ladelotse: „Vorgang abgebrochen“ nach dem Beenden eines Plans und die übrigen Lotse- und Pflegemeldungen in der
  Programmsprache.
- Ladelotse: Der Hinweis „… ist belegt.“ nach der Wahl eines belegten Kanals ist nicht mehr modal; Mausklicks im
  Lotsen wirken weiter, solange er offen ist.
- Verbindungsverlust: Hält das Ladegerät an oder antwortet nicht mehr, meldet das Programm das binnen 30 Sekunden
  (Mitteilung, Statuszeile, Kacheln „nicht verbunden“ – die Kacheln blieben bisher auf „bereit“). „Neu verbinden“
  ohne Gerät bringt nach wenigen Sekunden eine klare Fehlermeldung, statt ohne Meldung zu hängen (Schreiben an die
  Schnittstelle hat jetzt eine Frist, eine Verbindungswache trennt einen hängenden Abfragefaden). Gilt auch für den
  Dienst auf dem Raspberry Pi.
- Webseite und App auf Englisch: Antworten des Dienstes (Start, Stopp, Startprüfung, Einrichtung, Akku anlegen,
  Drucken, Fehler der Treiber) erscheinen englisch; die Startprüfung nennt jede Zeile einzeln. Einheitlich „process
  cancelled“ für einen abgebrochenen Plan.
- Verbindungsverlust einheitlich: Ob der Lesefehler zuerst kommt oder die Verbindungswache, es gibt genau eine
  Mitteilung und die Statuszeile „nicht verbunden – Grund“, beides in der Programmsprache (bisher meldete der
  Lesefehler deutsch „Fehler: …“, und die Statuszeile „nicht verbunden“ fehlte).
- Statuszeile: verkettete Fehlertexte („Fehler: Kann Messwerte nicht lesen: Timeout beim Lesen …“) vollständig in
  der Programmsprache.
- Desktop-Mitteilungen (Kanal fertig/beendet, Warnungen, Pflege, LSD-Prüfung, Sicherung) in der Programmsprache, im
  Englischen mit Dezimalpunkt.
- Schnittstelle: Ohne Sprachangabe (Accept-Language bzw. lang=) antwortet sie in der Programmsprache statt immer
  deutsch; Webseite und App schicken ihre Sprache wie bisher mit.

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
