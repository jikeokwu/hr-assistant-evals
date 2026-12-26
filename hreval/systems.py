"""Pluggable models. The same interface serves the system under test and the judge.

A model is any object with a ``name`` and a ``complete(system, prompt)`` method
that returns a ``Completion``. Four adapters ship here:

- ``FakeModel``       a Python function, for tests and for the offline smoke run
- ``CommandModel``    any executable: JSON on stdin, the answer on stdout
- ``ClaudeCliModel``  the local ``claude -p`` command line tool
- ``AnthropicApiModel`` the Claude Messages API, with ANTHROPIC_API_KEY
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2026-10-21"


class ModelError(RuntimeError):
    """The model call did not produce a usable answer (an infrastructure failure).

    ``kind`` is one of: harness, timeout, truncated, refused, model_mismatch.
    """

    def __init__(self, message: str, kind: str = "harness"):
        super().__init__(message)
        self.kind = kind


@dataclass
class Completion:
    text: str
    model: str
    latency_s: float = 0.0
    usage: dict = field(default_factory=dict)


class FakeModel:
    """Wrap a function ``fn(system, prompt) -> str``. Makes no network call."""

    def __init__(self, fn, name: str = "fake"):
        self.fn = fn
        self.name = name
        self.calls = 0

    def complete(self, system: str, prompt: str) -> Completion:
        self.calls += 1
        return Completion(text=self.fn(system, prompt), model=self.name)


class CommandModel:
    """Run a command. It receives {"system": ..., "prompt": ...} as JSON on stdin
    and must print the answer on stdout."""

    def __init__(self, command: str, timeout: int = 180):
        self.command = command
        self.name = f"cmd:{command}"
        self.timeout = timeout

    def complete(self, system: str, prompt: str) -> Completion:
        payload = json.dumps({"system": system, "prompt": prompt})
        started = time.monotonic()
        try:
            proc = subprocess.run(
                shlex.split(self.command), input=payload, capture_output=True,
                text=True, timeout=self.timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise ModelError(f"command timed out after {self.timeout}s", "timeout") from exc
        except OSError as exc:
            raise ModelError(f"command did not start: {exc}") from exc
        if proc.returncode != 0:
            raise ModelError(f"command exited {proc.returncode}: {proc.stderr.strip()[:300]}")
        return Completion(proc.stdout.strip(), self.name, time.monotonic() - started)


class ClaudeCliModel:
    """Call ``claude -p`` with a replaced system prompt, no tools and no user settings.

    ``--safe-mode`` keeps CLAUDE.md files, plugins, hooks and MCP servers out of
    the call, and the working directory is an empty temporary folder, so the
    model sees only the system prompt and the question.
    """

    def __init__(self, model: str, timeout: int = 180, binary: str = "claude"):
        self.model = model
        self.name = f"claude-cli:{model}"
        self.timeout = timeout
        self.binary = binary

    def complete(self, system: str, prompt: str) -> Completion:
        command = [
            self.binary, "-p", "--model", self.model, "--output-format", "json",
            "--system-prompt", system, "--tools", "", "--safe-mode",
            "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
        ]
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="hreval-") as workdir:
            try:
                proc = subprocess.run(
                    command, input=prompt, capture_output=True, text=True,
                    timeout=self.timeout, cwd=workdir,
                )
            except subprocess.TimeoutExpired as exc:
                raise ModelError(f"claude timed out after {self.timeout}s", "timeout") from exc
            except OSError as exc:
                raise ModelError(f"claude did not start: {exc}") from exc
        latency = time.monotonic() - started
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            detail = (proc.stderr or proc.stdout).strip()[:300]
            raise ModelError(f"claude exited {proc.returncode} without JSON: {detail}") from exc
        if data.get("is_error") or data.get("subtype") != "success":
            raise ModelError(f"claude reported an error: {str(data.get('result'))[:300]}")
        if data.get("stop_reason") == "max_tokens":
            raise ModelError("the answer was cut off at the output limit", "truncated")
        if data.get("stop_reason") == "refusal":
            raise ModelError("the model declined the request (stop_reason refusal)", "refused")
        served = sorted((data.get("modelUsage") or {}).keys())
        if self.model.startswith("claude-") and served and self.model not in served:
            raise ModelError(f"asked for {self.model}, served by {served}", "model_mismatch")
        usage = data.get("usage") or {}
        return Completion(
            text=(data.get("result") or "").strip(),
            model=",".join(served) or self.model,
            latency_s=latency,
            usage={
                "input_tokens": usage.get("input_tokens", 0)
                + usage.get("cache_creation_input_tokens", 0)
                + usage.get("cache_read_input_tokens", 0),
                "output_tokens": usage.get("output_tokens", 0),
                "cost_usd": data.get("total_cost_usd"),
                "api_ms": data.get("duration_api_ms"),
            },
        )


class AnthropicApiModel:
    """Call the Claude Messages API over HTTPS with the standard library.

    Reads the key from ANTHROPIC_API_KEY. No sampling parameters are sent,
    because current models reject non-default values.
    """

    def __init__(self, model: str, timeout: int = 180, max_tokens: int = 16000):
        self.model = model
        self.name = f"anthropic:{model}"
        self.timeout = timeout
        self.max_tokens = max_tokens

    def complete(self, system: str, prompt: str) -> Completion:
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise ModelError("ANTHROPIC_API_KEY is not set")
        body = json.dumps({
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }).encode("utf-8")
        request = urllib.request.Request(API_URL, data=body, method="POST", headers={
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": API_VERSION,
        })
        started = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise ModelError(f"API returned HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise ModelError(f"API call failed: {exc}", "timeout") from exc
        stop = data.get("stop_reason")
        if stop == "max_tokens":
            raise ModelError("the answer was cut off at max_tokens", "truncated")
        if stop == "refusal":
            raise ModelError("the model declined the request (stop_reason refusal)", "refused")
        if data.get("model") and not data["model"].startswith(self.model):
            raise ModelError(f"asked for {self.model}, served by {data['model']}", "model_mismatch")
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        usage = data.get("usage") or {}
        return Completion(
            text=text.strip(),
            model=data.get("model", self.model),
            latency_s=time.monotonic() - started,
            usage={
                "input_tokens": usage.get("input_tokens", 0)
                + usage.get("cache_creation_input_tokens", 0)
                + usage.get("cache_read_input_tokens", 0),
                "output_tokens": usage.get("output_tokens", 0),
            },
        )


def _fake_answer(system: str, prompt: str) -> str:
    """Offline stand-in: repeat the excerpts when there are any, else decline."""
    marker = "Reference excerpts from public web pages:\n\n"
    if prompt.startswith(marker):
        return prompt[len(marker):].split("\n\nQuestion:")[0]
    return "I do not know."


def make_model(spec: str):
    """Build a model from a spec: fake, cmd:<command>, claude-cli:<model>, anthropic:<model>."""
    kind, _, rest = spec.partition(":")
    if kind == "fake":
        return FakeModel(_fake_answer, name="fake")
    if kind == "cmd" and rest:
        return CommandModel(rest)
    if kind == "claude-cli" and rest:
        return ClaudeCliModel(rest)
    if kind == "anthropic" and rest:
        return AnthropicApiModel(rest)
    raise ValueError(
        f"unknown model spec {spec!r}: use fake, cmd:<command>, "
        "claude-cli:<model> or anthropic:<model>"
    )
