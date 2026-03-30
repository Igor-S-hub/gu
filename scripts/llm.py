#!/usr/bin/env python3
"""Ollama LLM handler for the translation pipeline."""

from __future__ import annotations

import json
from typing import Callable

import requests


class LlmConnectionError(RuntimeError):
    """Raised when Ollama is unreachable."""


class LlmHandler:
    """
    Configurable wrapper around the Ollama generate API.

    System prompt, model, and inference options are fixed at construction.
    User prompt is supplied at each call via __call__.

    Parameters
    ----------
    system_prompt:
        Instruction context sent as the system message on every call.
    model:
        Ollama model tag (e.g. "qwen2.5:32b").
    options:
        Ollama inference options — merged on top of DEFAULT_OPTIONS,
        so you only need to pass the keys you want to override.
    url:
        Ollama API endpoint.
    stream:
        Whether to use streaming mode. When True the default on_token
        prints tokens to stdout as they arrive.
    on_token:
        Callback invoked for each token in streaming mode.
        Pass a no-op lambda to suppress output, or your own sink.
        Ignored when stream=False.
    """

    DEFAULT_OPTIONS: dict = {
        "temperature": 0.5,
        "top_p": 0.9,
        "num_predict": 8192,
        "num_ctx": 16384,
    }
    DEFAULT_URL = "http://localhost:11434/api/generate"
    DEFAULT_MODEL = "qwen2.5:32b"

    def __init__(
        self,
        system_prompt: str,
        *,
        model: str = DEFAULT_MODEL,
        options: dict | None = None,
        url: str = DEFAULT_URL,
        stream: bool = True,
        on_token: Callable[[str], None] | None = None,
    ) -> None:
        self.system_prompt = system_prompt
        self.model = model
        self.options = {**self.DEFAULT_OPTIONS, **(options or {})}
        self.url = url
        self.stream = stream
        self.on_token: Callable[[str], None] = on_token or (
            (lambda t: print(t, end="", flush=True)) if stream else (lambda t: None)
        )

    def __call__(self, user_prompt: str) -> str:
        """Generate a response for *user_prompt*.

        Returns the full response string.
        Raises LlmConnectionError if Ollama cannot be reached.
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
        except requests.exceptions.ConnectionError as exc:
            raise LlmConnectionError(
                f"Cannot connect to Ollama at {self.url}. "
                "Make sure the server is running."
            ) from exc

    # ── internals ────────────────────────────────────────────────────────────

    def _stream(self, payload: dict) -> str:
        resp = requests.post(self.url, json=payload, stream=True, timeout=600)
        resp.raise_for_status()
        parts: list[str] = []
        for line in resp.iter_lines():
            if not line:
                continue
            chunk = json.loads(line)
            token = chunk.get("response", "")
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
