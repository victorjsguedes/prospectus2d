from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from matplotlib.backend_bases import MouseEvent
from matplotlib.figure import Figure
from openpyxl import load_workbook

from prospectus2d.app import App, SAMPLE
from prospectus2d.dados import boundaries, prepare
from prospectus2d.dialogos import ExportDialog
from prospectus2d.digitize import save_points
from prospectus2d.grafico import DEFAULTS, draw
from prospectus2d.projeto import Model, Project, batch_files, prepare_batch, read_project, save_project


class ImportTests(unittest.TestCase):
    def test_optional_files_and_labels(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "models").mkdir()
            for name in ("A", "B"):
                copyfile(SAMPLE / "model.csv", root / "models" / f"{name}.csv")
            entries = batch_files(root)
            self.assertTrue(all(paths[1:] == (None, None) for _, paths in entries))
            (root / "topo").mkdir()
            (root / "nodata").mkdir()
            copyfile(SAMPLE / "topography.dat", root / "topo/B.dat")
            copyfile(SAMPLE / "boundaries.bln", root / "nodata/A.bln")
            a, b = prepare_batch(batch_files(root), (None,) * 3, dict(nx=50, ny=40))
            self.assertTrue(a.clipped)
            self.assertFalse(b.clipped)
            self.assertGreater(b.topo.size, 0)
            c = prepare(SAMPLE / "model.csv", nx=50, ny=40)
            self.assertFalse(c.clipped)
            project = Project(models=[Model(a), Model(b), Model(c)], active=0)
            dest = root / "test.prs"
            save_project(dest, project)
            a = read_project(dest).models[0].section
            self.assertEqual(a.topo.shape, (0, 2))
            for enabled in (True, False):
                ax = draw(Figure(), a, dict(DEFAULTS, reverse=True, lines=True, contour_labels=enabled))
                self.assertEqual(bool(ax.texts), enabled)


class DigitizeTests(unittest.TestCase):
    def test_files_and_polygon(self):
        points = [(1., 1.), (2., 1.), (2., 3.)]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for ext, delimiter in (("csv", ","), ("txt", "\t")):
                dest = root / f"points.{ext}"
                self.assertFalse(save_points(dest, points))
                lines = dest.read_text().splitlines()
                self.assertEqual(lines[0], delimiter.join(("X", "Y")))
                self.assertEqual([tuple(map(float, row.split(delimiter))) for row in lines[1:]], points)
            dest = root / "points.xlsx"
            save_points(dest, points)
            book = load_workbook(dest, read_only=True)
            try:
                self.assertEqual(list(book.active.values), [("X", "Y"), *points])
            finally:
                book.close()
            dest = root / "hole.bln"
            self.assertTrue(save_points(dest, points))
            [(flag, (ring,))] = boundaries(dest)
            self.assertEqual(flag, 1)
            self.assertEqual(list(map(tuple, ring)), points + points[:1])
            self.assertFalse(save_points(dest, points + points[:1], (0, 10)))
            self.assertEqual(boundaries(dest)[0][1][0][0, 0], 9)
            previous = dest.read_bytes()
            with self.assertRaises(ValueError):
                save_points(dest, [(0, 0), (1, 1), (2, 2)])
            self.assertEqual(dest.read_bytes(), previous)

    def test_batch_shows_one_completion_for_two_files(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        app.demo()
        app.demo()
        dialog = ExportDialog(app, all_models=True)
        with TemporaryDirectory() as tmp:
            with patch("prospectus2d.dialogos.filedialog.askdirectory", return_value=tmp), patch(
                    "prospectus2d.dialogos.messagebox.showinfo") as info:
                dialog.save()
                info.assert_called_once()
            self.assertEqual(len(list(Path(tmp).rglob("*.png"))), 2)

    def test_notepad_click_delete_undo_and_save(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        app.demo()
        app.update_idletasks()
        app.start_digitize()
        pad = app.digitizer
        app.canvas.draw()
        ax = app.fig.axes[0]
        def click(u, v):
            x, y = ax.transAxes.transform((u, v))
            event = MouseEvent("button_press_event", app.canvas, x, y, button=1)
            app.canvas.callbacks.process("button_press_event", event)
        for u, v in ((.1, .3), (.3, .7), (.5, .4), (.7, .3)):
            click(u, v)
        original = pad.points.copy()
        self.assertEqual(len(original), 4)
        pad.table.selection_set(pad.table.get_children()[1])
        pad.delete()
        pad.undo()
        self.assertEqual(pad.points, [original[0], original[2]])
        click(.8, .8)
        app.canvas.draw()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "digitized.bln"
            with patch("prospectus2d.digitize.filedialog.asksaveasfilename", return_value=str(path)), patch(
                    "prospectus2d.digitize.messagebox.showinfo") as info, patch("prospectus2d.digitize.choose_action", return_value=0):
                self.assertTrue(pad.save())
                info.assert_called_once()
                self.assertIn("repeated", info.call_args.args[1])
            self.assertEqual(len(boundaries(path)[0][1][0]), 4)
        self.assertTrue(pad.close())
        self.assertIsNone(app.digitizer)

