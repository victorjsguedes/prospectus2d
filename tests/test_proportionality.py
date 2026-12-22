import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from prospectus2d.app import App
from prospectus2d.dados import Level, Section
from prospectus2d.digitize import sample_value
from prospectus2d.exportacao import export
from prospectus2d.grafico import DEFAULTS, draw
from prospectus2d.mosaic import mosaic_figure
from prospectus2d.projeto import Model, Project, read_project, save_project


def model(name, length, depth):
    x = np.linspace(0, length, 5)
    y = np.linspace(-depth, 0, 4)
    z = np.ma.array(2 + x[None, :] - y[:, None])
    return Model(Section(name, "Resistivity", np.empty((0, 2)), x, y, z, 20))


def screen_size(ax, section):
    return abs(ax.transData.transform((section.x[-1], section.y[-1])) -
               ax.transData.transform((section.x[0], section.y[0])))


class ScaleLayoutTests(unittest.TestCase):
    def test_10_to_1_and_shared_colorbar(self):
        a, b = model("Large", 500, 100), model("Small", 50, 10)
        p = Project([a, b], active=0)
        p.settings.update(proportional=True, manual_min="1", manual_max="101")
        b.view = ((10, 12), (-2, -1))
        b.settings["reverse"] = True
        p.levels = [Level(n, (1, 0, 0), (0, 0, 0), 1, "-", False) for n in (0, 10, 20)]
        for mode in ("model", "global", "manual", "lvl2"):
            p.settings["range_mode"] = mode
            fig = mosaic_figure(p, 2, 2, {0:(1,1), 1:(2,2)})
            FigureCanvasAgg(fig).draw()
            sections = [ax for ax in fig.axes if ax.get_title()]
            bars = [ax for ax in fig.axes if not ax.get_title()]
            self.assertEqual(len(bars), 2 if mode == "model" else 1)
            if mode != "model":
                bar = bars[0]
                self.assertEqual(bar.get_xlabel(), "Resistivity")
                self.assertLess(bar.bbox.ymax, min(ax.bbox.ymin for ax in sections))
            self.assertTrue(sections[1].xaxis_inverted())
            np.testing.assert_allclose(screen_size(sections[0], a.section) / screen_size(sections[1], b.section),
                                       [10, 10], rtol=1e-8)
        p.settings["bar"] = False
        self.assertEqual(len(mosaic_figure(p, 1, 2, {0:(1,1), 1:(1,2)}).axes), 2)

    def test_band_count_and_reversed_export(self):
        m = model("Line", 500, 100)
        for distribution in ("Linear", "Logarithmic"):
            opt = dict(DEFAULTS, reverse=True, scale=distribution, band_mode="count", bands="7", step="bad")
            fig = Figure()
            FigureCanvasAgg(fig)
            ax = draw(fig, m.section, opt)
            self.assertEqual(len(ax.collections[0].levels), 8 if distribution == "Linear" else 17)
            self.assertEqual(ax.get_xlim(), (500., 0.))
            xy = (375., -50.)
            self.assertAlmostEqual(sample_value(m.section, *xy), 427.)
            self.assertLess(ax.transData.transform(xy)[0], ax.transData.transform((125, -50))[0])
        for bands in ("", "0", "1.5", "501"):
            with self.assertRaises(ValueError):
                draw(Figure(), m.section, dict(opt, scale="Linear", bands=bands))
        with TemporaryDirectory() as tmp:
            import ezdxf
            path = Path(tmp)/"reverse.dxf"
            export(fig, path, "dxf", 100)
            doc = ezdxf.readfile(path)
            self.assertFalse(doc.audit().errors)
            self.assertTrue(any(ref.dxf.xscale == -1 for ref in doc.modelspace().query("INSERT")))

    def test_interface_toggle_preserves_local_zoom(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        a, b = model("Large", 500, 100), model("Small", 50, 10)
        app.add_sections([a.section, b.section])
        app.project.active = 1
        current = app.project.models[1]
        current.view = ((5, 12), (-4, -2))
        app.show_project()
        app.vars["proportional"].set(True)
        app.vars["reverse"].set(True)
        self.assertTrue(app.render())
        self.assertAlmostEqual(abs(np.diff(app.fig.axes[0].get_xlim())[0]), 500)
        app.vars["proportional"].set(False)
        self.assertTrue(app.render())
        self.assertEqual(app.fig.axes[0].get_xlim(), (12., 5.))
        self.assertEqual(current.view, ((5, 12), (-4, -2)))

    def test_reject_old_reversed_crop(self):
        m = model("Line", 500, 100)
        m.settings.update(reverse=True, xmin="50", xmax="250")
        m.view = ((60, 150), (-90, -10))
        with TemporaryDirectory() as tmp:
            original, old = (Path(tmp)/f"{name}.prs" for name in ("source", "old"))
            save_project(original, Project([m], active=0))
            with ZipFile(original) as src, ZipFile(old, "w") as out:
                for name in src.namelist():
                    data = src.read(name)
                    if name == "projeto.json":
                        meta = json.loads(data)
                        meta["version"] = 5
                        data = json.dumps(meta)
                    out.writestr(name, data)
            with self.assertRaisesRegex(ValueError, "Unsupported project schema"):
                read_project(old)

