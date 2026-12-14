"""Airport configuration for portable PIWOS releases (no local defaults)."""
import json
import math
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

CONFIG_DIR = (Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "PIWOS"
              if os.name == "nt" else Path.home() / "Library" / "Application Support" / "PIWOS"
              if sys.platform == "darwin" else Path.home() / ".config" / "piwos-public")
DEFAULT_CONFIG = CONFIG_DIR / "airport.json"
# Synthetic offline fixture; never used for a live display.
TEST_CONFIG = dict(icao="KZZZ", name="Demo Airport", latitude=40.0,
                   longitude=-75.0, elevation_m=100, timezone="America/New_York")


def validate_config(raw, directory=CONFIG_DIR):
    if not isinstance(raw, dict):
        raise ValueError("Airport config must be a JSON object")
    ident = str(raw.get("icao", "")).strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{3,4}", ident):
        raise ValueError("icao must be a 3–4 character airport identifier")
    name = str(raw.get("name", ident)).strip() or ident
    def coordinate(key, lo, hi):
        value = raw.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not lo <= value <= hi:
            raise ValueError(f"{key} must be numeric in [{lo}, {hi}]")
        return float(value)
    lat=coordinate("latitude",-90,90)
    lon=coordinate("longitude",-180,180)
    elevation=raw.get("elevation_m")
    if elevation is not None:
        elevation=coordinate("elevation_m",-500,9000)
    timezone=str(raw.get("timezone","UTC"))
    try:
        ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("timezone must be a valid IANA timezone, e.g. America/Chicago") from None
    url=str(raw.get("awos_url","") or "").strip()
    if url:
        parsed=urlsplit(url)
        if parsed.scheme not in ("http","https") or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("awos_url must be an HTTP(S) URL without embedded credentials")
    age=raw.get("observation_max_age_minutes",75)
    if isinstance(age,bool) or not isinstance(age,int) or not 15<=age<=120:
        raise ValueError("observation_max_age_minutes must be an integer from 15 to 120")
    distance=raw.get("nearby_max_distance_nm",50)
    if isinstance(distance,bool) or not isinstance(distance,(float,int)) or not math.isfinite(distance) or not 0<=distance<=200:
        raise ValueError("nearby_max_distance_nm must be a number from 0 to 200 (0 disables fallback)")
    def file(key,default):
        value=raw.get(key,default)
        if not value:
            return None
        p=Path(value).expanduser()
        return p if p.is_absolute() else directory/p
    region=raw.get("us_regional_feeds", 24<=lat<=50 and -125<=lon<=-66)
    if not isinstance(region,bool):
        raise ValueError("us_regional_feeds must be true or false")
    flags = {key: raw.get(key, True) for key in ("precipitation_radar", "automatic_map_switching")}
    for key, value in flags.items():
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be true or false")
    return dict(**flags, icao=ident,name=name,latitude=lat,longitude=lon,elevation_m=elevation,
                timezone=timezone,awos_url=url,observation_max_age_minutes=age,
                nearby_max_distance_nm=distance,us_regional_feeds=region,aircraft_file=file("aircraft_file","aircraft.txt"),
                overlay_file=file("overlay_file","overlay.kml"),
                airport_layout_file=file("airport_layout_file",None))


def load_config(path=None, testing=False, demo=False):
    if testing:
        return validate_config(TEST_CONFIG)
    path=Path(path or os.environ.get("PIWOS_CONFIG",DEFAULT_CONFIG)).expanduser()
    if not path.is_file():
        if demo:
            return validate_config(TEST_CONFIG)
        raise ValueError(f"Create {path} from airport.example.json and set your airport coordinates.")
    return validate_config(json.loads(path.read_text(encoding="utf-8")),path.parent)
