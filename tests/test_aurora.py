import unittest
import tempfile
from unittest.mock import patch
from desktop_studio.catalog import aurora, profile, required_extensions
from desktop_studio.engine import feature_settings
from desktop_studio.resources import WIDGET, MODULES
from desktop_studio.__main__ import create_engine


class AuroraTest(unittest.TestCase):
    def test_pre_aurora_profiles_retain_values(self):
        previous=profile()
        previous["features"].pop("dock_all_monitors")
        previous["features"].pop("dock_show_apps")
        self.assertFalse(profile(previous)["features"]["dock_show_apps"])
        old=aurora()
        old["features"].pop("dock_all_monitors")
        old["features"]["dock_show_apps"]=False
        self.assertTrue(profile(old)["features"]["dock_all_monitors"])
        self.assertFalse(profile(old)["features"]["dock_show_apps"])
        old["features"].pop("dock_show_apps")
        self.assertTrue(profile(old)["features"]["dock_show_apps"])
        old=profile(old)
        old["features"]["dock_show_apps"]=False
        self.assertFalse(profile(old)["features"]["dock_show_apps"])
        for key in ("dock_dodge", "dock_reorder", "dock_previews"):
            previous["features"].pop(key)
        self.assertFalse(profile(previous)["features"]["dock_dodge"])
        previous["features"].pop("studio_dock")
        previous["features"]["animated_dock"]=True
        previous["sliders"]["magnification"]=1.7
        imported=profile(previous)
        self.assertFalse(imported["features"]["studio_dock"])
        self.assertEqual(imported["sliders"]["magnification"],1.7)
        self.assertTrue(imported["features"]["animated_dock"])

    def test_no_external_extensions_or_legacy_keys(self):
        value=aurora()
        self.assertEqual(required_extensions(value),[])
        maps,common=feature_settings(value)
        self.assertFalse(common)
        self.assertFalse(any(maps.values()))
        value["features"]["glass_panel"]=True
        _,common=feature_settings(value)
        key=next(k for k in common if k.endswith("dash-to-dock/blur"))
        self.assertEqual(common[key],"false")

    def test_local_bundle_integrity(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ",{
            "XDG_STATE_HOME":tmp+"/state","XDG_CACHE_HOME":tmp+"/cache",
            "XDG_DATA_HOME":tmp+"/data","XDG_CONFIG_HOME":tmp+"/config"}):
            e=create_engine()
            with patch.object(e.platform,"shell_version",return_value="50"), patch.object(e.assets,"download",side_effect=AssertionError("download")):
                f=aurora()["features"]
                source=e.extra.prepare(f,print)[WIDGET]
                for name in MODULES:
                    self.assertTrue((source/name).is_file())
                (source/"dock.js").write_text("unexpected")
                with self.assertRaisesRegex(RuntimeError,"verification"):
                    e.extra.prepare(f,print)
                f["animated_dock"]=True
                with self.assertRaisesRegex(ValueError,"Choose"):
                    e.extra.prepare(f,print)

    def test_cached_shell_requires_exact_files(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {
                "XDG_STATE_HOME":tmp+"/state", "XDG_CACHE_HOME":tmp+"/cache",
                "XDG_DATA_HOME":tmp+"/data", "XDG_CONFIG_HOME":tmp+"/config"}):
            engine = create_engine()
            with patch.object(engine.platform, "shell_version", return_value="50"):
                def prepare():
                    return engine.extra.prepare(aurora()["features"], print)[WIDGET]
                source = prepare()
                unexpected = source/"extra.js"
                unexpected.touch()
                with self.assertRaisesRegex(RuntimeError, "verification"):
                    prepare()
                unexpected.unlink()
                metadata = source/"metadata.json"
                metadata.write_text("{}")
                with self.assertRaisesRegex(RuntimeError, "verification"):
                    prepare()

    def test_staged_marker_and_failed_swap_leave_old_files(self):
        import os
        from pathlib import Path
        from desktop_studio.assets import Assets, MARKER
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = Assets(root/"data", root/"cache")
            target = root/"installed"
            src = root/"source"
            src.mkdir()
            (src/"module").write_text("old")
            assets._replace_owned(target, src)
            (src/"module").write_text("new")
            (src/MARKER).symlink_to(target/"module")
            with self.assertRaisesRegex(RuntimeError, "marker"):
                assets._replace_owned(target, src)
            (src/MARKER).unlink()
            rename = os.rename
            def interrupt(old, new):
                if old.name == "new":
                    raise OSError("simulated swap failure")
                return rename(old,new)
            with patch("os.rename", side_effect=interrupt), self.assertRaises(OSError):
                assets._replace_owned(target, src)
            self.assertEqual((target/"module").read_text(), "old")
