import asyncio
from travel.agent import run
from travel.demo import DEMO_TRIP,ScriptedModel
from travel.rag import KnowledgeBase
from langchain_core.messages import AIMessage

def test_rag():
    kb=KnowledgeBase("hash")
    try:
        hits=kb.search("Luxor","temple archaeology")
        assert hits and all(x.city=="Luxor" for x in hits)
        assert all(x.chunk_id and x.document for x in hits)
    finally: kb.close()

def test_mcp_graph_replanning():
    r=asyncio.run(run(DEMO_TRIP,"demo",model=ScriptedModel(),embedding_mode="hash"))
    assert r["status"]=="completed",r["trace"]
    checks=[e["observation"]["result"] for e in r["trace"] if e.get("name")=="validate_itinerary"]
    assert len(checks)==2 and not checks[0]["valid"] and checks[1]["valid"]
    assert any(e.get("name")=="search_hotels" and e["observation"]["ok"] for e in r["trace"])
    assert r["sources"] and r["plan"].source_ids

class BadModel:
    def bind_tools(self,tools): return self
    async def ainvoke(self,messages): raise RuntimeError("simulated model outage")

def test_model_failure():
    r=asyncio.run(run(DEMO_TRIP,"demo",model=BadModel(),embedding_mode="hash"))
    assert r["status"]=="model_error" and not r["plan"]

class EmptyModel:
    def bind_tools(self,tools): return self
    async def ainvoke(self,messages): return AIMessage(content="Please clarify")

def test_no_unverified_plan():
    r=asyncio.run(run(DEMO_TRIP,"demo",model=EmptyModel(),embedding_mode="hash"))
    assert r["status"]=="needs_input_or_no_valid_plan" and not r["plan"]

class LoopModel:
    def __init__(self): self.n=0
    def bind_tools(self,tools): return self
    async def ainvoke(self,messages):
        self.n+=1
        return AIMessage(content="",tool_calls=[{"name":"search_hotels","args":{"destination":"Atlantis"},"id":f"loop-{self.n}","type":"tool_call"}])

def test_invalid_tool_and_iteration_limit():
    r=asyncio.run(run(DEMO_TRIP,"demo",model=LoopModel(),embedding_mode="hash"))
    assert r["status"]=="iteration_limit"
    errors=[e for e in r["trace"] if e["event"]=="tool"]
    assert len(errors)==15 and all(not e["observation"]["ok"] for e in errors)

class UpdateModel:
    def __init__(self): self.n=0
    def bind_tools(self,tools): return self
    async def ainvoke(self,messages):
        self.n+=1
        if self.n==1:
            return AIMessage(content="",tool_calls=[{"name":"update_trip","args":{"updated":DEMO_TRIP.model_copy(update={"budget":4000}).model_dump()},"id":"update-1","type":"tool_call"}])
        return AIMessage(content="Updated your budget; please confirm.")
def test_state_update_and_memory():
    from langchain_core.messages import HumanMessage,AIMessage
    r=asyncio.run(run(DEMO_TRIP,"increase budget to 4000",history=[HumanMessage(content="plan Alexandria"),AIMessage(content="OK")],model=UpdateModel(),embedding_mode="hash"))
    assert r["trip"].budget==4000 and r["trip"].destination=="Alexandria"
    assert len(r["history"])==4

class QuotaModel:
    def bind_tools(self,tools): return self
    async def ainvoke(self,messages):
        from types import SimpleNamespace
        exc=RuntimeError("429 RESOURCE_EXHAUSTED")
        exc.response=SimpleNamespace(headers={"retry-after":"3600"})
        raise exc

def test_rate_limit_status_and_trip_retained():
    r=asyncio.run(run(DEMO_TRIP,"demo",model=QuotaModel(),embedding_mode="hash",provider="Gemini"))
    assert r["status"]=="rate_limited" and r["trip"]==DEMO_TRIP and not r["plan"]
    assert "3600" in r["reply"] and r["trace"][-1]["provider"]=="Gemini"

def test_strict_budget_enforcement():
    result = asyncio.run(
        run(
            DEMO_TRIP,
            "Change the total budget to 7000 EGP",
            model=UpdateModel(),
            embedding_mode="hash"
        )
    )

    assert result["trip"].budget == 7000


def test_insufficient_budget_early_stop():
    result = asyncio.run(
        run(
            DEMO_TRIP,
            "Reduce my budget to 500 EGP",
            model=UpdateModel(),
            embedding_mode="hash"
        )
    )

    assert result["status"] == "insufficient_budget"
    assert result["trip"].budget == 500
    assert result["plan"] is None
    assert "2,200" in result["reply"]