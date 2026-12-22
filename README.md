# AI Travel Planner Agent

**AIM414 — Autonomous Intelligent Systems (IAS) | 2026/2027**

An autonomous, budget-aware travel planner for Cairo, Alexandria, and Luxor. The system uses an LLM to select tools, retrieve travel knowledge, build a daily itinerary, validate it against constraints, and revise it through conversation. It is a planning prototype, not a booking service.

## Features

- Interchangeable Gemini and Groq providers using a shared LangChain tool interface.
- LangGraph reasoning, action, observation and termination workflow.
- Seven custom tools, including three tools exposed through a local MCP server.
- RAG over 15 local Markdown documents, with displayed document names and chunk IDs.
- Structured itinerary and validation through Pydantic.
- Deterministic group budget calculation, hotel room capacity, time slots, local travel and lunch breaks.
- Explicit numeric budget enforcement for supported English chat expressions.
- Short-term conversation memory, preference changes and itinerary replanning.
- Early rejection when mandatory accommodation, food and reserve exceed the budget.
- Bounded execution and retries for HTTP 429 and 503 errors.
- Streamlit interface with Itinerary, Budget, Sources and Agent Activity tabs.
- Offline scripted demonstration and automated tests.

## Data and scope

The supported cities are Cairo, Alexandria and Luxor; trips span 1–7 days for 1–8 travelers. The knowledge base is a curated prototype corpus. Attraction names refer to real places, but ticket prices, schedules, transport times and costs are synthetic demonstration estimates; hotel listings are fictional. The budget includes accommodation, meals, local transport, activities and reserve, and excludes intercity travel to/from the destination. No purchases or bookings are performed.

## Quick start — one-click setup and launch (Windows)

### Prerequisites

- Python 3.10 or a compatible newer version, available on PATH (Python 3.10.6 was used in the reported Windows test run).
- Git to clone the repository, or download and extract the ZIP from GitHub.
- Internet access for the initial dependency installation, semantic model download, and live LLM calls.
- An API key for Gemini or Groq if using Live LLM mode. No API key is required for the Offline scripted demo.

### Launch with `run.bat`

1. Clone the repository or select **Code → Download ZIP** on GitHub and extract it.
2. Open the project root (the folder containing `app.py`).
3. Double-click `run.bat` (or run `./run.bat` from PowerShell).
4. On the first run, the script creates the `.venv` virtual environment, installs the project dependencies (including semantic dependencies if the requirements file is present), and creates `.env` from `.env.example` if needed.
5. When the new `.env` opens, enter your own Gemini or Groq API key for Live LLM mode, save it, and continue in the terminal. Leave the keys blank if you only want the Offline scripted demo. Set `EMBEDDING_MODE=semantic` for semantic retrieval, or `EMBEDDING_MODE=hash` for the lightweight alternative.
6. Streamlit starts and opens the local application (normally `http://localhost:8501`). If the browser does not open automatically, use the URL shown in the terminal.

**Every subsequent launch:** double-click the same `run.bat` file. It reuses the existing virtual environment and `.env` and checks the required packages rather than recreating the environment. Initial installation and the first semantic model download may take longer than subsequent runs.

Keep the terminal open while using the application. Press `Ctrl+C` in the terminal to stop the server. If you need to change the provider keys or embedding mode later, edit `.env` locally and restart the application. Never commit `.env` or share API keys.

### Manual setup (alternative)

If the batch launcher is unavailable, or you prefer to configure the project manually, open a terminal in the project directory.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

For semantic retrieval, install the optional dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-semantic.txt
```

Edit the local `.env` file (do not commit or share it):

```dotenv
GOOGLE_API_KEY=your_gemini_key
GEMINI_MODEL=gemini-3.5-flash-lite
GROQ_API_KEY=your_groq_key
GROQ_MODEL=openai/gpt-oss-120b
EMBEDDING_MODE=semantic
```

Only one provider key is needed. Leave the unused key blank. Model names must be accessible on the selected account. Semantic mode uses a pretrained model that is downloaded on the first run; use `EMBEDDING_MODE=hash` as a lightweight offline retrieval alternative.

Run:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the local URL printed by Streamlit. Select **Live LLM**, choose a configured provider, enter trip settings and click **Generate itinerary**. Inspect the results and revise the trip using the chat interface. Provider switching is manual, not automatic.

For Linux/macOS, `run.bat` is not applicable. Follow the manual setup using `python3 -m venv .venv`, `.venv/bin/python` in place of the Windows Python executable, and `cp .env.example .env`.

### Offline demonstration and tests

```powershell
.\.venv\Scripts\python.exe demo.py
.\.venv\Scripts\python.exe -m pytest -v -p no:cacheprovider
```

Alternatively, select **Offline scripted demo** in Streamlit. It runs a fixed Alexandria scenario using a scripted model, actual MCP calls, vector retrieval in hash mode and validation, without calling an LLM API. It does not demonstrate autonomous LLM decisions or honor arbitrary form settings.

## Architecture

```mermaid
flowchart TD
    U[Trip settings and chat] --> R[LangGraph reason node]
    M[Session history and current trip] --> R
    R --> L[LangChain LLM and prompt template]
    L -->|Tool calls| A[Action node]
    A --> C[MCP client via STDIO]
    C --> S[FastMCP server]
    S --> D[SQLite fixtures and transport calculations]
    A --> K[RAG retrieval tool]
    K --> V[ChromaDB vector store]
    A --> P[Budget and itinerary validation]
    A --> H[Trip state update]
    D --> O[Tool observations]
    K --> O
    P --> O
    H --> O
    O -->|Continue if needed| R
    O -->|Valid candidate| F[Completed itinerary and budget]
    O -->|Infeasible or tool limit| E[Clear failure status]
    R -->|No valid candidate, model error or iteration limit| E
    F --> M
    E --> M
```

The model selects tools and their order. Tool observations are appended as structured messages. A valid itinerary ends the loop; independent limits of 15 model iterations and 24 tool calls bound execution. HTTP 429 and 503 responses have at most two application-level retries per invocation and bounded wait times. An unsuccessful run never presents an unverified itinerary as successful.

## Custom tools

| Tool | Purpose | Implementation |
|---|---|---|
| `search_attractions` | Find attractions by destination, interests and ticket limit | MCP / SQLite |
| `search_hotels` | Find fictional accommodation within a nightly price limit | MCP / SQLite |
| `estimate_transport` | Estimate zone-to-zone travel time and cost | MCP |
| `retrieve_travel_info` | Retrieve and cite destination knowledge | RAG / ChromaDB |
| `calculate_budget` | Compute group travel costs | Python |
| `validate_itinerary` | Check cost, time, IDs, sources and activity coverage | Python / Pydantic |
| `update_trip` | Update stated trip preferences | In-memory state |

The MCP server exposes the first three tools using STDIO. The agent starts it automatically as a child process, discovers its tools using an MCP client session and validates structured responses. To start the server manually for an MCP client, use `python -m travel.mcp_server`. Tools do not perform destructive external actions.

## RAG pipeline

```mermaid
flowchart LR
    A[15 local Markdown documents] --> B[Clean whitespace]
    B --> C[Chunk text]
    C --> D[Generate embeddings]
    D --> E[ChromaDB]
    Q[Agent retrieval query] --> F[Embed query]
    F --> E
    E --> G[Filter by city and retrieve nearest chunks]
    G --> H[Grounded context and source IDs]
```

| Setting | Value and rationale |
|---|---|
| Knowledge base | 15 documents: five per city, covering attractions, city guide, food culture, transport and tips |
| Chunking | RecursiveCharacterTextSplitter, 800 characters, to retain coherent short passages |
| Overlap | 150 characters, to preserve context across boundaries |
| Semantic embedding | SentenceTransformer all-MiniLM-L6-v2, 384-dimensional normalized vectors |
| Optional hash embedding | HashingVectorizer, 1024 dimensions, unigram/bigram lexical baseline with no model download |
| Vector store | Ephemeral ChromaDB with cosine distance |
| Retrieval | Top k=4 by default, filtered by current city metadata |
| Attribution | Exact chunk IDs and document names, validated against IDs retrieved during the run |

Chunk size, overlap and k are practical prototype choices, not experimentally optimized parameters. Semantic retrieval was reported to work in live mode and the local encoder check; offline automated tests use hash mode for reproducibility.

## Source layout

```text
run.bat                    Windows one-click setup and launch
app.py                     Streamlit interface and session state
demo.py                    Offline demonstration entry point
travel/
  agent.py                 LangGraph loop, tool wrappers and MCP client
  prompts.py               Model instructions and prompt template
  providers.py             Provider selection and retry policy
  schemas.py               Pydantic schemas
  data.py                  SQLite travel fixtures and transport assumptions
  mcp_server.py            FastMCP server
  planning.py              Cost and itinerary validation
  rag.py                   Loading, embeddings, vector store and retrieval
  demo.py                  Scripted test model
knowledge_base/            15 source Markdown documents
tests/                     Automated tests
requirements.txt           Core dependencies
requirements-semantic.txt  Semantic retrieval dependencies
.env.example               Example environment configuration without secrets
EVALUATION.md              Evaluation notes and limitations
```

## Evaluation

The reported Windows regression run collected **28 tests, all passed**, with no warnings in 18.63 seconds. This result predates the final prompt-template and semantic-mode changes; rerun the test suite on the final submission and record its actual result. The tests include MCP integration, budget arithmetic, room occupancy, validation, memory, provider configuration, retry simulation (429 and 503), UI and strict budget enforcement.

Live manual tests exercised both Gemini and Groq, all three cities, budget and duration changes, multiple travelers, destination and interest changes, source retrieval, insufficient-budget rejection and subsequent recovery.

Representative observed results:

| Case | Observed outcome |
|---|---|
| Cairo, four days, two travelers, 7,000 EGP | Valid itinerary costing 6,960 EGP; 40 EGP remaining |
| Alexandria, four days, two travelers, 8,000 EGP | Valid itinerary costing 5,640 EGP; 2,360 EGP remaining; Alexandria sources |
| Three-day single-traveler budget reduced to 500 EGP | Rejected; mandatory accommodation, food and reserve floor of 2,200 EGP |
| Budget restored to 5,000 EGP | Valid itinerary generated after the rejected request |
| Groq live run for Luxor | Completed with a validated itinerary |

These are example observations, not a claim that every live request succeeds. No token-optimization benchmark is claimed.

## Limitations and future work

- Synthetic travel data; no live pricing, bookings, current availability or calendar-aware opening hours.
- Exact interest tags and fixed city/duration scope constrain itinerary diversity.
- The budget parser supports documented explicit numeric English expressions; relative budget changes and ambiguous wording are not fully supported.
- The early budget floor excludes activity and transport costs; some infeasible requests are still detected only by validation or the iteration limit.
- Other preferences remain subject to LLM interpretation; the validator checks known structural and budget constraints, rather than all aspects of user intent.
- Memory is session-scoped; there is no cross-browser persistence, and a failed revision may replace the displayed result.
- Future work: richer feasibility checks, preserving the last valid plan, advanced performance monitoring, token optimization, automatic failover and real-time travel services.

## Academic integrity and security

The project uses synthetic prototype data. Keep API keys in a local environment file and ensure `.env`, `.venv`, caches and private credentials are not included in the public repository. The final report should declare AI assistance and document actual team contributions. All three team members should be able to explain the system and its limitations.
