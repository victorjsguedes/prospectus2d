"""Model state and the self-contained Prospectus2D project format."""
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
from .data import Level, Section
from .plotting import DEFAULTS

from . import layers as stack

PROJECT_SCHEMA = 10
PRODUCT_SCHEMA = 2

LOCAL = ("xmin", "xmax", "xtick", "ymin", "ymax", "ytick", "reverse", "topo", "samples")


def local_options(options):
    return {k: options[k] for k in LOCAL}


def shared_options(options):
    return {k: options[k] for k in DEFAULTS if k not in LOCAL}


@dataclass
class Model:
    section: Section
    settings: dict = field(default_factory=lambda: local_options(DEFAULTS))
    view: tuple | None = None
    display_context: dict = field(default_factory=dict)
    levels: list | None = None
    palette_name: str = ""
    layers: list | None = None

    def __post_init__(self):
        if self.layers is None:
            self.layers = stack.defaults(self)
        elif self.section.samples is None or not len(self.section.samples):
            self.layers = [layer for layer in self.layers if layer.role != "samples"]


@dataclass
class Project:
    models: list = field(default_factory=list)
    active: int = -1
    levels: list | None = None
    palette_name: str = ""
    settings: dict = field(default_factory=lambda: shared_options(DEFAULTS))

    def indices_of_kind(self, kind):
        return [i for i, model in enumerate(self.models) if model.section.kind == kind]

    def options(self, model):
        options = {**self.settings, **model.settings}
        options["topo"] = bool(options["topo"] and model.section.topo.size)
        if model.section.kind == "map":
            options.update(reverse=False, exaggeration="1", topo=False)
            for key, label in (("xlabel", "X (m)"), ("ylabel", "Y (m)")):
                options[key] = model.settings.get(key, label)
        options["samples"] = bool(options["samples"] and model.section.samples is not None)
        return options

    def palette(self, model):
        if model.levels is not None:
            return model.levels, model.palette_name
        return self.levels, self.palette_name

    def copy_properties(self, source, copy_bounds, indices=None, *, copy_epsg=False):
        options = self.options(source)
        palette, name = self.palette(source)
        axes = ("xmin", "xmax", "xtick", "ymin", "ymax", "ytick", "xlabel", "ylabel",
                "xaxis", "yaxis", "xangle", "yangle", "proportional", "reverse", "grid", "font_size", "exaggeration")
        targets = self.models if indices is None else [self.models[i] for i in indices]
        targets = [m for m in targets if m is not source and m.section.kind == source.section.kind]
        pending = []
        for model in targets:
            current = self.options(model)
            settings = options.copy()
            if not copy_epsg:
                settings["epsg"] = current["epsg"]
            if not copy_bounds:
                settings.update({key: current[key] for key in axes})
            if source.section.kind == "map":
                from . import satellite
                try:
                    if settings["epsg"]:
                        satellite.validate(settings["epsg"], satellite.model_bounds(model))
                    if settings["satellite"]:
                        satellite.product_key(model, settings)
                except ValueError as exc:
                    raise ValueError(f"{model.section.name}: {exc}") from exc
            pending.append((model, settings))
        for model, settings in pending:
            if copy_bounds:
                model.view = None
            model.settings = settings
            model.levels, model.palette_name = deepcopy(palette or []), name
            model.display_context = {}

    def value_range(self, options, replacement=None):
        if options["range_mode"] != "global" or not self.models:
            return None
        grids = [replacement[1].z if replacement and m is replacement[0] and l.role=="primary" else l.grid(m).z
                 for m in self.models for l in stack.grids(m)]
        if not grids:
            return None
        low, high = min(float(z.min()) for z in grids), max(float(z.max()) for z in grids)
        if len(self.models) == 1 and self.models[0].display_context.get("value_range"):
            a, b = self.models[0].display_context["value_range"]
            return min(low, a), max(high, b)
        return low, high

    def layer_range(self, model, options):
        if any((options if layer.role=="primary" else layer.style).get("range_mode")=="global"
               for layer in stack.grids(model)):
            return self.value_range({"range_mode":"global"})
        return None

    def spatial_spans(self, options, active=None):
        if not options["proportional"] or not self.models:
            return None
        spans = [0., 0.]
        active = active or self.models[self.active]
        peers = [self.models[i] for i in self.indices_of_kind(active.section.kind)]
        for model in peers:
            settings = options if model is active else self.options(model)
            for i, ((low, high), _) in enumerate(stack.product_limits(model,settings)):
                spans[i] = max(spans[i], high - low)
        if len(peers) == 1 and active.display_context.get("spans"):
            return np.maximum(spans, active.display_context["spans"]).tolist()
        return spans

    def append(self, source, import_style):
        if import_style:
            for existing in self.models:
                existing.settings = self.options(existing)
                levels, name = self.palette(existing)
                existing.levels, existing.palette_name = deepcopy(levels or []), name
            self.settings = source.settings.copy()
            self.levels = source.levels
            self.palette_name = source.palette_name
        if not self.models:
            self.active = source.active
        for model in source.models:
            model.settings = source.options(model)
            model.levels, model.palette_name = source.palette(model)
        self.models.extend(source.models)

    def remove_models(self, indices):
        removed = set(indices)
        remaining = [m for i,m in enumerate(self.models) if i not in removed]
        # If the active model was removed, select the next remaining model or the last one.
        before = sum(i not in removed for i in range(self.active))
        self.active = min(before, len(remaining)-1)
        self.models = remaining


def save_project(path, project, *, display=None, preview=None):
    meta = dict(version=PROJECT_SCHEMA, settings=project.settings, active=project.active, palette_name=project.palette_name,
                levels=[asdict(v) for v in project.levels] if project.levels else None, models=[])
    if display is not None:
        meta.update(format="Prospectus2D model", format_version=PRODUCT_SCHEMA, display=display)
    with NamedTemporaryFile(dir=Path(path).parent, delete=False) as temp:
        filename = temp.name
    try:
        with ZipFile(filename, "w", ZIP_DEFLATED) as archive:
            for i, model in enumerate(project.models):
                s = model.section
                meta["models"].append(dict(name=s.name, kind=s.kind, depth=s.depth, representation=s.representation, property=s.property, count=s.count,
                    clipped=s.clipped, settings=project.options(model), layers=stack.pack(archive, f"{i}/layers", model.layers),
                    levels=[asdict(v) for v in model.levels] if model.levels is not None else None,
                    palette_name=model.palette_name, view=model.view, source_stats=s.source_stats,
                    interpolation=s.interpolation, display_context=model.display_context))
                if s.source_xyz is not None:
                    with archive.open(f"{i}/source_xyz.npy", "w", force_zip64=True) as dest:
                        np.save(dest, s.source_xyz, allow_pickle=False)
                if s.sample_values is not None:
                    with archive.open(f"{i}/sample_values.npy", "w", force_zip64=True) as dest:
                        np.save(dest, s.sample_values, allow_pickle=False)
                if s.samples is not None:
                    with archive.open(f"{i}/samples.npy", "w", force_zip64=True) as dest:
                        np.save(dest, s.samples, allow_pickle=False)
                for key, array in (("x", s.x), ("y", s.y), ("topo", s.topo), ("z", s.z.data),
                                   ("mask", np.ma.getmaskarray(s.z))):
                    with archive.open(f"{i}/{key}.npy", "w", force_zip64=True) as dest:
                        np.save(dest, array, allow_pickle=False)
            if preview is not None:
                archive.writestr("preview.png", preview)
            archive.writestr("projeto.json", json.dumps(meta, ensure_ascii=False, allow_nan=False))
        os.replace(filename, path)
    finally:
        Path(filename).unlink(missing_ok=True)


def read_project(path, *, standalone=False):
    with ZipFile(path) as archive:
        meta = json.loads(archive.read("projeto.json"))
        if standalone and (meta.get("format") != "Prospectus2D model" or meta.get("format_version") not in (1, PRODUCT_SCHEMA)
                           or len(meta["models"]) != 1 or meta["active"] != 0):
            raise ValueError("Expected a supported single-product Prospectus2D file (.prsmod).")
        if meta.get("version") not in (9, PROJECT_SCHEMA):
            raise ValueError(f"Unsupported project schema. Expected {PROJECT_SCHEMA}, found {meta.get('version')}.")
        project = Project(active=meta["active"], palette_name=meta["palette_name"])
        project.settings.update(shared_options({**DEFAULTS, **meta["settings"]}))
        if meta["levels"]:
            project.levels = [Level(**r) for r in meta["levels"]]
        for i, row in enumerate(meta["models"]):
            x, y, topo, z, mask = [np.load(BytesIO(archive.read(f"{i}/{k}.npy")), allow_pickle=False)
                                   for k in ("x", "y", "topo", "z", "mask")]
            if z.shape != (len(y),len(x)) or mask.shape != z.shape or topo.ndim != 2 or topo.shape[1]!=2:
                raise ValueError("Inconsistent project grid dimensions.")
            section = Section(row["name"], row["property"], topo, x, y, np.ma.array(z,mask=mask),
                              row["count"], row["clipped"])
            section.representation = row.get("representation", "contours")
            if section.representation not in ("image", "contours"):
                raise ValueError("Unknown product representation in project.")
            section.kind = row.get("kind", "section")
            section.depth = row.get("depth", False)
            if section.kind not in ("section", "map"):
                raise ValueError("Unknown product type in project.")
            if f"{i}/samples.npy" in archive.namelist():
                data = np.load(BytesIO(archive.read(f"{i}/samples.npy")), allow_pickle=False)
                if data.shape != (section.count, 2) or not np.isfinite(data).all():
                    raise ValueError("Invalid sample coordinates in project.")
                section.samples = data
            if f"{i}/sample_values.npy" in archive.namelist():
                values = np.load(BytesIO(archive.read(f"{i}/sample_values.npy")), allow_pickle=False)
                if section.samples is None or values.shape != (len(section.samples),) or not np.isfinite(values).all():
                    raise ValueError("Invalid original property values in model.")
                section.sample_values = values
            if f"{i}/source_xyz.npy" in archive.namelist():
                xyz = np.load(BytesIO(archive.read(f"{i}/source_xyz.npy")), allow_pickle=False)
                if xyz.ndim != 2 or xyz.shape[1] != 3 or not np.isfinite(xyz).all():
                    raise ValueError("Invalid original XYZ rows in project.")
                section.source_xyz = xyz
            section.source_stats = row.get("source_stats")
            section.interpolation = row["interpolation"]
            options = {**DEFAULTS, **project.settings, **row["settings"]}
            view = row["view"]
            levels = ([Level(**r) for r in row["levels"]] if row.get("levels") is not None
                      else deepcopy(project.levels or []))
            project.models.append(Model(section, options, view, row.get("display_context", {}),
                                        levels, row.get("palette_name", project.palette_name) if levels else "",
                                        stack.unpack(archive, f"{i}/layers", row["layers"], section.kind) if "layers" in row else None))
        if project.active not in (range(len(project.models)) if project.models else [-1]):
            raise ValueError("Invalid active model in project.")
        return project


def batch_files(root, kind="section"):
    root = Path(root)
    if root.name.casefold() in ("data", "models") and not (root / "data").is_dir() and not (root / "models").is_dir():
        root = root.parent
    folders = []
    data = "data" if (root/"data").exists() or not (root/"models").exists() else "models"
    boundaries = "nodata" if data == "models" and not (root/"boundaries").exists() else "boundaries"
    for role in (data, "topo", boundaries):
        if role == "topo" and kind == "map":
            folders.append({})
            continue
        folder = Path(root)/role
        if role != data and not folder.exists():
            folders.append({})
            continue
        if not folder.is_dir():
            raise ValueError(f"Missing subfolder: {role}")
        entries = {}
        for file in sorted(folder.iterdir()):
            if not file.is_file() or file.name.startswith("."):
                continue
            key = file.stem.split("_",1)[0].casefold()
            if not key or key in entries:
                raise ValueError(f"Empty or ambiguous name in {role}: {file.name}")
            entries[key] = file
        folders.append(entries)
    models, topo, bln = folders
    if not models:
        raise ValueError("The data folder is empty.")
    return [(p.stem.split("_",1)[0], (p,topo.get(key),bln.get(key))) for key,p in models.items()]


def prepare_batch(entries, mappings, options):
    from .data import prepare
    sections = []
    for name, paths in entries:
        try:
            section = prepare(*paths, mappings=mappings, **options)
        except (OSError, ValueError) as exc:
            raise ValueError(f"{name} · {exc}") from exc
        section.name = name
        sections.append(section)
    return sections
