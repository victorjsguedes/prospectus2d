from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.text import Annotation

from prospectus2d.app import App
from prospectus2d.data import Section
from prospectus2d.plotting import DEFAULTS, draw
from prospectus2d.project import read_project, save_project


def product(representation):
    x, y = np.array([0., 2., 5.]), np.array([0., 3., 7.])
    z = np.ma.array([[3., 4., 2.], [1., 6., 4.], [2., 4., 1.]], mask=False)
    z.mask[0, 0] = True
    return Section("Bed", "Value", np.empty((0, 2)), x, y, z, None, representation=representation)


class ProductTools(unittest.TestCase):
    def test_refined_shading_preserves_mask_extent_and_contour_width(self):
        fig = Figure()
        FigureCanvasAgg(fig)
        s = product("image")
        original = s.z.copy()
        options = dict(DEFAULTS, image_resolution="4×", contour_width="2.25", lines=True)
        ax = draw(fig, s, options)
        fig.canvas.draw()
        mesh = ax.collections[0]
        self.assertEqual(mesh.get_array().shape, (12, 12))
        mask = np.ma.getmaskarray(mesh.get_array())
        np.testing.assert_array_equal(mask, s.z.mask.repeat(4, 0).repeat(4, 1))
        before = mesh.get_facecolors().copy()
        ax = draw(fig, s, dict(options, hillshade=True))
        fig.canvas.draw()
        after = ax.collections[0].get_facecolors()
        np.testing.assert_array_equal(before[:, 3], after[:, 3])
        self.assertFalse(np.allclose(before, after))
        np.testing.assert_equal(s.z, original)
        self.assertTrue(np.all(ax.collections[1].get_linewidths() == 2.25))
        np.testing.assert_allclose(ax.collections[0].get_coordinates()[[0, -1],[0, -1]], [[-1,-1.5],[6.5,9]])

    def test_shading_uses_source_slopes_next_to_missing_nodes(self):
        from prospectus2d.plotting import surface_light
        x = np.array([0., 2., 5., 6., 10.])
        y = np.array([0., 1., 3., 7., 8.])
        z = np.ma.array(2*x[None, :] - y[:, None], mask=False)
        z.mask[2, 2] = True
        light = surface_light(z, x, y)
        np.testing.assert_array_equal(light.mask, z.mask)
        np.testing.assert_allclose(light.compressed(), (1.5 + 2**-.5) / np.sqrt(6))

    def test_product_controls_and_ruler(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        app.add_sections([product("image"), product("contours")])
        self.assertEqual(app.image_controls.winfo_manager(), "grid")
        self.assertTrue(app.fill_check.instate(["disabled"]))
        app.vars["hillshade"].set(True)
        app.vars["image_resolution"].set("2×")
        app.vars["contour_width"].set("1.7")
        self.assertTrue(app.flush())
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"curve.prs"
            save_project(path, app.project)
            saved = read_project(path)
            self.assertTrue(saved.models[0].settings["hillshade"])
            self.assertEqual(saved.models[0].settings["image_resolution"], "2×")
            self.assertEqual(saved.models[0].settings["contour_width"], "1.7")
        app.action_buttons["ruler"].invoke()
        app.canvas.draw()
        r = app.ruler
        def event(x, y):
            return SimpleNamespace(button=1, inaxes=app.fig.axes[0], xdata=x, ydata=y)
        with patch("prospectus2d.ruler.Annotation", wraps=Annotation) as label:
            r.click(event(0, 0))
            r.move(event(1, 1))
            self.assertEqual(label.call_args.args[0], "1.41")
            r.click(event(3, 4))
            r.move(event(5, 7))
            self.assertEqual(label.call_args.args[0], "5")
            self.assertTrue(r.fixed)
            r.click(event(2, 3))
            self.assertFalse(r.fixed)
            self.assertEqual(r.start, (2, 3))
        app.update()
        widget = app.canvas.get_tk_widget()
        widget.focus_force()
        app.update()
        widget.event_generate("<Escape>")
        app.update()
        self.assertIsNone(r.model)
        app.start_ruler()
        app.step_model(1)
        self.assertIsNone(r.model)
        self.assertEqual(app.image_controls.winfo_manager(), "")
        self.assertTrue(app.fill_check.instate(["!disabled"]))

