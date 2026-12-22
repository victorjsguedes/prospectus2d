import struct
import unittest
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from prospectus2d.grid_io import read_grid, write_grid


class GeosoftTests(unittest.TestCase):
    def test_scaled_column_vectors_and_compressed_blocks(self):
        vectors = [[2, 4], [-32767, 8], [10, 12]]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.grd"
            for compressed in (False, True):
                header = struct.pack("<5i7d", 1026 if compressed else 2, 1, 2, 3, -1,
                                     5, 20, 100, 900, 0, 50, 2).ljust(512, bytes(1))
                raw = np.array(vectors, dtype="<i2").tobytes()
                if compressed:
                    blocks = [bytes(16) + zlib.compress(part) for part in (raw[:8], raw[8:])]
                    start = 552
                    raw = (struct.pack("<I3i2q2i", 0xF8E7D8C7, 2, 2, 2, start,
                                       start + len(blocks[0]), *map(len, blocks))
                           + b"".join(blocks))
                path.write_bytes(header + raw)
                grid = read_grid(path)
                np.testing.assert_equal(grid.x, [100, 120, 140])
                np.testing.assert_equal(grid.y, [900, 905])
                np.testing.assert_equal(grid.z.mask, [[False, True, False], [False]*3])
                np.testing.assert_equal(grid.z.compressed(), [51, 55, 52, 54, 56])
                dest = Path(tmp) / "output.grd"
                write_grid(dest, grid, geosoft=True)
                loaded = read_grid(dest)
                np.testing.assert_equal(loaded.z.mask, grid.z.mask)
                np.testing.assert_equal(loaded.z.compressed(), grid.z.compressed())
            path.write_bytes(header + raw[:-1])
            with self.assertRaises(ValueError):
                read_grid(path)
