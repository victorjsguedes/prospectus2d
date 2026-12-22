from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import unittest
from zipfile import ZipFile

import ezdxf
import numpy as np
from matplotlib.figure import Figure

from prospectus2d.app import App
from prospectus2d import layer_tools as tools
from prospectus2d.dados import boundaries, clip_grid, prepare
from prospectus2d.grafico import DEFAULTS, draw
from prospectus2d.projeto import Model, Project, read_project, save_project


class LayerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.xyz = self.root / "model.dat"
        self.xyz.write_text("0 0 1\n100 0 2\n0 100 3\n100 100 4\n50 50 5\n")
        self.section = prepare(self.xyz, nx=101, ny=101)
        self.topo = self.root / "a.dat"
        self.topo.write_text("0 70\n100 90\n")

    def test_sloping_offset_and_batch(self):
        b = self.root / "b.dat"
        b.write_text("0 75\n100 95\n")
        for offset, accepted, rejected in [(-30, 65, 43), (10, 85, 65)]:
            folder = tools.write_envelopes([self.topo, b], [None, None], offset, self.root)
            self.assertEqual({p.name for p in folder.iterdir()}, {"a.bln", "b.bln"})
            shapes = boundaries(folder / "a.bln")
            self.assertEqual(shapes[0][0], 0)
            cut = clip_grid(self.section.x, self.section.y, self.section.z, shapes)
            self.assertFalse(cut.mask[accepted, 50])
            self.assertTrue(cut.mask[rejected, 50])
            self.assertTrue(cut.mask[98, 50])
        self.assertFalse(np.ma.getmaskarray(self.section.z)[43, 50])

    def test_dxf_profiles(self):
        dest = self.root / "profile.dxf"
        doc = ezdxf.new()
        doc.modelspace().add_lwpolyline([(100, 90), (50, 75), (0, 70)])
        doc.saveas(dest)
        np.testing.assert_equal(tools.dxf_profile(None, dest), [[0, 70], [50, 75], [100, 90]])
        doc = ezdxf.new()
        doc.modelspace().add_polyline3d([(10, 10, 15), (13, 14, 19), (16, 18, 20)])
        doc.saveas(dest)
        with patch.object(tools, "choose_action", return_value="chain"):
            np.testing.assert_equal(tools.dxf_profile(None, dest), [[0, 15], [5, 19], [10, 20]])
        doc = ezdxf.new()
        doc.modelspace().add_lwpolyline([(1, 10), (1, 30)])
        doc.saveas(dest)
        with self.assertRaises(ValueError):
            tools.dxf_profile(None, dest)
        doc = ezdxf.new()
        doc.modelspace().add_line((0, 1), (2, 3))
        doc.saveas(dest)
        with self.assertRaises(ValueError):
            tools.dxf_profile(None, dest)

    def test_samples_roundtrip_and_old_project(self):
        path = self.root / "new.prs"
        model = Model(self.section)
        model.settings["samples"] = True
        save_project(path, Project([model], active=0))
        model = read_project(path).models[0]
        np.testing.assert_equal(model.section.samples, self.section.samples)
        ax = draw(Figure(), model.section, dict(DEFAULTS, samples=True, reverse=True))
        np.testing.assert_equal(ax.lines[0].get_xdata(), self.section.samples[:, 0])
        old = self.root / "old.prs"
        with ZipFile(path) as source, ZipFile(old, "w") as dest:
            for name in source.namelist():
                if name.endswith("/samples.npy"):
                    continue
                content = source.read(name)
                if name == "projeto.json":
                    meta = json.loads(content)
                    meta["version"] = 3
                    meta["settings"]["topo"] = False
                    del meta["models"][0]["settings"]["samples"]
                    del meta["models"][0]["settings"]["topo"]
                    content = json.dumps(meta)
                dest.writestr(name, content)
        with self.assertRaisesRegex(ValueError, "Unsupported project schema"):
            read_project(old)

    def test_layer_controls_and_reviewed_cut(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        other = prepare(self.xyz, self.topo, nx=51, ny=51)
        app.add_sections([self.section, other])
        self.assertFalse(app.vars["topo"].get())
        self.assertTrue(not next(l for l in app.panel.model.layers if l.role=="topo").visible)
        app.reset()
        self.assertFalse(app.vars["topo"].get())
        app.flush()
        from prospectus2d.preleitura import Mapping
        with patch.object(tools.filedialog, "askopenfilename", return_value=str(self.topo)), patch.object(
                tools, "columns", return_value=Mapping(" ", False, (0, 1))):
            tools.load_topography(app)
        self.assertTrue(app.vars["topo"].get())
        self.assertTrue(next(l for l in app.panel.model.layers if l.role=="topo").visible)
        dest = tools.write_envelopes([self.topo], [None], -30, self.root / "cut.bln")
        initial = other.z.copy()
        for answer in (False, True):
            app.dirty = False
            from prospectus2d.cut_dialog import CutDialog
            dialog = CutDialog(app)
            dialog.product.current(1)
            dialog.refresh()
            dialog.path.set(str(dest))
            with patch("prospectus2d.cut_dialog.columns", return_value=Mapping(",", False, (0, 1))), patch(
                    "prospectus2d.cut_dialog.approve_figure", return_value=answer) as preview:
                dialog.run()
                preview.assert_called_once()
                if not answer:
                    dialog.destroy()
            self.assertEqual(app.dirty, answer)
            self.assertEqual(app.project.active, int(answer))
            self.assertEqual(np.ma.getmaskarray(other.z)[2, 25], answer)
        self.assertFalse(np.ma.getmaskarray(initial)[2, 25])

    def test_cut_preview_buttons(self):
        from tkinter import Toplevel, ttk
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)

        def press(label):
            dialog = next(w for w in app.winfo_children() if isinstance(w, Toplevel))
            buttons = [w for panel in dialog.winfo_children() for w in panel.winfo_children()
                       if isinstance(w, ttk.Button)]
            next(button for button in buttons if button.cget("text") == label).invoke()

        for label, result in (("Discard", False), ("Apply cut", True)):
            app.after(80, press, label)
            self.assertEqual(tools.approve_clip(app, self.section, DEFAULTS, None), result)
