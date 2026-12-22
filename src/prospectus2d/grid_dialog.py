"""Project product selection for calculations and property copies."""
import tkinter as tk
from tkinter import messagebox, ttk
from . import themed_dialog as simpledialog

from .grid_picker import GridPicker
from . import grid_math
from .model_tools import names, ready


def model_list(parent, mode):
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True, pady=4)
    box = tk.Listbox(frame, height=6, width=44, selectmode=mode, exportselection=False)
    scroll = ttk.Scrollbar(frame, command=box.yview)
    box.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    box.pack(fill="both", expand=True)
    return box


def grid_dialog(app):
    if ready(app, "Grid math"):
        GridMath(app, "Grid math")


class GridMath(simpledialog.Dialog):
    def body(self, parent):
        app = self.parent
        self.labels = names(app)
        self.inputs = []
        self.operation = self.combo(parent, "Operation", ("Gradient", "Arithmetic", "Filter"))
        self.operation.bind("<<ComboboxSelected>>", self.toggle)
        ttk.Label(parent, text="Result product name (blank for automatic)").pack(anchor="w", pady=(6, 0))
        self.result_name = ttk.Entry(parent)
        self.result_name.pack(fill="x")
        self.grad = ttk.Frame(parent)
        self.arith = ttk.Frame(parent)
        self.model = self.combo(self.grad, "Product", self.labels, app.project.active)
        self.gradient_grid=self.grid_choice(self.grad,self.model)
        self.direction = self.combo(self.grad, "Gradient direction", grid_math.GRADIENT_DIRECTIONS)
        self.model.bind("<<ComboboxSelected>>", self.update_directions,add="+")
        self.update_directions()
        self.filters = ttk.Frame(parent)
        self.filter_model = self.combo(self.filters, "Product", self.labels, app.project.active)
        self.filter_grid=self.grid_choice(self.filters,self.filter_model)
        self.filter_type = self.combo(self.filters, "Filter type", ("Median",))
        ttk.Label(self.filters, text="Kernel size (odd, 1–31 nodes per side)").pack(anchor="w", pady=(6, 0))
        self.kernel = ttk.Entry(self.filters)
        self.kernel.insert(0, "3")
        self.kernel.pack(fill="x")
        self.variables=ttk.Frame(self.arith)
        self.variables.pack(fill="x")
        buttons=ttk.Frame(self.arith)
        buttons.pack(fill="x")
        ttk.Button(buttons,text="+",command=self.add).pack(side="left")
        ttk.Button(buttons,text="Remove last",command=self.remove).pack(side="left")
        self.master_box = self.combo(self.arith, "Master grid (X and Y)", ())
        ttk.Label(self.arith, text="Formula").pack(anchor="w")
        self.expression = ttk.Entry(self.arith, width=45)
        self.expression.pack(fill="x")
        self.expression.insert(0, "a")
        ttk.Label(self.arith, text="Example: a/3 + 2*b + c**0.5").pack(anchor="w")

        self.toggle()
        return self.operation

    def combo(self, parent, label, choices, index=0):
        ttk.Label(parent, text=label).pack(anchor="w", pady=(6, 0))
        combo = ttk.Combobox(parent, values=choices, width=40, state="readonly")
        combo.pack(fill="x")
        if choices:
            combo.current(index)
        return combo

    def toggle(self, _=None):
        self.grad.pack_forget()
        self.arith.pack_forget()
        self.filters.pack_forget()
        panels = {"Gradient": self.grad, "Arithmetic": self.arith, "Filter": self.filters}
        panels[self.operation.get()].pack(fill="both", expand=True)

    def update_directions(self, _=None):
        section = self.parent.project.models[self.model.current()].section
        choices = [d for d in grid_math.GRADIENT_DIRECTIONS if d != "Vertical" or section.kind == "map"]
        self.direction.configure(values=choices)
        if self.direction.get() not in choices:
            self.direction.current(0)

    def grid_choice(self,parent,box):
        host=ttk.Frame(parent)
        host.pack(fill="x")
        picker=GridPicker(host,self.parent.project.models,box)
        picker.grid(sticky="ew")
        picker.refresh()
        return picker

    def refresh_master(self):
        labels=[f"{grid_math.variable(i)} = {box.get()}" for i,(_,box,_) in enumerate(self.inputs)]
        old=self.master_box.current()
        self.master_box.configure(values=labels)
        if labels:
            self.master_box.current(min(max(0,old),len(labels)-1))
        else:
            self.master_box.set("")

    def add(self):
        row=ttk.Frame(self.variables)
        row.pack(fill="x")
        box=self.combo(row,grid_math.variable(len(self.inputs)),self.labels,self.parent.project.active)
        picker=self.grid_choice(row,box)
        self.inputs.append((row,box,picker))
        box.bind("<<ComboboxSelected>>",lambda _:self.refresh_master(),add="+")
        self.refresh_master()

    def remove(self):
        if self.inputs:
            row,_,_=self.inputs.pop()
            row.destroy()
            self.refresh_master()

    def validate(self):
        try:
            if self.operation.current() == 0:
                self.output = grid_math.gradient(self.gradient_grid.section(), self.direction.get())
            elif self.operation.get() == "Filter":
                try:
                    size = int(self.kernel.get())
                except ValueError:
                    raise ValueError("Enter an odd whole number for the kernel size.") from None
                self.output = grid_math.median_filter(self.filter_grid.section(), size)
            else:
                if not self.inputs:
                    raise ValueError("Add at least one operand.")
                self.output = grid_math.arithmetic([p.section() for _,_,p in self.inputs],
                                                   self.master_box.current(), self.expression.get().strip())
        except ValueError as exc:
            messagebox.showerror("Grid math", str(exc), parent=self)
            return False
        return True

    def apply(self):
        self.output.name = self.result_name.get().strip() or self.output.name
        if not self.parent.add_sections([self.output]):
            return
        messagebox.showinfo("Grid math", f"Added {self.output.name} to the project.", parent=self.parent)

