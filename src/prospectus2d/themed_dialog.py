"""Small modal dialogs using the same ttk theme as the main window."""
from math import isfinite
from tkinter import messagebox, simpledialog, ttk


class Dialog(simpledialog.Dialog):
    def buttonbox(self):
        bar = ttk.Frame(self, padding=8)
        bar.pack(fill="x")
        ttk.Button(bar, text="OK", command=self.ok, default="active").pack(side="right")
        ttk.Button(bar, text="Cancel", command=self.cancel).pack(side="right", padx=4)
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)


class _Prompt(Dialog):
    def __init__(self, parent, title, prompt, initialvalue, numeric=False, minvalue=None):
        self.prompt = prompt
        self.initialvalue = initialvalue
        self.numeric = numeric
        self.minvalue = minvalue
        super().__init__(parent, title)

    def body(self, master):
        ttk.Label(master, text=self.prompt).pack(anchor="w", padx=5, pady=4)
        self.entry = ttk.Entry(master, width=32)
        self.entry.pack(fill="x", padx=5)
        self.entry.insert(0, self.initialvalue)
        self.entry.select_range(0, "end")
        return self.entry

    def validate(self):
        value = self.entry.get()
        if self.numeric:
            try:
                value = float(value)
                if not isfinite(value) or (self.minvalue is not None and value < self.minvalue):
                    raise ValueError
            except ValueError:
                messagebox.showwarning(self.title(), "Enter a valid number within range.", parent=self)
                return False
        self.result = value
        return True


def askstring(title, prompt, *, parent, initialvalue=""):
    return _Prompt(parent, title, prompt, initialvalue).result


def askfloat(title, prompt, *, parent, minvalue=None):
    return _Prompt(parent, title, prompt, "", numeric=True, minvalue=minvalue).result
