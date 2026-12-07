"""Minimal Stash plugin plumbing, standard library only: the raw-interface log
protocol and a GraphQL client built from the plugin's server_connection."""

from __future__ import annotations

import json
import sys
import urllib.request
from collections.abc import Callable, Iterator
from typing import Any

Transport = Callable[[str, dict], dict]  # (query, variables) -> response "data"


# --- logging: \x01<level>\x02<message> on stderr; "p" carries progress 0..1 ------------


def _emit(level: str, message: object) -> None:
    for line in str(message).splitlines() or [""]:
        print(f"\x01{level}\x02{line}", file=sys.stderr, flush=True)


def debug(message: object) -> None:
    _emit("d", message)


def info(message: object) -> None:
    _emit("i", message)


def warning(message: object) -> None:
    _emit("w", message)


def error(message: object) -> None:
    _emit("e", message)


def progress(fraction: float) -> None:
    _emit("p", f"{min(max(fraction, 0.0), 1.0):.4f}")


# --- GraphQL ------------------------------------------------------------------------


class StashError(RuntimeError):
    pass


def http_transport(server_connection: dict, timeout: float = 120) -> Transport:
    """Transport for the Stash that started the plugin (authenticated by its session cookie)."""
    host = server_connection.get("Host") or "localhost"
    if host in ("0.0.0.0", "::"):
        host = "localhost"
    url = f"{server_connection.get('Scheme', 'http')}://{host}:{server_connection['Port']}/graphql"
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    cookie = server_connection.get("SessionCookie") or {}
    if cookie.get("Name"):
        headers["Cookie"] = f"{cookie['Name']}={cookie['Value']}"

    def send(query: str, variables: dict) -> dict:
        body = json.dumps({"query": query, "variables": variables}).encode()
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.load(response)
        if payload.get("errors"):
            raise StashError("; ".join(e.get("message", str(e)) for e in payload["errors"]))
        return payload["data"]

    return send


class Stash:
    def __init__(self, transport: Transport):
        self.call = lambda query, variables=None: transport(query, variables or {})

    def paged(self, query: str, variables: dict, path: tuple[str, str], per_page: int = 1000) -> Iterator[dict]:
        """Yield every item of a find query. `query` takes $filter; `path` is (field, list key)."""
        page = 1
        while True:
            filt = {"page": page, "per_page": per_page, "sort": "id", "direction": "ASC"}
            result = self.call(query, {**variables, "filter": filt})[path[0]]
            yield from result[path[1]]
            if page * per_page >= result["count"]:
                return
            page += 1

    def plugin_settings(self, plugin_id: str) -> dict[str, Any]:
        return self.call("{ configuration { plugins } }")["configuration"]["plugins"].get(plugin_id) or {}

    def ffmpeg_path(self) -> str:
        general = self.call("{ configuration { general { ffmpegPath } } }")["configuration"]["general"]
        return general.get("ffmpegPath") or "ffmpeg"

    def set_fingerprint(self, file_id: str, fp_type: str, value: str | None) -> None:
        self.call(
            "mutation F($i: FileSetFingerprintsInput!) { fileSetFingerprints(input: $i) }",
            {"i": {"id": file_id, "fingerprints": [{"type": fp_type, "value": value}]}},
        )
