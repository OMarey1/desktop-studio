"""Backups for user files, checked snapshots, and a session-independent preview timer."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time
import uuid

from .assets import atomic_json
from .platform import variant

def checksum(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_hashes(folder):
    files = {}
    def failed(error):
        raise error
    for root, dirs, names in os.walk(folder, onerror=failed):
        for name in sorted(dirs + names):
            p = Path(root)/name
            if p == folder/"checksums.json":
                continue
            if p.is_symlink():
                value = "link:" + os.readlink(p)
            elif p.is_file():
                value = checksum(p)
            elif p.is_dir():
                continue
            else:
                raise RuntimeError(f"Unsupported backup entry: {p}")
            files[str(p.relative_to(folder))] = value
    return files


def seal(folder):
    atomic_json(folder/"checksums.json", tree_hashes(folder))


def verify(folder):
    folder = Path(folder)
    metadata = folder/"checksums.json"
    if folder.is_symlink() or metadata.is_symlink() or not metadata.is_file():
        raise RuntimeError("Incomplete backup")
    hashes = json.loads(metadata.read_text())
    if not isinstance(hashes, dict) or "manifest.json" not in hashes:
        raise RuntimeError("Incomplete backup")
    # Compare the entire inventory before restoring anything. Never resolve paths
    # supplied by the checksum document (which could escape the snapshot).
    if hashes != tree_hashes(folder):
        raise RuntimeError("Backup integrity check failed: snapshot inventory differs")


def file_state(path, folder, key):
    if path.is_symlink():
        return {"link": os.readlink(path)}
    if not path.exists():
        return None
    if not path.is_file():
        raise RuntimeError(f"Unexpected directory at {path}")
    folder.mkdir(exist_ok=True, parents=True)
    shutil.copy2(path, folder/key)
    return {"hash": checksum(path), "mode": stat.S_IMODE(path.stat().st_mode)}


def replace(path, content=None, mode=0o600, link=None):
    if link is None and content is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        p = Path(temp)/"item"
        if link is not None:
            p.symlink_to(link)
        else:
            p.write_bytes(content)
            p.chmod(mode)
        os.replace(p, path)


def restore_files(paths, snap, folder, keys):
    for key in keys:
        item = snap["files"][key]
        if not item:
            replace(paths[key])
        elif "link" in item:
            replace(paths[key], link=item["link"])
        else:
            replace(paths[key], (folder/"files"/key).read_bytes(), item["mode"])


def export_backup(engine):
    with engine.locked():
        engine.baseline()
        verify(engine.extra.original)
        target = engine.directory / time.strftime("Desktop-Studio-%Y%m%d-%H%M%S.tar.gz")
        with tarfile.open(target, "x:gz") as archive:
            for folder in (engine.original, engine.extra.original):
                archive.add(folder, arcname=folder.name)
            archive.add(Path(__file__).parent, arcname="desktop_studio")
            archive.add(engine.state_file, arcname="state.json")
        target.chmod(0o600)
        return str(target)


def trial(engine, value=None, action="start", token=None, seconds=60):
    """Only touch live interface keys. The timer is owned by systemd, not GTK."""
    path = engine.directory/"trial.json"
    def fallback(key):
        if uuid.UUID(hex=key).hex != key:
            raise ValueError("Invalid preview identifier")
        return engine.extra.paths["widgets"].parents[1]/"autostart"/("studio-preview-"+key+".desktop")
    def clear(saved):
        entry = fallback(saved["token"])
        if entry.exists() and not entry.is_symlink() and checksum(entry)!=saved.get("startup_hash"):
            folder = engine.directory/"conflicts"/saved["token"]
            folder.mkdir(parents=True,exist_ok=True)
            shutil.copy2(entry,folder/entry.name)
        if not entry.is_symlink():
            entry.unlink(missing_ok=True)
        path.unlink(missing_ok=True)
    with engine.locked():
        if path.exists():
            saved = json.loads(path.read_text())
            if token and token != saved["token"]:
                return {"message":"Different preview in progress."}
            if action == "start":
                raise RuntimeError("Finish the current preview first.")
            if action == "keep" and time.time() < saved["until"]:
                engine.check_baselines(engine.read_state())
            for key, raw in saved["before"].items():
                engine.platform.write(key, raw, restoring=True)
            if action == "keep" and time.time() < saved["until"]:
                engine.commit_preview(saved)
                clear(saved)
                return {"message":"Kept live settings. Other choices remain staged."}
            clear(saved)
            return {"message": "Preview ended."}
        if action != "start":
            return {"message": "Preview already ended."}
        if engine.journal.exists():
            raise RuntimeError("Recover the previous change first.")
        settings = engine.live_settings(value)
        if not settings:
            raise RuntimeError("No live changes available. Apply the preset once to install its assets.")
        token = uuid.uuid4().hex
        saved = {"token":token, "until":time.time()+seconds, "profile":value, "settings":settings,
                 "before":{k:engine.platform.read(k) for k in settings}}
        cmd = str(Path.home()/".local/bin/desktop-studio")
        subprocess.run(["systemd-run","--user","--quiet","--collect","--on-active="+str(seconds)+"s",
                        "--timer-property=AccuracySec=1s","--unit=studio-preview-"+token,
                        cmd,"--expire",token], check=True)
        startup = ('[Desktop Entry]\nType=Application\nName=Recover Desktop Studio trial\nExec="'+cmd+'" --expire '+token+'\nNoDisplay=true\n').encode()
        if fallback(token).exists() or fallback(token).is_symlink():
            raise RuntimeError("Preview fallback already exists")
        saved["startup_hash"] = hashlib.sha256(startup).hexdigest()
        atomic_json(path,saved)
        try:
            replace(fallback(token), startup)
            for key, raw in settings.items():
                engine.platform.write(key, raw, restoring=True)
        except Exception:
            for key, raw in saved["before"].items():
                engine.platform.write(key,raw,restoring=True)
            clear(saved)
            raise
        return {"message":"Live preview started. Keep or revert within 60 seconds."}
