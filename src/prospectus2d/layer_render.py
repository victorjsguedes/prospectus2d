"""Compose a product on one axes for interactive views and exported figures."""
import numpy as np
from matplotlib import colors, colormaps
from .plotting import decimal_label
from matplotlib.patches import Polygon
from . import satellite
from .plotting import draw, apply_spans, configure_axes
from .data import number
from .layers import PRODUCT_KEYS, product_limits

def point_colors(points, style):
    opacity = float(style.get("opacity",100))/100
    edge = colors.to_rgba(style.get("edge","white"), 0 if style.get("edge_transparent") else opacity)
    mode = style.get("fill_mode","solid")
    alpha = 0 if mode=="Transparent" else opacity*float(style.get("fill_opacity",100))/100
    if mode=="via color map" and points.shape[1]>2 and len(points):
        values = np.ma.masked_invalid(points[:,2])
        fill = colormaps[style.get("cmap","jet")](colors.Normalize()(values),alpha=alpha)
    else:
        fill = colors.to_rgba(style.get("fill","#172e36"),alpha)
    return fill,edge


def has_alpha(layer):
    # Older projects saved only the rendered RGBA, without band metadata.
    if "has_alpha" in layer.style:
        return layer.style["has_alpha"]
    pixels = layer.arrays["pixels"]
    return pixels.shape[2] == 4 and bool(np.any(pixels[..., 3] != 255))


def base_pixels(layer):
    """Apply independent alpha and exact RGB keying without modifying project data."""
    style = layer.style
    pixels = layer.arrays["pixels"]
    ignore_alpha = not style.get("use_alpha", True) and has_alpha(layer)
    if not ignore_alpha and not style.get("key_enabled"):
        return pixels
    result = pixels.copy()
    if result.shape[2] == 3:
        result = np.dstack((result, np.full(result.shape[:2], 255, np.uint8)))
    if ignore_alpha:
        result[..., 3] = 255
    if style.get("key_enabled"):
        key = bytes.fromhex(style.get("key_color", "#ffffff")[1:])
        match = np.all(result[..., :3] == np.frombuffer(key, dtype=np.uint8), axis=2)
        result[match, 3] = 0
    return result


def vector(ax, model, layer, z):
    s = layer.style
    alpha = float(s.get("opacity",100))/100
    if layer.kind == "base image":
        ax.imshow(base_pixels(layer), extent=s["extent"], origin="upper", alpha=alpha, zorder=z)
        return
    points = layer.points(model)
    if not len(points):
        return
    x,y = points[:,:2].T
    if layer.kind == "scatter":
        if s.get("connect"):
            ax.plot(x,y,color="black",lw=.6,alpha=alpha,zorder=z)
        fill,edge=point_colors(points,s)
        marker=s.get("marker","o")
        style={"color":edge} if marker in ("+","x") else {"facecolors":fill,"edgecolors":edge}
        ax.scatter(x,y,s=float(s.get("size",9)),marker=marker,
                   linewidths=.4,zorder=z+.1,gid="sample-points",**style)
        if points.shape[1]>2 and s.get("labels"):
            for a,b,value in points:
                if not np.isfinite(value):
                    continue
                ax.annotate(decimal_label(round(float(value),int(s.get("label_digits",2))) or 0.),(a,b),xytext=(0,3),textcoords="offset points",ha="center",
                            fontsize=float(s.get("font",9)), color=s.get("label_color","black"), alpha=alpha, zorder=z+.2)
        return
    line = dict(linewidth=float(s.get("width",.8)),linestyle=s.get("line_style","-"))
    if layer.kind == "polyline":
        for name, part in layer.line_parts(points):
            ax.plot(*part[:,:2].T,color=s.get("line","black"),alpha=alpha,zorder=z,**line)
            if not s.get("id_label"):
                continue
            valid = part[np.isfinite(part[:,:2]).all(axis=1)]
            if not len(valid):
                continue
            anchor = valid[-1 if s.get("label_position")=="end of line" else 0,:2]
            dx,dy,ha,va = {
                "upper": (0,3,"center","bottom"), "lower": (0,-3,"center","top"),
                "center": (0,0,"center","center"), "left": (-3,0,"right","center"),
                "right": (3,0,"left","center"),
            }[s.get("label_alignment","upper")]
            ax.annotate(name, anchor, xytext=(dx,dy), textcoords="offset points", ha=ha, va=va,
                        color=s.get("label_color","black"), fontsize=float(s.get("font",9)),
                        parse_math=False, alpha=alpha, zorder=z+.2)
    else:
        mode=s.get("pattern","transparent")
        fill_alpha=alpha*float(s.get("background_opacity",100))/100
        bg=colors.to_rgba(s.get("background","white"),fill_alpha)
        if mode=="hatch":
            ax.add_patch(Polygon(points,facecolor=bg,edgecolor=colors.to_rgba(s.get("foreground","black"),alpha),
                                 linewidth=0,hatch=s.get("hatch","/"),zorder=z))
        ax.add_patch(Polygon(points,facecolor=colors.to_rgba(s.get("fill","white"),fill_alpha) if mode=="solid" else "none",
                             edgecolor=colors.to_rgba(s.get("line","black"),alpha),zorder=z+.1,**line))

def render_product(fig, model, options, palette=None, *, ax=None, defer_imagery=False, **layout):
    if ax is None:
        fig.clear()
        fig.set_layout_engine("none" if options["proportional"] else "constrained")
        ax=fig.add_subplot()
    section=model.section
    if sum(l.kind=="grid" and l.visible for l in model.layers)>1:
        layout["anchor_bar"]=False
    for order,layer in enumerate(reversed(model.layers),1):
        if not layer.visible:
            continue
        z=(order-len(model.layers)-1)*5
        existing=set(ax.get_children())
        if layer.kind=="grid":
            opt=dict(options,samples=False,topo=False,satellite=False)
            if layer.role!="primary":
                opt.update({k:v for k,v in layer.style.items() if k not in PRODUCT_KEYS})
            if layout.get("cax") is not None:
                opt["bar"]=options["bar"]
            before=set(ax.get_children())
            draw(fig,layer.grid(model),opt,palette if layer.role=="primary" else layer.levels,ax=ax,**layout)
            artists=sorted(set(ax.get_children())-before,key=lambda a:a.get_zorder())
            for j,artist in enumerate(artists):
                artist.set_zorder(z+j/(len(artists)+1))
        elif layer.kind=="online satellite image":
            sat=dict(options,satellite=True,satellite_resolution=layer.style.get("resolution","Medium"))
            key=satellite.product_key(model,sat)
            raster=satellite.images.get(key)
            if key and raster is None and not defer_imagery:
                try:
                    raster=satellite.fetch(key)
                    satellite.remember(key,raster)
                except (OSError,ValueError,KeyError) as exc:
                    raise ValueError(f"Satellite image unavailable for {section.name}: {exc}") from exc
            if raster is not None:
                pixels,extent,credit=raster
                ax.imshow(pixels,extent=extent,origin="upper",alpha=float(layer.style.get("opacity",100))/100,zorder=z)
                ax.annotate(credit,(.005,.005),xycoords="axes fraction",fontsize=5,zorder=10000)
        else:
            vector(ax,model,layer,z)
        for artist in set(ax.get_children())-existing:
            artist.product_layer=(order,layer.name,layer.role)
    # Restore product coordinates even when a secondary grid has different bounds.
    effective=dict(options,topo=any(l.visible and l.role=="topo" for l in model.layers))
    limits=product_limits(model,effective)
    apply_spans(limits,effective,layout.get("spans"))
    font=number(options["font_size"])
    exaggeration=number(options["exaggeration"])
    if min(font,exaggeration)<=0:
        raise ValueError("Font size and vertical exaggeration must be positive.")
    angles={axis:number(options[axis+"angle"] or "0") for axis in "xy"}
    configure_axes(ax,section,effective,limits,font,angles,exaggeration)
    return ax
