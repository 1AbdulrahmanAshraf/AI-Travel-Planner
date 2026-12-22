import asyncio
from types import SimpleNamespace
import pytest
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from travel.schemas import Plan
from travel.providers import (create_model, bind_model, settings, ProviderConfigError,
                              invoke_with_retry, ModelCallFailure, _retry_after)

@pytest.mark.parametrize("provider,key", [("Gemini","GOOGLE_API_KEY"),("Groq","GROQ_API_KEY")])
def test_missing_key(provider,key,monkeypatch):
    monkeypatch.delenv(key,raising=False)
    with pytest.raises(ProviderConfigError,match=key):
        create_model(provider)

@pytest.mark.parametrize("provider,key,model_var,model_name",[
    ("Gemini","GOOGLE_API_KEY","GEMINI_MODEL","gemini-3.5-flash-lite"),
    ("Groq","GROQ_API_KEY","GROQ_MODEL","openai/gpt-oss-120b")])
def test_provider_constructor_and_schema(provider,key,model_var,model_name,monkeypatch):
    # Dummy key and no network request: only check model and nested tool schema binding.
    for k in ("ALL_PROXY","HTTP_PROXY","HTTPS_PROXY","all_proxy","http_proxy","https_proxy"):
        monkeypatch.delenv(k,raising=False)
    monkeypatch.setenv(key,"test-only-placeholder")
    monkeypatch.setenv(model_var,model_name)
    @tool
    def validate_itinerary(plan:Plan)->dict:
        """Validate a submitted trip plan."""
        return {}
    model=create_model(provider)
    assert settings(provider)[1]==model_name
    assert bind_model(model,[validate_itinerary]) is not None

class FakeRateLimitError(Exception):
    status_code=429
    def __init__(self,seconds):
        self.response=SimpleNamespace(headers={"retry-after":str(seconds)})

class RetryModel:
    def __init__(self,failures,delay=1):
        self.calls=0; self.failures=failures; self.delay=delay
    async def ainvoke(self,messages):
        self.calls+=1
        if self.calls<=self.failures: raise FakeRateLimitError(self.delay)
        return AIMessage(content="Success")

def test_retry_recovers():
    waits=[]
    async def sleep(seconds): waits.append(seconds)
    model=RetryModel(2)
    response,events=asyncio.run(invoke_with_retry(model,[],"Gemini",sleep=sleep))
    assert response.content=="Success" and model.calls==3 and waits==[1,1]
    assert all(e["event"]=="rate_limit_retry" for e in events)

def test_bounded_retry():
    waits=[]
    async def sleep(seconds): waits.append(seconds)
    model=RetryModel(99)
    with pytest.raises(ModelCallFailure) as err:
        asyncio.run(invoke_with_retry(model,[],"Groq",sleep=sleep))
    assert err.value.kind=="rate_limited" and model.calls==3 and waits==[1,1]

def test_long_wait_returns_instead_of_hanging():
    async def sleep(seconds): pytest.fail("Should not sleep")
    model=RetryModel(99,3600)
    with pytest.raises(ModelCallFailure) as err:
        asyncio.run(invoke_with_retry(model,[],"Gemini",sleep=sleep))
    assert model.calls==1 and err.value.retry_after==3600

def test_gemini_delay_parser():
    assert _retry_after(ValueError("429 RESOURCE_EXHAUSTED retry in 12.5s"))==13

class ServiceUnavailableModel:
    def __init__(self, failures):
        self.calls = 0
        self.failures = failures

    async def ainvoke(self, messages):
        self.calls += 1

        if self.calls <= self.failures:
            raise RuntimeError("503 UNAVAILABLE")

        return AIMessage(content="Success")


def test_503_retry_recovers():
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    model = ServiceUnavailableModel(failures=2)

    response, events = asyncio.run(
        invoke_with_retry(
            model, [], "Gemini", sleep=sleep
        )
    )

    assert response.content == "Success"
    assert model.calls == 3
    assert waits == [5, 10]

    assert all(
        event["event"] == "server_error_retry"
        for event in events
    )


def test_503_retry_stops_after_limit():
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    model = ServiceUnavailableModel(failures=99)

    with pytest.raises(ModelCallFailure) as err:
        asyncio.run(
            invoke_with_retry(
                model, [], "Gemini", sleep=sleep
            )
        )

    assert err.value.kind == "provider_unavailable"
    assert model.calls == 3
    assert waits == [5, 10]