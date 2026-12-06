# PIWOS Public

A Raspberry Pi aviation-style weather and aircraft display for **your own configured airport**.
It displays the airport's current observations, flight category, UTC and local times, daylight
events, lightning, precipitation radar, and an optional aircraft watchlist. It is intended for
personal situational awareness, **not as an approved aviation weather briefing, AWOS replacement,
navigation instrument, or sole source for flight decisions**.

## 1. Install on Raspberry Pi OS Desktop

Use a Raspberry Pi with a display and internet connection. A 64-bit Raspberry Pi OS Desktop installation
and Python 3.10 or later are recommended. Open Terminal on the Pi or connect with SSH for setup.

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
For example, the included template has the following structure:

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

| Field | How to set it |
| --- | --- |
| `icao` | Actual ICAO code (four characters), or the airport's three/four-character local identifier when it has no ICAO code. The official METAR service requires a reporting station ID. |
| `name` | Human-readable airport name. Defaults to the identifier. |
| `latitude`, `longitude` | Decimal degrees, north/east positive, south/west negative. Use the airport coordinates, not the Raspberry Pi's location. |
| `elevation_m` | Field elevation in metres AMSL. Convert feet × 0.3048. `null` lets Open-Meteo use its own elevation estimate. |
| `timezone` | IANA timezone, e.g. `America/Chicago`, `Europe/London`, `Australia/Sydney`. Drives local offset, daylight events and dimming. Defaults to UTC if omitted. |
| `awos_url` | Optional direct airport-operated web URL which returns a timestamped raw METAR/SPECI, or JSON containing one. Leave empty to use automatic METAR lookup. |
| `observation_max_age_minutes` | Maximum age of an online observation (15–120 minutes, default 75 to accommodate hourly METARs). |
| `nearby_max_distance_nm` | Maximum nearby METAR fallback radius in nautical miles (default 50, range 0–200; 0 disables fallback). |
| `aircraft_file` | Local watchlist path, relative to the config folder or absolute. |
| `overlay_file` | Optional local KML overlay. Missing file is fine. |
| `airport_layout_file` | Optional airport geometry JSON path; `null` means a standard airport marker. |
| `us_regional_feeds` | Optional boolean. Defaults to on in the contiguous-US bounding box; set false if the regional products do not serve your airport. |

Restart after changing the airport config. A different config can be selected using the environment
variable `PIWOS_CONFIG=/absolute/path/to/airport.json` before launch. Live mode refuses to start without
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
   Set the link to the actual raw report/data endpoint rather than the airport's homepage.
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
On your Pi, securely store it outside the checkout:

```bash
mkdir -p ~/.config/piwos-public
umask 077
read -rsp 'ATIS Relay key: ' RELAY_KEY; printf '\n'
printf '%s\n' "$RELAY_KEY" > ~/.config/piwos-public/atis-relay.key
unset RELAY_KEY
chmod 600 ~/.config/piwos-public/atis-relay.key
```

Alternatively set the environment variable `ATIS_RELAY_API_KEY` for the application process using
your own secret-management mechanism. Do not put the key in source code, a Git remote, a screenshot,
a shared shell history, or the airport JSON. Remove the key file and unset the variable to disable
Relay. Restart after changing the key. The same optional key is used for destination lookups.
The application checks Relay at roughly five-minute intervals and uses an independent traffic
budget of 30 requests/day and 900/month; verify that your plan supports this. Destination lookups
are attempted once per airborne session, with reset after landing/expiry. No paid service is
required for the dashboard itself. The source APIs, ADS-B and OpenStreetMap are best effort,
and other applications using the same key can consume its quota.

## 4. Aircraft tracking and optional map overlays

The repository includes an intentionally empty `aircraft.txt`. Copy it to your local configuration
folder as in step 1, then edit **the local copy**:

```bash
nano ~/.config/piwos-public/aircraft.txt
```

Enter one US N-number per line; PIWOS calculates its Mode-S address. For a registration that does not
use the US N-number allocation, enter `REGISTRATION,HEXADDRESS` using the corresponding six-digit
Mode-S hexadecimal address. Blank lines and `#` comments are allowed. Leave it empty to disable watchlist queries. The watched aircraft's **fresh airborne** reports from adsb.fi rotate between weather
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
contacts below 15,000 ft barometric altitude and inside both the overview and displayed viewport
appear. Gray icons show the reported ICAO aircraft type and, on the full map when space permits,
altitude; UNK indicates an unavailable type. Orange watched aircraft keep their registration
labels. Both groups use approximate type-specific silhouettes (single-engine, twin, jet,
airliner, helicopter, glider) rotated to reported track. Unknown types retain the generic icon.
Non-watchlist traffic does not change zoom, trigger page rotation, enter the roster, get off-map
pins or consume destination API requests. The shared ADS-B rate limiter protects both queries;
fixed overlays and watched contacts take priority in crowded views.

- To display your own practice areas and landmarks, save a KML file as
  `~/.config/piwos-public/overlay.kml`. Standard KML polygon outer boundaries and point placemarks
  are supported. Give placemarks short names. With no KML, the map centers on the configured airport.
- To supply optional runway, taxiway, apron and building geometry, create a JSON file such as
  `~/.config/piwos-public/airport_layout.json` and set `"airport_layout_file": "airport_layout.json"`
  in your airport configuration. Shape coordinates are **[latitude, longitude]** (KML uses
  longitude, latitude). Example schema with illustrative coordinates, not a real airport layout:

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

From the Pi desktop Terminal:

```bash
cd ~/piwos-public
python3 piwos.py --test
python3 piwos.py --once
bash run-weather.sh --fullscreen
```

- `--test`: offline regression suite, tests portable fixtures, no live requests or display.
- `--once`: show current weather/source in Terminal; no display required (useful over SSH).
- `--demo VFR` (or MVFR, IFR, LIFR, UNKNOWN): simulated weather, no live feeds.
- `--fullscreen`: fullscreen; omit for a resizable window.
- `--light`: light theme; default is dark. Use `--dark` to explicitly request dark mode.
- Run `python3 piwos.py --help` to see command-line options.

Use `run-weather.sh` for automatic updates. Running the Python file directly is useful for local
testing but does not provide the Git update wrapper.

## 6. Automatically launch at desktop login

This uses Raspberry Pi OS Desktop's XDG autostart. Keep the Pi set to boot into its desktop
session (desktop auto-login is optional; it is required for unattended graphical startup).
You can create the shortcut over SSH as the normal Pi user:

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
To create a clickable desktop shortcut instead (or in addition), copy the desktop file
to your desktop folder and mark it executable:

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

| Feature | Description |
| --- | --- |
| Switch to light/dark mode | Flight-category background and dark-mode status dot; dark is default. |
| Rounding | Round weather readings to whole units or show decimals. |
| Refresh weather / aircraft | Request a fresh check; provider minimum polling intervals still apply. |
| Check for GitHub updates | Check immediately, without waiting for the five-minute interval. |
| ATIS relay text | Toggle last cached Relay transcript; automatically hidden when used by main weather. |
| Mini Map | Preview a small map while remaining on the weather dashboard. |
| KML place labels | Toggle landmark labels. |
| Page switch delay | Set automatic weather/radar cycle, default 15 seconds. |
| Night dimming | Adjustable local start/end (defaults 10 PM–4 AM), percentage (default 25%), slider and enable/disable. |
| Simple Mode | Enlarged central weather/category; top-right exit button restores main view. |
| Test flight category | Select a visual VFR/MVFR/IFR/LIFR/UNKNOWN preview. Auto returns to live. |
| Test ATIS Relay appearance | Appearance-only preview. |
| Test lightning wheel | Simulated strikes; does not change the live lightning feed. |
| Christmas Mode | Optional lights, three stockings, North Pole fictional heading, sleigh symbols, benign-weather reindeer artwork. Off by default; saved between restarts. |
| Quit PIWOS | Exit application and update wrapper. |

Keyboard: D toggles theme, R rounding, M mini map, F11 fullscreen, Escape closes the menu or exits
fullscreen, Ctrl+Q quits. The cursor hides after ten seconds without activity.
Preview modes hold weather rather than automatic radar cycling; disable tests and mini map to return
to rotation. Christmas Mode never changes the configured location, observations or measured aircraft
positions. Significant weather retains the ordinary icon, and actual conditions remain in text.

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

To check for updates manually when the program is stopped:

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
error, run `python3 -m json.tool ~/.config/piwos-public/airport.json`.
If the GUI cannot start, confirm Raspberry Pi OS **Desktop**, a working monitor, and `python3-tk`.
If NOAA decoding or lightning is unavailable, install the optional ecCodes and netCDF4 packages listed
in installation; a current station METAR can work without those regional decoders.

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
