"""Unit tests for Free-of-Charges-Books-Translator branding and legacy storage fallback."""
from __future__ import annotations

import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import browser_profiles
import resource_guard
import run_chatgpt_batch
import run_chatgpt_batch_books34
from desktop import runtime, webview_app
from desktop.web_text import WEB_TEXT
from desktop.window_identity import WINDOWS_APP_USER_MODEL_ID


class _EventHook:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


class _FakeSessionManager:
    def __init__(self):
        self.window = None
        self.renderer = None

    def _attach_window(self, window):
        self.window = window

    def _set_renderer(self, renderer):
        self.renderer = renderer

    def _start_dispatcher(self):
        pass

    def _shutdown(self):
        pass

    def _confirm_close(self):
        return True


class AppBrandingTests(unittest.TestCase):
    def test_web_text_app_title_uses_free_of_charges_books_translator(self):
        self.assertEqual(WEB_TEXT["vi"]["app_title"], "Free-of-Charges-Books-Translator")
        self.assertEqual(WEB_TEXT["en"]["app_title"], "Free-of-Charges-Books-Translator")

    def test_service_selector_label_explains_chatgpt_and_gemini_web(self):
        expected_vi = "Dịch vụ (Bấm để chọn ChatGPT Web hoặc Gemini Web)"
        expected_en = "Service (Click to choose ChatGPT Web or Gemini Web)"
        self.assertEqual(WEB_TEXT["vi"]["service"], expected_vi)
        self.assertEqual(WEB_TEXT["en"]["service"], expected_en)
        app_namespace = runpy.run_path(str(PROJECT_ROOT / "app.pyw"), run_name="app_service_label_test")
        self.assertEqual(app_namespace["TEXT"]["vi"]["service"], expected_vi)
        self.assertEqual(app_namespace["TEXT"]["en"]["service"], expected_en)

    def test_index_html_uses_free_of_charges_books_translator(self):
        html = (PROJECT_ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        self.assertIn("<title>Free-of-Charges-Books-Translator</title>", html)
        self.assertIn('id="window-title">Free-of-Charges-Books-Translator<', html)
        self.assertIn('data-i18n="service">Service (Click to choose ChatGPT Web or Gemini Web)<', html)
        self.assertNotIn("ChatGPT Batch Translator", html)
        self.assertNotIn("Batch Image Translator", html)

    def test_windows_app_user_model_id(self):
        self.assertEqual(WINDOWS_APP_USER_MODEL_ID, "BatchWebAI.Translator")

    def test_webview_create_window_receives_free_of_charges_books_translator_title(self):
        window = SimpleNamespace(
            events=SimpleNamespace(
                initialized=_EventHook(),
                loaded=_EventHook(),
                closed=_EventHook(),
            )
        )
        captured_args = ()

        def create_window(*args, **kwargs):
            nonlocal captured_args
            captured_args = args
            return window

        fake_webview = SimpleNamespace(create_window=create_window, start=lambda **kwargs: None)

        with (
            patch.object(webview_app, "SessionManager", _FakeSessionManager),
            patch.object(webview_app, "set_windows_app_user_model_id"),
            patch.dict(sys.modules, {"webview": fake_webview}),
        ):
            webview_app.run_webview()

        self.assertGreaterEqual(len(captured_args), 1)
        self.assertEqual(captured_args[0], "Free-of-Charges-Books-Translator")

    def test_build_scripts_use_free_of_charges_books_translator(self):
        portable_ps1 = (PROJECT_ROOT / "build_portable.ps1").read_text(encoding="utf-8")
        web_ps1 = (PROJECT_ROOT / "build_web_portable.ps1").read_text(encoding="utf-8")
        macos_sh = (PROJECT_ROOT / "build_macos.sh").read_text(encoding="utf-8")

        self.assertIn('$AppName = "Free-of-Charges-Books-Translator"', portable_ps1)
        self.assertIn('$AppName = "Free-of-Charges-Books-Translator Web"', web_ps1)
        self.assertIn('APP_NAME="Free-of-Charges-Books-Translator"', macos_sh)
        for content in (portable_ps1, web_ps1, macos_sh):
            self.assertIn("--distpath", content)
            self.assertIn("--workpath", content)
            self.assertNotIn("Remove-Item", content)
            self.assertNotIn("rm -rf", content)
            self.assertNotIn("ChatGPT Batch Translator", content)

    def test_macos_get_data_dir_with_legacy_fallback(self):
        app_namespace = runpy.run_path(str(PROJECT_ROOT / "app.pyw"), run_name="app_branding_test")
        targets = (
            ("desktop.runtime", runtime.get_data_dir, runtime),
            ("app.pyw", app_namespace["get_data_dir"], None),
            ("run_chatgpt_batch", run_chatgpt_batch.get_data_dir, run_chatgpt_batch),
            ("run_chatgpt_batch_books34", run_chatgpt_batch_books34.get_data_dir, run_chatgpt_batch_books34),
        )

        for label, get_data_dir_fn, mod in targets:
            with self.subTest(target=label), tempfile.TemporaryDirectory() as tmp:
                fake_home = Path(tmp)
                support = fake_home / "Library" / "Application Support"
                expected_new = support / "Batch-WebAI-translator"
                expected_legacy = support / "ChatGPT Batch Translator"

                patch_sys = patch.object(mod.sys, "platform", "darwin") if mod is not None else patch("sys.platform", "darwin")
                with patch_sys, patch.object(Path, "home", return_value=fake_home):
                    # Clean home -> new App Support path
                    self.assertEqual(get_data_dir_fn(), expected_new)

                    # Only legacy folder exists -> preserve legacy path
                    expected_legacy.mkdir(parents=True)
                    self.assertEqual(get_data_dir_fn(), expected_legacy)

                    # Both exist -> prefer new path
                    expected_new.mkdir(parents=True)
                    self.assertEqual(get_data_dir_fn(), expected_new)

    def test_browser_profiles_effective_profile_dir_and_legacy_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            local_appdata = root / "local"
            cloud_profile = root / "My Drive" / "book1-profile"

            with (
                patch.object(browser_profiles, "_IS_WINDOWS", True),
                patch.dict(os.environ, {"LOCALAPPDATA": str(local_appdata)}, clear=False),
            ):
                # Clean machine -> maps under Batch-WebAI-translator/browser-profiles
                mapped_new = browser_profiles.effective_profile_dir(cloud_profile)
                expected_new_root = local_appdata / "Batch-WebAI-translator" / "browser-profiles"
                self.assertEqual(mapped_new.parent, expected_new_root)
                self.assertFalse(mapped_new.exists())

                # Legacy migrated folder already exists -> falls back to legacy folder
                legacy_root = local_appdata / "ChatGPT Batch Translator" / "browser-profiles"
                mapped_legacy = legacy_root / mapped_new.name
                mapped_legacy.mkdir(parents=True)
                self.assertEqual(browser_profiles.effective_profile_dir(cloud_profile), mapped_legacy)

                # Already-mapped paths under either root must not be re-hashed
                self.assertEqual(browser_profiles.effective_profile_dir(mapped_new), mapped_new)
                self.assertEqual(browser_profiles.effective_profile_dir(mapped_legacy), mapped_legacy)

                # If both new and legacy exist, prefer new path
                mapped_new.mkdir(parents=True)
                self.assertEqual(browser_profiles.effective_profile_dir(cloud_profile), mapped_new)

    def test_resource_guard_registry_dir_and_legacy_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            expected_new = base / "Batch-WebAI-translator" / "resource-locks"
            expected_legacy = base / "ChatGPT Batch Translator" / "resource-locks"

            with (
                patch.object(resource_guard, "os", SimpleNamespace(name="posix", environ={})),
                patch.object(resource_guard.tempfile, "gettempdir", return_value=str(base)),
            ):
                self.assertEqual(resource_guard.registry_dir(), expected_new)
                expected_legacy.mkdir(parents=True)
                self.assertEqual(resource_guard.registry_dir(), expected_legacy)
                expected_new.mkdir(parents=True)
                self.assertEqual(resource_guard.registry_dir(), expected_new)

        with tempfile.TemporaryDirectory() as tmp:
            local_appdata = Path(tmp) / "local"
            expected_new = local_appdata / "Batch-WebAI-translator" / "resource-locks"
            expected_legacy = local_appdata / "ChatGPT Batch Translator" / "resource-locks"

            with patch.object(
                resource_guard,
                "os",
                SimpleNamespace(name="nt", environ={"LOCALAPPDATA": str(local_appdata)}),
            ):
                self.assertEqual(resource_guard.registry_dir(), expected_new)
                expected_legacy.mkdir(parents=True)
                self.assertEqual(resource_guard.registry_dir(), expected_legacy)


if __name__ == "__main__":
    unittest.main()
