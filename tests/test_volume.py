import unittest
import numpy as np

from prospectus2d.dados import Section
from prospectus2d.volume import calculate_volume


def grid(z, x=(0., 1.), y=(0., 1.)):
    return Section("Surface", "Height", np.empty((0, 2)), np.array(x), np.array(y),
                   np.ma.masked_invalid(np.array(z, dtype=float)), None, kind="map")


class VolumeTests(unittest.TestCase):
    def test_cut_fill_and_nodata_reference(self):
        s = grid([[-1, 1], [1, 1]])
        r = calculate_volume(s, 0., s)
        for label, expected in (("Cut volume", 17/24), ("Fill volume", 1/24),
                                ("Trapezoidal rule", .5), ("Cut planar area", .875),
                                ("Fill surface area", .375)):
            self.assertAlmostEqual(r[label], expected)
        s = grid([[1, 1], [1, np.nan]])
        r = calculate_volume(s, 0., s)
        self.assertAlmostEqual(r["Cut volume"], 5/6)
        self.assertAlmostEqual(r["NoData planar area"], .5)
        self.assertAlmostEqual(calculate_volume(4., 2., s)["Trapezoidal rule"], 1.5)

    def test_offset_maps_integrate_only_common_extent(self):
        top = grid([[2]*3]*3, (0, 1, 2), (0, 1, 2))
        bed = grid([[0]*2]*2, (.5, 3.), (.5, 3.))
        for master in (top, bed):
            r = calculate_volume(top, bed, master)
            self.assertAlmostEqual(r["Total planar area"], 2.25)
            self.assertAlmostEqual(r["Cut volume"], 4.5)
        bed.x += 3
        with self.assertRaises(ValueError):
            calculate_volume(top, bed, top)

    def test_volume_dialog_selects_maps_and_opens_report(self):
        import tkinter as tk
        from prospectus2d.app import App
        from prospectus2d.volume import volume_dialog, VolumeDialog

        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        app.add_sections([grid([[0, 0], [0, 0]])])

        def submit():
            dlg = next(w for w in app.winfo_children() if isinstance(w, VolumeDialog))
            dlg.ok()

        app.after(150, submit)
        volume_dialog(app)
        report = next(w for w in app.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == "Volume report")
        content = next(w for w in report.winfo_children() if isinstance(w, tk.Text))
        self.assertIn("submerged bed area", content.get("1.0", "end"))
        self.assertEqual(len(content.tag_ranges("primary")), 4)
        self.assertIn("(cut)\n1.00000000", content.get("1.0", "end"))
