# Prospectus2D User Guide

## Getting started

Prospectus2D turns measured coordinates and property values into 2D sections and maps. Use it to see how resistivity varies along a survey line, compare several lines on the same color scale, or estimate volume between two elevation surfaces. Each map or section is called a **product**. A project can hold several products.

### Start on Windows

Follow the [installation guide](../../README.md) to run from source. If you have the Windows x64 installer, run it and choose the installation scope and shortcuts. Open **Prospectus2D** from the Start menu. You can start working immediately offline. Satellite imagery requires internet access.

Save projects in your own documents folder. To update, close the application and run the new installer. To uninstall, select **Prospectus2D** under Windows Settings > Apps > Installed apps.

See [GNU GPL version 3](../../LICENSE) and the [third-party notices](../../packaging/windows/legal/THIRD-PARTY-NOTICES.txt).

## Make your first section

![A resistivity section in Prospectus2D with the product controls on the left and the plot on the right.](workspace.png)

The **top toolbar** provides shortcuts to common commands. Select the active product in the left panel or step through products with the arrows. Use **Axes**, **Layers**, **Levels** and **Color scale** to edit its presentation. The plot occupies the right side. Use the navigation buttons below it to pan, zoom or return to the initial view.

### From sample data to a saved figure

1. Open **Products > Create product**. Choose **Section** and **Distance, elevation, and property**. Under Data, browse to **prospectus2d/examples/model.csv** inside the application installation folder.
2. Open **Columns**. The sample has a header and uses a semicolon as its delimiter. Assign Distance (m) to the horizontal coordinate, Elevation (m) to the vertical coordinate and Resistivity (Ω·m) to the property.
3. Optionally add **topography.dat** as topography and **boundaries.bln** as the NoData polygon from the same folder. In **Preview set**, check that the layers line up with the measurements.
4. Select **Contours** and **Triangulation with linear interpolation**. Keep the suggested node counts and create the product. Areas outside the sample points’ convex hull have no interpolated value.
5. Press **Ctrl+S** and save a **.prs** file in Documents. Press **Ctrl+E**, select the current product and export a PNG. To resume editing later, open the **.prs** with **File > Open project**.

## Manage and present products

### Choose the right file

**Project (.prs)** keeps the products, their data and display settings together. Open and save the project with **Ctrl+O** and **Ctrl+S**. An asterisk in the title marks unsaved changes. Use **File > Save project as** before trying changes you may want to discard. Saved products can reopen without the original import files.

**Editable product (.prsmod)** carries one product, its grid, display settings and original points when available. Use **File > Export products** to share it. The recipient can add it to an open project with **Products > Import product**. A **GRD** is a grid exchange file: choose it when another program needs gridded values and NoData cells.

**Figures and drawings.** Use **File > Export products** to select the current product, a selection or the entire project. Choose PNG, JPEG or TIFF for raster figures, PDF or SVG for vector output, or DXF for CAD. Keep the project as the editable master.

### Create maps or process a survey batch

**Map a property.** In **Products > Create product**, choose **Map**, map the X, Y and property columns, and review the preview. If coordinates have a known reference system, enter its EPSG code and check that it fits the survey area. The satellite layer needs suitable georeferencing and internet access.

**Choose the grid.** Set node counts or node spacing in each direction. Choose **Triangulation with linear interpolation** for a piecewise linear surface, **Kriging** for ordinary kriging with a linear variogram, or **Minimum Curvature** for a smooth surface. Use **Image** to display the grid or **Contours** to show value intervals.

**Create several products.** Open **Products > Batch wizard** and select input files or a survey folder. In a folder, place measurements in **data**, optional section topography in **topo** and BLN polygons in **boundaries**. Match related filenames by the prefix before the first underscore. Review the sample column mappings before processing the batch.

### Image layers

In **Layers**, choose **+** and select **Online satellite image** for a map with an EPSG code, or turn on the existing satellite layer. The background is the Copernicus Sentinel-2 quarterly mosaic for April–June 2026. Low, Medium (default) and High set the longer display dimension to 512, 1024 and 2048 pixels. Native RGB sampling is 10 m. Finer display settings cannot reveal smaller objects. The image combines observations from different dates. Areas without valid coverage are transparent. Reduce the map extent if it needs more than 12 tiles. Maps outside the UTM grid (80°S to 84°N) or crossing the date line are unsupported.

Loading, reopening or exporting a map can request public tile indexes and parts of image files from data.source.coop (Taylor Geospatial). IP address and tile requests can identify the area. Use only for locations you may disclose. The online layer in an older project uses this same source when reloaded. Keep the Copernicus attribution with published and exported images.

Choose **Base image** to add a local georeferenced raster. Select the layer to edit these settings, which are saved with the project.

- **Alpha channel** uses the original transparency by default. Clear it to display the underlying colors. It is unavailable for new images without alpha. A legacy project may have stored only a rendered mask and may lack the original colors behind clear pixels. Reimport the original for full control.
- **Set transparent color** enables the **Transparent color** picker (initially white). An exact match to the displayed RGB values after import becomes fully transparent. All other pixels retain their alpha if enabled. The color rule also works without an alpha channel.
- **Opacity (%)** scales the resulting transparency on the map. Exporting the layer alone to PNG or GeoTIFF preserves the alpha and color rules independently of map opacity. The project retains the original imported pixels.

### Compare and style

Use **Axes** for coordinates and labels, **Layers** for overlays, **Levels** for contour intervals and **Color scale** for the legend. **Tools > Create level file** lets you build a reusable level definition. To compare products consistently, style one and use **View > Apply current properties to...** to transfer selected settings. Open **View > Product mosaic** to compare several sections or several maps side by side.

Use the **Products** menu to inspect product information, rename or remove products, or combine compatible products. Under **Layers**, load or replace section topography, combine topographic lines, or export original data points when available.

## Analyze a product and get help

### Measure and extract

**Ruler.** Choose **Tools > Ruler** and click two locations on the plot to measure their separation. Check the axis units first. Press **Esc** to leave the tool.

**Extract profiles.** Choose **Tools > Extract profiles**, click the start and end of a line, then press **Enter** to review the sampled profile. Export the profile values or figure from the results. Press **Esc** to cancel selection.

**Digitize.** Choose **Tools > Digitize** and click locations to collect coordinates and the grid value. Undo a point with **Ctrl+Z**. Export points as TXT, CSV or XLSX, or use at least three vertices to save a polygon as BLN.

### Calculate or modify grids

**Grid math.** Open **Tools > Grid math** to calculate a gradient, apply a median filter or evaluate an expression. For a difference, choose the two input products, set the master grid and enter **a-b**. Check coordinate systems and units before combining grids. The master defines the output geometry.

**Transform and mask.** Use **Tools > Transform** to offset or mirror coordinates. **NoData from topography** creates a boundary from a topographic line and an offset. Use **Assign NoData** to preview a BLN polygon before applying the cut. A BLN flag of **0** retains the inside, while **1** cuts the inside.

**Volume between surfaces.** In **Tools > Calculate volume**, choose the upper and lower surfaces or a constant reference, then select the master grid. Check horizontal and vertical units before interpreting the integrated volume. Only the area with valid values on both surfaces contributes.

**Stage-volume curve.** Open **Tools > Calculate stage-volume curve** and select an elevation map. Set the lowest and highest contours and the increment, then calculate. Export the table or curve to show how volume changes with elevation.

### Report a bug, suggest a change or request support

Use [GitHub Issues](https://github.com/victorjsguedes/prospectus2d/issues). Include your application and Windows versions, steps to reproduce the problem, and expected and observed results. Use synthetic examples and remove sensitive information from screenshots.
