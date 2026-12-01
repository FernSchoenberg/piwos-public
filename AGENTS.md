# PIWOS public release instructions

This repository is the public, configurable edition, not the development source.
Implement requested future feature changes in the owner's private PIWOS development
repository first. Only publish a public update when the owner explicitly requests
a public sync/release. Do not automatically mirror or merge private history.

Retain the public configuration adapter and generic airport data. Before publishing,
review a file allowlist/diff for personal airport identity, coordinates, facility geometry,
watchlists, KML, user-specific deployment settings, credentials, secrets, and private
history. Preserve the blank aircraft.txt and external config defaults. Run offline
tests (including fetched-revision updater tests). Release an atomic clean snapshot.
