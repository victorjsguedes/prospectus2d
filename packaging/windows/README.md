# Prospectus2D for Windows x64

Use 64-bit Python 3.12 with Tcl/Tk and Conda metadata, MinGW64 and Inno Setup 6. The build uses the versions pinned in `requirements-build.txt`. Activate Python 3.12 and run the following commands in PowerShell from the repository root.

```powershell
python -m venv .venv-build
$python = (Resolve-Path .\.venv-build\Scripts\python.exe).Path
& $python -m pip install -r packaging\windows\requirements-build.txt
$env:PYTHONPATH = "$PWD\src"
& $python -m unittest discover -s tests -v
.\packaging\windows\build.ps1 -Python $python -PreflightOnly
.\packaging\windows\build.ps1 -Python $python
```

## Rebuild the installer

Open **Build installer.cmd** in the repository root. It checks `.venv-build` first, then looks for the local P2DBuild environment. To choose another environment, drag its `python.exe` onto the script. Run `& ".\Build installer.cmd" --check` to check prerequisites without compiling. To specify another Inno Setup installation, pass `-ISCC` to the PowerShell script.

Each build creates a new subfolder under `dist/Prospectus2D-<version>`. The script checks dependencies, resources, window startup, licenses and checksums. Keep the standalone folder intact. The terminal displays the installer path and SHA-256 digest when the build finishes.

The installer has its own identifier, installation folder and shortcuts. It requires acceptance of the GNU GPLv3 text in `LICENSE` and uses icons from `src/prospectus2d/icons` and wizard images from `packaging/windows`.

## Before distribution

Review the licenses and sources for the native libraries in the build, including FreeXL and SpatiaLite. Update the inventory in `legal` and its `SHA256SUMS.txt` when the contents change. Test installation, offline startup, projects, exports and uninstallation in an isolated Windows environment. Provide the corresponding source for the same revision alongside the installer, including build scripts, resources and applicable third-party materials.
