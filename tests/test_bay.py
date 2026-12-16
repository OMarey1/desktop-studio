import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from desktop_studio.catalog import LEGACY, preset, profile, DOCK
from desktop_studio.launcher import calculate
from desktop_studio.assets import Assets
from desktop_studio.engine import Engine
from tests.test_engine import FakePlatform, FakeAssets


class BayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.platform = FakePlatform()
        self.assets = FakeAssets(self.root/"data", self.root/"cache")
        self.engine = Engine(self.platform,self.assets,self.root/"state")

    def test_legacy_profile(self):
        value = preset()
        value["features"] = {k:True for k in LEGACY}
        value["sliders"].pop("highlights")
        value["sliders"].update(tint=.302,magnification=1.25)
        migrated = profile(value)
        self.assertEqual(migrated["sliders"]["tint"],.302)
        self.assertEqual(migrated["sliders"]["magnification"],1.25)
        self.assertFalse(migrated["features"]["theme"])

    def test_crash_mid_install(self):
        before = dict(self.platform.values)
        install = self.assets.install
        def interrupted(key,source):
            install(key,source)
            raise SystemExit()
        with patch.object(self.assets,"install",interrupted):
            with self.assertRaises(SystemExit):
                value = preset()
                value["features"]["animated_dock"] = True
                self.engine.apply(value)
        self.assertTrue(self.engine.journal.exists())
        Engine(self.platform,self.assets,self.root/"state").recover()
        self.assertEqual(before,self.platform.values)
        self.assertFalse(any(p.exists() for p in self.assets.targets().values()))

    def test_unsupported_shell(self):
        cache = self.root/"cache"
        assets = Assets(self.root/"data",cache)
        prepared = cache/"prepared"/(DOCK+"-40")
        prepared.mkdir(parents=True)
        (prepared/"metadata.json").write_text(json.dumps({"name":"Dock","shell-version":["49"]}))
        with patch.object(assets,"download",return_value=cache/"test.zip"), patch.dict("desktop_studio.assets.ARCHIVE_DIGESTS",{"test.zip":__import__("hashlib").sha256(b"").hexdigest()}):
            (cache/"test.zip").touch()
            with self.assertRaisesRegex(RuntimeError,"does not support GNOME"):
                assets.prepare_extension(DOCK,"50",print)
        self.assertFalse(assets.targets()[DOCK].exists())

    def test_calculation(self):
        self.assertEqual(calculate("12*(7-4)"),"36")
        for expression in ("3/0","4**100000000","print(13)","a.b","'*' * 5000000"):
            self.assertIsNone(calculate(expression))

    def test_optional_features(self):
        self.assertFalse(any(preset()["features"][k] for k in ("clock","calendar","weather","gtk4")))
        self.assertFalse(preset(True)["features"]["animated_dock"])
        self.assertEqual(preset()["sliders"]["magnification"],1.4)
