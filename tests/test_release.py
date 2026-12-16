import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from test_engine import FakeAssets, FakePlatform
from desktop_studio.catalog import profile, preset, export_profile, required_extensions, ROOTS, DOCK
from desktop_studio.diagnostics import doctor
from desktop_studio.engine import Engine, feature_settings
from desktop_studio.assets import Assets


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.engine = Engine(FakePlatform(),FakeAssets(self.root/"data", self.root/"cache"),self.root/"state")

    def test_presets_offline_and_dock_safe(self):
        for lite in (True,False):
            value = preset(lite)
            self.assertFalse(required_extensions(value))
            self.assertEqual({k for k,v in value["features"].items() if v}, {"search"} if lite else {"search","finder"})

    def test_legacy_dock_items(self):
        value = profile()
        value["features"]["animated_dock"]=True
        maps,_ = feature_settings(value)
        for item in ("trash","mounts","downloads","grid-button"):
            self.assertEqual(maps["animated_dock"][ROOTS[DOCK]+"show-"+item], "false" if item=="grid-button" else "true")

    def test_unknown_schema(self):
        for v in (None,True,2,"1"):
            with self.assertRaises(ValueError):
                profile(dict(schema=v,**preset()))

    def test_versioned_roundtrip(self):
        old = preset()
        old["sliders"]["magnification"]=1.73
        self.assertEqual(profile(export_profile(old)),old)
        self.assertNotIn("schema",old)

    def test_missing_original_is_never_recreated(self):
        value = profile()
        value["features"]["animated_dock"]=True
        self.engine.apply(value)
        (self.engine.original/"manifest.json").unlink()
        writes=self.engine.platform.writes
        for action in (self.engine.restore_original,lambda:self.engine.apply(value)):
            with self.assertRaisesRegex(RuntimeError,"Missing original"):
                action()
        self.assertEqual(writes,self.engine.platform.writes)
        self.assertEqual(doctor(self.engine)["backup"],"invalid")

    def test_archive_rejected_before_extraction(self):
        a = Assets(self.root/"data", self.root/"cache")
        archive=a.cache/(DOCK+"-40.zip")
        archive.write_bytes(b"tampered")
        with patch.object(a,"download",return_value=archive),patch("zipfile.ZipFile") as extract:
            with self.assertRaisesRegex(RuntimeError,"verification"):
                a.prepare_extension(DOCK,"50",print)
            extract.assert_not_called()

    def test_doctor_redacted(self):
        result=doctor(self.engine)
        self.assertNotIn(str(self.root),str(result))
        self.assertFalse(self.engine.original.exists())
