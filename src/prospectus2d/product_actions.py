"""Product creation, cloning and independent layer transfers."""
from copy import deepcopy
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import numpy as np
from .dados import Section
from .grafico import product_defaults
from .layers import Layer, PRODUCT_KEYS, TYPES
from .projeto import Model
from .model_tools import names
from . import satellite


def code(value):
    return str(value).strip().upper().removeprefix("EPSG:").strip()


def empty(name, kind, epsg="", depth=False):
    if epsg:
        satellite.validate(epsg, None)
    axis = np.array([0., 1.])
    section = Section(name, "Property", np.empty((0, 2)), axis, axis.copy(),
                      np.ma.array(np.zeros((2, 2)), mask=True), None, clipped=False,
                      kind=kind, depth=depth)
    return Model(section, dict(product_defaults(kind, depth), epsg=epsg), layers=[], levels=[])


def default_name(project, kind):
    base = "New " + kind
    used = {m.section.name.casefold() for m in project.models}
    name = base
    i = 2
    while name.casefold() in used:
        name = f"{base} {i}"
        i += 1
    return name


def from_section(section, epsg=""):
    if epsg:
        satellite.validate(epsg, satellite.grid_bounds(section))
    settings = product_defaults(section.kind, section.depth)
    settings.update(epsg=epsg, bar_label=(section.source_stats or {}).get("property_column", ""))
    return Model(section, settings, levels=[])


def standalone_layer(project, model, layer):
    if layer.role == "primary":
        grid = model.section
        options = project.options(model)
        levels, palette = project.palette(model)
        style = {k:v for k,v in options.items() if k not in PRODUCT_KEYS}
        style.update(representation=grid.representation, property=grid.property)
        arrays = dict(x=grid.x.copy(), y=grid.y.copy(), z=grid.z.astype(float).filled(np.nan))
        return Layer("grid", layer.name, layer.visible, style=style, arrays=arrays,
                     levels=deepcopy(levels), palette_name=palette)
    if layer.role in ("topo", "samples"):
        return Layer(layer.kind, layer.name, layer.visible, style=deepcopy(layer.style),
                     arrays={"points":layer.points(model).copy()})
    return deepcopy(layer)


def append_created(app, target, section, epsg):
    source = from_section(section, epsg)
    existing = target.settings.get("epsg", "")
    if code(existing) and code(epsg) and code(existing) != code(epsg):
        raise ValueError("The EPSG codes differ. Choose a product in the same coordinate system.")
    if existing:
        satellite.validate(existing, satellite.grid_bounds(section))
    elif epsg:
        satellite.validate(epsg, satellite.model_bounds(target))
    additions = [l for l in source.layers if not (l.role=="satellite" and any(
        old.kind==TYPES[-1] for old in target.layers))]
    return app.add_layers(target, [standalone_layer(app.project, source, l) for l in additions],
                          epsg=existing or epsg)


def compatible(source, target, layer):
    if source is target or source.section.kind != target.section.kind:
        return False
    if layer.kind == TYPES[-1]:
        return bool(code(target.settings.get("epsg",""))) and not any(l.kind==TYPES[-1] for l in target.layers)
    if source.section.kind=="section":
        return source.section.depth == target.section.depth
    a,b = (code(m.settings.get("epsg","")) for m in (source,target))
    return not (a and b and a!=b)


class ProductDialog(simpledialog.Dialog):
    @classmethod
    def show(cls, app, action, layer=None):
        # Tk turns a menu callback's return value into a Tcl string. Never
        # return a widget or construct a dialog until all preconditions pass.
        source = app.panel.model if layer else None
        indices = [i for i, model in enumerate(app.project.models)
                   if layer is None or compatible(source, model, layer)]
        if action != "Create" and not indices:
            messagebox.showinfo(action, "No compatible product is available.", parent=app)
            return
        if app.flush():
            cls(app, action, layer, source, indices)

    def __init__(self, app, action, layer, source, indices):
        self.action, self.layer = action, layer
        self.source, self.indices = source, indices
        title = {"Create": "Create empty product", "Clone": "Clone product", "Copy": "Copy to…"}
        super().__init__(app, title[action])

    def body(self, frame):
        if self.action == "Create":
            self.kind = tk.StringVar(self, "section")
            for kind in ("section","map"):
                ttk.Radiobutton(frame,text=kind.title(),value=kind,variable=self.kind).pack(anchor="w")
            ttk.Label(frame,text="Product name").pack(anchor="w")
            self.entry = ttk.Entry(frame,width=36)
            self.entry.pack(fill="x")
            return self.entry
        labels = names(self.parent)
        ttk.Label(frame,text="Destination product" if self.layer else "Product").pack(anchor="w")
        self.box = ttk.Combobox(frame,values=[labels[i] for i in self.indices],width=44,state="readonly")
        self.box.pack()
        active = self.parent.project.active
        self.box.current(self.indices.index(active) if active in self.indices else 0)
        return self.box

    def buttonbox(self):
        bar = ttk.Frame(self,padding=8)
        bar.pack(fill="x")
        ttk.Button(bar,text=self.action,command=self.ok).pack(side="right")
        ttk.Button(bar,text="Cancel",command=self.cancel).pack(side="right",padx=4)
        self.bind("<Return>",self.ok)
        self.bind("<Escape>",self.cancel)

    def validate(self):
        if self.action=="Create":
            if not self.entry.get().strip():
                messagebox.showerror("Product name","Enter a product name.",parent=self)
                return False
            return True
        app = self.parent
        self.target = app.project.models[self.indices[self.box.current()]]
        return True

    def apply(self):
        app = self.parent
        if self.action=="Create":
            app.add_models([empty(self.entry.get().strip(),self.kind.get())])
        elif self.action=="Clone":
            clone = deepcopy(self.target)
            clone.section.name += " (copy)"
            app.add_models([clone])
        else:
            app.add_layers(self.target,[standalone_layer(app.project,self.source,self.layer)])
