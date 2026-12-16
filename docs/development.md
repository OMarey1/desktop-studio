# Developer guide

Use Ubuntu 26.04 and the system Python with PyGObject. Install build dependencies in a disposable development environment using the package list in the CI workflow.

```sh
meson setup build
meson test -C build --print-errorlogs
python3 -m tests.shell_isolated
python3 packaging/bundle.py
(cd dist && sha256sum -c SHA256SUMS)
```

The Meson suite covers unit tests, an isolated real dconf session, a GTK smoke test and a two-process launcher test, dialog cancellation and GJS motion tests. The separate headless GNOME smoke test needs working rendering and a user session. It checks activation, rendered lens pixels, motion and restoration, with manual interaction gates in [release checks](release.md). Avoid running hardware tests on a primary account.

## Architecture

The Python package retains its import paths during migration. New boundaries follow these responsibilities.

| Boundary | Current implementation | Contract |
|---|---|---|
| Application | ui, launcher | Stage profiles, present changes and issue explicit commands |
| Core | catalog, engine | Validate inputs, lock, snapshot and journal writes, verify results |
| Services | diagnostics, recovery | Redacted checks, recovery, preview expiry and export |
| Integrations | platform, resources, assets | GNOME settings, files and optional assets |
| Shell | extension.js, stylesheet.css | Studio Dock, lens, motion, panel and desktop cards |
| Packaging | install.py, packaging | Versioned per-account installation and distribution |

New Shell modules must remove every actor, timer, signal and pending operation on disable. Separate background I/O and decoding from rendering. Avoid global prototype changes. Gate new adapters by GNOME version and report fallback reasons. Keep the rescue copy free of GTK dependencies.

## CLI

- --version prints the software version.
- --doctor emits a redacted report. Review it before sharing. --status is detailed and can contain local paths.
- --convert-profile FILE emits a schema 1 JSON object with features and sliders. Legacy unversioned profiles remain readable. Unknown keys and unsupported versions are rejected.
- --dry-run --apply-profile FILE lists proposed resource changes. --dry-run --apply-all inspects the safe preset.
- --undo, --recover, --restore-original and --export operate on the local account.

Profiles are data. Avoid secrets, executable content and local file paths. The app keeps a separate version history from the profile schema.

The legacy extension digest list was frozen from the locally tested prototype downloads. Before promotion, independently verify the exact upstream ZIPs and their provenance. The fixture-dependent full integration suite expects all legacy resources including prepared icons. Use a disposable account with a private D-Bus session and a temporary XDG_CONFIG_HOME. External icon build scripts are never invoked.
