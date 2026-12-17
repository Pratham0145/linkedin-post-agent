"""Centralized Groq client manager with round-robin key rotation and failover.

Supported environment variables:
  GROQ_API_KEY_1 ... GROQ_API_KEY_4
  GROQ_KEY_COUNT=4
  GROQ_ROTATION_MODE=round_robin
  LLM_API_KEY=...  # backward-compatible single-key fallback
"""
import json
import os
import re
import time
from pathlib import Path
from threading import Lock
from datetime import datetime, timezone

from dotenv import load_dotenv
from openai import OpenAI, RateLimitError, AuthenticationError, APIConnectionError, APITimeoutError
from src.pacing import wait_between_actions

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
TIMEOUT = float(os.getenv("LLM_TIMEOUT_SECONDS", "90"))
MAX_COMPLETION_TOKENS = int(os.getenv("LLM_MAX_COMPLETION_TOKENS", "1400"))
USAGE_LOG = Path(os.getenv("GROQ_USAGE_LOG", "data/groq_usage.jsonl"))

_lock = Lock()
_clients = {}
_key_cooldowns = {}
_disabled_keys = set()
_next_index = 0


def _load_keys():
    keys = []
    count = int(os.getenv("GROQ_KEY_COUNT", "4"))
    for i in range(1, max(1, count) + 1):
        value = os.getenv(f"GROQ_API_KEY_{i}", "").strip()
        if value and value not in [k[1] for k in keys]:
            keys.append((f"key_{i}", value))
    if not keys:
        fallback = os.getenv("LLM_API_KEY", "").strip()
        if fallback:
            keys.append(("legacy_LLM_API_KEY", fallback))
    if not keys:
        raise RuntimeError(
            "No Groq keys configured. Set GROQ_API_KEY_1... or legacy LLM_API_KEY in .env."
        )
    return keys


def _get_client(label, secret):
    with _lock:
        if label not in _clients:
            _clients[label] = OpenAI(
                base_url=BASE_URL, api_key=secret, timeout=TIMEOUT, max_retries=0
            )
        return _clients[label]


def _ordered_keys():
    global _next_index
    keys = _load_keys()
    now = time.time()
    with _lock:
        start = _next_index % len(keys)
        _next_index = (_next_index + 1) % len(keys)
        rotated = keys[start:] + keys[:start]
        available = [
            item for item in rotated
            if item[0] not in _disabled_keys and _key_cooldowns.get(item[0], 0) <= now
        ]
    if available:
        return available
    # If all keys are cooling down, wait for the soonest one rather than hammering.
    with _lock:
        soonest = min((_key_cooldowns.get(k, now) for label, k in keys
                       if label not in _disabled_keys), default=now)
    if soonest > now:
        delay = min(max(1, soonest - now), 90)
        print(f"[groq] All configured keys are cooling down; waiting {delay:.1f}s")
        time.sleep(delay)
    with _lock:
        return [item for item in keys if item[0] not in _disabled_keys]


def _retry_delay(exc, default=65):
    text = str(exc)
    # Groq often includes: "Please try again in 8.34s"
    match = re.search(r"try again in\s+([0-9.]+)\s*s", text, re.I)
    if match:
        return max(10.0, float(match.group(1)) + 2.0)
    headers = getattr(getattr(exc, "response", None), "headers", {}) or {}
    retry_after = headers.get("retry-after")
    if retry_after:
        try:
            return max(10.0, float(retry_after) + 2.0)
        except ValueError:
            pass
    return float(default)


def _log_usage(label, response, status="success", error=None):
    usage = getattr(response, "usage", None) if response is not None else None
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "key_label": label,
        "model": MODEL,
        "status": status,
        "prompt_tokens": getattr(usage, "prompt_tokens", None),
        "completion_tokens": getattr(usage, "completion_tokens", None),
        "total_tokens": getattr(usage, "total_tokens", None),
        "error": str(error)[:500] if error else None,
    }
    try:
        USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
        with USAGE_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as exc:
        print(f"[groq] Could not write usage log: {exc}")


def ask_llm(prompt: str, system: str = "You are a helpful assistant.",
            retries: int | None = None, max_tokens: int | None = None,
            json_mode: bool | None = None) -> str:
    """Call Groq with bounded rate-limit waits and key failover."""
    keys = _ordered_keys()
    last_error = None
    extra_passes = max(0, int(os.getenv("GROQ_EXTRA_KEY_PASSES", "0")))
    rate_limit_retries = max(0, int(os.getenv("GROQ_RATE_LIMIT_RETRIES", "2")))
    max_wait = max(1.0, float(os.getenv("GROQ_RATE_LIMIT_MAX_WAIT_SECONDS", "90")))
    use_json_mode = (os.getenv("LLM_JSON_MODE", "true").lower() == "true") if json_mode is None else json_mode
    token_limit = max_tokens or MAX_COMPLETION_TOKENS

    for label, secret in keys * (1 + extra_passes):
        # Retry the same key after a short TPM/RPM cooldown before failing over.
        for rate_attempt in range(rate_limit_retries + 1):
            try:
                request_args = {
                    "model": MODEL,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                    "max_completion_tokens": token_limit,
                    "response_format": {"type": "json_object"} if use_json_mode else None,
                }
                # GPT-OSS defaults to medium reasoning, which can consume the
                # entire completion budget before returning any visible text.
                if MODEL.startswith("openai/gpt-oss-"):
                    # Send provider-specific options through extra_body so older
                    # OpenAI Python SDK versions do not reject them as kwargs.
                    request_args["extra_body"] = {
                        "reasoning_effort": os.getenv("GROQ_REASONING_EFFORT", "low"),
                        "include_reasoning": False,
                    }
                response = _get_client(label, secret).chat.completions.create(**request_args)
                choice = response.choices[0]
                message = choice.message
                content = message.content

                if not content or not content.strip():
                    print("\n[llm] Empty response diagnostics")
                    print("Model:", response.model)
                    print("Finish reason:", choice.finish_reason)
                    print("Message fields:", list(message.model_dump(exclude_none=True).keys()))
                    print("Refusal:", getattr(message, "refusal", None))
                    print("Tool calls:", getattr(message, "tool_calls", None))
                    print("Usage:", response.usage.model_dump() if response.usage else None)
                    if choice.finish_reason == "length":
                        raise RuntimeError(
                            "Groq exhausted max_completion_tokens before producing visible text. "
                            "For GPT-OSS, lower GROQ_REASONING_EFFORT or increase the completion budget."
                        )
                    raise RuntimeError("Groq returned an empty response")

                _log_usage(label, response)
                wait_between_actions("LLM response cooldown")
                return content

            except RateLimitError as exc:
                last_error = exc
                delay = min(_retry_delay(exc), max_wait)
                with _lock:
                    _key_cooldowns[label] = time.time() + delay
                _log_usage(label, None, "rate_limited", exc)
                if rate_attempt < rate_limit_retries:
                    print(
                        f"[groq] {label} rate-limited; waiting {delay:.1f}s "
                        f"before retry {rate_attempt + 1}/{rate_limit_retries}"
                    )
                    time.sleep(delay)
                    continue
                print(f"[groq] {label} remained rate-limited after {rate_limit_retries} retries; trying another key")
                break

            except AuthenticationError as exc:
                last_error = exc
                with _lock:
                    _disabled_keys.add(label)
                _log_usage(label, None, "authentication_failed", exc)
                print(f"[groq] {label} rejected authentication; disabled for this run")
                break

            except (APIConnectionError, APITimeoutError) as exc:
                last_error = exc
                with _lock:
                    _key_cooldowns[label] = time.time() + 20
                _log_usage(label, None, "connection_error", exc)
                print(f"[groq] {label} connection issue; trying another key")
                break

            except Exception as exc:
                last_error = exc
                _log_usage(label, None, "error", exc)
                raise RuntimeError(f"Groq request failed using {label}: {exc}") from exc

    raise RuntimeError(
        f"All configured Groq keys failed or are rate-limited. Last error: {last_error}"
    ) from last_error

def ask_json(prompt: str, system: str, retries: int = 2) -> dict:
    """Ask for a JSON object; malformed output gets one compact correction request."""
    last_error = None
    for attempt in range(max(1, retries)):
        raw = ask_llm(prompt, system, max_tokens=int(os.getenv("LLM_JSON_MAX_TOKENS", str(MAX_COMPLETION_TOKENS))))
        try:
            start = raw.find("{")
            if start < 0:
                raise ValueError("Groq did not return a JSON object")
            result, _ = json.JSONDecoder().raw_decode(raw[start:])
            if not isinstance(result, dict):
                raise ValueError("Expected a JSON object")
            return result
        except (json.JSONDecodeError, ValueError) as exc:
            last_error = str(exc)
            print(f"[llm] JSON parsing attempt {attempt + 1} failed: {last_error}")
            if attempt < retries - 1:
                prompt = (
                    "Return a valid JSON object only, matching the requested schema. "
                    "Do not add markdown or commentary. Keep every string concise.\n\n"
                    + prompt
                )
    raise ValueError(f"Could not obtain valid JSON after {retries} attempts: {last_error}")
