"""Export one selected layer in its native coordinates."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import filedialog, messagebox
import os
import re

import ezdxf
import numpy as np
from matplotlib import colors
from matplotlib.markers import MarkerStyle
from PIL import Image, ImageDraw

from . import satellite
from .exportacao import export_model
from .layer_render import base_pixels, point_colors
from .layers import Layer, PRODUCT_KEYS
from .profile_exchange import write_tables
from .projeto import Model, Project
from .grid_io import write_grid

VECTOR = ("txt", "csv", "dat", "xlsx", "dxf")
IMAGE = ("tiff", "png")


def formats(kind):
    if kind == "grid":
        return ("prsmod", "grd")
    return IMAGE if kind in ("base image", "online satellite image") else VECTOR


def export_dialog(app, model, layer):
    types = formats(layer.kind)
    path = filedialog.asksaveasfilename(
        parent=app, title="Export layer", defaultextension="." + types[0],
        initialfile=re.sub(r'[<>:"/\\|?*]', "_", layer.name),
        filetypes=[("Excel" if ext == "xlsx" else ext.upper(), "*." + ext) for ext in types])
    if not path:
        return
    try:
        export_layer(Path(path), app.project, model, layer, app.fig)
    except Exception as exc:
        messagebox.showerror("Export layer", str(exc), parent=app)
        return
    messagebox.showinfo("Export layer", f"Layer saved to\n{path}", parent=app)


def export_layer(path, project, model, layer, figure):
    ext = path.suffix.lower()[1:]
    if ext not in formats(layer.kind):
        raise ValueError("Select a supported format for the current layer.")
    if layer.kind == "grid":
        grid = replace(layer.grid(model), name=layer.name)
        if ext == "grd":
            write_grid(path, grid)
            return
        options = project.options(model)
        palette, name = project.palette(model)
        if layer.role != "primary":
            options.update({k: v for k, v in layer.style.items() if k not in PRODUCT_KEYS and k in options})
            palette, name = layer.levels, layer.palette_name
        options.update(satellite=False, samples=False, topo=False)
        single = Model(grid, options, levels=palette, palette_name=name,
                       layers=[Layer("grid", layer.name, role="primary")])
        single.display_context["value_range"] = project.value_range(options)
        export_model(Project([single], 0), figure, 0, path, ext, 100, False)
        return
    with TemporaryDirectory(dir=path.parent) as folder:
        staged = Path(folder) / path.name
        if ext in IMAGE:
            export_image(staged, project, model, layer)
        else:
            points = layer.points(model)
            if not len(points):
                raise ValueError("This layer has no coordinates to export.")
            if ext == "dxf":
                export_dxf(staged, layer, points)
            elif layer.kind == "polyline" and "breaks" in layer.arrays:
                parts = list(layer.line_parts(points))
                if ext == "xlsx":
                    write_tables(staged, parts, ("X", "Y"))
                else:
                    import csv
                    with staged.open("w", newline="", encoding="utf8") as stream:
                        writer = csv.writer(stream, delimiter="," if ext=="csv" else "\t")
                        writer.writerow(("Line ID", "X", "Y"))
                        for name, part in parts:
                            writer.writerows((name, x, y) for x, y in part)
            else:
                headers = ("X", "Y", "Z")[:points.shape[1]]
                write_tables(staged, [(layer.name, points)], headers)
        os.replace(staged, path)


def export_image(path, project, model, layer):
    credit = None
    if layer.kind == "base image":
        pixels, extent = base_pixels(layer), layer.style["extent"]
        image = Image.fromarray(pixels)
    else:
        options = dict(project.options(model), satellite=True,
                       satellite_resolution=layer.style.get("resolution", "Medium"))
        key = satellite.product_key(model, options)
        if key is None:
            raise ValueError("Set the map bounds in Axes before exporting imagery.")
        if key not in satellite.images:
            satellite.remember(key, satellite.fetch(key))
        pixels, extent, credit = satellite.images[key]
        image = Image.fromarray(pixels).copy()
        draw = ImageDraw.Draw(image)
        if draw.textlength(credit) + 8 <= max(image.size) and min(image.size) >= 20:
            upright = image.width >= image.height
            if not upright:
                image = image.transpose(Image.Transpose.ROTATE_90)
            ImageDraw.Draw(image).text((3, 3), credit, fill="white", stroke_width=1, stroke_fill="black")
            if not upright:
                image = image.transpose(Image.Transpose.ROTATE_270)
    if path.suffix.lower() == ".png":
        if credit:
            from PIL.PngImagePlugin import PngInfo
            metadata = PngInfo()
            metadata.add_text("Description", credit)
            image.save(path, pnginfo=metadata)
        else:
            image.save(path)
        return
    import rasterio
    from rasterio.transform import from_bounds
    left, right, bottom, top = extent
    epsg = model.settings.get("epsg", "").strip().upper().removeprefix("EPSG:")
    with rasterio.open(path, "w", driver="GTiff", width=image.width, height=image.height,
                       count=len(image.getbands()), dtype="uint8", crs=layer.style.get("crs") or (f"EPSG:{epsg}" if epsg else None),
                       transform=from_bounds(left, bottom, right, top, image.width, image.height)) as ds:
        ds.write(np.moveaxis(np.asarray(image), -1, 0))
        if credit:
            ds.update_tags(TIFFTAG_IMAGEDESCRIPTION=credit)


def export_dxf(path, layer, points):
    doc = ezdxf.new("R2010")
    doc.units = 0
    space = doc.modelspace()
    style = layer.style
    alpha = float(style.get("opacity", 100)) / 100
    span = max(np.ptp(points[:, :2], axis=0)) or 1

    def paint(entity, rgba):
        entity.rgb = tuple(round(v*255) for v in rgba[:3])
        entity.transparency = 1 - float(rgba[3])

    def area(vertices, rgba, pattern=None):
        if not rgba[3]:
            return
        hatch = space.add_hatch()
        if pattern:
            angles = {"|": 90, "-": 0, "\\": 135, "/": 45, "//": 45, "+": 0, "x": 45}
            preset = {"o": "HONEY", ".": "DOTS", "*": "STARS"}.get(pattern, "ANSI31")
            hatch.set_pattern_fill(preset, angle=angles.get(pattern, 45)-45,
                                   scale=span/(360 if pattern == "//" else 180),
                                   double=int(pattern in ("+", "x")))
        hatch.paths.add_polyline_path(vertices, is_closed=True)
        paint(hatch, rgba)

    if layer.kind == "scatter":
        fill, edge = point_colors(points, style)
        marker = MarkerStyle(style.get("marker", "o"))
        shape = marker.get_path().transformed(marker.get_transform())
        scale = span * float(style.get("size", 9))**.5 / 500
        if style.get("connect") and len(points)>1:
            paint(space.add_lwpolyline(points[:, :2]), colors.to_rgba("black", alpha))
        for i, point in enumerate(points):
            space.add_point(tuple(point))
            if marker.is_filled():
                vertices = shape.to_polygons()[0]*scale + point[:2]
                area(vertices, fill[i] if np.ndim(fill) == 2 else fill)
                if edge[3]:
                    paint(space.add_lwpolyline(vertices, close=True), edge)
            elif edge[3]:
                for pair in shape.vertices.reshape(-1, 2, 2):
                    paint(space.add_lwpolyline(pair*scale + point[:2]), edge)
    elif layer.kind == "polyline":
        for name, part in layer.line_parts(points):
            entity = space.add_lwpolyline(part)
            if "breaks" in layer.arrays:
                cad_name = re.sub(r'[<>/\\":;?*|=,`]', "_", name)[:255] or "0"
                if cad_name not in doc.layers:
                    doc.layers.add(cad_name)
                entity.dxf.layer = cad_name
            paint(entity, colors.to_rgba(style.get("line", "black"), alpha))
    else:
        closed = layer.kind == "polygon"
        pattern = style.get("pattern", "transparent")
        if closed and pattern != "transparent":
            opacity = alpha * float(style.get("background_opacity", 100))/100
            color = style.get("fill" if pattern == "solid" else "background", "white")
            area(points[:-1], colors.to_rgba(color, opacity))
            if pattern == "hatch":
                area(points[:-1], colors.to_rgba(style.get("foreground", "black"), alpha), style.get("hatch", "/"))
        paint(space.add_lwpolyline(points[:-1] if closed else points, close=closed),
              colors.to_rgba(style.get("line", "black"), alpha))
    doc.saveas(path)
