"""Xava chat client (primary path) with a labeled offline template fallback.

The official Xava Builders Challenge entry uses this client against the
OpenAI-compatible API:

- Base URL: https://xavainf.com/v1
- Auth:     Authorization: Bearer <key>
- Chat:     POST /v1/chat/completions
- Catalog:  GET  /v1/models  (public, no key)

A request is made ONLY when XAVA_API_KEY is set and non-empty. Otherwise
every call returns a caller-supplied template at $0. That template path is
an offline fallback only; it is not the challenge entry.

The spend cap defaults to $1 and is clamped so it can never exceed $10,
even if a larger value is configured. Every successful Xava call is
appended to a local spend ledger (never stores the API key).
"""

from __future__ import annotations

import json
import math
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

DEFAULT_BASE_URL = "https://xavainf.com/v1"
DEFAULT_MODEL = "openai/gpt-5-nano"
# List prices from GET /v1/models on 2026-11-23, USD per 1M tokens.
DEFAULT_INPUT_USD_PER_1M = 0.05
DEFAULT_OUTPUT_USD_PER_1M = 0.40
DEFAULT_SPEND_CAP_USD = 1.0
MAX_SPEND_CAP_USD = 10.0
# Conservative chars-per-token used only for the pre-flight estimate.
CHARS_PER_TOKEN = 3.0
PREFLIGHT_PADDING_TOKENS = 64
# gpt-5-nano uses ~128 reasoning tokens before visible text, so the completion
# budget must be well above the written-word target. Cloudflare also blocks
# Python's default urllib User-Agent (error 1010). Constrained prompts can use ~2k reasoning tokens, so the default cap is 4096.
DEFAULT_MAX_COMPLETION_TOKENS = 4096
DEFAULT_USER_AGENT = "xava-challenge-btcdesk/0.1"

# Challenge default plus a few cheap chat alternatives, in case /v1/models is offline.
KNOWN_PRICES: dict[str, dict[str, float]] = {
    "openai/gpt-5-nano": {"input_usd_per_1m": 0.05, "output_usd_per_1m": 0.40},
    "openai/gpt-4o-mini": {"input_usd_per_1m": 0.075, "output_usd_per_1m": 0.30},
    "meta/llama-3.2-3b-instruct": {"input_usd_per_1m": 0.0509, "output_usd_per_1m": 0.335},
    "meta/llama-3.2-1b-instruct": {"input_usd_per_1m": 0.027, "output_usd_per_1m": 0.201},
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def clamp_spend_cap(value: Optional[float]) -> float:
    """Default $1; never allow a cap above $10."""
    if value is None:
        return DEFAULT_SPEND_CAP_USD
    try:
        cap = float(value)
    except (TypeError, ValueError):
        return DEFAULT_SPEND_CAP_USD
    if not math.isfinite(cap) or cap < 0:
        return 0.0
    return min(cap, MAX_SPEND_CAP_USD)


def model_prices(model: str = DEFAULT_MODEL) -> dict[str, float]:
    """Return list prices for the chosen model (baked-in defaults)."""
    rec = KNOWN_PRICES.get(model) or KNOWN_PRICES[DEFAULT_MODEL]
    return {
        "model": model if model in KNOWN_PRICES else DEFAULT_MODEL,
        "input_usd_per_1m": float(rec["input_usd_per_1m"]),
        "output_usd_per_1m": float(rec["output_usd_per_1m"]),
        "as_of": "2026-11-23",
        "source": "https://xavainf.com/v1/models",
    }


def cost_from_tokens(
    input_tokens: int,
    output_tokens: int,
    *,
    input_usd_per_1m: float,
    output_usd_per_1m: float,
) -> float:
    return (max(0, input_tokens) / 1_000_000.0) * input_usd_per_1m + (
        max(0, output_tokens) / 1_000_000.0
    ) * output_usd_per_1m


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, int(math.ceil(len(text) / CHARS_PER_TOKEN)))


def estimate_call_cost(
    system: str,
    user: str,
    *,
    expected_output_tokens: int = 256,
    input_usd_per_1m: float = DEFAULT_INPUT_USD_PER_1M,
    output_usd_per_1m: float = DEFAULT_OUTPUT_USD_PER_1M,
) -> dict[str, Any]:
    input_tokens = estimate_tokens(system) + estimate_tokens(user) + PREFLIGHT_PADDING_TOKENS
    output_tokens = max(0, int(expected_output_tokens))
    usd = cost_from_tokens(
        input_tokens,
        output_tokens,
        input_usd_per_1m=input_usd_per_1m,
        output_usd_per_1m=output_usd_per_1m,
    )
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "usd": usd,
    }


def estimate_cost(
    *,
    model: str = DEFAULT_MODEL,
    calls_per_run: int,
    input_tokens_per_call: int,
    output_tokens_per_call: int,
    runs_per_day: int = 1,
) -> dict[str, Any]:
    """Expected spend at list price for a run and a day. Does not call the API."""
    prices = model_prices(model)
    per_call = cost_from_tokens(
        input_tokens_per_call,
        output_tokens_per_call,
        input_usd_per_1m=prices["input_usd_per_1m"],
        output_usd_per_1m=prices["output_usd_per_1m"],
    )
    per_run = per_call * max(0, int(calls_per_run))
    per_day = per_run * max(0, int(runs_per_day))
    return {
        "model": prices["model"],
        "input_usd_per_1m": prices["input_usd_per_1m"],
        "output_usd_per_1m": prices["output_usd_per_1m"],
        "price_as_of": prices["as_of"],
        "price_source": prices["source"],
        "calls_per_run": int(calls_per_run),
        "runs_per_day": int(runs_per_day),
        "input_tokens_per_call": int(input_tokens_per_call),
        "output_tokens_per_call": int(output_tokens_per_call),
        "usd_per_call": round(per_call, 8),
        "usd_per_run": round(per_run, 8),
        "usd_per_day": round(per_day, 8),
        "note": (
            "List price only. No request is sent unless XAVA_API_KEY is set. "
            "Xava currently has no free chat inference; the cheapest catalog top-up is $5."
        ),
    }


@dataclass
class LLMResult:
    text: str
    source: str  # "xava" | "template" | "template_spend_cap" | "template_error"
    model: Optional[str] = None
    cost_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    error: Optional[str] = None
    spent_usd: float = 0.0
    cap_usd: float = DEFAULT_SPEND_CAP_USD


@dataclass
class SpendLedger:
    """Append-only local spend file. Never stores the API key."""

    path: Path
    cap_usd: float = DEFAULT_SPEND_CAP_USD

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"spent_usd": 0.0, "calls": []}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"spent_usd": 0.0, "calls": [], "error": "ledger_unreadable"}
        if not isinstance(data, dict):
            return {"spent_usd": 0.0, "calls": []}
        data.setdefault("spent_usd", 0.0)
        data.setdefault("calls", [])
        return data

    def spent(self) -> float:
        try:
            return max(0.0, float(self._load().get("spent_usd") or 0.0))
        except (TypeError, ValueError):
            return 0.0

    def remaining(self) -> float:
        return max(0.0, self.cap_usd - self.spent())

    def can_afford(self, estimated_usd: float) -> bool:
        return (self.spent() + max(0.0, estimated_usd)) <= self.cap_usd + 1e-12

    def record(self, *, purpose: str, model: str, cost_usd: float, input_tokens: int, output_tokens: int) -> float:
        data = self._load()
        spent = max(0.0, float(data.get("spent_usd") or 0.0)) + max(0.0, float(cost_usd))
        data["spent_usd"] = spent
        calls = list(data.get("calls") or [])
        calls.append(
            {
                "at": _utc_now(),
                "purpose": purpose,
                "model": model,
                "cost_usd": round(float(cost_usd), 8),
                "input_tokens": int(input_tokens),
                "output_tokens": int(output_tokens),
            }
        )
        data["calls"] = calls
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return spent



def redact_secrets(text: str, *secrets: str) -> str:
    """Strip API keys (and short prefixes) from a string before logging it."""
    out = text or ""
    for secret in secrets:
        if not secret:
            continue
        out = out.replace(secret, "[REDACTED]")
        if len(secret) >= 20:
            out = out.replace(secret[:20], "[REDACTED]")
    return out


def format_request_error(exc: BaseException, *, api_key: str = "") -> str:
    """HTTP status and a short body snippet, with secrets removed. Safe to log."""
    if isinstance(exc, urllib.error.HTTPError):
        try:
            raw = exc.read()
        except Exception:
            raw = b""
        try:
            body = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
        except Exception:
            body = ""
        snippet = " ".join(redact_secrets(body, api_key).split())[:400]
        reason = redact_secrets(str(getattr(exc, "reason", "") or ""), api_key)
        msg = f"HTTPError {exc.code}"
        if reason:
            msg += f" {reason}"
        if snippet:
            msg += f": {snippet}"
        return msg
    return redact_secrets(f"{type(exc).__name__}: {exc}", api_key)


def _message_text(data: dict[str, Any]) -> str:
    """Extract visible assistant text from a chat.completions body."""
    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return ""
    content = (message or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(str(item.get("text") or item.get("content") or ""))
        return "".join(parts)
    return str(content or "")


class XavaLLM:
    """Chat completions against Xava (primary), or a deterministic template fallback."""

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        spend_cap_usd: Optional[float] = None,
        spend_path: Optional[Path] = None,
        opener: Any = None,
    ) -> None:
        key = api_key if api_key is not None else os.environ.get("XAVA_API_KEY", "")
        self.api_key = (key or "").strip()
        self.base_url = (base_url or os.environ.get("XAVA_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.model = model or os.environ.get("XAVA_MODEL") or DEFAULT_MODEL
        env_cap = os.environ.get("XAVA_SPEND_CAP_USD")
        raw_cap = spend_cap_usd if spend_cap_usd is not None else (float(env_cap) if env_cap else None)
        self.cap_usd = clamp_spend_cap(raw_cap)
        self.prices = model_prices(self.model)
        # If the caller asked for an unknown model, keep their id but use default prices.
        if self.model not in KNOWN_PRICES:
            self.prices = {
                **model_prices(DEFAULT_MODEL),
                "model": self.model,
                "source": "fallback_default_prices",
            }
        path = spend_path or Path(os.environ.get("XAVA_SPEND_PATH") or ".xava_spend.json")
        self.ledger = SpendLedger(Path(path), cap_usd=self.cap_usd)
        self._opener = opener  # injectable for tests; if set, used instead of urlopen

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def complete(
        self,
        *,
        system: str,
        user: str,
        fallback: str,
        purpose: str,
        expected_output_tokens: int = DEFAULT_MAX_COMPLETION_TOKENS,
        timeout: float = 30.0,
    ) -> LLMResult:
        """Return model text, or `fallback` when the key is missing, the cap is hit, or the call fails."""
        cap = self.cap_usd
        spent = self.ledger.spent()
        if not self.enabled:
            return LLMResult(text=fallback, source="template", spent_usd=spent, cap_usd=cap)

        # Do not send temperature: openai/gpt-5-nano only accepts the default (1).
        # Use max_completion_tokens (not max_tokens) with room for reasoning tokens.
        max_out = max(int(expected_output_tokens or 0), DEFAULT_MAX_COMPLETION_TOKENS)
        pre = estimate_call_cost(
            system,
            user,
            expected_output_tokens=max_out,
            input_usd_per_1m=self.prices["input_usd_per_1m"],
            output_usd_per_1m=self.prices["output_usd_per_1m"],
        )
        if not self.ledger.can_afford(pre["usd"]):
            return LLMResult(
                text=fallback,
                source="template_spend_cap",
                model=self.model,
                error="spend_cap_would_be_exceeded",
                spent_usd=spent,
                cap_usd=cap,
            )

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_completion_tokens": max_out,
        }
        body = json.dumps(payload).encode("utf-8")
        url = f"{self.base_url}/chat/completions"
        req = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": DEFAULT_USER_AGENT,
            },
        )
        try:
            if self._opener is not None:
                raw = self._opener(req, timeout=timeout)
            else:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = resp.read()
            data = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw)
        except Exception as exc:  # noqa: BLE001 — any transport failure falls back
            err = format_request_error(exc, api_key=self.api_key)
            print(f"Xava request failed ({purpose}): {err}", file=sys.stderr)
            return LLMResult(
                text=fallback,
                source="template_error",
                model=self.model,
                error=err,
                spent_usd=spent,
                cap_usd=cap,
            )

        text = _message_text(data)
        usage = data.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens") or usage.get("input_tokens") or pre["input_tokens"])
        out_tok = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
        details = usage.get("completion_tokens_details") or {}
        reasoning = details.get("reasoning_tokens")
        finish = None
        try:
            finish = (data.get("choices") or [{}])[0].get("finish_reason")
        except (IndexError, AttributeError, TypeError):
            finish = None
        if not text.strip():
            err = (
                "empty_model_content"
                + (f" finish_reason={finish}" if finish else "")
                + (f" reasoning_tokens={reasoning}" if reasoning is not None else "")
                + (f" completion_tokens={out_tok}" if out_tok else "")
            )
            print(f"Xava request failed ({purpose}): {err}", file=sys.stderr)
            new_spent = spent
            if in_tok or out_tok:
                new_spent = self.ledger.record(
                    purpose=purpose,
                    model=self.model,
                    cost_usd=cost_from_tokens(
                        in_tok,
                        out_tok,
                        input_usd_per_1m=self.prices["input_usd_per_1m"],
                        output_usd_per_1m=self.prices["output_usd_per_1m"],
                    ),
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                )
            return LLMResult(
                text=fallback,
                source="template_error",
                model=self.model,
                error=err,
                spent_usd=new_spent,
                cap_usd=cap,
                input_tokens=in_tok,
                output_tokens=out_tok,
            )

        usage = data.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens") or usage.get("input_tokens") or pre["input_tokens"])
        out_tok = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
        cost = cost_from_tokens(
            in_tok,
            out_tok,
            input_usd_per_1m=self.prices["input_usd_per_1m"],
            output_usd_per_1m=self.prices["output_usd_per_1m"],
        )
        new_spent = self.ledger.record(
            purpose=purpose,
            model=self.model,
            cost_usd=cost,
            input_tokens=in_tok,
            output_tokens=out_tok,
        )
        return LLMResult(
            text=text.strip(),
            source="xava",
            model=self.model,
            cost_usd=cost,
            input_tokens=in_tok,
            output_tokens=out_tok,
            spent_usd=new_spent,
            cap_usd=cap,
        )

def usage_record(result: LLMResult, purpose: str) -> dict[str, Any]:
    """One per-call cost row for logs and the demo spend report."""
    return {
        "purpose": purpose,
        "source": result.source,
        "model": result.model,
        "input_tokens": int(result.input_tokens or 0),
        "output_tokens": int(result.output_tokens or 0),
        "cost_usd": round(float(result.cost_usd or 0.0), 8),
        "error": result.error,
        "spent_usd": result.spent_usd,
        "cap_usd": result.cap_usd,
    }


def aggregate_usage(records: list[dict[str, Any]], *, cap_usd: float = DEFAULT_SPEND_CAP_USD) -> dict[str, Any]:
    """Sum a list of usage_record rows. Does not call the API."""
    total_usd = round(sum(float(r.get("cost_usd") or 0.0) for r in records), 8)
    spent_end = 0.0
    for r in records:
        if r.get("spent_usd") is not None:
            spent_end = float(r["spent_usd"])
    cap = float(cap_usd)
    if records and records[-1].get("cap_usd") is not None:
        cap = float(records[-1]["cap_usd"])
    return {
        "n_calls": len(records),
        "n_xava_calls": sum(1 for r in records if r.get("source") == "xava"),
        "input_tokens": sum(int(r.get("input_tokens") or 0) for r in records),
        "output_tokens": sum(int(r.get("output_tokens") or 0) for r in records),
        "usd": total_usd,
        "spent_usd": spent_end,
        "cap_usd": cap,
        "remaining_usd": round(max(0.0, cap - (spent_end or total_usd)), 8),
        "calls": records,
    }


def format_cost_log(usage: dict[str, Any]) -> str:
    lines = [
        "Xava cost log (paper entry; no request is implied by this printout alone):",
        f"  calls={usage.get('n_calls')} xava={usage.get('n_xava_calls')} "
        f"input_tokens={usage.get('input_tokens')} output_tokens={usage.get('output_tokens')} "
        f"usd=${usage.get('usd'):.8f} cap=${float(usage.get('cap_usd') or 0):.2f} "
        f"remaining=${float(usage.get('remaining_usd') or 0):.8f}",
    ]
    for row in usage.get("calls") or []:
        lines.append(
            f"  - {row.get('purpose')} source={row.get('source')} "
            f"in={row.get('input_tokens')} out={row.get('output_tokens')} "
            f"usd=${float(row.get('cost_usd') or 0):.8f}"
            + (f" error={row.get('error')}" if row.get("error") else "")
        )
    return "\n".join(lines) + "\n"
