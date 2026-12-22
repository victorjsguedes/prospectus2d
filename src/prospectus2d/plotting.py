"""Style and render sections and contour levels in a Matplotlib figure."""
import numpy as np
from matplotlib import colormaps, colors, ticker
from matplotlib.cm import ScalarMappable
from matplotlib.artist import Artist
from matplotlib.collections import QuadMesh

from . import satellite
from .data import number


DEFAULTS = dict(xlabel="Distance (m)", ylabel="Elevation (m)", xmin="", xmax="",
                ymin="", ymax="", xtick="", ytick="", grid=False, topo=True, samples=False,
                step="", band_mode="count", bands="16", log_bands="16", proportional=False, filled=True, cmap="jet", scale="Linear", range_mode="model", manual_min="", manual_max="", bar=True,
                place="Right", size="85", lvldist="Equal intervals",
                xaxis=True, yaxis=True, exaggeration="1", lines=False, contour_labels=True,
                xangle="0", yangle="0", line_color_mode="Level colors", line_color="#263641", contour_decimals="2", contour_font="",
                image_resolution="1×", hillshade=False, contour_width="",
                transparency="0", epsg="", satellite=False, satellite_resolution="Medium",
                reverse=False, font_size="10", bar_font="10", topo_width="0.8", decimals="2", bar_label="")


def product_defaults(kind, depth=False):
    options = DEFAULTS.copy()
    if kind == "map":
        options.update(xlabel="X (m)", ylabel="Y (m)", topo=False)
    elif depth:
        options["ylabel"] = "Depth (m)"
    return options


def palette_has_lines(levels):
    return any(colors.to_rgba(level.line)[3] > 0 for level in levels or ())


def palette_has_labels(levels):
    return any(level.label and colors.to_rgba(level.line)[3] > 0 for level in levels or ())


def decimal_label(value):
    return np.format_float_positional(value, precision=15, fractional=False,
                                      unique=False, trim="-")


def axis_settings(options, prefix, bounds):
    low, high = [number(options[k]) if options[k].strip() else default
                 for k, default in zip((prefix+"min", prefix+"max"), bounds)]
    if low >= high:
        raise ValueError(f"Axis {prefix.upper()}: maximum must exceed minimum.")
    step = options[prefix + "tick"].strip()
    loc = ticker.AutoLocator()
    if step:
        step = number(step)
        if step <= 0 or (high - low) / step > 200:
            raise ValueError(f"Axis {prefix.upper()}: choose a positive interval with up to 200 ticks.")
        loc = ticker.MultipleLocator(step)
    return (low, high), loc


def section_limits(section, opt):
    x, y, topo = section.x, section.y, section.topo
    limits = []
    for i, (axis, v) in enumerate(zip("xy", (x, y))):
        lo, hi = v[0], v[-1]
        if opt["topo"] and topo.size:
            lo = min(lo, topo[:, i].min())
            hi = max(hi, topo[:, i].max())
        if i == 1 and section.kind == 'section':
            margin = (hi - lo)*.035
            lo, hi = lo-margin, hi+margin
        limits.append(axis_settings(opt, axis, (lo, hi)))
    return limits


def surface_light(values, x, y):
    """Estimate illumination at the original nodes, using valid neighbours at holes."""
    z = values.astype(float).filled(np.nan)

    def slope(rows, axis):
        edges = np.diff(rows, axis=1) / np.diff(axis)
        before = np.pad(edges, ((0, 0), (1, 0)), constant_values=np.nan)
        after = np.pad(edges, ((0, 0), (0, 1)), constant_values=np.nan)
        return np.where(np.isfinite(before) & np.isfinite(after), (before + after)/2,
                        np.where(np.isfinite(before), before, np.nan_to_num(after)))

    dx, dy = slope(z, x), slope(z.T, y).T
    light = (.5*dx - .5*dy + 2**-.5) / np.hypot(1, np.hypot(dx, dy))
    return np.ma.array(light, mask=np.ma.getmaskarray(values))


def hillshaded(values, light, cmap, norm):
    rgba = cmap(norm(values))
    rgba[..., :3] *= np.clip(1 + .65*(light-2**-.5), .35, 1.2)[..., None]
    return np.clip(rgba, 0, 1)


def cell_edges(axis):
    return np.r_[axis[0] - (axis[1]-axis[0])/2, axis[:-1] + np.diff(axis)/2,
                 axis[-1] + (axis[-1]-axis[-2])/2]


def refined_axis(axis, factor, bounds=None, pixels=None):
    edges = cell_edges(axis)
    first, last = 0, len(axis)
    if bounds is not None:
        low, high = sorted(bounds)
        first = max(0, edges.searchsorted(low)-2)
        last = min(len(axis), edges.searchsorted(high)+1)
    if first >= last:
        return None
    count = (last-first)*factor
    samples = count if pixels is None else min(count, max(2, int(pixels)+2))
    positions = np.linspace(first, last, samples+1)
    output = np.interp(positions, np.arange(len(edges)), edges)
    centers = output[:-1] + np.diff(output)/2
    return output, np.interp(centers, axis, np.arange(len(axis))), edges.searchsorted(centers)-1


def refine_values(values, xspec, yspec):
    from scipy.ndimage import map_coordinates
    _, ix, cols = xspec
    _, iy, rows = yspec
    source = values.astype(float).filled(0)
    valid = ~np.ma.getmaskarray(values)
    refined = np.empty((len(iy), len(ix)))
    for start in range(0, len(iy), 128):
        strip = slice(start, start+128)
        coords = np.meshgrid(iy[strip], ix, indexing="ij")
        weighted = map_coordinates(source, coords, order=1, mode="nearest")
        weights = map_coordinates(valid, coords, output=float, order=1, mode="nearest")
        refined[strip] = np.divide(weighted, weights, out=weighted, where=weights > 0)
    return np.ma.array(refined, mask=~valid[np.ix_(rows, cols)])


class ViewportMesh(Artist):
    """Render large refined grids at the visible extent and the renderer's pixel density."""
    def __init__(self, x, y, values, factor, cmap, norm, shade):
        super().__init__()
        self.x, self.y, self.values = x, y, values
        self.factor, self.cmap, self.norm = factor, cmap, norm
        self.light = surface_light(values, x, y) if shade else None
        self.set_zorder(1)

    def draw(self, renderer):
        ax = self.axes
        xs = refined_axis(self.x, self.factor, ax.get_xlim(), ax.bbox.width)
        ys = refined_axis(self.y, self.factor, ax.get_ylim(), ax.bbox.height)
        if xs is None or ys is None:
            return
        values = refine_values(self.values, xs, ys)
        x, y = xs[0], ys[0]
        if self.light is not None:
            values = hillshaded(values, refine_values(self.light, xs, ys), self.cmap, self.norm)
        coordinates = np.stack(np.meshgrid(x, y), axis=-1)
        mesh = QuadMesh(coordinates, array=values, cmap=self.cmap, norm=None if self.light is not None else self.norm, linewidth=0,
                        alpha=self.get_alpha(), antialiased=False, transform=ax.transData, rasterized=True)
        mesh.set_figure(ax.figure)
        mesh.axes = ax
        mesh.set_clip_path(ax.patch)
        mesh.draw(renderer)


def draw_image(ax, x, y, z, cmap, norm, options):
    factors = {f"{i}×": i for i in range(1, 9)}
    factor = factors.get(options["image_resolution"])
    if factor is None:
        raise ValueError("Choose a supported image resolution.")
    values = np.ma.masked_invalid(z)
    shade = options["hillshade"]
    if shade:
        factor = max(3, factor)
    if factor > 1 and z.size * factor**2 > 4_000_000:
        return ax.add_artist(ViewportMesh(x, y, values, factor, cmap, norm, shade))
    light = surface_light(values, x, y) if shade else None
    if factor > 1:
        xs, ys = refined_axis(x, factor), refined_axis(y, factor)
        values = refine_values(values, xs, ys)
        x, y = xs[0], ys[0]

    if shade:
        values = hillshaded(values, refine_values(light, xs, ys), cmap, norm)
        # RGBA already includes normalization. LogNorm accepts scalar samples only.
        norm = None
    return ax.pcolormesh(x, y, values, shading="flat" if factor > 1 else "nearest", cmap=cmap, norm=norm,
                  linewidth=0, antialiased=False, rasterized=True)


def layer_opacity(setting):
    text = str(setting).strip()
    if text.casefold() == "auto" or not text:
        return 1.
    try:
        transparency = number(text.removesuffix("%").strip())
        if 0 <= transparency <= 100:
            return 1 - transparency / 100
    except ValueError:
        pass
    raise ValueError("Transparency must be between 0 and 100%, or Auto.")


def faded_color(color, opacity):
    r, g, b, a = colors.to_rgba(color)
    return r, g, b, a * opacity


def image_palette(cmap, opacity):
    if opacity == 1:
        return cmap
    rgba = cmap(np.arange(cmap.N))
    rgba[:, 3] *= opacity
    return colors.ListedColormap(rgba).with_extremes(
        under=faded_color(cmap.get_under(), opacity), over=faded_color(cmap.get_over(), opacity),
        bad=faded_color(cmap.get_bad(), opacity))


def fade_fill(artist, opacity):
    if opacity == 0:
        artist.set_visible(False)
    elif opacity < 1:
        # Composite the whole layer once. Per-polygon alpha darkens shared edges
        # and can overwrite fully transparent colors specified by a level file.
        def fade(image, dpi):
            image[..., 3] *= opacity
            return image, 0, 0
        artist.set_agg_filter(fade)
        artist.set_zorder(-1)
        artist.axes.set_rasterization_zorder(0)


def anchor_scale(bar, product, orientation, fraction):
    """Locate a report scale outside the rendered ticks, including rotated labels."""
    from matplotlib.transforms import Bbox

    def locate(axis, renderer):
        if renderer is None:
            renderer = axis.figure.canvas.get_renderer()
        box = product.bbox
        gap = renderer.points_to_pixels(6)
        if orientation == "vertical":
            ticks = product.yaxis.get_tightbbox(renderer)
            start = max(box.x1, ticks.x1) if ticks is not None else box.x1
            length = box.height * fraction
            bounds = (start + gap, box.y0 + (box.height-length)/2, gap, length)
        else:
            ticks = product.xaxis.get_tightbbox(renderer)
            start = min(box.y0, ticks.y0) if ticks is not None else box.y0
            length = box.width * fraction
            bounds = (box.x0 + (box.width-length)/2, start - 2*gap, length, gap)
        return Bbox.from_bounds(*bounds).transformed(axis.figure.transFigure.inverted())

    bar.ax.set_box_aspect(None)
    bar.ax.set_axes_locator(locate)


def draw(fig, section, opt, custom=None, *, value_range=None, ax=None, spans=None, cax=None, legend_max=None, defer_imagery=False, anchor_bar=False):
    x, y, z = section.x, section.y, section.z
    topo = section.topo
    font = number(opt["font_size"])
    width = number(opt["topo_width"]) if topo.size else 0.8
    if min(font,width) <= 0:
        raise ValueError("Font size and line width must be positive.")
    precision = opt["decimals"].strip()
    if precision and (not precision.isascii() or not precision.isdigit() or int(precision)>15):
        raise ValueError("Enter 0 to 15 decimal places or leave the field blank.")
    label_style = opt["range_mode"] != "lvl2" or palette_has_labels(custom)
    label_font = number(opt["contour_font"]) if label_style and opt.get("contour_font","").strip() else font
    if label_font <= 0:
        raise ValueError("Label font size must be positive.")
    digits = opt["contour_decimals"].strip() if label_style else ""
    if digits and (not digits.isascii() or not digits.isdigit() or int(digits) > 15):
        raise ValueError("Contour label decimals must be from 0 to 15, or blank for automatic.")
    def contour_text(value):
        return decimal_label(round(float(value), int(digits)) or 0.) if digits else decimal_label(value)
    angles = {axis: number(opt[axis+"angle"] or "0") for axis in ("x", "y")}
    flat = label_style and opt["line_color_mode"] == "Flat color"
    limits = section_limits(section, opt)
    key = satellite.image_key(section, opt, [item[0] for item in limits])
    raster = satellite.images.get(key)
    if key and raster is None and not defer_imagery:
        # Reports, mosaics and exports may include maps that have not been opened.
        try:
            raster = satellite.fetch(key)
            satellite.remember(key, raster)
        except (OSError, ValueError, KeyError):
            raster = None
    apply_spans(limits, opt, spans)
    size = number(opt["size"]) if opt["bar"] else 85
    if not 10 <= size <= 100:
        raise ValueError("Scale length must be between 10 and 100%.")
    manual = opt["range_mode"] == "manual"
    global_scale = opt["range_mode"] == "global" and value_range is not None
    lo, hi = value_range if global_scale else (float(z.min()), float(z.max()))
    if manual:
        try:
            lo, hi = number(opt["manual_min"]), number(opt["manual_max"])
        except ValueError as exc:
            raise ValueError("Enter finite values for the color scale minimum and maximum.") from exc
        if hi <= lo:
            raise ValueError("The color scale maximum must be greater than its minimum.")
    exaggeration = number(opt["exaggeration"])
    if exaggeration <= 0:
        raise ValueError("Vertical exaggeration must be greater than zero.")
    special = opt["range_mode"] == "lvl2"
    distribution = opt["lvldist"] if special else opt["scale"]
    log = distribution == "Logarithmic"
    if log and not special and lo <= 0:
        if manual:
            raise ValueError("The manual minimum must be positive for a logarithmic scale.")
        scope = "all project products" if global_scale else "the visible product"
        raise ValueError(f"A logarithmic scale requires positive values throughout {scope}.")
    if hi == lo:
        delta = abs(lo)*.01 or 1
        lo, hi = lo-delta, hi+delta
    if special:
        if not custom:
            raise ValueError("Select a level file for the advanced scale.")
        levels = np.array([r.value for r in custom])
        cmap = colors.ListedColormap([r.fill for r in custom[:-1]])
        cmap.set_under((1, 1, 1, 0))
        cmap.set_over(custom[-1].fill)
        norm = colors.BoundaryNorm(levels, cmap.N)
        extend = "max" if hi > levels[-1] else "neither"
    else:
        step = opt["step"].strip()
        if log or opt["band_mode"] == "count":
            raw = opt["log_bands" if log else "bands"].strip()
            if not raw.isascii() or not raw.isdigit() or not 1 <= int(raw) <= 500:
                raise ValueError("Enter a whole number of bands from 1 to 500.")
            spacing = np.geomspace if log else np.linspace
            levels = spacing(lo, hi, int(raw) + 1)
        elif step:
            step = number(step)
            if step <= 0 or (hi-lo)/step > 500:
                raise ValueError("Choose a positive interval with up to 500 bands.")
            levels = lo + np.arange(int(np.ceil((hi-lo)/step))) * step
        else:
            levels = ticker.MaxNLocator(nbins=18).tick_values(lo, hi)
        if not log:
            levels = np.r_[lo, levels[(levels > lo) & (levels < hi)], hi]
        cmap = colormaps[opt["cmap"]]
        norm = (colors.LogNorm if log else colors.Normalize)(levels[0], levels[-1])
        extend = "both" if manual else "neither"
    if len(levels) < 2 or np.any(np.diff(levels) <= 0):
        raise ValueError("The levels are indistinguishable at this numeric precision.")

    if ax is None:
        fig.clear()
        fig.set_layout_engine("none" if opt["proportional"] else "constrained")
        ax = fig.add_subplot()
    thickness = opt["contour_width"].strip() if not special or palette_has_lines(custom) else ""
    thickness = number(thickness) if thickness else None
    if thickness is not None and thickness <= 0:
        raise ValueError("Contour line width must be positive, or blank for automatic.")
    image_mode = section.representation == "image"
    if raster is not None:
        pixels, extent, credit = raster
        ax.imshow(pixels, extent=extent, origin="upper", zorder=-8)
        ax.annotate(credit, (.005, .005), xycoords="axes fraction", fontsize=5,
                    color="black", bbox=dict(facecolor="white", alpha=.8, edgecolor="none", pad=1),
                    zorder=12, wrap=True)
    elif key is not None:
        ax.annotate("Satellite image not loaded", (.005, .005), xycoords="axes fraction",
                    fontsize=7, bbox=dict(facecolor="white", alpha=.8, edgecolor="none"), zorder=12)
    opacity = layer_opacity(opt.get("transparency", "0"))
    if image_mode:
        draw_image(ax, x, y, z, image_palette(cmap, opacity), norm, opt)
    elif special or opt["filled"]:
        filled = ax.contourf(x, y, z, levels=levels, cmap=cmap, norm=norm, extend=extend,
                             antialiased=False)
        fade_fill(filled, opacity)
    if special:
        line_colors = [colors.to_rgba(opt["line_color"], colors.to_rgba(r.line)[3]) if flat else r.line
                       for r in custom]
        lines = ax.contour(x, y, z, levels=levels, colors=[faded_color(c, opacity) for c in line_colors],
                           linewidths=thickness or [r.width for r in custom], linestyles=[r.style for r in custom])
        labels = [r.value for r in custom if r.label]
        if labels:
            ax.clabel(lines, levels=labels, fontsize=label_font, fmt=contour_text)
    elif opt["lines"]:
        style = dict(colors=opt["line_color"]) if flat else dict(cmap=cmap, norm=norm)
        lines = ax.contour(x, y, z, levels=levels, linewidths=thickness or (.5 if opt["filled"] else 1.1),
                           alpha=opacity, **style)
        if opt["contour_labels"]:
            ax.clabel(lines, fontsize=label_font, fmt=contour_text)
    if opt["samples"] and section.samples is not None:
        sx, sy = section.samples.T
        ax.plot(sx, sy, linestyle="none", marker="o", markersize=3,
                color="#172e36", markeredgecolor="white", markeredgewidth=.4,
                zorder=6, gid="sample-points")
    if opt["topo"] and topo.size:
        ax.plot(*topo.T, color="black", lw=width, zorder=5, solid_capstyle="round")
    configure_axes(ax, section, opt, limits, font, angles, exaggeration)
    if opt["bar"]:
        orientation = "vertical" if cax is None and opt["place"] == "Right" else "horizontal"
        if special and legend_max is not None and legend_max > levels[-1]:
            extend = "max"
        bar = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), ax=ax, cax=cax,
                           orientation=orientation, boundaries=None if image_mode and not special else levels,
                           spacing="uniform" if distribution == "Equal intervals" else "proportional",
                           extend=extend, shrink=size/100, panchor=False,
                           pad=.045 if orientation == "vertical" else .15, aspect=30)
        axis = bar.ax.yaxis if orientation == "vertical" else bar.ax.xaxis
        set_scale = bar.ax.set_yscale if orientation == "vertical" else bar.ax.set_xscale
        if log and levels[0] > 0:
            set_scale("log")
        elif log:
            nonzero = np.unique(np.abs(levels[levels != 0]))
            threshold = nonzero[0]
            width = np.log10(nonzero[1]/threshold) if len(nonzero) > 1 else 1
            set_scale("symlog", linthresh=threshold, linscale=.9*width)
        positions = axis.get_transform().transform(levels)
        fraction = (positions - positions[0]) / (positions[-1] - positions[0])
        ticks = [levels[0]]
        gap = .11 if orientation == "vertical" else .14
        last = 0
        for value, position in zip(levels[1:-1], fraction[1:-1]):
            if position-last >= gap and 1-position >= gap:
                ticks.append(value)
                last = position
        ticks.append(levels[-1])
        labels = [decimal_label(round(float(v),int(precision)) or 0.) if precision
                  else decimal_label(v) for v in ticks]
        bar.set_ticks(ticks, labels=labels)
        axis.set_minor_locator(ticker.NullLocator())
        bar_font = number(opt["bar_font"])
        if bar_font <= 0:
            raise ValueError("Color scale font size must be positive.")
        bar.ax.tick_params(labelsize=bar_font)
        bar.set_label(opt["bar_label"].strip() or section.property, fontsize=bar_font)
        if anchor_bar and cax is None:
            anchor_scale(bar, ax, orientation, size/100)
    return ax


def configure_axes(ax, section, opt, limits, font, angles, exaggeration):
    for axis, (bounds, loc) in zip((ax.xaxis, ax.yaxis), limits):
        axis.set_major_locator(loc)
        axis.set_view_interval(*bounds, ignore=True)
    ax.set_xlim(sorted(limits[0][0], reverse=opt["reverse"]))
    ax.set_navigate(not opt["proportional"])
    ax.set_ylim(*limits[1][0])
    ax.set(xlabel=opt["xlabel"], ylabel=opt["ylabel"], aspect=exaggeration)
    for axis, spine, opposite in (("x", "bottom", "top"), ("y", "left", "right")):
        visible = opt[axis+"axis"]
        both = visible and section.kind == "map"
        ax.spines[spine].set_visible(visible)
        ax.spines[opposite].set_visible(both)
        formatter = ticker.ScalarFormatter(useOffset=False)
        formatter.set_scientific(False)
        getattr(ax, axis+"axis").set_major_formatter(formatter)
        ax.tick_params(axis=axis, labelrotation=angles[axis], **{
            spine: visible, "label"+spine: visible, opposite: both, "label"+opposite: both})
        getattr(ax, axis+"axis").label.set_visible(visible)
    ax.tick_params(labelsize=font, color="#7c8c96")
    for axis in (ax.xaxis,ax.yaxis):
        axis.label.set_fontsize(font)
        axis.offsetText.set_fontsize(font)
    if opt["grid"]:
        ax.set_axisbelow(False)
        ax.grid(True, lw=.55, color="#566775", alpha=.45, linestyle=":")


def apply_spans(limits, opt, spans):
    if spans is not None:
        for i, ((low, high), loc) in enumerate(limits):
            step = opt[("xtick", "ytick")[i]].strip()
            if step and spans[i] / number(step) > 200:
                raise ValueError("Choose a larger axis tick interval for global proportionality.")
            mid = low + (high - low) / 2
            limits[i] = ((mid - spans[i]/2, mid + spans[i]/2), loc)
