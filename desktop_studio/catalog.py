"""The deliberately small set of desktop features we own."""
from copy import deepcopy

APP_ID = "local.desktopstudio.DesktopStudio"
BMS = "blur-my-shell@aunetx"
DOCK = "dhruva@narkagni"
LAMP = "compiz-alike-magic-lamp-effect@hermes83.github.com"
TIMING = "impatience@gfxmonk.net"
UBUNTU_DOCK = "ubuntu-dock@ubuntu.com"
EXTENSIONS = {
    BMS: (78, 78246), DOCK: (40, 79166), LAMP: (25, 76122), TIMING: (30, 69072),
}
ICON_COMMIT = "73d8040da51a9ed74e47c7366e7e9ff437601a5c"
ICON_PREFIX = "DesktopStudio-WhiteSur-purple"
ICON_NAMES = [ICON_PREFIX, ICON_PREFIX + "-light", ICON_PREFIX + "-dark"]
ROOTS = {
    BMS: "/org/gnome/shell/extensions/blur-my-shell/",
    DOCK: "/org/gnome/shell/extensions/dhruva/",
    LAMP: "/org/gnome/shell/extensions/ncom/github/hermes83/compiz-alike-magic-lamp-effect/",
    TIMING: "/org/gnome/shell/extensions/net/gfxmonk/impatience/",
}
ICON_KEY = "/org/gnome/desktop/interface/icon-theme"
ENABLED_KEY = "/org/gnome/shell/enabled-extensions"
DISABLED_KEY = "/org/gnome/shell/disabled-extensions"
FEATURES = {
    "glass_dock": ("Dock glass", "Live refraction around the dock’s curved edges", "glass"),
    "glass_panel": ("Top panel glass", "A refractive material behind the top bar", "glass"),
    "glass_menus": ("Menu glass", "Panel menus and the calendar", "glass"),
    "glass_quick": ("Quick Settings glass", "The sound, network, and power menu", "glass"),
    "glass_notifications": ("Notification glass", "Readable notifications with refractive edges", "glass"),
    "animated_dock": ("Dhruva dock (legacy)", "A centered dock with fluid hover magnification", "motion"),
    "magic_lamp": ("Magic Lamp", "Curve windows into the dock when minimizing", "motion"),
    "animation_timing": ("Animation timing", "Shorter transitions while keeping motion visible", "motion"),
    "icons": ("WhiteSur icons (legacy)", "Requires previously prepared local icons", "appearance"),
}
LEGACY = set(FEATURES)
FEATURES.update({
    "panel_style": ("Menu bar", "Compact spacing and rounded status controls", "appearance"),
    "theme": ("Window styling", "MacTahoe dark • GTK 3", "appearance"),
    "gtk4": ("GTK 4 styling", "Optional override for modern apps. Reopen apps after applying.", "appearance"),
    "finder": ("Files sidebar", "Rounded selection and compact list view", "appearance"),
    "cursor": ("Pointer", "Mac-style cursor at 24 px", "appearance"),
    "font": ("Typography", "Inter for interface labels and titles", "appearance"),
    "wallpaper": ("Bay landscape", "Light and dark editions follow system appearance", "appearance"),
    "terminal": ("Terminal", "Aura palette for your default Ptyxis profile", "appearance"),
    "overview": ("Workspace overview", "Rounded workspaces with a soft, static backdrop", "motion"),
    "bounce": ("Dock bounce", "Gentle feedback when launching from the animated dock", "motion"),
    "search": ("Quick search", "Find apps, files, calculations and system actions", "productivity"),
    "preview": ("File preview", "Files → Scripts → Quick Look", "productivity"),
    "clock": ("Desktop clock", "Local time above the wallpaper", "productivity"),
    "calendar": ("Calendar", "A compact month view", "productivity"),
    "weather": ("Local weather", "Uses wttr.in only with a city you enter", "productivity"),
})
PRE_AURORA = set(FEATURES)
FEATURES["studio_dock"] = ("Studio Dock", "Aurora • native favorites, running apps, Downloads and Trash", "motion")
AURORA_INITIAL = set(FEATURES)
FEATURES.update({
    "dock_dodge": ("Intelligent hiding", "Hide when the focused window overlaps. Reach the bottom edge to reveal.", "motion"),
    "dock_previews": ("Window previews", "Show running windows in the app’s right-click menu", "motion"),
    "dock_reorder": ("Drag to reorder", "Reorder pinned apps in your GNOME favorites", "motion"),
})
BEFORE_SHOW_APPS = set(FEATURES)
FEATURES["dock_show_apps"] = ("Show Apps", "Add the GNOME application grid button after Trash", "motion")
BEFORE_MULTI = set(FEATURES)
FEATURES["dock_all_monitors"] = ("All displays", "Show a dock on each display and minimize to the window’s own screen", "motion")
DEFAULTS = {
    "features": {key: False for key in FEATURES},
    "sliders": {"refraction": 0.75, "tint": 0.16, "icon_size": 48,
                "highlights": 0.1, "magnification": 1.4, "duration": 0.85},
}
SLIDERS = {
    "highlights": ("Edge highlights", 0., 0.6, 0.01, "glass"),
    "refraction": ("Refraction", 0.05, 1.0, 0.05, "glass"),
    "tint": ("Glass tint", 0.0, 0.6, 0.02, "glass"),
    "icon_size": ("Dock icon size", 32, 80, 4, "animated_dock"),
    "magnification": ("Hover magnification", 1.0, 2.0, 0.1, "animated_dock"),
    "duration": ("Animation duration", 0.4, 1.5, 0.05, "animation_timing"),
}


def profile(value=None):
    result = deepcopy(DEFAULTS)
    if value is not None:
        if not isinstance(value, dict):
            raise ValueError("Expected a profile object")
        if "schema" in value:
            if type(value["schema"]) is not int or value["schema"] != 1:
                raise ValueError("Unsupported profile schema")
            value = {k:v for k,v in value.items() if k!="schema"}
        if not all(isinstance(value.get(k), dict) for k in ("features","sliders")):
            raise ValueError("Invalid profile sections")
        if set(value) != {"features", "sliders"}:
            raise ValueError("Invalid profile sections")
        if set(value["features"]) == LEGACY:
            value = deepcopy(value)
            value["features"] = DEFAULTS["features"] | value["features"]
            value["sliders"].setdefault("highlights", 0.1)
        if set(value["features"]) in (PRE_AURORA,AURORA_INITIAL,BEFORE_SHOW_APPS):
            value = deepcopy(value)
            value["features"]["dock_show_apps"] = value["features"].get("studio_dock",False)
            value["features"]["dock_all_monitors"] = value["features"].get("studio_dock",False)
            value["features"] = DEFAULTS["features"] | value["features"]
        if set(value["features"]) == BEFORE_MULTI:
            value = deepcopy(value)
            value["features"]["dock_all_monitors"] = value["features"]["studio_dock"]
        if set(value["features"]) != set(FEATURES) or set(value["sliders"]) != set(SLIDERS):
            raise ValueError("Profile has missing or unknown controls")
        for key, enabled in value["features"].items():
            if type(enabled) is not bool:
                raise ValueError(f"{key} must be on or off")
        for key, val in value["sliders"].items():
            _, low, high, _, _ = SLIDERS[key]
            if type(val) not in (int, float) or not low <= val <= high:
                raise ValueError(f"{key} must be between {low} and {high}")
        result = deepcopy(value)
    return result


def required_extensions(value):
    f = value["features"]
    return [uuid for uuid, needed in (
        (BMS, f["overview"] or any(f[k] for k in f if k.startswith("glass_") and not (k=="glass_dock" and f["studio_dock"]))),
        (DOCK, f["animated_dock"]), (LAMP, f["magic_lamp"]),
        (TIMING, f["animation_timing"]),
    ) if needed]


def preset(lite=False):
    result = profile()
    # No external downloads, Shell replacements or global CSS on the safe path.
    result["features"]["search"] = True
    result["features"]["finder"] = not lite
    return result


def export_profile(value):
    return {"schema": 1, **profile(value)}


def aurora():
    """The first-party dock preset requires no third-party extensions."""
    value = profile()
    value["features"].update(studio_dock=True, glass_dock=True, bounce=True, dock_dodge=True, dock_previews=True, dock_reorder=True, dock_show_apps=True, dock_all_monitors=True)
    return value
