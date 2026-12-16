# Aurora · GNOME Shell 50

The opt-in Aurora preset selects eight controls. Intelligent hiding, window previews and drag reordering can each be turned off independently. Studio Dock supplies the first-party dock, Dock glass supplies its lens and Dock bounce enables launch feedback. Existing profiles without studio_dock retain their old behavior. Choosing Aurora replaces the current selection. It may turn off legacy effects and unrelated Studio settings. Export recovery data before switching. Use Custom to change just the dock.

## One dock across workspaces

Studio Dock stays on each enabled screen in Overview and the app grid. The GNOME 50 adapter observes the Overview state adjustment. The first part of a swipe scales the dock to five sixths of its desktop size, taking default icons from 48 to 40 pixels. Changing direction retraces that motion. The app grid keeps the compact size. The lens reuses its texture and samples only the scaled rectangle. A fullscreen application still hides the dock outside Overview.

![Studio Dock in the app grid in an isolated session](aurora-grid.png)

**Studio Dock → Show Apps** puts a nine-dot button after Trash. It starts enabled for existing Aurora users. Click **Apply selected** after changing the switch. From the desktop, press Show Apps again to close the grid. Inside Overview the button switches between the grid and the window picker. Turning it off leaves GNOME’s keyboard shortcuts intact.

## Displays and minimizing

**Studio Dock → All displays** is on for Aurora and for upgrades of an existing Studio Dock. Turn it off and select **Apply selected** to keep the dock on your primary display. Favorites and running apps are shared. Each display handles its own available width, fullscreen state, pointer, glass and hiding. Overview and the application grid remain GNOME features. Widgets stay on the primary display.

Studio publishes an icon rectangle in GNOME stage coordinates for each application window. Moving a window between screens changes which dock supplies its destination. The published rectangle follows row layout and magnification, even when Show Apps is toggled. Existing Magic Lamp installations still draw their own animation to the bottom edge. Studio does not patch that extension. On teardown Studio restores the preceding rectangle or clears its temporary value, leaving later external edits alone.

The optional two-display check uses two virtual outputs and five GTK windows. It checks real window geometry with Show Apps on and off, switches to primary only, restores both docks, removes and returns an output using a private compositor, and verifies geometry on cleanup.

```sh
python3 -m tests.shell_isolated --gpu --dual
# With the pinned Magic Lamp v25 zip and receipt in the local cache
python3 -m tests.shell_isolated --gpu --dual --lamp
```

The display test verifies the D-Bus owner is the disposable Shell process before requesting temporary layouts. The second command also reads the active animation’s destination during minimization. Physical mixed-DPI screens, rotations, vertical stacking and long sessions remain release checks.

## How it works

- GNOME provides favorites and running applications. The dock adds Files if available, Downloads and Trash. Pinning, unpinning and dragging favorites into a new order are explicit changes to GNOME favorites. Restoring Studio leaves those user edits in place.
- With intelligent hiding on, a focused window covering the resting dock triggers a delayed slide. Reach the bottom edge or use Ctrl+Alt+Tab to return. Turn it off to reserve screen space. Open an app menu with a right click or Shift+F10. Up to three windows can show live thumbnails. Minimized windows use titles.
- Fixed rest centers drive the magnification field. Critically damped springs adjust each icon’s scale and neighboring offsets on the frame clock. The timeline stops when the icons settle. GNOME’s disabled animations setting suppresses magnification and bounce.
- The lens uses Cogl to sample a dock-sized region of the current paint target. A fragment program displaces samples along the normal of a rounded rectangle, diffuses detailed regions and adds an edge highlight. The production renderer does not write images to disk. Disabling glass, high contrast or an unsupported rendering path uses an opaque background.
- The extension only hides the corresponding Ubuntu Dock actor after Studio Dock maps and receives an allocation. It keeps each corresponding native dock hidden across Overview and the app grid and restores its visibility during cleanup. It does not uninstall Ubuntu Dock, rewrite its preferences or take over the application grid. If the dock cannot fit, the native dock remains available.
- Studio Dock shares the existing managed Shell extension and configuration file with the widgets. The engine journals both. New source modules are verified against the packaged copies. GNOME can cache the previous module until the next login.

## Recovery

Use Apply selected with Studio Dock disabled to remove the dock. Undo last change restores the preceding snapshot. Restore original rolls back all managed customizations. From the same account, run `~/.local/bin/restore-desktop` if the app cannot start. Save work and sign out and back in to clear cached code. See [recovery](recovery.md).

## Verification scope

The headless test uses a private bus and temporary home. It stages a synthetic striped background, drives the motion targets, and compares captures at normal and zero refraction. It checks that the rest timeline stops and that native visibility, favorites and enabled and disabled extension lists return to their initial values. The screenshot probe exists only in the disposable test installation.

Run `python3 -m tests.shell_isolated --gpu` on a development machine with GPU access. On Ubuntu 26.04.1, GNOME Shell 50.1 and Iris Xe, one three-second synthetic sweep over eight icons measured 178 stage paint intervals with a median of 16.67 ms and p95 of 16.98 ms. Refraction changed 527 channel samples in the edge strip and none in the control strip. A simulated overlapping frame triggered hide and reveal. These are headless results. They exclude physical display latency and sustained battery impact.

The development environment produced 213 St theme-node critical messages on startup both with Ubuntu Dock alone and with Aurora. No hardware frame-rate claim follows from software-rendered tests. Physical displays, fractional scaling, real login cycles, input behavior and other Shell extensions still require testing before stable release.

### Overview and idle checks

The isolated test checks the same dock actor across three cycles, including simulated gesture reversal, app-grid activation from both modes, a cancelled swipe and a pointer hit test. It checks hiding Show Apps independently before restoring Ubuntu Dock. Physical touchpad testing remains separate.

Use `python3 -m tests.shell_isolated --gpu --idle` for two 12-second samples of the same Shell process. One run measured 0.42% of one core and 241.1 MiB resident with Aurora, then 0.50% and 242.1 MiB after restoration. Allocations and caches survive extension teardown. These short samples cannot establish incremental memory cost, battery impact or an improvement over a clean login.

### Duplicate dock and gesture diagnostics

Run `python3 -m tests.shell_isolated --gpu --launch-studio` to install into a temporary home, start GNOME on a private bus, then open the real settings app. Repeat with `STUDIO_TEST_AUTOHIDE=1` for a floating native dock. The probe checks every sampled frame for simultaneously mapped, visible dock actors, verifies that the window appears once in the app list and checks Ubuntu Dock after restore. This measures scene state, not the number of physical pixels visible behind a window.

In RC.1 the dock could lose its allocation between notification and an idle callback. A rebuild now retains the native visibility guard on the same monitor. Studio hands off when the replacement maps with nonzero dimensions. If it cannot fit, the native dock is released.

The bottom-dock test uses 36 px Ubuntu icons, floating mode and a second show request after Studio has taken over. Only containers on displays with a working Studio Dock are held hidden. Visibility monitoring ends on teardown. Run `python3 -m tests.shell_isolated --gpu --shutdown` to end the isolated session with Studio still active and check its log for disposed actors.

On GNOME Shell 50.1 an Overview swipe ending at zero progress can report `Invalid overview shown transition from HIDDEN to HIDING`. Run `python3 -m tests.gesture_isolated` for a disposable session with a test observer and no Desktop Studio. The observer calls the installed GNOME handlers directly with zero progress. The update returns before the state enters SHOWING, then the end handler requests HIDING from HIDDEN. This reproduces the exception independently of Studio. It does not identify the physical input sequence or prove that every swipe failure has the same cause. Studio leaves GNOME gesture handlers intact.

GNOME may recalculate fullscreen visibility while Overview is open. Its default fullscreen tracking can then show both the dock and the bottom pointer target over Ubuntu Dock. Studio listens to fullscreen changes on each display and checks Overview state in the same place. The isolated test forces a layout visibility refresh during each of three Overview cycles to catch this regression.

### Hidden dock and popup checks

When a swipe starts with the dock hidden, the reveal finishes within the first 45% of Overview progress. The lens samples only visible framebuffer rows while sliding across the bottom edge. Cancelling returns the dock to its previous hidden position. The isolated test captures an intermediate frame, checks that the lens paints while partially offscreen and verifies that a clicked menu item remains alive through activation.

Run `python3 -m tests.shell_isolated --gpu --windows` to exercise five temporary GTK windows, including a maximized window that switches to fullscreen. Append `--stock` to run the same workload with a test observer in place of Studio. Inspect the logs separately for allocation, shadow, gesture and disposal warnings.
