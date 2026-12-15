"""Thin HTTP client for Solr"""

from typing import Any
import requests

from pri_battles.config import SOLR_URL, SOLR_BATTLES_CORE

class SolrClient:
    def __init__(self, base_url: str = SOLR_URL, core: str = SOLR_BATTLES_CORE, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.core = core
        self.core_url = f"{self.base_url}/{self.core}"
        self.timeout = timeout

    def _request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        """A Generic request method. Returns the Response object."""

        method = method.upper()
        kwargs.setdefault("timeout", self.timeout)

        try:
            r = requests.request(method, url, **kwargs)
        except requests.ConnectionError as e:
            raise SystemExit(f"Solr is not reachable at {self.base_url}. Start it with: docker compose up -d") from e

        if not r.ok:
            raise SystemExit(f"{method} {url} failed ({r.status_code}):\n{r.text}")

        return r

    def ping(self) -> bool:
        try:
            r = requests.get(f"{self.core_url}/admin/ping", timeout = 5)
            return r.ok
        except requests.ConnectionError:
            return False

    def ensure_core(self) -> None:
        """Checks whether the core(s) exists in Solr. If it doesn't, the program exit."""

        status = self._request("get", f"{self.base_url}/admin/cores", params={"action": "STATUS"}, timeout=5).json()['status']

        if self.core not in status:
            raise SystemExit(
                f"Core {self.core!r} does not exist. It is created by docker-compose.yaml: "
                "docker compose up -d --force-recreate"
            )

    def select(self, params: dict[str, Any]) -> dict[str, Any]:
        """Run a GET /select query and return the `response` block."""
        return self._request("get", f"{self.core_url}/select", params=params).json()["response"]

    def post_query(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Run a POST /select query (useful for large dense vector / kNN queries)."""

        return self._request("post", f"{self.core_url}/select", json=payload).json()["response"]

    def analyse_field_type(self, field_type: str, text: str) -> dict[str, Any]:
        """Run Solr's field analysis (/analysis/field) of `text` with a field type. POST, as texts can be long."""
        data = {"analysis.fieldtype": field_type, "analysis.fieldvalue": text, "wt": "json"}
        return self._request("post", f"{self.core_url}/analysis/field", data=data).json()

    def doc_freqs(self, field: str, terms: list[str]) -> tuple[int, dict[str, int]]:
        """(number of documents, document frequency of each indexed term in `field`), from the terms component."""
        data = {"terms.fl": field, "terms.list": ",".join(terms), "terms.stats": "true", "wt": "json"}
        resp = self._request("post", f"{self.core_url}/terms", data=data).json()
        flat = resp["terms"].get(field, [])
        return int(resp["indexstats"]["numDocs"]), dict(zip(flat[::2], flat[1::2]))

    def post(self, path: str, payload: Any, timeout: int = 60) -> dict[str, Any]:
        """POST JSON to a core endpoint (schema, config, update, ...). Returns a JSON."""
        return self._request("post", f"{self.core_url}/{path.lstrip('/')}", json=payload, timeout=timeout).json()

    def get(self, path: str, params: dict[str, Any] | None = None, timeout: int = 30) -> dict[str, Any]:
        """Run a GET request for the Core. Returns a JSON."""
        return self._request("get", f"{self.core_url}/{path.lstrip('/')}", params=params, timeout=timeout).json()

    def put(self, path: str, payload: Any, timeout: int = 30) -> dict[str, Any]:
        """Run a PUT request for the Core. Returns a JSON."""
        return self._request("put", f"{self.core_url}/{path.lstrip('/')}", json=payload, timeout=timeout).json()

    def delete(self, path: str, timeout: int = 30) -> None:
        """Run a DELETE request for the Core. Returns nothing."""
        self._request("delete", f"{self.core_url}/{path.lstrip('/')}", timeout=timeout)

    def reload(self) -> None:
        _ = self._request(
            "get",
            f"{self.base_url}/admin/cores",
            params={
                "action": "RELOAD",
                "core": self.core,
            },
            timeout=120,
        )

    def replace_docs(self, docs: list[dict[str, Any]], batch_size: int = 200) -> int:
        """Clear the core, index `docs` in batches. Return the new numFound"""

        # clear the core
        self.post("update?commit=true", {"delete": {"query": "*:*"}})

        for cur in range(0, len(docs), batch_size):
            batch = docs[cur : cur + batch_size]
            # if cur + batch_size >= len(docs) => done!
            commit = "true" if cur + batch_size >= len(docs) else "false"
            # this sends to lucene inside solr
            self.post(f"/update?commit={commit}", batch)

        r = self.select({
            "q": "*:*",
            "rows": 0
        })

        return r["numFound"]
