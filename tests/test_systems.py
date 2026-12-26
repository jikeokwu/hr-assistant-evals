import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hreval.systems import (AnthropicApiModel, ClaudeCliModel, CommandModel, FakeModel, ModelError,
                            make_model)

# A stand-in for the claude binary. It prints what the real tool prints in JSON mode.
FAKE_CLAUDE = """#!{python}
import json, sys
args = sys.argv[1:]
prompt = sys.stdin.read()
model = args[args.index("--model") + 1]
system = args[args.index("--system-prompt") + 1]
if "FAIL" in prompt:
    print(json.dumps({{"is_error": True, "subtype": "error", "result": "boom"}})); sys.exit(1)
if "GARBAGE" in prompt:
    print("not json"); sys.exit(0)
served = "claude-other-1" if "SWAP" in prompt else model
stop = "max_tokens" if "LONG" in prompt else "end_turn"
print(json.dumps({{"is_error": False, "subtype": "success", "stop_reason": stop,
    "result": "echo:" + system + "|" + prompt + "|tools=" + repr(args[args.index("--tools") + 1]),
    "modelUsage": {{served: {{}}}}, "total_cost_usd": 0.001, "duration_api_ms": 12,
    "usage": {{"input_tokens": 2, "cache_creation_input_tokens": 10, "output_tokens": 5}}}}))
"""


class CommandModelTest(unittest.TestCase):
    def test_sends_json_on_stdin_and_reads_stdout(self):
        script = "import json,sys; d=json.load(sys.stdin); print(d['system'].upper() + ':' + d['prompt'])"
        model = CommandModel(f'{sys.executable} -c "{script}"')
        self.assertEqual(model.complete("sys", "hello").text, "SYS:hello")

    def test_nonzero_exit_is_a_model_error(self):
        model = CommandModel(f'{sys.executable} -c "import sys; sys.exit(3)"')
        with self.assertRaises(ModelError):
            model.complete("s", "p")


class ClaudeCliModelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.binary = Path(self.tmp.name) / "claude"
        self.binary.write_text(FAKE_CLAUDE.format(python=sys.executable))
        self.binary.chmod(self.binary.stat().st_mode | stat.S_IEXEC)
        self.model = ClaudeCliModel("claude-test-1", binary=str(self.binary))

    def tearDown(self):
        self.tmp.cleanup()

    def test_passes_system_prompt_question_and_no_tools(self):
        completion = self.model.complete("SYSTEM", "QUESTION")
        self.assertEqual(completion.text, "echo:SYSTEM|QUESTION|tools=''")
        self.assertEqual(completion.model, "claude-test-1")
        self.assertEqual(completion.usage["input_tokens"], 12)
        self.assertEqual(completion.usage["cost_usd"], 0.001)

    def test_error_garbage_truncation_and_wrong_model(self):
        for prompt, kind in (("FAIL", "harness"), ("GARBAGE", "harness"),
                             ("LONG", "truncated"), ("SWAP", "model_mismatch")):
            with self.assertRaises(ModelError) as caught:
                self.model.complete("s", prompt)
            self.assertEqual(caught.exception.kind, kind, prompt)

    def test_missing_binary_is_a_model_error(self):
        with self.assertRaises(ModelError):
            ClaudeCliModel("m", binary=str(Path(self.tmp.name) / "absent")).complete("s", "p")


class AnthropicApiModelTest(unittest.TestCase):
    def reply(self, body):
        response = mock.MagicMock()
        response.__enter__.return_value = io.BytesIO(json.dumps(body).encode())
        return response

    def test_requires_a_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ModelError):
                AnthropicApiModel("claude-haiku-5-5").complete("s", "p")

    def test_request_shape_and_response_parsing(self):
        body = {"model": "claude-haiku-5-5", "stop_reason": "end_turn",
                "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": " 25 days. "}],
                "usage": {"input_tokens": 40, "output_tokens": 6}}
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}), \
                mock.patch("urllib.request.urlopen", return_value=self.reply(body)) as urlopen:
            completion = AnthropicApiModel("claude-haiku-5-5").complete("SYSTEM", "QUESTION")
        request = urlopen.call_args.args[0]
        sent = json.loads(request.data)
        self.assertEqual(request.full_url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(request.get_header("X-api-key"), "test-key")
        self.assertEqual(request.get_header("Anthropic-version"), "2026-10-21")
        self.assertEqual(sent["system"], "SYSTEM")
        self.assertEqual(sent["messages"], [{"role": "user", "content": "QUESTION"}])
        self.assertNotIn("temperature", sent)
        self.assertEqual((completion.text, completion.model), ("25 days.", "claude-haiku-5-5"))

    def test_truncated_and_refused_replies_are_errors(self):
        for stop, kind in (("max_tokens", "truncated"), ("refusal", "refused")):
            body = {"model": "claude-haiku-5-5", "stop_reason": stop, "content": []}
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}), \
                    mock.patch("urllib.request.urlopen", return_value=self.reply(body)):
                with self.assertRaises(ModelError) as caught:
                    AnthropicApiModel("claude-haiku-5-5").complete("s", "p")
            self.assertEqual(caught.exception.kind, kind)


class MakeModelTest(unittest.TestCase):
    def test_specs(self):
        self.assertIsInstance(make_model("fake"), FakeModel)
        self.assertIsInstance(make_model("cmd:./bot.sh --flag"), CommandModel)
        self.assertEqual(make_model("claude-cli:claude-haiku-5-5").model, "claude-haiku-5-5")
        self.assertEqual(make_model("anthropic:claude-haiku-5-5").model, "claude-haiku-5-5")
        for bad in ("", "claude-cli", "gpt:x"):
            with self.assertRaises(ValueError):
                make_model(bad)

    def test_offline_fake_repeats_excerpts_or_declines(self):
        model = make_model("fake")
        grounded = "Reference excerpts from public web pages:\n\n[1] u\nFACT\n\nQuestion: q\n\nAnswer."
        self.assertEqual(model.complete("s", grounded).text, "[1] u\nFACT")
        self.assertEqual(model.complete("s", "Question: q").text, "I do not know.")


if __name__ == "__main__":
    unittest.main()
