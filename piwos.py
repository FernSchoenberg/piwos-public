#!/usr/bin/env python3
"""PIWOS — configurable aviation-style weather display.

Raspberry Pi OS Desktop setup:
    sudo apt update
    sudo apt install python3-tk python3-eccodes python3-netcdf4
    /usr/bin/python3 piwos.py

Use MENU (or D / R) to switch themes and whole-number rounding.
MENU also toggles a live Mini Map inset even when no aircraft are airborne (or press M).
The menu also contains clearly marked, visual-only flight category and Relay previews.
Dark mode shows a vivid status dot next to the flight-category heading.
The initial window follows your monitor resolution, and the two-column layout
resizes automatically. Dark mode is the default; use --light for light mode.
Use --fullscreen to fill the monitor.
F11: toggle full-screen | Esc: exit full-screen | Ctrl+Q: quit
Run with --demo VFR (or MVFR, IFR, LIFR, UNKNOWN) for a simulated preview.
Run with --once to check actual feeds and print results without opening a window.
Run with --test for offline regression tests from tests.py.

Sources: NOAA/NCEP RTMA Rapid Update (NOMADS), Open-Meteo (CC BY 4.0), NOAA GOES-19 GLM, Iowa Environmental Mesonet NEXRAD.
Online airport observations preferred; model estimates are labeled. Not an approved flight briefing.
"""

import argparse
import base64
import email.utils
import fcntl
from collections import OrderedDict
from functools import lru_cache
import datetime as dt
import tempfile
import json
import math
import os
import re
import subprocess
import sys
import socket
import struct
import zlib
from pathlib import Path
from zoneinfo import ZoneInfo
import queue
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

def is_staged_update_test():
    return "--test" in sys.argv and Path(__file__).name!="piwos.py"


def project_source(name, optional=False):
    """Read a companion file from the same fetched revision during update tests."""
    if is_staged_update_test():
        return subprocess.check_output(["git","show",f"FETCH_HEAD:{name}"],text=True,timeout=10,
                                       stderr=subprocess.DEVNULL if optional else None)
    return Path(__file__).resolve().with_name(name).read_text(encoding="utf-8")


def companion(name):
    from types import ModuleType
    module=ModuleType(name)
    exec(compile(project_source(name+".py"),name+".py","exec"),module.__dict__)
    return module


CONFIG_MODULE=companion("airport_config")
OBSERVATIONS=companion("airport_observation")
try:
    CONFIG=CONFIG_MODULE.load_config(testing="--test" in sys.argv or Path(sys.argv[0]).name=="tests.py",
                                    demo=any(v in ("--demo","--help","-h") or v.startswith("--demo=") for v in sys.argv))
except (ValueError,OSError) as exc:
    raise SystemExit("PIWOS config: "+str(exc)) from None
LAT,LON=CONFIG["latitude"],CONFIG["longitude"]
AIRPORT_ID,AIRPORT_NAME=CONFIG["icao"],CONFIG["name"]
AIRPORT_HEADING=f"{AIRPORT_NAME} | {AIRPORT_ID}" if AIRPORT_NAME!=AIRPORT_ID else AIRPORT_ID
AIRPORT_ELEVATION_M=CONFIG["elevation_m"]
LOCAL_ZONE=ZoneInfo(CONFIG["timezone"])


def load_airport_layout(path=None):
    """Optional local geometry JSON, not an airport-specific bundled asset."""
    path=path or CONFIG["airport_layout_file"]
    groups=("runways","taxiways","aprons","buildings")
    if path is None or not path.is_file():
        return ((),(),(),())
    raw=json.loads(path.read_text(encoding="utf-8"))
    geometry=[]
    for name in groups:
        group=[]
        for shape in raw.get(name,[]):
            if len(shape)<2 or (name=="runways" and len(shape)!=2):
                raise ValueError("Invalid airport layout shape")
            coords=[]
            for lat,lon in shape:
                if not (-90<=lat<=90 and -180<=lon<=180):
                    raise ValueError("Invalid airport layout coordinates")
                coords.append((float(lat),float(lon)))
            group.append(tuple(coords))
        geometry.append(tuple(group))
    return tuple(geometry)


AIRPORT_RUNWAYS,AIRPORT_TAXIWAYS,AIRPORT_APRONS,AIRPORT_BUILDINGS=load_airport_layout()


def load_christmas_addon():
    # Optional companion; the existing updater runs a temporary candidate
    # script, so load the matching holiday code from FETCH_HEAD for tests.
    from types import ModuleType
    try:
        source = project_source("christmas_mode.py",optional=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None
    addon = ModuleType("christmas_mode")
    exec(compile(source, "christmas_mode.py", "exec"), addon.__dict__)
    return addon


CHRISTMAS_MODE = load_christmas_addon()

OPEN_METEO_SECONDS = 60
RTMA_CHECK_SECONDS = 120
RTMA_PUBLICATION_DELAY_MIN = 20
RELAY_SECONDS = 300  # 288 requests/day, below the free 500/day limit
RELAY_MAX_AGE_MIN = 30
RELAY_URL = "https://atisrelay.com/api/atis_relay_airport?" + urllib.parse.urlencode({"icao":AIRPORT_ID})
RELAY_KEY_FILE = Path.home() / ".config" / "piwos-public" / "atis-relay.key"
MAX_AGE_MIN = 60
NEARBY_CHECK_SECONDS = 300
NEARBY_MIN_REFRESH_SECONDS = 60
MIN_GUST_SPEED_KT = 14  # Minimum absolute peak gust speed to display.
HTTP_TIMEOUT = 20
ADSB_SECONDS = 10
ADSB_MAX_AGE = 35
PAGE_SECONDS = 15
MIN_PAGE_SECONDS = 1
MAX_PAGE_SECONDS = 300
PAGE_DELAY_FILE = Path.home() / ".config" / "piwos-public" / "page-delay-seconds"
LANDMARK_LABELS_FILE = Path.home() / ".config" / "piwos-public" / "landmark-labels"
RELAY_TRANSCRIPT_FILE = Path.home() / ".config" / "piwos-public" / "relay-transcript"
AIRCRAFT_FILE = Path(__file__).resolve().with_name("aircraft.txt")
AIRCRAFT_OVERRIDE = CONFIG["aircraft_file"]
ADSB_URL = "https://opendata.adsb.fi/api/v2/icao/"
ADSB_AREA_URL = "https://opendata.adsb.fi/api/v3/lat/{lat}/lon/{lon}/dist/{radius}"
LOCAL_TRAFFIC_CEILING_FT = 15000
MIN_LOCAL_TRAFFIC_CEILING_FT = 1000
MAX_LOCAL_TRAFFIC_CEILING_FT = 65000
LOCAL_TRAFFIC_CEILING_FILE = Path.home() / ".config" / "piwos-public" / "local-traffic-ceiling-ft"
ADSB_HTTP_LOCK = threading.Lock()
ADSB_NEXT_REQUEST = 0.0
TRAFFIC_URL = "https://atisrelay.com/api/traffic/flights/"
TRAFFIC_LEDGER = Path.home() / ".config" / "piwos-public" / "traffic-usage.json"
TRAFFIC_MONTH_LIMIT = 900  # Leave 100 of the free 1,000 traffic requests unused.
TRAFFIC_DAY_LIMIT = 30
TRAFFIC_GAP_SECONDS = 120  # Hide an old destination after a prolonged signal gap.
TRAFFIC_MAX_AGE = 600      # Match the current SWIM state, never historical schedules.


def watch_hex(reg):
    """Convert a standard US civil N-number to its assigned Mode-S address."""
    letters = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    match = re.fullmatch(r"N([1-9][0-9]{0,4})([A-HJ-NP-Z]{0,2})", reg.strip().upper())
    if not match or len(match[1])+len(match[2]) > 5:
        raise ValueError(f"Invalid US aircraft registration: {reg}")
    digits, suffix = match.groups()
    n = 0xA00001 + (int(digits[0])-1)*101711
    for digit, stride in zip(digits[1:4], (10111,951,35)):
        n += 601+int(digit)*stride
    if len(digits) == 5:
        n += 25+int(digits[4])
    elif suffix:
        if len(digits) == 4:
            n += letters.index(suffix[0])+1
        else:
            n += letters.index(suffix[0])*25+1
            if len(suffix) == 2:
                n += letters.index(suffix[1])+1
    return f"{n:06x}"


def load_aircraft(path=None, override=None):
    """One US tail number per line; blank lines and # comments are allowed.

    A per-Pi override is optional, so local edits do not dirty the Git checkout.
    An empty file is valid and intentionally disables aircraft queries.
    """
    if path is None:
        path = AIRCRAFT_FILE
    if override is None:
        override = AIRCRAFT_OVERRIDE
    chosen = override if override is not None and override.is_file() else path
    if not chosen.is_file():
        return {}
    result = {}
    for line_no, line in enumerate(chosen.read_text(encoding="utf-8-sig").splitlines(), 1):
        reg = line.split("#", 1)[0].strip().upper()
        if not reg:
            continue
        try:
            if "," in reg:
                registration,hex_id=(part.strip() for part in reg.split(",",1))
                if not re.fullmatch(r"[A-Z0-9-]{2,12}",registration) or not re.fullmatch(r"[0-9A-F]{6}",hex_id):
                    raise ValueError("Expected registration, six-digit hex address")
                result[hex_id.lower()]=registration
            else:
                result[watch_hex(reg)] = reg
        except ValueError as exc:
            raise ValueError(f"{chosen.name}:{line_no}: {exc}") from exc
    return result


USER_AGENT = "PIWOS-Public/1.0 (personal weather dashboard)"
UTC = dt.timezone.utc
METEO_URL = "https://api.open-meteo.com/v1/forecast"
RTMA_URL = "https://nomads.ncep.noaa.gov/cgi-bin/filter_rtma_ru.pl"
# Each theme retains the standard flight-category hue at a comfortable brightness.
# Each tuple is (background, text, control background, control active background).
PALETTES = {
    "light": {
        "VFR":     ("#A7DDAE", "#173624", "#8CCF96", "#76BE83"),
        "MVFR":    ("#A7CBF4", "#1A344F", "#8CB9ED", "#77A9E2"),
        "IFR":     ("#F5B3B6", "#482B2D", "#EBA0A4", "#DE9298"),
        "LIFR":    ("#D9B8EE", "#402C48", "#CCA3E6", "#BC92D9"),
        "UNKNOWN": ("#E4E7E9", "#293339", "#CCD2D6", "#BBC5CA"),
    },
    "dark": {
        "VFR":     ("#20382B", "#EAF5ED", "#32513E", "#42644E"),
        "MVFR":    ("#243A52", "#EEF4FF", "#354F6B", "#466383"),
        "IFR":     ("#4B2E32", "#FFF1F1", "#684146", "#7D5157"),
        "LIFR":    ("#42324C", "#F8EFFC", "#594267", "#6E517E"),
        "UNKNOWN": ("#30383D", "#F0F4F6", "#46535A", "#56676F"),
    },
}
COLORS = {category: palette[0] for category, palette in PALETTES["light"].items()}

# Full-saturation indicators stand out against the muted dark backgrounds.
CATEGORY_DOTS = {
    "VFR": "#2CE056",
    "MVFR": "#3C9BFF",
    "IFR": "#FF4D56",
    "LIFR": "#F15CFF",
    "UNKNOWN": "#AAB3BA",
}

def palette_for(category, dark=False):
    return PALETTES["dark" if dark else "light"].get(
        category, PALETTES["dark" if dark else "light"]["UNKNOWN"]
    )


M_TO_FT = 1 / 0.3048
M_TO_SM = 1 / 1609.344
MS_TO_KT = 1.94384449

WEATHER_CODES = {
    0: "Clear", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Freezing fog", 51: "Light drizzle", 53: "Drizzle",
    55: "Heavy drizzle", 56: "Light freezing drizzle", 57: "Freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Light freezing rain",
    67: "Freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow",
    77: "Snow grains", 80: "Light rain showers", 81: "Rain showers",
    82: "Heavy rain showers", 85: "Light snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm / hail", 99: "Heavy thunderstorm / hail"
}

@dataclass
class Sample:
    valid: dt.datetime
    values: dict = field(default_factory=dict)

@dataclass
class Feed:
    sample: Sample | None = None
    checked: dt.datetime | None = None
    status: str = "Waiting for first check"

def now_utc():
    return dt.datetime.now(UTC)

def zulu_clock(now):
    local = now.astimezone(LOCAL_ZONE)
    minutes = int(local.utcoffset().total_seconds()/60)
    sign="+" if minutes>=0 else "-"
    hours,remainder=divmod(abs(minutes),60)
    offset=f"{sign}{hours}" + (f":{remainder:02}" if remainder else "")
    return f"{now.astimezone(UTC):%H:%M:%S}Z (UTC{offset})"


def utc_phase_delay(now, phase_ms=0):
    """Milliseconds to the next wall-clock second at the requested phase.

    Recalculate on every callback so rendering time does not accumulate as
    clock drift. Round up to avoid firing before the target second.
    """
    remaining = (phase_ms*1000-now.microsecond) % 1_000_000
    return ((remaining or 1_000_000)+999)//1000





def sun_elevation(instant):
    """Geometric solar altitude at the configured airport (NOAA/Meeus solar-position equations)."""
    julian = instant.timestamp()/86400 + 2440587.5
    century = (julian-2451545)/36525
    mean_long = (280.46646+century*(36000.76983+century*.0003032)) % 360
    mean_anom = math.radians(357.52911+century*(35999.05029-.0001537*century))
    eccentricity = .016708634-century*(.000042037+.0000001267*century)
    center = ((1.914602-century*(.004817+.000014*century))*math.sin(mean_anom)
              +(.019993-.000101*century)*math.sin(2*mean_anom)
              +.000289*math.sin(3*mean_anom))
    omega = math.radians(125.04-1934.136*century)
    apparent_long = math.radians(mean_long+center-.00569-.00478*math.sin(omega))
    obliq = 23+(26+(21.448-century*(46.815+century*(.00059-century*.001813)))/60)/60
    obliq = math.radians(obliq+.00256*math.cos(omega))
    declination = math.asin(math.sin(obliq)*math.sin(apparent_long))
    y = math.tan(obliq/2)**2
    l = math.radians(mean_long)
    eqtime = 4*math.degrees(y*math.sin(2*l)-2*eccentricity*math.sin(mean_anom)
                 +4*eccentricity*y*math.sin(mean_anom)*math.cos(2*l)
                 -.5*y*y*math.sin(4*l)-1.25*eccentricity**2*math.sin(2*mean_anom))
    utc = instant.astimezone(UTC)
    minutes = utc.hour*60+utc.minute+utc.second/60+utc.microsecond/60_000_000
    solar_time = (minutes+eqtime+4*LON) % 1440
    hour_angle = math.radians(solar_time/4-180)
    latitude = math.radians(LAT)
    sine_alt = (math.sin(latitude)*math.sin(declination) +
                math.cos(latitude)*math.cos(declination)*math.cos(hour_angle))
    return math.degrees(math.asin(max(-1,min(1,sine_alt))))


@lru_cache(maxsize=4)
def daylight_for_date(day):
    """Calculate day's civil dawn, sunrise, sunset and civil dusk in Eastern time.

    At sunrise/set the solar center is -0.833 degrees (standard refraction and
    disk radius); civil twilight boundaries use -6 degrees. Search the actual
    local day in UTC so daylight-saving transitions work correctly.
    """
    start = dt.datetime.combine(day, dt.time.min, tzinfo=LOCAL_ZONE).astimezone(UTC)
    end = dt.datetime.combine(day+dt.timedelta(days=1), dt.time.min,
                              tzinfo=LOCAL_ZONE).astimezone(UTC)
    step = dt.timedelta(minutes=20)
    result = {}
    left, a = start, sun_elevation(start)
    while left < end:
        right = min(end, left+step)
        b = sun_elevation(right)
        for threshold, rising, setting in ((-6, "dawn", "dusk"),
                                          (-.833, "sunrise", "sunset")):
            if (a < threshold <= b) or (a >= threshold > b):
                upward = b > a
                lo, hi = left, right
                for _ in range(13):
                    mid = lo+(hi-lo)/2
                    if (sun_elevation(mid) >= threshold) == upward:
                        hi = mid
                    else:
                        lo = mid
                result[rising if upward else setting] = (lo+(hi-lo)/2).astimezone(LOCAL_ZONE)
        left, a = right, b
    return result


def daylight_schedule(now):
    """Return upcoming events and their optional next-day date heading."""
    local = now.astimezone(LOCAL_ZONE)
    for offset in (0, 1):
        day = local.date()+dt.timedelta(days=offset)
        values = daylight_for_date(day)
        entries = []
        for key, name in (("dawn", "CIVIL DAWN"), ("sunrise", "SUNRISE"),
                          ("sunset", "SUNSET"), ("dusk", "CIVIL DUSK")):
            event = values.get(key)
            if event is None or local >= event:
                continue
            rounded = event+dt.timedelta(seconds=30)
            entries.append((key, name, rounded.strftime("%H:%M %Z")))
        if entries:
            heading = f"TOMORROW · {day:%A %b} {day.day}".upper() if offset else ""
            return entries, heading
    return [], ""




def daylight_metrics(entries, label_font, time_font, body_size, available_width, heading=""):
    """Measure the event row and optional centered tomorrow heading."""
    for size in range(max(5, round(body_size*.66)), 4, -1):
        time_font.configure(size=-size)
        label_font.configure(size=-max(5, round(size*.76)))
        icon = max(8, round(size*1.58))
        gap = max(4, size//3)
        between = max(5, size//2)
        widths = [icon+gap+max(label_font.measure(name), time_font.measure(value))
                  for _,name,value in entries]
        width = sum(widths)+between*max(0,len(entries)-1)
        height = max(icon, label_font.metrics("linespace")+time_font.metrics("linespace"))
        heading_h = label_font.metrics("linespace")+max(3,size//4) if heading else 0
        if heading:
            width = max(width,label_font.measure(heading))
        if width <= available_width:
            break
    return width,height+heading_h,icon,gap,between,widths,heading_h,heading


def draw_daylight_icon(canvas, kind, x, y, size, color):
    """Distinct sunrise/sunset and twilight line icons, no emoji/font dependency."""
    tag = "daylight-row"
    unit = size/24
    def line(points):
        canvas.create_line(*(coord for px,py in points for coord in (x+px*unit,y+py*unit)),
                           fill=color,width=max(1,1.6*unit),capstyle="round",joinstyle="round",tags=tag)
    def arc(a,b,c,d,start,extent):
        canvas.create_arc(x+a*unit,y+b*unit,x+c*unit,y+d*unit,
                          start=start,extent=extent,style="arc",outline=color,
                          width=max(1,1.5*unit),tags=tag)
    # Dawn/dusk show a sun below the horizon, sunrise/sunset above it.
    line(((2,16),(22,16)))
    if kind in ("sunrise","sunset"):
        arc(6,10,18,22,0,180)
        for xx,yy,ex,ey in ((4,10,2,8),(20,10,22,8),(12,7,12,5)):
            line(((xx,yy),(ex,ey)))
    else:
        arc(6,17,18,29,0,180)
        line(((5,12),(7,10))); line(((17,10),(19,12)))
    # Rising versus setting arrow at top, distinct even in monochrome.
    if kind in ("sunrise","dawn"):
        line(((12,2),(12,7))); line(((9,5),(12,2),(15,5)))
    else:
        line(((12,2),(12,7))); line(((9,4),(12,7),(15,4)))


def draw_daylight_row(canvas, entries, metrics, x, y, label_font, time_font, fg):
    _,height,icon,gap,between,widths,heading_h,heading = metrics
    canvas.delete("daylight-row")
    if heading_h:
        canvas.create_text(x,y,text=heading,font=label_font,anchor="n",
                           fill=fg,tags="daylight-row")
        y += heading_h
        height -= heading_h
    row_width = sum(widths)+between*max(0,len(entries)-1)
    left = x-row_width/2
    label_h = label_font.metrics("linespace")
    text_h = label_h+time_font.metrics("linespace")
    for (kind,name,value), item_width in zip(entries,widths):
        draw_daylight_icon(canvas, kind, left, y+(height-icon)/2, icon, fg)
        text_x, text_y = left+icon+gap, y+(height-text_h)/2
        canvas.create_text(text_x,text_y,text=name,font=label_font,
                           anchor="nw",fill=fg,tags="daylight-row")
        canvas.create_text(text_x,text_y+label_h,text=value,font=time_font,
                           anchor="nw",fill=fg,tags="daylight-row")
        left += item_width+between


DIMMING_FILE = Path.home() / ".config" / "piwos-public" / "dimming.json"
DEFAULT_DIMMING = {"enabled": True, "start": 22*60, "end": 4*60, "percent": 25}


def load_dimming(path=DIMMING_FILE):
    settings = DEFAULT_DIMMING.copy()
    try:
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            return settings
        if isinstance(data.get("enabled"), bool):
            settings["enabled"] = data["enabled"]
        for key, limit in (("start",1439),("end",1439),("percent",90)):
            value = data.get(key)
            if type(value) is int and 0 <= value <= limit:
                settings[key] = value
    except (OSError, ValueError):
        pass
    return settings


def save_dimming(settings, path=DIMMING_FILE):
    temp_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
            temp_path = Path(out.name)
            json.dump(settings, out)
            out.write("\n")
        os.replace(temp_path, path)
    except OSError as exc:
        print("PIWOS: could not save night dimming:", exc, flush=True)
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def dim_active(now, settings):
    if not settings["enabled"]:
        return False
    local = now.astimezone(LOCAL_ZONE)
    minute = local.hour*60 + local.minute
    start,end = settings["start"],settings["end"]
    if start < end:
        return start <= minute < end
    if start > end:
        return minute >= start or minute < end
    return False  # Equal endpoints are a zero-length schedule.


def display_brightness(now, settings):
    return (100-settings["percent"])/100 if dim_active(now,settings) else 1.0


def local_time_label(minute):
    hour,minute = divmod(minute,60)
    return f"{hour%12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


def adjusted_dim_setting(settings, action, field=None):
    if action == "reset":
        return DEFAULT_DIMMING.copy()
    result = settings.copy()
    if action == "toggle":
        result["enabled"] = not result["enabled"]
    elif action != "noop":
        delta = int(action)
        if field in ("start","end"):
            result[field] = (result[field]+delta)%1440
    return result


@lru_cache(maxsize=1024)
def dim_color(color, brightness):
    if brightness == 1 or len(color) != 7 or not color.startswith("#"):
        return color
    return "#" + "".join(f"{round(int(color[i:i+2],16)*brightness):02x}" for i in (1,3,5))


# Standard transparent PNG, replaceable without editing the Python code.
LOGO_FILE = Path(__file__).resolve().with_name("logo.png")


def logo_size(w, h, pad, menu_width):
    """Scale the corner logo with the screen; never intrude on the menu."""
    return max(0, min(128, round(min(w,h)*64/720), w-3*pad-menu_width))


@lru_cache(maxsize=8)
def logo_rgb(image, background):
    """Let Tk decode and composite the PNG; retain ordinary RGB pixels."""
    rows = image.tk.splitlist(image.tk.call(str(image),"data","-background",background))
    return bytes(component for row in rows for color in image.tk.splitlist(row)
                 for component in bytes.fromhex(color[1:]))


def resize_rgb(source, width, height, size):
    """Box-filter RGB image data into a square, suitable for the corner logo."""
    if width < 1 or height < 1 or len(source) != width*height*3:
        raise ValueError("Invalid logo image data")
    result = bytearray()
    for y in range(size):
        y0, y1 = y*height//size, max(y*height//size+1,(y+1)*height//size)
        for x in range(size):
            x0, x1 = x*width//size, max(x*width//size+1,(x+1)*width//size)
            count = (y1-y0)*(x1-x0)
            for channel in range(3):
                total = sum(sum(source[(row*width+x0)*3+channel:(row*width+x1)*3:3])
                            for row in range(y0,y1))
                result.append(round(total/count))
    return bytes(result)


def logo_ppm(image, size, bg, brightness):
    """Resize the PNG over the category background and apply night dimming."""
    pixels = resize_rgb(logo_rgb(image,bg),image.width(),image.height(),size)
    ppm = f"P6\n{size} {size}\n255\n".encode("ascii")+pixels
    return dim_ppm(ppm,brightness) if brightness != 1 else ppm


def logo_safe_text_y(y, center, widths, heights, gaps, pad, size):
    """Keep each top-left weather text line clear of the corner logo."""
    if not size:
        return y
    edge = pad+size+max(4,pad//3)
    offset = 0
    for i, (width,height) in enumerate(zip(widths,heights)):
        if y+offset < edge and center-width/2 < edge:
            return edge
        offset += height+(gaps[i] if i < len(gaps) else 0)
    return y


class DimDrawing:
    """Apply the same brightness multiplier to all vector drawing colors."""
    def __init__(self, canvas, brightness):
        self.canvas, self.brightness = canvas, brightness

    def __getattr__(self, name):
        method = getattr(self.canvas, name)
        if self.brightness == 1 or not name.startswith("create_"):
            return method
        def draw(*args, **kwargs):
            for key in ("fill","outline"):
                if isinstance(kwargs.get(key),str):
                    kwargs[key] = dim_color(kwargs[key],self.brightness)
            return method(*args,**kwargs)
        return draw


def dim_ppm(data, brightness):
    """Scale RGB pixels in a Tk-exported binary PPM; keep the header intact."""
    if isinstance(data, str):
        data = data.encode("latin-1")
    header = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255(?:\r\n|[\n\r\t ])",data)
    if header is None or len(data)-header.end() != int(header[1])*int(header[2])*3:
        raise ValueError("Unexpected Tk map-image format")
    table = bytes(round(v*brightness) for v in range(256))
    return data[:header.end()]+data[header.end():].translate(table)


@lru_cache(maxsize=65536)
def dark_map_color(r,g,b):
    """Recolor already fetched OSM pixels, retaining roads, water and labels."""
    lo=min(r,g,b)
    lum=(r*54+g*183+b*19)//256
    if lo>=248:
        # White street surfaces and casings stay distinguishable from land.
        rgb=(66,76,84)
    elif b>r+14 and g>r+8 and b>=g-5:
        # Blue water and waterways.
        rgb=(18,39,56)
    elif g>r+7 and g>b+12 and lum>110:
        # Parks and forests.
        rgb=(29,53,44)
    elif r>g+12 and r>b+20 and lum>115:
        # Yellow/orange/red highway surfaces.
        rgb=(112,85,50) if r>g+25 else (88,77,55)
    else:
        # Pale land becomes navy-gray; originally dark text becomes light.
        # A continuous curve retains antialiased lettering and boundaries.
        level=round(23+(255-lum)*.70)
        rgb=(max(0,level-3),min(255,level+6),min(255,level+12))
    return bytes(rgb)


def dark_map_ppm(data, brightness=1.0):
    """Locally style an OSM raster tile, then apply existing night dimming."""
    if isinstance(data,str):
        data=data.encode("latin-1")
    header=re.match(rb"P6\s+(\d+)\s+(\d+)\s+255(?:\r\n|[\n\r\t ])",data)
    if header is None or len(data)-header.end()!=int(header[1])*int(header[2])*3:
        raise ValueError("Unexpected Tk map-image format")
    pixels=data[header.end():]
    styled=b"".join(dark_map_color(r,g,b) for r,g,b in zip(pixels[::3],pixels[1::3],pixels[2::3]))
    return dim_ppm(data[:header.end()]+styled,brightness)


def dim_photo(image, tk, brightness, dark_map=False):
    # Tk 8.6 can export PNG-backed PhotoImages as binary PPM and read them
    # back directly. No Pillow install, extra downloads or monitor changes.
    transform=dark_map_ppm if dark_map else dim_ppm
    try:
        ppm = image.tk.call(str(image), "data", "-format", "ppm")
        return tk.PhotoImage(data=transform(ppm,brightness),format="ppm")
    except (ValueError, UnicodeError, TypeError, tk.TclError):
        # Older/alternate builds may export Tcl color rows instead. The
        # full-colour fallback still only runs once per cached tile.
        rows = image.tk.splitlist(image.tk.call(str(image),"data","-background","#000000"))
        pixels = bytearray()
        for row in rows:
            for color in image.tk.splitlist(row):
                if not re.fullmatch(r"#[0-9a-fA-F]{6}",color):
                    raise ValueError("Unexpected Tk map-image color")
                pixels.extend(bytes.fromhex(color[1:]))
        header = f"P6\n{image.width()} {image.height()}\n255\n".encode("ascii")
        return tk.PhotoImage(data=transform(header+pixels,brightness),format="ppm")


def repo_update_time():
    """Read the local checkout's latest Git HEAD movement (clone or update).
    Do this once per launch; the updater restarts the GUI after installing.
    """
    try:
        line = subprocess.run(
            ["git", "-C", str(Path(__file__).resolve().parent), "reflog", "-1",
             "--date=iso-strict", "--format=%gD", "HEAD"],
            check=True, capture_output=True, text=True, timeout=2,
        ).stdout.strip()
        match = re.search(r"@\{([^}]+)\}", line)
        if match:
            stamp = dt.datetime.fromisoformat(match[1])
            if stamp.tzinfo is not None:
                return stamp.astimezone(UTC)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None

def repo_update_label(timestamp):
    return "Repo last updated: " + (timestamp.astimezone(UTC).strftime("%Y-%m-%d %H:%MZ") if timestamp else "unavailable")

GIT_UPDATE_MENU_LABELS = {
    "idle": "Check for GitHub updates",
    "checking": "GitHub: checking...",
    "up-to-date": "Check GitHub: up to date",
    "updated": "Check GitHub: updated",
    "fetch-failed": "Check GitHub: network error",
    "local-edits": "Check GitHub: local edits",
    "diverged": "Check GitHub: branches differ",
    "test-failed": "Check GitHub: tests failed",
    "merge-failed": "Check GitHub: merge failed",
    "error": "Check GitHub: update error",
    "request-failed": "Check GitHub: request failed",
    "launcher-required": "Check GitHub (reload launcher)",
    "restart-failed": "GitHub: could not reload",
    "restarting": "GitHub: restarting...",
    "demo": "GitHub: disabled in demo",
}


def git_update_status(directory):
    """Read only the private mailbox created by the launcher."""
    if directory is None or not directory.is_dir():
        return "launcher-required"
    try:
        if (directory / "request").exists():
            return "checking"
        status = (directory / "status").read_text().strip()
        return status if status in GIT_UPDATE_MENU_LABELS else "idle"
    except OSError:
        return "idle"


def request_git_update(directory):
    if directory is None or not directory.is_dir():
        return "launcher-required"
    if git_update_status(directory) == "checking":
        return "checking"
    try:
        (directory / "request").touch(exist_ok=True)
        return "checking"
    except OSError:
        return "request-failed"


def git_check_stamp(directory):
    """mtime is the time the launcher atomically published the result."""
    if directory is None or git_update_status(directory) in ("checking","idle","launcher-required"):
        return ""
    try:
        return dt.datetime.fromtimestamp((directory/"status").stat().st_mtime,UTC).strftime("%H:%M:%SZ")
    except OSError:
        return ""


def git_update_menu_label(theme):
    status=theme.get("git_status","idle")
    label=GIT_UPDATE_MENU_LABELS.get(status,GIT_UPDATE_MENU_LABELS["idle"])
    stamp=theme.get("git_checked","")
    if stamp and status in ("up-to-date","updated","fetch-failed","test-failed","local-edits",
                            "diverged","merge-failed","error"):
        return f"{label} ({stamp})"
    return label


def process_token(pid):
    """Linux start time prevents accidentally waiting for a reused PID."""
    try:
        fields=Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()
        return None if fields[0]=="Z" else fields[19]
    except (OSError,IndexError):
        return None


def launcher_parent(repo):
    """Identify only the PIWOS shell wrapper, never arbitrary parent shells."""
    pid=os.getppid()
    try:
        proc=Path(f"/proc/{pid}")
        argv=[os.fsdecode(part) for part in (proc/"cmdline").read_bytes().split(b"\0") if part]
        if (argv and Path(argv[0]).name in ("bash","sh","run-weather.sh")
                and any(Path(arg).name=="run-weather.sh" for arg in argv)
                and (proc/"cwd").resolve()==repo.resolve()
                and process_token(pid) is not None):
            return pid
    except OSError:
        pass
    return None


# Detached relay helper waits for the old GUI AND its wrapper to finish
# normally, then starts the new updater. No simultaneous Git processes,
# signals to unrelated processes, or destructive checkout operations.
LAUNCHER_RESTART_HELPER = """
import os,sys,time
from pathlib import Path
import json
def token(pid):
    try:
        f=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()
        return None if f[0]=='Z' else f[19]
    except (OSError,IndexError):
        return None
waiters=json.loads(sys.argv[1])
deadline=time.monotonic()+90
while any(token(pid)==start for pid,start in waiters):
    if time.monotonic()>=deadline:
        print('PIWOS: prior launcher did not exit; refusing duplicate launch',flush=True)
        sys.exit(1)
    time.sleep(.15)
os.environ.pop('PIWOS_UPDATE_DIR',None)
os.execv('/bin/bash',['/bin/bash',*sys.argv[2:]])
"""


def schedule_launcher_restart(repo,args,log_path=None):
    launcher=repo/"run-weather.sh"
    if not launcher.is_file() or not (repo/".git").exists():
        return False
    pids=[os.getpid()]
    parent=launcher_parent(repo)
    if parent is not None:
        pids.append(parent)
    waiters=[(pid,token) for pid in pids if (token:=process_token(pid)) is not None]
    if not waiters or waiters[0][0]!=os.getpid():
        return False
    log_path=log_path or (Path.home()/".config"/"piwos-public"/"launcher-restart.log")
    try:
        log_path.parent.mkdir(parents=True,exist_ok=True)
        with log_path.open("a") as log:
            subprocess.Popen([sys.executable,"-c",LAUNCHER_RESTART_HELPER,json.dumps(waiters),
                              str(launcher),*args],cwd=repo,stdin=subprocess.DEVNULL,
                             stdout=log,stderr=log,start_new_session=True)
        return True
    except OSError as exc:
        print("PIWOS: could not restart launcher:",exc,flush=True)
        return False


def minutes_old(timestamp, now):
    return max(0, int((now - timestamp).total_seconds() // 60))

def fresh(sample, now):
    return sample is not None and -120 <= (now - sample.valid).total_seconds() < MAX_AGE_MIN * 60

def age(timestamp, now):
    if timestamp is None:
        return "not yet"
    n = minutes_old(timestamp, now)
    return "just now" if n == 0 else f"{n} min ago"

def number(x, low=None, high=None):
    try:
        x = float(x)
    except (ValueError, TypeError):
        return None
    if not math.isfinite(x) or (low is not None and x < low) or (high is not None and x > high):
        return None
    return x

def convert(value, factor=1.0, offset=0.0):
    return None if value is None else value * factor + offset

def altimeter(pressure_pa, elevation_m):
    """Estimated standard-atmosphere reduction of station pressure, in inHg."""
    p = number(pressure_pa, 70000, 115000)
    h = number(elevation_m, -500, 3000)
    if p is None or h is None:
        return None
    return (p / 3386.389) / ((1 - 0.0065 * h / 288.0) ** 5.2561)

def flight_category(ceiling_ft, visibility_sm):
    """Worst of the two criteria, using unrounded observations.
    If either criterion is missing, don't claim a category.
    """
    c = number(ceiling_ft, 0)
    v = number(visibility_sm, 0)
    if c is None or v is None:
        return "UNKNOWN"
    if c < 500 or v < 1:
        return "LIFR"
    if c < 1000 or v < 3:
        return "IFR"
    if c <= 3000 or v <= 5:
        return "MVFR"
    return "VFR"

def http_get(url, params):
    request = urllib.request.Request(
        url + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
    )
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
        return response.read(5_000_001)

def meteo_params():
    return {
        "latitude": LAT, "longitude": LON,
        **({"elevation":AIRPORT_ELEVATION_M} if AIRPORT_ELEVATION_M is not None else {}),
        "current": ",".join((
            "temperature_2m", "dew_point_2m", "wind_direction_10m", "wind_speed_10m",
            "wind_gusts_10m", "surface_pressure", "visibility", "cloud_cover", "weather_code", "is_day"
        )),
        "wind_speed_unit": "kn", "timezone": "GMT",
    }

def parse_meteo(payload):
    data = json.loads(payload)
    cur = data["current"]
    stamp = dt.datetime.fromisoformat(cur["time"])
    stamp = stamp.replace(tzinfo=UTC) if stamp.tzinfo is None else stamp.astimezone(UTC)
    vals = {
        "temp": number(cur.get("temperature_2m"), -75, 65),
        "dew": number(cur.get("dew_point_2m"), -90, 50),
        "wind_dir": number(cur.get("wind_direction_10m"), 0, 360),
        "wind_speed": number(cur.get("wind_speed_10m"), 0, 250),
        "gust": number(cur.get("wind_gusts_10m"), 0, 300),
        "pressure": convert(number(cur.get("surface_pressure"), 700, 1150), 100),
        "elevation": number(data.get("elevation"), -500, 3000),
        "vis": convert(number(cur.get("visibility"), 0, 100000), M_TO_SM),
        "cloud": number(cur.get("cloud_cover"), 0, 100),
        "weather_code": number(cur.get("weather_code"), 0, 99),
        "is_day": number(cur.get("is_day"), 0, 1),
    }
    if not any(v is not None for k, v in vals.items() if k not in ("elevation", "is_day")):
        raise ValueError("No weather values returned by Open-Meteo")
    return Sample(stamp, vals)

def fetch_meteo():
    return parse_meteo(http_get(METEO_URL, meteo_params()))

def latest_cycle(now):
    t = now - dt.timedelta(minutes=RTMA_PUBLICATION_DELAY_MIN)
    return t.replace(minute=t.minute // 15 * 15, second=0, microsecond=0)

# NOAA GRIB2 discipline, category, number (NCEP inventory)
GRIB_FIELDS = {
    (0, 3, 5): "elevation",
    (0, 3, 0): "pressure",
    (0, 0, 0): "temp",
    (0, 0, 6): "dew",
    (0, 2, 0): "wind_dir",
    (0, 2, 1): "wind_speed",
    (0, 2, 22): "gust",
    (0, 19, 0): "vis",
    (0, 6, 13): "ceiling",
}

def rtma_params(cycle):
    lon360 = LON % 360
    p = {
        "dir": f"/rtma2p5_ru.{cycle:%Y%m%d}",
        "file": f"rtma2p5_ru.t{cycle:%H%M}z.2dvaranl_ndfd.grb2",
        "subregion": "",
        "leftlon": round(lon360 - 0.15, 3),
        "rightlon": round(lon360 + 0.15, 3),
        "toplat": round(LAT + 0.15, 3),
        "bottomlat": round(LAT - 0.15, 3),
    }
    for variable in ("CEIL", "VIS", "TMP", "DPT", "WDIR", "WIND", "GUST", "PRES", "HGT"):
        p["var_" + variable] = "on"
    for level in ("surface", "cloud_ceiling", "2_m_above_ground", "10_m_above_ground"):
        p["lev_" + level] = "on"
    return p

def decode_rtma(payload):
    import eccodes as ec
    if not payload.startswith(b"GRIB") or len(payload) > 5_000_000:
        raise ValueError("NOAA did not return the expected small GRIB2 file")
    vals, valid = {}, None
    with tempfile.TemporaryFile() as f:
        f.write(payload)
        f.seek(0)
        while True:
            gid = ec.codes_grib_new_from_file(f)
            if gid is None:
                break
            try:
                key = tuple(ec.codes_get(gid, k) for k in
                            ("discipline", "parameterCategory", "parameterNumber"))
                field = GRIB_FIELDS.get(key)
                if field is None:
                    continue
                stamp = dt.datetime.strptime(
                    f"{ec.codes_get(gid, 'dataDate'):08d}{ec.codes_get(gid,'dataTime'):04d}",
                    "%Y%m%d%H%M"
                ).replace(tzinfo=UTC)
                if valid is not None and stamp != valid:
                    raise ValueError("Inconsistent NOAA analysis timestamps")
                valid = stamp
                point = ec.codes_grib_find_nearest(gid, LAT, LON % 360, npoints=1)[0]
                value = number(point["value"])
                if point["distance"] > 8:
                    continue
                if ec.codes_get(gid, "bitmapPresent") and value == ec.codes_get(gid, "missingValue"):
                    continue
                if field in ("temp", "dew"):
                    value = number(convert(value, 1, -273.15), -100, 70)
                elif field in ("wind_speed", "gust"):
                    value = number(convert(value, MS_TO_KT), 0, 300)
                elif field == "wind_dir":
                    value = number(value, 0, 360)
                elif field == "vis":
                    value = convert(number(value, 0, 100000), M_TO_SM)
                elif field == "ceiling":
                    value = convert(number(value, 0, 30000), M_TO_FT)
                elif field == "pressure":
                    value = number(value, 70000, 115000)
                elif field == "elevation":
                    value = number(value, -500, 3000)
                vals[field] = value
            finally:
                ec.codes_release(gid)
    if valid is None or not any(v is not None for k, v in vals.items() if k != "elevation"):
        raise ValueError("No usable weather fields in NOAA data")
    return Sample(valid, vals)

def fetch_rtma(cycle):
    return decode_rtma(http_get(RTMA_URL, rtma_params(cycle)))

def summary_error(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code}; retrying"
    if isinstance(exc, ModuleNotFoundError):
        return "Install python3-eccodes"
    if isinstance(exc, (urllib.error.URLError, TimeoutError)):
        return "Network error; retrying"
    return "Data error; retrying"

def wait_for_refresh(stop, refresh, interval, minimum=0):
    """Wake a periodic worker early, but never bypass its minimum interval."""
    if refresh is None:
        stop.wait(interval)
        return
    minimum = min(minimum, interval)
    if stop.wait(minimum):
        return
    refresh.wait(max(0, interval - minimum))
    refresh.clear()

GLM_URL = "https://noaa-goes19.s3.amazonaws.com"
LIGHTNING_SECONDS = 60
LIGHTNING_WINDOW_MIN = 30
LIGHTNING_MAX_AGE_SECONDS = 180
LIGHTNING_RANGES_NM = (10, 20, 40)
LIGHTNING_DIRECTIONS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def lightning_sector(lat, lon):
    """Return distance band and true compass sector from the airport."""
    p1, p2 = math.radians(LAT), math.radians(lat)
    dp, dl = p2 - p1, math.radians(lon - LON)
    a = math.sin(dp / 2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl / 2)**2
    distance = 3440.065 * 2 * math.asin(min(1.0, math.sqrt(a)))
    if distance > LIGHTNING_RANGES_NM[-1]:
        return None
    bearing = math.degrees(math.atan2(math.sin(dl)*math.cos(p2),
                  math.cos(p1)*math.sin(p2)-math.sin(p1)*math.cos(p2)*math.cos(dl))) % 360
    band = next(i for i, radius in enumerate(LIGHTNING_RANGES_NM) if distance <= radius)
    direction = int((bearing + 22.5) // 45) % 8
    return band, direction


def glm_interval(key):
    """NOAA filenames encode UTC year/day-of-year/hour/minute/second/tenth."""
    m = re.fullmatch(r"GLM-L2-LCFA/\d{4}/\d{3}/\d{2}/OR_GLM-L2-LCFA_G19_s(\d{14})_e(\d{14})_c\d{14}\.nc", key)
    if not m:
        return None
    def decode(stamp):
        return dt.datetime.strptime(stamp[:13], "%Y%j%H%M%S").replace(
            tzinfo=UTC, microsecond=int(stamp[13])*100000)
    start, end = decode(m[1]), decode(m[2])
    return (start, end) if 18 <= (end-start).total_seconds() <= 22 else None


def glm_list(now):
    # At most 180 files/hour; include the previous hour around UTC midnight.
    oldest = now - dt.timedelta(minutes=LIGHTNING_WINDOW_MIN+5)
    hours = {t.replace(minute=0, second=0, microsecond=0) for t in (oldest, now)}
    files = {}
    for hour in sorted(hours):
        prefix = hour.strftime("GLM-L2-LCFA/%Y/%j/%H/")
        response = http_get(GLM_URL + "/", {"list-type": "2", "prefix": prefix})
        root = ET.fromstring(response)
        if root.tag.rsplit("}",1)[-1] != "ListBucketResult":
            raise ValueError("Unexpected GOES file listing")
        if root.findtext("{*}IsTruncated") == "true":
            raise ValueError("Unexpected partial GOES file listing")
        for row in root.findall("{*}Contents"):
            key = row.findtext("{*}Key", "")
            times = glm_interval(key)
            if times and oldest <= times[1] <= now:
                # In the event of retransmissions prefer the newest creation.
                files[times] = max(key, files.get(times, key))
    return [(start,end,key) for (start,end),key in sorted(files.items())]


def glm_file_counts(key, dataset):
    """Read flash centroids once, excluding failed quality flags and masked values."""
    url = GLM_URL + "/" + urllib.parse.quote(key, safe="/")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
        raw = response.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError("Unexpectedly large GOES file")
    return glm_decode_counts(raw,dataset)


def glm_decode_counts(raw,dataset):
    # netCDF4 automatically unpacks scale/offset, unsigned and missing values.
    with dataset("glm.nc", memory=raw) as nc:
        lat = nc.variables["flash_lat"][:]
        lon = nc.variables["flash_lon"][:]
        quality = nc.variables["flash_quality_flag"][:]
        if not len(lat) == len(lon) == len(quality):
            raise ValueError("Inconsistent GLM flash arrays")
        result = [0] * 24
        for a, b, q in zip(lat, lon, quality):
            if q != 0 or getattr(q, "mask", False) or getattr(a, "mask", False) or getattr(b, "mask", False):
                continue
            a,b = float(a),float(b)
            if not (math.isfinite(a) and math.isfinite(b)):
                continue
            # Quick geographic crop before computing the exact distance.
            if abs(a-LAT) > .75 or abs(b-LON) > 1.0:
                continue
            sector = lightning_sector(a,b)
            if sector is not None:
                result[sector[0]*8+sector[1]] += 1
    return tuple(result)


def lightning_snapshot(records, now):
    """Aggregate the configured window ending at the latest decoded observation.

    Missing file intervals are explicitly partial, not zero lightning.
    File intervals are around 20 seconds; counts/time are approximate.
    """
    if not records:
        return None
    latest = max(end for _,end in records)
    if not 0 <= (now-latest).total_seconds() <= LIGHTNING_MAX_AGE_SECONDS:
        return None
    cutoff = latest - dt.timedelta(minutes=LIGHTNING_WINDOW_MIN)
    counts = [0]*24
    complete = True
    cursor = cutoff
    for (start,end), values in sorted(records.items()):
        if end <= cutoff or start >= latest:
            continue
        # Accumulate coverage without double-counting overlaps.
        left = max(start, cutoff, cursor)
        right = min(end,latest)
        if right <= left:
            continue
        # Allow tiny rounding gaps at individual file boundaries without
        # accumulating them into a false PARTIAL status over 90 files.
        if (left-cursor).total_seconds() > 2:
            complete = False
        cursor = right
        # Include a file whose start is just inside the aggregate boundary.
        if start >= cutoff-dt.timedelta(seconds=1):
            for i,n in enumerate(values):
                counts[i] += n
    # A missing entire 20-second interval makes coverage incomplete.
    complete = complete and (latest-cursor).total_seconds() <= 2
    return Sample(latest, {"counts":tuple(counts), "complete":complete})


def lightning_worker(out, stop, refresh=None):
    try:
        from netCDF4 import Dataset
    except ImportError:
        out.put(("lightning", Feed(None,now_utc(),"Install python3-netcdf4")))
        return
    records = {}
    while not stop.is_set():
        now = now_utc()
        status = "OK"
        try:
            files = glm_list(now)
            if files:
                oldest_needed = files[-1][1] - dt.timedelta(minutes=LIGHTNING_WINDOW_MIN,seconds=21)
                files = [row for row in files if row[1] > oldest_needed]
            # Decode each 20-second file once, newest first so the display gets
            # the most recent observations even during an initial backfill.
            next_progress = time.monotonic()+5
            for start,end,key in reversed(files):
                if stop.is_set():
                    return
                if (start,end) not in records:
                    try:
                        records[start,end] = glm_file_counts(key,Dataset)
                    except Exception as exc:
                        status = "Incomplete download"
                        print("PIWOS GLM file:",type(exc).__name__,flush=True)
                    if time.monotonic() >= next_progress:
                        instant=now_utc()
                        out.put(("lightning",Feed(lightning_snapshot(records,instant),instant,status)))
                        next_progress=time.monotonic()+5
            now = now_utc()
        except Exception as exc:
            status = "GOES data unavailable"
            print("PIWOS GLM:",type(exc).__name__,flush=True)
        cutoff = now-dt.timedelta(minutes=LIGHTNING_WINDOW_MIN+5)
        records = {times:counts for times,counts in records.items() if times[1]>=cutoff}
        sample = lightning_snapshot(records,now)
        out.put(("lightning",Feed(sample,now,status)))
        wait_for_refresh(stop,refresh,LIGHTNING_SECONDS,30)


def demo_lightning(now):
    counts = [0] * 24
    for band,direction,n in ((1,6,3),(1,7,1),(2,6,7),(2,7,12),(2,0,4)):
        counts[band*8+direction] = n
    return Sample(now, {"counts":tuple(counts), "complete":True})


def lightning_display(feed, now, demo=False, test=False):
    """A missing/stale feed must never be presented as a zero count."""
    sample = demo_lightning(now) if demo or test else feed.sample
    if sample is None or not 0 <= (now-sample.valid).total_seconds() <= LIGHTNING_MAX_AGE_SECONDS:
        status = "LIGHTNING DATA UNAVAILABLE"
        if feed.status.startswith("Outside supported"):
            status = "LIGHTNING: OUTSIDE REGIONAL COVERAGE"
        if feed.status == "Install python3-netcdf4":
            status = "LIGHTNING: INSTALL NETCDF4"
        return (None,)*24, status
    counts = sample.values["counts"]
    complete = sample.values["complete"]
    if not complete:
        counts = tuple(n if n else None for n in counts)
    status = ("TEST · SIMULATED LIGHTNING" if test else
              "DEMO · SAMPLE LIGHTNING" if demo else
              f"GLM · {str(LIGHTNING_WINDOW_MIN)+' MIN' if complete else 'PARTIAL'} · {sample.valid:%H:%MZ}")
    return counts,status


def lightning_wheel_visible(counts):
    return any(n is not None and n > 0 for n in counts)


def lightning_hidden_status(counts,status):
    if all(n == 0 for n in counts):
        return status + " · NO FLASHES DETECTED"
    return status


def check_internet():
    # A successful TCP connection checks external reachability without
    # spending a weather API request. A failure is not proof of no internet.
    for host in ("api.open-meteo.com", "nomads.ncep.noaa.gov"):
        try:
            with socket.create_connection((host, 443), timeout=5):
                return "Connected"
        except OSError:
            pass
    return "Unreachable"

def adsb_icon_metadata(record):
    flags = record.get("dbFlags")
    return {"military": isinstance(flags, int) and not isinstance(flags, bool) and bool(flags & 1),
            "category": str(record.get("category") or "").upper()[:2]}


def adsb_type_code(record):
    code=str(record.get("t") or "").strip().upper()
    return code if re.fullmatch(r"[A-Z0-9]{2,4}",code) else None


def adsb_payload(payload,now):
    """Shared response and timestamp validation for both ADS-B endpoints."""
    data = json.loads(payload)
    records = data.get("ac", data.get("aircraft"))
    if not isinstance(records, list):
        raise ValueError("Missing ADS-B aircraft list")
    stamp = number(data.get("now"))
    valid = now
    if stamp is not None:
        if stamp > 10**11:
            stamp /= 1000
        valid = dt.datetime.fromtimestamp(stamp, UTC)
        if not -10 <= (now - valid).total_seconds() <= ADSB_MAX_AGE:
            raise ValueError("Stale ADS-B response")
        valid = min(now, valid)
    return records,valid


def parse_adsb(payload, now, watch_map):
    """Only fresh, airborne watchlist reports; no inference from callsigns."""
    records,valid=adsb_payload(payload,now)
    found = {}
    grounded = set()
    for ac in records:
        if not isinstance(ac, dict):
            continue
        hex_id = str(ac.get("hex", "")).lower()
        reported = str(ac.get("r") or ac.get("registration") or "").strip().upper()
        reg = watch_map.get(hex_id)
        if reg is None or (reported and reported != reg):
            continue
        seen = number(ac.get("seen"),0,ADSB_MAX_AGE)
        if seen is None:
            continue
        if ac.get("alt_baro") == "ground" or ac.get("on_ground") is True:
            grounded.add(reg)
            continue
        alt = number(ac.get("alt_baro"),-1500,65000)
        if alt is None:
            continue
        lat, lon = number(ac.get("lat"), -90, 90), number(ac.get("lon"), -180, 180)
        seen_pos = number(ac.get("seen_pos"), 0, ADSB_MAX_AGE)
        if seen_pos is None or lat is None or lon is None:
            lat = lon = None
        ident = str(ac.get("flight") or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{2,7}",ident):
            ident = reg
        row = dict(reg=reg, ident=ident, altitude=alt, speed=number(ac.get("gs"), 0, 1000),
                   track=number(ac.get("track"), 0, 360), lat=lat, lon=lon,
                   seen=seen, seen_pos=seen_pos, type_code=adsb_type_code(ac), **adsb_icon_metadata(ac))
        if reg not in found or seen < found[reg]["seen"]:
            found[reg] = row
    # If reports disagree, don't infer landing while an airborne report exists.
    grounded.difference_update(found)
    return Sample(valid, {"aircraft": list(found.values()), "grounded":sorted(grounded)})


def parse_local_adsb(payload,now,watch_map):
    """Cache fresh airborne area contacts up to the highest selectable ceiling."""
    records,valid=adsb_payload(payload,now)
    found={}
    watched_regs=set(watch_map.values())
    for ac in records:
        if not isinstance(ac,dict):
            continue
        hex_id=str(ac.get("hex") or "").lower()
        reg=str(ac.get("r") or ac.get("registration") or "").strip().upper()
        if not re.fullmatch(r"~?[0-9a-f]{6}",hex_id) or hex_id in watch_map or reg in watched_regs:
            continue
        if ac.get("alt_baro")=="ground" or ac.get("on_ground") is True or ac.get("category") in ("C1","C2"):
            continue
        alt=number(ac.get("alt_baro"),-1500,MAX_LOCAL_TRAFFIC_CEILING_FT)
        seen=number(ac.get("seen"),0,ADSB_MAX_AGE)
        seen_pos=number(ac.get("seen_pos"),0,ADSB_MAX_AGE)
        lat,lon=number(ac.get("lat"),-90,90),number(ac.get("lon"),-180,180)
        if alt is None or alt>=MAX_LOCAL_TRAFFIC_CEILING_FT or None in (seen,seen_pos,lat,lon):
            continue
        ident=str(ac.get("flight") or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{0,7}",ident):
            ident=None
        row=dict(reg=reg if re.fullmatch(r"[A-Z0-9-]{1,12}",reg) and reg.strip("-") else hex_id.upper(),
                 ident=ident,hex=hex_id,altitude=alt,lat=lat,lon=lon,seen=seen,seen_pos=seen_pos,
                 track=number(ac.get("track"),0,360),type_code=adsb_type_code(ac), **adsb_icon_metadata(ac))
        if hex_id not in found or seen<found[hex_id]["seen"]:
            found[hex_id]=row
    return Sample(valid,{"aircraft":list(found.values())})


def adsb_request(url):
    # Share a start-rate limiter across the two workers (one request/second
    # allowed by adsb.fi). Neither worker holds the lock during network I/O.
    global ADSB_NEXT_REQUEST
    with ADSB_HTTP_LOCK:
        time.sleep(max(0,ADSB_NEXT_REQUEST-time.monotonic()))
        ADSB_NEXT_REQUEST=time.monotonic()+1.1
    request=urllib.request.Request(url,headers={"User-Agent":USER_AGENT,"Accept":"application/json"})
    with urllib.request.urlopen(request,timeout=HTTP_TIMEOUT) as response:
        payload=response.read(1_000_001)
    if len(payload)>1_000_000:
        raise ValueError("Oversized ADS-B report")
    return payload


def fetch_adsb():
    watch_map=load_aircraft()
    if not watch_map:
        return Sample(now_utc(),{"aircraft":[]})
    payload=adsb_request(ADSB_URL+",".join(watch_map))
    return parse_adsb(payload,now_utc(),watch_map)


def fetch_local_adsb(radius):
    watch_map=load_aircraft()
    payload=adsb_request(ADSB_AREA_URL.format(lat=LAT,lon=LON,radius=radius))
    return parse_local_adsb(payload,now_utc(),watch_map)


def adsb_worker(out, stop, refresh=None, scope_radius=None):
    sample, failures = None, 0
    name="local_adsb" if scope_radius is not None else "adsb"
    while not stop.is_set():
        radius=scope_radius() if scope_radius is not None else None
        if scope_radius is not None and radius is None:
            stop.wait(1)
            continue
        try:
            sample = fetch_local_adsb(radius) if scope_radius is not None else fetch_adsb()
            failures = 0
            out.put((name, Feed(sample, now_utc(), "OK")))
            delay = ADSB_SECONDS
        except Exception as exc:
            failures += 1
            out.put((name, Feed(sample, now_utc(), summary_error(exc))))
            delay = min(600, ADSB_SECONDS * 2 ** min(failures, 6))
            if isinstance(exc, urllib.error.HTTPError):
                if exc.code in (400, 401, 403, 404):
                    delay = max(delay, 600)
                retry = number(exc.headers.get("Retry-After"), 0) if exc.headers else None
                if retry is not None:
                    delay = max(delay, retry)
            print("adsb.fi:", repr(exc), flush=True)
        wait_for_refresh(stop, refresh, delay, delay if failures else ADSB_SECONDS)


def active_aircraft(feed, now):
    """Discard expired reports instead of leaving a ghost after signal loss."""
    if feed is None or feed.sample is None:
        return None
    elapsed = (now - feed.sample.valid).total_seconds()
    if not -10 <= elapsed <= ADSB_MAX_AGE:
        return None
    result = []
    for original in feed.sample.values["aircraft"]:
        if original["seen"] + max(0, elapsed) > ADSB_MAX_AGE:
            continue
        row = dict(original)
        if row["seen_pos"] is None or row["seen_pos"] + max(0, elapsed) > ADSB_MAX_AGE:
            row["lat"] = row["lon"] = None
        result.append(row)
    return sorted(result, key=lambda row: row["reg"])


def traffic_timestamp(value):
    try:
        stamp = dt.datetime.fromisoformat(str(value).replace("Z","+00:00"))
        return stamp.astimezone(UTC) if stamp.tzinfo else None
    except (ValueError,TypeError):
        return None


def parse_destination(payload, aircraft, now):
    """Accept only a current active SWIM flight matching the live ADS-B aircraft."""
    data = json.loads(payload)
    if not isinstance(data,dict):
        return None
    ident = aircraft.get("ident",aircraft["reg"])
    if str(data.get("ident","")).strip().upper() != ident:
        return None
    if str(data.get("status","")).upper() != "ACTIVE":
        return None
    arrival = str(data.get("arrival") or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{3,4}",arrival) or arrival in ("ZZZ","ZZZZ","NONE","UNKN"):
        return None
    stamp = traffic_timestamp(data.get("updated_at"))
    position = traffic_timestamp(data.get("position_ts"))
    if stamp is None or position is None or any(
        not -60 <= (now-t).total_seconds() <= TRAFFIC_MAX_AGE for t in (stamp,position)
    ):
        return None
    lat,lon=number(data.get("lat"),-90,90),number(data.get("lon"),-180,180)
    if None in (lat,lon,aircraft.get("lat"),aircraft.get("lon")):
        return None
    # Cross-check the aircraft position to avoid applying the previous flight
    # or a different aircraft's plan to a reused callsign.
    dlat = lat-aircraft["lat"]
    dlon = (lon-aircraft["lon"]+180)%360-180
    distance = 60*math.hypot(dlat,dlon*math.cos(math.radians((lat+aircraft["lat"])/2)))
    if distance > 25:
        return None
    return arrival


class TrafficLedger:
    """Persist quota and one lookup attempt per takeoff, including failures.

    A single worker holds an advisory lock; a second program instance cannot
    double-spend the budget. Missing/corrupt or unwritable state fails closed
    except on a genuine first run.
    """
    def __init__(self,path=TRAFFIC_LEDGER):
        self.path=path
        self.lock=None
        self.state={"month":"","month_count":0,"day":"","day_count":0,
                    "blocked_until":0,"sessions":{}}

    def __enter__(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.lock=self.path.with_suffix(".lock").open("a")
        try:
            fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:
                data=json.loads(self.path.read_text())
            except FileNotFoundError:
                return self
            for field in ("month_count","day_count","blocked_until"):
                if type(data.get(field)) not in (int,float) or not math.isfinite(data[field]) or data[field]<0:
                    raise ValueError("Invalid traffic ledger")
            if not isinstance(data.get("sessions"),dict) or not all(isinstance(x,dict) for x in data["sessions"].values()):
                raise ValueError("Invalid traffic ledger")
            self.state.update(data)
            return self
        except BaseException:
            self.lock.close()
            raise

    def __exit__(self,*exc):
        if self.lock is not None:
            self.lock.close()

    @property
    def sessions(self):
        return self.state["sessions"]

    def save(self):
        temp=None
        try:
            with tempfile.NamedTemporaryFile(mode="w",dir=self.path.parent,delete=False) as out:
                temp=Path(out.name)
                json.dump(self.state,out)
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp,self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def reserve(self,aircraft,now):
        reg=aircraft["reg"]
        if reg in self.sessions:
            return False
        month,day=now.astimezone(UTC).strftime("%Y-%m"),now.astimezone(UTC).strftime("%Y-%m-%d")
        if self.state["month"]>month or self.state["day"]>day:
            return False  # Clock moved backwards; do not reset the allowance.
        if self.state["month"]!=month:
            self.state.update(month=month,month_count=0)
        if self.state["day"]!=day:
            self.state.update(day=day,day_count=0)
        if (self.state["month_count"]>=TRAFFIC_MONTH_LIMIT or self.state["day_count"]>=TRAFFIC_DAY_LIMIT
                or now.timestamp()<self.state["blocked_until"]):
            return False
        self.state["month_count"]+=1
        self.state["day_count"]+=1
        self.sessions[reg]={"ident":aircraft.get("ident",reg),"destination":None,
                            "checked":now.timestamp(),"last_seen":now.timestamp(),"continuous":True}
        self.save()  # Reserve before sending any request; a crash can't spend twice.
        return True

    def observe(self,aircraft,grounded,now):
        changed=False
        for reg in grounded:
            if reg in self.sessions:
                del self.sessions[reg]
                changed=True
        for a in aircraft:
            entry=self.sessions.get(a["reg"])
            if not entry:
                continue
            if now.timestamp()-entry.get("last_seen",0)>TRAFFIC_GAP_SECONDS or entry.get("ident")!=a.get("ident",a["reg"]):
                if entry.get("continuous"):
                    entry["continuous"]=False  # No proof this is the same flight.
                    changed=True
            entry["last_seen"]=max(entry.get("last_seen",0),now.timestamp())
        return changed

    def destinations(self,now):
        return {reg:dict(entry) for reg,entry in self.sessions.items()
                if entry.get("destination") and entry.get("continuous")
                and now.timestamp()-entry.get("last_seen",0)<=ADSB_MAX_AGE}


def fetch_destination(key,aircraft):
    ident=aircraft.get("ident",aircraft["reg"])
    req=urllib.request.Request(TRAFFIC_URL+urllib.parse.quote(ident,safe=""),headers={
        "X-Api-Key":key,"User-Agent":USER_AGENT,"Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=HTTP_TIMEOUT) as response:
        payload=response.read(500001)
        remaining=number(response.headers.get("X-RateLimit-Remaining"),0)
    if len(payload)>500000:
        raise ValueError("Oversized traffic response")
    return parse_destination(payload,aircraft,now_utc()),remaining


def destination_worker(inbox,out,stop,key):
    """Process all landing evidence, but query only fresh airborne reports."""
    try:
        with TrafficLedger() as ledger:
            last_save=0
            last_request=-float("inf")
            while not stop.is_set():
                try:
                    feed=inbox.get(timeout=1)
                except queue.Empty:
                    continue
                latest=None
                changed=False
                while True:
                    # Keep every valid landing observation even during a slow
                    # HTTP request. Never spend a request on an expired report.
                    if feed.status=="OK":
                        observed=active_aircraft(feed,feed.checked)
                        if observed is not None:
                            changed |= ledger.observe(observed,feed.sample.values.get("grounded",[]),feed.checked)
                        latest=feed
                    else:
                        latest=None
                    try:
                        feed=inbox.get_nowait()
                    except queue.Empty:
                        break
                now=now_utc()
                if changed or (ledger.sessions and now.timestamp()-last_save>=60):
                    ledger.save()
                    last_save=now.timestamp()
                aircraft=active_aircraft(latest,now)
                candidates=[a for a in (aircraft or []) if a["reg"] not in ledger.sessions and a["lat"] is not None]
                if candidates and time.monotonic()-last_request>=ADSB_SECONDS:
                    a=candidates[0]
                    if ledger.reserve(a,now):
                        last_request=time.monotonic()
                        try:
                            destination,remaining=fetch_destination(key,a)
                            ledger.sessions[a["reg"]]["destination"]=destination
                            if remaining is not None and remaining<=40:
                                ledger.state["blocked_until"]=(now.astimezone(UTC).replace(hour=0,minute=0,second=0,microsecond=0)+dt.timedelta(days=1)).timestamp()
                        except urllib.error.HTTPError as exc:
                            if exc.code==402:
                                next_month=(now.replace(day=28)+dt.timedelta(days=4)).replace(day=1,hour=0,minute=0,second=0,microsecond=0)
                                ledger.state["blocked_until"]=next_month.timestamp()
                            elif exc.code in (401,403,429,503):
                                retry=number(exc.headers.get("Retry-After"),0) if exc.headers else None
                                ledger.state["blocked_until"]=now.timestamp()+max(300,retry or 0)
                        except (OSError,ValueError):
                            pass
                        ledger.save()
                stamp=now_utc()
                out.put(("destinations",Feed(Sample(stamp,{"destinations":ledger.destinations(stamp)}),stamp,"OK")))
    except (OSError,ValueError,TypeError,KeyError):
        print("PIWOS: traffic lookup disabled; could not maintain request ledger",flush=True)


def attach_destinations(aircraft,feed,now,ground_times=None):
    if aircraft is None or feed is None or feed.sample is None:
        return aircraft
    entries=feed.sample.values.get("destinations",{})
    result=[]
    for a in aircraft:
        entry=entries.get(a["reg"])
        if (entry and entry.get("ident")==a.get("ident",a["reg"])
                and entry["checked"]>(ground_times or {}).get(a["reg"],0)
                and 0<=now.timestamp()-entry["last_seen"]<=ADSB_MAX_AGE):
            a=dict(a,destination=entry["destination"])
        result.append(a)
    return result


def adsb_footer(feed, now, demo=False):
    if demo:
        return "ADS-B: demo (no live aircraft)"
    aircraft = active_aircraft(feed, now)
    if aircraft is None or (not aircraft and feed.status != "OK"):
        return "ADS-B: aircraft status unavailable"
    if not aircraft:
        return "ADS-B: No watched aircraft flying"
    count = len(aircraft)
    return f"ADS-B: {count} watched aircraft flying"


def load_page_delay(path=PAGE_DELAY_FILE):
    try:
        value = int(path.read_text().strip())
        if MIN_PAGE_SECONDS <= value <= MAX_PAGE_SECONDS:
            return value
    except (OSError, ValueError):
        pass
    return PAGE_SECONDS


def save_page_delay(value, path=PAGE_DELAY_FILE):
    """Persist only this setting, without touching the Relay key or Git checkout."""
    save_integer_setting(value,path,"page delay")


def save_integer_setting(value,path,description):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
            temp_path = Path(out.name)
            out.write(f"{value}\n")
        try:
            os.replace(temp_path, path)
        finally:
            temp_path.unlink(missing_ok=True)
    except OSError as exc:
        print(f"PIWOS: could not save {description}:", exc, flush=True)


def load_local_traffic_ceiling(path=LOCAL_TRAFFIC_CEILING_FILE):
    try:
        value=int(path.read_text().strip())
        if MIN_LOCAL_TRAFFIC_CEILING_FT <= value <= MAX_LOCAL_TRAFFIC_CEILING_FT:
            return value
    except (OSError,ValueError):
        pass
    return LOCAL_TRAFFIC_CEILING_FT


def save_local_traffic_ceiling(value,path=LOCAL_TRAFFIC_CEILING_FILE):
    save_integer_setting(value,path,"local traffic altitude limit")


def adjusted_local_traffic_ceiling(current,action):
    if action=="reset":
        return LOCAL_TRAFFIC_CEILING_FT
    return max(MIN_LOCAL_TRAFFIC_CEILING_FT,min(MAX_LOCAL_TRAFFIC_CEILING_FT,current+int(action)))


def load_relay_transcript_visibility(path=RELAY_TRANSCRIPT_FILE):
    try:
        return path.read_text().strip().lower() == "on"
    except (OSError, ValueError):
        return False


def load_landmark_labels(path=LANDMARK_LABELS_FILE):
    try:
        return path.read_text().strip().lower() != "off"
    except (OSError, ValueError):
        return True


def save_landmark_labels(show, path=LANDMARK_LABELS_FILE):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
            temp_path = Path(out.name)
            out.write("on\n" if show else "off\n")
        try:
            os.replace(temp_path, path)
        finally:
            temp_path.unlink(missing_ok=True)
    except OSError as exc:
        print("PIWOS: could not save display visibility setting:", exc, flush=True)


def adjusted_page_delay(current, action):
    if action == "reset":
        return PAGE_SECONDS
    return max(MIN_PAGE_SECONDS, min(MAX_PAGE_SECONDS, current+int(action)))


def radar_cycle(aircraft, now, start, page_seconds=PAGE_SECONDS, precipitation=False, enabled=True):
    if not enabled or (not aircraft and not precipitation):
        return False, None
    if start is None:
        start = now
    # Give the radar page first priority as soon as a flight is detected.
    return int((now - start) // page_seconds) % 2 == 0, start


def radar_distance_nm(lat, lon):
    """Great-circle range in nautical miles from the airport."""
    a, b = math.radians(LAT), math.radians(lat)
    dl = math.radians(lon - LON)
    dh = math.sin((b-a)/2)**2 + math.cos(a)*math.cos(b)*math.sin(dl/2)**2
    return 3440.065 * 2 * math.asin(math.sqrt(min(1, max(0, dh))))


# The IEM's public national NEXRAD mosaic is generated every five minutes.
# The indexed PNG's world file and documented palette give us quantitative
# echo levels, not an inference from a weather code or tile background.
RAIN_RADAR_URL = "https://mesonet.agron.iastate.edu/data/gis/images/4326/USCOMP/n0r_0.png"
RAIN_RADAR_SECONDS = 300
RAIN_RADAR_HISTORY_COUNT = 6
RAIN_RADAR_FRAME_SECONDS = .75
RAIN_RADAR_LATEST_HOLD = 1.75
RAIN_RADAR_WARNING_AGE = 15 * 60
RAIN_RADAR_MAX_AGE = 60 * 60
RAIN_RADAR_RADIUS_NM = 30
RAIN_RADAR_WIDTH, RAIN_RADAR_HEIGHT = 6000, 2600
# WGS84 world-file pixel centers, https://mesonet.agron.iastate.edu/docs/nexrad_composites/
RAIN_RADAR_WEST, RAIN_RADAR_NORTH, RAIN_RADAR_STEP = -126.0, 50.0, .01
# N0R index 7 = 0 dBZ, 8 = 5 dBZ, 9 = 10 dBZ, 10 = 15 dBZ.
# Suppress isolated weak echoes and clutter rather than claiming every
# nonzero pixel is rain. Reflectivity cannot determine precipitation type.
RAIN_RADAR_TRIGGER_INDEX = 10
RAIN_RADAR_MIN_CELLS = 4
RAIN_RADAR_COLORS = {
    9: ("#3c91ea", 145), 10: ("#24c86c", 165),
    11: ("#16b34c", 175), 12: ("#087e3e", 185),
    13: ("#f4dc39", 190), 14: ("#f2b72f", 200),
    15: ("#f38b28", 210), 16: ("#e63b35", 215),
    17: ("#c92030", 220), 18: ("#a51732", 225),
    19: ("#de58d2", 230), 20: ("#ac7be1", 235),
    21: ("#ffffff", 235),
}


@dataclass(frozen=True)
class RainRadarFrame:
    valid: dt.datetime
    pixels_zlib: bytes
    nearby: bool
    history: tuple = ()  # Earlier raw frames, never nested histories.


def radar_png_chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data +
            struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))


def radar_png_unfilter(row, previous, kind):
    """Undo an 8-bit indexed PNG scanline filter (IEM normally uses None)."""
    if kind == 0:
        return row
    if kind == 2:
        return bytes((a+b)&255 for a,b in zip(row,previous))
    if kind not in (1,3,4):
        raise ValueError("Invalid radar PNG filter")
    result = bytearray(row)
    for i, value in enumerate(row):
        a = result[i-1] if i else 0
        b = previous[i]
        c = previous[i-1] if i else 0
        if kind == 1:
            predict = a
        elif kind == 3:
            predict = (a+b)//2
        else:
            p = a+b-c
            pa,pb,pc = abs(p-a),abs(p-b),abs(p-c)
            predict = a if pa<=pb and pa<=pc else b if pb<=pc else c
        result[i] = (value+predict)&255
    return bytes(result)


@lru_cache(maxsize=1)
def radar_nearby_cells():
    """Precompute exact center-distance rows within 30 NM of the airport."""
    start = max(0, math.floor((RAIN_RADAR_NORTH-LAT-1)/RAIN_RADAR_STEP))
    end = min(RAIN_RADAR_HEIGHT, math.ceil((RAIN_RADAR_NORTH-LAT+1)/RAIN_RADAR_STEP))
    left = max(0, math.floor((LON-RAIN_RADAR_WEST-1.5)/RAIN_RADAR_STEP))
    right = min(RAIN_RADAR_WIDTH, math.ceil((LON-RAIN_RADAR_WEST+1.5)/RAIN_RADAR_STEP))
    rows=[]
    for y in range(start,end):
        lat=RAIN_RADAR_NORTH-y*RAIN_RADAR_STEP
        cols=[x for x in range(left,right)
              if radar_distance_nm(lat,RAIN_RADAR_WEST+x*RAIN_RADAR_STEP)<=RAIN_RADAR_RADIUS_NM]
        if cols:
            rows.append((y*RAIN_RADAR_WIDTH+min(cols),y*RAIN_RADAR_WIDTH+max(cols)+1))
    return tuple(rows)


def radar_echo_nearby(pixels):
    hits=0
    for start,end in radar_nearby_cells():
        hits += sum(RAIN_RADAR_TRIGGER_INDEX<=p<=21 for p in pixels[start:end])
        if hits>=RAIN_RADAR_MIN_CELLS:
            return True
    return False


def decode_rain_radar(raw):
    """Read IEM N0R indexed PNG with bounded standard-library decompression.

    Require a genuine generation timestamp and known N0R geometry/palette;
    malformed or stale images must never masquerade as clear radar.
    """
    if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw)>5_000_000:
        raise ValueError("Invalid radar PNG")
    position, header, timestamp, palette = 8, None, None, None
    compressed=[]
    complete=False
    while position+12<=len(raw):
        length,kind=struct.unpack_from(">I4s",raw,position)
        end=position+12+length
        if end>len(raw):
            raise ValueError("Truncated radar PNG")
        data=raw[position+8:end-4]
        if zlib.crc32(kind+data)&0xffffffff != struct.unpack_from(">I",raw,end-4)[0]:
            raise ValueError("Broken radar PNG checksum")
        if kind==b"IHDR":
            header=struct.unpack(">IIBBBBB",data)
        elif kind==b"tEXt" and data.startswith(b"gentime\x00"):
            timestamp=dt.datetime.fromisoformat(data[8:].decode("ascii").replace("Z","+00:00"))
        elif kind==b"PLTE":
            palette=data
        elif kind==b"IDAT":
            compressed.append(data)
        elif kind==b"IEND":
            complete=True
            break
        position=end
    if (header!=(RAIN_RADAR_WIDTH,RAIN_RADAR_HEIGHT,8,3,0,0,0)
        or timestamp is None or timestamp.tzinfo is None or not complete
        or palette is None or palette[30:33]!=bytes((0,255,0))
        or palette[48:51]!=bytes((255,0,0))):
        raise ValueError("Unexpected IEM N0R radar format")
    stride=RAIN_RADAR_WIDTH+1
    expected=stride*RAIN_RADAR_HEIGHT
    decoder=zlib.decompressobj()
    scanlines=decoder.decompress(b"".join(compressed),expected+1)
    if len(scanlines)!=expected or not decoder.eof:
        raise ValueError("Invalid radar scanlines")
    pixels=bytearray()
    previous=bytes(RAIN_RADAR_WIDTH)
    for start in range(0,expected,stride):
        previous=radar_png_unfilter(scanlines[start+1:start+stride],previous,scanlines[start])
        pixels.extend(previous)
    pixels=bytes(pixels)
    return RainRadarFrame(timestamp.astimezone(UTC),zlib.compress(pixels,1),radar_echo_nearby(pixels))


def fresh_rain_radar(frame, now):
    return frame if frame is not None and -60 <= (now-frame.valid).total_seconds() <= RAIN_RADAR_MAX_AGE else None


def rain_radar_age_text(frame, now):
    """Warn after 15 minutes, retaining the original mosaic timestamp."""
    if frame is None:
        return ""
    elapsed=(now-frame.valid).total_seconds()
    return f"{int(elapsed//60)} min old" if elapsed>RAIN_RADAR_WARNING_AGE else ""


def rain_radar_frames(frame, now):
    """Return actual, distinct radar scans, oldest first; never loop stale data."""
    latest=fresh_rain_radar(frame,now)
    if latest is None:
        return ()
    scans={f.valid:f for f in (*latest.history,latest)
           if fresh_rain_radar(f,now) is not None
           and 0 <= (latest.valid-f.valid).total_seconds() <= RAIN_RADAR_SECONDS*RAIN_RADAR_HISTORY_COUNT}
    return tuple(scans[t] for t in sorted(scans)[-RAIN_RADAR_HISTORY_COUNT:])


def radar_animation_frame(frames, elapsed):
    """Replay actual scans at 750 ms/frame, pausing on the latest."""
    if not frames:
        return None
    period=(len(frames)-1)*RAIN_RADAR_FRAME_SECONDS+RAIN_RADAR_LATEST_HOLD
    index=min(len(frames)-1,int((max(0,elapsed)%period)/RAIN_RADAR_FRAME_SECONDS))
    return frames[index]


def attach_radar_history(latest, scans):
    if latest is None:
        return None
    history=tuple(f for f in sorted(scans.values(),key=lambda f:f.valid)
                  if 0 < (latest.valid-f.valid).total_seconds() <= RAIN_RADAR_SECONDS*RAIN_RADAR_HISTORY_COUNT)
    return RainRadarFrame(latest.valid,latest.pixels_zlib,latest.nearby,history[-(RAIN_RADAR_HISTORY_COUNT-1):])


def rain_radar_worker(out, stop, refresh=None):
    """One public HTTP image per five minutes; keep network/decoding off Tk."""
    frame=None
    scans={}
    backfilled_for=None
    failures=0
    etag=modified=None

    def publish(status):
        out.put(("rain_radar",Feed(attach_radar_history(frame,scans),now_utc(),status)))

    def record(scan):
        scans[scan.valid]=scan
        for stamp in sorted(scans)[:-RAIN_RADAR_HISTORY_COUNT]:
            del scans[stamp]

    while not stop.is_set():
        try:
            headers={"User-Agent": USER_AGENT,"Accept":"image/png"}
            if etag:
                headers["If-None-Match"]=etag
            if modified:
                headers["If-Modified-Since"]=modified
            request=urllib.request.Request(RAIN_RADAR_URL,headers=headers)
            try:
                with urllib.request.urlopen(request,timeout=HTTP_TIMEOUT) as response:
                    raw=response.read(5_000_001)
                    new=decode_rain_radar(raw)
                    if fresh_rain_radar(new,now_utc()) is None:
                        raise ValueError("Stale radar image")
                    if frame is None or new.valid>=frame.valid:
                        frame=new
                        record(new)
                        etag=response.headers.get("ETag")
                        modified=response.headers.get("Last-Modified")
            except urllib.error.HTTPError as exc:
                if exc.code!=304 or fresh_rain_radar(frame,now_utc()) is None:
                    raise
            failures=0
            publish("OK")
            # Fetch the prior scans only when radar will be displayed and
            # the regularly downloaded frames do not already cover the loop.
            # IEM rotates n0r_0 through n0r_5 every five minutes; trust each
            # embedded generation time, not the rolling index.
            if frame.nearby and backfilled_for!=frame.valid:
                backfilled_for=frame.valid
                for index in range(1,RAIN_RADAR_HISTORY_COUNT):
                    if stop.is_set():
                        break
                    target=frame.valid-dt.timedelta(seconds=index*RAIN_RADAR_SECONDS)
                    if any(abs((t-target).total_seconds())<90 for t in scans):
                        continue
                    try:
                        url=RAIN_RADAR_URL.replace("n0r_0.png",f"n0r_{index}.png")
                        req=urllib.request.Request(url,headers={"User-Agent":USER_AGENT,"Accept":"image/png"})
                        with urllib.request.urlopen(req,timeout=8) as response:
                            older=decode_rain_radar(response.read(5_000_001))
                        if fresh_rain_radar(older,now_utc()) is not None and 0<(frame.valid-older.valid).total_seconds()<=RAIN_RADAR_SECONDS*RAIN_RADAR_HISTORY_COUNT:
                            record(older)
                            publish("OK")
                    except Exception as exc:
                        print("Radar history:",repr(exc),flush=True)
        except Exception as exc:
            failures+=1
            publish(summary_error(exc))
            print("NEXRAD radar:",repr(exc),flush=True)
        delay=min(900,RAIN_RADAR_SECONDS*2**min(failures,2)) if failures else RAIN_RADAR_SECONDS
        wait_for_refresh(stop,refresh,delay,60 if not failures else delay)


def rain_radar_footer(feed, now):
    frame=fresh_rain_radar(feed.sample,now)
    age_text=rain_radar_age_text(feed.sample,now)
    suffix=f" — {age_text}" if age_text else ""
    if frame is None:
        if feed.status.startswith("Outside supported"):
            return "Radar: outside configured regional coverage"
        return "Radar: unavailable / waiting" if feed.sample is None else "Radar: stale / unavailable"+suffix
    state="Echoes within 30 NM" if frame.nearby else "No significant echoes within 30 NM"
    return f"Radar: {state} ({frame.valid:%H%M}Z)"+suffix


# Web-Mercator slippy-map tiles. Only currently displayed tiles are requested;
# the normal OpenStreetMap service is a best-effort public resource.
TILE_SIZE = 256
MAP_CACHE = Path.home() / ".cache" / "piwos-public" / "osm-tiles"
TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
MAP_AGENT = "PIWOS/1.0 (personal Raspberry Pi airport weather display)"
MAP_CACHE_SECONDS = 7 * 86400


def mercator(lat, lon):
    lat = max(-85.05112878, min(85.05112878, lat))
    # Unwrap around the airport so longitude 180/-180 does not split the viewport.
    lon = LON + (lon - LON + 180) % 360 - 180
    return ((lon + 180) / 360,
            (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2)


PRACTICE_AREAS_FILE = CONFIG["overlay_file"]
KML_NS = {"k": "http://www.opengis.net/kml/2.2"}


@dataclass(frozen=True)
class PracticeOverlay:
    polygons: tuple = ()
    points: tuple = ()


def parse_practice_overlay(text):
    """Read the local KML's polygon rings and point placemarks (lat, lon).

    Read geometry only; never follow KML network links or remote icons.
    """
    def coordinates(element):
        result = []
        for token in (element.text or "").split():
            values = token.split(",")
            if len(values) < 2:
                continue
            lon, lat = number(values[0],-180,180), number(values[1],-90,90)
            if lon is not None and lat is not None:
                result.append((lat,lon))
        return tuple(result)

    root = ET.fromstring(text)
    polygons, points = [], []
    for placemark in root.findall(".//k:Placemark",KML_NS):
        name = (placemark.findtext("k:name",default="",namespaces=KML_NS) or "").strip()
        for element in placemark.findall(".//k:Polygon/k:outerBoundaryIs/k:LinearRing/k:coordinates",KML_NS):
            ring = coordinates(element)
            if len(ring) >= 3:
                if ring[0] != ring[-1]:
                    ring += (ring[0],)
                polygons.append((name,ring))
        for element in placemark.findall(".//k:Point/k:coordinates",KML_NS):
            coords = coordinates(element)
            if coords:
                points.append((name,coords[0]))
    return PracticeOverlay(tuple(polygons),tuple(points))


def load_practice_overlay(path=PRACTICE_AREAS_FILE):
    if path is None or not path.is_file():
        return PracticeOverlay()
    try:
        return parse_practice_overlay(path.read_text(encoding="utf-8"))
    except (OSError,UnicodeError,ET.ParseError) as exc:
        print("PIWOS: practice area overlay unavailable:",exc,flush=True)
        return PracticeOverlay()


def map_view(overlay, w, h, mini=False, extra_points=()):
    """Fixed, north-up view of the airport and all KML features, independent of aircraft."""
    points = [mercator(LAT,LON)]
    points.extend(mercator(lat,lon) for _,ring in overlay.polygons for lat,lon in ring)
    points.extend(mercator(lat,lon) for _,(lat,lon) in overlay.points)
    points.extend(mercator(lat,lon) for lat,lon in extra_points)
    xmin, xmax = min(p[0] for p in points), max(p[0] for p in points)
    ymin, ymax = min(p[1] for p in points), max(p[1] for p in points)
    # Fixed margins retain all KML features and leave room for controls.
    # Prefer the airport's latitude as the screen center instead of centering
    # the bounding box of practice areas.
    top_margin = min(h*.23,max(44,h*.14))
    bottom_margin = min(h*.13,30) if mini else min(h*.15,max(24,h*.08))
    usable_w, usable_h = max(1,w*.86), max(1,h-top_margin-bottom_margin)
    target = 10
    if len(points) > 1:
        for zoom in range(12,-1,-1):
            scale = TILE_SIZE * 2**zoom
            if (xmax-xmin)*scale <= usable_w and (ymax-ymin)*scale <= usable_h:
                target = zoom
                break
        else:
            target = 0
    cx = (xmin+xmax)/2
    scale = TILE_SIZE*2**target
    airport_y = points[0][1]
    # Clamp to the north/south limits that preserve every overlay point.
    # With enough space, the airport lands exactly at the screen's vertical center.
    min_cy = ymax-(h/2-bottom_margin)/scale
    max_cy = ymin+(h/2-top_margin)/scale
    cy = max(min_cy,min(airport_y,max_cy))
    return target,cx,cy

def aircraft_map_view(overview, aircraft):
    """Follow exactly one positioned airborne watchlist aircraft.

    Keep the original fixed airport/KML overview for zero or multiple aircraft,
    or whenever the sole aircraft lacks a usable live position. Increasing
    zoom by two tile levels gives a four-times closer view; recenter on
    every new position without predicting its motion.
    """
    if aircraft is not None and len(aircraft) == 1:
        ac = aircraft[0]
        lat = number(ac.get("lat"), -90, 90)
        lon = number(ac.get("lon"), -180, 180)
        if lat is not None and lon is not None:
            x,y = mercator(lat,lon)
            return (min(14,overview[0]+2),x,y), ac["reg"]
    return overview, None


def census_place_label(payload):
    """Prefer actual municipal/CDP boundaries; never invent a city in rural areas."""
    geographies=payload.get("result",{}).get("geographies",{})
    def first(layer):
        entries=geographies.get(layer,[])
        return entries[0] if entries else {}
    state=first("States")
    abbreviation=state.get("STUSAB") or state.get("NAME")
    if not abbreviation:
        return None
    for layer in ("Incorporated Places","Census Designated Places","Counties"):
        place=first(layer)
        name=place.get("BASENAME") if layer!="Counties" else place.get("NAME")
        if name:
            return f"{name}, {abbreviation}"
    return str(abbreviation)


def lookup_aircraft_place(lat,lon):
    """Reverse-geocode using the US Census geographic lookup (no API key)."""
    query=urllib.parse.urlencode({
        "x":lon,"y":lat,"benchmark":"Public_AR_Current","vintage":"Current_Current",
        "layers":"States,Counties,Incorporated Places,Census Designated Places","format":"json",
    })
    request=urllib.request.Request(
        "https://geocoding.geo.census.gov/geocoder/geographies/coordinates?"+query,
        headers={"User-Agent":USER_AGENT,"Accept":"application/json"})
    with urllib.request.urlopen(request,timeout=8) as response:
        return census_place_label(json.load(response))


class AircraftPlaceLookup:
    """Single in-flight, rate-limited background lookup; never block Tk."""
    def __init__(self,stop,lookup=lookup_aircraft_place):
        self.stop,self.lookup=stop,lookup
        self.lock=threading.Lock()
        self.pending=False
        self.next_request=0
        self.last=None

    def place(self,ac,now=None):
        if self.stop.is_set():
            return None
        now=time.monotonic() if now is None else now
        lat,lon=number(ac.get("lat"),-90,90),number(ac.get("lon"),-180,180)
        if lat is None or lon is None:
            return None
        reg=ac["reg"]
        with self.lock:
            label=None
            refresh=True
            if self.last is not None:
                old_reg,old_lat,old_lon,old_time,old_label=self.last
                if old_reg==reg:
                    distance=OBSERVATIONS.distance_nm(lat,lon,old_lat,old_lon)
                    if distance<=.15 and now-old_time<600:
                        label=old_label
                        refresh=False
                    elif distance<=2 and now-old_time<90 and old_label:
                        # A moving aircraft may have crossed a city boundary
                        # while awaiting the next geographic lookup.
                        label="Near "+old_label
            if refresh and not self.pending and now>=self.next_request:
                self.pending=True
                self.next_request=now+20
                threading.Thread(target=self._run,args=(reg,lat,lon,now),daemon=True).start()
            return label

    def _run(self,reg,lat,lon,now):
        label=None
        try:
            label=self.lookup(lat,lon)
        except (OSError,ValueError,TypeError,AttributeError,IndexError):
            label=None
        finally:
            with self.lock:
                self.last=(reg,lat,lon,now,label)
                if not label:
                    self.next_request=max(self.next_request,now+60)
                    # Retry a failed lookup even if the aircraft has not moved.
                    self.last=None
                self.pending=False


def following_location_lines(aircraft,following,place):
    if not following or len(aircraft)!=1 or aircraft[0]["reg"]!=following:
        return None
    ac=aircraft[0]
    lat,lon=number(ac.get("lat"),-90,90),number(ac.get("lon"),-180,180)
    if lat is None or lon is None:
        return None
    direction,distance=aircraft_relative_position(lat,lon)
    word={"N":"north","NE":"northeast","E":"east","SE":"southeast",
          "S":"south","SW":"southwest","W":"west","NW":"northwest"}[direction]
    rounded=f"{distance:.1f}"
    # A position rounding to zero has no useful compass direction.
    relation="from" if rounded=="0.0" else f"{word} of"
    return place or "Location unavailable", f"{rounded} NM {relation} {AIRPORT_ID}"


def map_xy(view, w, h, lat, lon):
    z, cx, cy = view
    x, y = mercator(lat, lon)
    scale = TILE_SIZE * 2**z
    return w/2+(x-cx)*scale, h/2+(y-cy)*scale


def local_scope_radius(view,w,h):
    """Round up the distance from configured airport to the farthest map corner."""
    z,cx,cy=view
    scale=TILE_SIZE*2**z
    distances=[]
    for dx in (-w/2,w/2):
        for dy in (-h/2,h/2):
            lon=(cx+dx/scale)*360-180
            lat=math.degrees(math.atan(math.sinh(math.pi*(1-2*(cy+dy/scale)))))
            distances.append(OBSERVATIONS.distance_nm(LAT,LON,lat,lon))
    return max(5,min(250,5*math.ceil((max(distances)+2)/5)))


def visible_local_aircraft(aircraft,overview,view,w,h,watched=(),ceiling_ft=LOCAL_TRAFFIC_CEILING_FT):
    """Never pin unrelated aircraft off-map or expand/trigger radar for them."""
    if aircraft is None:
        return None
    regs={ac["reg"] for ac in watched}
    visible=[]
    for ac in aircraft:
        lat,lon=ac.get("lat"),ac.get("lon")
        alt=number(ac.get("altitude"),-1500,ceiling_ft)
        if ac["reg"] in regs or lat is None or lon is None or alt is None or alt>=ceiling_ft:
            continue
        if all(0<=x<w and 0<=y<h for x,y in (map_xy(overview,w,h,lat,lon),map_xy(view,w,h,lat,lon))):
            visible.append(ac)
    return visible


def fallback_marker(values):
    """Map position for the airport actually supplying displayed weather."""
    station=values.get("nearby_station")
    lat=number(values.get("nearby_lat"),-90,90)
    lon=number(values.get("nearby_lon"),-180,180)
    if station and lat is not None and lon is not None:
        return station,lat,lon
    return None


def fallback_overview(view, overlay, w, h, mini, fallback):
    if fallback is None:
        return view
    _,lat,lon=fallback
    x,y=map_xy(view,w,h,lat,lon)
    # Expand an overview only when the fallback is outside its usable area.
    if .08*w<=x<=.92*w and .15*h<=y<=.88*h:
        return view
    return map_view(overlay,w,h,mini,extra_points=((lat,lon),))


def draw_fallback_marker(canvas,w,h,view,fallback,fs,mini,tag):
    """Star at the actual location; a labeled edge notice if following off-map."""
    if fallback is None:
        return None
    station,lat,lon=fallback
    x,y=map_xy(view,w,h,lat,lon)
    size=max(8,min(18,fs+2))
    color="#ffe35b"
    on_map=size<=x<=w-size and size<=y<=h-size
    if not on_map:
        # Preserve single-aircraft following rather than fake a map position.
        margin=size+4
        x=max(margin,min(w-margin,x))
        y=max(margin,min(h-margin,y))
    points=[]
    for i in range(10):
        a=-math.pi/2+i*math.pi/5
        r=size if i%2==0 else size*.43
        points.extend((x+r*math.cos(a),y+r*math.sin(a)))
    canvas.create_polygon(*points,fill=color,outline="#25313e",width=2,tags=tag)
    label=station+(" OFF MAP" if not on_map else " WX")
    label_width=len(label)*max(6,fs-1)*.65+8
    label_x=x+size+4 if x+size+4+label_width<=w-2 else x-size-4-label_width
    label_x=max(2,min(w-label_width-2,label_x))
    label_y=max(2,min(h-fs-8,y-size))
    canvas.create_rectangle(label_x,label_y,label_x+label_width,label_y+fs+6,
                            fill="#172630",outline="#ffe35b",tags=tag)
    canvas.create_text(label_x+4,label_y+3,text=label,anchor="nw",fill="#ffe35b",
                       font=("DejaVu Sans",-max(6,fs-1),"bold"),tags=tag)
    return min(x-size,label_x),min(y-size,label_y),max(x+size,label_x+label_width),max(y+size,label_y+fs+6)


def radar_layer_png(frame,view,w,h,brightness=1.0):
    """Project each source cell onto the exact OSM Web Mercator viewport.

    One compact indexed transparent PNG, not thousands of Tk canvas objects.
    Rows reuse their horizontal resampling so refreshes are cheap.
    """
    z,cx,cy=view
    scale=TILE_SIZE*2**z
    colmap=[]
    for x in range(w):
        lon=(cx+(x+.5-w/2)/scale)*360-180
        # Normalize the same way as map_xy at the dateline.
        lon=(lon+180)%360-180
        col=math.floor((lon-RAIN_RADAR_WEST)/RAIN_RADAR_STEP+.5)
        colmap.append(col if 0<=col<RAIN_RADAR_WIDTH else -1)
    lookup=bytes(i if i in RAIN_RADAR_COLORS else 0 for i in range(256))
    grid=zlib.decompress(frame.pixels_zlib)
    rows=[]
    cache={}
    empty=bytes(w+1)
    for y in range(h):
        my=cy+(y+.5-h/2)/scale
        lat=math.degrees(math.atan(math.sinh(math.pi*(1-2*my))))
        src_y=math.floor((RAIN_RADAR_NORTH-lat)/RAIN_RADAR_STEP+.5)
        if not 0<=src_y<RAIN_RADAR_HEIGHT:
            rows.append(empty)
            continue
        if src_y not in cache:
            source=grid[src_y*RAIN_RADAR_WIDTH:(src_y+1)*RAIN_RADAR_WIDTH]
            cache[src_y]=b"\0"+bytes(source[c] if c>=0 else 0 for c in colmap).translate(lookup)
        rows.append(cache[src_y])
    palette,alpha=bytearray(256*3),bytearray(256)
    for i,(color,opacity) in RAIN_RADAR_COLORS.items():
        rgb=bytes.fromhex(dim_color(color,brightness)[1:])
        palette[3*i:3*i+3]=rgb
        alpha[i]=opacity
    return (b"\x89PNG\r\n\x1a\n"+
            radar_png_chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,3,0,0,0))+
            radar_png_chunk(b"PLTE",bytes(palette))+
            radar_png_chunk(b"tRNS",bytes(alpha))+
            radar_png_chunk(b"IDAT",zlib.compress(b"".join(rows),3))+
            radar_png_chunk(b"IEND",b""))



def airport_geometry_pixels(view, w, h, mini=False):
    """Project the surveyed features with a shared minimum schematic scale."""
    ax,ay=map_xy(view,w,h,LAT,LON)
    projected=tuple(tuple(tuple(map_xy(view,w,h,lat,lon) for lat,lon in path)
                            for path in group)
                    for group in (AIRPORT_RUNWAYS,AIRPORT_TAXIWAYS,AIRPORT_APRONS,AIRPORT_BUILDINGS))
    if not projected[0]:
        return projected
    longest=max(math.dist(*ends) for ends in projected[0])
    minimum=14 if mini else max(18,min(45,round(min(w,h)*.042)))
    scale=max(1,minimum/max(longest,1e-9))
    return tuple(tuple(tuple((ax+(x-ax)*scale,ay+(y-ay)*scale) for x,y in path)
                       for path in group) for group in projected)


def map_tiles(view, w, h):
    z, cx, cy = view
    n = 2**z
    left, top = cx*n*TILE_SIZE-w/2, cy*n*TILE_SIZE-h/2
    result = []
    for ty in range(math.floor(top/TILE_SIZE), math.ceil((top+h)/TILE_SIZE)):
        if not 0 <= ty < n:
            continue
        for tx in range(math.floor(left/TILE_SIZE), math.ceil((left+w)/TILE_SIZE)):
            result.append(((z, tx % n, ty), tx*TILE_SIZE-left, ty*TILE_SIZE-top))
    # Download central tiles first; never fetch tiles outside the shown map.
    return sorted(result, key=lambda t: (t[1]+128-w/2)**2+(t[2]+128-h/2)**2)


def tile_expiry(headers, now):
    control = headers.get("Cache-Control", "")
    match = re.search(r"(?:^|[, ])max-age=(\d+)", control, re.I)
    if match:
        age_seconds = number(headers.get("Age"), 0) or 0
        return now + max(0, int(match[1])-age_seconds)
    if headers.get("Expires"):
        try:
            return email.utils.parsedate_to_datetime(headers["Expires"]).timestamp()
        except (TypeError, ValueError, OverflowError):
            pass
    return now + MAP_CACHE_SECONDS


class TileStore:
    """Small persistent HTTP cache, with conditional requests and backoff."""
    def __init__(self, folder=MAP_CACHE):
        self.folder = folder
        self.blocked_until = 0
        self.writes = 0

    def get(self, key):
        z, x, y = key
        png = self.folder / f"{z}-{x}-{y}.png"
        meta = png.with_suffix(".json")
        now = time.time()
        raw, info = None, {}
        try:
            raw = png.read_bytes()
            if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
                raw = None
            info = json.loads(meta.read_text())
            if not isinstance(info, dict):
                info = {}
        except (OSError, ValueError):
            pass
        if raw and (number(info.get("expires")) or 0) > now:
            return raw, info["expires"]
        if now < self.blocked_until:
            return raw, self.blocked_until
        headers = {"User-Agent": MAP_AGENT, "Accept": "image/png"}
        if raw and info.get("etag"):
            headers["If-None-Match"] = info["etag"]
        if raw and info.get("modified"):
            headers["If-Modified-Since"] = info["modified"]
        try:
            request = urllib.request.Request(TILE_URL.format(z=z, x=x, y=y), headers=headers)
            try:
                with urllib.request.urlopen(request, timeout=8) as response:
                    data = response.read(1_000_001)
                    if len(data) > 1_000_000 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
                        raise ValueError("Invalid map PNG")
                    raw = data
                    response_headers = response.headers
            except urllib.error.HTTPError as exc:
                if exc.code != 304 or raw is None:
                    raise
                response_headers = exc.headers
            expiry = tile_expiry(response_headers, now)
            info = {"expires": expiry,
                    "etag": response_headers.get("ETag", info.get("etag")),
                    "modified": response_headers.get("Last-Modified", info.get("modified"))}
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                png.write_bytes(raw)
                meta.write_text(json.dumps(info))
                self.writes += 1
                if self.writes % 100 == 1:
                    # Bound disk use; never prefetch for offline use.
                    files = sorted(self.folder.glob("*.png"), key=lambda p: p.stat().st_mtime)
                    for old in files[:-1500]:
                        old.unlink(missing_ok=True)
                        old.with_suffix(".json").unlink(missing_ok=True)
            except OSError:
                pass
            return raw, expiry
        except (OSError, ValueError, urllib.error.URLError) as exc:
            delay = 60
            if isinstance(exc, urllib.error.HTTPError):
                if exc.code in (403, 429):
                    delay = 600
                retry = number(exc.headers.get("Retry-After"), 0) if exc.headers else None
                if retry:
                    delay = max(delay, retry)
            self.blocked_until = now + delay
            print("Map tiles:", repr(exc), flush=True)
            # Previously viewed, expired tiles are preferable to a blank map
            # during a temporary outage.
            return raw, self.blocked_until


class TileLoader:
    """Single background worker, no queued downloads for hidden viewports."""
    def __init__(self, stop):
        self.stop = stop
        self.store = TileStore()
        self.condition = threading.Condition()
        self.wanted = []
        self.ready = {}
        threading.Thread(target=self.run, daemon=True).start()

    def request(self, keys):
        with self.condition:
            self.wanted = list(dict.fromkeys(keys))
            self.condition.notify()

    def take(self):
        with self.condition:
            ready, self.ready = self.ready, {}
            return ready

    def run(self):
        while not self.stop.is_set():
            with self.condition:
                keys = [k for k in self.wanted if k not in self.ready]
                if not keys:
                    self.condition.wait(.5)
                    continue
                key = keys[0]
                self.wanted.remove(key)
            try:
                result = self.store.get(key)
            except Exception as exc:
                print("Map cache:", repr(exc), flush=True)
                result = (None, time.time()+60)
            with self.condition:
                self.ready[key] = result
                if key in self.wanted:
                    self.wanted.remove(key)
            self.stop.wait(.15)


def draw_practice_overlay(canvas,w,h,view,overlay,mini,occupied,tag,show_landmark_labels=True):
    """Unfilled KML boundaries, area labels and visible landmark markers."""
    line_width = 2 if mini else max(2,min(4,round(min(w,h)/250)))
    names = {name for name,_ in overlay.polygons}
    # Draw below aircraft and information cards.
    for _,ring in overlay.polygons:
        projected = [map_xy(view,w,h,lat,lon) for lat,lon in ring]
        if (max(x for x,y in projected)<0 or min(x for x,y in projected)>w or
            max(y for x,y in projected)<0 or min(y for x,y in projected)>h):
            continue
        coords = [value for point in projected for value in point]
        canvas.create_line(*coords,fill="#355d32",width=line_width+2,
                           joinstyle="round",capstyle="round",tags=tag)
        canvas.create_line(*coords,fill="#7cb342",width=line_width,
                           joinstyle="round",capstyle="round",tags=tag)

    def label(x,y,label,size,color,bg,edge,centered=False,padding=(8,6)):
        # Use compact tags, avoiding header, airport and earlier labels.
        lw = len(label)*size*.60+padding[0]
        lh = size+padding[1]
        options = [(x-lw/2,y-lh/2)] if centered else [
            (x+5,y-lh/2),(x-lw-5,y-lh/2),(x-lw/2,y+5),(x-lw/2,y-lh-5)]
        for lx,ly in options:
            box = lx,ly,lx+lw,ly+lh
            if box[0]<1 or box[1]<1 or box[2]>w-1 or box[3]>h-1:
                continue
            if any(box[0]<b[2] and box[2]>b[0] and box[1]<b[3] and box[3]>b[1] for b in occupied):
                continue
            canvas.create_rectangle(*box,fill=bg,outline=edge,width=1,tags=tag)
            canvas.create_text((box[0]+box[2])/2,(box[1]+box[3])/2,text=label,
                               font=("DejaVu Sans",-size,"bold"),fill=color,tags=tag)
            occupied.append(box)
            return

    area_fs = max(7,min(14,round(min(w,h)*.018)))
    landmark_fs = max(4,round(max(7,min(11,round(min(w,h)*.014)))/2))
    for name,(lat,lon) in overlay.points:
        if name not in names:
            continue
        x,y = map_xy(view,w,h,lat,lon)
        short_name = name.replace("Practice Area ","PA ") if mini or w<700 else name
        label(x,y,short_name,area_fs,"#2c4c20","#e7f3d8","#689d42",True)
    for name,(lat,lon) in overlay.points:
        if name in names:
            continue
        x,y = map_xy(view,w,h,lat,lon)
        r = 2.5 if mini else 3.5
        if not (-r<=x<=w+r and -r<=y<=h+r):
            continue
        canvas.create_oval(x-r,y-r,x+r,y+r,fill="#e65100",outline="#ffffff",width=1,tags=tag)
        if show_landmark_labels and not mini and w>=700 and name:
            label(x,y,name,landmark_fs,"#743100","#fff2da","#d5914f",padding=(4,3))


def aircraft_icon_style(code):
    """Approximate broad airframe class; unknown codes retain the generic icon."""
    code=code or ""
    if re.fullmatch(r"(?:R22|R44|R66|B06|B407|B412|B429|B505|H125|H130|H135|H145|H160|EC20|EC30|EC35|EC45|S76|S92|A109|A139|AS50|AS55|AS65|LAMA|H500)",code):
        return "helicopter"
    if re.fullmatch(r"(?:B7[0-9][A-Z0-9]|B3[89]M|A[23][0-9][0-9N]|A2[12]N|A3[12][0-9N]|A35[0-9K]|E[17][0-9][0-9]|E[12][79]5|E7[05][LS]|E19[05]|CRJ[1279]|MD[0189][0-9]|DC[189][0-9])",code):
        return "airliner"
    if re.fullmatch(r"(?:C5[0-9][0-9ABX]|C6[0-9][0-9]|C7[0-9][0-9]|LJ[0-9][0-9]|CL[0-9][0-9]|GL[0-9][0-9A-Z]|G[1-7][0-9][0-9]|FA[0-9][0-9][A-Z]?|E50P|E55P|H25[B-C]|HDJT|BE40|SF50|F[0-9][0-9])",code):
        return "jet"
    if re.fullmatch(r"(?:BE18|BE20|BE30|BE50|BE55|BE56|BE58|BE60|BE65|BE70|BE76|BE80|BE90|BE99|B[123]00|B350|C4[0-9][0-9]|C3[0-9][0-9]|PA2[37]|PA3[014]|PA44|P68|DA42|DA62|P06T|DHC[678]|DH8[A-D]|AT[47][0-9][0-9]|SF34|SW[34])",code):
        return "twin"
    if re.fullmatch(r"(?:C1[0-9][0-9]|C2[0-9][0-9]|P28[ABR]|PA[12][0-9]|PA32|PA34|P32[RT]|PA46|M20[PT]|BE3[356]|BE36|DA[2345][0-9]|SR2[02]|RV[0-9][0-9]?|PC12|TBM[0-9]|P208|P200|GLAS)",code):
        return "single"
    if re.fullmatch(r"(?:ASW[0-9]|DG[0-9][0-9][0-9]|LS[0-9]|ASK[0-9]|GLID|S10)",code):
        return "glider"
    return "generic"


AIRCRAFT_ASSETS = ("ga-single", "ga-multi", "military", "airliner", "helicopter", "sleigh")


def aircraft_asset_kind(ac):
    """Best-effort five-way classification using type and ADS-B metadata."""
    code = (ac.get("type_code") or "").upper()
    style = aircraft_icon_style(code)
    if (ac.get("category") == "A7" or style == "helicopter" or
            re.fullmatch(r"(?:B47G|B06T|B105|B205|B206|B212|B214|B222|B230|B430|B47J|BK17|EC30|EC35|EC45|EC55|EC75|A119|A149|A169|A189|AS32|AS3B|S61|S64|S65|S70|H60|H64|H47|UH1|UH60|CH47|MI8|MI17|MI24|MD52|MD60|MD90|HUCO|EN28|G2CA|CABR)", code)):
        return "helicopter"
    if ac.get("military") or re.fullmatch(r"(?:F14|F15|F16|F18|F22|F35|F4|F5|A10|B1|B2|B52|C130|C17|C5M|K35R|K35E|KC10|KC46|E3|E6|E8|T38|T6|T45|P8|P3|U2|EUFI|RFAL|MIG[0-9]|SU[0-9]+|A400|C27J|V22)", code):
        return "military"
    if style == "airliner" or re.fullmatch(r"(?:A3[0-9][0-9N]|B7[0-9][A-Z0-9]|BCS[13]|E[12][789][0-9]|CRJ[0-9]|DHC8|DH8[A-D]|AT[47][0-9]|SF34|F70|F100|RJ[178][0-9]|BAE[0-9]|IL[0-9]+|TU[0-9]+)", code):
        return "airliner"
    if style in ("single", "glider") or code in ("SF50", "PC12", "PC21", "C208", "TBM7", "TBM8", "TBM9"):
        return "ga-single"
    if style in ("twin", "jet") or re.fullmatch(r"(?:C3[0-9][0-9]|C4[0-9][0-9]|PC24|P180|PA31|PA34|PA44|BE[0-9]{2}|DA42|DA62|LJ[0-9]+|GLF[0-9]|GLEX|G[0-9]{2,3}|CL[0-9]+)", code):
        return "ga-multi"
    return "ga-single"


@lru_cache(maxsize=6)
def aircraft_asset_pixels(kind):
    """Load bundled transparent RGBA sprites once; no external dependency."""
    if kind not in AIRCRAFT_ASSETS:
        raise ValueError("Unknown aircraft sprite")
    name = "assets/aircraft/" + kind + ".png"
    if is_staged_update_test():
        raw = subprocess.check_output(["git", "show", "FETCH_HEAD:" + name], timeout=10)
    else:
        raw = Path(__file__).resolve().with_name("assets").joinpath("aircraft",kind+".png").read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Invalid sprite PNG")
    pos, chunks, width, height = 8, [], 0, 0
    while pos + 12 <= len(raw):
        length = struct.unpack_from(">I",raw,pos)[0]
        tag = raw[pos+4:pos+8]
        data = raw[pos+8:pos+8+length]
        if tag == b"IHDR":
            width,height,depth,color,comp,filt,interlace = struct.unpack(">IIBBBBB",data)
            if (width,height,depth,color,comp,filt,interlace) != (48,48,8,6,0,0,0):
                raise ValueError("Unexpected sprite format")
        elif tag == b"IDAT":
            chunks.append(data)
        elif tag == b"IEND":
            break
        pos += length+12
    decoded = zlib.decompress(b"".join(chunks))
    stride = width*4+1
    if not width or len(decoded) != stride*height or any(decoded[y*stride] for y in range(height)):
        raise ValueError("Unexpected sprite scanlines")
    return width, b"".join(decoded[y*stride+1:(y+1)*stride] for y in range(height))


@lru_cache(maxsize=768)
def aircraft_sprite_png(kind, diameter, angle, fill, outline):
    """Rotate and tint artwork only on cache misses, using the standard library."""
    n, pixels = aircraft_asset_pixels(kind)
    f, o = bytes.fromhex(fill[1:]), bytes.fromhex(outline[1:])
    a = math.radians(angle)
    c, sn = math.cos(a), math.sin(a)
    center, scale, origin = (diameter-1)/2, n/diameter, (n-1)/2
    rows = bytearray()
    for y in range(diameter):
        rows.append(0)
        for x in range(diameter):
            dx,dy = (x-center)*scale,(y-center)*scale
            sx,sy = round(origin+dx*c+dy*sn),round(origin-dx*sn+dy*c)
            if 0 <= sx < n and 0 <= sy < n:
                i = (sy*n+sx)*4
                r,g,b,alpha = pixels[i:i+4]
                rgb = f if kind == "sleigh" else tuple((f[j]*r+o[j]*(255-r))//255 for j in range(3))
                rows.extend((*rgb,alpha))
            else:
                rows.extend((0,0,0,0))
    return (b"\x89PNG\r\n\x1a\n"+
            radar_png_chunk(b"IHDR",struct.pack(">IIBBBBB",diameter,diameter,8,6,0,0,0))+
            radar_png_chunk(b"IDAT",zlib.compress(rows,3))+radar_png_chunk(b"IEND",b""))


def draw_aircraft_sprite(canvas,x,y,size,track,ac,fill,outline,tag,holiday=None):
    """Draw bundled PNG aircraft artwork; use a position dot if unavailable."""
    raw = canvas.canvas if isinstance(canvas, DimDrawing) else canvas
    if track is not None and hasattr(raw,"tk"):
        try:
            import tkinter as tk
            brightness = canvas.brightness if isinstance(canvas, DimDrawing) else 1.0
            kind = "sleigh" if holiday else aircraft_asset_kind(ac)
            color = "#e53935" if holiday else fill
            key = (kind,max(12,min(64,round(size*2.8))),round(track/5)*5%360,
                   dim_color(color,brightness),dim_color(outline,brightness))
            if not hasattr(raw,"_aircraft_sprite_cache"):
                raw._aircraft_sprite_cache = OrderedDict()
                raw._aircraft_sprite_refs = []
            cache = raw._aircraft_sprite_cache
            if key not in cache:
                png = aircraft_sprite_png(*key)
                cache[key] = tk.PhotoImage(master=raw,data=base64.b64encode(png).decode("ascii"))
            cache.move_to_end(key)
            image = cache[key]
            raw._aircraft_sprite_refs.append(image)
            while len(cache)>768:
                cache.popitem(last=False)
            canvas.create_image(x,y,image=image,anchor="center",tags=(tag,holiday.SLEIGH_TAG) if holiday else tag)
            return
        except ImportError:
            # Headless runners may have no Tkinter; keep the drawing fallback.
            pass
        except (OSError,ValueError,RuntimeError,AttributeError,TypeError,tk.TclError,struct.error,zlib.error):
            pass
    canvas.create_oval(x-size/2,y-size/2,x+size/2,y+size/2,fill=fill,outline=outline,
                       tags=(tag,holiday.SLEIGH_TAG) if holiday else tag)


def aircraft_relative_position(lat,lon):
    """Great-circle distance and compass bearing from the configured airport."""
    p1,p2=math.radians(LAT),math.radians(lat)
    dl=math.radians(lon-LON)
    bearing=math.degrees(math.atan2(math.sin(dl)*math.cos(p2),
        math.cos(p1)*math.sin(p2)-math.sin(p1)*math.cos(p2)*math.cos(dl)))%360
    direction=("N","NE","E","SE","S","SW","W","NW")[int((bearing+22.5)//45)%8]
    return direction,OBSERVATIONS.distance_nm(LAT,LON,lat,lon)


def offmap_edge(view,w,h,lat,lon):
    """Intersect the airport-to-aircraft ray with the visible map perimeter."""
    x,y=map_xy(view,w,h,lat,lon)
    ax,ay=map_xy(view,w,h,LAT,LON)
    if not (0<ax<w and 0<ay<h):
        # In a following view the airport itself may be outside the frame.
        ax,ay=w/2,h/2
    dx,dy=x-ax,y-ay
    hits=[]
    if dx>0:
        hits.append(((w-ax)/dx,"E"))
    elif dx<0:
        hits.append((-ax/dx,"W"))
    if dy>0:
        hits.append(((h-ay)/dy,"S"))
    elif dy<0:
        hits.append((-ay/dy,"N"))
    if not hits:
        return None
    t,side=min(hits)
    return side,ax+dx*t,ay+dy*t


def offmap_card_layout(w,h,edge,title,detail,fs,occupied):
    """Find a compact pin card near its true edge, avoiding other map overlays.

    Try the nearest free slot along that edge, then a few inward lanes.
    On very small displays, shrink the card before giving up; the fleet
    roster still includes every aircraft if no readable slot is available.
    """
    side,x,y=edge
    vertical=side in ("E","W")
    margin=4
    for font in range(max(6,min(13,fs-1)),5,-1):
        icon=max(19,2*font+4)
        cw=math.ceil(max(len(title),len(detail))*font*.69)+icon+10
        ch=2*font+13
        if cw>w-2*margin or ch>h-2*margin:
            continue
        length=h if vertical else w
        extent=ch if vertical else cw
        ideal=max(margin,min(length-margin-extent,(y if vertical else x)-extent/2))
        step=max(4,extent//4)
        candidates={ideal,margin,length-margin-extent}
        candidates.update(range(margin,max(margin,int(length-margin-extent))+1,step))
        for lane in range(4):
            for offset in sorted(candidates,key=lambda p:(abs(p-ideal),p)):
                if vertical:
                    left=margin+lane*(cw+4) if side=="W" else w-margin-cw-lane*(cw+4)
                    box=(left,offset,left+cw,offset+ch)
                else:
                    top=margin+lane*(ch+4) if side=="N" else h-margin-ch-lane*(ch+4)
                    box=(offset,top,offset+cw,top+ch)
                if box[0]<margin or box[1]<margin or box[2]>w-margin or box[3]>h-margin:
                    continue
                if not any(box[0]<b[2]+3 and box[2]>b[0]-3 and box[1]<b[3]+3 and box[3]>b[1]-3 for b in occupied):
                    return box,font,icon
    return None


def draw_offmap_aircraft(canvas,w,h,view,aircraft,fs,occupied,tag,holiday=None,mini=False):
    """Draw off-screen contacts, not fabricated in-map locations or tracks."""
    for ac in aircraft:
        lat,lon=number(ac.get("lat"),-90,90),number(ac.get("lon"),-180,180)
        if lat is None or lon is None:
            continue
        edge=offmap_edge(view,w,h,lat,lon)
        if edge is None:
            continue
        direction,distance=aircraft_relative_position(lat,lon)
        track=number(ac.get("track"),0,360)
        track_text=f"{round(track)%360:03d}°" if track is not None else "---"
        title=ac["reg"]+" · OFF MAP"
        detail=f"{direction} {distance:.0f} NM | TRK {track_text}"
        layout=offmap_card_layout(w,h,edge,title,detail,fs,occupied)
        if layout is None and mini:
            title=ac["reg"]+" OFF"
            detail=f"{direction} {distance:.0f}NM {track_text}"
            layout=offmap_card_layout(w,h,edge,title,detail,fs,occupied)
        if layout is None:
            continue
        (x1,y1,x2,y2),font,icon=layout
        occupied.append((x1,y1,x2,y2))
        # The orange edge chevron identifies the direction out of the map;
        # the little aircraft silhouette is independently rotated to track.
        orange="#ffb13b"
        canvas.create_rectangle(x1,y1,x2,y2,fill="#172630",outline=orange,width=1.5,tags=tag)
        cx,cy=x1+icon/2+3,(y1+y2)/2
        size=max(5,min(9,font*.72))
        draw_aircraft_sprite(canvas,cx,cy,size,track,ac,orange,"#483a21",tag,holiday)
        side=edge[0]
        mx,my=(x1+x2)/2,(y1+y2)/2
        # Outward triangle points away from the map even if the card had
        # to shift along its side to avoid another pin, menu or roster.
        points={"N":(mx,y1-3,mx-4,y1+4,mx+4,y1+4),
                "S":(mx,y2+3,mx-4,y2-4,mx+4,y2-4),
                "W":(x1-3,my,x1+4,my-4,x1+4,my+4),
                "E":(x2+3,my,x2-4,my-4,x2-4,my+4)}[side]
        canvas.create_polygon(*points,fill=orange,outline="",tags=tag)
        text_x=x1+icon+5
        canvas.create_text(text_x,y1+3,text=title,anchor="nw",fill=orange,
                           font=("DejaVu Sans",-font,"bold"),tags=tag)
        canvas.create_text(text_x,y1+font+7,text=detail,anchor="nw",fill="#f3f7fa",
                           font=("DejaVu Sans",-font,"normal"),tags=tag)


def local_traffic_labels(ac,mini):
    """Registration/type always take priority; show reported callsign when distinct."""
    reg=ac["reg"]
    if reg==str(ac.get("hex","")).upper():
        reg=f"HEX {reg}"
    ident=ac.get("ident")
    call=ident if ident and ident!=ac["reg"] else None
    code=ac.get("type_code") or "UNK"
    detail=code if mini else f"{code}  {ac['altitude']:,.0f} ft"
    # Try wide and narrow layouts with all data first; compact labels retain
    # registration and type even if there isn't room for the optional fields.
    variants=[]
    if call:
        for info in dict.fromkeys((detail,code)):
            variants.extend((f"{reg} · {call}\n{info}",f"{reg}\n{call}\n{info}"))
    variants.extend((f"{reg}\n{detail}",f"{reg}\n{code}",f"{reg}  {code}"))
    return tuple(dict.fromkeys(variants))


def draw_local_traffic(canvas,w,h,view,aircraft,fs,occupied,tag,dark,mini,holiday=None):
    fg,panel,edge=("#d7e3eb","#172630","#8498a4") if dark else ("#425969","#f5f9fb","#718896")
    size=max(5,min(10,fs*.62))
    lfs=max(7,fs-2)
    def overlaps(box,boxes):
        return any(box[0]<b[2] and box[2]>b[0] and box[1]<b[3] and box[3]>b[1] for b in boxes)
    fixed=tuple(occupied)
    plotted=[]
    # All symbols precede their labels so background labels cannot obscure
    # other contacts; existing watched markers and UI always have priority.
    for ac in aircraft or ():
        x,y=map_xy(view,w,h,ac["lat"],ac["lon"])
        if not (0<=x<w and 0<=y<h):
            continue
        extent=size*1.4
        bounds=(x-extent,y-extent,x+extent,y+extent)
        if overlaps(bounds,fixed):
            continue
        track=ac.get("track")
        draw_aircraft_sprite(canvas,x,y,size,track,ac,fg,edge,tag,holiday)
        occupied.append(bounds)
        plotted.append((ac,x,y))
    for ac,x,y in plotted:
        placed=False
        for label in local_traffic_labels(ac,mini):
            lines=label.splitlines()
            lw=max(map(len,lines))*lfs*.72+8
            lh=len(lines)*(lfs+3)+6
            gap=size*1.4+3
            for lx,ly in ((x+gap,y-lh/2),(x-lw-gap,y-lh/2),(x-lw/2,y+gap),(x-lw/2,y-lh-gap)):
                box=(lx,ly,lx+lw,ly+lh)
                if lx<1 or ly<1 or box[2]>w-1 or box[3]>h-1 or overlaps(box,occupied):
                    continue
                canvas.create_rectangle(*box,fill=panel,outline=edge,tags=tag)
                canvas.create_text(lx+4,ly+3,text=label,anchor="nw",justify="left",fill=fg,font=("DejaVu Sans",-lfs,"bold"),tags=tag)
                occupied.append(box)
                placed=True
                break
            if placed:
                break


def map_overlays(canvas, w, h, aircraft, view, now, dark, mini, complete, available, brightness=1.0, overlay=PracticeOverlay(), show_landmark_labels=True, following=None, rain_radar=None, radar_image_available=True, christmas=False, fallback=None, local_traffic=None, following_place=None):
    """Original, map-first aviation layout. All aircraft data are fresh reports."""
    canvas = DimDrawing(canvas,brightness)
    tag = "map_overlay"
    canvas.delete(tag)
    if hasattr(canvas.canvas,"_aircraft_sprite_refs"):
        canvas.canvas._aircraft_sprite_refs.clear()
    pad = max(6, min(17, int(min(w,h)*.025)))
    fs = max(8, min(17, int(min(w,h)*.027)))
    fg, panel, accent = ("#f3f7fa", "#172630", "#67e8bc") if dark else (
        "#19313c", "#f5f9fb", "#086b58")
    border = "#66808c" if dark else "#b3c5cc"
    def txt(x, y, value, size=fs, anchor="nw", color=fg, bold=False, extra_tag=None):
        canvas.create_text(x, y, text=value, anchor=anchor, fill=color,
                           font=("DejaVu Sans", -size, "bold" if bold else "normal"),
                           tags=(tag,extra_tag) if extra_tag else tag)
    def card(x1,y1,x2,y2):
        canvas.create_rectangle(x1,y1,x2,y2, fill=panel, outline=border, tags=tag)
    holiday = CHRISTMAS_MODE if christmas else None
    count = len(aircraft)
    local_count=len(local_traffic or ())
    # Full map is behind all controls and compact overlays, not inside the
    # old weather layout. Mini view is clipped by its own Canvas.
    header = "MINI MAP" if mini else "PIWOS  /  LIVE AIRCRAFT"
    if rain_radar is not None:
        header = ("WEATHER + AIRCRAFT" if count or local_count else "WEATHER RADAR") if mini else (
            "PIWOS  /  WEATHER + AIRCRAFT" if count or local_count else "PIWOS  /  WEATHER RADAR")
    if holiday and not mini:
        header = header.replace("PIWOS", "NORTH POLE")
    status = (f"FOLLOWING {following}" if following else
              f"{count} watched airborne" if available else "ADS-B unavailable")
    if local_traffic is not None:
        status += f" · {local_count} local"
    radar_line = ""
    radar_warning = False
    if rain_radar is not None:
        age_text=rain_radar_age_text(rain_radar,now)
        radar_line=f"RADAR {rain_radar.valid:%H%M}Z" if radar_image_available else "RADAR UNAVAILABLE"
        if age_text:
            radar_line += "  ·  "+age_text.upper()
            radar_warning=True
    title_fs = max(6, min(23, fs+3, int((w-4*pad)/max(1,len(header)*(.70 if radar_line else .61)))))
    radar_width=len("RADAR 0000Z  ·  60 MIN OLD")*fs*.70 if radar_line else 0
    head_w = min(w-2*pad, max(105, (len(header)+1)*title_fs*(.70 if radar_line else .64),
                              len(status)*fs*.61,radar_width)+2*pad)
    head_h = title_fs+fs+pad*2+3
    if radar_line:
        head_h += fs+2
    if not mini:
        head_h += fs+2
    ax, ay = map_xy(view,w,h,LAT,LON)
    runways,taxiways,aprons,buildings=airport_geometry_pixels(view,w,h,mini)
    runway_points=[point for group in (runways,taxiways,aprons,buildings) for path in group for point in path]
    runway_points=runway_points or [(ax-5,ay-5),(ax+5,ay+5)]
    left,right=min(x for x,y in runway_points),max(x for x,y in runway_points)
    upper,lower=min(y for x,y in runway_points),max(y for x,y in runway_points)
    airport_fs=max(8,fs-1)
    airport_label=holiday.AIRPORT_LABEL if holiday else AIRPORT_ID
    label_width=airport_fs*max(2,len(airport_label)*.67)
    label_x,label_y=right+6,ay-airport_fs/2
    if label_x+label_width>w-3:
        label_x=max(3,left-label_width-6)
    # Keep the complete runway symbol and identifier clear of KML labels and
    # aircraft label cards, but retain the actual geographical map position.
    airport_visible = right>=0 and left<=w and lower>=0 and upper<=h
    occupied = [(pad,pad,pad+head_w,pad+head_h)]
    if airport_visible:
        occupied.append((min(left-4,label_x-4),min(upper-4,label_y-2),
                         max(right+4,label_x+label_width+4),max(lower+4,label_y+airport_fs+3)))
    if not mini:
        occupied.append((w-min(260,w*.45),0,w,55))
    has_destinations=any(ac.get("destination") for ac in aircraft)
    afs=max(7,min(11,int(w/37)))
    attribution="© OpenStreetMap contributors | adsb.fi" if mini else "© OpenStreetMap contributors  •  https://adsb.fi/  •  Not for navigation"
    if has_destinations and not mini:
        attribution += "  •  ATISRelay.com"
    if rain_radar is not None:
        attribution += "  •  Radar: Iowa State IEM"
    if w < 330:
        attribution = ("© OpenStreetMap contributors\nadsb.fi | Not for navigation" if w >= 150 else
                       "© OpenStreetMap\ncontributors | adsb.fi")
    if w<330 and has_destinations and not mini:
        attribution += "\nATISRelay.com"
    if w<330 and rain_radar is not None:
        attribution += "\nRadar: Iowa State IEM"
    if holiday:
        attribution += "\n"+holiday.SOURCE_NOTE
    longest=max(map(len,attribution.splitlines()))
    afs=max(5,min(afs,int((w-6)/(longest*.59))))
    ah=(afs+2)*len(attribution.splitlines())+6
    aw=min(w,max(1,longest*afs*.59+10))
    follow_lines=following_location_lines(aircraft,following,following_place)
    follow_box=None
    if follow_lines:
        # Keep the city card just above OSM attribution and any tile status.
        bottom=h-ah-pad
        if not complete:
            bottom-=max(6,fs-2)+12
        max_width=w-2*pad
        location_fs=max(6,min(fs,int((max_width-12)/max(1,len(follow_lines[1])*.7))))
        limit=max(1,int((max_width-12)/(location_fs*.7)))
        if len(follow_lines[0])>limit:
            follow_lines=(follow_lines[0][:max(0,limit-1)]+"…",follow_lines[1])
        card_width=min(max_width,max(len(line) for line in follow_lines)*location_fs*.7+14)
        card_height=2*location_fs+17
        if bottom-card_height>=0 and card_width>0:
            follow_box=(w-pad-card_width,bottom-card_height,w-pad,bottom)
            occupied.append(follow_box)
    draw_practice_overlay(canvas,w,h,view,overlay,mini,occupied,tag,show_landmark_labels)
    card(pad,pad,pad+head_w,pad+head_h)
    txt(pad*2,pad*2,header,title_fs,bold=True)
    status_fs = max(6, min(fs, int((w-4*pad)/max(1,len(status)*.61))))
    txt(pad*2,pad*2+title_fs+3,status,size=status_fs,color=accent)
    next_y=pad*2+title_fs+fs+5
    if radar_line:
        radar_fs=max(6,min(fs,int((head_w-2*pad)/max(1,len(radar_line)*.70))))
        color=("#ffc66d" if dark else "#884700") if radar_warning else accent
        txt(pad*2,next_y,radar_line,radar_fs,color=color,bold=True)
        next_y+=fs+2
    if not mini:
        txt(pad*2,next_y,zulu_clock(now),fs,extra_tag="radar-clock")
    # Regional map symbol, drawn in actual orientation with a shared
    # geographic scale. Muted taxiways and gray buildings stay subordinate
    # to the contrasting runways.
    def airport_coords(path):
        return [coord for point in path for coord in point]
    if airport_visible:
        if not runways:
            canvas.create_oval(ax-5,ay-5,ax+5,ay+5,fill="#f3f7fa",outline="#153649",width=2,tags=tag)
        for polygon in aprons:
            canvas.create_polygon(*airport_coords(polygon),fill="#8396a1",outline="#ffffff",
                                  width=.5,tags=tag)
        for path in taxiways:
            canvas.create_line(*airport_coords(path),fill="#f9fbfc",width=1.6 if not mini else 1.4,
                               capstyle="round",joinstyle="round",tags=tag)
        for path in taxiways:
            canvas.create_line(*airport_coords(path),fill="#6b7f8c",width=.85 if not mini else .65,
                               capstyle="round",joinstyle="round",tags=tag)
        for polygon in buildings:
            canvas.create_polygon(*airport_coords(polygon),fill="#334957",outline="#ffffff",
                                  width=.5,tags=tag)
        for ends in runways:
            canvas.create_line(*airport_coords(ends),fill="#ffffff",width=3 if not mini else 2.4,
                               capstyle="butt",tags=tag)
        for i,ends in enumerate(runways):
            canvas.create_line(*airport_coords(ends),fill="#153649",width=(1.9-i*.3) if not mini else (1.5-i*.3),
                               capstyle="butt",tags=tag)
        txt(label_x,label_y,airport_label,airport_fs,color="#f3f7fa" if dark else "#153649",bold=True)
    marker_box=draw_fallback_marker(canvas,w,h,view,fallback,fs,mini,tag)
    if marker_box is not None:
        occupied.append(marker_box)
    # Keep aircraft symbols and labels inside the fixed viewport.
    symbols = []
    off_map = set()
    offscreen = []
    for i, ac in enumerate(aircraft,1):
        if ac["lat"] is None or ac["lon"] is None:
            continue
        x,y=map_xy(view,w,h,ac["lat"],ac["lon"])
        if not (0<=x<w and 0<=y<h):
            off_map.add(ac["reg"])
            offscreen.append(ac)
            continue
        symbols.append((i, ac, x, y))
    for i, ac, x, y in symbols:
        size = max(6, min(13, fs*.78))
        track=ac["track"]
        draw_aircraft_sprite(canvas,x,y,size,track,ac,"#ffb13b","#483a21",tag,holiday)
        if track is not None:
            size *= 1.4
        occupied.append((x-size-2,y-size-2,x+size+2,y+size+2))
        label = ac["reg"]
        if not mini:
            label += f"  {ac['altitude']:,.0f} ft"
        lfs=max(7,fs-1)
        lw=len(label)*lfs*.61+8
        lh=lfs+6
        options=((x+size+3,y-lh/2),(x-lw-size-3,y-lh/2),
                 (x-lw/2,y-size-lh-3),(x-lw/2,y+size+3))
        box = None
        for lx,ly in options:
            trial=(lx,ly,lx+lw,ly+lh)
            if lx<1 or ly<1 or trial[2]>w-1 or trial[3]>h-25:
                continue
            if not any(trial[0]<b[2] and trial[2]>b[0] and trial[1]<b[3] and trial[3]>b[1] for b in occupied):
                box=trial
                break
        if box is None:
            continue
        occupied.append(box)
        card(*box)
        txt(box[0]+4,box[1]+3,label,lfs,bold=True)
    # Compact fleet roster: always include all aircraft on full page (including
    # those whose latitude or longitude isn't available).
    if count and not mini:
        cols=min(3,max(1,math.ceil(count/8)))
        rows=math.ceil(count/cols)
        line_count=2 if has_destinations else 1
        row_fs=max(8,min(fs,int((h*.36-20)/(rows*line_count+1))))
        col_w=min(230,max(90,int((w-2*pad)/cols)))
        small_fs=max(7,row_fs-2)
        row_h=row_fs+6+(small_fs+3 if has_destinations else 0)
        roster_w=cols*col_w+2*pad
        roster_h=(rows+1)*row_h+pad*2
        # Preserve the map's centre; roster floats over the lower left.
        x0,y0=pad,max(pad,h-roster_h-32)
        roster_box=(x0,y0,min(w-pad,x0+roster_w),y0+roster_h)
        if follow_box and roster_box[2]>follow_box[0] and roster_box[3]>follow_box[1]:
            # On narrow full-screen layouts, stack the roster above the
            # right-aligned location card instead of covering it.
            y0=max(pad,int(follow_box[1]-roster_h-pad))
            roster_box=(x0,y0,roster_box[2],y0+roster_h)
        occupied.append(roster_box)
        card(*roster_box)
        txt(x0+pad,y0+pad,"TRACKED AIRCRAFT",row_fs,bold=True,color=accent)
        for i, ac in enumerate(aircraft):
            col,row=divmod(i,rows)
            speed="--" if ac["speed"] is None else f"{ac['speed']:.0f} kt"
            detail = f"{ac['reg']}  {ac['altitude']:,.0f} ft  {speed}"
            if col_w<165:
                detail=ac["reg"]+(f"  {ac['altitude']:.0f}'" if col_w>=95 else "")
            if ac["lat"] is None or ac["lon"] is None:
                detail=ac["reg"]+"  no position"
            elif ac["reg"] in off_map:
                detail=ac["reg"]+"  outside map"
            tx,ty=x0+pad+col*col_w,y0+pad+(row+1)*row_h
            txt(tx,ty,detail,row_fs)
            if ac.get("destination"):
                txt(tx,ty+row_fs+3,"DEST: "+ac["destination"],small_fs,color=accent)
    occupied.append((w-aw,h-ah,w,h))
    card(w-aw,h-ah,w,h)
    txt(w-3,h-3,attribution,afs,anchor="se")
    if not complete:
        text="Map loading / unavailable" if w>170 else "Map loading"
        status_size=max(6,min(fs-2,int((w-2*pad)/(len(text)*.61))))
        bx=max(0,w-pad-len(text)*status_size*.65-6)
        loading_box=(bx,h-ah-status_size-10,w-pad,h-ah-3)
        occupied.append(loading_box)
        card(*loading_box)
        txt(w-pad-3,h-ah-5,text,status_size,anchor="se",bold=True)
    if follow_box:
        card(*follow_box)
        txt(follow_box[2]-7,follow_box[1]+4,follow_lines[0],location_fs,
            anchor="ne",bold=True)
        txt(follow_box[2]-7,follow_box[3]-5,follow_lines[1],location_fs,
            anchor="se",color=accent)
    # Pins avoid the roster, attribution, weather-source star and other cards.
    draw_offmap_aircraft(canvas,w,h,view,offscreen,fs,occupied,tag,holiday,mini)
    draw_local_traffic(canvas,w,h,view,local_traffic,fs,occupied,tag,dark,mini,holiday)


class AircraftMap:
    def __init__(self, canvas, tk, stop, weather_canvas):
        self.canvas, self.tk = canvas, tk
        self.weather_canvas=weather_canvas
        self.shown=False
        self.base_key=None
        self.overlay_key=None
        self.reveal_pending=None
        # Canvas.lower/tag_lower operates on items, not windows. Use Tk's
        # window stacking commands relative to the weather sibling instead.
        self.canvas.tk.call("lower",str(self.canvas),str(self.weather_canvas))
        self.loader = TileLoader(stop)
        self.place_lookup=AircraftPlaceLookup(stop)
        self.overlay = load_practice_overlay()
        self.images = OrderedDict()
        self.dim_images = {}
        self.brightness = 1.0
        self.map_dark = None
        self.view = None
        self.local_radius = None
        self.layout = None
        self.bounds = None
        self.rain_key = None
        self.rain_image = None
        self.rain_images = {}
        self.rain_context = None
        self.rain_animation_start = None

    def set_shown(self, shown):
        if self.shown==shown:
            return
        # Flush drawing/layout while the current page still covers the other
        # one. Change sibling stacking once, not on every refresh.
        self.canvas.update_idletasks()
        self.canvas.tk.call("raise" if shown else "lower",
                            str(self.canvas),str(self.weather_canvas))
        self.shown=shown
        if not shown:
            self.rain_animation_start=None

    def hide(self):
        self.local_radius=None
        self.loader.request([])
        self.set_shown(False)
        self.rain_animation_start=None
        self.reveal_pending=None
        if self.bounds is not None:
            self.canvas.place_forget()
            self.bounds=None
        # Keep layout, canvas items, and projected images cached.

    def place(self, x, y, w, h):
        bounds = (int(x), int(y), w, h)
        if bounds != self.bounds:
            self.canvas.place(x=bounds[0], y=bounds[1], width=w, height=h)
            self.bounds = bounds

    def render(self, x, y, w, h, aircraft, now, dark, mini=False, brightness=1.0, show_landmark_labels=True, rain_radar=None, reveal=True, christmas=False, fallback=None, local_traffic=None, local_ceiling_ft=LOCAL_TRAFFIC_CEILING_FT):
        w,h = max(1,int(w)),max(1,int(h))
        if w<36 or h<36:
            self.hide()
            return
        # On the return trip, weather has already been redrawn underneath.
        # Lower once before preparing the next radar page in the background.
        if not reveal:
            self.set_shown(False)
            self.reveal_pending=None
        available=aircraft is not None
        aircraft=aircraft or []
        layout=(w,h,mini)
        if layout != self.layout:
            self.view=None
            self.layout=layout
        if self.view is None:
            self.view=map_view(self.overlay,w,h,mini)
        # self.view caches the normal overview; following is a per-frame
        # derivative so a second aircraft immediately restores the overview.
        view, following = aircraft_map_view(self.view,aircraft)
        # Rain keeps the airport and surrounding weather in view, even
        # if only one aircraft is flying. Dry-weather tracking is unchanged.
        rain_radar=fresh_rain_radar(rain_radar,now)
        if rain_radar is not None and rain_radar.nearby:
            view,following=self.view,None
        else:
            rain_radar=None
        overview=fallback_overview(self.view,self.overlay,w,h,mini,fallback)
        if not following:
            view=overview
        self.local_radius=local_scope_radius(overview,w,h)
        local_traffic=visible_local_aircraft(local_traffic,overview,view,w,h,aircraft,local_ceiling_ft)
        visible=map_tiles(view,w,h)
        if brightness != self.brightness or dark != self.map_dark:
            self.brightness = brightness
            self.map_dark = dark
            self.dim_images.clear()
        for key,(raw,expiry) in self.loader.take().items():
            try:
                image=self.tk.PhotoImage(data=base64.b64encode(raw).decode("ascii")) if raw else None
            except self.tk.TclError:
                image,expiry=None,time.time()+60
            self.images[key]=(image,expiry)
            self.dim_images.pop(key,None)
            self.images.move_to_end(key)
        wanted=[]
        now_sec=time.time()
        # Reuse existing canvas items for an unchanged map. Night-style
        # conversions can be expensive, so prepare only a few per tick.
        base_items=[]
        complete=True
        transforms_left=3
        for key,px,py in visible:
            img,expiry=self.images.get(key,(None,0))
            if expiry<=now_sec:
                wanted.append(key)
            if key in self.images:
                self.images.move_to_end(key)
            if img is not None and (brightness != 1 or dark):
                if key not in self.dim_images and transforms_left>0:
                    transforms_left-=1
                    try:
                        self.dim_images[key] = dim_photo(img,self.tk,brightness,dark_map=dark)
                    except (ValueError, UnicodeError, self.tk.TclError) as exc:
                        # Never expose a bright raw tile during night mode.
                        print("PIWOS: dim map tile:", exc, flush=True)
                        self.dim_images[key] = None
                img=self.dim_images.get(key)
            if img is None:
                complete=False
            base_items.append((key,round(px),round(py),img))
        self.loader.request(wanted)
        base_key=(view,w,h,dark,brightness,tuple((k,px,py,str(im) if im else None)
                                               for k,px,py,im in base_items))
        if base_key!=self.base_key:
            self.canvas.configure(bg=dim_color("#202d36" if dark else "#dce8eb",brightness))
            self.canvas.delete("map_tiles")
            for key,px,py,img in base_items:
                if img is not None:
                    self.canvas.create_image(px,py,image=img,anchor="nw",tags="map_tiles")
                else:
                    self.canvas.create_rectangle(px,py,px+256,py+256,outline=dim_color("#77909c",brightness),tags="map_tiles")
            self.canvas.tag_lower("map_tiles")
            self.base_key=base_key
        # Keep references for visible PhotoImages. Evict only off-screen tiles.
        keep={key for key,_,_ in visible}
        for key in list(self.images):
            if len(self.images)<=max(96,len(keep)):
                break
            if key not in keep:
                self.images.pop(key)
                self.dim_images.pop(key,None)
        # Explicit stacking: OSM → transparent NEXRAD → practice areas,
        # airport, aircraft symbols/labels, controls. No alpha loss at night.
        shown=rain_radar
        if rain_radar is not None:
            frames=rain_radar_frames(rain_radar,now)
            # Hold the first loop frame ready while the weather page is
            # visible. Start playback only when the map is actually revealed.
            elapsed=(time.monotonic()-self.rain_animation_start
                     if reveal and self.rain_animation_start is not None else 0)
            shown=radar_animation_frame(frames,elapsed)
            context=(view,w,h,brightness)
            if self.rain_context!=context:
                self.rain_context=context
                self.rain_images.clear()
                self.canvas.delete("rain_radar")
                self.rain_key=self.rain_image=None
            keep_times={frame.valid for frame in frames}
            for key in list(self.rain_images):
                if key not in keep_times:
                    del self.rain_images[key]
            def cache_frame(frame):
                try:
                    png=radar_layer_png(frame,view,w,h,brightness)
                    self.rain_images[frame.valid]=self.tk.PhotoImage(data=base64.b64encode(png).decode("ascii"))
                except (ValueError,self.tk.TclError) as exc:
                    self.rain_images[frame.valid]=None
                    print("PIWOS: precipitation image:",repr(exc),flush=True)
            if shown.valid not in self.rain_images:
                cache_frame(shown)
            elif not reveal:
                # Prepare one more animation frame per weather-page tick.
                missing=next((f for f in frames if f.valid not in self.rain_images),None)
                if missing is not None:
                    cache_frame(missing)
            image=self.rain_images[shown.valid]
            if shown.valid!=self.rain_key:
                if image is not None:
                    if self.rain_image is None:
                        self.canvas.create_image(0,0,image=image,anchor="nw",tags="rain_radar")
                    else:
                        self.canvas.itemconfigure("rain_radar",image=image)
                else:
                    self.canvas.delete("rain_radar")
                self.rain_key,self.rain_image=shown.valid,image
            if self.rain_image is not None:
                self.canvas.tag_raise("rain_radar","map_tiles")
        else:
            self.canvas.delete("rain_radar")
            self.rain_key=self.rain_image=self.rain_animation_start=None
            self.rain_images.clear()
            self.rain_context=None
        following_place=self.place_lookup.place(aircraft[0]) if following else None
        overlay_key=(view,w,h,dark,mini,complete,available,brightness,
                     show_landmark_labels,following,christmas,fallback,following_place,
                     tuple(tuple(sorted(ac.items())) for ac in aircraft),
                     None if local_traffic is None else tuple(tuple(sorted(ac.items())) for ac in local_traffic),
                     shown.valid if shown else None,rain_radar_age_text(shown,now),
                     self.rain_image is not None)
        if overlay_key!=self.overlay_key:
            map_overlays(self.canvas,w,h,aircraft,view,now,dark,mini,complete,available,brightness,self.overlay,
                         show_landmark_labels,following=following,rain_radar=shown,
                         radar_image_available=self.rain_image is not None,christmas=christmas,fallback=fallback,
                         local_traffic=local_traffic,following_place=following_place)
            self.overlay_key=overlay_key
        # The canvas is still underneath the weather until all items have
        # been created and its geometry applied. No blank intermediate page.
        self.place(x,y,w,h)
        if reveal and not self.shown:
            instant=time.monotonic()
            if self.reveal_pending is None:
                self.reveal_pending=instant
            # On the first ever load allow a short opportunity for a real
            # tile to arrive, but never hold the page indefinitely offline.
            if not any(im is not None for _,_,_,im in base_items) and instant-self.reveal_pending<1.5:
                return
            self.set_shown(True)
            self.reveal_pending=None
            if rain_radar is not None:
                self.rain_animation_start=time.monotonic()
        elif reveal and rain_radar is not None and self.rain_animation_start is None:
            self.rain_animation_start=time.monotonic()


def internet_worker(out, stop, refresh=None):
    while not stop.is_set():
        out.put(("internet", Feed(None, now_utc(), check_internet())))
        wait_for_refresh(stop, refresh, 60, 10)

def meteo_worker(out, stop, refresh=None):
    sample = None
    failures = 0
    while not stop.is_set():
        try:
            new = fetch_meteo()
            if sample is None or new.valid >= sample.valid:
                sample = new
            checked = now_utc()
            failures = 0
            out.put(("meteo", Feed(sample, checked, "OK")))
        except Exception as exc:
            failures += 1
            out.put(("meteo", Feed(sample, now_utc(), summary_error(exc))))
            print("Open-Meteo:", repr(exc), flush=True)
        interval = min(900, OPEN_METEO_SECONDS * 2 ** min(failures, 4)) if failures else OPEN_METEO_SECONDS
        wait_for_refresh(stop, refresh, interval, interval if failures else 30)

def rtma_worker(out, stop, refresh=None):
    sample = None
    failures = 0
    missing = 0
    try:
        import eccodes  # noqa: F401
    except (ImportError, RuntimeError) as exc:
        out.put(("rtma", Feed(None, None, "Install python3-eccodes")))
        print("NOAA RTMA decoder:", repr(exc), flush=True)
        return
    while not stop.is_set():
        cycle = latest_cycle(now_utc())
        # Poll frequently, but never download a successful cycle a second time.
        # If starting up during a publication delay, try the preceding cycle.
        if sample is not None and sample.valid >= cycle:
            wait_for_refresh(stop, refresh, RTMA_CHECK_SECONDS, 30)
            continue
        target = cycle - dt.timedelta(minutes=15) if sample is None and missing % 2 == 1 else cycle
        try:
            new = fetch_rtma(target)
            if sample is None or new.valid >= sample.valid:
                sample = new
            failures = 0
            missing = 0
            out.put(("rtma", Feed(sample, now_utc(), "OK")))
        except Exception as exc:
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (404, 403):
                missing += 1
                # Retry unpublished analysis regularly, not in a tight loop.
                failures = 0
            else:
                failures += 1
            out.put(("rtma", Feed(sample, now_utc(), summary_error(exc))))
            print("NOAA RTMA:", repr(exc), flush=True)
        interval = min(900, RTMA_CHECK_SECONDS * 2 ** min(failures, 3)) if failures else RTMA_CHECK_SECONDS
        wait_for_refresh(stop, refresh, interval, interval if failures else 30)

def relay_key():
    # Keep the key outside the Git checkout and never log it.
    try:
        return os.environ.get("ATIS_RELAY_API_KEY", "").strip() or RELAY_KEY_FILE.read_text().strip()
    except OSError:
        return ""

def parse_relay_transcript(payload):
    """Keep the latest cached transcript for display, independently of whether
    it qualifies for weather calculations. The API's timestamp isn't a
    guarantee that the spoken report is current or transcribed correctly.
    """
    data = json.loads(payload)
    airport = data.get("airport") or {}
    if AIRPORT_ID not in (str(airport.get("icao","")).upper(), str(airport.get("faa_loc_id","")).upper(), str(airport.get("iata","")).upper()):
        raise ValueError("Airport identity unverified")
    text = data.get("transcript")
    stamp = number(data.get("transcript_valid_time"), 0, 4102444800)
    if not isinstance(text,str) or not text.strip() or stamp is None:
        raise ValueError("No cached report")
    return Sample(dt.datetime.fromtimestamp(stamp,UTC),{"transcript":text})


def relay_fresh(stamp, now):
    return 0 <= (now - stamp).total_seconds() <= RELAY_MAX_AGE_MIN * 60


def relay_spoken_time(transcript, cached):
    """Read HHMMZ or HH:MM ZULU, resolving the UTC date nearest the cache."""
    match = re.search(r"\b([01]\d|2[0-3]):?([0-5]\d)\s*(?:ZULU|Z)\b", transcript.upper())
    if not match:
        return None
    spoken = cached.replace(hour=int(match[1]), minute=int(match[2]), second=0, microsecond=0)
    return min((spoken + dt.timedelta(days=i) for i in (-1, 0, 1)),
               key=lambda x: abs((x - cached).total_seconds()))


def relay_transcript_text(sample, relay_active, now, enabled=True):
    """Show the optional cached transcript only while Relay is not in use."""
    if not enabled or relay_active:
        return ""
    if sample is None:
        return "LAST ATIS RELAY: No cached transcript received"
    transcript = sample.values["transcript"]
    spoken = relay_spoken_time(transcript, sample.valid)
    stale = not relay_fresh(sample.valid, now) or (spoken is not None and not relay_fresh(spoken, now))
    verified = spoken is not None and abs((spoken - sample.valid).total_seconds()) <= 120
    label = ("STALE / NOT USED" if stale else
             "NOT USED" if verified else "OBS TIME UNVERIFIED / NOT USED")
    observed = f"obs {spoken:%H:%MZ} | " if spoken is not None else ""
    return (f"LAST ATIS RELAY | {observed}cache {sample.valid:%Y-%m-%d %H:%MZ} | {label} — "
            + transcript)


def wrap_footer_text(text,measure,width,max_lines):
    """Wrap to measured pixel width without lengthy GUI-thread work."""
    text=" ".join(text.split())
    lines=[]
    while text and len(lines)<max_lines:
        # Binary search for the longest prefix that fits.
        lo,hi=1,min(len(text),max(256,int(width*4)))
        while lo<=hi:
            mid=(lo+hi)//2
            if measure(text[:mid])<=width:
                lo=mid+1
            else:
                hi=mid-1
        cut=max(1,hi)
        if cut<len(text):
            space=text.rfind(" ",0,cut+1)
            if space>0:
                cut=space
        lines.append(text[:cut].rstrip())
        text=text[cut:].lstrip()
    if text and lines:
        marker="… [truncated]"
        # Keep the explicit truncation notice within the available width.
        while marker and measure(marker)>width:
            marker=marker[:-1]
        while lines[-1] and measure(lines[-1]+" "+marker)>width:
            lines[-1]=lines[-1][:-1]
        lines[-1]=(lines[-1]+" "+marker).strip()
    return "\n".join(lines)


def parse_relay(payload, now):
    """Accept only recent, clearly timestamped, complete matching airport AWOS transcripts."""
    data = json.loads(payload)
    airport = data.get("airport") or {}
    if AIRPORT_ID not in (str(airport.get("icao","")).upper(), str(airport.get("faa_loc_id","")).upper(), str(airport.get("iata","")).upper()):
        raise ValueError("Airport identity unverified")
    transcript = data.get("transcript")
    stamp = number(data.get("transcript_valid_time"), 0, 4102444800)
    if not isinstance(transcript, str) or not transcript or stamp is None:
        raise ValueError("No cached report")
    valid = dt.datetime.fromtimestamp(stamp, UTC)
    if not relay_fresh(valid, now):
        raise ValueError("Cached report stale")
    t = transcript.upper()
    if not (re.search(r"\b"+re.escape(AIRPORT_ID)+r"\b",t) or AIRPORT_NAME.upper() in t):
        raise ValueError("Transcript airport unverified")
    # Do not confuse processing time with the spoken observation time. Test
    # HHMMZ/HH:MM ZULU against the API report timestamp, including UTC midnight.
    spoken = relay_spoken_time(transcript, valid)
    if spoken is None:
        raise ValueError("Report time unreadable")
    if abs((spoken - valid).total_seconds()) > 120 or not relay_fresh(spoken, now):
        raise ValueError("Report time does not match current UTC")
    def extract(pattern, low, high):
        match = re.search(pattern, t)
        return number(match[1].replace(",", ""), low, high) if match else None
    vals = {
        "temp": extract(r"\bTEMPERATURE\s+(-?\d+(?:\.\d+)?)", -60, 60),
        "dew": extract(r"\bDEW\s*POINT\s+(-?\d+(?:\.\d+)?)", -80, 50),
        "vis": extract(r"\bVISIBILITY\s+(\d+(?:\.\d+)?)(?![\d./]|\s+\d+\s*/)", 0, 20),
        "altimeter": extract(r"\bALTIMETER\s+(\d{2}\.\d{2})\b", 27, 32),
        "wind_speed": extract(r"\bWIND(?:S)?\s+\d{1,3}\s*(?:DEGREES|°)?\s*(?:AT|@)\s*(\d{1,3})\b", 0, 100),
        "ceiling": extract(r"\b(?:INDEFINITE\s+)?CEILING\s+([\d,]+)\b(?![.\d])", 0, 30000),
    }
    clear_limit=extract(r"\b(?:CLEAR|NO CLOUDS)\s+BELOW\s+([\d,]+)\b",0,30000)
    vals["clear_below"] = clear_limit is not None
    if vals["clear_below"]:
        vals["ceiling"] = clear_limit
    if re.search(r"\bWIND(?:S)?\s+CALM\b", t):
        vals["wind_speed"] = 0.0
    # Preserve usable items when speech recognition misses or mangles one field.
    if all(vals.get(key) is None for key in ("temp", "dew", "vis", "altimeter", "ceiling", "wind_speed")):
        raise ValueError("No usable weather items in transcript")
    if vals["temp"] is not None and vals["dew"] is not None and vals["dew"] > vals["temp"] + 1:
        raise ValueError("Inconsistent temperature/dew point")
    vals.update(cache_time=valid,transcript=transcript)
    return Sample(spoken, vals)

def fetch_relay_payload(key):
    req = urllib.request.Request(RELAY_URL, headers={
        "X-Api-Key": key, "User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as response:
        body = response.read(500001)
    if len(body) > 500000:
        raise ValueError("Oversized report")
    return body

def fetch_relay(key):
    return parse_relay(fetch_relay_payload(key),now_utc())

def relay_worker(out, stop, key, refresh=None):
    latest_transcript = None
    while not stop.is_set():
        interval = RELAY_SECONDS
        rate_limited = False
        try:
            payload = fetch_relay_payload(key)
            now = now_utc()
            raw = parse_relay_transcript(payload)
            if latest_transcript is None or raw.valid >= latest_transcript.valid:
                latest_transcript = raw
                out.put(("relay_transcript", Feed(raw,now,"Cached transcript")))
            sample = parse_relay(payload,now)
            out.put(("relay", Feed(sample, now, "OK")))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                rate_limited = True
                try:
                    interval = max(interval, int(exc.headers.get("Retry-After", "300")))
                except ValueError:
                    pass
            out.put(("relay", Feed(None, now_utc(), f"HTTP {exc.code}")))
        except ValueError as exc:
            out.put(("relay", Feed(None, now_utc(), str(exc))))
        except Exception:
            out.put(("relay", Feed(None, now_utc(), "Network unavailable")))
        wait_for_refresh(stop, refresh, interval, interval if rate_limited else 180)

def model_weather_family(code):
    """WMO code groups for comparison with spoken weather, not cloud amount."""
    if code in (0, 1, 2, 3):
        return "none"
    if code in (45, 48):
        return "freezing fog" if code == 48 else "fog"
    if code in (51, 53, 55):
        return "drizzle"
    if code in (56, 57):
        return "freezing drizzle"
    if code in (61, 63, 65, 80, 81, 82):
        return "rain"
    if code in (66, 67):
        return "freezing rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code in (95, 96, 99):
        return "thunderstorm"
    return None


def relay_weather_family(transcript):
    """Only compare explicitly spoken present weather; silence is unknown.

    A spoken observation cannot establish the exact WMO intensity code.
    Ignore remarks and advisory text and prefer specific phenomena over
    broad matches (e.g. freezing rain, not ordinary rain).
    """
    t = re.split(r"\b(?:REMARKS|ADVISORIES|ADVISORY)\b", transcript.upper(), maxsplit=1)[0]
    if re.search(r"\bNO (?:SIGNIFICANT WEATHER|PRESENT WEATHER|WEATHER PHENOMENA)\b", t):
        return "none"
    # Do not treat a negated phenomenon as a positive report.
    t = re.sub(r"\b(?:NO|WITHOUT)\s+(?:SIGNIFICANT\s+)?(?:FREEZING\s+)?(?:RAIN|DRIZZLE|SNOW|FOG|MIST|THUNDERSTORMS?|HAIL)\b", "", t)
    for family, pattern in (
        ("thunderstorm", r"\bTHUNDERSTORMS?\b"),
        ("freezing rain", r"\bFREEZING RAIN\b"),
        ("freezing drizzle", r"\bFREEZING DRIZZLE\b"),
        ("freezing fog", r"\bFREEZING FOG\b"),
        ("snow", r"\bSNOW\b"),
        ("rain", r"\bRAIN\b"),
        ("drizzle", r"\bDRIZZLE\b"),
        ("fog", r"\b(?:FOG|MIST)\b"),
    ):
        if re.search(pattern, t):
            return family
    return None


def relay_crosscheck(relay, values, category, now):
    """Merge a fresh relay report field by field, retaining model values otherwise."""
    if relay is None:
        return values, "ATIS Relay: not configured", False
    sample = relay.sample
    if sample is None:
        return values, "ATIS Relay: " + relay.status, False
    awos = sample.values
    if not relay_fresh(sample.valid, now) or not relay_fresh(awos.get("cache_time", sample.valid), now):
        return values, "ATIS Relay: report stale", False

    limits = {"temp": 4, "dew": 4, "altimeter": .12, "vis": 4, "ceiling": 3000}
    accepted, rejected = [], []
    has_category = awos.get("ceiling") is not None and awos.get("vis") is not None
    category_conflict = (has_category and category != "UNKNOWN"
                         and flight_category(awos["ceiling"], awos["vis"]) != category)
    blocked = {"vis", "ceiling"} if category == "UNKNOWN" or category_conflict else set()
    if category_conflict:
        rejected.extend(key for key in ("vis", "ceiling") if awos.get(key) is not None)

    for key, limit in limits.items():
        new = awos.get(key)
        if new is None or key in blocked:
            continue
        old = values.get(key)
        cap = (awos["ceiling"] if key == "ceiling" and awos.get("clear_below")
               else awos["vis"] if key == "vis" and awos["vis"] >= 10 else float("inf"))
        if old is not None and abs(min(old, cap) - min(new, cap)) <= limit:
            accepted.append(key)
        else:
            rejected.append(key)

    if not accepted:
        details = "/".join(dict.fromkeys(rejected))
        return values, "ATIS Relay: " + (details + " not used; model retained" if details else "no verified items"), False

    result = values.copy()
    for key in accepted:
        result[key] = awos[key]
    result["relay_clear_below"] = bool(awos.get("clear_below")) and "ceiling" in accepted
    result["relay_used_fields"] = tuple(accepted)
    status = f"ATIS Relay: matched {sample.valid:%H%M}Z (" + "/".join(accepted) + ")"
    if rejected:
        status += "; model retained " + "/".join(dict.fromkeys(rejected))
    return result, status, True

def display_state(rtma, meteo, now):
    r = rtma.sample if fresh(rtma.sample, now) else None
    m = meteo.sample if fresh(meteo.sample, now) else None
    rv, mv = r.values if r else {}, m.values if m else {}
    # Category comes from a single fresh NOAA analysis, not mixed-source data.
    cat = flight_category(rv.get("ceiling"), rv.get("vis"))
    merged = {}
    for key in ("temp", "dew", "wind_dir", "wind_speed", "gust", "vis"):
        if rv.get(key) is not None:
            merged[key] = rv[key]
        elif mv.get(key) is not None:
            merged[key] = mv[key]
        else:
            merged[key] = None
    merged["ceiling"] = rv.get("ceiling")
    # Keep pressure and elevation from the same source.
    a = altimeter(rv.get("pressure"), rv.get("elevation"))
    if a is None:
        a = altimeter(mv.get("pressure"), mv.get("elevation"))
    merged["altimeter"] = a
    merged["cloud"] = mv.get("cloud")
    merged["weather_code"] = mv.get("weather_code")
    merged["is_day"] = mv.get("is_day")
    # Last weather update reflects the aviation analysis when present.
    primary = r if r else m
    last_check = max((t for t in (rtma.checked, meteo.checked) if t), default=None)
    return cat, merged, primary.valid if primary else None, last_check

def printable(x, fmt, unit=""):
    return "--" if x is None else format(x, fmt) + unit

def rounded_reading(value, unit, rounded):
    if value is None:
        return "--"
    if rounded:
        whole = math.floor(abs(value) + .5)
        return str(-whole if value < 0 else whole) + unit
    return printable(value, ".1f", unit)

def fresh_observation(feed, now):
    return (feed is not None and feed.sample is not None and
            -120 <= (now-feed.sample.valid).total_seconds() <= CONFIG["observation_max_age_minutes"]*60)


def preferred_state(rtma, meteo, observed, now):
    if fresh_observation(observed,now):
        sample=observed.sample
        vals=dict(sample.values,is_day=int(sun_elevation(now)>-.833))
        cat=flight_category(vals.get("ceiling"),vals.get("category_vis",vals.get("vis")))
        return cat,vals,sample.valid,observed.checked
    return display_state(rtma,meteo,now)


def local_weather_available(category, values):
    """Use nearby METARs only if local core weather is incomplete or stale."""
    return category != "UNKNOWN" and all(
        values.get(key) is not None
        for key in ("wind_speed", "vis", "ceiling", "temp", "dew", "altimeter", "weather_code")
    )


def fresh_nearby(feed,now):
    if not fresh_observation(feed,now) or not CONFIG["nearby_max_distance_nm"]:
        return False
    values=feed.sample.values
    distance=number(values.get("nearby_distance_nm"),0,CONFIG["nearby_max_distance_nm"])
    return (values.get("nearby_station") not in (None,AIRPORT_ID)
            and distance is not None and fallback_marker(values) is not None)


def needs_nearby(rtma,meteo,observed,now):
    if not CONFIG["nearby_max_distance_nm"] or fresh_observation(observed,now):
        return False
    # Give the local airport's online worker its first chance before
    # downloading a regional fallback, even on startup.
    if observed is not None and observed.checked is None:
        return False
    cat,values,_,_=display_state(rtma,meteo,now)
    return not local_weather_available(cat,values)


def selected_weather(rtma,meteo,now,relay=None,observed=None,nearby=None,demo=False):
    direct=not demo and fresh_observation(observed,now)
    cat,values,updated,checked=preferred_state(rtma,meteo,observed if not demo else None,now)
    relay_line,relay_used="",False
    if not demo:
        for feed in (observed,relay,nearby):
            if feed is not None and feed.checked is not None:
                checked=max((t for t in (checked,feed.checked) if t),default=None)
        if not direct:
            values,relay_line,relay_used=relay_crosscheck(relay,values,cat,now)
            if relay_used:
                updated=max((t for t in (updated,relay.sample.valid) if t),default=None)
            if needs_nearby(rtma,meteo,observed,now) and not local_weather_available(cat,values) and fresh_nearby(nearby,now):
                sample=nearby.sample
                values=dict(sample.values,is_day=int(sun_elevation(now)>-.833))
                cat=flight_category(values.get("ceiling"),values.get("category_vis",values.get("vis")))
                updated,relay_used,direct=sample.valid,False,True
                relay_line="ATIS Relay: not used; nearby METAR fallback"
    return cat,values,updated,checked,relay_line,relay_used,direct


def fetch_nearby():
    stamp,values=OBSERVATIONS.fetch_nearest_observation(CONFIG,now_utc())
    return Sample(stamp,values)


def nearby_worker(out, stop, needed, refresh):
    """Poll only during a local outage; keep an explicitly age-limited cache."""
    sample = None
    next_poll = earliest = 0.0
    while not stop.is_set():
        if not needed.is_set():
            refresh.clear()
            stop.wait(1)
            continue
        tick = time.monotonic()
        if tick < next_poll and not (refresh.is_set() and tick >= earliest):
            stop.wait(1)
            continue
        refresh.clear()
        delay = NEARBY_CHECK_SECONDS
        try:
            new = fetch_nearby()
            if sample is None or new.valid >= sample.valid or new.values["nearby_station"] != sample.values["nearby_station"]:
                sample = new
            status = "OK"
        except urllib.error.HTTPError as exc:
            status = f"HTTP {exc.code}; retrying"
            if exc.code == 429:
                try:
                    delay = max(delay, int(exc.headers.get("Retry-After", "300")))
                except (TypeError, ValueError):
                    pass
        except (OSError, ValueError):
            status = "No fresh nearby METAR"
        out.put(("nearby", Feed(sample, now_utc(), status)))
        next_poll = time.monotonic() + delay
        earliest = time.monotonic() + (delay if delay > NEARBY_CHECK_SECONDS or status.startswith("HTTP 429") else NEARBY_MIN_REFRESH_SECONDS)


def online_worker(out,stop,refresh=None):
    sample=None
    failures=0
    while not stop.is_set():
        try:
            stamp,values=OBSERVATIONS.fetch_observation(CONFIG,now_utc())
            if sample is None or stamp>=sample.valid:
                sample=Sample(stamp,values)
            failures=0
            out.put(("observed",Feed(sample,now_utc(),"OK")))
        except Exception:
            failures+=1
            out.put(("observed",Feed(sample,now_utc(),"No fresh airport report")))
        delay=min(600,120*2**min(failures,3)) if failures else 120
        wait_for_refresh(stop,refresh,delay,delay)


def report(rtma, meteo, now, demo=False, rounded=True, relay=None, repo_updated=None, internet=None, observed=None, nearby=None, selected=None):
    cat,v,updated,checked,relay_line,relay_used,direct=(
        selected if selected is not None else selected_weather(rtma,meteo,now,relay,observed,nearby,demo))
    station=v.get("nearby_station")
    d, sp, g = v["wind_dir"], v["wind_speed"], v["gust"]
    if sp is None:
        wind = "--"
    elif sp < 0.5:
        wind = "Calm"
    else:
        direction = "VRB" if direct and d is None else "---" if d is None else f"{round(d) % 360 or 360:03d}°"
        wind = f"{direction} @ {sp:.0f} knots"
        if g is not None and g >= MIN_GUST_SPEED_KT and g >= sp + 1:
            wind += f" G{g:.0f}"
    code = v["weather_code"]
    weather = WEATHER_CODES.get(int(code), "Unknown") if code is not None else "--"
    c = v["ceiling"]
    # A high ceiling alone does not establish the absence of scattered clouds.
    # Only use the clear wording if the independent cloud estimate agrees.
    if c is None:
        ceiling = "--"
    elif direct and v.get("no_ceiling"):
        ceiling = "No ceiling reported"
    elif v.get("relay_clear_below"):
        ceiling = f"Clear below {c:,.0f}"
    else:
        ceiling = f"{c:,.0f} ft AGL"
    visibility=rounded_reading(v["vis"]," SM",rounded)
    if direct and v.get("visibility_prefix") and v["vis"] is not None:
        visibility=v["visibility_prefix"]+f"{v['vis']:.3g} SM"
    # AWOS-style order, with supplementary cloud-cover percentage alongside sky.
    relay_fields = set(v.get("relay_used_fields", ()))
    def source_mark(field, label):
        return label + ("*" if relay_used and field not in relay_fields else "")
    rows = [
        (source_mark("wind_speed", "WIND"), wind),
        (source_mark("vis", "VISIBILITY"), visibility),
        (source_mark("weather_code", "PRESENT WEATHER"), weather),
        (source_mark("ceiling", "CEILING" if "ceiling" in relay_fields or direct else "CEILING (EST.)"), ceiling),
        (source_mark("cloud", "CLOUD COVER (EST.)" if direct else "CLOUD COVER"), printable(v["cloud"], ".0f", "%")),
        (source_mark("temp", "TEMPERATURE"), rounded_reading(v["temp"], "°C", rounded)),
        (source_mark("dew", "DEW POINT"), rounded_reading(v["dew"], "°C", rounded)),
        (source_mark("altimeter", "ALTIMETER" if "altimeter" in relay_fields or direct else "ALTIMETER (EST.)"), printable(v["altimeter"], ".2f", " inHg")),
    ]
    body = "\n".join(f"{label:<18} {value}" for label, value in rows)
    if updated is None:
        age_line = "Weather last updated: unavailable"
    else:
        age_line = f"Weather last updated: {age(updated, now)}"
    footer = [
        age_line,
        f"API last checked:     {age(checked, now)}",
        f"NOAA valid: {age(rtma.sample.valid, now) if rtma.sample else 'unavailable'}",
        f"Open-Meteo valid: {age(meteo.sample.valid, now) if meteo.sample else 'unavailable'}",
    ]
    footer.append(repo_update_label(repo_updated))
    footer.append("Internet: " + (internet.status if internet else ("Demo" if demo else "Checking...")))
    if demo:
        footer.append("DEMO - simulated weather")
    elif station:
        footer.append(f"{station} METAR {updated:%H%M}Z · {v['nearby_distance_nm']:.1f} NM away")
        if nearby is not None and nearby.status!="OK":
            footer.append("Nearby METAR: cached observation")
    elif cat == "UNKNOWN":
        footer.append("Category unavailable / stale")
    elif rtma.status != "OK" and not direct:
        footer.append("NOAA connection issue; cached data")
    if meteo.status != "OK" and not demo:
        footer.append("Open-Meteo: " + meteo.status)
    if rtma.status != "OK" and cat == "UNKNOWN" and not demo:
        footer.append("NOAA: " + rtma.status)
    footer.append("NOAA Aviation Weather Center / METAR" if station else "NOAA RTMA / Open-Meteo (CC BY 4.0)")
    if observed is not None and not demo:
        footer.append((v["source"]+" · "+updated.strftime("%H:%MZ")) if direct and not station else
                      "Local AWOS/METAR: stale or unavailable" if observed.sample else "Local AWOS/METAR: "+observed.status)
    if not demo and not direct and needs_nearby(rtma,meteo,observed,now) and nearby is not None:
        footer.append("Nearby METAR: "+(nearby.status if nearby.status!="OK" else "unavailable / stale"))
    if relay_line:
        footer.append(relay_line)
    footer.append("Wind direction referenced to true north")
    if relay_used and any("*" in label for label, _ in rows):
        footer.append("* Not from ATIS relay; from model/other observation")
    footer.append(f"FLIGHT CATEGORY AT {station}, NOT {AIRPORT_ID}" if station else
                  "AIRPORT OBSERVATION · VERIFY OFFICIAL BRIEFING" if direct else
                  "RELAY + MODEL - NOT AN OFFICIAL METAR" if relay_used else "ESTIMATES - NOT AN OFFICIAL METAR")
    return cat, body, "\n".join(footer)

def demo_feeds(category, now):
    ceiling, vis = {
        "VFR": (5500, 10), "MVFR": (2000, 4), "IFR": (800, 2),
        "LIFR": (300, 0.5), "UNKNOWN": (None, None),
    }[category]
    r = Feed(Sample(now - dt.timedelta(minutes=22), {
        "temp": 18.0, "dew": 10.0, "wind_dir": 280.0, "wind_speed": 12.0,
        "gust": 18.0, "pressure": 99600.0, "elevation": AIRPORT_ELEVATION_M,
        "vis": vis, "ceiling": ceiling,
    }), now, "OK")
    m = Feed(Sample(now - dt.timedelta(minutes=3), {
        "weather_code": {"VFR": 0, "MVFR": 3, "IFR": 63, "LIFR": 45, "UNKNOWN": None}[category],
        "cloud": {"VFR": 4, "MVFR": 95, "IFR": 100, "LIFR": 100, "UNKNOWN": None}[category],
        "is_day": 1, "vis": 10,
    }), now, "OK")
    return r, m

def initial_window_size(screen_width, screen_height):
    """Size the first window to the connected desktop, while leaving resize room."""
    w = max(320, int(screen_width * 0.94))
    h = max(320, int(screen_height * 0.88))
    return min(w, screen_width), min(h, screen_height)


def current_weather_label(code):
    """Simplify the caption only; retain the original weather codes and icons."""
    label = WEATHER_CODES.get(int(code), "Weather unavailable") if code is not None else "Weather unavailable"
    return label.replace("drizzle", "rain").replace("Drizzle", "Rain")


def weather_icon_kind(code):
    """WMO weather interpretation codes used by Open-Meteo."""
    if code is None:
        return "unknown"
    code = int(code)
    if code == 0:
        return "clear"
    if code in (1, 2):
        return "partly"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if code in (51, 53, 55):
        return "drizzle"
    if code in (56, 57, 66, 67):
        return "freezing"
    if code in (61, 63, 65, 80, 81, 82):
        return "rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code in (95, 96, 99):
        return "thunder"
    return "unknown"


def draw_weather_icon(canvas, center_x, center_y, size, code, is_day, dark, background, foreground, brightness=1.0):
    """Draw a sharp, full-color vector weather icon without image dependencies.

    Coordinates are normalized to a 100x100 icon; it scales at any resolution.
    All marks share a canvas tag, so subsequent weather changes replace the icon.
    """
    canvas = DimDrawing(canvas,brightness)
    tag = "current-weather-icon"
    canvas.delete(tag)
    scale = size / 100
    x0, y0 = center_x - size / 2, center_y - size / 2
    cloud_front = "#F5F9FC" if not dark else "#E4EDF4"
    cloud_back = "#829BAF" if not dark else "#8AA5BA"
    storm_cloud = "#8295A7" if not dark else "#B3C4D2"
    sun_color = "#FFB723" if not dark else "#FFD15C"
    sun_ray = "#E59816" if not dark else "#FFCD58"
    moon_color = "#F4E5B5" if dark else "#FFF1BC"
    water = "#2576C9" if not dark else "#59B4FF"
    snow = "#287AA3" if not dark else "#B6EDFF"
    bolt = "#F3AE13" if not dark else "#FFCF4C"
    fog_color = "#627D8D" if not dark else "#B9CFDD"

    def xy(points):
        return tuple(v for px, py in points for v in (x0 + px * scale, y0 + py * scale))

    def ellipse(x, y, w, h, fill, outline="", stroke=0):
        canvas.create_oval(*xy(((x, y), (x + w, y + h))), fill=fill,
                           outline=outline, width=max(1, stroke * scale) if outline else 0, tags=(tag,))

    def polygon(points, color):
        canvas.create_polygon(*xy(points), fill=color, outline="", tags=(tag,))

    def line(points, color, thickness):
        canvas.create_line(*xy(points), fill=color, width=max(1, thickness * scale),
                           capstyle="round", joinstyle="round", tags=(tag,))

    def sun(cx, cy, radius):
        for angle in range(0, 360, 45):
            a = math.radians(angle)
            line(((cx + (radius + 5) * math.cos(a), cy + (radius + 5) * math.sin(a)),
                  (cx + (radius + 13) * math.cos(a), cy + (radius + 13) * math.sin(a))), sun_ray, 3.3)
        ellipse(cx - radius, cy - radius, radius * 2, radius * 2, sun_color)

    def moon(cx, cy, radius):
        ellipse(cx - radius, cy - radius, radius * 2, radius * 2, moon_color)
        # Negative-space crescent: its cutout matches the current category background.
        ellipse(cx - radius + radius * .62, cy - radius - radius * .36,
                radius * 1.88, radius * 1.88, background)
        for sx, sy, length in ((cx + radius + 8, cy - radius + 1, 3.7),
                               (cx + radius + 1, cy - radius - 8, 2.8)):
            line(((sx - length, sy), (sx + length, sy)), moon_color, 1.8)
            line(((sx, sy - length), (sx, sy + length)), moon_color, 1.8)

    def cloud(cx, cy, width, color):
        # Rounded cloud silhouette constructed from overlapping circles.
        def part(a, b, c, d):
            ellipse(cx + a * width, cy + b * width, c * width, d * width, color)
        part(-.48, -.02, .49, .37)
        part(-.27, -.24, .55, .56)
        part(.05, -.13, .45, .45)
        part(-.48, .14, .96, .25)
        polygon(((cx - .34 * width, cy + .15 * width),
                 (cx + .34 * width, cy + .15 * width),
                 (cx + .34 * width, cy + .34 * width),
                 (cx - .34 * width, cy + .34 * width)), color)

    def snowflake(cx, cy, radius, color):
        for a in (0, 60, 120):
            r = math.radians(a)
            line(((cx - radius * math.cos(r), cy - radius * math.sin(r)),
                  (cx + radius * math.cos(r), cy + radius * math.sin(r))), color, 2.5)

    kind = weather_icon_kind(code)
    if kind == "clear":
        if is_day == 0:
            moon(46, 50, 26)
        else:
            sun(50, 50, 24)
    elif kind == "partly":
        if is_day == 0:
            moon(36, 33, 16)
        else:
            sun(35, 33, 15)
        cloud(56, 51, 76, cloud_back)
        cloud(56, 54, 74, cloud_front)
    elif kind == "cloudy":
        cloud(63, 37, 61, cloud_back)
        cloud(45, 55, 82, cloud_front)
    elif kind == "fog":
        cloud(50, 32, 77, cloud_front)
        for i, (a, b) in enumerate(((15, 86), (24, 77), (13, 88))):
            line(((a, 63 + i * 10), (b, 63 + i * 10)), fog_color, 4)
        if code == 48:
            snowflake(83, 49, 5, snow)
    elif kind in ("drizzle", "rain", "freezing", "snow", "thunder"):
        cloud(60, 28, 62, cloud_back)
        cloud(44, 40, 78, storm_cloud)
        cloud(44, 43, 76, cloud_front if kind not in ("thunder",) else storm_cloud)
        if kind == "drizzle":
            for px, py in ((28, 73), (48, 79), (68, 73)):
                line(((px, py), (px - 3, py + 6)), water, 3.2)
        elif kind == "rain":
            for px, py in ((29, 72), (51, 75), (73, 72)):
                line(((px, py), (px - 7, py + 15)), water, 4.5)
        elif kind == "freezing":
            for px, py in ((30, 71), (65, 71)):
                line(((px, py), (px - 5, py + 9)), water, 3.5)
            snowflake(48, 87, 6.5, snow)
        elif kind == "snow":
            for px, py in ((27, 78), (50, 86), (73, 78)):
                snowflake(px, py, 6.5, snow)
        elif kind == "thunder":
            polygon(((52, 58), (35, 79), (48, 79), (41, 95),
                     (69, 70), (55, 70), (62, 58)), bolt)
            line(((26, 70), (20, 82)), water, 3.7)
            line(((78, 71), (72, 84)), water, 3.7)
            if code in (96, 99):
                ellipse(76, 89, 5, 5, snow)
    else:
        ellipse(20, 20, 60, 60, "", foreground, 3.3)
        canvas.create_text(center_x, center_y, text="?", fill=foreground,
                           font=("DejaVu Sans", -max(9, int(size * .45)), "bold"), tags=(tag,))


def draw_lightning_wheel(canvas, cx, cy, diameter, counts, dark, foreground, brightness=1.0):
    """Original 24-sector display: eight directions, three approximate ranges.

    The weather icon fits in the central cutout. No data, zero and positive
    detections are deliberately visually distinct.
    """
    canvas = DimDrawing(canvas, brightness)
    tag = "lightning-wheel"
    canvas.delete(tag)
    r = diameter / 2
    inner = r * .37
    edges = (inner, r*.58, r*.79, r)
    quiet = "#526574" if dark else "#C0CCD1"
    unavailable = "#3E4D58" if dark else "#D2D9DB"
    amber = "#EAA24B" if dark else "#E7A04B"
    active_text = "#261A0B"
    dim_text = "#CFDBE1" if dark else "#40545D"
    # Build annular sectors with a two-degree gap and a small radial gutter.
    # Polar bearings start at geographic north and increase clockwise.
    def point(radius, bearing):
        a = math.radians(bearing)
        return (cx + radius*math.sin(a), cy - radius*math.cos(a))

    for band in range(3):
        lo,hi = edges[band]+r*.006, edges[band+1]-r*.006
        for direction,name in enumerate(LIGHTNING_DIRECTIONS):
            angle = direction*45
            angles = [angle-21.5+i*43/20 for i in range(21)]
            polygon = [point(hi,a) for a in angles] + [point(lo,a) for a in reversed(angles)]
            value = counts[band*8+direction]
            fill = unavailable if value is None else amber if value else quiet
            canvas.create_polygon(*(v for p in polygon for v in p), fill=fill, outline="", tags=tag)
            x,y = point((lo+hi)/2,angle)
            if diameter >= 115:
                txt = "—" if value is None else "99+" if value>99 else str(value)
                canvas.create_text(x,y,text=txt,fill=active_text if value else dim_text,
                                   font=("DejaVu Sans Mono",-max(6,int(diameter*.037)),"bold" if value else "normal"),
                                   tags=tag)
    for direction,name in enumerate(LIGHTNING_DIRECTIONS):
        x,y = point(r*1.085,direction*45)
        canvas.create_text(x,y,text=name,fill=foreground,
                           font=("DejaVu Sans Mono",-max(6,int(diameter*.041)),"bold"),tags=tag)
    canvas.create_oval(cx-inner,cy-inner,cx+inner,cy+inner,outline=quiet,
                       width=max(1,diameter*.003),tags=tag)


# A 24-pixel northwest-facing airplane: white silhouette, dark outline,
# transparent elsewhere. Native X11 cursor hotspot is the tip of the nose.
PLANE_CURSOR_ART = (
    "........................",
    "........................",
    "........................",
    "...+++++................",
    "...+###++...............",
    "...+####++..............",
    "...+#####++.....+++++...",
    "...++#####+++++++###++..",
    "....++#####+#########+..",
    ".....++############+++..",
    "......++##########++....",
    ".......++#######+++.....",
    ".......+#######++.......",
    ".......+########++......",
    ".......+#########++++++.",
    ".......+####+#########+.",
    "......++###+++#######++.",
    "......+####+.++#####++..",
    "......+###++..+###+++...",
    "......+##++...+###+.....",
    "......++#+....+##++.....",
    ".......+++....+#++......",
    "..............+++.......",
    "........................",
)


def plane_cursor_bits(mask=False):
    """XBM packs each eight-pixel group least significant bit first."""
    marks = "#+" if mask else "#"
    return bytes(sum((1 << bit) for bit, pixel in enumerate(row[x:x+8])
                     if pixel in marks)
                 for row in PLANE_CURSOR_ART for x in range(0, 24, 8))


def write_plane_cursor(folder):
    paths = []
    for name, mask in (("plane", False), ("plane_mask", True)):
        path = Path(folder) / (name + ".xbm")
        bits = plane_cursor_bits(mask)
        encoded = ",\n  ".join(", ".join(f"0x{b:02x}" for b in bits[i:i+12])
                               for i in range(0, len(bits), 12))
        path.write_text(f"#define {name}_width 24\n#define {name}_height 24\n"
                        f"#define {name}_x_hot 4\n#define {name}_y_hot 4\n"
                        f"static unsigned char {name}_bits[] = {{\n  {encoded}\n}};\n",
                        encoding="ascii")
        paths.append(path)
    return paths


def load_plane_cursor(root, tk):
    """Use a real X11/Xwayland cursor, not a drawing that intercepts clicks."""
    folder = None
    try:
        folder = tempfile.TemporaryDirectory(prefix="piwos-cursor-")
        source, mask = write_plane_cursor(folder.name)
        spec = root.tk.call("list", "@" + str(source), str(mask), "white", "black")
        root.configure(cursor=spec)  # Validate against the active Tk display.
        return folder, spec
    except (OSError, tk.TclError) as exc:
        if folder is not None:
            folder.cleanup()
        print("PIWOS: airplane cursor unavailable; using default:", exc, flush=True)
        return None, None


def install_cursor_idle(root, canvas, *buttons, custom_cursor=None):
    """Hide only PIWOS's cursor after ten seconds without mouse activity."""
    widgets = [(root, "arrow"), (canvas, "arrow")] + [(b, "hand2") for b in buttons]
    if custom_cursor is not None:
        widgets = [(widget, custom_cursor) for widget, _ in widgets]
    timer = None
    hidden = None
    last_pointer = root.winfo_pointerxy()

    def set_hidden(value):
        nonlocal hidden
        if hidden == value:
            return
        for widget, normal_cursor in widgets:
            widget.configure(cursor="none" if value else normal_cursor)
        hidden = value

    def hide():
        nonlocal timer, last_pointer
        timer = None
        last_pointer = root.winfo_pointerxy()
        set_hidden(True)

    def activity(_event=None):
        nonlocal timer, last_pointer
        last_pointer = root.winfo_pointerxy()
        set_hidden(False)
        if timer is not None:
            root.after_cancel(timer)
        timer = root.after(10_000, hide)

    def movement(_event=None):
        # Mapping/unmapping the radar canvas (or menu) generates Enter
        # events under a stationary pointer. Some window systems can also
        # generate Motion events when the window hierarchy changes. Only
        # wake the cursor on a real change in screen pointer position.
        if root.winfo_pointerxy() != last_pointer:
            activity()

    # The toplevel's bind tag also receives events from its child widgets.
    # A click is intentional interaction even without pointer movement.
    for event in ("<Motion>", "<Enter>"):
        root.bind(event, movement, add="+")
    root.bind("<ButtonPress>", activity, add="+")
    activity()

def appearance_preview(cat, body, footer, relay_active, category_test="AUTO", relay_test=False):
    """Only change presentation strings; never fabricate data or change feed state."""
    category_preview = category_test != "AUTO"
    if category_preview:
        cat = category_test
    if relay_test:
        body = body.replace(" (EST.)", "")
    if category_preview or relay_test:
        footer += "\nTEST PREVIEW — appearance only; live weather not changed"
    suffix = " | RELAY CACHED (TEST)" if relay_test else " | RELAY CACHED" if relay_active else " | RELAY NOT IN USE"
    if category_preview:
        suffix += " | CATEGORY TEST"
    return cat, body, footer, suffix


CREDITS_TEXT = "By Fern\nDedicated to Beck, Rachel,\nand Malcom 1923 - 2023\nBlue Skies and Tailwinds"


def menu_entries(theme, page="main", refreshing=False):
    """Menu contents are independent of weather and map data."""
    if page == "categories":
        return [("Back", "back")] + [
            (("✓ " if theme["test_category"] == choice else "   ") +
             ("Auto (live)" if choice == "AUTO" else choice), "category:" + choice)
            for choice in ("AUTO", "VFR", "MVFR", "IFR", "LIFR", "UNKNOWN")]
    if page == "delay":
        return [
            ("Back", "back"),
            (f"Current delay: {theme['page_seconds']} seconds", "delay:noop"),
            ("-5 seconds", "delay:-5"), ("-1 second", "delay:-1"),
            ("+1 second", "delay:1"), ("+5 seconds", "delay:5"),
            (f"Reset to {PAGE_SECONDS} seconds", "delay:reset"),
        ]
    if page == "local_altitude":
        limit=theme.get("local_ceiling_ft",LOCAL_TRAFFIC_CEILING_FT)
        return [
            ("Back", "back"),
            (f"Show local traffic below {limit:,} ft", "local_alt:noop"),
            ("-5,000 ft", "local_alt:-5000"), ("-1,000 ft", "local_alt:-1000"),
            ("+1,000 ft", "local_alt:1000"), ("+5,000 ft", "local_alt:5000"),
            (f"Reset to {LOCAL_TRAFFIC_CEILING_FT:,} ft", "local_alt:reset"),
        ]
    if page == "dimming":
        d = theme["dimming"]
        return [
            ("Back", "back"),
            ("Night dimming: " + ("ON" if d["enabled"] else "OFF"), "dim:toggle"),
            (f"Start: {local_time_label(d['start'])} ›", "dim_start"),
            (f"End: {local_time_label(d['end'])} ›", "dim_end"),
            (f"Dim by: {d['percent']}% (0–90%)", "dim:noop"),
            ("0%                      90%", "dim:slider"),
            ("Reset night settings", "dim:reset"),
        ]
    if page in ("dim_start","dim_end"):
        field = page[4:]
        return [
            ("Back", "dimming"),
            (f"{field.capitalize()}: {local_time_label(theme['dimming'][field])} local", "dim:noop"),
            ("-1 hour", "dim:-60"), ("-15 minutes", "dim:-15"), ("-1 minute", "dim:-1"),
            ("+1 minute", "dim:1"), ("+15 minutes", "dim:15"), ("+1 hour", "dim:60"),
        ]
    return [
        ("Simple Mode", "simple"),
        ("Switch to light mode" if theme["dark"] else "Switch to dark mode", "theme"),
        ("Rounding: " + ("ON" if theme["rounded"] else "OFF"), "rounding"),
        ("Refresh requested" if refreshing else "Refresh weather / aircraft", "refresh"),
        (git_update_menu_label(theme), "repo_sync"),
        ("ATIS relay text: " + ("ON" if theme.get("relay_transcript",False) else "OFF"), "relay_transcript"),
        ("Mini Map: " + ("ON" if theme["mini"] else "OFF"), "mini"),
        ("KML place labels: " + ("ON" if theme["landmark_labels"] else "OFF"), "landmark_labels"),
        (f"Local traffic altitude: {theme.get('local_ceiling_ft',LOCAL_TRAFFIC_CEILING_FT):,} ft ›", "local_altitude"),
        (f"Page switch delay: {theme['page_seconds']}s ›", "delay"),
        ("Night dimming: " + (f"{theme['dimming']['percent']}%" if theme["dimming"]["enabled"] else "OFF") + " ›", "dimming"),
        ("Test flight category: " + theme["test_category"] + " ›", "categories"),
        ("Test ATIS Relay appearance: " + ("ON" if theme["test_relay"] else "OFF"), "relay"),
        ("Test lightning wheel: " + ("ON" if theme["test_lightning"] else "OFF"), "lightning_test"),
        *([CHRISTMAS_MODE.menu_entry(theme.get("christmas",False))] if CHRISTMAS_MODE else []),
        ("Credits", "credits"),
        ("Quit PIWOS", "quit"),
    ]


def draw_simple_weather(canvas, w, h, pad, top, cat, body, bg, fg, dark,
                        category_font, body_font, preview_font, preview="", brightness=1.0, heading=""):
    """Edge-to-edge category background and a centered, readable weather block."""
    canvas = DimDrawing(canvas,brightness)
    tag = "simple-weather"
    canvas.delete(tag)
    canvas.create_rectangle(0, 0, w, h, fill=bg, outline="", tags=tag)
    lines = body.splitlines()
    available_w = max(1, w - 2*pad)
    available_h = max(1, h - top - pad)
    for size in range(min(130, max(6, int(available_h/9))), 3, -1):
        body_font.configure(size=-size)
        category_font.configure(size=-max(6, round(size*2.6)))
        preview_font.configure(size=-max(6, round(size*.55)))
        body_h = body_font.metrics("linespace")*len(lines)
        category_h = category_font.metrics("linespace")
        category_w = category_font.measure(cat)
        dot = max(6, round(category_h*.31)) if dark else 0
        dot_gap = max(5, round(dot*.65)) if dark else 0
        body_w = max(body_font.measure(line) for line in lines)
        gap = max(5, round(size*.5))
        preview_h = preview_font.metrics("linespace") + gap//2 if preview else 0
        heading_h = body_font.metrics("linespace")+gap if heading else 0
        total_h = category_h+gap+body_h+preview_h+heading_h
        if max(category_w+dot+dot_gap, body_w,
               preview_font.measure(preview) if preview else 0,
               body_font.measure(heading) if heading else 0) <= available_w and total_h <= available_h:
            break
    y = top + max(0, (available_h-total_h)/2)
    if heading:
        canvas.create_text(w/2,y,text=heading,anchor="n",font=body_font,fill=fg,tags=tag)
        y+=heading_h
    x = (w-category_w-dot-dot_gap)/2
    if dark:
        cy = y+category_h/2
        canvas.create_oval(x, cy-dot/2, x+dot, cy+dot/2, fill=CATEGORY_DOTS[cat],
                           outline="", tags=tag)
        x += dot+dot_gap
    canvas.create_text(x, y, text=cat, anchor="nw", font=category_font,
                       fill=fg, tags=tag)
    y += category_h+gap
    canvas.create_text((w-body_w)/2, y, text=body, anchor="nw",
                       justify="left", font=body_font, fill=fg, tags=tag)
    if preview:
        canvas.create_text(w/2, y+body_h+gap//2, text=preview, anchor="n",
                           font=preview_font, fill=fg, tags=tag)


def menu_layout(w, h, pad, top, font, labels):
    """Fit a dropdown *inside* the application, including tiny windows.

    Native Tk popup positioning can be ignored by Xwayland. This menu is
    a child widget, anchored to the right edge rather than a new window.
    """
    margin = min(pad, max(1, min(w, h)//10))
    max_w = max(1, w - 2*margin)
    max_h = max(1, h - min(top, h-1) - margin)
    fs = max(7, min(22, round(min(w, h)/55)))
    for size in range(fs, 5, -1):
        font.configure(size=-size)
        desired_w = max(font.measure(label) for label in labels) + 22
        row_h = font.metrics("linespace") + max(5, size//2)
        if desired_w <= max_w and row_h*len(labels)+2 <= max_h:
            break
    width = min(max_w, desired_w)
    height = min(max_h, row_h*len(labels)+2)
    y = max(margin, min(top, h-height-margin))
    return w-margin, y, width, height


def diagnostic_footer_positions(bottom, line_height, left_count, right_count, transcript_reserve=0):
    """Return independent bottom anchors and the highest occupied y coordinate."""
    left_bottom = bottom-transcript_reserve
    right_bottom = bottom
    top = min(left_bottom-left_count*line_height,
              right_bottom-right_count*line_height if right_count else bottom)
    return left_bottom,right_bottom,top


def launch_gui(demo=None, dark=True, fullscreen=False):
    import tkinter as tk
    import tkinter.font as tkfont
    root = tk.Tk()
    root.title("PIWOS | "+AIRPORT_ID)
    screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
    win_w, win_h = initial_window_size(screen_w, screen_h)
    root.geometry(f"{win_w}x{win_h}+{max(0, (screen_w - win_w) // 2)}+{max(0, (screen_h - win_h) // 2)}")
    root.minsize(min(screen_w, 320), min(screen_h, 320))
    repo_dir=Path(__file__).resolve().parent
    # Only trust the live mailbox when this GUI belongs to a launcher.
    update_dir = (Path(os.environ["PIWOS_UPDATE_DIR"])
                  if os.environ.get("PIWOS_UPDATE_DIR") and launcher_parent(repo_dir) else None)
    git_error_until=0
    theme = {"dark": dark, "rounded": True, "mini": False, "test_category": "AUTO", "test_relay": False,
             "test_lightning": False, "simple": False, "page_seconds": load_page_delay(), "dimming": load_dimming(),
             "christmas": bool(CHRISTMAS_MODE and CHRISTMAS_MODE.load_enabled()),
             "landmark_labels": load_landmark_labels(),
             "local_ceiling_ft": load_local_traffic_ceiling(),
             "git_status": "demo" if demo else git_update_status(update_dir),
             "git_checked": "" if demo else git_check_stamp(update_dir),
             "relay_transcript": load_relay_transcript_visibility()}
    initial_bg, initial_fg, _, _ = palette_for("UNKNOWN", theme["dark"])
    root.configure(bg=initial_bg)
    canvas = tk.Canvas(root, bg=initial_bg, borderwidth=0, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    # Two independently rendered sibling canvases. Swap their stacking
    # only once when changing pages; controls remain above both.
    map_canvas = tk.Canvas(root, borderwidth=0, highlightthickness=0)

    title_font = tkfont.Font(family="DejaVu Sans Mono", size=-22, weight="bold")
    category_font = tkfont.Font(family="DejaVu Sans Mono", size=-35, weight="bold")
    body_font = tkfont.Font(family="DejaVu Sans Mono", size=-19)
    footer_font = tkfont.Font(family="DejaVu Sans Mono", size=-11)
    transcript_font = tkfont.Font(family="DejaVu Sans Mono",size=-11)
    daylight_label_font = tkfont.Font(family="DejaVu Sans", size=-9, weight="bold")
    daylight_time_font = tkfont.Font(family="DejaVu Sans Mono", size=-12)
    toggle_font = tkfont.Font(family="DejaVu Sans Mono", size=-13, weight="bold")
    condition_font = tkfont.Font(family="DejaVu Sans Mono", size=-22, weight="bold")
    icon_caption_font = tkfont.Font(family="DejaVu Sans Mono", size=-11, weight="bold")
    menu_button = tk.Button(
        root, text="MENU ▾", font=toggle_font, relief="flat", borderwidth=0,
        highlightthickness=1, padx=10, pady=4, cursor="hand2", takefocus=True
    )
    menu_font = tkfont.Font(family="DejaVu Sans Mono", size=-13, weight="bold")
    menu_panel = tk.Frame(root, borderwidth=1, relief="solid", highlightthickness=0)
    simple_category_font = tkfont.Font(family="DejaVu Sans Mono", size=-72, weight="bold")
    simple_body_font = tkfont.Font(family="DejaVu Sans Mono", size=-28)
    simple_preview_font = tkfont.Font(family="DejaVu Sans Mono", size=-12)
    menu_buttons = [
        tk.Button(menu_panel, font=menu_font, anchor="w", relief="flat",
                  borderwidth=0, highlightthickness=0, padx=10, pady=0, cursor="hand2")
        for _ in range(len(menu_entries(theme)))
    ]
    dim_value = tk.IntVar(root, value=theme["dimming"]["percent"])
    dim_slider = tk.Scale(menu_panel, from_=0, to=90, orient="horizontal",
                          resolution=1, variable=dim_value, showvalue=False,
                          borderwidth=0, highlightthickness=0, relief="flat",
                          cursor="hand2", takefocus=True)
    dim_save_job = None
    menu_state = {"open": False, "page": "main", "refresh_until": 0}

    def text_item(font, anchor="nw", justify="left"):
        return canvas.create_text(0, 0, anchor=anchor, fill=initial_fg, font=font, justify=justify)

    clock_node = text_item(body_font)
    heading_node = text_item(title_font, justify="center")
    category_node = text_item(category_font)
    body_node = text_item(body_font)
    category_dot = canvas.create_oval(0, 0, 0, 0, outline="", state="hidden")
    footer_first = text_item(footer_font, anchor="sw")
    footer_second = text_item(footer_font, anchor="sw")
    transcript_node = text_item(transcript_font, anchor="sw")
    icon_caption = text_item(icon_caption_font, "n", "center")
    icon_label = text_item(condition_font, "n", "center")
    lightning_font = tkfont.Font(family="DejaVu Sans Mono", size=-11)
    lightning_status_node = text_item(lightning_font, "n", "center")
    lightning_ranges_node = text_item(lightning_font, "n", "center")
    icon_cache = [None]
    wheel_cache = [None]
    logo_node = canvas.create_image(0, 0, anchor="nw", state="hidden")
    logo_cache = [None, None]  # Retain the Tk PhotoImage for the canvas item.
    try:
        logo_source = tk.PhotoImage(file=str(LOGO_FILE))
    except tk.TclError as exc:
        logo_source = None
        print("PIWOS: could not load logo.png:", exc, flush=True)

    events = queue.Queue()
    stop = threading.Event()
    aircraft_map = AircraftMap(map_canvas, tk, stop, canvas)
    nearby_needed=threading.Event()
    feeds = {"observed":Feed(), "nearby":Feed(), "rtma": Feed(), "meteo": Feed(), "relay": None, "internet": None, "adsb": Feed(), "local_adsb": Feed(), "destinations":None, "relay_transcript": Feed(), "lightning": Feed(), "rain_radar": Feed()}
    destination_inbox = None
    ground_times = {}
    cycle_start = None
    refresh_events = {name: threading.Event() for name in feeds}
    repo_updated = repo_update_time()
    if demo:
        feeds["rtma"], feeds["meteo"] = demo_feeds(demo, now_utc())
    else:
        threading.Thread(target=online_worker,args=(events,stop,refresh_events["observed"]),daemon=True).start()
        if CONFIG["nearby_max_distance_nm"]:
            threading.Thread(target=nearby_worker,args=(events,stop,nearby_needed,refresh_events["nearby"]),daemon=True).start()
        threading.Thread(target=adsb_worker, args=(events, stop, refresh_events["adsb"]), daemon=True).start()
        threading.Thread(target=adsb_worker,args=(events,stop,refresh_events["local_adsb"],
                                                 lambda: aircraft_map.local_radius),daemon=True).start()
        threading.Thread(target=meteo_worker, args=(events, stop, refresh_events["meteo"]), daemon=True).start()
        if CONFIG["us_regional_feeds"]:
            threading.Thread(target=rtma_worker, args=(events, stop, refresh_events["rtma"]), daemon=True).start()
        else:
            feeds["rtma"]=Feed(None,now_utc(),"Outside supported regional coverage")
        threading.Thread(target=internet_worker, args=(events, stop, refresh_events["internet"]), daemon=True).start()
        if CONFIG["us_regional_feeds"]:
            threading.Thread(target=lightning_worker, args=(events, stop, refresh_events["lightning"]), daemon=True).start()
        else:
            feeds["lightning"]=Feed(None,now_utc(),"Outside supported regional coverage")
        if CONFIG["us_regional_feeds"] and CONFIG["precipitation_radar"]:
            threading.Thread(target=rain_radar_worker, args=(events, stop, refresh_events["rain_radar"]), daemon=True).start()
        else:
            feeds["rain_radar"]=Feed(None,now_utc(),"Disabled in airport config" if not CONFIG["precipitation_radar"] else "Outside supported regional coverage")
        key = relay_key()
        if key:
            feeds["relay"] = Feed()
            threading.Thread(target=relay_worker, args=(events, stop, key, refresh_events["relay"]), daemon=True).start()
            destination_inbox=queue.Queue()
            threading.Thread(target=destination_worker,args=(destination_inbox,events,stop,key),daemon=True).start()

    def set_text(node, text, x, y, fg):
        canvas.coords(node, x, y)
        canvas.itemconfigure(node, text=text, fill=fg)

    visible_clock_suffix = None
    last_render_key = None
    mini_bounds = None
    last_menu_button_key = None
    last_menu_panel_key = None
    holiday_key = None

    def refresh_clock():
        # Only update the existing text items, never the dashboard layout.
        # Use the actual time at the point of drawing, not the start of a
        # potentially expensive weather/map refresh.
        instant = now_utc()
        text = zulu_clock(instant)
        if visible_clock_suffix is not None:
            canvas.itemconfigure(clock_node,text=text+visible_clock_suffix)
        if map_canvas.winfo_ismapped() and not theme["mini"]:
            map_canvas.itemconfigure("radar-clock",text=text)
        return instant

    def clock_tick():
        instant = refresh_clock()
        # If rendering happened to cross a second, catch up immediately.
        after = now_utc()
        delay = 1 if after.replace(microsecond=0) != instant.replace(microsecond=0) else utc_phase_delay(after)
        root.after(delay,clock_tick)

    drawing=False
    redraw_pending=False
    last_weather_bg=initial_bg

    def redraw(_event=None, force=True):
        nonlocal drawing, redraw_pending
        # update_idletasks may dispatch a Configure during a page switch.
        # Defer that resize until this frame has finished painting.
        if drawing:
            if not redraw_pending:
                redraw_pending=True
                def deferred_redraw():
                    nonlocal redraw_pending
                    redraw_pending=False
                    redraw()
                root.after(0,deferred_redraw)
            return
        drawing=True
        try:
            draw_frame(force)
        finally:
            drawing=False

    def draw_frame(force):
        nonlocal last_weather_bg
        nonlocal cycle_start, visible_clock_suffix, last_render_key, last_menu_button_key, mini_bounds
        now = now_utc()
        aircraft = None if demo else attach_destinations(active_aircraft(feeds["adsb"],now),feeds["destinations"],now,ground_times)
        local_traffic=None if demo else active_aircraft(feeds["local_adsb"],now)
        rain_radar=fresh_rain_radar(feeds["rain_radar"].sample,now) if CONFIG["precipitation_radar"] else None
        precipitation=bool(rain_radar and rain_radar.nearby)
        show_radar, cycle_start = radar_cycle(aircraft, time.monotonic(), cycle_start, theme["page_seconds"],precipitation,enabled=CONFIG["automatic_map_switching"])
        # The mini-map is an explicit preview mode: stay on weather until
        # the user switches it off, then resume the normal automatic cycle.
        automatic_map=CONFIG["automatic_map_switching"] and bool(aircraft or precipitation)
        if theme["simple"] or theme["mini"] or theme["test_category"] != "AUTO" or theme["test_relay"] or theme["test_lightning"]:
            cycle_start = None
            show_radar = False
            automatic_map=False
        if not demo and needs_nearby(feeds["rtma"],feeds["meteo"],feeds["observed"],now):
            nearby_needed.set()
        else:
            nearby_needed.clear()
        selected=selected_weather(feeds["rtma"],feeds["meteo"],now,feeds["relay"],feeds["observed"],feeds["nearby"],bool(demo))
        cat,data,_,_,_,relay_active,direct=selected
        station=data.get("nearby_station")
        fallback=fallback_marker(data)
        cat,body,footer=report(feeds["rtma"],feeds["meteo"],now,bool(demo),theme["rounded"],
                               feeds["relay"],repo_updated,feeds["internet"],observed=feeds["observed"],nearby=feeds["nearby"],selected=selected)
        holiday = CHRISTMAS_MODE if theme["christmas"] else None
        holiday_source = ("CHRISTMAS MODE · DEMO DATA" if demo else holiday.SOURCE_NOTE) if holiday else ""
        transcript = relay_transcript_text(
            feeds["relay_transcript"].sample, relay_active or theme["test_relay"],
            now, enabled=theme["relay_transcript"])
        cat, body, footer, clock_suffix = appearance_preview(
            cat, body, footer, relay_active, theme["test_category"], theme["test_relay"])
        if station:
            clock_suffix += f" | {station} FALLBACK"
        elif direct and not theme["test_relay"]:
            clock_suffix = " | " + data["source"].upper() + (" | CATEGORY TEST" if theme["test_category"]!="AUTO" else "")
        # Full-size map uses its own canvas, edge to edge, above weather.
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if w <= 10 or h <= 10:
            return
        weather_code, is_day = data.get("weather_code"), data.get("is_day")
        condition = current_weather_label(weather_code)
        brightness = display_brightness(now,theme["dimming"])
        visible_clock_suffix = clock_suffix
        refreshing = time.monotonic() < menu_state["refresh_until"]
        adsb_line = adsb_footer(feeds["adsb"], now, bool(demo))
        daylight, daylight_heading = daylight_schedule(now)
        lightning_counts, lightning_status = lightning_display(feeds["lightning"],now,bool(demo),test=theme["test_lightning"])
        wheel_visible = lightning_wheel_visible(lightning_counts)
        holiday_remark = (holiday.holiday_remark(weather_code,precipitation,wheel_visible) if holiday else "")
        if holiday:
            footer += "\n"+holiday_source
        if not wheel_visible:
            footer += "\n" + lightning_hidden_status(lightning_counts,lightning_status)
        if not demo and CONFIG["precipitation_radar"]:
            footer += "\n" + rain_radar_footer(feeds["rain_radar"],now)
        # Do not resize fonts, reconstruct icons, or reposition every widget
        # merely because another second elapsed. Weather freshness/age,
        # source, category, daylight and dimming changes still trigger a draw.
        # Maps retain their regular refresh so tile arrivals are processed.
        render_key = (
            w,h,cat,body,footer,clock_suffix,zulu_clock(now)[9:],
            weather_code,is_day,brightness,theme["dark"],theme["simple"],theme["mini"],
            adsb_line,tuple(daylight),daylight_heading,transcript,lightning_counts,lightning_status,
            theme["christmas"],holiday_remark,
            tuple(menu_entries(theme,menu_state["page"],refreshing)) if menu_state["open"] else None,
        )
        needs_weather=force or render_key!=last_render_key
        keep_map=automatic_map or (theme["mini"] and not theme["simple"])
        if not needs_weather and not keep_map and aircraft_map.bounds is None:
            return
        if needs_weather:
            last_render_key=render_key
        raw_bg, raw_fg, raw_control, raw_active = palette_for(cat, theme["dark"])
        bg, fg, control, active = (dim_color(c,brightness) for c in (raw_bg,raw_fg,raw_control,raw_active))
        if last_weather_bg != bg:
            root.configure(bg=bg)
            canvas.configure(bg=bg)
            last_weather_bg=bg
        if show_radar:
            ui_bg, ui_fg, ui_control, ui_active = (
                ("#172630", "#f3f7fa", "#213845", "#345364") if theme["dark"] else
                ("#f5f9fb", "#19313c", "#e8f0f4", "#d5e4e9"))
            ui_bg,ui_fg,ui_control,ui_active = (dim_color(c,brightness) for c in (ui_bg,ui_fg,ui_control,ui_active))
        else:
            ui_bg, ui_fg, ui_control, ui_active = bg, fg, control, active
        pad = max(9, int(min(w, h) * .035))
        button_text = "EXIT SIMPLE MODE" if theme["simple"] else "MENU ▴" if menu_state["open"] else "MENU ▾"
        button_key = (w, h, pad, ui_bg, ui_fg, ui_control, ui_active, button_text)
        # Do not repaint the native button or change its font every radar tick.
        if button_key != last_menu_button_key:
            menu_button.configure(background=ui_control, foreground=ui_fg,
                                  activebackground=ui_active, activeforeground=ui_fg,
                                  highlightbackground=ui_bg, highlightcolor=ui_fg,
                                  text=button_text)
            toggle_font.configure(size=-max(10, min(24, round(min(w, h) / 55))))
            for fs in range(abs(int(toggle_font.cget("size"))), 5, -1):
                toggle_font.configure(size=-fs)
                if menu_button.winfo_reqwidth() <= w-2*pad:
                    break
            menu_button.place(relx=1, x=-pad, y=pad, anchor="ne")
            last_menu_button_key = button_key
        top = pad + menu_button.winfo_reqheight() + 5
        logo_pixels = logo_size(w,h,pad,menu_button.winfo_reqwidth()) if logo_source is not None else 0

        holiday_layout = (holiday.header_layout(w,h,pad,logo_pixels,menu_button.winfo_reqwidth(),top)
                          if holiday else None)
        content_top = holiday.content_top(holiday_layout,top) if holiday else top

        def refresh_controls():
            nonlocal last_menu_panel_key, holiday_key
            if holiday:
                key = (holiday_layout,theme["dark"],brightness)
                if holiday_key != key:
                    holiday.draw_header(DimDrawing(canvas,brightness),holiday_layout,theme["dark"])
                    holiday_key=key
                canvas.tag_raise(holiday.TAG)
            elif holiday_key is not None:
                canvas.delete(CHRISTMAS_MODE.TAG)
                holiday_key=None
            if logo_pixels:
                key = (logo_pixels,raw_bg,brightness)
                if logo_cache[0] != key:
                    try:
                        logo_cache[:] = [key,tk.PhotoImage(data=logo_ppm(logo_source,*key),format="ppm")]
                    except (tk.TclError,ValueError,TypeError) as exc:
                        logo_cache[:] = [key,None]
                        print("PIWOS: could not render logo.png:", exc, flush=True)
                if logo_cache[1] is not None:
                    canvas.coords(logo_node,pad,pad)
                    canvas.itemconfigure(logo_node,image=logo_cache[1],state="normal")
                    canvas.tag_raise(logo_node)
                else:
                    canvas.itemconfigure(logo_node,state="hidden")
            else:
                canvas.itemconfigure(logo_node,state="hidden")
            # A redraw may have taken time; refresh the clock again immediately.
            refresh_clock()
            if not menu_state["open"]:
                if last_menu_panel_key is not None:
                    menu_panel.place_forget()
                    last_menu_panel_key = None
                return
            entries = menu_entries(theme, menu_state["page"],refreshing)
            panel_key = (w, h, pad, top, ui_bg, ui_fg, ui_control, ui_active,
                         menu_state["page"], tuple(entries))
            if panel_key == last_menu_panel_key:
                return
            x, y, pw, ph = menu_layout(w, h, pad, top, menu_font, [label for label, _ in entries])
            menu_panel.configure(bg=ui_fg)
            if menu_state["page"] != "dimming":
                dim_slider.place_forget()
            for i, button in enumerate(menu_buttons):
                if i >= len(entries):
                    button.place_forget()
                    continue
                label, action = entries[i]
                row_top = (ph-2)*i//len(entries)
                row_bottom = (ph-2)*(i+1)//len(entries)
                if action == "dim:slider":
                    button.place_forget()
                    if dim_value.get() != theme["dimming"]["percent"]:
                        dim_value.set(theme["dimming"]["percent"])
                    row_height = max(1, row_bottom-row_top)
                    dim_slider.configure(background=ui_active, foreground=ui_fg,
                                         activebackground=ui_fg, troughcolor=ui_bg,
                                         length=max(1,pw-2), width=max(5,row_height//2),
                                         sliderlength=max(12,row_height-4))
                    dim_slider.place(x=0, y=row_top, width=max(1,pw-2), height=row_height)
                    continue
                button.configure(text=label, command=lambda action=action: menu_action(action),
                                 background=ui_control, foreground=ui_fg,
                                 activebackground=ui_active, activeforeground=ui_fg,
                                 padx=max(2,min(10,pw//30)))
                button.place(x=0, y=row_top, width=max(1,pw-2), height=max(1,row_bottom-row_top))
            menu_panel.place(x=x, y=y, anchor="ne", width=pw, height=ph)
            last_menu_panel_key = panel_key

        def present_page():
            # Update the weather and controls first, while the radar (if
            # showing) still covers them. Then reveal/lower the ready map.
            refresh_controls()
            if automatic_map:
                aircraft_map.render(0,0,w,h,aircraft,now,theme["dark"],brightness=brightness,
                                    show_landmark_labels=theme["landmark_labels"],rain_radar=rain_radar,
                                    reveal=show_radar,christmas=bool(holiday),fallback=fallback,local_traffic=local_traffic,local_ceiling_ft=theme["local_ceiling_ft"])
            elif theme["mini"] and not theme["simple"] and mini_bounds is not None:
                aircraft_map.render(*mini_bounds,aircraft,now,theme["dark"],mini=True,brightness=brightness,
                                    show_landmark_labels=theme["landmark_labels"],rain_radar=rain_radar,christmas=bool(holiday),fallback=fallback,local_traffic=local_traffic,local_ceiling_ft=theme["local_ceiling_ft"])
            else:
                aircraft_map.hide()

        if not needs_weather:
            present_page()
            return
        if theme["simple"]:
            preview = ("TEST PREVIEW — appearance only" if theme["test_category"] != "AUTO" or theme["test_relay"] else
                       "DEMO — simulated weather" if demo else "")
            if holiday:
                preview = (preview+" · " if preview else "") + holiday_source
            if station:
                preview = (preview+" · " if preview else "") + f"{station} METAR FALLBACK — NOT {AIRPORT_ID}"
            simple_top = max(content_top,pad+logo_pixels+5) if logo_pixels else content_top
            draw_simple_weather(canvas, w, h, pad, simple_top, cat, body, raw_bg, raw_fg, theme["dark"],
                                simple_category_font, simple_body_font, simple_preview_font, preview, brightness,
                                heading=holiday.HEADING if holiday else "")
            present_page()
            return
        canvas.delete("simple-weather")
        # Compact, independent footer, pinned to the bottom rather than taking up
        # the primary weather panel. Use two columns only when both fit.
        footer_lines = footer.splitlines()
        footer_a, footer_b = "\n".join(footer_lines[:4] + [adsb_line]), "\n".join(footer_lines[4:])
        footer_lines.insert(4, adsb_line)
        footer = "\n".join(footer_lines)
        footer_size = max(6, min(20, round(min(w, h) / 68)))
        for fs in range(footer_size, 4, -1):
            footer_font.configure(size=-fs)
            if max(footer_font.measure(line) for line in footer_lines) <= w - 2 * pad:
                break
        footer_gap = max(pad, 12)
        width_a = max((footer_font.measure(s) for s in footer_a.splitlines()), default=0)
        width_b = max((footer_font.measure(s) for s in footer_b.splitlines()), default=0)
        two_footer_columns = bool(footer_b) and (width_a + width_b + footer_gap <= w - 2 * pad)
        if not two_footer_columns:
            footer_a, footer_b = footer, ""
        # Keep both sides physically pinned to the bottom. The optional
        # transcript belongs to the lower left when two columns fit; it
        # never pushes the right diagnostic column upward.
        footer_bottom = h-pad
        right_x = w-pad-width_b if two_footer_columns else pad
        transcript_reserve = 0
        if transcript:
            transcript_font.configure(size=-max(5,min(footer_size,14)))
            available_width = max(1,right_x-pad-footer_gap if two_footer_columns else w-2*pad)
            max_lines=max(1,int(h*.20/transcript_font.metrics("linespace")))
            transcript_lines=wrap_footer_text(transcript,transcript_font.measure,available_width,max_lines)
            set_text(transcript_node,transcript_lines,pad,footer_bottom,fg)
            transcript_reserve = (transcript_font.metrics("linespace")*
                                  len(transcript_lines.splitlines())+max(4,pad//3))
        else:
            set_text(transcript_node,"",pad,footer_bottom,fg)
        left_bottom,right_bottom,footer_y = diagnostic_footer_positions(
            footer_bottom,footer_font.metrics("linespace"),len(footer_a.splitlines()),
            len(footer_b.splitlines()),transcript_reserve)
        set_text(footer_first,footer_a,pad,left_bottom,fg)
        set_text(footer_second,footer_b,right_x,right_bottom,fg)
        main_bottom = max(content_top + 1, footer_y - max(8, int(pad * .65)))

        # Landscape and square displays retain the two-column design. On very
        # narrow portrait displays, stack the icon below the main information.
        if w >= h * .93:
            split = w * (.59 if w >= 1.3 * h else .65)
            gap = max(8, pad * .75)
            left = (pad, content_top, split - gap / 2, main_bottom)
            right = (split + gap / 2, content_top, w - pad, main_bottom)
        else:
            split_y = content_top + (main_bottom - content_top) * .61
            vertical_gap = max(6, pad * .5)
            left = (pad, content_top, w - pad, split_y - vertical_gap / 2)
            right = (pad, split_y + vertical_gap / 2, w - pad, main_bottom)
        lx, ly, lx2, ly2 = left
        left_w, left_h = max(1, lx2 - lx), max(1, ly2 - ly)
        left_center = (lx + lx2) / 2

        heading = holiday.HEADING if holiday else AIRPORT_HEADING
        category = cat
        main_body = "\n".join(line for line in body.splitlines() if not line.startswith("PRESENT WEATHER"))
        clock = zulu_clock(now) + clock_suffix
        sections = (clock, heading, category, main_body)
        fonts = (body_font, title_font, category_font, body_font)
        ratios = (1.0, 1.45, 1.65, 1.0)

        # Find the largest text size that fits the actual left panel in both
        # directions; Tk font measurement accounts for the degree symbol, etc.
        for size in range(min(110, max(6, int(left_h / 10))), 3, -1):
            for font, ratio in zip(fonts, ratios):
                font.configure(size=-max(4, round(size * ratio)))
            heading_display = heading if title_font.measure(heading) <= left_w else (holiday.WRAPPED_HEADING if holiday else AIRPORT_HEADING.replace(" | ","\n| ",1))
            sections = (clock, heading_display, category, main_body)
            heights = [font.metrics("linespace") * len(s.splitlines()) for s, font in zip(sections, fonts)]
            widths = [max(font.measure(line) for line in s.splitlines()) for s, font in zip(sections, fonts)]
            dot_diameter = max(5, round(category_font.metrics("linespace") * .43))
            dot_gap = max(4, round(dot_diameter * .60))
            dot_offset = dot_diameter + dot_gap if theme["dark"] else 0
            widths[2] += dot_offset
            gaps = (max(3, int(size * .3)), max(3, int(size * .3)), max(5, int(size * .65)))
            daylight_measure = daylight_metrics(daylight, daylight_label_font, daylight_time_font, size, left_w, daylight_heading)
            daylight_gap = max(5, int(size*.55))
            extra_h = daylight_gap+daylight_measure[1]
            total_h = sum(heights)+sum(gaps)+extra_h
            y = ly+max(0,(left_h-total_h)/2)
            y = logo_safe_text_y(y,left_center,widths,heights,gaps,pad,logo_pixels)
            if max(max(widths),daylight_measure[0]) <= left_w and y+total_h <= ly2:
                break

        for i, (node, s, height, width) in enumerate(zip((clock_node, heading_node, category_node, body_node), sections, heights, widths)):
            x = left_center - width / 2
            if i == 2 and theme["dark"]:
                dy = y + (height - dot_diameter) / 2
                canvas.coords(category_dot, x, dy, x + dot_diameter, dy + dot_diameter)
                canvas.itemconfigure(category_dot, fill=dim_color(CATEGORY_DOTS.get(cat, CATEGORY_DOTS["UNKNOWN"]),brightness), state="normal")
                x += dot_offset
            set_text(node, s, x, y, fg)
            y += height + (gaps[i] if i < len(gaps) else 0)
        if not theme["dark"]:
            canvas.itemconfigure(category_dot, state="hidden")
        draw_daylight_row(canvas, daylight, daylight_measure, left_center, y+daylight_gap,
                          daylight_label_font, daylight_time_font, fg)

        # Right panel: original large weather icon when no lightning is
        # detected; otherwise the directional wheel surrounds that icon.
        rx, ry, rx2, ry2 = right
        rw, rh = max(1, rx2 - rx), max(1, ry2 - ry)
        cx = (rx + rx2) / 2
        ranges_text = "10 / 20 / 40 NM · inner → outer"
        label_size = max(6, min(46, int(min(rw, rh) * .067)))
        for ls in range(label_size, 4, -1):
            condition_font.configure(size=-ls)
            icon_caption_font.configure(size=-max(5, round(ls * .55)))
            lightning_font.configure(size=-max(5, round(ls * .46)))
            widths = [condition_font.measure(condition), icon_caption_font.measure("CURRENT WEATHER")]
            if wheel_visible:
                widths += [lightning_font.measure(lightning_status), lightning_font.measure(ranges_text)]
            elif holiday_remark:
                widths.append(lightning_font.measure(holiday_remark))
            if max(widths) <= rw:
                break
        caption_height = icon_caption_font.metrics("linespace")
        label_height = condition_font.metrics("linespace")
        lightning_height = lightning_font.metrics("linespace")
        if wheel_visible:
            label_gap = max(3, int(ls * .26))
            labels_h = caption_height + label_height + 2*lightning_height + 4*label_gap
            wheel_size = max(1, min(rw*.82, rh*.72, (rh-labels_h)/1.16))
            group_h = wheel_size*1.16 + labels_h
            iy = ry + max(0, (rh-group_h)/2)
            cy = iy + wheel_size*.58
            icon_size = wheel_size*.31
            wheel_key = (lightning_counts,theme["dark"],fg,brightness,round(cx,2),round(cy,2),round(wheel_size,2))
            if wheel_cache[0] != wheel_key:
                draw_lightning_wheel(canvas,cx,cy,wheel_size,lightning_counts,theme["dark"],raw_fg,brightness)
                wheel_cache[0] = wheel_key
            label_y = iy + wheel_size*1.16 + label_gap
        else:
            if wheel_cache[0] is not None:
                canvas.delete("lightning-wheel")
                wheel_cache[0] = None
            label_gap = max(3, int(ls * .4))
            remark_height = lightning_height+label_gap if holiday_remark else 0
            icon_size = max(1, min(rw*.87,rh*.78,rh-caption_height-label_height-2*label_gap-remark_height))
            group_h = icon_size+caption_height+label_height+2*label_gap+remark_height
            iy = ry + max(0,(rh-group_h)/2)
            cy = iy + icon_size/2
            label_y = iy + icon_size + label_gap
        key = (weather_code, is_day, theme["dark"], bg, fg, brightness, round(cx, 2), round(cy, 2), round(icon_size, 2), bool(holiday_remark))
        if icon_cache[0] != key:
            if holiday_remark:
                holiday.draw_reindeer(DimDrawing(canvas,brightness),cx,cy,icon_size,theme["dark"])
            else:
                draw_weather_icon(canvas, cx, cy, icon_size, weather_code, is_day, theme["dark"], raw_bg, raw_fg, brightness)
            icon_cache[0] = key
        canvas.tag_raise("current-weather-icon")
        set_text(icon_caption, "CURRENT WEATHER", cx, label_y, fg)
        label_y += caption_height + label_gap
        set_text(icon_label, condition, cx, label_y, fg)
        label_y += label_height + label_gap
        set_text(lightning_status_node, lightning_status if wheel_visible else holiday_remark, cx, label_y, fg)
        label_y += lightning_height + label_gap
        set_text(lightning_ranges_node, ranges_text if wheel_visible else "", cx, label_y, fg)
        mini_bounds=(rx,ry,rw,rh)
        present_page()

    def toggle_theme(_event=None):
        theme["dark"] = not theme["dark"]
        redraw()

    def toggle_rounding(_event=None):
        theme["rounded"] = not theme["rounded"]
        redraw()

    def manual_refresh():
        if not demo:
            for event in refresh_events.values():
                event.set()
            menu_state["refresh_until"] = time.monotonic() + 2

    def toggle_mini(_event=None):
        theme["mini"] = not theme["mini"]
        if theme["mini"]:
            theme["test_lightning"] = False
        redraw()

    def flush_dim_save():
        nonlocal dim_save_job
        if dim_save_job is not None:
            root.after_cancel(dim_save_job)
            dim_save_job = None
            if not demo:
                save_dimming(theme["dimming"])

    def slide_dimming(value):
        nonlocal dim_save_job
        percent = int(float(value))
        if percent != theme["dimming"]["percent"]:
            theme["dimming"]["percent"] = percent
            # Save once the drag pauses, rather than writing to the SD card
            # for every intermediate slider position.
            if dim_save_job is not None:
                root.after_cancel(dim_save_job)
            dim_save_job = root.after(350, flush_dim_save)
            redraw()

    dim_slider.configure(command=slide_dimming)

    def close_menu():
        nonlocal last_menu_button_key, last_menu_panel_key
        flush_dim_save()
        menu_state["open"] = False
        menu_state["page"] = "main"
        menu_panel.place_forget()
        menu_button.configure(text="MENU ▾")
        last_menu_button_key = None
        last_menu_panel_key = None

    def toggle_menu():
        if theme["simple"]:
            theme["simple"] = False
            close_menu()
            redraw()
            return
        if menu_state["open"]:
            close_menu()
        else:
            menu_state["open"] = True
        redraw()

    def menu_action(action):
        nonlocal cycle_start,git_error_until
        if action == "credits":
            from tkinter import messagebox
            close_menu()
            redraw()
            messagebox.showinfo("PIWOS Credits", CREDITS_TEXT, parent=root)
            return
        if action == "quit":
            close()
            return
        if action == "repo_sync":
            # Leave the menu open while a current launcher handles the check.
            if not demo:
                status=request_git_update(update_dir)
                if status in ("launcher-required","request-failed"):
                    # A previous launcher may have updated just the GUI, so
                    # bootstrap the current wrapper once, without two updaters.
                    theme["git_status"]="restarting"
                    redraw()
                    flags=["--dark" if theme["dark"] else "--light"]
                    if borderless_fullscreen or root.attributes("-fullscreen"):
                        flags.append("--fullscreen")
                    if schedule_launcher_restart(repo_dir,flags):
                        close()
                        return
                    status="restart-failed"
                    git_error_until=time.monotonic()+15
                theme["git_status"]=status
            redraw()
            return
        if action in ("categories", "delay", "dimming", "dim_start", "dim_end", "local_altitude"):
            menu_state["page"] = action
            redraw()
            return
        if action == "back":
            menu_state["page"] = "main"
            redraw()
            return
        if action.startswith("dim:"):
            change = action.split(":",1)[1]
            field = menu_state["page"][4:] if menu_state["page"].startswith("dim_") else None
            updated = adjusted_dim_setting(theme["dimming"],change,field)
            if updated != theme["dimming"]:
                theme["dimming"] = updated
                if not demo:
                    save_dimming(updated)
                dim_value.set(updated["percent"])
            redraw()
            return
        if action.startswith("local_alt:"):
            change=action.split(":",1)[1]
            if change!="noop":
                updated=adjusted_local_traffic_ceiling(theme["local_ceiling_ft"],change)
                if updated!=theme["local_ceiling_ft"]:
                    theme["local_ceiling_ft"]=updated
                    if not demo:
                        save_local_traffic_ceiling(updated)
            redraw()
            return
        if action.startswith("delay:"):
            change = action.split(":", 1)[1]
            if change != "noop":
                new_delay = adjusted_page_delay(theme["page_seconds"], change)
                if new_delay != theme["page_seconds"]:
                    theme["page_seconds"] = new_delay
                    if not demo:
                        save_page_delay(new_delay)
                    cycle_start = None
            redraw()
            return
        close_menu()
        if action == "simple":
            theme["simple"] = True
            theme["test_lightning"] = False
            redraw()
        elif action == "theme":
            toggle_theme()
        elif action == "rounding":
            toggle_rounding()
        elif action == "mini":
            toggle_mini()
        elif action == "relay_transcript":
            theme["relay_transcript"] = not theme["relay_transcript"]
            if not demo:
                save_landmark_labels(theme["relay_transcript"],RELAY_TRANSCRIPT_FILE)
            redraw()
        elif action == "landmark_labels":
            theme["landmark_labels"] = not theme["landmark_labels"]
            if not demo:
                save_landmark_labels(theme["landmark_labels"])
            redraw()
        elif action == "refresh":
            manual_refresh()
            redraw()
        elif action == "relay":
            theme["test_relay"] = not theme["test_relay"]
            redraw()
        elif action == "christmas" and CHRISTMAS_MODE:
            theme["christmas"] = not theme["christmas"]
            if not demo:
                CHRISTMAS_MODE.save_enabled(theme["christmas"])
            redraw()
        elif action == "lightning_test":
            theme["test_lightning"] = not theme["test_lightning"]
            if theme["test_lightning"]:
                theme["mini"] = False
            redraw()
        elif action.startswith("category:"):
            theme["test_category"] = action.split(":", 1)[1]
            redraw()

    def outside_menu(event):
        if menu_state["open"] and event.widget not in (menu_button, menu_panel, dim_slider, *menu_buttons):
            close_menu()

    def escape(_event=None):
        if theme["simple"]:
            toggle_menu()
        elif menu_state["open"]:
            close_menu()
        else:
            exit_fullscreen()

    menu_button.configure(command=toggle_menu)
    root.bind("<Button-1>", outside_menu, add="+")
    root.bind("<m>", toggle_mini)
    root.bind("<M>", toggle_mini)
    root.bind("<r>", toggle_rounding)
    root.bind("<R>", toggle_rounding)
    root.bind("<d>", toggle_theme)
    root.bind("<D>", toggle_theme)

    def tick():
        # All UI updates happen on the Tk main thread.
        if not demo and time.monotonic()>=git_error_until:
            theme["git_status"] = git_update_status(update_dir)
            theme["git_checked"] = git_check_stamp(update_dir)
        while True:
            try:
                name, feed = events.get_nowait()
                feeds[name] = feed
                if name=="adsb" and destination_inbox is not None:
                    if feed.status=="OK" and feed.sample is not None:
                        for reg in feed.sample.values.get("grounded",[]):
                            ground_times[reg]=feed.checked.timestamp()
                    # Preserve ground reports even if a traffic HTTP request
                    # is still in progress; this queue never blocks the GUI.
                    destination_inbox.put_nowait(feed)
            except queue.Empty:
                break
        if borderless_fullscreen:
            fit_borderless_screen()
        redraw(force=False)
        # Give the lightweight clock callback a head start each second.
        root.after(utc_phase_delay(now_utc(),250),tick)

    def close(_event=None):
        flush_dim_save()
        stop.set()
        for event in refresh_events.values():
            event.set()
        root.destroy()

    # Xwayland/labwc can ignore requests before the toplevel is mapped,
    # particularly during desktop autostart. Request fullscreen after mapping
    # and retry briefly if the compositor has not honored the request.
    startup_fullscreen = fullscreen
    borderless_fullscreen = False
    borderless_size = None

    def fit_borderless_screen():
        nonlocal borderless_size
        dims = (root.winfo_screenwidth(), root.winfo_screenheight())
        if dims != borderless_size:
            root.geometry(f"{dims[0]}x{dims[1]}+0+0")
            borderless_size = dims

    def enter_borderless_fullscreen():
        nonlocal borderless_fullscreen
        # Override redirect is guaranteed to take effect when remapped.
        root.attributes("-fullscreen", False)
        root.withdraw()
        root.update_idletasks()
        root.overrideredirect(True)
        borderless_fullscreen = True
        fit_borderless_screen()
        root.deiconify()
        root.lift()
        root.focus_force()
        print("PIWOS: native fullscreen unavailable; using borderless fullscreen", flush=True)

    def request_startup_fullscreen(attempt=0):
        nonlocal startup_fullscreen
        if not startup_fullscreen:
            return
        if root.winfo_ismapped():
            if bool(root.attributes("-fullscreen")) and (
                root.winfo_width() >= root.winfo_screenwidth() - 2
                and root.winfo_height() >= root.winfo_screenheight() - 2
            ):
                startup_fullscreen = False
                return
            root.attributes("-fullscreen", True)
        if attempt < 8:
            root.after(350, lambda: request_startup_fullscreen(attempt + 1))
        else:
            startup_fullscreen = False
            enter_borderless_fullscreen()

    def exit_fullscreen(_event=None):
        nonlocal startup_fullscreen, borderless_fullscreen, borderless_size
        startup_fullscreen = False
        if borderless_fullscreen:
            root.withdraw()
            root.update_idletasks()
            root.overrideredirect(False)
            borderless_fullscreen = False
            borderless_size = None
            sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
            ww, wh = initial_window_size(sw, sh)
            root.geometry(f"{ww}x{wh}+{(sw-ww)//2}+{(sh-wh)//2}")
            root.deiconify()
            root.lift()
        root.attributes("-fullscreen", False)

    def toggle_fullscreen(_event=None):
        nonlocal startup_fullscreen
        if borderless_fullscreen or startup_fullscreen or bool(root.attributes("-fullscreen")):
            exit_fullscreen()
        else:
            startup_fullscreen = True
            request_startup_fullscreen()

    root.bind("<F11>", toggle_fullscreen)
    root.bind("<Escape>", escape)
    root.bind("<Control-q>", close)
    root.protocol("WM_DELETE_WINDOW", close)
    canvas.bind("<Configure>", redraw)
    cursor_folder, plane_cursor = load_plane_cursor(root, tk)
    install_cursor_idle(root, canvas, menu_button, map_canvas, menu_panel, dim_slider, *menu_buttons,
                        custom_cursor=plane_cursor)
    root.after(1,clock_tick)
    root.after(100, tick)
    if fullscreen:
        root.after(300, request_startup_fullscreen)
    try:
        root.mainloop()
    finally:
        if cursor_folder is not None:
            cursor_folder.cleanup()

def self_test():
    """Run the companion test suite against this exact candidate version."""
    import runpy
    path=Path(__file__).resolve().with_name("tests.py")
    if is_staged_update_test():
        # The existing launcher runs a temp copy of the fetched script.
        # Test its matching suite, never an older suite from the checkout.
        with tempfile.TemporaryDirectory(prefix="piwos-test-") as folder:
            path=Path(folder)/"tests.py"
            path.write_text(project_source("tests.py"),encoding="utf-8")
            runpy.run_path(str(path),init_globals=globals(),run_name="_piwos_tests")["run_tests"]()
    else:
        runpy.run_path(str(path),init_globals=globals(),run_name="_piwos_tests")["run_tests"]()

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--demo", choices=COLORS, help="Simulated preview, no network requests")
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--dark", dest="dark", action="store_true", help="Start in dark mode (default)")
    modes.add_argument("--light", dest="dark", action="store_false", help="Start in light mode")
    p.set_defaults(dark=True)
    p.add_argument("--fullscreen", action="store_true", help="Fill the detected screen at launch")
    p.add_argument("--once", action="store_true", help="Check feeds once and print results")
    p.add_argument("--test", action="store_true", help="Run offline tests")
    args = p.parse_args()
    if args.test:
        self_test()
    elif args.once:
        feeds = {}
        try:
            stamp,vals=OBSERVATIONS.fetch_observation(CONFIG,now_utc())
            observed=Feed(Sample(stamp,vals),now_utc(),"OK")
        except Exception:
            observed=Feed(None,now_utc(),"No fresh airport report")
        for name, func in (("meteo", fetch_meteo), ("rtma", lambda: fetch_rtma(latest_cycle(now_utc())))):
            if name=="rtma" and not CONFIG["us_regional_feeds"]:
                feeds[name]=Feed(None,now_utc(),"Outside supported regional coverage")
                continue
            try:
                feeds[name] = Feed(func(), now_utc(), "OK")
            except Exception as exc:
                feeds[name] = Feed(None, now_utc(), summary_error(exc))
                print(name, repr(exc))
        key = relay_key()
        relay = None
        if key:
            try:
                relay = Feed(fetch_relay(key), now_utc(), "OK")
            except Exception:
                relay = Feed(None, now_utc(), "Report unavailable or unverified")
        nearby=None
        if needs_nearby(feeds["rtma"],feeds["meteo"],observed,now_utc()):
            try:
                nearby=Feed(fetch_nearby(),now_utc(),"OK")
            except (OSError,ValueError):
                nearby=Feed(None,now_utc(),"No fresh nearby METAR")
        instant=now_utc()
        selected=selected_weather(feeds["rtma"],feeds["meteo"],instant,relay,observed,nearby)
        cat,body,footer=report(feeds["rtma"],feeds["meteo"],instant,relay=relay,repo_updated=repo_update_time(),
                               internet=Feed(None,now_utc(),check_internet()),observed=observed,nearby=nearby,selected=selected)
        print(zulu_clock(instant) + "\n"+AIRPORT_HEADING+"\n" + cat + "\n" + body + "\n\n" + footer)
        if selected[1].get("raw_report"):
            print("\nRAW REPORT: "+selected[1]["raw_report"])
    else:
        launch_gui(args.demo, args.dark, args.fullscreen)

if __name__ == "__main__":
    main()
