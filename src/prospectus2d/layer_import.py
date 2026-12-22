from pathlib import Path
import csv
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from . import themed_dialog as simpledialog
import numpy as np
from .layers import Layer, TYPES
from .layer_tools import columns, choose_item
from .dados import table
from .dialogos import choose_action
from .grid_io import read_grid

def vectors(parent,path,kind,section,property_column):
    suffix=path.suffix.lower()
    with TemporaryDirectory() as tmp:
        converted=Path(tmp)/"coordinates.csv"
        if suffix in (".xlsx",".dxf"):
            if suffix==".xlsx":
                from openpyxl import load_workbook
                book=load_workbook(path,read_only=True,data_only=True)
                try:
                    sheet=0 if len(book.sheetnames)==1 else choose_item(parent,"Worksheet",book.sheetnames)
                    if sheet is None:
                        return
                    with converted.open("w",newline="",encoding="utf8") as out:
                        csv.writer(out).writerows(book.worksheets[sheet].values)
                finally:
                    book.close()
            else:
                import ezdxf
                from ezdxf.path import make_path
                entities=ezdxf.readfile(path).modelspace()
                pts=[tuple(e.dxf.location) for e in entities.query("POINT")] if kind=="scatter" else []
                if not pts:
                    paths=list(entities.query("LWPOLYLINE POLYLINE LINE"))
                    if not paths:
                        raise ValueError("No usable point or polyline geometry in the DXF.")
                    i=0 if len(paths)==1 else choose_item(parent,"DXF geometry",[f"{e.dxf.layer} · {e.dxf.handle}" for e in paths])
                    if i is None:
                        return
                    pts=list(make_path(paths[i]).flattening(.01))
                np.savetxt(converted,np.asarray(pts),delimiter=",",header="X,Y,Z",comments="")
            path=converted
        n=3 if kind=="scatter" and property_column else 2
        mapping=columns(parent,path,0 if n==3 else 1,map_axes=section.kind=="map",depth=section.depth)
        if mapping is None:
            return
        pts=table(path,n,mapping,depth=section.depth)[0]
        if kind=="polygon":
            if len(np.unique(pts,axis=0))<3:
                raise ValueError("A polygon needs three distinct vertices.")
            if not np.array_equal(pts[0],pts[-1]):
                pts=np.vstack((pts,pts[0]))
        if kind=="polyline" and len(pts)<2:
            raise ValueError("A polyline needs at least two coordinates.")
        return pts

def line_sources(path, folder):
    """Convert each worksheet or CAD entity to a table for the existing column reader."""
    sources = []
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            for i, sheet in enumerate(book.worksheets):
                dest = folder / f"line_{i+1}.csv"
                with dest.open("w", newline="", encoding="utf8") as out:
                    writer = csv.writer(out)
                    for row in sheet.values:
                        if any(v is not None and str(v).strip() for v in row):
                            writer.writerow(row)
                if dest.stat().st_size:
                    sources.append((sheet.title, dest))
        finally:
            book.close()
    else:
        import ezdxf
        from collections import Counter
        from ezdxf.path import make_path
        entities = list(ezdxf.readfile(path).modelspace().query("LWPOLYLINE POLYLINE LINE"))
        counts = Counter(e.dxf.layer for e in entities)
        for i, entity in enumerate(entities):
            dest = folder / f"line_{i+1}.csv"
            name = entity.dxf.layer
            if name == "0" and len(entities) == 1:
                name = path.stem
            elif counts[name] > 1:
                name += f" · {entity.dxf.handle}"
            points = np.asarray(list(make_path(entity).flattening(.01)))
            np.savetxt(dest, points, delimiter=",", header="X,Y,Z", comments="")
            sources.append((name, dest))
    if not sources:
        raise ValueError("No polyline coordinates found in this file.")
    return sources


def import_lines(dialog, path, model):
    app = dialog.parent
    section = model.section
    with TemporaryDirectory() as tmp:
        sources = line_sources(path, Path(tmp))
        mode = "separate"
        if len(sources) > 1:
            mode = choose_action(dialog, "Import polylines",
                                 f"Found {len(sources)} lines. Column settings apply to all lines.",
                                 (("separate", "One layer per polyline"), ("group", "All polylines in one layer")))
            if mode is None:
                return
        mapping = columns(dialog, sources[0][1], 1, map_axes=section.kind=="map", depth=section.depth)
        if mapping is None:
            return
        lines = []
        for name, source in sources:
            try:
                points = table(source, 2, mapping, depth=section.depth)[0]
                if len(points) < 2:
                    raise ValueError("A polyline needs at least two coordinates.")
            except ValueError as exc:
                raise ValueError(f"{name}: {exc}") from exc
            lines.append((name, points))
        if mode == "separate":
            return [Layer("polyline", name, arrays={"points":points}) for name, points in lines]
        names, parts = zip(*lines)
        arrays = dict(points=np.vstack(parts), line_names=np.asarray(names),
                      breaks=np.cumsum([len(part) for part in parts[:-1]]))
        return [Layer("polyline", path.stem, arrays=arrays)]


def raster(path,epsg):
    import rasterio
    from rasterio.vrt import WarpedVRT
    from rasterio.enums import ColorInterp, Resampling
    with rasterio.open(path) as src:
        if not src.crs or src.transform.is_identity:
            raise ValueError("Select an image with a coordinate system and georeferencing.")
        target=rasterio.crs.CRS.from_epsg(int(str(epsg).strip().upper().removeprefix("EPSG:"))) if epsg else src.crs
        # Warp alpha as a separate band. Otherwise GDAL erases RGB under
        # transparent pixels, making the Alpha channel toggle irreversible.
        has_alpha = ColorInterp.alpha in src.colorinterp
        opts = {"src_alpha": -1} if has_alpha else {}
        with WarpedVRT(src,crs=target,resampling=Resampling.bilinear,**opts) as ds:
            indices=[ds.colorinterp.index(c)+1 for c in (ColorInterp.red,ColorInterp.green,ColorInterp.blue) if c in ds.colorinterp]
            indices=indices if len(indices)==3 else [1]*3
            data = np.ma.asarray(ds.read(indices, masked=not has_alpha))
            if data.dtype!=np.uint8:
                lo,hi=np.percentile(data.compressed(),[1,99])
                data=np.clip((data.astype(float)-lo)*255/max(float(hi-lo),1e-12),0,255)
            mask = ds.dataset_mask()
            if has_alpha:
                alpha = ds.read(ds.colorinterp.index(ColorInterp.alpha) + 1)
                if alpha.dtype != np.uint8:
                    scale = np.iinfo(alpha.dtype).max if alpha.dtype.kind in "ui" else 1
                    alpha = np.clip(np.rint(alpha.astype(float) * (255 / scale)), 0, 255).astype("uint8")
                mask = np.minimum(alpha, mask)
            pixels=np.dstack((*data.filled(0).astype("uint8"),mask))
            b=ds.bounds
            return pixels,[b.left,b.right,b.bottom,b.top]

class AddLayer(simpledialog.Dialog):
    def __init__(self,app,model):
        self.model=model
        super().__init__(app,"Add layer")

    def body(self,parent):
        self.kind=tk.StringVar(self,"grid")
        for kind in TYPES:
            has_epsg=bool(self.model.settings.get("epsg","").strip())
            enabled=kind!=TYPES[-1] or (self.model.section.kind=="map" and has_epsg and not any(l.kind==kind for l in self.model.layers))
            button=ttk.Radiobutton(parent,text=kind.capitalize(),variable=self.kind,value=kind,command=self.toggle,
                            state="normal" if enabled else "disabled")
            button.pack(anchor="w")
            if kind==TYPES[-1] and not enabled:
                from .dialogos import tooltip
                reason = "Satellite imagery is available only on maps." if self.model.section.kind!="map" else (
                    "Set an EPSG code in Axes first." if not has_epsg else "This map already has a satellite image.")
                tooltip(button,reason)
        self.path=tk.StringVar()
        self.files=ttk.Frame(parent)
        ttk.Entry(self.files,textvariable=self.path,width=40).pack(side="left")
        ttk.Button(self.files,text="Browse…",command=self.browse).pack(side="left")
        self.representation = tk.StringVar(self, "contours")
        self.modes = ttk.LabelFrame(parent, text="Representation", padding=5)
        for mode in ("contours", "image"):
            ttk.Radiobutton(self.modes, text=mode.title(), value=mode,
                            variable=self.representation).pack(side="left", padx=4)
        self.prop=tk.BooleanVar(value=False)
        self.propbox=ttk.Checkbutton(parent,text="Import property column",variable=self.prop)
        self.toggle()

    def toggle(self):
        self.path.set("")
        self.files.pack_forget()
        self.propbox.pack_forget()
        self.modes.pack_forget()
        if self.kind.get()!=TYPES[-1]:
            self.files.pack(fill="x",pady=5)
        if self.kind.get()=="grid":
            self.modes.pack(anchor="w")
        if self.kind.get()=="scatter":
            self.propbox.pack(anchor="w")

    def browse(self):
        patterns={"grid":"*.grd","base image":"*.tif *.tiff *.vrt *.img"}.get(self.kind.get(),"*.txt *.csv *.dat *.xlsx *.dxf")
        choice=filedialog.askopenfilename(parent=self,filetypes=[("Layer files",patterns)])
        if choice:
            self.path.set(choice)

    def validate(self):
        k=self.kind.get()
        p=Path(self.path.get())
        layer=Layer(k,p.stem if k!=TYPES[-1] else "Satellite image")
        try:
            if k!=TYPES[-1]:
                supported={"grid":{".grd"},"base image":{".tif",".tiff",".vrt",".img"}}
                if p.suffix.lower() not in supported.get(k,{".csv",".dat",".txt",".xlsx",".dxf"}):
                    raise ValueError("Select a supported file for this layer type.")
            if k==TYPES[-1]:
                layer.role="satellite"
                if not self.model.settings.get("epsg"):
                    raise ValueError("Set an EPSG code in Axes first.")
            elif k=="grid":
                g=read_grid(p)
                from .grafico import product_defaults
                from .layers import PRODUCT_KEYS
                layer.style.update({k:v for k,v in product_defaults(self.model.section.kind).items() if k not in PRODUCT_KEYS})
                layer.style["representation"] = self.representation.get()
                layer.arrays=dict(x=g.x,y=g.y,z=g.z.astype(float).filled(np.nan))
            elif k=="polyline" and p.suffix.lower() in (".xlsx", ".dxf"):
                additions = import_lines(self, p, self.model)
                if not additions:
                    return False
                self.result = additions
                return True
            elif k=="base image":
                pixels,extent=raster(p,self.model.settings.get("epsg"))
                import rasterio
                with rasterio.open(p) as src:
                    layer.style["has_alpha"] = rasterio.enums.ColorInterp.alpha in src.colorinterp
                    code=self.model.settings.get("epsg","").strip().upper().removeprefix("EPSG:")
                    layer.style["crs"]=f"EPSG:{code}" if code else src.crs.to_string()
                layer.arrays["pixels"]=pixels
                layer.style["extent"]=extent
            else:
                pts=vectors(self,p,k,self.model.section,self.prop.get())
                if pts is None:
                    self.grab_set()
                    return False
                layer.arrays["points"]=pts
        except Exception as exc:
            messagebox.showerror("Add layer",str(exc),parent=self)
            return False
        finally:
            self.grab_set()
        self.result=[layer]
        return True
