from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from prospectus2d.app import App
from prospectus2d.dados import levels_file
from prospectus2d.level_editor import LevelEditor
from prospectus2d.projeto import read_project, save_project


class LevelEditorTests(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.addCleanup(self.app.destroy)
        self.addCleanup(self.app.pool.shutdown)
        self.addCleanup(self.app.update_idletasks)

    def test_create_and_apply_palette(self):
        tools = next(w for w in self.app.navigation.winfo_children() if w["text"] == "Tools")
        tools.invoke()
        self.app.navigation.invoke(0)
        editor = next(w for w in self.app.winfo_children() if isinstance(w, LevelEditor))
        self.assertEqual(len(editor.rows), 1)
        first = editor.rows[0]
        first.value.set("200")
        with patch("prospectus2d.level_editor.messagebox.showerror") as warning:
            editor.save()
            warning.assert_called_once()
        editor.add()
        editor.remove(editor.rows[-1])
        editor.add()
        second = editor.rows[-1]
        second.value.set("200")
        with patch("prospectus2d.level_editor.messagebox.showerror") as warning:
            editor.save()
            self.assertIn("already in use", warning.call_args.args[1])
        second.value.set("10")
        second.style.set("Dash")
        second.label.set(True)
        with patch("prospectus2d.level_editor.colorchooser.askcolor", return_value=(None, "#ff8000")):
            second.fill.invoke()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "custom.lvl"
            with patch("prospectus2d.level_editor.filedialog.asksaveasfilename", return_value=str(path)):
                with patch("prospectus2d.level_editor.messagebox.showinfo") as saved:
                    editor.save()
                    saved.assert_called_once()
            levels = levels_file(path)
            self.assertEqual([r.value for r in levels], [10, 200])
            self.assertEqual(levels[0].fill, (1, 128 / 255, 0))
            self.assertEqual(levels[0].style, "--")
            self.assertTrue(levels[0].label)
            self.assertAlmostEqual(levels[0].width, 1)
            self.app.demo()
            with patch("prospectus2d.app.filedialog.askopenfilename", return_value=str(path)):
                self.app.load_lvl()
            self.assertTrue(self.app.render())
            self.assertTrue(self.app.title().startswith("Prospectus2D | "))

    def test_lvl3_editor_roundtrip(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp, "pattern.lvl")
            source.write_text("LVL3\n" +
                '5 3 "R10 G20 B30 A64" "Dash" 12 1 "R80 G40 B20 A129" "White" "Crosshatch" 4 2 1.5 2 0 1\n' +
                '10 0 "Black" "Invisible" 0 1 "Powder Blue" "White" "Solid" 0 0 1 1 0 0\n')
            editor = LevelEditor(self.app)
            with patch("prospectus2d.level_editor.filedialog.askopenfilename", return_value=str(source)):
                editor.open_file()
            self.assertEqual(editor.version.get(), "LVL3")
            self.assertEqual(editor.rows[0].alphas[0].get(), "129")
            editor.rows[0].alphas[0].set("90")
            out = Path(tmp, "edited.lvl")
            with patch("prospectus2d.level_editor.filedialog.asksaveasfilename", return_value=str(out)), patch(
                    "prospectus2d.level_editor.messagebox.showinfo"):
                editor.save()
            self.assertIn('"Crosshatch" 4 2 1.5 2 0 1', out.read_text())
            levels = levels_file(out)
            self.assertAlmostEqual(levels[0].fill[3], 90/255)
            self.assertAlmostEqual(levels[0].line[3], 64/255)
            self.assertTrue(levels[0].label)
            self.assertEqual(levels[1].line[3], 0)
            self.app.demo()
            with patch("prospectus2d.app.filedialog.askopenfilename", return_value=str(out)):
                self.app.load_lvl()
            self.assertTrue(self.app.render(False))

    def test_project_scale_and_user_text(self):
        self.app.demo()
        self.app.project.settings.update(place="Right", scale="Logarithmic", lvldist="Equal intervals",
                                         bar_label="Resistividade")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.prs"
            save_project(path, self.app.project)
            loaded = read_project(path)
        for key, value in dict(place="Right", scale="Logarithmic", lvldist="Equal intervals",
                               bar_label="Resistividade").items():
            self.assertEqual(loaded.settings[key], value)

