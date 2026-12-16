# Visual regression library · macOS 27 Golden Gate

Use the [macOS reference](https://www.apple.com/os/macos/) and [2026 changes](https://developer.apple.com/videos/play/wwdc2026/102/). Reproduce interactions using original assets. Capture sanitized fixtures in a disposable account. Avoid committing private screenshots.

| Reference | Check |
|---|---|
| 1 | [Dock](https://support.apple.com/en-mt/guide/mac-help/mchlp1119/27/mac/27) keeps favorites, running indicators, Downloads, mounts and Trash. Check the launcher and neighboring icon motion. |
| 2 | Select the last Files row. Check status contrast, height and obstruction. |
| 3 | Navigate a long path. Check clipping and gaps between breadcrumbs. |
| 4 | Hover back and forward. Highlight stays inside the parent. |
| 5 | Compare [Finder](https://support.apple.com/en-euro/guide/mac-help/mchlp3011/27/mac/27) sidebar, spacing, list and icon views. |
| 6 | Check the overflow button at rest, hover, keyboard focus and press. |
| 7 | Test panel contrast with light, dark and patterned backgrounds. |
| 8 | Calendar hover and active states form one highlight. |
| 9 | [Control Center](https://support.apple.com/en-asia/guide/mac-help/mchlc9d0e1f2/27/mac/27) remains readable over text and imagery. Check segmented toggles. |
| 10 | Preserve both wallpaper URIs, button positions and custom title bars. |
| 11 | Repeated search shortcuts never stack windows. Check Esc and focus return. |
| 12 | Compare icon identity at 16–512 px, in the dock and application grid. |
| 13 | Check [widgets](https://support.apple.com/guide/mac-help/add-and-customize-widgets-mchl52be5da5/27/mac/27) across time, localization and offline transitions. |

Use [concentric geometry](https://developer.apple.com/videos/play/wwdc2025/356/) with inner radius equal to outer radius minus inset, capped at half the available dimension. Use [adaptive materials](https://developer.apple.com/videos/play/wwdc2025/219/) with one refracting layer per group, readable fills inside it and opaque fallback where required. These are design targets. Aurora implements the dock lens locally. Other Shell surfaces still use third-party effects.

## Identity studies

Aurora is the selected mark. The installed icon uses the dark vector variant.

![Three candidates with variants, size and placement tests](../assets/identity/comparison.png)

Inspect the [Prism Window](../assets/identity/scale-1.png), [Studio Monogram](../assets/identity/scale-2.png) and [Aurora](../assets/identity/scale-3.png) at 512 px. Regenerate with python3 assets/identity/proofs.py.
