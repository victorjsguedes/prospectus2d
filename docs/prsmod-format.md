# Prospectus2D model exchange

A `.prsmod` file is a ZIP archive containing one editable model. Open `preview.png` for a quick view. To edit or redraw the product, read the UTF-8 JSON manifest `projeto.json` and its NPY arrays. Keep the manifest name exactly as written for compatibility.

The writer sets `format` to `Prospectus2D model`, `format_version` to 2 and `version` to 10. The reader accepts model formats 1 and 2 and project schemas 9 and 10. The sole entry in `models` has index 0, which must also be the active index. A full `.prs` project can contain multiple models.

| Entry | Contents |
|---|---|
| `0/x.npy`, `0/y.npy` | Increasing grid node coordinates |
| `0/z.npy`, `0/mask.npy` | Arrays indexed by Y row and X column. A true mask value marks NoData. |
| `0/topo.npy` | Distance and elevation pairs, possibly with zero rows |
| `0/samples.npy`, `0/sample_values.npy` | Optional distinct XY positions and corresponding Z values used for interpolation |
| `0/source_xyz.npy` | Optional original rows when interpolation combined different values at coincident points |
| `0/layers/` | Data for the layer stack described in the manifest |
| `preview.png` | Rendered view with contours, labels and legend |

## Model and display fields

The model records its name, property, distinct location count, clipping, local options and zoom. Its `kind` is `section` or `map`. Sections use elevation unless `depth` is true. The `representation` field selects `image` or `contours`, with contours as the fallback. The `interpolation` field identifies the method when known. The `source_stats` field stores count, minimum, maximum and mean before combining duplicate locations. Unknown fields may be null or absent.

The model palette is in `models[0].levels`. Each level can include colors, widths, styles and label flags. RGB and RGBA components range from 0 to 1. Axis vectors and grid values stay in physical coordinates even when the profile is reversed.

- `display.options` holds the export settings, including scale mode, colormap, limits, intervals, layers, X reversal and vertical exaggeration. The optional figure title is in `display.title`.
- `display.xlim` and `display.ylim` are oriented view limits. The `axes_rect` values are left, bottom, width and height in figure fractions. The figure size and resolution are in `figure_inches` and `dpi`.
- `display.value_range` and `display.spans` preserve global scaling and proportions derived from other models. For contours, `contour_levels` and `color_limits` record the effective values.

## Minimal Python reader

```python
from io import BytesIO
import json
from zipfile import ZipFile
import numpy as np

with ZipFile("section.prsmod") as archive:
    meta = json.loads(archive.read("projeto.json"))
    assert meta["format"] == "Prospectus2D model" and meta["format_version"] in (1, 2)
    assert meta["version"] in (9, 10)
    def array(name):
        return np.load(BytesIO(archive.read(f"0/{name}.npy")), allow_pickle=False)
    x, y = array("x"), array("y")
    z = np.ma.array(array("z"), mask=array("mask"))
    options = meta["display"]["options"]
```

## Importing products

**Products → Import product** restores each PRSMOD product's settings and palette. GRD stores axes, values and NoData. The reader accepts DSAA text and DSBB or DSRB binary grids. The default GRD writer uses DSRB. Import uses the axis-aligned rectangular grid directly without reapplying faults, interpolation or map projections.
