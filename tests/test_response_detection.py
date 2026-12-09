"""Real DOM regressions for response completion; no account or network required."""
import importlib.util
import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from html import escape
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


def current_chatgpt_unit(role, text, turn=0):
    """Sanitized structure captured from the affected ChatGPT conversation."""
    message_index = 0 if role == "user" else 1
    key = f"fallback-turn-{turn}:{message_index}:{role}"
    return f"""
        <div data-content-search-unit-key="{key}" data-chatgpt-search-unit-key="{key}">
            <div class="group flex min-w-0 flex-col" data-chatgpt-selection-message-id="fixture-{turn}-{role}">
                <div data-markdown-text-style="{role}-message" class="MarkdownRoot-rZKhxa" dir="auto">
                    <p class="Paragraph-kKnbIo" data-markdown-han-text="true" dir="auto">{escape(text)}</p>
                </div>
            </div>
        </div>
    """


class ResponseDetectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright

            manager = sync_playwright()
            if manager is None or not hasattr(manager, "start"):
                raise ImportError("Playwright is not available or mocked")
        except (ImportError, AttributeError):
            raise unittest.SkipTest("Playwright is required for browser response tests")

        spec = importlib.util.spec_from_file_location(
            "response_worker", PROJECT_ROOT / "run_chatgpt_batch.py"
        )
        cls.worker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.worker)
        cls.playwright = manager.start()
        try:
            options = {"headless": True}
            if os.environ.get("BATCH_TEST_BROWSER"):
                options["executable_path"] = os.environ["BATCH_TEST_BROWSER"]
            cls.browser = cls.playwright.chromium.launch(**options)
        except Exception:
            cls.playwright.stop()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)

    def test_unusual_activity_stops_both_workers_before_send_and_during_wait(self):
        import run_chatgpt_batch_books34 as books
        from worker_control import WorkerStopRequested
        warning = "Our systems have detected unusual activity coming from your system. Please try again later."
        for markup in (
            f'<div>{warning}</div>',
            '<div>Our systems have detected <span>unusual activity</span> coming from your system. Please try again later.</div>',
            f'<div><span>{warning}</span><div><button>Retry</button></div></div>',
            '<div role="alert">Đã phát hiện hoạt động bất thường.</div>',
            '<div role="alert">Đã phát hiện thấy hoạt động bất thường.</div>',
            '<div>Đã phát hiện <strong>thấy hoạt động bất thường</strong>.</div>',
        ):
            self.page.set_content(f'<main>{markup}<textarea></textarea></main>')
            for worker in (self.worker, books):
                with self.subTest(worker=worker.__name__, markup=markup), patch.object(
                    worker, "SERVICE", "chatgpt"
                ), patch.object(worker, "click_send_button") as click:
                    with self.assertRaises(WorkerStopRequested):
                        worker.send_prompt(self.page, worker.PROMPT_CHEP_LAI)
                    with self.assertRaises(WorkerStopRequested):
                        worker.wait_response_after_send(self.page, timeout_start=1)
                    click.assert_not_called()

    def test_plain_warning_interrupts_empty_response_and_image_waits(self):
        import run_chatgpt_batch_books34 as books
        from worker_control import WorkerStopRequested
        self.page.set_content('<main>' + current_chatgpt_unit("user", "chép lại nguyên văn") + '</main>')
        before = self.worker.get_assistant_response_signature(self.page)
        self.assertEqual(before["count"], 0)
        self.page.locator("main").evaluate("""main => {
            const error = document.createElement('div');
            error.textContent = 'Our systems have detected unusual activity coming from your system. Please try again later.';
            main.append(error);
        }""")
        for worker in (self.worker, books):
            with self.subTest(worker=worker.__name__), patch.object(worker, "SERVICE", "chatgpt"):
                log = io.StringIO()
                with redirect_stdout(log), self.assertRaises(WorkerStopRequested):
                    worker.wait_assistant_response_stable(self.page, before, timeout=1)
                self.assertIn("hoạt động bất thường", log.getvalue())
                self.assertNotIn("Chờ phản hồi mới", log.getvalue())
                with self.assertRaises(WorkerStopRequested):
                    worker.wait_image_generation_finished_or_image_ready(self.page, set(), timeout=1)

    def test_unusual_activity_quoted_or_hidden_is_ignored(self):
        self.page.set_content('''
            <div role="alert" hidden>Unusual activity detected</div>
            <div class="markdown">Unusual activity detected</div><button>Retry</button>
            <div role="alert">Something went wrong<button>Retry</button></div>
        ''' + current_chatgpt_unit("user", "Our systems have detected unusual activity")
            + current_chatgpt_unit("assistant", "Unusual activity detected"))
        self.worker.stop_on_unusual_activity(self.page)

    def assert_response(self, text):
        signature = self.worker.get_assistant_response_signature(self.page)
        self.assertEqual(signature["count"], 1, signature)
        self.assertEqual(signature["last_len"], len(text), signature)
        self.assertEqual(signature["last_tail"], text, signature)
        return signature

    def test_new_quota_toast_is_detected_without_a_new_assistant_response(self):
        self.page.set_content('<main>' + current_chatgpt_unit("assistant", "Bản dịch đã xong") + '</main>')
        before = self.worker.get_assistant_response_signature(self.page)
        notice = "You've hit the Plus plan limit for image generation requests."
        reset = "You can create more images when the limit resets in 3 hours."
        self.page.evaluate(
            """([notice, reset]) => {
                const toast = document.createElement('div');
                toast.setAttribute('data-sonner-toast', '');
                toast.setAttribute('role', 'status');
                toast.textContent = notice + ' ' + reset;
                document.body.append(toast);
            }""", [notice, reset],
        )
        self.assertFalse(self.worker.has_new_assistant_response(self.page, before))
        self.assertEqual(self.worker.get_generation_quota_evidence(self.page, before), notice + " " + reset)

    def test_existing_quota_notice_and_prompt_do_not_trigger_quota(self):
        notice = "Bạn đã hết hạn mức tạo ảnh."
        self.page.set_content('<div role="alert">' + notice + '</div>')
        before = self.worker.get_assistant_response_signature(self.page)
        self.page.locator("body").evaluate(
            "(node, text) => node.insertAdjacentHTML('beforeend', text)",
            current_chatgpt_unit("user", notice) + current_chatgpt_unit("assistant", "Phản hồi khác"),
        )
        self.assertIsNone(self.worker.get_generation_quota_evidence(self.page, before))

    def test_heading_only_search_turn_with_unlabelled_response_is_detected_once(self):
        turn = """
            <div data-content-search-turn-key="fallback-turn-0">
                <h4 class="sr-only" data-conversation-role="user">You said:</h4>
                <div data-content-search-unit-key="fallback-turn-0:0:user">chép lại nguyên văn</div>
                <h4 class="sr-only" data-conversation-role="assistant">ChatGPT said:</h4>
                <div style="display:contents">
                    <h2 style="display:contents">第 一 编</h2>
                    <h3>小试题引出的大定理</h3>
                </div>
                <button data-testid="assistant-copy-button">Copy</button>
            </div>
        """
        self.page.set_content('<main id="turns"></main>')
        before = self.worker.get_assistant_response_signature(self.page)
        self.page.locator("#turns").evaluate(
            "(node, html) => node.innerHTML = html", turn,
        )
        self.assertTrue(self.worker.has_new_assistant_response(self.page, before))
        transcribed = self.assert_response("第 一 编 小试题引出的大定理")
        self.assertFalse(self.worker.has_new_assistant_response(self.page, transcribed))
        self.page.locator("#turns").evaluate(
            "(node, html) => node.insertAdjacentHTML('beforeend', html)",
            turn.replace("turn-0", "turn-1"),
        )
        repeated = self.worker.get_assistant_response_signature(self.page)
        self.assertEqual(repeated["count"], 2, repeated)
        self.assertTrue(self.worker.has_new_assistant_response(self.page, transcribed))

    def test_plan_usage_notice_in_plain_reply_after_image_request(self):
        import run_chatgpt_batch_books34 as isolated
        notice = ("There’s not enough usage available on your plan to create images right now, "
                  "but more will be available after 9:28 PM.")
        for module in (self.worker, isolated):
            with self.subTest(worker=module.__name__):
                old = current_chatgpt_unit("assistant", "Bản dịch")
                self.page.set_content(old)
                before = module.get_assistant_response_signature(self.page)
                self.page.set_content(old + current_chatgpt_unit("user", "tạo ảnh con mèo", turn=1) + f"""
                    <div data-chatgpt-search-unit-key="fallback-turn-1:1:assistant">
                        <p>{notice}<br>Do you want to try something else?</p>
                        <button aria-label="Copy">Copy</button>
                    </div>
                """)
                evidence = module.get_generation_quota_evidence(self.page, before)
                self.assertEqual(evidence, notice + " Do you want to try something else?")
                after = module.get_assistant_response_signature(self.page)
                self.assertIsNone(module.get_generation_quota_evidence(self.page, after))
                self.assertIsNone(module.find_image_quota_marker(notice.replace("create images", "upload files")))

    def test_vietnamese_plan_notice_in_the_current_reply(self):
        import run_chatgpt_batch_books34 as isolated
        from desktop.quota_limits import reset_timestamp
        from datetime import datetime

        observed = datetime.fromisoformat("2026-12-08T16:00:00+07:00").timestamp()
        expected = datetime.fromisoformat("2026-12-08T21:28:00+07:00").timestamp()
        for module in (self.worker, isolated):
            for notice in (
                "Gói của bạn hiện không đủ lượt sử dụng để tạo hình ảnh, nhưng sẽ có thêm lượt sau 9:28 tối.",
                "Hiện không có đủ mức sử dụng khả dụng trên gói của bạn để tạo ảnh. Hãy thử lại lúc 21:28.",
                "Bạn không còn đủ hạn mức để tạo ảnh ngay bây giờ. Bạn sẽ có thêm lượt vào lúc 9:28 CH.",
            ):
                with self.subTest(worker=module.__name__, notice=notice):
                    self.page.set_content(current_chatgpt_unit("user", notice))
                    before = module.get_assistant_response_signature(self.page)
                    self.assertIsNone(module.get_generation_quota_evidence(self.page, before))
                    self.page.set_content(current_chatgpt_unit("assistant", notice))
                    evidence = module.get_generation_quota_evidence(self.page, before)
                    self.assertEqual(evidence, notice)
                    self.assertEqual(reset_timestamp(evidence, observed), expected)

    def test_quota_outside_assistant_turn_is_detected_only_when_new(self):
        import run_chatgpt_batch_books34 as isolated
        notice = "You've reached your limit for creating images. Try again in 2 hours."
        for module in (self.worker, isolated):
            with self.subTest(worker=module.__name__):
                self.page.set_content("""
                    <main><article data-turn="assistant">Bản dịch</article></main>
                    <div role="alert">You've hit the image generation limit. Try again in 9 hours.</div>
                """)
                before = module.get_assistant_response_signature(self.page)
                self.page.locator("main").evaluate("""el => el.insertAdjacentHTML('beforeend',
                    '<article data-turn="user"><div role="alert">Image generation limit</div></article>' +
                    '<div role="status">Upload complete</div>')""")
                self.assertIsNone(module.get_generation_quota_evidence(self.page, before))
                self.page.locator("main").evaluate("""(el, text) => {
                    const dialog = document.createElement('div');
                    dialog.setAttribute('role', 'dialog');
                    dialog.textContent = text;
                    el.append(dialog);
                }""", notice)
                self.assertEqual(module.get_generation_quota_evidence(self.page, before), notice)
                self.page.locator("main").evaluate("""el => el.insertAdjacentHTML('beforeend',
                    '<article data-turn="assistant">Try again later.</article>')""")
                self.assertEqual(module.get_generation_quota_evidence(self.page, before), notice)

    def test_quota_toast_while_prompt_stays_in_editor(self):
        import run_chatgpt_batch_books34 as isolated
        for module in (self.worker, isolated):
            with self.subTest(worker=module.__name__):
                self.page.set_content("""
                    <article data-turn="assistant">Bản dịch</article>
                    <form onsubmit="event.preventDefault(); document.getElementById('notice').hidden=false">
                        <div id="prompt-textarea" contenteditable="true"></div>
                        <button data-testid="send-button">Send</button>
                    </form>
                    <div id="notice" role="alert" hidden>Bạn đã đạt giới hạn tạo hình ảnh. Thử lại sau 20 phút.</div>
                """)
                with patch.object(module, 'sleep'), patch.object(module, 'wait_if_cloudflare'), \
                     patch.object(module, 'is_generating', return_value=False), \
                     self.assertRaises(module.QuotaExhaustedError) as error:
                    module.try_create_image(self.page, [])
                self.assertIn("20 phút", error.exception.evidence)

    def test_quota_notice_keeps_reset_paragraph_from_new_response_only(self):
        old = current_chatgpt_unit("assistant", "Earlier response", turn=0)
        self.page.set_content(old)
        before = self.worker.get_assistant_response_signature(self.page)
        notice = "You've hit the Business plan limit for image generations requests."
        reset = "You can create more images when the limit resets in 5 hours."
        self.page.set_content(
            old + current_chatgpt_unit("user", "Generate an image", turn=1)
            + current_chatgpt_unit("assistant", notice, turn=1)
            + current_chatgpt_unit("assistant", reset, turn=2)
        )
        self.assertEqual(
            self.worker.get_generation_quota_evidence(self.page, before),
            notice + "\n" + reset,
        )

    def test_current_chatgpt_user_unit_and_heading_are_not_a_response(self):
        self.page.set_content(f"""
            <main><div data-content-search-turn-key="fallback-turn-0">
                <h4 class="sr-only">You said:</h4>
                {current_chatgpt_unit("user", "chép lại nguyên văn")}
                <h4 class="sr-only" data-conversation-role="assistant">ChatGPT said:</h4>
            </div></main>
        """)
        signature = self.worker.get_assistant_response_signature(self.page)
        self.assertEqual(signature["count"], 0, signature)
        self.assertEqual(signature["last_len"], 0, signature)

    def test_transcription_confirmation_requires_a_new_turn_when_editor_clears(self):
        from types import SimpleNamespace

        prompt = self.worker.PROMPT_CHEP_LAI
        old_turn = current_chatgpt_unit("user", prompt)
        self.page.set_content(f'<main>{old_turn}</main><form><textarea>{prompt}</textarea></form>')
        before = (
            self.worker.count_submitted_prompt(self.page, prompt),
            self.worker.get_assistant_response_signature(self.page),
        )
        self.assertEqual(before[0], 1)
        self.page.locator("textarea").fill("")
        self.page.locator("main").evaluate(
            "(node, markup) => node.insertAdjacentHTML('beforeend', markup)",
            '<div hidden>' + current_chatgpt_unit("user", prompt, turn=1) + '</div>',
        )

        clock = SimpleNamespace(now=0)

        def advance(seconds):
            clock.now += seconds

        with patch.object(self.worker, "time", SimpleNamespace(time=lambda: clock.now)), \
             patch.object(self.worker, "sleep", side_effect=advance):
            self.assertFalse(self.worker.verify_prompt_sent(
                self.page, prompt, timeout=2, transcription_before=before,
            ))
            self.page.locator("main > div[hidden]").evaluate("node => node.hidden = false")
            self.assertTrue(self.worker.verify_prompt_sent(
                self.page, prompt, timeout=2, transcription_before=before,
            ))

    def test_heading_only_transcription_advances_to_translation(self):
        import run_chatgpt_batch_books34 as isolated
        from types import SimpleNamespace

        for worker in (self.worker, isolated):
            with self.subTest(worker=worker.__name__):
                self.page.set_content("""
                    <main id="turns"></main>
                    <form><div id="prompt-textarea" contenteditable="true"></div>
                        <button data-testid="send-button">Send</button>
                    </form>
                    <script>
                        window.prompts = [];
                        document.querySelector('form').onsubmit = event => {
                            event.preventDefault();
                            const box = document.querySelector('#prompt-textarea');
                            window.prompts.push(box.textContent);
                            box.textContent = '';
                            const answer = window.prompts.length === 1
                                ? '<h2>第 一 编</h2><h3><strong>小试题引出的大定理</strong></h3>'
                                : '<p>Phần thứ nhất</p>';
                            document.querySelector('#turns').insertAdjacentHTML('beforeend',
                                '<div style="display:contents" data-chatgpt-search-unit-key="turn:1:assistant">' +
                                '<div style="display:contents" data-markdown-text-style="assistant-message">' +
                                answer + '<button aria-label="Copy">Copy</button></div></div>');
                        };
                    </script>
                """)
                from test_image_results import image_url
                self.page.locator("form").evaluate("""(form, src) => {
                    const img = new Image(); img.src = src; form.prepend(img); return img.decode();
                }""", image_url())
                clock = SimpleNamespace(now=100)
                clock.time = lambda: clock.now
                clock.monotonic = clock.time

                def advance(seconds):
                    clock.now += seconds
                    if clock.now > 150:
                        self.fail("The worker stalled on a rendered heading")

                with patch.object(worker, "time", clock), patch.object(worker, "sleep", side_effect=advance), \
                     patch.object(worker, "wait_if_cloudflare"):
                    self.assertTrue(worker.run_dich_step(self.page))
                self.assertEqual(self.page.evaluate("window.prompts"), [worker.PROMPT_CHEP_LAI, worker.PROMPT_DICH])
                snapshot = worker.get_assistant_response_snapshot(self.page)
                self.assertEqual(snapshot["assistant"], ["第 一 编 小试题引出的大定理", "Phần thứ nhất"])

    def test_shared_turn_headings_exclude_user_controls_and_hidden_content(self):
        self.page.set_content("""
            <main><div data-chatgpt-search-turn-key="turn-0">
                <div data-markdown-text-style="user-message"><h2>chép lại nguyên văn</h2></div>
                <h4 class="sr-only" data-conversation-role="assistant">ChatGPT said:</h4>
                <div data-chatgpt-selection-message-id="answer">
                    <div style="display:none"><h2>Hidden</h2></div>
                    <button data-testid="user-feedback">Feedback</button>
                </div>
            </div></main>
        """)
        before = self.worker.get_assistant_response_signature(self.page)
        self.assertEqual(before["count"], 0)
        self.page.locator('[data-chatgpt-selection-message-id]').evaluate(
            "el => el.insertAdjacentHTML('afterbegin', '<h2>第 一 编</h2><h3>小试题引出的大定理</h3>')"
        )
        self.assert_response("第 一 编 小试题引出的大定理")

    def test_current_chatgpt_transcription_and_follow_up_translation(self):
        self.page.set_content(f"""
            <main><div id="turns"><div id="first-turn" data-content-search-turn-key="fallback-turn-0">
                {current_chatgpt_unit("user", "chép lại nguyên văn")}
            </div></div></main>
        """)
        before = self.worker.get_assistant_response_signature(self.page)
        self.page.locator("#first-turn").evaluate(
            "(node, markup) => node.insertAdjacentHTML('beforeend', markup)",
            current_chatgpt_unit("assistant", "函数迭代与函数方程"),
        )
        self.assertTrue(self.worker.has_new_assistant_response(self.page, before))
        transcribed = self.assert_response("函数迭代与函数方程")
        self.page.locator("#turns").evaluate(
            "(node, markup) => node.insertAdjacentHTML('beforeend', markup)",
            '<div data-content-search-turn-key="fallback-turn-1">'
            + current_chatgpt_unit("user", "Dịch sang tiếng Việt", turn=1)
            + current_chatgpt_unit("assistant", "Phép lặp hàm và phương trình hàm", turn=1)
            + '</div>',
        )
        self.assertTrue(self.worker.has_new_assistant_response(self.page, transcribed))
        translated = self.worker.get_assistant_response_signature(self.page)
        self.assertEqual(translated["count"], 2, translated)
        self.assertEqual(translated["last_tail"], "Phép lặp hàm và phương trình hàm", translated)
        self.assertFalse(self.worker.has_new_assistant_response(self.page, translated))

    def test_current_chatgpt_quota_guard_uses_new_assistant_unit_only(self):
        quota = "You've hit the image generation limit."
        self.page.set_content(
            '<main><div id="turns"><div data-content-search-turn-key="fallback-turn-0">'
            + current_chatgpt_unit("user", "Tạo ảnh")
            + current_chatgpt_unit("assistant", quota)
            + '</div></div></main>'
        )
        before = self.worker.get_assistant_response_signature(self.page)
        self.page.locator("#turns").evaluate(
            "(node, markup) => node.insertAdjacentHTML('beforeend', markup)",
            '<div data-content-search-turn-key="fallback-turn-1">'
            + current_chatgpt_unit("user", quota, turn=1)
            + current_chatgpt_unit("assistant", "升级版", turn=1)
            + '</div>',
        )
        self.assertTrue(self.worker.has_new_assistant_response(self.page, before))
        self.assertIsNone(self.worker.get_generation_quota_evidence(self.page, before))
        before = self.worker.get_assistant_response_signature(self.page)
        self.page.locator("#turns").evaluate(
            "(node, markup) => node.insertAdjacentHTML('beforeend', markup)",
            '<div data-content-search-turn-key="fallback-turn-2">'
            + current_chatgpt_unit("user", "Tạo ảnh", turn=2)
            + current_chatgpt_unit("assistant", quota, turn=2)
            + '</div>',
        )
        self.assertEqual(self.worker.get_generation_quota_evidence(self.page, before), quota)

    def test_evaluation_failure_is_retained_in_signature(self):
        class BrokenPage:
            def evaluate(self, script, arg=None):
                raise RuntimeError("response read failed")

        signature = self.worker.get_assistant_response_signature(BrokenPage())
        self.assertEqual(signature["count"], 0, signature)
        self.assertEqual(signature["last_len"], 0, signature)
        self.assertEqual(signature["last_tail"], "", signature)
        self.assertIn("response read failed", signature.get("error", ""), signature)

    def test_wait_logs_signature_counts_and_evaluation_failure(self):
        class BrokenPage:
            url = "https://example.test/chat"

            def evaluate(self, script, arg=None):
                raise RuntimeError("response read failed")

        class Clock:
            now = 100

            def time(clock):
                return clock.now

            def sleep(clock, seconds):
                clock.now += seconds

        clock = Clock()
        before = {"count": 2, "last_len": 21, "last_tail": "private baseline text"}
        output = io.StringIO()
        with patch.object(self.worker, "time", clock), patch.object(
            self.worker, "sleep", clock.sleep
        ), patch.object(self.worker, "wait_if_cloudflare"), patch.object(
            self.worker, "is_generating", return_value=False
        ), redirect_stdout(output):
            self.assertFalse(
                self.worker.wait_assistant_response_stable(
                    BrokenPage(), before, stable_seconds=3, timeout=3
                )
            )
        logs = output.getvalue()
        self.assertIn("before=2", logs)
        self.assertIn("current=0", logs)
        self.assertIn("response read failed", logs)
        self.assertNotIn("private baseline text", logs)

    def test_icon_only_assistant_controls_do_not_hide_completed_response(self):
        self.page.set_content("""
            <main><article data-testid="conversation-turn-2" data-turn="assistant">
                <div data-message-author-role="assistant">
                    <div class="markdown">函数迭代与函数方程</div>
                    <button data-testid="assistant-actions-menu" aria-label="More">
                        <svg width="16" height="16"><circle cx="8" cy="8" r="2"/></svg>
                    </button>
                </div>
            </article></main>
        """)
        self.assert_response("函数迭代与函数方程")

    def test_empty_matching_descendant_does_not_replace_message_text(self):
        self.page.set_content("""
            <main><div data-message-author-role="assistant">
                <div class="markdown">上海科技教育出版社</div>
                <div data-testid="assistant-loading-placeholder"></div>
            </div></main>
        """)
        self.assert_response("上海科技教育出版社")

    def test_empty_turn_does_not_disable_markdown_fallback(self):
        self.page.set_content("""
            <main>
                <article data-testid="conversation-turn-2"></article>
                <section><div class="markdown">升级版</div></section>
            </main>
        """)
        self.assert_response("升级版")

    def test_controls_only_wrapper_is_not_a_response(self):
        self.page.set_content("""
            <main><article data-turn="assistant" data-testid="conversation-turn-2">
                <div data-message-author-role="assistant">
                    <button data-testid="assistant-copy-button">Copy</button>
                    <div role="toolbar"><button>Read aloud</button></div>
                </div>
            </article></main>
        """)
        signature = self.worker.get_assistant_response_signature(self.page)
        self.assertEqual(signature["count"], 0, signature)
        self.assertEqual(signature["last_tail"], "", signature)

    def test_accessibility_heading_and_controls_do_not_complete_empty_turn(self):
        self.page.set_content("""
            <main><article data-turn="assistant" data-testid="conversation-turn-2">
                <h6 class="sr-only">ChatGPT said:</h6>
                <div data-message-author-role="assistant"></div>
                <button data-testid="assistant-copy-button">Copy</button>
            </article></main>
        """)
        signature = self.worker.get_assistant_response_signature(self.page)
        self.assertEqual(signature["count"], 0, signature)
        self.assertEqual(signature["last_len"], 0, signature)
        self.assertEqual(signature["last_tail"], "", signature)

    def test_hidden_text_and_button_labels_are_excluded(self):
        self.page.set_content("""
            <main><div data-message-author-role="assistant">
                数学奥林匹克
                <button data-testid="assistant-copy-button">Copy</button>
                <span style="display:none">Unfinished old answer</span>
                <div data-testid="assistant-placeholder" style="visibility:hidden">Loading</div>
            </div></main>
        """)
        self.assert_response("数学奥林匹克")

    def test_data_turn_roles_exclude_user_and_composer(self):
        self.page.set_content("""
            <main>
                <article data-turn="user"><div class="markdown">chép lại nguyên văn</div></article>
                <article data-turn="assistant"><div class="markdown">数学奥林匹克</div></article>
                <form><div id="prompt-textarea" contenteditable="true">
                    <div class="message-content">Dịch sang tiếng Việt</div>
                </div></form>
            </main>
        """)
        self.assert_response("数学奥林匹克")

    def test_short_chinese_response_is_new_but_unchanged_history_is_not(self):
        self.page.set_content('<main><div id="turns"></div></main>')
        before = self.worker.get_assistant_response_signature(self.page)
        self.page.locator("#turns").evaluate("""node => {
            node.innerHTML = '<div data-message-author-role="assistant"><div class="markdown">升级版</div></div>';
        }""")
        self.assertTrue(self.worker.has_new_assistant_response(self.page, before))
        completed = self.assert_response("升级版")
        self.assertFalse(self.worker.has_new_assistant_response(self.page, completed))

    def test_user_only_turn_and_composer_are_not_a_response(self):
        self.page.set_content("""
            <main>
                <article data-turn="user"><div class="message-content">chép lại nguyên văn</div></article>
                <form><div id="prompt-textarea" contenteditable="true">
                    <div class="message-content">Dịch</div>
                </div></form>
            </main>
        """)
        signature = self.worker.get_assistant_response_signature(self.page)
        self.assertEqual(signature["count"], 0, signature)
        self.assertEqual(signature["last_len"], 0, signature)
        self.assertEqual(signature["last_tail"], "", signature)

    def test_gemini_nested_response_remains_one_response(self):
        self.page.set_content("""
            <main><model-response><message-content>
                <div class="markdown">Bản nâng cấp</div>
            </message-content></model-response></main>
        """)
        self.assert_response("Bản nâng cấp")

    def test_old_quota_warning_and_new_user_text_do_not_trigger_quota(self):
        self.page.set_content("""
            <main><div id="turns">
                <article data-turn="assistant"><div class="markdown">
                    You've hit the image generation limit.
                </div></article>
            </div></main>
        """)
        before = self.worker.get_assistant_response_signature(self.page)
        self.page.locator("#turns").evaluate("""node => {
            node.insertAdjacentHTML('beforeend',
                `<article data-turn="user"><div class="markdown">You've hit the image generation limit.</div></article>` +
                '<article data-turn="assistant"><div class="markdown">升级版</div></article>');
        }""")
        self.assertTrue(self.worker.has_new_assistant_response(self.page, before))
        self.assertIsNone(self.worker.get_generation_quota_evidence(self.page, before))

    def test_new_quota_warning_is_found_despite_assistant_controls(self):
        self.page.set_content('<main><div id="turns"></div></main>')
        before = self.worker.get_assistant_response_signature(self.page)
        self.page.locator("#turns").evaluate("""node => {
            node.innerHTML = '<article data-turn="assistant"><div data-message-author-role="assistant">' +
                `<div class="markdown">You've hit the image generation limit.</div>` +
                '<button data-testid="assistant-actions-menu" aria-label="More"><svg width="16" height="16"></svg></button>' +
                '</div></article>';
        }""")
        self.assertEqual(
            self.worker.get_generation_quota_evidence(self.page, before),
            "You've hit the image generation limit.",
        )

    def test_quota_tool_card_is_preserved_beside_markdown_follow_up(self):
        self.page.set_content('<main><div id="turns"></div></main>')
        before = self.worker.get_assistant_response_signature(self.page)
        self.page.locator("#turns").evaluate("""node => {
            node.innerHTML = '<article data-turn="assistant"><div data-message-author-role="assistant">' +
                `<div class="image-tool">You've hit the image generation limit.</div>` +
                '<div class="markdown">I can help with the text instead.</div>' +
                '</div></article>';
        }""")
        evidence = self.worker.get_generation_quota_evidence(self.page, before)
        self.assertIsNotNone(evidence)
        self.assertIn("You've hit the image generation limit.", evidence)

    def test_streaming_then_stable_text_completes_with_icon_controls(self):
        self.page.set_content('<main><div id="turns"></div></main>')
        before = self.worker.get_assistant_response_signature(self.page)
        self.page.locator("#turns").evaluate("""node => {
            node.innerHTML = '<article data-testid="conversation-turn-2" data-turn="assistant">' +
                '<div data-message-author-role="assistant"><div id="answer" class="markdown">数</div>' +
                '<button data-testid="assistant-actions-menu" aria-label="More"><svg width="16" height="16"></svg></button>' +
                '</div></article><button data-testid="stop-button">Stop generating</button>';
        }""")

        class Clock:
            now = 100

            def time(clock):
                return clock.now

            def sleep(clock, seconds):
                clock.now += seconds
                if clock.now >= 102:
                    self.page.locator("#answer").evaluate("node => node.textContent = '数学奥林匹克'")
                if clock.now >= 104:
                    self.page.evaluate("document.querySelector('[data-testid=\"stop-button\"]')?.remove()")

        clock = Clock()
        with patch.object(self.worker, "time", clock), patch.object(
            self.worker, "sleep", clock.sleep
        ), patch.object(self.worker, "wait_if_cloudflare"):
            self.assertTrue(
                self.worker.wait_assistant_response_stable(
                    self.page, before, stable_seconds=3, timeout=12
                )
            )
        self.assertGreaterEqual(clock.now, 107)
        self.assertLess(clock.now, 112)
        self.assert_response("数学奥林匹克")

    def test_rerender_gap_restarts_continuous_stability_window(self):
        self.page.set_content('<main><div id="turns"></div></main>')
        before = self.worker.get_assistant_response_signature(self.page)
        answer = '<div data-message-author-role="assistant"><div class="markdown">升级版</div></div>'
        self.page.locator("#turns").evaluate("(node, text) => node.innerHTML = text", answer)

        class Clock:
            now = 0

            def time(clock):
                return clock.now

            def sleep(clock, seconds):
                clock.now += seconds
                content = "" if 2 <= clock.now < 4 else answer
                self.page.locator("#turns").evaluate("(node, text) => node.innerHTML = text", content)

        clock = Clock()
        with patch.object(self.worker, "time", clock), patch.object(
            self.worker, "sleep", clock.sleep
        ), patch.object(self.worker, "wait_if_cloudflare"):
            self.assertTrue(
                self.worker.wait_assistant_response_stable(
                    self.page, before, stable_seconds=3, timeout=12
                )
            )
        self.assertGreaterEqual(clock.now, 7)
        self.assertLess(clock.now, 12)


if __name__ == "__main__":
    unittest.main()
