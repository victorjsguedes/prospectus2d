"""Selection, ordering and destinations for profile exchange operations."""
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from . import themed_dialog as simpledialog

from .dialogos import choose_action
from .grid_dialog import model_list
from .dados import table
from .layer_tools import columns
from .model_tools import names, ready
from . import profile_exchange as exchange


class ModelSelection(simpledialog.Dialog):
    def body(self,parent):
        ttk.Label(parent,text="Select products (Ctrl or Shift for multiple).").pack(anchor="w")
        self.box=model_list(parent,"extended")
        for name in names(self.parent):
            self.box.insert("end",name)
        self.box.selection_set(self.parent.project.active)
        return self.box

    def validate(self):
        if not self.box.curselection():
            messagebox.showinfo(self.title(),"Select at least one product.",parent=self)
            return False
        return True

    def apply(self):
        self.result=self.box.curselection()


def sources(app,title):
    if not ready(app,title):
        return []
    indices=ModelSelection(app,title).result or []
    result=[]
    for i in indices:
        model=app.project.models[i]
        visible=any(l.role=="samples" and l.visible for l in model.layers)
        result.append(model.section if visible else replace(model.section,samples=None))
    return result


def available(app, title, sections, predicate, kind):
    absent = [s.name for s in sections if not predicate(s)]
    if not absent:
        return sections
    details = "\n".join(absent)
    if len(absent) == len(sections):
        messagebox.showinfo(title, f"No {kind} available for:\n{details}", parent=app)
        return []
    if messagebox.askyesno(title, f"These products have no {kind}:\n{details}\n\nSkip them and continue?", parent=app):
        return [s for s in sections if predicate(s)]
    return []


def export_points(app):
    title = "Export original data points"
    sections = available(app, title, sources(app, title), exchange.has_samples, "visible original sample locations")
    if not sections:
        return
    xy_only = [s.name for s in sections if s.sample_values is None]
    if xy_only:
        choice = choose_action(app, title, "Only the original X and Y were saved for these products:\n"
                               + "\n".join(xy_only) + "\nHow should their Z column be exported?",
                               (("blank", "Export coordinates with Z blank"),
                                ("source", "Read measured Z from the original data file(s)…")))
        if not choice:
            return
        if choice == "source":
            resolved = []
            for section in sections:
                if section.sample_values is None:
                    path = filedialog.askopenfilename(parent=app, title=f"Original data file · {section.name}")
                    if not path:
                        return
                    try:
                        mapping = columns(app, path, 0, map_axes=section.kind == 'map')
                        if mapping is None:
                            return
                        xyz, _ = table(path, 3, mapping)
                        section = replace(section, sample_values=exchange.source_values(section.samples, xyz))
                    except (OSError, ValueError) as exc:
                        messagebox.showerror(title, f"{section.name}: {exc}", parent=app)
                        return
                resolved.append(section)
            sections = resolved
    fmt = choose_action(app, title, "Choose the point file format.", [(s, s.upper()) for s in ("txt", "csv", "xlsx")])
    if not fmt:
        return
    mode = "single"
    if len(sections) > 1:
        mode = choose_action(app, title, "How should the selected products be saved?",
                             (("single", "One file" + (" · one worksheet per product" if fmt == "xlsx" else "")),
                              ("separate", "Separate files")))
    if not mode:
        return
    try:
        if mode == "separate":
            folder = filedialog.askdirectory(parent=app, title="Choose the output folder")
            if not folder:
                return
            dest = exchange.separate_files(folder, sections, fmt)
        else:
            dest = filedialog.asksaveasfilename(parent=app, title=title, defaultextension="."+fmt,
                                                filetypes=[(fmt.upper(), "*."+fmt)])
            if not dest:
                return
            if Path(dest).suffix.lower() != "." + fmt:
                raise ValueError(f"Choose a filename ending in .{fmt}.")
            exchange.write_tables(dest, exchange.sample_tables(sections), ("x", "y", "z"))
    except (OSError, ValueError) as exc:
        messagebox.showerror(title, str(exc), parent=app)
        return
    messagebox.showinfo(title, f"Saved original data points for {len(sections)} product(s).\n{dest}", parent=app)
