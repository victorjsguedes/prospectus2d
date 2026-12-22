"""A layer selector accompanying a product combobox."""
from tkinter import ttk, messagebox
from . import themed_dialog as simpledialog
from .layers import grids

class GridPicker(ttk.Frame):
    def __init__(self,parent,products,product_box,on_change=None):
        super().__init__(parent)
        self.products=products
        self.product_box=product_box
        self.on_change=on_change
        ttk.Label(self,text="Grid layer").pack(side="left",padx=(0,4))
        self.box=ttk.Combobox(self,state="readonly")
        self.box.pack(side="left",fill="x",expand=True)
        self.box.bind("<<ComboboxSelected>>",self.changed)
        product_box.bind("<<ComboboxSelected>>",self.refresh,add="+")
        self.items=[]
    def refresh(self,event=None):
        index=self.product_box.current()
        self.model=self.products[index] if 0<=index<len(self.products) else None
        self.items=grids(self.model) if self.model else []
        self.box.configure(values=[f"{i+1} · {l.name}" for i,l in enumerate(self.items)])
        if self.items:
            self.box.current(0)
        else:
            self.box.set("")
        if len(self.items)>1:
            self.grid()
        else:
            self.grid_remove()
        self.changed()
    def changed(self,event=None):
        if self.on_change:
            self.on_change()
    def layer(self):
        if not self.items:
            raise ValueError("Select a product with a visible grid layer.")
        return self.items[self.box.current()]
    def section(self):
        return self.layer().grid(self.model)


class GridTarget(simpledialog.Dialog):
    def __init__(self,app,title):
        self.app=app
        super().__init__(app,title)
    def body(self,frame):
        from .model_tools import names
        ttk.Label(frame,text="Product").grid(row=0,column=0)
        box=ttk.Combobox(frame,values=names(self.app),state="readonly",width=40)
        box.grid(row=0,column=1)
        box.current(self.app.project.active)
        self.picker=GridPicker(frame,self.app.project.models,box)
        self.picker.grid(row=1,column=1)
        self.picker.refresh()
    def validate(self):
        try:
            self.result=(self.picker.product_box.current(),self.picker.layer())
        except ValueError as exc:
            messagebox.showinfo("Grid layer",str(exc),parent=self)
            return False
        return True
