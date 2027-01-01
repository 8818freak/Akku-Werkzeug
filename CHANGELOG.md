# Mathias Akku-Werkzeug – Änderungen · Ver. 0.9.4 · Stand 31.12.2026

[English](CHANGELOG.en.md)

## 0.9.4 – 01.01.2027

### Handeingabe: Vorgang und Innenwiderstand von Hand

- **Vorgang von Hand eintragen** (Akkuliste → „Von Hand …“, Schnittstelle `/api/v1/hand/vorgang`): für Ladegeräte
  ohne nutzbare Schnittstelle. Akku, Gerät, Schacht (optional), Programm (neutraler Name plus Name am Gerät),
  Start/Ende, geladene bzw. entladene Menge in mAh mit der Bedeutung des Endwerts laut Anleitung, Spannung/Strom
  (optional), Bemerkung. Herkunft „von Hand“, im Verlauf deutlich gekennzeichnet; Plausibilitätshinweise vor dem
  Speichern. Als Kapazität für Alterung, Gesundheit und Paarung zählt nur eine Entladung aus vollem Akku.
- **Innenwiderstand von Hand (Vierleiter)** (Akkuliste → „Ri messen …“, `/api/v1/hand/ri`): mΩ mit einer
  Nachkommastelle, Impulsstrom, Ladezustand (voll/halb/leer/unbekannt), Temperatur, Bemerkung; beliebig viele je Akku.
  Streng getrennt von den Schätzwerten aus Stromsprüngen: eigene Reihe im Verlauf, eigener Grund in Alterung und
  Ausmusterung, in der Paarung als wählbare Quelle; Anstieg nur beim selben Ladezustand verglichen. Deutliche Warnung,
  solange für das Meßgerät kein Verpolschutz der Ri-Meßbuchsen belegt ist. Das Ri-Feld der Erstaufnahme legt jetzt eine
  solche Messung an (eine Nachkommastelle); alte Werte bleiben lesbar.
- **Gerätebeschreibungen ohne Protokoll** (`protokoll = "keine"`): ALC 9000, LiitoKala Lii-500, Vapcell S4 Plus,
  Powerex MH-C9000 und MH-C9000PRO, XTAR VC8, Opus BT-C3100 – mit Programmen, Namen am Gerät, Endwert-Bedeutung und
  Quellen. Sie dienen nur der Handeingabe und dem Lotsen; Befehlssätze sind darin verboten.
- **Neue Merkmale**: `pc_schnittstelle`, `anbindung` (neuer Merkmaltyp „auswahl“: keine/nur lesen/steuern),
  `temperaturfuehler` (je Kanal) und `verpolschutz_ri` – für ALC 5000, ALC 8500, ALC 8500-2 und die Ableger von robbe
  und Voltcraft „nein“ laut Anleitung („Systembedingt … kein Verpolungsschutz“). Merkmale zählen weiter nicht zur
  Treiber-Prüfsumme; die Prüfsummen der 14 Treiber sind unverändert.
- **Ladelotse für Geräte ohne Steuerung** („Gerät ohne Steuerung …“, `/api/v1/hand/lotse`): „Am Gerät einstellen: …“
  mit Strömen innerhalb der Gerätegrenzen und voraussichtlicher Dauer; „Vorgang am Gerät gestartet“ merkt den Vorgang
  vor, auf Wunsch mit Erinnerung zum erwarteten Ende; „Ergebnis eintragen“ öffnet die Handeingabe vorbelegt. Der
  Vorschlag sagt deutlich „Nicht überwacht: Das Gerät schützt selbst, das Programm nicht.“ und rät, alle Einstellungen
  vor dem Einlegen vorzubereiten, weil manche Geräte kurz nach dem Einlegen von selbst starten.
- **Funktionen und Frontplatte im Treiberformat** (nur Daten): `[[funktionen]]` beschreibt jede Gerätefunktion
  (Programme und Meßfunktionen wie Ri, Spannung, Temperatur, Lasttest) mit Gerätename, Parametern (Bereich/Raster/
  Werte), Chemien, Schächten, Endwert und Bedienschritten (Taste, Anzahl, Anzeige); unbekannte Schlüssel sind nur von
  Hand wählbar, der Lotse ignoriert sie. `[frontplatte]` mit Gehäuse (auch als SVG-Umriß), Display und Tasten
  (Rechteck/Kreis/Pfad, Drehung), Quelle und Lizenz Pflicht. Zeichnen folgt später.
- Der Ladelotse ohne Steuerung plant nur mit eigenen Geräten („Meine Geräte ohne Schnittstelle …“,
  `/api/v1/hand/eigene`), sucht Funktionen geräteübergreifend (`/api/v1/hand/funktion`) und weist auf ein eigenes
  steuerbares Gerät hin, das dasselbe kann.
- Ohne belegten Temperaturfühler steht bei den Merkmalen: Übertemperatur-Grenze am Gerät nicht wirksam.
- Datenbank: neue Tabellen `ri_messungen` und `hand_offen`, neue Spalten in `vorgaenge` (Herkunft, Treiber,
  Geräteprogramm, Endwert, aus vollem Akku, Endspannung, Strom, Bemerkung). Umbau mit Sicherung in einer Transaktion;
  vorhandene Vorgänge bleiben unverändert (Herkunft „Gerät“). Gastakkus, Umnummerieren, Löschen und der Import
  „Ergänzen“ nehmen die Ri-Messungen mit.
- Schnittstelle: nur neue Pfade unter `/api/v1/hand/…`; `lotse/erstaufnahme` liefert zusätzlich `ri_vorgang`.
- **Weboberfläche der Handeingabe** (Akku-Seite, Karte „Von Hand“, nur mit Recht „Akkus bearbeiten“, nicht für die
  Rolle „Einfach“): „Von Hand eintragen“ (erst prüfen, Hinweise im Kasten bestätigen, dann speichern), „Ri messen“ mit
  deutlich roter Warnung ohne belegten Verpolschutz, Liste der Ri-Messungen mit Löschen (Rückfrage), offene Handvorgänge
  mit „Ergebnis eintragen“/„Verwerfen“ und der Ladelotse ohne Steuerung („Am Gerät einstellen: …“). Handytauglich,
  Hell/Dunkel wie die übrigen Seiten. Die Ladelotse-Seite verweist nach dem Scannen darauf, wenn eigene Geräte ohne
  Schnittstelle eingetragen sind.

### Geräteaufnahme: Funktionen der Treiber, zehn neue Geräte ohne Schnittstelle

- **Gerätefunktionen in den Treibern** (`[[funktionen]]`): ALC 3000, 5000, 7000, 8000, 8500, 8500-2, robbe ALC 8500-2,
  Voltcraft ALC 8500, ALM 7004, ALM 7010, ALM 9010 M und SkyRC MC3000 nennen jetzt ihre Funktionen über die Programme hinaus
  (Formieren und Zyklus mit Einstellbereichen, Ri-Messung, gespeicherte Kapazitäten, Bleiakku-Aktivator, Einlagern ab
  Firmware 2.08) mit Fundstelle und Bedienschritten. Die Prüfsummen der Treiber bleiben gleich: `[[funktionen]]` und
  `[frontplatte]` zählen wie `[merkmale]` nicht mit, sie enthalten keine Befehle.
- **„Nur am Gerät“** (`nur_am_geraet = true`): Für solche Funktionen bietet der Lotse ausschließlich die Handeingabe an,
  auch bei steuerbaren Geräten. Gesetzt bei der Ri-Messung der ALC-8500-Familie und des ALC 5000, bei „Maintain“ des
  ALC 8500-2/Voltcraft und bei „Batt IR“ des MC3000 (kein Schnittstellenbefehl löst sie aus; lesbar ist nur der
  Ri-Wert vom Programmstart), ebenso bei den gespeicherten Entladekapazitäten von ALM 7004, 7010 und 9010 M (Abruf über
  die Schnittstelle nicht belegt).
- **Neue Funktionsschlüssel** `aktivator`, `tiefentladene_wecken`, `schonladung` mit neutralen Namen (DE/EN), neue
  Parameterarten `anzahl` und `prozent`; `auswahl` verlangt eine Werteliste.
- **Bis 32 Kanäle** je Treiberdatei (vorher 8).
- **Grenzen je Schacht und Bauform** (`bauform` im `grenzen`-Eintrag, z. B. 9-V-Block mit 20 mA laden/60 mA entladen
  im mittleren Schacht von ALC 1000/1010 Expert, Schacht 3 und 8 beim ALC 2000 Expert). Lotse und Handeingabe beachten
  sie; bei unbekannter Bauform gilt der kleinere Wert.
- **Grenzen je Chemie** (`chemie` im `grenzen`-Eintrag, z. B. Opus BT-C3100: NiCd/NiMH nur bis 0,7 A entladen). Lotse
  und Handeingabe beachten sie; bei unbekannter Chemie gilt der kleinere Wert.
- **Reine Meß- und Entladegeräte** ohne Protokoll: Strom 0 = „kann das nicht“, ohne Programme zulässig, wenn
  Funktionen beschrieben sind.
- **Zehn neue Gerätebeschreibungen ohne Schnittstelle** (nur Handeingabe, aus Anleitungen und ELVjournal, nicht am Gerät
  geprüft): ELV ALC 100, ALC 1000 Expert, ALC 1010 Expert, ALC 2000 Expert (10 Schächte), ALM 7000, ALM 7002, ALM 7003,
  PML 9000, Akku-Kapazitäts-Meßgerät, RIM 1000.
- **Korrekturen nach Belegen:** Opus BT-C3100 nach Anleitung V2.2 vollständig (Akkutypen, Grenzen je Schacht,
  Discharge, Test, Quick Test als Ri-Messung nur am Gerät); „Refresh“ ist Auffrischen (3 × entladen und laden), Endwert
  bei Refresh und Test offen, weil die Quellen sich widersprechen; ALC 100, ALC 1000/1010/2000 Expert und ALM 7003:
  PC-Schnittstelle „unbekannt“ statt „nein“ (nicht ausdrücklich verneint); Vapcell S4 Plus hat je Schacht einen Temperaturfühler; XTAR VC8 zeigt den Innenwiderstand (IR);
  Powerex MH-C9000 „Cycle“: Endwert offen, weil deutsche und englische Anleitung sich widersprechen (erst nach
  Gerätetest).

### Merkmalskatalog (Grundlage für Verpolschutz je Gerät und eigene Programmnamen)

- Neue zentrale Liste aller Gerätemerkmale (`src/pyalc7t/merkmale.py`): je Merkmal Typ und erlaubte Werte
  (ja/nein/unbekannt), Anzeigetext deutsch und englisch, Kennzeichen „sicherheitsrelevant“ und der vorsichtige Wert,
  nach dem das Programm bei „unbekannt“ handelt. Neues Merkmal = Katalogeintrag + Texte + Werte im Treiber.
- Jede Treiberdatei hat einen Abschnitt `[merkmale]` (je Merkmal `wert`, `quelle`, `seite`, optional je Kanal
  `kanaele`); fehlende Merkmale gelten als „unbekannt“, Kind-Treiber (`basiert_auf`) erben die Merkmale und ersetzen
  je Merkmal den ganzen Eintrag.
- Der Prüfer meldet unbekannte Merkmale, ungültige Werte, unbekannte Felder, falsche Kanäle und ein
  sicherheitsrelevantes „ja“ ohne Quelle. Solche Angaben gelten als „unbekannt“, der Treiber bleibt nutzbar
  (Meldung im Programmprotokoll).
- Erstes Merkmal: **Verpolschutz** – je Gerät aus den Anleitungen belegt (siehe unten); „unbekannt“
  wirkt wie „nein“. Dazu „Gemeinsame Endstufe“, abgeleitet aus der bestehenden Gerätebeschreibung
  (ohne Verhaltensänderung).
- Der Abschnitt `[merkmale]` zählt nicht zur Treiber-Prüfsumme: Freigaben ungeprüfter Treiber bleiben gültig.
- Schnittstelle: `GET /api/v1/status` liefert je Gerät zusätzlich `merkmale` (Name und Wert in der Sprache des
  Aufrufers); bestehende Felder unverändert.
- Lückenliste je Gerät: `werkzeuge/merkmale_pruefen.py`.

### Verpolschutz je Gerät belegt, Warnung geräteabhängig

- Die Anleitungen aller Geräte wurden auf einen Verpolschutz durchgesehen und die Fundstellen (Unterlage und Seite)
  in die Treiber eingetragen. Belegt ohne Schutz: ALC 7000 Expert (Kanal 1 und 2; ein verpolter Akku zerstört den
  Kanal sofort) und SkyRC MC3000. Die ELV-Geräte ALC 3000, 5000, 8000 und 8500 (auch robbe und Voltcraft) nennen
  zwar einen „Verpolungsschutz“, der besteht aber nur aus einer Sicherung, die „in der Regel“ auslöst und getauscht
  werden muß; nach ELV-FAQ kann dabei sogar der Shunt zerstört werden. Sie bleiben deshalb vorsichtig „unbekannt“.
  Die Ri-Messung der ALC 5000/8500 ist laut Anleitung nie gegen Verpolung geschützt. ALM-Geräte: keine Angabe.
- Der Polungshinweis im Schnellstart richtet sich jetzt nach Gerät und Kanal: deutliche rote Warnung bei „nein“ und
  „unbekannt“, ein milderer grauer Hinweis (mit Quelle) nur bei einem belegten Verpolschutz. Ohne Gerät bleibt die
  bisherige Warnung.
- Treiber-Prüfsummen unverändert.

### Eigene, herstellerneutrale Programmnamen mit der Bezeichnung am Gerät

- Das Programm nennt die Programme der Ladegeräte einheitlich: Laden, Entladen, Entladen und laden, Kapazität messen,
  Auffrischen, Zyklen, Wartung, Formieren, Einlagern. Dazu steht, wie das Programm am Gerät heißt, z. B.
  „Kapazität messen (am Gerät: Refresh)“ beim SkyRC MC3000 oder „Auffrischen (am Gerät: Refresh)“ beim ALC 8500 –
  gleiche Gerätenamen bedeuten je Hersteller Verschiedenes. In der englischen Oberfläche steht der Zusatz nur, wo der
  Gerätename etwas anderes bedeutet; bloße deutsche Wörter für dasselbe Programm („Laden“, „Zyklus“) entfallen dort.
- Alle Treiber beschreiben je Programm die Bezeichnung am Gerät, kurz auf Deutsch und Englisch, was dieses Gerät tut,
  und – nur wo die Anleitung es belegt – was der am Ende angezeigte Wert bedeutet (`endwert`: eingeladen, entnommen
  oder keine Kapazität; z. B. zeigen die ALC-8xxx-Geräte nach „Test“ die eingeladene Menge). Fundstellen stehen im
  Treiber (`quelle`).
- Diese Angaben zählen nicht zur Treiber-Prüfsumme; die Prüfsummen aller vierzehn Treiber sind unverändert,
  Freigaben bleiben gültig.
- Anzeige: Programmauswahl der Kachel (kurzer Name, aufgeklappt mit Gerätebezeichnung, Beschreibung als Tooltip),
  Schnellstart, Ladelotse (auch „am Gerät einstellen“), Verlauf und Bericht, Geräteinfo der ALC-8xxx-Geräte, Webseite.
- Gespeichert wird weiter der bisherige Name; alte Einträge (auch „Entl./Laden“ und englische Namen) werden zugeordnet
  und mit dem neuen Namen angezeigt.
- Schnittstelle nur ergänzt: je Kanal `programm_schluessel`, `programm_neutral`, `programm_geraet`,
  `programm_anzeige`, `programm_beschreibung`, `programm_endwert`; bei Akku-Vorgängen `programm_schluessel` und
  `programm_neutral`; im Ladelotsen `programm_anzeige`. `programm` bleibt unverändert.
- Bedienungsanleitung (Abschnitt „Programmnamen“), „Schnittstellen und Treiber“ und Ladelexikon nachgezogen.
- ALM 7004: eigene Bezeichnungen aus seiner Anleitung („Testen“, „Warten“, „Regenerieren (Zyklen)“) und eigene
  Beschreibungen (z. B. „Warten“ entlädt wöchentlich ganz, nicht 20 % wie beim ALM 7010). ALM 7006 und ALM 9010 M
  heißen wie das ALM 7010 (Test, Wartung, Zyklen) und erben weiter. Dafür neu in Treiberdateien:
  `programme_ergaenzen = true` – ein Kind-Treiber ändert einzelne `[[programme]]`-Einträge der Basis (gleiches `app`)
  statt die ganze Liste zu ersetzen; Anzeigefelder werden dabei nie aus zwei Anleitungen gemischt. Prüfsummen
  unverändert.
- ALC 7000 Expert: Begründung im Treiber, warum bei „Test“ und „Zyklus“ der Endwert offen bleibt (Anleitung nennt die
  entnommene Kapazität nur beim Entladen).
- Meldungen und Logbuch nennen das Programm herstellerneutral mit der Bezeichnung am Gerät (z. B. „Kapazität messen
  (am Gerät: Refresh)“); in der englischen Oberfläche werden solche gespeicherten Einträge übersetzt. Die Kopfzeile
  der Meßdatei behält den bisherigen Namen.
- Akkuliste (Webseite): beim letzten Vorgang steht der neutrale Name. `GET /api/v1/akkus` liefert dazu
  `letztes_programm_schluessel` und `letztes_programm_neutral`; `letztes_programm` bleibt unverändert.
- MQTT vereinheitlicht: Im JSON je Kanal ist `programm` jetzt der herstellerneutrale Name (vorher der gespeicherte Name
  wie „Entl./Laden“), dazu dieselben Programmfelder wie bei `/api/v1/status`. Neue Topics `…/programm` (neutraler Name)
  und `…/programm_schluessel` (stabiler Schlüssel wie `test` – für Automationen gedacht); Home Assistant bekommt einen
  Sensor „Programm“. Die HTTP-Schnittstelle `/api/v1` bleibt unverändert.

### Etiketten: Drucker je Etikettenart, Wechselaufforderung, Tabelle je Bauform

- Neue Etiketten-Einstellungen (Knopf *Etiketten-Einstellungen …* im Etikettendialog, bisher „Vorhandene Etiketten“):
  Etikettenwahl *Alles auf eine Etikettenart* / *Zwei Etikettenarten (klein und groß)* / *Passend je Bauform
  (Tabelle)*, dazu je Drucker die eingelegten Rollen (Rolle 1, Rolle 2 für Twin-Drucker). Mehrere gleiche Drucker,
  z. B. je ein LabelWriter 320 pro Etikettenart, erscheinen als eigene Zeilen. Leer = Vorgabe der Druckwarteschlange.
- Druckdialog: *Automatisch je Etikettenart* – jedes Etikett geht an den Drucker mit der passenden Rolle, gemischte
  Aufträge werden je Drucker aufgeteilt; *Rollen …* ändert die eingelegten Rollen kurz.
- Paßt die eingelegte Rolle nicht: „Bitte Rolle X in Drucker Y einlegen (vermutlich eingelegt: Z)“ mit *Gewechselt*
  (Rolle wird gemerkt), *Ignorieren* (passend auf die eingelegte Rolle drucken) und *Abbrechen*. Unbekannte Rolle →
  keine Frage. Startwert der eingelegten Rolle: Vorgabe der CUPS-Warteschlange.
- Druck ohne Bediener (Dienst/Pi, ältere Apps): keine Rückfrage, Druck passend auf die eingelegte Rolle, Hinweis bei
  der Etikett-Warteschlange der Ladelotse-Seite.
- Tabelle je Bauform (*Anpassen …*): Etikett, Anbringung, Felder mit Häkchen und Reihenfolge, Code ja/nein, mit
  Vorschau in echter Größe. Felder, die nicht passen, erscheinen grau (auch im Etikettendialog), statt still
  wegzufallen.
- Ab Werk tragen kleine Etiketten (Dymo 11353 u. ä.) nur Code und Akkunummer: Code oben (etwa 8 mm), Nummer darunter
  (etwa 4 mm). Seite und Plätze der 11353 unverändert. Große Etiketten wie bisher.
- Bei der Rolle 11353 (für AAA/AAAA gedacht) erscheint der Hinweis „Code breiter als der halbe Durchmesser“ nicht mehr –
  Code und Nummer sind dort Absicht. Andere Rollen unverändert.
- Neuer Schalter *Akkunummer immer in Klarschrift drucken* (ab Werk an): die Nummer hat Vorrang vor allen anderen
  Feldern; der Code wird dafür verkleinert und nur weggelassen, wenn er sonst unlesbar wäre.
- Bestehende Einstellungen gelten weiter: „Immer diese verwenden“ wird zu „Alles auf eine Etikettenart“, eigene
  Felder bzw. QR-Code werden Vorgabe für alle Bauformen; ohne Einstellung bleibt es bei der eingelegten Rolle.
- Webseite: Druckerwahl mit *Automatisch je Etikettenart* und den eingelegten Rollen, dieselbe Rollenfrage wie im
  Programm; im Dienst auf der Einrichtungsseite (Schritt Drucker) die Etiketten-Einstellungen.
- Schnittstelle (zusätzlich, bestehende Felder und Pfade unverändert): `POST /api/v1/etikett` mit `"drucker": "auto"`,
  `"rueckfrage"` (409 `code: "rolle_wechseln"`, `rueckfragen`) und `"wechsel"`, Antwort mit `drucker_auftraege`,
  `abgebrochen`, `hinweise`; `GET /api/v1/drucker` mit `rollen`, `rollen_namen`, `automatisch`;
  `GET /api/v1/etikett/warteschlange` mit `hinweise`, neu `POST …/hinweise_leeren`; neu
  `GET/POST /api/v1/etikett/einstellungen` (ändern nur mit Recht „Einstellungen“).
- Twin-Drucker: das Fach (`InputSlot`) ist vorgesehen, aber noch ungeprüft.

### Etiketten-Hinweise erreichen den Bediener

- Zentrale Hinweisliste „Etiketten“: jeder Hinweis und jede Rückfrage aus dem Etikettendruck – Rolle wechseln, auf der
  eingelegten Rolle gedruckt, Hinweise der Anordnung („Reicht nicht ganz herum“ …), Druckfehler, Drucker nicht
  erreichbar, Auftrag hängt bzw. Drucker gestoppt laut CUPS – landet dort, egal ob am Rechner, auf der Webseite, über
  App/API oder ohne Bediener gedruckt wurde. Er bleibt sichtbar, bis er bestätigt bzw. die Rückfrage beantwortet ist;
  gespeichert im Datenordner (`etiketten_hinweise.json`), übersteht also einen Neustart. Gleiche offene Hinweise
  werden zusammengefaßt („2×“).
- Rückfragen können von jeder Oberfläche beantwortet werden (*Gewechselt* / *Ignorieren* / *Abbrechen*); danach läuft
  der wartende Druck weiter bzw. wird verworfen. Ein Druck läuft dabei nie doppelt.
- Programm: Knopf „Etiketten: N offen“ in der Statuszeile (rot bei Rückfragen und Fehlern) und *Akkus →
  Etiketten-Hinweise …*; kommt eine Rückfrage oder ein Fehler von außen, öffnet sich die Liste von selbst. Am Rechner
  gestellte Rollenfragen und Druckfehler stehen zusätzlich (erledigt) in der Liste.
- Webseite: Banner „Etiketten: N offen“ auf jeder Seite und neue, handytaugliche Seite `/etiketten` mit Liste und
  Knöpfen (auch für die Rolle „Einfach“). Neue Hinweise gehen zusätzlich über den Meldungsweg (Handy, Browser-Mitteilung).
- CUPS-Status nach dem Druck: ist ein Auftrag nach 90 s noch nicht fertig oder meldet der Drucker „angehalten“, gibt
  es den Hinweis „Drucker meldet …“ bzw. „möglicher Papierstau“.
- Schnittstelle (nur neue Pfade/Felder): `GET /api/v1/etikett/hinweise`, `POST /api/v1/etikett/hinweis_antwort`,
  `POST /api/v1/etikett/hinweise_bestaetigen`; `POST /api/v1/etikett` antwortet zusätzlich mit `hinweis_id` (409)
  bzw. `hinweis_ids` und nimmt `hinweis_id` an; `GET /api/v1/info` mit `etikett_hinweise`. Die Android-App zeigt die
  Liste mit der nächsten Fassung.

### Raspberry Pi: Stromversorgung und USB-Laufwerke sicher auswerfen

- **Stromversorgung**: Kachel „Raspberry Pi: Stromversorgung“ auf der Startseite der Webseite (im Desktop-Programm auf
  dem Pi in der Statuszeile) mit SoC-Temperatur und den Firmware-Meldungen aus `vcgencmd get_throttled` (ersatzweise
  sysfs bzw. hwmon `rpi_volt`): Unterspannung, Takt gedeckelt, gedrosselt, Temperaturgrenze – jetzt und seit Start.
  Höchstens alle 30 s gelesen. Bei Unterspannung deutlicher Hinweis „Netzteil/PoE-Versorgung zu schwach – USB-Geräte
  und Ladegeräte-Verbindung können ausfallen“; jeder Wechsel einmal im Programmprotokoll, Unterspannung zusätzlich als
  Mitteilung der Art „System“. Auf anderen Systemen erscheint nichts.
- **USB-Laufwerke sicher auswerfen** (Webseite mit Recht „Einstellungen“, Desktop-Programm auf dem Pi: Datei-Menü):
  nur USB-/Wechseldatenträger, nie das Systemlaufwerk; liegt der Datenordner darauf, „Datenordner liegt hier – erst
  umziehen“. Mit Rückfrage: `sync`, `udisksctl unmount` je Partition, `udisksctl power-off`; Ergebnis „kann jetzt
  abgezogen werden“ bzw. Fehler mit Grund („wird benutzt“, „keine Berechtigung“). Befehle ohne Shell, nur Geräte aus
  der selbst ermittelten Liste.
- **Neue Schnittstellenpfade** (bestehende unverändert): `GET /api/v1/system/pi`, `GET /api/v1/system/laufwerke`,
  `POST /api/v1/system/auswerfen`.
- **Pi-Paket**: polkit-Regel um drei udisks2-Aktionen für den Dienstbenutzer ergänzt (nur abziehbare Laufwerke);
  `udisks2` als vorgeschlagenes Paket.

### Handbuch-PDFs: Querverweise funktionieren beim Anwender

- Verweise zwischen den Handbüchern (Bedienungsanleitung, Einrichtung und Verwaltung, Schnittstellen und Treiber,
  Ladelexikon) zeigten im PDF als `file:///…` auf den Bau-Rechner – beim Anwender gingen sie ins Leere, und Benutzer-
  und Ordnername standen in der Datei. Jetzt springen sie relativ in das andere Handbuch-PDF derselben Sprache (wie im
  Programmpaket unter `Manual/` abgelegt), direkt zur Überschrift; Verweise innerhalb eines Handbuchs bleiben
  PDF-interne Sprünge, Webverweise bleiben Webverweise.
- Jede Überschrift ist im PDF als benanntes Ziel angelegt, damit auch Sprünge von außen ihr Ziel finden.
- Der PDF-Bau prüft jede Handbuch-PDF und die Kurzbeschreibung und scheitert bei `file://`-Verweisen, absoluten
  Pfaden (`/Users/…`, `C:\…`) oder fehlenden Sprungzielen (`werkzeuge/pdf_verweise.py`, braucht `qpdf`).
- Weitergabe-Kopien (Archiv/Webserver und GitHub-Release, je ein flacher Ordner) entstehen jetzt per Skript
  (`werkzeuge/pdf_weitergabe.sh`, `pdf_verweise.py --weitergabe`); darin zeigen Verweise in ein anderes Handbuch auf
  den Downloadbereich `https://www.telefonanleitungen.de/downloads/Verschiedenes/Mathias%20Akku-Werkzeug` statt ins
  Leere. Die Prüfung verlangt dort: kein relativer Sprung, kein `file://`, kein absoluter Pfad.

### Treiberformat: Frontplatte und Anzeige, Vertriebsnamen, Ausführungen, Firmware-Abdeckung, Bezugsquellen

- **Frontplatte mit Leuchten und Buchsen**: `leuchten` (Kennung, Aufdruck, Farbe, Form, Lage) und `buchsen` (Kennung,
  Kanal, Pol, Farbe, Lage) – damit kann der Lotse später auf die richtige Buchse und Polung zeigen. Kennungen nur
  ASCII-Kleinbuchstaben mit Ziffern und „_“, der echte Aufdruck frei in `aufdruck`; Bedienschritte nennen die Kennungen.
- **Schächte für Rundzellenlader** (`schaechte`: Kennung, Kanal, Schachtform wie rund_aa, 9v_block, flach,
  universal, Lage in mm, wahlweise Länge/Breite) statt Buchsen.
- **Neuer Abschnitt `[anzeige]`** zur Vorbereitung der Bildauswertung: Felder (Bedeutung aus festem Schlüsselsatz,
  Schrift 7-Segment/Punktraster/Text, Stellen, Einheiten, Lage als Anteil 0–1 der Anzeige), Marken (Kapseln und Symbole
  für Programm, Akkutyp …), Ansichten mit Erkennungsmerkmal und `gilt_wenn` mit Verweis auf eine Leuchte. Prüfbilder
  bleiben außerhalb der Treiberdateien.
- Ableger erben Frontplatte und Anzeige über `basiert_auf`; eine eigene Angabe ersetzt die geerbte als Ganzes, bei
  anderer Kanalzahl entfallen beide.
- **Klasse „Geräteeinstellung“**: Abgleich, Kanalwahl der Anzeige, Anzeige der Einstellungen und Einstellen der
  Lagerspannung gehören zum Vokabular, werden vom Lotsen aber nie verwendet.
- **Vertriebsnamen** (Name, Hersteller, Bestellnummer, Quelle), **Ausführungen** (mit Anbindung) und **Bezugsquellen**
  (nur heute erreichbare Hersteller-/Händler-Adressen mit Prüfdatum); in `[firmware]` dazu bekannte Stände mit Beleg,
  der vom Treiber abgedeckte Bereich und die am Gerät geprüften Stände. Anzeige im Fenster „Unterlagen und Artikel“ und
  auf der Webseite; Schnittstelle nur ergänzt (`geraeteinfo` bei `/api/v1/unterlagen`).
- **Warnhinweis bei nicht abgedeckter Firmware** im Gerätekopf, auf der Webseite und in der Schnittstelle
  (`firmware_abdeckung`) – nur ein Hinweis, gesperrt wird nichts.
- Funktionen wahlweise mit `ab_firmware`: nur verfügbar, wenn das Gerät eine passende Firmware gemeldet hat (sonst
  bietet der Lotse sie nicht an); Maintain und Lagerspannung beim ALC 8500-2, Voltcraft und robbe ab 2.08. `[firmware]`
  mit `eignung` (Freitext) und `oem_annahme` (robbe: ELV-Firmware 2.08 vermutlich passend, Gleichheit angenommen –
  Hinweis, keine Update-Empfehlung). Bezugsquellen mit `dateityp`; neues Entwicklerwerkzeug
  `werkzeuge/bezugsquellen_pruefen.py` prüft nach Inhalt statt nur nach HTTP-Status.
- **ALC 7000 Expert 422-51 ohne RS-232**: eigene Gerätebeschreibung ohne Protokoll (`alc7000-422-51`), bei den eigenen
  Geräten der Handeingabe wählbar.
- Daten übernommen: Frontplatte, Anzeige, Vertriebsnamen und Firmware für ALC 7000 und ALC 8500-2 (Voltcraft und robbe
  erben Frontplatte, Anzeige und Firmware; Gehäuse gleich), Bedienschritte mit ASCII-Kennungen, Bezugsquellen für
  ALC 8500-2 und Voltcraft. Alle neuen Abschnitte zählen nicht zur Treiber-Prüfsumme; die Prüfsummen der 14 Treiber
  sind unverändert.

### Korrekturen aus den Belegen (nach der Testfassung)

- ALC 1000/1010/2000 Expert: Der 9-V-Block hat eigene Kontakte und ist Kanal 5 (beim ALC 2000 auch Kanal 10); Kanal 3
  und 8 sind normale Rundzellenschächte. Beim ALC 1000 Expert ist die Anordnung jetzt durch ein Farbfoto belegt.
- Powerex MH-C9000 „Cycle“: Endwert „entladen“ (entnommene Kapazität des letzten Zyklus laut Maha-Anleitung, Maha-FAQ
  und Testbericht; die deutsche Anleitung ist hier sehr wahrscheinlich falsch übersetzt).
- ALC 8500-2 und Voltcraft: „Maintain“ ist über die Schnittstelle startbar (nicht mehr „nur am Gerät“); nur das
  Einstellen der Lagerspannung geht offiziell nur am Gerät und bleibt gesperrt. „Resume?“-Werte nur am Gerät.
- Opus BT-C3100: Gerätename „Discharge Refresh“; Endwert von „Charge Test“ bleibt offen.
- ALM 7004: Anzeige „Zyklen (am Gerät: Regenerieren)“ statt doppelter Bezeichnung.
- Hauptfenster: Lange neutrale Programmnamen („Entladen und laden“) schoben die Spalten „Eingestellt“/„Gemessen“
  untereinander (Knöpfe unter dem Fensterrand) und wurden vorn abgeschnitten. Das Kanalfeld zeigt jetzt einen Kurznamen
  („Entl./Laden“), den vollen Namen im Tooltip; zu lange Texte werden am Ende mit „…“ gekürzt, die Breite bleibt wie in
  0.9.3.1.

### Geräteaufnahme, zweite Runde

- **Neue Geräte ohne Schnittstelle** (nur Handeingabe): ELV GZM 500 (Akku-Monitor), ELV PB 500 (Zustand eines
  Bleiakkus in Prozent, neue Meßfunktion „Zustand anzeigen“) und Dlyfull T5, auch verkauft als ELV ML10000 (144246) und
  bei Conrad (2250367) – mit Hinweis, daß der angezeigte Innenwiderstand unbrauchbar ist und die Kapazität vom Schacht
  abhängt. Das ALC 9000 ist vollständig neu beschrieben, mit Gesamtübersicht und Kanalfenster; der Endwert von
  „Entladen & Laden“ und „Kapazitäts-Test“ bleibt offen, weil das Heft ihn nicht nennt.
- **Frontplatte und Anzeige** für fast alle Geräte: ALC 1000/1010/2000 Expert, ALC 3000, 5000, 8000, 8500, 9000,
  ALM 7004/7006/7010/9010, RIM 1000, Lii-500, S4 Plus, Opus BT-C3100, SkyRC MC3000 und Powerex MH-C9000. Voltcraft und
  robbe erben die Zeichnung des ALC 8500-2, der MH-C9000PRO nicht (seine Front ist nicht belegt).
- **Vertriebsnamen und Bezugsquellen** für alle diese Geräte; die Bezugsquellen sind neu geprüft (jede Datei ganz
  geladen und angesehen) und ersetzen die Liste vom 26.12. Firmware-Stand 2.04 des ALC 8500-2 aus einem Nutzerbericht
  ergänzt; beim robbe-Gerät ist 2.08 als „vermutlich passend“ vermerkt (Gleichheit angenommen, keine Empfehlung).
- **Rückfragen geklärt:** Verpolschutz jetzt mit Quelle belegt bei Dlyfull T5 und PB 500. PB 500: rote Leuchte in der
  Zeichnung, Hinweis auf den versenkten Taster (mit einem Stift drücken); der eingebaute Fühler mißt nur die Umgebung,
  daher „Temperaturfühler fehlt“. ALC 9000: Fühlerbuchsen je Kanal belegt, der Fühler selbst ist Zubehör – das Merkmal
  bleibt vorsichtig „unbekannt“, jetzt mit Quelle; Buchsenfarben belegt. Lii-500: Ri und Spannung mit einem Druck auf
  die Schachttaste (alle Werte stehen zugleich in der Anzeige). XTAR VC8: Grenzen für Schacht 5–8 ergänzt (nur laden).
  MH-C9000: Anzeigefeld CYL als Zyklenzahl.
- ALC 7000: Die Ausführung 443-95 hat RS-232; nur 422-51 ist ohne.
- „Abgleich“ als Geräteeinstellung auch bei Voltcraft ALC 8500 und robbe ALC 8500-2 (robbe: Gleichheit angenommen).
- Treiberformat: `kanal` an Anzeigefeldern, `zeilen` und `erkennung_kopf` in Ansichten, Kanalnummer als Wert einer
  Marke, `frontplatte_erben = false`. Tastennamen in allen Bedienschritten als ASCII-Kennung der Zeichnung. Die
  Prüfsummen der 14 Treiber mit Protokoll sind unverändert.

### Sicherheitssperre für die LowBat-Grenze (ALC 3000 und ALC 5000)

- Die LowBat-Grenze (Mindest-Eingangsspannung der speisenden Kfz-Batterie) ist nur noch änderbar, wenn das Gerät einen
  Rohwert von 100 bis 122 meldet (10,0–12,2 V). Ein fremder Mitschnitt eines ALC 8500-2 zeigte dort 11000; wäre der
  Teiler falsch, hätte „12,0 V“ den Batterieschutz abgeschaltet. Meldet das Gerät etwas anderes oder ist noch nichts
  gelesen, bleibt das Feld gesperrt, ein Hinweis nennt den Rohwert, und der Wert wird unverändert zurückgeschrieben –
  im Parameterdialog, bei der Wiederherstellung einer Gerätesicherung und in jedem anderen Schreibweg.
- Treiberformat: neues Feldattribut `schreibbar_wenn_roh = [von, bis]`; die Treiberprüfung lehnt unsinnige Angaben ab.
  Die Treiber-Prüfsummen von ALC 3000 und ALC 5000 ändern sich dadurch (Freigaben dieser Treiber neu bestätigen).

### Sicherheitsfehler: abgefallene Temperaturfühler

- Fiel ein externer Temperaturfühler ab (DS18B20 abgezogen, Lesefehler, TEMPer weg, MQTT-Fühler verstummt), blieb sein
  letzter Wert für immer stehen: Anzeige, `GET /api/v1/fuehler` und die Meßdatei („Temperatur … Fühler …“) zeigten eine
  falsche Temperatur, ohne Meldung. Jetzt gilt ein Wert als veraltet, wenn er älter als zwei Abfragetakte ist
  (60 Sekunden), bei MQTT-Fühlern älter als 5 Minuten (sie senden meist nur bei Änderung; einstellbar als
  `[fuehler] mqtt_veraltet_s`). Ein veralteter Fühler liefert keine Temperatur mehr in die Meßdatei, „Zuletzt
  gelesen“ und die Auswertung-Webseite zeigen „fehlt seit …“, und es kommt einmal eine Meldung „Warnung“ (mit
  zugeordnetem Kanal); liefert er wieder Werte, folgt eine Entwarnung, ebenfalls als Meldung „Warnung“ (erreicht
  dieselben Empfänger). Gemeldet werden alle bisher gesehenen Fühler, auch nicht zugeordnete. Die Prüfung läuft auch
  bei reiner MQTT-Einrichtung.
- MQTT-Fühler: Gespeicherte (retained) Werte, die der Broker nach jedem Verbinden und beim Programmstart erneut
  schickt, gelten nicht als aktuell. Sie erscheinen höchstens als `zuletzt_c`, heben „fehlt“ nicht auf und kommen
  nicht in die Meßdatei; erst ein laufend gesendeter Wert zählt. Sonst wäre ein toter Fühler mit retain nach jeder
  Neuverbindung wieder für 5 Minuten „frisch“ gewesen.
- Browser-Mitteilungen: Meldungen werden nur noch zusammengefaßt, wenn sie gleich lauten oder derselbe
  Kanal-Übergang doppelt gemeldet wird (etwa „fertig“ mit und ohne mAh); Warnungen mit anderem Text nie. Bisher
  galten alle Fühlermeldungen eines Geräts binnen 20 Sekunden als eine: Zwei gleichzeitig ausfallende Fühler ergaben
  nur eine Mitteilung, und eine Übertemperatur-Warnung oder Entwarnung kurz nach einem Fühlerausfall am selben Gerät
  erschien nicht. MQTT, Webhook und AGFEO waren nicht betroffen.
- Schnittstelle: `GET /api/v1/fuehler` nennt je Fühler zusätzlich `fehlt` (true/false) und `zuletzt_c` (letzter
  gelesener Wert); bei `fehlt = true` ist `temperatur_c` null, so daß ältere Auswertungen keinen veralteten Wert für
  aktuell halten.

### Korrekturen aus dem Bedientest am Mac

- Schnellstart und Akkuverwaltung zeigen Zahlen mit dem Dezimalzeichen der Sprache („2,600 Ah“ statt „2.600 Ah“) und
  „1 Zelle“ / „4 Zellen“ statt „Zelle(n)“.
- Handeingabe: der mehrzeilige Erklärtext unter Gerät und Programm wächst mit (war oben und unten abgeschnitten); das
  Feld „Schacht/Kanal“ ist breit genug für zweistellige Kanäle (bis 32); die Geräteauswahl ist alphabetisch
  („anderes Meßgerät“ bleibt oben, ebenso in der Webseite/Schnittstelle) und nennt den Hersteller nicht mehr doppelt
  („Voltcraft ALC 8500 Expert (Conrad 200850)“, „robbe ALC 8500-2 Expert“).
- Fenster, die über den Bildschirmrand ragen, werden beim Öffnen hineingeschoben; der Schnittstellen-Dialog rollt
  seinen Inhalt, Speichern und Schließen bleiben erreichbar.
- Treibertest: Titel ohne doppelten Namen, „1 Kanal“ / „4 Kanäle“, Spalte „Rohdaten“ begrenzt (voller Inhalt im
  Tooltip), Spalte „Quellen“ breiter und umbrochen, der Mitschnitt füllt sich nach jedem Lesebefehl und erklärt sich,
  solange er leer ist; die Rückfrage „Bericht speichern?“ erscheint am Treibertest statt losgelöst.
- Treibertest: Nach dem Schließen blieben Datenmonitor und Rohdaten-Log (`ALC7000-rohdaten.log`) beim ALC 7000 leer
  („[tx  | rx ]“), auch schon während des Tests. Der Mitschnitt des Treibertests reicht die Rohdaten jetzt an die
  Schnittstelle durch und wird beim Schließen entfernt; er wächst nicht mehr unbegrenzt (höchstens 20 000 Einträge).
- Handbücher und Hilfe: das Stand-Datum wird beim Bau zusammen mit der Fassung gesetzt.
- Etiketten-Hinweise: „Alle Hinweise bestätigen“ ist nur aktiv, wenn es offene Hinweise gibt; die Liste folgt
  Bestätigungen von Webseite oder Handy.
- Innenwiderstand von Hand (Programm und Webseite): als Meßgerät stehen nur noch Geräte zur Wahl, deren Treiber eine
  Ri-Messung hat, dazu „anderes Meßgerät“; der Dlyfull T5 / ELV ML10000 fällt damit heraus (Ri-Anzeige laut Test
  unbrauchbar).
- Ansprache: Programm, Webseite, App und Handbücher siezen nicht mehr; die Texte sind neutral formuliert oder sagen
  „Du“ (z. B. Spalte „Deine Antwort“ im Treibertest).
- Temperaturen und weitere Zahlen mit dem Dezimalzeichen der Sprache: Fühlerwerte im Schnittstellen-Dialog
  („21,5 °C“), Pi-Temperatur in Kachel und Statuszeile, Ströme im Treiberassistenten und in den Meldungen zur
  Strombegrenzung, Kapazität im Akkutyp-Menü des Kanals, Paketgröße beim Pi-Update auf der Webseite. Meßdateien, Exporte
  und Schnittstellen behalten den Punkt.

### Dokumentation

- Handbücher, Kurzbeschreibung und README auf Stand 0.9.4: Die Bedienungsanleitung beschreibt die alphabetische
  Geräteauswahl der Handeingabe, die Ri-Meßgeräteauswahl, Funktionen „nur am Gerät“ bzw. „ab Firmware“, Kurznamen der
  Programme im Kanalfeld, die Firmware-Abdeckung im Fenster „Unterlagen und Artikel“ und das Dezimalzeichen der
  Sprache; „Schnittstellen und Treiber“ den Aufbau von `[merkmale]`, `merkmale` in `GET /api/v1/status`, die Pfade
  `system/pi`, `system/laufwerke`, `system/auswerfen` und die LowBat-Sperre bei den Sicherheitsregeln.
- Treiberbeschreibung vollständig: jedes Feld der mitgelieferten Treiberdateien steht in „Schnittstellen und Treiber“,
  darunter der neue Abschnitt 18.15 `[firmware]` (Firmware-Hinweis) und die bisher fehlenden Felder der Familien
  `elv-alm` und `skyrc-mc3000`; Felder ohne Programmwirkung sind als „nur Daten“ gekennzeichnet.
- Die Kurzbeschreibung trägt Fassung und Stand jetzt wie die Handbücher in `<span class="fassung">`/`<span
  class="stand">`; `werkzeuge/handbuch_fassung.py` setzt und prüft sie mit, `werkzeuge/kurzbeschreibung_pdf.sh` setzt
  sie beim Bau.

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
