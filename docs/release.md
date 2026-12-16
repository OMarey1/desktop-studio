# Maintainer release checklist

OMarey1 owns upstream branch creation, integration, tags and publication. For the initial rollout, include the workflow and Meson files together on the first owner branch. Confirm the verify job reports on that revision. Review Actions permissions, collaborator list, CodeQL results and all active branch and tag rules. Never bypass checks to publish.

## Required evidence

- [ ] Clean user and source bundle installs, interruption during staging, migration, uninstall and rollback.
- [ ] Offline recovery from TTY, corrupted and missing backups, conflicting edits, exact restoration of unset keys, symlinks, extension state and shortcut lists.
- [ ] Run the [13 visual cases](design.md) in English and Arabic, both color schemes, high contrast and reduced motion at 100%, 125%, 150% and 200%, including multiple monitors.
- [ ] Log out and back in twice in a test account. Navigate every app-grid page. Launch pinned apps. Check desktop icons, Trash, language switching, shortcuts and window buttons.
- [ ] Exercise Files, Settings, Zen Browser, ChatGPT Desktop, terminal and GTK sample applications. Compare Shell logs for new errors.
- [ ] Document the hardware performance run below. Record unsupported configurations explicitly.

## Post-RC.1 review

The RC.1 tag reproduced overlapping dock actors in 26 of 33 sampled frames when the settings application opened in a fresh isolated session. Three runs after the handoff change recorded zero overlaps in 31, 31 and 30 frames. Each found one running Desktop Studio item. See the [launch regression probe](aurora.md#duplicate-dock-and-gesture-diagnostics).

A headless Intel GPU run on GNOME Shell 50 recorded 178 hover intervals at 16.66 ms median and 17.07 ms p95. The same Shell process sampled for 12 seconds per state used 0.17% of one logical core and 249.2 MiB RSS with Aurora, then 0.42% and 251.2 MiB after restoration. These are whole-process samples. They do not establish the cost of Aurora relative to a clean login. Matched five-window runs with and without Aurora both logged 213 Ubuntu Dock theme-node warnings.

The maintainer confirmed that opening Desktop Studio after a fresh Wayland login no longer duplicated the dock. Backup and Undo verification succeeded after login. One delayed touchpad hold event occurred during startup. No further input errors appeared during the launch check.

**v0.2.0 scope.** The stable release targets Ubuntu 26.04 with GNOME 50 on Wayland. Physical mixed-DPI setups, sustained performance and battery tests, the complete accessibility and application matrix, and extended login and gesture testing remain outstanding. Unchecked items above are not certified.

## Local preview evidence

Ubuntu 26.04.1, GNOME Shell 50.1, Intel Iris Xe, headless Wayland. Two virtual displays (1440×900 and 1152×768) passed window movement, alignment, removal and return. The Magic Lamp v25 probe measured horizontal centers of 2103 and 2132 logical pixels on the second screen with Show Apps enabled and disabled respectively. Each matched the displayed icon within one pixel.

One 178-interval synthetic hover trace measured 16.67 ms median and 17.02 ms p95. The same running Shell sampled for 12 seconds each reported 0.25% CPU and 250.0 MiB RSS with Aurora and 0.50% CPU and 252.5 MiB after restore. These are preliminary measurements. Cache retention, sampling noise and the short workload make them unsuitable for estimating added memory or claiming a speedup. See [Aurora tests](aurora.md) for commands and existing isolated-session warnings.

## Performance protocol

Use the same Iris Xe machine at 60 Hz, fixed power mode, identical workload and resolution. Start from a clean account. Compare stock, Lite and standard after a fresh login each. Allow 60 seconds to settle, sample process CPU and proportional memory for 60 seconds, then record three repeated interaction traces in Sysprof. Include Shell and child processes. Use at least 30 warm search activations and compare the 95th percentile. Record environment, sample sizes, medians, tail latency and unexpected errors with the release notes.

| Measure | Goal | Result |
|---|---|---|
| Frame interval p95 | ≤ 18 ms | Pending |
| Added idle CPU | < 1% of one core | Pending |
| Added idle memory | < 150 MB | Pending |
| Warm search p95 | < 150 ms | Pending |
| Added idle animations and Shell errors | Zero | Pending |

## Publish

Update the version and dated changelog. Run the [build and tests](development.md) on the final revision. The maintainer merges the passing PR, creates a signed vX.Y.Z tag from that commit and prepares a draft release with both bundles and SHA256SUMS. Include tested configurations, limitations, screenshots, attribution and the recovery guide. Verify all draft assets against local hashes. Publish only after all gates pass. Verify release attestation and assets using gh release verify and gh release verify-asset. Use a new patch release for corrections.

## Code scanning

Verify GitHub's default CodeQL setup has completed analyses for Python and JavaScript on the release revision. A queued run is insufficient. If default setup is unavailable, switch it off and install the pinned advanced configuration from packaging/codeql.yml.example as .github/workflows/codeql.yml on an owner branch. Use only one CodeQL configuration at a time.
