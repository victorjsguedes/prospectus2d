"""Directional derivatives and arithmetic on section and map grids."""
import ast
import operator

import numpy as np
from scipy import fft, ndimage

from .dados import Section


def variable(index):
    name = ""
    while index >= 0:
        index, digit = divmod(index, 26)
        name = chr(97 + digit) + name
        index -= 1
    return name


def derived(master, values, name, label, method):
    grid = np.ma.masked_invalid(values)
    if not grid.count():
        raise ValueError("The calculation produced no valid nodes. Check overlap, NoData and the formula.")
    return Section(name, label, master.topo.copy(), master.x.copy(), master.y.copy(),
                   grid, None, clipped=False, interpolation=method, kind=master.kind, representation=master.representation, depth=master.depth)


GRADIENT_DIRECTIONS = ("Top to bottom", "Bottom to top", "Left to right", "Right to left", "Vertical")


def gradient(section, downward):
    # Boolean arguments from earlier callers select the Y direction.
    direction = downward
    if isinstance(downward, bool):
        direction = "Top to bottom" if downward else "Bottom to top"
    if direction not in GRADIENT_DIRECTIONS:
        raise ValueError("Choose a supported gradient direction.")
    if direction == "Vertical":
        return vertical_derivative(section)
    along_x = direction in ("Left to right", "Right to left")
    z = section.z.astype(float).filled(np.nan)
    if along_x:
        z = z.T
    spacing = np.diff(section.x if along_x else section.y)[:, None]
    slopes = np.diff(z, axis=0) / spacing
    result = np.full_like(z, np.nan)
    result[:-1] = slopes
    # At an edge of valid data use the available adjacent pair.
    result[1:] = np.where(np.isfinite(result[1:]), result[1:], slopes)
    if len(z) > 2:
        centered = (slopes[:-1] * spacing[1:] + slopes[1:] * spacing[:-1]) / (spacing[:-1] + spacing[1:])
        result[1:-1] = np.where(np.isfinite(centered), centered, result[1:-1])
    if along_x:
        result = result.T
    if direction in ("Top to bottom", "Right to left"):
        result = -result
    direction = direction.lower()
    return derived(section, result, f"{section.name} · Gradient ({direction})",
                   f"Gradient of {section.property}", f"Derivative along {'X' if along_x else 'Y'} ({direction}) of {section.name}")


def vertical_derivative(section):
    if section.kind != "map":
        raise ValueError("Vertical requires a potential-field map on a constant-height plane.")
    frequencies = []
    for axis in (section.y, section.x):
        steps = np.diff(axis)
        if not steps.size or steps[0] <= 0 or not np.allclose(steps, steps[0], rtol=1e-7, atol=0):
            raise ValueError("Vertical requires equally spaced nodes along each axis.")
        # DCT-II is a Fourier transform with even reflection at each grid edge.
        frequencies.append(np.pi * np.arange(len(axis)) / (len(axis) * steps.mean()))
    data = np.ma.masked_invalid(section.z).astype(float)
    missing = np.ma.getmaskarray(data)
    if missing.all():
        raise ValueError("The map contains no valid nodes.")
    values = data.data
    if missing.any():
        nearest = ndimage.distance_transform_edt(missing, sampling=(np.diff(section.y).mean(),
                                                  np.diff(section.x).mean()),
                                                 return_distances=False, return_indices=True)
        values = values[tuple(nearest)]
    spectrum = fft.dctn(values - values.mean(), type=2, norm="ortho")
    spectrum *= np.hypot(frequencies[0][:, None], frequencies[1])
    dz = np.ma.array(fft.idctn(spectrum, type=2, norm="ortho"), mask=missing)
    return derived(section, dz, f"{section.name} · Vertical derivative", f"d({section.property})/dz",
                   "Spectral derivative +|k|, reflected edges")


def median_filter(section, size):
    if not isinstance(size, int) or size % 2 != 1 or not 1 <= size <= 31:
        raise ValueError("Kernel size must be an odd integer from 1 to 31 nodes.")
    data = np.ma.masked_invalid(section.z).astype(float)
    values = data.filled(np.nan)
    result = values.copy()
    radius = size // 2
    # Process only valid centers; outside the grid and masked neighbors are omitted.
    padded = np.pad(values, radius, constant_values=np.nan)
    windows = np.lib.stride_tricks.sliding_window_view(padded, (size, size))
    rows, cols = np.nonzero(np.isfinite(values))
    batch = max(1, 262144 // size**2)
    for start in range(0, len(rows), batch):
        y, x = rows[start:start+batch], cols[start:start+batch]
        result[y, x] = np.nanmedian(windows[y, x], axis=(-1, -2))
    return derived(section, result, f"{section.name} · Median {size}×{size}", section.property,
                   f"Median filter, {size} × {size} nodes")


def brackets(axis, points):
    right = np.searchsorted(axis, points, side="right").clip(1, len(axis) - 1)
    left = right - 1
    fraction = (points - axis[left]) / (axis[right] - axis[left])
    return left, right, fraction


def aligned(section, master):
    data = section.z.astype(float).filled(np.nan)
    if np.array_equal(section.x, master.x) and np.array_equal(section.y, master.y):
        return data
    left, right, tx = brackets(section.x, master.x)
    low, high, ty = brackets(section.y, master.y)
    result = np.empty(master.z.shape, dtype=float)

    def mix(a, b, t):
        # A zero-weight corner may be NoData even at an exact input node.
        return np.where(t == 0, a, np.where(t == 1, b, (1 - t) * a + t * b))

    for start in range(0, len(master.y), 128):
        rows = slice(start, start + 128)
        bottom = mix(data[low[rows, None], left], data[low[rows, None], right], tx)
        top = mix(data[high[rows, None], left], data[high[rows, None], right], tx)
        result[rows] = mix(bottom, top, ty[rows, None])
    result[:, (master.x < section.x[0]) | (master.x > section.x[-1])] = np.nan
    result[(master.y < section.y[0]) | (master.y > section.y[-1]), :] = np.nan
    return result


OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
             ast.Div: np.divide, ast.Pow: np.power, ast.UAdd: operator.pos, ast.USub: operator.neg}


def formula_tree(expression, names):
    if len(expression) > 1000:
        raise ValueError("Use a formula of at most 1000 characters.")
    try:
        root = ast.parse(expression.strip(), mode="eval").body
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("Invalid formula. Example: a/3 + 2*b + c**0.5") from exc
    used = set()
    nodes = list(ast.walk(root))
    if len(nodes) > 200:
        raise ValueError("The formula is too complex.")
    for node in nodes:
        if isinstance(node, ast.Name) and node.id in names:
            used.add(node.id)
        elif isinstance(node, ast.Constant) and type(node.value) in (float, int):
            try:
                if np.isfinite(float(node.value)):
                    continue
            except OverflowError:
                pass
            raise ValueError("Enter finite numeric constants.")
        elif type(node) not in (*OPERATORS, ast.BinOp, ast.UnaryOp, ast.Load):
            raise ValueError("Use assigned variables, numbers, parentheses and +, -, *, / or **.")
    if not used:
        raise ValueError("Include at least one grid variable in the formula.")
    return root, used


def calculate(node, values, invalid):
    if isinstance(node, ast.Name):
        return values[node.id]
    if isinstance(node, ast.Constant):
        return np.float64(node.value)
    if isinstance(node, ast.UnaryOp):
        return OPERATORS[type(node.op)](calculate(node.operand, values, invalid))
    result = OPERATORS[type(node.op)](calculate(node.left, values, invalid), calculate(node.right, values, invalid))
    invalid |= ~np.isfinite(result)
    return result


def arithmetic(sections, master_index, expression):
    if len({section.kind for section in sections}) != 1:
        raise ValueError("Grid arithmetic requires products of the same type.")
    inputs = {variable(i): s for i, s in enumerate(sections)}
    root, used = formula_tree(expression, inputs)
    master = sections[master_index]
    with np.errstate(all="ignore"):
        values = {key: aligned(inputs[key], master) for key in used}
        invalid = np.zeros(master.z.shape, dtype=bool)
        result = calculate(root, values, invalid)
        for array in values.values():
            invalid |= ~np.isfinite(array)
    sources = ", ".join(f"{k} = {s.name}" for k, s in inputs.items() if k in used)
    return derived(master, np.ma.array(result, mask=invalid), f"Arithmetic · {expression}",
                   "Calculated value", f"Grid arithmetic: {expression} ({sources}); master: {master.name}")

