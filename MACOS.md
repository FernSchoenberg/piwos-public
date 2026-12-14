# PIWOS for macOS — Beta

Target: macOS 15 (Sequoia) or newer. Choose arm64 for Apple Silicon (M-series)
or x86_64 for Intel. Open the DMG and drag PIWOS.app to Applications.
No separate Python installation is required.

The app is ad-hoc signed for integrity, not signed with an Apple Developer ID or
notarized. macOS may prevent or warn about launching it. Only obtain PIWOS from
its official GitHub repository and verify the published SHA-256 checksum.

First launch requires a valid airport identifier and coordinates; subsequent
optional setup pages can be skipped. Airport lookup works offline using a
packaged OurAirports snapshot; verify retrieved details before saving.
MENU → Edit Configuration reopens the existing settings, including the IANA
time-zone dropdown and file pickers, and restarts on save.

Configuration: ~/Library/Application Support/PIWOS
Map cache: ~/Library/Caches/PIWOS
Log: ~/Library/Application Support/PIWOS/piwos.log

Airport data: https://ourairports.com/data/ (public domain).
Time-zone data derived using timezonefinder / timezone-boundary-builder
(ODbL; see https://github.com/evansiroky/timezone-boundary-builder).
Weather sources and aviation disclaimer are the same as the main PIWOS project.

The workflow verifies native architectures and bundled decoders, Tk, lookup,
application imports and DMG integrity before publishing a beta. Full manual
testing on both Mac architectures remains necessary. Not for operational
flight decisions or satisfying aviation weather requirements.

Desktop release downloads are published together with Windows in one GitHub release.
The three platform builds share a version number. Previous platform-specific betas
are retained as historical releases; install the first combined release manually.

To change radar settings before launching the display, run `open -a PIWOS --args --setup`
from Terminal while PIWOS is closed. On the Aircraft and maps page, uncheck precipitation
radar or automatic map switching. Both are enabled by default. Turning off precipitation
radar prevents its download worker from starting.
