import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from prospectus2d.app import App, SAMPLE
from prospectus2d.projeto import read_project, save_project


class PropertiesTests(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.app.withdraw()
        self.app.demo()
        self.app.demo()
        self.app.step_model(-1)

    def tearDown(self):
        self.app.update_idletasks()
        self.app.dirty = False
        self.app.close()

    def test_methods_navigation_and_persistence(self):
        app = self.app
        self.assertEqual(list(app.tabs), ["Axes", "Layers"])
        self.assertTrue(app.action_buttons["previous_model"].instate(["disabled"]))
        app.level_method.set("Logarithmic")
        app.change_method()
        self.assertTrue(app.render(False))
        self.assertEqual(app.vars["range_mode"].get(), "manual")
        path = next(SAMPLE.rglob("*.lvl"))
        with patch("prospectus2d.app.filedialog.askopenfilename", return_value=str(path)):
            app.level_method.set("Advanced")
            app.change_method()
        self.assertTrue(app.render(False))
        self.assertFalse(app.level_groups["drawing"].grid_info())
        app.vars["bar"].set(False)
        app.action_buttons["next_model"].invoke()
        self.assertEqual(app.navigator.current(), 1)
        self.assertEqual(app.level_method.get(), "Simple")
        self.assertTrue(app.vars["bar"].get())
        with patch("prospectus2d.app.filedialog.askopenfilename", return_value=""):
            app.level_method.set("Advanced")
            app.change_method()
        self.assertEqual(app.level_method.get(), "Simple")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "two.prs"
            save_project(path, app.project)
            app.project = read_project(path)
        app.navigator.current(0)
        app.navigate()
        self.assertEqual(app.level_method.get(), "Advanced")
        self.assertFalse(app.vars["bar"].get())
        app.level_method.set("Simple")
        app.change_method()
        self.assertTrue(app.render(False))
        self.assertTrue(app.level_groups["drawing"].grid_info())

    def test_copy_confirmations_and_automatic_axes(self):
        app = self.app
        from prospectus2d.layer_panel import share
        source,target=app.project.models
        target.settings.update(xmax="1000",grid=False)
        app.vars["grid"].set(True)
        app.vars["bar"].set(False)
        app.vars["xmax"].set("100")
        self.assertTrue(app.render(False))
        with patch("prospectus2d.layer_panel.Targets") as picker:
            picker.return_value.result=[0]
            with patch("prospectus2d.layer_panel.messagebox.askyesnocancel",return_value=None):
                share(app,True)
            self.assertFalse(target.settings["grid"])
            with patch("prospectus2d.layer_panel.messagebox.askyesnocancel",return_value=False):
                share(app,True)
            self.assertEqual(target.settings["xmax"],"1000")
            self.assertTrue(target.settings["grid"])
            self.assertTrue(target.settings["bar"])
            with patch("prospectus2d.layer_panel.messagebox.askyesnocancel",return_value=True):
                share(app,True)
            self.assertEqual(target.settings["xmax"],"100")
            app.vars["xmax"].set("")
            with patch("prospectus2d.layer_panel.messagebox.askyesnocancel") as question:
                share(app,True)
                question.assert_not_called()
            self.assertEqual(target.settings["xmax"],"")
            share(app,False)
            self.assertFalse(target.settings["bar"])
