"""Desktop setup wizard. Configuration is kept outside the application bundle."""
import csv
import json
import os
import re
import sys
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from zoneinfo import available_timezones

from airport_config import DEFAULT_CONFIG, validate_config

BG, PANEL, FG, MUTED, ACCENT = "#141b22", "#242e38", "#e8eef4", "#aab9c6", "#91b6db"
PREFS = DEFAULT_CONFIG.parent / "display.json"
DB = Path(__file__).resolve().with_name("airport_lookup.csv")
STEPS = ("Welcome", "Choose your airport", "Weather sources", "Aircraft and maps", "Appearance", "Review")
CREDITS_TEXT = "By Fern\nDedicated to Beck, Rachel,\nand Malcom 1923 - 2023\nBlue Skies and Tailwinds"
FREE_MESSAGE = "PiWOS is free. if you paid for it, you were scammed"
FONT = "Helvetica Neue" if sys.platform == "darwin" else "Segoe UI"


def atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(text)
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def lookup_airport(code, path=DB):
    code = code.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{3,4}", code):
        raise ValueError("Enter a 3–4 character airport identifier.")
    matches = []
    with Path(path).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            priority = 2 if code in (row["ident"], row["gps_code"]) else 1 if code == row["local_code"] else 0
            if priority:
                matches.append((priority, row))
    if not matches:
        raise ValueError("Airport not found. Enter its coordinates manually.")
    best = max(x[0] for x in matches)
    rows = [row for priority, row in matches if priority == best]
    if len(rows) != 1:
        raise ValueError("More than one airport matches. Use its unique identifier or enter details manually.")
    row = rows[0]
    return {key: row[key] for key in ("name", "latitude", "longitude", "elevation_m", "timezone")}


def make_config(values):
    def required_number(key):
        return float(values[key].strip())
    data = dict(icao=values["icao"].strip().upper(), name=values["name"].strip(),
                latitude=required_number("latitude"), longitude=required_number("longitude"),
                timezone=values["timezone"], elevation_m=float(values["elevation_m"]) if values["elevation_m"].strip() else None,
                awos_url=values["awos_url"].strip(), observation_max_age_minutes=int(values["observation_max_age_minutes"]),
                nearby_max_distance_nm=float(values["nearby_max_distance_nm"]),
                aircraft_file=values["aircraft_file"] or "aircraft.txt",
                overlay_file=values["overlay_file"] or None,
                airport_layout_file=values["airport_layout_file"] or None)
    for key in ("precipitation_radar", "automatic_map_switching"):
        data[key] = values.get(key, True)
    if values["regional"] != "auto":
        data["us_regional_feeds"] = values["regional"] == "on"
    validate_config(data, DEFAULT_CONFIG.parent)
    return data


def run_setup(parent=None, editing=False, dark=True, fullscreen=False):
    raw = read_json(DEFAULT_CONFIG)
    prefs = read_json(PREFS)
    if not isinstance(raw, dict):
        raw = {}
    if not isinstance(prefs, dict):
        prefs = {}
    values = dict(icao=raw.get("icao", ""), name=raw.get("name", ""),
                  latitude=raw.get("latitude", ""), longitude=raw.get("longitude", ""),
                  timezone=raw.get("timezone", "UTC"), elevation_m=raw.get("elevation_m") or "",
                  awos_url=raw.get("awos_url", ""), observation_max_age_minutes=raw.get("observation_max_age_minutes", 75),
                  nearby_max_distance_nm=raw.get("nearby_max_distance_nm", 50),
                  regional=("on" if raw["us_regional_feeds"] else "off") if "us_regional_feeds" in raw else "auto",
                  precipitation_radar=raw.get("precipitation_radar", True),
                  automatic_map_switching=raw.get("automatic_map_switching", True),
                  aircraft_file=raw.get("aircraft_file") or "aircraft.txt",
                  overlay_file=raw.get("overlay_file") or "", airport_layout_file=raw.get("airport_layout_file") or "",
                  dark=dark if editing else prefs.get("dark", True),
                  fullscreen=fullscreen if editing else prefs.get("fullscreen", False), relay="")
    watch = Path(values["aircraft_file"]).expanduser()
    if not watch.is_absolute():
        watch = DEFAULT_CONFIG.parent / watch
    try:
        aircraft = watch.read_text(encoding="utf-8")
    except OSError:
        aircraft = ""
    root = tk.Toplevel(parent) if parent else tk.Tk()
    root.title("PIWOS — " + ("Edit Configuration" if editing else "First-time setup"))
    root.configure(bg=BG)
    root.geometry(f"{min(700, root.winfo_screenwidth()-40)}x{min(720, root.winfo_screenheight()-100)}")
    root.minsize(500, 420)
    if parent:
        root.transient(parent)
        root.grab_set()
    style = ttk.Style(root)
    style.configure("Setup.TCombobox", padding=5)
    state = {"step": 1 if editing else 0, "saved": False, "aircraft": aircraft}
    variables = {key: tk.BooleanVar(root, value=value) if isinstance(value, bool)
                 else tk.StringVar(root, value=str(value)) for key, value in values.items()}
    top = tk.Frame(root, bg=PANEL, padx=20, pady=13)
    top.pack(fill="x")
    tk.Label(top, text="PIWOS", fg=ACCENT, bg=PANEL, font=(FONT, 22, "bold")).pack(side="left")
    progress = tk.Label(top, bg=PANEL, fg=MUTED, font=(FONT, 10))
    progress.pack(side="right")
    nav = tk.Frame(root, bg=PANEL, padx=16, pady=12)
    nav.pack(side="bottom", fill="x")
    canvas = tk.Canvas(root, bg=BG, highlightthickness=0)
    bar = ttk.Scrollbar(root, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    canvas.pack(fill="both", expand=True)
    body = tk.Frame(canvas, bg=BG, padx=20, pady=15)
    window = canvas.create_window((0, 0), window=body, anchor="nw")
    canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window, width=event.width))
    body.bind("<Configure>", lambda event: canvas.configure(scrollregion=canvas.bbox("all")))
    root.bind("<MouseWheel>", lambda event: canvas.yview_scroll(-event.delta if sys.platform == "darwin" else -int(event.delta / 120), "units"))
    zones = sorted(available_timezones() | {"UTC"})
    watch_text = None
    watch_dirty = False

    def label(text, size=10, color=FG, bold=False, parent_widget=body):
        return tk.Label(parent_widget, text=text, bg=parent_widget["bg"], fg=color,
                        font=(FONT, size, "bold" if bold else "normal"), anchor="w", justify="left",
                        wraplength=540)

    def button(parent_widget, text, command, primary=False):
        if sys.platform == "darwin":
            return ttk.Button(parent_widget, text=text, command=command)
        return tk.Button(parent_widget, text=text, command=command, bg=ACCENT if primary else "#354451",
                         fg="#141b22" if primary else FG, activebackground="#bdd9f1", activeforeground=BG,
                         relief="flat", padx=13, pady=7, cursor="hand2", font=(FONT, 10))

    def info(parent_widget, title, help_text):
        b = tk.Label(parent_widget, text="ⓘ", bg=parent_widget["bg"], fg=ACCENT,
                     font=(FONT, 12), cursor="hand2")
        b.pack(side="left", padx=7)
        b.bind("<Button-1>", lambda event: messagebox.showinfo(title, help_text, parent=root))

    def heading(text, explanation):
        row = tk.Frame(body, bg=BG)
        row.pack(fill="x", pady=(8, 2))
        label(text, bold=True, parent_widget=row).pack(side="left")
        info(row, text, explanation)

    def entry(key, title, explanation, hint="", secret=False, picker=None):
        heading(title, explanation)
        row = tk.Frame(body, bg=BG)
        row.pack(fill="x", pady=(0, 5))
        widget = tk.Entry(row, textvariable=variables[key], bg=PANEL, fg=FG, insertbackground=FG,
                          relief="flat", font=(FONT, 11), show="*" if secret else "")
        widget.pack(side="left", fill="x", expand=True, ipady=7)
        if hint and not secret:
            if not variables[key].get():
                widget.insert(0, hint)
                widget.configure(fg=MUTED)
                def focus_in(event):
                    if widget.cget("fg") == MUTED:
                        widget.delete(0, "end")
                        widget.configure(fg=FG)
                def focus_out(event):
                    if not widget.get():
                        widget.insert(0, hint)
                        widget.configure(fg=MUTED)
                widget.bind("<FocusIn>", focus_in)
                widget.bind("<FocusOut>", focus_out)
            elif variables[key].get() == hint:
                widget.configure(fg=FG)
        if picker:
            def choose():
                path = filedialog.askopenfilename(parent=root, filetypes=[picker, ("All files", "*.*")])
                if path:
                    variables[key].set(path)
            button(row, "Choose file…", choose).pack(side="right", padx=(7, 0))
            button(row, "Clear", lambda: variables[key].set("")).pack(side="right", padx=4)
        return widget

    def description(text):
        label(text, color=MUTED).pack(fill="x", pady=(2, 8))

    def current():
        data = {key: var.get() for key, var in variables.items()}
        # The hint is deliberately not bound to a valid airport identifier.
        return data

    def airport_values():
        data = current()
        if data["icao"] == "KJFK" and airport_entry.cget("fg") == MUTED:
            raise ValueError("Enter an airport identifier or use airport lookup.")
        if not re.fullmatch(r"[A-Z0-9]{3,4}", data["icao"].strip().upper()):
            raise ValueError("Enter a 3–4 character airport identifier.")
        validate_config(dict(icao=data["icao"], latitude=float(data["latitude"]), longitude=float(data["longitude"]),
                             timezone=data["timezone"],
                             elevation_m=float(data["elevation_m"]) if data["elevation_m"] else None))

    def collect():
        nonlocal watch_text, watch_dirty
        if state["step"] == 1 and airport_entry is not None and airport_entry.winfo_exists():
            variables["icao"].set(airport_entry.get().strip().upper() if airport_entry.cget("fg") != MUTED else "")
        if watch_text is not None and watch_text.winfo_exists():
            contents = watch_text.get("1.0", "end-1c")
            watch_dirty = watch_dirty or contents != aircraft
            state["aircraft"] = contents
        watch_text = None

    def save():
        collect()
        try:
            data = make_config(current())
            # Validate custom layout before saving; keep pre-existing optional files untouched.
            layout = data["airport_layout_file"]
            if layout:
                path = Path(layout).expanduser()
                if not path.is_absolute():
                    path = DEFAULT_CONFIG.parent / path
                geometry = json.loads(path.read_text(encoding="utf-8"))
                for group in ("runways", "taxiways", "aprons", "buildings"):
                    for shape in geometry.get(group, []):
                        if len(shape) < 2 or (group == "runways" and len(shape) != 2):
                            raise ValueError("Invalid airport layout shape.")
                        for lat, lon in shape:
                            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                                raise ValueError("Invalid airport layout coordinates.")
            if watch_dirty:
                # Never overwrite an externally supplied watchlist; use an app-managed copy.
                data["aircraft_file"] = "aircraft-setup.txt"
                atomic_write(DEFAULT_CONFIG.parent / data["aircraft_file"], state["aircraft"].strip() + "\n")
            key = variables["relay"].get().strip()
            if key:
                atomic_write(DEFAULT_CONFIG.parent / "atis-relay.key", key + "\n")
            atomic_write(PREFS, json.dumps(dict(dark=variables["dark"].get(), fullscreen=variables["fullscreen"].get()), indent=2))
            atomic_write(DEFAULT_CONFIG, json.dumps(data, indent=2) + "\n")
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            messagebox.showerror("Check configuration", str(exc), parent=root)
            return
        state["saved"] = True
        root.destroy()

    def advance():
        collect()
        if state["step"] == 1:
            try:
                airport_values()
            except (ValueError, TypeError) as exc:
                messagebox.showerror("Airport required", str(exc), parent=root)
                return
        if state["step"] == 5:
            save()
        else:
            state["step"] += 1
            draw()

    def back():
        collect()
        state["step"] -= 1
        draw()

    def draw():
        nonlocal watch_text
        for widget in body.winfo_children() + nav.winfo_children():
            widget.destroy()
        canvas.yview_moveto(0)
        step = state["step"]
        progress.configure(text=f"Step {step+1} of {len(STEPS)}")
        label(STEPS[step], size=19, bold=True).pack(fill="x", pady=(0, 8))
        if step == 0:
            description("Welcome to your always-on aviation weather and aircraft display. Configure your airport first, then personalize optional features.")
            description("For informational use only. PIWOS is not approved for operational flight decisions or satisfying aviation weather requirements.")
            label(FREE_MESSAGE, bold=True).pack(fill="x", pady=(0, 12))
            dedication = tk.Label(body, text=CREDITS_TEXT, bg=PANEL, fg=FG,
                                  font=(FONT, 12), justify="center", padx=12, pady=16, wraplength=420)
            dedication.pack(fill="x", pady=(4, 12))
        elif step == 1:
            description("Enter your ICAO or local identifier and look it up, or enter airport details manually.")
            # Use an unbound visual hint, so an untouched placeholder cannot become a live airport.
            heading("Airport identifier *", "Three or four character airport identifier, such as KJFK.")
            row = tk.Frame(body, bg=BG)
            row.pack(fill="x")
            ident = tk.Entry(row, bg=PANEL, fg=FG, insertbackground=FG,
                             relief="flat", font=(FONT, 12))
            ident.pack(side="left", fill="x", expand=True, ipady=7)
            if variables["icao"].get():
                ident.insert(0, variables["icao"].get())
            else:
                ident.insert(0, "KJFK")
                ident.configure(fg=MUTED)
            def clear_hint(event):
                if ident.cget("fg") == MUTED:
                    ident.delete(0, "end")
                    ident.configure(fg=FG)
            def store_ident(event=None):
                variables["icao"].set(ident.get().strip().upper() if ident.cget("fg") != MUTED else "")
            def restore_hint(event):
                store_ident()
                if not ident.get():
                    ident.insert(0, "KJFK")
                    ident.configure(fg=MUTED)
            ident.bind("<FocusIn>", clear_hint)
            ident.bind("<FocusOut>", restore_hint)
            ident.bind("<KeyRelease>", store_ident)
            def lookup():
                store_ident()
                if ident.cget("fg") == MUTED:
                    messagebox.showinfo("Airport lookup", "Enter your airport identifier first.", parent=root)
                    return
                try:
                    result = lookup_airport(variables["icao"].get())
                    for key, value in result.items():
                        variables[key].set(value)
                    variables["icao"].set(variables["icao"].get().strip().upper())
                    status.configure(text="Airport found. Verify the information below.", fg=ACCENT)
                except (OSError, ValueError, KeyError) as exc:
                    status.configure(text=str(exc), fg="#e9b68c")
            button(row, "Look up", lookup, True).pack(side="right", padx=7)
            status = label("Airport lookup: OurAirports offline database.", color=MUTED)
            status.pack(fill="x", pady=(5, 1))
            ident.bind("<Return>", lambda event: lookup())
            # Keep the identifier widget available for validation.
            nonlocal airport_entry
            airport_entry = ident
            entry("name", "Airport name", "Optional display name; defaults to the identifier.")
            entry("latitude", "Latitude *", "Decimal degrees: north positive, south negative.")
            entry("longitude", "Longitude *", "Decimal degrees: east positive, west negative.")
            heading("Time zone", "IANA time zone for local time, sunrise, sunset and dimming.")
            ttk.Combobox(body, textvariable=variables["timezone"], values=zones, state="readonly",
                         style="Setup.TCombobox").pack(fill="x", pady=(0, 5))
            entry("elevation_m", "Elevation (meters)", "Optional airport elevation above mean sea level. Blank uses automatic estimation.")
        elif step == 2:
            heading("Automatic METAR lookup", "Official airport reports are requested automatically; no API key is required.")
            description("Enabled automatically.")
            entry("awos_url", "Online AWOS URL", "Optional compatible HTTP(S) raw observation endpoint.")
            entry("nearby_max_distance_nm", "Nearby airport fallback (NM)", "Maximum distance to a fallback reporting airport; 0 disables it.")
            entry("observation_max_age_minutes", "Maximum observation age (minutes)", "Observations older than this are stale; allowed range 15–120.")
            heading("US regional weather products", "Controls regional NOAA estimates, radar and lightning. Automatic uses airport location.")
            for value, text in (("auto", "Automatic"), ("on", "Enabled"), ("off", "Disabled")):
                tk.Radiobutton(body, text=text, variable=variables["regional"], value=value, bg=BG, fg=FG,
                               selectcolor=PANEL, activebackground=BG, activeforeground=FG).pack(anchor="w")
        elif step == 3:
            heading("Precipitation radar", "Turn this off to avoid downloading and processing radar imagery. Other weather sources and aircraft tracking still work.")
            ttk.Checkbutton(body, text="Enable precipitation radar", variable=variables["precipitation_radar"]).pack(anchor="w")
            heading("Automatic map switching", "Turn this off to stay on the weather display. You can still open the Mini Map.")
            ttk.Checkbutton(body, text="Automatically switch to the map", variable=variables["automatic_map_switching"]).pack(anchor="w")
            heading("Aircraft watchlist", "Enter one aircraft registration per line; blank means no watched aircraft.")
            watch_text = tk.Text(body, height=5, bg=PANEL, fg=FG, insertbackground=FG, relief="flat")
            watch_text.insert("1.0", state["aircraft"])
            watch_text.pack(fill="x")
            entry("overlay_file", "Map overlay (KML)", "Optional map landmarks, boundaries or practice areas.", picker=("KML files", "*.kml"))
            entry("airport_layout_file", "Airport layout (JSON)", "Optional runway/taxiway geometry. Leave blank for the standard marker.", picker=("JSON files", "*.json"))
            entry("relay", "ATIS Relay API key (optional)", "Optional key for Relay weather and supported aircraft destination lookups. Blank preserves an existing key.", secret=True)
        elif step == 4:
            heading("Appearance", "Select the dark or light palette used at launch.")
            for value, text in ((True, "Dark mode"), (False, "Light mode")):
                tk.Radiobutton(body, text=text, variable=variables["dark"], value=value, bg=BG, fg=FG,
                               selectcolor=PANEL, activebackground=BG, activeforeground=FG).pack(anchor="w")
            heading("Launch in fullscreen", "Fill the monitor at startup; F11 toggles fullscreen later.")
            tk.Checkbutton(body, text="Fullscreen", variable=variables["fullscreen"], bg=BG, fg=FG,
                           selectcolor=PANEL, activebackground=BG, activeforeground=FG).pack(anchor="w")
        else:
            data = current()
            for title, key in (("Airport", "icao"), ("Name", "name"), ("Latitude", "latitude"),
                               ("Longitude", "longitude"), ("Time zone", "timezone")):
                label(f"{title}: {data[key]}", bold=True).pack(fill="x", pady=4)
            description("You can change these settings later using MENU → Edit Configuration.")
        if step > 0:
            button(nav, "Back", back).pack(side="left")
        if step >= 2 and step < 5:
            button(nav, "Skip remaining setup", save).pack(side="left", padx=7)
        button(nav, "Save and restart" if step == 5 and editing else "Launch PIWOS" if step == 5 else "Get started" if step == 0 else "Next", advance, True).pack(side="right")

    airport_entry = None
    draw()
    if parent:
        parent.wait_window(root)
    else:
        root.mainloop()
    return state["saved"]
