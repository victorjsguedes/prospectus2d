from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest
from unittest.mock import patch

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg

from prospectus2d import satellite
from prospectus2d.app import App
from prospectus2d.data import Level, Section
from prospectus2d.plotting import product_defaults
from prospectus2d.mosaic import mosaic_figure
from prospectus2d.profiles import extract, profile_figure
from prospectus2d.project import Model, Project, save_project, read_project


def survey(kind="map"):
    x = np.linspace(-46.67, -46.65, 5)
    y = np.linspace(-23.57, -23.55, 6)
    return Section("Survey", "Field", np.empty((0, 2)), x, y,
                   np.ma.array(x + y[:, None]), None, kind=kind)


class SatelliteLayout(unittest.TestCase):
    def app(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        return app

    def test_epsg_and_per_map_persistence(self):
        s = survey()
        self.assertEqual(satellite.validate("EPSG:4326", satellite.grid_bounds(s)), 4326)
        with self.assertRaisesRegex(ValueError, "UTM"):
            satellite.validate("31983", satellite.grid_bounds(s))
        with self.assertRaisesRegex(ValueError, "latitude"):
            satellite.validate("4326", (300000, 7300000, 300100, 7300100))
        self.assertEqual(satellite.validate("31983", (300000, 7300000, 300100, 7300100)), 31983)
        a, b = [Model(s, dict(product_defaults("map"), epsg=code)) for code in ("4326", "4674")]
        a.settings.update(satellite=True, satellite_resolution="High")
        p = Project([a, b], 0)
        p.copy_properties(a, True)
        with TemporaryDirectory() as folder:
            path = Path(folder, "maps.prs")
            save_project(path, p)
            p = read_project(path)
        self.assertEqual([m.settings["epsg"] for m in p.models], ["4326", "4674"])
        self.assertTrue(p.models[1].settings["satellite"])
        p.copy_properties(p.models[0], True, [1], copy_epsg=True)
        self.assertEqual(p.models[1].settings["epsg"], "4326")
        self.assertEqual(p.models[1].settings["satellite_resolution"], "High")

    def test_download_on_axes_edit_only(self):
        app = self.app()
        app.add_sections([survey()], epsg="4326")
        def raster(key):
            _, (x0, y0, x1, y1), _ = key
            return np.zeros((8, 8, 3), np.uint8), (x0, x1, y0, y1), "Test imagery"
        def loaded():
            timeout = monotonic() + 4
            while not app.fig.axes[0].images and monotonic() < timeout:
                app.update()
                sleep(.01)
            self.assertTrue(app.fig.axes[0].images)
        with patch.dict(satellite.images, clear=True), patch.object(satellite, "fetch", side_effect=raster) as fetch:
            next(l for l in app.panel.model.layers if l.role=="satellite").visible=True
            self.assertTrue(app.render())
            loaded()
            app.fig.axes[0].set_xlim(-46.665, -46.655)
            app.toolbar.push_current()
            app.toolbar.home()
            app.canvas.draw()
            self.assertEqual(fetch.call_count, 1)
            app.vars["xmin"].set("-46.665")
            app.render()
            loaded()
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(fetch.call_args.args[0][1][0], -46.665)
            self.assertTrue(app.fig.axes[0].texts)
            self.assertEqual(app.opacity.get(), 100)
            for transparency, expected in (("Auto", 100), ("64", 36)):
                app.vars["transparency"].set(transparency)
                for enabled in (False, True):
                    next(l for l in app.panel.model.layers if l.role=="satellite").visible=enabled
                    self.assertTrue(app.render(False))
                    self.assertAlmostEqual(app.opacity.get(), expected)

    def test_translucent_fill_has_no_internal_edges(self):
        from matplotlib import colormaps
        from matplotlib.colors import ListedColormap
        from matplotlib.figure import Figure
        from prospectus2d.plotting import draw
        s = survey()
        opt = dict(product_defaults("map"), epsg="4326", satellite=True, transparency="50%",
                   cmap="test_constant_black", bar=False)
        key = satellite.image_key(s, opt, [(s.x[0], s.x[-1]), (s.y[0], s.y[-1])])
        extent = (s.x[0], s.x[-1], s.y[0], s.y[-1])
        colormaps.register(ListedColormap(["black"]), name=opt["cmap"])
        self.addCleanup(colormaps.unregister, opt["cmap"])
        with patch.dict(satellite.images, {key: (np.full((8,8,3), 255, np.uint8), extent, "Credit")}):
            for representation in ("contours", "image"):
                fig = Figure()
                canvas = FigureCanvasAgg(fig)
                ax = draw(fig, replace(s, representation=representation), opt)
                canvas.draw()
                image = np.asarray(canvas.buffer_rgba())
                x, y = ax.transData.transform([(s.x[1], s.y[1]), (s.x[-2], s.y[-2])]).astype(int).T
                interior = image[len(image)-y[1]:len(image)-y[0], x[0]:x[1], :3]
                self.assertLessEqual(np.abs(interior.astype(int) - 128).max(), 1)
                self.assertEqual(len(ax.collections), 1)

    def test_individual_bars_clear_full_coordinate_labels(self):
        s = survey()
        s.x = np.linspace(723000, 723010, len(s.x))
        s.y = np.linspace(7763000, 7763010, len(s.y))
        m = Model(s, product_defaults("map"))
        p = Project([m, m], 0)
        line = extract(s, (s.x[0],s.y[0]), (s.x[-1],s.y[-1]), "A", 1, "Horizontal")
        for position in ("Right", "Below"):
            m.settings["place"] = position
            for fig in (profile_figure(p, m, [line]), mosaic_figure(p, 1, 2, {0:(1,1), 1:(1,2)})):
                canvas = FigureCanvasAgg(fig)
                canvas.draw()
                ax, bar = fig.axes[0], fig.axes[-1] if len(fig.axes) == 3 else fig.axes[1]
                renderer = canvas.get_renderer()
                if position == "Right":
                    gap = bar.bbox.x0 - ax.yaxis.get_tightbbox(renderer).x1
                else:
                    gap = ax.xaxis.get_tightbbox(renderer).y0 - bar.bbox.y1
                self.assertAlmostEqual(gap, renderer.points_to_pixels(6), places=3)

    def test_report_and_shared_bar_resize(self):
        s = survey()
        models = [Model(replace(s, name=str(i)), dict(product_defaults("map"), range_mode="global")) for i in range(3)]
        project = Project(models, 0)
        profile = extract(s, (s.x[0], s.y[0]), (s.x[-1], s.y[-1]), "Diagonal", .002, "Horizontal")
        report = profile_figure(project, models[0], [profile])
        mosaic = mosaic_figure(project, 3, 1, {i: (i+1, 1) for i in range(3)})
        for fig in (report, mosaic):
            FigureCanvasAgg(fig)
            for width in (8, 16):
                fig.set_size_inches(width, 9)
                fig.canvas.draw()
                if fig is report:
                    overview, curve = fig.axes[:2]
                    np.testing.assert_allclose(curve.bbox.intervalx, overview.bbox.intervalx, atol=1)
                else:
                    bar = fig.axes[-1]
                    for ax in fig.axes[:-1]:
                        self.assertLessEqual(bar.bbox.xmax, ax.bbox.xmax + 1)
                        self.assertGreaterEqual(bar.bbox.xmin, ax.bbox.xmin - 1)

    def test_disabled_widths_and_active_modes(self):
        app = self.app()
        s = survey("section")
        app.add_sections([s])
        primary=app.panel.layer
        app.panel.layer=next(l for l in app.panel.model.layers if l.role=="topo")
        app.panel.form()
        from tkinter import ttk
        self.assertTrue(next(w for w in app.panel.options.winfo_children() if type(w) is ttk.Entry).instate(["disabled"]))
        app.panel.layer=primary
        app.panel.form()
        model = app.project.models[0]
        model.levels = [Level(v, "red", "none", 1, "-", False) for v in (-71, -70)]
        app.vars["range_mode"].set("lvl2")
        app.render()
        self.assertTrue(app.line_width_entry.instate(["disabled"]))
        model.levels[0] = replace(model.levels[0], line="black")
        app.render()
        self.assertTrue(app.line_width_entry.instate(["!disabled"]))
        for mode, start in (("ruler", app.start_ruler), ("extract_profiles", app.start_profiles),
                            ("digitize", app.start_digitize)):
            with patch("prospectus2d.app.choose_action", return_value="manual"):
                start()
            self.assertTrue(app.action_buttons[mode].instate(["selected"]))
            for other in {"digitize", "extract_profiles", "ruler"} - {mode}:
                self.assertTrue(app.action_buttons[other].instate(["!selected"]))
        app.digitizer.close()
        self.assertTrue(app.action_buttons["digitize"].instate(["!selected"]))

