import unittest
from unittest.mock import patch
from tkinter import ttk

from prospectus2d.app import App
from prospectus2d.appearance import show_help


class NavigationTests(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.addCleanup(self.app.close)
        self.app.update()
        self.bar = self.app.navigation

    def test_navigation_and_dismissal(self):
        bar = self.bar
        for index, button in enumerate(bar.buttons):
            button.invoke()
            self.app.update()
            self.assertEqual(bar.active, index)
            self.assertTrue(bar.panel.winfo_ismapped())
            self.assertLessEqual(bar.panel.winfo_y() + bar.panel.winfo_height(), self.app.winfo_height())
            bar.close()
        bar.open(0)
        self.app.update()
        bar.panel.focus_force()
        bar.panel.event_generate("<Up>")
        self.assertEqual(bar.current, len(bar.rows) - 1)
        bar.panel.event_generate("<Right>")
        self.assertEqual(bar.active, 1)
        self.app.update()
        bar.panel.event_generate("<Escape>")
        self.assertIsNone(bar.panel)
        bar.open(0)
        self.app.event_generate("<ButtonPress-1>", x=1, y=1)
        self.assertIsNone(bar.panel)

    def test_exit_uses_window_close_and_respects_cancel(self):
        self.assertIs(self.bar.winfo_children()[0], self.bar.buttons[0])
        self.assertEqual(self.bar.buttons[0]["text"], "File")
        self.bar.buttons[0].invoke()
        self.assertEqual(self.bar.entries[0][-1][0], "Exit")
        self.assertEqual(self.bar.entries[0][-1][2], self.app.close)
        self.app.dirty = True
        try:
            with patch("tkinter.messagebox.askyesnocancel", return_value=None) as question:
                self.bar.invoke(-1)
                question.assert_called_once()
            self.assertTrue(self.app.winfo_exists())
            self.assertTrue(self.app.dirty)
        finally:
            self.app.dirty = False

    def test_help_and_repository(self):
        with patch("webbrowser.open") as browse:
            dialog = show_help(self.app, "1.0.0")
            self.app.update()
            labels = [w for w in dialog.winfo_children()[0].winfo_children()
                      if isinstance(w, ttk.Label) and w["text"]]
            url = "https://github.com/victorjsguedes/prospectus2d"
            self.assertEqual([w["text"] for w in labels], [
                "Prospectus2D v1.0.0",
                "Contouring and gridding software: from scattered points to finished sections and maps.",
                "License: GNU GPLv3.",
                "For more information, visit the project's online repository:", url])
            browse.assert_not_called()
            labels[-1].event_generate("<Button-1>")
            browse.assert_called_once_with(url)
            dialog.destroy()
