"""Fail-closed regression cases; all filesystem operations use temporary homes."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

from desktop_studio.assets import atomic_json
from desktop_studio.recovery import seal, verify, trial
from desktop_studio.engine import Engine
from test_engine import FakePlatform, FakeAssets


class SnapshotGuards(unittest.TestCase):
    def test_complete_inventory(self):
        for damage in ('none', 'omitted', 'extra', 'missing', 'escape'):
            with self.subTest(damage=damage), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                (folder/'manifest.json').write_text('{}')
                (folder/'asset').write_text('saved')
                (folder/'link').symlink_to('asset')
                seal(folder)
                if damage == 'omitted':
                    hashes = json.loads((folder/'checksums.json').read_text())
                    del hashes['asset']
                    atomic_json(folder/'checksums.json', hashes)
                elif damage == 'extra':
                    (folder/'extra').write_text('unlisted')
                elif damage == 'missing':
                    (folder/'asset').unlink()
                elif damage == 'escape':
                    hashes = json.loads((folder/'checksums.json').read_text())
                    hashes['../outside'] = 'bad'
                    atomic_json(folder/'checksums.json', hashes)
                if damage == 'none':
                    verify(folder)
                else:
                    with self.assertRaises(RuntimeError):
                        verify(folder)

    def test_missing_supplemental_stops_undo_and_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            engine = Engine(FakePlatform(), FakeAssets(root/'data', root/'cache'), root/'state')
            engine.ensure_original()
            state = engine.read_state()
            state.update(managed=[], undo=str(root/'operation'))
            atomic_json(engine.state_file, state)
            engine.extra = Mock(original=root/'state/golden-original')
            with self.assertRaisesRegex(RuntimeError, 'supplemental'):
                engine.undo()
            with self.assertRaisesRegex(RuntimeError, 'supplemental'):
                engine.baseline()
            engine.extra.ensure.assert_not_called()
            self.assertFalse(engine.journal.exists())
            self.assertEqual(engine.platform.writes, 0)

    def test_legacy_baseline_remains_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            engine = Engine(FakePlatform(), FakeAssets(root/'data', root/'cache'), root/'state')
            engine.ensure_original()
            engine.extra = Mock(original=root/'missing')
            self.assertIn('roots', engine.baseline())

    def test_trial_keep_validates_before_writes_but_cancel_can_rescue(self):
        from contextlib import nullcontext
        import time
        import uuid
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            token = uuid.uuid4().hex
            engine = Mock(directory=root, locked=nullcontext)
            engine.extra.paths = {"widgets":root/'config/desktop-studio/widgets.json'}
            engine.check_baselines.side_effect = RuntimeError('Missing supplemental backup')
            saved = {"token":token, "until":time.time()+600, "before":{"key":"old"}}
            atomic_json(root/'trial.json', saved)
            with self.assertRaisesRegex(RuntimeError, 'supplemental'):
                trial(engine, action='keep')
            engine.platform.write.assert_not_called()
            engine.commit_preview.assert_not_called()
            trial(engine, action='cancel')
            engine.platform.write.assert_called_once_with('key', 'old', restoring=True)
            self.assertFalse((root/'trial.json').exists())

    def test_recover_operation_independently_of_missing_baselines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            engine = Engine(FakePlatform(), FakeAssets(root/'data', root/'cache'), root/'state')
            before = engine.read_state()
            folder, snapshot = engine.begin('apply', [], before)
            # Rescue uses the sealed operation snapshot and does not mint a baseline.
            engine.recover()
            self.assertFalse(engine.original.exists())
            self.assertFalse(engine.journal.exists())


class InstallerGuards(unittest.TestCase):
    def test_rollback_inputs(self):
        installer = Path(__file__).resolve().parents[1]/'install.py'
        for case in ('clean', 'migrated', 'interrupted', 'missing', 'empty', 'partial', 'corrupt', 'symlink', 'damaged'):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                base = home/'data/desktop-studio'
                old = base/'rollback-test'
                old.mkdir(parents=True)
                targets = {'app':home/'.local/bin/desktop-studio', 'rescue':home/'.local/bin/restore-desktop',
                           'icon':home/'data/icons/hicolor/scalable/apps/local.desktopstudio.DesktopStudio.svg',
                           'entry':home/'data/applications/local.desktopstudio.DesktopStudio.desktop'}
                for path in targets.values():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text('current')
                manifest = dict.fromkeys(targets, 'absent') | {'state':'absent'}
                if case in ('migrated', 'interrupted'):
                    for name in targets:
                        (old/name).write_text('previous')
                        manifest[name] = hashlib.sha256(b'previous').hexdigest()
                (old/'complete').touch()
                (old/'manifest.json').write_text(json.dumps(manifest))
                if case == 'missing': (old/'manifest.json').unlink()
                if case == 'empty': (old/'manifest.json').write_text('{}')
                if case == 'partial':
                    del manifest['entry']
                    (old/'manifest.json').write_text(json.dumps(manifest))
                if case == 'corrupt': (old/'manifest.json').write_text('{')
                if case == 'symlink': (old/'app').symlink_to(targets['app'])
                if case == 'damaged': (old/'app').write_text('unexpected')
                (base/('install-pending' if case == 'interrupted' else 'previous-install')).write_text(str(old))
                env = dict(os.environ, HOME=str(home), XDG_DATA_HOME=str(home/'data'), XDG_STATE_HOME=str(home/'state'))
                result = subprocess.run(['/usr/bin/python3', str(installer), '--rollback'], env=env, capture_output=True)
                if case in ('clean', 'migrated', 'interrupted'):
                    self.assertEqual(result.returncode, 0, result.stderr)
                    for path in targets.values():
                        if case == 'clean': self.assertFalse(path.exists())
                        else: self.assertEqual(path.read_text(), 'previous')
                else:
                    self.assertNotEqual(result.returncode, 0)
                    for path in targets.values(): self.assertEqual(path.read_text(), 'current')
