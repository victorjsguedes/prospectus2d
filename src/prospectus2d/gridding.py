"""Generate an XY grid from distinct observations in physical coordinates."""
import numpy as np
from scipy.interpolate import LinearNDInterpolator, RBFInterpolator
from scipy.spatial import Delaunay

LINEAR = "Linear interpolation on a Delaunay triangulation"
KRIGING = "Ordinary point kriging (linear variogram)"
CURVATURE = "Minimum curvature (thin-plate spline)"
METHODS = (LINEAR, KRIGING, CURVATURE)


def suggested_geometry(xy):
    spans = np.ptp(xy, axis=0)
    if not np.isfinite(spans).all() or np.any(spans <= 0):
        raise ValueError("Grid geometry needs a positive range in both X and Y.")
    intervals = np.maximum(1, np.rint(99 * (spans / spans.max())).astype(int))
    return intervals + 1, spans / intervals


def estimated_grid(xy, values, x, y, method):
    if method not in METHODS:
        raise ValueError("Unknown gridding method.")
    if method == LINEAR:
        # Complete acquired rasters on the requested geometry need no triangulation.
        if len(xy) == len(x) * len(y):
            source_x, ix = np.unique(xy[:, 0], return_inverse=True)
            source_y, iy = np.unique(xy[:, 1], return_inverse=True)
            if np.array_equal(source_x, x) and np.array_equal(source_y, y):
                raster = np.empty((len(y), len(x)))
                raster[iy.ravel(), ix.ravel()] = values
                return np.ma.masked_invalid(raster)
        evaluate = LinearNDInterpolator(Delaunay(xy), values)
    else:
        # Common origin and isotropic scale keep the physical distance ratios.
        origin = xy.min(axis=0)
        scale = np.ptp(xy, axis=0).max()
        points = (xy - origin) / scale
        # The augmented linear-distance RBF system with a constant polynomial
        # is ordinary kriging with a linear semivariogram and zero nugget.
        kernel, degree = ("linear", 0) if method == KRIGING else ("thin_plate_spline", 1)
        local = len(points) > 1024
        fit = RBFInterpolator(points, values, kernel=kernel, degree=degree,
                              neighbors=64 if local else None)

        def evaluate(query):
            query = (query - origin) / scale
            try:
                return fit(query)
            except np.linalg.LinAlgError as exc:
                raise ValueError("A local gridding neighbourhood is singular. Check for collinear sampling lines or use Delaunay.") from exc

    result = np.empty((len(y), len(x)))
    rows = max(1, 8192 // len(x))
    for start in range(0, len(y), rows):
        block = slice(start, start + rows)
        xx, yy = np.meshgrid(x, y[block])
        query = np.column_stack((xx.ravel(), yy.ravel()))
        result[block] = evaluate(query).reshape(xx.shape)
    return np.ma.masked_invalid(result)

