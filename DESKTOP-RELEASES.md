# Desktop release process

All three desktop packages share one version and one GitHub release.
Windows development pushes build test artifacts only; they no longer create releases.
The combined desktop release workflow on macos-development builds the two Mac
architectures and the exact Windows commit identified by WINDOWS_SOURCE in that
workflow. It publishes only if all three native jobs pass.

To publish a new desktop version:
1. Set desktop_version.py to the new shared version on windows-development and
   commit the desired Windows changes.
2. Set desktop_version.py to the same version on macos-development. Update the
   RELEASE_VERSION and WINDOWS_SOURCE values in the combined workflow to match
   that version and the exact Windows commit.
3. Push macos-development. The workflow checks both version numbers and the Windows
   checkout SHA, creates all three artifacts, verifies checksums, and publishes
   desktop-v<version>-beta with all three downloads and SHA256SUMS.txt.

Do not move old tags or overwrite historical release assets. The updater accepts
both platform-specific and combined release tags and selects only the appropriate
asset. Older desktop builds need one manual install of the combined release.
Raspberry Pi remains on main and uses its separate Git updater.
