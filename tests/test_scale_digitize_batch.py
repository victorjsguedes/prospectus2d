import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from matplotlib.figure import Figure
from openpyxl import load_workbook

from prospectus2d.app import App, ImportDialog, Preview
from prospectus2d.dados import Section
from prospectus2d.digitize import sample_value, save_points
from prospectus2d.grafico import DEFAULTS, draw
from prospectus2d.projeto import Model, Project, read_project, save_project


def plane():
    x = np.array([0., 2., 4.])
    y = np.array([0., 1., 2.])
    z = np.ma.array(x[None, :] + y[:, None] * 2, mask=np.zeros((3, 3), bool))
    return Section("Line", "Resistivity", np.empty((0, 2)), x, y, z, 9)


class ScaleDigitizeBatchTests(unittest.TestCase):
    def test_property_at_click_and_exports(self):
        sec = plane()
        self.assertAlmostEqual(sample_value(sec, 1, .25), 1.5)
        self.assertAlmostEqual(sample_value(sec, 3, .25), 3.5)
        self.assertEqual(sample_value(sec, 4, 2), 8)
        sec.z.mask[0, 0] = True
        self.assertIsNone(sample_value(sec, .25, .1))
        self.assertIsNone(sample_value(sec, 7, 1))
        self.assertAlmostEqual(sample_value(sec, 1.5, .75), 3)
        with TemporaryDirectory() as tmp:
            rows = [(1, .25, 1.5), (7, 1, None)]
            for ext, sep in (("csv", ","), ("txt", "\t")):
                path = Path(tmp) / f"points.{ext}"
                save_points(path, rows)
                with path.open() as stream:
                    self.assertEqual(list(csv.reader(stream, delimiter=sep)),
                                     [["X", "Y", "Z"], ["1", "0.25", "1.5"], ["7", "1", ""]])
            path = Path(tmp) / "points.xlsx"
            save_points(path, rows)
            book = load_workbook(path, read_only=True)
            self.assertEqual(list(book.active.values)[0], ("X", "Y", "Z"))
            self.assertEqual(book.active["C2"].value, 1.5)
            self.assertIsNone(book.active["C3"].value)
            book.close()

    def test_manual_limits_roundtrip(self):
        sec = plane()
        opt = dict(DEFAULTS, range_mode="manual", manual_min="1", manual_max="6")
        ax = draw(Figure(), sec, opt)
        self.assertEqual(ax.collections[0].get_clim(), (1., 6.))
        self.assertEqual(ax.collections[0].extend, "both")
        for lo, hi, scale in (("6", "1", "Linear"), ("nan", "5", "Linear"), ("0", "5", "Logarithmic")):
            with self.assertRaises(ValueError):
                draw(Figure(), sec, dict(opt, manual_min=lo, manual_max=hi, scale=scale))
        p = Project([Model(sec)], active=0)
        p.settings.update(range_mode="manual", manual_min="1", manual_max="6")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "manual.prs"
            save_project(path, p)
            self.assertEqual(read_project(path).settings, p.settings)

    def test_batch_wizard_without_auxiliary_files(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "models"
            folder.mkdir()
            models = [folder / f"{name}.dat" for name in ("a", "b")]
            for file in models:
                file.write_text("0 0 1\n2 0 2\n0 2 3\n2 2 4\n")
            for method in ("folder", "files"):
                with patch("prospectus2d.app.choose_action", return_value=method), patch(
                        "prospectus2d.app.filedialog.askdirectory", return_value=str(folder)), patch(
                        "prospectus2d.app.filedialog.askopenfilenames", return_value=[str(f) for f in models]):
                    app.batch_dialog()
                dialog = next(w for w in app.winfo_children() if isinstance(w, ImportDialog))
                self.assertEqual([v.get() for v in dialog.paths[1:]], ["", ""])
                def confirm_columns():
                    next(w for w in dialog.winfo_children() if isinstance(w, Preview)).confirm()
                dialog.after(50, confirm_columns)
                dialog.geometry_values["nodes"][0].set("11")
                dialog.geometry_values["nodes"][1].set("11")
                dialog.load()
                timeout = app.after(5000, dialog.destroy)
                try:
                    app.wait_window(dialog)
                finally:
                    app.after_cancel(timeout)
            self.assertEqual(len(app.project.models), 4)
            self.assertTrue(all(not m.section.topo.size and not m.section.clipped for m in app.project.models))

