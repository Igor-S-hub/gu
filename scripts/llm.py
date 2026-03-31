#!/usr/bin/env python3
"""Ollama LLM handler for the translation pipeline."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from typing import Callable

import requests


class LlmConnectionError(RuntimeError):
    """Raised when Ollama is unreachable and could not be auto-started."""


class LlmModelNotFoundError(RuntimeError):
    """Raised when the requested model is not available locally."""


class LlmCjkLeakError(RuntimeError):
    """Raised when CJK characters appear in model output during streaming."""


class LlmHandler:
    """
    Configurable wrapper around the Ollama generate API.

    System prompt, model, and inference options are fixed at construction.
    User prompt is supplied at each call via __call__.

    Ollama is started automatically at construction if it is not running.
    If the model is missing, LlmModelNotFoundError is raised with the pull command.

    Parameters
    ----------
    system_prompt:
        Instruction context sent as the system message on every call.
    model:
        Ollama model tag (e.g. "qwen2.5:32b").
    options:
        Ollama inference options passed as-is to the API (e.g. temperature, num_ctx).
    url:
        Ollama API endpoint.
    stream:
        Whether to use streaming mode. When True the default on_token
        prints tokens to stdout as they arrive.
    on_token:
        Callback invoked for each token in streaming mode.
        Pass a no-op lambda to suppress output, or your own sink.
        Ignored when stream=False.
    autostart_timeout:
        Seconds to wait for Ollama to become ready after auto-start.
    """

    DEFAULT_URL = "http://localhost:11434/api/generate"

    def __init__(
        self,
        system_prompt: str,
        *,
        model: str,
        options: dict | None = None,
        url: str = DEFAULT_URL,
        stream: bool = True,
        on_token: Callable[[str], None] | None = None,
        autostart_timeout: int = 15,
    ) -> None:
        self.system_prompt = system_prompt
        self.model = model
        self.options = options or {}
        self.url = url
        self.stream = stream
        self.on_token: Callable[[str], None] = on_token or (
            (lambda t: print(t, end="", flush=True)) if stream else (lambda t: None)
        )
        self.autostart_timeout = autostart_timeout
        # Derive health-check URL: strip /api/generate → http://host:port
        self._base_url = self.url.split("/api/")[0]
        self._ensure_ollama_running()

    def __call__(self, user_prompt: str) -> str:
        """Generate a response for *user_prompt*.

        Raises LlmModelNotFoundError if the model is missing locally.
        """
        payload = {
            "model": self.model,
            "system": self.system_prompt,
            "prompt": user_prompt,
            "stream": self.stream,
            "options": self.options,
        }
        try:
            if self.stream:
                return self._stream(payload)
            return self._request(payload)
        except requests.exceptions.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                raise LlmModelNotFoundError(
                    f"Model '{self.model}' not found locally.\n"
                    f"  ollama pull {self.model}"
                ) from exc
            raise

    def _health_url(self) -> str:
        return f"{self._base_url}/api/tags"

    def _is_running(self) -> bool:
        try:
            requests.get(self._health_url(), timeout=2)
            return True
        except requests.exceptions.ConnectionError:
            return False

    def _ensure_ollama_running(self) -> None:
        if self._is_running():
            return

        print("Ollama is not running, starting...", file=sys.stderr)
        try:
            subprocess.Popen(
                ["ollama", "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except FileNotFoundError:
            raise LlmConnectionError(
                "Ollama not found in PATH. Install it:\n"
                "  curl -fsSL https://ollama.com/install.sh | sh\n"
                "  https://ollama.com"
            )

        for _ in range(self.autostart_timeout):
            time.sleep(1)
            if self._is_running():
                print("Ollama is ready.", file=sys.stderr)
                return

        raise LlmConnectionError(
            f"Ollama did not respond within {self.autostart_timeout} seconds. "
            "Try starting it manually: ollama serve"
        )

    @staticmethod
    def _token_has_cjk(token: str) -> bool:
        return any(
            0x4E00 <= ord(ch) <= 0x9FFF or 0x3400 <= ord(ch) <= 0x4DBF
            for ch in token
        )

    def _stream(self, payload: dict) -> str:
        resp = requests.post(self.url, json=payload, stream=True, timeout=600)
        resp.raise_for_status()
        parts: list[str] = []
        for line in resp.iter_lines():
            if not line:
                continue
            chunk = json.loads(line)
            token = chunk.get("response", "")
            if token and self._token_has_cjk(token):
                resp.close()
                chars_so_far = len("".join(parts))
                raise LlmCjkLeakError(
                    f"CJK detected in stream after {chars_so_far} chars"
                )
            parts.append(token)
            self.on_token(token)
            if chunk.get("done"):
                break
        print()  # end the streamed line
        return "".join(parts)

    def _request(self, payload: dict) -> str:
        resp = requests.post(self.url, json=payload, timeout=600)
        resp.raise_for_status()
        return resp.json().get("response", "")
