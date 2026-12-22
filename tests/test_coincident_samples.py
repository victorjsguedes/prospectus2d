from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from prospectus2d.dados import prepare
from prospectus2d.profile_exchange import sample_tables
from prospectus2d.projeto import Model, Project, read_project, save_project


class CoincidentSamples(unittest.TestCase):
    def test_conflicting_rows_average_only_for_interpolation(self):
        rows = [[0,0,2], [1,0,8], [0,0,2], [0,1,3], [0,0,11], [0.0001,0,9]]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "merged.txt"
            np.savetxt(path, rows, delimiter="\t", header="x\ty\tz", comments="")
            section = prepare(path, nx=5, ny=5)
            self.assertEqual(section.source_stats["averaged_locations"], 1)
            self.assertEqual(section.source_stats["count"], 6)
            self.assertEqual(section.count, 4)
            self.assertAlmostEqual(section.z[0,0], 5)
            project = Path(temp) / "merged.prs"
            save_project(project, Project([Model(section)], 0))
            restored = read_project(project).models[0].section
            np.testing.assert_equal(sample_tables([restored])[0][1], rows)

