import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "telegram-status.py"
SPEC = importlib.util.spec_from_file_location("telegram_status", SCRIPT)
TG = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TG)
TRANSPORT = TG.telegram_request


class TelegramStatusTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.environ = {
            "TG_STATUS_DIR": directory.name,
            "TELEGRAM_BOT_TOKEN": "test-bot-secret",
            "TELEGRAM_CHAT_ID": "test-chat",
            "GITHUB_REPOSITORY": "ditzz/VoidX-Arch",
            "GITHUB_RUN_ID": "123",
            "GITHUB_RUN_NUMBER": "42",
            "GITHUB_SHA": "abc123456789",
            "GITHUB_REF_NAME": "main",
        }
        self.path = Path(directory.name) / "state.json"
        # Every notification test is isolated from the actual Telegram API.
        api_patch = patch.object(TG, "telegram_request")
        self.api = api_patch.start()
        self.addCleanup(api_patch.stop)
        self.api.return_value = {"ok": True, "result": {"message_id": 99}}
        clock_patch = patch.object(TG.time, "time", return_value=1000)
        self.clock = clock_patch.start()
        self.addCleanup(clock_patch.stop)

    def notify(self, mode, **kwargs):
        TG.notify(mode, environ=self.environ, **kwargs)

    def test_one_message_is_edited_through_success_with_release_buttons(self):
        self.notify("init")
        self.clock.return_value = 1065
        self.notify("running", stage="Kompilasi", detail="CC kernel/sched/core.o", step=3)
        self.notify("success", kernel="7.3.8-voidx", release_url="https://github.com/ditzz/VoidX-Arch/releases/tag/test", detail="- Pangkas debug")
        calls = self.api.call_args_list
        self.assertEqual([call.args[1] for call in calls], ["sendMessage", "editMessageText", "editMessageText"])
        self.assertEqual(calls[1].args[2]["message_id"], 99)
        self.assertIn("3/5", calls[1].args[2]["text"])
        self.assertIn("01m 05s", calls[1].args[2]["text"])
        final = calls[2].args[2]
        self.assertIn("Build berhasil", final["text"])
        self.assertEqual(len(final["reply_markup"]["inline_keyboard"][0]), 2)
        self.assertTrue(final["link_preview_options"]["is_disabled"])

    def test_html_and_astral_unicode_stay_valid_and_bounded(self):
        self.environ["GITHUB_REPOSITORY"] = "<&>🛠" * 1000
        self.environ["GITHUB_REF_NAME"] = 'feature/<b>"&' * 1000
        for mode in ("init", "running", "success", "fail", "cancel"):
            with self.subTest(mode=mode):
                payload = TG.render(mode, {"stage": "<script>bad</script>" * 1000, "detail": "🛠<&>" * 10000, "kernel": "<&>" * 1000}, self.environ, 1000)
                root = ET.fromstring("<root>" + payload["text"] + "</root>")
                self.assertLessEqual(len("".join(root.itertext()).encode("utf-16-le")) // 2, 4096)
                self.assertIsNone(root.find(".//script"))
                self.assertTrue(payload["text"].endswith("</pre>"))

    def test_failure_keeps_error_tail_and_redacts_secrets_and_ansi(self):
        self.notify("init")
        detail = "old line\n" * 500 + "\x1b[31mfinal error <bad> test-bot-secret\x1b[0m"
        self.notify("fail", stage="Kompilasi", detail=detail, step=3)
        payload = self.api.call_args.args[2]
        self.assertIn("final error &lt;bad&gt; [redacted]", payload["text"])
        self.assertNotIn("test-bot-secret", payload["text"] + self.path.read_text())
        self.assertNotIn("\x1b", payload["text"])

    def test_generic_failure_reports_saved_stage_and_terminal_is_not_repeated(self):
        self.notify("running", stage="Publikasi", detail="Uploading", step=5)
        self.notify("fail")
        payload = self.api.call_args.args[2]
        self.assertIn("Publikasi", payload["text"])
        self.assertIn("Buka log build", payload["text"])
        self.assertNotIn("Uploading", payload["text"])
        self.notify("fail")
        self.notify("cancel")
        self.assertEqual(self.api.call_count, 2)

    def test_cancel_reports_stage_and_duration(self):
        self.notify("init")
        self.notify("running", stage="Kompilasi", step=3)
        self.clock.return_value = 1180
        self.notify("cancel")
        self.assertIn("Build dibatalkan", self.api.call_args.args[2]["text"])
        self.assertIn("03m 00s", self.api.call_args.args[2]["text"])
        self.assertEqual(json.loads(self.path.read_text())["status"], "cancel")

    def test_no_credentials_means_no_network_or_state(self):
        self.environ.pop("TELEGRAM_BOT_TOKEN")
        self.notify("init")
        self.api.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_lost_or_corrupt_state_recovers_with_current_stage(self):
        self.path.write_text("{broken")
        self.notify("running", stage="Konfigurasi", detail="Checking Kconfig", step=2)
        self.assertEqual(self.api.call_args.args[1], "sendMessage")
        self.assertIn("2/5", self.api.call_args.args[2]["text"])

    def test_deleted_message_is_replaced_once(self):
        self.notify("init")
        self.api.side_effect = [
            {"ok": False, "error_code": 400, "description": "Bad Request: message to edit not found"},
            {"ok": True, "result": {"message_id": 100}},
        ]
        self.notify("running", stage="Kompilasi", step=3)
        self.assertEqual(self.api.call_args.args[1], "sendMessage")
        self.assertNotIn("message_id", self.api.call_args.args[2])
        self.assertEqual(json.loads(self.path.read_text())["message_id"], 100)

    def test_unchanged_message_is_not_an_error(self):
        self.notify("init")
        self.api.return_value = {"ok": False, "error_code": 400, "description": "Bad Request: message is not modified"}
        with contextlib.redirect_stderr(io.StringIO()) as warnings:
            self.notify("running", stage="Kompilasi", step=3)
        self.assertEqual(warnings.getvalue(), "")
        self.assertEqual(self.api.call_count, 2)

    def test_rate_limit_defers_progress_without_sleeping_or_losing_stage(self):
        self.notify("init")
        self.api.return_value = {"ok": False, "error_code": 429, "parameters": {"retry_after": 30}}
        with contextlib.redirect_stderr(io.StringIO()):
            self.notify("running", stage="Kompilasi", step=3)
        self.clock.return_value = 1015
        self.notify("running", stage="Pengemasan", step=4)
        self.assertEqual(self.api.call_count, 2)
        self.assertEqual(json.loads(self.path.read_text())["step"], 4)
        self.clock.return_value = 1031
        self.api.return_value = {"ok": True, "result": {"message_id": 99}}
        self.notify("running", stage="Publikasi", step=5)
        self.assertEqual(self.api.call_count, 3)

    def test_failed_final_update_can_retry_specific_error_without_duplicates(self):
        self.notify("init")
        self.api.return_value = {}
        with contextlib.redirect_stderr(io.StringIO()):
            self.notify("fail", stage="Kompilasi", detail="specific compiler error", step=3)
        self.api.return_value = {"ok": True, "result": {"message_id": 99}}
        self.notify("fail")
        self.assertIn("specific compiler error", self.api.call_args.args[2]["text"])
        self.notify("fail")
        self.assertEqual(self.api.call_count, 3)

    def test_cli_without_credentials_is_safe_for_all_modes(self):
        for mode in ("init", "running", "success", "fail", "cancel"):
            result = subprocess.run([sys.executable, str(SCRIPT), mode], env={}, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_cli_preserves_log_lines_that_look_like_options(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--step", "3", "--", "fail", "Kompilasi", "--compiler-error <&>"],
            env={}, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_http_rate_limit_body_is_returned_to_the_state_machine(self):
        error = urllib.error.HTTPError(
            "https://api.telegram.org/botsecret/editMessageText", 429,
            "Too Many Requests", {},
            io.BytesIO(b'{"ok": false, "error_code": 429, "parameters": {"retry_after": 31}}'),
        )
        with patch.object(TG.urllib.request, "urlopen", side_effect=error):
            response = TRANSPORT("secret", "editMessageText", {})
        self.assertEqual(response["parameters"]["retry_after"], 31)

    def test_transport_uses_json_and_does_not_leak_network_error_url(self):
        # Test the real transport with urlopen mocked; no request leaves the test.
        with patch.object(TG.urllib.request, "urlopen", return_value=io.BytesIO(b'{"ok": true}')) as request:
            self.assertTrue(TRANSPORT("secret", "sendMessage", {"text": "<b>Build</b>"})["ok"])
            body = request.call_args.args[0]
            self.assertEqual(body.get_header("Content-type"), "application/json")
            self.assertEqual(json.loads(body.data)["text"], "<b>Build</b>")
        with patch.object(TG.urllib.request, "urlopen", side_effect=urllib.error.URLError("https://api.telegram.org/botsecret")):
            with contextlib.redirect_stderr(io.StringIO()) as output:
                self.assertEqual(TRANSPORT("secret", "sendMessage", {}), {})
            self.assertNotIn("secret", output.getvalue())


if __name__ == "__main__":
    unittest.main()
