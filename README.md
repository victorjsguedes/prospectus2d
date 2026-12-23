<img src="src/prospectus2d/icons/logo.png" width="84" alt="Prospectus2D">

# Prospectus2D – From scattered data to final sections and maps

Turn scattered XYZ measurements into regular grids and map them as contours or images with **Prospectus2D**.
Suitable for any study that relies on measurements at scattered points and needs to result in a cross-section or map.
Imagined for geophysicists, but applicable to many other fields of sciences.
Written in Python with AI generated code. 
Free and open-source under [GNU GPL v3](LICENSE).

## Main features

- User-friendly and intuitive graphical interface.
- Import a csv, txt, dat or xlsx file, pick the X, Y and Z columns and grid one column or several in a single run.
- Three gridding methods (triangulation with linear interpolation, kriging, and minimum curvature).
- Contours with automatic or manual levels, major lines, labels, filled bands.
- Profiles along drawn or imported lines.
- Blanking outside the data, with a NoData file or a drawn polygon.
- Controllable vertical exaggeration of sections.
- Hillshading on grids represented as images. 
- Copernicus Sentinel-2 online satellite imagery.
- Grid math (arithmetic operations, gradient, and filter).
- Volumes between two surfaces or a surface and a plane.
- Stage-volume curve.
- Export individual products or entire projects to PNG, JPEG, TIFF, PDF, SVG, DXF and GRD.

## Examples

<table>
  <tr>
    <td width="50%"><a href="docs/manual/example00.png"><img src="docs/manual/example00.png" width="440" alt="Example 00" /></a></td>
    <td width="50%"><a href="docs/manual/example01.png"><img src="docs/manual/example01.png" width="440" alt="Example 01" /></a></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/manual/example02.png"><img src="docs/manual/example02.png" width="440" alt="Example 02" /></a></td>
    <td width="50%"><a href="docs/manual/example03.png"><img src="docs/manual/example03.png" width="440" alt="Example 03" /></a></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/manual/example04.png"><img src="docs/manual/example04.png" width="440" alt="Example 04" /></a></td>
    <td width="50%"><a href="docs/manual/example05.png"><img src="docs/manual/example05.png" width="440" alt="Example 05" /></a></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/manual/example06.png"><img src="docs/manual/example06.png" width="440" alt="Example 06" /></a></td>
    <td width="50%"><a href="docs/manual/example07.png"><img src="docs/manual/example07.png" width="440" alt="Example 07" /></a></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/manual/example08.png"><img src="docs/manual/example08.png" width="440" alt="Example 08" /></a></td>
    <td width="50%"><a href="docs/manual/example09.png"><img src="docs/manual/example09.png" width="440" alt="Example 09" /></a></td>
  </tr>
</table>

## Installing on Windows

[Download Prospectus2D 1.0.0 for Windows x64](https://github.com/victorjsguedes/prospectus2d/releases/download/v1.0.0/Prospectus2D-1.0.0-Setup.exe) · [Release notes and SHA-256](https://github.com/victorjsguedes/prospectus2d/releases/tag/v1.0.0)

Run the setup, read the license and follow the instructions. Open **Prospectus2D** using one of the created shortcuts.

## Run from source code

Use Python 3.10 or higher with Tcl/Tk. In the repository folder, open PowerShell and run:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m prospectus2d
```

After installation, it is also possible to open the application with **Start.cmd**. In an already activated Python environment, use `python -m pip install -e .` and `python -m prospectus2d`.

## Development

The application code is in `src/prospectus2d/`. Icons and synthetic data are included with the installed package. Dependencies, version, and startup command are located in `pyproject.toml`.

With the installation environment described above:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip wheel --no-deps --wheel-dir dist .
```

Consult the [user guide](docs/user-guide.md), the [architecture and project format](docs/architecture.md) and the [contribution guide](CONTRIBUTING.md). To build the Windows installer, see the [instructions for **Build installer.cmd**](packaging/windows/README.md).

## License

The Prospectus2D source code is distributed under the [GNU General Public License, version 3](LICENSE) (GPL-3.0-only). The program may be used, studied, modified, and distributed under the terms of this license. Libraries, fonts, and external data retain their licenses and attributions. Consult the [third-party notices](packaging/windows/legal/THIRD-PARTY-NOTICES.txt).
