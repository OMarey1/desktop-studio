"""GNOME adapter. No GTK dependency: recovery works from a text console."""
import configparser
import io
import os
from pathlib import Path
import subprocess
import time
import xml.etree.ElementTree as ET

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

from .catalog import ENABLED_KEY, DISABLED_KEY


def run(args, timeout=30):
    result = subprocess.run(args, text=True, capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or f"Failed: {args[0]}")
    return result.stdout.strip()


def parse_dump(root, text):
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    if not text.strip():
        return {}
    parser.read_file(io.StringIO(text))
    return {root + ("" if section == "/" else section.strip("/") + "/") + key: value
            for section in parser.sections() for key, value in parser.items(section)}


class GnomePlatform:
    def __init__(self):
        bus_path = Path(f"/run/user/{os.getuid()}/bus")
        if not os.environ.get("DBUS_SESSION_BUS_ADDRESS") and bus_path.exists():
            os.environ["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={bus_path}"
        self.registry = {}
        self._proxy = None
        self.register_system()

    def register_system(self):
        self.register_source(Gio.SettingsSchemaSource.get_default(), (
            "org.gnome.desktop.interface", "org.gnome.shell",
        ))

    def register_source(self, source, identifiers):
        for identifier in identifiers:
            schema = source.lookup(identifier, True)
            if not schema or not schema.get_path():
                continue
            settings = Gio.Settings.new_full(schema, None, None)
            for key in schema.list_keys():
                self.registry[schema.get_path() + key] = (settings, schema.get_key(key), key)

    def register_schemas(self, directory):
        directory = Path(directory)
        if not (directory / "gschemas.compiled").exists():
            run(["glib-compile-schemas", "--strict", str(directory)])
        source = Gio.SettingsSchemaSource.new_from_directory(
            str(directory), Gio.SettingsSchemaSource.get_default(), False)
        ids = []
        for xml in directory.glob("*.gschema.xml"):
            ids.extend(s.attrib["id"] for s in ET.parse(xml).getroot().findall("schema"))
        self.register_source(source, ids)

    def read(self, path):
        value = run(["dconf", "read", path])
        return value or None

    def dump(self, root):
        return parse_dump(root, run(["dconf", "dump", root]))

    def write(self, path, value, restoring=False):
        if value is None:
            run(["dconf", "reset", path])
        elif path in self.registry and not restoring:
            settings, schema_key, key = self.registry[path]
            variant = GLib.Variant.parse(schema_key.get_value_type(), value, None, None)
            if not schema_key.range_check(variant):
                raise ValueError(f"Unsupported value for {key}")
            if not settings.set_value(key, variant):
                raise RuntimeError(f"Setting {key} is locked")
            Gio.Settings.sync()
        else:
            if not restoring:
                raise RuntimeError(f"Setting schema is unavailable: {path}")
            # A restore cannot depend on the extension's schema still being installed.
            GLib.Variant.parse(None, value, None, None)
            run(["dconf", "write", path, value])

    def effective(self, path):
        if path in self.registry:
            settings, _, key = self.registry[path]
            return settings.get_value(key).unpack()
        value = self.read(path)
        return GLib.Variant.parse(None, value, None, None).unpack() if value else None

    @property
    def proxy(self):
        if self._proxy is None:
            self._proxy = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None,
                "org.gnome.Shell", "/org/gnome/Shell",
                "org.gnome.Shell.Extensions", None)
        return self._proxy

    def extension_info(self):
        try:
            return self.proxy.call_sync("ListExtensions", None, Gio.DBusCallFlags.NO_AUTO_START,
                                        5000, None).unpack()[0]
        except GLib.Error:
            return {}

    def extension_states(self, uuids):
        enabled = self.effective(ENABLED_KEY) or []
        disabled = self.effective(DISABLED_KEY) or []
        info = self.extension_info()
        return {uuid: {"enabled": uuid in enabled, "disabled": uuid in disabled,
                       "enabled_index": enabled.index(uuid) if uuid in enabled else None,
                       "disabled_index": disabled.index(uuid) if uuid in disabled else None,
                       "active": info.get(uuid, {}).get("state") == 1}
                for uuid in uuids}

    def set_extension(self, uuid, enabled):
        method = "EnableExtension" if enabled else "DisableExtension"
        info = self.extension_info()
        if uuid not in info:
            # Newly installed extensions need a login on Wayland. Queue safely.
            for path, adding in ((ENABLED_KEY, enabled), (DISABLED_KEY, not enabled)):
                items = self.effective(path) or []
                items = [x for x in items if x != uuid] + ([uuid] if adding else [])
                self.write(path, GLib.Variant("as", items).print_(True))
            return "login-required" if enabled else "inactive"
        reply = self.proxy.call_sync(method, GLib.Variant("(s)", (uuid,)),
                                     Gio.DBusCallFlags.NONE, 15000, None).unpack()[0]
        if enabled:
            for _ in range(10):
                state = self.extension_info().get(uuid, {})
                if state.get("state") == 1:
                    return "active"
                if state.get("state") in (3, 4):
                    raise RuntimeError(f"{uuid}: {state.get('error', 'extension failed to start')}")
                time.sleep(0.1)
            if not reply:
                raise RuntimeError(f"GNOME could not enable {uuid}")
            return "login-required"
        return "inactive"

    def restore_extensions(self, states):
        # Merge only owned UUIDs, never replace somebody else's new extensions.
        for uuid, state in states.items():
            try:
                self.set_extension(uuid, state["enabled"] and not state["disabled"])
            except (RuntimeError, GLib.Error):
                pass  # Raw lists still allow recovery when GNOME Shell is unavailable.
        for path, field in ((ENABLED_KEY, "enabled"), (DISABLED_KEY, "disabled")):
            items = [x for x in (self.effective(path) or []) if x not in states]
            insertions = sorted(((state.get(field + "_index") if state.get(field + "_index") is not None else len(items), uuid)
                                 for uuid, state in states.items() if state[field]))
            for index, uuid in insertions:
                items.insert(min(index, len(items)), uuid)
            self.write(path, GLib.Variant("as", items).print_(True), restoring=True)

    def shell_version(self):
        return run(["gnome-shell", "--version"]).split()[-1].split(".")[0]


def variant(value, type_string=None):
    if type_string is None:
        type_string = "b" if isinstance(value, bool) else "s" if isinstance(value, str) else "d" if isinstance(value, float) else "i"
    return GLib.Variant(type_string, value).print_(True)
