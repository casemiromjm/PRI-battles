"""Thin HTTP client for Solr"""
import json

from typing import Any
import requests

from pri_battles.config import SOLR_URL, SOLR_BATTLES_CORE

class SolrClient:
    def __init__(self, base_url: str = SOLR_URL, core: str = SOLR_BATTLES_CORE, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.core = core
        self.core_url = f"{self.base_url}/{self.core}"
        self.timeout = timeout

    def ping(self) -> bool:
        try:
            r = requests.get(f"{self.core_url}/admin/ping", timeout = 5)
            return r.ok
        except requests.ConnectionError:
            return False

    def select(self, params: dict[str, Any]) -> dict[str, Any]:
        """Run a GET /select query and return the `response` block."""
        try:
            r = requests.get(f"{self.core_url}/select", params=params, timeout=self.timeout)
        except requests.ConnectionError as e:
            raise SystemExit(
                f"Solr is not reachable at {self.base_url}. Start it with ./startup.sh"
            ) from e

        r.raise_for_status()
        return r.json()["response"]

    def post_query(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Run a POST /select query (useful for large dense vector / kNN queries)."""
        try:
            r = requests.post(f"{self.core_url}/select", json=payload, timeout=self.timeout)
        except requests.ConnectionError as e:
            raise SystemExit(
                f"Solr is not reachable at {self.base_url}. Start it with ./startup.sh"
            ) from e

        r.raise_for_status()
        return r.json()["response"]

    def post(self, path: str, payload: Any, timeout: int = 60) -> dict[str, Any]:
        """POST JSON to a core endpoint (schema, config, update, ...)."""
        url = f"{self.core_url}/{path.lstrip('/')}"
        r = requests.post(url, json=payload, timeout=timeout)

        if not r.ok:
            raise SystemExit(f"POST {url} failed ({r.status_code}):\n{r.text}")

        return r.json()

    def reload(self) -> None:
        r = requests.get(
            f"{self.base_url}/admin/cores",
            params={
                "action": "RELOAD",
                "core": self.core,
            },
            timeout=120,
        )

        if not r.ok:
            raise SystemExit(f"Reloading core {self.core} failed ({r.status_code}):\n{r.text}")
