"""Browser regressions for generated-image detection and saving; no live account needed.

Install requirements and Chromium first. BATCH_TEST_BROWSER can select an existing
Chrome/Chromium executable instead of the Playwright-managed browser.
"""
import base64
import csv
import importlib.util
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


def image_bytes(fmt="PNG", size=(320, 240)):
    output = BytesIO()
    Image.new("RGB", size, (20, 100, 180)).save(output, format=fmt)
    return output.getvalue()


def image_url(fmt="PNG", size=(320, 240)):
    return f"data:image/{fmt.lower()};base64," + base64.b64encode(image_bytes(fmt, size)).decode()


class ImageResultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
            pw_manager = sync_playwright()
            if pw_manager is None or not hasattr(pw_manager, "start"):
                raise ImportError("Playwright is not available or mocked")
        except (ImportError, AttributeError):
            raise unittest.SkipTest("Playwright is required for browser image tests")
        spec = importlib.util.spec_from_file_location("image_worker", PROJECT_ROOT / "run_chatgpt_batch.py")
        cls.worker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.worker)
        cls.playwright = pw_manager.start()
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
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(self.page.close)
        self.destination = Path(self.directory.name) / "Ảnh tiếng Việt có dấu" / "00026_00039VN.png"

    def show(self, html):
        self.page.set_content(html)
        self.page.wait_for_function("Array.from(document.images).every(img => img.complete)")

    def assert_saved_png(self, size=(320, 240)):
        self.assertTrue(self.worker.is_valid_image_file(self.destination))
        with Image.open(self.destination) as saved:
            self.assertEqual(saved.format, "PNG")
            self.assertEqual(saved.size, size)
        self.assertFalse(Path(str(self.destination) + ".part").exists())

    def test_chatgpt_image_tool_sibling_is_detected_without_selecting_uploads(self):
        generated, old = image_url(), image_url(size=(100, 100))
        self.show(f"""
            <aside><img src="{image_url(size=(110, 110))}"></aside>
            <article data-testid="conversation-turn-1" data-turn="user">
                <div data-message-author-role="user">Upload</div>
                <div><img src="{image_url(size=(120, 120))}"></div>
            </article>
            <article data-testid="conversation-turn-2">
                <div data-message-author-role="assistant"><img src="{old}"></div>
            </article>
            <article data-testid="conversation-turn-3" data-turn="assistant">
                <div data-message-author-role="assistant">Đã tạo ảnh</div>
                <div class="image-tool"><img src="{generated}"></div>
            </article>
            <form><div id="prompt-textarea" contenteditable="true"></div>
                <img src="{image_url(size=(130, 130))}"></form>
        """)
        self.assertEqual(self.worker.get_all_image_srcs(self.page), [old, generated])
        self.assertEqual(self.worker.get_latest_new_image(self.page, [old]), generated)

    def test_current_chatgpt_search_units_exclude_upload_and_find_generated_image(self):
        upload, generated = image_url(size=(120, 120)), image_url()
        self.show(f"""
            <main><div data-content-search-turn-key="fallback-turn-0">
                <div data-content-search-unit-key="fallback-turn-0:0:user"
                     data-chatgpt-search-unit-key="fallback-turn-0:0:user">
                    <img src="{upload}">
                    <div data-markdown-text-style="user-message" class="MarkdownRoot-rZKhxa">Tạo ảnh</div>
                </div>
                <div data-content-search-unit-key="fallback-turn-0:1:assistant"
                     data-chatgpt-search-unit-key="fallback-turn-0:1:assistant">
                    <div data-chatgpt-selection-message-id="fixture-assistant">
                        <div data-markdown-text-style="assistant-message" class="MarkdownRoot-rZKhxa">
                            <p>Đã tạo ảnh</p>
                        </div>
                        <div class="image-tool"><img src="{generated}"></div>
                    </div>
                </div>
            </div></main>
        """)
        snapshot = self.worker.get_image_snapshot(self.page)
        self.assertEqual(self.worker.get_all_image_srcs(self.page), [generated], snapshot)
        self.assertEqual(snapshot["ignored"].get("user"), 1, snapshot)

    def test_generated_gallery_sibling_in_current_turn_excludes_other_images(self):
        upload = image_url(size=(120, 120))
        unmarked = image_url(size=(130, 130))
        generated = image_url()
        self.show(f"""
            <main><div data-content-search-turn-key="fallback-turn-2">
                <div data-content-search-unit-key="fallback-turn-2:0:user"
                     data-chatgpt-search-unit-key="fallback-turn-2:0:user">
                    <img src="{upload}"><p>Tạo ảnh với bản dịch</p>
                </div>
                <div data-chatgpt-search-message-ids="fixture-tool-message">
                    <div><div data-testid="generated-image-gallery">
                        <div><div class="group/generated-image-preview">
                            <button data-testid="generated-image-preview"
                                    aria-label="Generated image 1" aria-hidden="false">
                                <img width="320" height="240" src="{generated}">
                            </button>
                        </div></div>
                    </div></div>
                </div>
                <div><img src="{unmarked}"></div>
            </div></main>
        """)
        snapshot = self.worker.get_image_snapshot(self.page)
        self.assertEqual([item["src"] for item in snapshot["images"]], [generated], snapshot)
        self.assertTrue(snapshot["images"][0]["ready"], snapshot)
        self.assertEqual(snapshot["ignored"].get("user"), 1, snapshot)
        self.assertEqual(snapshot["ignored"].get("outside_response"), 1, snapshot)

    def test_shared_turn_keeps_marked_result_and_excludes_user_upload(self):
        upload, generated = image_url(size=(120, 120)), image_url()
        self.show(f"""<main><article data-testid="conversation-turn-8">
            <div data-message-author-role="user"><img src="{upload}">Tạo ảnh với bản dịch</div>
            <div data-testid="generated-image-gallery"><img src="{generated}"></div>
        </article></main>""")
        self.assertEqual(self.worker.get_all_image_srcs(self.page), [generated])

    def test_imagegen_card_is_detected_at_old_and_native_window_sizes(self):
        generated = image_url()
        for width, height in ((1400, 900), (1100, 700)):
            with self.subTest(width=width, height=height):
                self.page.set_viewport_size({'width': width, 'height': height})
                self.show(f"""<main><article data-message-id="result-8">
                    <div class="group/image-gen"><img src="{generated}"><button>Edit</button></div>
                </article></main>""")
                snapshot = self.worker.get_image_snapshot(self.page)
                self.assertEqual(self.worker.get_all_image_srcs(self.page), [generated], snapshot)
                self.assertEqual(snapshot['diagnostics']['viewport_height'], height)
        self.worker.download_image(self.page, generated, str(self.destination))
        self.assert_saved_png()

    def test_named_generated_image_in_conversation_is_not_an_upload(self):
        generated, upload = image_url(), image_url(size=(120, 120))
        self.show(f"""<main>
            <div data-message-author-role="user"><img alt="Generated image" src="{upload}"></div>
            <div><img alt="Generated image" src="{generated}"><button>Edit</button></div>
        </main>""")
        self.assertEqual(self.worker.get_all_image_srcs(self.page), [generated])

    def test_legacy_imagegen_marker_does_not_accept_library_or_composer(self):
        generated = image_url()
        card = f'<article data-message-id="result"><div class="group/image-gen"><img alt="Generated image" src="{generated}"></div></article>'
        for wrapper in ('<aside>{}</aside>', '<div data-message-author-role="user">{}</div>',
                        '<form><div id="prompt-textarea" contenteditable="true"></div>{}</form>'):
            with self.subTest(wrapper=wrapper):
                self.show(wrapper.format(card))
                self.assertEqual(self.worker.get_all_image_srcs(self.page, include_pending=True), [])

    def test_hidden_edit_control_does_not_confirm_completion(self):
        self.show(f"""<main><article data-message-id="pending-result">
            <div class="group/image-gen"><img src="{image_url()}"><button style="visibility:hidden">Edit</button></div>
        </article></main>""")
        snapshot = self.worker.get_image_snapshot(self.page)
        self.assertEqual(len(snapshot['images']), 1)
        self.assertFalse(snapshot['images'][0]['finalized'])

    def test_completed_editable_card_is_used_while_later_response_is_generating(self):
        generated = image_url()
        self.show(f"""<main><article data-message-id="generated-result">
            <div class="group/image-gen"><img src="{generated}"><button>Edit</button></div>
        </article></main>""")
        now = [0]
        class Clock:
            def time(self):
                return now[0]
        def sleep(seconds):
            now[0] += seconds
        with patch.object(self.worker, 'time', Clock()), \
             patch.object(self.worker, 'sleep', side_effect=sleep), \
             patch.object(self.worker, 'wait_if_cloudflare'), \
             patch.object(self.worker, 'is_generating', return_value=True), \
             patch.object(self.worker, 'get_generation_quota_evidence', return_value=None), \
             patch.object(self.worker, 'has_clear_generation_error', return_value=False), \
             patch.object(self.worker, 'print'):
            self.assertEqual(self.worker.wait_image_generation_finished_or_image_ready(
                self.page, [], timeout=30), generated)
        self.assertEqual(now[0], 10)

    def test_wait_log_is_compact_until_timeout_or_confirmed_error(self):
        import run_chatgpt_batch_books34 as other
        for worker in (self.worker, other):
            for error in (False, True):
                now = 0
                def advance(seconds):
                    nonlocal now
                    now += seconds

                with (
                    self.subTest(worker=worker.__name__, error=error),
                    patch.object(worker, "time") as clock,
                    patch.object(worker, "sleep", side_effect=advance),
                    patch.object(worker, "wait_if_cloudflare"),
                    patch.object(worker, "get_latest_new_image", return_value=None),
                    patch.object(worker, "is_generating", side_effect=lambda _: now < 250),
                    patch.object(worker, "get_generation_quota_evidence", return_value=None),
                    patch.object(worker, "has_clear_generation_error", return_value=error),
                    patch.object(worker, "log_image_detection", side_effect=lambda _: now) as debug,
                    patch.object(worker, "print") as output,
                ):
                    clock.time.side_effect = lambda: now
                    worker.wait_image_generation_finished_or_image_ready(
                        self.page, [], timeout=1800, image_index=42)
                    self.assertEqual(now, 90 if error else 1800)
                    debug.assert_called_once_with(self.page)
                    lines = [c.args[0].strip() for c in output.call_args_list if "⏳" in c.args[0]]
                    self.assertEqual(lines, [] if error else [
                        f"⏳ Đang chờ ảnh 42... {minute} phút / 30 phút"
                        for minute in range(2, 30, 2)
                    ])

    def test_late_image_is_used_without_sending_a_second_generation_prompt(self):
        import run_chatgpt_batch_books34
        for worker in (self.worker, run_chatgpt_batch_books34):
            with self.subTest(worker=worker.__name__), patch.object(self, "worker", worker):
                self.check_late_image()

    def check_late_image(self):
        generated, old = image_url(), image_url(size=(100, 100))
        now = [0]
        arrived = [False]
        class Clock:
            def time(self):
                return now[0]
        def sleep(seconds):
            now[0] += seconds
        def wait(*args, **kwargs):
            if not arrived[0]:
                arrived[0] = True
                return None
            return generated
        with patch.object(self.worker, 'time', Clock()), \
             patch.object(self.worker, 'sleep', side_effect=sleep), \
             patch.object(self.worker, 'wait_if_cloudflare'), \
             patch.object(self.worker, 'get_all_image_srcs', return_value=[old]), \
             patch.object(self.worker, 'get_assistant_response_signature', return_value={'count': 0}), \
             patch.object(self.worker, 'get_generation_quota_evidence', return_value=None), \
             patch.object(self.worker, 'get_prompt_text', return_value=''), \
             patch.object(self.worker, 'is_generating', return_value=False), \
             patch.object(self.worker, 'get_latest_new_image', side_effect=lambda *_: generated if arrived[0] else None), \
             patch.object(self.worker, 'wait_image_generation_finished_or_image_ready', side_effect=wait) as waiter, \
             patch.object(self.worker, 'send_prompt') as send, patch.object(self.worker, 'print'):
            self.assertEqual(self.worker.try_create_image(self.page, [old]), generated)
        send.assert_called_once()
        self.assertEqual(waiter.call_count, 2)
        self.assertEqual(waiter.call_args.args[1], [old])

    def test_generated_gallery_requires_conversation_and_excludes_user_and_composer(self):
        generated = image_url()
        gallery = f"""<div data-testid="generated-image-gallery">
            <button data-testid="generated-image-preview" aria-label="Generated image 1">
                <img src="{generated}">
            </button>
        </div>"""
        for name, markup in (
            ("outside_conversation", f"<main>{gallery}</main>"),
            ("user_upload", '<main><div data-content-search-turn-key="fallback-turn-2">'
             '<div data-content-search-unit-key="fallback-turn-2:0:user">' + gallery + '</div></div></main>'),
            ("composer", '<main><div data-content-search-turn-key="fallback-turn-2">'
             '<form><div id="prompt-textarea" contenteditable="true"></div>' + gallery + '</form></div></main>'),
        ):
            with self.subTest(context=name):
                self.show(markup)
                self.assertEqual(self.worker.get_all_image_srcs(self.page, include_pending=True), [])

    def test_pending_generated_gallery_image_is_not_new_when_it_becomes_ready(self):
        generated = image_url()
        self.show(f"""
            <main><div data-content-search-turn-key="fallback-turn-2">
                <div data-content-search-unit-key="fallback-turn-2:0:user">Tạo ảnh với bản dịch</div>
                <div data-chatgpt-search-message-ids="fixture-tool-message">
                    <div data-testid="generated-image-gallery">
                        <button data-testid="generated-image-preview" aria-label="Generated image 1">
                            <img id="generated" style="display:none" src="{generated}">
                        </button>
                    </div>
                </div>
            </div></main>
        """)
        self.assertEqual(self.worker.get_all_image_srcs(self.page), [])
        baseline = self.worker.get_all_image_srcs(self.page, include_pending=True)
        self.assertEqual(baseline, [generated])
        self.page.locator("#generated").evaluate("img => img.style.display = 'block'")
        self.assertEqual(self.worker.get_all_image_srcs(self.page), [generated])
        self.assertIsNone(self.worker.get_latest_new_image(self.page, baseline))

    def test_tool_only_conversation_turn_and_gemini_response(self):
        for wrapper in (
            '<article data-testid="conversation-turn-7">{}</article>',
            '<model-response><message-content>Đã tạo ảnh</message-content>{}</model-response>',
        ):
            with self.subTest(wrapper=wrapper):
                url = image_url()
                self.show(wrapper.format(f'<div><img src="{url}"></div>'))
                self.assertEqual(self.worker.get_all_image_srcs(self.page), [url])

    def test_hidden_old_image_does_not_become_a_new_result_when_shown(self):
        url = image_url()
        self.show(f'<article data-turn="assistant"><img style="display:none" src="{url}"></article>')
        self.assertEqual(self.worker.get_all_image_srcs(self.page), [])
        baseline = self.worker.get_all_image_srcs(self.page, include_pending=True)
        self.page.locator("img").evaluate("img => img.style.display = 'block'")
        self.assertEqual(baseline, [url])
        self.assertIsNone(self.worker.get_latest_new_image(self.page, baseline))

    def test_icons_and_hidden_images_are_not_results(self):
        self.show(f"""<article data-turn="assistant">
            <img alt="avatar" src="{image_url()}">
            <img src="{image_url(size=(32, 32))}">
            <img style="visibility:hidden" src="{image_url(size=(200, 200))}">
        </article>""")
        self.assertEqual(self.worker.get_all_image_srcs(self.page), [])

    def test_png_download_link_beats_preview_and_file_card(self):
        import run_chatgpt_batch_books34 as other
        self.show(f"""
            <div data-message-author-role="assistant"><button>old.png</button></div>
            <div data-content-search-turn-key="new">
              <div data-content-search-unit-key="new:user"><button>source.png</button></div>
              <div data-content-search-unit-key="new:assistant">
                <img src="{image_url(size=(110,110))}">
                <a href="sandbox:/mnt/data/trang_31.png"
                   onclick="event.preventDefault(); const a=document.createElement('a');
                     a.download='trang_31.png'; a.href='{image_url()}'; a.click()">
                  Tải ảnh PNG độ phân giải cao</a>
              </div>
              <button>trang_31_ban_dich_tieng_viet.png<br>Image</button>
            </div>
        """)
        for worker in (self.worker, other):
            with self.subTest(worker=worker.__name__), patch.object(worker, "SERVICE", "chatgpt"):
                sources = worker.get_all_image_srcs(self.page)
                self.assertEqual(len(sources), 3)
                self.assertIsNone(worker.get_latest_new_image(self.page, sources))
                url = worker.get_latest_new_image(self.page, [])
                self.assertIn("sandbox:/mnt/data/", url)
                worker.download_image(self.page, url, self.destination)
                self.assert_saved_png()
                self.destination.unlink()

    def test_png_timeout_uses_direct_file_before_smaller_preview(self):
        import png_attachments
        import run_chatgpt_batch_books34 as other
        self.show(f"""<article data-turn="assistant">
            <img src="{image_url(size=(100,120))}">
            <a href="{image_url()}" download="page.png" onclick="event.preventDefault()">Download PNG</a>
        </article>""")
        for worker in (self.worker, other):
            with self.subTest(worker=worker.__name__), patch.object(png_attachments, "DOWNLOAD_TIMEOUT_MS", 350):
                key = worker.get_latest_new_image(self.page, [])
                worker.download_image(self.page, key, self.destination)
                self.assert_saved_png()
                self.destination.unlink()

    def test_png_timeout_opens_viewer_with_or_without_download_button(self):
        import png_attachments
        for button in (True, False):
            with self.subTest(button=button), patch.object(png_attachments, "DOWNLOAD_TIMEOUT_MS", 500):
                self.show(f"""<article data-turn="assistant">
                    <button onclick="document.querySelector('dialog').showModal()">page.png</button>
                </article>
                <dialog><img src="{image_url(size=(200,300))}">
                <button style="display:{'block' if button else 'none'}"
                    onclick="const a=document.createElement('a'); a.download='page.png';
                      a.href='{image_url()}'; a.click()">Tải xuống</button></dialog>""")
                key = self.worker.get_latest_new_image(self.page, [])
                self.worker.download_image(self.page, key, self.destination)
                self.assert_saved_png((320,240) if button else (200,300))
                self.destination.unlink()

    def test_png_timeout_uses_only_unambiguous_current_assistant_image(self):
        import png_attachments
        self.destination.parent.mkdir()
        for count in (0, 1, 2):
            with self.subTest(count=count), patch.object(png_attachments, "DOWNLOAD_TIMEOUT_MS", 350):
                previews = ''.join(f'<img src="{image_url(size=(320+i,240))}">' for i in range(count))
                self.show(f"""<article data-turn="assistant"><img src="{image_url(size=(190,200))}"></article>
                    <article data-turn="user"><img src="{image_url(size=(210,300))}"></article>
                    <article data-turn="assistant">{previews}<button>page.png</button></article>""")
                key = self.worker.get_latest_new_image(self.page, [])
                if count == 1:
                    self.worker.download_image(self.page, key, self.destination)
                    self.assert_saved_png()
                else:
                    self.destination.write_bytes(b"existing")
                    with self.assertRaises(RuntimeError):
                        self.worker.download_image(self.page, key, self.destination)
                    self.assertEqual(self.destination.read_bytes(), b"existing")
                self.destination.unlink()

    def test_attachment_only_and_invalid_download(self):
        self.show(f"""<article data-turn="assistant">
            <button onclick="const a=document.createElement('a'); a.download='page.PNG';
                 a.href='{image_url()}'; a.click()">page.PNG<br>Image</button></article>""")
        url = self.worker.get_latest_new_image(self.page, [])
        self.worker.download_image(self.page, url, self.destination)
        self.assert_saved_png()
        self.destination.unlink()
        self.page.locator("button").evaluate("""el => el.onclick = () => {
            const a=document.createElement('a'); a.download='page.PNG';
            a.href='data:text/html,error'; a.click();
        }""")
        with self.assertRaises(RuntimeError):
            self.worker.download_image(self.page, url, self.destination)
        self.assertFalse(self.destination.exists())

    def test_download_button_inside_named_file_card(self):
        self.show(f"""<article data-turn="assistant">
          <div data-testid="file-card">page.png
            <button aria-label="Download" onclick="const a=document.createElement('a');
                a.download='page.png'; a.href='{image_url()}'; a.click()"></button>
          </div></article>""")
        url = self.worker.get_latest_new_image(self.page, [])
        self.worker.download_image(self.page, url, self.destination)
        self.assert_saved_png()

    def test_skip_non_result_png_controls(self):
        self.show("""
            <article data-turn="user"><a download="input.png">input.png</a></article>
            <article data-turn="assistant">
              <a href="https://example.org/unsafe.png">Download PNG</a>
              <button hidden>hidden.png</button><button disabled>disabled.png</button>
              <form><button>composer.png</button></form>
              <p>example.png</p><button>notes.pdf</button>
            </article>""")
        self.assertEqual(self.worker.get_all_image_srcs(self.page, include_pending=True), [])

    def test_data_and_blob_images_are_saved_as_real_png_in_unicode_directory(self):
        for fmt in ("PNG", "JPEG", "WEBP"):
            for blob in (False, True):
                with self.subTest(fmt=fmt, blob=blob):
                    url = image_url(fmt)
                    if blob:
                        url = self.page.evaluate("async u => URL.createObjectURL(await (await fetch(u)).blob())", url)
                    self.worker.download_image(self.page, url, str(self.destination))
                    self.assert_saved_png()
        # Valid compressed images may be well below the previous 10 KB threshold.
        self.assertLess(self.destination.stat().st_size, 10000)

    def test_cross_origin_image_download_uses_authenticated_request_fallback(self):
        payload = image_bytes()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                if self.path == "/image.png":
                    self.send_header("Content-Type", "image/png")
                    self.end_headers()
                    self.wfile.write(payload)
                else:
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(b"<!doctype html><body>Local image test</body>")

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        try:
            port = server.server_port
            self.page.goto(f"http://localhost:{port}/page")
            url = f"http://127.0.0.1:{port}/image.png"
            with patch.object(self.worker, "fetch_image_with_session", wraps=self.worker.fetch_image_with_session) as fallback:
                self.worker.download_image(self.page, url, str(self.destination))
                fallback.assert_called_once()
            self.assert_saved_png()
        finally:
            server.shutdown()
            server.server_close()
            server_thread.join(timeout=5)

    def test_loaded_pixels_fallback_keeps_natural_resolution(self):
        url = image_url(size=(800, 600))
        self.show(f'<article data-turn="assistant"><img width="100" src="{url}"></article>')
        with patch.object(self.worker, "fetch_image_in_browser", side_effect=RuntimeError("unavailable")):
            self.worker.download_image(self.page, url, str(self.destination))
        self.assert_saved_png(size=(800, 600))

    def test_invalid_download_preserves_existing_file(self):
        self.destination.parent.mkdir()
        existing = image_bytes()
        self.destination.write_bytes(existing)
        with patch.object(self.worker, "fetch_image_in_browser", return_value=b"<html>error</html>"), patch.object(self.worker, "read_loaded_image", side_effect=ValueError("missing")):
            with self.assertRaises(RuntimeError):
                self.worker.download_image(self.page, "blob:invalid", str(self.destination))
        self.assertEqual(self.destination.read_bytes(), existing)
        self.assertFalse(Path(str(self.destination) + ".part").exists())
        self.destination.write_bytes(b"<html>error</html>" * 1000)
        self.assertFalse(self.worker.is_valid_image_file(self.destination))

    def test_process_one_saves_to_configured_folder_before_marking_done(self):
        source = Path("26_039.jpg")
        url = image_url()
        progress = self.destination.parent / "progress.csv"
        with patch.multiple(
            self.worker, DOWNLOAD_FOLDER=str(self.destination.parent),
            PROGRESS_FILE=str(progress), SERVICE="chatgpt",
        ), patch.object(self.worker, "reset_chat"), patch.object(self.worker, "upload_image"), \
            patch.object(self.worker, "wait_upload_attached"), patch.object(self.worker, "run_dich_step", return_value=True), \
            patch.object(self.worker, "sleep"), patch.object(self.worker, "try_create_image", return_value=url):
            self.worker.process_one(self.page, {source: 1}, source)
        self.assert_saved_png()
        with progress.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "done")
        self.assertEqual(rows[0]["file"], "26_039.jpg")
        self.assertEqual(rows[0]["output"], self.destination.name)

    def test_missing_source_directory_stops_before_creating_output(self):
        with patch.multiple(
            self.worker, IMAGE_FOLDER=str(Path(self.directory.name) / "missing-input"),
            DOWNLOAD_FOLDER=str(self.destination.parent),
        ):
            with self.assertRaisesRegex(ValueError, "thư mục ảnh gốc"):
                self.worker.ensure_dirs()
        self.assertFalse(self.destination.parent.exists())

    def test_output_permission_error_names_the_path_and_cleans_partial_file(self):
        with patch.object(self.worker.os, "replace", side_effect=PermissionError("access denied")):
            with self.assertRaises(OSError) as error:
                self.worker.download_image(self.page, image_url(), str(self.destination))
        self.assertIn(str(self.destination), str(error.exception))
        self.assertFalse(self.destination.exists())
        self.assertFalse(Path(str(self.destination) + ".part").exists())


if __name__ == "__main__":
    unittest.main()
