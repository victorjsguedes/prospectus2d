"""Stage, wetted bed area and storage for a project elevation map."""
from decimal import Decimal, InvalidOperation
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from . import themed_dialog as simpledialog

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .appearance import COPPER, TEAL
from .exportacao import export
from .model_tools import names
from .profile_exchange import write_tables
from .volume import grid_metrics


HEADERS = ("Stage", "Surface area below contour", "Volume below contour")


def contour_levels(minimum, maximum, increment, extras):
    def decimal(text):
        try:
            value = Decimal(text.strip())
        except InvalidOperation:
            raise ValueError("Enter numeric contour values. Use a decimal point.") from None
        if not value.is_finite() or not np.isfinite(float(value)):
            raise ValueError("Enter finite contour values.")
        return value

    lo, hi, step = map(decimal, (minimum, maximum, increment))
    if step <= 0 or hi < lo:
        raise ValueError("Use a positive increment and a maximum at or above the minimum.")
    if hi-lo >= step * 10000:
        raise ValueError("Choose an increment that produces at most 10000 stages.")
    levels = {lo + i*step for i in range(int((hi-lo)/step)+1)}
    levels.add(hi)
    if extras.strip():
        levels.update(decimal(token) for token in extras.split(","))
    if len(levels) > 10000:
        raise ValueError("Choose at most 10000 stages.")
    result = np.array([float(level) for level in sorted(levels)])
    if np.any(np.diff(result) <= 0):
        raise ValueError("Some stages are too close to distinguish at this precision.")
    return result


def stage_result(bed, x, y, stage):
    metrics = grid_metrics(stage-bed, x, y)
    return stage, metrics[4], metrics[0]


def stage_dialog(app):
    ids = app.project.indices_of_kind("map")
    if not ids:
        messagebox.showinfo("Stage-volume curve", "Add an elevation map first.", parent=app)
        return
    StageDialog(app, "Calculate stage-volume curve")


class StageDialog(simpledialog.Dialog):
    def body(self, parent):
        project = self.parent.project
        ids = project.indices_of_kind("map")
        labels = names(self.parent)
        self.maps = [project.models[i].section for i in ids]
        ttk.Label(parent, text="Elevation map").grid(row=0, column=0, sticky="w")
        self.map_box = ttk.Combobox(parent, values=[labels[i] for i in ids], width=40, state="readonly")
        self.map_box.grid(row=0, column=1, sticky="ew")
        self.map_box.current(ids.index(project.active) if project.active in ids else 0)
        from .grid_picker import GridPicker
        self.picker=GridPicker(parent,[project.models[i] for i in ids],self.map_box)
        self.picker.grid(row=1,column=1)
        self.picker.refresh()
        self.entries = []
        for row, title in enumerate(("Minimum contour", "Maximum contour", "Increment",
                                     "Extra contours (optional)"), 2):
            ttk.Label(parent, text=title).grid(row=row, column=0, sticky="w", pady=3)
            entry = ttk.Entry(parent)
            entry.grid(row=row, column=1, sticky="ew")
            self.entries.append(entry)
        ttk.Label(parent, text="Separate extra contours with commas, e.g. 327.25,327.5.").grid(
            row=6, columnspan=2, sticky="w")
        self.picker.on_change=self.defaults
        self.defaults()
        return self.map_box

    def defaults(self, _=None):
        if not self.picker.items:
            return
        z = self.picker.section().z
        for entry, value in zip(self.entries, (z.min(), z.max(), 1)):
            entry.delete(0, "end")
            entry.insert(0, str(value))

    def validate(self):
        try:
            self.surface=self.picker.section()
            self.levels = contour_levels(*(entry.get() for entry in self.entries))
        except ValueError as exc:
            messagebox.showerror("Stage-volume curve", str(exc), parent=self)
            return False
        return True

    def apply(self):
        CurveReport(self.parent, self.surface, self.levels)


def curve_figure(name, rows):
    stage, area, volume = np.asarray(rows).T
    fig = Figure(figsize=(6, 4.5), layout="constrained")
    left = fig.add_subplot()
    right = left.twinx()
    for axis, values, label, color in ((left, volume, "Stored volume (cubic units)", TEAL),
                                      (right, area, "Sloping area (square units)", COPPER)):
        axis.plot(stage, values, color=color, marker="." if len(stage) < 100 else None)
        axis.set_ylabel(label, color=color)
        axis.tick_params(axis="y", labelcolor=color)
        axis.ticklabel_format(axis="y", style="plain", useOffset=False)
    left.set_title(name, parse_math=False)
    left.set_xlabel("Stage (elevation)")
    left.grid(alpha=.2)
    return fig


class CurveReport(tk.Toplevel):
    def __init__(self, app, section, levels):
        super().__init__(app)
        self.title(f"Stage-volume curve · {section.name}")
        self.section = section
        self.rows = []
        self.levels = levels
        self.bed = section.z.astype(float).filled(np.nan)
        self.pool = app.pool
        bar = ttk.Frame(self, padding=6)
        bar.pack(side="bottom", fill="x")
        self.status = ttk.Label(bar)
        self.status.pack(side="left")
        self.buttons = []
        for label, table in (("Export table…", True), ("Export curve…", False)):
            button = ttk.Button(bar, text=label, command=lambda t=table: self.save(t), state="disabled")
            button.pack(side="right", padx=4)
            self.buttons.append(button)
        panes = ttk.Panedwindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True)
        panel = ttk.Frame(panes)
        panes.add(panel, weight=2)
        self.plot = ttk.Frame(panes)
        panes.add(self.plot, weight=3)
        self.table = ttk.Treeview(panel, columns=HEADERS, show="headings")
        for col, width in zip(HEADERS, (75, 165, 145)):
            self.table.heading(col, text=col)
            self.table.column(col, width=width, anchor="e")
        scroll = ttk.Scrollbar(panel, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.geometry(f"{min(1100,self.winfo_screenwidth()-60)}x{min(570,self.winfo_screenheight()-100)}")
        self.next_stage()

    def next_stage(self):
        i = len(self.rows)
        if i == len(self.levels):
            self.fig = curve_figure(self.section.name, self.rows)
            self.canvas = FigureCanvasTkAgg(self.fig, self.plot)
            self.canvas.get_tk_widget().pack(fill="both", expand=True)
            self.canvas.draw_idle()
            self.status.configure(text="Area follows the submerged bed slope.")
            for button in self.buttons:
                button.state(["!disabled"])
            return
        self.status.configure(text=f"Calculating stage {i+1} of {len(self.levels)}…")
        self.future = self.pool.submit(stage_result, self.bed, self.section.x, self.section.y, self.levels[i])
        self.after(20, self.collect)

    def collect(self):
        if not self.future.done():
            self.after(20, self.collect)
            return
        try:
            row = self.future.result()
        except Exception as exc:
            messagebox.showerror("Stage-volume curve", str(exc), parent=self)
            self.destroy()
            return
        self.rows.append(row)
        self.table.insert("", "end", values=(str(row[0]), f"{row[1]:.8f}", f"{row[2]:.8f}"))
        self.next_stage()

    def save(self, table):
        types = ([("CSV", "*.csv"), ("Text (tab-delimited)", "*.txt"), ("Excel", "*.xlsx")]
                 if table else [("PNG", "*.png"), ("JPEG", "*.jpg *.jpeg"), ("PDF", "*.pdf")])
        file = filedialog.asksaveasfilename(parent=self, filetypes=types,
                                           defaultextension=".csv" if table else ".png")
        if not file:
            return
        suffix = Path(file).suffix.lower()
        try:
            if table and suffix in (".csv", ".txt", ".xlsx"):
                write_tables(file, [(self.section.name, np.asarray(self.rows))], HEADERS)
            elif not table and suffix in (".png", ".jpg", ".jpeg", ".pdf"):
                export(self.fig, file, "jpeg" if suffix in (".jpg", ".jpeg") else suffix[1:], 180)
            else:
                raise ValueError("Choose one of the listed file formats.")
        except (ValueError, OSError, RuntimeError) as exc:
            messagebox.showerror("Export", str(exc), parent=self)
            return
        messagebox.showinfo("Export complete", f"Saved to\n{file}", parent=self)

