# IAS technical requirements mapping & evaluation plan

| Requirement | Implementation / evidence |
|---|---|
| 4.1 LLM-based LangChain agent | travel/agent.py: ChatGroq / ChatGoogleGenerativeAI + bind_tools, live mode (API access needed) |
| Autonomous decisions | LLM chooses actions based on observations; scripted test is explicitly NOT proof of autonomy |
| Visible lifecycle | LangGraph reason/action/finish nodes; UI Agent Activity tab |
| Stop / iteration limit | max 15 model turns / 24 tool calls, graph conditional edges |
| Short-term memory | Streamlit session with last 12 messages, trip settings, previous itinerary |
| Graceful failures | Pydantic errors, tool error observations, transient MCP retry, model error status, bounded rate-limit retry and clear quota status, no valid plan status |
| 4.2 minimum 3, at least 2 custom | Seven tools written by team prototype, three MCP tools |
| Typed inputs/outputs | Pydantic trip, plan, data models and typed tool signatures; MCP result revalidated |
| Meaningful actions | SQLite querying, transport calculations, budget check, RAG |
| Side effects | No booking or destructive tools; in-memory updates only |
| 4.3 optional MCP | FastMCP STDIO, actual Python ClientSession runtime invocation; README startup |
| 4.4 LangChain | Both providers bind typed LangChain tools; LangGraph orchestration; separate prompts |
| Structured output | Plan and Validation schemas |
| Secrets | .env excluded; .env.example only |
| 4.5 RAG | 15 documents, cleaning, chunking, local embeddings and Chroma |
| Agent-controlled retrieval and sources | retrieve_travel_info, source IDs checked and displayed |
| RAG design justification | README notes chunk, overlap, k, embedding choice and limits |

## Actual local evaluation
See test_results.txt and demo_output.txt. Tests run with scripted model (no paid provider credentials). They check candidate rejection/revision, budget arithmetic, group rooms, overlap and source checks, invalid input, empty searches, invalid hotel, Chroma city filter, actual MCP tool invocation, simulated model failure, no unverified plan, invalid tool calls and iteration limit, state updates and UI. The fixed demo's cost goes from 3470 to 2570 EGP against 2700 EGP. These results do not evaluate real-model reasoning, real-world prices, or semantic retrieval quality.

## Suggested live evaluation (fill actual measured results before submission)
| Case | Expected result |
|---|---|
| Cairo / 2 days / 2 travelers / 5000 EGP / history | Correct room counts and day schedule |
| Alexandria / 3 days / 2700 EGP / history, beaches, food | Valid plan or transparent failure, no overbudget success |
| Luxor / 2 days / 100 EGP | No feasible plan, graceful response |
| Change number of travelers | Recalculate and retain other constraints |
| Change destination | Clear old source and hotel IDs and retrieve for new city |
| Unsupported city or very long trip | Ask clarification; do not validate |
| Ask for fabricated hotel ID | Reject unknown hotel |
| MCP failure or unavailable model | Report failure, no fake plan |
| Three requests with RAG | Check cited claims against actual document chunks |

Record completion rate, budget compliance among completed valid plans, citation accuracy, interest coverage, mean model iterations and latency. Test semantic vs hash retrieval on a set of manually labeled queries (e.g. Recall@4). No quality percentages are provided because no live provider evaluation has been run.

## Limitations
- Synthetic dataset and travel assumptions; no booking, routing API, real-time pricing, availability or calendar-aware opening hours.
- Supported scope three cities, 1–7 days, 1–8 travelers; repeat attractions disallowed, so some long itineraries may be infeasible.
- Interest matching uses exact tags. Unknown interests require clarification or warnings. Semantic RAG can retrieve relevant context but does not validate nuanced user intent.
- Budget excludes travel to the destination; meals and emergency reserve fixed per person/day.
- LLM may choose invalid arguments or stop early; validator catches known hard constraints, not all factual inaccuracies.
- Hash embeddings are lexical; optional semantic mode downloads a model and is not tested in this environment.
- Conversation history limited to a browser session; no persistent user profiles.
- No third-party MCP bonus implementation. Final report, proposal approval and slides are separate submission deliverables.

## V2 regression testing
Provider constructor and nested tool-schema binding checks use dummy API keys only. Simulated HTTP 429 tests exercise successful retry, max retries, explicit long Retry-After delays, Gemini retryDelay parsing, retention of trip settings and UI provider switching. No live Gemini or Groq API requests were made.
