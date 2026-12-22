import asyncio
import json
import sys
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypedDict
from dotenv import load_dotenv
from pydantic import TypeAdapter
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage, AIMessage
from langchain_core.tools import tool
from .providers import create_model, bind_model, invoke_with_retry, ModelCallFailure
from langgraph.graph import StateGraph, START, END
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from .schemas import Trip, Plan, Validation, Attraction, Hotel, Transport, City
from .planning import validate, minimum_required_budget
from .rag import KnowledgeBase
from .prompts import AGENT_PROMPT

ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/".env")
MAX_ITERATIONS=15
MAX_CALLS=24

def extract_requested_budget(request: str) -> int | None:
    match = re.search(
        r"\bbudget\s+(?:back\s+)?(?:to|of|is)\s+"
        r"(\d{1,3}(?:,\d{3})+|\d+)"
        r"(?![\d,]|\.\d)(?=\s|[.!?;]|$)",
        request,
        re.IGNORECASE
    )

    if match:
        return int(match.group(1).replace(",", ""))

    return None

@dataclass
class Context:
    trip:Trip
    sources:dict=field(default_factory=dict)
    attractions:set=field(default_factory=set)
    hotels:set=field(default_factory=set)
    plan:Plan|None=None
    validation:Validation|None=None

class State(TypedDict):
    messages:list
    iterations:int
    calls:int
    trace:list
    status:str

def unpack_mcp(result, adapter):
    if result.isError:
        raise ValueError("MCP server rejected the request")
    value=result.structuredContent
    # MCP wraps non-object outputs in a result property.
    if isinstance(value,dict) and "result" in value: value=value["result"]
    if value is None:
        texts=[part.text for part in result.content if part.type=="text"]
        if not texts: raise ValueError("Empty MCP response")
        parsed=[json.loads(t) for t in texts]
        value=parsed[0] if len(parsed)==1 else parsed
        if isinstance(value,dict) and "result" in value: value=value["result"]
    return adapter.validate_python(value)

async def run(trip:Trip, request:str, history=None, model=None, embedding_mode=None, previous_plan=None, provider="Groq"):
    """One bounded agent turn. Conversation history and trip state are returned for the next turn."""
    ctx=Context(trip=trip)
    requested_budget = extract_requested_budget(request)

    if requested_budget is not None:
        ctx.trip = Trip.model_validate({
         **trip.model_dump(),
            "budget": requested_budget
       })
    if model is None:
        model=create_model(provider)
    kb=KnowledgeBase(embedding_mode)
    try:
        params=StdioServerParameters(command=sys.executable,args=["-m","travel.mcp_server"],cwd=str(ROOT))
        async with stdio_client(params) as (reader,writer):
            async with ClientSession(reader,writer) as session:
                await asyncio.wait_for(session.initialize(),15)
                discovered={t.name for t in (await session.list_tools()).tools}
                required={"search_attractions","search_hotels","estimate_transport"}
                if not required<=discovered: raise RuntimeError("MCP tools not available")
                async def remote(name,args,typ):
                    for attempt in range(3):
                        try:
                            response=await asyncio.wait_for(session.call_tool(name,args),10)
                            return unpack_mcp(response,TypeAdapter(typ))
                        except (TimeoutError,OSError):
                            if attempt==2: raise
                            await asyncio.sleep(0.25*(attempt+1))

                @tool
                async def search_attractions(destination:City, interests:list[str], max_ticket:int=100000)->list[dict]:
                    """MCP: Search attractions by destination and interest tags; max ticket EGP per traveler."""
                    if destination!=ctx.trip.destination or max_ticket<0: raise ValueError("Invalid destination or ticket limit")
                    rows=await remote("search_attractions",{"destination":destination,"interests":interests,"max_ticket":max_ticket},list[Attraction])
                    ctx.attractions.update(x.id for x in rows)
                    return [x.model_dump() for x in rows]

                @tool
                async def search_hotels(destination:City,max_nightly:int=100000)->list[dict]:
                    """MCP: Search synthetic hotel options, max nightly EGP per room."""
                    if destination!=ctx.trip.destination or max_nightly<0: raise ValueError("Invalid destination or nightly limit")
                    rows=await remote("search_hotels",{"destination":destination,"max_nightly":max_nightly},list[Hotel])
                    ctx.hotels.update(x.id for x in rows)
                    return [x.model_dump() for x in rows]

                @tool
                async def estimate_transport(from_zone:str,to_zone:str)->dict:
                    """MCP: Estimate minutes and EGP per person between two fixture zones."""
                    if not from_zone.strip() or not to_zone.strip(): raise ValueError("Zones required")
                    result=await remote("estimate_transport",{"from_zone":from_zone,"to_zone":to_zone},Transport)
                    return result.model_dump()

                @tool
                def retrieve_travel_info(query:str)->list[dict]:
                    """RAG: Search private travel documents for current city, returning cited chunk IDs."""
                    hits=kb.search(ctx.trip.destination,query)
                    ctx.sources.update({h.chunk_id:h.model_dump() for h in hits})
                    return [h.model_dump() for h in hits]

                @tool
                def update_trip(updated:Trip)->dict:
                        """Apply explicit user changes to trip preferences.
                        The budget is controlled by the application.
                        """

                        updated = updated.model_copy(
                             update={"budget": ctx.trip.budget}
                        )

                        if updated != ctx.trip:
                            ctx.trip = updated
                            ctx.plan = None
                            ctx.validation = None

                            ctx.sources.clear()
                            ctx.hotels.clear()
                            ctx.attractions.clear()

                        return ctx.trip.model_dump()

                @tool
                def calculate_budget(plan:Plan)->dict:
                    """Calculate candidate costs deterministically in EGP, including group and room costs."""
                    result=validate(ctx.trip,plan,set(ctx.sources),ctx.attractions,ctx.hotels)
                    return {"budget":result.budget.model_dump() if result.budget else None,"issues":result.issues}

                @tool
                def validate_itinerary(plan:Plan)->dict:
                    """Check candidate itinerary, schedule, budget, interest tags, tool grounding and cited sources. Revise if invalid."""
                    result=validate(ctx.trip,plan,set(ctx.sources),ctx.attractions,ctx.hotels)
                    ctx.validation=result
                    ctx.plan=plan if result.valid else None
                    return result.model_dump()

                tools=[search_attractions,search_hotels,estimate_transport,retrieve_travel_info,update_trip,calculate_budget,validate_itinerary]
                mapping={t.name:t for t in tools}
                bound=bind_model(model,tools)
                async def reason(state):
                    if state["iterations"]>=MAX_ITERATIONS:
                        return {"status":"iteration_limit"}
                    try:
                        prompt_messages = AGENT_PROMPT.format_messages(
                            current_trip=ctx.trip.model_dump_json(),

                            previous_candidate=(
                                previous_plan.model_dump_json()
                                if previous_plan
                                else "none"
                            ),

                            agent_messages=state["messages"]
                        )

                        response, retry_events = await invoke_with_retry(
                        bound,
                        prompt_messages,
                        provider
                    )
                        if not isinstance(response,AIMessage): raise TypeError("Expected AIMessage")
                        
                        return {"messages":state["messages"]+[response],"iterations":state["iterations"]+1,
                                "status":"running","trace":state["trace"]+retry_events+[{"event":"model","provider":provider,"iteration":state["iterations"]+1,"selected_tools":[c["name"] for c in response.tool_calls]}]}
                    except ModelCallFailure as exc:
                        detail={"event":exc.kind,"type":exc.original_type,"provider":provider}
                        if exc.retry_after is not None: detail["suggested_wait_seconds"]=exc.retry_after
                        return {"status":exc.kind,"trace":state["trace"]+exc.events+[detail]}
                    except Exception as exc:
                        return {"status":"model_error","trace":state["trace"]+[{"event":"model_error","type":type(exc).__name__,"provider":provider}]}
                def route(state):
                    if state["status"]!="running": return "end"
                    last=state["messages"][-1]
                    return "act" if isinstance(last,AIMessage) and last.tool_calls else "finish"
                async def act(state):
                    messages=list(state["messages"]); trace=list(state["trace"]); calls=state["calls"]
                    for call in messages[-1].tool_calls:
                        name=call["name"]; args=call["args"]
                        calls+=1
                        try:
                            if calls>MAX_CALLS: raise ValueError("Tool-call limit exceeded")
                            if name not in mapping: raise ValueError("Unknown tool")
                            result=await mapping[name].ainvoke(args)
                            observed={"ok":True,"result":result}
                        except Exception as exc:
                            observed={"ok":False,"error":type(exc).__name__,"detail":"Invalid input or tool failure. Check arguments and retry or use a fallback."}
                        trace.append({"event":"tool","name":name,"input":args,"observation":observed})
                        messages.append(ToolMessage(content=json.dumps(observed,ensure_ascii=False,default=str,separators=(",",":")),tool_call_id=call["id"],name=name))
                    if ctx.plan is not None and ctx.validation is not None and ctx.validation.valid:
                         status = "completed"

                    elif (
                     (
                         ctx.trip != trip
                            or ctx.validation is not None
                           or request == "Create a validated travel itinerary for these trip settings."
                      )
                      and ctx.trip.budget < minimum_required_budget(ctx.trip)
                    ):
                        status = "insufficient_budget"

                    elif calls >= MAX_CALLS:
                     status = "tool_limit"

                    else:
                      status = "running"

                    return {
                         "messages": messages,
                         "trace": trace,
                           "calls": calls,
                          "status": status
                    }
                def finish(state):
                    return {"status":"completed" if ctx.plan is not None else "needs_input_or_no_valid_plan"}
                graph=StateGraph(State)
                graph.add_node("reason",reason); graph.add_node("act",act); graph.add_node("finish",finish)
                graph.add_edge(START,"reason")
                graph.add_conditional_edges("reason",route,{"act":"act","finish":"finish","end":END})
                graph.add_conditional_edges("act",lambda s:"reason" if s["status"]=="running" else "end",{"reason":"reason","end":END})
                graph.add_edge("finish",END)
                # Prior messages are concise user/assistant chat, not stale tool IDs.
                messages=list(history or [])[-12:]+[HumanMessage(content=request)]
                result=await graph.compile().ainvoke({"messages":messages,"iterations":0,"calls":0,"trace":[],"status":"running"},config={"recursion_limit":2*MAX_ITERATIONS+5})
                last=result["messages"][-1]
                reply=last.content if isinstance(last,AIMessage) and not last.tool_calls else ""
                if isinstance(reply,list):
                    reply=" ".join(block if isinstance(block,str) else block.get("text","")
                                   for block in reply if isinstance(block,str) or (isinstance(block,dict) and block.get("type")=="text"))
                if result["status"]=="rate_limited":
                    wait=result["trace"][-1].get("suggested_wait_seconds")
                    reply=f"{provider} API rate limit reached. "+(f"Suggested wait: {wait} seconds. " if wait else "")+"Retry later or choose the other configured provider. Trip settings were retained."
                elif result["status"] == "insufficient_budget":
                    minimum = minimum_required_budget(ctx.trip)

                    reply = (
                        f"Your budget of {ctx.trip.budget:,} EGP "
                        f"is insufficient for this trip. "
                        f"The minimum mandatory cost is "
                        f"{minimum:,} EGP, excluding transportation "
                        f"and activities. "
                        "Please increase your budget or reduce "
                        "the number of days or travelers."
                      )
                elif result["status"] == "provider_unavailable":
                      reply = (
                        f"{provider} is temporarily unavailable "
                        "due to high server demand. "
                        "Please retry later or switch to another provider."
                       )
                elif result["status"] == "completed" and not reply:
                  reply = (
                     "Your travel itinerary has been successfully "
                     "generated and validated. "
                     "All prices are demonstration estimates."
                  )
                elif result["status"]!="completed":
                    reply=("No validated itinerary produced. "+(str(reply) if reply and result["status"]=="needs_input_or_no_valid_plan" else "Please revise constraints or retry."))
                return {"status":result["status"],"trip":ctx.trip,"plan":ctx.plan if result["status"]=="completed" else None,
                        "validation":ctx.validation,"sources":ctx.sources,"trace":result["trace"],"reply":reply,"provider":provider,
                        "history":messages+[AIMessage(content=str(reply))]}
    finally:
        kb.close()
