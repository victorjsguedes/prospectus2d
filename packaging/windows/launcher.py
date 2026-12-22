"""Windows entry point and offline packaging check."""
import sys

from prospectus2d.app import App, main


def check_package():
    import rasterio
    from pyproj import CRS
    from shapely.geometry import Point

    CRS.from_epsg(4326)
    Point(0, 0).buffer(1)
    with rasterio.Env() as env:
        if "GTiff" not in env.drivers():
            raise RuntimeError("Missing GTiff driver")
    window = App()
    try:
        window.withdraw()
        window.update_idletasks()
        if not window.icons:
            raise RuntimeError("Missing icons")
    finally:
        window.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["--check-package"]:
        check_package()
    else:
        main()
