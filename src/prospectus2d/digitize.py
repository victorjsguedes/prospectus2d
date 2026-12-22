"""Capture points in section-axis coordinates and export coordinate files."""
from pathlib import Path
import csv
import os
from tempfile import NamedTemporaryFile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from . import themed_dialog as simpledialog

import numpy as np
from matplotlib.lines import Line2D
from .cut_dialog import SIDES, CutDialog, closed_polygon
from .dialogos import choose_action
from .layers import Layer



def sample_values(section, x, y):
    """Sample XY pairs, retaining valid triangles beside a single NoData corner."""
    x, y = np.asarray(x), np.asarray(y)
    result = np.full(x.shape, np.nan)
    mask = np.ma.getmaskarray(section.z)
    for first in range(0, len(x), 65536):
        sl = slice(first, first+65536)
        sx, sy = x[sl], y[sl]
        ix = np.clip(section.x.searchsorted(sx, side="right")-1, 0, len(section.x)-2)
        iy = np.clip(section.y.searchsorted(sy, side="right")-1, 0, len(section.y)-2)
        u = (sx-section.x[ix])/(section.x[ix+1]-section.x[ix])
        v = (sy-section.y[iy])/(section.y[iy+1]-section.y[iy])
        inside = (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1)
        cols = ix[:, None] + [0,1,0,1]
        rows = iy[:, None] + [0,0,1,1]
        missing = mask[rows, cols]
        z = np.where(missing, 0, section.z.data[rows, cols])
        weights = np.column_stack(((1-u)*(1-v), u*(1-v), (1-u)*v, u*v))
        valid = inside & ~np.any(missing & (weights != 0), axis=1)
        values = result[sl]
        values[valid] = (weights[valid] * z[valid]).sum(axis=1)
        # Barycentric interpolation on the three surviving grid nodes.
        corners = np.array([[0,0,1], [1,0,1], [0,1,1], [1,1,1]])
        partial = inside & ~valid & (missing.sum(axis=1) == 1)
        for corner in range(4):
            ids = np.flatnonzero(partial & missing[:, corner])
            if ids.size:
                keep = np.arange(4) != corner
                coords = np.stack((u[ids], v[ids], np.ones(len(ids))))
                bary = np.linalg.solve(corners[keep].T, coords).T
                good = np.all(bary >= -1e-14, axis=1)
                values[ids[good]] = (bary[good] * z[ids[good]][:, keep]).sum(axis=1)
    return result


def sample_value(section, x, y):
    value = sample_values(section, [x], [y])[0]
    return float(value) if np.isfinite(value) else None


def save_points(path, points, mirrored_bounds=None, *, flag=1):
    """Write the entire file atomically. Return whether a BLN ring was closed."""
    path = Path(path)
    fmt = path.suffix.lower()
    if fmt not in (".txt", ".csv", ".xlsx", ".bln"):
        raise ValueError("Choose a .txt, .csv, .xlsx or .bln file.")
    if not points:
        raise ValueError("Click the product to add at least one point.")
    headers = ("X", "Y", "Z")[:len(points[0])]
    closed = False
    if fmt == ".bln":
        points = [point[:2] for point in points]
        if flag not in (0,1):
            raise ValueError("Invalid polygon flag.")
        closed = points[-1] != points[0]
        points = closed_polygon(points).tolist()
        if mirrored_bounds is not None:
            start, end = mirrored_bounds
            points = [(start + (end - x), y) for x, y in points]

    with NamedTemporaryFile(dir=path.parent, suffix=fmt, delete=False) as handle:
        temp = Path(handle.name)
    try:
        if fmt == ".xlsx":
            from openpyxl import Workbook
            workbook = Workbook(write_only=True)
            sheet = workbook.create_sheet("Coordinates")
            sheet.append(headers)
            for point in points:
                sheet.append(tuple("NaN" if isinstance(v,float) and np.isnan(v) else v for v in point))
            workbook.save(temp)
        else:
            with temp.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, delimiter="\t" if fmt == ".txt" else ",")
                writer.writerow((len(points), flag) if fmt == ".bln" else headers)
                writer.writerows(points)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return closed


class PointLayers(simpledialog.Dialog):
    def body(self,frame):
        self.choices = {}
        for minimum,kind in enumerate(("scatter","polyline","polygon"),1):
            var=tk.BooleanVar(self)
            self.choices[kind]=var
            ttk.Checkbutton(frame,text=kind.title(),variable=var,
                            state="normal" if len(self.parent.points)>=minimum else "disabled").pack(anchor="w")

    def validate(self):
        pad=self.parent
        chosen=[k for k,v in self.choices.items() if v.get()]
        if not chosen:
            messagebox.showinfo("Add as layer","Select at least one layer.",parent=self)
            return False
        model=pad.app.panel.model
        try:
            self.result=point_layers(pad.points,chosen)
        except ValueError as exc:
            messagebox.showerror("Add as layer",str(exc),parent=self)
            return False
        return True


def point_layers(points,chosen):
    data=np.asarray(points,dtype=float)
    layers=[]
    for kind in chosen:
        if len(data)<{"scatter":1,"polyline":2,"polygon":3}[kind]:
            raise ValueError("Not enough digitized points.")
        if kind=="polygon":
            coords=closed_polygon(data)
        elif kind=="scatter" and data.shape[1]>2 and np.isfinite(data[:,2]).any():
            coords=data.copy()
        else:
            coords=data[:,:2].copy()
        layers.append(Layer(kind,"Digitized "+kind,arrays={"points":coords}))
    return layers


class Digitize(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.section = app.section
        self.reverse = app.project.models[app.project.active].settings["reverse"]
        self.points = []
        self.dirty = False
        self.title(f"Digitize · {self.section.name}")
        self.transient(app)
        panel = ttk.Frame(self, padding=12)
        panel.pack(fill="both", expand=True)
        self.note = tk.StringVar(self)
        ttk.Label(panel, textvariable=self.note, wraplength=365).pack(fill="x", pady=(0, 8))
        body = ttk.Frame(panel)
        body.pack(fill="both", expand=True)
        self.table = ttk.Treeview(body, columns=("X", "Y", "Z"), show="headings", height=10)
        for key in ("X", "Y", "Z"):
            self.table.heading(key, text=f"Z · {self.section.property}" if key == "Z" else key)
            self.table.column(key, width=146)
        scroll = ttk.Scrollbar(body, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        footer = ttk.Frame(panel, padding=(0, 8, 0, 0))
        footer.pack(fill="x")
        ttk.Button(footer, text="Delete selected", command=self.delete).pack(side="left")
        ttk.Button(footer,text="Add as layer",command=self.add_layers).pack(side="left",padx=4)
        ttk.Button(footer,text="Assign NoData",command=self.assign).pack(side="left")
        ttk.Button(footer, text="Save as…", command=self.save).pack(side="right")
        self.table.bind("<Delete>", self.delete)
        self.bind("<Control-z>", self.undo)
        self.undo_binding = app.bind("<Control-z>", self.undo, add="+")
        self.click_event = app.canvas.mpl_connect("button_press_event", self.click)
        self.draw_event = app.canvas.mpl_connect("draw_event", self.draw)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.update_note()

    def active(self):
        app = self.app
        return (app.section is self.section and app.fig.axes and
                app.project.models[app.project.active].settings["reverse"] == self.reverse)

    def add_layers(self):
        if self.active() and self.app.flush():
            additions=PointLayers(self,"Add as layer").result
            if additions:
                self.app.add_layers(self.app.panel.model,additions)

    def assign(self):
        if not self.active() or not self.app.flush():
            return
        if not any(l.kind=="grid" for l in self.app.panel.model.layers):
            messagebox.showinfo("Assign NoData","This product has no grid layers.",parent=self)
            return
        try:
            polygon=closed_polygon(self.points)
        except ValueError as exc:
            messagebox.showerror("Assign NoData",str(exc),parent=self)
            return
        CutDialog(self.app,polygon,self)

    def update_note(self):
        note = ("Click the product to record X, Y and the product property. NoData has no Z value. Ctrl+Z removes the last point."
                if self.active() else "Capture paused. Return to the original product and orientation to resume.")
        if self.reverse:
            note += " NoData Polygon files use the original product coordinates."
        self.note.set(note)

    def click(self, event):
        if (not self.active() or event.button != 1 or event.inaxes is not self.app.fig.axes[0]
                or self.app.toolbar.mode or event.xdata is None or event.ydata is None):
            return
        point = (float(event.xdata), float(event.ydata))
        from .layers import grids
        model=self.app.project.models[self.app.project.active]
        visible=grids(model)
        point=(*point,sample_value(visible[0].grid(model),*point) if visible else float("nan"))
        self.points.append(point)
        item = self.table.insert("", "end", values=tuple("NoData" if value is None else value for value in point))
        self.table.see(item)
        self.dirty = True
        self.app.canvas.draw_idle()

    def draw(self, event):
        # Draw a transient overlay only on the interactive canvas.
        if event.canvas is not self.app.canvas or event.canvas.is_saving():
            return
        self.update_note()
        if self.active() and self.points:
            ax = self.app.fig.axes[0]
            xs, ys, _ = zip(*self.points)
            marker = Line2D(xs, ys, linestyle="none", marker="x",
                            color="red", markersize=5, transform=ax.transData)
            marker.set_figure(self.app.fig)
            marker.set_clip_path(ax.patch)
            marker.draw(event.renderer)

    def remove(self, items):
        for item in sorted(items, key=self.table.index, reverse=True):
            self.points.pop(self.table.index(item))
            self.table.delete(item)
        if items:
            self.dirty = True
            self.app.canvas.draw_idle()

    def delete(self, event=None):
        self.remove(self.table.selection())
        return "break"

    def undo(self, event=None):
        self.remove(self.table.get_children()[-1:])
        return "break"

    def save(self):
        if not self.points:
            messagebox.showinfo("Digitize", "Click the product to add a point before saving.", parent=self)
            return False
        path = filedialog.asksaveasfilename(parent=self, title="Save digitized points", defaultextension=".txt",
                                            filetypes=[("Text", "*.txt"), ("CSV", "*.csv"),
                                                       ("Excel workbook", "*.xlsx"), ("NoData Polygon", "*.bln")])
        if not path:
            return False
        try:
            flag=1
            if Path(path).suffix.lower()==".bln":
                closed_polygon(self.points)
                flag=choose_action(self,"NoData polygon","Which data should be retained?",list(enumerate(SIDES)))
                if flag is None:
                    return False
            closed = save_points(path, self.points, flag=flag)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Could not save points", str(exc), parent=self)
            return False
        self.dirty = False
        message = f"Points saved to\n{path}"
        if closed:
            message += "\n\nThe first vertex was repeated at the end of the NoData Polygon file to close the polygon."
        messagebox.showinfo("Points saved", message, parent=self)
        return True

    def close(self):
        if self.dirty and self.points:
            choice = messagebox.askyesnocancel("Digitize", "Save the digitized points before closing?", parent=self)
            if choice is None or (choice and not self.save()):
                return False
        self.app.canvas.mpl_disconnect(self.click_event)
        self.app.canvas.mpl_disconnect(self.draw_event)
        self.app.unbind("<Control-z>", self.undo_binding)
        self.app.digitizer = None
        self.app.update_tool_buttons()
        self.app.canvas.draw_idle()
        self.destroy()
        return True

