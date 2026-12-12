"""LLM provider interface. Mistral (EU endpoint) now; a self-hosted model can implement the same
protocol later (spec G6)."""

import json
import os
from typing import Protocol


class LLMError(Exception):
    """Any failure to get a usable JSON reply from the provider."""


class LLM(Protocol):
    def complete_json(self, system: str, user: str) -> tuple[dict, dict]:
        """Return (parsed JSON object, usage {"prompt_tokens", "completion_tokens"})."""
        ...


class MistralLLM:
    def __init__(self, model: str = "mistral-small-latest", timeout: int = 30, client=None):
        self.model = model
        self.timeout = timeout
        self._client = client

    def _get_client(self):
        if self._client is None:
            key = os.environ.get("MISTRAL_API_KEY")
            if not key:
                raise LLMError("MISTRAL_API_KEY not set")
            from mistralai.client import Mistral

            # EU endpoint, consistent with the privacy promise.
            self._client = Mistral(api_key=key, server="eu", timeout_ms=self.timeout * 1000)
        return self._client

    def complete_json(self, system: str, user: str) -> tuple[dict, dict]:
        client = self._get_client()
        try:
            resp = client.chat.complete(
                model=self.model,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
                response_format={"type": "json_object"},
                temperature=0,
            )
            data = json.loads(resp.choices[0].message.content)
        except LLMError:
            raise
        except Exception as e:  # SDK, network, HTTP and JSON errors alike
            raise LLMError(type(e).__name__) from None
        if not isinstance(data, dict):
            raise LLMError("reply is not a JSON object")
        u = getattr(resp, "usage", None)
        usage = {"prompt_tokens": getattr(u, "prompt_tokens", 0) or 0,
                 "completion_tokens": getattr(u, "completion_tokens", 0) or 0}
        return data, usage
