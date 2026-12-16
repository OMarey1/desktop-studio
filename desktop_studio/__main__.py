"""Desktop Studio's GUI and independently usable recovery entry point."""
import argparse
import json
import os
from pathlib import Path
import sys

from .assets import Assets
from .catalog import FEATURES, profile, preset
from .engine import Engine
from .platform import GnomePlatform


def create_engine(*, inspect_only=False):
    home = Path.home()
    state = Path(os.environ.get("XDG_STATE_HOME", home / ".local/state")) / "desktop-studio"
    cache = Path(os.environ.get("XDG_CACHE_HOME", home / ".cache")) / "desktop-studio"
    data = Path(os.environ.get("XDG_DATA_HOME", home / ".local/share"))
    return Engine(GnomePlatform(), Assets(data, cache, inspect_only=inspect_only), state, inspect_only=inspect_only)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Customize your desktop, with a verified way back.")
    from . import __version__
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--dry-run", action="store_true")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--status", action="store_true", help="Inspect desktop state as JSON")
    actions.add_argument("--restore-original", action="store_true", help="Restore the original desktop")
    actions.add_argument("--recover", action="store_true", help="Undo an interrupted operation")
    actions.add_argument("--apply-all", action="store_true", help="Apply Golden Gate")
    actions.add_argument("--apply-profile", metavar="JSON_FILE", help="Apply a saved selection")
    actions.add_argument("--prepare", action="store_true", help="Cache dependencies without changing the desktop")
    for key in ("undo","export","search","keep","cancel","try-lite"):
        actions.add_argument("--"+key, action="store_true")
    actions.add_argument("--expire")
    actions.add_argument("--preview")
    actions.add_argument("--doctor", action="store_true")
    actions.add_argument("--convert-profile", metavar="JSON_FILE")
    args = parser.parse_args(argv)
    if args.dry_run and not (args.apply_profile or args.apply_all):
        parser.error("--dry-run requires --apply-all or --apply-profile")
    try:
        if args.convert_profile:
            from .catalog import export_profile
            print(json.dumps(export_profile(json.loads(Path(args.convert_profile).read_text())),indent=2))
            return 0
        if args.search or args.preview:
            from .launcher import launch
            return launch(args.preview)
        from .recovery import trial, export_backup
        import time
        engine = create_engine(inspect_only=args.doctor or args.dry_run or args.status)
        if args.doctor or args.dry_run:
            from .diagnostics import doctor, plan
            result = doctor(engine) if args.doctor else plan(engine, preset() if args.apply_all else
                    json.loads(Path(args.apply_profile).read_text()))
            print(json.dumps(result, indent=2))
            return int(result.get("backup")=="invalid" or result.get("blocked",False))
        path = engine.directory/"trial.json"
        if path.exists() and not args.status:
            saved = json.loads(path.read_text())
            if saved["until"] <= time.time():
                trial(engine,action="cancel",token=saved["token"])
        if args.keep or args.cancel or args.expire or args.try_lite:
            print(trial(engine,preset(True),"keep" if args.keep else "start" if args.try_lite else "cancel",args.expire)["message"])
            return 0
        if args.undo:
            print(engine.undo()["message"])
            return 0
        if args.export:
            print(export_backup(engine))
            return 0
        if args.status:
            print(json.dumps(engine.status(), indent=2))
        elif args.restore_original:
            print(engine.restore_original(print)["message"])
        elif args.recover:
            print(engine.recover()["message"])
        elif args.prepare:
            value = preset()
            engine.extra.prepare(value["features"], print)
            engine.prepare(value, print)
            print("Dependencies cached. No desktop settings or active assets were changed.")
        elif args.apply_all or args.apply_profile:
            if args.apply_all:
                value = preset()
            else:
                value = profile(json.loads(Path(args.apply_profile).read_text()))
            print(engine.apply(value, print)["message"])
        else:
            from .ui import StudioApp
            return StudioApp(engine).run([sys.argv[0]])
        return 0
    except Exception as error:
        if args.doctor:
            print(json.dumps({"error":"Unable to inspect desktop or backup"}))
            return 1
        print(f"Desktop Studio: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
