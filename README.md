<img src="src/prospectus2d/icons/logo.png" width="84" alt="Prospectus2D">

# Prospectus2D

Contouring and gridding software made intuitive and accessible. From scattered data to final sections and maps.
Imagined for geophysics, but applicable to a variety of other fields that work with scattered data.
Free and open-source under [GNU GPL v3](LICENSE).

![Resistivity section in Prospectus2D](docs/manual/workspace.png)

## Examples

![Example 00](docs/manual/example00.png)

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

## Features

- Preview columns, add optional topography and BLN boundaries, and create products in batches.
- Interpolate scattered data on a Delaunay triangulation and set the grid size by node count or spacing.
- Adjust contours, vertical exaggeration, profile direction, linear or logarithmic scales, and LVL2 palettes.
- Browse, append and remove products in self-contained `.prs` projects.
- Export individual products or entire projects to PNG, JPEG, TIFF, PDF, SVG, DXF, GRD and PRSMOD.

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
