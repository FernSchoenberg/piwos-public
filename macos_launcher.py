"""PyInstaller macOS app entry point; leaves other branches unchanged."""
import json
import os
import subprocess
import sys
from pathlib import Path

from airport_config import DEFAULT_CONFIG, load_config

def self_check(path):
    import eccodes
    import netCDF4
    from zoneinfo import ZoneInfo
    from desktop_setup import lookup_airport
    import tkinter
    grib = eccodes.codes_grib_new_from_samples("regular_ll_sfc_grib2")
    try:
        assert eccodes.codes_get(grib, "edition") == 2
    finally:
        eccodes.codes_release(grib)
    with netCDF4.Dataset("memory", "w", diskless=True, persist=False) as dataset:
        dataset.createDimension("test", 1)
    assert lookup_airport("KJFK")["timezone"] == "America/New_York"
    ZoneInfo("America/New_York")
    root = tkinter.Tk()
    root.withdraw()
    from macos_menu import smoke_test
    smoke_test(root)
    root.destroy()
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        config = Path(directory) / "airport.json"
        config.write_text(json.dumps(dict(icao="KJFK", latitude=40.64, longitude=-73.78,
                                         timezone="America/New_York")), encoding="utf-8")
        os.environ["PIWOS_CONFIG"] = str(config)
        import piwos
        assert piwos.AIRPORT_ID == "KJFK"
        from desktop_setup import CREDITS_TEXT, FREE_MESSAGE
        assert piwos.CREDITS_TEXT == CREDITS_TEXT == "By Fern\nDedicated to Beck, Rachel,\nand Malcom 1923 - 2023\nBlue Skies and Tailwinds"
        assert FREE_MESSAGE == "PiWOS is free. if you paid for it, you were scammed"
        assert ("Credits", "credits") in piwos.menu_entries(dict(dark=True, rounded=True, mini=False, landmark_labels=True, page_seconds=15, dimming={"enabled": False}, test_category="AUTO", test_relay=False, test_lightning=False))
        assert any(action == "edit_configuration" for _, action in piwos.menu_entries(dict(dark=True, rounded=True, mini=False, landmark_labels=True, page_seconds=15, dimming={"enabled": False}, test_category="AUTO", test_relay=False, test_lightning=False)))
    Path(path).write_text("OK", encoding="utf-8")


def main():
    from tkinter import messagebox
    from desktop_setup import PREFS, read_json, run_setup
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    DEFAULT_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    if getattr(sys, "frozen", False) and "--self-check" not in sys.argv or sys.stdout is None:
        sys.stdout = open(DEFAULT_CONFIG.parent / "piwos.log", "a", encoding="utf-8", buffering=1)
        sys.stderr = sys.stdout
    elif sys.stderr is None:
        sys.stderr = sys.stdout
    if len(sys.argv) == 3 and sys.argv[1] == "--apply-desktop-update":
        from desktop_update import apply_update
        apply_update(sys.argv[2])
        return
    if len(sys.argv) == 3 and sys.argv[1] == "--self-check":
        self_check(sys.argv[2])
        return
    if "--setup" in sys.argv:
        if not run_setup():
            return
    else:
        try:
            load_config()
        except (ValueError, OSError):
            if not run_setup():
                return
    try:
        import piwos
        prefs = read_json(PREFS)
        piwos.launch_gui(dark=prefs.get("dark", True), fullscreen=prefs.get("fullscreen", False))
        if piwos.DESKTOP_RESTART_REQUESTED:
            env = os.environ.copy()
            env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
            cmd = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, __file__]
            subprocess.Popen(cmd, env=env)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        messagebox.showerror("PIWOS", f"Unable to start: {exc}\nSee piwos.log in {DEFAULT_CONFIG.parent}.")

if __name__ == "__main__":
    main()
