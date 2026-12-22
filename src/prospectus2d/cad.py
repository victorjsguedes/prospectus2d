"""Transcreve os artistas visíveis do Matplotlib para entidades DXF R2010."""
import ezdxf
from ezdxf.lldxf.const import VALID_DXF_LINEWEIGHTS
from ezdxf import zoom
from ezdxf.colors import rgb2int
import numpy as np
from shapely import build_area, make_valid
from shapely.geometry import box, LineString, MultiLineString
from matplotlib.backend_bases import RendererBase
from matplotlib.path import Path
from matplotlib.contour import ContourSet
from matplotlib.collections import QuadMesh
from .grafico import ViewportMesh


def components(shape, kind):
    if shape.is_empty:
        return
    if shape.geom_type == kind:
        yield shape
    elif hasattr(shape, "geoms"):
        for part in shape.geoms:
            yield from components(part, kind)


class CadRenderer(RendererBase):
    def __init__(self, fig):
        super().__init__()
        self.fig = fig
        self.screen = fig.canvas.get_renderer()
        self.doc = ezdxf.new("R2010")
        self.doc.units = 0  # As unidades são as dos dados importados.
        self.model = self.doc.modelspace()
        self.ax = fig.axes[0]
        self.origin = self.ax.bbox.min
        self.anchor = np.array([min(self.ax.get_xlim()), self.ax.get_ylim()[0]])
        self.factor = abs(np.diff(self.ax.get_xlim())[0])/self.ax.bbox.width
        self.yfactor = np.diff(self.ax.get_ylim())[0]/self.ax.bbox.height
        self.blocks = {}
        self.layer = ""
        self.styles = {}
        self.product_layers=set()

    def flipy(self):
        return False

    def points_to_pixels(self, points):
        return self.screen.points_to_pixels(points)

    def get_canvas_width_height(self):
        return self.fig.bbox.size

    def get_text_width_height_descent(self, *args):
        return self.screen.get_text_width_height_descent(*args)

    def paint(self, artist, layer):
        if artist.get_visible():
            self.layer = layer
            artist.draw(self)

    def target(self):
        if self.layer not in self.doc.layers:
            self.doc.layers.add(self.layer)
        if self.layer not in self.product_layers and self.layer not in ("FILL","CONTOURS","TOPOGRAPHY","SAMPLES"):
            return self.model
        if self.layer not in self.blocks:
            block = self.doc.blocks.new("GEOMETRY_"+self.layer)
            self.blocks[self.layer] = block
            ratio = self.factor/self.yfactor
            reversed_x = self.ax.xaxis_inverted()
            self.model.add_blockref(block.name,(sum(self.ax.get_xlim()) if reversed_x else 0, self.anchor[1]*(1-ratio)),
                        dxfattribs={"xscale": -1 if reversed_x else 1, "yscale":ratio,"layer":self.layer})
        return self.blocks[self.layer]

    def coords(self, coords, real=False):
        scale = (self.factor,self.yfactor if real else self.factor)
        mapped = (np.asarray(coords)-self.origin)*scale+self.anchor
        if real and self.ax.xaxis_inverted():
            mapped[..., 0] = sum(self.ax.get_xlim()) - mapped[..., 0]
        return mapped

    def attrs(self, rgba, fill=False):
        rgb = tuple(int(round(v*255)) for v in rgba[:3])
        if rgb==(0,0,0) and not fill:
            return {"layer":self.layer, "color":7}
        return {"layer":self.layer, "true_color":rgb2int(rgb)}

    def draw_path(self, gc, path, transform, rgbFace=None):
        path = transform.transform_path(path)
        parts, current = [], []
        for xy, code in path.iter_segments(curves=False, simplify=False):
            if code == Path.MOVETO:
                if current:
                    parts.append(current)
                current = [xy]
            elif code == Path.CLOSEPOLY:
                if current:
                    current.append(current[0])
            else:
                current.append(xy)
        if current:
            parts.append(current)
        rect = gc.get_clip_rectangle()
        clip = box(*rect.extents) if rect is not None else None
        output = self.target()
        real = output is not self.model
        if rgbFace is not None and (len(rgbFace)<4 or rgbFace[3]>0):
            rings = [p if np.array_equal(p[0],p[-1]) else p+[p[0]] for p in parts if len(p)>=3]
            if rings:
                shape = build_area(MultiLineString(rings))
                if not shape.is_valid:
                    shape = make_valid(shape)
                if clip is not None:
                    shape = shape.intersection(clip)
                for polygon in components(shape,"Polygon"):
                    hatch = output.add_hatch(dxfattribs=self.attrs(rgbFace,fill=True))
                    hatch.rgb = tuple(round(v*255) for v in rgbFace[:3])
                    hatch.dxf.hatch_style = 0
                    for ring,flag in [(polygon.exterior,1)]+[(h,0) for h in polygon.interiors]:
                        hatch.paths.add_polyline_path(self.coords(ring.coords,real)[:-1], is_closed=True,flags=flag)
        rgba = gc.get_rgb()
        if gc.get_linewidth() <= 0 or len(rgba)>3 and rgba[3]==0:
            return
        attr = self.attrs(rgba)
        if self.layer == "TOPOGRAPHY":
            hundredths_mm = gc.get_linewidth() * 2540 / 72
            attr["lineweight"] = min(VALID_DXF_LINEWEIGHTS, key=lambda v: abs(v-hundredths_mm))
        _, dashes = gc.get_dashes()
        if dashes is not None and len(dashes):
            pattern = tuple(round(self.points_to_pixels(v)*abs(self.factor),8) for v in dashes)
            if pattern not in self.styles:
                name = "STROKE_"+str(len(self.styles)+1)
                self.doc.linetypes.add(name,pattern=[sum(pattern)]+[v*(-1)**i for i,v in enumerate(pattern)])
                self.styles[pattern]=name
            attr["linetype"]=self.styles[pattern]
        for part in parts:
            if len(part)<2:
                continue
            shape = LineString(part)
            if clip is not None:
                shape = shape.intersection(clip)
            for line in components(shape,"LineString"):
                pts = self.coords(line.coords,real)
                if len(pts)<2 or np.all(pts==pts[0]):
                    continue
                closed = np.array_equal(pts[0],pts[-1])
                poly = output.add_lwpolyline(pts[:-1] if closed else pts,close=closed,dxfattribs=attr)
                if len(rgba)>3 and rgba[3]<1:
                    poly.transparency=1-rgba[3]

    def draw_text(self, gc, x, y, s, prop, angle, ismath=False, mtext=None):
        if not s:
            return
        if ismath:
            return self._draw_text_as_path(gc,x,y,s,prop,angle,ismath)
        rect = gc.get_clip_rectangle()
        if rect is not None and not rect.contains(x,y):
            return
        self.target()
        text = self.model.add_text(s,dxfattribs=dict(self.attrs(gc.get_rgb()),
            insert=self.coords((x,y)), rotation=angle,
            height=self.points_to_pixels(prop.get_size_in_points())*.73*abs(self.factor)))
        text.dxf.style = "Prospectus2D"


def paint_axis(renderer, axis, layer, colorbar=False):
    if not axis.get_visible():
        return
    low,high = sorted(axis.get_view_interval())
    for tick in axis.get_major_ticks()+axis.get_minor_ticks():
        if not low <= tick.get_loc() <= high:
            continue
        renderer.paint(tick.gridline, layer if colorbar else "GRID")
        for artist in (tick.tick1line,tick.tick2line,tick.label1,tick.label2):
            renderer.paint(artist,layer)
    renderer.paint(axis.label,layer)
    renderer.paint(axis.offsetText,layer)


def paint_layer(renderer,artist,tag):
    import re
    from matplotlib.image import AxesImage
    order,name,role=tag
    safe=re.sub(r'[<>/\\":;?*|=,`]',"_",name)[:120]
    layer=f"L{order} - {safe}"
    if role=="primary" and isinstance(artist,(ContourSet,QuadMesh,ViewportMesh)):
        layer="CONTOURS" if isinstance(artist,ContourSet) and not artist.filled else "FILL"
    elif role=="topo":
        layer="TOPOGRAPHY"
    elif role=="samples":
        layer="SAMPLES"
    renderer.product_layers.add(layer)
    if not isinstance(artist,AxesImage):
        renderer.paint(artist,layer)
        return
    # Embed horizontal runs as CAD solids so the DXF has no external image dependency.
    pixels=artist.to_rgba(artist.get_array(),bytes=True)
    rows,cols=pixels.shape[:2]
    left,right,bottom,top=artist.get_extent()
    xs=np.linspace(left,right,cols+1)
    ys=np.linspace(top,bottom,rows+1) if artist.origin=="upper" else np.linspace(bottom,top,rows+1)
    renderer.layer=layer
    out=renderer.target()
    alpha=artist.get_alpha()
    for row,line in enumerate(pixels):
        edges=np.r_[0,np.flatnonzero(np.any(line[1:]!=line[:-1],axis=1))+1,cols]
        for start,end in zip(edges[:-1],edges[1:]):
            color=line[start]
            opacity=float(color[3])/255*(1 if alpha is None else alpha)
            if opacity<=0:
                continue
            solid=out.add_solid([(xs[start],ys[row]),(xs[end],ys[row]),(xs[start],ys[row+1]),(xs[end],ys[row+1])],
                                dxfattribs={"layer":layer,"true_color":rgb2int(tuple(map(int,color[:3])))})
            if opacity<1:
                solid.transparency=1-opacity


def write_dxf(fig, filename):
    renderer = CadRenderer(fig)
    renderer.doc.styles.add("Prospectus2D",font="arial.ttf")
    for i,ax in enumerate(fig.axes):
        scale = i>0
        for artist in sorted(ax.get_children(),key=lambda a:a.get_zorder()):
            if artist is ax.patch or not artist.get_visible():
                continue
            if artist in (ax.xaxis,ax.yaxis):
                paint_axis(renderer,artist,"SCALE" if scale else "AXIS_"+artist.axis_name.upper(),scale)
            elif scale:
                renderer.paint(artist,"SCALE")
            elif hasattr(artist,"product_layer"):
                paint_layer(renderer,artist,artist.product_layer)
            elif isinstance(artist, (QuadMesh, ViewportMesh)):
                renderer.paint(artist, "FILL")
            elif isinstance(artist,ContourSet):
                renderer.paint(artist,"FILL" if artist.filled else "CONTOURS")
            elif artist in ax.lines:
                renderer.paint(artist,"SAMPLES" if artist.get_gid() == "sample-points" else "TOPOGRAPHY")
            elif artist in ax.spines.values():
                renderer.paint(artist,"AXIS_X" if artist.spine_type in ("bottom","top") else "AXIS_Y")
            elif artist is ax.title:
                renderer.paint(artist, "TITLE")
            elif artist in ax.texts:
                renderer.paint(artist,"CONTOURS")
    if len(renderer.model):
        zoom.extents(renderer.model,factor=1.06)
    renderer.doc.saveas(filename)
