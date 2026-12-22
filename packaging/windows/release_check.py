"""Windows build and integrity checks."""
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe(path):
    require(not path.is_symlink() and path.suffix.lower() not in
            {".key", ".priv", ".pfx", ".p12", ".env", ".pub", ".ppk", ".jwk"}
            and not path.name.lower().startswith(".env"), f"Unexpected credential file: {path.name}")
    if path.suffix.lower() in {".pem", ".crt", ".py", ".txt", ".json", ".cfg", ".ini"}:
        require(not re.search(rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", path.read_bytes()),
                f"Private key material in {path.name}")


def sources():
    result = {}
    for base in (ROOT / "src/prospectus2d", HERE):
        for p in sorted(base.rglob("*")):
            if "__pycache__" in p.parts or not p.is_file():
                continue
            safe(p)
            result[p.relative_to(ROOT).as_posix()] = sha(p)
    result["pyproject.toml"] = sha(ROOT / "pyproject.toml")
    result["LICENSE"] = sha(ROOT / "LICENSE")
    return result


def inputs(target):
    require(sys.version_info[:2] == (3, 12) and struct.calcsize("P") == 8, "Use Python 3.12 x64.")
    for line in (HERE / "requirements-build.txt").read_text().splitlines():
        if line.strip():
            pkg, expected = line.strip().split("==")
            require(metadata.version(pkg) == expected, f"Build requires {line}")
    data = dict(python=sys.version, sources=sources())
    Path(target).write_text(json.dumps(data, indent=2), encoding="utf-8")


def standalone(exe, inputs_path):
    exe = Path(exe)
    data = json.loads(Path(inputs_path).read_text(encoding="utf-8"))
    require(data["sources"] == sources(), "Source files changed during compilation.")
    for path in exe.parent.rglob("*"):
        if path.is_file():
            safe(path)
    env = os.environ.copy()
    for var in ("PYTHONPATH", "PYTHONHOME", "TCL_LIBRARY", "TK_LIBRARY", "PROJ_LIB", "PROJ_DATA", "GDAL_DATA"):
        env.pop(var, None)
    env["PATH"] = os.pathsep.join([os.environ["SystemRoot"] + r"\System32", os.environ["SystemRoot"]])
    import tempfile
    with tempfile.TemporaryDirectory() as temp:
        subprocess.run([str(exe), "--check-package"], env=env, cwd=temp, timeout=120, check=True)
    print("Standalone offline check OK")


def manifest(folder, stem):
    folder = Path(folder)
    files = [folder / f"{stem}-Setup.exe", folder / "standalone" / f"{stem}.exe",
             folder / "inputs.json", folder / "tools.txt", folder / "requirements-build.txt",
             folder / "compilation-report.xml", folder / "standalone/THIRD-PARTY-NOTICES.txt"]
    legal = folder / "standalone/SHA256SUMS.txt"
    files.extend([legal, folder / "standalone/LICENSE"])
    for row in legal.read_text(encoding="utf-8-sig").splitlines():
        digest, name = row.split("  ", 1)
        path = legal.parent / name
        require(sha(path) == digest, f"Legal package mismatch: {name}")
        if path not in files:
            files.append(path)
    lines = [f"{sha(p)}  {p.relative_to(folder).as_posix()}" for p in files]
    (folder / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    {"inputs": inputs, "standalone": standalone, "manifest": manifest}[sys.argv[1]](*sys.argv[2:])
