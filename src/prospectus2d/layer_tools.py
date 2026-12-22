"""Topography layers, offset envelopes and reviewed NoData assignments."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory, NamedTemporaryFile
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from . import themed_dialog as simpledialog

import ezdxf
from ezdxf.path import make_path
import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .dados import table
from .dialogos import Preview, choose_action
from .grafico import draw


def choose_item(parent, title, labels, current=0):
    window = tk.Toplevel(parent)
    window.title(title)
    window.transient(parent)
    frame = ttk.Frame(window, padding=16)
    frame.pack()
    box = ttk.Combobox(frame, values=labels, state="readonly", width=48)
    box.pack(pady=(0, 10))
    box.current(current)
    result = None

    def select():
        nonlocal result
        result = box.current()
        window.destroy()

    ttk.Button(frame, text="Continue", command=select).pack(side="right")
    ttk.Button(frame, text="Cancel", command=window.destroy).pack(side="right", padx=5)
    window.bind("<Escape>", lambda _: window.destroy())
    window.grab_set()
    parent.wait_window(window)
    return result


def columns(parent, path, kind, map_axes=False, *, depth=False):
    preview = Preview(parent, path, kind, map_axes=map_axes, depth=depth)
    parent.wait_window(preview)
    return preview.result


def profile(points, sort=False):
    points = np.asarray(points, dtype=float)
    if points.ndim != 2 or points.shape[1] != 2 or not np.isfinite(points).all():
        raise ValueError("Expected finite distance and elevation pairs.")
    if sort:
        points = points[np.argsort(points[:, 0], kind="stable")]
    if len(points):
        points = points[np.r_[True, np.any(np.diff(points, axis=0) != 0, axis=1)]]
    if len(points) < 2:
        raise ValueError("The profile needs at least two distinct distances.")
    dx = np.diff(points[:, 0])
    if np.all(dx < 0):
        return points[::-1]
    if not np.all(dx > 0):
        raise ValueError("Distance must progress along the profile with one elevation per distance.")
    return points


def dxf_profile(parent, path, *, depth=False):
    doc = ezdxf.readfile(path)
    lines = [e for e in doc.modelspace().query("LWPOLYLINE POLYLINE")
             if not e.is_closed and (e.dxftype() == "LWPOLYLINE" or e.is_2d_polyline or e.is_3d_polyline)]
    if not lines:
        raise ValueError("No open profile polyline was found in DXF model space.")
    index = 0
    if len(lines) > 1:
        index = choose_item(parent, "Select topography polyline",
                            [f"{e.dxf.layer} · {e.dxftype()} · {e.dxf.handle}" for e in lines])
        if index is None:
            return None
    entity = lines[index]
    vertices = np.asarray([tuple(v) for v in make_path(entity).flattening(.01)])
    if len(vertices) < 2 or not np.isfinite(vertices).all():
        raise ValueError("The polyline has insufficient finite coordinates.")
    x, y, z = vertices.T
    vertical = "depth" if depth else "elevation"
    modes = [("xy", f"Section drawing: X distance, Y {vertical}")]
    if (entity.dxftype() == "POLYLINE" and entity.is_3d_polyline) or np.ptp(z) > 0:
        modes += [("xz", f"Section drawing: X distance, Z {vertical}"),
                  ("chain", f"Survey line: cumulative XY distance, Z {vertical}")]
    mode = choose_action(parent, "DXF coordinates", "How is this profile drawn?", modes) if len(modes) > 1 else "xy"
    if mode is None:
        return None
    if depth:
        coordinate = y if mode == "xy" else z
        coordinate[:] = -np.abs(coordinate)
    if mode == "xy":
        return profile(vertices[:, :2])
    distance = x if mode == "xz" else np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
    return profile(np.column_stack((distance, z)))


def load_topography(app):
    if app.section is None:
        messagebox.showinfo("Load topography", "Open a product first.", parent=app)
        return
    if not app.flush():
        return
    if app.section.kind != "section":
        messagebox.showinfo("Load topography", "Select a section to load topography.", parent=app)
        return
    path = filedialog.askopenfilename(parent=app, title=f"Load topography · {app.section.name}",
                                      filetypes=[("Topography files", "*.txt *.dat *.csv *.dxf"), ("All files", "*")])
    if not path:
        return
    try:
        if Path(path).suffix.lower() == ".dxf":
            topo = dxf_profile(app, path, depth=app.section.depth)
            if topo is None:
                return
        else:
            mapping = columns(app, path, 1, depth=app.section.depth)
            if mapping is None:
                return
            topo = profile(table(path, 2, mapping, depth=app.section.depth)[0], sort=True)
    except (ValueError, OSError, ezdxf.DXFError) as exc:
        messagebox.showerror("Load topography", str(exc), parent=app)
        return
    model = app.project.models[app.project.active]
    from .layers import Layer
    layer=next((l for l in model.layers if l.role=="topo"),None)
    if layer is None:
        layer=Layer("polyline","Topography",role="topo")
        model.layers.insert(0,layer)
    layer.visible=True
    model.section = replace(model.section, topo=topo)
    model.settings["topo"] = True
    model.view = None
    app.mark_dirty()
    app.show_project()


def offset_bln(points, offset):
    """Flag 0 keeps the band between the surveyed and vertically shifted profiles."""
    points = profile(points, sort=True)
    if not np.isfinite(offset) or offset == 0:
        raise ValueError("The vertical offset must be finite and nonzero.")
    shifted = points[::-1].copy()
    shifted[:, 1] += offset
    if not np.isfinite(shifted).all() or np.any(shifted[:, 1] == points[::-1, 1]):
        raise ValueError("The offset exceeds the supported coordinate precision.")
    ring = np.vstack((points, shifted, points[:1]))
    return f"{len(ring)},0\n" + "".join(f"{x!s},{y!s}\n" for x, y in ring)


def write_envelopes(paths, mappings, offset, destination):
    destination = Path(destination)
    if len(paths) == 1:
        content = offset_bln(table(paths[0], 2, mappings[0])[0], offset)
        with NamedTemporaryFile(dir=destination.parent, delete=False) as f:
            tmp = Path(f.name)
        try:
            tmp.write_text(content, encoding="ascii")
            os.replace(tmp, destination)
        finally:
            tmp.unlink(missing_ok=True)
        return destination
    with TemporaryDirectory(dir=destination) as tmp:
        stage = Path(tmp) / "profiles"
        stage.mkdir()
        for path, mapping in zip(paths, mappings):
            out = stage / (Path(path).stem + ".bln")
            if out.exists():
                raise ValueError(f"Duplicate output name: {out.name}. Select files with distinct base names.")
            try:
                out.write_text(offset_bln(table(path, 2, mapping)[0], offset), encoding="ascii")
            except ValueError as exc:
                raise ValueError(f"{Path(path).name}: {exc}") from exc
        folder = destination / "NoData Polygons"
        index = 1
        while folder.exists():
            index += 1
            folder = destination / f"NoData Polygons ({index})"
        stage.rename(folder)
        return folder


def offset_tool(app):
    title = "NoData from topography"
    paths = filedialog.askopenfilenames(parent=app, title=title,
                                        filetypes=[("Column files", "*.txt *.csv *.dat"), ("All files", "*")])
    if not paths:
        return
    try:
        mode = "shared"
        if len(paths) > 1:
            mode = choose_action(app, title, "How should the distance and elevation columns be read?",
                                 [("shared", "Use the first file’s layout for all files"),
                                  ("each", "Review each file separately")])
            if mode is None:
                return
        mappings = []
        for path in paths:
            mapping = columns(app, path, 1) if not mappings or mode == "each" else mappings[0]
            if mapping is None:
                return
            mappings.append(mapping)
        sign = choose_action(app, title, "Keep the band between the surface and its offset copy.",
                             [(-1, "Subtract offset · below surface"), (1, "Add offset · above surface")])
        if sign is None:
            return
        offset = simpledialog.askfloat(title, "Vertical offset (positive, in elevation units):", parent=app, minvalue=0)
        if offset is None:
            return
        if not np.isfinite(offset) or offset <= 0:
            raise ValueError("Enter a positive, finite offset.")
        if len(paths) == 1:
            dest = filedialog.asksaveasfilename(parent=app, title=title, defaultextension=".bln",
                                                initialfile=Path(paths[0]).stem + ".bln",
                                                filetypes=[("NoData Polygon", "*.bln")])
        else:
            dest = filedialog.askdirectory(parent=app, title="Select a parent folder for the NoData Polygons")
        if not dest:
            return
        result = write_envelopes(paths, mappings, sign * offset, dest)
    except (ValueError, OSError) as exc:
        messagebox.showerror(title, str(exc), parent=app)
        return
    messagebox.showinfo(title, f"Saved {len(paths)} NoData Polygon file(s).\n\n{result}", parent=app)


def approve_clip(app, section, options, palette, value_range=None, spans=None):
    fig = Figure(figsize=(8, 4.5), layout="constrained")
    # Show the full clipped domain even if the working view hides its contours.
    preview_options = dict(options, xmin="", xmax="", ymin="", ymax="")
    if not preview_options["lines"]:
        preview_options["filled"] = True
    draw(fig, section, preview_options, palette, value_range=value_range, spans=spans)
    return approve_figure(app, fig, f"Assign NoData · {section.name}", "Apply cut")


def approve_figure(app, fig, title, action):
    dlg = tk.Toplevel(app)
    dlg.title(title)
    dlg.transient(app)
    approved = False

    def apply():
        nonlocal approved
        approved = True
        dlg.destroy()

    actions = ttk.Frame(dlg, padding=8)
    actions.pack(side="bottom", fill="x")
    ttk.Button(actions, text=action, command=apply).pack(side="right")
    ttk.Button(actions, text="Discard", command=dlg.destroy).pack(side="right", padx=6)
    canvas = FigureCanvasTkAgg(fig, dlg)
    canvas.get_tk_widget().pack(fill="both", expand=True)
    canvas.draw()
    dlg.bind("<Escape>", lambda _: dlg.destroy())
    dlg.grab_set()
    app.wait_window(dlg)
    return approved


def assign_nodata(app):
    from .cut_dialog import CutDialog
    if not any(l.kind=="grid" for m in app.project.models for l in m.layers):
        messagebox.showinfo("Assign NoData","No grid layers are available in this project.",parent=app)
        return
    if app.flush():
        CutDialog(app)
