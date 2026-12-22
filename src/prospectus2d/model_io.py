"""Standalone product interchange and product information dialogs."""
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from . import themed_dialog as simpledialog

from matplotlib.contour import ContourSet
import numpy as np

from . import satellite
from .plotting import DEFAULTS, product_defaults
from .layer_tools import choose_item
from .project import Model, Project, read_project, save_project, shared_options
from .grid_io import read_grid


def save_model(path, project, index, fig):
    model = project.models[index]
    opts = project.options(model)
    ax = fig.axes[0]
    context = {"value_range": project.layer_range(model,opts), "spans": project.spatial_spans(opts, model)}
    view = (tuple(ax.get_xlim()), tuple(ax.get_ylim()))
    standalone = replace(model, layers=[l for l in model.layers if l.visible], view=model.view if opts["proportional"] else view, display_context=context)
    roles={layer.role for layer in standalone.layers}
    section=standalone.section
    if "primary" not in roles:
        # Retain the product coordinate frame without exporting a hidden grid.
        section=replace(section,x=section.x[[0,-1]],y=section.y[[0,-1]],z=np.ma.masked_all((2,2)),
                        interpolation=None,clipped=False)
        section.z.data.fill(0)
    if "topo" not in roles:
        section=replace(section,topo=np.empty((0,2)))
    if "samples" not in roles:
        section=replace(section,samples=None,sample_values=None,source_xyz=None)
    standalone.section=section
    palette, name = project.palette(model)
    single = Project([standalone], 0, palette, name, shared_options(opts))
    fig.canvas.draw()
    contours = next((c for c in ax.collections if isinstance(c, ContourSet)), None)
    display = dict(representation=model.section.representation, options=opts, xlim=view[0], ylim=view[1], figure_inches=fig.get_size_inches().tolist(),
                   dpi=fig.dpi, title=ax.get_title(), axes_rect=list(ax.get_position().bounds), **context)
    if contours is not None:
        display["contour_levels"] = contours.levels.tolist()
        display["color_limits"] = list(contours.get_clim())
    preview = BytesIO()
    fig.savefig(preview, format="png", dpi=fig.dpi)
    save_project(path, single, display=display, preview=preview.getvalue())


class ImportOptions(simpledialog.Dialog):
    def __init__(self, app, path, kind, representation, *, model):
        self.model = model
        self.initial = (kind, representation)
        super().__init__(app, f"Import product · {Path(path).name}")

    def body(self, parent):
        self.boxes = []
        for i, (label, choices) in enumerate((("Product type", ("Section", "Map")),
                                               ("Representation", ("Contours", "Image")))):
            ttk.Label(parent, text=label).grid(row=i, column=0, sticky="w", padx=5, pady=4)
            box = ttk.Combobox(parent, state="readonly", values=choices)
            box.grid(row=i, column=1, pady=4)
            box.set(self.initial[i].capitalize())
            self.boxes.append(box)
        self.crs_label = ttk.Label(parent, text="EPSG (optional)")
        self.crs_label.grid(row=2, column=0, sticky="w", padx=5)
        self.crs_entry = ttk.Entry(parent)
        self.crs_entry.grid(row=2, column=1)
        self.crs_entry.insert(0, self.model.settings.get("epsg", ""))
        self.boxes[0].bind("<<ComboboxSelected>>", self.show_crs)
        self.show_crs()
        return self.boxes[0]

    def show_crs(self, event=None):
        for widget in (self.crs_entry, self.crs_label):
            if self.boxes[0].get() == "Map":
                widget.grid()
            else:
                widget.grid_remove()

    def validate(self):
        code = self.crs_entry.get().strip() if self.boxes[0].get() == "Map" else ""
        try:
            if code:
                satellite.validate(code, satellite.grid_bounds(self.model.section))
        except ValueError as exc:
            messagebox.showerror("Map coordinates", str(exc), parent=self)
            return False
        self.model.settings["epsg"] = code
        if not code:
            self.model.settings["satellite"] = False
        return True

    def apply(self):
        self.result = tuple(box.get().lower() for box in self.boxes)


def import_models(app):
    if not app.flush():
        return
    paths = filedialog.askopenfilenames(parent=app, title="Import product",
                                       filetypes=[("*.prsmod, *.grd", "*.prsmod *.grd")])
    if not paths:
        return
    imported = []
    try:
        for path in paths:
            if Path(path).suffix.lower() == ".grd":
                imported.append(Model(read_grid(path), DEFAULTS.copy(), levels=[]))
            elif Path(path).suffix.lower() == ".prsmod":
                source = read_project(path, standalone=True)
                imported.extend(source.models)
                continue
            else:
                raise ValueError("Select a .grd or .prsmod file.")
            model = imported[-1]
            choice = ImportOptions(app, path, model.section.kind, model.section.representation, model=model).result
            if choice is None:
                return
            kind, model.section.representation = choice
            if kind != model.section.kind:
                model.settings.update({key: product_defaults(kind)[key] for key in
                                       ("xlabel", "ylabel", "reverse", "exaggeration", "topo")})
                model.section.kind = kind
                model.section.topo = np.empty((0, 2))
                model.view = None
                model.display_context = {}
            from .layers import defaults
            model.layers = defaults(model)
    except Exception as exc:
        messagebox.showerror("Import product", f"{Path(path).name}\n{exc}", parent=app)
        return

    for model in imported:
        if not model.settings.get("epsg","").strip():
            model.layers = [l for l in model.layers if l.kind!="online satellite image"]
            model.settings["satellite"]=False
    app.add_models(imported)


def model_info(section):
    stats = section.source_stats or {}
    def fmt(value):
        return "—" if value is None else f"{value:.10g}"

    def spacing(axis):
        steps = np.diff(axis)
        if np.allclose(steps, steps[0], rtol=1e-8, atol=0):
            return fmt(steps[0])
        return f"{fmt(steps.min())} to {fmt(steps.max())} (variable)"

    z = section.z
    x, y = section.x, section.y
    return "\n".join((
        f"Product: {section.name}", f"Type: {section.kind}", f"Property: {section.property}",
        "", "Original data points",
        f"Source rows: {fmt(stats.get('count'))}",
        f"Distinct sample locations: {fmt(section.count)}",
        f"Locations averaged for interpolation: {fmt(stats.get('averaged_locations'))}",
        f"Property minimum: {fmt(stats.get('minimum'))}",
        f"Property maximum: {fmt(stats.get('maximum'))}",
        f"Property mean: {fmt(stats.get('mean'))}",
        "", "Grid",
        f"Nodes (X × Y): {len(x)} × {len(y)}",
        f"Cells (X × Y): {len(x)-1} × {len(y)-1}",
        f"X: {fmt(x[0])} to {fmt(x[-1])}   ·   ΔX {spacing(x)}",
        f"Y: {fmt(y[0])} to {fmt(y[-1])}   ·   ΔY {spacing(y)}",
        f"Valid nodes: {z.count()}   ·   NoData: {z.size-z.count()}",
        f"Grid property min / max / mean: {fmt(z.min())} / {fmt(z.max())} / {fmt(z.mean())}",
        "", f"Representation: {section.representation}", f"Gridding method: {section.method_label or '—'}",
    ))


def show_info(app):
    if not app.project.models:
        messagebox.showinfo("View product info", "Open a product first.", parent=app)
        return
    index = choose_item(app, "View product info", [f"{i} · {m.section.name}" for i, m in enumerate(app.project.models, 1)],
                        app.project.active)
    if index is not None:
        messagebox.showinfo("View product info", model_info(app.project.models[index].section), parent=app)

