"""Scripted test model. Not AI, deliberately fails once to exercise the real loop."""
import json
from langchain_core.messages import AIMessage, ToolMessage
from .schemas import Trip

DEMO_TRIP=Trip(destination="Alexandria",budget=2700,days=3,travelers=1,interests=["history","beaches","food"])

class ScriptedModel:
    def __init__(self): self.index=0
    def bind_tools(self,tools): return self
    async def ainvoke(self,messages):
        self.index+=1
        def call(name,args):
            return {"name":name,"args":args,"id":f"demo-{self.index}-{name}","type":"tool_call"}
        if self.index==1:
            return AIMessage(content="",tool_calls=[
                call("search_attractions",{"destination":"Alexandria","interests":["history","beaches","food"]}),
                call("search_hotels",{"destination":"Alexandria"}),
                call("retrieve_travel_info",{"query":"history beaches food sightseeing Alexandria"}),
                call("estimate_transport",{"from_zone":"east","to_zone":"west"})])
        hits=next((json.loads(m.content)["result"] for m in messages if isinstance(m,ToolMessage) and m.name=="retrieve_travel_info" and json.loads(m.content).get("ok")),[])
        if not hits: return AIMessage(content="Demo retrieval failed.")
        plan={"hotel_id":"ah2" if self.index==2 else "ah1","days":[
            {"day":1,"visits":[{"attraction_id":"a1","start":"10:00"},{"attraction_id":"a4","start":"14:00"}]},
            {"day":2,"visits":[{"attraction_id":"a2","start":"10:00"},{"attraction_id":"a5","start":"14:00"}]},
            {"day":3,"visits":[{"attraction_id":"a7","start":"10:00"}]}],
            "source_ids":[h["chunk_id"] for h in hits[:2]]}
        if self.index in (2,3):
            return AIMessage(content="",tool_calls=[call("validate_itinerary",{"plan":plan})])
        return AIMessage(content="Scripted demonstration complete. The first plan was over budget; a lower-cost hotel was selected. All prices are fictional estimates.")
