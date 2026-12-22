"""Verifica que a instalação contém a interface, os ícones e o perfil de exemplo."""
import unittest

from prospectus2d.app import App


class InterfaceInstalada(unittest.TestCase):
    def test_abrir_exemplo_e_editar_rotulo(self):
        app = App()
        try:
            app.withdraw()
            app.update_idletasks()
            self.assertTrue({"import_model", "mosaic", "digitize", "transform", "assign_nodata"}.issubset(app.icons))
            self.assertNotIn("batch_export", app.icons)
            self.assertFalse(app.project.models)
            app.demo()
            self.assertEqual(len(app.project.models), 1)
            app.vars["bar_label"].set("Resistividade (Ω·m)")
            self.assertTrue(app.render())
            self.assertEqual(app.fig.axes[-1].get_ylabel(), "Resistividade (Ω·m)")
        finally:
            app.update_idletasks()
            app.dirty = False
            app.close()
