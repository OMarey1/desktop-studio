"""Package an allowlist of sources. Exclude user settings and test artifacts."""
import hashlib
import os
from pathlib import Path
import tarfile
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from desktop_studio import __version__

os.chdir(root)
dist = Path("dist")
dist.mkdir(exist_ok=True)
inputs = ["desktop_studio","data","README.md","install.py","LICENSE","THIRD_PARTY_NOTICES.md","CHANGELOG.md","assets","docs","ROADMAP.md"]
checks = []
for name, extra in [("user", []), ("source", [".gitignore","tests","packaging",".github","meson.build","SECURITY.md","CONTRIBUTING.md","CODE_OF_CONDUCT.md"])]:
    path = dist/f"desktop-studio-{__version__}-{name}.tar.gz"
    with tarfile.open(path,"w:gz") as stream:
        for item in inputs+extra:
            folder=Path(item)
            for file in sorted(folder.rglob("*")) if folder.is_dir() else [folder]:
                if file.is_symlink():
                    raise ValueError(file)
                if not file.is_dir() and "__pycache__" not in file.parts and file.suffix!=".pyc":
                    stream.add(file,arcname=f"desktop-studio-{__version__}/{file}",recursive=False)
    checks.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
(dist/"SHA256SUMS").write_text("".join(checks))
