"""Export the current view of the figure on the canvas."""
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from .layer_render import render_product
from .model_io import save_model
from .grid_io import write_grid


def export(fig, filename, fmt, dpi, transparent=False):
    dest = Path(filename)
    with NamedTemporaryFile(dir=dest.parent, suffix="."+fmt, delete=False) as handle:
        temp = Path(handle.name)
    try:
        fig.canvas.draw()
        if fmt == "dxf":
            from .cad import write_dxf
            write_dxf(fig, temp)
        else:
            if fmt in ("png","jpeg","tiff") and fig.get_figwidth()*fig.get_figheight()*dpi*dpi > 100_000_000:
                raise ValueError("The image exceeds 100 million pixels. Reduce the DPI.")
            layout = fig.get_layout_engine()
            try:
                fig.set_layout_engine("none")
                fig.savefig(temp, format=fmt, dpi=dpi, transparent=transparent and fmt!="jpeg",
                            bbox_inches=None)
            finally:
                fig.set_layout_engine(layout)
        os.replace(temp, dest)
    finally:
        temp.unlink(missing_ok=True)


def product_figure(project,current,index,include_name=False):
    model=project.models[index]
    fig=Figure(figsize=current.get_size_inches(),dpi=current.dpi,layout="constrained")
    FigureCanvasAgg(fig)
    options=project.options(model)
    spans=project.spatial_spans(options,model)
    ax=render_product(fig,model,options,project.palette(model)[0],value_range=project.layer_range(model,options),spans=spans)
    if include_name:
        ax.set_title(model.section.name,parse_math=False)
    if model.view and spans is None:
        ax.set_xlim(sorted(model.view[0],reverse=options["reverse"]))
        ax.set_ylim(*model.view[1])
    return fig

def export_pdf(project,current,indices,path,dpi,transparent,include_name):
    from matplotlib.backends.backend_pdf import PdfPages
    with NamedTemporaryFile(dir=Path(path).parent,suffix=".pdf",delete=False) as tmp:
        name=Path(tmp.name)
    try:
        with PdfPages(name) as pdf:
            for i in indices:
                fig=product_figure(project,current,i,include_name)
                pdf.savefig(fig,dpi=dpi,transparent=transparent)
                fig.clear()
        os.replace(name,path)
    finally:
        name.unlink(missing_ok=True)

def export_model(project, current, index, path, fmt, dpi, transparent, include_name=False):
    from .layers import grids
    model=project.models[index]
    if fmt in ("grd","geosoft grd"):
        visible=grids(model)
        if not visible:
            raise ValueError("No visible grid layers to export.")
        if len(visible)==1:
            write_grid(path,visible[0].grid(model),geosoft=fmt=="geosoft grd")
            return path
        path=Path(path)
        # Publish the complete set together and keep existing exports intact.
        folder=path.with_suffix("")
        suffix=1
        while folder.exists():
            suffix+=1
            folder=path.with_name(f"{path.stem} ({suffix})")
        with TemporaryDirectory(dir=path.parent) as temp:
            stage=Path(temp)/"grids"
            stage.mkdir()
            for n,layer in enumerate(visible,1):
                stem=re.sub(r'[<>:"/\\|?*\x00-\x1f]',"_",layer.name)[:80].rstrip(" .")
                write_grid(stage/f"{n:03d} - {stem}.grd",layer.grid(model),geosoft=fmt=="geosoft grd")
            stage.rename(folder)
        return folder
    fig=product_figure(project,current,index,include_name)
    if fmt == "prsmod":
        save_model(path, project, index, fig)
    else:
        export(fig, path, fmt, dpi, transparent)


def export_project(project, current, folder, fmt, dpi, transparent, progress, indices=None, include_name=False):
    parent = Path(folder)
    ext = {"geosoft grd":"grd","jpeg":"jpg","tiff":"tif"}.get(fmt,fmt)
    with TemporaryDirectory(dir=parent) as temp:
        stage = Path(temp)/"sections"
        stage.mkdir()
        selected = range(len(project.models)) if indices is None else indices
        if not selected:
            raise ValueError("Select at least one product.")
        for number, i in enumerate(selected, 1):
            name = project.models[i].section.name
            progress(number, name)
            # The index preserves order and distinguishes duplicate project names.
            stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)[:100].rstrip(" .")
            path = stage/f"{i+1:03d} - {stem}.{ext}"
            try:
                export_model(project, current, i, path, fmt, dpi, transparent, include_name)
            except Exception as exc:
                raise ValueError(f"Product {name}: {exc}") from exc
        index = 1
        dest = parent/"Exported products"
        while dest.exists():
            index += 1
            dest = parent/f"Exported products ({index})"
        stage.rename(dest)
        return dest
