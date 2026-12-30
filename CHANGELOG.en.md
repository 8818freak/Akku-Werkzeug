# Mathias Akku-Werkzeug (Mathias' battery tool) – Changes · Ver. 0.9.3.1 · as of 29.12.2026

[Deutsch](CHANGELOG.md)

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
