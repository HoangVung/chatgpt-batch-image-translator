"""Recovery estimates are UTC-based, localized to Vietnam, and persisted."""
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop.quota_limits import QuotaLimits, reset_delay_seconds


class QuotaLimitTests(unittest.TestCase):
    def test_wait_duration_formats_and_unknown_notice(self):
        for notice, expected in [
            ("You've hit the Plus plan limit. You can create more images when the limit resets in 10 hours.", 36000),
            ("The limit resets in 1 hour and 30 minutes.", 5400),
            ("Try again in 45 minutes.", 2700),
            ("The limit resets in 1.5 hours.", 5400),
            ("Bạn có thể tạo thêm ảnh sau 5 giờ.", 18000),
            ("Giới hạn được đặt lại sau 2 giờ 15 phút.", 8100),
            ("The limit resets in 1 day, 2 hours.", 93600),
            ("Get Plus for more uploads\nOr wait 18 hours to upload again", 64800),
            ("Or wait 1 hour and 30 minutes to upload again.", 5400),
            ("Or wait 1.5 hours to upload again.", 5400),
            ("You've hit the limit.", None),
            ("You created 10 images in 5 hours. Limit reached.", None),
            ("Please wait 18 hours.", None),
            ("Get Plus for more uploads. Wait 18 hours for a reply.", None),
            ("Wait 18 hours. You can try to upload again later.", None),
            ("Wait a while to upload again.", None),
        ]:
            with self.subTest(notice=notice):
                self.assertEqual(reset_delay_seconds(notice), expected)

    def test_plan_usage_clock_in_browser_timezone(self):
        observed = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc).timestamp()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "quota_limits.json"
            store = QuotaLimits(path, clock=lambda: observed)
            for clock, offset, expected in [
                ("9:28 PM", 420, "08/12/2026 21:28"),
                ("9:28 AM", 420, "09/12/2026 09:28"),
                ("12:05 AM", 420, "09/12/2026 00:05"),
                ("12:05 PM", 0, "08/12/2026 19:05"),
                ("21:28", 420, "08/12/2026 21:28"),
                ("9:28 PM", -480, "09/12/2026 12:28"),
                ("25:72", 420, None),
            ]:
                with self.subTest(clock=clock, offset=offset):
                    store.record({
                        "account_id": "one", "detected_at": observed, "utc_offset_minutes": offset,
                        "evidence": "There’s not enough usage available on your plan to create images "
                                    f"right now, but more will be available after {clock}.",
                    })
                    self.assertEqual(QuotaLimits(path).snapshot()[0]["reset_vn_full"], expected)

    def test_upload_wait_estimate_crosses_midnight_and_survives_reopen(self):
        observed = datetime.fromisoformat("2026-10-10T11:51:00+07:00").timestamp()
        notice = "Get Plus for more uploads\nOr wait 18 hours to upload again"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "quota_limits.json"
            store = QuotaLimits(path, clock=lambda: observed + 120)
            store.record({"account_id": "ngan-personal", "account_name": "Ngan-Personal",
                          "detected_at": observed, "quota_kind": "upload", "evidence": notice})
            restored = QuotaLimits(path, clock=lambda: observed + 120).snapshot()
            self.assertEqual(restored[0]["detected_vn"], "10/10/2026 11:51")
            self.assertEqual(restored[0]["reset_vn_full"], "11/10/2026 05:51")
            self.assertEqual(restored[0]["reset_at"], observed + 64800)
            self.assertFalse(restored[0]["estimate_due"])

    def test_vietnam_time_crosses_midnight_and_survives_reopen(self):
        observed = datetime(2026, 10, 4, 11, 40, tzinfo=timezone.utc).timestamp()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "quota_limits.json"
            store = QuotaLimits(path, clock=lambda: observed + 600)
            store.record({"account_id": "personal", "account_name": "Demo-Personal",
                          "detected_at": observed, "evidence": "The limit resets in 10 hours."})
            rows = store.snapshot()
            self.assertEqual(rows[0]["detected_vn"], "04/10/2026 18:40")
            self.assertEqual(rows[0]["reset_vn_full"], "05/10/2026 04:40")
            self.assertEqual(rows[0]["reset_at"], observed + 36000)
            restored = QuotaLimits(path, clock=lambda: observed + 37000).snapshot()
            self.assertEqual(restored[0]["reset_vn"], "05/10 04:40")
            self.assertTrue(restored[0]["estimate_due"])

    def test_multiple_accounts_update_one_record_and_preserve_unknown_time(self):
        with tempfile.TemporaryDirectory() as directory:
            store = QuotaLimits(Path(directory) / "quota_limits.json", clock=lambda: 100000)
            for identity, notice in [("one", "The limit resets in 2 hours."),
                                     ("two", "You've hit the Business plan limit.")]:
                store.record({"account_id": identity, "account_name": identity, "evidence": notice})
            store.record({"account_id": "one", "account_name": "Renamed", "evidence": "The limit resets in 3 hours."})
            rows = {item["account_id"]: item for item in store.snapshot()}
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows["one"]["reset_at"], 110800)
            self.assertIsNone(rows["two"]["reset_at"])
            self.assertFalse(rows["two"]["estimate_due"])

    def test_both_workers_keep_first_detection_time_while_notice_streams(self):
        import run_chatgpt_batch as stable
        import run_chatgpt_batch_books34 as isolated
        for worker in (stable, isolated):
            with self.subTest(worker=worker.__name__):
                now = [100]
                def sleep(seconds):
                    now[0] += seconds
                notice = "The limit resets in 10 hours."
                with patch.object(worker, "time", SimpleNamespace(time=lambda: now[0])), \
                     patch.object(worker, "sleep", side_effect=sleep), patch.object(worker, "print"), \
                     patch.object(worker, "is_generating", return_value=False), \
                     patch.object(worker, "get_generation_quota_evidence", return_value=notice), \
                     self.assertRaises(worker.QuotaExhaustedError) as caught:
                    worker.raise_image_quota_error(object(), notice, {})
                self.assertGreater(now[0], 100)
                self.assertEqual(caught.exception.detected_at, 100)

    def test_recovered_account_is_removed_durably_without_clearing_others(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "quota_limits.json"
            store = QuotaLimits(path, clock=lambda: 100000)
            for identity in ("one", "two"):
                store.record({"account_id": identity, "evidence": "Limit reached."})
            self.assertFalse(store.clear(None))
            self.assertFalse(store.clear("unknown"))
            self.assertTrue(store.clear("one"))
            self.assertFalse(store.clear("one"))
            self.assertEqual([row["account_id"] for row in store.snapshot()], ["two"])
            restored = QuotaLimits(path)
            self.assertEqual([row["account_id"] for row in restored.snapshot()], ["two"])
            self.assertTrue(restored.clear("two"))
            self.assertEqual(QuotaLimits(path).snapshot(), [])
            restored.record({"account_id": "one", "evidence": "Try again in 2 hours."})
            self.assertEqual(QuotaLimits(path).snapshot()[0]["account_id"], "one")

    def test_failed_clear_preserves_persisted_and_in_memory_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "quota_limits.json"
            store = QuotaLimits(path)
            store.record({"account_id": "one"})
            with patch("desktop.quota_limits.os.replace", side_effect=OSError("disk error")):
                with self.assertRaises(OSError):
                    store.clear("one")
            self.assertEqual(store.snapshot()[0]["account_id"], "one")
            self.assertEqual(QuotaLimits(path).snapshot()[0]["account_id"], "one")
            self.assertFalse(path.with_suffix(".json.tmp").exists())

    def test_due_estimates_remain_until_confirmed_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "quota_limits.json"
            now = [100000]
            store = QuotaLimits(path, clock=lambda: now[0])
            store.record({"account_id": "due", "evidence": "Try again in 1 minute."})
            store.record({"account_id": "future", "evidence": "Try again in 2 hours."})
            store.record({"account_id": "unknown", "evidence": "Limit reached."})
            self.assertFalse(store.expire_due())
            now[0] += 60
            self.assertTrue(store.expire_due())
            self.assertEqual([row["account_id"] for row in store.snapshot()], ["due", "future", "unknown"])
            self.assertTrue(store.snapshot()[0]["estimate_due"])
            self.assertEqual([row["account_id"] for row in QuotaLimits(path).snapshot()], ["due", "future", "unknown"])
            self.assertFalse(store.expire_due())

    def test_due_estimate_refresh_does_not_write_or_clear_persisted_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "quota_limits.json"
            now = [100000]
            store = QuotaLimits(path, clock=lambda: now[0])
            store.record({"account_id": "due", "evidence": "Try again in 1 minute."})
            now[0] += 60
            before = path.read_bytes()
            with patch("desktop.quota_limits.os.replace", side_effect=OSError("disk error")) as replace:
                self.assertTrue(store.expire_due())
                replace.assert_not_called()
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(store.snapshot()[0]["account_id"], "due")
            self.assertEqual(QuotaLimits(path).snapshot()[0]["account_id"], "due")

    def test_book_files_are_independent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            one, two = QuotaLimits(root / "quota_limits.json"), QuotaLimits(root / "book-2/quota_limits.json")
            one.record({"account_id": "default", "account_name": "One", "evidence": "The limit resets in 10 hours."})
            self.assertEqual(two.snapshot(), [])


if __name__ == "__main__":
    unittest.main()
