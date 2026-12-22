"""Integrate the difference between two surfaces on a map grid."""
from types import SimpleNamespace
import tkinter as tk
from tkinter import messagebox, ttk
from . import themed_dialog as simpledialog

import numpy as np

from .dados import Section, number
from .grid_math import aligned
from .model_tools import names


def weights(axis, order):
    steps = np.diff(axis)
    w = np.zeros(len(axis))
    if order == 1:
        w[:-1] += steps / 2
        w[1:] += steps / 2
        return w
    if not np.allclose(steps, steps.mean(), rtol=1e-7, atol=0):
        return None
    # Finish a partial panel with Simpson 1/3 (two intervals) or a trapezoid.
    stop = len(steps) - len(steps) % order
    coefficients = (1/3, 4/3, 1/3) if order == 2 else (3/8, 9/8, 9/8, 3/8)
    for j, coef in enumerate(coefficients):
        w[j:stop+j:order] += coef
    remainder = len(steps) - stop
    if remainder:
        w[stop:] += (.5, .5) if remainder == 1 else (1/3, 4/3, 1/3)
    return w * steps.mean()


def triangle_metrics(a, b, c, dx, dy):
    valid = np.isfinite(a) & np.isfinite(b) & np.isfinite(c)
    # Quadrature and prism volumes omit missing nodal contributions. Areas
    # describe only triangles whose three vertices define a surface.
    a, b, c = (np.where(np.isfinite(v), v, 0.) for v in (a, b, c))
    area = dx * dy / 2
    signed = (a + b + c) / 3
    lo = np.minimum(np.minimum(a, b), c)
    hi = np.maximum(np.maximum(a, b), c)
    mid = a + b + c - lo - hi
    positive = np.maximum(signed, 0.)
    fraction = (lo >= 0).astype(float)
    # A lone vertex on either side of zero cuts off a similar triangle.
    for lone_positive in (True, False):
        select = (lo < 0) & (hi > 0) & ((mid <= 0) if lone_positive else (mid > 0))
        vertex = hi[select] if lone_positive else lo[select]
        opposite = lo[select] if lone_positive else hi[select]
        share = (vertex / (vertex - mid[select])) * (vertex / (vertex - opposite))
        fraction[select] = share if lone_positive else 1 - share
        cap = share * vertex / 3
        positive[select] = cap if lone_positive else signed[select] - cap
    surface = area * np.sqrt(1 + ((b-a)/dx)**2 + ((c-a)/dy)**2)
    cut = valid * fraction
    fill = valid * (1 - fraction)
    return np.array([(positive * area).sum(), ((positive - signed) * area).sum(),
                     (cut * area).sum(), (fill * area).sum(), (cut * surface).sum(),
                     (fill * surface).sum(), (~valid * area).sum()])


def grid_metrics(h, x, y):
    metrics = np.zeros(7)
    dx = np.diff(x)[None, :]
    for first in range(0, len(y)-1, 128):
        strip = h[first:first+129]
        dy = np.diff(y[first:first+129])[:, None]
        sw, se = strip[:-1, :-1], strip[:-1, 1:]
        nw, ne = strip[1:, :-1], strip[1:, 1:]
        metrics += triangle_metrics(sw, se, nw, dx, dy)
        metrics += triangle_metrics(ne, nw, se, dx, dy)
    return metrics


def calculate_volume(upper, lower, master):
    if master.kind != "map":
        raise ValueError("Choose a map for the calculation grid.")
    maps = [s for s in (upper, lower) if isinstance(s, Section)]
    if any(s.kind != "map" for s in maps):
        raise ValueError("Choose maps for both surfaces.")
    # Include the exact intersecting boundary even when the grids are offset.
    axes = []
    for name in ("x", "y"):
        axis = getattr(master, name)
        inputs = [getattr(s, name) for s in maps] + [axis]
        low = max(v[0] for v in inputs)
        high = min(v[-1] for v in inputs)
        if low >= high:
            raise ValueError("The maps share no planar area.")
        axes.append(np.r_[low, axis[(axis > low) & (axis < high)], high])
    x, y = axes
    geometry = SimpleNamespace(x=x, y=y, z=np.broadcast_to(0., (len(y), len(x))))

    def surface(value):
        if isinstance(value, Section):
            return aligned(value, geometry)
        if not np.isfinite(value):
            raise ValueError("Enter a finite constant elevation.")
        return value

    h = surface(upper) - surface(lower)
    if np.ndim(h) == 0:
        # Two constants use the reference map's valid footprint.
        h = np.where(np.isfinite(master.z.astype(float).filled(np.nan)), h, np.nan)
    if not np.any(np.isfinite(h)):
        raise ValueError("The surfaces have no overlapping valid nodes.")
    values = np.where(np.isfinite(h), h, 0.)
    totals = []
    for order in (1, 2, 3):
        wx, wy = weights(x, order), weights(y, order)
        totals.append(None if wx is None or wy is None else float(wy @ values @ wx))
    metrics = grid_metrics(h, x, y)
    cut, fill, cut_area, fill_area, cut_surface, fill_surface, missing = metrics
    return {"Trapezoidal rule": totals[0], "Simpson’s rule": totals[1], "Simpson’s 3/8 rule": totals[2],
            "Cut volume": cut, "Fill volume": fill, "Net volume (cut − fill)": cut-fill,
            "Cut planar area": cut_area, "Fill planar area": fill_area, "NoData planar area": missing,
            "Total planar area": (x[-1]-x[0])*(y[-1]-y[0]),
            "Cut surface area": cut_surface, "Fill surface area": fill_surface}


def volume_dialog(app):
    if not app.project.indices_of_kind("map"):
        messagebox.showinfo("Calculate volume", "Add a map to the project first.", parent=app)
        return
    VolumeDialog(app, "Calculate volume")


class VolumeDialog(simpledialog.Dialog):
    def body(self, parent):
        ids = self.parent.project.indices_of_kind("map")
        labels = names(self.parent)
        self.maps = {labels[i]: self.parent.project.models[i].section for i in ids}
        active = labels[self.parent.project.active]
        default = active if active in self.maps else next(iter(self.maps))
        from .grid_picker import GridPicker
        self.pickers=[]
        self.surfaces = []
        for row, (role, initial) in enumerate((("Upper surface", "Constant Z"), ("Lower surface", default))):
            ttk.Label(parent, text=role).grid(row=row*2, column=0, sticky="w")
            box = ttk.Combobox(parent, state="readonly", values=("Constant Z", *self.maps), width=36)
            box.grid(row=row*2, column=1, padx=4, pady=3)
            box.set(initial)
            entry = ttk.Entry(parent, width=12)
            entry.insert(0, "1" if row == 0 else "0")
            entry.grid(row=row*2, column=2)
            box.bind("<<ComboboxSelected>>", self.update_choices)
            picker=GridPicker(parent,[None]+[self.parent.project.models[i] for i in ids],box)
            picker.grid(row=row*2+1,column=1,sticky="ew")
            picker.refresh()
            self.pickers.append(picker)
            self.surfaces.append((box, entry))
        ttk.Label(parent, text="Master grid (XY)").grid(row=4, column=0, sticky="w")
        self.master_grid = ttk.Combobox(parent, state="readonly", width=36)
        self.master_grid.grid(row=4, column=1, padx=4)
        self.master_grid.set(default)
        ttk.Label(parent, text="Use maps in the same XY coordinate system and elevation units.").grid(
            row=5, columnspan=3, sticky="w", pady=6)
        self.update_choices()
        return self.surfaces[0][0]

    def update_choices(self, _=None):
        choices=[]
        for i,(box,entry) in enumerate(self.surfaces):
            constant=box.get()=="Constant Z"
            entry.configure(state="normal" if constant else "disabled")
            if not constant:
                choices.append(("Upper · " if i==0 else "Lower · ")+box.get())
        choices=choices or list(self.maps)
        self.master_grid.configure(values=choices,state="readonly" if len(choices)>1 else "disabled")
        if self.master_grid.get() not in choices:
            self.master_grid.set(choices[0])

    def validate(self):
        try:
            surfaces=[picker.section() if box.get() in self.maps else number(entry.get())
                      for picker,(box,entry) in zip(self.pickers,self.surfaces)]
            choice=self.master_grid.get()
            if choice in self.maps:
                from .layers import grids
                index=list(self.maps).index(choice)
                model=self.parent.project.models[self.parent.project.indices_of_kind("map")[index]]
                visible=grids(model)
                if not visible:
                    raise ValueError("The master map needs a visible grid.")
                master=visible[0].grid(model)
            else:
                master=surfaces[0 if choice.startswith("Upper · ") else 1]
            result = calculate_volume(*surfaces, master)
        except ValueError as exc:
            messagebox.showerror("Calculate volume", str(exc), parent=self)
            return False
        rows = ["Volume where the upper surface is above the lower (cut)",
                f"{result['Cut volume']:.8f}",
                "For a water level above a bed elevation map, this is the stored water volume.",
                "", "Cut surface area (sloping area where upper is above lower)",
                f"{result['Cut surface area']:.8f}",
                "For a level water surface, this is the submerged bed area.",
                f"Horizontal footprint of the same region (cut planar area): {result['Cut planar area']:.8f}",
                "", f"Where the lower surface is higher (fill): {result['Fill volume']:.8f}",
                f"Signed balance (cut minus fill): {result['Net volume (cut − fill)']:.8f}",
                "", "Surfaces used"]
        rows.extend(f"{role}: {v.name if isinstance(v, Section) else v}"
                    for role, v in zip(("Upper", "Lower"), surfaces))
        rows += [f"Master grid: {master.name} ({len(master.x)} × {len(master.y)} nodes)",
                 "", "Areas", "Planar = horizontal footprint. Surface = sloping area of the height difference."]
        for key in ("Cut planar area", "Fill planar area", "NoData planar area", "Total planar area",
                    "Cut surface area", "Fill surface area"):
            rows.append(f"{key}: {result[key]:.8f}")
        rows += ["", "Alternative estimates of signed volume (for comparison)"]
        for key in ("Trapezoidal rule", "Simpson’s rule", "Simpson’s 3/8 rule"):
            value = result[key]
            rows.append(f"{key}: " + ("Requires uniform spacing" if value is None else f"{value:.8f}"))
        rows += ["", "With coordinates and elevations in meters: volumes in m³ and areas in m²."]
        self.report = "\n".join(rows)
        return True

    def apply(self):
        window = tk.Toplevel(self.parent)
        window.title("Volume report")
        ttk.Button(window, text="Close", command=window.destroy).pack(side="bottom", pady=5)
        report = tk.Text(window, wrap="word", width=82, height=29, padx=10, pady=6)
        scroll = ttk.Scrollbar(window, command=report.yview)
        report.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        report.pack(fill="both", expand=True)
        report.insert("1.0", self.report)
        report.tag_add("primary", "2.0", "2.end")
        report.tag_add("primary", "6.0", "6.end")
        report.tag_configure("primary", font=("Segoe UI Semibold", 14))
        report.configure(state="disabled")

