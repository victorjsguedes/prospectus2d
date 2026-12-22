"""Collect verbatim redistribution notices from the build that produced this folder."""
from importlib import metadata
import hashlib
import json
from pathlib import Path
import shutil
import sys
from xml.etree import ElementTree


def notice_file(path):
    name = path.name.lower()
    return name.startswith(("license", "licence", "copying", "copyright", "notice", "authors")) and path.suffix.lower() not in {".py", ".pyc"}


def main(folder, report):
    xml = ElementTree.parse(report)
    notices = folder / "licenses"
    notices.mkdir(exist_ok=True)
    entries = []

    def collect(label, paths):
        files = []
        for source, relative in paths:
            output = notices / label / relative
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, output)
            files.append(output.relative_to(folder).as_posix())
        if not files:
            raise RuntimeError(f"Missing license files for {label}")
        entries.append(label + "\n" + "\n".join("  " + name for name in sorted(set(files))))

    packages = {n.attrib["name"]: n.attrib["version"] for n in xml.findall(".//distributions/distribution")}
    if "numpy" not in packages:
        raise RuntimeError("Missing package inventory in Nuitka report")
    for name, version in sorted(packages.items()):
        if name.lower() == "prospectus2d":
            continue
        dist = metadata.distribution(name)
        if version != dist.version:
            raise RuntimeError(f"Version mismatch for {name}")
        collect(f"{name}-{version}", ((dist.locate_file(p), p) for p in dist.files or () if notice_file(p)))

    runtime = metadata.distribution("Nuitka")
    collect("Nuitka-runtime-" + runtime.version, ((runtime.locate_file(p), p.name)
            for p in runtime.files or () if ".dist-info/licenses/" in str(p) and notice_file(p)))

    # Match native DLLs back to the exact installed Conda packages.
    base = Path(sys.base_prefix)
    native = {n.get("source_path", "").replace(chr(92), "/").removeprefix("${sys.real_prefix}/").lower()
              for n in xml.findall(".//included_dll") if n.get("source_path", "").startswith("${sys.real_prefix}")}
    unresolved = native.copy()
    for record in sorted((base / "conda-meta").glob("*.json")):
        pkg = json.loads(record.read_text(encoding="utf-8"))
        matched = native.intersection(p.lower() for p in pkg.get("files", ()))
        if not matched:
            continue
        unresolved -= matched
        cache = Path(pkg["link"]["source"]) / "info" / "licenses"
        documents = [(p, p.relative_to(cache)) for p in cache.rglob("*") if p.is_file()]
        if pkg["name"] == "tk":
            documents.extend((p, Path(p.parent.name) / p.name)
                             for p in (base / "Library/lib").glob("tk*/license.terms"))
        collect(pkg["name"] + "-" + pkg["version"], documents)
    if unresolved:
        raise RuntimeError(f"Identify the license owner for DLLs: {sorted(unresolved)}")

    extra = Path(__file__).with_name("licenses")
    collect("pyproj-native", ((p, p.name) for p in sorted(extra.glob("*.txt"))))
    install_legal(folder)


def install_legal(folder):
    # Reject drift in the automatically collected component licenses.
    source = Path(__file__).with_name("legal")
    manifest = source / "SHA256SUMS.txt"
    expected = {}
    for line in manifest.read_text(encoding="utf-8-sig").splitlines():
        digest, name = line.split("  ", 1)
        target = (source / name).resolve()
        if not target.is_relative_to(source.resolve()) or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Invalid legal package entry: {name}")
        expected[name] = digest
    shutil.copyfile(source.parents[2] / "LICENSE", folder / "LICENSE")
    for item in (folder / "licenses").rglob("*"):
        if item.is_file() and expected.get(item.relative_to(folder).as_posix()) != hashlib.sha256(item.read_bytes()).hexdigest():
            raise RuntimeError(f"Review new or changed license before distribution: {item.name}")
    for name in [*expected, manifest.name]:
        dest = folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, dest)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
