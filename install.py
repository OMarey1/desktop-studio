#!/usr/bin/env python3
"""Install Desktop Studio for the current account without changing the desktop."""
import os
from pathlib import Path
from desktop_studio.recovery import replace
import shutil
import subprocess

root = Path(__file__).resolve().parent
home = Path.home()
data = Path(os.environ.get("XDG_DATA_HOME", home / ".local/share"))
destination = data / "desktop-studio/app"
destination.mkdir(parents=True, exist_ok=True)
shutil.copytree(root / "desktop_studio", destination / "desktop_studio",
                dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy2(root / "README.md", destination / "README.md")
bin_dir = home / ".local/bin"
bin_dir.mkdir(parents=True, exist_ok=True)
launcher = bin_dir / "desktop-studio"
replace(launcher,("#!/usr/bin/python3\nimport sys\nsys.path.insert(0, " + repr(str(destination)) +
                    ")\nfrom desktop_studio.__main__ import main\nraise SystemExit(main())\n").encode(),0o755)
restore = bin_dir / "restore-desktop"
rescue = destination.parent/"rescue"
shutil.copytree(root/"desktop_studio",rescue/"desktop_studio",dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__","ui.py","launcher.py"))
replace(restore,("#!/usr/bin/python3\nimport sys\nsys.path.insert(0, " + repr(str(rescue)) +
                   ")\nfrom desktop_studio.__main__ import main\nraise SystemExit(main(['--restore-original']))\n").encode(),0o755)
icons = data / "icons/hicolor/scalable/apps"
icons.mkdir(parents=True, exist_ok=True)
shutil.copy2(root / "data/local.desktopstudio.DesktopStudio.svg", icons)
applications = data / "applications"
applications.mkdir(parents=True, exist_ok=True)
escaped = str(launcher).replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
(applications / "local.desktopstudio.DesktopStudio.desktop").write_text(
    '[Desktop Entry]\nType=Application\nName=Desktop Studio\n'
    'Comment=Liquid Glass, fluid motion, and a way back\n'
    f'Exec="{escaped}"\nIcon=local.desktopstudio.DesktopStudio\n'
    'Terminal=false\nCategories=Settings;DesktopSettings;\n'
    'Keywords=desktop;glass;dock;animations;restore;\nStartupNotify=true\n')
if shutil.which("update-desktop-database"):
    subprocess.run(["update-desktop-database", str(applications)], check=True)
print(f"Installed: {launcher}\nRecovery: {restore}\nDesktop settings have not been changed.")
