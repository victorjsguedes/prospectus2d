import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import numpy as np
from openpyxl import load_workbook

from prospectus2d import profile_dialogs as dialogs, profile_exchange as exchange
from prospectus2d.dados import Section
from prospectus2d.preleitura import Mapping
from prospectus2d.projeto import Model, Project, read_project, save_project


class XYOnlyPointExport(unittest.TestCase):
    def test_reopened_xy_only_project(self):
        xy = np.array([[0., 1.], [1., 0.]])
        axis = np.arange(2.)
        section = Section("Legacy", "R", np.empty((0, 2)), axis, axis,
                          np.ma.array(np.ones((2, 2))), 2, samples=xy)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            save_project(root / "new.prs", Project([Model(section)], 0))
            legacy = read_project(root / "new.prs").models[0].section
            self.assertTrue(exchange.has_samples(legacy))
            source = root / "original.csv"
            source.write_text("x,y,z\n1,0,47\n0,1,16\n0,1,16\n", encoding="utf8")
            for method, expected in (("blank", ["", ""]), ("source", ["16", "47"])):
                dest = root / (method + ".csv")
                with patch.object(dialogs, "sources", return_value=[legacy]), patch.object(
                        dialogs, "choose_action", side_effect=[method, "csv"]), patch.object(
                        dialogs.filedialog, "asksaveasfilename", return_value=str(dest)), patch.object(
                        dialogs.filedialog, "askopenfilename", return_value=str(source)), patch.object(
                        dialogs, "columns", return_value=Mapping(",", True, (0, 1, 2))), patch.object(
                        dialogs.messagebox, "showinfo") as notice:
                    dialogs.export_points(Mock())
                    notice.assert_called_once()
                with dest.open() as stream:
                    rows = list(csv.reader(stream))
                self.assertEqual(rows, [["x", "y", "z"], ["0", "1", expected[0]], ["1", "0", expected[1]]])
            self.assertIsNone(legacy.sample_values)
            for fmt in ("xlsx", "txt"):
                dest = next(exchange.separate_files(root, [legacy], fmt).glob("*."+fmt))
                if fmt == "xlsx":
                    book = load_workbook(dest)
                    self.assertEqual(list(book.active.values), [("x","y","z"), (0,1,None), (1,0,None)])
                    book.close()
                else:
                    self.assertEqual(dest.read_text().splitlines()[1], "0\t1\t")
            with self.assertRaisesRegex(ValueError, "coordinates"):
                exchange.source_values(xy, [[1,0,5], [0,2,6]])
            with self.assertRaisesRegex(ValueError, "conflicting"):
                exchange.source_values(xy, [[1,0,5], [1,0,6]])

