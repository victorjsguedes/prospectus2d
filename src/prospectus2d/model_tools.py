"""Edit product identity and coordinates without reinterpolating its grid."""
from dataclasses import replace
import tkinter as tk
from tkinter import messagebox, ttk
from . import themed_dialog as simpledialog

import numpy as np

from .dados import number
from matplotlib.figure import Figure

from .grafico import draw
from .layer_tools import approve_figure, choose_item


def names(app):
    return [f"{i} · {model.section.kind} · {model.section.name}" for i, model in enumerate(app.project.models, 1)]


def ready(app, title):
    if not app.project.models:
        messagebox.showinfo(title, "Add a product to the project first.", parent=app)
        return False
    return app.flush()


def rename(app):
    if not ready(app, "Rename product"):
        return
    index = choose_item(app, "Rename product", names(app), app.project.active)
    if index is None:
        return
    section = app.project.models[index].section
    name = simpledialog.askstring("Rename product", "Product name:", initialvalue=section.name, parent=app)
    if name is None:
        return
    name = name.strip()
    if not name:
        messagebox.showerror("Rename product", "Enter a product name.", parent=app)
        return
    if name != section.name:
        section.name = name
        if app.digitizer is not None and app.digitizer.section is section:
            app.digitizer.title(f"Digitize · {name}")
        app.mark_dirty()
        app.show_project()


def transform_model(model, operation, x_value, y_value):
    if operation not in ("Offset", "Mirror X", "Mirror Y"):
        raise ValueError("Unknown transformation.")
    if not np.isfinite([x_value, y_value]).all():
        raise ValueError("Enter finite coordinates.")
    old = model.section
    mirror_x, mirror_y = operation == "Mirror X", operation == "Mirror Y"

    def map_x(x):
        if mirror_x:
            return x_value + (x_value - x)
        return x + x_value if operation == "Offset" else x

    def map_y(y):
        if mirror_y:
            return y_value + (y_value - y)
        return y + y_value if operation == "Offset" else y

    def pairs(points):
        return np.column_stack((map_x(points[:, 0]), map_y(points[:, 1])))

    with np.errstate(over="raise", invalid="raise"):
        try:
            xs = slice(None, None, -1 if mirror_x else 1)
            ys = slice(None, None, -1 if mirror_y else 1)
            new = replace(old, x=map_x(old.x[xs]), y=map_y(old.y[ys]), z=old.z[ys, xs],
                          topo=pairs(old.topo[xs]), samples=None if old.samples is None else pairs(old.samples))
            if old.source_xyz is not None:
                new.source_xyz = np.column_stack((pairs(old.source_xyz), old.source_xyz[:, 2]))
            if np.any(np.diff(new.x) <= 0) or np.any(np.diff(new.y) <= 0):
                raise ValueError("The transformation exceeds grid coordinate precision.")

            settings = model.settings.copy()
            for prefix, mapping, flipped in (("x", map_x, mirror_x), ("y", map_y, mirror_y)):
                keys = (prefix + "min", prefix + "max")
                for source, dest in zip(keys, reversed(keys) if flipped else keys):
                    value = model.settings[source]
                    settings[dest] = str(mapping(np.float64(number(value)))) if value.strip() else ""
            view = None
            if model.view:
                vx, vy = (np.asarray(bounds, dtype=float) for bounds in model.view)
                view = (tuple(map_x(vx)[xs]), tuple(map_y(vy)[ys]))
        except FloatingPointError as exc:
            raise ValueError("The transformation exceeds coordinate precision.") from exc
    model.section, model.settings, model.view = new, settings, view


def transform_dialog(app):
    if not ready(app, "Transform"):
        return
    dialog = tk.Toplevel(app)
    dialog.title("Transform")
    dialog.transient(app)
    frame = ttk.Frame(dialog, padding=16)
    frame.pack()
    def selector(row, label, values, index):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=4)
        box = ttk.Combobox(frame, state="readonly", values=values, width=32)
        box.grid(row=row, column=1, pady=4)
        box.current(index)
        return box

    target = selector(0, "Product", names(app), app.project.active)
    from .grid_picker import GridPicker
    picker=GridPicker(frame,app.project.models,target)
    picker.grid(row=1,column=1)
    picker.refresh()
    op = selector(2, "Operation", ("Offset", "Mirror X", "Mirror Y"), 0)
    entries = []
    for i in range(2):
        label = ttk.Label(frame)
        label.grid(row=i+3, column=0, sticky="w")
        value = tk.StringVar(dialog)
        entry = ttk.Entry(frame, textvariable=value)
        entry.grid(row=i+3, column=1, sticky="ew", pady=3)
        entries.append((label, value, entry))

    def reset(*_):
        if not picker.items:
            return
        section = picker.section()
        for axis, grid, (label, value, entry) in zip(("X", "Y"), (section.x, section.y), entries):
            offset = op.get() == "Offset"
            enabled = offset or op.get() == "Mirror " + axis
            label.configure(text=f"{axis} offset" if offset else f"Mirror about {axis} =" if enabled else "")
            value.set("0" if offset or not enabled else str(grid[0] / 2 + grid[-1] / 2))
            if enabled:
                entry.grid()
            else:
                entry.grid_remove()

    def apply():
        index = target.current()
        try:
            layer=picker.layer()
            original=app.project.models[index]
            candidate = replace(original,section=picker.section())
            transform_model(candidate, op.get(), *(number(v.get()) for _, v, _ in entries))
            if layer.role=="primary":
                # Geometries and measurements belong to independent vector layers.
                source=original.section
                candidate.section=replace(candidate.section,topo=source.topo,samples=source.samples,source_xyz=source.source_xyz)
            models = app.project.models.copy()
            if layer.role!="primary":
                updated=replace(layer,arrays=dict(x=candidate.section.x,y=candidate.section.y,z=candidate.section.z.astype(float).filled(np.nan)))
                candidate=replace(original,layers=[updated if l is layer else l for l in original.layers])
            models[index] = candidate
            preview = replace(app.project, models=models, active=index)
            options = preview.options(candidate)
            spans = preview.spatial_spans(options, candidate)
            fig = Figure(figsize=(8, 4.5), layout="constrained")
            from .layer_render import render_product
            ax = render_product(fig, candidate, options, preview.palette(candidate)[0],
                      value_range=preview.layer_range(candidate,options), spans=spans)
            if candidate.view and spans is None:
                ax.set_xlim(sorted(candidate.view[0], reverse=options["reverse"]))
                ax.set_ylim(*candidate.view[1])
            if not approve_figure(dialog, fig, f"Transform · {candidate.section.name}", "Apply transform"):
                dialog.grab_set()
                return
            app.project.models[index] = candidate
        except ValueError as exc:
            messagebox.showerror("Transform", str(exc), parent=dialog)
            return
        dialog.destroy()
        app.project.active = index
        app.mark_dirty()
        app.show_project()

    picker.on_change=reset
    op.bind("<<ComboboxSelected>>", reset)
    reset()
    ttk.Button(frame, text="Cancel", command=dialog.destroy).grid(row=5, column=0, pady=(10, 0))
    ttk.Button(frame, text="Preview transform", command=apply).grid(row=5, column=1, sticky="e", pady=(10, 0))
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    dialog.grab_set()

