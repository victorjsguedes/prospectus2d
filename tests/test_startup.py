import unittest
from unittest.mock import patch

from prospectus2d.app import App, main


class StartupTests(unittest.TestCase):
    @patch("webbrowser.open", side_effect=AssertionError)
    @patch("socket.socket.connect", side_effect=AssertionError)
    def test_two_offline_starts(self, connect, browser):
        windows = []

        event_loop = App.mainloop

        def close(window):
            windows.append(window.title())
            window.after_idle(window.close)
            event_loop(window)

        with patch.object(App, "mainloop", close):
            main()
            main()
        self.assertEqual(len(windows), 2)
        connect.assert_not_called()
        browser.assert_not_called()
