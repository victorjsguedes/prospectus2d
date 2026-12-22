import tkinter as tk
from tkinter import ttk, colorchooser, messagebox
from . import themed_dialog as simpledialog
from copy import deepcopy
import math
from matplotlib import colormaps
from .layers import AXES, PRODUCT_KEYS, detach
from .layer_import import AddLayer
from .dialogos import tooltip

class Panel:
    def __init__(self,app,parent):
        self.app=app
        self.layer=None
        holder=ttk.Frame(parent)
        holder.grid(columnspan=2,sticky="ew")
        holder.columnconfigure(0,weight=1)
        self.tree=ttk.Treeview(holder,columns=("name",),show="tree headings",height=5,selectmode="browse")
        self.tree.heading("#0",text="On")
        self.tree.column("#0",width=38,stretch=False)
        self.tree.heading("name",text="Layer")
        self.tree.column("name",width=108)
        self.tree.grid(row=0,column=0,sticky="nsew")
        scroll=ttk.Scrollbar(holder,command=self.tree.yview)
        scroll.grid(row=0,column=1,sticky="ns")
        self.tree.configure(yscrollcommand=scroll.set)
        buttons=ttk.Frame(holder)
        buttons.grid(row=0,column=2,padx=(3,0))
        for label,command in (("Add",self.add),("Remove",self.remove),("Move up",lambda:self.move(-1)),("Move down",lambda:self.move(1))):
            symbol={"Add":"+","Remove":"−","Move up":"↑","Move down":"↓"}[label]
            button=ttk.Button(buttons,text=symbol,width=3,command=command)
            button.pack(fill="x")
            tooltip(button,label)
        self.tree.bind("<ButtonRelease-1>",self.click)
        self.tree.bind("<KeyRelease-Up>",self.click)
        self.tree.bind("<KeyRelease-Down>",self.click)
        self.tree.bind("<space>",self.toggle)
        self.menu=tk.Menu(self.tree,tearoff=False)
        self.menu.add_command(label="Apply current layer properties to…",command=lambda:share(app,False))
        self.menu.add_command(label="Copy to…",command=self.copy_to)
        self.menu.add_command(label="Rename…",command=self.rename)
        self.menu.add_command(label="Export layer…",command=self.export)
        self.tree.bind("<Button-3>",self.context_menu)
        self.options=ttk.Frame(parent)
        self.options.grid(columnspan=2,sticky="ew")
        self.options.columnconfigure(1,weight=1)

    @property
    def model(self):
        return self.app.project.models[self.app.project.active]

    def refresh(self):
        layers=self.model.layers
        if self.layer not in layers:
            self.layer=next((l for l in layers if l.kind=="grid"),next(iter(layers),None))
        self.tree.delete(*self.tree.get_children())
        for i,l in enumerate(layers):
            self.tree.insert("","end",iid=str(i),text="☑" if l.visible else "☐",values=(l.name,))
        if self.layer:
            self.tree.selection_set(str(layers.index(self.layer)))
        self.form()

    def changed(self):
        self.app.mark_dirty()
        self.app.show_project()

    def click(self,event):
        selection=self.tree.selection()
        if selection and self.app.flush():
            self.layer=self.model.layers[int(selection[0])]
            if event.type==tk.EventType.ButtonRelease and self.tree.identify_column(event.x)=="#0":
                self.toggle()
            else:
                self.app.show_project()

    def toggle(self,event=None):
        if self.layer and self.app.flush():
            if self.layer.role in ("samples","topo") and not len(self.layer.points(self.model)):
                return "break"
            if self.layer.kind=="online satellite image" and not self.layer.visible:
                try:
                    from . import satellite
                    satellite.validate(self.model.settings.get("epsg",""),satellite.model_bounds(self.model))
                except ValueError as exc:
                    messagebox.showerror("Satellite image",str(exc),parent=self.app)
                    return "break"
            self.layer.visible=not self.layer.visible
            self.changed()
        return "break"

    def add(self):
        if not self.app.flush():
            return
        additions=AddLayer(self.app,self.model).result
        if additions:
            self.app.add_layers(self.model,additions)

    def remove(self):
        if self.layer and self.app.flush():
            if not messagebox.askyesno("Remove layer",f"Remove {self.layer.name} from this product?",parent=self.app,default="no"):
                return
            detach(self.model,self.layer)
            self.layer=None
            self.changed()

    def context_menu(self,event):
        row=self.tree.identify_row(event.y)
        if row and self.app.flush():
            self.layer=self.model.layers[int(row)]
            self.app.show_project()
            self.menu.tk_popup(event.x_root,event.y_root)
        return "break"

    def copy_to(self):
        from .product_actions import ProductDialog
        if self.layer:
            ProductDialog.show(self.app, "Copy", self.layer)

    def rename(self):
        if not self.layer:
            return
        name=simpledialog.askstring("Rename layer","Layer name",initialvalue=self.layer.name,parent=self.app)
        if name is None:
            return
        if not name.strip():
            messagebox.showerror("Rename layer","Enter a layer name.",parent=self.app)
            return
        self.layer.name=name.strip()
        self.changed()

    def export(self):
        from .layer_export import export_dialog
        if self.layer and self.app.flush():
            export_dialog(self.app,self.model,self.layer)

    def move(self,step):
        if self.layer and self.app.flush():
            layers=self.model.layers
            i=layers.index(self.layer)
            if 0<=i+step<len(layers):
                layers.insert(i+step,layers.pop(i))
                self.changed()

    def form(self):
        app=self.app
        for w in self.options.winfo_children():
            w.destroy()
        l=self.layer
        for w in (app.opacity_frame,app.grid_levels,app.grid_scale):
            if l and l.kind=="grid":
                w.grid()
            else:
                w.grid_remove()
        if not l or l.kind=="grid":
            self.options.grid_remove()
            return
        self.options.grid()
        s=l.style
        frame=self.options
        def field(key,label,default,kind="number",choices=()):
            row=frame.grid_size()[1]
            ttk.Label(frame,text=label).grid(row=row,column=0,sticky="w")
            val=s.get(key,default)
            var=tk.StringVar(frame,str(val))
            def save(value,refresh=False):
                if s.get(key,default)==value:
                    return
                if key=="fill_mode":
                    if value=="Transparent":
                        s["fill_opacity"]=0
                    elif not s.get("fill_opacity",100):
                        s["fill_opacity"]=100
                s[key]=value
                app.mark_dirty()
                app.render()
                if refresh:
                    self.form()
            if kind=="slider":
                box=ttk.Frame(frame)
                percent=ttk.Label(box,width=5,anchor="e",text=f"{float(val):.0f}%")
                percent.pack(side="right")
                def slide(value):
                    value=round(float(value))
                    percent.configure(text=f"{value}%")
                    save(value)
                w=ttk.Scale(box,from_=0,to=100,value=float(val),command=slide)
                w.pack(side="left",fill="x",expand=True)
                box.grid(row=row,column=1,sticky="ew",pady=2)
                return w
            elif kind=="color":
                def pick():
                    c=colorchooser.askcolor(s.get(key,default),parent=app)[1]
                    if c:
                        save(c,True)
                w=ttk.Button(frame,text=val,command=pick)
            elif kind=="check":
                var=tk.BooleanVar(frame,val)
                w=ttk.Checkbutton(frame,variable=var,command=lambda:save(var.get(),key in ("edge_transparent", "key_enabled")))
            elif kind=="radio":
                w=ttk.Frame(frame)
                for value in choices:
                    ttk.Radiobutton(w,text=value,value=value,variable=var,command=lambda:save(var.get(),True)).pack(anchor="w")
            elif choices:
                w=ttk.Combobox(frame,values=choices,textvariable=var,state="readonly",width=14 if key=="label_position" else 11)
                w.bind("<<ComboboxSelected>>",lambda _:save(var.get(),True))
            else:
                w=ttk.Entry(frame,textvariable=var,width=10)
                def commit(_):
                    try:
                        n=int(var.get()) if key=="label_digits" else float(var.get())
                        if key=="label_digits":
                            if not 0<=n<=15:
                                raise ValueError
                        elif not math.isfinite(n) or n<=0:
                            raise ValueError
                        save(n)
                    except ValueError:
                        var.set(str(s.get(key,default)))
                w.bind("<Return>",commit)
                w.bind("<FocusOut>",commit)
            w.grid(row=row,column=1,sticky="ew",pady=2)
            return w
        field("opacity","Opacity (%)",100,"slider")
        if l.kind=="base image":
            from .layer_render import has_alpha
            available = has_alpha(l)
            alpha = field("use_alpha", "Alpha channel", True, "check")
            if not available:
                alpha.state(["disabled", "!selected"])
            field("key_enabled", "Set transparent color", False, "check")
            color = field("key_color", "Transparent color", "#ffffff", "color")
            if not s.get("key_enabled"):
                color.state(["disabled"])
            tooltip(color, "Exact RGB matches become transparent, even with Alpha channel enabled.")
        if l.kind=="online satellite image":
            field("resolution","Resolution","Medium",choices=("Low","Medium","High"))
        if l.kind=="scatter":
            has_z=l.points(self.model).shape[1]>2
            field("connect","Connect points",False,"check")
            field("size","Point size (pt²)",9)
            field("marker","Point style","o",choices=("o","s","^","v","D","+","x","."))
            field("edge_transparent","Transparent edge",False,"check")
            edge=field("edge","Point color (edge)","white","color")
            if s.get("edge_transparent"):
                edge.state(["disabled"])
            modes=("solid","via color map","Transparent") if has_z else ("solid","Transparent")
            field("fill_mode","Point fill","solid","radio",modes)
            if has_z and s.get("fill_mode")=="via color map":
                field("cmap","Color map","jet",choices=sorted(colormaps))
            elif s.get("fill_mode")!="Transparent":
                field("fill","Point color (fill)","#172e36","color")
            slider=field("fill_opacity","Fill opacity (%)",100,"slider")
            if s.get("fill_mode")=="Transparent":
                slider.state(["disabled"])
            if has_z:
                field("labels","Labels",False,"check")
                field("font","Labels font size",9)
                field("label_color","Label color","#000000","color")
                field("label_digits","Label decimals (max.)",2)
        if l.kind in ("polyline","polygon"):
            entry=field("width","Line width (pt)",.8)
            if l.role=="topo" and not self.model.section.topo.size:
                entry.state(["disabled"])
            field("line_style","Line style","-",choices=("-","--","-.",":"))
            field("line","Line color","black","color")
        if l.kind=="polyline":
            field("id_label","ID Label",False,"check")
            field("label_position","Label position","start of line",choices=("start of line","end of line"))
            field("font","Label font size",9)
            field("label_color","Label color","#000000","color")
            field("label_alignment","Label alignment","upper",choices=("upper","lower","center","left","right"))
        if l.kind=="polygon":
            field("pattern","Fill pattern","transparent","radio",("transparent","solid","hatch"))
            if s.get("pattern")=="solid":
                field("fill","Fill color","white","color")
            if s.get("pattern")=="hatch":
                field("hatch","Hatch","/",choices=("/","//","\\","|","-","+","x","o",".","*"))
                field("foreground","Foreground","black","color")
                field("background","Background","white","color")
            if s.get("pattern") in ("solid","hatch"):
                field("background_opacity","Fill opacity (%)",100,"slider")

class Targets(simpledialog.Dialog):
    def __init__(self,parent,title,labels):
        self.labels=labels
        super().__init__(parent,title)
    def body(self,parent):
        self.box=tk.Listbox(parent,selectmode="multiple",width=60,exportselection=False)
        scroll=ttk.Scrollbar(parent,command=self.box.yview)
        self.box.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        self.box.pack(fill="both",expand=True)
        for text in self.labels:
            self.box.insert("end",text)
    def apply(self):
        self.result=self.box.curselection()

def share(app,axes):
    if not app.project.models or not app.flush():
        return
    from .grafico import DEFAULTS
    model=app.panel.model
    layer=app.panel.layer
    targets=[(m,None) for m in app.project.models if m is not model] if axes else [
        (m,l) for m in app.project.models for l in m.layers if layer and l is not layer and l.kind==layer.kind]
    title="Apply current axes properties to…" if axes else "Apply current layer properties to…"
    if not targets:
        messagebox.showinfo(title,"No eligible destinations.",parent=app)
        return
    product_ids={id(m):i for i,m in enumerate(app.project.models,1)}
    labels=[f"{product_ids[id(m)]} · {m.section.name}" + (f" › {m.layers.index(l)+1} · {l.name}" if l else "") for m,l in targets]
    indices=Targets(app,title,labels).result
    if not indices:
        return
    options=app.project.options(model)
    if axes:
        bounds={"xmin","xmax","xtick","ymin","ymax","ytick"}
        keys=AXES.copy()
        if any(options[k] for k in bounds):
            answer=messagebox.askyesnocancel(title,"Include explicit axis limits and tick intervals?",parent=app)
            if answer is None:
                return
            if not answer:
                keys-=bounds
        if model.section.kind=="map" and not messagebox.askyesno(title,"Also apply the source EPSG to destination maps?",parent=app):
            keys.discard("epsg")
        from . import satellite
        try:
            for i in indices:
                m,_=targets[i]
                if "epsg" in keys and options["epsg"] and m.section.kind==model.section.kind=="map":
                    satellite.validate(options["epsg"],satellite.model_bounds(m))
                if "epsg" in keys and not options["epsg"] and model.section.kind==m.section.kind=="map" and any(
                        l.visible and l.kind=="online satellite image" for l in m.layers):
                    raise ValueError(f"{m.section.name} needs an EPSG while satellite imagery is enabled.")
        except ValueError as exc:
            messagebox.showerror(title,str(exc),parent=app)
            return
        for i in indices:
            m,_=targets[i]
            allowed=keys if model.section.kind==m.section.kind else keys-{"epsg","exaggeration","reverse"}
            m.settings.update({k:options[k] for k in allowed})
            m.view=None
    else:
        if layer.kind=="grid":
            style={k:v for k,v in options.items() if k not in PRODUCT_KEYS}
            if layer.role!="primary":
                style.update(layer.style)
            palette,name=app.project.palette(model) if layer.role=="primary" else (layer.levels,layer.palette_name)
        for i in indices:
            m,l=targets[i]
            if l.kind=="grid":
                dest=m if l.role=="primary" else l
                (m.settings if l.role=="primary" else l.style).update({k:v for k,v in style.items() if k in DEFAULTS})
                dest.levels,dest.palette_name=deepcopy(palette),name
            else:
                if l.kind=="base image":
                    for key, default in (("opacity",100), ("key_enabled",False), ("key_color","#ffffff")):
                        l.style[key] = layer.style.get(key, default)
                    from .layer_render import has_alpha
                    if has_alpha(l):
                        l.style["use_alpha"] = layer.style.get("use_alpha", True)
                else:
                    l.style=deepcopy(layer.style)
    app.mark_dirty()
    app.show_project()
