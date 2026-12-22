"""Provider selection and bounded rate-limit retry helpers. No credentials in traces."""
import asyncio
import math
import os
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from langchain_groq import ChatGroq

class ProviderConfigError(ValueError):
    """Safe, user-readable provider setup problem."""

PROVIDERS = {
    "Gemini": ("GOOGLE_API_KEY", "GEMINI_MODEL", "gemini-3.5-flash-lite"),
    "Groq": ("GROQ_API_KEY", "GROQ_MODEL", "openai/gpt-oss-120b"),
}
MAX_RETRIES = 2
MAX_WAIT_SECONDS = 60

def settings(provider):
    if provider not in PROVIDERS:
        raise ProviderConfigError("Choose Gemini or Groq.")
    key_var, model_var, default = PROVIDERS[provider]
    return key_var, os.getenv(model_var, "").strip() or default

def create_model(provider):
    key_var, model_name = settings(provider)
    key = os.getenv(key_var, "").strip()
    if not key:
        raise ProviderConfigError(f"Set {key_var} in .env and restart Streamlit.")
    if provider == "Groq":
        return ChatGroq(model=model_name, api_key=key, temperature=0, max_retries=0, timeout=40)
    from langchain_google_genai import ChatGoogleGenerativeAI
    # Google SDK counts total attempts; 1 disables its own retries so our bounded policy controls them.
    return ChatGoogleGenerativeAI(model=model_name, api_key=key, vertexai=False,
                                   max_retries=1, timeout=45)

def bind_model(model, tools):
    # GPT-OSS on Groq does not support parallel tool calls.
    if isinstance(model, ChatGroq):
        return model.bind_tools(tools, parallel_tool_calls=False)
    return model.bind_tools(tools)

def _exception_chain(exc):
    seen=set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc)); yield exc
        exc=exc.__cause__ or exc.__context__

def _service_unavailable(exc):
    for e in _exception_chain(exc):
        status = (
            getattr(e, "status_code", None)
            or getattr(e, "code", None)
        )

        response = getattr(e, "response", None)

        if status is None and response is not None:
            status = getattr(response, "status_code", None)

        if str(status) == "503":
            return True

        if re.search(r"\b503\b", str(e)):
            return True

    return False

def _rate_limited(exc):
    for e in _exception_chain(exc):
        status = getattr(e,"status_code",None) or getattr(e,"code",None)
        response = getattr(e,"response",None)
        if status is None and response is not None: status=getattr(response,"status_code",None)
        name=type(e).__name__.lower()
        if str(status)=="429" or "ratelimit" in name or "resourceexhausted" in name:
            return True
        # Some provider wrappers expose only a short status string.
        if re.search(r"\b429\b|RESOURCE_EXHAUSTED",str(e),re.I):
            return True
    return False

def _retry_after(exc):
    """Use provider-specified delay when present; never expose provider error body."""
    for e in _exception_chain(exc):
        response=getattr(e,"response",None)
        headers=getattr(response,"headers",{}) or {}
        raw=headers.get("retry-after") or headers.get("Retry-After")
        if raw:
            try: delay=float(raw)
            except (ValueError,TypeError):
                try: delay=(parsedate_to_datetime(raw)-datetime.now(timezone.utc)).total_seconds()
                except (ValueError,TypeError,OverflowError): delay=None
            if delay is not None and math.isfinite(delay): return max(1,math.ceil(delay))
        # Gemini RetryInfo can be included in the SDK exception body.
        match=re.search(r"""(?:retryDelay['"]?\s*:\s*['"]?|retry in\s+)(\d+(?:\.\d+)?)\s*s""",str(e),re.I)
        if match: return max(1,math.ceil(float(match.group(1))))
    return None

class ModelCallFailure(RuntimeError):
    def __init__(self, kind, original_type, events, retry_after=None):
        super().__init__(kind)
        self.kind=kind
        self.original_type=original_type
        self.events=events
        self.retry_after=retry_after

async def invoke_with_retry(
    bound, messages, provider, *, sleep=asyncio.sleep
):
    events = []

    for attempt in range(MAX_RETRIES + 1):
        try:
            response = await asyncio.wait_for(
                bound.ainvoke(messages), 55
            )

            return response, events

        except Exception as exc:
            details = str(exc)

            for name in ("GOOGLE_API_KEY", "GROQ_API_KEY"):
                key = os.getenv(name)

                if key:
                    details = details.replace(
                        key, "[REDACTED]"
                    )

            print("API ERROR DETAILS:", details)

            # Handle temporary server unavailability
            if _service_unavailable(exc):
                delay = _retry_after(exc) or 5 * (2 ** attempt)

                if (
                    attempt >= MAX_RETRIES
                    or delay > MAX_WAIT_SECONDS
                ):
                    raise ModelCallFailure(
                        "provider_unavailable",
                        type(exc).__name__,
                        events,
                        delay
                    ) from exc

                events.append({
                    "event": "server_error_retry",
                    "provider": provider,
                    "retry": attempt + 1,
                    "wait_seconds": delay
                })

                await sleep(delay)
                continue

            # Handle other unexpected errors
            if not _rate_limited(exc):
                raise ModelCallFailure(
                    "model_error",
                    type(exc).__name__,
                    events
                ) from exc

            # Handle rate limiting
            delay = _retry_after(exc) or min(
                30 * (2 ** attempt),
                MAX_WAIT_SECONDS
            )

            if (
                attempt >= MAX_RETRIES
                or delay > MAX_WAIT_SECONDS
            ):
                raise ModelCallFailure(
                    "rate_limited",
                    type(exc).__name__,
                    events,
                    delay
                ) from exc

            events.append({
                "event": "rate_limit_retry",
                "provider": provider,
                "retry": attempt + 1,
                "wait_seconds": delay
            })

            await sleep(delay)
