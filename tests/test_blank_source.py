
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
import run_chatgpt_batch as primary_worker
import run_chatgpt_batch_books34 as additional_worker
from blank_source import BLANK_SOURCE_SAVED, TRANSCRIPTION_PROMPT, save_blank_source_as_png


class BlankSourceTests(unittest.TestCase):
    def test_all_supported_workers_save_blank_before_using_browser(self):
        for worker, service in [(primary_worker, "chatgpt"), (primary_worker, "gemini"), (additional_worker, "chatgpt")]:
            with self.subTest(worker=worker.__name__, service=service), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "1_001.jpg"
                Image.new("RGB", (200, 300), "white").save(source)
                name = worker.get_output_name(source)
                with patch.object(worker, "SERVICE", service), patch.object(worker, "DOWNLOAD_FOLDER", directory), patch.object(worker, "write_progress") as progress:
                    self.assertEqual(worker.PROMPT_CHEP_LAI, TRANSCRIPTION_PROMPT)
                    self.assertEqual(worker.process_one(None, {source: 1}, source), BLANK_SOURCE_SAVED)
                    progress.assert_called_once_with(1, source.name, name, "done", BLANK_SOURCE_SAVED)
                with Image.open(Path(directory) / name) as result:
                    self.assertEqual((result.format, result.size), ("PNG", (200, 300)))

    def test_sparse_equation_or_page_number_is_not_blank(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "sparse.png"
            result = Path(directory) / "out.png"
            image = Image.new("RGB", (200, 300), "white")
            image.putpixel((100, 285), (0, 0, 0))
            image.save(source)
            self.assertFalse(save_blank_source_as_png(source, result))
            self.assertFalse(result.exists())

    def test_broken_input_is_not_blank(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "broken.png"
            result = Path(directory) / "out.png"
            source.write_bytes(b"not an image")
            self.assertFalse(save_blank_source_as_png(source, result))
            self.assertFalse(result.exists())
