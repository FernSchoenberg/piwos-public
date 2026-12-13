"""Build an offline airport lookup from public-domain OurAirports data.
Time zones derived with timezonefinder (timezone boundary data: ODbL).
"""
import csv
import io
import urllib.request
from pathlib import Path
from timezonefinder import TimezoneFinder

URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"

def main():
    with urllib.request.urlopen(URL, timeout=90) as response:
        source = response.read(100_000_000).decode("utf-8-sig")
    finder = TimezoneFinder()
    keys = ["ident", "gps_code", "local_code", "name", "latitude", "longitude", "elevation_m", "timezone"]
    with Path("airport_lookup.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        for row in csv.DictReader(io.StringIO(source)):
            if row["type"] == "closed":
                continue
            lat, lon = float(row["latitude_deg"]), float(row["longitude_deg"])
            zone = finder.timezone_at(lat=lat, lng=lon) or "UTC"
            writer.writerow(dict(ident=row["ident"], gps_code=row["gps_code"], local_code=row["local_code"],
                                 name=row["name"], latitude=lat, longitude=lon,
                                 elevation_m=round(float(row["elevation_ft"])*0.3048, 1) if row["elevation_ft"] else "",
                                 timezone=zone))

if __name__ == "__main__":
    main()
