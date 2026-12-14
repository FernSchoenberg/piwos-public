# Windows development preview

This branch is isolated from main. Windows development builds produce test artifacts.
Published desktop releases are built together with both macOS architectures by the
macOS branch's desktop release workflow. See GitHub Releases for the combined downloads.

The Windows Actions workflow builds a standalone x64 executable, bundles NOAA regional
weather decoders, and checks that the executable can load them. Download a successful
workflow's artifact and extract the ZIP before running the EXE. It is unsigned.

Configuration is stored in %APPDATA%\PIWOS. First startup opens the required airport
setup wizard; optional pages may be skipped after the airport is validated. MENU →
Edit Configuration reopens the existing settings and restarts the application on save.
Windows release checking opens GitHub Releases rather than attempting the Linux updater.

Airport lookup uses a build-time snapshot of [OurAirports](https://ourairports.com/data/)
(public domain; verify returned coordinates). Time zones are derived from timezonefinder
and timezone-boundary-builder data (ODbL); users can choose their own IANA time zone.
A failed or ambiguous lookup can be entered manually.

The Windows executable must pass build and runtime smoke tests before distribution.
Manual validation of the full GUI, weather feeds, restart and configuration workflow
is still required. No release is published by this development workflow.

To change radar settings before launching the display, run the EXE with `--setup`.
On the Aircraft and maps page, uncheck precipitation radar or automatic map switching.
Both are enabled by default. Disabling precipitation radar prevents its worker from starting.
