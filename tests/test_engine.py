import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from gi.repository import GLib

from desktop_studio.assets import Assets, MARKER, atomic_json
from desktop_studio.catalog import (APP_ID, BMS, DOCK, EXTENSIONS, FEATURES, ICON_KEY,
                                    ENABLED_KEY, DISABLED_KEY, ROOTS, UBUNTU_DOCK, profile)
from desktop_studio.engine import Engine
from desktop_studio.platform import parse_dump, variant


class SchemaKey:
    def get_value_type(self):
        return None

    def range_check(self, _):
        return True


class Registry(dict):
    def __init__(self, platform):
        self.platform = platform

    def __contains__(self, key):
        return True

    def __getitem__(self, key):
        return self.platform, SchemaKey(), key


class FakePlatform:
    def __init__(self):
        self.values = {ICON_KEY: "'Original-icons'", ENABLED_KEY: variant([UBUNTU_DOCK, "unrelated@test"], "as")}
        self.known = {u: {"state": 2} for u in EXTENSIONS} | {
            UBUNTU_DOCK: {"state": 1}, "unrelated@test": {"state": 1}}
        self.registry = Registry(self)
        self.failure_key = None
        self.failure_uuid = None
        self.hide_dock = False
        self.writes = 0

    def shell_version(self):
        return "50"

    def register_schemas(self, directory):
        pass

    def read(self, path):
        return self.values.get(path)

    def effective(self, path):
        value = self.read(path)
        return GLib.Variant.parse(None, value, None, None).unpack() if value else None

    def get_value(self, path):
        return GLib.Variant.parse(None, self.read(path), None, None) if self.read(path) else GLib.Variant("a{sa{sv}}", {})

    def dump(self, root):
        return {k: v for k, v in self.values.items() if k.startswith(root)}

    def write(self, path, raw, restoring=False):
        if self.failure_key == path and not restoring:
            self.failure_key = None
            raise RuntimeError("Simulated write failure")
        self.writes += 1
        if raw is None:
            self.values.pop(path, None)
        else:
            self.values[path] = raw

    def extension_info(self):
        return {k: v for k, v in self.known.items() if not (k == DOCK and self.hide_dock)}

    def extension_states(self, uuids):
        enabled = self.effective(ENABLED_KEY) or []
        disabled = self.effective(DISABLED_KEY) or []
        return {u: {"enabled": u in enabled, "disabled": u in disabled,
                    "enabled_index": enabled.index(u) if u in enabled else None,
                    "disabled_index": disabled.index(u) if u in disabled else None,
                    "active": self.known.get(u, {}).get("state") == 1} for u in uuids}

    def set_extension(self, uuid, enabled):
        if self.failure_uuid == uuid and enabled:
            self.failure_uuid = None
            raise RuntimeError("Simulated activation failure")
        for path, adding in ((ENABLED_KEY, enabled), (DISABLED_KEY, not enabled)):
            items = [x for x in self.effective(path) or [] if x != uuid]
            if adding:
                items.append(uuid)
            self.write(path, variant(items, "as"))
        self.known[uuid] = {"state": 1 if enabled else 2}
        return "active" if enabled else "inactive"

    def restore_extensions(self, states):
        for uuid, state in states.items():
            self.set_extension(uuid, state["enabled"] and not state["disabled"])
        for path, field in ((ENABLED_KEY, "enabled"), (DISABLED_KEY, "disabled")):
            items = [x for x in self.effective(path) or [] if x not in states]
            for index, uuid in sorted((s[field + "_index"], u) for u, s in states.items() if s[field]):
                items.insert(min(index, len(items)), uuid)
            self.write(path, variant(items, "as"), restoring=True)


class FakeAssets(Assets):
    def prepare_extension(self, uuid, shell_version, report):
        source = self.cache / "fake" / uuid
        (source / "schemas").mkdir(parents=True, exist_ok=True)
        (source / "metadata.json").write_text(json.dumps({"uuid": uuid, "version": EXTENSIONS[uuid][0]}))
        return source

    def prepare_icons(self, report):
        from desktop_studio.catalog import ICON_NAMES
        source = self.cache / "icons"
        for name in ICON_NAMES:
            (source / name).mkdir(parents=True, exist_ok=True)
            (source / name / "index.theme").write_text("[Icon Theme]\nName=Test\n")
        return source


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.platform = FakePlatform()
        self.assets = FakeAssets(self.root / "data", self.root / "cache")
        self.engine = Engine(self.platform, self.assets, self.root / "state")
        self.original_values = dict(self.platform.values)

    def selection(self, *features):
        value = profile()
        value["features"].update(dict.fromkeys(features, True))
        return value

    def test_open_and_status_do_not_change_desktop_or_create_baseline(self):
        self.engine.status()
        self.assertEqual(self.platform.values, self.original_values)
        self.assertEqual(self.platform.writes, 0)
        self.assertFalse(self.engine.original.exists())

    def test_apply_all_and_restore_exact_values_and_assets(self):
        self.engine.apply(self.selection(*FEATURES))
        self.assertNotEqual(self.platform.values, self.original_values)
        self.assertFalse(self.platform.extension_states([UBUNTU_DOCK])[UBUNTU_DOCK]["active"])
        self.assertTrue(self.assets.targets()[DOCK].exists())
        self.engine.restore_original()
        self.assertEqual(self.platform.values, self.original_values)
        self.assertFalse(self.assets.targets()[DOCK].exists())
        self.engine.restore_original()
        self.assertEqual(self.platform.values, self.original_values)

    def test_unchecking_feature_restores_original_not_schema_default(self):
        path = ROOTS[DOCK] + "icon-size"
        self.platform.values[path] = "52"
        self.engine.apply(self.selection("animated_dock", "magic_lamp"))
        self.engine.apply(self.selection("magic_lamp"))
        self.assertEqual(self.platform.read(path), "52")
        self.assertTrue(self.platform.extension_states([UBUNTU_DOCK])[UBUNTU_DOCK]["active"])

    def test_baseline_is_never_replaced_and_remembers_unset_keys(self):
        self.engine.apply(self.selection("animation_timing"))
        original = (self.engine.original / "manifest.json").read_bytes()
        self.engine.apply(self.selection("animated_dock"))
        self.assertEqual(original, (self.engine.original / "manifest.json").read_bytes())
        self.engine.restore_original()
        self.assertIsNone(self.platform.read(ROOTS[DOCK] + "icon-size"))

    def test_failure_reverts_the_operation_not_the_original_desktop(self):
        self.engine.apply(self.selection("animation_timing"))
        before = dict(self.platform.values)
        state = self.engine.read_state()
        self.platform.failure_key = ROOTS[DOCK] + "icon-size"
        with self.assertRaisesRegex(RuntimeError, "Simulated write failure"):
            self.engine.apply(self.selection("animated_dock"))
        self.assertEqual(self.platform.values, before)
        self.assertEqual(self.engine.read_state(), state)
        self.assertFalse(self.engine.journal.exists())
        self.assertFalse(self.assets.targets()[DOCK].exists())

    def test_failed_dock_keeps_ubuntu_dock(self):
        self.platform.failure_uuid = DOCK
        with self.assertRaisesRegex(RuntimeError, "Simulated activation failure"):
            self.engine.apply(self.selection("animated_dock"))
        self.assertTrue(self.platform.extension_states([UBUNTU_DOCK])[UBUNTU_DOCK]["active"])

    def test_first_install_pending_dock_keeps_ubuntu_until_it_can_start(self):
        self.platform.hide_dock = True
        result = self.engine.apply(self.selection("animated_dock"))
        self.assertIn(DOCK, result["pending"])
        self.assertTrue(self.platform.extension_states([UBUNTU_DOCK])[UBUNTU_DOCK]["active"])
        self.platform.hide_dock = False
        self.engine.apply(self.selection("animated_dock"))
        self.assertFalse(self.platform.extension_states([UBUNTU_DOCK])[UBUNTU_DOCK]["active"])

    def test_restore_preserves_unrelated_extensions_settings_and_new_icons(self):
        self.engine.apply(self.selection("animation_timing"))
        self.platform.values["/unrelated/value"] = "42"
        self.platform.values[ICON_KEY] = "'Later-user-choice'"
        self.platform.set_extension("added-later@test", True)
        self.engine.restore_original()
        self.assertEqual(self.platform.read("/unrelated/value"), "42")
        self.assertEqual(self.platform.read(ICON_KEY), "'Later-user-choice'")
        self.assertIn("added-later@test", self.platform.effective(ENABLED_KEY))

    def test_external_asset_is_never_removed(self):
        self.engine.apply(self.selection("animation_timing"))
        target = self.assets.targets()[DOCK]
        target.mkdir(parents=True)
        (target / "user-file").write_text("keep")
        self.engine.restore_original()
        self.assertEqual((target / "user-file").read_text(), "keep")

    def test_changed_settings_are_reported_without_overwriting_staged_state(self):
        self.engine.apply(self.selection("animation_timing"))
        path = ROOTS[next(u for u in EXTENSIONS if "impatience" in u)] + "speed-factor"
        self.platform.values[path] = "0.5"
        self.assertEqual(self.engine.status()["features"]["animation_timing"], "Changed externally")
        self.assertTrue(self.engine.status()["applied"]["features"]["animation_timing"])

    def test_partial_glass_selection_keeps_other_surfaces_off(self):
        self.engine.apply(self.selection("glass_quick"))
        self.assertTrue(self.platform.effective(ROOTS[BMS] + "popup/blur-quick-settings"))
        self.assertFalse(self.platform.effective(ROOTS[BMS] + "popup/blur-notifications"))
        self.assertFalse(self.platform.effective(ROOTS[BMS] + "applications/blur"))
        self.assertEqual(self.engine.status()["features"]["glass_notifications"], "Original")

    def test_existing_pipeline_survives_applying_glass(self):
        path = ROOTS[BMS] + "pipelines"
        previous = {"mine": {"name": GLib.Variant("s", "My pipeline"), "effects": GLib.Variant("av", [])}}
        self.platform.values[path] = GLib.Variant("a{sa{sv}}", previous).print_(True)
        self.engine.apply(self.selection("glass_quick"))
        pipelines = self.platform.effective(path)
        self.assertIn("mine", pipelines)
        effect = pipelines["pipeline_desktop_studio"]["effects"][0]
        self.assertEqual(effect["type"], "refraction")
        self.assertAlmostEqual(effect["params"]["strength"], 0.75)

    def test_interrupted_operation_can_be_recovered_independently(self):
        self.engine.apply(self.selection("animation_timing"))
        before = dict(self.platform.values)
        state = self.engine.read_state()
        touched = list(ROOTS)
        self.engine.begin("apply", touched, state)
        self.platform.values[ROOTS[DOCK] + "icon-size"] = "80"
        with self.assertRaisesRegex(RuntimeError, "Recover"):
            self.engine.apply(self.selection("animated_dock"))
        Engine(self.platform, self.assets, self.root / "state").recover()
        self.assertEqual(self.platform.values, before)

    def test_original_restore_works_during_interrupted_operation(self):
        self.engine.apply(self.selection("animation_timing"))
        self.engine.begin("apply", list(ROOTS), self.engine.read_state())
        self.platform.values[ROOTS[DOCK] + "icon-size"] = "80"
        self.engine.restore_original()
        self.assertEqual(self.platform.values, self.original_values)

    def test_failed_restore_keeps_the_previous_interruption_recoverable(self):
        self.engine.apply(self.selection("animation_timing"))
        before = dict(self.platform.values)
        self.engine.begin("apply", list(ROOTS), self.engine.read_state())
        original_journal = json.loads(self.engine.journal.read_text())
        self.platform.values[ROOTS[DOCK] + "icon-size"] = "80"
        original_restore = self.assets.restore
        counter = [0]

        def fail_once(*args):
            counter[0] += 1
            if counter[0] == 1:
                raise RuntimeError("Simulated restore failure")
            return original_restore(*args)

        with patch.object(self.assets, "restore", side_effect=fail_once):
            with self.assertRaisesRegex(RuntimeError, "Simulated restore failure"):
                self.engine.restore_original()
        self.assertEqual(json.loads(self.engine.journal.read_text()), original_journal)
        self.engine.recover()
        self.assertEqual(self.platform.values, before)

    def test_backup_tampering_prevents_changes(self):
        self.engine.apply(self.selection("animation_timing"))
        original = self.engine.original / "manifest.json"
        original.write_text(original.read_text() + " ")
        before = dict(self.platform.values)
        with self.assertRaisesRegex(RuntimeError, "integrity"):
            self.engine.restore_original()
        self.assertEqual(self.platform.values, before)

    def test_bad_profiles_are_rejected_before_any_changes(self):
        value = self.selection("animated_dock")
        value["sliders"]["magnification"] = 99
        with self.assertRaises(ValueError):
            self.engine.apply(value)
        self.assertEqual(self.platform.values, self.original_values)
        self.assertFalse(self.engine.original.exists())

    def test_restore_retains_slider_preferences_for_reapplication(self):
        value = self.selection("animated_dock")
        value["sliders"]["magnification"] = 1.8
        self.engine.apply(value)
        self.engine.restore_original()
        self.assertEqual(self.engine.read_state()["preferences"]["sliders"]["magnification"], 1.8)


class AssetAndDumpTests(unittest.TestCase):
    def test_parse_dump_preserves_typed_values_nested_sections_and_percent(self):
        result = parse_dump("/test/", "[/]\nvalue=uint32 4\ntext='100%'\n\n[sub]\nflag=true\n")
        self.assertEqual(result, {"/test/value": "uint32 4", "/test/text": "'100%'", "/test/sub/flag": "true"})

    def test_modified_cache_is_rejected_without_network(self):
        with tempfile.TemporaryDirectory() as temp:
            assets = Assets(Path(temp) / "data", Path(temp) / "cache")
            file = assets.cache / "file.zip"
            file.write_bytes(b"tampered")
            atomic_json(file.with_suffix(".zip.json"), {"url": "https://example.com/file", "sha256": "wrong"})
            with patch("urllib.request.urlopen") as network:
                with self.assertRaisesRegex(RuntimeError, "verification"):
                    assets.download("https://example.com/file", "file.zip", print)
                network.assert_not_called()


if __name__ == "__main__":
    unittest.main()
