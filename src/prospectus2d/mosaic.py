"""Arrange project sections on a single, exportable figure."""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
from matplotlib.transforms import Bbox

from .dados import number
from .exportacao import export
from .layer_render import render_product
from .model_tools import names


def mosaic_figure(project, rows, cols, positions):
    if rows <= 0 or cols <= 0 or not positions:
        raise ValueError("Choose positive dimensions and at least one product.")
    if len(set(positions.values())) != len(positions):
        raise ValueError("Assign each product to a different cell.")
    selected = [project.models[i] for i in positions]
    styles = [project.options(model) for model in selected]
    first = styles[0]
    color_keys = ["bar", "bar_label", "bar_font", "size", "decimals", "range_mode"]
    if first["range_mode"] == "lvl2":
        color_keys.append("lvldist")
    else:
        color_keys.extend(("scale", "cmap"))
        if first["range_mode"] == "manual":
            color_keys.extend(("manual_min", "manual_max"))
        if first["scale"] == "Linear":
            color_keys.extend(("band_mode", "bands" if first["band_mode"] == "count" else "step"))
        else:
            color_keys.append("log_bands")
    from .layers import grids
    shared_bar = (all(len(grids(m))==1 and grids(m)[0].role=="primary" for m in selected) and first["bar"] and first["range_mode"] != "model"
                  and all(all(s[k] == first[k] for k in color_keys) for s in styles)
                  and (first["range_mode"] != "lvl2" or
                       all(project.palette(m)[0] == project.palette(selected[0])[0] for m in selected)))
    map_bars = any(m.section.kind == "map" for m in selected) and not shared_bar and any(s["bar"] for s in styles)
    width, height = (5.8 if map_bars else 4.6) * cols, 3.2 * rows + (0.7 if shared_bar else 0)
    # Limit the interactive bitmap; the exported PDF keeps its vector content.
    if width * height * 72**2 > 60_000_000 or max(width, height) * 72 > 32767:
        raise ValueError("This layout is too large to preview. Reduce the rows or columns.")
    fig = Figure(figsize=(width, height), dpi=72, layout="none")
    fig.subplots_adjust(left=.68/width, right=1-(1.05 if map_bars else .42)/width, top=1-.45/height,
                        bottom=(1.35 if shared_bar else .55)/height, wspace=.48, hspace=.65)
    grid = fig.add_gridspec(rows, cols)
    legend_max = None
    if shared_bar and first["range_mode"] == "lvl2":
        legend_max = max(float(project.models[i].section.z.max()) for i in positions)
    columns = {}
    last = next(reversed(positions))
    for index, (row, col) in positions.items():
        if not (1 <= row <= rows and 1 <= col <= cols):
            raise ValueError(f"Choose a cell within rows 1–{rows} and columns 1–{cols}.")
        model = project.models[index]
        ax = fig.add_subplot(grid[row-1, col-1])
        columns.setdefault(col, []).append(ax)
        options = project.options(model)
        spans = project.spatial_spans(options, model)
        limits = project.layer_range(model,options)
        cax = None
        if shared_bar:
            options["bar"] = index == last
            if options["bar"]:
                size = number(options["size"]) / 100
                if not .1 <= size <= 1:
                    raise ValueError("Scale length must be between 10 and 100%.")
                cax = fig.add_axes([.2, .52/height, .6, .14/height])

                def locate_bar(axis, renderer):
                    left = max(a.get_position().x0 for a in columns[min(columns)])
                    right = min(a.get_position().x1 for a in columns[max(columns)])
                    span = size * (right - left)
                    return Bbox.from_bounds((left + right - span)/2, .52/height,
                                            span, .14/fig.get_figheight())

                cax.set_axes_locator(locate_bar)
                if not options["bar_label"] and len({project.models[i].section.property for i in positions}) > 1:
                    options["bar_label"] = "Property"
        render_product(fig, model, options, project.palette(model)[0], ax=ax, value_range=limits,
             spans=spans, cax=cax, legend_max=legend_max, anchor_bar=map_bars)
        ax.set_title(model.section.name, parse_math=False)
        if model.view and spans is None:
            ax.set_xlim(sorted(model.view[0], reverse=options["reverse"]))
            ax.set_ylim(*model.view[1])
    return fig


class MosaicDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Product mosaic")
        self.transient(app)
        self.body = ttk.Frame(self, padding=16)
        self.body.pack(fill="both", expand=True)
        self.rows = tk.StringVar(self, "1")
        self.cols = tk.StringVar(self, "2")
        self.selected = [app.project.active]
        self.geometry_page()
        self.bind("<Escape>", lambda _: self.destroy())
        self.grab_set()

    def page(self, title):
        for child in self.body.winfo_children():
            child.destroy()
        ttk.Label(self.body, text=title, style="Title.TLabel").pack(anchor="w", pady=(0, 10))

    def footer(self, label, go, back=None):
        frame = ttk.Frame(self.body)
        frame.pack(fill="x", pady=(12, 0))
        ttk.Button(frame, text="Cancel", command=self.destroy).pack(side="left")
        ttk.Button(frame, text=label, command=go).pack(side="right")
        if back:
            ttk.Button(frame, text="Back", command=back).pack(side="right", padx=4)

    def geometry_page(self):
        choices = list(range(len(self.app.project.models)))
        self.selected = [i for i in self.selected if i in choices] or choices[:1]
        self.page("Mosaic layout")
        for label, var in (("Rows", self.rows), ("Columns", self.cols)):
            ttk.Label(self.body, text=label).pack(anchor="w")
            ttk.Entry(self.body, textvariable=var).pack(fill="x", pady=(0, 4))
        def next_page():
            try:
                self.shape = (int(self.rows.get()), int(self.cols.get()))
                if min(self.shape) < 1:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Product mosaic", "Enter a positive integer for each dimension.", parent=self)
                return
            self.selection_page()
        self.footer("Choose products", next_page)

    def selection_page(self):
        self.page("Select products")
        panel = ttk.Frame(self.body)
        panel.pack(fill="both", expand=True)
        listing = tk.Listbox(panel, width=45, selectmode="multiple", exportselection=False)
        scroll = ttk.Scrollbar(panel, command=listing.yview)
        listing.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        listing.pack(fill="both", expand=True)
        choices = list(range(len(self.app.project.models)))
        labels = names(self.app)
        for row, index in enumerate(choices):
            listing.insert("end", labels[index])
            if index in self.selected:
                listing.selection_set(row)
        def next_page():
            self.selected = [choices[row] for row in listing.curselection()]
            if not self.selected:
                messagebox.showerror("Product mosaic", "Select at least one product.", parent=self)
                return
            rows, cols = self.shape
            if len(self.selected) > rows * cols:
                if messagebox.askyesno("Product mosaic", f"{len(self.selected)} products need more than "
                                       f"{rows * cols} cells. Redefine the layout?", parent=self):
                    self.geometry_page()
                else:
                    self.destroy()
                return
            self.position_page()
        self.footer("Assign cells", next_page, self.geometry_page)

    def position_page(self):
        self.page("Assign cells")
        rows, cols = self.shape
        panel = ttk.Frame(self.body)
        panel.pack(fill="both", expand=True)
        canvas = tk.Canvas(panel, highlightthickness=0)
        scrollbar = ttk.Scrollbar(panel, command=canvas.yview)
        scrollbar.pack(side="right", fill="y")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(fill="both", expand=True)
        fields = ttk.Frame(canvas)
        canvas.create_window(0, 0, anchor="nw", window=fields)
        entries = {}
        for i, label in enumerate(("Product", f"Row (1–{rows})", f"Column (1–{cols})")):
            ttk.Label(fields, text=label).grid(row=0, column=i, padx=5, sticky="w")
        labels = names(self.app)
        for i, index in enumerate(self.selected):
            ttk.Label(fields, text=labels[index], wraplength=320).grid(row=i+1, column=0, sticky="w", padx=5)
            entries[index] = []
            for column, initial in enumerate(divmod(i, cols), 1):
                var = tk.StringVar(self, str(initial+1))
                ttk.Entry(fields, textvariable=var, width=8).grid(row=i+1, column=column, padx=5, pady=3)
                entries[index].append(var)
        fields.update_idletasks()
        w, h = fields.winfo_reqwidth(), fields.winfo_reqheight()
        canvas.configure(width=w, height=min(h, 350), scrollregion=(0, 0, w, h))
        def preview():
            try:
                try:
                    positions = {index: tuple(int(var.get()) for var in pair) for index, pair in entries.items()}
                except ValueError:
                    raise ValueError("Row and column must be whole numbers.") from None
                fig = mosaic_figure(self.app.project, rows, cols, positions)
                MosaicView(self.app, fig)
            except (ValueError, OverflowError) as exc:
                messagebox.showerror("Product mosaic", str(exc), parent=self)
                return
            self.destroy()
        self.footer("View mosaic", preview, self.selection_page)


class MosaicToolbar(NavigationToolbar2Tk):
    def save_figure(self, *args):
        self.winfo_toplevel().save()


class MosaicView(tk.Toplevel):
    def __init__(self, app, fig):
        super().__init__(app)
        self.title("Product mosaic")
        self.fig = fig
        footer = ttk.Frame(self, padding=8)
        footer.pack(side="bottom", fill="x")
        ttk.Button(footer, text="Export mosaic…", command=self.save).pack(side="right")
        self.plot = FigureCanvasTkAgg(fig, self)
        self.toolbar = MosaicToolbar(self.plot, footer, pack_toolbar=False)
        self.toolbar.pack(side="left", fill="x", expand=True)
        self.plot.get_tk_widget().pack(fill="both", expand=True)
        width, height = self.plot.get_width_height()
        self.geometry(f"{min(max(width, 640), self.winfo_screenwidth()-80)}x"
                      f"{min(height+65, self.winfo_screenheight()-100)}")
        self.plot.draw_idle()

    def save(self):
        filename = filedialog.asksaveasfilename(parent=self, title="Export product mosaic", defaultextension=".png",
                                               filetypes=[("PNG image", "*.png"), ("JPEG image", "*.jpg"),
                                                          ("PDF document", "*.pdf")])
        if not filename:
            return
        fmt = Path(filename).suffix.lower().lstrip(".")
        fmt = "jpeg" if fmt == "jpg" else fmt
        if fmt not in ("png", "jpeg", "pdf"):
            messagebox.showerror("Product mosaic", "Choose a PNG, JPEG or PDF file.", parent=self)
            return
        try:
            # Keep large mosaics inside the same raster budget as individual exports.
            area = self.fig.get_figwidth() * self.fig.get_figheight()
            dpi = min(180, int((100_000_000 / area) ** .5))
            export(self.fig, filename, fmt, dpi)
        except (ValueError, OSError, RuntimeError) as exc:
            messagebox.showerror("Mosaic export", str(exc), parent=self)
            return
        messagebox.showinfo("Mosaic exported", f"Mosaic saved to\n{filename}", parent=self)

