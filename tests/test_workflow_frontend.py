import json
import os
import tempfile
import unittest
from pathlib import Path

import test_web_frontend as frontend_helpers
from desktop.workflow_sessions import SessionManager

PROJECT_ROOT = frontend_helpers.PROJECT_ROOT


class WorkflowFrontendTests(unittest.TestCase):
    setUpClass = classmethod(frontend_helpers.WebFrontendTests.setUpClass.__func__)
    tearDownClass = classmethod(frontend_helpers.WebFrontendTests.tearDownClass.__func__)

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 1180, "height": 820})
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        with tempfile.TemporaryDirectory() as directory:
            manager = SessionManager(app_dir=PROJECT_ROOT, data_dir=Path(directory))
            initial = manager._invoke("get_initial_state")["data"]
            manager._shutdown()
        initial["capabilities"]["platform"] = "windows"
        initial["sessions"]["book-1"]["settings"]["image_folder"] = "D:/book-A/source"
        initial["sessions"]["book-1"]["settings"]["download_folder"] = "D:/book-A/output"
        self.initial = initial
        bootstrap = r"""
          const initial = JSON.parse(%s);
          window.calls = [];
          const ok = (data={}) => Promise.resolve({ok:true,data:structuredClone(data)});
          const records = initial.sessions;
          function emit(id, type, payload={}) {
            const c = records[id].controller;
            c.sequence += 1;
            if(type === 'log_appended') c.log_history = (c.log_history || '') + payload.text;
            if(type === 'log_cleared') c.log_history = '';
            if(type === 'progress_changed') { c.progress_done = payload.done; c.progress_total = payload.total; }
            if(type === 'process_started') c.running = true;
            if(type === 'process_completed') c.running = false;
            if(type === 'manual_action_required') c.manual_action_required = true;
            window.batchTranslatorReceive({session_id:id,run_id:id+'-run',sequence:c.sequence,type,payload});
          }
          window.emitWorkflow = emit;
          window.pywebview = {api: {
            get_initial_state: (id) => ok(id ? records[id] : initial),
            save_settings: (payload,id) => {
              calls.push(['save_settings',id,structuredClone(payload)]);
              const finish = () => { Object.assign(records[id].settings,payload); return ok({settings:records[id].settings}); };
              if(window.deferSave === id) { window.deferSave = null; return new Promise(resolve => { window.finishSave = () => resolve(finish()); }); }
              return finish();
            },
            start_batch: (mode,id) => { calls.push(['start_batch',id,mode]); emit(id,'process_started'); return ok({state:records[id].controller}); },
            choose_folder: (kind,id) => {
              calls.push(['choose_folder',id,kind]);
              return new Promise(resolve => { window.finishFolder = path => resolve({ok:true,data:{kind,path,cancelled:false}}); });
            },
            stop_process: (id) => { calls.push(['stop_process',id]); emit(id,'process_completed'); return ok({state:records[id].controller}); },
            continue_manual_intervention: (id) => { calls.push(['continue',id]); return ok(); },
            clear_log: (id) => { calls.push(['clear_log',id]); emit(id,'log_cleared'); return ok(); },
            copy_log: (id) => { calls.push(['copy_log',id]); return ok(); },
            export_log: (id) => { calls.push(['export_log',id]); return ok(); },
            open_output_folder: (id) => { calls.push(['open_output',id]); return ok(); },
            cancel_auto_next: (id) => { calls.push(['cancel_auto',id]); return ok(); },
            run_auto_next_now: (id) => { calls.push(['run_now',id]); return ok(); },
            set_theme: (theme) => { for (const id in records) { records[id].settings.theme = theme; emit(id,'preferences_changed',{theme}); } return ok(); },
            set_language: (language) => { for (const id in records) { records[id].settings.language = language; emit(id,'preferences_changed',{language}); } return ok(); },
            login_account: (account,id) => { calls.push(['login',id,account]); emit(id,'process_started'); return ok({state:records[id].controller}); },
            confirm_existing_output: (id) => { calls.push(['confirm_output',id]); return ok(); }
          }};
        """ % json.dumps(json.dumps(initial, ensure_ascii=False))
        self.page.add_init_script(bootstrap)
        self.page.goto(self.ui_url)
        self.page.wait_for_selector("#tab-book-4")

    def tearDown(self):
        self.page.close()
        self.assertEqual(self.errors, [])

    def test_login_saves_service_before_launch_across_tab_switch(self):
        page = self.page
        page.locator("#service").select_option("gemini")
        page.locator("#save").click()
        page.wait_for_function("calls.some(c=>c[0]==='save_settings' && c[2].service==='gemini')")
        page.locator("#service").select_option("chatgpt")
        page.evaluate("window.deferSave='book-1'")
        page.locator("#account-login").click()
        page.wait_for_function("typeof finishSave === 'function'")
        self.assertEqual(page.evaluate("calls.at(-1)[2].service"), "chatgpt")
        self.assertFalse(page.evaluate("calls.some(c=>c[0]==='login')"))
        page.locator("#tab-book-2").click()
        page.evaluate("finishSave()")
        page.wait_for_function("calls.some(c=>c[0]==='login')")
        self.assertEqual(page.evaluate("calls.find(c=>c[0]==='login')[1]"), "book-1")

    def test_running_strip_tracks_book_and_stops_on_small_window(self):
        page = self.page
        page.set_viewport_size({"width": 464, "height": 360})
        self.assertFalse(page.locator("#run-strip").is_visible())
        page.evaluate("emitWorkflow('book-1','process_started')")
        for y in (0, 9999):
            page.evaluate("(y)=>window.scrollTo({top:y,behavior:'instant'})", y)
            box = page.locator("#strip-stop").bounding_box()
            self.assertGreaterEqual(box["y"], 0)
            self.assertLessEqual(box["y"] + box["height"], 360)
        page.locator("#strip-stop").click()
        page.wait_for_selector("#run-strip", state="hidden")
        self.assertIn(["stop_process", "book-1"], page.evaluate("calls"))

    def test_windows_snap_width_uses_only_the_native_titlebar(self):
        page = self.page
        page.wait_for_selector("body.windows-webview")
        page.set_viewport_size({"width": 464, "height": 360})
        self.assertFalse(page.locator(".titlebar").is_visible())
        self.assertEqual(page.evaluate("getComputedStyle(document.body).paddingTop"), "0px")
        for selector in ("#tab-book-4", "#account-select", "#stop", "#log"):
            box = page.locator(selector).bounding_box()
            self.assertGreaterEqual(box["x"], 0, selector)
            self.assertLessEqual(box["x"] + box["width"], 464, selector)

    def test_quota_rows_update_in_background_book_without_switching(self):
        page = self.page
        accounts = [
            {"account_id": "personal", "account_name": "Demo-Personal",
             "detected_vn": "04/10/2026 18:40", "reset_vn": "05/10 04:40",
             "reset_vn_full": "05/10/2026 04:40", "reset_at": 1791140400},
            {"account_id": "business", "account_name": "Business", "reset_at": None,
             "reset_vn": None},
        ]
        page.evaluate("(accounts) => emitWorkflow('book-2', 'quota_limits_changed', {accounts})", accounts)
        self.assertEqual(page.locator('#tab-book-2 .workflow-quota-row').count(), 2)
        self.assertIn('⏳ Demo-Personal → 05/10 04:40 VN',
                      page.locator('#tab-book-2 .workflow-quota').inner_text())
        self.assertIn('chưa rõ giờ', page.locator('#tab-book-2 .workflow-quota').inner_text())
        self.assertEqual(page.locator('#tab-book-1').get_attribute('aria-selected'), 'true')
        page.evaluate("() => emitWorkflow('book-2', 'log_cleared')")
        self.assertEqual(page.locator('#tab-book-2 .workflow-quota-row').count(), 2)
        page.locator('#tab-book-2').click()
        self.assertEqual(page.locator('#tab-book-2 .workflow-quota-row').count(), 2)
        for width, height in [(1180, 820), (900, 700)]:
            page.set_viewport_size({"width": width, "height": height})
            row = page.locator('#tab-book-2 .workflow-quota-row').first.bounding_box()
            card = page.locator('#tab-book-2').bounding_box()
            self.assertGreaterEqual(row['x'], card['x'])
            self.assertLessEqual(row['x'] + row['width'], card['x'] + card['width'])
            self.assertLessEqual(row['y'] + row['height'], card['y'] + card['height'])
            self.assertTrue(page.locator('#tab-book-2 .workflow-quota-row').first.evaluate('(row) => row.scrollWidth <= row.clientWidth'))

    def test_book_one_restores_both_quotas_and_distinguishes_last_attempted_account(self):
        from datetime import datetime
        from desktop.runtime import save_settings
        from desktop.web_api import WebApi

        observed = datetime.fromisoformat("2026-10-14T14:00:00+07:00").timestamp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            accounts = [{"id": identity, "name": name, "profile_dir": str(root / identity)}
                        for identity, name in (("business", "Demo-Business"), ("personal", "Demo-Personal"))]
            api = WebApi(app_dir=PROJECT_ROOT, data_dir=root)
            api.settings.update(chatgpt_accounts=accounts, active_chatgpt_account_id="personal",
                                download_folder=str(root / "output"))
            for account, duration in zip(accounts, ("6 minutes", "12 hours")):
                api._render_account_event({"event": "account_quota_exhausted",
                    "account_id": account["id"], "account_name": account["name"],
                    "detected_at": observed, "evidence": "The limit resets in " + duration + "."})
            output = root / "output"
            output.mkdir()
            (output / "job_checkpoint.json").write_text(json.dumps({"version": 1,
                "active_account": accounts[1], "state": "waiting_quota", "current_image": "301_301.jpg"}))
            save_settings(api.settings_path, api.settings)
            restored = WebApi(app_dir=PROJECT_ROOT, data_dir=root)
            restored._quota_limits.clock = lambda: observed + 361
            payload = restored.get_initial_state()["data"]
            api._shutdown()
            restored._shutdown()
        payload["controller"].update(folder_progress={"done": 300, "total": 301},
            status={"key": "waiting_quota_outcome", "params": {"done": 300, "total": 301}})
        initial = self.initial
        initial["sessions"]["book-1"] = payload
        self.page.close()
        self.page = self.browser.new_page(viewport={"width": 1180, "height": 820})
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.add_init_script("""
          const quotaInitial = %s;
          Date.now = () => %s;
          window.quotaRecords = quotaInitial.sessions;
          window.pywebview = {api: {get_initial_state: id => Promise.resolve({ok:true,
            data: structuredClone(id ? quotaRecords[id] : quotaInitial)})}};
          window.emitQuota = (type,payload) => {
            const c = quotaRecords['book-1'].controller;
            window.batchTranslatorReceive({session_id:'book-1',sequence:++c.sequence,type,payload});
          };
        """ % (json.dumps(initial, ensure_ascii=False), int((observed + 361) * 1000)))
        page = self.page
        page.goto(self.ui_url)
        page.wait_for_selector('#tab-book-1 .workflow-quota-row')
        for _ in range(2):
            self.assertEqual(page.locator('#tab-book-1 .workflow-quota-row').count(), 2)
            text = page.locator('#tab-book-1 .workflow-quota').inner_text()
            self.assertIn('Demo-Business → 14/10 14:06 VN', text)
            self.assertIn('Demo-Personal → 15/10 02:00 VN', text)
            self.assertIn('chờ xác nhận', text)
            self.assertIn('300/301', page.locator('#tab-book-1 .workflow-folder-progress').inner_text())
            self.assertIn('Demo-Personal', page.locator('#tab-book-1 .workflow-last-account').inner_text())
            page.reload()
            page.wait_for_selector('#tab-book-1 .workflow-quota-row')
        page.evaluate("emitQuota('account_event', {event:{event:'account_switched', account_id:'business', account_name:'Demo-Business'}})")
        self.assertIn('Demo-Business', page.locator('#tab-book-1 .workflow-account').inner_text())
        self.assertIn('Demo-Personal', page.locator('#tab-book-1 .workflow-last-account').inner_text())
        self.assertEqual(page.locator('#tab-book-1 .workflow-quota-row').count(), 2)
        for width, height in ((1180, 820), (900, 700)):
            page.set_viewport_size({"width": width, "height": height})
            for row in page.locator('#tab-book-1 .workflow-quota-row').all():
                self.assertTrue(row.is_visible())
                self.assertTrue(row.evaluate('(row) => row.scrollWidth <= row.clientWidth'))
                box, card = row.bounding_box(), page.locator('#tab-book-1').bounding_box()
                self.assertLessEqual(box['y'] + box['height'], card['y'] + card['height'])
        screenshot = os.environ.get('QUOTA_SYNC_SCREENSHOT')
        if screenshot:
            page.set_viewport_size({"width": 1180, "height": 820})
            page.screenshot(path=screenshot)
        remaining = payload['controller']['quota_limits'][:1]
        page.evaluate("emitQuota('account_event', {event:{event:'account_image_created',account_id:'personal',account_name:'Demo-Personal'}})")
        page.evaluate("accounts => emitQuota('quota_limits_changed', {accounts})", remaining)
        self.assertEqual(page.locator('#tab-book-1 .workflow-quota-row').count(), 1)
        self.assertIn('Demo-Business', page.locator('#tab-book-1 .workflow-quota').inner_text())
        self.assertNotIn('Demo-Personal', page.locator('#tab-book-1 .workflow-quota').inner_text())

    def test_recovered_account_row_disappears_in_background_book(self):
        page = self.page
        accounts = [
            {"account_id": identity, "account_name": identity, "reset_at": None, "reset_vn": None}
            for identity in ("recovered", "limited")
        ]
        page.evaluate("(accounts) => emitWorkflow('book-2', 'quota_limits_changed', {accounts})", accounts)
        self.assertEqual(page.locator('#tab-book-2 .workflow-quota-row').count(), 2)
        page.evaluate("(accounts) => emitWorkflow('book-2', 'quota_limits_changed', {accounts})", accounts[1:])
        self.assertEqual(page.locator('#tab-book-2 .workflow-quota-row').count(), 1)
        self.assertNotIn("recovered", page.locator('#tab-book-2 .workflow-quota').inner_text())
        self.assertIn("limited", page.locator('#tab-book-2 .workflow-quota').inner_text())
        self.assertEqual(page.locator('#tab-book-1').get_attribute('aria-selected'), 'true')
        page.evaluate("emitWorkflow('book-2', 'quota_limits_changed', {accounts: []})")
        self.assertEqual(page.locator('#tab-book-2 .workflow-quota-row').count(), 0)
        page.locator('#tab-book-2').click()
        self.assertEqual(page.locator('#tab-book-2 .workflow-quota-row').count(), 0)

    def test_streaming_logs_preserve_selection_scroll_and_other_ui(self):
        page = self.page
        page.evaluate(r"""() => {
          emitWorkflow('book-1', 'process_started');
          emitWorkflow('book-1', 'log_appended', {text:'selected log line\n'.repeat(200)});
          const log = document.querySelector('#log');
          log.scrollTop = 100;
          window.originalLogScroll = log.scrollTop;
          window.originalLogNode = log.firstChild;
          const range = document.createRange();
          range.setStart(log.firstChild, 0);
          range.setEnd(log.firstChild, 8);
          getSelection().removeAllRanges();
          getSelection().addRange(range);
          window.uiChanges = [];
          window.uiObserver = new MutationObserver(changes => {
            uiChanges.push(...changes.filter(change => !log.contains(change.target)));
          });
          uiObserver.observe(document.body, {subtree:true,childList:true,characterData:true,attributes:true});
        }""")
        page.evaluate(r"""async () => {
          for (let index = 0; index < 12; index++) {
            emitWorkflow('book-1', 'log_appended', {text:`new line ${index}\n`});
            emitWorkflow('book-2', 'log_appended', {text:`background ${index}\n`});
            await new Promise(requestAnimationFrame);
          }
        }""")
        self.assertEqual(page.evaluate("getSelection().toString()"), "selected")
        self.assertTrue(page.evaluate("document.querySelector('#log').firstChild === originalLogNode"))
        self.assertEqual(page.evaluate("document.querySelector('#log').scrollTop"), page.evaluate("originalLogScroll"))
        self.assertEqual(page.evaluate("uiChanges.length"), 0)
        self.assertIn("new line 11", page.locator("#log").text_content())
        self.assertNotIn("background", page.locator("#log").text_content())
        page.evaluate("uiObserver.disconnect(); getSelection().removeAllRanges();")
        page.evaluate(r"""() => {
          const log = document.querySelector('#log');
          log.scrollTop = log.scrollHeight;
          emitWorkflow('book-1', 'log_appended', {text:'follow the tail\n'.repeat(20)});
        }""")
        self.assertTrue(page.evaluate("(() => { const log = document.querySelector('#log'); return log.scrollHeight - log.clientHeight - log.scrollTop < 2; })()"))
        page.locator('#tab-book-2').click()
        self.assertIn('background 11', page.locator('#log').text_content())
        self.assertNotIn('new line', page.locator('#log').text_content())
        page.evaluate("emitWorkflow('book-2', 'log_cleared'); emitWorkflow('book-2', 'log_appended', {text:'after clear'});")
        self.assertEqual(page.locator('#log').text_content(), 'after clear')

    def test_progress_updates_keep_unchanged_labels_and_focus(self):
        page = self.page
        page.evaluate("emitWorkflow('book-1', 'process_started');")
        page.locator('#tab-book-1').focus()
        page.evaluate("""() => {
          window.stableLabels = ['#active-book', '#run-indicator span:last-child',
            '#tab-book-1 strong', '#tab-book-2 small', '#tab-book-1 .workflow-account', '#tab-book-2 .workflow-account']
            .map(selector => { const node = document.querySelector(selector); return [node, node.firstChild]; });
          for (let done = 1; done <= 10; done++) {
            emitWorkflow('book-1', 'progress_changed', {done,total:10});
          }
        }""")
        self.assertTrue(page.evaluate("stableLabels.every(([node, child]) => node.firstChild === child)"))
        self.assertEqual(page.evaluate('document.activeElement.id'), 'tab-book-1')
        self.assertIn('10 / 10 (100%)', page.locator('#progress-text').text_content())
        self.assertIn('10/10', page.locator('#tab-book-1').text_content())

    def test_repeated_status_events_do_not_rewrite_unchanged_controls(self):
        page = self.page
        for phase in ('idle', 'running', 'countdown'):
            with self.subTest(phase=phase):
                changes = page.evaluate("""phase => {
                  state.controller.running = phase === 'running';
                  state.controller.auto_next_active = phase === 'countdown';
                  renderController();
                  const observer = new MutationObserver(() => {});
                  observer.observe(document.body, {subtree:true, attributes:true,
                    childList:true, characterData:true});
                  for (let i = 0; i < 10; i++) {
                    emitWorkflow('book-1', 'progress_changed', {done:0,total:0});
                    emitWorkflow('book-1', 'auto_next_tick', {remaining:0});
                    emitWorkflow('book-2', 'folder_progress_changed', {});
                  }
                  const changes = observer.takeRecords().map(item =>
                    `${item.target.id || item.target.className}:${item.attributeName || item.type}`);
                  observer.disconnect();
                  return changes;
                }""", phase)
                self.assertEqual(changes, [])
                self.assertEqual(page.locator('#confirm-output').is_disabled(), phase != 'idle')

    def test_snapshot_refresh_keeps_account_options_and_input_selection(self):
        page = self.page
        page.locator('#account-name').fill('Unsaved account name')
        page.evaluate("""() => {
          const input = document.querySelector('#account-name');
          input.setSelectionRange(2, 8);
          captureDraft();
          window.accountOption = document.querySelector('#account-select').firstChild;
        }""")
        page.evaluate('refreshSession(state)')
        self.assertTrue(page.evaluate("document.querySelector('#account-select').firstChild === accountOption"))
        self.assertEqual(page.locator('#account-name').input_value(), 'Unsaved account name')
        self.assertEqual(page.evaluate("[document.querySelector('#account-name').selectionStart, document.querySelector('#account-name').selectionEnd]"), [2, 8])

    def test_snapshot_ahead_of_log_events_does_not_drop_or_duplicate_output(self):
        page = self.page
        page.evaluate("""() => {
          emitWorkflow('book-1', 'log_cleared');
          emitWorkflow('book-1', 'log_appended', {text:'before snapshot;'});
          window.originalLogNode = document.querySelector('#log').firstChild;
          acceptSnapshot(state, {...state.controller, sequence:state.sequence + 1,
            log_history:state.controller.log_history + 'snapshot output;'});
          emitWorkflow('book-1', 'log_appended', {text:'snapshot output;'});
          emitWorkflow('book-1', 'log_appended', {text:'next output;'});
        }""")
        self.assertEqual(page.locator('#log').text_content(), 'before snapshot;snapshot output;next output;')
        self.assertTrue(page.evaluate("document.querySelector('#log').firstChild === originalLogNode"))
        page.evaluate("acceptSnapshot(state, {...state.controller, sequence:state.sequence + 1, log_history:''});")
        self.assertEqual(page.locator('#log').text_content(), '')

    def test_gemini_account_add_saves_service_and_login_uses_selected_profile(self):
        page = self.page
        page.evaluate("""() => {
            window.pywebview.api.add_account = (name, id) => {
                const settings = sessions.get(id).settings;
                calls.push(['add', id, settings.service, name]);
                return Promise.resolve({ok:true, data:{accounts:[...settings.gemini_accounts,
                    {id:'new', name, profile_dir:'D:/google2'}], active_id:'new'}});
            };
        }""")
        page.locator("#service").select_option("gemini")
        page.locator("#account-name").fill("Google 2")
        page.locator("#account-add").click()
        page.wait_for_function("document.querySelector('#account-select').value === 'new'")
        self.assertIn(["add", "book-1", "gemini", "Google 2"], page.evaluate("calls"))
        self.assertEqual(page.locator("#profile-folder").input_value(), "D:/google2")
        page.locator("#gemini-login").click()
        page.wait_for_function("calls.some(c => c[0] === 'start_batch')")
        self.assertEqual(page.evaluate("calls.filter(c => c[0] === 'save_settings').at(-1)[2].profile_dir"), "D:/google2")
        self.assertIn(["start_batch", "book-1", "login"], page.evaluate("calls"))

    def test_sidebar_shows_all_four_books_and_background_account_switch(self):
        page = self.page
        page.evaluate("""() => {
          for (const [id, target] of sessions) {
            target.settings.chatgpt_accounts = [
              {id:'personal',name:'Demo-Personal',profile_dir:'D:/'+id+'/personal'},
              {id:'business',name:'Demo-Business',profile_dir:'D:/'+id+'/business'}];
            target.settings.service = 'chatgpt';
            target.settings.active_chatgpt_account_id = id === 'book-1' ? 'personal' : 'business';
          }
          renderSession();
        }""")
        self.assertEqual(page.locator('.sidebar-context, #service-contexts').count(), 0)
        first = page.locator('#tab-book-1')
        second = page.locator('#tab-book-2')
        self.assertIn('Sách 1', first.text_content())
        self.assertIn('Demo-Personal', first.text_content())
        self.assertIn('Sách 2', second.text_content())
        self.assertIn('Demo-Business', second.text_content())
        page.evaluate("emitWorkflow('book-2','account_event',{event:{event:'account_switched',account_id:'personal'}})")
        self.assertIn('Demo-Personal', second.text_content())
        self.assertEqual(page.locator('#tab-book-1').get_attribute('aria-selected'), 'true')
        page.locator('#tab-book-2').click()
        page.locator('#service').select_option('gemini')
        self.assertTrue(page.locator('#gemini-login').is_visible())
        self.assertTrue(page.locator('#fallback').locator('..').is_visible())
        self.assertTrue(page.locator('#account-select').is_visible())
        self.assertIn('Google Gemini', second.text_content())
        self.assertNotIn('Demo-Personal', second.text_content())
        self.assertIn('Tài khoản hiện tại: Demo-Personal', first.text_content())
        page.locator('#tab-book-1').click()
        self.assertIn('Google Gemini', second.text_content())
        page.locator('#language').select_option('en')
        self.assertIn('Book 1', first.text_content())
        self.assertIn('Book 2', second.text_content())
        for number in (3, 4):
            row = page.locator(f'#tab-book-{number}')
            self.assertIn(f'Book {number}', row.text_content())
            self.assertIn('Demo-Business', row.text_content())
            page.evaluate(f"emitWorkflow('book-{number}','account_event',{{event:{{event:'account_switched',account_id:'personal'}}}})")
            self.assertIn('Demo-Personal', row.text_content())
        page.evaluate("""() => {
          window.pywebview.api.select_account = (accountId, sessionId) => {
            calls.push(['select_account',sessionId,accountId]);
            return Promise.resolve({ok:true,data:{accounts:sessions.get(sessionId).settings.chatgpt_accounts,active_id:accountId}});
          };
        }""")
        page.locator('#account-select').select_option('business')
        page.wait_for_function("document.querySelector('#tab-book-1 .workflow-account').textContent === 'Current account: Demo-Business'")
        self.assertIn(['select_account', 'book-1', 'business'], page.evaluate('calls'))
        self.assertIn('Google Gemini', second.text_content())
        for number in (3, 4):
            self.assertEqual(page.locator(f'#tab-book-{number} .workflow-account').text_content(), 'Current account: Demo-Personal')
        self.assertEqual(page.locator('#tab-book-1').get_attribute('aria-selected'), 'true')

    def test_background_events_drafts_controls_and_keyboard_stay_with_book(self):
        page = self.page
        page.locator("#source-folder").fill("D:/draft-book-A")
        page.evaluate("emitWorkflow('book-2','progress_changed',{done:2,total:8}); emitWorkflow('book-2','log_appended',{text:'LOG B ONLY'}); emitWorkflow('book-2','process_started');")
        self.assertNotIn("LOG B", page.locator("#log").text_content())
        self.assertIn("2/8", page.locator("#tab-book-2").text_content())
        page.locator("#tab-book-2").click()
        self.assertEqual(page.locator("#source-folder").input_value(), "")
        self.assertIn("LOG B ONLY", page.locator("#log").text_content())
        self.assertIn("2 / 8", page.locator("#progress-text").text_content())
        self.assertTrue(page.locator("#source-folder").is_disabled())
        page.locator("#stop").click()
        page.wait_for_function("window.calls.some(c=>c[0]==='stop_process' && c[1]==='book-2')")
        page.locator("#tab-book-2").focus()
        page.keyboard.press("ArrowLeft")
        self.assertEqual(page.locator("#tab-book-1").get_attribute("aria-selected"), "true")
        self.assertEqual(page.locator("#source-folder").input_value(), "D:/draft-book-A")
        page.evaluate("emitWorkflow('book-2','manual_action_required');")
        self.assertEqual(page.locator("#tab-book-2").get_attribute("data-attention"), "true")
        self.assertFalse(page.locator("#manual-banner").is_visible())

    def test_late_save_start_and_folder_response_cannot_target_current_tab(self):
        page = self.page
        page.evaluate("window.deferSave='book-1'")
        page.locator('[data-mode="main"]').click()
        page.wait_for_function("typeof window.finishSave === 'function'")
        page.locator("#tab-book-2").click()
        page.locator("#source-folder").fill("D:/source-B")
        page.locator("#output-folder").fill("D:/output-B")
        page.locator('[data-mode="main"]').click()
        page.wait_for_function("calls.some(c=>c[0]==='start_batch' && c[1]==='book-2')")
        page.evaluate("window.finishSave()")
        page.wait_for_function("calls.some(c=>c[0]==='start_batch' && c[1]==='book-1')")
        starts = page.evaluate("calls.filter(c=>c[0]==='start_batch').map(c=>c[1])")
        self.assertEqual(starts, ["book-2", "book-1"])
        self.assertEqual(page.locator("#source-folder").input_value(), "D:/source-B")
        page.locator("#stop").click()
        page.locator('[data-folder="output"]').click()
        page.wait_for_function("typeof window.finishFolder === 'function'")
        page.locator("#tab-book-1").click()
        page.evaluate("window.finishFolder('D:/picked-B-output')")
        self.assertEqual(page.locator("#output-folder").input_value(), "D:/book-A/output")
        page.locator("#tab-book-2").click()
        page.wait_for_function("document.querySelector('#output-folder').value==='D:/picked-B-output'")

    def test_folder_totals_stay_with_each_book_across_batches_and_language(self):
        page = self.page
        page.evaluate("emitWorkflow('book-1','folder_progress_changed',{done:13,total:100}); emitWorkflow('book-2','folder_progress_changed',{done:42,total:200}); emitWorkflow('book-1','process_started'); emitWorkflow('book-1','progress_changed',{done:3,total:10});")
        self.assertIn("3/10", page.locator("#tab-book-1").text_content())
        self.assertIn("Cả thư mục: 13/100 ảnh", page.locator("#tab-book-1").text_content())
        page.locator("#tab-book-2").click()
        page.evaluate("emitWorkflow('book-1','progress_changed',{done:0,total:10}); emitWorkflow('book-2','process_completed');")
        self.assertIn("13/100", page.locator("#tab-book-1").text_content())
        self.assertIn("42/200", page.locator("#tab-book-2").text_content())
        page.locator("#language").select_option("en")
        self.assertIn("Whole folder: 42/200 images", page.locator("#tab-book-2").text_content())

    def test_preferences_and_layout_at_minimum_window_size(self):
        page = self.page
        page.locator("#theme").select_option("dark")
        page.locator("#tab-book-2").click()
        self.assertEqual(page.locator("html").get_attribute("data-theme"), "dark")
        page.locator("#language").select_option("en")
        page.wait_for_function("document.querySelector('#tab-book-1 strong').textContent==='Book 1'")
        page.locator("#tab-book-1").click()
        self.assertEqual(page.locator("#language").input_value(), "en")
        for width, height in ((900, 620), (1180, 820), (1440, 1000), (740, 820)):
            page.set_viewport_size({"width": width, "height": height})
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"))
            self.assertEqual(page.locator(".sidebar #workflow-tabs [role=tab]").count(), 4)
            self.assertEqual(page.locator("#workflow-tabs").get_attribute("aria-orientation"), "vertical")
            self.assertTrue(page.evaluate("""() => {
              const boxes = [...document.querySelectorAll('#workflow-tabs .workflow-tab')].map(node => node.getBoundingClientRect());
              return boxes.every((box, index) => box.width > 0 && box.height >= 44 &&
                (!index || (Math.abs(box.left - boxes[index-1].left) < 1 && box.top >= boxes[index-1].bottom)));
            }"""))
            for number in range(1, 5):
                page.locator(f"#tab-book-{number}").click()
                self.assertEqual(page.locator("#active-book").text_content(), f"Book {number}")
            page.locator("#language").scroll_into_view_if_needed()
            self.assertTrue(page.locator("#language").is_visible())
        folder = os.environ.get("PARALLEL_SCREENSHOT_DIR")
        if folder:
            target = Path(folder)
            target.mkdir(parents=True, exist_ok=True)
            page.locator("#language").select_option("vi")
            page.evaluate("""for (let number=1; number<=4; number++) {
              emitWorkflow('book-'+number,'process_started');
              emitWorkflow('book-'+number,'progress_changed',{done:number*2,total:10});
              emitWorkflow('book-'+number,'folder_progress_changed',{done:number*7,total:100});
            }""")
            page.set_viewport_size({"width": 1180, "height": 820})
            page.locator('#tab-book-1').click()
            page.evaluate("document.querySelector('.sidebar').scrollTop=0; window.scrollTo(0,0)")
            page.screenshot(path=target / "four-books-dark.png", full_page=True, animations="disabled")
            page.locator("#theme").select_option("light")
            page.set_viewport_size({"width": 900, "height": 620})
            page.evaluate("document.querySelector('.sidebar').scrollTop=0; window.scrollTo(0,0)")
            page.screenshot(path=target / "four-books-light-small.png", full_page=True, animations="disabled")

    def test_four_running_books_keep_drafts_logs_progress_and_controls_separate(self):
        page = self.page
        for number in range(1, 5):
            key = f'book-{number}'
            page.locator(f'#tab-{key}').click()
            page.locator('#source-folder').fill(f'D:/source-{number}')
            page.locator('#output-folder').fill(f'D:/output-{number}')
            page.locator('[data-mode="main"]').click()
            page.wait_for_function(f"calls.some(c=>c[0]==='start_batch' && c[1]==='{key}')")
            page.evaluate(f"""emitWorkflow('{key}','log_appended',{{text:'ONLY {key}'}});
              emitWorkflow('{key}','progress_changed',{{done:{number},total:10}});
              emitWorkflow('{key}','folder_progress_changed',{{done:{number*7},total:100}});""")
        self.assertEqual(page.evaluate("calls.filter(c=>c[0]==='start_batch').map(c=>c[1])"),
                         ['book-1', 'book-2', 'book-3', 'book-4'])
        for number in range(1, 5):
            key = f'book-{number}'
            with self.subTest(key=key):
                page.locator(f'#tab-{key}').click()
                self.assertEqual(page.locator('#source-folder').input_value(), f'D:/source-{number}')
                self.assertIn(f'ONLY {key}', page.locator('#log').text_content())
                for other in range(1, 5):
                    if other != number:
                        self.assertNotIn(f'ONLY book-{other}', page.locator('#log').text_content())
                self.assertIn(f'{number} / 10', page.locator('#progress-text').text_content())
                self.assertTrue(page.locator('#source-folder').is_disabled())
                page.evaluate(f"emitWorkflow('{key}','manual_action_required')")
                self.assertTrue(page.locator('#manual-banner').is_visible())
                page.locator('#continue').click()
                page.wait_for_function(f"calls.some(c=>c[0]==='continue' && c[1]==='{key}')")
        page.locator('#tab-book-3').click()
        page.locator('#stop').click()
        page.wait_for_function("calls.some(c=>c[0]==='stop_process' && c[1]==='book-3')")
        self.assertFalse(page.locator('#source-folder').is_disabled())
        for number in (1, 2, 4):
            page.locator(f'#tab-book-{number}').click()
            self.assertTrue(page.locator('#source-folder').is_disabled())
            self.assertIn(f'ONLY book-{number}', page.locator('#log').text_content())

    def test_new_books_keep_late_save_and_folder_response_with_origin(self):
        page = self.page
        page.locator('#tab-book-3').click()
        page.locator('#source-folder').fill('D:/source-3')
        page.locator('#output-folder').fill('D:/output-3')
        page.evaluate("window.deferSave='book-3'")
        page.locator('[data-mode="main"]').click()
        page.wait_for_function("typeof finishSave === 'function'")
        page.locator('#tab-book-4').click()
        page.locator('#source-folder').fill('D:/draft-4')
        page.evaluate("finishSave()")
        page.wait_for_function("calls.some(c=>c[0]==='start_batch' && c[1]==='book-3')")
        self.assertEqual(page.locator('#source-folder').input_value(), 'D:/draft-4')
        self.assertEqual(page.locator('#tab-book-4').get_attribute('aria-selected'), 'true')
        self.assertFalse(page.locator('#source-folder').is_disabled())
        page.locator('[data-folder="output"]').click()
        page.wait_for_function("typeof finishFolder === 'function'")
        page.locator('#tab-book-1').click()
        page.evaluate("finishFolder('D:/picked-4')")
        page.wait_for_function("sessions.get('book-4').draft.download_folder==='D:/picked-4'")
        self.assertEqual(page.locator('#output-folder').input_value(), 'D:/book-A/output')
        page.locator('#tab-book-4').click()
        self.assertEqual(page.locator('#output-folder').input_value(), 'D:/picked-4')
        self.assertEqual(page.locator('#source-folder').input_value(), 'D:/draft-4')

    def test_vertical_keyboard_wraps_and_sidebar_handles_long_account_names(self):
        page = self.page
        page.locator('#tab-book-1').focus()
        for key, expected in (('ArrowUp', 4), ('ArrowDown', 1), ('End', 4),
                              ('Home', 1), ('ArrowDown', 2), ('ArrowRight', 3), ('ArrowLeft', 2)):
            page.keyboard.press(key)
            self.assertEqual(page.evaluate('document.activeElement.id'), f'tab-book-{expected}')
            self.assertEqual(page.locator(f'#tab-book-{expected}').get_attribute('aria-selected'), 'true')
            self.assertEqual(page.locator('#workflow-panel').get_attribute('aria-labelledby'), f'tab-book-{expected}')
        page.evaluate("""for (const [id, target] of sessions) {
          target.settings.chatgpt_accounts[0].name = id + '-' + 'Tên tài khoản dài '.repeat(30);
        } renderSession();""")
        for width, height in ((900, 620), (1180, 820), (740, 820)):
            page.set_viewport_size({'width': width, 'height': height})
            self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth'))
            for number in range(1, 5):
                caption = page.locator(f'#tab-book-{number} .workflow-account')
                self.assertEqual(caption.get_attribute('title'), caption.text_content())
                self.assertEqual(caption.evaluate('node=>getComputedStyle(node).textOverflow'), 'ellipsis')


if __name__ == "__main__":
    unittest.main()
