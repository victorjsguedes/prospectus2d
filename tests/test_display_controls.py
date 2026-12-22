from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from matplotlib import colors
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from prospectus2d.app import App, ImportDialog
from prospectus2d.dialogos import Preview
from prospectus2d.dados import Section, Level, grid_axes
from prospectus2d.grafico import DEFAULTS, draw
from prospectus2d.projeto import Model, Project, read_project, save_project


class DisplayControls(unittest.TestCase):
    def test_geometry_and_z_defaults(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        dialog = ImportDialog(app)
        self.assertEqual(dialog.z_mode.get(), "data")
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"data.csv"
            path.write_text("X,Y,Z\n0,0,-4.25\n10,0,17\n0,8,3\n")
            dialog.after(50, lambda: next(w for w in dialog.winfo_children() if isinstance(w, Preview)).confirm())
            self.assertTrue(dialog.review(0, str(path)))
        self.assertEqual([float(w.get()) for w in dialog.bounds], [-4.25,17])
        self.assertTrue(all(w.instate(["disabled"]) for w in dialog.bounds))
        dialog.z_mode.set("custom")
        dialog.grid_mode()
        self.assertTrue(all(w.instate(["!disabled"]) for w in dialog.bounds))
        nodes, spacing = (dialog.geometry_values[k] for k in ("nodes","spacing"))
        nodes[0].set("6")
        nodes[1].set("9")
        self.assertEqual([float(w.get()) for w in spacing], [2,1])
        dialog.mode.set("spacing")
        dialog.grid_mode()
        spacing[0].set("3")
        spacing[1].set("2")
        self.assertEqual([int(w.get()) for w in nodes], [5,5])
        axes = grid_axes(np.array([[0,0],[10,8]]),None,None,(3,2))
        self.assertEqual([len(a) for a in axes], [5,5])
        spacing[1].set("")
        self.assertEqual(nodes[1].get(),"")
        dialog.destroy()

    def test_fixed_aspect_centered_with_right_color_scale(self):
        x, y = np.arange(3.), np.arange(15.)
        z = np.ma.array(x + y[:, None])
        fig = Figure(figsize=(10, 5))
        FigureCanvasAgg(fig)
        for kind in ("map", "section"):
            product = Section("Tall", "Z", np.empty((0, 2)), x, y, z, None, kind=kind)
            for place in ("Right", "Below"):
                ax = draw(fig, product, dict(DEFAULTS, place=place))
                fig.canvas.draw()
                actual = ax.get_position()
                area = ax.get_position(original=True)
                self.assertAlmostEqual(actual.x0 + actual.width/2, area.x0 + area.width/2)

    def test_advanced_label_controls_follow_the_active_palette(self):
        x = np.arange(4.)
        section = Section("Map", "CMA", np.empty((0, 2)), x, x, np.ma.array(x+x[:, None]), None)
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        levels = [Level(i, "blue", "black", 1, "-", False) for i in (1, 3)]
        model = Model(section, dict(DEFAULTS, range_mode="lvl2", line_color_mode="Flat color"), levels=levels)
        app.project = Project([model], 0)
        for labeled in (False, True, False):
            model.levels = [replace(level, label=labeled) for level in levels]
            app.show_project()
            for widget in (app.line_mode, app.label_digits, app.line_color_button):
                self.assertEqual(widget.instate(["disabled"]), not labeled)

    def test_contours_axes_and_roundtrip(self):
        x = 700000 + np.arange(30)*.1
        y = 1000000 + np.arange(25)*.1
        z = np.ma.array((x-x.min())[None,:] + (y-y.min())[:,None])
        section = Section("Line","Z",np.empty((0,2)),x,y,z,None)
        opt = dict(DEFAULTS, lines=True, line_color_mode="Flat color", line_color="#ff0088",
                   contour_decimals="1", xangle="35", yangle="20", bar=False)
        fig = Figure(figsize=(8,6))
        FigureCanvasAgg(fig)
        for kind in ("section","map"):
            for filled in (True, False):
                ax = draw(fig,replace(section,kind=kind),dict(opt,filled=filled))
                fig.canvas.draw()
                self.assertEqual(ax.spines["top"].get_visible(),kind=="map")
                self.assertEqual(ax.spines["right"].get_visible(),kind=="map")
                for axis, rotation in ((ax.xaxis,35), (ax.yaxis,20)):
                    tick = axis.get_major_ticks()[1]
                    self.assertEqual(tick.label1.get_rotation(),rotation)
                    self.assertEqual(tick.label2.get_visible(),kind=="map")
                    self.assertFalse(axis.get_offset_text().get_text())
                    self.assertGreater(float(tick.label1.get_text()),600000)
                    self.assertNotIn("e",tick.label1.get_text().lower())
                labels=ax.collections[-1].labelTexts
                self.assertTrue(labels)
                for label in labels:
                    self.assertEqual(colors.to_hex(label.get_color()),"#ff0088")
                    self.assertLessEqual(len(label.get_text().partition(".")[2]),1)
        for fill in (False,True):
            ax = draw(fig,section,dict(opt, filled=fill, line_color_mode="Level colors"))
            lines = ax.collections[-1]
            self.assertGreater(len(set(map(colors.to_hex,lines.get_edgecolors()))),1)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"angles.prs"
            save_project(path,Project([Model(section,opt)],0))
            loaded = read_project(path)
            actual = loaded.options(loaded.models[0])
            for key in ("xangle","yangle","line_color","line_color_mode","contour_decimals"):
                self.assertEqual(actual[key],opt[key])

