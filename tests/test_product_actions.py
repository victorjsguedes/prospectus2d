import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np

from prospectus2d.app import App, ImportDialog
from prospectus2d.cut_dialog import CutDialog
from prospectus2d.dados import Section, boundaries
from prospectus2d.digitize import point_layers, save_points
from prospectus2d.product_actions import (ProductDialog, append_created, compatible,
                                         empty, from_section, standalone_layer)
from prospectus2d.profiles import ProfileReport, extract
from prospectus2d.projeto import read_project, save_project


def survey():
    x = np.arange(5.)
    return Section("A", "Z", np.empty((0,2)), x, x.copy(), np.ma.array(x+x[:,None]),
                   3, kind="map", samples=np.array([[0.,0.],[1.,1.],[4.,4.]]),
                   sample_values=np.array([0.,2.,8.]))


class ProductActions(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.addCleanup(self.app.destroy)
        self.addCleanup(self.app.pool.shutdown)
        self.addCleanup(self.app.update_idletasks)
        errors = patch("tkinter.messagebox.showerror", side_effect=AssertionError)
        errors.start()
        self.addCleanup(errors.stop)
        info = patch("tkinter.messagebox.showinfo")
        self.info = info.start()
        self.addCleanup(info.stop)

    def test_empty_map_and_roundtrip(self):
        app = self.app
        for name in ("New map","New map 2"):
            dlg = ImportDialog(app, kind="map")
            dlg.epsg.set("31983")
            self.assertTrue(dlg.append_check.instate(["disabled"]))
            with patch("tkinter.messagebox.askyesno", return_value=True):
                dlg.load()
            self.assertEqual(app.section.name, name)
            self.assertFalse(app.panel.model.layers)
            self.assertFalse(app.reverse_check.grid_info())
            self.assertTrue(app.render(), app.status.get())
        with TemporaryDirectory() as temp:
            path = Path(temp)/"empty.prs"
            save_project(path, app.project)
            restored = read_project(path)
            self.assertEqual(restored.models[0].settings["epsg"],"31983")
            self.assertEqual(restored.models[0].layers,[])

    def test_digitize_and_bln(self):
        app = self.app
        m = from_section(survey())
        self.assertEqual(len(m.layers),2)
        app.add_models([m])
        points = [(0,0,0),(3,0,3),(3,3,6)]
        additions = point_layers(points,["scatter","polyline","polygon"])
        self.assertEqual([len(l.points(m)) for l in additions],[3,3,4])
        self.assertTrue(app.add_layers(m,additions[:2]))
        self.assertEqual(len(m.layers),4)
        self.assertTrue(app.add_layers(m,point_layers(points,["scatter","polygon"])))
        self.assertEqual(len(m.layers),6)
        with TemporaryDirectory() as temp:
            path = Path(temp)/"p.bln"
            for flag in (0,1):
                self.assertTrue(save_points(path,points,flag=flag))
                self.assertEqual(boundaries(path)[0][0],flag)
                self.assertEqual(path.read_text().splitlines()[0],f"4,{flag}")
            with self.assertRaises(ValueError):
                save_points(path,points[:2])

    def test_copy_clone_and_append(self):
        app = self.app
        m = from_section(survey(),"4326")
        dest = empty("Destination","map","4326")
        self.assertTrue(compatible(m,dest,m.layers[-1]))
        self.assertFalse(compatible(m,empty("Other","map"),m.layers[-1]))
        app.add_models([m,dest])
        self.assertTrue(append_created(app,dest,survey(),"4326"))
        self.assertTrue(append_created(app,dest,survey(),"4326"))
        self.assertEqual(len(dest.layers),5)
        self.assertEqual(sum(l.role=="satellite" for l in dest.layers),1)
        self.assertTrue(append_created(app,dest,survey(),"4326"))
        with self.assertRaises(ValueError):
            append_created(app,dest,survey(),"3857")
        app.after(100, lambda: next(w for w in app.winfo_children() if isinstance(w,ProductDialog)).ok())
        ProductDialog.show(app, "Clone")
        clone = app.panel.model
        self.assertEqual(clone.section.name,"Destination (copy)")
        clone.layers[1].arrays["z"][0,0] = 99
        self.assertEqual(dest.layers[1].arrays["z"][0,0],0)
        self.assertTrue(app.render(), app.status.get())

    def test_profiles_over_five_products(self):
        app = self.app
        m = from_section(survey())
        extra = standalone_layer(app.project,m,m.layers[-1])
        extra.name = "Other"
        m.layers.append(extra)
        app.add_models([m])
        curves = [extract(m.section,(0,0),(4,4),name,1,"Horizontal") for name in ("A","B","C")]
        report = ProfileReport(app,m,curves)
        report.turn_into_products()
        self.assertEqual(len(app.project.models),4)
        self.assertEqual(app.section.kind,"section")
        self.assertEqual([l.name for l in app.panel.model.layers],["A","Other"])
        report.turn_into_products()
        self.assertEqual(len(app.project.models),7)
        report.destroy()

    def test_cut_hidden_secondary_grid(self):
        app = self.app
        m = from_section(survey())
        extra = standalone_layer(app.project,m,m.layers[-1])
        extra.visible = False
        m.layers.append(extra)
        points = [(0,0),(2,0),(2,4),(0,4)]
        m.layers.extend(point_layers(points,["polygon"]))
        app.add_models([m])
        dialog = CutDialog(app)
        self.assertEqual(dialog.source.get(),"layer")
        dialog.grid_box.current(1)
        for answer in (False, True):
            with patch("prospectus2d.cut_dialog.approve_figure",return_value=answer):
                dialog.run()
            self.assertEqual(np.isnan(extra.arrays["z"][1,4]),answer)
            self.assertFalse(extra.visible)
            self.assertFalse(np.ma.getmaskarray(m.section.z).any())

    def test_create_and_append_from_data(self):
        from prospectus2d.dialogos import Preview
        app = self.app
        with TemporaryDirectory() as temp:
            data = Path(temp)/"readings.txt"
            data.write_text("0 0 1\n2 0 2\n0 2 3\n2 2 4\n")
            bln = Path(temp)/"area.bln"
            save_points(bln, [(0,0),(2,0),(2,2),(0,2)], flag=0)
            for append in (False, True):
                dialog = ImportDialog(app, kind="map")
                dialog.product_name.set("Ignored" if append else "Custom")
                dialog.epsg.set("4326")
                for i, path in ((0,data),(2,bln)):
                    dialog.after(40, lambda: next(w for w in dialog.winfo_children()
                                                  if isinstance(w,Preview)).confirm())
                    self.assertTrue(dialog.review(i,str(path)))
                self.assertEqual(dialog.boundary_note.get(),"Retain data inside")
                if append:
                    dialog.append_check.invoke()
                    self.assertTrue(dialog.append_mode.get())
                    self.assertTrue(dialog.name_field.instate(["disabled"]))
                for var in dialog.geometry_values["nodes"]:
                    var.set("11")
                dialog.load()
                timeout = app.after(5000, dialog.destroy)
                try:
                    app.wait_window(dialog)
                finally:
                    app.after_cancel(timeout)
                self.assertEqual(app.section.name,"Custom")
                self.assertEqual(len(app.project.models),1)
                self.assertEqual(len(app.panel.model.layers),5 if append else 3)
                self.assertTrue(app.render(),app.status.get())

    def test_copy_dialog_and_point_independence(self):
        app = self.app
        m = from_section(survey())
        dest = empty("Destination","map")
        app.add_models([m,dest])
        app.after(100, lambda: next(w for w in app.winfo_children() if isinstance(w,ProductDialog)).ok())
        ProductDialog.show(app, "Copy", m.layers[0])
        self.assertEqual(len(dest.layers),1)
        dest.layers[0].arrays["points"][0,0] = 21
        self.assertEqual(m.section.samples[0,0],0)
        self.assertEqual(dest.layers[0].name,"Original data points")
