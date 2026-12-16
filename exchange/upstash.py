from __future__ import annotations

import json
import urllib.request


class UpstashError(RuntimeError):
    pass


class UpstashClient:
    """Minimal sync client for the Upstash Redis REST API.

    Uses only the standard library so no extra dependency is needed.
    """

    def __init__(self, url: str, token: str) -> None:
        self._url = url.rstrip("/")
        self._token = token

    def command(self, *args: object) -> object:
        body = json.dumps(list(args)).encode("utf-8")
        request = urllib.request.Request(
            self._url,
            data=body,
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - network/HTTP failures
            raise UpstashError(f"Upstash request failed: {exc}") from exc
        if payload.get("error"):
            raise UpstashError(f"Upstash error: {payload['error']}")
        return payload.get("result")
