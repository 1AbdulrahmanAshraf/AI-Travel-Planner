import asyncio
import os
import streamlit as st
from pydantic import ValidationError
from travel.agent import run
from travel.providers import settings, ProviderConfigError
from travel.demo import DEMO_TRIP, ScriptedModel
from travel.schemas import Trip
from travel.data import attractions, hotels

st.set_page_config(page_title="Travel Planner Agent",page_icon="🧭",layout="wide")
st.title("🧭 Travel Planner Agent")
st.caption("IAS · Budget-aware itinerary planning | Cairo, Alexandria, Luxor")
st.warning("Prototype only: all prices, opening hours, lodging and travel times are demonstration estimates. No booking or live travel data.")
if "history" not in st.session_state: st.session_state.history=[]
if "result" not in st.session_state: st.session_state.result=None
if "trip" not in st.session_state: st.session_state.trip=DEMO_TRIP
with st.sidebar:
    st.header("Trip settings")
    mode=st.radio("Mode",["Offline scripted demo","Live LLM"])
    provider=st.selectbox("LLM Provider",["Gemini","Groq"],disabled=mode=="Offline scripted demo")
    key_var,model_name=settings(provider)
    if mode=="Live LLM":
        st.caption(f"Model: {model_name}")
        if os.getenv(key_var, "").strip(): st.success(f"{key_var} configured")
        else: st.warning(f"Set {key_var} in .env and restart Streamlit.")
    t=st.session_state.trip
    with st.form("trip_form"):
        city=st.selectbox("Destination",["Cairo","Alexandria","Luxor"],index=["Cairo","Alexandria","Luxor"].index(t.destination))
        budget=st.number_input("Total budget (EGP)",min_value=1,max_value=1000000,value=t.budget)
        days=st.number_input("Days",min_value=1,max_value=7,value=t.days)
        people=st.number_input("Travelers",min_value=1,max_value=8,value=t.travelers)
        interests=st.multiselect("Interests",["history","art","architecture","archaeology","culture","nature","photography","walking","food","seafood","beaches","shopping","city"],default=[i for i in t.interests if i in ["history","art","architecture","archaeology","culture","nature","photography","walking","food","seafood","beaches","shopping","city"]])
        pace=st.selectbox("Pace",["relaxed","balanced","packed"],index=["relaxed","balanced","packed"].index(t.pace))
        submitted=st.form_submit_button("Generate itinerary",type="primary")
    if st.button("Reset conversation"):
        st.session_state.history=[]; st.session_state.result=None; st.session_state.trip=DEMO_TRIP
        st.rerun()
    if mode=="Offline scripted demo":
        st.info("Runs a fixed Alexandria scenario through actual MCP, RAG, validator and graph. It does not use an LLM or honor changed settings.")
    else:
        st.caption("Switch providers without editing code. Each needs its own API key.")

def execute(trip,request,offline=False):
    try:
        with st.spinner("Running agent…"):
            result=asyncio.run(run(trip,request,history=[] if offline else st.session_state.history,model=ScriptedModel() if offline else None,embedding_mode="hash" if offline else None, provider="Scripted demo" if offline else provider, previous_plan=st.session_state.result["plan"] if not offline and st.session_state.result and st.session_state.history else None))
        st.session_state.result=result
        st.session_state.history=result["history"]
        st.session_state.trip=result["trip"]
        return True
    except ProviderConfigError as e:
        st.error(str(e))
    except Exception as e:
        st.error(f"Could not run agent ({type(e).__name__}). Check setup, model access, and MCP dependencies.")
    return False

if submitted:
    try:
        if mode=="Offline scripted demo": execute(DEMO_TRIP,"Run scripted scenario",True)
        else:
            trip=Trip(destination=city,budget=budget,days=days,travelers=people,interests=interests,pace=pace)
            st.session_state.history=[]
            st.session_state.trip=trip
            st.session_state.result=None
            execute(trip,"Create a validated travel itinerary for these trip settings.")
    except ValidationError: st.error("Select at least one interest and valid trip settings.")

for msg in st.session_state.history:
    with st.chat_message("user" if msg.type=="human" else "assistant"):
        st.write(msg.content)
if mode=="Live LLM":
    prompt=st.chat_input("Ask for a revision, e.g. change budget to 4000 EGP")
    if prompt:
        if execute(st.session_state.trip,prompt):
            st.rerun()

r=st.session_state.result
if r:
    st.write("**Run status:**",r["status"])
    st.caption(f"Last run provider: {r['provider']}")
    if r["status"]=="rate_limited":
        st.warning("API quota reached. You can switch to the other configured provider and retry in chat.")
    tabs=st.tabs(["Itinerary","Budget","Sources","Agent Activity"])
    with tabs[0]:
        if r["plan"]:
            trip=r["trip"]; plan=r["plan"]
            st.subheader(f"{trip.days} days in {trip.destination}")
            ats={a.id:a for a in attractions(trip.destination)}
            hs={h.id:h for h in hotels(trip.destination)}
            if plan.hotel_id: st.write("Accommodation:",hs[plan.hotel_id].name,"(fictional)")
            for day in sorted(plan.days,key=lambda d:d.day):
                with st.expander(f"Day {day.day}",expanded=True):
                    for v in day.visits:
                        a=ats[v.attraction_id]
                        st.write(f"**{v.start} — {a.name}** · {a.duration} min · {a.ticket} EGP/person")
            for w in r["validation"].warnings: st.warning(w)
        else: st.info("No verified candidate for this run.")
    with tabs[1]:
        v=r["validation"]
        if v and v.budget:
            b=v.budget
            c1,c2,c3=st.columns(3)
            c1.metric("Budget",f"{r['trip'].budget:,} EGP")
            c2.metric("Candidate cost",f"{b.total:,} EGP")
            c3.metric("Remaining",f"{b.remaining:,} EGP")
            st.table([{"Category":x.title(),"EGP":getattr(b,x)} for x in ["accommodation","food","transport","activities","reserve"]])
            if v.issues: st.error("; ".join(v.issues))
            st.caption("Excludes travel to/from destination; all costs synthetic.")
        else: st.info("No budget calculated yet.")
    with tabs[2]:
        if r["plan"]:
            for sid in r["plan"].source_ids:
                h=r["sources"][sid]
                with st.expander(h["document"]+" — "+sid): st.write(h["text"])
        else: st.info("Sources will appear after validation.")
    with tabs[3]:
        for idx,event in enumerate(r["trace"],1):
            with st.expander(f"{idx}. {event.get('name',event['event'])}"):
                st.json(event)
