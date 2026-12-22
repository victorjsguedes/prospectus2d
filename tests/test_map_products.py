from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from prospectus2d.app import App, ImportDialog
from prospectus2d.dados import prepare
from prospectus2d.exportacao import export_model
from prospectus2d.grid_math import arithmetic, gradient
from prospectus2d.model_io import import_models
from prospectus2d.mosaic import mosaic_figure
from prospectus2d.preleitura import Mapping
from prospectus2d.projeto import batch_files, prepare_batch, read_project, save_project
from prospectus2d.grid_io import write_grid


class MapProducts(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / "data"
        self.data.mkdir()
        self.path = self.data / "A_values.csv"
        self.path.write_text("X,Y,R\n0,0,0\n2,0,4\n0,2,8\n")
        self.mapping = Mapping(",", True, (0, 1, 2))

    def test_batch_limits_and_calculations(self):
        (self.root / "topo").mkdir()
        (self.root / "topo" / "A_topo.dat").write_text("0 1\n2 3\n")
        boundaries = self.root / "boundaries"
        boundaries.mkdir()
        bln = boundaries / "A.bln"
        bln.write_text("5,1\n1,1\n1,2\n2,2\n2,1\n1,1\n")
        entries = batch_files(self.data, "map")
        self.assertEqual(entries[0][1], (self.path, None, bln))
        section_paths = batch_files(self.root, "section")[0][1]
        self.assertIsNotNone(section_paths[1])
        product, = prepare_batch(entries, (self.mapping, None, None),
                                 dict(kind="map", nx=9, ny=9, z_mode="custom", z_bounds=("2","6")))
        self.assertEqual(product.kind, "map")
        self.assertFalse(product.topo.size)
        self.assertEqual((product.z.min(), product.z.max()), (2,6))
        self.assertTrue(product.z.mask[-1,-1])
        np.testing.assert_array_equal(np.sort(product.sample_values), [0,4,8])
        self.assertEqual(arithmetic([product], 0, "a+1").kind, "map")
        self.assertEqual(gradient(product, False).kind, "map")
        section = prepare(self.path, nx=9, ny=9, z_mode="data")
        self.assertEqual((section.z.min(), section.z.max()), (0,8))
        with self.assertRaisesRegex(ValueError, "same type"):
            arithmetic([section,product], 0, "a+b")
        with self.assertRaisesRegex(ValueError, "maximum"):
            prepare(self.path, kind="map", z_mode="custom", z_bounds=(5,4))

    def test_depth_batch_and_product_roundtrip(self):
        from prospectus2d.projeto import Model, Project
        from prospectus2d.grafico import product_defaults
        topo = self.root / "topo.csv"
        topo.write_text("distance,depth\n0,-1\n2,2\n")
        bln = self.root / "bounds.bln"
        bln.write_text("5,0\n0,0\n2,0\n2,2\n0,2\n0,0\n")
        entries = [(name, (self.path, topo, bln)) for name in ("Line A", "Line B")]
        lines = prepare_batch(entries, (self.mapping,None,None), dict(depth=True,nx=9,ny=9))
        for section in lines:
            self.assertTrue(section.depth)
            np.testing.assert_allclose(section.topo[:,1], [-1,-2])
            np.testing.assert_allclose(section.y[[0,-1]], [-2,0])
            np.testing.assert_allclose(section.samples[:,1], [-2,0,0])
            self.assertTrue(section.z.count())
        model = Model(lines[0], product_defaults("section", True))
        project = Project([model], 0)
        for ext in ("prs", "prsmod"):
            path = self.root / ("depth." + ext)
            save_project(path, project, display={} if ext == "prsmod" else None)
            result = read_project(path, standalone=ext == "prsmod").models[0]
            self.assertTrue(result.section.depth)
            self.assertEqual(result.settings["ylabel"], "Depth (m)")

    def test_preview_scale_and_depth(self):
        from matplotlib.colors import LogNorm
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        dialog = ImportDialog(app)
        dialog.vertical.set("depth")
        dialog.refresh_kind()
        dialog.paths[0].set(str(self.path))
        dialog.reviewed[0] = str(self.path)
        dialog.mappings[0] = self.mapping
        for values, log in (((1, 10, 100), True), ((0,10,100), False), ((1,3,6), False)):
            self.path.write_text(f"X,Y,R\n0,0,{values[0]}\n2,0,{values[1]}\n0,2,{values[2]}\n")
            dialog.preview_set()
            dialog.preview_canvas.draw()
            ax, bar = dialog.preview_fig.axes
            scatter, = ax.collections
            self.assertEqual(isinstance(scatter.norm, LogNorm), log)
            self.assertEqual(ax.get_aspect(), 1.)
            self.assertEqual(ax.get_ylabel(), "Depth")
            self.assertEqual(min(scatter.get_offsets()[:,1]), -2)
            self.assertLessEqual(bar.bbox.width, ax.bbox.width)
            self.assertLessEqual(bar.bbox.ymax, ax.bbox.ymin)
        self.path.write_text("X,Y,R\n0,0,1\n1000,0,2\n0,2,3\n")
        dialog.preview_set()
        dialog.preview_fig.set_size_inches(5, 7)
        dialog.preview_canvas.draw()
        ax, bar = dialog.preview_fig.axes
        bottom = bar.get_tightbbox(dialog.preview_canvas.get_renderer()).ymin
        midpoint = (ax.bbox.ymax + bottom) / (2 * dialog.preview_fig.bbox.height)
        self.assertAlmostEqual(midpoint, .5, delta=.08)
        dialog.destroy()

    def test_project_navigation_import_export_and_mosaic(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        app.demo()
        dialog = ImportDialog(app)
        dialog.product_kind.set("map")
        dialog.refresh_kind()
        self.assertTrue(all(not w.grid_info() for w in dialog.topo_widgets))
        dialog.paths[0].set(str(self.path))
        dialog.paths[1].set("ignored-when-building-a-map")
        dialog.reviewed[0] = str(self.path)
        dialog.mappings[0] = self.mapping
        dialog.epsg.set("4326")
        dialog.preview_set()
        self.assertEqual(len(dialog.preview_fig.axes), 2)
        scatter, = dialog.preview_fig.axes[0].collections
        self.assertEqual(scatter.get_cmap().name, "jet")
        np.testing.assert_array_equal(scatter.get_array(), [0, 4, 8])
        dialog.z_mode.set("custom")
        dialog.grid_mode()
        for e, v in zip(dialog.bounds, ("2","6")):
            e.insert(0, v)
        dialog.load()
        timeout = app.after(5000, dialog.destroy)
        app.wait_window(dialog)
        app.after_cancel(timeout)
        self.assertEqual(app.section.kind, "map")
        self.assertIn("2 · map", app.navigator.get())
        self.assertEqual(app.vars["bar_label"].get(), "R")
        self.assertEqual(app.vars["xlabel"].get(), "X (m)")
        self.assertEqual(app.vars["ylabel"].get(), "Y (m)")
        self.assertTrue(app.reverse_check.instate(["disabled"]))
        self.assertTrue(app.exaggeration_entry.instate(["disabled"]))
        self.assertFalse(any(l.role=="topo" for l in app.panel.model.layers))
        self.assertEqual((app.section.z.min(),app.section.z.max()), (2,6))
        project = app.project
        section, product = project.models
        self.assertEqual(project.indices_of_kind("map"), [1])
        app.vars["proportional"].set(True)
        app.vars["grid"].set(True)
        self.assertTrue(app.render(False))
        np.testing.assert_allclose(project.spatial_spans(project.options(product), product), [2,2])
        project.copy_properties(product, True)
        self.assertFalse(project.options(section)["grid"])
        mixed=mosaic_figure(project, 1, 2, {0:(1,1), 1:(1,2)})
        self.assertEqual(len([ax for ax in mixed.axes if ax.get_title()]),2)
        for fmt in ("prsmod","png"):
            export_model(project, app.fig, 1, self.root / ("map."+fmt), fmt, 100, False)
        self.assertEqual(read_project(self.root/"map.prsmod", standalone=True).models[0].section.kind,"map")
        write_grid(self.root/"A.grd", product.section)
        with patch("prospectus2d.model_io.filedialog.askopenfilenames",return_value=[str(self.root/"A.grd"),str(self.root/"map.prsmod")]), patch("prospectus2d.model_io.ImportOptions") as chooser:
            from types import SimpleNamespace
            chooser.side_effect = [SimpleNamespace(result=("map", "image"))]
            import_models(app)
            self.assertEqual([c.args[-2:] for c in chooser.call_args_list],[("section","contours")])
        self.assertEqual([m.section.representation for m in project.models[-2:]], ["image", "contours"])
        self.assertEqual(project.models[-1].settings["epsg"], "4326")
        self.assertEqual(project.indices_of_kind("map"), [1,2,3])
        self.assertEqual(len(mosaic_figure(project,1,2,{1:(1,1),2:(1,2)}).axes),4)
        save_project(self.root/"mixed.prs",project)
        restored = read_project(self.root/"mixed.prs")
        self.assertEqual([m.section.kind for m in restored.models],["section","map","map","map"])
        app.navigator.current(0)
        app.navigate()
        self.assertTrue(any(l.role=="topo" for l in app.panel.model.layers))
        self.assertTrue(app.reverse_check.instate(["!disabled"]))

