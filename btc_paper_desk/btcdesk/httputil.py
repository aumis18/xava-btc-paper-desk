"""Tiny read-only HTTP helper. No auth headers are ever attached."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class HttpResult:
    source: str
    status: str
    http_status: Optional[int] = None
    data: Any = None
    error: Optional[str] = None

    def ok(self) -> bool:
        return self.status == "ok"


class HttpClient:
    def __init__(self, timeout: float = 20.0, opener: Any = None) -> None:
        self.timeout = timeout
        self._opener = opener

    def get(self, url: str, *, source: str) -> HttpResult:
        req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json", "User-Agent": "btc-paper-desk/0.1"})
        try:
            if self._opener is not None:
                raw = self._opener(req, timeout=self.timeout)
                status = 200
            else:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    raw = resp.read()
                    status = int(resp.status)
            if isinstance(raw, (bytes, bytearray)):
                text = raw.decode("utf-8")
            else:
                text = raw if isinstance(raw, str) else json.dumps(raw)
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                return HttpResult(source=source, status="unavailable", http_status=status, error="invalid_json")
            return HttpResult(source=source, status="ok", http_status=status, data=data)
        except urllib.error.HTTPError as exc:
            return HttpResult(source=source, status="unavailable", http_status=int(exc.code), error=f"http_{exc.code}")
        except Exception as exc:  # noqa: BLE001
            return HttpResult(source=source, status="unavailable", error=type(exc).__name__)
