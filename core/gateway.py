"""
The Ashoka-10 Engine (A10) - Hardened Multi-Model REST Gateway
Supports Gemini, Anthropic, and OpenAI with:
- Config-driven models, timeouts, and pricing estimates
- Exponential backoff retries on transient HTTP/network failures
- Clear classification for missing API keys, auth failures, and quota errors
- Thread-safe disk response caching and per-run token/cost tracking
- Deterministic offline fallback when no API key is configured
"""

import json
import os
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests
from dotenv import load_dotenv

from core.cache import ResponseCache
from core.config import PROJECT_ROOT, load_channels, load_settings

load_dotenv(PROJECT_ROOT / ".env")

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class GatewayError(RuntimeError):
    """Structured gateway failure with error category."""

    def __init__(self, category: str, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.category = category
        self.status_code = status_code


@dataclass
class RunUsageTracker:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    api_calls: int = 0
    cache_hits: int = 0
    fallback_calls: int = 0
    providers_used: List[str] = field(default_factory=list)
    models_used: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def record(
        self,
        provider: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
        cached: bool = False,
        fallback: bool = False,
    ) -> None:
        with self._lock:
            self.prompt_tokens += int(prompt_tokens)
            self.completion_tokens += int(completion_tokens)
            self.total_tokens += int(prompt_tokens) + int(completion_tokens)
            self.estimated_cost_usd = round(self.estimated_cost_usd + float(cost_usd), 8)
            if fallback:
                self.fallback_calls += 1
            elif cached:
                self.cache_hits += 1
            else:
                self.api_calls += 1
            if provider and provider not in self.providers_used:
                self.providers_used.append(provider)
            if model and model not in self.models_used:
                self.models_used.append(model)

    def record_error(self, message: str) -> None:
        with self._lock:
            if message not in self.errors:
                self.errors.append(message)

    def to_dict(self) -> Dict[str, Any]:
        with self._lock:
            if self.api_calls > 0 and self.fallback_calls == 0:
                mode = "live_api"
            elif self.cache_hits > 0 and self.api_calls == 0 and self.fallback_calls == 0:
                mode = "cached_api"
            elif self.api_calls > 0 and self.fallback_calls > 0:
                mode = "hybrid_fallback"
            else:
                mode = "deterministic_fallback"
            return {
                "mode": mode,
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
                "estimated_cost_usd": round(self.estimated_cost_usd, 6),
                "api_calls": self.api_calls,
                "cache_hits": self.cache_hits,
                "fallback_calls": self.fallback_calls,
                "providers_used": list(self.providers_used),
                "models_used": list(self.models_used),
                "errors": list(self.errors),
            }


def _safe_print(msg: str) -> None:
    try:
        print(msg)
    except UnicodeEncodeError:
        print(msg.encode("ascii", errors="replace").decode("ascii"))


class DirectModelGateway:
    def __init__(
        self,
        offline_only: bool = False,
        strict_api: bool = False,
        sleep_fn: Optional[Callable[[float], None]] = None,
        cache: Optional[ResponseCache] = None,
    ):
        load_dotenv(PROJECT_ROOT / ".env")
        self.settings = load_settings()
        self.gw_cfg = self.settings["gateway"]
        self.channels_cfg = load_channels()

        self.gemini_key = self._clean_key(os.getenv("GEMINI_API_KEY"))
        self.anthropic_key = self._clean_key(os.getenv("ANTHROPIC_API_KEY"))
        self.openai_key = self._clean_key(os.getenv("OPENAI_API_KEY"))
        self.default_frontier_model = (os.getenv("DEFAULT_FRONTIER_MODEL") or "").strip()

        self.offline_only = offline_only
        self.strict_api = strict_api
        self._sleep = sleep_fn or time.sleep

        self.timeout_seconds = float(self.gw_cfg.get("timeout_seconds", 25))
        self.max_retries = int(self.gw_cfg.get("max_retries", 3))
        self.backoff_base = float(self.gw_cfg.get("backoff_base_seconds", 1.0))
        self.backoff_max = float(self.gw_cfg.get("backoff_max_seconds", 8.0))
        self.cache_enabled = bool(self.gw_cfg.get("cache_enabled", True))
        self.cache = cache or ResponseCache(
            namespace="gateway",
            ttl_seconds=int(self.gw_cfg.get("cache_ttl_seconds", 86400)),
        )
        self.usage = RunUsageTracker()

    @staticmethod
    def _clean_key(val: Optional[str]) -> Optional[str]:
        if not val:
            return None
        cleaned = val.strip()
        if cleaned.startswith("your_") and cleaned.endswith("_here"):
            return None
        return cleaned or None

    def reset_run_usage(self) -> None:
        self.usage = RunUsageTracker()

    def get_run_usage(self) -> Dict[str, Any]:
        return self.usage.to_dict()

    def _estimate_cost(self, model: str, prompt_tokens: int, completion_tokens: int) -> float:
        pricing = self.gw_cfg.get("pricing_per_1m_tokens_usd", {})
        rates = pricing.get(model)
        if not rates:
            return 0.0
        in_cost = (prompt_tokens / 1_000_000.0) * float(rates.get("input", 0.0))
        out_cost = (completion_tokens / 1_000_000.0) * float(rates.get("output", 0.0))
        return round(in_cost + out_cost, 8)

    def _provider_order(self) -> List[Tuple[str, str, Optional[str]]]:
        models_cfg = self.gw_cfg.get("models", {})
        gemini_model = models_cfg.get("gemini", "gemini-2.0-flash")
        anthropic_model = models_cfg.get("anthropic", "claude-3-7-sonnet-20250219")
        openai_model = models_cfg.get("openai", "gpt-4o")

        pref = self.default_frontier_model
        if pref:
            low = pref.lower()
            if low.startswith("gemini/") or "gemini" in low:
                gemini_model = pref.split("/", 1)[-1]
                order = [
                    ("gemini", gemini_model, self.gemini_key),
                    ("anthropic", anthropic_model, self.anthropic_key),
                    ("openai", openai_model, self.openai_key),
                ]
            elif "claude" in low or low.startswith("anthropic/"):
                anthropic_model = pref.split("/", 1)[-1]
                order = [
                    ("anthropic", anthropic_model, self.anthropic_key),
                    ("gemini", gemini_model, self.gemini_key),
                    ("openai", openai_model, self.openai_key),
                ]
            elif "gpt" in low or "o1" in low or low.startswith("openai/"):
                openai_model = pref.split("/", 1)[-1]
                order = [
                    ("openai", openai_model, self.openai_key),
                    ("gemini", gemini_model, self.gemini_key),
                    ("anthropic", anthropic_model, self.anthropic_key),
                ]
            else:
                order = [
                    ("gemini", gemini_model, self.gemini_key),
                    ("anthropic", anthropic_model, self.anthropic_key),
                    ("openai", openai_model, self.openai_key),
                ]
        else:
            order = [
                ("gemini", gemini_model, self.gemini_key),
                ("anthropic", anthropic_model, self.anthropic_key),
                ("openai", openai_model, self.openai_key),
            ]
        return order

    def _request_with_retry(
        self,
        provider: str,
        url: str,
        headers: Optional[Dict[str, str]],
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = requests.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout_seconds,
                )
                if resp.status_code == 200:
                    return resp.json()

                body_preview = (resp.text or "")[:240]
                if resp.status_code in (401, 403):
                    raise GatewayError(
                        "auth_error",
                        f"[A10 GATEWAY AUTH ERROR] {provider} rejected credentials (HTTP {resp.status_code}): {body_preview}",
                        status_code=resp.status_code,
                    )

                is_quota = (
                    resp.status_code == 429
                    or "insufficient_quota" in body_preview.lower()
                    or "resource_exhausted" in body_preview.lower()
                )
                if resp.status_code in RETRYABLE_STATUS_CODES:
                    category = "quota_exceeded" if is_quota else "transient_http"
                    err = GatewayError(
                        category,
                        f"[A10 GATEWAY {'QUOTA' if is_quota else 'HTTP'} ERROR] {provider} HTTP {resp.status_code}: {body_preview}",
                        status_code=resp.status_code,
                    )
                    last_exc = err
                    if attempt < self.max_retries:
                        delay = min(self.backoff_max, self.backoff_base * (2 ** attempt)) + random.uniform(0.0, 0.25)
                        self._sleep(delay)
                        continue
                    raise err

                raise GatewayError(
                    "http_error",
                    f"[A10 GATEWAY ERROR] {provider} HTTP {resp.status_code}: {body_preview}",
                    status_code=resp.status_code,
                )

            except GatewayError as ge:
                if ge.category in ("auth_error", "http_error"):
                    raise
                last_exc = ge
            except (requests.Timeout, requests.ConnectionError, requests.RequestException) as exc:
                last_exc = GatewayError(
                    "network_error",
                    f"[A10 GATEWAY NETWORK ERROR] {provider} request failed: {exc}",
                )
                if attempt < self.max_retries:
                    delay = min(self.backoff_max, self.backoff_base * (2 ** attempt)) + random.uniform(0.0, 0.25)
                    self._sleep(delay)
                    continue

        if last_exc:
            raise last_exc
        raise GatewayError("unknown", f"[A10 GATEWAY ERROR] {provider} failed unexpectedly.")

    def _invoke_provider(
        self,
        provider: str,
        model: str,
        api_key: str,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
        temperature: float,
    ) -> Tuple[str, int, int]:
        if provider == "gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            payload = {
                "contents": [
                    {"role": "user", "parts": [{"text": f"System Directive:\n{system_prompt}\n\nTask:\n{user_prompt}"}]}
                ],
                "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
            }
            data = self._request_with_retry(provider, url, None, payload)
            text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            meta = data.get("usageMetadata", {})
            p_tok = int(meta.get("promptTokenCount", 0))
            c_tok = int(meta.get("candidatesTokenCount", 0))
            return text, p_tok, c_tok

        if provider == "anthropic":
            url = "https://api.anthropic.com/v1/messages"
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
            payload = {
                "model": model,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            }
            data = self._request_with_retry(provider, url, headers, payload)
            text = data["content"][0]["text"].strip()
            meta = data.get("usage", {})
            p_tok = int(meta.get("input_tokens", 0))
            c_tok = int(meta.get("output_tokens", 0))
            return text, p_tok, c_tok

        if provider == "openai":
            url = "https://api.openai.com/v1/chat/completions"
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
            data = self._request_with_retry(provider, url, headers, payload)
            text = data["choices"][0]["message"]["content"].strip()
            meta = data.get("usage", {})
            p_tok = int(meta.get("prompt_tokens", 0))
            c_tok = int(meta.get("completion_tokens", 0))
            return text, p_tok, c_tok

        raise GatewayError("unsupported_provider", f"Unsupported provider: {provider}")

    def call_agent(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 600,
        temperature: float = 0.7,
    ) -> str:
        """Backward-compatible string return API."""
        return self.call_agent_with_meta(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=max_tokens,
            temperature=temperature,
        )["text"]

    def call_agent_with_meta(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 600,
        temperature: float = 0.7,
    ) -> Dict[str, Any]:
        if self.offline_only:
            text = self._autonomous_agent_inference(system_prompt, user_prompt)
            self.usage.record("offline", "deterministic_fallback", 0, 0, 0.0, fallback=True)
            return {
                "text": text,
                "provider": "offline",
                "model": "deterministic_fallback",
                "cached": False,
                "fallback": True,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cost_usd": 0.0,
            }

        providers = self._provider_order()
        available = [(p, m, k) for (p, m, k) in providers if k]

        if not available:
            msg = (
                "[A10 GATEWAY MISSING KEY] No LLM API key configured "
                "(set GEMINI_API_KEY, ANTHROPIC_API_KEY, or OPENAI_API_KEY in .env). "
                "Using deterministic offline fallback."
            )
            self.usage.record_error(msg)
            if self.strict_api:
                raise GatewayError("missing_api_key", msg)
            text = self._autonomous_agent_inference(system_prompt, user_prompt)
            self.usage.record("offline", "deterministic_fallback", 0, 0, 0.0, fallback=True)
            return {
                "text": text,
                "provider": "offline",
                "model": "deterministic_fallback",
                "cached": False,
                "fallback": True,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cost_usd": 0.0,
            }

        last_err: Optional[GatewayError] = None
        for provider, model, api_key in available:
            cache_key = self.cache.make_key({
                "provider": provider,
                "model": model,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "max_tokens": max_tokens,
                "temperature": temperature,
            })
            if self.cache_enabled:
                cached = self.cache.get(cache_key)
                if isinstance(cached, dict) and "text" in cached:
                    p_tok = int(cached.get("prompt_tokens", 0))
                    c_tok = int(cached.get("completion_tokens", 0))
                    self.usage.record(provider, model, p_tok, c_tok, 0.0, cached=True)
                    return {
                        "text": cached["text"],
                        "provider": provider,
                        "model": model,
                        "cached": True,
                        "fallback": False,
                        "prompt_tokens": p_tok,
                        "completion_tokens": c_tok,
                        "cost_usd": 0.0,
                    }

            try:
                text, p_tok, c_tok = self._invoke_provider(
                    provider, model, api_key, system_prompt, user_prompt, max_tokens, temperature
                )
                cost = self._estimate_cost(model, p_tok, c_tok)
                if self.cache_enabled:
                    self.cache.set(cache_key, {
                        "text": text,
                        "prompt_tokens": p_tok,
                        "completion_tokens": c_tok,
                    })
                self.usage.record(provider, model, p_tok, c_tok, cost)
                return {
                    "text": text,
                    "provider": provider,
                    "model": model,
                    "cached": False,
                    "fallback": False,
                    "prompt_tokens": p_tok,
                    "completion_tokens": c_tok,
                    "cost_usd": cost,
                }
            except GatewayError as ge:
                last_err = ge
                self.usage.record_error(str(ge))
                _safe_print(str(ge))
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                last_err = GatewayError("malformed_response", f"[A10 GATEWAY PARSE ERROR] {provider}: {exc}")
                self.usage.record_error(str(last_err))
                _safe_print(str(last_err))

        if self.strict_api and last_err:
            raise last_err

        text = self._autonomous_agent_inference(system_prompt, user_prompt)
        self.usage.record("offline", "deterministic_fallback", 0, 0, 0.0, fallback=True)
        return {
            "text": text,
            "provider": "offline",
            "model": "deterministic_fallback",
            "cached": False,
            "fallback": True,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cost_usd": 0.0,
        }

    def _autonomous_agent_inference(self, system_prompt: str, user_prompt: str) -> str:
        """
        Deterministic multi-agent fallback when operating offline or without API keys.
        Emits valid JSON during Round 3 voting so downstream scoring parses cleanly.
        """
        upper = user_prompt.upper()
        if "SINGLE-PROMPT BASELINE" in upper:
            return json.dumps({
                "verdict": "APPROVE",
                "score": 86,
                "winning_angle": "Single-prompt baseline historical mystery angle",
                "evidence": "Baseline evaluation using offline deterministic fallback (no live API key).",
                "risk": "Single-pass check skips adversarial ministry cross-examination.",
            })

        is_vote = "FINAL BINDING VOTE" in upper or "ROUND 3" in upper or '"VERDICT"' in upper
        is_attack = not is_vote and ("ROUND 1" in upper or "ACCUSATION" in upper or "OPPOSE" in upper)
        is_defense = not is_vote and ("ROUND 2" in upper or "CROSS-EXAM" in upper or "REBUTTAL" in upper)

        competitors = [c.get("name") for c in self.channels_cfg.get("reference_competitors", []) if c.get("name")]
        competitor_list = ", ".join(competitors[:2]) if competitors else "established documentary channels"
        wpm_target = self.settings.get("cadence", {}).get("default_wpm", 145)
        cut_limit = self.settings.get("cadence", {}).get("max_seconds_without_cut", 7.5)

        if "Young Viewer" in system_prompt:
            if is_attack:
                return (
                    "The opening needs immediate personal stakes instead of textbook exposition. "
                    "Without a concrete contradiction in the first 15 seconds, viewers swipe away."
                )
            if is_defense:
                return (
                    "Framing the story around the inside conspirator sharpens the hook. "
                    "Keep the opening visual stark and tension-driven."
                )
            return json.dumps({
                "verdict": "APPROVE",
                "evidence": "Conspirator framing creates immediate stakes (offline deterministic mode).",
                "risk": "Mid-video pacing slump if cuts exceed threshold.",
                "score": 85,
            })

        if "Competition & Innovation" in system_prompt:
            if is_attack:
                return (
                    f"Channels such as {competitor_list} cover major historical mysteries. "
                    "A straight chronological retelling risks getting buried in search."
                )
            if is_defense:
                return (
                    "Angle Inverter applied: pivot away from standard timeline recaps toward "
                    "the overlooked insider or economic incentive behind the collapse."
                )
            return json.dumps({
                "verdict": "APPROVE",
                "evidence": f"Inverted insider angle differentiates from {competitor_list} (offline deterministic mode).",
                "risk": "Keyword overlap with broad summary videos.",
                "score": 88,
            })

        if "Titles & Thumbnails" in system_prompt:
            if is_attack:
                return (
                    "Descriptive titles weaken the curiosity gap, and generic map thumbnails underperform. "
                    "Pair a short contrast title with a single clear focal silhouette."
                )
            if is_defense:
                return (
                    "Packaging narrowed to two contrast concepts: Option A centers on the hidden lie; "
                    "Option B isolates the single decision that triggered the collapse."
                )
            return json.dumps({
                "verdict": "APPROVE",
                "evidence": "High-contrast focal silhouette supports concise curiosity-gap packaging.",
                "risk": "Visual clutter if too many text elements are added.",
                "score": 87,
            })

        if "Retention & Editing" in system_prompt:
            if is_attack:
                return (
                    f"Long expository blocks risk retention drops; rule-of-thumb pacing targets ~{int(wpm_target)} WPM "
                    f"with visual changes inside {cut_limit}s."
                )
            if is_defense:
                return (
                    f"Cadence benchmarked at {int(wpm_target)} WPM rule of thumb with planned audio/visual "
                    f"transitions every {cut_limit}s."
                )
            return json.dumps({
                "verdict": "APPROVE",
                "evidence": f"Pacing plan aligns with {int(wpm_target)} WPM and {cut_limit}s cut rule of thumb.",
                "risk": "Repetitive b-roll if scenes are not varied.",
                "score": 90,
            })

        if is_attack:
            return (
                "From this ministry's mandate, the proposal lacks a verified evidence hook and risks "
                "spending production time on an unvalidated premise."
            )
        if is_defense:
            return (
                "Restructuring into a three-act investigative arc resolves the opening drag "
                "while staying compliant with policy guardrails."
            )
        return json.dumps({
            "verdict": "APPROVE",
            "evidence": "Compliant with council protocol and baseline guardrails (offline deterministic mode).",
            "risk": "Requires real YouTube API recon when online.",
            "score": 88,
        })
