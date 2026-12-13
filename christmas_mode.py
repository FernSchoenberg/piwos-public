"""Optional, purely visual PIWOS holiday theme.

Deleting this module removes the holiday menu and restores the normal display.
No feed, aircraft position, weather calculation, or flight category is changed.
"""
import math
import os
import random
import sys
import tempfile
import time
from pathlib import Path

SETTING = (Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "PIWOS"
           if os.name == "nt" else Path.home() / "Library" / "Application Support" / "PIWOS"
           if sys.platform == "darwin" else Path.home() / ".config" / "piwos-public") / "christmas-mode"
HEADING = "North Pole | XMAS"  # Deliberately fictional identifier.
WRAPPED_HEADING = "North Pole\n| XMAS"
AIRPORT_LABEL = "North Pole"
SOURCE_NOTE = "CHRISTMAS MODE · Configured airport data"
TAG = "christmas-decoration"
SLEIGH_TAG = "christmas-sleigh"
STOCKING_COUNT = 3


def load_enabled(path=SETTING):
    try:
        return path.read_text(encoding="utf-8").strip().lower() == "on"
    except (OSError, ValueError):
        return False


def save_enabled(enabled, path=SETTING):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            tmp = Path(file.name)
            file.write("on\n" if enabled else "off\n")
        try:
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    except OSError as exc:
        print("PIWOS: could not save Christmas mode:", exc, flush=True)


def menu_entry(enabled):
    return ("Christmas Mode: " + ("ON" if enabled else "OFF"), "christmas")


def header_layout(w, h, pad, logo_width, menu_width, controls_bottom):
    """Safe, scalable holiday band; clear of both native menu and logo."""
    left = pad + logo_width + max(5, pad*.3)
    right = w - pad - menu_width - max(5, pad*.3)
    offset = max(3, pad*.20)
    if right-left < w*.36:
        # Very narrow windows/long Simple Mode exit button: hang below them.
        left, right = pad, w-pad
        offset = max(controls_bottom, pad+logo_width) + 2
    span = max(1, right-left)
    size = min(min(w,h)*.17, span*.23)
    return left, right, offset, max(12, size)


def content_top(layout, top):
    return max(top, math.ceil(layout[2]+layout[3]+5))


def _path(points, x, y, scale, angle=0):
    """Transform local coordinates about their origin."""
    sine, cosine = math.sin(angle), math.cos(angle)
    return [v for a,b in points for v in
            (x+scale*(a*cosine-b*sine), y+scale*(a*sine+b*cosine))]


def _blend(a, b, fraction):
    first = [int(a[i:i+2], 16) for i in (1,3,5)]
    second = [int(b[i:i+2], 16) for i in (1,3,5)]
    return "#" + "".join(f"{round(x+(y-x)*fraction):02x}" for x,y in zip(first,second))


def _stocking(canvas, x, y, height, tilt, index):
    # A hand-drawn knit stocking with a soft ivory cuff, a contrast heel/toe,
    # a fair-isle stripe and a snowflake. All pieces share its grouping tag.
    tags = (TAG, f"christmas-stocking-{index}")
    angle = math.radians(tilt)
    scale = height/100
    base, bright, shade = (("#b5233e","#e65362","#791e36") if index != 1 else
                            ("#21794f","#49bc7e","#14503c"))
    def poly(points, fill, outline="", width=1, smooth=False):
        canvas.create_polygon(*_path(points,x,y,scale,angle), fill=fill, outline=outline,
                              width=max(.5,width*scale), smooth=smooth, tags=tags)
    def line(points, fill, width=1):
        canvas.create_line(*_path(points,x,y,scale,angle), fill=fill, width=max(.55,width*scale),
                           capstyle="round", joinstyle="round", tags=tags)
    # Hanging loop, shadow, body and fluffy cuff.
    line([(-10,-2),(-10,-11),(0,-14),(8,-3)],"#e9c97f",2.8)
    body=[(-22,9),(21,9),(20,32),(20,50),(32,59),(34,72),(25,84),
          (7,86),(-17,82),(-34,72),(-34,59),(-28,48),(-13,45),(-12,26)]
    poly([(a+2,b+3) for a,b in body],"#163a37",smooth=True)
    poly(body,base,shade,1.8,True)
    # Metallic cuff trim and contrasting heel/toe panels.
    poly([(12,44),(22,49),(32,57),(33,68),(26,75),(16,66),(10,57)],shade,smooth=True)
    poly([(-28,52),(-34,63),(-29,75),(-15,80),(-4,75),(-3,62),(-11,54)],bright,smooth=True)
    line([(-20,27),(20,27)],"#f6dfb3",1.7)
    line([(-14,38),(20,38)],"#f6dfb3",1.5)
    for a in (-10,0,10):
        line([(a-4,32),(a,29),(a+4,32),(a,36),(a-4,32)],"#fff1d3",1.1)
    line([(-10,43),(13,43)],bright,1.3)
    # Snowflake across the shin; fine knit bands at the toe.
    for deg in (0,60,120):
        s,c=math.sin(math.radians(deg)),math.cos(math.radians(deg))
        line([(2-9*c,57-9*s),(2+9*c,57+9*s)],"#fff2d6",1.7)
    for yy in (66,70,74):
        line([(-27,yy),(-15,yy+1)],"#f5c9b8",.9)
    poly([(-24,0),(22,0),(24,4),(23,15),(19,18),(-23,18),(-26,13),(-26,4)],
         "#fff5e2","#e8d8be",.9,True)
    line([(-21,13),(-12,15),(-4,14),(4,15),(13,14),(20,13)],"#d7c5a6",1.6)
    for xx in (-18,-10,-2,6,14):
        line([(xx,3),(xx+1,7)],"#ffffff",1.5)


def draw_header(canvas, layout, dark):
    """Draw precisely three stockings and a softly lit, static garland."""
    canvas.delete(TAG)
    left,right,offset,height = layout
    span = max(1,right-left)
    wire = "#143d34" if not dark else "#14372f"
    def cord(t):
        return offset+height*(.10+.105*math.sin(math.pi*t*3)**2)
    coords = [(left+span*i/100,cord(i/100)) for i in range(101)]
    canvas.create_line(*[v for pt in coords for v in pt],fill=wire,
                       width=max(1,height*.016),smooth=True,tags=TAG)
    anchors = (.55,.72,.89)
    colors = (("#ffbc51","#ffde8b"),("#d94057","#ff8c81"),
              ("#4ac68b","#a4e9b4"),("#59a9ef","#b5e4ff"))
    count = max(9,min(25,round(span/max(10,height*.285))))
    radius = max(1.3,min(height*.047,span/count*.20))
    for i in range(count):
        t = (i+.5)/count
        # Keep space for the three hanging loops.
        if any(abs(t-a)*span < radius*2.6 for a in anchors):
            continue
        x,y=left+t*span,cord(t)
        body,highlight=colors[i%len(colors)]
        yy=y+radius*1.65
        canvas.create_line(x,y,x,yy,fill=wire,width=max(1,radius*.36),tags=TAG)
        canvas.create_oval(x-radius*1.35,yy-radius*.3,x+radius*1.35,yy+radius*2.4,
                           fill=_blend(body, "#33483c", .54 if dark else .32),outline="",tags=TAG)
        canvas.create_oval(x-radius,yy,x+radius,yy+radius*2.1,
                           fill=body,outline=_blend(body,"#70463d",.35),width=max(.5,radius*.1),tags=TAG)
        canvas.create_oval(x-radius*.66,yy+radius*.30,x-radius*.08,yy+radius*.97,
                           fill=highlight,outline="",tags=TAG)
        canvas.create_rectangle(x-radius*.57,yy-radius*.40,x+radius*.57,yy+radius*.18,
                                fill="#718376",outline="",tags=TAG)
    sock_height=min(height*.80,span*.19)
    for index,(t,tilt) in enumerate(zip(anchors,(-11,8,-9))):
        _stocking(canvas,left+t*span,cord(t)+sock_height*.11,sock_height,tilt,index)


def draw_sleigh(canvas, x, y, size, track, tag):
    """Tiny heading-oriented red sleigh, gold runners and a Santa hat.

    Local coordinates point up; rotating by true track preserves the
    original airplane symbol's clockwise-from-north orientation.
    """
    tags=(tag,SLEIGH_TAG)
    angle=math.radians(track if track is not None else 0)
    def poly(points,fill,outline="",width=1):
        canvas.create_polygon(*_path(points,x,y,size,angle),fill=fill,
                              outline=outline,width=width,tags=tags)
    def line(points,color,width):
        canvas.create_line(*_path(points,x,y,size,angle),fill=color,width=width,
                           capstyle="round",joinstyle="round",tags=tags)
    # Two runner rails, curled noses and a warm outline against any basemap.
    for sign in (-1,1):
        rail=[(sign*.69,.90),(sign*.76,.65),(sign*.76,-.75),
              (sign*.66,-1.17),(sign*.38,-1.30)]
        line(rail,"#54341c",max(2.3,size*.24))
        line(rail,"#ffd25c",max(1.25,size*.12))
    poly([(-.53,-.83),(-.30,-1.06),(.30,-1.06),(.53,-.83),
          (.67,.71),(.36,.97),(-.36,.97),(-.67,.71)],
         "#d82e46","#572033",max(1,size*.105))
    poly([(-.42,-.67),(.42,-.67),(.49,.69),(-.49,.69)],"#8f2437")
    line([(-.56,.38),(-.31,.55),(.31,.55),(.56,.38)],"#ffe6a6",max(1,size*.11))
    # Gift behind Santa, ribbon, and distinctive red hat with white trim.
    poly([(-.33,.08),(.32,.08),(.36,.61),(-.36,.61)],"#2caa70","#124b37",.7)
    line([(0,.08),(0,.60)],"#ffe3a1",max(.8,size*.095))
    line([(-.34,.30),(.34,.30)],"#ffe3a1",max(.8,size*.095))
    poly([(-.37,-.25),(.38,-.25),(.30,-.72),(.03,-.93),(-.32,-.56)],
         "#f4525b","#7d1c32",.7)
    line([(-.39,-.24),(.39,-.24)],"#fff9e6",max(1.2,size*.17))
    poly([(-.07,-.88),(.03,-1.01),(.13,-.88),(.03,-.77)],"#fff9e6")


def holiday_remark(code, nearby_rain, flashes):
    """Decorate only benign sky conditions; do not hide meaningful weather.

    Winds and flight-category information are independently displayed.
    Rain, snow, showers, fog, thunderstorms, unknown weather, active nearby
    precipitation and lightning all retain their ordinary weather artwork.
    """
    if code not in (0,1,2,3) or nearby_rain or flashes:
        return ""
    return _remark_rotation.current()


HOLIDAY_REMARKS = (
    "Reindeer in vicinity",
    "Santa sleigh traffic",
    "Rudolph on weather watch",
    "Candy cane clouds",
    "Scattered Christmas cheer",
    "Overcast with holiday magic",
    "Elves on weather duty",
    "North Pole sparkle",
    "Gingerbread in vicinity",
    "Sleigh bells in the distance",
    "Mistletoe watch",
    "Festive flurries of cheer",
    "Hot cocoa conditions",
    "Christmas spirit aloft",
    "Sugarplum skies",
    "Workshop lights twinkling",
    "Snow globe sparkle",
    "Peppermint in the air",
    "Reindeer on standby",
    "Holiday magic in vicinity",
)
REMARK_INTERVAL = 120  # seconds


class RemarkRotation:
    """Shuffle each full cycle, with no consecutive duplicate at its boundary."""
    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.remaining = []
        self.previous = None
        self.next_change = 0

    def current(self, now=None):
        now = time.monotonic() if now is None else now
        if self.previous is None or now >= self.next_change:
            if not self.remaining:
                self.remaining = list(HOLIDAY_REMARKS)
                self.rng.shuffle(self.remaining)
                if self.remaining[-1] == self.previous:
                    self.remaining[-1], self.remaining[0] = self.remaining[0], self.remaining[-1]
            self.previous = self.remaining.pop()
            self.next_change = now + REMARK_INTERVAL
        return self.previous


_remark_rotation = RemarkRotation()


def draw_reindeer(canvas, cx, cy, size, dark):
    """Friendly vector reindeer, no extra fonts or downloaded artwork."""
    tag = "current-weather-icon"
    canvas.delete(tag)
    def points(coords):
        return [v for x,y in coords for v in
                (cx+(x-50)*size/100,cy+(y-50)*size/100)]
    def oval(x1,y1,x2,y2,fill,outline="",width=1):
        canvas.create_oval(*points([(x1,y1),(x2,y2)]), fill=fill,
                           outline=outline,width=max(.5,width*size/100),tags=tag)
    def poly(coords,fill,outline="",width=1,smooth=False):
        canvas.create_polygon(*points(coords),fill=fill,outline=outline,
                              width=max(.5,width*size/100),smooth=smooth,tags=tag)
    def line(coords,fill,width):
        canvas.create_line(*points(coords),fill=fill,width=max(.7,width*size/100),
                           capstyle="round",joinstyle="round",smooth=True,tags=tag)
    def sparkle(x,y,r):
        poly([(x,y-r),(x+r*.25,y-r*.25),(x+r,y),(x+r*.25,y+r*.25),
              (x,y+r),(x-r*.25,y+r*.25),(x-r,y),(x-r*.25,y-r*.25)],"#ffe3a1" if dark else "#d79b3f")
    # Soft golden silhouetted antlers with a highlight and gently curved tips.
    paths = [[(35,37),(28,27),(26,15),(28,5)],
             [(27,22),(18,19),(15,12)],[(27,14),(35,9),(37,4)],
             [(65,37),(72,27),(74,15),(72,5)],
             [(73,22),(82,19),(85,12)],[(73,14),(65,9),(63,4)]]
    for path in paths:
        line(path,"#6b3d2e",5.8)
        line(path,"#eac497",3.5)
    # Small festive stars and ears with lighter pink-brown centers.
    sparkle(10,38,4.3); sparkle(90,35,4.5); sparkle(12,65,2.9); sparkle(87,70,3.4)
    poly([(35,37),(23,27),(10,29),(13,43),(26,49),(36,45)],"#bb8056","#6c4132",1.5,True)
    poly([(65,37),(77,27),(90,29),(87,43),(74,49),(64,45)],"#bb8056","#6c4132",1.5,True)
    poly([(28,39),(16,33),(18,42),(27,44)],"#f2bdad",smooth=True)
    poly([(72,39),(84,33),(82,42),(73,44)],"#f2bdad",smooth=True)
    # Red scarf, soft face contour, tan muzzle and two little eyes.
    poly([(29,71),(71,71),(66,86),(64,94),(54,96),(52,85),(30,86)],
         "#bd2940","#661f32",1.3,True)
    line([(34,82),(66,82)],"#f3cf86",1.8)
    oval(25,29,75,79,"#b47a50","#6c4132",1.45)
    oval(31,32,69,73,"#cb9368")
    oval(33,51,67,79,"#f5d6ae")
    oval(36,47,43,56,"#2e2731")
    oval(57,47,64,56,"#2e2731")
    oval(37,48,39,50,"#ffffff"); oval(58,48,60,50,"#ffffff")
    line([(45,72),(50,74),(55,72)],"#7f463a",1.5)
    oval(39,58,61,70,"#e74455","#8a2137",1.2)
    oval(43,59.5,50,62.5,"#ffadb0")
    # Sprig of holly above the scarf.
    poly([(27,82),(24,78),(16,78),(19,84),(17,90),(25,89),(30,85)],"#2b9c65","#15593c",.8)
    oval(25,81,29,85,"#ef465b"); oval(28,84,32,88,"#de334d")
