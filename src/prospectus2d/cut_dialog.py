"""Reviewed NoData cuts from a polygon layer, a file or digitized coordinates."""
from dataclasses import replace
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import numpy as np
from matplotlib.figure import Figure
from shapely.geometry import Polygon

from .dados import boundaries, clip_grid
from .layer_tools import columns, approve_figure
from .layer_render import render_product
from .model_tools import names

SIDES = ("Retain data inside", "Retain data outside")


def closed_polygon(points):
    xy = np.asarray([p[:2] for p in points], dtype=float)
    if len(xy)<3 or len(np.unique(xy,axis=0))<3:
        raise ValueError("Choose at least three distinct points for the polygon.")
    polygon = Polygon(xy)
    if not polygon.is_valid or polygon.area==0:
        raise ValueError("The polygon must enclose an area without crossing itself.")
    return np.asarray(polygon.exterior.coords)


def reviewed_cut(app, parent, index, layer, shapes):
    project = app.project
    model = project.models[index]
    grid = layer.grid(model)
    masked = clip_grid(grid.x, grid.y, grid.z, shapes)
    if np.array_equal(np.ma.getmaskarray(grid.z), np.ma.getmaskarray(masked)):
        messagebox.showinfo("Assign NoData","This polygon does not remove any additional grid nodes.",parent=parent)
        return False
    replacement = replace(layer, visible=True)
    candidate = replace(model, layers=[replacement if l is layer else l for l in model.layers])
    if layer.role=="primary":
        candidate.section = replace(grid,z=masked,clipped=True)
    else:
        replacement.arrays = dict(layer.arrays,z=masked.astype(float).filled(np.nan))
    models = project.models.copy()
    models[index] = candidate
    preview = replace(project,models=models,active=index)
    options = dict(preview.options(candidate),xmin="",xmax="",ymin="",ymax="")
    fig = Figure(figsize=(8,4.5),layout="constrained")
    render_product(fig,candidate,options,preview.palette(candidate)[0],
                   value_range=preview.layer_range(candidate,options),spans=preview.spatial_spans(options,candidate))
    if not approve_figure(parent,fig,f"Assign NoData · {layer.name}","Apply cut"):
        return False
    if layer.role=="primary":
        grid.z, grid.clipped = masked, True
    else:
        layer.arrays = replacement.arrays
    project.active = index
    app.mark_dirty()
    app.show_project()
    return True


class CutDialog(tk.Toplevel):
    def __init__(self, app, points=None, parent=None):
        super().__init__(parent or app)
        self.app, self.points = app, points
        self.title("Assign NoData")
        self.transient(parent or app)
        frame=ttk.Frame(self,padding=14)
        frame.pack(fill="both",expand=True)
        self.flag=tk.IntVar(self,0)
        self.source=tk.StringVar(self,"layer")
        self.path=tk.StringVar(self)
        self.product=ttk.Combobox(frame,values=names(app),state="readonly",width=44)
        self.product.current(app.project.active)
        self.product.bind("<<ComboboxSelected>>",self.refresh)
        self.sides=ttk.Frame(frame)
        for flag,label in enumerate(SIDES):
            ttk.Radiobutton(self.sides,text=label,variable=self.flag,value=flag).pack(anchor="w")
        if points is None:
            ttk.Label(frame,text="Product").pack(anchor="w")
            self.product.pack(fill="x")
        else:
            self.sides.pack(anchor="w")
        ttk.Label(frame,text="Grid layer").pack(anchor="w",pady=(6,0))
        self.grid_box=ttk.Combobox(frame,state="readonly",width=44)
        self.grid_box.pack(fill="x")
        self.poly=ttk.Combobox(frame,state="readonly")
        self.files=ttk.Frame(frame)
        ttk.Label(self.files,text="NoData polygon file").pack(anchor="w")
        ttk.Entry(self.files,textvariable=self.path).pack(side="left",fill="x",expand=True)
        ttk.Button(self.files,text="Browse…",command=self.browse).pack(side="right")
        if points is None:
            for key in ("layer","file"):
                ttk.Radiobutton(frame,text="NoData boundaries from "+key,variable=self.source,
                                value=key,command=self.toggle).pack(anchor="w")
        bar=ttk.Frame(frame)
        bar.pack(side="bottom",fill="x",pady=(12,0))
        ttk.Button(bar,text="Cancel",command=self.destroy).pack(side="left")
        self.preview=ttk.Button(bar,text="Preview",command=self.run)
        self.preview.pack(side="right")
        self.refresh()
        self.bind("<Escape>",lambda _:self.destroy())
        self.grab_set()

    def refresh(self,event=None):
        model=self.app.project.models[self.product.current()]
        self.grids=[l for l in model.layers if l.kind=="grid"]
        self.polygons=[l for l in model.layers if l.kind=="polygon"]
        for box,items in ((self.grid_box,self.grids),(self.poly,self.polygons)):
            box.configure(values=[f"{i} · {l.name}" for i,l in enumerate(items,1)])
            box.set("")
            if items:
                box.current(0)
        if self.points is None:
            self.source.set("layer" if self.polygons else "file")
        self.toggle()

    def toggle(self):
        if self.points is None:
            for w in (self.files,self.poly,self.sides):
                w.pack_forget()
            if self.source.get()=="file":
                self.files.pack(fill="x")
            else:
                self.poly.pack(fill="x")
                self.sides.pack(anchor="w")
        enabled=self.grids and (self.points is not None or self.source.get()=="file" or self.polygons)
        self.preview.state(["!disabled" if enabled else "disabled"])

    def browse(self):
        path=filedialog.askopenfilename(parent=self,filetypes=[("NoData polygon file","*.bln")])
        if path:
            self.path.set(path)

    def run(self):
        index=self.product.current()
        model=self.app.project.models[index]
        layer=self.grids[self.grid_box.current()]
        try:
            if self.points is None and self.source.get()=="file":
                path=self.path.get().strip().strip('"')
                if not path:
                    raise ValueError("Select a NoData polygon file.")
                section=model.section
                mapping=columns(self,path,2,map_axes=section.kind=="map",depth=section.depth)
                if mapping is None:
                    return
                shapes=boundaries(path,mapping,depth=section.depth)
            else:
                pts=self.points if self.points is not None else self.polygons[self.poly.current()].points(model)
                shapes=[(self.flag.get(),[closed_polygon(pts)])]
            if reviewed_cut(self.app,self,index,layer,shapes):
                self.destroy()
        except (OSError,ValueError) as exc:
            messagebox.showerror("Assign NoData",str(exc),parent=self)
        finally:
            if self.winfo_exists():
                self.grab_set()
