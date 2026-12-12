import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from desktop.runtime import build_process_launch, load_settings, make_default_settings
from desktop.web_api import WebApi
from desktop.webview_app import WebBridge
from desktop_controller import ControllerEvent, DesktopController


class FakeScheduler:
    def __init__(self):
        self.closed = False
        self.handles = []

    def call_later(self, delay_ms, callback):
        handle = {"delay": delay_ms, "callback": callback}
        self.handles.append(handle)
        return handle

    def cancel(self, handle):
        handle["cancelled"] = True

    def shutdown(self):
        self.closed = True


class FakeStdin:
    def __init__(self):
        self.writes = []

    def write(self, text):
        self.writes.append(text)

    def flush(self):
        pass


class FakeProcess:
    def __init__(self):
        self.return_code = None
        self.stdin = FakeStdin()
        self.stdout = []
        self.pid = 101

    def poll(self):
        return self.return_code

    def wait(self):
        return self.return_code or 0


class FakeThread:
    def __init__(self, **kwargs):
        self.started = False

    def start(self):
        self.started = True


class Factory:
    def __init__(self):
        self.calls = []
        self.processes = []

    def __call__(self, command, **kwargs):
        process = FakeProcess()
        self.calls.append((command, kwargs))
        self.processes.append(process)
        return process


class WebApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp.name)
        self.settings_path = self.data_dir / "app_settings.json"
        self.scheduler = FakeScheduler()
        self.factory = Factory()
        self.terminated = []
        controller = DesktopController(
            self.scheduler,
            popen_factory=self.factory,
            thread_factory=FakeThread,
            process_tree_terminator=self.terminated.append,
        )
        self.api = WebApi(
            controller=controller,
            scheduler=self.scheduler,
            app_dir=PROJECT_ROOT,
            data_dir=self.data_dir,
            settings_path=self.settings_path,
        )

    def test_failed_save_retry_and_account_rollback(self):
        from copy import deepcopy
        before = deepcopy(self.api.settings)
        with patch("desktop.web_api.write_settings", side_effect=OSError("disk full")):
            self.assertFalse(self.api.save_settings({"batch_size": "37"})["ok"])
            self.assertEqual(before, self.api.settings)
            self.assertFalse(self.api.add_account("Test account")["ok"])
            self.assertEqual(before, self.api.settings)
        self.assertTrue(self.api.save_settings({"batch_size": "37"})["ok"])
        self.assertEqual(json.loads(self.settings_path.read_text(encoding="utf8"))["batch_size"], "37")

    def test_reject_profile_alias_and_clear_event_history(self):
        first = self.api.settings["profile_dir"]
        self.assertTrue(self.api.add_account("Second")["ok"])
        self.assertFalse(self.api.save_settings({"profile_dir": first})["ok"])
        for i in range(500):
            self.api._push_event("log_appended", {"text": str(i)})
        self.assertLess(len(self.api.sent_events), 500)
        self.api.clear_log()
        self.assertFalse(any(e["type"] == "log_appended" for e in self.api.sent_events))

    def tearDown(self):
        self.api._shutdown()
        self.temp.cleanup()

    def test_gemini_login_uses_its_own_profile_without_input_folder(self):
        self.api.settings.update(service="gemini", image_folder="", download_folder="")
        reply = self.api.start_batch("login")
        self.assertTrue(reply["ok"], reply)
        env = self.factory.calls[0][1]["env"]
        self.assertEqual((env["SERVICE"], env["RUN_MODE"]), ("gemini", "login"))
        self.assertEqual(env["PROFILE_DIR"], self.api.settings["gemini_profile_dir"])

    def test_get_initial_state_is_single_complete_envelope(self):
        response = self.api.get_initial_state()
        self.assertTrue(response["ok"])
        data = response["data"]
        self.assertEqual(data["settings"]["service"], "chatgpt")
        self.assertIn("controller", data)
        self.assertIn("localization", data)
        self.assertIn("capabilities", data)
        self.assertNotIn("controller_object", data)

    def test_public_bridge_surface_is_explicit_and_contains_no_execution_escape_hatch(self):
        public = {
            name for name in dir(self.api)
            if not name.startswith("_") and callable(getattr(self.api, name))
        }
        self.assertEqual(public, {
            "add_account", "cancel_auto_next", "choose_folder", "choose_layout_profile", "full_reflow_saved", "clear_log", "close_window",
            "continue_manual_intervention", "copy_log", "export_log", "get_initial_state",
            "get_platform_capabilities", "list_accounts", "login_account", "minimize_window",
            "open_output_folder", "remove_account", "rename_account", "run_auto_next_now",
            "save_settings", "select_account", "set_language", "set_theme", "start_batch",
            "stop_process", "toggle_maximize_window", "move_window",
        })

    def test_pywebview_bridge_contains_no_public_runtime_state(self):
        bridge = WebBridge(self.api)
        public = {name for name in dir(bridge) if not name.startswith("_")}
        self.assertEqual(public, {
            "add_account", "cancel_auto_next", "choose_folder", "choose_layout_profile", "full_reflow_saved", "clear_log", "close_window",
            "continue_manual_intervention", "copy_log", "export_log", "get_initial_state",
            "get_platform_capabilities", "list_accounts", "login_account", "minimize_window",
            "open_output_folder", "remove_account", "rename_account", "run_auto_next_now",
            "save_settings", "select_account", "set_language", "set_theme", "start_batch",
            "stop_process", "toggle_maximize_window", "move_window",
            "confirm_existing_output",
        })
        self.assertTrue(all(callable(getattr(bridge, name)) for name in public))

    def test_start_batch_accepts_only_whitelisted_modes(self):
        self.assertFalse(self.api.start_batch("login")["ok"])
        self.assertFalse(self.api.start_batch("main && calc")["ok"])
        self.assertTrue(self.api.start_batch("main")["ok"])
        self.assertEqual(self.factory.calls[0][1]["env"]["RUN_MODE"], "main")
        self.assertFalse(self.api.start_batch("retry")["ok"])

    def test_main_retry_and_force_launch_contracts(self):
        for mode in ("main", "retry", "force"):
            with self.subTest(mode=mode):
                self.api.controller.process = None
                self.api.controller.state.running = False
                if mode == "force":
                    self.api.settings["start_from"] = "12.png"
                response = self.api.start_batch(mode)
                self.assertTrue(response["ok"], response)
                self.assertEqual(self.factory.calls[-1][1]["env"]["RUN_MODE"], mode)

    def test_save_validation_and_tk_schema_compatibility(self):
        payload = {
            "image_folder": "D:/source",
            "download_folder": "D:/output",
            "profile_dir": "D:/profile",
            "batch_size": "7",
            "start_from": "",
            "auto_next_enabled": True,
            "auto_next_delay_minutes": "3",
            "auto_account_fallback_enabled": True,
            "theme": "dark",
            "language": "en",
            "service": "chatgpt",
        }
        self.assertTrue(self.api.save_settings(payload)["ok"])
        loaded = load_settings(self.settings_path, make_default_settings(self.data_dir))
        self.assertEqual(loaded["batch_size"], "7")
        self.assertEqual(loaded["theme"], "dark")
        self.assertEqual(set(loaded), set(make_default_settings(self.data_dir)))
        self.assertFalse(self.api.save_settings({"theme": "neon"})["ok"])
        self.assertFalse(self.api.save_settings({"run_command": "calc"})["ok"])

    def test_save_marks_intervention_only_when_run_configuration_changes(self):
        self.assertTrue(self.api.start_batch("main")["ok"])

        same_batch_size = self.api.settings["batch_size"]
        self.assertTrue(self.api.save_settings({"batch_size": same_batch_size})["ok"])
        self.assertFalse(self.api.controller.state.current_run_intervened)

        self.assertTrue(self.api.save_settings({"theme": "dark"})["ok"])
        self.assertFalse(self.api.controller.state.current_run_intervened)

        self.assertTrue(self.api.save_settings({"batch_size": "11"})["ok"])
        self.assertTrue(self.api.controller.state.current_run_intervened)

    def test_folder_kind_is_whitelisted(self):
        self.assertFalse(self.api.choose_folder("arbitrary")["ok"])
        self.api._attach_window(types.SimpleNamespace(create_file_dialog=lambda _kind: ["D:/picked"]))
        fake_webview = types.SimpleNamespace(FileDialog=types.SimpleNamespace(FOLDER="folder"))
        with patch.dict(sys.modules, {"webview": fake_webview}):
            chosen = self.api.choose_folder("source")
        self.assertTrue(chosen["ok"])
        self.assertEqual(chosen["data"]["path"], "D:/picked")

    def test_stop_continue_and_auto_commands_return_envelopes(self):
        self.assertTrue(self.api.start_batch("main")["ok"])
        self.api.controller.state.manual_action_required = True
        continued = self.api.continue_manual_intervention()
        self.assertTrue(continued["ok"])
        self.assertEqual(self.factory.processes[-1].stdin.writes, ["\n"])
        stopped = self.api.stop_process()
        self.assertTrue(stopped["ok"])
        self.assertEqual(self.terminated, [self.factory.processes[-1]])
        self.assertTrue(self.api.cancel_auto_next()["ok"])
        self.assertFalse(self.api.run_auto_next_now()["ok"])

    def test_run_now_consumes_controller_request_and_builds_fresh_launch(self):
        self.api.controller.state.auto_next_active = True
        response = self.api.run_auto_next_now()
        self.assertTrue(response["ok"], response)
        self.assertEqual(len(self.factory.calls), 1)
        self.assertEqual(self.factory.calls[0][1]["env"]["PROFILE_DIR"], self.api.settings["profile_dir"])

    def test_event_serialization_is_json_safe_sequenced_and_ordered(self):
        error = ValueError("safe message")
        self.api.controller._events.extend([
            ControllerEvent("first", {"path": Path("one"), "error": error}),
            ControllerEvent("second", {"value": float("nan")}),
        ])
        delivered = self.api._dispatch_once()
        original = [event for event in delivered if event["type"] in {"first", "second"}]
        self.assertEqual([event["type"] for event in original], ["first", "second"])
        self.assertLess(original[0]["sequence"], original[1]["sequence"])
        self.assertIsNone(original[1]["payload"]["value"])
        json.dumps(original)

    def test_folder_counts_are_in_snapshot_and_refresh_after_save_and_progress(self):
        def wait_for_scan():
            thread = self.api._folder_progress_thread
            if thread:
                thread.join(2)
                self.assertFalse(thread.is_alive())

        with patch.object(self.api._folder_progress, "read", return_value={"done": 13, "total": 100}) as read:
            self.api.get_initial_state()
            wait_for_scan()
            self.assertEqual(self.api.get_initial_state()["data"]["controller"]["folder_progress"],
                             {"done": 13, "total": 100})
            self.assertTrue(self.api.save_settings({})["ok"])
            wait_for_scan()
            self.assertEqual(self.api.sent_events[-1]["type"], "folder_progress_changed")
            for kind in ("progress_changed", "process_completed"):
                self.api.controller._events.append(ControllerEvent(kind, {"done": 3, "total": 10}))
                self.api._dispatch_once()
                wait_for_scan()
                self.assertEqual(self.api.sent_events[-1]["payload"], {"done": 13, "total": 100})
                self.assertEqual(self.api.sent_events[-1]["session_id"], "book-1")
            read.assert_called_with({key: self.api.settings[key] for key in ("image_folder", "download_folder")})

    def test_automatic_retry_request_launches_retry_worker(self):
        self.api.controller.state.auto_next_active = True
        self.api.controller.state.auto_next_mode = "retry"
        response = self.api.run_auto_next_now()
        self.assertTrue(response["ok"], response)
        self.assertEqual(self.factory.calls[-1][1]["env"]["RUN_MODE"], "retry")

    def test_runtime_config_supports_chatgpt_gemini_and_account_refresh(self):
        self.api.settings.update({
            "chatgpt_accounts": [
                {"id": "one", "name": "One", "profile_dir": "D:/one"},
                {"id": "two", "name": "Two", "profile_dir": "D:/two"},
            ],
            "active_chatgpt_account_id": "one",
            "service": "chatgpt",
        })
        chatgpt = build_process_launch(self.api.settings, "main", app_dir=PROJECT_ROOT, environ={}, os_name="posix")
        self.assertEqual(chatgpt.env["PROFILE_DIR"], "D:/one")
        self.api.controller._events.append(ControllerEvent("account_event", {"event": {"event": "account_switched", "account_id": "two"}}))
        self.api._dispatch_once()
        refreshed = build_process_launch(self.api.settings, "main", app_dir=PROJECT_ROOT, environ={}, os_name="posix")
        self.assertEqual(refreshed.env["PROFILE_DIR"], "D:/two")
        self.api.settings.update({"service": "gemini", "gemini_profile_dir": "D:/gemini"})
        gemini = build_process_launch(self.api.settings, "main", app_dir=PROJECT_ROOT, environ={}, os_name="posix")
        self.assertEqual(gemini.env["SERVICE"], "gemini")
        self.assertEqual(gemini.env["PROFILE_DIR"], "D:/gemini")
        frozen = build_process_launch(
            self.api.settings,
            "main",
            app_dir=PROJECT_ROOT,
            executable="TranslatorWeb.exe",
            frozen=True,
            environ={},
            os_name="posix",
        )
        self.assertEqual(frozen.command, ["TranslatorWeb.exe", "--worker"])
        self.assertEqual(frozen.env["PLAYWRIGHT_BROWSERS_PATH"], str(PROJECT_ROOT / "ms-playwright"))

    def test_gemini_five_profiles_switch_and_persist_independently(self):
        self.assertTrue(self.api.save_settings({"service": "gemini"})["ok"])
        initial = self.api.settings["profile_dir"]
        for index in range(2, 6):
            data = self.api.add_account(f"Google {index}")["data"]
        self.assertEqual(len({a["profile_dir"] for a in data["accounts"]}), 5)
        self.api._select_worker_account(data["accounts"][2]["id"])
        saved = load_settings(self.settings_path, make_default_settings(self.data_dir))
        self.assertEqual(saved["gemini_profile_dir"], data["accounts"][2]["profile_dir"])
        self.assertEqual(saved["active_chatgpt_account_id"], "default")
        self.assertEqual(len(saved["chatgpt_accounts"]), 1)
        for account in data["accounts"][1:]:
            self.assertTrue(self.api.remove_account(account["id"])["ok"])
        self.assertEqual(self.api.settings["gemini_profile_dir"], initial)

    def test_account_crud_preserves_profiles_and_active_account(self):
        added = self.api.add_account("Business 2")
        self.assertTrue(added["ok"])
        active = added["data"]["active_id"]
        self.assertTrue(self.api.rename_account(active, "Primary")["ok"])
        self.assertTrue(self.api.select_account("default")["ok"])
        removed = self.api.remove_account(active)
        self.assertTrue(removed["ok"])
        self.assertEqual([account["id"] for account in removed["data"]["accounts"]], ["default"])
        persisted = load_settings(self.settings_path, make_default_settings(self.data_dir))
        self.assertEqual([account["id"] for account in persisted["chatgpt_accounts"]], ["default"])

    def test_public_profile_tracks_service_and_active_account(self):
        self.api.settings.update({
            "chatgpt_accounts": [
                {"id": "one", "name": "One", "profile_dir": "D:/one"},
                {"id": "two", "name": "Two", "profile_dir": "D:/two"},
            ],
            "active_chatgpt_account_id": "two",
            "profile_dir": "D:/stale",
            "gemini_profile_dir": "D:/gemini",
        })
        initial = self.api.get_initial_state()["data"]["settings"]
        self.assertEqual(initial["profile_dir"], "D:/two")
        saved = self.api.save_settings({"service": "gemini", "profile_dir": ""})
        self.assertTrue(saved["ok"])
        self.assertEqual(saved["data"]["settings"]["profile_dir"], "D:/gemini")

    def test_account_and_process_events_update_python_owned_status_and_log(self):
        self.api.controller._events.extend([
            ControllerEvent("account_event", {"event": {
                "event": "job_waiting", "reason": "quota", "image": "12.png",
            }}),
            ControllerEvent("process_outcome", {
                "outcome": "needs_retry", "exit_code": 2, "job": {"failed": 3},
            }),
        ])
        self.api._dispatch_once()
        self.assertIn("quota", "".join(self.api.controller.log_history))
        self.assertEqual(self.api.status, {"key": "needs_retry_outcome", "params": {"failed": 3}})

    def test_quota_worker_event_logs_full_message_and_reset_time(self):
        for language, notice in (
            ("vi", "Bạn hiện đã hết lượt tạo ảnh.\n" + "Thông báo bổ sung. " * 40
             + "Bạn có thể tạo thêm ảnh sau 5 giờ."),
            ("en", "You've reached the image generation limit.\n"
             "You can create more images when the limit resets in 3 hours."),
        ):
            with self.subTest(language=language):
                self.api.settings["language"] = language
                self.api.controller.clear_log()
                self.api.controller.handle_worker_output("__ACCOUNT_EVENT__=" + json.dumps({
                    "event": "account_quota_exhausted", "account_name": "Account One",
                    "evidence": notice,
                }, ensure_ascii=False) + "\n")
                self.api._dispatch_once()
                log = "".join(self.api.controller.log_history)
                self.assertIn("Account One", log)
                self.assertIn("ChatGPT: " + notice, log)
                self.assertEqual(log.count(notice), 1)
                self.assertNotIn("__ACCOUNT_EVENT__=", log)

    def test_upload_quota_worker_event_preserves_notice_and_localizes_kind(self):
        from datetime import datetime
        from desktop.quota_limits import QuotaLimits

        observed = datetime.fromisoformat("2026-10-10T11:51:00+07:00").timestamp()
        notice = "Get Plus for more uploads\nOr wait 18 hours to upload again"
        self.api._quota_limits.clock = lambda: observed + 120
        for language, expected, image_wording in (
            ("vi", "đã hết lượt tải tệp lên", "đã hết lượt tạo ảnh"),
            ("en", "exhausted its file upload quota", "exhausted its image quota"),
        ):
            with self.subTest(language=language):
                self.api.settings["language"] = language
                self.api.controller.clear_log()
                self.api.controller.handle_worker_output("__ACCOUNT_EVENT__=" + json.dumps({
                    "event": "account_quota_exhausted", "account_id": "ngan-personal",
                    "account_name": "Ngan-Personal", "quota_kind": "upload",
                    "detected_at": observed, "evidence": notice,
                }, ensure_ascii=False) + "\n")
                self.api._dispatch_once()
                log = "".join(self.api.controller.log_history)
                self.assertIn("Ngan-Personal", log)
                self.assertIn(expected, log)
                self.assertNotIn(image_wording, log)
                self.assertIn("ChatGPT: " + notice, log)
                self.assertEqual(log.count(notice), 1)
                self.assertNotIn("__ACCOUNT_EVENT__=", log)
                updates = [item for item in self.api.sent_events if item["type"] == "quota_limits_changed"]
                self.assertEqual(updates[-1]["payload"]["accounts"][0]["reset_vn_full"], "11/10/2026 05:51")
                restored = QuotaLimits(self.data_dir / "quota_limits.json").snapshot()
                self.assertEqual(restored[0]["account_id"], "ngan-personal")
                self.assertEqual(restored[0]["reset_at"], observed + 64800)

    def test_quota_event_pushes_and_persists_vietnam_estimate(self):
        event = {
            "event": "account_quota_exhausted", "account_id": "personal",
            "account_name": "Demo-Personal", "detected_at": "2026-10-04T11:40:00Z",
            "evidence": "You've hit the Plus plan limit. The limit resets in 10 hours.",
        }
        self.api._quota_limits.clock = lambda: 1791129600
        self.api._render_account_event(event)
        updates = [item for item in self.api.sent_events if item["type"] == "quota_limits_changed"]
        self.assertEqual(updates[-1]["payload"]["accounts"][0]["reset_vn"], "05/10 04:40")
        self.assertIn(event["evidence"], "".join(self.api.controller.log_history))
        self.api.clear_log()
        self.assertEqual(self.api._snapshot()["quota_limits"][0]["account_name"], "Demo-Personal")
        self.assertTrue((self.data_dir / "quota_limits.json").exists())

    def test_due_quota_remains_while_idle_and_after_restart(self):
        from desktop.quota_limits import QuotaLimits

        now = [100000]
        self.api._quota_limits.clock = lambda: now[0]
        for identity, evidence in (
            ("due", "Try again in 1 minute."),
            ("future", "Try again in 2 hours."),
            ("unknown", "Limit reached."),
        ):
            self.api._render_account_event({
                "event": "account_quota_exhausted", "account_id": identity,
                "account_name": identity, "evidence": evidence,
            })
        before = len([item for item in self.api.sent_events if item["type"] == "quota_limits_changed"])
        now[0] += 60
        delivered = self.api._dispatch_once()
        updates = [item for item in delivered if item["type"] == "quota_limits_changed"]
        self.assertEqual(len(updates), 1)
        self.assertEqual(len([item for item in self.api.sent_events if item["type"] == "quota_limits_changed"]), before + 1)
        self.assertEqual([row["account_id"] for row in updates[0]["payload"]["accounts"]], ["due", "future", "unknown"])
        self.assertTrue(updates[0]["payload"]["accounts"][0]["estimate_due"])
        self.assertEqual([row["account_id"] for row in self.api._snapshot()["quota_limits"]], ["due", "future", "unknown"])
        self.assertEqual([row["account_id"] for row in QuotaLimits(self.data_dir / "quota_limits.json").snapshot()], ["due", "future", "unknown"])

    def test_startup_snapshot_keeps_due_quota_loaded_from_disk(self):
        from desktop.quota_limits import QuotaLimits

        path = self.data_dir / "quota_limits.json"
        store = QuotaLimits(path, clock=lambda: 100000)
        store.record({"account_id": "due", "evidence": "Try again in 1 minute."})
        self.api._quota_limits = QuotaLimits(path, clock=lambda: 100060)
        initial = self.api.get_initial_state()
        self.assertTrue(initial["ok"])
        rows = initial["data"]["controller"]["quota_limits"]
        self.assertEqual([row["account_id"] for row in rows], ["due"])
        self.assertTrue(rows[0]["estimate_due"])
        self.assertEqual([row["account_id"] for row in QuotaLimits(path).snapshot()], ["due"])

    def test_successful_image_clears_only_recovered_account_and_preserves_notice_log(self):
        from desktop.quota_limits import QuotaLimits
        notice = "The limit resets in 10 hours."
        for identity in ("one", "two"):
            self.api._render_account_event({
                "event": "account_quota_exhausted", "account_id": identity,
                "account_name": identity, "evidence": notice,
            })
        self.api._render_account_event({"event": "account_switched", "account_id": "one"})
        self.assertEqual(len(self.api._snapshot()["quota_limits"]), 2)
        self.api.controller.handle_worker_output("__ACCOUNT_EVENT__=" + json.dumps({
            "event": "account_image_created", "account_id": "one", "image": "01.png",
        }) + "\n")
        self.api._dispatch_once()
        updates = [item for item in self.api.sent_events if item["type"] == "quota_limits_changed"]
        self.assertEqual([row["account_id"] for row in updates[-1]["payload"]["accounts"]], ["two"])
        self.assertEqual([row["account_id"] for row in self.api._snapshot()["quota_limits"]], ["two"])
        self.assertEqual([row["account_id"] for row in QuotaLimits(self.data_dir / "quota_limits.json").snapshot()], ["two"])
        self.assertIn(notice, "".join(self.api.controller.log_history))
        before = len(updates)
        self.api._render_account_event({"event": "account_image_created", "account_id": "one"})
        self.assertEqual(len([item for item in self.api.sent_events if item["type"] == "quota_limits_changed"]), before)
        self.api._render_account_event({"event": "account_image_created", "account_id": "two"})
        self.assertEqual(self.api._snapshot()["quota_limits"], [])
        self.assertEqual(self.api.sent_events[-1]["payload"]["accounts"], [])

    def test_worker_snapshot_contains_only_unexpired_image_quota_estimates(self):
        self.api._quota_limits.clock = lambda: 10000
        for identity, detected, evidence in (
            ("limited", 9000, "Try again in 2 hours."),
            ("due", 1000, "Try again in 2 hours."),
            ("unknown", 9000, "Image generation limit."),
        ):
            self.api.controller.handle_worker_output("__ACCOUNT_EVENT__=" + json.dumps({
                "event": "account_quota_exhausted", "account_id": identity,
                "detected_at": detected, "evidence": evidence,
            }))
        self.api._dispatch_once()
        self.assertTrue(self.api.start_batch("main")["ok"])
        env = self.factory.calls[0][1]["env"]
        snapshot = json.loads(Path(env["BATCH_TRANSLATOR_SETTINGS_FILE"]).read_text(encoding="utf-8"))
        self.assertEqual(snapshot["image_quota_resets"], {"limited": 16200})
        self.assertNotIn("image_quota_resets", self.api.settings)

    def test_quota_event_without_evidence_still_logs_account_warning(self):
        self.api._render_account_event({
            "event": "account_quota_exhausted", "account_name": "Account One",
        })
        log = "".join(self.api.controller.log_history)
        self.assertIn("Account One", log)
        self.assertNotIn("ChatGPT:", log)
        self.assertNotIn("None", log)

    def test_export_copy_and_clear_log_use_python_history(self):
        self.api.settings["download_folder"] = str(self.data_dir / "output")
        self.api.controller.append_log("hello log")
        self.api._dispatch_once()
        exported = self.api.export_log()
        self.assertTrue(exported["ok"])
        self.assertEqual(Path(exported["data"]["path"]).read_text(encoding="utf-8"), "hello log")
        with patch.object(self.api, "_copy_text") as copy_text:
            self.assertTrue(self.api.copy_log()["ok"])
            copy_text.assert_called_once_with("hello log")
        self.assertTrue(self.api.clear_log()["ok"])
        self.assertEqual(self.api.controller.log_history, [])

    def test_open_output_creates_configured_folder_and_uses_native_shell(self):
        output = self.data_dir / "new-output"
        self.api.settings["download_folder"] = str(output)
        with patch("desktop.web_api.os") as windows_os:
            windows_os.name = "nt"
            response = self.api.open_output_folder()
        self.assertTrue(response["ok"])
        self.assertTrue(output.is_dir())
        windows_os.startfile.assert_called_once_with(output)

    def test_open_output_uses_macos_or_linux_shell_without_launching_it(self):
        output = self.data_dir / "new-output"
        self.api.settings["download_folder"] = str(output)
        for platform, command in (("darwin", "open"), ("linux", "xdg-open")):
            with self.subTest(platform=platform), patch("desktop.web_api.os") as posix_os, \
                    patch("desktop.web_api.sys.platform", platform), patch("desktop.web_api.subprocess.Popen") as popen:
                posix_os.name = "posix"
                response = self.api.open_output_folder()
                self.assertTrue(response["ok"], response)
                self.assertTrue(output.is_dir())
                popen.assert_called_once_with([command, str(output)])

    def test_static_frontend_is_local_vanilla_and_calls_narrow_bridge(self):
        html = (PROJECT_ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        js = (PROJECT_ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        combined = html + js + (PROJECT_ROOT / "ui" / "styles.css").read_text(encoding="utf-8")
        self.assertNotRegex(combined, r"https?://")
        for forbidden in ("React", "Vue", "Svelte", "run_command", "execute(", "eval("):
            self.assertNotIn(forbidden, combined)
        self.assertIn("window.pywebview", js)
        self.assertIn("batchTranslatorReceive", js)

    def test_touch_window_move_validates_coordinates_and_preserves_maximized_window(self):
        self.assertFalse(self.api.move_window(10, 20)["ok"])
        positions = []
        self.api._attach_window(types.SimpleNamespace(
            move=lambda x, y: positions.append((x, y)),
            native=types.SimpleNamespace(WindowState="Normal"),
        ))
        self.assertTrue(WebBridge(self.api).move_window(-200, 50)["ok"])
        self.assertEqual(positions, [(-200, 50)])
        for value in (None, True, "20", float("nan"), float("inf"), 1_000_001):
            self.assertFalse(self.api.move_window(value, 0)["ok"])
        self.api.window.native.WindowState = "Maximized"
        self.assertFalse(self.api.move_window(10, 20)["data"]["moved"])
        self.assertEqual(positions, [(-200, 50)])

    def test_window_controls_contracts(self):
        # Window not attached
        self.api.window = None
        self.assertFalse(self.api.close_window()["ok"])
        self.assertFalse(self.api.minimize_window()["ok"])
        self.assertFalse(self.api.toggle_maximize_window()["ok"])

        # Window attached with destroy method
        destroy_called = False
        minimize_called = False
        maximize_called = False
        restore_called = False

        def fake_destroy():
            nonlocal destroy_called
            destroy_called = True

        def fake_minimize():
            nonlocal minimize_called
            minimize_called = True

        def fake_maximize():
            nonlocal maximize_called
            maximize_called = True

        def fake_restore():
            nonlocal restore_called
            restore_called = True

        fake_win = types.SimpleNamespace(
            destroy=fake_destroy,
            minimize=fake_minimize,
            maximize=fake_maximize,
            restore=fake_restore,
            x=10, y=20, width=800, height=600,
            native=types.SimpleNamespace(WindowState="Normal"),
        )
        self.api._attach_window(fake_win)

        # Minimize
        min_res = self.api.minimize_window()
        self.assertTrue(min_res["ok"])
        self.assertTrue(minimize_called)

        # Toggle maximize -> maximize
        max_res = self.api.toggle_maximize_window()
        self.assertTrue(max_res["ok"])
        self.assertTrue(maximize_called)
        self.assertTrue(max_res["data"]["maximized"])

        # Toggle maximize -> restore
        fake_win.native.WindowState = "Maximized"
        rest_res = self.api.toggle_maximize_window()
        self.assertTrue(rest_res["ok"])
        self.assertTrue(restore_called)
        self.assertFalse(rest_res["data"]["maximized"])

        # Close
        close_res = self.api.close_window()
        self.assertTrue(close_res["ok"])
        self.assertTrue(destroy_called)


if __name__ == "__main__":
    unittest.main()
