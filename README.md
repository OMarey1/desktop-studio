![Desktop Studio — Shape your desktop. Keep a way back.](assets/identity/hero.png)

[![Checks](https://github.com/OMarey1/desktop-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/OMarey1/desktop-studio/actions/workflows/ci.yml)
[![Release](https://img.shields.io/badge/v0.2.0--rc.1-prerelease-7057cb)](https://github.com/OMarey1/desktop-studio/releases/tag/v0.2.0-rc.1)
[![License](https://img.shields.io/badge/license-GPL--3.0--or--later-276dcb)](LICENSE)
![Ubuntu 26.04 · GNOME 50 · Wayland](https://img.shields.io/badge/Ubuntu%2026.04-GNOME%2050%20%C2%B7%20Wayland-e95420)

**Desktop Studio** brings Mac-inspired shortcuts, styling and motion to your Linux desktop. Choose individual changes in a native GTK app, see what will change, and keep an offline path back to your original settings.

[Install](#install-from-source) · [Recover](#go-back) · [Roadmap](ROADMAP.md) · [Report an issue](https://github.com/OMarey1/desktop-studio/issues/new/choose) · [Build](docs/development.md)

> **Development preview.** The new defaults preserve Ubuntu Dock, wallpaper, button placement and language switching. Legacy Shell effects can cause lag or missing icons. Leave them off on your daily desktop. No stable release has been published.

## Aurora · v0.2.0-rc.1

![Studio Dock at 1.4× magnification over a striped test background](docs/aurora.png)

The new **Aurora** profile runs Studio Dock, its GPU lens and launch bounce locally. It needs neither Dhruva nor Blur my Shell. This screenshot comes from an isolated GNOME 50 compositor with diagonal stripes to make edge refraction visible.

Select **Overview → Aurora → Apply selected**. Review the changes, especially if you already use a custom profile. Aurora is a complete preset. To keep other selections, use **Studio Dock** in the sidebar instead. Enable Studio Dock before enabling Dock glass. Sign out and in if prompted. Leave the legacy dock off.

The same dock follows your swipe into Overview and the app grid. Use **Studio Dock → Show Apps** to show or hide the grid button after Trash. Adjust icon size, hover magnification and duration in **Studio Dock**. Set refraction, tint and highlights in **Liquid Glass**. Right-click an application for window and pinning actions. Turn off Dock glass for an opaque dock. The 60-second trial excludes the dock.

Enable **Intelligent hiding** to clear space for the focused window. Move to the bottom edge to reveal the dock. Drag favorites to reorder them. Right-click or press Shift+F10 for window previews. Use **All displays** for a dock on each screen, or turn it off to use only the primary display. App labels appear on hover and keyboard focus. See [implementation and recovery](docs/aurora.md).

## See it in action

![Original Ubuntu, staged profile, applied settings and restored state](docs/walkthrough.gif)

The actual settings window in an isolated Ubuntu session. This sequence shows selection, application and recovery. The preview panel illustrates the selection. See the [visual test checklist](docs/design.md) for the desktop surfaces still under development.

| Choose | What changes on a fresh installation |
|---|---|
| Aurora | First-party dock with 48 px icons, 1.4× magnification, live refraction and bounce |
| Original Ubuntu | Restore the backed-up state of managed settings and files |
| Golden Gate Lite | Open local search with a free shortcut |
| Golden Gate | Add scoped Files styling to Lite |
| Custom | Choose individual features and tune their sliders |

**Apply all** loads Golden Gate. It leaves experimental options off. If you have an active legacy profile, switching presets can remove its effects. Export a private recovery archive first.

## Install the release candidate

Download the user archive and SHA256SUMS from [Aurora RC 1](https://github.com/OMarey1/desktop-studio/releases/tag/v0.2.0-rc.1) into an empty folder. Check the requirements below first. For a fresh install, run these commands in that folder. Stop if verification fails.

```sh
sha256sum --check --ignore-missing SHA256SUMS &&
tar -xzf desktop-studio-0.2.0-rc.1-user.tar.gz &&
cd desktop-studio-0.2.0-rc.1 &&
python3 install.py
```

## Install from source

Use Ubuntu 26.04 with GNOME 50 on Wayland. Use your normal user account. This preview targets the standard Ubuntu desktop with Python 3, PyGObject, GTK 4, libadwaita, dconf, GSettings and a systemd user session. Only install from a checkout you trust.

```sh
python3 -m desktop_studio --doctor
python3 -m desktop_studio --dry-run --apply-all
python3 install.py
~/.local/bin/desktop-studio
```

Select **Golden Gate Lite** for a first run, click **Apply selected** and review the changes. Try **Super + /** and type a calculation such as `6 * 7`. Press Enter to copy, Escape to close, or press the shortcut again to dismiss. Overview shows the assigned shortcut if another app already uses that key.

**Upgrading from the prototype?** Read [migration and rollback](docs/recovery.md) before running `python3 install.py --migrate`. The installer changes launchers only after staging a versioned build. Installation does not apply a desktop profile.

## Go back

Choose **Undo last change** for one step or **Restore original** for a full desktop reset. From a terminal or text console, sign in as the same user and run

```sh
~/.local/bin/restore-desktop
```

Save work before logging out and back in if Shell still shows cached effects. For an interrupted operation use `~/.local/bin/desktop-studio --recover`. Keep your recovery directory private. [Full recovery guide](docs/recovery.md)

## Explore individual features

| Surface | Available today | Limits |
|---|---|---|
| Search | Applications, indexed files, calculations and actions | File results need localsearch |
| Files | Sidebar, path controls and quieter selection status | Reopen Files after applying |
| Quick Look | Files → Scripts → Quick Look | Basic images, text, first PDF page with pdftoppm. Use trusted files only |
| Dock and glass | Studio Dock and its lens, plus separate legacy integrations | Experimental. A new login may be required |
| Widgets | Clock, calendar and city weather | Weather sends the configured city to wttr.in every 30 minutes |
| Recovery | Checked backups, conflict copies and 60-second trials | Trials cover live adjustments only. Installs, shortcuts and GTK files are excluded |

## For developers

Start with [architecture and tests](docs/development.md), [design references](docs/design.md) and [release gates](docs/release.md). See the [isolated GPU test](docs/aurora.md#verification-scope) for preliminary frame timings. Physical display benchmarks are pending. See the [roadmap](ROADMAP.md) for the remaining work.

[Community guidelines](CODE_OF_CONDUCT.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Acknowledgments](THIRD_PARTY_NOTICES.md)

Copyright 2026 OMarey1. Licensed under [GPL-3.0-or-later](LICENSE). Desktop Studio is an independent project.
