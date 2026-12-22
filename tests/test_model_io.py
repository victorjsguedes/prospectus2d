from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np

from prospectus2d.app import App
from prospectus2d.dados import prepare
from prospectus2d.dialogos import ExportDialog
from prospectus2d.model_io import import_models, model_info
from prospectus2d.projeto import Project, read_project, save_project
from prospectus2d.grid_io import read_grid, write_grid


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        source = self.root / "survey.csv"
        source.write_text("X,Y,Resistivity\n0,0,10\n2,0,20\n0,2,30\n2,2,40\n2,2,40\n", encoding="utf8")
        self.section = prepare(source, nx=7, ny=5)
        self.section.z.mask[1, 2] = True

    def app(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        return app

    def test_grd_and_model_information(self):
        path = self.root / "test.grd"
        write_grid(path, self.section)
        imported = read_grid(path)
        self.assertEqual(path.read_bytes()[:4], b"DSRB")
        np.testing.assert_array_equal(imported.z.mask, self.section.z.mask)
        np.testing.assert_array_equal(imported.z.compressed(), self.section.z.compressed())
        self.assertIn("Source rows: 5", model_info(self.section))
        self.assertIn("Property mean: 28", model_info(self.section))
        self.assertIn("Gridding method: —", model_info(imported))
        self.assertIn("Source rows: —", model_info(imported))
        with path.open("rb+") as stream:
            stream.truncate(80)
        with self.assertRaises(ValueError):
            read_grid(path)

    def test_selected_export_and_import(self):
        app = self.app()
        app.add_sections([self.section])
        app.demo()
        app.demo()
        app.project.models[0].settings.update(proportional=True, range_mode="global", cmap="viridis", band_mode="count", bands="8")
        next(l for l in app.project.models[0].layers if l.role=="samples").visible=True
        app.project.active = 0
        app.show_project()
        dlg = ExportDialog(app)
        dlg.scope.set("selected")
        dlg.format.set("PRSMOD")
        dlg.include_name.set(True)
        dlg.adjust()
        dlg.picker.selection_clear(0, "end")
        dlg.picker.selection_set(0)
        dlg.picker.selection_set(2)
        with patch("prospectus2d.dialogos.filedialog.askdirectory", return_value=str(self.root)), patch(
                "prospectus2d.dialogos.messagebox.showinfo") as info:
            dlg.save()
            info.assert_called_once()
        files = sorted(self.root.rglob("*.prsmod"))
        self.assertEqual(len(files), 2)
        self.assertTrue(files[1].name.startswith("003"))
        with ZipFile(files[0]) as archive:
            meta = json.loads(archive.read("projeto.json"))
            self.assertEqual(meta["display"]["title"], self.section.name)
            self.assertFalse(app.fig.axes[0].get_title())
            self.assertEqual(len(meta["models"]), 1)
            self.assertEqual(meta["display"]["options"]["cmap"], "viridis")
            self.assertEqual(meta["display"]["xlim"], list(app.fig.axes[0].get_xlim()))
            self.assertEqual(len(meta["display"]["contour_levels"]), 9)
            self.assertTrue(archive.read("preview.png").startswith(b"\x89PNG"))
            sample_z = np.load(BytesIO(archive.read("0/sample_values.npy")), allow_pickle=False)
            self.assertEqual(sorted(sample_z), [10, 20, 30, 40])
        app.project = Project()
        app.show_project()
        with patch("prospectus2d.model_io.filedialog.askopenfilenames", return_value=[str(files[0])]):
            with patch("prospectus2d.model_io.ImportOptions") as options:
                options.return_value.result = ("section", "contours")
                import_models(app)
        self.assertEqual(len(app.project.models), 1)
        self.assertEqual(app.project.models[0].settings["range_mode"], "global")
        np.testing.assert_allclose(app.fig.axes[0].get_xlim(), meta["display"]["xlim"])
        self.assertEqual(app.project.value_range(app.project.models[0].settings), tuple(meta["display"]["value_range"]))
        dest = self.root / "imported.prs"
        save_project(dest, app.project)
        restored = read_project(dest)
        self.assertEqual(restored.models[0].section.source_stats["mean"], 28)
        self.assertEqual(restored.models[0].display_context, app.project.models[0].display_context)
        before = len(app.project.models)
        grd = self.root / "more.grd"
        write_grid(grd, self.section)
        with patch("prospectus2d.model_io.filedialog.askopenfilenames", return_value=[str(grd)]):
            with patch("prospectus2d.model_io.ImportOptions") as options:
                options.return_value.result = ("section", "contours")
                import_models(app)
        self.assertEqual(len(app.project.models), before + 1)
        self.assertIsNone(app.section.interpolation)

