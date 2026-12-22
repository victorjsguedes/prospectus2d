from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from prospectus2d.app import App
from prospectus2d.dados import Section
from prospectus2d.grid_dialog import GridMath
from prospectus2d.grid_math import arithmetic, gradient, variable
from prospectus2d.projeto import save_project, read_project


def plane(name, x, y):
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    return Section(name, "Z", np.empty((0, 2)), x, y, np.ma.array(x + 3*y[:, None], mask=False), None)


class Calculations(unittest.TestCase):
    def test_signed_gradient_and_holes(self):
        a = plane("A", [0, 2], [0, 1, 3, 6])
        a.z.mask[1, 0] = True
        for direction, expected in (("Left to right", 1), ("Right to left", -1)):
            horizontal = gradient(a, direction)
            np.testing.assert_allclose(horizontal.z.compressed(), expected)
            self.assertTrue(horizontal.z.mask[1].all())
            self.assertIn("along X", horizontal.interpolation)
        up = gradient(a, False)
        np.testing.assert_equal(up.z.mask[:, 0], [True, True, False, False])
        np.testing.assert_allclose(up.z.compressed(), 3)
        np.testing.assert_allclose(gradient(a, True).z.compressed(), -3)

    def test_vertical_derivative_known_field_and_mask(self):
        nx, ny = 48, 32
        x, y = np.arange(nx)*2., np.arange(ny)*5.
        a = plane("CMA", x, y)
        a.kind = "map"
        wave = np.cos(np.pi*3*(np.arange(nx)+.5)/nx) * np.cos(np.pi*2*(np.arange(ny)[:, None]+.5)/ny)
        a.z = np.ma.array(1500 + wave, mask=False)
        k = np.hypot(3*np.pi/(2*nx), 2*np.pi/(5*ny))
        np.testing.assert_allclose(gradient(a, "Vertical").z, k*wave, atol=2e-12)
        a.z[:] = 350
        a.z.mask[4:8, 1:3] = True
        result = gradient(a, "Vertical")
        np.testing.assert_array_equal(result.z.mask, a.z.mask)
        np.testing.assert_allclose(result.z.compressed(), 0)
        a.kind = "section"
        with self.assertRaises(ValueError):
            gradient(a, "Vertical")

    def test_median_with_spike_holes_and_edges(self):
        from prospectus2d.grid_math import median_filter
        a = plane("Profile", range(5), range(5))
        a.z[:] = 2
        a.z[2, 2] = 80
        a.z.mask[1, 1] = True
        result = median_filter(a, 3)
        np.testing.assert_allclose(result.z.compressed(), 2)
        np.testing.assert_array_equal(result.z.mask, a.z.mask)
        self.assertEqual(a.z[2, 2], 80)
        for bad in (0, 2, -3, 33):
            with self.assertRaises(ValueError):
                median_filter(a, bad)

    def test_master_resampling_mask_and_formula(self):
        a = plane("A", [0, 1, 2, 3], [0, 1, 2])
        b = plane("B", [0, 2], [0, 2])
        b.z.mask[1, 1] = True
        result = arithmetic([a, b, a], 0, "a/3 + 2*b + c**0.5")
        self.assertTrue(result.z.mask[:, 3].all())
        self.assertTrue(result.z.mask[1, 1])
        self.assertFalse(result.z.mask[0, 2])
        self.assertAlmostEqual(result.z[0, 1], 1/3+2+1)
        coarse = arithmetic([a, b], 1, "a-b")
        np.testing.assert_allclose(coarse.z.compressed(), 0)
        np.testing.assert_equal(coarse.x, b.x)
        self.assertIsNone(result.samples)
        self.assertTrue(arithmetic([a], 0, "1/a").z.mask[0, 0])
        self.assertTrue(arithmetic([a], 0, "(1/a)**0").z.mask[0, 0])
        self.assertEqual(variable(26), "aa")
        for formula in ("", "1", "a+b", "open(a)", "a[0]", "a/0"):
            with self.subTest(formula=formula), self.assertRaises(ValueError):
                arithmetic([a], 0, formula)


class Workflow(unittest.TestCase):
    def test_dialogs_properties_and_project_roundtrip(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        app.add_sections([plane(s, [0, 1, 2], [1, 2, 3]) for s in ("One","Two","Three")])
        def confirm_math():
            dialog = next(w for w in app.winfo_children() if isinstance(w, GridMath))
            dialog.result_name.insert(0, "My sum")
            dialog.operation.current(1)
            dialog.toggle()
            self.assertFalse(dialog.inputs)
            dialog.add()
            dialog.add()
            dialog.inputs[1][1].current(1)
            dialog.inputs[1][2].refresh()
            dialog.master_box.current(1)
            dialog.expression.delete(0, "end")
            dialog.expression.insert(0, "a + b")
            dialog.ok()
        app.after(150, confirm_math)
        with patch("prospectus2d.grid_dialog.messagebox.showinfo") as notice:
            GridMath(app, "Grid math")
            notice.assert_called_once()
        self.assertEqual(len(app.project.models), 4)
        self.assertEqual(app.section.name, "My sum")
        np.testing.assert_allclose(app.section.z, app.project.models[0].section.z * 2)
        app.level_method.set("Logarithmic")
        app.change_method()
        app.vars["log_bands"].set("6")
        self.assertTrue(app.render(False))
        self.assertEqual(len(app.fig.axes[0].collections[0].levels), 7)
        from prospectus2d.layer_panel import share
        with patch("prospectus2d.layer_panel.Targets") as dialog:
            dialog.return_value.result=[1]
            share(app,False)
        with TemporaryDirectory() as root:
            p = Path(root) / "calc.prs"
            save_project(p, app.project)
            restored = read_project(p)
        self.assertEqual([m.settings["log_bands"] for m in restored.models], ["16","6","16","6"])
        np.testing.assert_allclose(restored.models[-1].section.z, app.section.z)

