"""Regressões dos fluxos que precisam funcionar no pacote distribuído."""
from dataclasses import replace
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import ezdxf
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from prospectus2d.dados import levels_file, prepare
from prospectus2d.exportacao import export, export_project
from prospectus2d.grafico import draw
from prospectus2d.projeto import Model, Project, read_project, save_project


class FluxoDeSecao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dados = files("prospectus2d").joinpath("examples")
        cls.modelo = prepare(dados / "model.csv", dados / "topography.dat",
                             dados / "boundaries.bln", nx=81, ny=61)
        cls.niveis = levels_file(dados / "resistivity.lvl")

    def test_interpolacao_plana_e_vazio_bln(self):
        with TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            modelo, topo, bln = [pasta / nome for nome in ("perfil.dat", "topo.dat", "ilha.bln")]
            modelo.write_text("0 0 2\n4 0 6\n0 4 10\n4 4 14\n", encoding="utf-8")
            topo.write_text("0 4\n4 4\n", encoding="utf-8")
            bln.write_text("5 1\n1 1\n3 1\n3 3\n1 3\n1 1\n", encoding="utf-8")
            secao = prepare(modelo, topo, bln, 41, 41)
            x, y = np.meshgrid(secao.x, secao.y)
            self.assertTrue(secao.z.mask[20, 20])
            self.assertFalse(secao.z.mask[5, 5])
            np.testing.assert_allclose(secao.z.compressed(), (2+x+2*y)[~secao.z.mask])

    def test_projeto_preserva_estilo_e_sentido_individual(self):
        a = Project(models=[Model(self.modelo)], active=0)
        b = Project(models=[Model(replace(self.modelo, name="Linha B"))], active=0)
        b.settings.update(range_mode="lvl2", bar_label="Resistividade (Ω·m)")
        b.levels = self.niveis
        b.models[0].settings.update(reverse=True, xmin="20")
        a.append(b, import_style=True)
        with TemporaryDirectory() as tmp:
            destino = Path(tmp) / "perfil.prs"
            save_project(destino, a)
            copia = read_project(destino)
        self.assertEqual(copia.settings, a.settings)
        self.assertEqual(len(copia.levels), len(self.niveis))
        self.assertFalse(copia.models[0].settings["reverse"])
        self.assertTrue(copia.models[1].settings["reverse"])
        self.assertEqual(copia.models[1].settings["xmin"], "20")
        np.testing.assert_array_equal(copia.models[1].section.z.mask, self.modelo.z.mask)
        copia.remove_models([0])
        self.assertEqual(copia.models[copia.active].section.name, "Linha B")

    def test_exportacao_dxf_e_png_em_lote(self):
        projeto = Project(models=[Model(self.modelo), Model(self.modelo)], active=0)
        fig = Figure(figsize=(6, 4), dpi=100, layout="constrained")
        FigureCanvasAgg(fig)
        draw(fig, self.modelo, projeto.options(projeto.models[0]))
        with TemporaryDirectory() as tmp:
            dxf = Path(tmp) / "secao.dxf"
            export(fig, dxf, "dxf", 100)
            desenho = ezdxf.readfile(dxf)
            self.assertFalse(desenho.audit().errors)
            self.assertTrue(list(desenho.blocks["GEOMETRY_FILL"].query("HATCH")))
            saida = export_project(projeto, fig, tmp, "png", 100, True, lambda *_: None)
            imagens = list(saida.glob("*.png"))
            self.assertEqual(len(imagens), 2)
            for imagem in imagens:
                self.assertEqual(imagem.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
