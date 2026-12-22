# Prospectus2D user guide

For a first walkthrough, see the [illustrated guide](manual/Prospectus2D-1.0.0-User-Guide.md).

## Projects and products

Use **File** to create a project (Ctrl+N), open one (Ctrl+O) or save (Ctrl+S). An asterisk in the title means you have unsaved changes. A `.prs` file stores products, grids, masks, topography, settings, views and loaded palettes. You can reopen it without the source files. Use **Save project as** to create another copy.

Jump to a section or map with **Project product**, or use **Previous product** and **Next product**. The selector shows the product number, type and name. Each product keeps its axes and ordered layer stack. Available memory and data complexity determine how many products and layers you can use.

When opening another project, choose append to add its products with their saved settings. Ctrl+S still saves the current project. **Products** includes creation, batch processing, an example and removal. To remove several products, use Ctrl for individual entries or Shift for a range. Review the list and confirm. Save to persist the change. Input files stay intact.

### Manage layers

In **Properties → Layers**, click a name to edit the style. Toggle visibility with the checkbox, reorder with **↑** and **↓**, or use **−** and confirm removal. Use **+** to import GRD grids, points, lines, polygons or georeferenced images. For a grid, choose **Contours** or **Image** below the GRD file. Maps with an EPSG code in **Axes** can also have one satellite layer. On an empty map, set all four axis limits or add visible data before requesting imagery.

**Products → Clone product…** creates an independent **(copy)**. To copy one layer, right-click it and choose **Copy to…**. Destinations must match the product type and, for sections, the vertical convention. Maps with different known EPSG codes cannot exchange spatial data. A copied satellite layer queries the destination extent and requires a destination EPSG code.

Right-click a layer to rename it, share its style or export it separately. Grids support PRSMOD and GRD. Points, lines and polygons support TXT, CSV, DAT, XLSX and DXF. Images support PNG and TIFF. Right-click **Axes** to share axis settings, or choose **View → Apply current axes properties to…**. Blank limits stay automatic. **Apply current layer properties to…** copies styles to selected layers of the same type across products.

### Lines, labels and fills

For **Polyline** imports from Excel, each populated worksheet defines one line named after the sheet. DXF uses the CAD layer name and distinguishes multiple lines by entity handle. The first line's column mapping applies to all lines. Import one layer per line or group them in one layer with separate geometries.

Enable **ID Label** to display the layer name for a single line or each line's name in a group. Set the endpoint, alignment, size and text color. Exporting a group gives one Excel worksheet per line, separate DXF entities or a **Line ID** column in text tables.

In **Scatter**, use **Label color** for values. **Fill opacity** controls point fills, solid polygon colors and hatch backgrounds. For points, **Transparent** sets fill opacity to zero. Borders have separate transparency.

## Create a product

Choose **Products → Create product…**, select **Section** or **Map** and open **Data**. Map distance, elevation and property for sections, or X, Y and property for maps. Both accept optional BLN boundaries. Sections also accept topography. **Product name** overrides the filename.

Use **Products → Create empty product…** to choose a type and name, or click **Create** without files. An empty map can include an EPSG code. Empty products start without layers and default to **New map** or **New section**, numbered as needed.

**Add to existing product** adds layers to a matching product and keeps its name. If just one map has an EPSG code, the application uses it and checks coordinates. Different codes prevent the operation. The application does not reproject data or duplicate satellite layers.

For sections, choose elevation or depth in single or batch mode. Depth stores Y as −|Y| for data, topography and polygons. The individual preview uses a 1:1 aspect ratio. The horizontal property scale in the preview is logarithmic if all values are positive and the maximum is at least 100 times the minimum. Otherwise it is linear. This applies only to the preview.

### Batch wizard

Select **Sections** or **Maps**, then choose data files or a batch folder. The folder must contain `data`. Place optional BLN polygons in `boundaries` and optional section topography in `topo`. Maps use only the first two directories. Filenames sharing the prefix before the first underscore belong to the same product. Column mappings, grid settings and Z limits apply to the batch.

### Input files and topography

Check the preview, separator and header. The row number identifies the original record. Enable the header to use the first row as column names or disable it to include that row as data. The property header supplies the default color scale title. Map distance and elevation for topography. The black line connects elevations in increasing distance order. For BLN files, select vertex coordinates and the count and flag fields in each block header. Use **Columns** to revise each file independently. Other columns are ignored. Use one coordinate reference system throughout.

Files may have any extension. Use UTF-8 or Windows-1252 and one consistent separator per file (space, tab, comma or semicolon). Decimal commas work with all separators except comma. Blank lines and lines starting with `#` are ignored.

When identical XY positions have different property values, interpolation uses the arithmetic mean of all rows at that position. **Products → View product info…** reports how many positions were combined. **Export original data points** recovers the original rows, including coincident measurements.

### Grid and representation

Choose **Contours** for lines and bands or **Image** to color cells by amplitude or property. Each image cell is centered on a node. NoData is transparent. For a regularly sampled radargram, enter the trace count and vertical sample count to preserve acquisition resolution. The gray palette is available in **Levels**. Representation is independent of **Gridding method**.

After column selection, the suggested grid has 100 nodes on the longer axis and similar spacing on both axes. Batch mode calculates this per file. Editing node counts keeps the endpoints at the data limits and adjusts spacing. Editing spacing uses enough whole intervals to cover the extent, so the final node may extend beyond the data.

- **Linear interpolation on a Delaunay triangulation** interpolates inside triangles and returns NoData outside the convex hull.
- **Ordinary point kriging (linear variogram)** uses an isotropic linear variogram without a nugget or drift.
- **Minimum curvature (thin-plate spline)** minimizes bending energy with an affine term and no smoothing.

Kriging and thin-plate splines estimate values to the grid edges. Both use all locations up to 1,024 distinct positions. For larger datasets they use the 64 nearest positions per node, making the spline local. Use BLN boundaries to restrict coverage.

**Grid Z limits** affects estimates and preserves measurements. **None** leaves estimates unrestricted. **Use data limits** clips to the measured range. **Custom** starts with the property minimum and maximum and lets you edit both.

## Topography, samples and clipping

Enable **Original data points** or **Topography** in the layer list to display them. Original points appear only when available. Add section topography at creation or with **+ → Polyline**.

**Tools → NoData from topography…** creates one BLN per selected file. Choose columns, direction and vertical offset in elevation units. The polygon keeps the band between the surface and its shifted copy. For example, **Subtract offset** with 30 m retains the first 30 m below the surface. Batch mode applies one offset to all files and reports the output folder.

Start each BLN block with the vertex count, flag and optional name. Repeat the first vertex to close the polygon. Flag 0 retains the inside and flag 1 retains the outside. Multiple blocks combine flag 0 interiors and subtract flag 1 interiors. Compound BLN islands are supported.

Use **Tools → Assign NoData…** to select a product and grid, even a hidden one. Select a polygon layer and side, or open a BLN and verify columns. The second header number selects **Retain data inside** (0) or **Retain data outside** (1). **Preview** leaves the grid unchanged. Choose **Apply cut** or **Discard**, then save the project to keep an applied cut.

## Digitize coordinates

Open a section or map and choose **Tools → Digitize…**. Click to record X, Y and interpolated Z from the topmost visible grid. With no visible grid, Z is NaN. In NoData areas X and Y remain available and exported Z is blank. Undo the latest point with Ctrl+Z or select rows and press Delete. The red X follows the selection even after zooming.

**Add as layer** creates the checked layers. **Scatter** needs one point, **Polyline** two and **Polygon** three. Automatic closure affects only the polygon. **Assign NoData** applies it directly to the chosen grid.

Save points separately from the project with **Save as…**. Tab-delimited TXT, CSV and XLSX include Z. BLN uses only X and Y. For BLN, choose the side to keep and mark at least three vertices enclosing an area without crossings. If needed, the application repeats the first vertex and reports closure. A reversed profile still exports original distances for reimport.

## Axes, contours and color scales

Vertical exaggeration starts at 1. When X and Y have the same units, one unit has the same displayed length on either axis, including in exports. A factor of 2 doubles the displayed height. Hide each axis with its ticks and label independently of the grid. Choose separate tick label angles. Maps have ticks on all sides and titles below and to the left. Sections use the bottom and left axes. Both show full coordinate values.

Reversing the profile flips the section and topography and displays decreasing distances from left to right. Digitizing and axis limits use original coordinates. Axis font sizes and topography widths are in points. DXF uses the nearest standard CAD lineweight.

Select a grid layer to edit its own **Levels** and **Color scale**, including colors, lines, labels, opacity and legend.

- **Simple** uses limits from the current product, all products or manual entries. Specify an additive interval or 1–500 bands.
- **Logarithmic** uses positive manual limits and 1–500 geometrically spaced bands, with 16 by default.
- Both methods let you choose the colormap, fills, lines and labels. Choose **Advanced** under **Level method** to load LVL2 or LVL3 styles, or return to **Simple**.

Each level starts a band. Values below the first level have no fill and values above the last use the final color. Include levels at the property extremes to cover the whole range.

In **Levels → Lines and labels**, **Level colors** uses palette colors or LVL2 line colors. **Flat color** sets one line color independently of the fill. **Label decimals (max.)** accepts 0–15 or a blank for automatic precision.

In **Color scale**, set visibility, position, size, title and decimal places. Set a title with units or leave it blank to use the product column name. Decimal places affect display only and default to automatic. **Font size** controls the scale title and numbers independently of **Axes**.

Use **Tools → Create level file…** to edit an existing file or save LVL2 or LVL3. LVL3 supports independent fill and line opacity from 0 to 255 per level. Saving in the same format preserves pattern settings. Rendering uses foreground colors, simple lines and labels. Decorative hatches and textures are omitted. Named colors follow Matplotlib. Explicit RGB values are portable.

## Global scale and mosaics

**Axes → Global proportionality** centers the project's reference span on the selected product using products of the same type. This also applies to mosaic cells. It temporarily overrides individual zoom. Disable it to restore previous views.

In **View → Product mosaic…**, specify rows and columns, select sections or maps and assign cells. Row 1 is at the top and column 1 at the left. Each cell shows the product name. Enable **Show color scale** with equivalent global, manual or LVL2 scales to display a single horizontal legend below the cells. Per-product scaling gives each cell a legend. **Export mosaic…** saves the full figure as PNG, JPEG or a single-page PDF.

## Merge grids

In **Products → Merge products…**, add inputs in the desired order and choose one visible grid per product. Use maps with the same coordinate system or sections with the same distance reference and vertical convention. Check units and EPSG codes.

The initial geometry covers all inputs at the finest spacing on each axis. Copy one input's geometry or edit bounds and density. If spacing does not divide the extent evenly, it adjusts to preserve both endpoints. Check the effective values below the fields.

Choose **Nearest neighbor**, **Bilinear interpolation** or **Cubic convolution**. Cubic convolution falls back to linear interpolation near edges with too few neighbors. Resolve overlap by mean, first, last, minimum, maximum or sum. **First** and **Last** follow list order. NoData contributions are ignored and nodes without valid values remain masked. Name and confirm the result to add it to the project.

## Transform and rename products

In **Tools → Transform…**, select a section or map. **Offset** adds the specified X and Y values. **Mirror X** or **Mirror Y** reflects coordinates about the specified axis value. Replace the suggested midpoint with another value such as zero if needed. The grid, mask, topography and samples move together. Property values stay unchanged.

**Products → Rename product…** updates the selector, future mosaics and batch exports. Save the project to keep names, transformations and scale settings.

## Import and export

**File → Export products…** exports the current product, all products or **Selected products**. Batch export reports completion once. Use **Show product name above plot** for a title. For multiple PDFs, choose **Single file** for a multipage document or **Separate files** for individual documents.

### Current view and CAD

Graphics, DXF and PRSMOD include visible layers. The figure preserves framing, proportions and zoom. Choose DPI for raster resolution. PNG and TIFF support transparency. JPEG has an opaque background. PDF and SVG preserve vectors and support transparency.

DXF R2010 uses solid RGB HATCH entities with inner boundaries for holes. Fill, isolines, topography, axes, grid and scale use separate layers according to visibility. Section blocks store original distances and elevations. Block insertion applies vertical exaggeration relative to the lowest visible elevation. Export at 1× for direct measurements in drawing space. The vector drawing uses the CAD workspace background.

### Individual products

GRD creates one file per visible grid with node coordinates, property values and NoData. PRSMOD also includes editable presentation, topography, available source data and a PNG preview. See the [PRSMOD format](prsmod-format.md) to implement a reader.

**Products → Import product…** adds GRD or PRSMOD files to the current project. Confirm **Section** or **Map** and **Contours** or **Image** per file. GRD requires a type choice. PRSMOD defaults to the stored type and representation. **Products → View product info…** separates source statistics, grid statistics and interpolation method. A dash indicates missing information.

## Grid math

In **Tools → Grid math…**, **Gradient** calculates the vertical derivative per unit of elevation. **Bottom to top** follows increasing elevation. **Top to bottom** reverses the sign. At each valid segment endpoint, the calculation uses the available neighbor.

For **Arithmetic**, choose a product for `a` with **Change product…** and add variables with **+**. Select a **Master grid** and enter a formula such as `a/3 + 2*b + c**0.5`. Use compatible product types, origins and units. Results use the master nodes and bilinear interpolation for other grids. Missing coverage, NoData or undefined expressions produce NoData.

Enter a **Result product name** or leave it blank for automatic naming. Save or export the result like any other product. The grid button with a plus sign opens the same dialog.

## Export points and concatenate profiles

**Products → Export original data points…** exports sample positions and original values, including coincident measurements when stored. Tab-delimited TXT and CSV combine rows under one X, Y, Z header. XLSX uses one worksheet per product. Products without sample locations, such as imported GRD grids, are identified before export. For XY-only products, leave Z blank or recover measurements from the original file. Recovery requires matching locations in any order and applies only to this export.

From the **Extract profiles…** figure, choose **Turn profiles into products…** to create a section per profile. Each curve becomes a line named after its source grid and follows the plot axes, including vertical profiles.

In **Products → Concatenate products…**, select sections, set their order and name the result. Use compatible origins and units because the original coordinates are preserved. The output combines node coordinates, interpolates bilinearly within grids of different resolutions and averages valid contributions. Gaps remain NoData. Different geometries can produce irregular axes, which PRSMOD preserves.

**Tools → Concatenate topography…** processes topographies in selection order, sorts by distance and averages elevations at matching distances. Attach the line to a product or save TXT, CSV, XLSX or a DXF 2D polyline.
