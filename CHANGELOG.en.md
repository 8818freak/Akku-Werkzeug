# Mathias Akku-Werkzeug (Mathias' battery tool) – Changes · Ver. 0.9.4 · as of 31.12.2026

[Deutsch](CHANGELOG.md)

## 0.9.4 – 01.01.2027

### Manual entry: process and internal resistance by hand

- **Enter a process by hand** (battery list → “By hand …”, interface `/api/v1/hand/vorgang`): for chargers without a
  usable interface. Battery, device, slot (optional), program (neutral name plus the name on the device), start/end,
  charged or discharged amount in mAh with the meaning of the end value according to the manual, voltage/current
  (optional), remark. Origin “by hand”, clearly marked in the history; plausibility notes before saving. Only a
  discharge of a full battery counts as capacity for ageing, health and pairing.
- **Internal resistance by hand (four-wire)** (battery list → “Measure Ri …”, `/api/v1/hand/ri`): mΩ with one decimal,
  pulse current, state of charge (full/half/empty/unknown), temperature, remark; any number per battery. Kept strictly
  apart from the estimates from current steps: own series in the history, own reason in ageing and retirement,
  selectable source for pairing; a rise is only compared at the same state of charge. Clear warning as long as no
  reverse-polarity protection of the Ri sockets is documented for the meter. The Ri field of the first check-in now
  creates such a reading (one decimal); old values stay readable.
- **Device descriptions without protocol** (`protokoll = "keine"`): ALC 9000, LiitoKala Lii-500, Vapcell S4 Plus,
  Powerex MH-C9000 and MH-C9000PRO, XTAR VC8, Opus BT-C3100 – with programs, names on the device, meaning of the end
  value and sources. They only serve the manual entry and the pilot; command sets are forbidden in them.
- **New features**: `pc_schnittstelle`, `anbindung` (new feature type “auswahl”: none/read only/control),
  `temperaturfuehler` (per channel) and `verpolschutz_ri` – “no” for ALC 5000, ALC 8500, ALC 8500-2 and the robbe and
  Voltcraft versions according to their manuals. Features still do not count towards the driver checksum; the
  checksums of the 14 drivers are unchanged.
- **Charging pilot for devices without control** (“Device without control …”, `/api/v1/hand/lotse`): “Set on the
  device: …” with currents within the device limits and the expected duration; “Process started on the device” notes
  the process, optionally with a reminder at the expected end; “Enter result” opens the manual entry pre-filled. The
  suggestion clearly states “Not monitored: the device protects itself, the program does not.” and advises preparing
  all settings before inserting the battery, because some devices start by themselves shortly after insertion.
- **Functions and front panel in the driver format** (data only): `[[funktionen]]` describes every device function
  (programs and measuring functions such as Ri, voltage, temperature, load test) with device name, parameters
  (range/step/values), chemistries, slots, end value and operating steps (key, count, display); unknown keys can only be
  chosen by hand, the pilot ignores them. `[frontplatte]` with housing (also as an SVG outline), display and keys
  (rectangle/circle/path, rotation), source and licence required. Drawing follows later.
- The pilot without control only plans with own devices (“My devices without interface …”, `/api/v1/hand/eigene`),
  searches functions across devices (`/api/v1/hand/funktion`) and points to an own controllable device that can do
  the same.
- Without a documented temperature sensor the features state: over-temperature limit on the device not effective.
- Database: new tables `ri_messungen` and `hand_offen`, new columns in `vorgaenge` (origin, driver, device program, end
  value, from full, end voltage, current, remark). Upgrade with backup in one transaction; existing processes stay
  unchanged (origin “device”). Guest batteries, renumbering, deleting and the import “add” carry the Ri readings.
- Interface: only new paths under `/api/v1/hand/…`; `lotse/erstaufnahme` additionally returns `ri_vorgang`.
- **Web interface for manual entry** (battery page, card “By hand”, only with the right “edit batteries”, not for the
  role “Simple”): “Enter by hand” (check first, confirm the notes in a box, then save), “Measure Ri” with a clear red
  warning without documented reverse-polarity protection, list of Ri readings with delete (question), open manual runs
  with “Enter result”/“Discard” and the pilot without control (“Set on the device: …”). Phone-friendly, light/dark like
  the other pages. After scanning, the charging pilot page links to it when own devices without interface are entered.

### Device survey: driver functions, ten new devices without interface

- **Device functions in the drivers** (`[[funktionen]]`): ALC 3000, 5000, 7000, 8000, 8500, 8500-2, robbe ALC 8500-2,
  Voltcraft ALC 8500, ALM 7004, ALM 7010, ALM 9010 M and SkyRC MC3000 now list their functions beyond the programs (forming and
  cycle with setting ranges, Ri measurement, stored capacities, lead battery activator, storage from firmware 2.08) with
  source and key steps. The driver checksums stay the same: `[[funktionen]]` and `[frontplatte]`, like `[merkmale]`, do
  not count – they contain no commands.
- **“On the device only”** (`nur_am_geraet = true`): for such functions the pilot offers manual entry only, also on
  controllable devices. Set for the Ri measurement of the ALC 8500 family and the ALC 5000, for “Maintain” of the ALC
  8500-2/Voltcraft and for “Batt IR” of the MC3000 (no interface command triggers it; only the Ri value from the program
  start is readable), likewise for the stored discharge capacities of the ALM 7004, 7010 and 9010 M (reading them via
  the interface is not documented).
- **New function keys** `aktivator`, `tiefentladene_wecken`, `schonladung` with neutral names (DE/EN), new parameter
  kinds `anzahl` and `prozent`; `auswahl` requires a list of values.
- **Up to 32 channels** per driver file (before: 8).
- **Limits per slot and form factor** (`bauform` in the `grenzen` entry, e.g. 9 V block with 20 mA charge/60 mA
  discharge in the middle slot of the ALC 1000/1010 Expert, slots 3 and 8 of the ALC 2000 Expert). Pilot and manual
  entry respect them; with an unknown form factor the smaller value applies.
- **Limits per chemistry** (`chemie` in the `grenzen` entry, e.g. Opus BT-C3100: NiCd/NiMH discharge up to 0.7 A only).
  Pilot and manual entry respect them; with an unknown chemistry the smaller value applies.
- **Pure measuring and discharge devices** without protocol: current 0 = “cannot do this”, allowed without programs if
  functions are described.
- **Ten new device descriptions without interface** (manual entry only, from manuals and ELVjournal, not checked on the
  device): ELV ALC 100, ALC 1000 Expert, ALC 1010 Expert, ALC 2000 Expert (10 slots), ALM 7000, ALM 7002, ALM 7003,
  PML 9000, Akku-Kapazitäts-Meßgerät (capacity meter), RIM 1000.
- **Corrections from evidence:** Opus BT-C3100 complete from manual V2.2 (battery types, limits per slot, Discharge,
  Test, Quick Test as Ri measurement on the device only); “Refresh” is refreshing (3 × discharge and charge), end value
  of Refresh and Test open because the sources contradict each other; ALC 100, ALC 1000/1010/2000 Expert and ALM 7003:
  PC interface “unknown” instead of “no” (not expressly denied); Vapcell S4 Plus has a temperature sensor per slot; XTAR VC8 shows the internal resistance (IR);
  Powerex MH-C9000 “Cycle”: end value open because the German and English manuals contradict each other (until a
  device test).

### Feature catalogue (basis for reverse-polarity protection per device and own program names)

- New central list of all device features (`src/pyalc7t/merkmale.py`): per feature type and allowed values
  (yes/no/unknown), display text in German and English, a “safety-relevant” flag and the cautious value the program
  acts on when a value is “unknown”. New feature = catalogue entry + texts + values in the driver.
- Every driver file has a section `[merkmale]` (per feature `wert`, `quelle`, `seite`, optionally per channel
  `kanaele`); missing features count as “unknown”, child drivers (`basiert_auf`) inherit the features and replace the
  whole entry per feature.
- The checker reports unknown features, invalid values, unknown fields, wrong channels and a safety-relevant “yes”
  without a source. Such entries count as “unknown”, the driver stays usable (message in the program log).
- First feature: **reverse-polarity protection** – documented per device from the manuals (see below); “unknown” acts as
  “no”. Also “shared output stage”, derived from the existing device description (no
  change in behaviour).
- The `[merkmale]` section is not part of the driver checksum: releases of unverified drivers stay valid.
- Interface: `GET /api/v1/status` additionally returns `merkmale` per device (name and value in the caller's language);
  existing fields unchanged.
- Gap list per device: `werkzeuge/merkmale_pruefen.py`.

### Reverse-polarity protection documented per device, device-dependent warning

- The manuals of all devices were checked for reverse-polarity protection and the findings (document and page) were
  entered in the drivers. Documented as unprotected: ALC 7000 Expert (channels 1 and 2; a reversed battery destroys
  the channel at once) and SkyRC MC3000. ELV's ALC 3000, 5000, 8000 and 8500 (also robbe and Voltcraft) do name a
  "reverse-polarity protection", but it is only a fuse that "usually" blows and has to be replaced; according to an ELV
  FAQ even the shunt can be destroyed. They therefore stay cautiously "unknown". According to the manuals the Ri
  measurement of the ALC 5000/8500 is never protected. ALM devices: no statement.
- The polarity note in Quick start now depends on device and channel: a clear red warning for "no" and "unknown", a
  milder grey note (with source) only for documented protection. Without a device the previous warning remains.
- Driver checksums unchanged.

### Own, manufacturer-neutral program names with the name on the device

- The program names the chargers' programs uniformly: Charge, Discharge, Discharge and charge, Measure capacity,
  Refresh, Cycles, Maintenance, Forming, Storage. It adds what the program is called on the device, e.g.
  “Measure capacity (on the device: Refresh)” on the SkyRC MC3000 – equal device names mean different things per
  manufacturer. In English the addition is only shown where the device's name means something else; mere German words
  for the same program (“Laden”, “Zyklus”) are left out.
- All drivers describe per program the name on the device, briefly in German and English what this device does, and –
  only where the manual documents it – what the value shown at the end means (`endwert`: charged, taken out or no
  capacity; e.g. the ALC 8xxx devices show the amount charged after “Test”). Sources are in the driver (`quelle`).
- These entries are not part of the driver checksum; the checksums of all fourteen drivers are unchanged, releases stay
  valid.
- Shown in: program selection of the tile (short name, opened with the device name, description as tooltip), quick
  start, charging pilot (also “set on the device”), history and report, device info of the ALC 8xxx devices, web page.
- The previous name is still what is stored; old entries (also “Entl./Laden” and English names) are mapped and shown
  with the new name.
- Interface only extended: per channel `programm_schluessel`, `programm_neutral`, `programm_geraet`,
  `programm_anzeige`, `programm_beschreibung`, `programm_endwert`; for battery processes `programm_schluessel` and
  `programm_neutral`; in the charging pilot `programm_anzeige`. `programm` stays unchanged.
- User manual (section “Program names”), “Interfaces and drivers” and the charging lexicon updated.
- ALM 7004: own names from its manual (“Testen”, “Warten”, “Regenerieren (Zyklen)”) and own descriptions (e.g.
  “Warten” fully discharges weekly, not 20 % as on the ALM 7010). ALM 7006 and ALM 9010 M use the ALM 7010 names
  (Test, Wartung, Zyklen) and keep inheriting. New in driver files for this: `programme_ergaenzen = true` – a child
  driver changes single `[[programme]]` entries of its base (same `app`) instead of replacing the whole list; display
  fields are never mixed from two manuals. Checksums unchanged.
- ALC 7000 Expert: the driver explains why the end value of “Test” and “Zyklus” stays open (the manual names the
  capacity taken out only for discharging).
- Messages and the log name the program neutrally with the device's name (e.g. “Kapazität messen (am Gerät:
  Refresh)”); in the English interface such stored entries are translated. The header line of the measurement file
  keeps the previous name.
- Battery list (web page): the last process shows the neutral name. `GET /api/v1/akkus` adds
  `letztes_programm_schluessel` and `letztes_programm_neutral`; `letztes_programm` stays unchanged.
- MQTT unified: in the JSON per channel `programm` is now the manufacturer-neutral name (before: the stored name such
  as “Entl./Laden”), plus the same program fields as in `/api/v1/status`. New topics `…/programm` (neutral name) and
  `…/programm_schluessel` (stable key such as `test` – meant for automations); Home Assistant gets a sensor
  “Programm”. The HTTP interface `/api/v1` stays unchanged.

### Labels: printer per label type, roll change request, table per form factor

- New label settings (button *Label settings …* in the label dialog, formerly “Available labels”): label choice
  *Everything on one label type* / *Two label types (small and large)* / *Matching per form factor (table)*, plus the
  loaded rolls per printer (roll 1, roll 2 for twin printers). Several identical printers, e.g. one LabelWriter 320 per
  label type, appear as rows of their own. Empty = default of the print queue.
- Print dialog: *Automatic per label type* – every label goes to the printer holding the matching roll, mixed jobs are
  split per printer; *Rolls …* changes the loaded rolls quickly.
- If the loaded roll does not match: “Please load roll X into printer Y (probably loaded: Z)” with *Changed* (the roll
  is remembered), *Ignore* (print to fit the loaded roll) and *Cancel*. Unknown roll → no question. Start value of the
  loaded roll: the default of the CUPS queue.
- Unattended printing (service/Pi, older apps): no question, printed to fit the loaded roll, a note at the label queue
  of the charging pilot page.
- Table per form factor (*Customise …*): label, attachment, fields with tick boxes and order, code yes/no, with a
  real-size preview. Fields that do not fit are shown grey (also in the label dialog) instead of being dropped
  silently.
- By default small labels (Dymo 11353 and similar) carry only code and battery number: code on top (about 8 mm), number
  below (about 4 mm). Page and slots of the 11353 unchanged. Large labels as before.
- With the 11353 roll (meant for AAA/AAAA) the note “code wider than half the diameter” no longer appears – code and
  number are intended there. Other rolls unchanged.
- New switch *Always print the battery number in plain text* (on by default): the number wins over all other fields;
  the code is shrunk for it and only left out if it would otherwise be unreadable.
- Existing settings stay valid: “Always use this one” becomes “Everything on one label type”, own fields or QR code
  become the default for all form factors; without a setting the loaded roll is used as before.
- Web page: printer choice with *Automatic per label type* and the loaded rolls, the same roll question as in the
  program; in the service the label settings on the setup page (step printer).
- Interface (additional, existing fields and paths unchanged): `POST /api/v1/etikett` with `"drucker": "auto"`,
  `"rueckfrage"` (409 `code: "rolle_wechseln"`, `rueckfragen`) and `"wechsel"`, answer with `drucker_auftraege`,
  `abgebrochen`, `hinweise`; `GET /api/v1/drucker` with `rollen`, `rollen_namen`, `automatisch`;
  `GET /api/v1/etikett/warteschlange` with `hinweise`, new `POST …/hinweise_leeren`; new
  `GET/POST /api/v1/etikett/einstellungen` (changing only with the permission “settings”).
- Twin printers: the input slot (`InputSlot`) is provided for but still untested.

### Label notes reach the operator

- Central note list “labels”: every note and every question from label printing – change roll, printed on the loaded
  roll, layout notes (“does not quite go round” …), print errors, printer not reachable, job stuck or printer stopped
  according to CUPS – ends up there, whether printing was started on the computer, on the web page, via app/API or
  unattended. It stays visible until it is acknowledged or the question is answered; stored in the data folder
  (`etiketten_hinweise.json`), so it survives a restart. Identical open notes are merged (“2×”).
- Questions can be answered from any interface (*Changed* / *Ignore* / *Cancel*); the waiting print then continues
  or is dropped. A print never runs twice.
- Program: button “Labels: N open” in the status bar (red for questions and errors) and *Batteries → Label notes …*;
  when a question or an error comes from outside, the list opens by itself. Roll questions asked and print errors
  shown on the computer are listed as well (done).
- Web page: banner “Labels: N open” on every page and a new phone-friendly page `/etiketten` with list and buttons
  (also for the role “Simple”). New notes also go through the notification path (phone, browser notification).
- CUPS state after printing: if a job is still not finished after 90 s or the printer reports “stopped”, there is the
  note “printer reports …” or “possible paper jam”.
- Interface (new paths/fields only): `GET /api/v1/etikett/hinweise`, `POST /api/v1/etikett/hinweis_antwort`,
  `POST /api/v1/etikett/hinweise_bestaetigen`; `POST /api/v1/etikett` additionally answers with `hinweis_id` (409) or
  `hinweis_ids` and accepts `hinweis_id`; `GET /api/v1/info` with `etikett_hinweise`. The Android app shows the list
  with its next version.

### Raspberry Pi: power supply and safely ejecting USB drives

- **Power supply**: tile “Raspberry Pi: power supply” on the start page of the web page (in the desktop program on the
  Pi in the status bar) with SoC temperature and the firmware reports from `vcgencmd get_throttled` (alternatively
  sysfs or hwmon `rpi_volt`): under-voltage, frequency capped, throttled, temperature limit – now and since boot. Read
  at most every 30 s. With under-voltage a clear note “power supply/PoE too weak – USB devices and the charger
  connection may fail”; every change written once to the program log, under-voltage additionally as a notification of
  kind “system”. Nothing appears on other systems.
- **Safely eject USB drives** (web page with the “settings” permission, desktop program on the Pi: File menu): only
  USB/removable drives, never the system drive; if the data folder is on it, “move it first”. With confirmation:
  `sync`, `udisksctl unmount` per partition, `udisksctl power-off`; result “can be unplugged now” or an error with the
  reason (“in use”, “not authorised”). Commands without a shell, only devices from the self-determined list.
- **New interface paths** (existing ones unchanged): `GET /api/v1/system/pi`, `GET /api/v1/system/laufwerke`,
  `POST /api/v1/system/auswerfen`.
- **Pi package**: polkit rule extended by three udisks2 actions for the service user (removable drives only);
  `udisks2` as a suggested package.

### Manual PDFs: cross references work for users

- Links between the manuals (operating instructions, setup and administration, interfaces and drivers, charging
  lexicon) pointed to the build machine as `file:///…` in the PDF – for users they led nowhere, and user and folder
  names were in the file. Now they jump relatively into the other manual PDF of the same language (as stored in the
  program package under `Manual/`), straight to the heading; links within a manual stay PDF-internal jumps, web links
  stay web links.
- Every heading is a named destination in the PDF, so jumps from outside find their target too.
- The PDF build checks every manual PDF and the short description and fails on `file://` links, absolute paths
  (`/Users/…`, `C:\…`) or missing destinations (`werkzeuge/pdf_verweise.py`, needs `qpdf`).
- Hand-out copies (archive/web server and GitHub release, each a flat folder) are now made by script
  (`werkzeuge/pdf_weitergabe.sh`, `pdf_verweise.py --weitergabe`); in them, links into another manual point to the
  download area `https://www.telefonanleitungen.de/downloads/Verschiedenes/Mathias%20Akku-Werkzeug` instead of
  nowhere. The check requires there: no relative jump, no `file://`, no absolute path.

### Driver format: front panel and display, sales names, versions, firmware coverage, sources

- **Front panel with LEDs and sockets**: `leuchten` (identifier, printing, colour, shape, position) and `buchsen`
  (identifier, channel, pole, colour, position) – so the pilot can later point at the right socket and polarity.
  Identifiers ASCII lower case with digits and "_" only, the real printing freely in `aufdruck`; key steps name the
  identifiers.
- **Slots for round-cell chargers** (`schaechte`: identifier, channel, slot form such as rund_aa, 9v_block,
  flach, universal, position in mm, optional length/width) instead of sockets.
- **New section `[anzeige]`** preparing the evaluation of display photos: fields (meaning from a fixed key set, font
  7-segment/dot matrix/text, digits, units, position as a share 0–1 of the display), marks (capsules and symbols for
  program, battery type …), views with a recognition feature and `gilt_wenn` referring to an LED. Test photos stay
  outside the driver files.
- Rebranded devices inherit front panel and display via `basiert_auf`; an own entry replaces the inherited one as a
  whole, with a different channel count both are dropped.
- **Class "device setting"**: calibration, choosing the display channel, showing the settings and setting the storage
  voltage are part of the vocabulary but are never used by the pilot.
- **Sales names** (name, manufacturer, order number, source), **versions** (with connection) and **sources** (only
  manufacturer/dealer addresses reachable today, with check date); in `[firmware]` also the known versions with
  evidence, the range covered by the driver and the versions checked on a device. Shown in the window "Documents and
  articles" and on the web page; interface added only (`geraeteinfo` in `/api/v1/unterlagen`).
- **Warning for firmware not covered** in the device header, on the web page and in the interface
  (`firmware_abdeckung`) – notice only, nothing is blocked.
- Functions optionally with `ab_firmware`: available only when the device reported a matching firmware (otherwise
  the pilot does not offer them); Maintain and storage voltage on ALC 8500-2, Voltcraft and robbe from 2.08.
  `[firmware]` with `eignung` (free text) and `oem_annahme` (robbe: ELV firmware 2.08 presumably fits, equality presumed
  – notice, no update recommendation). Sources with `dateityp`; new developer tool `werkzeuge/bezugsquellen_pruefen.py`
  checks by content instead of HTTP status alone.
- **ALC 7000 Expert 422-51 without RS-232**: own device description without protocol (`alc7000-422-51`), selectable
  among the own devices of manual entry.
- Data adopted: front panel, display, sales names and firmware for ALC 7000 and ALC 8500-2 (Voltcraft and robbe inherit
  front panel, display and firmware; same housing), key steps with ASCII identifiers, sources for ALC 8500-2 and
  Voltcraft. None of the new sections counts for the driver checksum; the checksums of the 14 drivers are unchanged.

### Corrections from the evidence (after the test build)

- ALC 1000/1010/2000 Expert: the 9 V block has its own contacts and is channel 5 (on the ALC 2000 also channel 10);
  channels 3 and 8 are normal round-cell slots. On the ALC 1000 Expert the layout is now documented by a colour photo.
- Powerex MH-C9000 "Cycle": end value "discharged" (discharge capacity of the final cycle according to the Maha manual,
  the Maha FAQ and a test report; the German manual is very probably mistranslated here).
- ALC 8500-2 and Voltcraft: "Maintain" can be started via the interface (no longer "device only"); only setting the
  storage voltage is officially device only and stays blocked. "Resume?" values device only.
- Opus BT-C3100: device name "Discharge Refresh"; the end value of "Charge Test" stays open.
- ALM 7004: display "Zyklen (am Gerät: Regenerieren)" instead of a doubled name.
- Main window: long neutral program names ("Discharge and charge") pushed the columns "Set"/"Measured" below each
  other (buttons below the window edge) and were cut at the start. The channel field now shows a short name
  ("Disch./Charge"), the full name in the tooltip; too long texts are elided at the end with "…", the width stays as in
  0.9.3.1.

### Device survey, second round

- **New devices without interface** (manual entry only): ELV GZM 500 (battery monitor), ELV PB 500 (condition of a
  lead-acid battery in percent, new measuring function "show condition") and Dlyfull T5, also sold as ELV ML10000
  (144246) and by Conrad (2250367) – with a note that the displayed internal resistance is useless and the capacity
  depends on the slot. The ALC 9000 is described completely anew, with overview and channel window; the end value of
  "discharge & charge" and "capacity test" stays open because the article does not name it.
- **Front panel and display** for almost all devices: ALC 1000/1010/2000 Expert, ALC 3000, 5000, 8000, 8500, 9000,
  ALM 7004/7006/7010/9010, RIM 1000, Lii-500, S4 Plus, Opus BT-C3100, SkyRC MC3000 and Powerex MH-C9000. Voltcraft and
  robbe inherit the drawing of the ALC 8500-2, the MH-C9000PRO does not (its front is not documented).
- **Sales names and sources** for all these devices; the sources are rechecked (each file fully downloaded and looked
  at) and replace the list of 26 December. Firmware 2.04 of the ALC 8500-2 added from a user report; for the robbe unit
  2.08 is noted as "probably suitable" (equality assumed, no recommendation).
- **Open questions settled:** reverse-polarity protection now documented with a source for the Dlyfull T5 and PB 500.
  PB 500: red LED in the drawing, note on the recessed button (press with a pen); the built-in sensor only measures the
  ambient temperature, hence "temperature sensor missing". ALC 9000: sensor sockets per channel documented, the sensor
  itself is an accessory – the feature stays cautiously "unknown", now with a source; socket colours documented.
  Lii-500: Ri and voltage with one press on the slot key (all values are shown at once). XTAR VC8: limits for slots
  5–8 added (charge only). MH-C9000: display field CYL as the cycle count.
- ALC 7000: version 443-95 has RS-232; only 422-51 is without.
- "Calibration" as a device setting also on the Voltcraft ALC 8500 and robbe ALC 8500-2 (robbe: equality assumed).
- Driver format: `kanal` on display fields, `zeilen` and `erkennung_kopf` in views, channel number as the value of a
  mark, `frontplatte_erben = false`. Key names in all operating steps as the ASCII identifier of the drawing. The
  checksums of the 14 drivers with a protocol are unchanged.

### Safety lock for the LowBat limit (ALC 3000 and ALC 5000)

- The LowBat limit (minimum input voltage of the supplying car battery) can now only be changed if the device reports a
  raw value of 100 to 122 (10.0–12.2 V). A third-party capture of an ALC 8500-2 showed 11000 there; were the divisor
  wrong, “12.0 V” would have switched the battery protection off. If the device reports anything else or nothing has
  been read yet, the field stays locked, a notice shows the raw value, and the value is written back unchanged – in the
  parameter dialog, when restoring a device backup and on every other write path.
- Driver format: new field attribute `schreibbar_wenn_roh = [from, to]`; the driver check rejects nonsensical values.
  This changes the driver checksums of ALC 3000 and ALC 5000 (confirm unlocks of these drivers again).

### Safety bug: temperature sensors that dropped out

- When an external temperature sensor dropped out (DS18B20 unplugged, read errors, TEMPer gone, MQTT sensor silent),
  its last value stayed forever: display, `GET /api/v1/fuehler` and the measurement file ("Temperatur … Fühler …")
  showed a wrong temperature without any notification. Now a value counts as stale when it is older than two polling
  cycles (60 seconds), for MQTT sensors older than 5 minutes (they usually report only on change; adjustable as
  `[fuehler] mqtt_veraltet_s`). A stale sensor no longer delivers a temperature to the measurement file, “Last read”
  and the analysis web page show “missing since …”, and one “warning” notification is sent (with the assigned
  channel); when it delivers values again, an all-clear follows, also as a “warning” notification (it reaches the
  same recipients). All sensors seen so far are reported, including unassigned ones. The check also runs with an
  MQTT-only setup.
- MQTT sensors: stored (retained) values, which the broker re-sends after every connect and at program start, do not
  count as current. They appear at most as `zuletzt_c`, do not lift “missing” and do not go into the measurement
  file; only a value sent live counts. Otherwise a dead sensor with retain would have been “fresh” again for
  5 minutes after every reconnect.
- Browser notifications: messages are only merged when they read the same or when the same channel transition is
  reported twice (such as “finished” with and without mAh); warnings with a different text never. Until now all
  sensor messages of one device within 20 seconds counted as one: two sensors failing at once gave only one
  notification, and an over-temperature warning or all-clear shortly after a sensor failure on the same device did
  not appear. MQTT, webhook and AGFEO were not affected.
- Interface: `GET /api/v1/fuehler` additionally gives `fehlt` (true/false) and `zuletzt_c` (last value read) per
  sensor; with `fehlt = true`, `temperatur_c` is null, so that older evaluations do not mistake a stale value for a
  current one.

### Corrections from the operating test on the Mac

- Quick start and battery management show numbers with the language's decimal mark ("2,600 Ah" in German instead of
  "2.600 Ah") and "1 cell" / "4 cells" instead of "cell(s)".
- Manual entry: the multi-line explanation below device and program grows with its content (was cut off at top and
  bottom); the "slot/channel" field is wide enough for two-digit channels (up to 32); the device choice is
  alphabetical ("other meter" stays on top, also on the web page/interface) and no longer names the maker twice
  ("Voltcraft ALC 8500 Expert (Conrad 200850)", "robbe ALC 8500-2 Expert").
- Windows sticking out beyond the screen edge are moved inside when opened; the interfaces dialog scrolls its content,
  Save and Close stay reachable.
- Driver test: title without a doubled name, "1 channel" / "4 channels", "raw data" column limited (full content in
  the tooltip), "sources" column wider and wrapped, the recording fills after every read command and explains itself
  while empty; the question "save report?" appears at the driver test instead of detached.
- Driver test: after closing it, the data monitor and the raw data log (`ALC7000-rohdaten.log`) of the ALC 7000 stayed
  empty ("[tx  | rx ]"), already during the test. The driver test recording now passes the raw data on to the port
  and is removed on closing; it no longer grows without limit (at most 20,000 entries).
- Manuals and help: the date is set together with the version when building.
- Label notes: "Confirm all notes" is only enabled when there are open notes; the list follows confirmations from the
  web page or phone.
- Internal resistance by hand (program and web page): only devices whose driver measures Ri are offered as the meter,
  plus "other meter"; this drops the Dlyfull T5 / ELV ML10000 (its Ri reading was found useless in a test).
- Form of address: the German texts of program, web page, app and manuals no longer use the formal "Sie"; they are
  worded neutrally or use "Du" (e.g. the column "Deine Antwort" in the driver test). English is unchanged.
- Temperatures and further numbers with the language's decimal mark: sensor values in the interfaces dialog
  ("21,5 °C" in German), Pi temperature in tile and status line, currents in the driver assistant and in current
  limit messages, capacity in the channel's battery type menu, package size of the Pi update on the web page.
  Measurement files, exports and interfaces keep the point.

### Documentation

- Manuals, short description and README brought to 0.9.4: the user manual describes the alphabetical device choice of
  manual entry, the choice of Ri meters, functions "only on the device" or "from firmware", short program names in
  the channel field, the firmware coverage in the window "Documents and articles" and the language's decimal mark;
  "Interfaces and drivers" describes the structure of `[merkmale]`, `merkmale` in `GET /api/v1/status`, the paths
  `system/pi`, `system/laufwerke`, `system/auswerfen` and the LowBat lock among the safety rules.
- Driver description complete: every field of the supplied driver files is described in "Interfaces and drivers",
  including the new section 18.15 `[firmware]` (firmware notice) and the previously missing fields of the families
  `elv-alm` and `skyrc-mc3000`; fields without effect on the program are marked "data only".
- The short description now carries version and date like the manuals in `<span class="fassung">`/`<span
  class="stand">`; `werkzeuge/handbuch_fassung.py` sets and checks them too, `werkzeuge/kurzbeschreibung_pdf.sh` sets
  them at build time.

## 0.9.3.1 – 29.12.2026 – clean-up version

No new features: fixes from the device tests and continuous operation, texts and error handling tidied up.

### Fixes: charging pilot and channels

- A channel whose run has finished and which only keeps the trickle charge (or is still active after discharging) no
  longer counts as busy for the charging pilot. The pilot offers it and asks before the start whether the trickle charge
  should be ended; in the alternatives it is called “finished” instead of “free”. ALC 7000: finished after charging or
  discharge/charge with “full” and after discharging with “empty” (test, refresh, cycle, maintenance, forming and storage
  stay busy); ALC 8xxx: charging stage “trickle”.
- The charging pilot window and the web page re-evaluate the channels continuously (before only when choosing the
  purpose); the selection and currents changed by hand are kept.
- **Shared output stage** (ALC 7000, ALM 7010 and ALM 9010: channels 1 and 2) is now part of the device description and
  works the same everywhere: if the partner is charging, the channel waits with a clear hint and starts by itself as soon
  as the partner is ended. If the partner has finished, the program asks “End the trickle charge on channel 1 and start
  channel 2?”; if both have finished, one is offered with a hint.
- Suggestions always begin with the best channel for the task, even if its device is switched off – then with the hint
  “device off” and the best channel on a switched-on device.
- **“Remove the battery from channel X”:** if a run is ended so that the partner channel can run, or a finished battery is
  no longer charged, this hint is shown clearly on the tile, in the notifications and in the interface. It can be
  acknowledged and disappears by itself on removal, a new assignment or another battery in the plan.
- Waiting plans start by themselves as soon as the output-stage partner has finished – in the program and in the service
  (Raspberry Pi).
- Starting a channel that a waiting plan of another battery has reserved now asks first (charging pilot, tile, simple
  interface and API).
- Tile and interface show the same state, also in the first minutes of a run without measurable current; a trickle
  charge is no longer called “charging” but “trickle/pause”.
- A run started from the program via a confirmation no longer shows “started on the device”.
- After a program restart the charging pilot took a running channel that had not been read yet for finished and wrongly
  reported “re-plug”. An unread channel now counts as unknown.
- If a plan is waiting and the channel detects no battery (0 V), the tile shows “No battery detected …” or a
  deep-discharge note per cell chemistry with another suitable channel and the button “Switch to refresh”.
- ALC 7000 in the program “Refresh”: the device does not count the charge while charging. The program now adds up the
  current itself; the charge counter and the remaining time keep running.
- Channel stopped and restarted right away: the recording is now closed at the stop itself (after an end on the device
  at the latest before the new start), always in the polling thread. The run is no longer missing from the battery
  database, and the connection of all channels no longer breaks, not even under load with several channels.
- Stop and start again at once on the tile: the battery stays assigned, as with a longer pause. Before, the program
  asked for the battery, and without an answer the new run was missing from database and archive.
- An error on one channel no longer stops the others. On a file error (measurement file locked or cannot be created)
  the channel keeps measuring in memory, current and capacity limits stay monitored, and a message appears. Once the
  file is free again it continues writing and adds the missing readings, without a restart. The run is stored in any
  case. An unexpected program error of one channel is reported once and logged; the other channels stay monitored.
- Battery archive: two runs with the same battery, program and channel within the same minute overwrote the earlier
  measurement file. The names now contain the seconds and get a suffix like “(2)” if equal; nothing is overwritten.
  This also applies to “Assign measurement”.

### Fixes: data and operation

- If a run cannot be written to the battery database, it is no longer lost silently: it is noted and added later.
- Converting the database for a new version only with a backup and in one step (if it aborts, the old state stays). The
  backup goes to the first location with enough space; if the backup fails, the program asks.
- Service: after a connection loss it retries with a growing pause (up to 60 s) instead of a tight loop.
- User settings are saved so that a crash leaves no half-written file.
- Scheduled installation of an update: if the check “are runs still active?” cannot answer, this now counts as busy
  (before as free).
- New program log (file, oldest parts are deleted automatically): errors that were silently passed over before are now
  recorded there.

### Raspberry Pi

- **No separate image any more:** the card is written with the official Raspberry Pi Imager (Raspberry Pi OS Lite,
  64 bit, with customisation such as user and host name). Then a double-click on “Auf Pi-Karte kopieren” (copy to Pi
  card; Mac and Windows, without Python) copies the folder “Akku-Werkzeug-Pi” to the drive “bootfs”, verifies the
  checksums and adds the first-start setup to the Imager's user-data file without overwriting its settings. New in the
  release: the zip “Pi-Karte”. The first-start setup no longer switches SSH on by itself; the Imager setting applies.
- **USB storage:** the service works directly on the drive. If it is missing, it works in an emergency storage with a
  warning. If data from the SD card and the drive meet on the first start after the update, during setup or on the way
  back, the newer state wins; the older one is put aside with a time stamp, never deleted. Before,
  “akkuwerkzeug-netzablage sd” could copy back an outdated state; now only if the storage is newer (otherwise a question
  or deliberately with `--trotzdem`).
- **SMB/NFS:** if the data are larger than 25 % of the RAM, the service works directly on the network drive (with a
  warning) instead of on an outdated state on the SD card. Synchronisation at start as with USB.
- An update no longer backs up the USB or network storage and the emergency storage – a restore could otherwise have
  deleted the content of the drive.
- The service's error log follows the data: on the drive with USB storage, otherwise in RAM (with SMB/NFS backed up during
  synchronisation); `akkuwerkzeug-dienst --orte` shows the location.
- The service converts the database protected in one step and reports it.
- Setup page: the device search speaks the language of the page, the Bluetooth search line no longer has a preselected
  model, and the API token is shown hidden (with “Show” and “Copy”).

### Language and texts

- All visible texts now live in the text files (German and English), none in the source code any more; a test makes sure
  it stays that way. Remaining German spots in the English interface were translated on the way.
- English interface: “Fill up” instead of “Charge full” in the charging pilot; the English translation of window texts is
  about ten times faster.
- A tile without a battery name no longer shows “– ·”; the legend of the small curve fits into the tile; a write error on
  the serial port is no longer called “cannot read …”.
- ALC 8500 and ALC 8500-2 can only be told apart reliably by the type plate and the start-up display with the firmware
  version; the channel LEDs are only a hint. Firmware help and manuals were corrected accordingly.
- The language chosen in the settings was ignored at start-up; the system language always applied (also for the
  interface without a language given). The setting applies again now.
- Tile: notes with a clickable link (“end channel 1 …”, “done (battery removed)”) were cut off at a normal window size;
  the note line now grows with the text.
- English interface, last German leftovers: right half of the battery template catalogue (field names, battery type,
  collection, use, form factor, device notes), note column and decimal sign in the comparison of identical models, write
  test and check points in the driver test, cross-check level in the list of charging drivers, kind and “yes/no” when
  restoring a backup, names and column headings of the AGFEO list (the direction stays the word of the AGFEO interface).
- Charging pilot: after a start from the pilot it no longer says “channel … is busy now – new suggestion … no suitable
  channel is free”.
- Window title “Kanal-Konfiguration” with a hyphen (German); the README of the Pi card also mentions the Windows warning
  “Open File – Security Warning” (“Run”).
- Battery template catalogue: battery type, lead-acid technique and origin of the values appear by name instead of as an
  identifier (“agm”, “datenblatt”); numbers carry the decimal sign of the program language. English interface: example
  texts in the field “System” (interfaces → AGFEO) and “Manufacturer” (create battery type) in English; size and date
  in the list of backups in the form of the program language.
- Tile: the remaining-time line (“Program takes approx. … (at most …, state of charge unknown)”) was cut off; it now
  grows up to four lines without jumping on every update. The note line also gets lower again after a long text.

### Interface

- With `?lang=en` all answer texts now come in English. On the way, a good twenty English wordings changed (e.g.
  “Permission “…” missing” instead of “Right “…” missing”); the list is in the manual “Interfaces and drivers”,
  section 4.2.
- New fields (existing fields and paths of /api/v1 stay unchanged): `vorgang_fertig` per channel in `status` and in
  `lotse/vorschlag`; a finished channel in trickle charge reports numeric code 4 instead of 2. `lotse/start` and
  `einfach/start`: plan conflict → 409 with `code` “plan_konflikt”, `rueckfrage` and `konflikte`, confirmation with
  `plan_konflikt_bestaetigt`; a finished output-stage partner is ended, the answer names it in `partner_beendet` and
  `entnehmen`; a target channel that has finished itself is refused (“end the maintenance charge first”).
- With `?lang=en` now in English too: `lotse/vorschlag` (`vorschlaege[].name` and `grund`), `lotse/meldungen` (`text`,
  the original additionally in `text_de`), `lotse/warten` (`plan.kanal_text`, `zweck_name`, `status_text` as in
  `lotse/plaene`), `akkus/auswahl` (names of battery types and profiles) and `akkus/<Nr>` (`faellig.aufgabe` and
  `text`). `akkus/auswahl` additionally returns `bauformen_text` (display per form factor; the values in `bauformen`
  stay).
- With `?lang=en` also in English: the reason in “Channel unsuitable: …” (`lotse/start`), `akkutyp_name` of the quick
  templates in `akkus/auswahl`, `akkutypen` in `geraete` and in `gast/typen` (display names only, codes and keys stay).

### Android

- No new app version: the existing app 0.9.3 keeps running and takes over the new texts from the computer.

## 0.9.3 – 27.12.2026

### New

- **Role “Simple” (Einfach):** a strongly simplified interface (web page /einfach and Android app) for occasional
  users. Scan the battery, insert it into the suggested channel, start – always with the charging pilot's program.
  Channel tiles with a traffic light (colour, symbol and text), a “battery removed” button, label printing. Everything
  else (free programs, settings, curves, editing batteries) is refused by the service for this role. Single rights can
  only be removed for this role. New accounts with this role get the “done”, “failed” and “charging pilot”
  notifications (existing accounts stay unchanged). If the voltage check before the start shows a warning (e.g. very
  empty or deeply discharged), the battery is not started in this role; the message names the reason and “please ask an
  administrator”. Other roles are only warned as before.
- **Flat-top cells:** new attribute “flat top (no positive nub)” on battery type and battery (inherited, can be
  overridden per battery) – program, web page, app and API; quick templates “… flat top” for the common cells (AA
  NiMH 2000 mAh and AAA NiMH 750 mAh).
- Charging pilot (program, web page, app, simple interface): for flat-top batteries the contact hint is shown already
  at the step “insert the battery”.
- If the device reports “no battery” for a flat-top battery, a contact hint (magnet or brass cap, do not solder)
  appears on the tile, in the log, notifications, deliveries, web page and app.
- Labels: small “FT” in front of the capacity line for flat-top batteries (switchable, does not push a line off small
  labels); “FT” mark in battery lists.
- **Raspberry Pi: update without a new SD card** – the checked .akkuupdate file is installed with “Install now”;
  settings, battery database, users, pairings and /etc are backed up with a time stamp first and the previous package is
  kept. If the service does not come up afterwards, the previous version and the backup are restored automatically;
  “back to the previous version” also works by hand. From 0.9.0, once by hand with apt. While charging processes are
  running, installing is queued (“waiting until all processes have finished”, cancellable) and begins by itself once
  all channels have been free for one minute. With “protect the SD card” the button is disabled and the reason is shown
  next to it.
- Raspberry Pi: “Search for updates” on the setup page (off by default, consent only, never installs by itself); a
  manual update with apt now also backs up the data first.
- **Password rules configurable** (users → “Password rules …”, web page “Manage users”): by default only a
  recommendation (ten characters) with a question instead of a block; strict rules only on request. The rules are shown
  before every password input, a hint appears while typing, a refusal always names the reason. Existing short passwords
  keep working.
- **“Paired phones …” is now “Accesses and phones …”** and shows all accesses: paired by code, signed-in users,
  accesses with the token (address, program, time). Each entry can be revoked and the token recreated; on the web page
  there is the new page /zugaenge.
- The “HTTP / web page” tab lists the web page addresses with “copy” and “open in browser”.
- Manuals: box “What does 1 C mean?” (formula, rough charging times, ALM notation C/10 … C/1); the download source
  (GitHub releases) is now on the first page of all manuals and of the short description.
- The language choice is labelled “Sprache / Language” in every interface (for further languages plus their own word),
  and languages are listed by their own names (“Deutsch”, “English”) – so they can be found even in an unreadable
  interface.
- **HTTPS in the built-in web server** (off by default): own certificate authority valid only for own home network
  names; server certificate for all own addresses; http and https side by side or https only; CA certificate download
  with fingerprint and a guide to trusting it (Mac, Windows, Android, iPhone, Firefox).
- **System notifications from the web page** while a tab is open: “Allow notifications”, kinds selectable per user, no
  push services. If you stopped a process yourself (program, web page, app, charging pilot), the notification says
  “stopped”; only an abort without an own stop counts as an error.
- Android app: connection via HTTPS; when pairing by code the computer’s certificate is remembered and checked on every
  connection.
- **Web page in the program’s look:** groups as frames with the title above (as on the Mac), channel tiles with border and header band in the state
  colour, uniform buttons (normal, highlighted, dangerous in red), even grids; light and dark as before.
- “Manage users” as a rights matrix: one column per right, one row per user, rights differing from the role in yellow
  with ＋/−, “active” as a switch, equally wide actions with “Delete” set apart on the right; on phones cards with rights
  in two columns.
- Menu item “Setup” on the web page: in the service for users with the right “Settings” or “Update” (update-only users
  see the update step); in program mode a hint which program menu sets up chargers, printers and interfaces.
- **New charging lexicon** (Help → Charging lexicon, PDF in German and English, on the web page under /hilfe/lexikon
  and as link “Charging lexicon” in every page header); text under CC BY-SA 4.0; the download source is on the first
  page.
- Role names (viewer, simple, operator, administrator) appear in English in the English interface – in the program,
  on the web page and in the app.
- Manuals, short description and charging lexicon as PDF now in A4 format (previously US Letter).

### Fixes

- The “user sign-in” switch now really takes effect: when off, password sign-in is refused with a clear message, and
  switching it off ends all password sign-ins. The dialog says the switch only applies after “Save”.
- English UI: charger menu fully English; status bar with “serial no.”; temperatures with decimal point; “(nur
  gelesen)” in the protocol source translated as “(read only, not run)”; final page of the check assistant without “&#x27;”.
- Voltcraft and robbe drivers show their own device name after connecting instead of “ALC 8500-2 Expert”.
- Without a stored size the main window starts large enough to show the tiles completely (at most 90 % of the
  screen); a damaged stored window state no longer leads to a small “maximised” window.
- Labels: the form factor is derived from the battery (9 V block, AAA, C, D, pack …), AA only if unknown.
- Battery table: columns at least as wide as their content, full text as tooltip.
- Windows build: the quick check no longer creates a backup in the real Documents folder.
- Windows: the program occasionally crashed when closing (Windows error report). Before exiting, timers are now stopped
  and open windows (help, questions, completer lists) hidden; Windows then ends the process without the error-prone
  library teardown.
- English interface: titles of message boxes ("new charger" etc.), "Serien-Nr.", readings window, pairing, energy sum
  and reminder intervals are now English.
- Battery table: on Windows 11 status and health were still cut off in the selected row; every column now has a small
  allowance.
- Web page: "allow notifications" shows the test notification only when switching on for the first time, and only once
  (before up to two).
- HTTPS certificates and the signature check of Pi updates use the proven "cryptography" package instead of own
  cryptography (formats unchanged, existing certificates stay valid). Raspberry Pi: the private key of the own
  certificate authority stays on the SD card and is never copied into the RAM buffer or to a network share; the
  package now depends on python3-cryptography and ships a short guide (README).
- Raspberry Pi: update files are signed with a new key. Pis running 0.9.0 therefore get 0.9.3 once by hand
  (sudo apt install ./akkuwerkzeug_0.9.3-1_all.deb); afterwards updates work via the setup page.
- Windows: shortly after switching HTTPS on for the first time the program could crash (heap error). Python's garbage
  collection now runs only in the program thread, so window objects are never torn down in a web server thread; when
  the interface settings are saved, the old web server is stopped completely (including running requests) before the
  new one starts, and a new server certificate swaps the TLS settings instead of changing them while in use.
- Remaining time right after the start: the ramp-up current was taken as the charging current (simple page "about
  58:46 h left" instead of a little over two hours). Now "remaining time being determined …" is shown until the current
  is stable, and an estimate is never more than twice as long as with the programmed current.
- English interface: readings window (column heads, charts, axis, extra curve), interval dialog, summary in the
  templates window, program name in the run-time line, label info lines, driver test header, parameter names from the
  driver files and the note in the clock and transponder window are now English; numbers in pairing and energy costs
  with a decimal point. The test record shows the serial number only once.
- Windows: after "Save" with the web server switched on and then "Close" of the interfaces window, the program could
  crash. The address list in the window now has a fixed layout (only texts are updated, nothing is torn down), the
  result message no longer blocks, and closing cleanly disconnects the message and the buttons. On a hard crash the
  program writes the stacks of all threads to the file "Akku-Werkzeug-absturz.log" in the log folder (local only).
  Only what belongs to a run that really died ends up there: the program first writes to a session file that is
  deleted on a normal exit; caught, harmless Windows messages (e.g. when a screen reader queries the window) are
  filtered out.
- English UI: all windows reviewed – among others the unit "V/cell" and the hints in the battery type parameters, the
  label window (sizes, printers, sheets, contents), the form factor in the type list, cell chemistries and "Fixed
  values", trim run, the self-discharge test, the transponder and clock windows. Input fields show numbers in the
  form of the UI language (English with a decimal point), date and time in the clock window likewise.
- Clock window: "Mac clock" only on the Mac, on Windows and Linux "computer clock".
- Remaining time: during the first 30 seconds of a step it always says "Remaining time being determined …" (before,
  a number that was too small appeared briefly) – also on the simple page and in the app while recording has not
  started yet.
- English UI with data: log entries (older ones too), health and care recommendation, capacity column in the
  batteries window, run list and run data of the analysis, remaining-time tooltip, label formats and the sample data of
  the label preview are now English, numbers with a decimal point (in the channel dialog too). Labels carry
  "gem."/"Kauf" or "meas."/"bought" in the program language. When starting the LSD check the "&" in
  "Thunderbird & co." was missing.
- English UI: log entries of the charging pilot (start, finished, next step, waiting, first check-in) and of the
  other writers (care, place of use, reminders, guest batteries, LSD check, retiring) are now English – older entries
  too –, as are the note list in the charging pilot window and the first check-in box.
- Analysis and curve windows: the time axis no longer labels short runs twice ("0, 0, 1, 1, 1"); the division is
  round and the decimals match it.
- English UI: file dialogs with English title and file filter (e.g. "Add file …" in the analysis); window titles
  start with a capital letter ("Charging pilot").
- Analysis: a measurement file added with "Add file …" is drawn at once (before, only after unticking another
  run).
- Charging pilot window: the list "Running and waiting plans" shows its lines in the program language (all plan
  states) and fills its group instead of sitting in the middle with empty space.
- Buttons such as "Run as CSV …" (analysis) opened no file dialog, "Revoke access" did not ask: the button's
  checked argument ended up in the first parameter. All such connections checked and fixed.
- Suggested file names in save dialogs are in the program language (e.g. "Analysis 2026-12-27.png").
- After a run ends, the tile shows its result instead of "ready" (e.g. "finished – full", "aborted – capacity
  limit", "ended by the device", "stopped by hand", matching colour) – remembered permanently, also across a
  restart, until the battery is removed or a new run starts. Web page, simple page, API and headless service (Pi)
  alike, in both languages; device states (full/empty/active) take precedence.
- End cause: "stopped by hand" only when the program (window, web page, API, pilot, care) switched the channel off
  itself; if the device ends the run by itself it reads "ended by the device" – also in the battery database, the
  notification and the care chain (which no longer aborts then).
- Charging pilot window completely in the program language: battery line, suggestion buttons, channel text and list,
  voltage check, notes and start message (type names stay as entered). In German no doubled "etwa ca." any more.
- Crash fixed (Windows): closing the charging pilot window while a note was open could crash the program. The pilot's
  notes are now non-modal; in general, windows that delete themselves on close are only deleted after an open
  message box has been closed.
- "Run as CSV …" suggests the file name in the program language (e.g. "… Charge Channel 1.csv").
- Web page, simple page and API show the same state as the tile: "full"/"empty" instead of "finished", "stopped by
  hand" grey instead of green, "no battery"; the battery stays named after the end.
- Question "Assign battery?" and the tile note "Unknown battery – assign?" in the program language.
- Error texts of the device drivers (start check such as "Charge current greater than 1 A.", port errors such as
  "Cannot read from the serial port", channel, configuration and collection errors of all devices) appear in the
  program language, multi-line ones too; the log files stay German.
- Charging pilot: "process cancelled" after ending a plan and the remaining pilot and care notes in the program
  language.
- Charging pilot: the note "… is busy." after choosing a busy channel is no longer modal; mouse clicks in the pilot
  keep working while it is open.
- Lost connection: if the charger stops or no longer answers, the program reports it within 30 seconds
  (notification, status bar, tiles "not connected" – so far the tiles stayed on "ready"). "Reconnect" without a
  device gives a clear error after a few seconds instead of hanging without a message (writing to the port now has a
  deadline, a connection watchdog disconnects a hanging polling thread). Also for the service on the Raspberry Pi.
- Web page and app in English: answers of the service (start, stop, start check, setup, creating batteries, printing,
  driver errors) appear in English; the start check lists each line separately. Uniformly "process cancelled" for a
  cancelled plan.
- Lost connection, uniformly: whether the read error comes first or the connection watchdog, there is exactly one
  notification and the status line "not connected – reason", both in the program language (so far the read error
  reported "Fehler: …" in German, and the status "not connected" was missing).
- Status bar: chained error texts ("Error: Cannot read the measurements: Timeout reading …") fully in the program
  language.
- Desktop notifications (channel finished/ended, warnings, care, LSD check, backup) in the program language, in
  English with a decimal point.
- API: without a language (Accept-Language or lang=) it answers in the program language instead of always German;
  the web page and the app send their language as before.

## 0.9.2 – 27.12.2026 – first public release (beta)

First public version (program formerly named: Mathias kleines Akku-Werkzeug). The program grew out of pyALC7T by Joachim Siebold, which is based on ALC7t by Frank
Steinberg (see README, "Thanks and origin").

- **Chargers:** read values and curves live, several chargers at once, program and start them (where enabled),
  quick start per channel, remaining time, safety check before every start. Drivers as text files for the ELV
  ALC 7000, ALC 8000, ALC 8500, ALC 8500-2, ALC 3000, ALC 5000, ALM 7004/7006/7010/9010, robbe and Voltcraft
  ALC 8500 and the SkyRC MC3000.
- **Caution built in:** so far tested on a real device is the ELV ALC 7000 Expert (firmware 1.6, with NiMH and
  NiCd: charge, discharge, discharge/charge, test and refresh started from the program, stopping at the device is
  detected; lead-acid not tested). For
  all other chargers writing is locked until a device test, reading works. Before the first start with a driver not
  tested on a device the program shows the values and asks once.
- **Battery management:** every battery with number and label (DataMatrix/QR, label printing), history, capacity and
  internal resistance across all runs, condition rating with findings and recommendations, reminders, place of use,
  guest batteries, battery type search by properties.
- **Charging guide:** scan or enter the battery number, choose a purpose – the program suggests program and currents,
  waits for a free channel and shows steps that only work at the device on a line of their own.
- **Evaluation:** overlay runs, statistics, capacity trend, export as CSV, PNG and PDF, test report.
- **Web page and service:** the same views in the browser with user accounts and rights; also runs without a screen
  as a service, optionally on a Raspberry Pi (Debian package).
- **Android app:** overview, charging guide, batteries and messages – talks only to your own computer on the home
  network.
- **Own names and location** per charger and channel.
- **Firmware note:** source (archived copy and manufacturer address), update tool, instructions and warnings when the
  device firmware is older than the newest known one; nothing is ever flashed.
- **Driver test** with a report to copy (without personal data) – feedback is very welcome. New: the guided
  **practical test**: a short process with a small current per program, automatic check, stopping by the program and
  at the device, optionally removing the battery; every step can be skipped, observe-only for locked drivers.
- **Quick battery type templates:** ready-made, cautious templates for 9 V blocks, round cells, DECT, model making,
  power tool and emergency light packs, button cell and backup batteries, lead gel/AGM; primary batteries as a note
  only. Desktop, web page and app.
- **Label printing from web page and app:** the label printer used in the program is preselected (else a detected
  label printer, else the default printer); only a deliberate change is remembered.
- **Labels from the phone as on the desktop:** web page and app use the label loaded in the printer (e.g. Dymo
  11353) and the same fields as the program; "collect until the sheet is full" fills the page across several
  jobs and cell sizes ("1 of 2 collected – print now or keep collecting"). Before, AA batteries got a 51 mm
  label on the 11353 roll (text over the edge, neighbouring label empty).
  The label dialog on the computer preselects the same way when nothing is stored (before: P-touch 12 mm).
- **Documents and articles** per charger: instructions of all versions, firmware/software and ELVjournal articles with
  the issue, each with archived copy and original; links open only when clicked.
- **Update check** via GitHub releases: off by default, only with consent, program and every manual separately.
- **Connections (off by default):** MQTT, Home Assistant, IP-Symcon, AGFEO, webhook; temperature sensors.
- German and English; further languages as simple text files.
- Three manuals (user manual, setup and administration, interfaces and drivers) and a short description, each in
  German and English.
- **Small screens:** the channel tiles scroll instead of squeezing the value table; on a narrow tile
  "Measured" goes below "Set". The settings dialog and "Remembered chargers" adapt to content and
  screen, nothing is cut off. English interface: window titles, status bar, device header and tile
  labels fully translated.
- **Backup folder:** the default lies below the user folder from the environment (HOME, on Windows
  USERPROFILE) and so follows a redirection; a folder chosen in the settings takes precedence.
- **Polish after the Windows test:** a locked driver is refused at once on start (no question first); the manual
  PDFs in the help menu are found by title, version and language and carry the right title; after "Rename" the
  list of remembered chargers shows the own name; check assistant and test report fully English (date, serial
  number, result).
- **Updating without loss:** an upgrade test starts the new version on a data state of the previous version
  (settings, interfaces, battery database, device names, printer preselection) and checks that nothing is lost or
  reset; the manuals take their version automatically from the program version.
- **Every running process is detected:** processes started or changed on the device or found running when
  connecting – even with hardly any current (e.g. refresh with pulses) – are shown live, recorded and written to the
  log with start ("started on the device") and end. The battery is the channel assignment; without one the program
  asks "Assign battery?" (suggestion: the battery last shown) and the tile shows "not assigned". If the device reports
  "no battery" right after the start, a message with voltage and current comes at once; every start gets an end,
  even if the process never got going. If a process without an assignment continues after a restart, the
  unambiguously shown battery is adopted silently (log note); only when ambiguous the program asks. Tile and
  interface never start without a battery, and a failed quick start also undoes the battery display.
- **Umax, Umin and delta peak without no-load spikes:** points without current or with the no-load output voltage
  (e.g. 17.9 V on one NiMH cell) no longer count for the stored key values and findings; the raw data in the
  measurement file stay unchanged.
- **English and display polished:** remaining times with a decimal point, "Entl./Laden" translated in the service as
  well, charging pilot proposal on web page and app completely in English (program, channel, reasons, hints) with
  charge and discharge current instead of "Charged/Discharged" and without a duplicate channel; the web page's battery
  table fits the page (otherwise scrolls horizontally); the mini curve's current axis is no longer clipped and shows
  no negative values for a current that is never negative. The language check finds German remnants in English output.
