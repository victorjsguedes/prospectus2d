"""Regression tests for workflows in the distributed package."""
from dataclasses import replace
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import ezdxf
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from prospectus2d.data import levels_file, prepare
from prospectus2d.exporting import export, export_project
from prospectus2d.plotting import draw
from prospectus2d.project import Model, Project, read_project, save_project


class SectionWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        examples = files("prospectus2d").joinpath("examples")
        cls.model = prepare(examples / "model.csv", examples / "topography.dat",
                             examples / "boundaries.bln", nx=81, ny=61)
        cls.levels = levels_file(examples / "resistivity.lvl")

    def test_planar_interpolation_and_bln_hole(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            model, topo, bln = [folder / name for name in ("profile.dat", "topo.dat", "island.bln")]
            model.write_text("0 0 2\n4 0 6\n0 4 10\n4 4 14\n", encoding="utf-8")
            topo.write_text("0 4\n4 4\n", encoding="utf-8")
            bln.write_text("5 1\n1 1\n3 1\n3 3\n1 3\n1 1\n", encoding="utf-8")
            section = prepare(model, topo, bln, 41, 41)
            x, y = np.meshgrid(section.x, section.y)
            self.assertTrue(section.z.mask[20, 20])
            self.assertFalse(section.z.mask[5, 5])
            np.testing.assert_allclose(section.z.compressed(), (2+x+2*y)[~section.z.mask])

    def test_project_preserves_style_and_individual_orientation(self):
        a = Project(models=[Model(self.model)], active=0)
        b = Project(models=[Model(replace(self.model, name="Line B"))], active=0)
        b.settings.update(range_mode="lvl2", bar_label="Resistivity (Ω·m)")
        b.levels = self.levels
        b.models[0].settings.update(reverse=True, xmin="20")
        a.append(b, import_style=True)
        with TemporaryDirectory() as tmp:
            destination = Path(tmp) / "profile.prs"
            save_project(destination, a)
            copy = read_project(destination)
        self.assertEqual(copy.settings, a.settings)
        self.assertEqual(len(copy.levels), len(self.levels))
        self.assertFalse(copy.models[0].settings["reverse"])
        self.assertTrue(copy.models[1].settings["reverse"])
        self.assertEqual(copy.models[1].settings["xmin"], "20")
        np.testing.assert_array_equal(copy.models[1].section.z.mask, self.model.z.mask)
        copy.remove_models([0])
        self.assertEqual(copy.models[copy.active].section.name, "Line B")

    def test_dxf_and_batch_png_export(self):
        project = Project(models=[Model(self.model), Model(self.model)], active=0)
        fig = Figure(figsize=(6, 4), dpi=100, layout="constrained")
        FigureCanvasAgg(fig)
        draw(fig, self.model, project.options(project.models[0]))
        with TemporaryDirectory() as tmp:
            dxf = Path(tmp) / "section.dxf"
            export(fig, dxf, "dxf", 100)
            drawing = ezdxf.readfile(dxf)
            self.assertFalse(drawing.audit().errors)
            self.assertTrue(list(drawing.blocks["GEOMETRY_FILL"].query("HATCH")))
            output = export_project(project, fig, tmp, "png", 100, True, lambda *_: None)
            images = list(output.glob("*.png"))
            self.assertEqual(len(images), 2)
            for image in images:
                self.assertEqual(image.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
