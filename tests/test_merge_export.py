from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import ezdxf
import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from PIL import Image

from prospectus2d.app import App
from prospectus2d.dados import Section
from prospectus2d.grafico import DEFAULTS, draw
from prospectus2d.layers import Layer
from prospectus2d.layer_render import vector
from prospectus2d.layer_export import export_layer
from prospectus2d.merge import merge, output_axes, OVERLAP, RESAMPLING
from prospectus2d.merge_dialog import MergeDialog
from prospectus2d.projeto import Project, Model, read_project
from prospectus2d.grid_io import read_grid


def plane(name, offset=0):
    axis=np.arange(5.)
    return Section(name, "Depth", np.empty((0,2)), axis, axis,
                   np.ma.array(axis[:,None]+axis+1+offset,mask=False),None,kind="map")


class MergeAndExport(TestCase):
    def test_overlap_exact_nodes_and_nodata(self):
        a,b=plane("A"),plane("B",10)
        a.z.mask[1,1]=True
        b.z.mask[3,3]=True
        for method in RESAMPLING:
            for rule,expected in zip(OVERLAP,[10,5,15,5,15,20]):
                axis=np.arange(-1,5.1,.5)
                result=merge([a,b],axis,axis,method,rule,"Output")
                self.assertEqual(result.z[6,6],expected)
                self.assertEqual(result.z[4,4],13)
                self.assertEqual(result.z[8,8],7)
                self.assertTrue(result.z.mask[0].all())
            regular=merge([plane("C")],axis,axis,method,"Average","test")
            self.assertEqual(regular.z[5,5],5 if method=="Nearest neighbor" else 4)
        x,y=output_axes([(0,4),(-1,1)],[1,.25],True)
        self.assertEqual((len(x),len(y)),(5,9))

    def test_grid_dialog_and_log_shading(self):
        app=App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        a,b=plane("A"),plane("B",10)
        a.representation="image"
        app.add_sections([a,b])
        app.vars["hillshade"].set(True)
        app.level_method.set("Logarithmic")
        app.change_method()
        self.assertTrue(app.render(False),app.status.get())
        app.canvas.draw()
        self.assertFalse(app.panel.options.grid_info())
        def accept():
            dlg=next(w for w in app.winfo_children() if isinstance(w,MergeDialog))
            dlg.add()
            dlg.ok()
        app.after(100,accept)
        with patch("tkinter.messagebox.showinfo"):
            MergeDialog(app,"Merge products")
        np.testing.assert_allclose(app.section.z,a.z+5)
        self.assertEqual(len(app.project.models),3)
        self.assertFalse(any(l.role=="samples" for l in app.panel.model.layers))

    def test_layer_exports_and_transparency(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder=Path(temp.name)
        model=Model(plane("A"))
        project=Project([model],0)
        fig=Figure()
        FigureCanvasAgg(fig)
        ax=fig.add_subplot()
        pts=np.array([[0.,1.,1.2345],[2.,3.,2.55]])
        scatter=Layer("scatter","P",style=dict(fill_mode="via color map",fill_opacity=50,
                      opacity=80,edge_transparent=True,labels=True,label_digits=1),arrays={"points":pts})
        vector(ax,model,scatter,1)
        self.assertEqual(ax.texts[0].get_text(),"1.2")
        np.testing.assert_allclose(ax.collections[0].get_facecolors()[:,3],.4)
        self.assertEqual(ax.collections[0].get_edgecolors()[0,3],0)
        polygon=Layer("polygon","Shore",style=dict(pattern="hatch",hatch="x",background_opacity=30),
                      arrays={"points":np.array([[0,0],[0,1],[1,1],[0,0]])})
        vector(ax,model,polygon,2)
        self.assertAlmostEqual(ax.patches[0].get_facecolor()[3],.3)
        for layer in [scatter,polygon]:
            for ext in ["csv","dat","txt","xlsx","dxf"]:
                path=folder/("out."+ext)
                export_layer(path,project,model,layer,fig)
                self.assertGreater(path.stat().st_size,0)
            entities=ezdxf.readfile(path).modelspace().query("HATCH")
            self.assertEqual(len(entities),2)
        base=Layer("base image","Base",style={"extent":[0,1,0,1]},arrays={"pixels":np.zeros((2,2,4),np.uint8)})
        for fmt in ["png","tiff"]:
            path=folder/("out."+fmt)
            export_layer(path,project,model,base,fig)
            with Image.open(path) as image:
                self.assertEqual(image.size,(2,2))
        other=plane("Other",100)
        layer=Layer("grid","Secondary",arrays=dict(x=other.x,y=other.y,z=other.z.data))
        model.layers.insert(0,layer)
        for ext in ["grd","prsmod"]:
            path=folder/("out."+ext)
            export_layer(path,project,model,layer,fig)
            if ext=="grd":
                np.testing.assert_allclose(read_grid(path).z,other.z)
            else:
                restored=read_project(path,standalone=True).models[0]
                self.assertEqual(len(restored.layers),1)
                np.testing.assert_allclose(restored.section.z,other.z)
