"""Public online airport observation adapters.

Accept only a timestamped METAR/SPECI for the selected station. Never infer a
live observation from an undated webpage or another airport's report.
"""
import datetime as dt
import html
import json
import re
import urllib.parse
import urllib.request
from fractions import Fraction

UTC=dt.timezone.utc
AWC_URL="https://aviationweather.gov/api/data/metar"
USER_AGENT="PIWOS-Public/1.0 (airport weather display)"
M_TO_SM=1/1609.344

# WMO codes used by the dashboard. Unrecognized significant phenomena stay
# unknown rather than becoming a falsely clear weather icon.
WX = {"DZ":53,"RA":63,"SN":73,"SG":73,"IC":73,"PL":71,"GR":96,"GS":96,
      "FG":45,"BR":45,"FZFG":48,"FZDZ":57,"FZRA":67,
      "SHRA":81,"SHSN":85,"TS":95,"TSRA":95,"TSSN":95,"TSGR":96}
CLOUD_COVER={"SKC":0,"CLR":0,"NSC":0,"NCD":0,"FEW":25,"SCT":50,"BKN":75,"OVC":100,"VV":100}


def observation_time(group, now):
    day,hour,minute=int(group[:2]),int(group[2:4]),int(group[4:6])
    candidates=[]
    first=now.astimezone(UTC).replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    for month in ((first-dt.timedelta(days=1)).replace(day=1),first,(first+dt.timedelta(days=32)).replace(day=1)):
        try:
            candidates.append(month.replace(day=day,hour=hour,minute=minute))
        except ValueError:
            pass
    if not candidates:
        raise ValueError("Invalid observation timestamp")
    return min(candidates,key=lambda t:abs((t-now).total_seconds()))


def parse_metar(raw, station, now, max_age=75):
    """Return a single coherent observation, in PIWOS units."""
    text=" ".join(raw.upper().strip().rstrip("=").split())
    # Reject forecasts and require the station/time to begin the report.
    match=re.match(r"^(?:(?:METAR|SPECI)\s+)?(?:COR\s+)?"+re.escape(station)+r"\s+(\d{6})Z\b\s*(.*)$",text)
    if not match:
        raise ValueError("Wrong station or missing METAR timestamp")
    stamp=observation_time(match[1],now)
    if not -120 <= (now-stamp).total_seconds() <= max_age*60:
        raise ValueError("Observation stale or future-dated")
    if "NIL" in match[2].split():
        raise ValueError("NIL observation")
    main=re.split(r"\b(?:RMK|TEMPO|BECMG|NOSIG)\b",match[2],maxsplit=1)[0]
    tokens=main.split()
    vals=dict(wind_dir=None,wind_speed=None,gust=None,vis=None,ceiling=None,cloud=None,
              temp=None,dew=None,altimeter=None,weather_code=None,sky_clear=False,
              no_ceiling=False,cloud_estimated=True,visibility_prefix="")
    wind=re.search(r"\b(\d{3}|VRB)(\d{2,3})(?:G(\d{2,3}))?(KT|MPS|KMH)\b",main)
    if wind:
        factor={"KT":1,"MPS":1.94384449,"KMH":1/1.852}[wind[4]]
        vals.update(wind_dir=None if wind[1]=="VRB" else int(wind[1]),wind_speed=int(wind[2])*factor,
                    gust=int(wind[3])*factor if wind[3] else None)
    visibility=re.search(r"(?<!\S)([MP]?)(?:(\d+)\s+)?(\d+/\d+|\d+(?:\.\d+)?)SM\b",main)
    if visibility:
        try:
            v=float(Fraction(visibility[3]))+int(visibility[2] or 0)
        except (ValueError,ZeroDivisionError):
            raise ValueError("Invalid visibility") from None
        vals["vis"]=v
        vals["visibility_prefix"]={"M":"<","P":">","":""}[visibility[1]]
        # Conservatively treat M1SM or M1/4SM as below the reported boundary.
        if visibility[1]=="M":
            vals["category_vis"]=max(0,v-.0001)
    elif "CAVOK" in tokens:
        vals.update(vis=10000*M_TO_SM,visibility_prefix="≥",ceiling=99999,sky_clear=True,no_ceiling=True,cloud=None,weather_code=0)
    else:
        # International METAR visibility is four digits in metres (9999 ≥10 km).
        # Skip runway visual ranges, wind variation, pressure, temperatures.
        v=next((t for t in tokens if re.fullmatch(r"\d{4}",t)),None)
        if v:
            vals.update(vis=(10000 if v=="9999" else int(v))*M_TO_SM,visibility_prefix="≥" if v=="9999" else "")
    clouds=[]
    unknown_ceiling=False
    for token in tokens:
        if token in ("SKC","CLR","NSC","NCD"):
            clouds.append((token,None))
        else:
            layer=re.fullmatch(r"(FEW|SCT|BKN|OVC|VV)(\d{3}|///)(?:CB|TCU)?",token)
            if layer:
                height=int(layer[2])*100 if layer[2].isdigit() else None
                clouds.append((layer[1],height))
                if layer[1] in ("BKN","OVC","VV") and height is None:
                    unknown_ceiling=True
    if clouds:
        ceilings=[h for amount,h in clouds if amount in ("BKN","OVC","VV") and h is not None]
        vals["cloud"]=None if any(amount in ("NSC","NCD") for amount,_ in clouds) else max(CLOUD_COVER[a] for a,_ in clouds)
        if unknown_ceiling:
            vals["ceiling"]=None
        elif ceilings:
            vals["ceiling"]=min(ceilings)
        else:
            vals.update(ceiling=99999,no_ceiling=True,sky_clear=all(a in ("CLR","SKC","NSC","NCD") for a,_ in clouds))
    temp=re.search(r"(?<!\S)(M?\d{2})/(M?\d{2}|//)(?!\S)",main)
    if temp:
        def deg(t):
            return None if t=="//" else -int(t[1:]) if t.startswith("M") else int(t)
        vals.update(temp=deg(temp[1]),dew=deg(temp[2]))
    alt=re.search(r"\b([AQ])(\d{4})\b",main)
    if alt:
        vals["altimeter"]=int(alt[2])/100 if alt[1]=="A" else int(alt[2])*.029529983
    weather=[]
    unknown=False
    for token in tokens:
        code=token.lstrip("+-")
        if code.startswith("VC"):
            code=code[2:]
        if code.startswith("TS"):
            weather.append(96 if "GR" in code or "GS" in code else 95)
        elif code in WX:
            value=WX[code]
            if code=="RA": value=61 if token.startswith("-") else 65 if token.startswith("+") else 63
            if code=="SN": value=71 if token.startswith("-") else 75 if token.startswith("+") else 73
            weather.append(value)
        elif re.fullmatch(r"(?:MI|PR|BC|DR|BL|SH|TS|FZ)?(?:DZ|RA|SN|SG|IC|PL|GR|GS|UP|BR|FG|FU|VA|DU|SA|HZ|PY|PO|SQ|FC|SS|DS){1,3}",code):
            # Mixed or unsupported weather: never present it as clear.
            unknown=True
    if weather:
        vals["weather_code"]=max(weather)
    elif not unknown and vals["vis"] is not None and clouds:
        cover=vals["cloud"]
        vals["weather_code"]=0 if vals["sky_clear"] else 1 if cover==25 else 2 if cover==50 else 3 if cover in (75,100) else None
    # Full airport observations are preferred even if a nonessential field is
    # absent; missing ceiling/visibility must never be treated as VFR.
    if vals["vis"] is None or vals["ceiling"] is None or vals["wind_speed"] is None:
        raise ValueError("Observation missing required ceiling, visibility or wind")
    if not 0<=vals["wind_speed"]<=200 or (vals["wind_dir"] is not None and not 0<=vals["wind_dir"]<=360):
        raise ValueError("Invalid wind")
    if vals["altimeter"] is not None and not 25<=vals["altimeter"]<=34:
        vals["altimeter"]=None
    if vals["dew"] is not None and vals["temp"] is not None and vals["dew"]>vals["temp"]+1:
        vals["dew"]=None
    vals["raw_report"]=text
    return stamp,vals


def parse_payload(payload, station, now, max_age=75, source="AWC METAR"):
    """Read AWC JSON or an airport-published raw METAR/plain HTML text."""
    if len(payload)>1_000_000:
        raise ValueError("Observation response too large")
    body=payload.decode("utf-8-sig",errors="replace")
    try:
        data=json.loads(body)
    except ValueError:
        data=None
    reports=[]
    if isinstance(data,dict):
        data=[data]
    if isinstance(data,list):
        for row in data:
            if not isinstance(row,dict):
                continue
            raw=row.get("rawOb") or row.get("metar") or row.get("raw_text")
            if isinstance(raw,str):
                reports.append(raw)
    else:
        # HTML must contain an actual METAR/SPECI, not arbitrary decoded
        # labels; airport-specific websites can expose a plain text URL.
        body=re.sub(r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>"," ",body,flags=re.I|re.S)
        body=html.unescape(re.sub(r"<[^>]*>","\n",body))
        pattern=rf"(?im)^[ \t]*(?:(?:METAR|SPECI)[ \t]+)?(?:COR[ \t]+)?{re.escape(station)}[ \t]+\d{{6}}Z[^=\r\n]*"
        for m in re.finditer(pattern,body):
            # Reject a line explicitly preceded by TAF.
            if re.search(r"\bTAF(?:\s+AMD|\s+COR)?\s*$",body[max(0,m.start()-16):m.start()],re.I):
                continue
            reports.append(m.group(0))
    valid=[]
    for raw in reports:
        try:
            stamp,values=parse_metar(raw,station,now,max_age)
            values["source"]=source
            valid.append((stamp,values))
        except ValueError:
            continue
    if not valid:
        raise ValueError("No fresh, complete observation for configured airport")
    return max(valid,key=lambda row:row[0])


def retrieve(url):
    request=urllib.request.Request(url,headers={"User-Agent":USER_AGENT,"Accept":"application/json, text/plain, text/html"})
    with urllib.request.urlopen(request,timeout=15) as response:
        return response.read(1_000_001)


def fetch_observation(config, now, get=retrieve):
    """Airport URL first; official worldwide AWC METAR second."""
    station=config["icao"]
    age=config["observation_max_age_minutes"]
    sources=[]
    if config.get("awos_url"):
        sources.append((config["awos_url"],"Airport online AWOS"))
    sources.append((AWC_URL+"?"+urllib.parse.urlencode({"ids":station,"format":"json"}),"AWC METAR"))
    last=None
    for url,source in sources:
        try:
            return parse_payload(get(url),station,now,age,source)
        except (OSError,ValueError) as exc:
            last=exc
    raise ValueError("No usable online airport observation") from last
