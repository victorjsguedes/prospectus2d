"""Window identity and native ttk styling for Prospectus2D."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk

import sv_ttk

BG = "#f3f3f3"
WHITE = "#FFFFFF"
INK = "#202020"
TEAL = "#125665"
COPPER = "#97552F"


def configure_window(root):
    root.iconbitmap(default=str(Path(__file__).with_name("icons") / "prospectus2d.ico"))
    root.configure(bg=BG)
    style = ttk.Style(root)
    sv_ttk.set_theme("light", root=root)
    style.configure(".", font=("Segoe UI", 10), background=WHITE, foreground=INK)
    style.configure("Title.TLabel", font=("Segoe UI Semibold", 17))
    style.configure("Bold.TLabel", font=("Segoe UI Semibold", 10))
    style.configure("Muted.TLabel", foreground="#526970", font=("Segoe UI", 9))
    style.configure("Ribbon.Toolbutton", padding=(5, 4))
    style.configure("Command.Toolbutton", padding=(8, 3), font=("Segoe UI", 10))
    style.configure("Status.TLabel", font=("Segoe UI", 9), foreground="#505050", background=BG)
    style.configure("Status.TFrame", background=BG)
    style.configure("TNotebook.Tab", padding=(6, 4))
    style.configure("Treeview.Heading", font=("Segoe UI Semibold", 10))


REPOSITORY = "https://github.com/victorjsguedes/prospectus2d"


def show_help(parent, version):
    import webbrowser
    from PIL import Image, ImageTk

    dialog = tk.Toplevel(parent)
    dialog.withdraw()
    dialog.title("Help")
    dialog.transient(parent)
    dialog.resizable(False, False)
    body = ttk.Frame(dialog, padding=(26, 22))
    body.pack(fill="both", expand=True)
    with Image.open(Path(__file__).with_name("icons") / "logo.png") as logo:
        dialog.logo = ImageTk.PhotoImage(logo.resize((86, 86), Image.Resampling.LANCZOS), master=dialog)
    ttk.Label(body, image=dialog.logo).grid(row=0, column=0, rowspan=3, sticky="n", padx=(0, 22))
    ttk.Label(body, text=f"Prospectus2D v{version}", style="Title.TLabel").grid(row=0, column=1, sticky="w")
    description = "Contouring and gridding software: from scattered points to finished sections and maps."
    ttk.Label(body, text=description, wraplength=410).grid(row=1, column=1, sticky="w", pady=12)
    ttk.Label(body, text="License: GNU GPLv3.").grid(row=2, column=1, sticky="w")
    ttk.Separator(body).grid(row=3, columnspan=2, sticky="ew", pady=18)
    ttk.Label(body, text="For more information, visit the project's online repository:").grid(
        row=4, columnspan=2, sticky="w")
    link = ttk.Label(body, text=REPOSITORY, foreground="#075ba6", cursor="hand2",
                     font=("Segoe UI", 10, "underline"), takefocus=True)
    link.grid(row=5, columnspan=2, sticky="w", pady=(4, 18))
    for key in ("<Button-1>", "<Return>", "<space>"):
        link.bind(key, lambda event: webbrowser.open(REPOSITORY))
    ok = ttk.Button(body, text="OK", command=dialog.destroy, style="Accent.TButton")
    ok.grid(row=6, column=1, sticky="e")
    ok.bind("<Return>", lambda event: dialog.destroy())
    dialog.bind("<Escape>", lambda event: dialog.destroy())
    dialog.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - dialog.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - dialog.winfo_reqheight()) // 2
    dialog.geometry(f"+{x}+{y}")
    dialog.deiconify()
    dialog.grab_set()
    ok.focus_set()
    return dialog


class MenuStrip(ttk.Frame):
    """Keep one drop-down inside the main window, above the plotting canvas."""

    def __init__(self, parent, **options):
        super().__init__(parent, **options)
        self.buttons = []
        self.entries = []
        self._blank = tk.PhotoImage(master=self, width=22, height=22)
        self.active = None
        self.panel = None
        parent.bind("<F10>", lambda event: self.open(0), add="+")
        parent.bind("<ButtonPress>", self._outside, add="+")
        parent.bind("<FocusOut>", self._lost_focus, add="+")

    def add_menu(self, label):
        index = len(self.buttons)
        def toggle():
            if self.active == index and not self.hovered:
                self.close()
            else:
                self.open(index)

        button = self.add_command(label, toggle)
        self.buttons.append(button)
        self.entries.append([])
        button.bind("<Enter>", lambda e: self._hover(index))
        for key in ("<Down>", "<Return>"):
            button.bind(key, lambda e: self.open(index))
        self.master.bind(f"<Alt-KeyPress-{label[0].lower()}>", lambda e: self.open(index), add="+")
        return MenuEntries(self.entries[index])

    def add_command(self, label, command):
        button = ttk.Button(self, text=label, style="Command.Toolbutton", command=command, takefocus=True)
        button.pack(side="left")
        return button

    def _hover(self, index):
        if self.panel and self.active != index:
            self.open(index)
            self.hovered = True

    def _outside(self, event):
        if not self.panel or event.widget in self.buttons:
            return
        if not str(event.widget).startswith(str(self.panel) + "."):
            self.close()

    def _lost_focus(self, event):
        if self.panel and event.widget == self.panel:
            self.close(restore=False)

    def close(self, restore=True):
        if self.panel:
            button = self.buttons[self.active]
            button.state(["!selected"])
            panel, self.panel, self.active = self.panel, None, None
            panel.destroy()
            if restore:
                button.focus_set()
        return "break"

    def open(self, index):
        self.close(restore=False)
        button = self.buttons[index]
        button.state(["selected"])
        self.active = index
        self.hovered = False
        panel = self.panel = tk.Frame(self.master, bg=WHITE, highlightthickness=1,
                                      highlightbackground="#cbd4df", highlightcolor="#cbd4df")
        self.rows = []
        has_icons = any(item and item[3] for item in self.entries[index])
        for entry in self.entries[index]:
            if entry is None:
                ttk.Separator(panel).pack(fill="x", padx=12, pady=4)
                continue
            label, shortcut, command, icon = entry
            row = tk.Frame(panel, bg=WHITE)
            row.pack(fill="x", padx=5, pady=(4 if not self.rows else 0, 1))
            marker = tk.Frame(row, width=3, bg=WHITE)
            marker.pack(side="left", fill="y", pady=6)
            if has_icons:
                image = self.master.icons[icon][0] if icon else self._blank
                pictogram = tk.Label(row, image=image, bg=WHITE, bd=0)
                pictogram.pack(side="left", padx=(9, 0))
            name = tk.Label(row, text=label, font=("Segoe UI", 10), fg="#202c3a", bg=WHITE)
            name.pack(side="left", padx=(10, 26), pady=5)
            hint = tk.Label(row, text=shortcut, font=("Segoe UI", 9), fg="#50657a", bg=WHITE)
            hint.pack(side="right", padx=(0, 12))
            for widget in (row, *row.winfo_children()):
                widget.bind("<Enter>", lambda e, i=len(self.rows): self.select(i))
                widget.bind("<ButtonRelease-1>", lambda e, i=len(self.rows): self.invoke(i))
            self.rows.append((row, marker, name, hint, command))
        tk.Frame(panel, bg=WHITE, height=4).pack()
        panel.bind("<Escape>", lambda e: self.close())
        panel.bind("<Tab>", lambda e: self.close())
        for key in ("<Return>", "<space>"):
            panel.bind(key, lambda e: self.invoke(self.current))
        for key, step in (("<Down>", 1), ("<Up>", -1)):
            panel.bind(key, lambda e, d=step: self.select(self.current + d))
        for key, step in (("<Right>", 1), ("<Left>", -1)):
            panel.bind(key, lambda e, d=step: self.open((index + d) % len(self.buttons)))
        panel.bind("<Home>", lambda e: self.select(0))
        panel.bind("<End>", lambda e: self.select(-1))
        self.select(0)
        panel.update_idletasks()
        x = min(button.winfo_rootx() - self.master.winfo_rootx(),
                self.master.winfo_width() - panel.winfo_reqwidth() - 6)
        panel.place(x=max(0, x), y=self.winfo_y() + self.winfo_height())
        panel.lift()
        panel.focus_set()
        return "break"

    def select(self, index):
        self.current = index % len(self.rows)
        for i, (row, marker, name, hint, _) in enumerate(self.rows):
            bg = "#e4f1ff" if i == self.current else WHITE
            for widget in (row, *row.winfo_children()):
                widget.configure(bg=bg)
            marker.configure(bg="#096fd0" if i == self.current else WHITE)
        return "break"

    def invoke(self, index):
        command = self.rows[index][-1]
        self.close()
        command()
        return "break"


class MenuEntries:
    def __init__(self, items):
        self.items = items

    def add_command(self, label, command, accelerator="", icon=None):
        self.items.append((label, accelerator, command, icon))

    def add_separator(self):
        self.items.append(None)
