import asyncio,json
from travel.agent import run
from travel.demo import DEMO_TRIP,ScriptedModel

async def main():
    r=await run(DEMO_TRIP,"Run reproducible offline scenario",model=ScriptedModel(),embedding_mode="hash",provider="Scripted demo")
    for event in r["trace"]:
        if event.get("name")=="validate_itinerary":
            print(json.dumps(event["observation"],indent=2))
        else: print(event.get("name",event["event"]))
    print("STATUS:",r["status"])
    if r["status"]!="completed": raise SystemExit(1)
if __name__=="__main__": asyncio.run(main())
