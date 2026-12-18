# PIWOS Public

[![PIWOS Tests](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FFernSchoenberg%2Fpiwos-public%2Fquality-badges%2Ftest-status.json&logo=github)](https://github.com/FernSchoenberg/piwos-public/actions/workflows/tests.yml)
[![Static code analysis grade](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FFernSchoenberg%2Fpiwos-public%2Fmain%2Fgrade.json%3Fv%3D2)](https://github.com/FernSchoenberg/piwos-public/actions/workflows/static-analysis.yml)
[![Report an issue](https://img.shields.io/badge/report%20an%20issue-216E45)](https://github.com/FernSchoenberg/piwos-public/issues/new/choose)

<a href="https://fernschoenberg.github.io/" target="_blank" rel="noopener noreferrer"><img alt="PiWOS Demo" src="https://img.shields.io/badge/PiWOS_Demo-216E45?style=for-the-badge"></a>

> [!WARNING]
> **Aviation Safety Disclaimer - Not for Operational Use**
>
> PIWOS is intended for informational and educational purposes only. No guarantee is made regarding the accuracy, completeness, or timeliness of its data. **Do not use PIWOS for flight go/no-go decisions, navigation, or other operational decisions.**
>
> PIWOS is not listed among the preflight briefing resources in [FAA AC 91-92, Appendix A](https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_91-92.pdf#page=17) and should not be relied upon to satisfy either preflight or in-flight weather requirements. Obtain and verify current weather through official FAA/NWS sources, such as Flight Service or the Aviation Weather Center.

## Requirements | For Installation, Start Here

| Component | Requirement |
| --- | --- |
| Hardware | Raspberry Pi with a connected display and suitable power supply. <br> (For Windows/Mac See [Releases](https://github.com/FernSchoenberg/piwos-public/releases/))|
| Operating system | Raspberry Pi OS Desktop; 64-bit recommended. |
| Python | Python 3.10 or later recommended, with Tkinter (`python3-tk`). |
| Internet | Required for live weather, aircraft tracking, map tiles and GitHub updates. |
| Software | Git and timezone data (`tzdata`); ecCodes and netCDF4 are optional for airport-METAR-only use and needed for supported regional weather features. |

### Estimated CPU and RAM usage

These numbers are based on CPU and RAM measurements taken while running the private version
of PIWOS on a Raspberry Pi 4 Model B with 4 GB of RAM. They should give you a good idea of
what to expect from the public version, though it hasn't been benchmarked separately.

#### These estimates are for Raspberry Pi's. PiWOS has not yet been tested for specific CPU and Ram usage on Mac or Windows.
#### For estimated system requirements for Mac/Windows, see [Releases - System Requirments](https://github.com/FernSchoenberg/piwos-public/releases/tag/desktop-v0.1.6-beta#requirements)

| Operating condition | PIWOS RAM usage (RSS) |
| --- | ---: |
| Fresh startup | ~150 MiB |
| Normal weather display | ~150 MiB |
| Tracking aircraft, without precipitation present | ~155 MiB |
| Extended runtime, before restart | ~250 MiB |
| Precipitation radar active after several display cycles | ~300 MiB |
| After extended runtime | ~325 MiB |

- **CPU:** During normal operation after startup, PIWOS averaged around 4-6% of one CPU core.
  A later reading with precipitation radar active showed an average of about 13% of one core
  since startup. After extended runtime, PIWOS had
  averaged 7.2% of one CPU core, or about 1.8% of the Pi 4's total CPU capacity.
  These are process averages, not instantaneous or peak readings. Startup and radar
  processing can briefly use more CPU.
- **RAM:** Expect to use around 150 MiB for the basic weather display, and allow 300 MiB or more
  if you plan on running PIWOS with radar for extended periods. After extended runtime,
  it was using 325.3 MiB (8.5% of system RAM). This is a reading taken at the end of that
  period, not an average or maximum. These measurements are RSS,
  which includes shared resident memory. Keep in mind that Raspberry Pi OS Desktop and
  anything else running on the Pi will need RAM as well.
- **Older Raspberry Pi models:** A Pi with 256 MB of RAM is unlikely to run PIWOS reliably.
  A Pi with 512 MB may be able to run it with a lightweight desktop, though performance may
  be limited, especially with radar active. Neither RAM capacity has been tested yet.

These aren't maximum CPU or RAM requirements. Actual usage depends on the display resolution,
which features are enabled, cached data, aircraft activity and how long PIWOS has been running.

### Raspberry Pi model compatibility

The table below gives an idea of which Raspberry Pi models should be able to run PIWOS.
These estimates are based on hardware specs rather than benchmarks, and assume a compatible
version of Raspberry Pi OS, Python/Tkinter, a display and internet access.

**Tested on hardware:** ✅ means PIWOS has been successfully run on that specific hardware in a test environment.
If the column is blank, it just means that hardware hasn't been tested yet, not that it won't work.
A successful test also doesn't mean every feature has been tested.

If PIWOS runs on a model with a certain amount of RAM, the versions of that same model with more
RAM are considered very likely to work as well. They won't receive a check mark until they're
actually tested. Each RAM capacity is listed separately.

| Raspberry Pi model | RAM | Estimated PIWOS compatibility | Tested on hardware |
| --- | --- | --- | --- |
| Raspberry Pi 1 Model A | 256 MB | Unlikely; insufficient memory for reliable desktop operation |  |
| Raspberry Pi 1 Model B (256 MB) | 256 MB | Unlikely; insufficient memory for reliable desktop operation |  |
| Raspberry Pi 1 Model B (512 MB) | 512 MB | Possibly; lightweight desktop and limited performance |  |
| Raspberry Pi 1 Model A+ (256 MB) | 256 MB | Unlikely; insufficient memory for reliable desktop operation |  |
| Raspberry Pi 1 Model A+ (512 MB) | 512 MB | Possibly; lightweight desktop and limited performance |  |
| Raspberry Pi 1 Model B+ | 512 MB | Possibly; lightweight desktop and limited performance |  |
| Raspberry Pi 2 Model B | 1 GB | Likely; radar may be slow |  |
| Raspberry Pi 3 Model B | 1 GB | Likely |  |
| Raspberry Pi 3 Model B+ | 1 GB | Likely |  |
| Raspberry Pi 3 Model A+ | 512 MB | Possibly; lightweight desktop and limited performance |  |
| Raspberry Pi 4 Model B (1 GB) | 1 GB | Likely |  |
| Raspberry Pi 4 Model B (2 GB) | 2 GB | Likely |  |
| Raspberry Pi 4 Model B (3 GB) | 3 GB | Likely |  |
| Raspberry Pi 4 Model B (4 GB) | 4 GB | Likely | ✅ |
| Raspberry Pi 4 Model B (8 GB) | 8 GB | Likely; Very likely compatible - same model tested with lower RAM capacity |  |
| Raspberry Pi 5 (1 GB) | 1 GB | Likely |  |
| Raspberry Pi 5 (2 GB) | 2 GB | Likely |  |
| Raspberry Pi 5 (4 GB) | 4 GB | Likely |  |
| Raspberry Pi 5 (8 GB) | 8 GB | Likely |  |
| Raspberry Pi 5 (16 GB) | 16 GB | Likely |  |
| Raspberry Pi Zero | 512 MB | Possibly; lightweight desktop, limited performance, USB network adapter needed |  |
| Raspberry Pi Zero W | 512 MB | Possibly; lightweight desktop and limited performance |  |
| Raspberry Pi Zero WH | 512 MB | Possibly; lightweight desktop and limited performance |  |
| Raspberry Pi Zero 2 W | 512 MB | Possibly; lightweight desktop and limited performance |  |
| Raspberry Pi Zero 2 W with headers | 512 MB | Possibly; lightweight desktop and limited performance |  |
| Raspberry Pi 400 | 4 GB | Likely |  |
| Raspberry Pi 500 | 8 GB | Likely |  |
| Raspberry Pi 500+ | 16 GB | Likely |  |
| Raspberry Pi Compute Module 1 | 512 MB | Possibly; lightweight desktop and limited performance |  |
| Raspberry Pi Compute Module 3 / 3 Lite | 1 GB | Likely |  |
| Raspberry Pi Compute Module 3+ / 3+ Lite | 1 GB | Likely |  |
| Raspberry Pi Compute Module 4 / 4 Lite (1 GB) | 1 GB | Likely |  |
| Raspberry Pi Compute Module 4 / 4 Lite (2 GB) | 2 GB | Likely |  |
| Raspberry Pi Compute Module 4 / 4 Lite (4 GB) | 4 GB | Likely |  |
| Raspberry Pi Compute Module 4 / 4 Lite (8 GB) | 8 GB | Likely |  |
| Raspberry Pi Compute Module 4S / 4S Lite (1 GB) | 1 GB | Likely |  |
| Raspberry Pi Compute Module 4S / 4S Lite (2 GB) | 2 GB | Likely |  |
| Raspberry Pi Compute Module 4S / 4S Lite (4 GB) | 4 GB | Likely |  |
| Raspberry Pi Compute Module 4S / 4S Lite (8 GB) | 8 GB | Likely |  |
| Raspberry Pi Compute Module 5 / 5 Lite (2 GB) | 2 GB | Likely |  |
| Raspberry Pi Compute Module 5 / 5 Lite (4 GB) | 4 GB | Likely |  |
| Raspberry Pi Compute Module 5 / 5 Lite (8 GB) | 8 GB | Likely |  |
| Raspberry Pi Compute Module 5 / 5 Lite (16 GB) | 16 GB | Likely |  |
| Raspberry Pi Pico / Pico H / Pico W / Pico WH | 264 KB SRAM | ❌ - microcontroller, cannot run the required Linux desktop application |  |
| Raspberry Pi Pico 2 / Pico 2 W (including header variants) | 520 KB SRAM | ❌ - microcontroller, cannot run the required Linux desktop application |  |

**Help improve this table:** [Submit a hardware compatibility report](https://github.com/FernSchoenberg/piwos-public/issues/new?template=hardware-compatibility.yml).
If you've tried PIWOS on a Raspberry Pi, you can use the form to report how it ran, even if
it didn't work or had limitations. All you need is a free GitHub account. You don't need
to know Git or Markdown. Reports are reviewed before the table is updated.

For maintainers: review the report, then manually run the **Hardware compatibility
reports** workflow with the issue number. It'll create a proposed README pull request.
Only merge it after checking the test results.

Older 32-bit boards need a compatible 32-bit OS and may need a lighter desktop environment
instead of the standard Raspberry Pi OS Desktop image. This is especially important on the
256 MB models, since the OS and graphics will already be using some of that RAM.
Compute Modules also need a compatible carrier board. Keep in mind that untested models
aren't guaranteed to work, and just because a Pi can run the basic weather display doesn't
mean it'll be able to run radar smoothly.

Hardware specifications: official Raspberry Pi documentation for
[classic boards](https://www.raspberrypi.com/documentation/computers/sbcs.html),
[Zero models](https://www.raspberrypi.com/documentation/computers/zero.html),
[keyboard computers](https://www.raspberrypi.com/documentation/computers/keyboard-computers.html),
[Compute Modules](https://www.raspberrypi.com/documentation/computers/compute-module.html)
and [Pico microcontrollers](https://www.raspberrypi.com/documentation/microcontrollers/pico-series.html).

PIWOS is a live aviation weather and aircraft display built to run on a Raspberry Pi as an
always-on display. It lets you see the current airport weather, flight category, UTC and local time,
sunrise and sunset information, lightning, precipitation radar and nearby aircraft at a glance.
The public version can be set up for **your own airport**, and you can add a watchlist if there
are specific aircraft you want to track.

**SETUP ONLY APPLIES WHEN USING GIT. NOT DOWNLOADABLE RELEASE**

**Setup legend (used throughout this guide)**

- **REQUIRED INPUT** - Something you need to set up for PIWOS to run.
- **OPTIONAL INPUT** - Either an extra feature or information PIWOS can get or default to on its own.
  Some optional features do require additional information if you choose to use them.

The only three fields you have to fill out in the airport JSON are `icao`, `latitude`, and `longitude`.
Setting your airport's name and timezone is recommended, but neither is required.

## 1. Install on Raspberry Pi OS Desktop

You'll need a Raspberry Pi connected to a display and the internet. Raspberry Pi OS Desktop
(64-bit) and Python 3.10 or newer are recommended. You can do the setup directly from Terminal
on the Pi or through SSH.

**COPY AS IS** if you're using the standard installation.
**OPTIONAL INPUT:** if you'd rather install PIWOS somewhere else, replace `~/piwos-public`
with your chosen directory in the install, launch, autostart and update commands throughout
this guide. ecCodes and netCDF4 are included in the command below for the regional weather
features, but aren't needed if you're only using airport METARs.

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

Since this is a public repository, you don't need a GitHub account, deploy key or password
to clone it over HTTPS. The example config has **placeholder coordinates and an airport identifier**.
Make sure you change them before running PIWOS in live mode. The `-n` option keeps you from
overwriting an existing setup. Keep your personal settings in the config folder rather than
changing tracked files in the repository, since doing so will prevent automatic updates.

## 2. Airport configuration

Open `~/.config/piwos-public/airport.json`. The example below is valid JSON you can copy
into the file, but it isn't set up for a real airport. JSON needs double quotes and doesn't
allow comments or trailing commas.

**REQUIRED INPUT:** change `KZZZ`, `40.0`, and `-75.0` to your airport's identifier,
latitude and longitude. **OPTIONAL INPUT:** change `Your Airport` and `America/New_York`
to your airport's name and timezone, or remove those fields to use the defaults.
You can leave everything else as it is unless you want to change a specific feature.
The table below explains what each field does and which ones you need to change.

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
  "precipitation_radar": true,
  "automatic_map_switching": true,
  "aircraft_file": "aircraft.txt",
  "overlay_file": "overlay.kml",
  "airport_layout_file": null
}
```

| Field | Input status | Value / default |
| --- | --- | --- |
| `icao` | **REQUIRED INPUT** | **Replace `KZZZ`.** Actual ICAO code (four characters), or the airport's three/four-character local identifier when it has no ICAO code. The official METAR service requires a reporting station ID. |
| `latitude` | **REQUIRED INPUT** | **Replace `40.0`.** Airport latitude in decimal degrees, -90 to 90. North positive, south negative; use the airport coordinates, not the Raspberry Pi's location. |
| `longitude` | **REQUIRED INPUT** | **Replace `-75.0`.** Airport longitude in decimal degrees, -180 to 180. East positive, west negative. |
| `name` | **OPTIONAL INPUT** (recommended) | Replace `Your Airport` with the human-readable airport name. Omit for the identifier as the display name. |
| `timezone` | **OPTIONAL INPUT** (recommended) | Replace `America/New_York` with the airport's IANA timezone, e.g. `America/Chicago`, `Europe/London`, `Australia/Sydney`. Drives local offset, daylight events and dimming. Defaults to `UTC` if omitted. |
| `elevation_m` | **OPTIONAL INPUT** | Numeric field elevation in metres MSL (feet * 0.3048, range -500 to 9000 m). Default `null` lets Open-Meteo use its own elevation estimate. |
| `awos_url` | **OPTIONAL INPUT** | Direct airport-operated HTTP(S) URL returning a timestamped raw METAR/SPECI or JSON containing one. Default `""` uses automatic METAR lookup. Do not embed credentials. |
| `observation_max_age_minutes` | **OPTIONAL INPUT** | Maximum age of an online observation in minutes. Integer 15-120; default `75` accommodates hourly METARs. |
| `nearby_max_distance_nm` | **OPTIONAL INPUT** | Maximum nearby METAR fallback radius in nautical miles. Number 0-200; default `50`; `0` disables fallback. |
| `aircraft_file` | **OPTIONAL INPUT** | Custom local watchlist path. Default `"aircraft.txt"`; leave the file blank for no watched aircraft. Relative paths resolve from the airport JSON directory; absolute paths are also supported. |
| `overlay_file` | **OPTIONAL INPUT** | Custom local KML path. Default `"overlay.kml"`, relative to the airport JSON directory. An absolute path is supported; a missing file or `null` disables the overlay. |
| `airport_layout_file` | **OPTIONAL INPUT** | Local airport geometry JSON path, relative to the airport JSON directory or absolute. Default `null` uses a standard airport marker. |
| `us_regional_feeds` | **OPTIONAL INPUT** | Boolean `true` or `false` (not quoted). Absent from the template because it defaults automatically based on location: enabled within the contiguous-US bounding box. Set `false` if the regional products do not serve your airport. |
| `precipitation_radar` | **OPTIONAL INPUT** | Defaults to `true`. Set to `false` to prevent precipitation radar from being downloaded or processed. Aircraft tracking, lightning and other weather sources still work. |
| `automatic_map_switching` | **OPTIONAL INPUT** | Defaults to `true`. Set to `false` to keep PIWOS on the weather display instead of automatically switching to the aircraft or precipitation map. The Mini Map is still available. |

**Running on lower-powered hardware:** if you don't want to use radar or have the display automatically switch pages, set both of these options to `false` in `airport.json` before launching PIWOS. You don't need to open the application first. Restart PIWOS after changing either setting.

**Minimal live configuration:** if all you want is the basic setup, you can leave just the
three required fields in the JSON. PIWOS will use the defaults for everything you leave out.
The example name and timezone are placeholders, not the values used when those fields are omitted.

Restart PIWOS after editing your airport config. **OPTIONAL INPUT:** if you want to use a different
config file, set `PIWOS_CONFIG` before launching. In `PIWOS_CONFIG=/absolute/path/to/airport.json`,
replace the path with the location of your own JSON file. Otherwise, leave it unset and
PIWOS will use `~/.config/piwos-public/airport.json`.

PIWOS needs a config to run in live mode, but you can still run the demo or offline tests without one.
Don't put credentials in the JSON or commit your personal settings to the repository.

## 3. How weather is sourced

PIWOS uses several weather sources so it can still display useful information if a local airport
report isn't available. The sources below are listed in order of **display priority**:

1. **Airport's online AWOS (optional):** If you've set `awos_url`, PIWOS will try that exact endpoint first. This can be
   the airport's raw METAR text endpoint, a public HTML page containing a complete METAR/SPECI on a
   single line, or a JSON object/array containing the raw string in `rawOb`, `metar`, or `raw_text`.
   Example response format (fictional station/report):
   ```
   METAR KZZZ 011855Z 27008KT 10SM SCT035 BKN080 04/M02 A3012
   ```
   **OPTIONAL INPUT:** set `awos_url` to the actual raw report/data endpoint rather than the airport's homepage.
   The METAR above is just an example of what the endpoint should return. Don't paste it into your config.
   A timestamp, matching station and usable wind, visibility and ceiling are required. Pages with only decoded weather, JavaScript-rendered pages, audio streams, login-protected pages
   and unstructured text need an adapter specific to that provider. PIWOS won't search random
   webpages for weather or make up observations.
2. **NOAA/NWS Aviation Weather Center:** Automatically queries
   [the public METAR API](https://aviationweather.gov/data/api/) using the configured station ID.
   No API key is required. PIWOS uses the most recent valid report for your airport, checking about
   every two minutes and slowing down requests if they fail.
3. **ATIS Relay (optional):** If you've added an API key, PIWOS can use a recent timestamped AWOS transcript to supplement
   model-derived weather, as long as the station identity, age, category and reported weather agree.
   This is *not* an official METAR. PIWOS won't use transcripts it can't verify or that are
   conflicting or incomplete.
4. **NOAA RTMA / Open-Meteo:** These provide estimates when airport observations aren't available.
   RTMA provides ceiling and visibility within its supported US region, while Open-Meteo provides
   additional weather worldwide. If information needed for the flight category is missing or stale,
   PIWOS will show UNKNOWN instead of assuming VFR. Outside the supported region, a METAR for your
   airport is important for a complete flight category, since Open-Meteo alone doesn't provide
   a suitable observed ceiling.
5. **Nearest usable airport METAR:** If there isn't a fresh report for your airport and the main weather readings are missing or stale,
   PIWOS checks the official AWC METAR cache. It'll use the closest other reporting station within
   your `nearby_max_distance_nm` radius after checking its identity, coordinates, timestamp and
   required readings. The same `observation_max_age_minutes` setting applies (75 minutes by default).
   No API key is required. PIWOS only checks this source while it's needed, about every five minutes.
   Manual refreshes still have a one-minute minimum and respect rate limits. PIWOS switches back
   to local weather automatically once it's available.

If PIWOS has a fresh airport observation, it'll use that observation for the flight category
and weather readings even if model data disagrees. If a nonessential reading is missing, PIWOS
leaves it unavailable rather than silently mixing in a model estimate. The source and age are
shown on the display or by using `--once`. Cloud-cover percentages based on METAR cloud amounts
are approximate, not measured total cloud cover. If the report indicates clear skies or a
non-ceiling sky, the display says "No ceiling reported" rather than assuming a specific AWOS sensor height.

If PIWOS switches to a nearby airport's METAR, it'll show that airport's identifier, distance
and observation time. The weather readings, flight category, background color and weather icon
are for **that other station**, not your configured airport. A gold star marks its location
on the radar and mini map, expanding the overview if needed. If the map is following a single
aircraft and the station is off-screen, a labeled marker points to it instead. The star goes
away once local weather is available again.

Map overlays, lightning, precipitation and daylight times are still based on your configured
airport. If there isn't a valid nearby report in range, missing data stays unavailable.
Use `--once` to see the raw METAR when available. Just because the Pi is connected to the internet
doesn't mean the METAR file or webpage is up to date, so check the observation timestamp.

PIWOS also supports NOAA GOES-19 GLM lightning data from the last 30 minutes and precipitation
radar from the Iowa Environmental Mesonet NEXRAD mosaic. These are regional products, not
worldwide services. They're disabled outside the default US region unless you specifically
enable them. If lightning or radar data is unavailable, that doesn't mean conditions are clear.
Radar images older than 15 minutes will show an age warning, and images older than 60 minutes
won't be displayed. You don't need any extra paid API keys for these features. Check each
provider's usage terms, since availability and terms can change.

### Optional API key: ATIS Relay

PIWOS can run **without any API keys**. If you want to use ATIS Relay, sign in at
[ATIS Relay](https://atisrelay.com/), get an API key from your account/API settings and
check the request limits for your plan.

**OPTIONAL FEATURE:** skip this entire step if you don't want to use Relay.
If you do, your API key is a **REQUIRED INPUT for that feature**. Copy the commands below
as they are and enter your key when you see the hidden `ATIS Relay key:` prompt.
The prompt fills in `RELAY_KEY` for you, so don't put your actual key in the commands.
This saves the key outside the repository:

```bash
mkdir -p ~/.config/piwos-public
umask 077
read -rsp 'ATIS Relay key: ' RELAY_KEY; printf '\n'
printf '%s\n' "$RELAY_KEY" > ~/.config/piwos-public/atis-relay.key
unset RELAY_KEY
chmod 600 ~/.config/piwos-public/atis-relay.key
```

**OPTIONAL INPUT:** you can also set `ATIS_RELAY_API_KEY` through your own secure environment
variable setup. Don't put the key in the source code, a Git remote, screenshots, shared shell
history or the airport JSON. To disable Relay, remove the key file and unset the variable.
Restart PIWOS after changing the key.

PIWOS checks Relay about every five minutes. The same key is also used for aircraft destination
lookups, which have a separate traffic budget of 30 requests per day and 900 per month.
PIWOS attempts one destination lookup per airborne session, resetting it after landing or expiry.
Make sure your plan supports this, especially if you're using the same key for other applications.

The dashboard itself doesn't require a paid service. Availability of the weather APIs,
ADS-B and OpenStreetMap data isn't guaranteed.

## 4. Aircraft tracking and optional map overlays

**OPTIONAL FEATURE - aircraft watchlist.** If there are specific aircraft you'd like PIWOS
to track, add them to `aircraft.txt`. The file included in the repository is intentionally blank.
Copy it into your config folder as shown in step 1 and make your changes to **the local copy**.
**COPY AS IS** if you're using the default watchlist path. If you changed `aircraft_file`
in the airport config, open that file instead:

```bash
nano ~/.config/piwos-public/aircraft.txt
```

**OPTIONAL INPUT:** enter one US N-number per line. PIWOS will calculate the aircraft's Mode-S
address for you. If you're adding an aircraft with a non-US registration, use
`REGISTRATION,HEXADDRESS` instead. Replace **both placeholders** with the aircraft's actual
registration and six-digit Mode-S hexadecimal address. You can also leave blank lines or
add comments starting with `#`. If you don't want PIWOS to query a watchlist, leave the file empty.

If an aircraft on the watchlist has a **fresh airborne** report from adsb.fi, PIWOS will switch
between the weather and radar screens every 15 seconds by default. Precipitation can also trigger
this. Otherwise, when the list is empty or the aircraft are grounded, PIWOS stays on weather.
If a feed fails or the report is stale, the data is marked unavailable rather than assuming
the aircraft are grounded. Aircraft reports and destinations aren't guaranteed, and aircraft
may be outside the displayed map.

On the radar and mini map, watched aircraft with fresh positions outside the map get orange
pins along the edges. These show the registration, compass direction and distance in nautical
miles from your configured airport, as well as the reported true ground track (TRK).
The chevron points toward the aircraft's location, while the aircraft icon rotates to its
reported track. If track is unknown, it's shown as unavailable. The pins don't change the
map zoom or make up positions. Some pins may not fit on a small or crowded screen, but the
aircraft will still be listed in the full radar roster.

When PIWOS zooms in to follow exactly one watched aircraft, the bottom-right card shows
its city/state, straight-line distance in nautical miles, and compass direction from **your configured airport**.
The location lookup uses the US Census Bureau's geographic service in the background
(no API key); outside city limits it shows the county/state when available. Location
names may be unavailable outside US coverage or when offline, but distance still updates
from the reported aircraft position. The card disappears when the map returns to the overview.

When the radar or mini map is on screen, PIWOS also checks for airborne traffic around
**your configured airport coordinates** using the public adsb.fi geographic endpoint every
ten seconds. The query radius covers the configured airport/KML overview. For aircraft that
aren't on your watchlist, PIWOS only shows fresh contacts with positions inside both the
overview and the current map view, below the selected barometric altitude limit.

These aircraft are shown in gray. When there's enough room on the full map, the label shows
their registration, flight identifier/callsign (if different), ICAO aircraft type and altitude.
Keep in mind that a broadcast identifier isn't necessarily a commercial flight number.
If the registration is unavailable, PIWOS uses the aircraft's hex ID. UNK means the type
is unavailable.

You can change the altitude limit in Menu -> Local traffic altitude. It defaults to 15,000 ft
and can be adjusted between 1,000 and 65,000 ft in 1,000 or 5,000 ft increments, or reset to
the default. PIWOS saves this setting and applies changes immediately without extra API requests.

Aircraft on your watchlist remain orange with their registration labels. Both groups use
approximate aircraft silhouettes (single-engine, twin, jet, airliner, helicopter and glider)
rotated to the reported track. Unknown types use the generic icon. Aircraft not on the
watchlist don't affect map zoom, trigger screen switching, appear in the roster, get off-map
pins or use destination API requests. Both queries share an ADS-B rate limiter. Fixed overlays
and watched aircraft take priority if the map gets crowded.

- **OPTIONAL INPUT - KML overlay:** If you want your own practice areas or landmarks shown on the map, save your KML file as
  `~/.config/piwos-public/overlay.kml`. PIWOS supports standard KML polygon outer boundaries and point placemarks. Use your own
  placemark names and longitude/latitude coordinates. You can keep the default filename or
  set `overlay_file` to a different path. Without a KML file, the map centers on your airport.
- **OPTIONAL INPUT - airport geometry:** If you'd like the map to show the actual runways, taxiways, aprons and buildings at your
  airport, create a JSON file such as
  `~/.config/piwos-public/airport_layout.json` and set `"airport_layout_file": "airport_layout.json"`
  in your airport configuration (replace the filename if you choose a different path).
  **REQUIRED INPUT for that feature:** enter the actual coordinates for each feature you
  want drawn. Coordinates in this file are **[latitude, longitude]**, unlike KML, which uses
  longitude, latitude. The example below uses placeholder coordinates. Replace them with your
  own coordinates or leave the arrays for features you don't need empty:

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

PIWOS uses OpenStreetMap's public tile service and caches map tiles locally. See
[OpenStreetMap copyright](https://www.openstreetmap.org/copyright) and the
[tile usage policy](https://operations.osmfoundation.org/policies/tiles/) for usage requirements.
Radar, KML, aircraft labels and optional airport geometry stay aligned with their geographic locations.

## 5. Start and verify

Now that PIWOS is set up, you can start it from Terminal on the Pi's desktop.
**COPY AS IS** if you used the standard installation directory. The offline test and single
weather check are optional and can be used to make sure things are working. The last command
is what actually launches PIWOS. Remove `--fullscreen` if you'd prefer a resizable window.

```bash
cd ~/piwos-public
python3 piwos.py --test
python3 piwos.py --once
bash run-weather.sh --fullscreen
```

- **OPTIONAL** - `--test`: offline regression suite, tests portable fixtures, no live requests or display.
- **OPTIONAL** - `--once`: show current weather/source in Terminal; no display required (useful over SSH).
- **OPTIONAL** - `--demo VFR`: simulated weather, no live feeds. **REQUIRED INPUT for demo:** choose one category argument (`VFR`, `MVFR`, `IFR`, `LIFR`, or `UNKNOWN`).
- **OPTIONAL** - `--fullscreen`: fullscreen; omit for a resizable window.
- **OPTIONAL** - `--light`: light theme; default is dark. Use `--dark` to explicitly request dark mode.
- **OPTIONAL** - run `python3 piwos.py --help` to see command-line options.

Normally, you'll want to use `run-weather.sh` to launch PIWOS, since it also handles automatic
updates. You can run the Python file directly for testing, but it won't have the Git update wrapper.

### Optional advanced launch variables

You don't need to set any of these variables for a normal launch. If you do want to use one,
change only the value on the right side of the assignment. Leave the variable name as written.

| Environment variable | Input status | Value / default |
| --- | --- | --- |
| `PIWOS_CONFIG` | **OPTIONAL INPUT** | Path to your airport JSON; defaults to `~/.config/piwos-public/airport.json`. |
| `ATIS_RELAY_API_KEY` | **OPTIONAL INPUT / secret** | Your own Relay key; overrides the key file when nonempty. Use the secure setup in section 3. |
| `WEATHER_PYTHON` | **OPTIONAL INPUT** | Python executable path for the launcher; defaults to `/usr/bin/python3`. |
| `WEATHER_UPDATE_INTERVAL` | **OPTIONAL INPUT** | Automatic update interval in seconds; positive integer, default `300` (five minutes). |
| `WEATHER_BRANCH` | **OPTIONAL INPUT** | Branch to fetch from this repository's origin; default `main`. Leave unchanged for normal public releases. |

## 6. Automatically launch at desktop login (optional)

If you're using PIWOS as an always-on display, you can have it start automatically whenever
the Pi logs in to its desktop. This uses Raspberry Pi OS Desktop's XDG autostart.
Make sure the Pi is set to boot into its desktop session. Desktop auto-login is optional,
but you'll need it if you want PIWOS to start without anyone logging in manually.

**OPTIONAL FEATURE:** you can create the autostart shortcut through SSH as your normal Pi user.
**COPY AS IS** if you used the standard installation. **OPTIONAL INPUT:** if you installed PIWOS
somewhere else, change the launcher path in the `Exec=` line. You can also change `Name=`
if you want a different shortcut name. `$HOME` automatically uses your home directory.
Remove `--fullscreen` if you'd rather launch in a window.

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

Log out and back in or reboot the Pi to make sure it works. If you installed PIWOS in a
different directory, adjust the path.
**OPTIONAL FEATURE - desktop shortcut:** if you'd also like a shortcut on the desktop, or want
one instead of autostart, copy the desktop file to your desktop folder and make it executable.
**COPY AS IS** for the standard Raspberry Pi Desktop folder; change `~/Desktop` only if
your desktop uses a different path:

```bash
mkdir -p ~/Desktop
cp ~/.config/autostart/piwos-public.desktop ~/Desktop/
chmod +x ~/Desktop/piwos-public.desktop
```

Your desktop environment may ask you to mark the shortcut as trusted the first time you
use it. If you want to turn off autostart, just delete the desktop file from the autostart folder.
Trying to launch the full GUI from plain SSH may give you a "no display name" error. Launch it
in the Pi's logged-in graphical session instead. You can still use `--once` and `--test` over
SSH to check things without opening the display.

## 7. Menu and controls

Everything in the menu, including the test modes, is optional. If you're happy with the
default display, you don't need to change any of these settings.

| Feature | Description |
| --- | --- |
| Switch to light/dark mode | Flight-category background and dark-mode status dot; dark is default. |
| Rounding | Round weather readings to whole units or show decimals. |
| Refresh weather / aircraft | Request a fresh check; provider minimum polling intervals still apply. |
| Check for GitHub updates | Check immediately, without waiting for the five-minute interval. |
| ATIS relay text | Toggle last cached Relay transcript; automatically hidden when used by main weather. |
| Mini Map | Preview a small map while remaining on the weather dashboard. |
| KML place labels | Toggle landmark labels. |
| Local traffic altitude | **OPTIONAL INPUT:** maximum displayed non-watchlist barometric altitude (1,000-65,000 ft; default 15,000 ft). Saved across restarts; watched aircraft unaffected. |
| Page switch delay | **OPTIONAL INPUT:** set automatic weather/radar cycle in seconds (1-300, default 15). |
| Night dimming | **OPTIONAL INPUT:** adjust local start/end times (defaults 10 PM-4 AM), dimming percentage (0-90%, default 25%) and enable/disable. |
| Simple Mode | Enlarged central weather/category; top-right exit button restores main view. |
| Test flight category | **OPTIONAL INPUT:** select a visual VFR/MVFR/IFR/LIFR/UNKNOWN preview. Auto returns to live. |
| Test ATIS Relay appearance | Appearance-only preview. |
| Test lightning wheel | Simulated strikes; does not change the live lightning feed. |
| Christmas Mode | Optional lights, three stockings, North Pole fictional heading, sleigh symbols, benign-weather reindeer artwork and 20 fictional remarks shuffled every 30 seconds without repeats until the full set is shown. Off by default; saved between restarts. |
| Credits | View the creator credits and dedication. |
| Quit PIWOS | Exit application and update wrapper. |

You can also use the keyboard: D to switch themes, R to toggle rounding, M for the mini map,
F11 for fullscreen, Escape to close the menu or exit fullscreen, and Ctrl+Q to quit.
The cursor hides after ten seconds without activity.

The preview modes keep PIWOS on the weather screen rather than switching to radar automatically.
Turn off the tests and mini map to return to the normal rotation. Christmas Mode is purely
visual and never changes your configured airport, weather observations or measured aircraft
positions. Significant weather still uses the normal weather icon, and actual conditions
are still shown in the text.

PIWOS includes six transparent aircraft PNGs in `assets/aircraft/`: single-engine GA,
multi-engine GA (twin silhouette), military, airliner, helicopter and a sleigh for Christmas Mode.
The reported type code and available ADS-B information determine which icon to use.
If the type is unknown, PIWOS uses a neutral single-engine silhouette. The icons are tinted to
match the map colors and dimming, rotated to the nearest five degrees of reported track and
cached. Aircraft without reported track are shown as dots. You don't need to install another
Python library or download any additional graphics.


## 8. Updates, persistence and troubleshooting

When PIWOS starts, the launcher checks GitHub for updates, then checks again every five
minutes. It only installs a clean fast-forward update after running the offline tests for
the fetched version. If they pass, PIWOS restarts. If the check or tests fail, the current
version keeps running. You can also check for updates manually from the menu.

There is **no automatic synchronization from the development repository**. Public releases
are reviewed and published separately, and the updater follows this repository's `main` branch.

Your airport config, aircraft watchlist, overlay, optional API key and saved display settings
are stored separately from the repository in `~/.config/piwos-public/`. Updates won't change
these files. It's a good idea to back up the folder locally and keep your API key private.
You can disable Christmas Mode from the menu or delete its saved setting. The holiday
graphics are in `christmas_mode.py`.

**OPTIONAL - manual update:** if you'd rather update PIWOS yourself, stop it first and
copy these commands as-is. If you installed PIWOS somewhere else, change the checkout path.
You can also remove `--fullscreen` if you want to launch it in a window.

```bash
cd ~/piwos-public
git status --short
git pull --ff-only
python3 piwos.py --test
bash run-weather.sh --fullscreen
```

If you've made changes to tracked files, the updater won't overwrite them. Back up your
changes and move personal settings into the config folder. Don't force-reset anything
you want to keep.

If the weather isn't showing up, try `python3 piwos.py --once`. Double-check the station
identifier, coordinates, timezone, timestamp, internet connection and optional AWOS URL.
If PIWOS says there is a problem parsing the config, run
`python3 -m json.tool ~/.config/piwos-public/airport.json` (**OPTIONAL INPUT:** change the path
if you use a different config file).

If the GUI won't launch, make sure you're running Raspberry Pi OS **Desktop**, have a working
display and have installed `python3-tk`. If NOAA decoding or lightning isn't working, make
sure the optional ecCodes and netCDF4 packages from the installation section are installed.
You can still get a current station METAR without those regional weather libraries.


The static analysis badge shows the Pylint score for PIWOS's production Python code
(A >= 9, B >= 8, C >= 7, D >= 6, F below 6, out of 10). Tests and optional decoder imports are
excluded. The score is an indicator of code quality, not aviation safety or weather accuracy.

## 9. Data sources / credits

- [Aviation Weather Center METAR API](https://aviationweather.gov/data/api/)
- Airport-operated observation URLs (user-configured)
- [NOAA NOMADS](https://nomads.ncep.noaa.gov/) RTMA and [Open-Meteo](https://open-meteo.com/) (CC BY 4.0;
  review applicable API usage terms)
- NOAA GOES-19 GLM and [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/) NEXRAD mosaic
- [ATIS Relay](https://atisrelay.com/) (optional personal key and account)
- [adsb.fi](https://adsb.fi/) (best-effort aircraft data)
- [US Census Bureau geographic lookup](https://geocoding.geo.census.gov/) (US city/state labels for single-aircraft following)
- [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) and public tile usage policy

Data may be delayed, incomplete, estimated, geographically limited or unavailable. Always obtain and
verify approved, current aviation weather and operational information before flight.
