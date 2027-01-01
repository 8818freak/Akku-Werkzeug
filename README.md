# Mathias Akku-Werkzeug (Mathias' battery tool)

**English** | [Deutsch](README.de.md)

As of: 31.12.2026

**Download:** [github.com/8818freak/Akku-Werkzeug/releases](https://github.com/8818freak/Akku-Werkzeug/releases)

Control, data logger and battery management for chargers – desktop program for macOS, Windows and Linux, a web
page served by the program itself, an Android app and a headless service for the Raspberry Pi.
The name stays German in English texts as well.

Especially useful for telephone collectors: backup batteries from PBXs and vintage telephones, DECT battery packs and emergency-power batteries can be added from ready-made templates, tested gently, reconditioned and labelled – so memory and emergency power never fail unnoticed and no leaking cell eats away a circuit board.

Version **0.9.4 is a beta** (pre-release). Please read the [test status](#test-status-what-has-been-checked-and-how)
before connecting a charger.

## Thanks and origin

This program grew out of **pyALC7T** by **Joachim Siebold** (2017), which is based on **ALC7t** by
**Frank Steinberg** (2006, a data logger for the ELV ALC 7000 under DOS). **The two of them were the reason for
everything that followed – many thanks!**

- Frank Steinberg – ALC7t: <https://www.franksteinberg.de/fstAlt/alc7t.html> ([archived copy](https://web.archive.org/web/20250328031852/https://www.franksteinberg.de/fstAlt/alc7t.html))
- Joachim Siebold – pyALC7T: <https://github.com/bug400/pyalc7t> ([archived copy](https://web.archive.org/web/20250419223915/https://github.com/bug400/pyalc7t))

The original's copyright notices remain in the source files. Like the original, this program is free software
under the GNU General Public License, version 2 or later.

## Beta – and a request

Version 0.9 is a beta. So far only the **ELV ALC 7000 Expert** (firmware 1.6, with NiMH and NiCd batteries: reading; charge, discharge, discharge/charge, test and refresh started from the program; stopping at the device is detected) and the **Dymo LabelWriter
320** with label 11353 have been checked on real hardware. All other chargers have been checked with the built-in
emulator and many documents – **writing to them stays locked until a device test, reading works.**

If you own one of the supported chargers, your feedback helps a lot: run the driver test (menu **Device → Driver
test …**) and open a [GitHub issue](https://github.com/8818freak/Akku-Werkzeug/issues) with the report it produces.
The report contains the device, its firmware, the program version and an excerpt of the raw data – **no personal
data**. Please do not put e-mail addresses into issues or files.

## Documents and files wanted

For some devices we still lack documents. Manuals, software, firmware files, measurement recordings or experience
help a lot – especially for:

- **ELV ALC 9000** (including the data logger software),
- **ELV ALC 5000** with firmware 1.x,
- **ELV ALC 8000 / 8500** with firmware 1.2 to 1.4,
- **ELV ALC 8000-2 / 8500-2** with firmware 1.00 to 1.03.

Please send them by **e-mail** to telefonmann (at) telefonanleitungen (dot) de. Everything is used only for
analysis, to make the drivers safer, and is **never passed on or published**. Please only send what you lawfully
own. **Please do not attach files to GitHub issues** (issues are public) – use them only for hints and driver test
results.

## What it does

- **Chargers:** reads values and curves live, several chargers at the same time, programs and starts them
  (where unlocked), quick start per channel, remaining time, safety checks before every start (e.g. at most 1 C).
- **Battery management:** every battery with number and label (DataMatrix/QR, label printing), life history,
  capacity and internal resistance over all processes, health rating with findings and recommendations,
  reminders (storage charge, care, capacity test), place of use, guest batteries, battery type search by
  properties with ranking, attribute “flat top” (no positive nub) with a contact hint on “no battery” and “FT” on the
  label.
- **Charging pilot:** scan or type the battery number, choose a purpose (“fill up”, “discharge, then charge” …)
  – the program suggests program and currents and waits for a free channel.
- **Analysis:** runs on top of each other, statistics, capacity trend with forecast, export as CSV/PNG/PDF,
  test report as PDF.
- **Web page and service:** the same views in the browser (overview, charging pilot, batteries, analysis,
  notifications, settings/account) with user accounts and rights (roles viewer, simple, operator, administrator;
  configurable password rules, by default only a recommendation; “Accesses and phones” lists and revokes every
  access); runs without a screen as a service.
- **Role “Simple” (Einfach):** strongly simplified interface on the web page and in the app for occasional users –
  scan the battery, insert it, start with the charging pilot's suggestion, traffic-light tiles, “battery removed”, label.
- **Android app:** overview, charging pilot, battery list and details, notifications – talks only to your own
  computer in the home network (no Google services, no internet).
- **Chargers without an interface (manual entry):** enter processes by hand – device, slot, program with the name
  on the device, amount and what the final value shown means according to the manual; the charging pilot says what
  to set on the device. Twenty such devices are described (among them ELV ALC 9000, ALC 1000/1010/2000 Expert,
  ALM 7000/7002/7003, RIM 1000, Powerex MH-C9000, XTAR VC8, Opus BT-C3100); nothing is ever sent to them.
- **Internal resistance by hand (four-wire):** with pulse current, state of charge and temperature, kept apart from
  the estimates; a clear warning as long as no reverse-polarity protection of the Ri sockets is documented.
- **Device descriptions:** front panel and display of almost all devices, trade names with order numbers, checked
  sources, reverse-polarity protection documented per device; programs named uniformly with the name on the device
  (“Measure capacity (on the device: Refresh)”).
- **Labels:** printer per label kind, the question “Please load roll X”, a table per form factor with preview, battery
  number always in plain text; all label notices in one list, answerable from any interface.
- **Own names and location** per charger and channel; shown with manufacturer · type · firmware below.
- **Firmware notice:** if the device firmware is older than the newest known one, the program names where to get it
  (archived copy and manufacturer address), the update tool and warnings; if the driver does not cover the reported
  firmware, it warns – nothing is ever installed or blocked.
- **Caution built in:** writing with drivers not checked on a device is locked until unlocked per device; before the
  first start with such a driver the program shows the values and asks once.
- **Raspberry Pi:** Debian package and test image for the service without a screen; from package 0.9.3 on, updates via
  the setup page without a new SD card, with a backup first and automatic roll-back (update search off by default);
  display of the power supply (under-voltage, throttling) and safely ejecting USB drives.
- **Connections (off by default):** MQTT, Home Assistant, IP-Symcon, AGFEO, webhook; temperature sensors.
- German and English (numbers with the decimal separator of the language); more languages can be added as plain
  text files.

### Desktop (macOS)

![Main window with four channels of an ALC 7000 Expert](bilder/desktop_main_window_en.png)

### Web page

![Battery list in the web page, sortable and filterable](bilder/web_batteries_en.png)

### Android app

<img src="bilder/app_overview_en.png" alt="App: overview with live channels" width="240"> <img src="bilder/app_batteries_en.png" alt="App: battery list" width="240"> <img src="bilder/app_pilot_en.png" alt="App: charging pilot" width="240">

## Test status: what has been checked, and how

Three levels:

- **Real device** – checked on the real device.
- **Emulator / test data** – checked only with the built-in emulator, automatic tests or test data (and the
  documents, see next section) – never on the real device.
- **Not tested** – not checked at all.

**Locked** means: the program does not send these commands (or only after an explicit release per device).

### Chargers

| Device | Reading | Writing / starting | Locked |
|---|---|---|---|
| ELV ALC 7000 Expert | **Real device** (firmware 1.6, 43 checks passed, 2026-12-26) | on the real device (FW 1.6) with NiMH and NiCd: charge, discharge, discharge/charge, test and refresh started from the program, stopping at the device is detected; lead-acid not tested. Still open: formal write test in the driver test, cycling/forming, high current on channels 1/2, removing the battery (fault case), power failure/restart | not locked |
| ELV ALC 8500-2 Expert, Voltcraft ALC 8500 Expert, robbe ALC 8500-2 Expert | Emulator / test data | Emulator / test data | writing locked until device test; storage voltage additionally locked |
| ELV ALC 8500 Expert (1st generation) | Emulator / test data | Emulator / test data | writing locked until device test |
| ELV ALC 8000 / 8000 Plus | Emulator / test data | Emulator / test data | writing locked until device test (channel numbering unclear in the sources) |
| ELV ALC 5000 Mobile | Emulator / test data | Emulator / test data | writing locked until device test; setting the clock additionally locked |
| ELV ALC 3000 PC | Emulator / test data | Emulator / test data | writing locked until device test; transponder commands additionally locked |
| ELV ALM 7004 / 7006 / 7010 / 9010 M | Emulator / test data | Emulator / test data | writing locked until device test; ALM 7010 Li-ion writing locked permanently |
| SkyRC MC3000 (USB and Bluetooth LE) | Emulator / test data | Emulator / test data | writing locked until device test; firmware-update and calibration-erasing commands are never sent; factory reset only after confirmation |

The data logger, device memory, temperature and settings backup of the ALC 8500-2/8500/8000/5000/3000 are also at
the level “emulator / test data”.

### Other parts

| Part | Level | Remark |
|---|---|---|
| Desktop program on macOS | **Real device** | with the ALC 7000 Expert |
| Dymo LabelWriter 320 with label 11353 | **Real device** | printed DataMatrix read back with a scanner app |
| Android app | **Real device** (Pixel 9 Pro) | on a real phone (Pixel 9 Pro, GrapheneOS) with real data from the Mac: all tabs, battery details, type search, language, adding batteries, start from the phone; scanning real labels with the camera not tested |
| Web page and service | Emulator / test data | on the Mac |
| Windows | Emulator / test data | in a virtual machine with an emulated charger; no real charger yet |
| Linux | Emulator / test data | only reproduced on the Mac |
| Raspberry Pi (package, image) | Emulator / test data | built and checked on the Mac; real Pi hardware not tested |
| Manual entry, Ri by hand, devices without an interface (0.9.4) | Emulator / test data | operating test on the Mac; device descriptions from manuals and evidence only |
| MQTT, Home Assistant, IP-Symcon, AGFEO, webhook | Emulator / test data | with an own test broker; real installations not tested |
| Other label printers and formats (Dymo 400/450/550, Brother, Zebra, A4 sheets) | **Not tested** | only preview and PDF |
| Printing under Windows | **Not tested** | print dialog and PDF only |
| Temperature sensors (TEMPer USB, DS18B20) | **Not tested** | no device available |

## How we made sure the drivers are right

Only one of the supported chargers was available to us. For all others we collected everything we could find
and compared it per device:

- **Other programs:** We analysed at least 30 other programs – the device makers' own software in several
  versions and at least 25 free programs and projects by at least 20 different authors. None of them was run; only
  interface facts were taken over, no third-party code.
- **Forums:** In addition, at least 15 forum threads from several specialist forums – including interface captures
  from real devices – and the manufacturer's FAQ collections.
- **Manuals, articles, data sheets:** We also worked through at least 40 operating, assembly and software
  manuals – often in several editions that we compared with each other –, at least 35 magazine articles including
  one independent test report, and at least 10 data sheets and technical data pages in different revisions.
- **Firmware analysis:** Where the firmware is available unencrypted, we analysed it statically (one device, two
  firmware versions). Where it is encrypted, we only evaluated its structure and behaviour (one device in five
  versions, another sharing the same files). No firmware was flashed or modified.
- **Cross-check:** We cross-checked all results per device – 161 individual findings in total (as of the first release, 0.9.2). 121 of them agree
  with the driver or are deliberately covered by the more cautious value; 40 differed or were open and were fixed,
  researched further or turned into check points of the driver test. Where sources contradict each other, the more
  cautious value always applies until a device test confirms it. The result: a write lock for every driver not yet
  tested on a real device (12 of 13 models with an interface), at least 12 separate locks or confirmations for risky commands, and 44
  check points in the driver test.

<details>
<summary>Per device</summary>

- **ALC 7000 Expert:** Maker's software, two free programs, manual in at least eight editions, four magazine
  articles (one an independent test report); 8 findings, 7 of them consistent or implemented more cautiously.
  Reading confirmed on a real device.
- **ALC 8500-2 Expert (with Voltcraft and robbe):** Maker's software in three versions, several free programs (two
  with captures from real devices), manual in four editions from the maker plus distributor versions in several
  languages, three protocol articles, data sheets, at least nine forum threads; firmware encrypted (structure
  only). 42 device-specific findings, 34 of them consistent or implemented more cautiously, the rest kept as test
  check points. Writing locked until a device test.
- **ALC 8500 Expert, 1st generation:** Manual in two editions, eight-part article series with protocol
  description, one forum capture from a real device; 3 device-specific findings, open record lengths are checked
  on connect. Writing locked.
- **ALC 8000 / 8000 Plus:** Manual in three editions including schematic, articles, data sheet; the channel index
  was contradictory in the sources and is checked read-only on the device first. Writing locked.
- **ALC 5000 Mobile:** Manual in three editions, at least five articles, two forum threads; protocol from one source
  line only, hence seven check points in the driver test and the more cautious voltage limit for channel 2.
  Writing locked.
- **ALC 3000 PC:** One free program, manual, at least five articles with protocol description; five check points,
  special commands locked separately. Writing locked.
- **ALM 7004 / 7006 / 7010 / 9010 M:** Three independent programs (two from the maker, one free), manuals in
  several editions, at least eleven magazine articles, owner reports from forums; 32 findings, 24 of them
  consistent or implemented more cautiously; ten check points. Writing locked, one unclear battery type
  permanently.
- **SkyRC MC3000:** Maker's software in three parts, at least 17 free programs (at least five tested on real devices
  across four firmware versions), manual in four editions, static analysis of the firmware in two versions; 33
  findings, 25 of them consistent or implemented more cautiously, all others fixed or kept as check points.
  Dangerous commands are locked permanently, writing until a device test.

</details>

**Honestly:** No amount of documentation replaces a test on the real device. That is why the program can only read
from every device we have not yet connected ourselves – writing and starting stay locked until a driver test on the
device has been passed. Never leave charging batteries unattended.

## Download

From the [GitHub releases](https://github.com/8818freak/Akku-Werkzeug/releases) (version 0.9.4, pre-release):

| File | Content |
|---|---|
| `Mathias Akku-Werkzeug Ver. 0.9.4 Mac.dmg` | program for macOS 11 or later |
| `Mathias Akku-Werkzeug Ver. 0.9.4 Win.zip` | program for Windows 10/11 (64 bit) |
| `Akku-Werkzeug-0.9.4.apk` | Android app |
| `…Bedienungsanleitung-DE/EN.pdf` | user manual (program, web page, app), German / English |
| `…Einrichtung-und-Verwaltung-DE/EN.pdf` | setup and administration, German / English |
| `…Schnittstellen-und-Treiber-DE/EN.pdf` | interfaces and drivers, incl. test status per device, German / English |
| `…Kurzbeschreibung-DE/EN.pdf` | short description, German / English |
| `…Ladelexikon-DE/EN.pdf` | charging lexicon (terms around charging), German / English |
| `Mathias Akku-Werkzeug Ver. 0.9.4 Pi.akkuupdate` | update for the service on the Raspberry Pi (from Pi package 0.9.3 via the setup page) |

On telefonanleitungen.de there is the [program page](https://www.telefonanleitungen.de/akku-werkzeug) (program after logging in) and the manuals as PDF
(freely) in the GitHub releases and in the [download area `Verschiedenes/Mathias Akku-Werkzeug`](https://www.telefonanleitungen.de/downloads/Verschiedenes/Mathias%20Akku-Werkzeug). Linux and the Raspberry Pi package are built from source (see
below). All changes are listed in the [changelog](CHANGELOG.en.md) ([Deutsch](CHANGELOG.md)).

## Installation

- **macOS:** open the `.dmg` and drag the app into *Applications*. The app is self-signed but not notarised: on
  first launch choose *Open Anyway* under *System Settings → Privacy & Security*.
- **Windows:** unpack the ZIP to a folder of your choice and start `Mathias Akku-Werkzeug.exe`
  (`Akku-Werkzeug-Konsole.exe` is the same with a console window, e.g. for the service). On a SmartScreen warning
  choose *More info → Run anyway*. USB serial adapters may need their vendor driver; the port is then called
  `COM3`, `COM4` …
- **Android:** copy the APK to the phone and open it; Android asks whether to allow *Install unknown apps* for the
  file manager or browser. The app needs the program (or the service) running on a computer in your home network.
- **Linux / Raspberry Pi:** from source, see below.

The details – first start, connecting chargers, users and rights, service, app pairing – are in the manuals.

## Update check

Help → *Check for updates …* can look up on GitHub whether a newer version exists. **It is switched off by default**
and only works after your explicit consent. For the check the program sends one single request to GitHub
(api.github.com) and only asks for the list of published versions – no data about your computer, your batteries or
your chargers is sent. You can choose individually what to look for: the program, the Android app and every manual
PDF per language. Findings are **only reported**; downloading happens only after you confirm, and nothing is ever
installed automatically. The Android app gets the notice via the computer; it is installed there only after
confirming on the phone.

## Building from source

Requires Python 3.12. Builds always happen on the respective system.

```sh
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python src/start.py                      # run without building
venv/bin/pyinstaller --noconfirm ALC7000.spec     # macOS -> dist/Mathias Akku-Werkzeug.app
```

- **Windows:** double-click `windows\bauen.bat` (Python 3.12 x64 with “Add python.exe to PATH”); it builds with
  fixed package versions from `windows/requirements-win.txt` and `ALC7000-win.spec`. Details:
  [windows/LIESMICH.md](windows/LIESMICH.md).
- **Linux:** `./alc7000-linux.sh` starts directly from source (creates its own venv); a folder to pass on is built
  with `ALC7000-linux.spec`. The user needs to be in the group `dialout` for serial ports.
- **Android:** `android/build.sh` – raw Android SDK build without Gradle. By default it signs with a test key; for
  an own key pass `KEYSTORE=… KS_PASS=…`. Details: [android/LIESMICH.md](android/LIESMICH.md).
- **Raspberry Pi:** `pi/deb/bauen.py` builds the Debian package for the headless service (pure Python, architecture
  “all”), `pi/abbild/abbild_bauen.sh` a test image. Details: [pi/LIESMICH.md](pi/LIESMICH.md).
- **Tests:** `tests/` – they need no hardware (emulators and test data).

Without a charger you can try everything with the built-in emulator (e.g.
`venv/bin/python -m pyalc7t.emulator alc8500-2 /tmp/tty.txt`, run from `src/`).

## License

Free software under the [GNU General Public License, version 2 or later](src/LICENSE) – like the original.

© 2026 Mathias Herbers (8818freak), [Telefonanleitungen.de](https://www.telefonanleitungen.de) ·
original parts © Joachim Siebold (pyALC7T) and Frank Steinberg (ALC7t).
PySide6/Qt are licensed under the LGPL-3.0, pyserial, hidapi and bleak under their own free licences.
The text of the charging lexicon (`src/pyalc7t/Manual/lexikon/`: lexikon.toml and the pages and PDFs built from it)
is licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), © 2026 Mathias Herbers (8818freak).

Questions and bug reports: please as a [GitHub issue](https://github.com/8818freak/Akku-Werkzeug/issues), ideally
with the driver test report.
