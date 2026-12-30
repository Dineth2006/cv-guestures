import tempfile
import unittest
from pathlib import Path

from gesture_control import settings
from gesture_control.settings import Settings


class SettingsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "new" / "settings.json"

    def test_round_trip(self):
        saved = Settings(camera=2, smoothing=0.8, show_preview=True)
        settings.save(saved, self.path)
        self.assertEqual(settings.load(self.path), saved)

    def test_missing_file_gives_defaults(self):
        self.assertEqual(settings.load(self.path), Settings())

    def test_bad_content_gives_defaults(self):
        self.path.parent.mkdir()
        for content in (
            "",
            "[]",
            "{broken",
            '{"camera": 99, "smoothing": NaN, "show_preview": "yes"}',
            '{"camera": "1", "smoothing": 7}',
        ):
            with self.subTest(content):
                self.path.write_text(content)
                self.assertEqual(settings.load(self.path), Settings())

    def test_one_bad_value_keeps_the_others(self):
        self.path.parent.mkdir()
        self.path.write_text('{"camera": -1, "smoothing": 0.9}')
        self.assertEqual(settings.load(self.path), Settings(smoothing=0.9))


if __name__ == "__main__":
    unittest.main()
