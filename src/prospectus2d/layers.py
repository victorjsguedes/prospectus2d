"""Ordered product layers and self-contained project storage."""
from dataclasses import asdict, dataclass, field, replace
from io import BytesIO
import numpy as np
from .data import Level

TYPES = ("grid", "scatter", "polyline", "polygon", "base image", "online satellite image")
AXES = set("xlabel ylabel xmin xmax ymin ymax xtick ytick xaxis yaxis xangle yangle proportional reverse grid font_size exaggeration epsg".split())
PRODUCT_KEYS = AXES | {"topo", "samples", "satellite", "satellite_resolution", "topo_width"}

@dataclass(eq=False)
class Layer:
    kind: str
    name: str
    visible: bool = True
    role: str = ""
    style: dict = field(default_factory=dict)
    arrays: dict = field(default_factory=dict)
    levels: list | None = None
    palette_name: str = ""

    def __post_init__(self):
        if self.kind == "grid" and self.role != "primary":
            self.style.setdefault("bar_font", "10")

    def grid(self, model):
        if self.role == "primary":
            return model.section
        a = self.arrays
        return replace(model.section, name=self.name, x=a["x"], y=a["y"], z=np.ma.masked_invalid(a["z"]),
                       property=self.style.get("property",self.name), topo=np.empty((0,2)), samples=None, sample_values=None,
                       source_xyz=None, source_stats=None, count=None, interpolation=None,
                       representation=self.style.get("representation", "contours"))

    def line_parts(self, points):
        # Geometry metadata stays with the coordinates when styles are shared.
        if "breaks" not in self.arrays:
            yield self.name, points
        else:
            for name, part in zip(self.arrays["line_names"], np.split(points, self.arrays["breaks"]), strict=True):
                yield str(name), part

    def points(self, model):
        if self.role == "topo":
            return model.section.topo
        if self.role == "samples":
            s = model.section
            if s.samples is None:
                return np.empty((0, 2))
            return np.column_stack((s.samples, s.sample_values)) if s.sample_values is not None else s.samples
        return self.arrays["points"]

def defaults(model):
    s, opt = model.section, model.settings
    points = []
    if s.samples is not None and len(s.samples):
        points.append(Layer("scatter", "Original data points", bool(opt.get("samples", False)), "samples"))
    grid = Layer("grid", s.name, True, "primary")
    if s.kind == "map":
        if not str(opt.get("epsg","")).strip():
            return [*points,grid]
        return [*points, grid, Layer(TYPES[-1], "Satellite image", bool(opt.get("satellite")), "satellite",
                                   {"resolution":opt.get("satellite_resolution","Medium")})]
    return [*points, Layer("polyline","Topography", bool(opt.get("topo",True) and s.topo.size), "topo",
                          {"width":opt.get("topo_width","0.8")}), grid]

def grids(model):
    return [layer for layer in model.layers if layer.visible and layer.kind == "grid"]

def product_limits(model, options):
    from .plotting import section_limits
    section=model.section
    extents=[]
    for layer in model.layers:
        if not layer.visible:
            continue
        if layer.kind=="grid":
            grid=layer.grid(model)
            extents.append((grid.x[0],grid.x[-1],grid.y[0],grid.y[-1]))
        elif layer.kind=="online satellite image":
            continue
        elif layer.kind=="base image":
            extents.append(layer.style["extent"])
        else:
            points=layer.points(model)
            if len(points):
                x,y=points[np.isfinite(points[:,:2]).all(axis=1),:2].T
                if not len(x):
                    continue
                extents.append((x.min(),x.max(),y.min(),y.max()))
    if not extents:
        return section_limits(section,dict(options,topo=False))
    lo,hi,bottom,top=np.asarray(extents).T
    x=np.array([min(lo),max(hi)])
    y=np.array([min(bottom),max(top)])
    if x[0]==x[1]:
        x=x+np.array([-0.5,0.5])
    if y[0]==y[1]:
        y=y+np.array([-0.5,0.5])
    return section_limits(replace(section,x=x,y=y),dict(options,topo=False))

def detach(model, layer):
    """Drop a default layer's payload, keeping the product's coordinate frame."""
    model.layers.remove(layer)
    s=model.section
    if layer.role=="primary":
        blank=np.ma.array(np.zeros((2,2)),mask=True)
        model.section=replace(s,x=s.x[[0,-1]],y=s.y[[0,-1]],z=blank,interpolation=None,clipped=False)
        model.levels,model.palette_name=[], ""
    elif layer.role=="samples":
        model.section=replace(s,samples=None,sample_values=None,source_xyz=None)
    elif layer.role=="topo":
        model.section=replace(s,topo=np.empty((0,2)))

def pack(archive, prefix, layers):
    rows = []
    for i, layer in enumerate(layers):
        row = dict(kind=layer.kind, name=layer.name, visible=layer.visible, role=layer.role,
                   style=layer.style, palette_name=layer.palette_name, arrays=list(layer.arrays),
                   levels=[asdict(v) for v in layer.levels] if layer.levels else None)
        for key, array in layer.arrays.items():
            with archive.open(f"{prefix}/{i}/{key}.npy","w", force_zip64=True) as out:
                np.save(out,array,allow_pickle=False)
        rows.append(row)
    return rows

def unpack(archive, prefix, rows, kind):
    result = []
    for i, row in enumerate(rows):
        layer = Layer(**{**row, "arrays":{k:np.load(BytesIO(archive.read(f"{prefix}/{i}/{k}.npy")),allow_pickle=False)
                                         for k in row["arrays"]},
                         "levels":[Level(**v) for v in row["levels"]] if row["levels"] else None})
        if layer.kind not in TYPES or (layer.kind == TYPES[-1] and
                (kind != "map" or any(l.kind == layer.kind for l in result))):
            raise ValueError("Invalid product layer type or duplicate satellite image.")
        result.append(layer)
    return result
