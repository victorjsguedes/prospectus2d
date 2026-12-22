"""Choose ordered input products, grid layers and output geometry."""
from math import ceil
import tkinter as tk
from tkinter import messagebox, ttk
from . import themed_dialog as simpledialog

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from .dados import number
from .layers import grids
from .merge import geometry, merge, output_axes, OVERLAP, RESAMPLING
from .model_tools import names, ready


def merge_dialog(app):
    if not ready(app, "Merge products"):
        return
    if not any(grids(m) for m in app.project.models):
        messagebox.showinfo("Merge products", "Enable at least one grid layer.", parent=app)
        return
    MergeDialog(app, "Merge products")


class MergeDialog(simpledialog.Dialog):
    def body(self, parent):
        self.models = self.parent.project.models
        self.labels = names(self.parent)
        self.available = [i for i, m in enumerate(self.models) if grids(m)]
        self.inputs = []
        left = ttk.Frame(parent, padding=8)
        left.grid(row=0, column=0, sticky="n")
        right = ttk.Frame(parent, padding=8)
        right.grid(row=0, column=1, sticky="n")
        ttk.Label(left, text="Input products", style="Bold.TLabel").pack(anchor="w")
        self.product = ttk.Combobox(left, width=40, state="readonly",
                                    values=[self.labels[i] for i in self.available])
        self.product.pack(fill="x")
        active = self.parent.project.active
        self.product.current(self.available.index(active) if active in self.available else 0)
        self.product.bind("<<ComboboxSelected>>", self.layers)
        self.layer = ttk.Combobox(left, state="readonly")
        self.add_button = ttk.Button(left, text="Add", command=self.add)
        self.add_button.pack(anchor="e", pady=4)
        self.layers()
        panel = ttk.Frame(left)
        panel.pack(fill="x")
        self.listing = tk.Listbox(panel, height=6, exportselection=False)
        scroll = ttk.Scrollbar(panel, command=self.listing.yview)
        scroll.pack(side="right", fill="y")
        self.listing.configure(yscrollcommand=scroll.set)
        self.listing.pack(fill="x", expand=True)
        self.listing.bind("<<ListboxSelect>>", self.preview)
        buttons = ttk.Frame(left)
        buttons.pack(pady=3)
        for title, step in (("Move up", -1), ("Move down", 1), ("Remove", 0)):
            ttk.Button(buttons, text=title, command=lambda d=step: self.move(d)).pack(side="left")
        fig = Figure(figsize=(3.7, 2.3), dpi=88, layout="constrained")
        self.ax = fig.add_subplot()
        self.canvas = FigureCanvasTkAgg(fig, left)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.method = self.combo(right, "Resampling", RESAMPLING)
        self.overlap = self.combo(right, "Overlap", OVERLAP)
        self.copy = self.combo(right, "Output geometry", ["Input extents"])
        self.copy.bind("<<ComboboxSelected>>", self.reset)
        self.mode = self.combo(right, "Grid density", ["Spacing", "Node count"])
        self.mode.bind("<<ComboboxSelected>>", self.reset)
        table = ttk.Frame(right)
        table.pack(fill="x", pady=8)
        self.fields = []
        for col, label in enumerate(("Axis", "Minimum", "Maximum", "Density")):
            ttk.Label(table, text=label).grid(row=0, column=col)
        for row, axis in enumerate("XY", 1):
            ttk.Label(table, text=axis).grid(row=row, column=0)
            entries = []
            for col in range(1, 4):
                entry = ttk.Entry(table, width=12)
                entry.grid(row=row, column=col, pady=2)
                entry.bind("<KeyRelease>", self.preview)
                entries.append(entry)
            self.fields.append(entries)
        ttk.Button(right, text="Reset to input extents", command=self.auto).pack(anchor="w")
        self.info = ttk.Label(right, wraplength=320)
        self.info.pack(anchor="w", pady=6)
        ttk.Label(right, text="Use a common coordinate system and units. NoData is ignored where another grid has a value.",
                  wraplength=320, style="Muted.TLabel").pack(anchor="w")
        ttk.Label(right, text="Result product name").pack(anchor="w", pady=(12, 0))
        self.name = ttk.Entry(right)
        self.name.pack(fill="x")
        self.name.insert(0, "Merged product")
        self.add()
        return self.product

    def combo(self, parent, text, choices):
        ttk.Label(parent, text=text).pack(anchor="w", pady=(5, 0))
        box = ttk.Combobox(parent, values=choices, state="readonly", width=38)
        box.pack(fill="x")
        box.current(0)
        return box

    def layers(self, event=None):
        model = self.models[self.available[self.product.current()]]
        visible = grids(model)
        self.layer.configure(values=[f"{i} · {l.name}" for i, l in enumerate(visible, 1)])
        self.layer.current(0)
        if len(visible)>1:
            self.layer.pack(before=self.add_button, fill="x")
        else:
            self.layer.pack_forget()

    def add(self):
        index = self.available[self.product.current()]
        layer = grids(self.models[index])[self.layer.current()]
        if any(i == index for i, _ in self.inputs):
            messagebox.showinfo("Merge products", "Remove the existing input before changing its grid.", parent=self)
            return
        self.inputs.append((index, layer))
        self.refresh(len(self.inputs)-1)
        for row, i in enumerate(self.available):
            if all(i != j for j, _ in self.inputs):
                self.product.current(row)
                self.layers()
                break

    def move(self, step):
        if not self.listing.curselection():
            return
        row = self.listing.curselection()[0]
        dest = row+step
        if 0 <= dest < len(self.inputs):
            item = self.inputs.pop(row)
            if step:
                self.inputs.insert(dest, item)
            self.refresh(min(dest, len(self.inputs)-1))

    def refresh(self, row):
        self.listing.delete(0, "end")
        labels = [f"{self.labels[i]} › {l.name}" for i, l in self.inputs]
        for label in labels:
            self.listing.insert("end", label)
        if row >= 0:
            self.listing.selection_set(row)
            self.listing.see(row)
        self.copy.configure(values=["Input extents"]+["Copy · "+label for label in labels])
        self.sections = [layer.grid(self.models[i]) for i, layer in self.inputs]
        self.auto()

    def auto(self):
        self.copy.current(0)
        self.reset()

    def reset(self, event=None):
        if not self.inputs:
            self.preview()
            return
        index = self.copy.current()
        sources = self.sections[index-1:index] if index else self.sections
        for axis, fields, (low, high, step) in zip("xy", self.fields, geometry(sources)):
            count = len(getattr(sources[0], axis)) if index else ceil(round((high-low)/step, 10))+1
            for entry, value in zip(fields, (low, high, step if self.mode.current()==0 else count)):
                entry.configure(state="normal")
                entry.delete(0, "end")
                entry.insert(0, str(value))
                if index:
                    entry.configure(state="readonly")
        self.preview()

    def axes(self):
        index = self.copy.current()
        if index:
            grid = self.sections[index-1]
            return grid.x.copy(), grid.y.copy()
        values = [[number(e.get()) for e in row] for row in self.fields]
        return output_axes([v[:2] for v in values], [v[2] for v in values], self.mode.current()==0)

    def preview(self, event=None):
        self.ax.clear()
        self.ax.ticklabel_format(useOffset=False)
        self.ax.tick_params(labelsize=7)
        self.info.configure(text="")
        if self.inputs:
            try:
                x, y = self.axes()
                self.info.configure(text=f"{len(x)} × {len(y)} nodes   ·   ΔX {x[1]-x[0]:.7g}   ΔY {y[1]-y[0]:.7g}")
                self.ax.add_patch(Rectangle((x[0],y[0]), x[-1]-x[0], y[-1]-y[0], color="#e0ebee"))
            except (ValueError, OverflowError) as exc:
                self.info.configure(text=str(exc))
            for i, grid in enumerate(self.sections):
                color = "#bc5427" if i in self.listing.curselection() else "#34464c"
                self.ax.add_patch(Rectangle((grid.x[0],grid.y[0]),grid.x[-1]-grid.x[0],grid.y[-1]-grid.y[0],
                                            fill=False, edgecolor=color, linewidth=1.5))
            self.ax.autoscale_view()
        self.canvas.draw_idle()

    def validate(self):
        try:
            if not self.inputs:
                raise ValueError("Add at least one input grid.")
            codes = {self.models[i].settings.get("epsg","").strip().upper().removeprefix("EPSG:") for i,_ in self.inputs}
            codes.discard("")
            if len(codes)>1:
                raise ValueError("Input maps have different EPSG codes. Use a common coordinate system.")
            self.epsg = next(iter(codes), "")
            self.output = merge(self.sections, *self.axes(), self.method.get(), self.overlap.get(), self.name.get())
            if self.epsg:
                from . import satellite
                satellite.validate(self.epsg, satellite.grid_bounds(self.output))
        except (ValueError, OverflowError) as exc:
            messagebox.showerror("Merge products", str(exc), parent=self)
            return False
        return True

    def apply(self):
        if self.parent.add_sections([self.output], epsg=self.epsg):
            messagebox.showinfo("Merge products", f"Added {self.output.name} to the project.", parent=self.parent)
