# Desktop Studio 2.0

Desktop Studio customizes the current Ubuntu GNOME 50 account. It uses a native GTK 4 and libadwaita settings window. The original desktop, files, installed apps, right-side window buttons, input languages, Ubuntu keyboard shortcuts and native touchpad gestures stay available.

## Use the app

Open **Desktop Studio** from Applications. Choose a profile under **Overview** and click **Apply selected**. Individual switches and sliders turn the selection into **Custom**. The last applied custom selection is retained across preset changes. The illustrated preview shows the landscape and dock arrangement.

- **Original Ubuntu** restores the recorded desktop.
- **Golden Gate** applies the main appearance, dock, refraction, workflow and motion settings. **Apply all** selects this preset with 48 px icons and 1.4× magnification.
- **Golden Gate Lite** keeps Ubuntu Dock and reduces live effects. Menu effects stay available.
- **Custom** loads saved individual choices, including migrated 1.0 slider preferences.

The global GTK 4 theme and desktop widgets require explicit selection. Files gets a scoped sidebar rule in gtk.css separately. Reopen applications to reload styles. Some sandboxed apps and applications with custom toolbars use their own appearance. The first login after installation loads new Shell extensions. If Ubuntu Dock is still active, click **Apply selected** again after logging in to switch docks.

**Try for 60 seconds** previews installed styles, wallpaper, terminal settings and live animation or glass adjustments. It skips installations, extension enablement, scripts, GTK files and shortcuts. A separate systemd user timer restores the prior values even if you close Desktop Studio. A temporary login entry covers a session ending mid-preview. **Keep changes** commits just the previewed settings.

## Shortcuts and widgets

- **Super + /** opens local search if available. The app checks GNOME bindings and considers Super + K and Super + Shift + / as alternatives. The assigned key appears on Overview. Type an app name, indexed file name, a basic arithmetic expression or a system action. Enter opens the selection or copies a calculation. Esc closes the window.
- **Files → right click → Scripts → Quick Look** previews a local image, text, the first PDF page or file information. Press Esc to close.
- Clock and calendar use local time. Weather sends only an explicitly entered city to wttr.in over HTTPS every 30 minutes while enabled. Leave it off to avoid weather requests.

## Recovery

**Undo last change** uses the preceding snapshot. **Restore original** removes Studio-owned desktop assets and restores managed settings, including keys that were originally unset. The app, saved preferences, backups and download cache remain available. Use the following commands as your normal user. The independent rescue copy works from a text console such as Ctrl+Alt+F3 without GTK, a running GNOME Shell or downloads.

```sh
~/.local/bin/restore-desktop
~/.local/bin/desktop-studio --recover
~/.local/bin/desktop-studio --undo
~/.local/bin/desktop-studio --status
~/.local/bin/desktop-studio --export
```

Use --recover for an interrupted operation. A failed integrity check stops changes. The state directory is ~/.local/state/desktop-studio. Keep original and golden-original intact. They hold the original baseline and the extra 2.0 resources. The operations directory retains the three most recent snapshots. Externally edited files are saved under conflicts before restoration. Independently installed assets are left in place. A new login clears any effects cached by Shell.

**Export recovery archive** saves a private tar.gz in the state directory. It includes both baselines, current state and the recovery module. Keep a copy outside that directory. The archive is account-specific. To use it when the installed program is unavailable, extract a trusted export into a new private directory and run the following there. This uses the extracted snapshots without overwriting the live backup folder.

```sh
mkdir -p state/desktop-studio
cp -a original golden-original state.json state/desktop-studio/
XDG_STATE_HOME="$PWD/state" /usr/bin/python3 -m desktop_studio --restore-original
```

## Packages and development

Pinned components include Blur my Shell 78 with the refraction pipeline, Dhruva 40, Magic Lamp 25, Impatience 30, WhiteSur purple icons, MacTahoe Dark solid at 1e45e19f510edb8cde18fa84d6cd5319f60b086b, apple_cursor 2.0.1 and Inter Variable. The two bay illustrations are generated locally. Package URLs and checks appear in desktop_studio/assets.py, catalog.py and resources.py. Downloads are cached. No system packages or boot settings are changed.

```sh
python3 install.py
python3 -m desktop_studio --prepare
python3 -m desktop_studio --apply-all
python3 -m desktop_studio --apply-profile profile.json
python3 -m unittest discover -s tests -v
env GSETTINGS_BACKEND=memory GDK_BACKEND=x11 PYTHONPATH=. xvfb-run -a python3 tests/gui_smoke.py
env XDG_CONFIG_HOME="$(mktemp -d)" DESKTOP_STUDIO_ISOLATED=1 dbus-run-session -- python3 -m tests.integration_isolated
python3 -m tests.shell_isolated
```

Profiles are JSON objects with features and sliders as defined in catalog.py. Run isolated integration tests after preparing packages. The Shell test runs a temporary software-rendered compositor. tests.apps_isolated uses an empty home and private X display with the active GTK sidebar rule. tests.frame_sample opens Desktop Studio briefly on the actual display and measures GTK frame clock intervals.
