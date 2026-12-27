# Mathias Akku-Werkzeug (Mathias' battery tool) – Changes · Ver. 0.9.2 · as of 27.12.2026

[Deutsch](CHANGELOG.md)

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
