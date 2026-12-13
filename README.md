# PIWOS Public

[![PIWOS Tests](https://github.com/FernSchoenberg/piwos-public/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/FernSchoenberg/piwos-public/actions/workflows/tests.yml)
[![Static code analysis grade](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FFernSchoenberg%2Fpiwos-public%2Fmain%2Fgrade.json)](https://github.com/FernSchoenberg/piwos-public/actions/workflows/static-analysis.yml)

> [!WARNING]
> **Aviation Safety Disclaimer — Not for Operational Use**
>
> PIWOS is intended for informational and educational purposes only. No guarantee is made regarding the accuracy, completeness, or timeliness of its data. **Do not use PIWOS for flight go/no-go decisions, navigation, or other operational decisions.**
>
> PIWOS is not listed among the preflight briefing resources in [FAA AC 91-92, Appendix A](https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_91-92.pdf#page=17) and should not be relied upon to satisfy either preflight or in-flight weather requirements. Obtain and verify current weather through official FAA/NWS sources, such as Flight Service or the Aviation Weather Center.

## Requirements

| Component | Requirement |
| --- | --- |
| Hardware | Raspberry Pi with a connected display and suitable power supply. |
| Operating system | Raspberry Pi OS Desktop; 64-bit recommended. |
| Python | Python 3.10 or later recommended, with Tkinter (`python3-tk`). |
| Internet | Required for live weather, aircraft tracking, map tiles and GitHub updates. |
| Software | Git and timezone data (`tzdata`); ecCodes and netCDF4 are optional for airport-METAR-only use and needed for supported regional weather features. |

### Estimated CPU and RAM usage

The following estimates are based on measurements of the private PIWOS version running on a
Raspberry Pi 4 Model B (4 GB RAM). They are representative of the shared application design,
not independently verified benchmarks of the public version.

| Operating condition | PIWOS RAM usage (RSS) |
| --- | ---: |
| Fresh startup | ~151 MiB |
| Normal weather display | ~147–152 MiB |
| Tracking one aircraft, without precipitation radar | ~156 MiB |
| Extended runtime, before restart | ~246 MiB |
| Precipitation radar active after several display cycles | ~298 MiB |

- **CPU:** Approximately 4–6% of one CPU core during ordinary operation after startup.
  A later reading with precipitation radar active showed a process-lifetime average of ~13%
  of one core. These are cumulative process averages, not instantaneous or peak CPU measurements.
  Startup and radar processing can temporarily require more CPU.
- **RAM:** Budget approximately 150 MiB for the basic weather display and 300 MiB or more
  for extended operation with precipitation radar. RSS includes shared resident memory.
  Allow additional memory for Raspberry Pi OS Desktop and any other applications.
- **Older Raspberry Pi models:** The 256 MB variants are now estimated to be unlikely
  to run PIWOS reliably. The 512 MB variants may be compatible with a lightweight desktop
  and limited performance, particularly when radar is active. Neither capacity has been
  verified by hardware testing.

These measurements are snapshots, not maximum resource requirements. Actual usage varies
with display resolution, enabled features, cached data, aircraft activity and runtime.

### Raspberry Pi model compatibility

The estimates below assume a compatible Raspberry Pi OS installation, Python/Tkinter,
a display and network access. They are based on hardware capabilities, not benchmarks.
**Tested on hardware:** ✅ = PIWOS has been successfully run on the listed hardware in a test environment. A blank cell means it has not yet been tested, not that it is incompatible or failed a test.
Successful testing does not mean every feature or RAM variant has been independently tested.
Higher-RAM variants of the same model are considered very likely compatible when a lower-RAM
variant has passed testing; this is an inference, not a hardware test. The testing column remains
blank for untested rows. Expand a model below to see its individual RAM capacities, estimated compatibility and hardware test results.

<table>
<thead><tr><th>Raspberry Pi model — expand to view compatibility</th></tr></thead>
<tbody>
<tr><td>
<details>
<summary><strong>Raspberry Pi 1 Model A</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 1 Model A | 256 MB | Unlikely; insufficient memory for reliable desktop operation |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi 1 Model B</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 1 Model B (256 MB) | 256 MB | Unlikely; insufficient memory for reliable desktop operation |  |
| Raspberry Pi 1 Model B (512 MB) | 512 MB | Possibly; lightweight desktop and limited performance |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi 1 Model A+</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 1 Model A+ (256 MB) | 256 MB | Unlikely; insufficient memory for reliable desktop operation |  |
| Raspberry Pi 1 Model A+ (512 MB) | 512 MB | Possibly; lightweight desktop and limited performance |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi 1 Model B+</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 1 Model B+ | 512 MB | Possibly; lightweight desktop and limited performance |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi 2 Model B</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 2 Model B | 1 GB | Likely; radar may be slow |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi 3 Model B</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 3 Model B | 1 GB | Likely |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi 3 Model B+</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 3 Model B+ | 1 GB | Likely |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi 3 Model A+</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 3 Model A+ | 512 MB | Possibly; lightweight desktop and limited performance |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi 4 Model B</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 4 Model B (1 GB) | 1 GB | Likely |  |
| Raspberry Pi 4 Model B (2 GB) | 2 GB | Likely |  |
| Raspberry Pi 4 Model B (3 GB) | 3 GB | Likely |  |
| Raspberry Pi 4 Model B (4 GB) | 4 GB | Likely | ✅ |
| Raspberry Pi 4 Model B (8 GB) | 8 GB | Likely; Very likely compatible — same model tested with lower RAM capacity |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi 5</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 5 (1 GB) | 1 GB | Likely |  |
| Raspberry Pi 5 (2 GB) | 2 GB | Likely |  |
| Raspberry Pi 5 (4 GB) | 4 GB | Likely |  |
| Raspberry Pi 5 (8 GB) | 8 GB | Likely |  |
| Raspberry Pi 5 (16 GB) | 16 GB | Likely |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Zero</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Zero | 512 MB | Possibly; lightweight desktop, limited performance, USB network adapter needed |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Zero W</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Zero W | 512 MB | Possibly; lightweight desktop and limited performance |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Zero WH</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Zero WH | 512 MB | Possibly; lightweight desktop and limited performance |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Zero 2 W</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Zero 2 W | 512 MB | Possibly; lightweight desktop and limited performance |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Zero 2 W with headers</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Zero 2 W with headers | 512 MB | Possibly; lightweight desktop and limited performance |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi 400</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 400 | 4 GB | Likely |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi 500</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 500 | 8 GB | Likely |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi 500+</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 500+ | 16 GB | Likely |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Compute Module 1</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Compute Module 1 | 512 MB | Possibly; lightweight desktop and limited performance |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Compute Module 3 / 3 Lite</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Compute Module 3 / 3 Lite | 1 GB | Likely |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Compute Module 3+ / 3+ Lite</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Compute Module 3+ / 3+ Lite | 1 GB | Likely |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Compute Module 4 / 4 Lite</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Compute Module 4 / 4 Lite (1 GB) | 1 GB | Likely |  |
| Raspberry Pi Compute Module 4 / 4 Lite (2 GB) | 2 GB | Likely |  |
| Raspberry Pi Compute Module 4 / 4 Lite (4 GB) | 4 GB | Likely |  |
| Raspberry Pi Compute Module 4 / 4 Lite (8 GB) | 8 GB | Likely |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Compute Module 4S / 4S Lite</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Compute Module 4S / 4S Lite (1 GB) | 1 GB | Likely |  |
| Raspberry Pi Compute Module 4S / 4S Lite (2 GB) | 2 GB | Likely |  |
| Raspberry Pi Compute Module 4S / 4S Lite (4 GB) | 4 GB | Likely |  |
| Raspberry Pi Compute Module 4S / 4S Lite (8 GB) | 8 GB | Likely |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Compute Module 5 / 5 Lite</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Compute Module 5 / 5 Lite (2 GB) | 2 GB | Likely |  |
| Raspberry Pi Compute Module 5 / 5 Lite (4 GB) | 4 GB | Likely |  |
| Raspberry Pi Compute Module 5 / 5 Lite (8 GB) | 8 GB | Likely |  |
| Raspberry Pi Compute Module 5 / 5 Lite (16 GB) | 16 GB | Likely |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Pico / Pico H / Pico W / Pico WH</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Pico / Pico H / Pico W / Pico WH | 264 KB SRAM | ❌ — microcontroller, cannot run the required Linux desktop application |  |

</details>
</td></tr>
<tr><td>
<details>
<summary><strong>Raspberry Pi Pico 2 / Pico 2 W (including header variants)</strong></summary>

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi Pico 2 / Pico 2 W (including header variants) | 520 KB SRAM | ❌ — microcontroller, cannot run the required Linux desktop application |  |

</details>
</td></tr>
</tbody>
</table>

**Help improve this table:** [Submit a hardware compatibility report](https://github.com/FernSchoenberg/piwos-public/issues/new?template=hardware-compatibility.yml).
A free GitHub account is required; no Git or Markdown knowledge is needed. Reports of
successful runs, limitations and failures are welcome. Reports are reviewed before
the table changes. For maintainers: review the report, then run the **Hardware compatibility
reports** workflow manually with its issue number to propose a README pull request.
Merge the pull request only after reviewing the evidence.

Older 32-bit boards require a compatible 32-bit OS and may need a minimal desktop
environment rather than the standard Desktop image. The 256 MB models in particular
may have insufficient usable RAM once the operating system and graphics are loaded.
Compute Modules require a suitable carrier board. No untested configuration is
guaranteed to run PIWOS, and a successful basic weather display does not establish
smooth radar performance.

Hardware specifications: official Raspberry Pi documentation for
[classic boards](https://www.raspberrypi.com/documentation/computers/sbcs.html),
[Zero models](https://www.raspberrypi.com/documentation/computers/zero.html),
[keyboard computers](https://www.raspberrypi.com/documentation/computers/keyboard-computers.html),
[Compute Modules](https://www.raspberrypi.com/documentation/computers/compute-module.html)
and [Pico microcontrollers](https://www.raspberrypi.com/documentation/microcontrollers/pico-series.html).

A Raspberry Pi aviation-style weather and aircraft display for **your own configured airport**.
It displays the airport's current observations, flight category, UTC and local times, daylight
events, lightning, precipitation radar, and an optional aircraft watchlist.

**Setup legend (used throughout this guide)**

- **REQUIRED INPUT** — This variable is required to be setup to run PIWOS
- **OPTIONAL INPUT** — This variable is optional because its either extra info, or PIWOS can get the info if not provided.
  When an optional feature is enabled, some of its inputs are required for that feature.

Only three airport JSON fields are mandatory: `icao`, `latitude`, and `longitude`.
Set your airport name and timezone too for the most useful display; those two are optional.

## 1. Install on Raspberry Pi OS Desktop

Use a Raspberry Pi with a display and internet connection. A 64-bit Raspberry Pi OS Desktop installation
and Python 3.10 or later are recommended. Open Terminal on the Pi or connect with SSH for setup.

**COPY AS IS** for the standard installation. **OPTIONAL INPUT:** if you choose a different install
directory, replace `~/piwos-public` consistently in the clone, launch, autostart and update commands
throughout this guide. The ecCodes and netCDF4 packages are optional for airport-METAR-only use;
the command installs them for the regional weather features.

```bash
sudo apt update
sudo apt install -y git python3 python3-tk python3-eccodes python3-netcdf4 tzdata
git clone https://github.com/FernSchoenberg/piwos-public.git ~/piwos-public
cd ~/piwos-public
mkdir -p ~/.config/piwos-public
cp -n airport.example.json ~/.config/piwos-public/airport.json
cp -n aircraft.txt ~/.config/piwos-public/aircraft.txt
nano ~/.config/piwos-public/airport.json
```

The repository is public: no GitHub account, deploy key, or password is needed to clone it over HTTPS.
The sample config uses **illustrative coordinates and a placeholder identifier**; replace them before
using live mode. The `-n` option avoids overwriting an existing setup. Do not edit tracked files for
personal settings, because local tracked changes prevent automatic updates.

## 2. Airport configuration

Edit `~/.config/piwos-public/airport.json`. Use valid JSON (double quotes, no comments or trailing commas).
The included template is valid, copyable JSON. The values below are examples, not a real airport
configuration. **REQUIRED INPUT:** replace `KZZZ`, `40.0`, and `-75.0` with your airport's
identifier, latitude and longitude. **OPTIONAL INPUT:** replace `Your Airport` and
`America/New_York` with your airport's actual name and timezone, or omit those fields to use
the defaults. The remaining fields can stay as shown unless you want the associated feature.
Use the status column below to determine what to edit; do not add comments to the JSON.

```json
{
  "icao": "KZZZ",
  "name": "Your Airport",
  "latitude": 40.0,
  "longitude": -75.0,
  "elevation_m": null,
  "timezone": "America/New_York",
  "awos_url": "",
  "observation_max_age_minutes": 75,
  "nearby_max_distance_nm": 50,
  "aircraft_file": "aircraft.txt",
  "overlay_file": "overlay.kml",
  "airport_layout_file": null
}
```

| Field | Input status | Value / default |
| --- | --- | --- |
| `icao` | **REQUIRED INPUT** | **Replace `KZZZ`.** Actual ICAO code (four characters), or the airport's three/four-character local identifier when it has no ICAO code. The official METAR service requires a reporting station ID. |
| `latitude` | **REQUIRED INPUT** | **Replace `40.0`.** Airport latitude in decimal degrees, −90 to 90. North positive, south negative; use the airport coordinates, not the Raspberry Pi's location. |
| `longitude` | **REQUIRED INPUT** | **Replace `-75.0`.** Airport longitude in decimal degrees, −180 to 180. East positive, west negative. |
| `name` | **OPTIONAL INPUT** (recommended) | Replace `Your Airport` with the human-readable airport name. Omit for the identifier as the display name. |
| `timezone` | **OPTIONAL INPUT** (recommended) | Replace `America/New_York` with the airport's IANA timezone, e.g. `America/Chicago`, `Europe/London`, `Australia/Sydney`. Drives local offset, daylight events and dimming. Defaults to `UTC` if omitted. |
| `elevation_m` | **OPTIONAL INPUT** | Numeric field elevation in metres AMSL (feet × 0.3048, range −500 to 9000 m). Default `null` lets Open-Meteo use its own elevation estimate. |
| `awos_url` | **OPTIONAL INPUT** | Direct airport-operated HTTP(S) URL returning a timestamped raw METAR/SPECI or JSON containing one. Default `""` uses automatic METAR lookup. Do not embed credentials. |
| `observation_max_age_minutes` | **OPTIONAL INPUT** | Maximum age of an online observation in minutes. Integer 15–120; default `75` accommodates hourly METARs. |
| `nearby_max_distance_nm` | **OPTIONAL INPUT** | Maximum nearby METAR fallback radius in nautical miles. Number 0–200; default `50`; `0` disables fallback. |
| `aircraft_file` | **OPTIONAL INPUT** | Custom local watchlist path. Default `"aircraft.txt"`; leave the file blank for no watched aircraft. Relative paths resolve from the airport JSON directory; absolute paths are also supported. |
| `overlay_file` | **OPTIONAL INPUT** | Custom local KML path. Default `"overlay.kml"`, relative to the airport JSON directory. An absolute path is supported; a missing file or `null` disables the overlay. |
| `airport_layout_file` | **OPTIONAL INPUT** | Local airport geometry JSON path, relative to the airport JSON directory or absolute. Default `null` uses a standard airport marker. |
| `us_regional_feeds` | **OPTIONAL INPUT** | Boolean `true` or `false` (not quoted). Absent from the template because it defaults automatically based on location: enabled within the contiguous-US bounding box. Set `false` if the regional products do not serve your airport. |

**Minimal live configuration:** if you prefer, keep only the three required fields in the JSON and
the application will use every omitted field's default. The example name and timezone in the
full template are placeholders, not the omission defaults.

Restart after changing the airport config. **OPTIONAL INPUT:** use `PIWOS_CONFIG` to select a different
file before launch; replace the path in `PIWOS_CONFIG=/absolute/path/to/airport.json` with the actual
path to your own JSON. Leave it unset for `~/.config/piwos-public/airport.json`. Live mode refuses to start without
a config. Demo and offline tests can run without one. Never put credentials in the JSON or commit
personal settings to a repository.

## 3. How weather is sourced

PIWOS checks these sources in order of **display priority**:

1. **Airport's online AWOS (optional):** If `awos_url` is set, try that exact endpoint. This can be
   the airport's raw METAR text endpoint, a public HTML page containing a complete METAR/SPECI on a
   single line, or a JSON object/array containing the raw string in `rawOb`, `metar`, or `raw_text`.
   Example response format (fictional station/report):
   ```
   METAR KZZZ 011855Z 27008KT 10SM SCT035 BKN080 04/M02 A3012
   ```
   **OPTIONAL INPUT:** set `awos_url` to the actual raw report/data endpoint rather than the airport's homepage.
   The fictional METAR above illustrates the endpoint response; it is not a value to paste into your config.
   A timestamp, matching station and usable wind, visibility and ceiling are required. Arbitrary
   decoded-only or JavaScript-rendered pages, audio streams, login-protected pages and unstructured
   text require a provider-specific adapter; PIWOS does not blindly scrape/search the web or invent observations.
2. **NOAA/NWS Aviation Weather Center:** Automatically queries
   [the public METAR API](https://aviationweather.gov/data/api/) using the configured station ID.
   No key required. Selects the freshest valid same-station observation. Requests run approximately
   every two minutes, with backoff on failure.
3. **ATIS Relay (optional):** If a key is supplied, a recent timestamped AWOS transcript can supplement
   model-derived readings when identity, age, category and reported weather agree.
   It is *not* an official METAR. This fallback is intentionally conservative; an unverified,
   conflicting or incomplete transcript is not used.
4. **NOAA RTMA / Open-Meteo:** Background model/analysis feeds supply fallback estimates.
   RTMA provides ceiling and visibility in its supported US region. Open-Meteo supplies additional
   weather globally. Missing or stale category inputs result in UNKNOWN rather than an assumed VFR.
   Outside the supported regional coverage, a same-station METAR is important for a full flight
   category; Open-Meteo does not provide a suitable observed ceiling by itself.
5. **Nearest usable airport METAR:** If no fresh same-station report is available and local
   core weather is incomplete or stale, PIWOS checks the official AWC current METAR cache,
   selects the geographically closest other reporting station within the configured
   `nearby_max_distance_nm` radius, and displays that station’s observation. The station,
   coordinates, timestamp and required fields are validated. The default age limit is
   75 minutes; the same `observation_max_age_minutes` setting applies. No API key required.
   Requests run every five minutes only while the fallback is needed; manual refresh
   respects a one-minute minimum and rate-limit responses. Normal local weather resumes
   automatically when it becomes available.

Fresh airport observations determine the category and displayed observation readings even if the model
disagrees. Missing nonessential observed readings stay unavailable instead of being silently mixed
with model values. The source and age are visible on the dashboard and via `--once`. METAR cloud
amounts provide approximate cloud-cover percentages, not measured total cloud fraction. A reported
clear or non-ceiling sky is shown as “No ceiling reported”; no specific AWOS sensor height is assumed.
A nearby fallback is labeled with its station identifier and the footer shows its distance
and observation time. Its category, weather readings, background and icon describe **that
other station**, not the configured airport. The radar and mini map draw a gold star at
its reported location, expanding the overview if needed; a single-aircraft following view
shows a labeled off-map marker when the station lies outside the view. The star disappears
on return to local weather. The map overlays, lightning, precipitation and daylight times
stay centered on the configured airport. If no valid nearby report is in range, missing
data remains unavailable. The raw METAR is printed in `--once` mode when available. METAR files and webpages may be stale even
when the network is connected; check the displayed observation timestamp.

Regional optional products: NOAA GOES-19 GLM lightning (last 30 minutes) and Iowa Environmental
Mesonet NEXRAD mosaic/radar animation. These are regional products, not worldwide services, and
are disabled outside the default US region unless explicitly enabled. Lightning/radar unavailable
is not evidence of clear conditions. Radar displays observed imagery with an age warning after
15 minutes and suppresses images older than 60 minutes. No extra paid API keys are needed.
Provider availability and terms can change; review their usage conditions.

### Optional API key: ATIS Relay

You can run **without any API keys**. If desired, sign in at [ATIS Relay](https://atisrelay.com/),
obtain your own API key using the provider's API/account settings and check your plan's allowances.
**OPTIONAL FEATURE:** the entire key setup below can be skipped. If you enable Relay,
your own API key is a **REQUIRED INPUT for that feature**. On your Pi, copy these commands as-is;
enter your actual key at the hidden `ATIS Relay key:` prompt when asked. `RELAY_KEY` is filled
automatically by that prompt; do not substitute the key into the commands.
The file is stored outside the checkout:

```bash
mkdir -p ~/.config/piwos-public
umask 077
read -rsp 'ATIS Relay key: ' RELAY_KEY; printf '\n'
printf '%s\n' "$RELAY_KEY" > ~/.config/piwos-public/atis-relay.key
unset RELAY_KEY
chmod 600 ~/.config/piwos-public/atis-relay.key
```

Alternatively, **OPTIONAL INPUT:** set the environment variable `ATIS_RELAY_API_KEY` to your own key for the application process using
your own secret-management mechanism. Do not put the key in source code, a Git remote, a screenshot,
a shared shell history, or the airport JSON. Remove the key file and unset the variable to disable
Relay. Restart after changing the key. The same optional key is used for destination lookups.
The application checks Relay at roughly five-minute intervals and uses an independent traffic
budget of 30 requests/day and 900/month; verify that your plan supports this. Destination lookups
are attempted once per airborne session, with reset after landing/expiry. No paid service is
required for the dashboard itself. The source APIs, ADS-B and OpenStreetMap are best effort,
and other applications using the same key can consume its quota.

## 4. Aircraft tracking and optional map overlays

**OPTIONAL FEATURE — aircraft watchlist.** The repository includes an intentionally empty
`aircraft.txt`. Copy it to your local configuration folder as in step 1, then edit **the local copy**.
**COPY AS IS** for the default watchlist path; if you set `aircraft_file` to a different path,
open that file instead:

```bash
nano ~/.config/piwos-public/aircraft.txt
```

**OPTIONAL INPUT:** enter one of your chosen US N-numbers per line; PIWOS calculates its Mode-S
address. For a registration that does not use the US N-number allocation, use the format
`REGISTRATION,HEXADDRESS` — **both placeholders must be replaced** with the aircraft's actual
registration and its corresponding six-digit Mode-S hexadecimal address. Blank lines and `#` comments are allowed. Leave it empty to disable watchlist queries. The watched aircraft's **fresh airborne** reports from adsb.fi rotate between weather
and radar every 15 seconds by default; precipitation can also trigger rotation. Empty/grounded lists
remain on weather. A feed failure or stale report is labeled unavailable, not proof aircraft are grounded.
Aircraft reports and destinations are not guaranteed, and may be outside the viewport.
On the radar and mini map, fresh off-screen aircraft with valid positions receive orange edge
pins showing registration, compass direction and distance in nautical miles from your configured
airport, and the aircraft's reported true ground track (TRK). The chevron points outward toward
the aircraft's location; its aircraft icon separately rotates to the reported ground track.
Unknown track is shown as unavailable. These pins do not change map zoom or invent positions;
on crowded or small displays a pin may not fit, but the full radar roster still lists the aircraft.

While a radar or mini map is active, the public adsb.fi geographic endpoint also polls
airborne traffic around the **airport coordinates in your own configuration** every ten seconds.
The query radius covers the configured airport/KML overview; only fresh positioned non-watchlist
contacts below the selected barometric altitude limit (15,000 ft by default) and inside
both the overview and displayed viewport appear. Gray icons show the registration, reported
flight identifier/callsign when distinct, ICAO aircraft type, and altitude on the full map
when space permits. The broadcast identifier is not necessarily a commercial flight number.
If registration is unavailable, the label shows the reported hex ID; UNK indicates an unavailable type.
Use Menu → Local traffic altitude to adjust the limit from 1,000 to 65,000 ft in 1,000 or
5,000 ft increments or reset to 15,000 ft. The setting is saved between restarts and applies
immediately without additional API requests. Orange watched aircraft retain their registration labels. Both groups use approximate type-specific silhouettes (single-engine, twin, jet,
airliner, helicopter, glider) rotated to reported track. Unknown types retain the generic icon.
Non-watchlist traffic does not change zoom, trigger page rotation, enter the roster, get off-map
pins or consume destination API requests. The shared ADS-B rate limiter protects both queries;
fixed overlays and watched contacts take priority in crowded views.

- **OPTIONAL INPUT — KML overlay:** To display your own practice areas and landmarks, save your own KML file as
  `~/.config/piwos-public/overlay.kml`. Standard KML polygon outer boundaries and point placemarks
  are supported. Supply your own placemark names and longitude/latitude coordinates. The default
  filename can be kept, or set `overlay_file` to your chosen path. With no KML, the map centers on the configured airport.
- **OPTIONAL INPUT — airport geometry:** To supply runway, taxiway, apron and building geometry, create your own JSON file such as
  `~/.config/piwos-public/airport_layout.json` and set `"airport_layout_file": "airport_layout.json"`
  in your airport configuration (replace the filename if you choose a different path).
  To enable the geometry feature, **REQUIRED INPUT for that feature:** supply the actual coordinates
  of every feature you want drawn. Shape coordinates are **[latitude, longitude]** (KML uses
  longitude, latitude). The following schema uses illustrative numbers — replace all sample
  coordinate pairs with your own, or leave unused feature arrays empty:

  ```json
  {
    "runways": [[[40.0, -75.005], [40.0, -74.995]]],
    "taxiways": [],
    "aprons": [],
    "buildings": []
  }
  ```

  Runways are two endpoints, taxiways are paths, and apron/building entries are polygons.
  Do not use an illustrative layout for navigation. The airport marker works without geometry.

Map tiles use OpenStreetMap's public tile service and local cache. Use in accordance with
[OpenStreetMap copyright](https://www.openstreetmap.org/copyright) and
[tile usage policy](https://operations.osmfoundation.org/policies/tiles/).
Radar overlays, KML, aircraft labels and optional airport geometry remain georeferenced to your own location.

## 5. Start and verify

From the Pi desktop Terminal, **COPY AS IS** if using the standard installation directory.
The offline test and one-shot weather commands are optional verification steps; launch PIWOS
with the last command. The `--fullscreen` option is optional.

```bash
cd ~/piwos-public
python3 piwos.py --test
python3 piwos.py --once
bash run-weather.sh --fullscreen
```

- **OPTIONAL** — `--test`: offline regression suite, tests portable fixtures, no live requests or display.
- **OPTIONAL** — `--once`: show current weather/source in Terminal; no display required (useful over SSH).
- **OPTIONAL** — `--demo VFR`: simulated weather, no live feeds. **REQUIRED INPUT for demo:** choose one category argument (`VFR`, `MVFR`, `IFR`, `LIFR`, or `UNKNOWN`).
- **OPTIONAL** — `--fullscreen`: fullscreen; omit for a resizable window.
- **OPTIONAL** — `--light`: light theme; default is dark. Use `--dark` to explicitly request dark mode.
- **OPTIONAL** — run `python3 piwos.py --help` to see command-line options.

Use `run-weather.sh` for automatic updates. Running the Python file directly is useful for local
testing but does not provide the Git update wrapper.

### Optional advanced launch variables

All of these may be left unset. If you use them, change only the value on the right of the
assignment; keep the variable name as written. The normal launcher needs none of them.

| Environment variable | Input status | Value / default |
| --- | --- | --- |
| `PIWOS_CONFIG` | **OPTIONAL INPUT** | Path to your airport JSON; defaults to `~/.config/piwos-public/airport.json`. |
| `ATIS_RELAY_API_KEY` | **OPTIONAL INPUT / secret** | Your own Relay key; overrides the key file when nonempty. Use the secure setup in section 3. |
| `WEATHER_PYTHON` | **OPTIONAL INPUT** | Python executable path for the launcher; defaults to `/usr/bin/python3`. |
| `WEATHER_UPDATE_INTERVAL` | **OPTIONAL INPUT** | Automatic update interval in seconds; positive integer, default `300` (five minutes). |
| `WEATHER_BRANCH` | **OPTIONAL INPUT** | Branch to fetch from this repository's origin; default `main`. Leave unchanged for normal public releases. |

## 6. Automatically launch at desktop login (optional)

This uses Raspberry Pi OS Desktop's XDG autostart. Keep the Pi set to boot into its desktop
session (desktop auto-login is optional; it is required for unattended graphical startup).
**OPTIONAL FEATURE:** create the shortcut over SSH as the normal Pi user.
**COPY AS IS** for the standard installation. **OPTIONAL INPUT:** change the launcher path
in the `Exec=` line if you installed elsewhere; change the `Name=` text only if you prefer
another label. `$HOME` expands automatically to the current user's home directory. Remove
`--fullscreen` if you prefer a window.

```bash
mkdir -p ~/.config/autostart
cat > ~/.config/autostart/piwos-public.desktop <<EOF_AUTOSTART
[Desktop Entry]
Type=Application
Name=PIWOS Public
Exec=/bin/bash "$HOME/piwos-public/run-weather.sh" --fullscreen
Terminal=false
EOF_AUTOSTART
```

Log out and back in or reboot to test. If you installed elsewhere, adjust the path.
**OPTIONAL FEATURE — desktop shortcut:** To create a clickable shortcut instead (or in addition),
copy the desktop file to your desktop folder and mark it executable. **COPY AS IS** for the
standard Raspberry Pi Desktop folder; replace `~/Desktop` only if your desktop uses a different path:

```bash
mkdir -p ~/Desktop
cp ~/.config/autostart/piwos-public.desktop ~/Desktop/
chmod +x ~/Desktop/piwos-public.desktop
```

Some desktop environments ask you to mark a launcher trusted before first use.
To disable auto-start, delete just the autostart desktop file.
A full GUI launched over plain SSH may fail with “no display name”; run it in the Pi's already
logged-in graphical session. Use `--once` and `--test` via SSH to diagnose without a GUI.

## 7. Menu and controls

All menu preferences, preview selections and keyboard controls are **optional**. No manual
input is needed for the default display.

| Feature | Description |
| --- | --- |
| Switch to light/dark mode | Flight-category background and dark-mode status dot; dark is default. |
| Rounding | Round weather readings to whole units or show decimals. |
| Refresh weather / aircraft | Request a fresh check; provider minimum polling intervals still apply. |
| Check for GitHub updates | Check immediately, without waiting for the five-minute interval. |
| ATIS relay text | Toggle last cached Relay transcript; automatically hidden when used by main weather. |
| Mini Map | Preview a small map while remaining on the weather dashboard. |
| KML place labels | Toggle landmark labels. |
| Local traffic altitude | **OPTIONAL INPUT:** maximum displayed non-watchlist barometric altitude (1,000–65,000 ft; default 15,000 ft). Saved across restarts; watched aircraft unaffected. |
| Page switch delay | **OPTIONAL INPUT:** set automatic weather/radar cycle in seconds (1–300, default 15). |
| Night dimming | **OPTIONAL INPUT:** adjust local start/end times (defaults 10 PM–4 AM), dimming percentage (0–90%, default 25%) and enable/disable. |
| Simple Mode | Enlarged central weather/category; top-right exit button restores main view. |
| Test flight category | **OPTIONAL INPUT:** select a visual VFR/MVFR/IFR/LIFR/UNKNOWN preview. Auto returns to live. |
| Test ATIS Relay appearance | Appearance-only preview. |
| Test lightning wheel | Simulated strikes; does not change the live lightning feed. |
| Christmas Mode | Optional lights, three stockings, North Pole fictional heading, sleigh symbols, benign-weather reindeer artwork and 20 fictional remarks shuffled every 30 seconds without repeats until the full set is shown. Off by default; saved between restarts. |
| Quit PIWOS | Exit application and update wrapper. |

Keyboard: D toggles theme, R rounding, M mini map, F11 fullscreen, Escape closes the menu or exits
fullscreen, Ctrl+Q quits. The cursor hides after ten seconds without activity.
Preview modes hold weather rather than automatic radar cycling; disable tests and mini map to return
to rotation. Christmas Mode never changes the configured location, observations or measured aircraft
positions. Significant weather retains the ordinary icon, and actual conditions remain in text.

Aircraft markers use six bundled transparent PNGs in `assets/aircraft/`: single-engine GA,
multi-engine GA (twin silhouette), military, airliner, helicopter, and the Christmas-only sleigh.
Reported type codes and available ADS-B metadata determine the class; unknown types use a neutral
single-engine silhouette. Images are tinted for the existing map colors and dimming, rotated to
the nearest five degrees of reported track, and cached. Contacts without track retain a dot.
No additional Python dependency or runtime asset download is required.


## 8. Updates, persistence and troubleshooting

The launcher checks GitHub at start and every five minutes, installs only a clean fast-forward update
after running the fetched revision's offline tests, and restarts on success. It keeps the existing
version running if the check/test fails. A manual check is available in the menu. There is **no
automatic synchronization from the development repository**: public releases are reviewed and
published separately. Public updates follow this repo's `main` branch, not another repository's history.

Your `~/.config/piwos-public/` files are independent of the Git repository. They include airport JSON,
watchlist, overlay, optional key and saved display preferences; back up this folder locally (protect
the secret key). Updates do not change those files. Delete or turn off the optional holiday setting
via the menu; the holiday art lives in `christmas_mode.py`.

**OPTIONAL — manual update:** when the program is stopped, copy these commands as-is if
using the standard installation directory. Replace the checkout path only if you installed elsewhere.
The fullscreen launch option is optional.

```bash
cd ~/piwos-public
git status --short
git pull --ff-only
python3 piwos.py --test
bash run-weather.sh --fullscreen
```

If tracked files have local edits, the updater will refuse to overwrite them. Make a backup and
move personal changes into the external config folder; do not force-reset files you want to keep.
Use `python3 piwos.py --once` if weather is unavailable. Verify the exact station code, coords,
timezone, the current timestamp, internet access, and the optional AWOS URL. For a config parsing
error, run `python3 -m json.tool ~/.config/piwos-public/airport.json` (**OPTIONAL INPUT:** replace
the path if you selected a custom configuration file).
If the GUI cannot start, confirm Raspberry Pi OS **Desktop**, a working monitor, and `python3-tk`.
If NOAA decoding or lightning is unavailable, install the optional ecCodes and netCDF4 packages listed
in installation; a current station METAR can work without those regional decoders.


The static analysis badge reports the Pylint score for production Python source (A ≥ 9, B ≥ 8, C ≥ 7, D ≥ 6, F below 6, out of 10). Tests and optional decoder module imports are excluded from the score. It measures code quality, not aviation safety or weather accuracy.

## 9. Data sources / credits

- [Aviation Weather Center METAR API](https://aviationweather.gov/data/api/)
- Airport-operated observation URLs (user-configured)
- [NOAA NOMADS](https://nomads.ncep.noaa.gov/) RTMA and [Open-Meteo](https://open-meteo.com/) (CC BY 4.0;
  review applicable API usage terms)
- NOAA GOES-19 GLM and [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/) NEXRAD mosaic
- [ATIS Relay](https://atisrelay.com/) (optional personal key and account)
- [adsb.fi](https://adsb.fi/) (best-effort aircraft data)
- [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) and public tile usage policy

Data may be delayed, incomplete, estimated, geographically limited or unavailable. Always obtain and
verify approved, current aviation weather and operational information before flight.
