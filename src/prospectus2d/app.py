"""Prospectus2D — editor de seções 2D."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

from math import log10
from matplotlib.colors import LogNorm, Normalize
from matplotlib import colormaps
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from . import __version__
from .toolbar_art import toolbar_images
from .appearance import MenuStrip, show_help, BG, WHITE, INK, TEAL, configure_window
from . import layer_tools, model_tools, model_io, product_actions
from . import profile_dialogs, satellite
from .volume import volume_dialog
from .stage_curve import stage_dialog
from .grid_dialog import grid_dialog
from .merge_dialog import merge_dialog
from .mosaic import MosaicDialog
from .digitize import Digitize
from .ruler import Ruler
from .profiles import ProfileTool, load_profiles
from .level_editor import LevelEditor
from .dados import boundaries, levels_file, prepare, number, table, spacing_count
from .gridding import METHODS, suggested_geometry
from .grafico import DEFAULTS, product_defaults, palette_has_labels, palette_has_lines, layer_opacity, anchor_scale
from .dialogos import Preview, ExportDialog, RemoveModels, choose_action, tooltip
from .projeto import Project, batch_files, prepare_batch, read_project, save_project


BASE = Path(__file__).resolve().parent
SAMPLE = BASE / "examples"


from .layer_panel import Panel, share
from .layers import PRODUCT_KEYS, grids
from .layer_render import render_product


class ImportDialog(tk.Toplevel):
    def __init__(self, app, batch=None, kind="section"):
        super().__init__(app)
        self.app = app
        self.batch = batch
        self.title("Batch wizard" if batch else "Create product")
        self.transient(app)
        self.resizable(True, True)
        self.configure(bg=WHITE)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        frame = ttk.Frame(self, padding=10)
        frame.grid(sticky="nsew")
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, text=self.title(), style="Title.TLabel").grid(sticky="w")
        self.product_kind = tk.StringVar(self, kind)
        selection = ttk.Frame(frame)
        selection.grid(row=1, columnspan=3, sticky="w")
        self.product_name = tk.StringVar(self)
        self.append_mode = tk.BooleanVar(self)
        if not batch:
            name_row = ttk.Frame(selection)
            name_row.pack(anchor="w")
            ttk.Label(name_row, text="Product name").pack(side="left", padx=(0, 8))
            self.name_field = ttk.Entry(name_row, textvariable=self.product_name, width=36)
            self.name_field.pack(side="left")
        types = ttk.Frame(selection)
        types.pack(anchor="w")
        ttk.Label(types, text="Product type").pack(side="left", padx=(0, 12))
        for value in ("section", "map"):
            ttk.Radiobutton(types, text=value.title(), variable=self.product_kind, value=value,
                            state="disabled" if batch else "normal", command=self.refresh_kind).pack(side="left")
        self.vertical = tk.StringVar(self, "elevation")
        self.section_coordinates = ttk.Frame(selection)
        for coord in ("elevation", "depth"):
            ttk.Radiobutton(self.section_coordinates, text=f"Distance, {coord}, and property",
                            variable=self.vertical, value=coord, command=self.refresh_kind).pack(side="left")
        self.topo_heading = None
        self.epsg = tk.StringVar(self)
        self.crs_frame = ttk.Frame(types)
        ttk.Label(self.crs_frame, text="EPSG (optional)").pack(side="left", padx=(12, 4))
        ttk.Entry(self.crs_frame, textvariable=self.epsg, width=10).pack(side="left")
        prompt = "Select the data file and any optional layers."
        samples = [None]*3
        if batch:
            samples = [next((paths[i] for _, paths in batch if paths[i]), None) for i in range(3)]
            names = ", ".join(name for name,_ in batch[:10])
            prompt = f"{len(batch)} product(s): {names}{'…' if len(batch)>10 else ''}.\nReview the sample file columns before applying them to the batch."
        ttk.Label(frame, text=prompt, wraplength=530).grid(row=2, sticky="w", columnspan=3, pady=(3, 12))
        self.paths = []
        self.mappings = [None]*3
        self.reviewed = [None]*3
        self.include = [tk.BooleanVar(self, bool(sample)) for sample in samples]
        for i, label in enumerate(("Data  ·  X, Y and property",
                                   "Topography  ·  distance and elevation (optional)",
                                   "NoData Polygon (optional)")):
            if batch and i and not samples[i]:
                self.paths.append(tk.StringVar(self, ""))
                continue
            if batch and i:
                heading = ttk.Checkbutton(frame, text=label, variable=self.include[i])
            else:
                heading = ttk.Label(frame, text=label, style="Bold.TLabel")
            if i == 0:
                self.data_heading = heading
            elif i == 1:
                self.topo_heading = heading
            heading.grid(row=3+2*i, column=0, sticky="w")
            path = tk.StringVar(value=str(samples[i] or ""))
            self.paths.append(path)
            entry = ttk.Entry(frame, textvariable=path, width=57)
            entry.grid(row=4+2*i, column=0, sticky="ew", pady=(2, 4), padx=(0, 8))
            if batch:
                entry.configure(state="readonly")
            else:
                ttk.Button(frame, text="Browse…", command=lambda n=i: self.browse(n)).grid(row=4+2*i, column=1)
            if not batch or samples[i]:
                ttk.Button(frame, text="Columns…", command=lambda n=i: self.review(n)).grid(row=4+2*i, column=2)
        self.topo_widgets = frame.grid_slaves(row=5) + frame.grid_slaves(row=6)
        self.boundary_note = tk.StringVar(self)
        self.paths[2].trace_add("write", lambda *_: self.boundary_note.set(""))
        ttk.Label(frame, textvariable=self.boundary_note, foreground=TEAL).grid(row=9, columnspan=3, sticky="w")
        method = ttk.Frame(frame)
        if not batch:
            ttk.Button(frame, text="Preview set…", command=self.preview_set).grid(row=10, columnspan=3, sticky="w", pady=(0, 5))
            self.columnconfigure(1, weight=2)
            preview = ttk.LabelFrame(self, text="Input preview", padding=6)
            preview.grid(row=0, column=1, sticky="nsew", padx=(0, 10), pady=10)
            self.preview_fig = Figure(figsize=(min(4.5, self.winfo_screenwidth()/300), 4), dpi=80, layout="constrained")
            self.preview_canvas = FigureCanvasTkAgg(self.preview_fig, preview)
            self.preview_canvas.get_tk_widget().pack(fill="both", expand=True)
        method.grid(row=11, columnspan=3, sticky="w", pady=(0, 6))
        ttk.Label(method, text="Representation").grid(row=0, column=0, sticky="w")
        self.representation = tk.StringVar(self, "contours")
        choices = ttk.Frame(method)
        choices.grid(row=0, column=1, sticky="w")
        for label in ("Contours", "Image"):
            ttk.Radiobutton(choices, text=label, variable=self.representation,
                            value=label.lower()).pack(side="left", padx=(0, 8))
        ttk.Label(method, text="Gridding method").grid(row=1, column=0, sticky="w")
        self.gridding_choices = dict(zip(("Triangulation with linear interpolation", "Kriging", "Minimum Curvature"), METHODS))
        self.gridding_method = tk.StringVar(self)
        interpolator = ttk.Combobox(method, textvariable=self.gridding_method, values=list(self.gridding_choices),
                                    state="readonly", width=43)
        interpolator.current(0)
        interpolator.grid(row=1, column=1, sticky="w")
        grid = ttk.LabelFrame(frame, text="Grid geometry", padding=10)
        grid.grid(columnspan=2, sticky="ew", pady=(0, 6))
        self.mode = tk.StringVar(value="nodes")
        self.geometry_values = {}
        self.geometry_entries = {}
        self.suggested = {"nodes": ("", ""), "spacing": ("", "")}
        for col, axis in enumerate(("X", "Y"), 1):
            ttk.Label(grid, text=axis, style="Bold.TLabel").grid(row=0, column=col, padx=7)
        for row, (mode, label, defaults) in enumerate((
                ("nodes", "Node count", ("", "")),
                ("spacing", "Node spacing", ("", ""))), 1):
            ttk.Radiobutton(grid, text=label, variable=self.mode, value=mode,
                            command=self.grid_mode).grid(row=row, column=0, sticky="w")
            self.geometry_values[mode] = [tk.StringVar(value=v) for v in defaults]
            self.geometry_entries[mode] = []
            for col, var in enumerate(self.geometry_values[mode], 1):
                widget = ttk.Entry(grid, width=12, textvariable=var)
                widget.grid(row=row, column=col, padx=7, pady=3)
                self.geometry_entries[mode].append(widget)
        self.z_mode = tk.StringVar(self, "data")
        ttk.Label(grid, text="Grid Z limits").grid(row=3, column=0, sticky="w")
        limits = ttk.Frame(grid)
        limits.grid(row=4, columnspan=3, sticky="w")
        for mode, label in (("none", "None"), ("data", "Use data limits"), ("custom", "Custom")):
            ttk.Radiobutton(limits, text=label, variable=self.z_mode, value=mode, command=self.grid_mode).pack(side="left")
        self.bounds = []
        self.z_values = []
        self.z_defaults = ("", "")
        self.spans = None
        for col, label in enumerate(("Minimum Z", "Maximum Z")):
            group = ttk.Frame(grid)
            group.grid(row=5, column=col, sticky="w")
            ttk.Label(group, text=label).pack(side="left")
            value = tk.StringVar(self)
            self.z_values.append(value)
            entry = ttk.Entry(group, width=9, textvariable=value)
            entry.pack(side="left")
            self.bounds.append(entry)
        for mode, variables in self.geometry_values.items():
            for index, var in enumerate(variables):
                var.trace_add("write", lambda *_, key=mode, i=index: self.sync_geometry(key, i))
        if not batch:
            target_row = ttk.Frame(frame)
            target_row.grid(columnspan=3, sticky="w")
            self.append_check = ttk.Checkbutton(target_row, text="Add to existing product",
                                               variable=self.append_mode, command=self.sync_targets)
            self.append_check.pack(side="left")
            self.destination = ttk.Combobox(target_row, state="readonly", width=38)
            self.paths[0].trace_add("write", self.sync_targets)
        self.refresh_kind()
        self.grid_mode()
        self.note = tk.StringVar(self)
        ttk.Label(frame, textvariable=self.note, foreground=TEAL, wraplength=490).grid(columnspan=2, sticky="w", pady=8)
        self.submit = ttk.Button(frame, text="Create", command=self.load)
        self.submit.grid(row=frame.grid_size()[1]-1, column=2, sticky="e")
        self.grab_set()
        self.bind("<Escape>", lambda _: self.destroy())

    @property
    def depth(self):
        return self.product_kind.get() == "section" and self.vertical.get() == "depth"

    def sync_targets(self, *_):
        project = self.app.project
        self.targets = project.indices_of_kind(self.product_kind.get())
        enabled = bool(self.targets and self.paths[0].get().strip())
        self.append_check.state(["!disabled" if enabled else "disabled"])
        if not enabled:
            self.append_mode.set(False)
        if self.append_mode.get():
            labels = model_tools.names(self.app)
            choices = [labels[i] for i in self.targets]
            self.destination.configure(values=choices)
            if self.destination.get() not in choices:
                self.destination.current(self.targets.index(project.active) if project.active in self.targets else 0)
            self.destination.pack(side="left", padx=6)
            self.name_field.state(["disabled"])
        else:
            self.destination.pack_forget()
            self.name_field.state(["!disabled"])

    def refresh_kind(self):
        if not self.batch:
            self.sync_targets()
        if self.product_kind.get() == "section":
            self.section_coordinates.pack(anchor="w")
        else:
            self.section_coordinates.pack_forget()
        if self.topo_heading is not None:
            self.topo_heading.configure(text=f"Topography · distance and {self.vertical.get()} (optional)")
        if self.reviewed[0] and self.reviewed[0] == self.paths[0].get():
            try:
                data, _ = table(self.reviewed[0], 3, self.mappings[0], depth=self.depth)
                self.suggest_grid(data)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Grid geometry", str(exc), parent=self)
        if hasattr(self, "preview_fig"):
            self.preview_fig.clear()
            self.preview_canvas.draw_idle()
        if self.product_kind.get() == "map":
            self.crs_frame.pack(side="left")
        else:
            self.crs_frame.pack_forget()
        self.data_heading.configure(text="Data · X, Y and property" if self.product_kind.get() == "map"
                                    else f"Data · distance, {self.vertical.get()} and property")
        for widget in self.topo_widgets:
            if self.product_kind.get() == "map":
                widget.grid_remove()
            else:
                widget.grid()

    def sync_geometry(self, mode, i):
        if self.spans is None or mode != self.mode.get():
            return
        other = "spacing" if mode == "nodes" else "nodes"
        display = ""
        try:
            value = number(self.geometry_values[mode][i].get())
            if mode == "nodes" and value >= 2 and value.is_integer():
                display = repr(float(self.spans[i]) / (value - 1))
            elif mode == "spacing" and value > 0:
                display = str(int(spacing_count(self.spans[i], value)))
        except (ValueError, OverflowError):
            pass  # Partial edits leave the derived value blank until it is valid.
        self.geometry_values[other][i].set(display)

    def grid_mode(self):
        for i in range(2):
            self.sync_geometry(self.mode.get(), i)
        for entry in self.bounds:
            entry.configure(state="normal" if self.z_mode.get() == "custom" else "disabled")
        for mode, widgets in self.geometry_entries.items():
            for widget in widgets:
                widget.configure(state="normal" if mode == self.mode.get() else "disabled")

    def browse(self, i):
        path = filedialog.askopenfilename(parent=self, title=("Data", "Topography", "NoData Polygon")[i],
                                          filetypes=[("All files", "*"), ("Data", "*.csv *.dat *.txt *.bln")])
        if path:
            self.review(i, path)

    def review(self, i, path=None):
        path = path or self.paths[i].get().strip().strip('"')
        try:
            previous = self.mappings[i] if self.reviewed[i] == path else None
            dialog = Preview(self, path, i, previous, map_axes=self.product_kind.get() == "map", depth=self.depth)
        except (OSError, ValueError) as exc:
            self.note.set(f"File preview · {exc}")
            messagebox.showerror("File preview error", str(exc), parent=self)
            return False
        self.wait_window(dialog)
        self.grab_set()
        if dialog.result is None:
            return False
        if i == 0:
            try:
                data, _ = table(path, 3, dialog.result, depth=self.depth)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Grid geometry", str(exc), parent=self)
                return False
            self.suggest_grid(data)
            extrema = tuple(repr(float(v)) for v in (data[:, 2].min(), data[:, 2].max()))
            for var, old, value in zip(self.z_values, self.z_defaults, extrema):
                if not var.get().strip() or var.get() == old:
                    var.set(value)
            self.z_defaults = extrema
        if i == 2:
            from .cut_dialog import SIDES
            try:
                shapes = boundaries(path, dialog.result, depth=self.depth)
            except (ValueError, OSError) as exc:
                messagebox.showerror("NoData Polygon", str(exc), parent=self)
                return False
        self.paths[i].set(path)
        if i == 2:
            self.boundary_note.set(" · ".join(SIDES[f] for f in sorted({flag for flag,_ in shapes})))
        self.reviewed[i] = path
        self.mappings[i] = dialog.result
        return True

    def suggest_grid(self, data):
        self.spans = data[:, :2].max(axis=0) - data[:, :2].min(axis=0)
        if all(self.spans > 0):
            counts, spacing = suggested_geometry(data[:, :2])
            mode = self.mode.get()
            for key, values in (("nodes", counts), ("spacing", spacing)):
                new = tuple(str(int(v)) if key == "nodes" else repr(float(v)) for v in values)
                if mode == key:
                    for var, old, value in zip(self.geometry_values[key], self.suggested[key], new):
                        if not var.get().strip() or var.get() == old:
                            var.set(value)
                self.suggested[key] = new
            self.grid_mode()
        else:
            self.spans = None

    def preview_set(self):
        paths = [p.get().strip().strip('"') for p in self.paths]
        if self.product_kind.get() == "map":
            paths[1] = ""
        if not any(paths):
            messagebox.showinfo("Preview set", "Select a data, topography or NoData Polygon file first.", parent=self)
            return
        for i, path in enumerate(paths):
            if path and self.reviewed[i] != path and not self.review(i, path):
                return
        try:
            data, header = table(paths[0], 3, self.mappings[0], depth=self.depth) if paths[0] else (None, [])
            topo = table(paths[1], 2, self.mappings[1], depth=self.depth)[0] if paths[1] else None
            polygons = boundaries(paths[2], self.mappings[2], depth=self.depth) if paths[2] else []
        except (ValueError, OSError) as exc:
            messagebox.showerror("Preview set", str(exc), parent=self)
            return
        self.preview_fig.clear()
        ax = self.preview_fig.add_subplot()
        if data is not None:
            values = data[:, 2]
            low, high = values.min(), values.max()
            log = low > 0 and log10(high) - log10(low) >= 2
            norm = LogNorm(low, high) if log else Normalize(low, high)
            points = ax.scatter(data[:, 0], data[:, 1], c=values, cmap="jet", norm=norm, s=8, linewidths=0)
            scale = self.preview_fig.colorbar(points, ax=ax, orientation="horizontal", pad=.08, panchor=False)
            scale.set_label(f"{header[2] if header else 'Property'} ({'log' if log else 'linear'})")
            anchor_scale(scale, ax, "horizontal", .90)
        if topo is not None:
            topo = topo[topo[:, 0].argsort(kind="stable")]
            ax.plot(*topo.T, color="black", linewidth=.8)
        for _, rings in polygons:
            for ring in rings:
                ax.plot(*ring.T, color="red", linewidth=.8)
        is_map = self.product_kind.get() == "map"
        ax.set(xlabel="X" if is_map else "Distance", ylabel="Y" if is_map else self.vertical.get().title())
        ax.set_aspect("equal", adjustable="box")
        ax.ticklabel_format(style="plain", useOffset=False)
        self.preview_canvas.draw_idle()

    def load(self):
        paths = [p.get().strip().strip('"') for p in self.paths]
        if self.batch:
            paths = [p if i == 0 or self.include[i].get() else "" for i, p in enumerate(paths)]
        if self.product_kind.get() == "map":
            paths[1] = ""
        kind = self.product_kind.get()
        epsg = self.epsg.get().strip() if kind == "map" else ""
        name = self.product_name.get().strip()
        project = self.app.project
        if not self.batch and not any(paths):
            if messagebox.askyesno("Create product", f"Create an empty {kind}?", parent=self):
                try:
                    model = product_actions.empty(name or product_actions.default_name(project, kind),
                                                  kind, epsg, self.depth)
                except ValueError as exc:
                    messagebox.showerror("Create product", str(exc), parent=self)
                    return
                if self.app.add_models([model]):
                    self.destroy()
            return
        if not paths[0] or any(p and not Path(p).is_file() for p in paths):
            self.note.set("Select a data file and check the paths of any optional files.")
            messagebox.showerror("File selection error", self.note.get(), parent=self)
            return
        for i,path in enumerate(paths):
            if path and self.reviewed[i] != path and not self.review(i, path):
                return
        self.submit.state(["disabled"])
        self.note.set("Validating files and interpolating the grid…")
        mode = self.mode.get()
        x, y = [var.get() for var in self.geometry_values[mode]]
        options = dict(nx=x, ny=y) if mode == "nodes" else dict(spacing=(x, y))
        if (x, y) == self.suggested[mode]:
            options = {}  # Compute the suggestion independently for every batch member.
        options.update(method=self.gridding_choices[self.gridding_method.get()], representation=self.representation.get())
        options.update(kind=self.product_kind.get(), depth=self.depth, z_mode=self.z_mode.get(), z_bounds=tuple(e.get() for e in self.bounds))
        if self.batch:
            entries = [(name, [file if paths[i] else None for i, file in enumerate(files)])
                       for name, files in self.batch]
        else:
            entries = [(name if name and not self.append_mode.get() else Path(paths[0]).stem, paths)]
        target = None
        if self.append_mode.get():
            target = project.models[self.targets[self.destination.current()]]
            existing = target.settings.get("epsg", "")
            if existing and epsg and product_actions.code(existing) != product_actions.code(epsg):
                messagebox.showwarning("Create product", "The EPSG codes differ. No data were added.", parent=self)
                self.submit.state(["!disabled"])
                self.note.set("")
                return
            epsg = epsg or existing
        future = self.app.pool.submit(prepare_batch, entries, tuple(self.mappings), options)

        def check():
            if not future.done():
                self.after(75, check)
                return
            try:
                sections = future.result()
                created = (product_actions.append_created(self.app, target, sections[0], epsg)
                           if target else self.app.add_sections(sections, epsg=epsg))
                if not created:
                    self.submit.state(["!disabled"])
                    return
            except Exception as exc:
                self.note.set(str(exc))
                self.submit.state(["!disabled"])
                messagebox.showerror("Could not create product", str(exc), parent=self)
                return
            self.destroy()
        self.after(75, check)


class SectionToolbar(NavigationToolbar2Tk):
    def save_figure(self, *_):
        self.winfo_toplevel().export()


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Prospectus2D")
        self.geometry(f"{min(1220,self.winfo_screenwidth()-60)}x{min(800,self.winfo_screenheight()-100)}")
        self.minsize(770, 510)
        self.configure(bg=BG)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.imagery_request = None
        self.imagery_failure = None
        self.project = Project()
        self.project_path = self.section = self.job = None
        self.dirty = self.restoring = False
        self.last_plot_error = None
        self.vars = {k: (tk.BooleanVar if isinstance(v, bool) else tk.StringVar)(value=v)
                     for k, v in DEFAULTS.items()}
        self.status = tk.StringVar()
        self.name = tk.StringVar(value="Product")
        self.lvlname = tk.StringVar(value="Load level file…")
        configure_window(self)
        self.digitizer = None
        self.ruler = Ruler(self)
        self.profiles = ProfileTool(self)
        self.menu_bar()
        ttk.Separator(self).pack(fill="x")
        actions = ttk.Frame(self, padding=(12, 5))
        actions.pack(fill="x")
        self.icons = {}
        self.action_buttons = {}
        groups = []
        for icon, label, command, hint in (
            ("new", "New project", self.new_project, "Start an empty project (Ctrl+N)."),
            ("open", "Open project", self.open_project, "Open a .prs file (Ctrl+O)."),
            ("save", "Save project", self.save, "Save the products and their properties (Ctrl+S)."),
            ("previous_model", "Previous product", lambda: self.step_model(-1), "Show the preceding product."),
            ("next_model", "Next product", lambda: self.step_model(1), "Show the following product."),
            ("create_product", "Create product", self.import_dialog, "Create a section or map from data files."),
            ("batch", "Batch wizard", self.batch_dialog, "Create products from a folder."),
            ("import_model", "Import product", lambda: model_io.import_models(self), "Load GRD or PRSMOD files."),
            ("export", "Export products", self.export, "Export current, selected or all products (Ctrl+E)."),
            ("combine_products", "Merge products", lambda: merge_dialog(self), "Resample and merge grids into a new product."),
            ("mosaic", "Product mosaic", self.open_mosaic, "Arrange products in a mosaic."),
            ("ruler", "Ruler", self.start_ruler, "Measure the distance between two points. Esc clears the ruler."),
            ("extract_profiles", "Extract profiles...", self.start_profiles, "Draw and sample profiles on the active product."),
            ("digitize", "Digitize", self.start_digitize, "Capture coordinates and property values."),
            ("grid_math", "Grid math", lambda: grid_dialog(self), "Calculate a gradient or combine grids with a formula."),
            ("stage_curve", "Calculate stage-volume curve", lambda: stage_dialog(self), "Calculate stage, wetted bed area and stored volume."),
            ("calculate_volume", "Calculate volume", lambda: volume_dialog(self), "Measure volume between map surfaces or constant levels."),
            ("transform", "Transform", lambda: model_tools.transform_dialog(self), "Offset or mirror a product."),
            ("assign_nodata", "Assign NoData", lambda: layer_tools.assign_nodata(self), "Preview a NoData Polygon cut.")):
            if not groups or icon in ("previous_model", "create_product", "mosaic", "ruler", "grid_math", "combine_products"):
                group = ttk.Frame(actions)
                if groups:
                    ttk.Separator(group, orient="vertical").pack(side="left", fill="y", padx=4, pady=5)
                group.grid(row=0, column=len(groups), sticky="w")
                groups.append(group)
            normal, selected, disabled = toolbar_images(self, icon)
            self.icons[icon] = normal, selected, disabled
            button = ttk.Button(group, text=label, image=(normal, "disabled", disabled, "selected", selected),
                                command=command, style="Ribbon.Toolbutton", takefocus=True)
            self.action_buttons[icon] = button
            button.pack(side="left", padx=1)
            tooltip(button, f"{label} · {hint}")
        ttk.Separator(self).pack(fill="x")
        def fit_actions(event):
            row = column = used = 0
            for group in groups:
                width = group.winfo_reqwidth()
                if column and used + width > event.width - 24:
                    row += 1
                    column = used = 0
                group.grid_configure(row=row, column=column, sticky="w")
                column += 1
                used += width

        actions.bind("<Configure>", fit_actions)
        status = ttk.Frame(self, padding=(12, 4), style="Status.TFrame")
        status.pack(side="bottom", fill="x")
        ttk.Sizegrip(status).pack(side="right")
        ttk.Label(status, textvariable=self.status, style="Status.TLabel", anchor="w").pack(fill="x", expand=True)
        ttk.Separator(self).pack(side="bottom", fill="x")
        body = tk.PanedWindow(self, orient="horizontal", bg=BG, sashwidth=6, bd=0)
        body.pack(fill="both", expand=True, padx=8, pady=8)
        side = ttk.Frame(body, padding=10)
        body.add(side, minsize=255, width=380, stretch="never")
        ttk.Label(side, text="Project product", style="Bold.TLabel").pack(anchor="w")
        self.navigator = ttk.Combobox(side, state="readonly")
        self.navigator.pack(fill="x", pady=(4,10))
        self.navigator.bind("<<ComboboxSelected>>", self.navigate)
        ttk.Label(side, text="Properties", style="Bold.TLabel").pack(anchor="w", pady=(2, 6))
        book = ttk.Notebook(side)
        self.properties = book
        book.pack(fill="both", expand=True)
        self.tabs = {}
        for name in ("Axes", "Layers"):
            container = ttk.Frame(book)
            book.add(container, text=name)
            scroll = tk.Canvas(container, bg=WHITE, highlightthickness=0, width=215)
            scrollbar = ttk.Scrollbar(container, command=scroll.yview)
            scrollbar.pack(side="right", fill="y")
            scroll.configure(yscrollcommand=scrollbar.set)
            scroll.pack(fill="both", expand=True)
            inner = ttk.Frame(scroll, padding=(8, 10))
            item = scroll.create_window(0, 0, anchor="nw", window=inner)
            inner.bind("<Configure>", lambda e, c=scroll: c.configure(scrollregion=c.bbox("all")))
            scroll.bind("<Configure>", lambda e, c=scroll, w=item: c.itemconfigure(w, width=e.width))
            inner.columnconfigure(1, weight=1)
            self.tabs[name] = inner
        self.controls()
        self.axes_menu=tk.Menu(self,tearoff=False)
        self.axes_menu.add_command(label="Apply current axes properties to…", command=lambda:share(self,True))
        self.bind("<Button-3>", self.axes_context, add="+")
        book.update_idletasks()
        body.paneconfigure(side, width=min(max(380, book.winfo_reqwidth() + 28), self.winfo_screenwidth() // 2))
        paper = ttk.Frame(body, padding=(15, 12))
        body.add(paper, minsize=360)
        ttk.Label(paper, textvariable=self.name, font=("Segoe UI Semibold", 12)).pack(anchor="w")
        self.fig = Figure(figsize=(8, 5), dpi=100, layout="constrained")
        self.canvas = FigureCanvasTkAgg(self.fig, master=paper)
        self.toolbar = SectionToolbar(self.canvas, paper, pack_toolbar=False)
        self.toolbar.pack(side="bottom", fill="x")
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        for v in self.vars.values():
            v.trace_add("write", self.schedule)
        self.show_project()
        self.protocol("WM_DELETE_WINDOW", self.close)

    def menu_bar(self):
        bar = self.navigation = MenuStrip(self, padding=(12, 5))
        bar.pack(fill="x")
        files = bar.add_menu("File")
        files.add_command(label="New project", icon="new", accelerator="Ctrl+N", command=self.new_project)
        files.add_command(label="Open project…", icon="open", accelerator="Ctrl+O", command=self.open_project)
        files.add_command(label="Save project", icon="save", accelerator="Ctrl+S", command=self.save)
        files.add_command(label="Save project as…", icon="save", command=lambda: self.save(True))
        files.add_separator()
        files.add_command(label="Export products…", icon="export", accelerator="Ctrl+E", command=self.export)
        files.add_separator()
        files.add_command(label="Exit", accelerator="Alt+F4", command=self.close)
        models = bar.add_menu("Products")
        models.add_command(label="Create product…", icon="create_product", command=self.import_dialog)
        models.add_command(label="Create empty product…", icon="create_product", command=lambda: product_actions.ProductDialog.show(self, "Create"))
        models.add_command(label="Clone product…", command=lambda: product_actions.ProductDialog.show(self, "Clone"))
        models.add_command(label="Batch wizard…", icon="batch", command=self.batch_dialog)
        models.add_separator()
        models.add_command(label="Import product…", icon="import_model", command=lambda: model_io.import_models(self))
        models.add_command(label="Merge products…", icon="combine_products",command=lambda:merge_dialog(self))
        models.add_command(label="View product info…", command=lambda: model_io.show_info(self))
        models.add_command(label="Rename product…", command=lambda: model_tools.rename(self))
        models.add_command(label="Remove products…", command=self.remove_models)
        layers = bar.add_menu("Layers")
        layers.add_command(label="Export original data points…", command=lambda: profile_dialogs.export_points(self))
        view = bar.add_menu("View")
        view.add_command(label="Product mosaic…", icon="mosaic", command=self.open_mosaic)
        view.add_command(label="Apply current axes properties to…",command=lambda:share(self,True))
        view.add_command(label="Apply current layer properties to…",command=lambda:share(self,False))
        view.add_command(label="Reset properties", command=self.reset)
        tools = bar.add_menu("Tools")
        tools.add_command(label="Create level file…", command=lambda: LevelEditor(self))
        tools.add_command(label="Calculate stage-volume curve…", icon="stage_curve", command=lambda: stage_dialog(self))
        tools.add_command(label="Calculate volume…", icon="calculate_volume", command=lambda: volume_dialog(self))
        tools.add_command(label="Grid math…", icon="grid_math", command=lambda: grid_dialog(self))
        tools.add_command(label="Transform…", icon="transform", command=lambda: model_tools.transform_dialog(self))
        tools.add_command(label="Extract profiles…", icon="extract_profiles", command=self.start_profiles)
        tools.add_command(label="Ruler", icon="ruler", command=self.start_ruler)
        tools.add_command(label="Digitize…", icon="digitize", command=self.start_digitize)
        tools.add_command(label="NoData from topography…", command=lambda: layer_tools.offset_tool(self))
        tools.add_command(label="Assign NoData…", icon="assign_nodata", command=lambda: layer_tools.assign_nodata(self))
        bar.add_command(label="Help", command=lambda: show_help(self, __version__))
        self.bind("<Control-o>", lambda _: self.open_project())
        self.bind("<Control-n>", lambda _: self.new_project())
        self.bind("<Control-s>", lambda _: self.save())
        self.bind("<Control-e>", lambda _: self.export())

    def axes_context(self,event):
        if not self.project.models:
            return
        axes_container = self.tabs["Axes"].master.master
        if str(event.widget).startswith(str(axes_container)+".") or event.widget is axes_container:
            self.axes_menu.tk_popup(event.x_root,event.y_root)
            return "break"

    def controls(self):
        def field(tab, key, label, choices=None):
            row = tab.grid_size()[1]
            ttk.Label(tab, text=label).grid(row=row, column=0, sticky="w", pady=3)
            kw = dict(textvariable=self.vars[key], width=11)
            widget = (ttk.Combobox(tab, values=choices, state="readonly", **kw)
                      if choices else ttk.Entry(tab, **kw))
            widget.grid(row=row, column=1, sticky="ew", padx=(6, 0), pady=3)
            if not choices:
                for event in ("<Return>", "<FocusOut>"):
                    widget.bind(event, lambda _: self.after_idle(self.finish_edit))
            return widget

        def check(tab, key, label):
            widget = ttk.Checkbutton(tab, text=label, variable=self.vars[key])
            widget.grid(columnspan=2, sticky="w", pady=5)
            return widget

        def heading(tab, title):
            ttk.Label(tab, text=title, style="Bold.TLabel").grid(columnspan=2, sticky="w", pady=(9, 5))

        axes, contour = self.tabs.values()
        self.map_layers = ttk.Frame(axes)
        self.map_layers.grid(columnspan=2, sticky="ew")
        field(self.map_layers, "epsg", "EPSG")
        self.panel = Panel(self, contour)
        self.grid_levels = levels = ttk.LabelFrame(contour,text="Levels",padding=4)
        self.grid_scale = scale = ttk.LabelFrame(contour,text="Color scale",padding=4)
        check(axes, "grid", "Axis grid")
        check(axes, "proportional", "Global proportionality")
        self.reverse_check = check(axes, "reverse", "Reverse profile direction")
        field(axes, "font_size", "Font size (pt)")
        self.exaggeration_entry = field(axes, "exaggeration", "Vertical exaggeration (×)")
        self.section_controls = [self.reverse_check, *axes.grid_slaves(row=self.exaggeration_entry.grid_info()["row"])]
        for prefix, title in (("x", "X axis"), ("y", "Y axis")):
            heading(axes, title)
            check(axes, prefix+"axis", f"Axis {prefix.upper()}")
            for suffix, label in (("label", "Label"), ("min", "Minimum"),
                                  ("max", "Maximum"), ("tick", "Tick interval"), ("angle", "Tick label angle (°)")):
                field(axes, prefix+suffix, label)
        ttk.Label(axes, text="Leave blank for automatic values", style="Muted.TLabel").grid(columnspan=2, sticky="w", pady=8)
        self.opacity_frame = ttk.Frame(contour)
        self.opacity_frame.grid(columnspan=2, sticky="ew")
        self.opacity_frame.columnconfigure(1, weight=1)
        ttk.Label(self.opacity_frame, text="Opacity").grid(row=0, column=0)
        self.opacity = tk.DoubleVar(self, 100)
        self.opacity_text = tk.StringVar(self)
        def set_opacity(value):
            percent = round(float(value))
            self.opacity_text.set(f"{percent}%")
            self.vars["transparency"].set(str(100 - percent))
        ttk.Scale(self.opacity_frame, from_=0, to=100, variable=self.opacity,
                  command=set_opacity).grid(row=0, column=1, padx=6, sticky="ew")
        ttk.Label(self.opacity_frame, textvariable=self.opacity_text, width=5).grid(row=0, column=2)
        for frame in (levels, scale):
            frame.grid(columnspan=2,sticky="ew")
            frame.columnconfigure(1,weight=1)
        check(scale, "bar", "Color scale")
        field(scale, "bar_label", "Scale label")
        field(scale, "bar_font", "Font size")
        field(scale, "place", "Position", ["Right", "Below"])
        field(scale, "size", "Size (%)")
        field(scale, "decimals", "Decimal places (max.)")
        ttk.Label(levels, text="Level method").grid(row=1, column=0, sticky="w")
        self.level_method = tk.StringVar(value="Simple")
        selector = ttk.Combobox(levels, textvariable=self.level_method, state="readonly", width=12,
                                values=("Simple", "Logarithmic", "Advanced"))
        selector.grid(row=1, column=1, sticky="ew")
        selector.bind("<<ComboboxSelected>>", self.change_method)
        self.level_groups = {}
        for row, name in enumerate(("range", "manual", "bands", "log_count", "drawing", "palette"), 2):
            frame = ttk.Frame(levels)
            frame.grid(row=row, column=0, columnspan=2, sticky="ew")
            frame.columnconfigure(1, weight=1)
            self.level_groups[name] = frame
        ranges, manual, bands, log_count, drawing, palette = self.level_groups.values()
        heading(ranges, "Contour limits")
        for mode, label in (("model", "Current product"), ("global", "All project products"), ("manual", "Custom limits")):
            ttk.Radiobutton(ranges, text=label, variable=self.vars["range_mode"], value=mode,
                            command=self.seed_limits).grid(columnspan=2, sticky="w")
        field(manual, "manual_min", "Minimum")
        field(manual, "manual_max", "Maximum")
        heading(bands, "Contour distribution")
        for mode, label in (("interval", "Interval"), ("count", "Number of bands")):
            ttk.Radiobutton(bands, text=label, variable=self.vars["band_mode"], value=mode,
                            command=self.seed_interval).grid(columnspan=2, sticky="w")
        self.interval = field(bands, "step", "Interval")
        self.band_count = field(bands, "bands", "Number of bands")
        field(log_count, "log_bands", "Number of bands")
        self.fill_check = check(drawing, "filled", "Fill contours")
        field(drawing, "cmap", "Color map", sorted(colormaps))
        check(drawing, "lines", "Contour lines")
        check(drawing, "contour_labels", "Contour labels")
        styles = ttk.Frame(levels)
        styles.grid(row=8, column=0, columnspan=2, sticky="ew")
        styles.columnconfigure(1, weight=1)
        self.line_mode = field(styles, "line_color_mode", "Lines and labels", ["Level colors", "Flat color"])
        self.line_color_button = ttk.Button(styles, textvariable=self.vars["line_color"], command=self.choose_line_color)
        self.line_color_button.grid(column=1, sticky="ew")
        self.line_width_entry = field(styles, "contour_width", "Line width (pt)")
        self.label_font = field(styles, "contour_font", "Label font size (pt)")
        self.label_digits = field(styles, "contour_decimals", "Label decimals (max.)")
        self.image_controls = ttk.Frame(levels)
        self.image_controls.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.image_controls.columnconfigure(1, weight=1)
        field(self.image_controls, "image_resolution", "Image resolution", [f"{i}×" for i in range(1, 9)])
        check(self.image_controls, "hillshade", "Hillshading")
        ttk.Button(palette, textvariable=self.lvlname, command=self.load_lvl).grid(columnspan=2, sticky="ew")

    def choose_line_color(self):
        _, color = colorchooser.askcolor(self.vars["line_color"].get(), title="Contour line and label color", parent=self)
        if color:
            self.vars["line_color"].set(color)

    def refresh_levels(self):
        mode = self.vars["range_mode"].get()
        method = "Advanced" if mode == "lvl2" else self.vars["scale"].get()
        image = self.section is not None and self.selected_grid().representation == "image"
        self.fill_check.state(["disabled" if image else "!disabled"])
        if image:
            self.image_controls.grid()
        else:
            self.image_controls.grid_remove()
        editable = True
        if method == "Advanced":
            model = self.project.models[self.project.active]
            editable = palette_has_labels(self.edit_palette(model)[0])
        self.line_width_entry.state(["disabled" if method == "Advanced" and not palette_has_lines(self.edit_palette(model)[0]) else "!disabled"])
        self.line_mode.configure(state="readonly" if editable else "disabled")
        self.label_font.configure(state="normal" if editable else "disabled")
        self.label_digits.configure(state="normal" if editable else "disabled")
        flat = self.vars["line_color_mode"].get() == "Flat color"
        self.line_color_button.state(["!disabled" if editable and flat else "disabled"])
        simple = method == "Linear"
        self.level_method.set("Simple" if simple else method)
        visible = dict(range=simple, manual=mode == "manual", bands=simple,
                       log_count=method == "Logarithmic", drawing=method != "Advanced", palette=method == "Advanced")
        for name, group in self.level_groups.items():
            if visible[name]:
                group.grid()
            else:
                group.grid_remove()
        count = self.vars["band_mode"].get() == "count"
        self.band_count.configure(state="normal" if count else "disabled")
        self.interval.configure(state="disabled" if count else "normal")

    def seed_interval(self):
        if self.vars["band_mode"].get() == "interval" and not self.vars["step"].get().strip():
            mode = self.vars["range_mode"].get()
            if mode == "global":
                low, high = self.project.value_range({"range_mode": mode})
            elif mode == "manual":
                try:
                    low, high = (number(self.vars[k].get()) for k in ("manual_min", "manual_max"))
                except ValueError:
                    return
            else:
                low, high = self.selected_grid().z.min(), self.selected_grid().z.max()
            self.vars["step"].set(f"{(high-low)/16 or 1:.8g}")
        self.refresh_levels()

    def change_method(self, _=None):
        method = self.level_method.get()
        if method == "Advanced":
            model = self.project.models[self.project.active]
            if self.edit_palette(model)[0]:
                self.vars["range_mode"].set("lvl2")
            else:
                self.load_lvl()
        else:
            self.vars["scale"].set("Linear" if method == "Simple" else "Logarithmic")
            self.vars["range_mode"].set("model" if method == "Simple" else "manual")
            self.seed_limits()
        self.refresh_levels()

    def step_model(self, delta):
        index = self.project.active + delta
        if 0 <= index < len(self.project.models):
            self.navigator.current(index)
            self.navigate()

    def import_dialog(self):
        if self.flush():
            ImportDialog(self)

    def batch_dialog(self):
        if not self.flush():
            return
        method = choose_action(self, "Batch wizard", "Choose the product inputs.",
                               [("files", "Sections · select data files…"), ("folder", "Sections · open folder…"),
                                ("map_files", "Maps · select data files…"), ("map_folder", "Maps · open folder…")])
        if method is None:
            return
        kind = "map" if method.startswith("map_") else "section"
        if method.endswith("files"):
            files = filedialog.askopenfilenames(parent=self, title="Select data files",
                                                filetypes=[("Data files", "*.csv *.dat *.txt"), ("All files", "*")])
            if files:
                ImportDialog(self, [(Path(f).stem, (f, None, None)) for f in files], kind)
            return
        root = filedialog.askdirectory(parent=self, title="Select the batch folder or its data subfolder")
        if root:
            try:
                entries = batch_files(root, kind)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Batch wizard", str(exc), parent=self)
                return
            ImportDialog(self, entries, kind)

    def demo(self):
        section = prepare(SAMPLE/"model.csv", SAMPLE/"topography.dat", SAMPLE/"boundaries.bln")
        section.name = "Sample profile"
        if self.flush():
            self.add_sections([section])

    def reset(self):
        if self.section is not None:
            self.project.models[self.project.active].view = None
        for k, v in product_defaults(self.section.kind if self.section else "section", self.section.depth if self.section else False).items():
            if k == "epsg":
                continue
            self.vars[k].set(False if k == "topo" and self.section is not None and not self.section.topo.size else v)

    def update_title(self):
        name = Path(self.project_path).stem if self.project_path else "Untitled project"
        self.title(f"Prospectus2D | {name}{' *' if self.dirty else ''}")

    def mark_dirty(self):
        self.dirty = True
        self.update_title()

    def view_changed(self, ax):
        if self.section is not None and not self.vars["proportional"].get() and self.fig.axes and ax is self.fig.axes[0]:
            self.project.models[self.project.active].view = (ax.get_xlim(), ax.get_ylim())
            self.mark_dirty()

    def flush(self):
        if self.section is None:
            return True
        if self.job:
            self.render(notify=False)
        if self.status.get().startswith("Invalid setting"):
            self.notify_plot_error()
            return False
        return True

    def finish_edit(self):
        if self.section is not None and (self.job or self.status.get().startswith("Invalid setting")):
            self.flush()

    def notify_plot_error(self):
        error = self.status.get()
        if self.last_plot_error != error:
            self.last_plot_error = error
            messagebox.showerror("Section property error", error, parent=self)

    def report_callback_exception(self, exc_type, exc_value, traceback):
        super().report_callback_exception(exc_type, exc_value, traceback)
        messagebox.showerror("Prospectus2D error", str(exc_value) or exc_type.__name__,
                             parent=self.grab_current() or self)

    def navigate(self, _=None):
        index = self.navigator.current()
        if index >= 0 and index != self.project.active:
            if (self.job or self.fig.axes) and not self.flush():
                self.navigator.current(self.project.active)
                return
            self.project.active = index
            self.mark_dirty()
            self.show_project()

    def save(self, save_as=False):
        if not self.flush():
            return False
        path = self.project_path
        if not path or save_as or Path(path).suffix.lower() != ".prs":
            path = filedialog.asksaveasfilename(parent=self, title="Save project",
                defaultextension=".prs", filetypes=[("Prospectus2D project","*.prs")],
                initialfile=Path(path).with_suffix(".prs").name if path else "Project.prs")
        if not path:
            return False
        try:
            save_project(path, self.project)
        except Exception as exc:
            messagebox.showerror("Save project", str(exc), parent=self)
            return False
        self.project_path = path
        self.dirty = False
        self.update_title()
        self.status.set(f"Project saved · {Path(path).name}")
        messagebox.showinfo("Project saved", f"Project saved to\n{path}", parent=self)
        return True

    def allow_replace(self, ask_even_if_saved=False):
        if not self.dirty and not ask_even_if_saved:
            return True
        choice = messagebox.askyesnocancel("Save current project",
            "Save the current project before continuing?", parent=self)
        return choice is False or (choice is True and self.save())

    def new_project(self):
        if self.allow_replace():
            self.project = Project()
            self.project_path = None
            self.dirty = False
            self.show_project()

    def open_project(self):
        path = filedialog.askopenfilename(parent=self, title="Open project",
            filetypes=[("Prospectus2D project","*.prs"),("All files","*")])
        if not path:
            return
        action = "open"
        if self.project.models or self.project_path or self.dirty:
            action = choose_action(self, "Open project", f"How would you like to open {Path(path).name}?",
                (("append", "Append products to the current project"), ("open", "Open as a new project")))
            if action is None:
                return
            if action == "open" and not self.allow_replace(ask_even_if_saved=True):
                return
            if action == "append" and not self.flush():
                return
        try:
            project = read_project(path)
        except Exception as exc:
            messagebox.showerror("Open project", str(exc), parent=self)
            return
        if action == "append":
            if not project.models:
                messagebox.showinfo("Append project", "The selected project contains no products.", parent=self)
                return
            self.project.append(project, import_style=False)
            self.mark_dirty()
            self.show_project()
            return
        self.project, self.project_path, self.dirty = project, path, False
        self.show_project()

    def remove_models(self):
        if self.project.models:
            RemoveModels(self)
        else:
            messagebox.showinfo("Remove products", "This project contains no products.", parent=self)

    def add_sections(self, sections, epsg=""):
        return self.add_models([product_actions.from_section(s,epsg) for s in sections])

    def add_models(self, models):
        if not models:
            return False
        if not self.flush():
            return False
        self.project.active = len(self.project.models)
        self.project.models.extend(models)
        self.mark_dirty()
        self.show_project()
        return True

    def add_layers(self, model, additions, epsg=None):
        if not additions:
            return False
        if not self.flush():
            return False
        index = next((i for i,m in enumerate(self.project.models) if m is model),None)
        if index is None:
            return False
        if epsg is not None:
            model.settings["epsg"]=epsg
        model.layers[:0]=additions
        model.view=None
        self.project.active=index
        self.panel.layer=additions[0]
        self.mark_dirty()
        self.show_project()
        return True

    def show_project(self):
        if self.job:
            self.after_cancel(self.job)
            self.job = None
        self.update_title()
        count = len(self.project.models)
        current = self.project.models[self.project.active] if count else None
        if self.profiles.model is not current or (current and current.section is not self.section):
            self.profiles.stop()
        if self.ruler.model is not current or (current and current.section is not self.section):
            self.ruler.stop()
        for key, enabled in (("previous_model", self.project.active > 0),
                             ("next_model", 0 <= self.project.active < count - 1)):
            self.action_buttons[key].configure(state="normal" if enabled else "disabled")
        self.navigator.configure(values=model_tools.names(self))
        if not self.project.models:
            if self.imagery_request:
                self.imagery_request[1].cancel()
                self.imagery_request = None
            self.imagery_failure = None
            self.properties.pack_forget()
            self.section = None
            self.update_tool_buttons()
            self.navigator.set("")
            self.name.set("Empty project")
            self.fig.clear()
            self.toolbar.update()
            self.canvas.draw_idle()
            self.status.set("No products in project")
            return
        self.properties.pack(fill="both", expand=True)
        self.navigator.current(self.project.active)
        model = self.project.models[self.project.active]
        self.lvlname.set(self.project.palette(model)[1] or "Choose level file…")
        section = self.section = model.section
        if section.kind == "map":
            self.map_layers.grid()
        else:
            self.map_layers.grid_remove()
        for widget in self.section_controls:
            widget.grid() if section.kind=="section" else widget.grid_remove()
        for widget in (self.reverse_check,self.exaggeration_entry):
            widget.configure(state="normal" if section.kind=="section" else "disabled")
        self.panel.refresh()
        selected = self.panel.layer
        options = self.project.options(model)
        if selected and selected.kind=="grid" and selected.role!="primary":
            options.update({k:v for k,v in selected.style.items() if k in self.vars and k not in PRODUCT_KEYS})
        self.lvlname.set(self.edit_palette(model)[1] or "Choose level file…")
        self.restoring = True
        try:
            for k,v in options.items():
                self.vars[k].set(v)
        finally:
            self.restoring = False
        self.name.set(section.name)
        if not self.render():
            self.fig.clear()
            self.toolbar.update()
            self.canvas.draw_idle()

    def selected_grid(self):
        layer=self.panel.layer
        return layer.grid(self.panel.model) if layer and layer.kind=="grid" else self.section

    def edit_palette(self,model):
        layer=self.panel.layer
        return (layer.levels,layer.palette_name) if layer and layer.kind=="grid" and layer.role!="primary" else self.project.palette(model)

    def seed_limits(self):
        if self.vars["range_mode"].get() == "manual" and self.section is not None:
            data = self.selected_grid().z.compressed()
            log = self.vars["scale"].get() == "Logarithmic"
            if log:
                data = data[data > 0]
            low, high = (float(data.min()), float(data.max())) if data.size else (1., 10.)
            if low == high:
                delta = abs(low) * .01 or 1.
                low, high = low - delta, high + delta
            for key, value in (("manual_min", low), ("manual_max", high)):
                if not self.vars[key].get().strip():
                    self.vars[key].set(str(value))
        self.refresh_levels()

    def load_lvl(self):
        path = filedialog.askopenfilename(parent=self, title="Open contour level file",
                  filetypes=[("Level files", "*.lvl"), ("All files", "*")])
        if path:
            try:
                custom = levels_file(path)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Advanced scale", str(exc), parent=self)
                return
            model = self.project.models[self.project.active]
            layer=self.panel.layer
            dest=layer if layer and layer.role!="primary" else model
            dest.levels, dest.palette_name = custom, Path(path).name
            self.lvlname.set(dest.palette_name)
            self.mark_dirty()
            self.vars["range_mode"].set("lvl2")

    def schedule(self, *_):
        if self.restoring or self.section is None:
            return
        self.mark_dirty()
        if self.job:
            self.after_cancel(self.job)
        self.job = self.after(220, self.preview_edit)

    def preview_edit(self):
        focus = self.tk.call("focus")
        typing = focus and self.tk.call("winfo", "class", focus) == "TEntry"
        self.render(notify=not typing)

    def render(self, notify=True):
        if self.job:
            self.after_cancel(self.job)
            self.job = None
        opt = {k: v.get() for k, v in self.vars.items()}
        self.refresh_levels()
        model = self.project.models[self.project.active]
        limits_changed = any(opt[k] != model.settings[k] for k in ("xmin","xmax","ymin","ymax"))
        try:
            if self.section.kind == "map" and opt["epsg"].strip():
                satellite.validate(opt["epsg"], satellite.model_bounds(model))
            selected=self.panel.layer
            primary=opt.copy()
            if selected and selected.kind=="grid" and selected.role!="primary":
                selected.style.update({k:v for k,v in opt.items() if k not in PRODUCT_KEYS})
                primary={**self.project.options(model),**{k:v for k,v in opt.items() if k in PRODUCT_KEYS}}
            sat=next((l for l in model.layers if l.kind=="online satellite image"),None)
            primary["satellite"]=bool(sat and sat.visible)
            if sat:
                primary["satellite_resolution"]=sat.style.get("resolution","Medium")
            ax=render_product(self.fig,model,primary,self.project.palette(model)[0],defer_imagery=True,
                              value_range=self.project.layer_range(model,primary),spans=self.project.spatial_spans(primary,model))
        except (ValueError, OverflowError) as exc:
            self.status.set(f"Invalid setting · {exc}")
            if notify:
                self.notify_plot_error()
            return False
        self.last_plot_error = None
        percent = 100 * layer_opacity(opt["transparency"])
        self.opacity.set(percent)
        self.opacity_text.set(f"{percent:g}%")
        if limits_changed:
            model.view = None
        self.toolbar.update()
        self.toolbar.push_current()  # Home always points to the full domain of the rebuilt axes.
        if model.view and not opt["proportional"]:
            ax.set_xlim(sorted(model.view[0], reverse=opt["reverse"]))
            ax.set_ylim(*model.view[1])
            self.toolbar.push_current()
        model.settings = primary
        self.update_tool_buttons()
        ax.callbacks.connect("xlim_changed", self.view_changed)
        ax.callbacks.connect("ylim_changed", self.view_changed)
        self.canvas.draw_idle()
        details = [self.section.kind.title()]
        if self.section.interpolation:
            details.append(self.section.method_label)
        if self.section.clipped:
            details.append("NoData Polygon clipping applied")
        self.status.set(" · ".join(details))
        self.refresh_imagery(primary)
        return True

    def refresh_imagery(self, opt):
        key = satellite.product_key(self.project.models[self.project.active], opt)
        if self.imagery_request and self.imagery_request[0] != key:
            self.imagery_request[1].cancel()
            self.imagery_request = None
        if self.imagery_failure and self.imagery_failure[0] != key:
            self.imagery_failure = None
        if key is None or key in satellite.images:
            return
        if self.imagery_failure:
            self.status.set(self.imagery_failure[1])
            return
        self.status.set("Loading satellite image…")
        if self.imagery_request:
            return
        future = self.pool.submit(satellite.fetch, key)
        self.imagery_request = (key, future)

        def complete():
            if self.imagery_request != (key, future):
                return
            if not future.done():
                self.after(100, complete)
                return
            self.imagery_request = None
            try:
                satellite.remember(key, future.result())
            except Exception as exc:
                self.imagery_failure = key, f"Satellite image unavailable · {exc}. Toggle Satellite image to retry."
                if self.section is not None:
                    self.status.set(self.imagery_failure[1])
                return
            if self.section is not None:
                self.render(notify=False)
        self.after(100, complete)

    def open_mosaic(self):
        if not self.project.models:
            messagebox.showinfo("Product mosaic", "Add a product to the project first.", parent=self)
        elif self.flush():
            MosaicDialog(self)

    def update_tool_buttons(self):
        for key, active in (("extract_profiles", self.profiles.model is not None),
                            ("ruler", self.ruler.model is not None),
                            ("digitize", self.digitizer is not None and self.digitizer.active())):
            button = self.action_buttons[key]
            button.state(["selected" if active else "!selected"])

    def start_profiles(self):
        if self.project.models and not grids(self.panel.model):
            messagebox.showinfo("Extract profiles","Enable a grid layer first.",parent=self)
            return
        if self.section is None:
            messagebox.showinfo("Extract profiles", "Open a product first.", parent=self)
            return
        mode = choose_action(self, "Extract profiles", "How would you like to define the profiles?",
                             (("file", "Load coordinates from file…"), ("manual", "Draw manually")))
        if not mode:
            return
        profiles = []
        if mode == "file":
            path = filedialog.askopenfilename(parent=self, title="Load profile coordinates",
                                              filetypes=[("Profile coordinates", "*.txt *.csv *.dat *.xlsx")])
            if not path:
                return
            try:
                profiles = load_profiles(self.section, path)
            except Exception as exc:
                messagebox.showerror("Extract profiles", f"{Path(path).name}\n{exc}", parent=self)
                return
        if self.start_line_tool(self.profiles) and profiles:
            self.profiles.profiles.extend(profiles)
            self.status.set(f"{len(profiles)} profile(s) loaded. Press Enter to open the report or Esc to cancel.")
            self.canvas.draw_idle()

    def start_ruler(self):
        self.start_line_tool(self.ruler)

    def start_line_tool(self, tool):
        if self.section is None:
            messagebox.showinfo("Product tools", "Open a product first.", parent=self)
            return
        if not self.flush() or (self.digitizer is not None and not self.digitizer.close()):
            return
        if self.toolbar.mode.name == "PAN":
            self.toolbar.pan()
        elif self.toolbar.mode.name == "ZOOM":
            self.toolbar.zoom()
        self.ruler.stop()
        self.profiles.stop()
        tool.activate(self.project.models[self.project.active])
        return True

    def start_digitize(self):
        self.profiles.stop()
        self.ruler.stop()
        if self.digitizer is not None:
            self.digitizer.lift()
            self.digitizer.focus_set()
        elif self.section is None:
            messagebox.showinfo("Digitize", "Open a product before digitizing points.", parent=self)
        elif self.flush():
            if self.toolbar.mode.name == "PAN":
                self.toolbar.pan()
            elif self.toolbar.mode.name == "ZOOM":
                self.toolbar.zoom()
            self.digitizer = Digitize(self)
        self.update_tool_buttons()

    def export(self):
        if self.section is None:
            return
        if not self.flush():
            return
        ExportDialog(self)

    def close(self):
        if self.digitizer is not None and not self.digitizer.close():
            return
        if not self.allow_replace():
            return
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.destroy()


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
