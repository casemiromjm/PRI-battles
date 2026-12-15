"""Thin HTTP client for a local LLM served by Ollama"""

from typing import Any
import requests

from pri_battles.config import DEFAULT_LLM, OLLAMA_URL

class OllamaClient:
    def __init__(
        self,
        model: str = DEFAULT_LLM,
        base_url: str = OLLAMA_URL,
        num_ctx: int = 10240,
        think: bool = False,
        timeout: int = 1800,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.num_ctx = num_ctx
        self.think = think
        self.timeout = timeout

    def chat(self, system: str, user: str) -> str:
        """Send one system + user message and return the text of the answer."""
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "think": self.think,
            "stream": False,
            # fail instead of silently dropping documents when the prompt does not fit in num_ctx
            "truncate": False,
            # greedy decoding + fixed seed: as reproducible as a local LLM gets
            "options": {"temperature": 0, "seed": 42, "num_ctx": self.num_ctx},
        }

        try:
            r = requests.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
        except requests.ConnectionError as e:
            raise SystemExit(f"Ollama is not reachable at {self.base_url}. Start the Ollama app or run: ollama serve") from e
        except requests.Timeout as e:
            raise SystemExit(f"Ollama did not answer within {self.timeout}s (model {self.model})") from e

        if r.status_code == 404:
            raise SystemExit(f"Model {self.model!r} is not available. Download it with: ollama pull {self.model}")
        if not r.ok:
            raise SystemExit(f"POST {self.base_url}/api/chat failed ({r.status_code}):\n{r.text}")

        return r.json()["message"]["content"]
