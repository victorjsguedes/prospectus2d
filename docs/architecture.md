# Architecture

A section starts with a column mapping. Prospectus2D builds a grid from the selected data and renders it in a Matplotlib figure. The interface, project storage and exporters share the same section representation.

| Module in `src/prospectus2d/` | Responsibility |
| --- | --- |
| `app.py` | Main window, project commands, model selection and property updates |
| `dialogs.py` | Import preview, model selection and export options |
| `preview.py` | Sampling, delimiters, headers and column mapping |
| `data.py` | Topography, BLN and LVL2 input, triangulation, interpolation and masks |
| `project.py` | Model state, batch grouping, appending, removal and storage |
| `plotting.py` | Axes, orientation, levels, legends and contours |
| `exporting.py` | Single-figure and batch export |
| `cad.py` | Conversion of visible elements to DXF entities |

## Project files

A `.prs` file is a ZIP archive. Its UTF-8 manifest, `projeto.json`, records the schema version, active model, display settings, layers and palette levels. Each model stores X and Y vectors, topography, interpolated values and a mask as NumPy arrays. Reopening a project uses those arrays directly.

The writer uses schema 10. The reader accepts schemas 9 and 10. Schema 9 identifies each product as a section or map. Current projects retain layer order and visibility, sample locations and values when available, source metadata, axis limits in model coordinates, proportionality, contour bands and individual palettes. Project schema numbers are independent of Python package versions. For single products, see the [PRSMOD format](prsmod-format.md).

## Extending the application

- For a visual property, add a default to `plotting.DEFAULTS`, a control in `App.controls` and rendering logic in `plotting.draw`. Include the key in `project.LOCAL` for model-specific settings.
- For storage changes, test older supported projects, saving, reopening and appending. Keep saving under user control and replace the destination only after the entire file has been written.
- For rendering changes, check both the Tkinter view and exports. DXF uses a separate renderer for hatches, curves and text.
