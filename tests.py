"""PIWOS offline regression tests.

Run with python piwos.py --test (also used by the updater).
The runner supplies the exact application namespace from the tested revision.
"""

def contrast_ratio(color1, color2):
    """WCAG relative luminance contrast; tested for all text/control pairs."""
    def luminance(color):
        rgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        rgb = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
        return sum(v * weight for v, weight in zip(rgb, (0.2126, 0.7152, 0.0722)))
    l1, l2 = sorted((luminance(color1), luminance(color2)))
    return (l2 + 0.05) / (l1 + 0.05)


def daylight_entries(now):
    return daylight_schedule(now)[0]


def run_tests():
    # Schedule uses local Eastern time, including crossing midnight and DST.
    d = DEFAULT_DIMMING.copy()
    for month in (1,7):
        for hour,minute,expected in ((21,59,1),(22,0,.75),(23,59,.75),(0,0,.75),(3,59,.75),(4,0,1)):
            local = dt.datetime(2026,month,15,hour,minute,tzinfo=LOCAL_ZONE)
            assert display_brightness(local.astimezone(UTC),d) == expected
    assert display_brightness(dt.datetime(2026,1,15,23,tzinfo=LOCAL_ZONE),dict(d,enabled=False)) == 1
    assert not dim_active(dt.datetime(2026,1,15,23,tzinfo=LOCAL_ZONE),dict(d,start=0,end=0))
    assert dim_active(dt.datetime(2026,1,15,12,tzinfo=LOCAL_ZONE),dict(d,start=600,end=780))
    assert adjusted_dim_setting(d,"60","start")["start"] == 23*60
    assert adjusted_dim_setting(dict(d,end=0),"-1","end")["end"] == 1439
    assert adjusted_dim_setting(dict(d,percent=50),"reset") == d
    assert d["percent"] == 25
    assert display_brightness(dt.datetime(2026,1,15,23,tzinfo=LOCAL_ZONE),dict(d,percent=0)) == 1
    assert display_brightness(dt.datetime(2026,1,15,23,tzinfo=LOCAL_ZONE),dict(d,percent=90)) == .1
    assert adjusted_dim_setting(d,"toggle")["enabled"] is False
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)/"conf"/"dimming.json"
        assert load_dimming(path) == d
        new = dict(d,start=21*60+30,percent=62)
        save_dimming(new,path)
        assert load_dimming(path) == new
    assert logo_size(1280,720,25,68) == 64
    assert logo_size(320,320,11,180) == 28
    assert logo_size(320,320,11,290) == 0
    assert logo_size(2560,1440,50,130) == 128
    # A tiny image fixture tests resizing/compositing without a Tk display or
    # the real PNG (the updater validates a temporary copy of this script).
    class LogoPhoto:
        def __init__(self):
            self.tk = self
        def __str__(self):
            return "test-logo"
        def call(self,*args):
            assert args[1:] == ("data","-background","#1d3529")
            return (("#ffffff","#1d3529"),("#1d3529","#ffffff"))
        def splitlist(self,value):
            return value
        def width(self):
            return 2
        def height(self):
            return 2
    image = LogoPhoto()
    assert logo_ppm(image,2,"#1d3529",1) == b"P6\n2 2\n255\n"+bytes.fromhex("ffffff1d35291d3529ffffff")
    assert logo_ppm(image,2,"#1d3529",.75) == b"P6\n2 2\n255\n"+bytes.fromhex("bfbfbf16281f16281fbfbfbf")
    assert logo_ppm(image,1,"#1d3529",1) == b"P6\n1 1\n255\n"+bytes([142,154,148])
    assert len(logo_ppm(image,4,"#1d3529",1)) == len(b"P6\n4 4\n255\n")+4*4*3
    assert logo_safe_text_y(68,385,[522,508],[34,90],[8],25,64) == 68
    assert logo_safe_text_y(50,160,[260],[24],[],11,28) == 50
    assert logo_safe_text_y(30,160,[260],[24],[],11,28) == 43
    assert dim_color("#ffffff",.5) == "#808080"
    assert dim_color("#20382B",.5) == "#101c16"
    assert dim_color("#123456",1) == "#123456"
    sample_ppm = b"P6\n2 1\n255\n" + bytes([255,128,0,10,32,255])
    assert dim_ppm(sample_ppm,.5) == b"P6\n2 1\n255\n"+bytes([128,64,0,5,16,128])

    class PhotoSource:
        def __init__(self, fallback=False):
            self.tk = self
            self.fallback = fallback
        def __str__(self):
            return "sample"
        def call(self,*args):
            if "-format" in args:
                return b"invalid" if self.fallback else sample_ppm
            return (("#ff8000","#0a20ff"),)
        def splitlist(self,value):
            return value
        def width(self):
            return 2
        def height(self):
            return 1
    class FakePhotoTk:
        TclError = ValueError
        @staticmethod
        def PhotoImage(data,format):
            assert format == "ppm"
            return data
    for fallback in (False,True):
        assert dim_photo(PhotoSource(fallback),FakePhotoTk,.5) == dim_ppm(sample_ppm,.5)
        assert dim_photo(PhotoSource(fallback),FakePhotoTk,.5,dark_map=True) == dark_map_ppm(sample_ppm,.5)
    assert sum(dark_map_color(242,239,230))<150
    assert sum(dark_map_color(10,10,10))>450
    blue=dark_map_color(170,211,223)
    assert blue[2]>blue[1]>blue[0]
    assert sum(dark_map_color(255,255,255))>sum(dark_map_color(242,239,230))


    # Solar event order, date selection, automatic DST and hiding passed events.
    winter = daylight_for_date(dt.date(2026,11,28))
    summer = daylight_for_date(dt.date(2026,6,21))
    ordered = ["dawn", "sunrise", "sunset", "dusk"]
    assert winter["dawn"] < winter["sunrise"] < winter["sunset"] < winter["dusk"]
    assert summer["sunrise"].utcoffset() == dt.timedelta(hours=-4)
    assert winter["sunrise"].utcoffset() == dt.timedelta(hours=-5)
    assert 6 <= winter["sunrise"].hour <= 8 and 16 <= winter["sunset"].hour <= 17
    assert 5 <= summer["sunrise"].hour <= 6 and 20 <= summer["sunset"].hour <= 21
    for i,key in enumerate(ordered):
        assert [k for k,_,_ in daylight_entries(winter[key]-dt.timedelta(seconds=1))] == ordered[i:]
        assert [k for k,_,_ in daylight_entries(winter[key])] == (ordered[i+1:] or ordered)
    after_dusk, tomorrow_heading = daylight_schedule(winter["dusk"])
    assert tomorrow_heading == "TOMORROW · SUNDAY NOV 29"
    assert daylight_schedule(daylight_for_date(dt.date(2026,12,31))["dusk"])[1] == "TOMORROW · FRIDAY JAN 1"
    assert daylight_schedule(daylight_for_date(dt.date(2026,11,29))["dusk"])[1] == "TOMORROW · MONDAY NOV 30"
    tomorrow = daylight_for_date(dt.date(2026,11,29))
    assert [value for _,_,value in after_dusk] == [
        (tomorrow[key]+dt.timedelta(seconds=30)).strftime("%H:%M %Z") for key in ordered]
    assert [name for _,name,_ in after_dusk] == ["CIVIL DAWN","SUNRISE","SUNSET","CIVIL DUSK"]
    midnight, today_heading = daylight_schedule(dt.datetime(2026,11,29,0,1,tzinfo=LOCAL_ZONE))
    assert not today_heading and midnight == after_dusk

    class DaylightFont:
        def configure(self,size):
            self.size = abs(size)
        def measure(self,text):
            return len(text)*self.size*.6
        def metrics(self,name):
            return self.size+2
    class DaylightCanvas:
        def __init__(self):
            self.texts=[]
        def create_text(self,x,y,**kw):
            self.texts.append((x,y,kw["text"],kw.get("anchor")))
        def __getattr__(self,name):
            return lambda *args,**kwargs:None
    for heading in ("",tomorrow_heading):
        lf,tf=DaylightFont(),DaylightFont()
        metrics=daylight_metrics(after_dusk,lf,tf,28,650,heading)
        mock=DaylightCanvas()
        draw_daylight_row(mock,after_dusk,metrics,350,100,lf,tf,"#ffffff")
        headings=[t for t in mock.texts if t[2].startswith("TOMORROW")]
        assert len(headings)==int(bool(heading))
        if heading:
            assert headings[0]==(350,100,heading,"n")
            assert all(y>100 for x,y,value,anchor in mock.texts if value!=heading)
            assert metrics[-2]>0
        else:
            assert metrics[-2]==0
        assert len(mock.texts)==8+int(bool(heading))
    assert all("EST" in value for _,_,value in daylight_entries(winter["sunrise"]))
    assert all("EDT" in value for _,_,value in daylight_entries(summer["sunrise"]))
    for day in (dt.date(2026,3,8),dt.date(2026,11,1)):
        assert len(daylight_for_date(day)) == 4
    # After dusk on the night preceding the spring/fall DST transition,
    # tomorrow's clock labels use the offset of the actual event.
    for day,zone in ((dt.date(2026,3,7),"EDT"),(dt.date(2026,10,31),"EST")):
        entries = daylight_entries(daylight_for_date(day)["dusk"])
        assert [k for k,_,_ in entries] == ordered
        assert all(value.endswith(zone) for _,_,value in entries)

    # Watchlist reports and 15-second automatic page switching.
    # Self-tests must run even from the updater's isolated temporary Python
    # file and must not depend on the user's mutable watchlist.
    assert watch_hex("N1") == "a00001"
    assert watch_hex("N99999") == "adf7c7"
    assert int(watch_hex("N1234A"),16) == int(watch_hex("N1234"),16)+1
    assert int(watch_hex("N12340"),16) == int(watch_hex("N1234"),16)+25
    with tempfile.TemporaryDirectory() as tmp:
        default = Path(tmp)/"aircraft.txt"
        override = Path(tmp)/"local.txt"
        default.write_text("N12AB\nn1234z\n# comment\nN12AB # duplicate\n\n")
        assert set(load_aircraft(default,override).values()) == {"N12AB","N1234Z"}
        override.write_text("N1\n")
        assert list(load_aircraft(default,override).values()) == ["N1"]
        override.write_text("")
        assert load_aircraft(default,override) == {}
        override.write_text("N00000\n")
        try:
            load_aircraft(default,override)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid registration accepted")
    fixture_regs = ["N10001", "N10002", "N10003", "N10004", "N10005"]
    fixture_watch = {watch_hex(reg):reg for reg in fixture_regs}
    stamp = now_utc()
    good = dict(hex=watch_hex("N10001"), r="N10001", alt_baro=2500,
                lat=LAT+.1, lon=LON, seen=1, seen_pos=2, gs=105, track=90)
    records = [
        good, dict(good, hex=watch_hex("N10002"), r="N10002", alt_baro="ground"),
        dict(good, hex=watch_hex("N10003"), r="N10003", seen=60),
        dict(good, hex="abcdef", r="N12345"),
        dict(good, hex=watch_hex("N10004"), r="N10004", seen_pos=60),
        dict(good, hex=watch_hex("N10005"), r="N12345"),
        dict(good, seen=3),
    ]
    sample = parse_adsb(json.dumps({"ac": records, "now": stamp.timestamp()*1000}), stamp, fixture_watch)
    feed = Feed(sample, stamp, "OK")
    flights = active_aircraft(feed, stamp)
    assert [a["reg"] for a in flights] == ["N10001", "N10004"]
    assert flights[0]["lat"] is not None and flights[1]["lat"] is None
    assert sample.values["grounded"] == ["N10002"]
    aircraft=flights[0]
    assert aircraft["ident"] == aircraft["reg"]
    # Parse the area endpoint separately; watchlist reports must never be
    # treated as background traffic, even if they appear in both responses.
    area = dict(hex="abcdef",r="N12345",flight=" n12345  ",t="C172",alt_baro=14999,
                lat=LAT+.03,lon=LON+.03,seen=1,seen_pos=1,track=90)
    raw_area=[area,dict(area,seen=3),dict(area,hex="abcdea",r="N90002",flight=" dal1234 ",t="B738",alt_baro=14900),
              dict(area,hex="abcdeb",alt_baro=15000),dict(area,hex="abcdec",alt_baro=18000),
              dict(area,hex="abcded",alt_baro="ground"),dict(area,hex="abcdee",on_ground=True),
              dict(area,hex="aabbcc",seen=40),dict(area,hex="aabbcd",seen_pos=40),
              dict(area,hex="aabbce",lat=None),dict(area,hex="aabbcf",alt_baro=None),
              dict(area,hex="aabbaa",category="C2"),dict(area,hex="aabbab",r=None,flight="bad!id",t=None),
              dict(good,t="DA40"),dict(area,hex="aabbbc",r="N10001")]
    scope_sample=parse_local_adsb(json.dumps({"ac":raw_area,"now":stamp.timestamp()*1000}),stamp,fixture_watch)
    scope_feed=Feed(scope_sample,stamp,"OK")
    local=active_aircraft(scope_feed,stamp)
    assert {ac["hex"] for ac in local}=={"abcdef","abcdea","aabbab","abcdeb","abcdec"}
    assert {ac["type_code"] for ac in local}=={"C172","B738",None}
    by_hex={ac["hex"]:ac for ac in local}
    assert by_hex["abcdef"]["seen"]==1 and by_hex["abcdef"]["ident"]=="N12345"
    assert by_hex["abcdea"]["reg"]=="N90002" and by_hex["abcdea"]["ident"]=="DAL1234"
    assert by_hex["aabbab"]["reg"]=="AABBAB" and by_hex["aabbab"]["ident"] is None
    assert local_traffic_labels(by_hex["aabbab"],True)[0]=="HEX AABBAB\nUNK"
    assert local_traffic_labels(by_hex["abcdef"],True)[0]=="N12345\nC172"
    assert active_aircraft(scope_feed,stamp+dt.timedelta(seconds=36)) is None
    assert not active_aircraft(Feed(parse_local_adsb('{"aircraft":[]}',stamp,fixture_watch),stamp,"OK"),stamp)
    typed_watch=active_aircraft(Feed(parse_adsb(json.dumps({"ac":[dict(good,t="DA40")]}),stamp,fixture_watch),stamp,"OK"),stamp)
    assert typed_watch[0]["type_code"]=="DA40"
    for code,style in (("C172","single"),("DA40","single"),("PA28","single"),("BE36","single"),
                       ("DA42","twin"),("P06T","twin"),("B738","airliner"),("E75L","airliner"),
                       ("C56X","jet"),("C525","jet"),("BE40","jet"),("R44","helicopter"),("GLID","glider"),
                       (None,"generic")):
        assert aircraft_icon_style(code)==style,(code,aircraft_icon_style(code))
    # Original PNG assets, five classes, rotorcraft category fallback, and military flag.
    for code,kind in (("C172","ga-single"),("BE36","ga-single"),("SF50","ga-single"),
                      ("DA42","ga-multi"),("C525","ga-multi"),("B738","airliner"),
                      ("AT76","airliner"),("F16","military"),("C130","military"),
                      ("R44","helicopter"),("B407","helicopter"),("H145","helicopter")):
        assert aircraft_asset_kind({"type_code":code})==kind
    assert aircraft_asset_kind({"category":"A7"})=="helicopter"
    assert aircraft_asset_kind({"type_code":"B738","military":True})=="military"
    assert adsb_icon_metadata({"dbFlags":1,"category":"A7"})=={"military":True,"category":"A7"}
    for kind in AIRCRAFT_ASSETS:
        dimension,pixels=aircraft_asset_pixels(kind)
        assert dimension==48 and len(pixels)==48*48*4
        assert 0 in pixels[3::4] and 255 in pixels[3::4]
        north=aircraft_sprite_png(kind,32,0,"#ffb13b","#483a21")
        east=aircraft_sprite_png(kind,32,90,"#ffb13b","#483a21")
        assert north.startswith(b"\x89PNG") and east!=north
        assert aircraft_sprite_png(kind,32,0,"#ffb13b","#483a21") is north

    # Use the configured airport rather than a bundled geographic location.
    namespace=fetch_local_adsb.__globals__
    saved={key:namespace[key] for key in ("LAT","LON","adsb_request","load_aircraft")}
    requests=[]
    try:
        namespace["adsb_request"]=lambda url: requests.append(url) or b'{"ac":[]}'
        namespace["load_aircraft"]=lambda: {}
        for latitude,longitude in ((-33.0,151.0),(52.0,179.7)):
            namespace["LAT"],namespace["LON"]=latitude,longitude
            custom_view=(10,*mercator(latitude,longitude))
            radius=local_scope_radius(custom_view,1280,720)
            assert 5<=radius<=250
            fetch_local_adsb(radius)
            assert requests[-1]==ADSB_AREA_URL.format(lat=latitude,lon=longitude,radius=radius)
            assert map_xy(custom_view,1280,720,latitude,longitude)==(640,360)
    finally:
        namespace.update(saved)
    # Only watched aircraft drive rotation; local traffic is a separate feed.
    assert radar_cycle([],100,None)==(False,None)
    assert radar_cycle([object()],100,90,precipitation=True,enabled=False)==(False,None)
    # Deterministic UTC dates keep quota tests valid during calendar rollovers.
    traffic_now=dt.datetime(2026,6,10,12,0,tzinfo=UTC)
    traffic_data=dict(ident=aircraft["ident"],status="ACTIVE",arrival="KZZY",
                      lat=aircraft["lat"],lon=aircraft["lon"],
                      updated_at=traffic_now.isoformat(),position_ts=traffic_now.isoformat())
    assert parse_destination(json.dumps(traffic_data),aircraft,traffic_now)=="KZZY"
    for bad in (dict(traffic_data,status="COMPLETED"),dict(traffic_data,ident="N12345"),
                dict(traffic_data,arrival="ZZZZ"),dict(traffic_data,lat=0),
                dict(traffic_data,position_ts=(traffic_now-dt.timedelta(minutes=11)).isoformat())):
        assert parse_destination(json.dumps(bad),aircraft,traffic_now) is None
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"traffic.json"
        reg=aircraft["reg"]
        with TrafficLedger(path) as ledger:
            assert ledger.reserve(aircraft,traffic_now)
            # An attempted request counts even when there is no destination.
            assert not ledger.reserve(aircraft,traffic_now)
            assert ledger.state["month_count"]==1
            ledger.sessions[reg]["destination"]="KZZY"
            ledger.save()
        with TrafficLedger(path) as ledger:
            assert not ledger.reserve(aircraft,traffic_now)
            assert ledger.destinations(traffic_now)[reg]["destination"]=="KZZY"
            destination_feed=Feed(Sample(traffic_now,{"destinations":ledger.destinations(traffic_now)}),traffic_now,"OK")
            assert attach_destinations([aircraft],destination_feed,traffic_now)[0]["destination"]=="KZZY"
            assert "destination" not in attach_destinations([aircraft],destination_feed,traffic_now,{reg:traffic_now.timestamp()})[0]
            later=traffic_now+dt.timedelta(minutes=5)
            ledger.observe([],[],later)
            assert not ledger.reserve(aircraft,later)
            assert ledger.observe([aircraft],[],later)
            assert not ledger.destinations(later)
            assert ledger.observe([],[reg],later)
            ledger.save()
        with TrafficLedger(path) as ledger:
            assert ledger.reserve(aircraft,later)
            assert ledger.state["month_count"]==2
            # Ground again; daily and monthly caps must prevent further spending.
            assert ledger.observe([],[reg],later)
            ledger.state["day_count"]=TRAFFIC_DAY_LIMIT
            assert not ledger.reserve(aircraft,later)
            tomorrow=later+dt.timedelta(days=1)
            assert ledger.reserve(aircraft,tomorrow)
            assert ledger.state["day_count"]==1
            assert ledger.observe([],[reg],tomorrow)
            ledger.state["month_count"]=TRAFFIC_MONTH_LIMIT
            assert not ledger.reserve(aircraft,tomorrow)
            ledger.save()
        with TrafficLedger(path) as ledger:
            assert ledger.state["month_count"]==TRAFFIC_MONTH_LIMIT
            assert not ledger.reserve(aircraft,tomorrow)
            month_after=dt.datetime(2026,7,1,12,0,tzinfo=UTC)
            assert ledger.reserve(aircraft,month_after)
            assert ledger.state["month_count"]==1
    assert active_aircraft(feed, stamp+dt.timedelta(seconds=36)) is None
    assert "unavailable" in adsb_footer(feed, stamp+dt.timedelta(seconds=36))
    empty = Feed(parse_adsb('{"ac":[]}', stamp, fixture_watch), stamp, "OK")
    assert adsb_footer(empty, stamp) == "ADS-B: No watched aircraft flying"
    assert "2 watched" in adsb_footer(feed, stamp)
    assert radar_cycle(flights, 100, None) == (True, 100)
    assert radar_cycle(flights, 114.9, 100) == (True, 100)
    assert radar_cycle(flights, 115, 100) == (False, 100)
    assert radar_cycle(flights, 130, 100) == (True, 100)
    assert radar_cycle(flights, 109.9, 100, 10) == (True, 100)
    assert radar_cycle(flights, 110, 100, 10) == (False, 100)
    assert radar_cycle(flights, 120, 100, 10) == (True, 100)
    assert adjusted_page_delay(15, "5") == 20
    assert adjusted_page_delay(1, "-5") == 1
    assert adjusted_page_delay(299, "5") == 300
    assert adjusted_page_delay(99, "reset") == 15
    assert adjusted_local_traffic_ceiling(15000,"5000")==20000
    assert adjusted_local_traffic_ceiling(15000,"-1000")==14000
    assert adjusted_local_traffic_ceiling(1000,"-5000")==1000
    assert adjusted_local_traffic_ceiling(64000,"5000")==65000
    assert adjusted_local_traffic_ceiling(31000,"reset")==15000
    with tempfile.TemporaryDirectory() as tmp:
        setting = Path(tmp)/"config"/"page-delay"
        assert load_page_delay(setting) == 15
        save_page_delay(22, setting)
        assert load_page_delay(setting) == 22
        setting.write_text("invalid")
        assert load_page_delay(setting) == 15
        ceiling=Path(tmp)/"config"/"local-traffic-ceiling-ft"
        assert load_local_traffic_ceiling(ceiling)==15000
        save_local_traffic_ceiling(29000,ceiling)
        assert load_local_traffic_ceiling(ceiling)==29000
        for invalid in ("invalid","-1","66000"):
            ceiling.write_text(invalid)
            assert load_local_traffic_ceiling(ceiling)==15000
        labels = Path(tmp)/"config"/"landmark-labels"
        assert load_landmark_labels(labels)
        save_landmark_labels(False, labels)
        assert not load_landmark_labels(labels)
        save_landmark_labels(True, labels)
        assert load_landmark_labels(labels)
    assert radar_cycle([], 131, 100) == (False, None)
    assert radar_cycle(None, 131, 100) == (False, None)
    # Precipitation alone rotates the pages, including with an unavailable
    # ADS-B feed. When both triggers stop, return to weather immediately.
    assert radar_cycle([],100,None,15,True)==(True,100)
    assert radar_cycle(None,115,100,15,True)==(False,100)
    assert radar_cycle(flights,130,100,15,True)==(True,100)
    assert radar_cycle([],131,100,15,False)==(False,None)
    radar_pixels=bytearray(RAIN_RADAR_WIDTH*RAIN_RADAR_HEIGHT)
    assert not radar_echo_nearby(radar_pixels)
    ac_col=round((LON-RAIN_RADAR_WEST)/RAIN_RADAR_STEP)
    ac_row=round((RAIN_RADAR_NORTH-LAT)/RAIN_RADAR_STEP)
    center=ac_row*RAIN_RADAR_WIDTH+ac_col
    radar_pixels[center:center+RAIN_RADAR_MIN_CELLS]=bytes([9]*RAIN_RADAR_MIN_CELLS)
    assert not radar_echo_nearby(radar_pixels)  # weak echoes alone
    radar_pixels[center:center+RAIN_RADAR_MIN_CELLS]=bytes([10]*RAIN_RADAR_MIN_CELLS)
    assert radar_echo_nearby(radar_pixels)
    radar_pixels[0:RAIN_RADAR_MIN_CELLS]=bytes([20]*RAIN_RADAR_MIN_CELLS)
    assert radar_echo_nearby(radar_pixels)
    # Build a realistic transparent-layer fixture with the original N0R
    # palette markers and a controlled generation time.
    palette=bytearray(768)
    palette[30:33]=b"\x00\xff\x00"
    palette[48:51]=b"\xff\x00\x00"
    rad_raw=(b"\x89PNG\r\n\x1a\n"+
        radar_png_chunk(b"IHDR",struct.pack(">IIBBBBB",RAIN_RADAR_WIDTH,RAIN_RADAR_HEIGHT,8,3,0,0,0))+
        radar_png_chunk(b"tEXt",b"gentime\x00"+stamp.isoformat().encode("ascii"))+
        radar_png_chunk(b"PLTE",bytes(palette))+
        radar_png_chunk(b"IDAT",zlib.compress(b"".join(
            b"\0"+radar_pixels[i:i+RAIN_RADAR_WIDTH]
            for i in range(0,len(radar_pixels),RAIN_RADAR_WIDTH)),1))+
        radar_png_chunk(b"IEND",b""))
    rad_frame=decode_rain_radar(rad_raw)
    assert rad_frame.valid==stamp and rad_frame.nearby
    assert fresh_rain_radar(rad_frame,stamp+dt.timedelta(minutes=15)) is rad_frame
    assert not rain_radar_age_text(rad_frame,stamp+dt.timedelta(minutes=15))
    assert fresh_rain_radar(rad_frame,stamp+dt.timedelta(minutes=15,seconds=1)) is rad_frame
    assert rain_radar_age_text(rad_frame,stamp+dt.timedelta(minutes=15,seconds=1))=="15 min old"
    assert fresh_rain_radar(rad_frame,stamp+dt.timedelta(minutes=60)) is rad_frame
    assert fresh_rain_radar(rad_frame,stamp+dt.timedelta(minutes=60,seconds=1)) is None
    assert fresh_rain_radar(rad_frame,stamp-dt.timedelta(minutes=2)) is None
    assert "Echoes within 30 NM" in rain_radar_footer(Feed(rad_frame,stamp,"OK"),stamp)
    assert "16 min old" in rain_radar_footer(Feed(rad_frame,stamp,"OK"),stamp+dt.timedelta(minutes=16))
    assert "stale" not in rain_radar_footer(Feed(rad_frame,stamp,"OK"),stamp+dt.timedelta(minutes=60))
    assert "stale" in rain_radar_footer(Feed(rad_frame,stamp,"OK"),stamp+dt.timedelta(minutes=61))
    assert "61 min old" in rain_radar_footer(Feed(rad_frame,stamp,"OK"),stamp+dt.timedelta(minutes=61))
    history={stamp-dt.timedelta(minutes=i*5):RainRadarFrame(stamp-dt.timedelta(minutes=i*5),rad_frame.pixels_zlib,True)
             for i in range(1,6)}
    loop=attach_radar_history(rad_frame,history)
    frames=rain_radar_frames(loop,stamp)
    assert len(frames)==6 and frames[0].valid==stamp-dt.timedelta(minutes=25)
    assert frames[-1].valid==stamp and radar_animation_frame(frames,0)==frames[0]
    assert radar_animation_frame(frames,.75)==frames[1]
    assert radar_animation_frame(frames,4.0)==frames[-1]
    assert radar_animation_frame(frames,5.49)==frames[-1]
    assert radar_animation_frame(frames,5.50)==frames[0]
    assert len(rain_radar_frames(loop,stamp+dt.timedelta(minutes=50)))==3
    assert not rain_radar_frames(loop,stamp+dt.timedelta(minutes=61))
    assert radar_animation_frame((),0) is None
    for bad in (rad_raw[:-9],b"not a PNG"):
        try:
            decode_rain_radar(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("Broken radar must not report clear skies")
    # With the airport at the center of a map, the echo at its actual grid
    # position must project into the center pixel; the rest is transparent.
    mx,my=mercator(LAT,LON)
    layer=radar_layer_png(rad_frame,(12,mx,my),101,101,.75)
    pos=8
    chunks={}
    while pos<len(layer):
        n,k=struct.unpack_from(">I4s",layer,pos)
        chunks[k]=layer[pos+8:pos+8+n]
        pos+=12+n
    data=zlib.decompress(chunks[b"IDAT"])
    assert data[50*102+51]==10 and data[1]==0
    assert chunks[b"tRNS"][0]==0 and 0<chunks[b"tRNS"][10]<255
    assert chunks[b"PLTE"][30:33]==bytes.fromhex(dim_color(RAIN_RADAR_COLORS[10][0],.75)[1:])
    radar_pixels[center:center+RAIN_RADAR_MIN_CELLS]=bytes(RAIN_RADAR_MIN_CELLS)
    assert not radar_echo_nearby(radar_pixels)  # distant echoes do not trigger configured airport
    del radar_pixels,rad_raw
    assert 5.9 < radar_distance_nm(LAT+.1,LON) < 6.1
    try:
        parse_adsb(json.dumps({"ac": records, "now": stamp.timestamp()-120}), stamp, fixture_watch)
    except ValueError:
        pass
    else:
        raise AssertionError("Stale ADS-B payload accepted")

    class MapCanvas:
        def __init__(self):
            self.texts = []
            self.text_fonts = {}
            self.orange_markers = 0
        def create_text(self, *args, **kwargs):
            self.texts.append(kwargs["text"])
            self.text_fonts[kwargs["text"]] = kwargs["font"]
        def create_oval(self, *args, **kwargs):
            if kwargs.get("fill") == "#e65100":
                self.orange_markers += 1
        def __getattr__(self, name):
            if name.startswith("create_") or name == "delete":
                return lambda *args, **kwargs: None
            raise AttributeError(name)

    # Scope is restricted to the configured airport overview AND actual displayed viewport.
    scope_view=(12,*mercator(LAT,LON))
    assert 5<=local_scope_radius(scope_view,640,480)<=250
    assert local_scope_radius(scope_view,1280,960)>=local_scope_radius(scope_view,640,480)
    contact=dict(by_hex["abcdef"],reg="N90001",ident="TST1234",type_code="C172",lat=LAT+.02,lon=LON+.04,altitude=2500)
    far_contact=dict(contact,reg="N90002",lat=LAT+2)
    high_contact=dict(contact,reg="N90003",altitude=15000)
    assert visible_local_aircraft([contact,far_contact,high_contact],scope_view,scope_view,640,480)==[contact]
    assert visible_local_aircraft([contact],scope_view,scope_view,640,480,[contact])==[]
    assert visible_local_aircraft([contact,high_contact],scope_view,scope_view,640,480,ceiling_ft=20000)==[contact,high_contact]
    assert visible_local_aircraft([contact,high_contact],scope_view,scope_view,640,480,ceiling_ft=2500)==[]
    assert visible_local_aircraft([high_contact],scope_view,scope_view,640,480,[high_contact],ceiling_ft=20000)==[]
    assert visible_local_aircraft([contact],scope_view,(14,*mercator(LAT+2,LON)),640,480)==[]
    # Background labels show registration, reported distinct callsign and type,
    # without adding the contact to the watchlist roster or off-map pins.
    for dark_mode in (False,True):
        for mini in (False,True):
            mock=MapCanvas()
            draw_local_traffic(mock,640,480,scope_view,[contact],12,[],"local",dark_mode,mini)
            expected="C172" if mini else "C172  2,500 ft"
            assert any("N90001" in line and "TST1234" in line and expected in line for line in mock.texts)
            assert "N90001" in local_traffic_labels(dict(contact,ident=None),mini)[0]
            assert all(label.count("N90001")==1 for label in local_traffic_labels(dict(contact,ident="N90001"),mini))
            mock=MapCanvas()
            draw_local_traffic(mock,640,480,scope_view,[dict(contact,type_code=None)],12,[],"local",dark_mode,mini)
            assert any("UNK" in line and "N90001" in line for line in mock.texts)
    mock=MapCanvas()
    map_overlays(mock,1280,720,[],scope_view,stamp,True,False,True,True,
                 local_traffic=[contact])
    assert any("1 local" in line for line in mock.texts)
    assert any("C172" in line and "N90001" in line for line in mock.texts)
    assert not any("TRACKED AIRCRAFT" in line for line in mock.texts)

    fixture_kml = """<kml xmlns="http://www.opengis.net/kml/2.2"><Document>
        <Placemark><name>Practice Area 1</name><Polygon><outerBoundaryIs><LinearRing>
        <coordinates>-75.73,39.90,0 -75.34,39.73,0 -74.34,39.92,0 -75.73,39.90,0</coordinates>
        </LinearRing></outerBoundaryIs></Polygon></Placemark>
        <Placemark><name>Practice Area 1</name><Point><coordinates>-75.07,39.86,0</coordinates></Point></Placemark>
        <Placemark><name>Landmark</name><Point><coordinates>-74.99,40.04,0</coordinates></Point></Placemark>
        </Document></kml>"""
    overlay = parse_practice_overlay(fixture_kml)
    assert len(overlay.polygons)==1 and len(overlay.points)==2
    assert overlay.polygons[0][1][0] == (39.90,-75.73)
    # The orange point markers and green practice-area label stay visible.
    label_view = map_view(overlay,1280,720)
    # No airport-specific runway geometry is included by default.
    for width,height,mini in ((1280,720,False),(320,320,True),(2560,1440,False)):
        rv=map_view(overlay,width,height,mini)
        assert airport_geometry_pixels(rv,width,height,mini)==((),(),(),())
    for show in (True, False):
        mock = MapCanvas()
        draw_practice_overlay(mock,1280,720,label_view,overlay,False,[],"test",show)
        assert mock.orange_markers == 1
        assert "Practice Area 1" in mock.texts
        assert ("Landmark" in mock.texts) == show
        if show:
            assert mock.text_fonts["Landmark"][1] == -5
    for width, height, mini in ((1280,720,False),(320,320,False),(480,400,True),(2560,1440,False)):
        view = map_view(overlay,width,height,mini)
        if (width,height)==(1280,720):
            assert abs(map_xy(view,width,height,LAT,LON)[1]-height/2)<1e-6
        for lat,lon in [(LAT,LON)]+[coords for _,coords in overlay.points]+list(overlay.polygons[0][1]):
            px,py=map_xy(view,width,height,lat,lon)
            assert 0<px<width and 0<py<height
        for dark_mode in (False,True):
            mock = MapCanvas()
            on_map = [dict(flights[0],lat=LAT-.14,lon=LON-.17,destination="KZZY"),flights[1]]
            map_overlays(mock,width,height,on_map,view,stamp,dark_mode,mini,True,True,overlay=overlay)
            assert any("N10001" in line for line in mock.texts)
            if not mini:
                assert any("N10004" in line for line in mock.texts)
                assert "DEST: KZZY" in mock.texts
                assert any("ATISRelay.com" in line for line in mock.texts)
            assert any("OpenStreetMap contributors" in line for line in mock.texts)
            # The overview remains stable independently of tracking mode.
            distant = [dict(on_map[0],lat=34,lon=-118)]
            map_overlays(mock,width,height,distant,view,stamp,dark_mode,mini,True,True,overlay=overlay)
            assert map_view(overlay,width,height,mini)==view
            if not mini:
                assert any("outside map" in line for line in mock.texts)
        tiles = map_tiles(view,width,height)
        assert tiles and all(0 <= key[1] < 2**key[0] and 0 <= key[2] < 2**key[0] for key,_,_ in tiles)
    for width,height,mini in ((1280,720,False),(320,320,True),(2560,1440,False)):
        overview = map_view(overlay,width,height,mini)
        first = dict(flights[0],lat=LAT-.07,lon=LON-.13)
        second = dict(flights[1],lat=LAT+.06,lon=LON+.13)
        follow,reg = aircraft_map_view(overview,[first])
        assert follow[0] == min(14,overview[0]+2) and reg == first["reg"]
        assert map_xy(follow,width,height,first["lat"],first["lon"]) == (width/2,height/2)
        moved = dict(first,lat=LAT+.71,lon=LON-.67)
        moved_view,reg = aircraft_map_view(overview,[moved])
        assert moved_view != follow and moved_view[0] == follow[0]
        assert map_xy(moved_view,width,height,moved["lat"],moved["lon"]) == (width/2,height/2)
        for group in (None,[],[first,second],[first,dict(second,lat=None,lon=None)],
                      [dict(first,lat=None,lon=None)]):
            assert aircraft_map_view(overview,group) == (overview,None)
        # A lone distant plane is still centered; off-screen configured airport and KML
        # markers must not be drawn as if they were local to that plane.
        distant = dict(first,lat=34,lon=-118)
        dv,reg = aircraft_map_view(overview,[distant])
        assert map_xy(dv,width,height,34,-118) == (width/2,height/2)
        mock = MapCanvas()
        map_overlays(mock,width,height,[distant],dv,stamp,True,mini,True,True,
                     overlay=overlay,following=reg)
        assert f"FOLLOWING {reg}" in mock.texts
        assert AIRPORT_ID not in mock.texts and mock.orange_markers == 0
        assert not any("outside map" in line for line in mock.texts)
        assert map_tiles(dv,width,height)
    # Census lookup honors actual municipal/CDP boundaries, then county.
    def geography(**layers):
        return {"result":{"geographies":{"States":[{"STUSAB":"NY"}],**layers}}}
    city={"BASENAME":"Example City","NAME":"Example City city"}
    county={"NAME":"Example County"}
    cdp={"BASENAME":"Example Village"}
    assert census_place_label(geography(**{"Incorporated Places":[city],"Counties":[county]}))=="Example City, NY"
    assert census_place_label(geography(**{"Census Designated Places":[cdp],"Counties":[county]}))=="Example Village, NY"
    assert census_place_label(geography(Counties=[county]))=="Example County, NY"
    assert census_place_label(geography())=="NY"
    assert census_place_label({"result":{"geographies":{}}}) is None
    ac=dict(flights[0],lat=LAT+1,lon=LON)
    assert following_location_lines([ac],ac["reg"],"Example City, NY")==("Example City, NY",f"60.0 NM north of {AIRPORT_ID}")
    assert following_location_lines([dict(ac,lat=LAT)],ac["reg"],None)==("Location unavailable",f"0.0 NM from {AIRPORT_ID}")
    for dlat,dlon,word in ((1,0,"north"),(1,1,"northeast"),(0,1,"east"),
                           (-1,1,"southeast"),(-1,0,"south"),(-1,-1,"southwest"),
                           (0,-1,"west"),(1,-1,"northwest")):
        contact=dict(ac,lat=LAT+dlat,lon=LON+dlon)
        distance=OBSERVATIONS.distance_nm(LAT,LON,contact["lat"],contact["lon"])
        expected=f"{distance:.1f} NM {word} of {AIRPORT_ID}"
        assert following_location_lines([contact],contact["reg"],None)==("Location unavailable",expected)
    for group,follow in (([],None),([ac],None),([ac,flights[1]],ac["reg"]),
                         ([dict(ac,lat=None)],ac["reg"])):
        assert following_location_lines(group,follow,"Example City, NY") is None

    # A different configured airport changes BOTH the reference coordinates
    # and the identifier; the aircraft's actual place remains independent.
    app_globals=following_location_lines.__globals__
    original_airport=tuple(app_globals[key] for key in ("LAT","LON","AIRPORT_ID"))
    try:
        app_globals.update(LAT=35.0,LON=-97.0,AIRPORT_ID="9ZZ")
        other=dict(ac,lat=35.0,lon=-97.0)
        assert following_location_lines([other],other["reg"],"Example City, OK")==("Example City, OK","0.0 NM from 9ZZ")
        other=dict(other,lat=36.0)
        assert following_location_lines([other],other["reg"],None)==("Location unavailable","60.0 NM north of 9ZZ")
    finally:
        app_globals.update(zip(("LAT","LON","AIRPORT_ID"),original_airport))

    # Ensure no blocking request on Tk, no duplicate in-flight requests,
    # bounded cache reuse, and no old location passed to a different aircraft.
    release,entered=threading.Event(),threading.Event()
    calls=[]
    def fake_place(lat,lon):
        calls.append((lat,lon))
        entered.set()
        assert release.wait(2)
        return "Example City, NY"
    stop_lookup=threading.Event()
    lookup=AircraftPlaceLookup(stop_lookup,fake_place)
    try:
        assert lookup.place(ac,100) is None
        assert entered.wait(2)
        assert lookup.place(ac,101) is None and len(calls)==1
    finally:
        release.set()
    deadline=time.monotonic()+2
    while lookup.pending and time.monotonic()<deadline:
        time.sleep(.001)
    assert not lookup.pending
    assert lookup.place(ac,102)=="Example City, NY"
    assert lookup.place(dict(ac,lat=ac["lat"]+.01),103)=="Near Example City, NY"
    assert lookup.place(dict(ac,lat=ac["lat"]+.1),103) is None
    assert lookup.place(dict(ac,reg="N12345"),103) is None
    assert len(calls)==1
    stop_lookup.set()
    assert lookup.place(ac,104) is None
    def failed_lookup(lat,lon):
        raise OSError("offline")
    lookup=AircraftPlaceLookup(threading.Event(),failed_lookup)
    lookup._run(ac["reg"],ac["lat"],ac["lon"],100)
    assert lookup.last is None and lookup.next_request==160
    assert lookup.place(ac,159) is None and not lookup.pending

    # The card sits in the lower right and only exists while following.
    class LocationCanvas(MapCanvas):
        def __init__(self):
            super().__init__()
            self.positions={}
        def create_text(self,*args,**kwargs):
            super().create_text(*args,**kwargs)
            self.positions[kwargs["text"]]=(args,kwargs["anchor"])
    for width,height,mini in ((1280,720,False),(320,320,True),(320,320,False)):
        for dark in (True,False):
            for complete in (True,False):
                mock=LocationCanvas()
                view,reg=aircraft_map_view(map_view(overlay,width,height,mini),[ac])
                map_overlays(mock,width,height,[ac],view,stamp,dark,mini,complete,True,
                             overlay=overlay,following=reg,following_place="Example City, NY")
                city_text="Example City, NY"
                distance_text=f"60.0 NM north of {AIRPORT_ID}"
                assert city_text in mock.texts and distance_text in mock.texts
                (x,y),anchor=mock.positions[distance_text]
                assert width*.75<x<width and height*.6<y<height and anchor=="se"
                assert mock.positions[city_text][0][1]<y
                mock=MapCanvas()
                map_overlays(mock,width,height,[ac],view,stamp,dark,mini,complete,True,
                             overlay=overlay,following_place="Example City, NY")
                assert city_text not in mock.texts and distance_text not in mock.texts
    # Off-screen aircraft pins preserve geographic bearing independently
    # of the airplane's reported track; no zoom change or invented position.
    pin_view=(12,*mercator(LAT,LON))
    for lat,lon,direction in ((LAT+1,LON,"N"),(LAT-1,LON,"S"),(LAT,LON+1,"E"),(LAT,LON-1,"W")):
        assert aircraft_relative_position(lat,lon)[0]==direction
        side,px,py=offmap_edge(pin_view,640,480,lat,lon)
        assert side==direction and -1e-6<=px<=640+1e-6 and -1e-6<=py<=480+1e-6
        if side in ("N","S"):
            assert abs(py-(0 if side=="N" else 480))<1e-6
        else:
            assert abs(px-(0 if side=="W" else 640))<1e-6
    direction,distance=aircraft_relative_position(LAT+1,LON)
    assert direction=="N" and 59.9<distance<60.1
    north=dict(flights[0],lat=LAT+1,lon=LON,track=270)
    second_north=dict(flights[1],lat=LAT+1.2,lon=LON+.05,track=None)
    no_position=dict(flights[0],reg="N10009",lat=None,lon=None,track=90)
    no_track_location=dict(flights[0],reg="N10010",lat=LAT,lon=LON-1,track=None)
    for width,height,mini in ((1280,720,False),(320,320,True),(640,480,False)):
        mock=MapCanvas()
        map_overlays(mock,width,height,[north,second_north,no_position,no_track_location],pin_view,stamp,
                     True,mini,True,True,overlay=overlay)
        assert north["reg"]+" · OFF MAP" in mock.texts
        assert "N 60 NM | TRK 270°" in mock.texts
        assert second_north["reg"]+" · OFF MAP" in mock.texts
        assert any("TRK ---" in text for text in mock.texts)
        assert not any("N10009" in text and "OFF MAP" in text for text in mock.texts)
        # All pins can coexist without covering reserved cards.
        occupied=[(0,0,width*.3,height*.15),(0,height*.78,width*.3,height)]
        initial=list(occupied)
        draw_offmap_aircraft(mock,width,height,pin_view,[north,second_north],12,occupied,"pins",mini=mini)
        assert len(occupied)==len(initial)+2
        for box in occupied[len(initial):]:
            assert box[0]>=0 and box[1]>=0 and box[2]<=width and box[3]<=height
        for i,a in enumerate(occupied[len(initial):],len(initial)):
            assert not any(a[0]<b[2] and a[2]>b[0] and a[1]<b[3] and a[3]>b[1] for b in occupied[:i])
        on_map=dict(north,lat=LAT,lon=LON)
        mock=MapCanvas()
        map_overlays(mock,width,height,[on_map],pin_view,stamp,True,mini,True,True,overlay=overlay)
        assert not any("OFF MAP" in text for text in mock.texts)
    # A 360-degree reported ground track displays as 000, not unavailable.
    mock=MapCanvas()
    draw_offmap_aircraft(mock,640,480,pin_view,[dict(north,track=360)],12,[],"pins")
    assert "N 60 NM | TRK 000°" in mock.texts
    for width,height,mini in ((1280,720,False),(320,320,True),(2560,1440,False)):
        weather_view=map_view(overlay,width,height,mini)
        for group in ([],flights):
            mock=MapCanvas()
            map_overlays(mock,width,height,group,weather_view,stamp,True,mini,True,True,
                         overlay=overlay,rain_radar=rad_frame)
            assert any("WEATHER" in line for line in mock.texts)
            assert any(line.startswith("RADAR ") and line.endswith("Z") for line in mock.texts)
            assert not any("NEXRAD" in line or "ECHOES WITHIN" in line or "REFLECTIVITY (dBZ)" in line for line in mock.texts)
            assert not any("MIN OLD" in line for line in mock.texts)
            aged=MapCanvas()
            map_overlays(aged,width,height,group,weather_view,stamp+dt.timedelta(minutes=23),
                         True,mini,True,True,overlay=overlay,rain_radar=rad_frame)
            assert any("23 MIN OLD" in line for line in aged.texts)
            assert any("Radar: Iowa State IEM" in line for line in mock.texts)
            if group and not mini:
                assert any("N10001" in line for line in mock.texts)
    empty_view = map_view(PracticeOverlay(),480,360)
    assert empty_view[0] == 10
    mock = MapCanvas()
    map_overlays(mock,480,360,[],empty_view,stamp,True,True,False,True)
    assert any("0 watched airborne" in line for line in mock.texts)
    assert tile_expiry({"Cache-Control":"public, max-age=3600","Age":"100"},1000)==4500
    assert tile_expiry({},1000)==1000+MAP_CACHE_SECONDS
    mock = MapCanvas()
    stress_regs = [f"N{n}ZZ" for n in range(100,127)]
    all_flights = [dict(flights[0],reg=reg) for reg in stress_regs]
    view = map_view(overlay,1280,720)
    map_overlays(mock,1280,720,all_flights,view,stamp,True,False,True,True,overlay=overlay)
    assert all(any(reg in line for line in mock.texts) for reg in stress_regs)

    # Visual-only test overrides never mutate live readings or claim real Relay.
    orig_body = "CEILING (EST.)  3000 ft"
    orig_footer = "Actual source: model"
    assert appearance_preview("VFR", orig_body, orig_footer, False) == (
        "VFR", orig_body, orig_footer, " | RELAY NOT IN USE")
    for choice in COLORS:
        tc, tb, tf, clock = appearance_preview("VFR", orig_body, orig_footer, False, choice, True)
        assert tc == choice and tb == "CEILING  3000 ft"
        assert "TEST PREVIEW" in tf and "RELAY CACHED (TEST)" in clock and "CATEGORY TEST" in clock
    assert "EST." in orig_body
    assert appearance_preview("IFR", orig_body, orig_footer, True)[3] == " | RELAY CACHED"

    class MenuFont:
        def configure(self, size):
            self.size = abs(size)
        def measure(self, label):
            return math.ceil(len(label)*self.size*.62)
        def metrics(self, _key):
            return math.ceil(self.size*1.24)

    menu_test_theme = {"dark": True, "rounded": True, "mini": False,
                       "test_category": "AUTO", "test_relay": False, "test_lightning": False, "page_seconds": 15,
                       "dimming": DEFAULT_DIMMING.copy(), "landmark_labels": True}
    assert ("ATIS relay text: OFF","relay_transcript") in menu_entries(menu_test_theme)
    assert ("ATIS relay text: ON","relay_transcript") in menu_entries(dict(menu_test_theme,relay_transcript=True))
    assert ("Quit PIWOS","quit") in menu_entries(menu_test_theme)
    assert ("Credits","credits") in menu_entries(menu_test_theme)
    assert CREDITS_TEXT == "By Fern\nDedicated to Beck, Rachel,\nand Malcom 1923 - 2023\nBlue Skies and Tailwinds"
    assert ("Test lightning wheel: OFF","lightning_test") in menu_entries(menu_test_theme)
    assert ("Test lightning wheel: ON","lightning_test") in menu_entries(dict(menu_test_theme,test_lightning=True))
    assert ("Check for GitHub updates","repo_sync") in menu_entries(menu_test_theme)
    assert ("Check GitHub: up to date (21:05:00Z)","repo_sync") in menu_entries(
        dict(menu_test_theme,git_status="up-to-date",git_checked="21:05:00Z"))
    assert ("GitHub: checking...","repo_sync") in menu_entries(dict(menu_test_theme,git_status="checking"))
    assert ("Check GitHub: up to date","repo_sync") in menu_entries(dict(menu_test_theme,git_status="up-to-date"))
    assert ("KML place labels: ON", "landmark_labels") in menu_entries(menu_test_theme)
    menu_test_theme["landmark_labels"] = False
    assert ("KML place labels: OFF", "landmark_labels") in menu_entries(menu_test_theme)
    assert ("Mini Map: OFF", "mini") in menu_entries(menu_test_theme)
    assert ("Simple Mode", "simple") in menu_entries(menu_test_theme)
    assert ("Night dimming: 25% ›","dimming") in menu_entries(menu_test_theme)
    dim_entries = menu_entries(menu_test_theme,"dimming")
    assert ("Dim by: 25% (0–90%)","dim:noop") in dim_entries
    assert any(action == "dim:slider" for _,action in dim_entries)
    menu_test_theme["dimming"]["percent"] = 0
    assert ("Dim by: 0% (0–90%)","dim:noop") in menu_entries(menu_test_theme,"dimming")
    menu_test_theme["dimming"]["percent"] = 90
    assert ("Dim by: 90% (0–90%)","dim:noop") in menu_entries(menu_test_theme,"dimming")
    menu_test_theme["dimming"] = DEFAULT_DIMMING.copy()
    assert ("Start: 10:00 PM ›","dim_start") in menu_entries(menu_test_theme,"dimming")
    assert ("End: 4:00 AM ›","dim_end") in menu_entries(menu_test_theme,"dimming")
    assert ("Page switch delay: 15s ›", "delay") in menu_entries(menu_test_theme)
    assert ("Local traffic altitude: 15,000 ft ›","local_altitude") in menu_entries(menu_test_theme)
    assert ("Show local traffic below 25,000 ft","local_alt:noop") in menu_entries(dict(menu_test_theme,local_ceiling_ft=25000),"local_altitude")
    assert ("+5,000 ft","local_alt:5000") in menu_entries(menu_test_theme,"local_altitude")
    assert ("+1 second", "delay:1") in menu_entries(menu_test_theme, "delay")
    menu_test_theme["mini"] = True
    assert ("Mini Map: ON", "mini") in menu_entries(menu_test_theme)
    assert all(("category:"+cat) in [action for _, action in menu_entries(menu_test_theme, "categories")]
               for cat in ("AUTO","VFR","MVFR","IFR","LIFR","UNKNOWN"))
    for w,h in ((320,320),(480,800),(1280,720),(2560,1440),(1920,1080)):
        for page in ("main", "categories", "delay", "dimming", "dim_start", "dim_end", "local_altitude"):
            labels = [label for label,_ in menu_entries(menu_test_theme,page)]
            font = MenuFont()
            pad = max(9, int(min(w,h)*.035))
            x,y,pw,ph = menu_layout(w,h,pad,pad+40,font,labels)
            assert 0 <= x-pw < x <= w and 0 <= y < y+ph <= h
            assert max(font.measure(label) for label in labels) + 4 <= pw
            assert font.metrics("linespace") * len(labels) <= ph

    class MapPlacementCanvas:
        def __init__(self):
            self.calls = []
        def place(self, **kwargs):
            self.calls.append(("place", kwargs))
        def place_forget(self):
            self.calls.append(("hide",))

    class MapPlacementLoader:
        def request(self, keys):
            assert keys == []

    placement = AircraftMap.__new__(AircraftMap)
    placement.canvas, placement.loader = MapPlacementCanvas(), MapPlacementLoader()
    placement.bounds = None
    placement.shown=False
    placement.place(0, 0, 1920, 1080)
    placement.place(0, 0, 1920, 1080)
    assert len(placement.canvas.calls) == 1
    placement.place(0, 0, 1280, 720)
    assert len(placement.canvas.calls) == 2
    placement.hide()
    placement.hide()
    assert len(placement.canvas.calls) == 3
    placement.place(0, 0, 1280, 720)
    assert len(placement.canvas.calls) == 4

    # A ready radar is painted and placed behind the weather page, then
    # flushed and raised. Repeated ticks do not rebuild or raise it again.
    class TransitionCanvas(MapCanvas):
        def __init__(self):
            super().__init__()
            self.calls=[]
            self.tk=self
        def call(self,*args):
            self.calls.append(args)
        def update_idletasks(self):
            self.calls.append(("flush",))
        def create_image(self,*args,**kwargs):
            self.calls.append(("image",kwargs.get("tags")))
        def delete(self,tag):
            self.calls.append(("delete",tag))
        def configure(self,**kwargs):
            self.calls.append(("configure",))
        def tag_lower(self,*args):
            self.calls.append(("lower-items",*args))
        def tag_raise(self,*args):
            self.calls.append(("raise-items",*args))
        def place(self,**kwargs):
            self.calls.append(("place",))
        def place_forget(self):
            self.calls.append(("hide",))

    class ReadyTiles:
        def take(self):
            return {}
        def request(self,keys):
            pass

    stopped=threading.Event()
    stopped.set()
    radar=AircraftMap(TransitionCanvas(),None,stopped,"weather")
    radar.loader=ReadyTiles()
    radar.overlay=overlay
    view=map_view(overlay,320,320)
    for key,_,_ in map_tiles(view,320,320):
        radar.images[key]=("ready-"+str(key),time.time()+60)
    radar.render(0,0,320,320,[],stamp,False,reveal=False)
    calls=radar.canvas.calls
    assert not radar.shown
    assert ("image","map_tiles") in calls
    assert calls.index(("image","map_tiles")) < calls.index(("place",))
    assert not any(c[0]=="raise" for c in calls)
    calls.clear()
    radar.render(0,0,320,320,[],stamp,False,reveal=True)
    assert radar.shown
    assert calls[-2:]==[("flush",),("raise",str(radar.canvas),"weather")]
    assert ("delete","map_tiles") not in calls and ("place",) not in calls
    calls.clear()
    radar.render(0,0,320,320,[],stamp,False,reveal=True)
    assert not any(c[0]=="raise" for c in calls)
    radar.render(0,0,320,320,[],stamp,False,reveal=False)
    assert not radar.shown and radar.bounds==(0,0,320,320)
    lower=calls.index(("lower",str(radar.canvas),"weather"))
    assert calls[lower-1]==("flush",)
    assert ("hide",) not in calls
    assert ("delete","map_tiles") not in calls
    radar.hide()
    assert radar.bounds is None and radar.base_key is not None

    # An asynchronous lookup result alone invalidates the overlay cache.
    class PlaceFixture:
        label=None
        calls=0
        def place(self,ac):
            self.calls+=1
            return self.label
    radar.place_lookup=PlaceFixture()
    following_ac=dict(flights[0],lat=LAT,lon=LON)
    # The CI runner has no Tkinter; the fake canvas still exposes tk.call.
    # Force the missing-module case even when testing on a desktop with Tk.
    missing=object()
    saved_tk=sys.modules.get("tkinter",missing)
    try:
        sys.modules["tkinter"]=None
        radar.render(0,0,1280,720,[following_ac],stamp,False,reveal=False)
    finally:
        if saved_tk is missing:
            sys.modules.pop("tkinter",None)
        else:
            sys.modules["tkinter"]=saved_tk
    assert "Location unavailable" in radar.canvas.texts
    radar.canvas.texts.clear()
    radar.place_lookup.label="Example City, NY"
    radar.render(0,0,1280,720,[following_ac],stamp,False,reveal=False)
    assert "Example City, NY" in radar.canvas.texts
    calls_before=radar.place_lookup.calls
    radar.canvas.texts.clear()
    radar.render(0,0,1280,720,[following_ac,flights[1]],stamp,False,reveal=False)
    assert radar.place_lookup.calls==calls_before
    assert "Example City, NY" not in radar.canvas.texts
    assert f"0.0 NM from {AIRPORT_ID}" not in radar.canvas.texts

    # Holiday module is deliberately optional, including for the updater.
    if CHRISTMAS_MODE is not None:
        holiday = CHRISTMAS_MODE
        with tempfile.TemporaryDirectory() as folder:
            setting=Path(folder)/"nested"/"christmas-mode"
            assert not holiday.load_enabled(setting)
            holiday.save_enabled(True,setting)
            assert holiday.load_enabled(setting)
            holiday.save_enabled(False,setting)
            assert not holiday.load_enabled(setting)
            setting.write_text("invalid")
            assert not holiday.load_enabled(setting)
        assert ("Christmas Mode: OFF","christmas") in menu_entries(menu_test_theme)
        assert ("Christmas Mode: ON","christmas") in menu_entries(dict(menu_test_theme,christmas=True))
        rotation = holiday.RemarkRotation(holiday.random.Random(42))
        n = len(holiday.HOLIDAY_REMARKS)
        seen = []
        for i in range(n*2):
            instant = i*holiday.REMARK_INTERVAL
            remark = rotation.current(instant)
            assert rotation.current(instant+holiday.REMARK_INTERVAL-1) == remark
            if seen:
                assert remark != seen[-1]
            seen.append(remark)
        expected = set(holiday.HOLIDAY_REMARKS)
        assert len(expected) == 20
        assert set(seen[:n]) == expected and set(seen[n:]) == expected
        assert all(not remark.startswith("Holiday remark:") for remark in seen)
        for code in (0,1,2,3):
            assert holiday.holiday_remark(code,False,False) in expected
            assert not holiday.holiday_remark(code,True,False)
            assert not holiday.holiday_remark(code,False,True)
        for code in (None,45,48,51,55,61,63,65,66,71,75,80,85,95,99):
            assert not holiday.holiday_remark(code,False,False)

        class HolidayCanvas(MapCanvas):
            def __init__(self):
                super().__init__()
                self.drawn=[]
            def create_polygon(self,*args,**kw):
                self.drawn.append((args,kw))
            def create_oval(self,*args,**kw):
                self.drawn.append((args,kw))
                super().create_oval(*args,**kw)
            def create_rectangle(self,*args,**kw):
                self.drawn.append((args,kw))
            def create_line(self,*args,**kw):
                self.drawn.append((args,kw))

        # Exactly three grouped stockings, all in the safe header band,
        # at compact, portrait and widescreen resolutions.
        for w,h,pad,logo,button,top in ((320,320,11,20,75,40),(320,800,11,20,130,40),
                (1280,720,25,48,95,60),(1920,1080,38,75,120,85),
                (2560,1440,50,95,125,100)):
            header=holiday.header_layout(w,h,pad,logo,button,top)
            mock=HolidayCanvas()
            holiday.draw_header(mock,header,True)
            stock_tags={tag for _,kw in mock.drawn
                        for tag in (kw["tags"] if isinstance(kw["tags"],tuple) else (kw["tags"],))
                        if tag.startswith("christmas-stocking-")}
            assert stock_tags=={f"christmas-stocking-{i}" for i in range(3)}
            assert all(0<=v<=w for coords,_ in mock.drawn for v in coords[::2])
            assert all(0<=v<=holiday.content_top(header,top) for coords,_ in mock.drawn for v in coords[1::2])
        for dark_mode in (True,False):
            mock=HolidayCanvas()
            holiday.draw_reindeer(mock,150,150,200,dark_mode)
            assert all(kw["tags"]=="current-weather-icon" for _,kw in mock.drawn)
            assert all(50<=v<=250 for coords,_ in mock.drawn for v in coords)
            # Map label and sleigh are real-position overlays, not substitutions
            # for registrations, altitudes, destinations, or map coordinates.
            mock=HolidayCanvas()
            view=map_view(overlay,1280,720)
            ac=dict(flights[0],lat=LAT-.14,lon=LON-.17,track=90,destination="KZZY")
            map_overlays(mock,1280,720,[ac],view,stamp,dark_mode,False,True,True,
                         overlay=overlay,christmas=True)
            assert "North Pole" in mock.texts and AIRPORT_ID not in mock.texts
            assert "DEST: KZZY" in mock.texts
            assert any("Configured airport data" in label for label in mock.texts)
            assert any(holiday.SLEIGH_TAG in kw.get("tags",()) for _,kw in mock.drawn)
            mock=HolidayCanvas()
            map_overlays(mock,1280,720,[ac],view,stamp,dark_mode,False,True,True,overlay=overlay)
            assert AIRPORT_ID in mock.texts and "North Pole" not in mock.texts
            assert not any(holiday.SLEIGH_TAG in kw.get("tags",()) for _,kw in mock.drawn)
    else:
        assert not any(action=="christmas" for _,action in menu_entries(menu_test_theme))

    # The cursor and its mask have the same dimensions, with a visible
    # nose hotspot and a contrasting outline, and use the XBM bit order.
    assert len(PLANE_CURSOR_ART) == 24 and all(len(row) == 24 for row in PLANE_CURSOR_ART)
    source, mask = plane_cursor_bits(), plane_cursor_bits(True)
    assert len(source) == len(mask) == 72
    assert all(s & m == s for s,m in zip(source,mask))
    assert source != mask and source[4*3] & (1 << 4)
    with tempfile.TemporaryDirectory() as folder:
        src_path, mask_path = write_plane_cursor(folder)
        assert "plane_x_hot 4" in src_path.read_text()
        assert len(re.findall(r"0x[0-9a-f]{2}", src_path.read_text())) == 72
        assert len(re.findall(r"0x[0-9a-f]{2}", mask_path.read_text())) == 72

    # Test the timer and all widget cursor states without requiring a display.
    class FakeWidget:
        def __init__(self):
            self.cursor = None
            self.callbacks = {}
            self.pending = {}
            self.next_id = 0
            self.pointer = (100, 100)

        def winfo_pointerxy(self):
            return self.pointer

        def configure(self, **kwargs):
            self.cursor = kwargs["cursor"]

        def bind(self, event, fn, add=None):
            self.callbacks[event] = fn

        def after(self, delay, fn):
            assert delay == 10_000
            self.next_id += 1
            self.pending[self.next_id] = fn
            return self.next_id

        def after_cancel(self, token):
            del self.pending[token]

    fake_root, fake_canvas, fake_button, fake_map = (FakeWidget() for _ in range(4))
    install_cursor_idle(fake_root, fake_canvas, fake_button, fake_map)
    # Mapping or unmapping a canvas must neither restart the idle timeout
    # nor reveal a hidden cursor when the pointer hasn't physically moved.
    original_timer = next(iter(fake_root.pending))
    for event in ("<Enter>", "<Motion>", "<Enter>"):
        fake_root.callbacks[event]()
    assert list(fake_root.pending) == [original_timer]
    _, hide = fake_root.pending.popitem()
    hide()
    widgets = (fake_root, fake_canvas, fake_button, fake_map)
    assert all(widget.cursor == "none" for widget in widgets)
    for _ in range(5):
        fake_root.callbacks["<Enter>"]()
        fake_root.callbacks["<Motion>"]()
        assert all(widget.cursor == "none" for widget in widgets)
        assert not fake_root.pending
    fake_root.pointer = (101, 100)
    fake_root.callbacks["<Motion>"]()
    assert fake_root.cursor == fake_canvas.cursor == "arrow"
    assert fake_button.cursor == fake_map.cursor == "hand2"
    _, hide = fake_root.pending.popitem()
    hide()
    fake_root.callbacks["<ButtonPress>"]()
    assert fake_root.cursor == "arrow"
    assert len(fake_root.pending) == 1

    custom_root, custom_canvas, custom_button = FakeWidget(), FakeWidget(), FakeWidget()
    custom_cursor = "@plane.xbm plane_mask.xbm white black"
    install_cursor_idle(custom_root, custom_canvas, custom_button, custom_cursor=custom_cursor)
    custom_widgets = (custom_root, custom_canvas, custom_button)
    assert all(widget.cursor == custom_cursor for widget in custom_widgets)
    _, hide_plane = custom_root.pending.popitem()
    hide_plane()
    assert all(widget.cursor == "none" for widget in custom_widgets)
    custom_root.callbacks["<Enter>"]()
    assert all(widget.cursor == "none" for widget in custom_widgets)
    custom_root.pointer = (120, 130)
    custom_root.callbacks["<Enter>"]()
    assert all(widget.cursor == custom_cursor for widget in custom_widgets)
    assert len(custom_root.pending) == 1

    assert initial_window_size(1920, 1080) == (1804, 950)
    assert initial_window_size(800, 800) == (752, 704)
    expected_icons = {0: "clear", 1: "partly", 2: "partly", 3: "cloudy", 45: "fog", 48: "fog",
        51: "drizzle", 56: "freezing", 63: "rain", 67: "freezing", 71: "snow",
        80: "rain", 86: "snow", 95: "thunder", 99: "thunder", None: "unknown"}
    for code, icon in expected_icons.items():
        assert weather_icon_kind(code) == icon
    assert "is_day" in meteo_params()["current"]
    for mode, palettes in PALETTES.items():
        for category, (bg, fg, control, active) in palettes.items():
            assert contrast_ratio(bg, fg) >= 4.5, (mode, category, "background")
            assert contrast_ratio(control, fg) >= 4.5, (mode, category, "control")
            assert contrast_ratio(active, fg) >= 4.5, (mode, category, "active")
            assert palette_for(category, mode == "dark")[0] == bg
    for category, color in CATEGORY_DOTS.items():
        assert contrast_ratio(PALETTES["dark"][category][0], color) >= 3, category
    assert flight_category(3001, 5.1) == "VFR"
    assert flight_category(3000, 10) == "MVFR"
    assert flight_category(1000, 3) == "MVFR"
    assert flight_category(1000, 2.99) == "IFR"
    assert flight_category(500, 1) == "IFR"
    assert flight_category(499, 10) == "LIFR"
    assert flight_category(10000, .99) == "LIFR"
    assert flight_category(None, 10) == "UNKNOWN"
    assert flight_category(1000, None) == "UNKNOWN"
    assert flight_category(float("nan"), 10) == "UNKNOWN"
    assert 29.8 < altimeter(99000, 205) < 30.1
    now = dt.datetime(2026, 11, 28, 21, 5, tzinfo=UTC)
    assert latest_cycle(now).strftime("%H:%M") == "20:45"
    assert zulu_clock(now) == "21:05:00Z (UTC-5)"
    # Scheduling is anchored to real second boundaries, even when a
    # previous event was delayed by a redraw.
    for microsecond, expected in ((0,1000),(100_000,900),(333_333,667),(999_999,1)):
        assert utc_phase_delay(now.replace(microsecond=microsecond)) == expected
    assert utc_phase_delay(now.replace(microsecond=100_000),250) == 150
    assert utc_phase_delay(now.replace(microsecond=250_000),250) == 1000
    assert utc_phase_delay(now.replace(microsecond=900_000),250) == 350
    assert repo_update_label(now) == "Repo last updated: 2026-11-28 21:05Z"
    assert repo_update_label(None) == "Repo last updated: unavailable"
    assert request_git_update(None) == "launcher-required"
    assert process_token(os.getpid()) is not None
    assert git_check_stamp(None) == ""
    with tempfile.TemporaryDirectory() as folder:
        assert not schedule_launcher_restart(Path(folder),[])
    with tempfile.TemporaryDirectory() as folder:
        mailbox = Path(folder)
        (mailbox / "status").write_text("up-to-date\n")
        assert git_update_status(mailbox) == "up-to-date"
        assert request_git_update(mailbox) == "checking"
        assert git_update_status(mailbox) == "checking"
        assert request_git_update(mailbox) == "checking"
        (mailbox / "request").unlink()
        (mailbox / "status").write_text("checking\n")
        assert request_git_update(mailbox) == "checking"
        assert not (mailbox / "request").exists()
        (mailbox / "status").write_text("fetch-failed\n")
        assert git_update_status(mailbox) == "fetch-failed"
    assert zulu_clock(dt.datetime(2026, 7, 1, 12, tzinfo=UTC)) == "12:00:00Z (UTC-4)"
    payload = {"airport": {"faa_loc_id": AIRPORT_ID}, "transcript_valid_time": now.timestamp()-60,
        "transcript": "KZZZ 2104Z WIND 280 AT 12, VISIBILITY 10, CEILING 5,500 BKN, TEMPERATURE 18, DEW POINT 10, ALTIMETER 29.76."}
    relay_sample = parse_relay(json.dumps(payload), now)
    cached = parse_relay_transcript(json.dumps(payload))
    assert cached.values["transcript"] == payload["transcript"]
    # The menu preference is preserved; hide the transcript while Relay
    # drives the main weather and restore it if the main data falls back.
    assert relay_transcript_text(cached, True, now, enabled=True) == ""
    assert relay_transcript_text(cached, False, now, enabled=False) == ""
    assert relay_transcript_text(None, True, now, enabled=True) == ""
    assert "NOT USED" in relay_transcript_text(cached, False, now, enabled=True)
    assert "STALE / NOT USED" in relay_transcript_text(cached,False,now+dt.timedelta(minutes=30))
    assert "No cached transcript" in relay_transcript_text(None,False,now)
    assert parse_relay_transcript(json.dumps(dict(payload,transcript_valid_time=now.timestamp()-3600))).valid < cached.valid
    assert wrap_footer_text("ABC DEF GHI",len,7,3)=="ABC DEF\nGHI"
    assert "[truncated]" in wrap_footer_text("words "*50,len,15,2)
    with tempfile.TemporaryDirectory() as folder:
        pref=Path(folder)/"relay-text"
        assert not load_relay_transcript_visibility(pref)
        save_landmark_labels(True,pref)
        assert load_relay_transcript_visibility(pref)
    a, b = demo_feeds("VFR", now)
    category, values, *_ = display_state(a, b, now)
    corrected, _, used = relay_crosscheck(Feed(relay_sample, now, "OK"), values, category, now)
    assert used and corrected["temp"] == 18 and corrected["altimeter"] == 29.76
    assert corrected["vis"] == 10 and corrected["ceiling"] == 5500
    _, relay_body, relay_footer = report(a, b, now, relay=Feed(relay_sample, now, "OK"),
                                      internet=Feed(None, now, "Connected"))
    assert "(EST.)" not in relay_body and "Internet: Connected" in relay_footer
    assert "WIND*" in relay_body and "PRESENT WEATHER*" in relay_body and "CLOUD COVER*" in relay_body
    assert "* Not from ATIS relay" in relay_footer
    # Relay-sourced fields stay unmarked; model-sourced fields are marked.
    assert "WIND*" in relay_body and "PRESENT WEATHER*" in relay_body and "CLOUD COVER*" in relay_body
    for label in ("VISIBILITY", "CEILING", "TEMPERATURE", "DEW POINT", "ALTIMETER"):
        assert label+"*" not in relay_body, (label, relay_body)
    # A missing relay item falls back to the model and is marked individually.
    partial_relay = parse_relay(json.dumps(dict(payload, transcript=payload["transcript"].replace("DEW POINT 10, ", ""))), now)
    partial_feed = Feed(partial_relay, now, "OK")
    _, partial_body, partial_footer = report(a, b, now, relay=partial_feed)
    assert "VISIBILITY*" not in partial_body and "TEMPERATURE*" not in partial_body
    assert "DEW POINT*" in partial_body
    assert "* Not from ATIS relay" in partial_footer
    _, model_body, model_footer = report(a, b, now)
    assert "*" not in model_body and "* Not from ATIS relay" not in model_footer
    assert "(EST.)" in report(a, b, now)[1]
    assert "RELAY + MODEL" in relay_footer
    category_mismatch, _, active = relay_crosscheck(Feed(relay_sample, now, "OK"), values, "IFR", now)
    assert active and category_mismatch["temp"] == 18
    mixed, _, active = relay_crosscheck(Feed(relay_sample, now, "OK"), {**values, "temp": 35}, category, now)
    assert active and mixed["temp"] == 35 and mixed["dew"] == 10
    # The 30-minute cutoff applies both to API fetches and to a running UI,
    # including to the timestamp of the observation rather than cache alone.
    boundary = now + dt.timedelta(minutes=29)
    assert relay_crosscheck(Feed(relay_sample, now, "OK"), values, category, boundary)[2]
    assert parse_relay(json.dumps(payload), boundary).valid == relay_sample.valid
    assert "STALE" not in relay_transcript_text(cached, False, boundary)
    expired = boundary + dt.timedelta(seconds=1)
    assert not relay_crosscheck(Feed(relay_sample, now, "OK"), values, category, expired)[2]
    for instant, expected_hidden in ((boundary, True), (expired, False)):
        active = relay_crosscheck(Feed(relay_sample, now, "OK"), values, category, instant)[2]
        assert (relay_transcript_text(cached, active, instant, enabled=True) == "") == expected_hidden
    assert "STALE / NOT USED" in relay_transcript_text(cached, False, expired)
    assert "obs 21:04Z" in relay_transcript_text(cached, False, now)
    newer_cache = dict(payload, transcript_valid_time=now.timestamp())
    raw_newer = parse_relay_transcript(json.dumps(newer_cache))
    assert "STALE / NOT USED" in relay_transcript_text(raw_newer,False,expired)
    try:
        parse_relay(json.dumps(newer_cache),expired)
    except ValueError:
        pass
    else:
        raise AssertionError("Old observation accepted despite recent cache")
    for phenomenon, matching, differing in (
        ("LIGHT RAIN",63,0),
        ("FREEZING RAIN",67,63),
        ("SNOW SHOWERS",85,63),
        ("FOG",45,0),
        ("NO SIGNIFICANT WEATHER",0,63),
        ("THUNDERSTORM WITH RAIN",95,63),
    ):
        spoken_payload = dict(payload,transcript=payload["transcript"]+" "+phenomenon+".")
        spoken_feed = Feed(parse_relay(json.dumps(spoken_payload),now),now,"OK")
        assert relay_crosscheck(spoken_feed,dict(values,weather_code=matching),category,now)[2]
        original = dict(values,weather_code=differing)
        result, reason, used = relay_crosscheck(spoken_feed,original,category,now)
        assert used and result["weather_code"] == original["weather_code"]
        assert "RELAY + MODEL" in report(a, b, now, relay=spoken_feed)[2]
    assert relay_weather_family("CLEAR BELOW 12,000. REMARKS RAIN.") is None
    assert relay_weather_family("NO RAIN.") is None
    stale = {**payload, "transcript_valid_time": now.timestamp()-3600}
    for bad in (stale, {**payload, "airport": {"faa_loc_id": "KXXX"}}):
        try:
            parse_relay(json.dumps(bad), now)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid relay accepted")
    partial = parse_relay(json.dumps(dict(
        payload, transcript=payload["transcript"].replace("DEW POINT 10, ", ""))), now)
    assert partial.values["temp"] == 18 and partial.values["dew"] is None
    malformed = parse_relay(json.dumps(dict(
        payload, transcript=payload["transcript"].replace("VISIBILITY 10", "VISIBILITY 1 1/2"))), now)
    assert malformed.values["vis"] is None and malformed.values["temp"] == 18
    for text in (payload["transcript"].replace("2104Z", ""), payload["transcript"].replace("2104Z", "1700Z")):
        try:
            parse_relay(json.dumps({**payload, "transcript": text}), now)
        except ValueError:
            pass
        else:
            raise AssertionError("Unverified report accepted")
    r, m = demo_feeds("VFR", now)
    assert report(r, m, now)[0] == "VFR"
    # Rounding is only a presentation choice, never a change in flight category.
    r.sample.values.update(temp=-2.5, dew=-3.4, vis=5.1, ceiling=14000)
    cat, body, _ = report(r, m, now)
    assert cat == "VFR"
    assert "280° @ 12 knots G18" in body
    # The peak gust itself must reach 14 kt, regardless of its excess over
    # sustained wind. Compare raw values before formatting them.
    for gust,expected in ((None,""),(12,""),(13,""),(13.9,""),(14," G14"),(18," G18"),(26," G26")):
        r.sample.values["gust"] = gust
        for rounded in (True,False):
            wind_line = report(r,m,now,rounded=rounded)[1].splitlines()[0]
            assert wind_line.endswith("280° @ 12 knots"+expected),wind_line
    r.sample.values["gust"] = 18.0
    assert "14,000 ft AGL" in body
    assert "5 SM" in body and "-3°C" in body
    assert "5.1 SM" in report(r, m, now, rounded=False)[1]
    assert "-2.5°C" in report(r, m, now, rounded=False)[1]
    assert body.index("WIND") < body.index("VISIBILITY") < body.index("CEILING") < body.index("TEMPERATURE") < body.index("DEW POINT") < body.index("ALTIMETER")
    r.sample.values["ceiling"] = 11000
    assert "11,000 ft AGL" in report(r, m, now)[1]
    m.sample.values["cloud"] = 90
    r.sample.values["ceiling"] = 14000
    assert "Clear below" not in report(r, m, now)[1]
    r.sample.values["vis"] = 0.5
    assert report(r, m, now)[0] == "LIFR" and "1 SM" in report(r, m, now)[1]
    later = now + dt.timedelta(minutes=45)
    assert report(r, m, later)[0] == "UNKNOWN"
    assert "Weather last updated: 22 min ago" in report(r, m, now)[2]
    assert "API last checked:     just now" in report(r, m, now)[2]
    s = parse_meteo(json.dumps({"elevation":205, "current":{"time":"2026-11-28T21:00",
        "temperature_2m":10, "visibility":1609.344, "surface_pressure":990}}))
    assert s.values["vis"] == 1.0 and s.values["pressure"] == 99000
    assert s.valid.tzinfo == UTC
    assert rtma_params(latest_cycle(now))["file"] == "rtma2p5_ru.t2045z.2dvaranl_ndfd.grb2"
    # Lightning sector geometry, time windows, partial/missing coverage and
    # automatic wheel visibility, without weather-network access.
    assert lightning_sector(LAT+.10,LON) == (0,0)
    assert lightning_sector(LAT,LON-.33) == (1,6)
    assert lightning_sector(LAT+.50,LON) == (2,0)
    assert lightning_sector(LAT+1,LON) is None
    glm_key = "GLM-L2-LCFA/2026/332/21/OR_GLM-L2-LCFA_G19_s20263322104000_e20263322104200_c20263322104250.nc"
    glm_start,glm_end = glm_interval(glm_key)
    assert glm_start == dt.datetime(2026,11,28,21,4,tzinfo=UTC)
    assert glm_end-glm_start == dt.timedelta(seconds=20)
    assert glm_interval(glm_key.replace("G19","G18")) is None
    class FakeGLM:
        variables = {"flash_lat": [LAT+.1,LAT,LAT+.5,LAT+1,LAT+.2],
                     "flash_lon": [LON,LON-.33,LON,LON,LON],
                     "flash_quality_flag": [0,0,0,0,1]}
        def __init__(self,*args,**kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self,*args):
            pass
    decoded = glm_decode_counts(b"fixture",FakeGLM)
    assert sum(decoded)==3 and decoded[0]==decoded[14]==decoded[16]==1
    zero = (0,)*24
    latest = dt.datetime(2026,11,28,21,5,tzinfo=UTC)
    glm_records = {(latest-dt.timedelta(seconds=(i+1)*20),latest-dt.timedelta(seconds=i*20)):zero
                   for i in range(LIGHTNING_WINDOW_MIN*3)}
    quiet = lightning_snapshot(glm_records,latest)
    assert quiet.values["complete"]
    count,status = lightning_display(Feed(quiet,latest,"OK"),latest)
    assert count==zero and not lightning_wheel_visible(count)
    assert "NO FLASHES DETECTED" in lightning_hidden_status(count,status)
    assert "30 MIN" in status
    # Preview is a display-only override, independent of availability or
    # age of the real GLM feed. Switching it off restores live counts.
    for live in (Feed(quiet,latest,"OK"), Feed(None,latest,"GOES data unavailable"),
                 Feed(quiet,latest,"Install python3-netcdf4")):
        original = lightning_display(live,latest)
        preview, label = lightning_display(live,latest,test=True)
        assert preview == demo_lightning(latest).values["counts"]
        assert lightning_wheel_visible(preview) and label == "TEST · SIMULATED LIGHTNING"
        assert lightning_display(live,latest,test=False) == original
    assert lightning_display(Feed(None,latest,""),latest,demo=True)[1] == "DEMO · SAMPLE LIGHTNING"

    # Flash counts from 20 minutes ago remain visible, but those older
    # than the 30-minute window are excluded.
    historic = (latest-dt.timedelta(minutes=20,seconds=20),latest-dt.timedelta(minutes=20))
    expired_record = (latest-dt.timedelta(minutes=30,seconds=20),latest-dt.timedelta(minutes=30))
    glm_records[historic] = decoded
    glm_records[expired_record] = decoded
    assert lightning_snapshot(glm_records,latest).values["counts"] == decoded
    glm_records[historic] = zero
    assert lightning_snapshot(glm_records,latest).values["counts"] == zero
    glm_records.pop(expired_record)
    rounded_records = {(start,end-dt.timedelta(microseconds=200000)):values
                       for (start,end),values in glm_records.items()}
    assert lightning_snapshot(rounded_records,latest).values["complete"]
    glm_records[(latest-dt.timedelta(seconds=20),latest)] = decoded
    active_sample=lightning_snapshot(glm_records,latest)
    count,status=lightning_display(Feed(active_sample,latest,"OK"),latest)
    assert count==decoded and lightning_wheel_visible(count)
    glm_records.pop((latest-dt.timedelta(seconds=40),latest-dt.timedelta(seconds=20)))
    partial=lightning_snapshot(glm_records,latest)
    count,status=lightning_display(Feed(partial,latest,"OK"),latest)
    assert not partial.values["complete"] and "PARTIAL" in status and None in count
    assert lightning_wheel_visible(count)
    assert lightning_snapshot(glm_records,latest+dt.timedelta(seconds=181)) is None
    count,status=lightning_display(Feed(active_sample,latest,"OK"),latest+dt.timedelta(seconds=181))
    assert not lightning_wheel_visible(count) and all(n is None for n in count)
    assert "UNAVAILABLE" in status and "NO FLASHES" not in lightning_hidden_status(count,status)
    assert current_weather_label(51) == "Light rain"
    assert current_weather_label(53) == "Rain"
    assert current_weather_label(55) == "Heavy rain"
    assert current_weather_label(56) == "Light freezing rain"
    assert current_weather_label(57) == "Freezing rain"
    assert current_weather_label(63) == "Rain"
    assert current_weather_label(0) == "Clear"
    assert current_weather_label(None) == "Weather unavailable"
    assert WEATHER_CODES[53] == "Drizzle" and weather_icon_kind(53) == "drizzle"
    # Independent footer columns share the same lower edge with or without
    # a transcript, and reserve enough height for whichever side is taller.
    assert diagnostic_footer_positions(700,12,5,8)==(700,700,604)
    assert diagnostic_footer_positions(700,12,5,8,48)==(652,700,592)
    assert diagnostic_footer_positions(700,12,8,0,48)==(652,700,556)
    # Portable airport validation and non-secret local configuration.
    config_module=CONFIG_MODULE
    alternate=dict(config_module.TEST_CONFIG,icao="EGZZ",latitude=51.2,longitude=-.2,
                   timezone="Europe/London",name="Other Airport")
    config=config_module.validate_config(alternate)
    for key in ("precipitation_radar", "automatic_map_switching"):
        assert config[key] is True
        assert config_module.validate_config(dict(alternate, **{key: False}))[key] is False
        for bad in ("false", 0, None):
            try:
                config_module.validate_config(dict(alternate, **{key: bad}))
            except ValueError:
                pass
            else:
                raise AssertionError("Invalid feature flag accepted")
    assert config["icao"]=="EGZZ" and not config["us_regional_feeds"]
    assert config["latitude"]==51.2 and CONFIG["icao"]=="KZZZ"
    for update in (dict(latitude=91),dict(longitude=-181),dict(icao="bad station"),
                   dict(timezone="Invalid/Zone"),dict(awos_url="file:///tmp/airport"),
                   dict(observation_max_age_minutes=500),dict(nearby_max_distance_nm=-1),dict(nearby_max_distance_nm=201),dict(nearby_max_distance_nm=True)):
        try:
            config_module.validate_config(dict(alternate,**update))
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid config accepted")
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/"airport.json"
        path.write_text(json.dumps(alternate))
        loaded=config_module.load_config(path)
        assert loaded["aircraft_file"]==Path(folder)/"aircraft.txt"
        path.unlink()
        try:
            config_module.load_config(path)
        except ValueError:
            pass
        else:
            raise AssertionError("Live mode used implicit airport")
        assert config_module.load_config(path,demo=True)["icao"]=="KZZZ"
        path.write_text("G-TEST,ABC123\n")
        assert load_aircraft(path,Path(folder)/"missing")=={"abc123":"G-TEST"}
        assert load_aircraft(Path(folder)/"absent",Path(folder)/"missing")=={}
        layout=Path(folder)/"layout.json"
        layout.write_text(json.dumps({"runways":[[[40,-75],[40.01,-75]]]}))
        assert load_airport_layout(layout)[0]==(((40.,-75.),(40.01,-75.)),)
    # Fresh station observations always take priority over conflicting models.
    clock=dt.datetime(2026,12,1,0,10,tzinfo=UTC)
    raw="METAR KZZZ 302355Z VRB07G16KT 1 1/2SM -SN OVC008 M02/M04 A2992"
    obs_time,vals=OBSERVATIONS.parse_metar(raw,"KZZZ",clock)
    assert obs_time==dt.datetime(2026,11,30,23,55,tzinfo=UTC)
    assert vals["vis"]==1.5 and vals["ceiling"]==800 and vals["weather_code"]==71
    assert vals["wind_dir"] is None and vals["wind_speed"]==7 and vals["gust"]==16
    assert vals["temp"]==-2 and vals["dew"]==-4 and vals["altimeter"]==29.92
    vals["source"]="Airport online AWOS"
    observed=Feed(Sample(obs_time,vals),clock,"OK")
    r,m=demo_feeds("VFR",clock)
    cat,body,footer=report(r,m,clock,observed=observed)
    assert cat=="IFR" and "VRB @ 7 knots G16" in body and "800 ft AGL" in body
    assert "ALTIMETER (EST.)" not in body and "Airport online AWOS" in footer
    assert preferred_state(r,m,observed,clock)[1]["weather_code"]==71
    stale=Feed(Sample(clock-dt.timedelta(hours=3),vals),clock,"OK")
    assert report(r,m,clock,observed=stale)[0]=="VFR"
    assert "ESTIMATES" in report(r,m,clock,observed=stale)[2]
    clear="KZZZ 010000Z 00000KT P6SM CLR 05/01 A3001"
    _,cv=OBSERVATIONS.parse_metar(clear,"KZZZ",clock)
    assert cv["no_ceiling"] and cv["sky_clear"] and cv["visibility_prefix"]==">"
    assert flight_category(cv["ceiling"],cv["vis"])=="VFR"
    cavok="EGZZ 010000Z 27005MPS CAVOK 08/05 Q1013"
    _,cv=OBSERVATIONS.parse_metar(cavok,"EGZZ",clock)
    assert cv["no_ceiling"] and cv["vis"]>6 and cv["weather_code"]==0
    assert abs(cv["wind_speed"]-9.72)<.1 and abs(cv["altimeter"]-29.91)<.02
    _,cv=OBSERVATIONS.parse_metar("KZZZ 010000Z 00000KT M1SM OVC005 01/00 A3001","KZZZ",clock)
    assert flight_category(cv["ceiling"],cv["category_vis"])=="LIFR"
    for bad in (clear.replace("KZZZ","KXXX"),clear.replace("010000Z","302000Z"),
                clear.replace("CLR","OVC///"),"TAF "+clear):
        try:
            OBSERVATIONS.parse_metar(bad,"KZZZ",clock)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid online report accepted")
    calls=[]
    online_config=dict(CONFIG,awos_url="https://example.invalid/awos")
    def fake_get(url):
        calls.append(url)
        return ("<p>"+clear+"</p>").encode()
    _,cv=OBSERVATIONS.fetch_observation(online_config,clock,fake_get)
    assert cv["source"]=="Airport online AWOS" and calls==[online_config["awos_url"]]
    calls.clear()
    def fallback_get(url):
        calls.append(url)
        if url==online_config["awos_url"]:
            return b"Airport site has no current METAR"
        return json.dumps([{"rawOb":clear}]).encode()
    _,cv=OBSERVATIONS.fetch_observation(online_config,clock,fallback_get)
    assert cv["source"]=="AWC METAR" and len(calls)==2 and "ids=KZZZ" in calls[-1]
    # Geographic fallback: nearest fresh, station-verified report regardless
    # of API order, with local weather and same-station reports still winning.
    import gzip
    def row(station,lat,lon,raw=None,iso="2026-12-01T00:00:00Z"):
        raw=raw or f"{station} 010000Z 32015G24KT 2SM -SN BKN008 OVC015 M02/M04 A2992"
        return f"<METAR><station_id>{station}</station_id><latitude>{lat}</latitude><longitude>{lon}</longitude><raw_text>{raw}</raw_text><observation_time>{iso}</observation_time></METAR>"
    def cache(*rows):
        return gzip.compress(("<response><data>"+"".join(rows)+"</data></response>").encode())
    data=cache(row("KAAA",40.35,-75),row("KZZZ",40,-75),
               row("KBBB",40.1,-75),row("KCCC",40.02,-75,"KCCC 302000Z 00000KT 10SM CLR 01/00 A3001","2026-11-30T20:00:00Z"),
               row("KDDD",40.01,-75,"KYYY 010000Z 00000KT 10SM CLR 01/00 A3001"))
    stamp,near=OBSERVATIONS.fetch_nearest_observation(CONFIG,clock,get=lambda url:data)
    assert near["nearby_station"]=="KBBB" and 5<near["nearby_distance_nm"]<7
    backup=Feed(Sample(stamp,near),clock,"OK")
    unavailable=Feed(None,clock,"No data")
    assert needs_nearby(unavailable,unavailable,unavailable,clock)
    assert not needs_nearby(unavailable,unavailable,Feed(),clock)
    assert not needs_nearby(unavailable,unavailable,observed,clock)
    assert not needs_nearby(r,m,unavailable,clock)
    cat,body,footer=report(unavailable,unavailable,clock,observed=unavailable,nearby=backup)
    assert cat=="IFR" and "320° @ 15 knots G24" in body and "800 ft AGL" in body
    assert "FLIGHT CATEGORY AT KBBB, NOT KZZZ" in footer and "6.0 NM away" in footer
    assert "Weather last updated: 10 min ago" in footer
    selected=selected_weather(unavailable,unavailable,clock,observed=unavailable,nearby=backup)
    assert selected[1]["weather_code"]==71 and selected[6]
    assert selected_weather(r,m,clock,observed=unavailable,nearby=backup)[1].get("nearby_station") is None
    assert selected_weather(unavailable,unavailable,clock,observed=observed,nearby=backup)[1]["source"]=="Airport online AWOS"
    assert selected_weather(unavailable,unavailable,clock+dt.timedelta(hours=2),nearby=backup)[0]=="UNKNOWN"
    assert report(unavailable,unavailable,clock,demo=True,nearby=backup)[0]=="UNKNOWN"
    assert not fresh_nearby(Feed(Sample(stamp,{**near,"nearby_distance_nm":501}),clock,"OK"),clock)
    mark=fallback_marker(selected[1])
    assert mark==("KBBB",40.1,-75.)
    normal=map_view(PracticeOverlay(),640,480)
    fitted=fallback_overview(normal,PracticeOverlay(),640,480,False,mark)
    x,y=map_xy(fitted,640,480,*mark[1:])
    assert 0<x<640 and 0<y<480
    mock=MapCanvas()
    map_overlays(mock,640,480,[],fitted,clock,True,False,True,True,fallback=mark)
    assert "KBBB WX" in mock.texts
    mock=MapCanvas()
    far_view=(14,*mercator(34,-118))
    map_overlays(mock,640,480,[],far_view,clock,True,False,True,True,fallback=mark)
    assert "KBBB OFF MAP" in mock.texts
    mock=MapCanvas()
    map_overlays(mock,640,480,[],normal,clock,True,False,True,True)
    assert not any("KBBB" in item for item in mock.texts)
    for bad in (cache(row("KZZZ",40,-75)),cache(row("KAAA",42,-75)),b"bad gzip",cache(row("KAAA",40.01,-75,iso="2026-11-01T00:00:00Z"))):
        try:
            OBSERVATIONS.nearest_observation(bad,CONFIG,clock)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid nearby cache accepted")
    across=dict(CONFIG,icao="NZXX",latitude=0,longitude=179.99)
    _,other=OBSERVATIONS.nearest_observation(cache(row("NZYY",0,-179.99),row("NZAA",0,179.9)),across,clock)
    assert other["nearby_station"]=="NZYY" and other["nearby_distance_nm"]<2
    assert config_module.validate_config(dict(alternate,nearby_max_distance_nm=0))["nearby_max_distance_nm"]==0
    print("All offline tests passed.")



if __name__ == "__main__":
    from piwos import self_test
    self_test()
