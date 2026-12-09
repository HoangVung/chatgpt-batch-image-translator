from contextlib import ExitStack
import importlib.util
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]

playwright_module = types.ModuleType("playwright")
playwright_sync_module = types.ModuleType("playwright.sync_api")
playwright_sync_module.sync_playwright = lambda: None
playwright_sync_module.Error = Exception
try:
    import playwright.sync_api
except ImportError:
    sys.modules.setdefault("playwright", playwright_module)
    sys.modules.setdefault("playwright.sync_api", playwright_sync_module)

worker_spec = importlib.util.spec_from_file_location(
    "worker_quota_under_test", PROJECT_ROOT / "run_chatgpt_batch.py"
)
worker = importlib.util.module_from_spec(worker_spec)
worker_spec.loader.exec_module(worker)


class BodyLocator:
    def __init__(self, text):
        self.text = text

    def inner_text(self, timeout=None):
        return self.text


class BodyOnlyPage:
    def __init__(self, text):
        self.text = text

    def evaluate(self, *_args, **_kwargs):
        raise RuntimeError("DOM snapshot unavailable in fixture")

    def locator(self, selector):
        return BodyLocator(self.text)


class QuotaDetectionTests(unittest.TestCase):
    def test_exact_vietnamese_quota_messages_are_detected(self):
        samples = [
            "Bạn đã hết lượt tạo hình ảnh&#x20;",
            "Bạn hiện đã hết lượt tạo ảnh.",
            "Bạn đã đạt giới hạn yêu cầu tạo ảnh của gói Plus.",
        ]

        for sample in samples:
            with self.subTest(sample=sample):
                marker = worker.find_image_quota_marker(sample)
                self.assertIsNotNone(marker)
                self.assertIsNotNone(
                    worker.get_generation_quota_evidence(BodyOnlyPage(sample))
                )

    def test_exact_english_quota_messages_are_detected(self):
        samples = [
            "You've hit the Business plan limit for image generations requests. You can create more images when the limit resets in 5 hours.",
            "You've hit the Plus plan limit for image generations requests. You can create more images when the limit resets in 3 hours.",
            "You have hit the Team plan limit for image generations requests.",
            "You've hit the Enterprise plan limit for image generations requests.",
            "You've reached the image generation limit.",
            "You have reached your image generation limit.",
            "You've run out of image generations.",
            "You have run out of image generations.",
            "You've reached the limit for image generation.",
        ]

        for sample in samples:
            with self.subTest(sample=sample):
                marker = worker.find_image_quota_marker(sample)
                self.assertIsNotNone(marker)
                self.assertIsNotNone(
                    worker.get_generation_quota_evidence(BodyOnlyPage(sample))
                )

    def test_quota_detector_ignores_unrelated_companion_sentences(self):
        for sample in (
            "Hãy thử lại vào lúc 12:05.",
            "Bạn có thể tạo thêm hình ảnh sau khi giới hạn được đặt lại sau 1 giờ.",
            "Nâng cấp lên Pro",
            "Gói của bạn không đủ lượt sử dụng để tải tệp. Thử lại lúc 21:28.",
            "Bạn sẽ có thêm lượt sau 9:28 tối.",
            "There’s not enough usage available on your plan to send messages right now.",
            "More will be available after 9:28 PM.",
            "Hiện tại tôi chưa thể gọi công cụ tạo ảnh để tạo hình con mèo cho bạn.",
        ):
            with self.subTest(sample=sample):
                self.assertIsNone(worker.find_image_quota_marker(sample))
                self.assertIsNone(
                    worker.get_generation_quota_evidence(BodyOnlyPage(sample))
                )

    def test_quota_event_requires_a_new_response_when_a_baseline_is_given(self):
        page = BodyOnlyPage("Bạn hiện đã hết lượt tạo ảnh.")
        before = {"count": 1, "last_len": 40, "last_tail": "previous response"}
        with patch.object(worker, "has_new_assistant_response", return_value=False):
            self.assertIsNone(worker.get_generation_quota_evidence(page, before))

    def test_old_quota_warning_in_history_does_not_trigger_for_later_response(self):
        class SnapshotPage:
            def evaluate(self, *_args, **_kwargs):
                return {
                    "assistant": [
                        "Bạn đã đạt giới hạn yêu cầu tạo ảnh của gói Plus.",
                        "Đây là phản hồi bình thường cho yêu cầu mới.",
                    ],
                    "notices": [],
                }

        before = {"count": 1, "last_len": 20, "last_tail": "old"}
        with patch.object(worker, "has_new_assistant_response", return_value=True):
            self.assertIsNone(worker.get_generation_quota_evidence(SnapshotPage(), before))

    def test_card_and_follow_up_paragraphs_in_one_new_response_are_scanned(self):
        class SnapshotPage:
            def evaluate(self, *_args, **_kwargs):
                return {
                    "assistant": [
                        "Bạn đã hết lượt tạo hình ảnh",
                        "Hiện tại tôi chưa thể gọi công cụ tạo ảnh cho bạn.",
                    ],
                    "notices": [],
                }

        before = {"count": 0, "last_len": 0, "last_tail": ""}
        with patch.object(worker, "has_new_assistant_response", return_value=True):
            self.assertIsNotNone(worker.get_generation_quota_evidence(SnapshotPage(), before))

    def test_reset_sentence_in_separate_new_node_is_preserved_without_history(self):
        notice = "Bạn hiện đã hết lượt tạo ảnh."
        reset = "Bạn có thể tạo thêm ảnh sau khi giới hạn đặt lại sau 5 giờ."
        snapshot = {"assistant": ["Nội dung cũ", notice, reset], "notices": []}
        before = {"count": 1}
        with patch.object(worker, "has_new_assistant_response", return_value=True), \
             patch.object(worker, "get_assistant_response_snapshot", return_value=snapshot):
            self.assertEqual(
                worker.get_generation_quota_evidence(object(), before),
                notice + "\n" + reset,
            )

    def test_quota_wait_captures_reset_sentence_that_arrives_later(self):
        notice = "You've reached the image generation limit."
        full_notice = notice + "\nYou can create more images when the limit resets in 3 hours."
        with patch.object(worker, "sleep"), \
             patch.object(worker, "print"), \
             patch.object(worker, "is_generating", return_value=False), \
             patch.object(worker, "get_generation_quota_evidence", side_effect=[
                 notice, full_notice, full_notice, full_notice,
             ]), self.assertRaises(worker.QuotaExhaustedError) as caught:
            worker.raise_image_quota_error(object(), notice, {"count": 0})
        self.assertEqual(caught.exception.evidence, full_notice)

    def test_quota_wait_is_bounded_and_keeps_evidence_if_notice_disappears(self):
        notice = "Bạn hiện đã hết lượt tạo ảnh."
        with patch.object(worker, "sleep") as sleep_mock, \
             patch.object(worker, "print"), \
             patch.object(worker, "get_generation_quota_evidence", return_value=None), \
             self.assertRaises(worker.QuotaExhaustedError) as caught:
            worker.raise_image_quota_error(object(), notice, {"count": 0})
        self.assertEqual(caught.exception.evidence, notice)
        self.assertEqual(sleep_mock.call_count, 10)


class AccountRegistryTests(unittest.TestCase):
    def test_active_account_is_first_and_duplicate_profiles_are_removed(self):
        with patch.object(
            worker,
            "CFG",
            {
                "chatgpt_accounts": [
                    {"id": "one", "name": "One", "profile_dir": "profile-one"},
                    {"id": "two", "name": "Two", "profile_dir": "profile-two"},
                    {"id": "duplicate", "name": "Duplicate", "profile_dir": "profile-two"},
                ],
                "active_chatgpt_account_id": "two",
            },
        ), patch.object(worker, "PROFILE_DIR", "profile-two"):
            accounts = worker.get_chatgpt_accounts()

        self.assertEqual([account["id"] for account in accounts], ["two", "one"])


class WaitingResultTests(unittest.TestCase):
    def test_waiting_quota_has_dedicated_exit_code_without_failure_count(self):
        result = {
            "mode": "main",
            "selected_count": 1,
            "failure_count": 0,
            "waiting_quota": True,
            "waiting_reason": "Không còn tài khoản dự phòng",
            "waiting_image": "04_104.jpg",
        }
        job = {
            "total": 2,
            "done": 1,
            "failed": 0,
            "pending": 1,
            "pending_files": [Path("04_104.jpg")],
            "state": "pending",
        }
        with patch.object(worker, "get_job_state", return_value=job), patch.object(worker, "print"):
            code = worker.finish_batch_result(result, [Path("03_103.jpg"), Path("04_104.jpg")])

        self.assertEqual(code, 4)
        self.assertEqual(result["job"]["state"], "waiting_quota")
        self.assertEqual(result["job"]["waiting_image"], "04_104.jpg")
        self.assertEqual(result["failure_count"], 0)


class CheckpointTests(unittest.TestCase):
    def test_checkpoint_is_json_and_contains_unfinished_image(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "04_104.jpg"
            source.write_bytes(b"source")
            output = Path(directory) / "output"
            with patch.object(worker, "DOWNLOAD_FOLDER", str(output)):
                worker.write_job_checkpoint(
                    job_id="job-1",
                    mode="main",
                    images=[source],
                    batch=[source],
                    position=0,
                    current_image=source.name,
                    active_account={"id": "one", "name": "One", "profile_dir": "profile-one"},
                    stage="processing",
                    state="running",
                    account_states={"one": {"state": "active"}},
                )
                payload = json.loads((output / "job_checkpoint.json").read_text(encoding="utf-8"))

        self.assertEqual(payload["current_image"], "04_104.jpg")
        self.assertEqual(payload["state"], "running")
        self.assertEqual(payload["account_states"]["one"]["state"], "active")


class FallbackCoordinatorTests(unittest.TestCase):
    def test_upload_quota_retries_same_image_on_next_account(self):
        import run_chatgpt_batch_books34 as isolated
        for module in (worker, isolated):
            with self.subTest(worker=module.__name__):
                self._check_quota_fallback(module, upload_quota=True)

    def test_upload_quota_waits_without_failing_image_when_fallback_unavailable(self):
        import run_chatgpt_batch_books34 as isolated
        for module in (worker, isolated):
            with self.subTest(worker=module.__name__):
                self._check_quota_fallback(module, upload_quota=True, no_fallback=True)

    def test_quota_retries_same_image_on_next_account_and_counts_once(self):
        import run_chatgpt_batch_books34 as isolated
        for module in (worker, isolated):
            with self.subTest(worker=module.__name__):
                self._check_quota_fallback(module)

    def test_failed_image_does_not_emit_recovery_in_either_worker(self):
        import run_chatgpt_batch_books34 as isolated
        for module in (worker, isolated):
            with self.subTest(worker=module.__name__):
                self._check_quota_fallback(module, fail_first_image=True)

    def test_previous_batch_limit_skips_only_unexpired_backup_accounts(self):
        import run_chatgpt_batch_books34 as isolated
        for module in (worker, isolated):
            with self.subTest(worker=module.__name__):
                self._check_quota_fallback(module, limited_backup=True)

    def test_gemini_switch_or_wait_without_failing_image(self):
        for unavailable in (False, True):
            self._check_quota_fallback(worker, gemini=True, no_fallback=unavailable)

    def _check_quota_fallback(self, worker, fail_first_image=False, limited_backup=False, upload_quota=False, no_fallback=False, gemini=False):
        class Context:
            def __init__(self, page):
                self.pages = [page]
                self.closed = False

            def close(self):
                self.closed = True

        class PlaywrightScope:
            def __init__(self, playwright):
                self.playwright = playwright

            def __enter__(self):
                return self.playwright

            def __exit__(self, *_args):
                return False

        images = [Path("01_101.jpg"), Path("02_102.jpg")]
        first_page = Mock(**{"is_closed.return_value": False})
        authenticated_page = Mock(**{"is_closed.return_value": False})
        second_page = Mock(**{"is_closed.return_value": False})
        first_context = Context(first_page)
        second_context = Context(second_page)
        process_calls = []
        events = []
        quota_notice = ("Bạn hiện đã hết lượt tạo ảnh. " + "Thông báo bổ sung. " * 40
                        + "\nGiới hạn được đặt lại sau 5 giờ.")
        if upload_quota:
            quota_notice = "Get Plus for more uploads\nOr wait 18 hours to upload again"

        def fake_process(page, _indices, image):
            process_calls.append((page, image.name))
            if len(process_calls) == 1:
                if upload_quota:
                    with patch.object(worker, "wait_if_cloudflare"), patch.object(
                        worker.composer, "upload",
                        side_effect=worker.composer.UploadQuotaError(quota_notice, detected_at=1234),
                    ):
                        worker.upload_image(page, image, service="chatgpt")
                if gemini:
                    raise worker.gemini_web.QuotaExhausted("Dịch", quota_notice)
                raise worker.QuotaExhaustedError(quota_notice)
            if fail_first_image and len(process_calls) == 2:
                raise RuntimeError("Image download failed")

        fake_playwright = object()
        with ExitStack() as stack:
            stack.enter_context(patch.object(worker, "RUN_MODE", "main"))
            stack.enter_context(patch.object(worker, "SERVICE", "gemini" if gemini else "chatgpt"))
            stack.enter_context(patch.object(worker, "BATCH_SIZE", 2))
            stack.enter_context(patch.object(worker, "START_FROM", ""))
            stack.enter_context(patch.object(worker, "ensure_dirs"))
            stack.enter_context(patch.object(worker, "init_progress"))
            stack.enter_context(patch.object(worker, "get_images", return_value=images))
            stack.enter_context(patch.object(worker, "get_next_batch", return_value=images))
            stack.enter_context(patch.object(worker, "get_job_state", return_value={"pending": 2, "pending_files": images, "state": "pending", "total": 2, "done": 0, "failed": 0}))
            accounts = [
                 {"id": "one", "name": "One", "profile_dir": "profile-one"},
                 {"id": "two", "name": "Two", "profile_dir": "profile-two"},
            ]
            config = {"auto_account_fallback_enabled": True, "between_images_seconds": 0}
            if gemini:
                config.update(gemini_accounts=accounts, active_gemini_account_id="one")
                stack.enter_context(patch.object(worker.gemini_web, "check_usage"))
            if limited_backup:
                accounts.insert(1, {"id": "waiting", "name": "Waiting", "profile_dir": "profile-waiting"})
                config["image_quota_resets"] = {"waiting": worker.time.time() + 600, "two": 1}
            stack.enter_context(patch.object(worker, "get_chatgpt_accounts", return_value=accounts))
            stack.enter_context(patch.object(worker, "CFG", config))
            stack.enter_context(patch.object(worker, "launch_persistent_context", return_value=first_context))
            open_account = stack.enter_context(patch.object(
                worker, "open_existing_chatgpt_account", return_value=(None, None) if no_fallback else (second_context, second_page),
            ))
            stack.enter_context(patch.object(worker, "minimize_own_browser"))
            stack.enter_context(patch.object(worker, "login_if_needed", return_value=authenticated_page))
            stack.enter_context(patch.object(worker, "process_one", side_effect=fake_process))
            stack.enter_context(patch.object(worker, "write_job_checkpoint"))
            progress = stack.enter_context(patch.object(worker, "write_progress"))
            finish = stack.enter_context(patch.object(worker, "finish_batch_result", return_value=4 if no_fallback else 0))
            stack.enter_context(patch.object(worker, "emit_account_event", side_effect=lambda event, **data: events.append((event, data))))
            stack.enter_context(patch.object(worker, "sync_playwright", return_value=PlaywrightScope(fake_playwright)))
            stack.enter_context(patch.object(worker, "print"))
            stack.enter_context(patch.object(worker, "sleep"))
            self.assertEqual(worker.main(), 4 if no_fallback else 0)

        initial_page = first_page if worker.__name__ == "run_chatgpt_batch_books34" else authenticated_page
        if no_fallback:
            self.assertEqual(process_calls, [(initial_page, "01_101.jpg")])
            progress.assert_not_called()
            result = finish.call_args.args[0]
            self.assertTrue(result["waiting_quota"])
            self.assertEqual(result["waiting_image"], "01_101.jpg")
            self.assertEqual(result["failure_count"], 0)
            self.assertEqual(result["completed_count"], 0)
            self.assertEqual(events[0][1]["quota_kind"], "gemini" if gemini else "upload")
            self.assertEqual(events[0][1]["evidence"], quota_notice)
            self.assertFalse(any(event[0] == "account_image_created" for event in events))
            self.assertTrue(first_context.closed)
            return
        self.assertEqual(
            [(page, name) for page, name in process_calls],
            [(initial_page, "01_101.jpg"), (second_page, "01_101.jpg"), (second_page, "02_102.jpg")],
        )
        created = [event for event in events if event[0] == "account_image_created"]
        open_account.assert_called_once_with(fake_playwright, accounts[-1])
        expected = ["account_quota_exhausted", "account_switched"]
        if limited_backup:
            expected.insert(1, "account_skipped")
            self.assertEqual(events[1][1]["account_id"], "waiting")
        self.assertEqual([event[0] for event in events[:len(expected)]], expected)
        self.assertEqual([event[1]["image"] for event in created],
                         ["02_102.jpg"] if fail_first_image else ["01_101.jpg", "02_102.jpg"])
        self.assertTrue(all(event[1]["account_id"] == "two" for event in created))
        self.assertEqual(events[0][1]["evidence"], quota_notice)
        if upload_quota:
            self.assertEqual(events[0][1]["quota_kind"], "gemini" if gemini else "upload")
            self.assertEqual(events[0][1]["detected_at"], 1234)
        self.assertTrue(first_context.closed)


if __name__ == "__main__":
    unittest.main()
