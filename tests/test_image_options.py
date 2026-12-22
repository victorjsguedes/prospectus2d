"""Offline tests of the public mosaic adapter, local raster styling and ttk dialogs."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import ttk
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from PIL import Image
import rasterio
from rasterio.transform import from_origin, from_bounds

from prospectus2d import satellite, themed_dialog
from prospectus2d.app import App
from prospectus2d.layer_export import export_image
from prospectus2d.layer_import import AddLayer, raster
from prospectus2d.layer_render import base_pixels
from prospectus2d.layers import Layer
from prospectus2d.level_editor import ContourRow
from prospectus2d.projeto import Project, read_project, save_project
from test_product_layers import product


class ImageOptions(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.model = product()
        self.project = Project([self.model], 0)

    def test_transparency_round_trip_and_export(self):
        original = np.array([[[12, 23, 34, 0], [255, 255, 255, 200],
                              [254, 255, 255, 100], [1, 2, 3, 255]]], np.uint8)
        tif = self.folder / "source.tif"
        with rasterio.open(tif, "w", driver="GTiff", count=4, dtype="uint8", width=4,
                           height=1, crs=4326, transform=from_origin(-46, -23, .001, .001)) as ds:
            ds.write(np.moveaxis(original, -1, 0))
        pixels, extent = raster(tif, "4326")
        np.testing.assert_array_equal(pixels, original)
        layer = Layer("base image", "RGB", arrays={"pixels": pixels},
                      style=dict(extent=extent, crs="EPSG:4326", has_alpha=True))
        self.model.layers.append(layer)
        layer.style.update(key_enabled=True, key_color="#ffffff")
        np.testing.assert_array_equal(base_pixels(layer)[0, :, 3], [0, 0, 100, 255])
        layer.style.update(use_alpha=False)
        expected = original.copy()
        expected[0, :, 3] = [255, 0, 255, 255]
        np.testing.assert_array_equal(base_pixels(layer), expected)
        np.testing.assert_array_equal(layer.arrays["pixels"], original)
        prs = self.folder / "photo.prs"
        save_project(prs, self.project)
        loaded = read_project(prs)
        restored = loaded.models[0].layers[-1]
        self.assertEqual(restored.style, layer.style)
        for ext in ("png", "tiff"):
            path = self.folder / ("result." + ext)
            export_image(path, loaded, loaded.models[0], restored)
            with Image.open(path) as saved:
                np.testing.assert_array_equal(np.asarray(saved), expected)
        restored.style.update(key_enabled=False, use_alpha=True)
        np.testing.assert_array_equal(base_pixels(restored), original)

    def test_dialog_buttons_and_options(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        app.project = self.project
        photo = Layer("base image", "Test", style=dict(has_alpha=False, extent=[0,2,0,2]),
                      arrays={"pixels": np.ones((2,2,4), np.uint8)})
        self.model.layers.append(photo)
        app.panel.layer = photo
        app.panel.form()
        def control(row):
            return app.panel.options.grid_slaves(row=row, column=1)[0]
        self.assertTrue(control(1).instate(["disabled", "!selected"]))
        self.assertTrue(control(3).instate(["disabled"]))
        with patch.object(app, "render"), patch("prospectus2d.layer_panel.colorchooser.askcolor",
                                                return_value=(None, "#010101")):
            control(2).invoke()
            control(3).invoke()
            self.assertEqual(photo.style["key_color"], "#010101")
            self.assertTrue(photo.style["key_enabled"])
            self.assertFalse(base_pixels(photo)[..., 3].any())
        row = ContourRow(app, lambda *_: None)
        self.assertIsInstance(row.fill, ttk.Button)
        row.fill.paint("#123abc")
        self.assertEqual(row.values()[1], "#123abc")
        seen = []
        def inspect(dialog):
            seen.extend(w.cget("text") for w in dialog.winfo_children()[-1].winfo_children()
                        if isinstance(w, ttk.Button))
            dialog.cancel()
        with patch.object(AddLayer, "wait_window", lambda dialog, *_: inspect(dialog)):
            AddLayer(app, self.model)
        self.assertCountEqual(seen, ["OK", "Cancel"])
        with patch.object(themed_dialog.Dialog, "wait_window", lambda dialog, *_: dialog.ok()):
            self.assertEqual(themed_dialog.askstring("Name", "Name", parent=app, initialvalue="A"), "A")

    def test_cog_read(self):
        tif = self.folder / "B04.tif"
        with rasterio.open(tif, "w", driver="GTiff", count=1, dtype="int16", width=10,
                           height=10, crs=32631, nodata=-32768,
                           transform=from_origin(600000, 5900000, 10, 10)) as ds:
            ds.write(np.full((10,10), 1420, np.int16), 1)
        bounds = (600005, 5899950, 600115, 5900000)
        data = satellite._read_band(str(tif), 32631, bounds, (5, 11), from_bounds(*bounds, 11, 5))
        self.assertEqual(data[2,1], 1420)
        self.assertEqual(data[2,-1], -32768)

    def test_tile_index_and_zone_edges(self):
        xml = b"""<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
        <CommonPrefixes><Prefix>folder/23KLP_0_0/</Prefix></CommonPrefixes>
        <CommonPrefixes><Prefix>folder/23KMP_0_0/</Prefix></CommonPrefixes>
        <CommonPrefixes><Prefix>folder/unrelated/</Prefix></CommonPrefixes></ListBucketResult>"""
        satellite._index.cache_clear()
        self.addCleanup(satellite._index.cache_clear)
        with patch.object(satellite, "urlopen", return_value=BytesIO(xml)) as request:
            self.assertEqual(list(satellite._tiles(32723, (399000,7350000,401000,7352000))),
                             ["23KLP_0_0", "23KMP_0_0"])
            request.assert_called_once()
            self.assertNotIn("7350000", request.call_args.args[0])
        self.assertEqual(list(satellite._zones(4, 59, 5, 60)), [32])
        self.assertEqual(list(satellite._zones(18, 78, 19, 79)), [33])

    def test_rgb_mosaic_credit_and_nodata(self):
        def band(url, code, bbox, shape, transform):
            value = {"B04":3500, "B03":875, "B02":0}[url[-7:-4]]
            data = np.full(shape, value, np.int16)
            if "23KLP" in url:
                data[:, 256:] = -32768
            else:
                data[:, :256] = -32768
            return data
        key = 32723, (399000,7350000,401000,7352000), "Low"
        with patch.object(satellite, "_index", return_value=["23KLP_0_0", "23KMP_0_0"]), \
             patch.object(satellite, "_read_band", side_effect=band):
            pixels, extent, credit = satellite.fetch(key)
        self.assertEqual(pixels.shape, (512,512,4))
        self.assertTrue(np.all(pixels == [255,127,0,255]))
        self.assertEqual(extent, (399000,401000,7350000,7352000))
        self.assertIn("Copernicus Sentinel data", credit)
        with patch.object(satellite, "_index", return_value=[]):
            with self.assertRaisesRegex(ValueError, "No valid"):
                satellite.fetch(key)
