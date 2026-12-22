"""Read, edit and write contour level files."""
import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk


from matplotlib import colors
from .dados import color, level_records


def rgb(color):
    red, green, blue = bytes.fromhex(color.removeprefix("#"))
    return f"R{red} G{green} B{blue}"


def level_text(rows, version="LVL2", originals=None):
    if version not in ("LVL2", "LVL3"):
        raise ValueError("Choose LVL2 or LVL3.")
    if len(rows) < 2:
        raise ValueError("Add a second contour to define the first color interval.")
    records = {}
    for index, row in enumerate(rows, 1):
        value, fill, line, style, width, label, *alphas = row
        try:
            value, width = float(value), float(width)
        except ValueError:
            raise ValueError(f"Contour {index}: enter a numeric level and line width.") from None
        if not math.isfinite(value) or not math.isfinite(width) or width < 0.4:
            raise ValueError(f"Contour {index}: enter a finite level and a line width of at least 0.4 pt.")
        if value in records:
            raise ValueError(f"Contour {index}: the level {value:g} is already in use.")
        fa, la = alphas or (255, 255)
        if version == "LVL3":
            try:
                fa, la = int(fa), int(la)
                if not (0 <= fa <= 255 and 0 <= la <= 255):
                    raise ValueError
            except ValueError:
                raise ValueError(f"Contour {index}: opacity must be an integer from 0 to 255.") from None
        line_text, fill_text = rgb(line), rgb(fill)
        if version == "LVL3":
            line_text += f" A{la}"
            fill_text += f" A{fa}"
        flag = int(label)
        mils = f"{width / .072:.15g}"
        bg, pattern, mode = "White", "Solid", "2"
        transform = ["0", "0", "1", "1", "0", "0"]
        original = originals[index-1] if originals else None
        if original:
            source_version, tokens, initial = original
            flag |= int(tokens[1]) & 2
            if width == float(initial[4]):
                mils = tokens[4]
            source_fill = 6 if source_version == "LVL3" else 5
            bg, pattern = tokens[source_fill+1:source_fill+3]
            if source_version == "LVL3":
                transform = tokens[9:]
                if version == "LVL2":
                    rgba = colors.to_rgba(color(bg))
                    bg = rgb(colors.to_hex(rgba))
                    mode = "1" if rgba[3] == 0 else "2"
            else:
                mode = tokens[8]
                if version == "LVL3" and mode == "1":
                    bg = rgb(colors.to_hex(color(bg))) + " A0"
            if source_version == version:
                if (line, str(la)) == (initial[2], str(initial[7])):
                    line_text = tokens[2]
                if (fill, str(fa)) == (initial[1], str(initial[6])):
                    fill_text = tokens[source_fill]
        prefix = f'{value} {flag} "{line_text}" "{style}" {mils}'
        fills = f'"{fill_text}" "{bg}" "{pattern}"'
        records[value] = (f"{prefix} 1 {fills} {' '.join(transform)}" if version == "LVL3"
                          else f"{prefix} {fills} {mode}")
    return "\n".join([version, *(records[key] for key in sorted(records))]) + "\n"


class ContourRow(ttk.Frame):
    def __init__(self, parent, remove):
        super().__init__(parent, padding=(4, 3))
        self.original = None
        self.value = tk.StringVar(self)
        self.width = tk.StringVar(self, "1")
        self.style = tk.StringVar(self, "Solid")
        self.label = tk.BooleanVar(self)
        for col, caption in enumerate(("Level", "Fill color", "Line color", "Line style", "Width (pt)")):
            ttk.Label(self, text=caption).grid(row=0, column=col, sticky="w", padx=3)
        self.alpha_fields = ttk.Frame(self)
        self.alpha_fields.grid(row=2, columnspan=7, sticky="w")
        self.alphas = []
        for caption in ("Fill opacity", "Line opacity"):
            ttk.Label(self.alpha_fields, text=f"{caption} (0–255)").pack(side="left", padx=3)
            var = tk.StringVar(self, "255")
            ttk.Spinbox(self.alpha_fields, from_=0, to=255, width=5, textvariable=var).pack(side="left")
            self.alphas.append(var)
        self.entry = ttk.Entry(self, textvariable=self.value, width=13)
        self.entry.grid(row=1, column=0, padx=3)
        self.fill = self.color_button("Fill", "#176574", 1)
        self.line = self.color_button("Line", "#172F36", 2)
        ttk.Combobox(self, textvariable=self.style, state="readonly", width=8,
                     values=("Solid", "Dash", "Dot")).grid(row=1, column=3, padx=3)
        ttk.Entry(self, textvariable=self.width, width=7).grid(row=1, column=4, padx=3)
        ttk.Checkbutton(self, text="Label", variable=self.label).grid(row=1, column=5)
        ttk.Button(self, text="Remove", command=lambda: remove(self)).grid(row=1, column=6)

    def color_button(self, title, initial, column):
        def pick():
            _, selected = colorchooser.askcolor(button.color, parent=self,
                                                 title=f"Choose {title.lower()} color")
            if selected:
                paint(selected)

        def paint(color):
            button.color = color
            swatch.put(color, to=(0, 0, 14, 14))
            button.configure(text=f"{title} {color.upper()}")

        swatch = tk.PhotoImage(master=self, width=14, height=14)
        button = ttk.Button(self, width=12, image=swatch, compound="left", command=pick)
        button.grid(row=1, column=column, padx=3)
        button.paint = paint
        paint(initial)
        return button

    def values(self):
        return (self.value.get(), self.fill.color, self.line.color,
                self.style.get(), self.width.get(), self.label.get(), *(v.get() for v in self.alphas))


class LevelEditor(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Create level file")
        self.transient(parent)
        self.rows = []
        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Contour levels", style="Title.TLabel").pack(anchor="w")
        ttk.Label(frame, text="Enter each level, fill and line colors, line style and width (pt). "
                  "Two levels define one interval.", wraplength=580).pack(anchor="w", pady=(2, 10))
        controls = ttk.Frame(frame)
        controls.pack(fill="x", pady=(0, 8))
        ttk.Label(controls, text="File format").pack(side="left")
        self.version = tk.StringVar(self, "LVL2")
        self.version.trace_add("write", self.show_alpha)
        ttk.Combobox(controls, textvariable=self.version, values=("LVL2", "LVL3"),
                     state="readonly", width=6).pack(side="left", padx=6)
        ttk.Button(controls, text="Open level file…", command=self.open_file).pack(side="right")
        panel = ttk.Frame(frame)
        panel.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(panel, height=180, highlightthickness=0, bg="white")
        scrollbar = ttk.Scrollbar(panel, command=self.canvas.yview)
        scrollbar.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.listing = ttk.Frame(self.canvas)
        self.canvas.create_window(0, 0, window=self.listing, anchor="nw")
        self.listing.bind("<Configure>", lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        footer = ttk.Frame(frame, padding=(0, 12, 0, 0))
        footer.pack(fill="x")
        ttk.Button(footer, text="Add contour", command=self.add).pack(side="left")
        ttk.Button(footer, text="Save level file…", command=self.save).pack(side="right")
        ttk.Button(footer, text="Cancel", command=self.destroy).pack(side="right", padx=6)
        self.add()
        self.canvas.configure(width=self.listing.winfo_reqwidth())
        self.minsize(self.winfo_reqwidth(), 230)
        self.bind("<Escape>", lambda _: self.destroy())
        self.grab_set()

    def add(self):
        row = ContourRow(self.listing, self.remove)
        self.rows.append(row)
        self.show_alpha()
        row.pack(anchor="w")
        self.update_idletasks()
        self.canvas.yview_moveto(1)
        row.entry.focus_set()

    def show_alpha(self, *_):
        for row in self.rows:
            if self.version.get() == "LVL3":
                row.alpha_fields.grid()
            else:
                row.alpha_fields.grid_remove()

    def open_file(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Level files", "*.lvl")])
        if not path:
            return
        try:
            version, records = level_records(path)
        except (ValueError, OSError) as exc:
            messagebox.showerror("Contour levels", str(exc), parent=self)
            return
        for row in self.rows[:]:
            self.remove(row)
        self.version.set(version)
        for level, tokens in records:
            self.add()
            row = self.rows[-1]
            row.value.set(str(level.value))
            row.width.set(str(level.width))
            row.style.set(tokens[3])
            row.label.set(level.label)
            for button, alpha, token in zip((row.fill, row.line), row.alphas,
                                          (tokens[6 if version == "LVL3" else 5], tokens[2])):
                rgba = colors.to_rgba(color(token))
                button.paint(colors.to_hex(rgba))
                alpha.set(str(round(rgba[3]*255)))
            row.original = version, tokens, row.values()

    def remove(self, row):
        self.rows.remove(row)
        row.destroy()

    def save(self):
        try:
            data = level_text([row.values() for row in self.rows], self.version.get(),
                              [row.original for row in self.rows])
        except ValueError as exc:
            messagebox.showerror("Contour levels", str(exc), parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self, title="Save contour levels",
                                            defaultextension=".lvl", filetypes=[("Level files", "*.lvl")])
        if not path:
            return
        temp = None
        try:
            with NamedTemporaryFile(mode="w", encoding="ascii", dir=Path(path).parent, delete=False) as stream:
                temp = Path(stream.name)
                stream.write(data)
            os.replace(temp, path)
        except OSError as exc:
            messagebox.showerror("Could not save level file", str(exc), parent=self)
            return
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        self.master.status.set(f"Contour levels saved · {path}")
        messagebox.showinfo("Contour levels saved", f"Contour levels saved to\n{path}", parent=self)
        self.destroy()

