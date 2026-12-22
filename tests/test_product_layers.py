import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
import ezdxf
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from prospectus2d.app import App
from prospectus2d.dados import Section
from prospectus2d.exportacao import export_model, export_pdf
from prospectus2d.grafico import product_defaults
from prospectus2d.layer_import import raster, vectors
from prospectus2d.layers import Layer, grids
from prospectus2d.model_io import import_models
from prospectus2d.preleitura import Mapping
from prospectus2d.projeto import Model, Project, read_project, save_project
from prospectus2d.profiles import extract, profile_figure
from prospectus2d.grid_io import read_grid

def product():
    xy=np.arange(3.)
    z=np.ma.array(xy+xy[:,None])
    section=Section("Bed","Z",np.empty((0,2)),xy,xy,z,None,kind="map")
    return Model(section,product_defaults("map"))

class LayerWorkflow(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.model=product()
        self.project=Project([self.model],0)
        self.figure=Figure()
        FigureCanvasAgg(self.figure)

    def test_order_mask_empty_project_layers_and_multiformat(self):
        m=self.model
        extra=Layer("grid","Survey B",arrays=dict(x=m.section.x,y=m.section.y,z=m.section.z.data+10))
        image=Layer("base image","Photo",style={"extent":[0,2,0,2]},arrays={"pixels":np.ones((2,2,3),np.uint8)*100})
        points=Layer("scatter","Station",arrays={"points":np.array([[0.,1.,3.],[1.,0.,4.]])},style={"labels":True,"fill_mode":"via color map"})
        outline=Layer("polygon","Shore",style={"pattern":"hatch"},arrays={"points":np.array([[0.,0.],[0.,2.],[2.,0.],[0.,0.]])})
        m.layers[:0]=[extra,points,outline,image]
        path=self.folder/"all.prs"
        save_project(path,self.project)
        restored=read_project(path).models[0]
        self.assertEqual([l.name for l in restored.layers],[l.name for l in m.layers])
        np.testing.assert_equal(restored.layers[3].arrays["pixels"],image.arrays["pixels"])
        profile=extract(m.section,(0,0),(2,2),"A",1,"Horizontal")
        fig=profile_figure(self.project,m,[profile])
        self.assertEqual(len(fig.axes[1].lines),2)
        np.testing.assert_allclose(fig.axes[1].lines[0].get_ydata()-fig.axes[1].lines[1].get_ydata(),10)
        folder=export_model(self.project,self.figure,0,self.folder/"surveys.grd","grd",80,False)
        files=sorted(folder.glob("*.grd"))
        self.assertEqual(len(files),2)
        np.testing.assert_allclose(read_grid(files[0]).z,extra.arrays["z"])
        dxf=self.folder/"all.dxf"
        export_model(self.project,self.figure,0,dxf,"dxf",80,False)
        doc=ezdxf.readfile(dxf)
        for name in ("Photo","Station","Shore","Survey B"):
            self.assertTrue(any(name in layer.dxf.name for layer in doc.layers),name)
        next(l for l in m.layers if l.role=="primary").visible=False  # primary map grid
        extra.visible=False
        with self.assertRaisesRegex(ValueError,"No visible grid"):
            export_model(self.project,self.figure,0,path,"grd",80,False)
        standalone=self.folder/"visible.prsmod"
        export_model(self.project,self.figure,0,standalone,"prsmod",80,False)
        visible=read_project(standalone,standalone=True).models[0]
        self.assertEqual([l.name for l in visible.layers],["Station","Shore","Photo"])
        self.assertFalse(visible.section.z.count())
        m.layers.clear()
        save_project(path,self.project)
        self.assertEqual(read_project(path).models[0].layers,[])
        pdf=self.folder/"pages.pdf"
        self.project.models.append(product())
        export_pdf(self.project,self.figure,[0,1],pdf,80,False,True)
        self.assertEqual(len(re.findall(rb"/Type /Page\b",pdf.read_bytes())),2)

    def test_layer_selection_does_not_edit_the_other_grid(self):
        from prospectus2d.grid_picker import GridPicker
        from tkinter import ttk
        app=App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        app.add_sections([self.model.section])
        model=app.panel.model
        primary=app.panel.layer
        second=Layer("grid","Second",arrays=dict(x=model.section.x,y=model.section.y,z=model.section.z.data+12))
        model.layers.insert(0,second)
        app.panel.layer=second
        app.show_project()
        app.vars["bands"].set("8")
        app.vars["transparency"].set("40")
        app.flush()
        self.assertEqual(second.style["bands"],"8")
        self.assertEqual(model.settings["bands"],"16")
        self.assertEqual(model.settings["transparency"],"0")
        form=ttk.Frame(app)
        box=ttk.Combobox(form,values=["Bed"])
        box.current(0)
        picker=GridPicker(form,app.project.models,box)
        picker.refresh()
        self.assertEqual(len(picker.items),2)
        np.testing.assert_equal(picker.section().z,model.section.z+12)
        picker.box.current(1)
        self.assertIs(picker.section(),model.section)
        app.panel.layer=primary
        app.show_project()
        with patch("tkinter.messagebox.askyesno",return_value=False):
            app.panel.remove()
        self.assertIn(primary,model.layers)
        with patch("tkinter.messagebox.askyesno",return_value=True):
            app.panel.remove()
        self.assertEqual(grids(model),[second])
        self.assertEqual(model.section.z.count(),0)
        picker.refresh()
        self.assertFalse(picker.grid_info())
        app.panel.layer=second
        app.panel.toggle()
        self.assertEqual(grids(model),[])
        self.assertEqual(len(app.fig.axes),1)

    def test_geotiff_and_polygon(self):
        import rasterio
        from rasterio.transform import from_origin
        path=self.folder/"photo.tif"
        with rasterio.open(path,"w",driver="GTiff",width=3,height=2,count=1,dtype="uint8",crs="EPSG:4326",
                           transform=from_origin(-46,-23,.01,.01)) as ds:
            ds.write(np.full((1,2,3),85,np.uint8))
        pixels,extent=raster(path,"4326")
        self.assertEqual(pixels.shape,(2,3,4))
        np.testing.assert_allclose(extent,[-46,-45.97,-23.02,-23])
        path=self.folder/"shore.csv"
        path.write_text("name;y;x\nA;2;0\nB;3;1\nC;2;1")
        with patch("prospectus2d.layer_import.columns",return_value=Mapping(";",True,(2,1))):
            ring=vectors(None,path,"polygon",self.model.section,False)
        np.testing.assert_equal(ring,[[0,2],[1,3],[1,2],[0,2]])

    def test_bulk_products_and_layers_roundtrip(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        models = [product() for _ in range(6)]
        self.assertTrue(app.add_models(models))
        additions = [Layer("polyline", str(i), False, arrays={"points": np.ones((2, 2))})
                     for i in range(6)]
        self.assertTrue(app.add_layers(models[0], additions))
        path = self.folder / "many.prs"
        save_project(path, app.project)
        with patch("tkinter.filedialog.askopenfilename", return_value=str(path)), \
             patch("prospectus2d.app.choose_action", return_value="append"):
            app.open_project()
        self.assertEqual(len(app.project.models), 12)
        self.assertGreater(len(app.project.models[6].layers), 5)
        portable = self.folder / "many.prsmod"
        save_project(portable, Project([models[0]], 0), display={})
        with patch("tkinter.filedialog.askopenfilenames", return_value=[str(portable)]):
            import_models(app)
        self.assertEqual(len(app.project.models), 13)
        self.assertGreater(len(app.project.models[-1].layers), 5)
