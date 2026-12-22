"""Diálogos de pré-leitura e exportação da seção."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from .preleitura import Mapping, SEPARATORS, ROLES, descriptor, guess, sample, split


class Preview(tk.Toplevel):
    def __init__(self, parent, path, kind, previous=None, map_axes=False, depth=False):
        rows = sample(path)
        spec = previous or guess(rows, kind, depth=depth)
        super().__init__(parent)
        self.title("File preview · " + Path(path).name)
        self.transient(parent)
        self.result = None
        self.rows, self.kind = rows, kind
        self.sep = tk.StringVar(value=next(k for k,v in SEPARATORS.items() if v == spec.sep))
        self.header = tk.BooleanVar(value=spec.header)
        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)
        ttk.Label(frame, text=("Data", "Topography", "NoData Polygon")[kind] + " · " + Path(path).name,
                  style="Title.TLabel").grid(sticky="w")
        options = ttk.Frame(frame)
        options.grid(sticky="w", pady=8)
        ttk.Label(options, text="Separator").pack(side="left")
        sep = ttk.Combobox(options, textvariable=self.sep, values=list(SEPARATORS),
                           state="readonly", width=16)
        sep.pack(side="left", padx=8)
        sep.bind("<<ComboboxSelected>>", self.refresh)
        ttk.Checkbutton(options, text="First row contains headers", variable=self.header,
                        command=self.refresh).pack(side="left")
        self.desc = tk.StringVar()
        ttk.Label(frame, textvariable=self.desc, wraplength=640).grid(sticky="w")
        panel = ttk.Frame(frame)
        panel.grid(sticky="nsew")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(panel, show="headings", height=7)
        self.tree.grid(sticky="nsew")
        scroll = ttk.Scrollbar(panel, orient="horizontal", command=self.tree.xview)
        scroll.grid(sticky="ew")
        self.tree.configure(xscrollcommand=scroll.set)
        select = ttk.Frame(frame)
        select.grid(sticky="ew", pady=10)
        roles = list((("X", "Y", "Property") if map_axes else ROLES)[:len(spec.columns)])
        if depth:
            roles[1] = "Depth"
        initial = list(spec.columns)
        if kind == 2:
            roles += ["Block vertex count", "Block flag"]
            initial.extend(spec.block)
        self.boxes = []
        for i,(role, idx) in enumerate(zip(roles,initial)):
            ttk.Label(select,text=role).grid(row=i//3*2, column=i%3, sticky="w", padx=4)
            box = ttk.Combobox(select, state="readonly", width=20)
            box.grid(row=i//3*2+1, column=i%3, padx=4, pady=(2,5))
            self.boxes.append(box)
        self.refresh(initial=initial)
        footer = ttk.Frame(frame)
        footer.grid(sticky="ew")
        ttk.Label(footer, text="Other columns will be ignored.", style="Muted.TLabel").pack(side="left")
        ttk.Button(footer, text="Use these columns", command=self.confirm).pack(side="right")
        self.bind("<Escape>", lambda _: self.destroy())
        self.grab_set()

    def refresh(self, event=None, initial=None):
        sep = SEPARATORS[self.sep.get()]
        picked = initial if initial is not None else [b.current() for b in self.boxes]
        rows = self.rows[int(self.header.get()):]
        headers = split(self.rows[0][1], sep) if self.header.get() else []
        block = []
        if self.kind == 2 and rows:
            line, raw = rows[0]
            block = descriptor(raw)
            self.desc.set(f"NoData Polygon descriptor · line {line}   " + "   |   ".join(f"{i+1}: {v}" for i,v in enumerate(block)))
            rows = rows[1:]
            try:
                rows = rows[:max(0, int(block[picked[2]]))]
            except (ValueError, IndexError):
                pass
        else:
            self.desc.set("Preview of the first data rows")
        data = [(n,split(raw,sep)) for n,raw in rows[:7]]
        width = max([len(headers), 1]+[len(v) for _,v in data])
        labels = [f"{i+1} · {headers[i]}" if i<len(headers) else f"Column {i+1}" for i in range(width)]
        self.tree.delete(*self.tree.get_children())
        ids = ["row"] + [str(i) for i in range(width)]
        self.tree.configure(columns=ids)
        for col,label in zip(ids,["Row"]+labels):
            self.tree.heading(col,text=label)
            self.tree.column(col,width=55 if col=="row" else 105,minwidth=40,stretch=False)
        for n, values in data:
            self.tree.insert("", "end", values=[n]+values)
        for i, box in enumerate(self.boxes):
            choices = [f"{k+1} · {v}" for k,v in enumerate(block)] if self.kind==2 and i>=2 else labels
            box.configure(values=choices)
            box.set("")
            if 0 <= picked[i] < len(choices):
                box.current(picked[i])
        self.geometry(f"{min(760,self.winfo_screenwidth()-60)}x{430 if self.kind==2 else 385}")

    def confirm(self):
        indexes = [b.current() for b in self.boxes]
        coords = tuple(indexes[:2] if self.kind==2 else indexes)
        block = tuple(indexes[2:]) if self.kind==2 else (0,1)
        if -1 in indexes or len(set(coords))!=len(coords) or block[0]==block[1]:
            messagebox.showerror("Columns", "Select a different column for each field in the same record.", parent=self)
            return
        self.result = Mapping(SEPARATORS[self.sep.get()], self.header.get(), coords, block)
        self.destroy()


FORMATS = ("PNG", "JPEG", "PDF", "SVG", "TIFF", "DXF", "GRD", "GRD (512-byte header)", "PRSMOD")


def tooltip(button, text):
    pending = window = None

    def show():
        nonlocal window, pending
        pending = None
        window = tk.Toplevel(button)
        window.overrideredirect(True)
        label = tk.Label(window, text=text, bg="#192e38", fg="white", padx=8, pady=5)
        label.pack()
        x = min(button.winfo_rootx(), button.winfo_screenwidth()-label.winfo_reqwidth())
        window.geometry(f"+{max(0,x)}+{button.winfo_rooty()+button.winfo_height()+3}")

    def hide(_):
        nonlocal pending, window
        if pending:
            button.after_cancel(pending)
            pending = None
        if window:
            window.destroy()
            window = None

    def enter(event):
        nonlocal pending
        hide(event)
        pending = button.after(400, show)

    button.bind("<Enter>", enter)
    button.bind("<Leave>", hide)
    button.bind("<ButtonPress>", hide)


def choose_action(parent, title, prompt, choices):
    window = tk.Toplevel(parent)
    window.title(title)
    window.transient(parent)
    window.resizable(False, False)
    frame = ttk.Frame(window, padding=16)
    frame.pack()
    result = None

    def choose(value):
        nonlocal result
        result = value
        window.destroy()

    ttk.Label(frame, text=prompt, wraplength=440).pack(anchor="w", pady=(0,12))
    for value, label in choices:
        ttk.Button(frame, text=label, command=lambda v=value: choose(v)).pack(fill="x", pady=2)
    ttk.Button(frame, text="Cancel", command=window.destroy).pack(anchor="e", pady=(10,0))
    window.bind("<Escape>", lambda _: window.destroy())
    window.grab_set()
    parent.wait_window(window)
    return result


class RemoveModels(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.title("Remove products")
        self.transient(app)
        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Select products. Hold Ctrl or Shift to select more than one.").pack(anchor="w")
        panel = ttk.Frame(frame)
        panel.pack(fill="both", expand=True, pady=10)
        self.listing = tk.Listbox(panel, selectmode="extended", exportselection=False)
        scroll = ttk.Scrollbar(panel, command=self.listing.yview)
        scroll.pack(side="right",fill="y")
        self.listing.configure(yscrollcommand=scroll.set)
        self.listing.pack(side="left",fill="both",expand=True)
        for i,model in enumerate(app.project.models,1):
            self.listing.insert("end", f"{i} · {model.section.name}")
        self.listing.selection_set(app.project.active)
        self.listing.see(app.project.active)
        footer = ttk.Frame(frame)
        footer.pack(fill="x")
        ttk.Button(footer,text="Cancel",command=self.destroy).pack(side="left")
        ttk.Button(footer,text="Remove selected…",command=self.confirm).pack(side="right")
        self.bind("<Escape>",lambda _: self.destroy())
        self.grab_set()

    def confirm(self):
        indices = self.listing.curselection()
        if not indices:
            return
        names = "\n".join(self.listing.get(i) for i in indices[:6])
        if len(indices)>6:
            names += f"\n… and {len(indices)-6}."
        if not messagebox.askyesno("Confirm removal",
                f"Remove {len(indices)} product(s) from the project?\n\n{names}", parent=self, default="no"):
            return
        app = self.master
        if app.project.active not in indices and not app.flush():
            return
        app.project.remove_models(indices)
        app.mark_dirty()
        self.destroy()
        app.show_project()


class ExportDialog(tk.Toplevel):
    def __init__(self, app, all_models=False):
        super().__init__(app)
        self.app = app
        self.title("Export products")
        self.transient(app)
        self.resizable(False, False)
        frame = ttk.Frame(self,padding=18)
        frame.pack(fill="both")
        self.format = tk.StringVar(value="PNG")
        self.dpi = tk.StringVar(value=str(round(app.fig.dpi)))
        self.transparent = tk.BooleanVar(value=False)
        self.scope = tk.StringVar(value="all" if all_models else "current")
        ttk.Label(frame,text="Export products",style="Title.TLabel").grid(columnspan=2,sticky="w",pady=(0,8))
        ttk.Label(frame,text="Format").grid(row=1,column=0,sticky="w")
        box = ttk.Combobox(frame,textvariable=self.format,values=FORMATS,state="readonly",width=24)
        box.grid(row=1,column=1,sticky="ew")
        box.bind("<<ComboboxSelected>>", self.adjust)
        ttk.Label(frame,text="Resolution (DPI)").grid(row=2,column=0,sticky="w",pady=6)
        self.entry = ttk.Entry(frame,textvariable=self.dpi,width=12)
        self.entry.grid(row=2,column=1,sticky="ew")
        self.check = ttk.Checkbutton(frame,text="Transparent background",variable=self.transparent)
        self.check.grid(columnspan=2,sticky="w")
        for value, text in (("current","Current product only"), ("all", f"All products ({len(app.project.models)})"),
                            ("selected","Selected products")):
            ttk.Radiobutton(frame, text=text, variable=self.scope, value=value,
                            command=self.adjust).grid(columnspan=2,sticky="w")
        self.pdf_mode=tk.StringVar(value="separate")
        self.pdf_modes=ttk.Frame(frame)
        self.pdf_modes.grid(columnspan=2,sticky="w")
        for key in ("single","separate"):
            ttk.Radiobutton(self.pdf_modes,text="Single file" if key=="single" else "Separate files",
                            value=key,variable=self.pdf_mode).pack(side="left")
        self.pick_panel = ttk.Frame(frame)
        self.pick_panel.grid(columnspan=2, sticky="ew")
        self.picker = tk.Listbox(self.pick_panel, selectmode="multiple", exportselection=False, height=5)
        scroll = ttk.Scrollbar(self.pick_panel, command=self.picker.yview)
        self.picker.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.picker.pack(fill="both", expand=True)
        for i, model in enumerate(app.project.models, 1):
            self.picker.insert("end", f"{i} · {model.section.name}")
        self.picker.selection_set(app.project.active)
        self.include_name = tk.BooleanVar(self, False)
        self.title_check = ttk.Checkbutton(frame, text="Show product name above plot", variable=self.include_name)
        self.title_check.grid(columnspan=2, sticky="w")
        self.note = tk.StringVar()
        ttk.Label(frame,textvariable=self.note,wraplength=340,style="Muted.TLabel").grid(columnspan=2,sticky="w",pady=10)
        ttk.Button(frame,text="Save as…",command=self.save).grid(columnspan=2,sticky="e")
        self.adjust()
        self.grab_set()
        self.bind("<Escape>", lambda _: self.destroy())

    def adjust(self, *_):
        fmt = self.format.get()
        if fmt=="PDF" and self.scope.get()!="current":
            self.pdf_modes.grid()
        else:
            self.pdf_modes.grid_remove()
        self.title_check.state(["disabled" if fmt in ("GRD", "GRD (512-byte header)") else "!disabled"])
        if self.scope.get() == "selected":
            self.pick_panel.grid()
        else:
            self.pick_panel.grid_remove()
        if fmt in ("JPEG","DXF","GRD","GRD (512-byte header)","PRSMOD"):
            self.transparent.set(False)
        self.entry.configure(state="disabled" if fmt in ("DXF","GRD","GRD (512-byte header)","PRSMOD") else "normal")
        self.check.configure(state="disabled" if fmt in ("JPEG","DXF","GRD","GRD (512-byte header)","PRSMOD") else "normal")
        self.note.set({"GRD (512-byte header)":"Binary grid with a 512-byte header. Stores node coordinates, property values and NoData.",
                       "GRD":"DSRB binary grid with node coordinates, property values and NoData.",
                       "PRSMOD":"Editable product with grid, layers, display settings and a preview.",
                       "DXF":"Vector drawing with solid hatches and editable layers.",
                       "JPEG":"JPEG uses an opaque background.",
                       "PDF":"PDF preserves vector elements. DPI applies to rasterized elements.",
                       "SVG":"SVG preserves vector elements. DPI applies to rasterized elements."
                       }.get(fmt,"The file preserves the current product view."))

    def save(self):
        from .exportacao import export_model, export_project
        fmt = self.format.get().lower()
        if fmt == "grd (512-byte header)":
            fmt = "geosoft grd"
        try:
            dpi = int(self.dpi.get()) if fmt not in ("dxf","grd","geosoft grd","prsmod") else 100
            if dpi < 1:
                raise ValueError
        except ValueError:
            messagebox.showerror("Resolution", "Enter a positive whole number for DPI.",parent=self)
            return
        if self.scope.get() != "current":
            indices = self.picker.curselection() if self.scope.get() == "selected" else range(len(self.app.project.models))
            if not indices:
                messagebox.showerror("Export products", "Select at least one product.", parent=self)
                return
            if fmt=="pdf" and self.pdf_mode.get()=="single":
                from .exportacao import export_pdf
                dest=filedialog.asksaveasfilename(parent=self,defaultextension=".pdf",filetypes=[("PDF","*.pdf")])
                if dest:
                    try:
                        export_pdf(self.app.project,self.app.fig,indices,dest,dpi,self.transparent.get(),self.include_name.get())
                    except Exception as exc:
                        messagebox.showerror("Export products",str(exc),parent=self)
                        return
                    self.completed(dest)
                return
            folder = filedialog.askdirectory(parent=self, title="Select a parent folder for the exported files")
            if not folder:
                return
            def progress(i, name):
                self.note.set(f"Exporting {i}/{len(indices)} · {name}")
                self.update_idletasks()
            try:
                result = export_project(self.app.project, self.app.fig, folder, fmt, dpi,
                                        self.transparent.get(), progress, indices, self.include_name.get())
            except Exception as exc:
                messagebox.showerror("Export all products",str(exc),parent=self)
                return
            self.app.status.set(f"{len(indices)} products exported · {result}")
            self.completed(str(result))
            return
        extensions = {"geosoft grd":"*.grd","jpeg":"*.jpg *.jpeg","tiff":"*.tif *.tiff"}.get(fmt,"*."+fmt)
        filename = filedialog.asksaveasfilename(parent=self, initialfile=self.app.section.name,
                         defaultextension=extensions.split()[0][1:], filetypes=[(self.format.get(),extensions)])
        if not filename:
            return
        if Path(filename).suffix.lower() not in [v[1:] for v in extensions.split()]:
            messagebox.showerror("Format", "The file extension must match the selected format.",parent=self)
            return
        try:
            result=export_model(self.app.project, self.app.fig, self.app.project.active, filename, fmt, dpi, self.transparent.get(), self.include_name.get())
        except Exception as exc:
            messagebox.showerror("Export product", str(exc),parent=self)
            return
        self.app.status.set(f"Product exported · {Path(filename).name}")
        self.completed(str(result or filename))

    def completed(self, destination):
        self.destroy()
        messagebox.showinfo("Export complete", f"Export complete.\n\n{destination}", parent=self.app)
