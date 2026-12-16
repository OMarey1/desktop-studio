# Recover or migrate

Backups live under `~/.local/state/desktop-studio` unless XDG_STATE_HOME is set. Keep original and golden-original together, including their manifest and checksums. They can contain local paths and personal settings. Never attach them to an issue.

1. Before upgrading, finish any trial. Run the installed `~/.local/bin/desktop-studio --export` and store the resulting private archive elsewhere.
2. In the new checkout run `python3 -m desktop_studio --doctor`. Stop if backup integrity fails. Use a known-good archive from the same account. Never regenerate checksums over damaged files.
3. Convert a saved selection to a new file with `python3 -m desktop_studio --convert-profile old.json > new.json`. Never redirect into the input file. Conversion validates legacy keys and adds schema 1 independently of the release version.
4. Inspect `python3 -m desktop_studio --dry-run --apply-profile new.json`. This lists proposed settings and resources. It does not test downloads or guarantee compatibility.
5. Run `python3 install.py --migrate` explicitly to switch launchers. Existing preferences remain readable. Use the GUI to stage changes. CLI application with --apply-profile writes immediately.
6. If the desktop state changed after upgrading and customizations remain active, restore the desktop first. Otherwise keep your existing settings. Run `python3 install.py --rollback`. This restores the preceding launchers or removes the new ones on a first install. It retains version directories, recovery data and downloads.

The installer runs diagnostics on the app and the separate rescue copy. A failed check or timeout rolls back the launcher switch. After a hard interruption, run the installer again to restore the saved launcher set before retrying. The installation guard does not time out changes made later from the settings window. The 60-second trial excludes Shell extensions.

## When the graphical session is unusable

Switch to a text console with Ctrl+Alt+F3 and sign in. Use the normal user account. Run `~/.local/bin/desktop-studio --recover` for interrupted operations, or `~/.local/bin/restore-desktop` to restore original settings. Reopen applications or start a fresh login. The recovery program needs Python, Gio and dconf. GTK and internet access are unnecessary.

If the installed rescue program is lost, extract a **trusted** export into an empty private directory. From that directory run

```sh
mkdir -p state/desktop-studio
cp -a original golden-original state.json state/desktop-studio/
XDG_STATE_HOME="$PWD/state" /usr/bin/python3 -m desktop_studio --restore-original
```

This restores resources tracked at export time. External file edits detected during ordinary recovery are preserved under conflicts. Save newer work separately before using an old archive.
