"""Draw straight sampling profiles and export their values and plots."""
from dataclasses import dataclass, replace
from math import hypot
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from . import themed_dialog as simpledialog

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.colors import to_hex
from matplotlib.transforms import Bbox
from matplotlib.lines import Line2D
from matplotlib.text import Annotation

from .dados import number
from .dialogos import choose_action
from .layers import grids, Layer
from .product_actions import empty
from .digitize import sample_values
from .exportacao import export
from .layer_render import render_product
from .preleitura import read_rows, split
from .profile_exchange import write_tables
from .ruler import Ruler


@dataclass
class Profile:
    name: str
    orientation: str
    distance: np.ndarray
    x: np.ndarray
    y: np.ndarray
    values: np.ndarray

    def table(self, kind, ylabel, prop):
        if self.orientation == "Vertical":
            return (ylabel, prop), np.column_stack((self.y, self.values))
        if kind == "map":
            return ("Distance", "X", "Y", prop), np.column_stack((self.distance, self.x, self.y, self.values))
        return ("Distance", ylabel, prop), np.column_stack((self.distance, self.y, self.values))

    def plot_coordinates(self):
        return (self.values, self.y) if self.orientation == "Vertical" else (self.distance, self.values)


def extract(section, start, end, name, spacing, orientation):
    length = hypot(end[0]-start[0], end[1]-start[1])
    if not np.isfinite(spacing) or spacing <= 0 or not np.isfinite(length) or length == 0:
        raise ValueError("Choose two distinct endpoints and a positive, finite sample spacing.")
    if length/spacing > 1_000_000:
        raise ValueError("Choose a larger spacing (at most one million intervals per profile).")
    distances = spacing * np.arange(int(np.floor(length/spacing))+1)
    if len(distances) > 1 and np.isclose(distances[-1], length, rtol=1e-13, atol=0):
        distances[-1] = length
    else:
        distances = np.append(distances, length)
    t = distances / length
    x, y = (a+(b-a)*t for a, b in zip(start, end))
    x[-1], y[-1] = end
    values = sample_values(section, x, y)
    return Profile(name, orientation, distances, x, y, values)


def profile_rows(path):
    if Path(path).suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            for index, row in enumerate(workbook.active.values, 1):
                yield index, ["" if v is None else str(v).strip() for v in row]
        finally:
            workbook.close()
        return
    delimiter = None
    for index, line in read_rows(path):
        if delimiter is None:
            delimiter = next((sep for sep in ("\t", ";", ",") if sep in line), " ")
            if delimiter == " ":
                line = re.sub(r"(?i)^\s*profile\s+id\b", '"Profile ID"', line)
        yield index, [v.strip() for v in split(line, delimiter)]


def load_profiles(section, path):
    columns = ["profile id", "x0", "y0", "x1", "y1", "sampling", "orientation"]
    profiles, names = [], set()
    header = None
    for index, row in profile_rows(path):
        if not any(row):
            continue
        if header is None:
            header = [v.casefold() for v in row]
            while header and not header[-1]:
                header.pop()
            if header not in (columns, columns[:-1]):
                raise ValueError("Expected columns: Profile ID, X0, Y0, X1, Y1, Sampling, Orientation.")
            continue
        try:
            if any(row[len(header):]) or len(row) < 6:
                raise ValueError("Check the number of columns.")
            name = row[0]
            if not name or name.casefold() in names:
                raise ValueError("Enter a unique, nonempty Profile ID.")
            x0, y0, x1, y1, spacing = map(number, row[1:6])
            orientation = "Horizontal"
            if section.kind == "section" and len(row) > 6 and row[6]:
                orientation = row[6].capitalize()
                if orientation not in ("Horizontal", "Vertical"):
                    raise ValueError("Orientation must be Horizontal, Vertical or blank.")
            profiles.append(extract(section, (x0,y0), (x1,y1), name, spacing, orientation))
            names.add(name.casefold())
        except ValueError as exc:
            raise ValueError(f"Row {index}: {exc}") from exc
    if not profiles:
        raise ValueError("The file contains no profile definitions.")
    return profiles


class ProfileSettings(simpledialog.Dialog):
    def __init__(self, app, section, profiles, spacing):
        self.section, self.profiles, self.spacing = section, profiles, spacing
        super().__init__(app, "Profile settings")

    def body(self, parent):
        entries = []
        for row, (label, default) in enumerate((("Profile ID", f"Profile {len(self.profiles)+1}"),
                                                ("Sample spacing", self.spacing))):
            ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=4)
            entry = ttk.Entry(parent)
            entry.insert(0, default)
            entry.grid(row=row, column=1, pady=4)
            entries.append(entry)
        self.name_entry, self.step = entries
        self.orientation = tk.StringVar(self, "Horizontal")
        if self.section.kind == "section":
            ttk.Label(parent, text="Profile orientation").grid(row=2, column=0, sticky="w", padx=4)
            ttk.Combobox(parent, textvariable=self.orientation, values=("Horizontal", "Vertical"),
                         state="readonly").grid(row=2, column=1)
        return self.name_entry

    def validate(self):
        try:
            name = self.name_entry.get().strip()
            if not name or any(p.name.casefold() == name.casefold() for p in self.profiles):
                raise ValueError("Enter a unique profile ID.")
            step = number(self.step.get())
            if step <= 0:
                raise ValueError("Sample spacing must be positive.")
            self.result = (name, step, self.orientation.get())
        except ValueError as exc:
            messagebox.showerror("Profile settings", str(exc), parent=self)
            return False
        return True


def trace_artists(ax, profile):
    x, y = profile.x[[0,-1]], profile.y[[0,-1]]
    line = Line2D(x, y, color="#902c19", marker="o", markersize=4, linewidth=1.5, transform=ax.transData)
    label = Annotation(profile.name, (x[0], y[0]), xycoords=ax.transData, xytext=(3, 4),
                       textcoords="offset points", parse_math=False,
                       bbox=dict(facecolor="white", edgecolor="#902c19", pad=1))
    return line, label


class ProfileTool(Ruler):
    def activate(self, model):
        super().activate(model)
        self.profiles = []
        grid=grids(model)[0].grid(model)
        self.spacing = str(float(min(np.median(np.diff(grid.x)), np.median(np.diff(grid.y)))))
        self.enter = self.app.bind("<Return>", self.finish, add="+")
        self.app.status.set("Extract profiles · Click each start and end. Enter opens the report. Esc cancels.")

    def stop(self, event=None):
        if self.model is not None:
            self.app.unbind("<Return>", self.enter)
            self.profiles.clear()
        super().stop(event)

    def click(self, event):
        point = self.point(event)
        if event.button != 1 or point is None:
            return
        if self.start is None:
            super().click(event)
            return
        if point == self.start:
            return
        self.end = point
        self.fixed = True
        self.update_overlay()
        section = self.model.section
        choice = ProfileSettings(self.app, section, self.profiles, self.spacing).result
        if choice:
            name, step, orientation = choice
            try:
                self.profiles.append(extract(section, self.start, point, name, step, orientation))
                self.spacing = str(step)
            except ValueError as exc:
                messagebox.showerror("Extract profiles", str(exc), parent=self.app)
        self.start = self.end = None
        self.fixed = False
        self.app.canvas.get_tk_widget().focus_set()
        self.app.canvas.draw_idle()

    def paint(self):
        ax = self.app.fig.axes[0]
        for profile in self.profiles:
            for artist in trace_artists(ax, profile):
                artist.axes = ax
                artist.set_figure(ax.figure)
                artist.set_clip_path(ax.patch)
                ax.draw_artist(artist)
        super().paint()

    def finish(self, event=None):
        if self.start is not None or not self.profiles:
            self.app.status.set("Finish a profile with a second click before pressing Enter.")
            return "break"
        ProfileReport(self.app, self.model, list(self.profiles))
        self.stop()
        return "break"


def profile_figure(project, model, profiles):
    section = model.section
    options = project.options(model)
    prop = options["bar_label"].strip() or section.property
    overview_height = 5.5 if section.kind == "map" else 3.3
    heights = [overview_height] + [2.4] * len(profiles)
    fig = Figure(figsize=(8, sum(heights)), dpi=80, layout="constrained")
    axes = fig.subplots(len(heights), 1, height_ratios=heights)

    def align_with_product(ax, renderer):
        # Use the aspect-adjusted product rectangle at the current figure size.
        product = axes[0].get_position()
        row = ax.get_position(original=True)
        return Bbox.from_extents(product.x0, row.y0, product.x1, row.y1)
    render_product(fig, model, options, project.palette(model)[0], ax=axes[0],
         value_range=project.layer_range(model,options), spans=project.spatial_spans(options, model), anchor_bar=True)
    axes[0].set_title(section.name, parse_math=False)
    for profile, ax in zip(profiles, axes[1:]):
        line, label = trace_artists(axes[0], profile)
        axes[0].add_line(line)
        axes[0].add_artist(label)
        ax.set_axes_locator(align_with_product)
        visible=grids(model)
        for layer in visible:
            values=sample_values(layer.grid(model),profile.x,profile.y)
            ax.plot(*replace(profile,values=values).plot_coordinates(),marker=".",markersize=3,label=layer.name)
        if len(visible)>1:
            ax.legend()
        ax.set_title(profile.name, parse_math=False)
        if profile.orientation == "Vertical":
            ax.set(xlabel=prop, ylabel=options["ylabel"])
        else:
            ax.set(xlabel="Distance", ylabel=prop)
        ax.grid(alpha=.2)
    return fig


def separate_profiles(parent, profiles, kind, ylabel, prop, fmt):
    parent = Path(parent)
    with TemporaryDirectory(dir=parent) as temp:
        stage = Path(temp)/"Profiles"
        stage.mkdir()
        for i, profile in enumerate(profiles, 1):
            stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", profile.name)[:90].rstrip(" .")
            path = stage / f"{i:03d} - {stem}.{fmt}"
            headers, data = profile.table(kind, ylabel, prop)
            if fmt == "dxf":
                import ezdxf
                doc = ezdxf.new("R2010")
                doc.units = 0
                space = doc.modelspace()
                coords = (np.column_stack((profile.x, profile.y, profile.values)) if kind == "map"
                          else np.column_stack(profile.plot_coordinates()))
                valid = np.flatnonzero(np.isfinite(profile.values))
                for run in np.split(valid, np.flatnonzero(np.diff(valid) != 1)+1):
                    if len(run) == 1:
                        space.add_point(coords[run[0]])
                    elif len(run) > 1:
                        if kind == "map":
                            space.add_polyline3d(coords[run])
                        else:
                            space.add_lwpolyline(coords[run])
                doc.saveas(path)
            else:
                write_tables(path, [(profile.name, data)], headers)
        dest = parent / "Profiles"
        count = 1
        while dest.exists():
            count += 1
            dest = parent / f"Profiles ({count})"
        stage.rename(dest)
    return dest


class ProfileReport(tk.Toplevel):
    def __init__(self, app, model, profiles):
        super().__init__(app)
        self.title("Extracted profiles")
        visible=grids(model)
        self.profile_names = [p.name for p in profiles]
        self.grid_names = [l.name for l in visible]
        self.profiles=[replace(p,name=p.name if len(visible)==1 else f"{p.name} - {i+1} {l.name}",
                               values=sample_values(l.grid(model),p.x,p.y))
                       for p in profiles for i,l in enumerate(visible)]
        self.kind = model.section.kind
        options = app.project.options(model)
        self.ylabel = options["ylabel"]
        self.prop = options["bar_label"].strip() or model.section.property
        self.fig = profile_figure(app.project, model, profiles)
        actions = ttk.Frame(self, padding=6)
        actions.pack(side="bottom", fill="x")
        ttk.Button(actions, text="Turn profiles into products…", command=self.turn_into_products).pack(side="left")
        ttk.Button(actions, text="Export figure…", command=self.save_figure).pack(side="right")
        ttk.Button(actions, text="Export profiles…", command=self.save_profiles).pack(side="right", padx=4)
        view = tk.Canvas(self, highlightthickness=0)
        bar = ttk.Scrollbar(self, command=view.yview)
        bar.pack(side="right", fill="y")
        view.configure(yscrollcommand=bar.set)
        view.pack(fill="both", expand=True)
        self.canvas = FigureCanvasTkAgg(self.fig, view)
        item = view.create_window(0, 0, window=self.canvas.get_tk_widget(), anchor="nw")
        height = round(self.fig.bbox.height)
        def resize(event):
            h = max(event.height, height)
            view.itemconfigure(item, width=event.width, height=h)
            view.configure(scrollregion=(0,0,event.width,h))
        view.bind("<Configure>", resize)
        self.geometry(f"{min(920,self.winfo_screenwidth()-80)}x{min(height+65,self.winfo_screenheight()-100)}")
        self.canvas.draw_idle()

    def turn_into_products(self):
        app = self.master
        count = len(self.grid_names)
        if not count:
            return
        models = []
        for i, name in enumerate(self.profile_names):
            model = empty(name, "section")
            curves = self.profiles[i*count:(i+1)*count]
            if curves[0].orientation == "Vertical":
                model.settings.update(xlabel=self.prop, ylabel=self.ylabel)
            else:
                model.settings.update(xlabel="Distance", ylabel=self.prop)
            for j, (grid, curve) in enumerate(zip(self.grid_names, curves)):
                model.layers.append(Layer("polyline", grid, style={"line":to_hex(f"C{j%10}")},
                                          arrays={"points":np.column_stack(curve.plot_coordinates())}))
            models.append(model)
        if app.add_models(models):
            messagebox.showinfo("Extract profiles", f"Added {len(models)} section(s).", parent=self)

    def save_figure(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".png",
                                            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg *.jpeg"), ("PDF", "*.pdf")])
        if not path:
            return
        fmt = Path(path).suffix.lower()[1:]
        try:
            if fmt not in ("png", "jpg", "jpeg", "pdf"):
                raise ValueError("Choose PNG, JPEG or PDF.")
            export(self.fig, path, "jpeg" if fmt=="jpg" else fmt, 150)
        except (OSError, ValueError, RuntimeError) as exc:
            messagebox.showerror("Export figure", str(exc), parent=self)
            return
        messagebox.showinfo("Export complete", f"Saved to\n{path}", parent=self)

    def save_profiles(self):
        mode = choose_action(self, "Export profiles", "Export profiles together or separately?",
                             (("book", "Together · Excel workbook"), ("files", "Separate files")))
        if not mode:
            return
        try:
            if mode == "book":
                dest = filedialog.asksaveasfilename(parent=self, filetypes=[("Excel workbook", "*.xlsx")],
                                                    defaultextension=".xlsx")
                if not dest:
                    return
                if Path(dest).suffix.lower() != ".xlsx":
                    raise ValueError("Choose an .xlsx workbook.")
                tables = []
                for p in self.profiles:
                    headers, data = p.table(self.kind, self.ylabel, self.prop)
                    tables.append((p.name, data, headers))
                write_tables(dest, tables, ())
            else:
                fmt = choose_action(self, "Separate files", "File format",
                                    [(f, f.upper()) for f in ("txt", "csv", "xlsx", "dxf")])
                if not fmt:
                    return
                folder = filedialog.askdirectory(parent=self, title="Choose a folder for the profile files")
                if not folder:
                    return
                dest = separate_profiles(folder, self.profiles, self.kind, self.ylabel, self.prop, fmt)
        except (ValueError, OSError, RuntimeError) as exc:
            messagebox.showerror("Export profiles", str(exc), parent=self)
            return
        messagebox.showinfo("Export complete", f"Saved to\n{dest}", parent=self)

