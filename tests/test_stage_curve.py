from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

import numpy as np
from openpyxl import load_workbook

from prospectus2d.app import App
from prospectus2d.dados import Section
from prospectus2d.stage_curve import CurveReport, HEADERS, StageDialog, contour_levels, stage_dialog, stage_result


class StageTests(unittest.TestCase):
    def test_levels_and_sloping_bed(self):
        np.testing.assert_array_equal(contour_levels("0", "1", ".4", "1.25,0.4"),
                                      [0, .4, .8, 1, 1.25])
        for step, extra in (("0", ""), ("1", "2,,3"), ("NaN", "")):
            with self.assertRaises(ValueError):
                contour_levels("0", "1", step, extra)
        x = y = np.array([0., 1.])
        stage, area, volume = stage_result(np.array([[0., 1.], [0., 1.]]), x, y, .5)
        np.testing.assert_allclose([stage, area, volume], [.5, .5*np.sqrt(2), .125])

    def test_dialog_report_and_exports(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        x = np.arange(2.)
        s = Section("Bed", "Elevation", np.empty((0, 2)), x, x, np.ma.array([[0., 1.], [0., 1.]]),
                    None, kind="map")
        app.add_sections([s])
        def submit():
            dialog = next(w for w in app.winfo_children() if isinstance(w, StageDialog))
            dialog.entries[-1].insert(0, "1.25,1.5")
            dialog.ok()
        app.after(150, submit)
        stage_dialog(app)
        report = next(w for w in app.winfo_children() if isinstance(w, CurveReport))
        done = tk.BooleanVar(app)
        def poll():
            if hasattr(report, "canvas"):
                done.set(True)
            else:
                app.after(20, poll)
        deadline = app.after(8000, lambda: done.set(True))
        poll()
        app.wait_variable(done)
        app.after_cancel(deadline)
        self.assertEqual(len(report.table.get_children()), 4)
        self.assertEqual(len(report.fig.axes), 2)
        self.assertEqual(report.fig.axes[1].get_ylabel(), "Sloping area (square units)")
        self.assertIn("calculate_volume", app.action_buttons)
        with TemporaryDirectory() as folder:
            for suffix in ("csv", "txt", "xlsx", "png", "jpeg", "pdf"):
                file = Path(folder, "curve."+suffix)
                with patch("prospectus2d.stage_curve.filedialog.asksaveasfilename", return_value=str(file)), patch(
                        "prospectus2d.stage_curve.messagebox.showinfo") as notice:
                    report.save(suffix in ("csv", "txt", "xlsx"))
                    notice.assert_called_once()
                if suffix in ("txt", "csv"):
                    np.testing.assert_allclose(np.loadtxt(file, skiprows=1, delimiter="," if suffix=="csv" else None),
                                               report.rows)
                elif suffix == "xlsx":
                    book = load_workbook(file, read_only=True)
                    try:
                        header, *values = book.active.values
                        self.assertEqual(header, HEADERS)
                        np.testing.assert_allclose(values, report.rows)
                    finally:
                        book.close()
                else:
                    signature = {"png": bytes.fromhex("89504e47"), "jpeg": bytes.fromhex("ffd8"), "pdf": b"%PDF"}
                    self.assertTrue(file.read_bytes().startswith(signature[suffix]))

