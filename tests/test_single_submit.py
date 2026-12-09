import unittest
from unittest.mock import Mock, patch, call

import run_chatgpt_batch as standard
import run_chatgpt_batch_books34 as books


class SingleSubmitTests(unittest.TestCase):
    def test_click_timeout_never_causes_second_click(self):
        for confirmed in (True, False):
            page = Mock()
            click = Mock(side_effect=TimeoutError("ElementHandle.click"))
            with self.subTest(confirmed=confirmed), patch.object(
                standard.composer, "require_single_attachment"
            ) as check_attachment, patch.multiple(
                standard, SERVICE="chatgpt", sleep=Mock(), wait_if_cloudflare=Mock(),
                wait_prompt_ready=Mock(return_value=True), count_submitted_prompt=Mock(return_value=0),
                safe_click_prompt=Mock(), clear_prompt_box=Mock(), fill_prompt_box=Mock(),
                get_prompt_text=Mock(return_value=standard.PROMPT_CHEP_LAI),
                click_send_button=click, verify_prompt_sent=Mock(return_value=confirmed),
            ):
                if confirmed:
                    self.assertTrue(standard.send_prompt(page, standard.PROMPT_CHEP_LAI))
                else:
                    with self.assertRaisesRegex(RuntimeError, "tránh gửi trùng"):
                        standard.send_prompt(page, standard.PROMPT_CHEP_LAI)
                check_attachment.assert_called_once_with(page)
                click.assert_called_once_with(page)

    def test_response_timeout_stops_at_current_step(self):
        for worker in (standard, books):
            for results in ([False], [True, False]):
                page, send, wait = Mock(), Mock(), Mock(side_effect=results)
                with self.subTest(worker=worker.__name__, results=results), patch.multiple(
                    worker, get_assistant_response_signature=Mock(return_value={"count": 1}),
                    send_prompt=send, wait_response_after_send=wait, sleep=Mock(),
                ):
                    if worker is standard and results == [False]:
                        with self.assertRaisesRegex(standard.TranscriptionNotConfirmedError, "chép lại nguyên văn"):
                            worker.run_dich_step(page)
                    else:
                        self.assertFalse(worker.run_dich_step(page))
                    expected = [call(page, worker.PROMPT_CHEP_LAI), call(page, worker.PROMPT_DICH)]
                    self.assertEqual(send.call_args_list, expected[:len(results)])
                    for invocation in wait.call_args_list:
                        self.assertFalse(invocation.kwargs.get("resend_text"))
