import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock

from batch_delays import DELAY_DEFAULTS, pause_between_steps, read_delays
from desktop.runtime import apply_form_settings, load_settings, make_default_settings, save_settings
from desktop_controller import DesktopController
from worker_control import WorkerStopRequested


class BatchDelayTests(unittest.TestCase):
    def test_machine_local_settings_and_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            defaults = make_default_settings(folder)
            self.assertEqual(defaults["auto_next_delay_minutes"], "10")
            path = folder / "app_settings.json"
            save_settings(path, {"auto_next_delay_minutes": "2"})
            old = load_settings(path, defaults)
            self.assertEqual(list(read_delays(old).values()), [15, 30, 60])
            changes = dict(zip(DELAY_DEFAULTS, ("0", "42", "75")))
            save_settings(path, apply_form_settings(old, changes, folder))
            saved = load_settings(path, defaults)
            self.assertEqual(list(read_delays(saved).values()), [0, 42, 75])
            self.assertEqual(saved["auto_next_delay_minutes"], "2")
            self.assertEqual(list(read_delays(defaults).values()), [15, 30, 60])
            for invalid in ("", "-1", "1.5", "86401", "NaN"):
                with self.assertRaises(ValueError):
                    apply_form_settings(saved, {"between_images_seconds": invalid}, folder)

    def test_countdown_is_not_logged_every_second(self):
        for key in DELAY_DEFAULTS:
            controller = DesktopController(Mock())
            out, sleep = io.StringIO(), Mock()
            with redirect_stdout(out):
                pause_between_steps({key: "3"}, key, sleep)
                pause_between_steps({key: "0"}, key, sleep)
            self.assertEqual(sleep.call_count, 3)
            for line in out.getvalue().splitlines():
                controller.handle_worker_output(line)
            ticks = [e.data["seconds"] for e in controller.drain_events() if e.type == "delay_tick"]
            self.assertEqual(ticks, [3, 2, 1, 0])
            self.assertEqual(len(controller.log_history), 1)

    def test_stop_interrupts_pause(self):
        sleep = Mock(side_effect=WorkerStopRequested)
        with redirect_stdout(io.StringIO()), self.assertRaises(WorkerStopRequested):
            pause_between_steps({}, "between_images_seconds", sleep)
        sleep.assert_called_once_with(1)
