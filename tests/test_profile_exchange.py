from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import ezdxf
import numpy as np
from openpyxl import load_workbook

from prospectus2d.app import App
from prospectus2d.model_io import model_info
from prospectus2d.dados import Section
from prospectus2d import profile_dialogs as dialogs, profile_exchange as exchange
from prospectus2d.projeto import read_project, save_project


def section(name, x, offset):
    x = np.asarray(x, dtype=float)
    return Section(name, "R", np.column_stack((x, x+offset)), x, np.array([0., 1.]),
                   np.ma.array([x+offset, x+offset+1], mask=False), len(x),
                   samples=np.column_stack((x, x*0)), sample_values=x+offset)


class ProfileOperations(unittest.TestCase):
    def test_model_overlap_and_gap(self):
        a, b, c = section("A", [0, 1, 2], 0), section("B", [2, 3], 4), section("C", [6, 7], 10)
        a.z.mask[1, -1] = True
        result = exchange.concatenate_models([b, a, c], "Combined")
        np.testing.assert_equal(result.x, np.arange(8))
        self.assertEqual(result.z[0, 2], 4)
        self.assertEqual(result.z[1, 2], 7)
        self.assertTrue(result.z.mask[:, 4:6].all())
        self.assertIsNone(result.samples)
        self.assertIn("B, A, C", result.interpolation)
        finer = section("fine", [1, 1.5, 2], 4)
        mixed = exchange.concatenate_models([a, finer], "Mixed")
        self.assertEqual(mixed.z[0, 2], 3.5)
        self.assertIn('0.5 to 1 (variable)', model_info(mixed))
        self.assertEqual(a.z[0, -1], 2)

    def test_files_and_topography(self):
        a, b = section("line:1", [0, 1], 0), section("line/1", [1, 2], 4)
        pts = exchange.concatenate_topography([b, a])
        np.testing.assert_equal(pts, [[0, 0], [1, 3], [2, 6]])
        with TemporaryDirectory() as folder:
            root = Path(folder)
            tables = exchange.sample_tables([a, b])
            for fmt, delimiter in (("csv", ","), ("txt", "\t")):
                path = root / ("data."+fmt)
                exchange.write_tables(path, tables, ("x", "y", "z"))
                self.assertEqual(path.read_text().splitlines()[0], delimiter.join("xyz"))
                np.testing.assert_equal(np.loadtxt(path, delimiter=delimiter, skiprows=1), np.vstack([t[1] for t in tables]))
            xlsx = root / "original.xlsx"
            exchange.write_tables(xlsx, tables, ("x", "y", "z"))
            book = load_workbook(xlsx, read_only=True)
            self.assertEqual(book.sheetnames, ["line_1", "line_1 (2)"])
            self.assertEqual(list(book.worksheets[1].values), [("x","y","z"), (1,0,5), (2,0,6)])
            book.close()
            for fmt in ("csv", "txt", "xlsx"):
                dest = exchange.separate_files(root, [a, b], fmt)
                self.assertEqual(len(list(dest.glob("*."+fmt))), 2)
            dxf = root / "topo.dxf"
            exchange.write_tables(dxf, [("Topography", pts)], ("x", "y"))
            polyline, = ezdxf.readfile(dxf).modelspace().query("LWPOLYLINE")
            np.testing.assert_equal(polyline.get_points("xy"), pts)

    def test_topography_picker_uses_section_indices_in_a_mixed_project(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        a = section("A", [0, 1], 0)
        b = replace(a, kind="map", name="Map")
        app.add_sections([b, a, replace(a, name="C")])
        self.assertEqual(app.action_buttons["combine_products"]["text"], "Merge products")
        self.assertNotIn("apply_properties", app.action_buttons)
        with patch("prospectus2d.app.stage_dialog") as callback:
            app.action_buttons["stage_curve"].invoke()
            callback.assert_called_once_with(app)
        help_button = next(w for w in app.navigation.winfo_children() if w["text"] == "Help")
        with patch("prospectus2d.app.show_help") as notice:
            help_button.invoke()
            notice.assert_called_once_with(app, "1.0.0")

    def test_project_actions(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        a, b = section("A", [0, 1], 0), section("B", [1, 2], 4)
        empty = replace(a, name="Imported GRD", topo=np.empty((0, 2)), samples=None, sample_values=None)
        app.add_sections([a, b, empty])
        buttons = list(app.action_buttons)
        self.assertEqual(buttons[buttons.index("save")+1:buttons.index("save")+3], ["previous_model","next_model"])
        self.assertIn("grid_math", buttons)
        with TemporaryDirectory() as folder:
            path = Path(folder)/"original.csv"
            with patch.object(dialogs, "sources", return_value=[a,empty]), patch.object(dialogs, "choose_action", return_value="csv"), patch.object(dialogs.messagebox, "askyesno", return_value=True), patch.object(dialogs.filedialog,"asksaveasfilename",return_value=str(path)), patch.object(dialogs.messagebox,"showinfo") as notice:
                dialogs.export_points(app)
                notice.assert_called_once()
            np.testing.assert_equal(np.loadtxt(path, delimiter=",", skiprows=1), [[0,0,0],[1,0,1]])
            project_file = Path(folder)/"joined.prs"
            save_project(project_file, app.project)
            restored = read_project(project_file)
            self.assertEqual(restored.models[-1].section.name, "Imported GRD")
            np.testing.assert_equal(restored.models[2].section.topo, empty.topo)

