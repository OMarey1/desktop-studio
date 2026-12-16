"""Pinned, cached downloads and reversible installation in the user's account."""
import hashlib
from . import __version__
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

from .catalog import APP_ID, EXTENSIONS, ICON_COMMIT, ICON_NAMES

# Published prototype artifacts, pinned to the locally tested byte streams.
ARCHIVE_DIGESTS = {
    "blur-my-shell@aunetx-78.zip": "065d53b27dff3bbdd867deeab0316c030da7702c8c313c2a734d0eb05cf4f4a7",
    "dhruva@narkagni-40.zip": "a95c610819b1a33c2dc3b79bb2c75e73438044791cc57b6f78f8e432fa0a7d37",
    "compiz-alike-magic-lamp-effect@hermes83.github.com-25.zip": "a3a445a0f0329b581fec6edd2c33f143eec9b267cbb9b028bb6d7bff990cc420",
    "impatience@gfxmonk.net-30.zip": "6c532e8702bf999a4d08732081626e306f59df1266d7d48779e0e0fedd966271"
}

MARKER = ".desktop-studio-owned"


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=".write-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as file:
            json.dump(value, file, indent=2, sort_keys=True)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class Assets:
    def __init__(self, data, cache, *, inspect_only=False):
        self.data, self.cache = Path(data), Path(cache)
        if not inspect_only:
            self.cache.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.extension_root = self.data / "gnome-shell/extensions"
        self.icon_root = self.data / "icons"

    def targets(self):
        return {uuid: self.extension_root / uuid for uuid in EXTENSIONS} | {
            name: self.icon_root / name for name in ICON_NAMES} | getattr(self,"extra_targets",{})

    def owned(self, path):
        marker = Path(path) / MARKER
        return not Path(path).is_symlink() and not marker.is_symlink() and marker.is_file() and marker.read_text().strip() == APP_ID

    def download(self, url, filename, report):
        destination = self.cache / filename
        receipt = destination.with_suffix(destination.suffix + ".json")
        if destination.is_file() and receipt.is_file():
            expected = json.loads(receipt.read_text())
            if expected.get("url") == url and hashlib.sha256(destination.read_bytes()).hexdigest() == expected.get("sha256"):
                return destination
            raise RuntimeError(f"Cached download failed verification: {filename}")
        report(f"Downloading {filename}…")
        request = urllib.request.Request(url, headers={"User-Agent": f"DesktopStudio/{__version__}"})
        temporary = destination.with_suffix(destination.suffix + ".part")
        try:
            total = 0
            with urllib.request.urlopen(request, timeout=40) as response, temporary.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    total += len(chunk)
                    if total > 150 * 1024 * 1024:
                        raise RuntimeError("Download exceeded its size limit")
                    output.write(chunk)
            digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
            os.replace(temporary, destination)
            atomic_json(receipt, {"url": url, "sha256": digest})
        finally:
            temporary.unlink(missing_ok=True)
        return destination

    def prepare_extension(self, uuid, shell_version, report):
        version, tag = EXTENSIONS[uuid]
        archive = self.download(
            f"https://extensions.gnome.org/download-extension/{uuid}.shell-extension.zip?version_tag={tag}",
            f"{uuid}-{version}.zip", report)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE_DIGESTS[archive.name]:
            raise RuntimeError("Extension archive verification failed")
        prepared = self.cache / "prepared" / f"{uuid}-{version}"
        if not prepared.is_dir():
            prepared.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=prepared.parent) as temp:
                staging = Path(temp) / "extension"
                staging.mkdir()
                with zipfile.ZipFile(archive) as bundle:
                    expanded = 0
                    for entry in bundle.infolist():
                        target = staging / entry.filename
                        expanded += entry.file_size
                        if (not target.resolve().is_relative_to(staging.resolve())
                                or entry.is_dir() is False and (entry.external_attr >> 16) & 0o170000 == 0o120000
                                or expanded > 100 * 1024 * 1024):
                            raise ValueError("Unsafe extension archive")
                    bundle.extractall(staging)
                metadata = json.loads((staging / "metadata.json").read_text())
                if metadata.get("uuid") != uuid or metadata.get("version") != version:
                    raise RuntimeError("Extension package identity does not match")
                subprocess.run(["glib-compile-schemas", "--strict", str(staging / "schemas")],
                               check=True, capture_output=True, timeout=30)
                shutil.copytree(staging, prepared)
        metadata = json.loads((prepared / "metadata.json").read_text())
        if shell_version not in metadata["shell-version"]:
            raise RuntimeError(f"{metadata['name']} does not support GNOME {shell_version}")
        target = self.targets()[uuid]
        if target.exists():
            if target.is_symlink():
                raise RuntimeError(f"Will not replace a linked extension: {uuid}")
            installed = json.loads((target / "metadata.json").read_text())
            if installed.get("version") != version:
                raise RuntimeError(f"{metadata['name']} has another installed version; it has been left intact")
        return prepared

    def prepare_icons(self, report):
        prepared = self.cache / "prepared" / f"icons-{ICON_COMMIT}"
        if not all((prepared / name / "index.theme").is_file() for name in ICON_NAMES):
            raise RuntimeError("Legacy icons unavailable. Disable WhiteSur icons to continue.")
        return prepared

    def install(self, name, source):
        target = self.targets()[name]
        if target.exists():
            return
        self._replace_owned(target, source)

    def _replace_owned(self, target, source=None):
        """Stage outside the extension/icon search paths, then rename atomically."""
        staging = self.data / "desktop-studio/staging"
        staging.mkdir(parents=True, exist_ok=True, mode=0o700)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=staging) as temporary:
            temporary = Path(temporary)
            if source is not None:
                shutil.copytree(source, temporary / "new", symlinks=True)
                marker = temporary / "new" / MARKER
                if marker.is_symlink():
                    raise RuntimeError("Linked ownership marker in staged files")
                marker.write_text(APP_ID + "\n")
            if target.exists() or target.is_symlink():
                if not self.owned(target):
                    raise RuntimeError(f"Will not replace an independently installed asset: {target.name}")
                os.rename(target, temporary / "old")
            if source is not None:
                try:
                    os.rename(temporary / "new", target)
                except OSError:
                    # TemporaryDirectory will remove the old tree on exit.
                    # Return it before propagating a failed installation.
                    if (temporary / "old").exists() and not os.path.lexists(target):
                        os.rename(temporary / "old", target)
                    raise
            directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)

    def snapshot(self, directory):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        result = {}
        for index, (name, path) in enumerate(self.targets().items()):
            item = {"exists": path.exists(), "owned": self.owned(path), "copy": str(index)}
            if item["owned"]:
                shutil.copytree(path, directory / str(index), symlinks=True)
            result[name] = item
        return result

    def restore(self, snapshot, directory):
        for name, item in snapshot.items():
            target = self.targets()[name]
            if item["owned"]:
                if target.exists() and not self.owned(target):
                    raise RuntimeError(f"{name} was replaced outside Desktop Studio; leaving it intact")
                self._replace_owned(target, Path(directory) / item["copy"])
            elif not item["exists"] and target.exists():
                if not self.owned(target):
                    continue  # An external install is never ours to remove.
                self._replace_owned(target)
