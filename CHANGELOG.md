# Change log

Changes follow [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## Unreleased

## [0.2.0](https://github.com/OMarey1/desktop-studio/releases/tag/v0.2.0) — 2026-12-16

The first stable Aurora release includes the opt-in Studio Dock, GPU refraction, gesture transitions, Show Apps and per-display controls introduced in RC.1. The following fixes complete the release.

- Keep Ubuntu Dock hidden while Studio Dock refreshes the running app list after login. Restore native controls on fallback and teardown.
- Reserve scaled padding on crowded displays and keep tracking app windows when only the secondary dock fits.
- Load Shell preferences asynchronously and cancel stale reads and weather requests on teardown.
- Reject incomplete rollback records, damaged snapshot inventories and missing required baselines before changing settings.
- Check cached Studio extension metadata and file lists, reject linked ownership markers and restore the old asset tree if a replacement rename fails.

## [0.2.0-rc.1](https://github.com/OMarey1/desktop-studio/releases/tag/v0.2.0-rc.1) — 2026-12-16

- Add **All displays** with per-screen layout, hiding, fullscreen handling and live display changes.
- Align minimize targets with each app icon, including after Show Apps changes the row width. Restore prior targets on teardown.
- Show app names on hover and keyboard focus, improve light appearance contrast and cache shader uniform locations.
- Reduce repeated spring calculations and skip duplicate pointer targets.

- Reveal a hidden dock earlier during swipes and keep glass active as the dock crosses the screen edge.
- Defer popup cleanup until the click and closing animation finish. Skip motion before the dock reaches the stage.

- Adopt Aurora artwork and add an opt-in dock profile with local Shell modules.
- Animate pointer-driven magnification, neighbor displacement and launch feedback.
- Refract the compositor backdrop inside the rounded dock with configurable tint and edge highlights.
- Keep Ubuntu Dock installed, recover its runtime visibility, and preserve old selections on profile import.
- Hide the bottom reveal strip in Overview and refresh recovery checksums when replacing Shell modules.
- Retry handoff after the initial allocation, suppress a reappearing Ubuntu Dock behind the lens and cancel pending dock work during Shell teardown.
- Keep one Aurora dock through desktop, Overview and app grid. Follow swipe progress, including reversals, and hide the edge trigger during Overview.
- Add an optional Show Apps button after Trash. Preserve existing Studio Dock profiles and restore native visibility on disable.
- Add optional intelligent hiding, drag reordering for favorites and live previews in the application menu.
- Follow magnification with a moving highlight and stop animating at rest.
- Check both installed builds and roll back launchers on failed diagnostics. Recover an interrupted switch on the next installer run.
- Test geometry, spring reversal, GPU output, native dock handoff, undo and offline recovery.

### 0.1.0 development baseline

Commit 962480f used the internal prototype label 2.0.0 and has no release tag.

### Added
- Versioned local installation, explicit migration, launcher rollback and profile conversion.
- Redacted diagnostics, dry-run summaries, settings search and a pre-apply review.
- Isolated checks, source and user bundles, issue templates and governance.

### Changed
- Recommended presets keep Ubuntu Dock and wallpaper. Legacy integrations are optional.
- Scoped Nautilus styling tones down selection feedback and unifies navigation controls.

### Fixed
- Repeated search activation toggles one window. File queries use a bounded worker.
- Legacy dock configuration restores Trash, Downloads and mounts and hides the branded grid launcher.

### Security
- Verify extension downloads against pinned SHA-256 values before extraction.
- Remove downloaded WhiteSur installer execution and block replacement of missing active backups.
