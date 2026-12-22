from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import ezdxf
import numpy as np
from openpyxl import Workbook, load_workbook

from prospectus2d.app import App
from prospectus2d.dados import Section
from prospectus2d.profiles import ProfileReport, ProfileSettings, extract, load_profiles, separate_profiles
from prospectus2d.model_io import ImportOptions, import_models
from prospectus2d.grid_io import write_grid


def plane(kind="map", size=6):
    x = np.arange(size, dtype=float)
    return Section("Survey", "Field", np.empty((0,2)), x, x, np.ma.array(x + 2*x[:,None], mask=False),
                   None, kind=kind, representation="image")


class ProfileTests(unittest.TestCase):
    def app(self):
        app = App()
        self.addCleanup(app.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.update_idletasks)
        return app

    def test_spacing_endpoint_gaps_and_cad(self):
        s = plane()
        p = extract(s, (0,0), (4,3), "Line", 2, "Horizontal")
        np.testing.assert_allclose(p.distance, [0,2,4,5])
        np.testing.assert_allclose(p.values, [0,4,8,10])
        self.assertEqual(p.table("map", "Y", "Field")[1].shape, (4,4))
        s.z.mask[0,2] = True
        p = extract(s, (0,0), (5,0), "Broken", 1, "Horizontal")
        self.assertTrue(np.isnan(p.values[2]))
        with TemporaryDirectory() as tmp:
            folder = separate_profiles(tmp, [p], "map", "Y", "Field", "dxf")
            doc = ezdxf.readfile(next(folder.glob("*.dxf")))
            parts = list(doc.modelspace().query("POLYLINE"))
            self.assertEqual([len(a.vertices) for a in parts], [2,3])
            np.testing.assert_allclose(parts[1].vertices[-1].dxf.location, [5,0,5])

    def test_zoom_history_resolution_and_controls(self):
        app = self.app()
        app.add_sections([plane(size=260)])
        ax = app.fig.axes[0]
        full = (ax.get_xlim(), ax.get_ylim())
        ax.set_xlim(30, 50)
        ax.set_ylim(25, 40)
        app.toolbar.push_current()
        app.vars["image_resolution"].set("8×")
        app.vars["hillshade"].set(True)
        self.assertTrue(app.render(False))
        ax = app.fig.axes[0]
        app.canvas.draw()
        np.testing.assert_allclose(ax.get_xlim(), [30,50])
        app.toolbar.home()
        np.testing.assert_allclose([ax.get_xlim(),ax.get_ylim()], full)
        app.canvas.draw()
        app.toolbar.back()
        np.testing.assert_allclose(ax.get_ylim(), [25,40])
        self.assertEqual(int(app.image_controls.grid_info()["row"]), 0)

    def test_one_import_dialog_per_file(self):
        app = self.app()
        with TemporaryDirectory() as tmp:
            paths = [str(Path(tmp, name+".grd")) for name in ("A","B")]
            for path in paths:
                write_grid(path, plane())
            seen = []
            def answer():
                d = next(w for w in app.winfo_children() if isinstance(w, ImportOptions))
                seen.append(d.title())
                i = len(seen)-1
                d.boxes[0].current(i)
                d.boxes[1].current(1-i)
                d.ok()
                if len(seen) < 2:
                    app.after(100, answer)
            app.after(100, answer)
            with patch("prospectus2d.model_io.filedialog.askopenfilenames", return_value=paths):
                import_models(app)
            self.assertEqual([m.section.kind for m in app.project.models], ["section","map"])
            self.assertEqual([m.section.representation for m in app.project.models], ["image","contours"])
            self.assertEqual([s.split(" · ")[-1] for s in seen], ["A.grd", "B.grd"])

    def test_load_profile_definitions(self):
        header = ["Profile ID", "X0", "Y0", "X1", "Y1", "Sampling", "Orientation"]
        rows = [["A", "0", "1", "4", "1", "0.5", ""], ["B", "2", "5", "2", "0", "1", "Vertical"]]
        with TemporaryDirectory() as tmp:
            for ext, sep in (("txt", "\t"), ("csv", ";"), ("dat", " "), ("xlsx", None)):
                path = Path(tmp, "profiles."+ext)
                if sep:
                    path.write_text("\n".join(sep.join(row) for row in [header, *rows]), encoding="utf8")
                else:
                    book = Workbook()
                    for row in [header, *rows]:
                        book.active.append(row)
                    book.save(path)
                    book.close()
                a, b = load_profiles(plane("section"), path)
                self.assertEqual((a.orientation, b.orientation), ("Horizontal", "Vertical"))
                np.testing.assert_allclose(a.values, a.x + 2*a.y)
                self.assertEqual(len(a.values), 9)
                self.assertEqual(load_profiles(plane("map"), path)[1].orientation, "Horizontal")
            path = Path(tmp, "profiles.csv")
            path.write_text(",".join(header) + "\n" + ",".join(rows[0]) + "\n" + ",".join(rows[0]))
            with self.assertRaisesRegex(ValueError, "Row 3"):
                load_profiles(plane(), path)
            path.write_text(",".join(header) + "\n" + ",".join(rows[0]))
            app = self.app()
            app.add_sections([plane()])
            with patch("prospectus2d.app.choose_action", return_value="file"), patch(
                    "prospectus2d.app.filedialog.askopenfilename", return_value=str(path)):
                app.start_profiles()
            app.canvas.draw()
            self.assertEqual(app.profiles.profiles[0].name, "A")
            app.profiles.finish()
            report = next(w for w in app.winfo_children() if isinstance(w, ProfileReport))
            self.assertEqual(report.profiles[0].name, "A")

    def test_interactive_profiles_and_exports(self):
        app = self.app()
        app.add_sections([plane("section")])
        app.vars["bar_label"].set("Velocity (m/s)")
        with patch("prospectus2d.app.choose_action", return_value="manual"):
            app.start_profiles()
        tool = app.profiles
        app.canvas.draw()
        def click(x, y):
            tool.click(SimpleNamespace(button=1, inaxes=app.fig.axes[0], xdata=x, ydata=y))
        for orientation, end in (("Horizontal", (4,3)), ("Vertical", (1,4))):
            def configure():
                dialog = next(w for w in app.winfo_children() if isinstance(w, ProfileSettings))
                dialog.name_entry.delete(0, "end")
                dialog.name_entry.insert(0, orientation)
                dialog.orientation.set(orientation)
                dialog.ok()
            click(1,0)
            tool.move(SimpleNamespace(inaxes=app.fig.axes[0], xdata=2, ydata=2))
            app.after(100, configure)
            click(*end)
        self.assertEqual(len(tool.profiles),2)
        canvas = app.canvas.get_tk_widget()
        app.update()
        canvas.focus_force()
        app.update()
        canvas.event_generate("<Return>")
        app.update()
        report = next(w for w in app.winfo_children() if isinstance(w, ProfileReport))
        self.assertIsNone(tool.model)
        self.assertEqual(report.fig.axes[1].get_ylabel(),"Velocity (m/s)")
        self.assertEqual(report.fig.axes[2].get_ylabel(),"Elevation (m)")
        self.assertEqual(report.fig.axes[2].get_xlabel(),"Velocity (m/s)")
        with TemporaryDirectory() as tmp, patch("prospectus2d.profiles.messagebox.showinfo"):
            for fmt, magic in (("png",bytes.fromhex("89504e47")), ("jpeg",bytes.fromhex("ffd8")), ("pdf",b"%PDF")):
                path = Path(tmp,"plot."+fmt)
                with patch("prospectus2d.profiles.filedialog.asksaveasfilename",return_value=str(path)):
                    report.save_figure()
                self.assertTrue(path.read_bytes().startswith(magic))
            path = Path(tmp,"both.xlsx")
            with patch("prospectus2d.profiles.choose_action",return_value="book"), patch(
                    "prospectus2d.profiles.filedialog.asksaveasfilename",return_value=str(path)):
                report.save_profiles()
            book = load_workbook(path, read_only=True)
            try:
                self.assertEqual(book.sheetnames, ["Horizontal","Vertical"])
                self.assertEqual(list(book["Vertical"].values)[0], ("Elevation (m)", "Velocity (m/s)"))
                self.assertEqual(list(book["Horizontal"].values)[0], ("Distance", "Elevation (m)", "Velocity (m/s)"))
            finally:
                book.close()
            for fmt in ("csv","txt","xlsx","dxf"):
                dest = separate_profiles(tmp, report.profiles, report.kind, report.ylabel, report.prop, fmt)
                self.assertEqual(len(list(dest.glob("*."+fmt))), 2)

