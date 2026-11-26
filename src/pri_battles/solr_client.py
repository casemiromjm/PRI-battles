"""Thin HTTP client for Solr"""

from typing import Any
import requests

from pri_battles.config import SOLR_URL, SOLR_CORE

class SolrClient:
    def __init__(self, base_url: str = SOLR_URL, core: str = SOLR_CORE, timeout: int = 30):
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

    def post():
        pass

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
