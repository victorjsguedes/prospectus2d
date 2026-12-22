from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import ezdxf
import numpy as np
from matplotlib.figure import Figure
from openpyxl import Workbook, load_workbook

from prospectus2d.app import App
from prospectus2d.dados import Section
from prospectus2d.layer_export import export_layer
from prospectus2d.layer_import import AddLayer, import_lines
from prospectus2d.layer_render import render_product
from prospectus2d.layers import Layer
from prospectus2d.preleitura import Mapping
from prospectus2d.product_actions import empty, from_section
from prospectus2d.projeto import Project, read_project, save_project
from prospectus2d.grid_io import write_grid


def grid():
    xy = np.arange(4.)
    return Section("Survey","Z",np.empty((0,2)),xy,xy,np.ma.array(xy+xy[:,None]),None,kind="map")


class LayerDisplay(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.model = empty("Survey","map")
        self.project = Project([self.model],0)
        self.dialog = SimpleNamespace(parent=SimpleNamespace(project=self.project))
        self.lines = [[(1,2),(3,4)],[(6,7),(8,9)]]

    def workbook(self):
        path = self.folder/"lines.xlsx"
        book = Workbook()
        for i, name in enumerate(("East","West")):
            sheet = book.create_sheet() if i else book.active
            sheet.title = name
            sheet.append(["X","Y"])
            for xy in self.lines[i]:
                sheet.append(xy)
        book.save(path)
        return path

    def load(self, path, mode):
        with patch("prospectus2d.layer_import.choose_action", return_value=mode) as choice, patch(
                "prospectus2d.layer_import.columns",return_value=Mapping(",",True,(0,1))):
            result = import_lines(self.dialog,path,self.model)
            if mode=="single":
                choice.assert_not_called()
            else:
                choice.assert_called_once()
            return result

    def test_excel_group_labels_roundtrip_and_export(self):
        layer, = self.load(self.workbook(),"group")
        layer.style.update(id_label=True, label_position="end of line", font=13,
                           label_color="#c03010", label_alignment="right")
        self.model.layers.append(layer)
        path = self.folder/"survey.prs"
        save_project(path,self.project)
        project = read_project(path)
        model = project.models[0]
        fig = Figure()
        ax = render_product(fig,model,project.options(model))
        self.assertEqual(len(ax.lines),2)
        self.assertEqual([t.get_text() for t in ax.texts],["East","West"])
        for text, line in zip(ax.texts,self.lines):
            self.assertEqual(tuple(text.xy),line[-1])
            self.assertEqual(text.get_color(),"#c03010")
            self.assertEqual(text.get_fontsize(),13)
            self.assertEqual(text.get_ha(),"left")
        for fmt in ("xlsx","dxf","csv"):
            export_layer(self.folder/("out."+fmt),project,model,model.layers[0],fig)
        book = load_workbook(self.folder/"out.xlsx",read_only=True)
        self.assertEqual(book.sheetnames,["East","West"])
        book.close()
        doc = ezdxf.readfile(self.folder/"out.dxf")
        self.assertEqual([e.dxf.layer for e in doc.modelspace()],["East","West"])
        self.assertIn("West,", (self.folder/"out.csv").read_text())

    def test_separate_cancel_and_single(self):
        path = self.workbook()
        self.assertEqual([l.name for l in self.load(path,"separate")],["East","West"])
        self.model.layers = [Layer("polyline",str(i)) for i in range(4)]
        self.assertEqual(len(self.load(path,"separate")),2)
        self.assertIsNone(self.load(path,None))
        self.assertEqual(len(self.load(path,"group")),1)
        self.assertEqual(len(self.model.layers),4)
        book = load_workbook(path)
        del book["West"]
        book.save(path)
        self.assertEqual(self.load(path,"single")[0].name,"East")

    def test_dxf_multiple_lines_on_same_layer(self):
        path = self.folder/"survey.dxf"
        doc = ezdxf.new()
        for xy in self.lines:
            doc.modelspace().add_lwpolyline(xy)
        doc.saveas(path)
        separate = self.load(path,"separate")
        self.assertEqual(len(set(l.name for l in separate)),2)
        layer, = self.load(path,"group")
        for (_, part), expected in zip(layer.line_parts(layer.points(self.model)),self.lines,strict=True):
            np.testing.assert_equal(part,expected)

    def test_grid_font_and_scatter_label_color(self):
        model = from_section(grid())
        model.settings.update(font_size="16",bar_font="8",bar=True,place="Right")
        model.layers.append(Layer("scatter","Samples",style=dict(labels=True,label_color="#4455ff"),
                                  arrays=dict(points=np.array([[1.,1.,3.]]))))
        fig = Figure()
        ax = render_product(fig,model,model.settings)
        self.assertEqual(ax.texts[-1].get_color(),"#4455ff")
        self.assertEqual(ax.xaxis.label.get_fontsize(),16)
        self.assertEqual(fig.axes[1].yaxis.label.get_fontsize(),8)
        self.assertEqual(fig.axes[1].get_yticklabels()[0].get_fontsize(),8)

    def test_grid_dialog_and_toolbar(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        app.add_models([self.model])
        keys = list(app.action_buttons)
        i = keys.index("create_product")
        self.assertEqual(keys[i:i+4],["create_product","batch","import_model","export"])
        path = self.folder/"grid.grd"
        write_grid(path,grid())
        states = []
        def choose():
            dlg = next(c for c in app.winfo_children() if isinstance(c,AddLayer))
            for kind in ("scatter","polyline","polygon","base image","grid"):
                dlg.kind.set(kind)
                dlg.toggle()
                states.append(bool(dlg.modes.winfo_manager()))
            dlg.path.set(str(path))
            dlg.representation.set("image")
            dlg.ok()
        app.after(80,choose)
        app.panel.add()
        self.assertEqual(states,[False]*4+[True])
        self.assertEqual(self.model.layers[0].grid(self.model).representation,"image")
        app.vars["bar_font"].set("14")
        self.assertTrue(app.render())
        self.assertEqual(self.model.layers[0].style["bar_font"],"14")
        self.assertEqual(self.model.settings["bar_font"],"10")
