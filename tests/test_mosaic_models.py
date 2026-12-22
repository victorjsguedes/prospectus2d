from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import tkinter as tk
from tkinter import ttk

from matplotlib.backends.backend_agg import FigureCanvasAgg
import numpy as np

from prospectus2d.app import App
from prospectus2d.dados import Section, Level
from prospectus2d.exportacao import export
from prospectus2d.model_tools import rename, transform_model
from prospectus2d.mosaic import MosaicDialog, MosaicView, mosaic_figure
from prospectus2d.projeto import Model, Project, read_project, save_project


def project():
    x, y = np.array([1., 3., 5.]), np.array([10., 12., 14.])
    z = np.ma.array(np.arange(9.).reshape(3, 3) + 1.25, mask=[[1, 0, 0], [0, 0, 0], [0, 0, 0]])
    s = Section("West", "Resistivity", np.array([[1., 13.], [5., 14.]]),
                x, y, z, 2, True, np.array([[1., 11.], [5., 12.]]))
    east = replace(s, name="East", z=z + 10)
    return Project([Model(s), Model(east)], active=0)


class ModelToolsTests(unittest.TestCase):
    def test_global_masked_values_lvl_priority_and_mosaic(self):
        p = project()
        p.settings["range_mode"] = "global"
        fig = mosaic_figure(p, 2, 2, {0: (2, 2)})
        ax = fig.axes[0]
        self.assertEqual(ax.collections[0].get_clim(), (2.25, 19.25))
        self.assertEqual(ax.get_subplotspec().get_topmost_subplotspec().num1, 3)
        self.assertEqual(ax.get_title(), "West")
        p.settings["range_mode"] = "lvl2"
        p.levels = [Level(v, (1, 0, 0), (0, 0, 0), 1, "-", False) for v in [0, 10, 20]]
        fig = mosaic_figure(p, 1, 2, {1: (1, 1), 0: (1, 2)})
        self.assertEqual([ax.get_title() for ax in fig.axes if ax.get_title()], ["East", "West"])
        self.assertEqual(fig.axes[0].collections[0].get_clim(), (0, 20))
        FigureCanvasAgg(fig)
        with TemporaryDirectory() as tmp:
            for fmt, magic in (("png", b"\x89PNG"), ("pdf", b"%PDF")):
                path = Path(tmp) / f"sections.{fmt}"
                export(fig, path, fmt, 100)
                self.assertTrue(path.read_bytes().startswith(magic))
        with self.assertRaises(ValueError):
            mosaic_figure(p, 1, 2, {0: (1, 1), 1: (1, 1)})

    def test_offset_reflect_and_persist(self):
        p = project()
        m = p.models[0]
        original = m.section
        m.settings.update(xmin="1", xmax="5", ymin="10", ymax="14")
        m.view = ((2., 4.), (11., 13.))
        transform_model(m, "Offset", 5, -10)
        np.testing.assert_equal(m.section.x, [6., 8., 10.])
        np.testing.assert_equal(m.section.y, [0., 2., 4.])
        transform_model(m, "Mirror X", 10, 0)
        transform_model(m, "Mirror Y", 0, 0)
        np.testing.assert_equal(m.section.x, [10., 12., 14.])
        np.testing.assert_equal(m.section.y, [-4., -2., 0.])
        np.testing.assert_equal(m.section.samples, [[14., -1.], [10., -2.]])
        np.testing.assert_equal(m.section.topo, [[10., -4.], [14., -3.]])
        np.testing.assert_equal(m.section.z.data, original.z.data[::-1, ::-1])
        np.testing.assert_equal(m.section.z.mask, original.z.mask[::-1, ::-1])
        self.assertEqual(m.view, ((11., 13.), (-3., -1.)))
        self.assertEqual(float(m.settings["xmin"]), 10.)
        np.testing.assert_equal(p.models[1].section.x, original.x)
        p.settings["range_mode"] = "global"
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "project.prs"
            save_project(path, p)
            loaded = read_project(path)
        self.assertEqual(loaded.settings["range_mode"], "global")
        np.testing.assert_equal(loaded.models[0].section.z.mask, m.section.z.mask)
        before = m.section
        with self.assertRaises(ValueError):
            transform_model(m, "Offset", 1e300, 0)
        self.assertIs(before, m.section)

    def test_mixed_project_can_select_maps_from_active_section(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        app.project = project()
        app.project.models[1].section.kind = "map"
        app.show_project()
        self.assertEqual(ttk.Style(app).theme_use(), "sun-valley-light")
        dlg = MosaicDialog(app)
        self.assertEqual(dlg.selected, [app.project.active])
        dlg.selection_page()
        panel = next(w for w in dlg.body.winfo_children() if isinstance(w, ttk.Frame))
        items = next(w for w in panel.winfo_children() if isinstance(w, tk.Listbox))
        self.assertEqual(items.size(), len(app.project.models))
        self.assertIn("map", items.get(1))
        self.assertIn("section",items.get(0))
        dlg.destroy()

    def test_wizard_capacity_redefine_cancel_and_build(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        app.project = project()
        app.show_project()
        def find(parent, typ):
            for widget in parent.winfo_children():
                if isinstance(widget, typ):
                    yield widget
                yield from find(widget, typ)
        def press(dlg, label):
            next(b for b in find(dlg, ttk.Button) if b.cget("text") == label).invoke()
        for retry in (False, True):
            dlg = MosaicDialog(app)
            dlg.cols.set("1")
            press(dlg, "Choose products")
            next(find(dlg, tk.Listbox)).selection_set(0, "end")
            with patch("prospectus2d.mosaic.messagebox.askyesno", return_value=retry):
                press(dlg, "Assign cells")
            if retry:
                dlg.cols.set("2")
                press(dlg, "Choose products")
                press(dlg, "Assign cells")
                press(dlg, "View mosaic")
                preview = next(find(app, MosaicView))
                self.assertEqual(len([ax for ax in preview.fig.axes if ax.get_title()]), 2)
                preview.destroy()
            self.assertFalse(dlg.winfo_exists())
        with patch("prospectus2d.model_tools.choose_item", return_value=1), patch(
                "prospectus2d.model_tools.simpledialog.askstring", return_value="Eastern traverse"):
            rename(app)
        self.assertEqual(app.project.models[1].section.name, "Eastern traverse")
        self.assertEqual(app.project.active, 0)

