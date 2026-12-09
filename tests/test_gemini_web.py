"""Offline Gemini Web regressions, all page requests intercepted."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image
from playwright.sync_api import sync_playwright
import gemini_web as g
import run_chatgpt_batch as worker
from test_image_results import image_url, image_bytes


class GeminiWebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = cls.pw.chromium.launch(headless=True, executable_path=os.getenv("BATCH_TEST_BROWSER"))
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "1_001.png"
        self.source.write_bytes(image_bytes())
        self.dest = self.root / "00001_00001VN.png"
        self.html = """
        <style>model-response,user-query,.ql-editor{display:block;min-height:30px}</style>
        <input-area-v2><div class="ql-editor" contenteditable="true"></div>
        <input type="file" accept=".txt"><input id="photo" type="file" accept="image/*,video/*">
        <button data-test-id="bard-mode-menu-button" id="mode" onclick="options.hidden=false">Hydrogen</button>
        <div id="options" role="menu" hidden><button onclick="mode.textContent='Neon';options.hidden=true">Neon</button></div>
        <button aria-label="Uploads and tools" onclick="art.hidden=false">+</button>
        <button id="art" hidden onclick="this.innerText='Deselect Images'">Create images</button>
        <button aria-label="Gửi tin nhắn" id="send">Send</button></input-area-v2>
        <script>
        window.sent=[];
        photo.onchange=()=>{let im=new Image();im.src=URL.createObjectURL(photo.files[0]);photo.after(im)};
        send.onclick=()=>{
          let editor=document.querySelector('.ql-editor');
          sent.push(editor.innerText);editor.innerText='';
          let user=document.createElement('user-query');user.textContent=sent.at(-1);document.body.append(user);
          let reply=document.createElement('model-response');document.body.append(reply);
          reply.innerHTML=['Garden','Khu vườn','<button><img src="RESULT"></button><button aria-label="Download full size" onclick="location.href=\\'/file\\'">↓</button>'][sent.length-1];
        }
        </script>""".replace("RESULT", image_url(size=(210, 120)))
        self.data = image_bytes("JPEG", (840, 480))
        def route(r):
            if r.request.url == g.URL:
                r.fulfill(content_type="text/html; charset=utf-8", body=self.html)
            elif r.request.url == "https://gemini.google.com/file":
                r.fulfill(headers={"Content-Disposition": "attachment; filename=full.jpg"}, body=self.data)
            else:
                r.abort()
        self.page.route("**/*", route)
        self.page.goto(g.URL)

    def test_three_turns_full_resolution_normalized_and_recorded(self):
        submit = g.submit
        with patch.multiple(worker, SERVICE="gemini", DOWNLOAD_FOLDER=str(self.root),
                            CFG=dict(after_translation_seconds=0, after_transcription_seconds=0)), \
                patch.object(g, "submit", lambda *a, **kw: submit(*a, **dict(kw, stable=.05, timeout=5))), \
                patch.object(worker, "write_progress") as progress:
            worker.process_one(self.page, {self.source: 1}, self.source)
        self.assertEqual(self.page.locator("#mode").inner_text(), "Neon")
        self.assertTrue(self.page.locator("#art").is_hidden())
        self.assertEqual(self.page.evaluate("sent"), [worker.PROMPT_CHEP_LAI, worker.PROMPT_DICH, g.IMAGE_PROMPT])
        progress.assert_called_once_with(1, self.source.name, self.dest.name, "done", "OK")
        with Image.open(self.dest) as im:
            self.assertEqual((im.format, im.size), ("PNG", (840, 480)))

    def test_empty_login_tab_is_reused(self):
        with patch.object(self.page, "goto") as navigate:
            g.new_chat(self.page)
            navigate.assert_not_called()
        self.assertEqual(self.page.locator("#mode").inner_text(), "Neon")

    def test_second_image_opens_fresh_chat_using_gemini_control(self):
        second = self.root / "2_002.png"
        second.write_bytes(image_bytes())
        submit = g.submit
        with patch.multiple(worker, SERVICE="gemini", DOWNLOAD_FOLDER=str(self.root),
                            CFG=dict(after_translation_seconds=0, after_transcription_seconds=0)), \
                patch.object(g, "submit", lambda *a, **kw: submit(*a, **dict(kw, stable=.05, timeout=5))), \
                patch.object(worker, "write_progress") as progress, \
                patch.object(self.page, "goto", wraps=self.page.goto) as navigate:
            indices = {self.source: 1, second: 2}
            worker.process_one(self.page, indices, self.source)
            self.page.evaluate("""() => {
                history.replaceState({}, '', '/app/previous-chat');
                mode.hidden = true;
                const newChat = document.createElement('button');
                newChat.textContent = 'Cuộc trò chuyện mới';
                newChat.onclick = () => {
                    history.replaceState({}, '', '/app');
                    document.querySelectorAll('user-query, model-response, input-area-v2 img')
                        .forEach(node => node.remove());
                    photo.value = '';
                    sent.length = 0;
                    mode.textContent = 'Hydrogen';
                    mode.hidden = false;
                };
                document.body.append(newChat);
            }""")
            worker.process_one(self.page, indices, second)
        navigate.assert_not_called()
        self.assertEqual(self.page.locator("#mode").inner_text(), "Neon")
        self.assertEqual(self.page.evaluate("sent"), [worker.PROMPT_CHEP_LAI, worker.PROMPT_DICH, g.IMAGE_PROMPT])
        self.assertEqual([call.args[1] for call in progress.call_args_list], [self.source.name, second.name])
        self.assertTrue((self.root / "00002_00002VN.png").is_file())

    def test_transient_model_error_reopens_once_before_upload(self):
        with patch.object(g, "select_model", side_effect=[g.Error("context lost"), None]) as model, \
                patch.object(self.page, "goto", wraps=self.page.goto) as navigate:
            g.new_chat(self.page)
            navigate.assert_called_once()
            self.assertEqual(model.call_count, 2)
        self.assertEqual(self.page.evaluate("sent"), [])

    def test_persistent_model_error_reports_stage_and_stops(self):
        with patch.object(g, "select_model", side_effect=g.Error("menu timeout")) as model:
            with self.assertRaisesRegex(g.Paused, "Chọn mô hình Neon.*menu timeout"):
                g.new_chat(self.page)
            self.assertEqual(model.call_count, 2)
        self.assertEqual(self.page.evaluate("sent"), [])

    def test_usage_probe_distinguishes_current_and_weekly_and_closes_tab(self):
        usage = "Mức sử dụng hiện tại Đã sử dụng 95% Đặt lại lúc 17:24 Hạn mức hằng tuần Đã sử dụng 10%"
        self.assertIsNone(g.usage_evidence(usage))
        self.assertIn("17:24", g.usage_evidence(usage.replace("95%", "100%")))
        self.assertNotIn("17:24", g.usage_evidence(usage.replace("10%", "100%")))
        self.assertIsNone(g.usage_evidence("100% used"))
        self.assertIsNotNone(g.usage_evidence("Current usage 100% used Resets at 6:00 PM"))
        context = self.browser.new_context()
        self.addCleanup(context.close)
        page = context.new_page()
        page.route(g.URL, lambda route: route.fulfill(content_type="text/html", body=self.html))
        page.goto(g.URL)
        page.evaluate("history.pushState({}, '', '/u/2/app/abc')")
        page.context.route("https://gemini.google.com/u/2/usage", lambda route: route.fulfill(
            content_type="text/html; charset=utf-8", body=usage.replace("95%", "100%")))
        with self.assertRaises(g.QuotaExhausted):
            g.check_usage(page, "Kiểm tra")
        self.assertEqual(page.context.pages, [page])
        self.assertTrue(page.url.endswith("/u/2/app/abc"))

    def test_only_confirmed_alerts_rotate(self):
        self.page.evaluate("document.body.insertAdjacentHTML('beforeend', '<div role=alert></div>')")
        self.page.locator("[role=alert]").evaluate("(el)=>el.textContent='Bạn đã đạt 95% hạn mức'")
        g.guard(self.page, "Dịch")
        for notice in ("You’ve reached your daily limit", "Bạn đã đạt đến hạn mức sử dụng"):
            self.page.locator("[role=alert]").evaluate("(el,t)=>el.textContent=t", notice)
            with self.assertRaises(g.QuotaExhausted):
                g.guard(self.page, "Dịch")
        for notice in ("Too many requests", "Verify you are human. You have reached your limit"):
            self.page.locator("[role=alert]").evaluate("(el,t)=>el.textContent=t", notice)
            with self.assertRaises(g.Paused) as error:
                g.guard(self.page, "Dịch")
            self.assertNotIsInstance(error.exception, g.QuotaExhausted)

    def test_quota_does_not_send(self):
        self.page.evaluate("""document.body.insertAdjacentHTML('beforeend','<div role=alert>Đã hết lượt tạo ảnh</div>')""")
        with self.assertRaisesRegex(g.Paused, "hết lượt"):
            g.submit(self.page, "Test", "Dịch")
        self.assertEqual(self.page.evaluate("sent"), [])

    def test_missing_neon_never_uses_another_model(self):
        self.page.locator("#options button").evaluate("el => el.textContent='Hydrogen'")
        with self.assertRaisesRegex(g.Paused, "Neon"):
            g.select_model(self.page)
        self.assertEqual(self.page.evaluate("sent"), [])

    def test_batch_pause_resume_and_skip_completed(self):
        for i in (2, 3):
            (self.root / f"{i}_001.png").write_bytes(image_bytes())
        output = self.root / "output"
        context = MagicMock(pages=[self.page])
        submit = g.submit
        def quick_submit(*args, **kwargs):
            return submit(*args, **dict(kwargs, stable=.05, timeout=8))
        with patch.multiple(worker, IMAGE_FOLDER=str(self.root), DOWNLOAD_FOLDER=str(output),
                            PROFILE_DIR=str(self.root / "profile"), SERVICE="gemini",
                            RUN_MODE="main", BATCH_SIZE=2, START_FROM="",
                            PROGRESS_FILE=str(output / "progress.csv"),
                            CFG=dict(after_translation_seconds=0, after_transcription_seconds=0,
                                     between_images_seconds=0),
                            sync_playwright=MagicMock(), launch_persistent_context=MagicMock(return_value=context),
                            minimize_own_browser=MagicMock(), login_if_needed=lambda page: page,
                            emit_batch_result=MagicMock()), patch.object(g, "submit", quick_submit):
            with patch.object(g, "submit", side_effect=g.Paused("hết lượt")):
                self.assertEqual(worker.main(), 5)
                self.assertEqual(worker.read_latest_status(), {})
                self.assertEqual(worker.emit_batch_result.call_args.args[0]["job"]["waiting_image"], "1_001.png")
            for count in (2, 3, 3):
                self.assertEqual(worker.main(), 0)
                self.assertEqual(len(list(output.glob("*VN.png"))), count)
                self.assertEqual(len(worker.read_latest_status()), count)
            self.assertEqual(worker.launch_persistent_context.call_count, 3)

    def test_usage_during_upload_restarts_in_empty_chat_before_first_prompt(self):
        self.page.evaluate("""() => {
            const attach = photo.onchange;
            photo.onchange = () => {
                attach();
                history.pushState({}, '', '/usage');
            };
        }""")
        with patch.object(g, "upload", wraps=g.upload) as upload:
            g.prepare_image(self.page, self.source)
            self.assertEqual(upload.call_count, 2)
        self.assertEqual(self.page.evaluate("sent"), [])
        self.assertEqual(g.attachment_count(self.page), 1)
        self.assertEqual(self.page.locator("#mode").inner_text(), "Neon")

    def test_repeated_usage_during_upload_stops_before_first_prompt(self):
        def redirect(page, source):
            page.evaluate("history.pushState({}, '', '/usage')")

        with patch.object(g, "upload", side_effect=redirect) as upload:
            with self.assertRaisesRegex(g.Paused, "tiếp tục chuyển"):
                g.prepare_image(self.page, self.source)
            self.assertEqual(upload.call_count, 2)
        self.assertEqual(self.page.evaluate("sent"), [])

    def test_usage_redirect_recovers_same_image_turn_without_resending(self):
        chat = g.URL + "/book-page-3"
        result = image_url(size=(400, 300))
        self.page.evaluate("""url => {
            history.replaceState({}, '', url);
            send.onclick = () => {
                sessionStorage.setItem('sends', Number(sessionStorage.getItem('sends')) + 1);
                history.pushState({}, '', '/usage');
            };
        }""", chat)
        self.page.route(chat, lambda route: route.fulfill(
            content_type="text/html", body=f'<user-query>Test</user-query><model-response><img src="{result}"></model-response>'))
        self.assertEqual(g.submit(self.page, "Test", "Tạo ảnh", image=True, timeout=6, stable=.1), result)
        self.assertEqual(self.page.url, chat)
        self.assertEqual(self.page.evaluate("sessionStorage.getItem('sends')"), "1")

    def test_usage_during_guard_recovers_translation_without_resending(self):
        chat = g.URL + "/page14"
        prior = '<user-query>copy</user-query><model-response>Garden</model-response>'
        self.page.evaluate("""([url, prior]) => {
            history.replaceState({}, '', url);
            document.body.insertAdjacentHTML('beforeend', prior);
            send.onclick = () => sessionStorage.setItem('sends', Number(sessionStorage.getItem('sends')) + 1);
        }""", [chat, prior])
        self.page.route(chat, lambda route: route.fulfill(
            content_type="text/html; charset=utf-8",
            body=prior + f'<user-query>{worker.PROMPT_DICH}</user-query><model-response>Khu vườn</model-response>'))
        locator = self.page.locator
        redirected = False

        def redirect_during_alert_check(selector, **kwargs):
            nonlocal redirected
            if selector.startswith('[role=alert]') and not redirected and self.page.evaluate("sessionStorage.sends"):
                self.page.evaluate("history.pushState({}, '', '/usage')")
                redirected = True
            return locator(selector, **kwargs)

        with patch.object(self.page, "locator", side_effect=redirect_during_alert_check):
            result = g.submit(self.page, worker.PROMPT_DICH, "Dịch", timeout=6, stable=.1)
        self.assertTrue(redirected)
        self.assertEqual(result, "Khu vườn")
        self.assertEqual(self.page.evaluate("sessionStorage.sends"), "1")

    def test_repeated_usage_redirect_pauses_after_one_recovery(self):
        chat = g.URL + "/book-page-3"
        self.page.evaluate("""url => {
            history.replaceState({}, '', url);
            send.onclick = () => history.pushState({}, '', '/usage');
        }""", chat)
        self.page.route(chat, lambda route: route.fulfill(
            content_type="text/html", body="<script>history.pushState({}, '', '/usage')</script>"))
        with patch.object(self.page, "goto", wraps=self.page.goto) as navigate:
            with self.assertRaisesRegex(g.Paused, "trang hạn mức|cuộc trò chuyện"):
                g.submit(self.page, "Test", "Tạo ảnh", image=True, timeout=6, stable=.1)
            navigate.assert_called_once()

    def test_translation_click_works_when_enter_is_intercepted(self):
        self.page.evaluate("""() => {
            send.addEventListener('keydown', e => e.preventDefault());
            sent.push('copy');
            document.body.insertAdjacentHTML('beforeend',
                '<user-query>copy</user-query><model-response>Garden</model-response>');
        }""")
        result = g.submit(self.page, worker.PROMPT_DICH, "Dịch", timeout=5, stable=.1)
        self.assertEqual(result, "Khu vườn")
        self.assertEqual(self.page.evaluate("sent"), ["copy", worker.PROMPT_DICH])

    def test_missing_translation_turn_reopens_chat_without_another_click(self):
        chat = g.URL + "/page14"
        prior = '<user-query>copy</user-query><model-response>Garden</model-response>'
        self.page.evaluate("""([url, prior]) => {
            history.replaceState({}, '', url);
            document.body.insertAdjacentHTML('beforeend', prior);
            send.onclick = () => sessionStorage.setItem('sends', Number(sessionStorage.getItem('sends')) + 1);
        }""", [chat, prior])
        self.page.route(chat, lambda route: route.fulfill(
            content_type="text/html; charset=utf-8",
            body=prior + f'<user-query>{worker.PROMPT_DICH}</user-query><model-response>Khu vườn</model-response>'))
        with patch.object(g, "CONFIRM_SECONDS", .2):
            result = g.submit(self.page, worker.PROMPT_DICH, "Dịch", timeout=6, stable=.1)
        self.assertEqual(result, "Khu vườn")
        self.assertEqual(self.page.evaluate("sessionStorage.getItem('sends')"), "1")

    def test_first_send_recovers_new_chat_id_without_resending(self):
        chat = g.URL + "/page24"
        self.page.evaluate("""url => {
            send.onclick = () => {
                sessionStorage.setItem('sends', Number(sessionStorage.getItem('sends')) + 1);
                history.pushState({}, '', url);
            };
        }""", chat)
        self.page.route(chat, lambda route: route.fulfill(
            content_type="text/html; charset=utf-8",
            body='<user-query>Copy</user-query><model-response>Garden</model-response>'))
        with patch.object(g, "CONFIRM_SECONDS", .2):
            self.assertEqual(g.submit(self.page, "Copy", "Chép", timeout=6, stable=.1), "Garden")
        self.assertEqual(self.page.evaluate("sessionStorage.getItem('sends')"), "1")

    def test_desktop_keeps_first_tab_open_and_continue_only_observes(self):
        self.page.evaluate("() => {send.onclick=()=>sent.push('once')}")

        def resume(_):
            self.assertFalse(self.page.is_closed())
            self.page.evaluate("""document.body.insertAdjacentHTML('beforeend',
                '<user-query>Copy</user-query><model-response>Garden</model-response>')""")

        with patch.dict(os.environ, {g.STOP_FILE_ENV: str(self.root / "stop")}), \
                patch.object(g, "CONFIRM_SECONDS", .2), patch.object(g, "check_usage"), \
                patch.object(g, "wait_for_continue", side_effect=resume) as wait:
            self.assertEqual(g.submit(self.page, "Copy", "Chép", timeout=6, stable=.1), "Garden")
        wait.assert_called_once()
        self.assertEqual(self.page.evaluate("sent"), ["once"])

    def test_unconfirmed_submit_is_never_repeated(self):
        self.page.evaluate("() => {send.onclick=()=>sent.push('once')}")
        with self.assertRaisesRegex(g.Paused, "tránh gửi trùng"):
            g.submit(self.page, "Test", "Dịch", timeout=.6)
        self.assertEqual(self.page.evaluate("sent"), ["once"])

    def test_text_only_refusal_stops_after_one_request(self):
        self.page.evaluate("""() => { send.onclick = () => {
            sent.push('once')
            document.body.insertAdjacentHTML('beforeend',
                '<user-query>Test</user-query><model-response>Gemini đã nói<br>Yêu cầu của bạn nằm ngoài khả năng tôi được lập trình.</model-response>')
        }}""")
        with self.assertRaisesRegex(g.Paused, "từ chối"):
            g.submit(self.page, "Test", "Tạo ảnh", image=True, timeout=5, stable=.1)
        self.assertEqual(self.page.evaluate("sent"), ["once"])

    def test_thinking_heading_is_not_the_translation(self):
        self.page.evaluate("""() => {
            send.onclick=()=>{
                document.body.insertAdjacentHTML('beforeend','<user-query>Test</user-query><model-response>Thinking<br>Gemini đã nói</model-response>')
                setTimeout(()=>document.querySelector('model-response').innerHTML+='<br>Khu vườn nhỏ',1200)
            }
        }""")
        self.assertEqual(g.submit(self.page, "Test", "Dịch", timeout=6, stable=.1), "Khu vườn nhỏ")

    def test_old_image_excluded_and_late_result_used_without_retry(self):
        old, new = image_url(), image_url(size=(400, 300))
        self.page.evaluate("""([old, fresh]) => {
            document.body.insertAdjacentHTML('beforeend','<user-query><img src="'+old+'"></user-query><model-response>Old</model-response>')
            send.onclick=()=>{
                sent.push('once')
                document.body.insertAdjacentHTML('beforeend','<user-query>Test</user-query><model-response><img src="'+old+'"></model-response>')
                setTimeout(()=>document.querySelector('model-response:last-child img').src=fresh,800)
            }
        }""", [old, new])
        self.assertEqual(g.submit(self.page, "Test", "Tạo ảnh", image=True, timeout=6, stable=.1), new)
        self.assertEqual(self.page.evaluate("sent"), ["once"])

    def test_image_in_middle_response_of_latest_query_downloads_once(self):
        self.page.evaluate("""old => {
            document.body.insertAdjacentHTML('beforeend',
                '<div class="conversation-container"><user-query>Old</user-query><model-response><img src="'+old+'"></model-response></div>')
            sent.push('copy', 'translation')
            const submit = send.onclick
            send.onclick = () => {
                submit()
                const group = document.createElement('div')
                group.className = 'conversation-container'
                group.append(document.querySelector('body > user-query'), document.querySelector('body > model-response'))
                group.lastChild.insertAdjacentHTML('beforebegin','<model-response>Thinking</model-response>')
                group.insertAdjacentHTML('beforeend','<model-response>Done</model-response>')
                document.body.append(group)
            }
        }""", image_url())
        src = g.submit(self.page, "Test", "Tạo ảnh", image=True, timeout=6, stable=.1)
        worker.download_gemini_image(self.page, self.dest, src)
        self.assertEqual(self.page.evaluate("sent"), ["copy", "translation", "Test"])
        with Image.open(self.dest) as im:
            self.assertEqual(im.size, (840, 480))

    def test_extra_query_blocks_image_even_if_result_exists(self):
        self.page.evaluate("""() => {
            sent.push('copy', 'translation')
            const submit = send.onclick
            send.onclick = () => {
                submit()
                document.body.insertAdjacentHTML('beforeend','<user-query>Other</user-query>')
            }
        }""")
        with self.assertRaisesRegex(g.Paused, "ngoài dự kiến"):
            g.submit(self.page, "Test", "Tạo ảnh", image=True, timeout=6, stable=.1)
        self.assertEqual(self.page.evaluate("sent.length"), 3)

    def test_bad_fullsize_preserves_previous_file(self):
        self.data = b"<html>broken</html>"
        self.dest.write_bytes(b"previous")
        self.page.evaluate("sent.push('copy','translation');send.click()")
        src = self.page.locator("model-response img").get_attribute("src")
        with self.assertRaises(g.Paused):
            worker.download_gemini_image(self.page, self.dest, src)
        self.assertEqual(self.dest.read_bytes(), b"previous")
        self.assertEqual(set(self.root.iterdir()), {self.source, self.dest})
