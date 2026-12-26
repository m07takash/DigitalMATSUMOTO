**[日本語](README.md)** | **English**

# Digital MATSUMOTO

<details>
<summary><strong>📑 Table of Contents (click to expand)</strong></summary>

- [Introduction](#introduction)
- [Design principles of this program](#design-principles-of-this-program)
- [Reference documents](#reference-documents)
- [Architecture overview](#architecture-overview)
- [Main modules](#main-modules)
- [Directory structure](#directory-structure)
- [Environment setup / installation](#environment-setup--installation)
  - [Prerequisites](#prerequisites)
  - [1. Clone the repository](#1-clone-the-repository)
  - [2. Build the Docker image](#2-build-the-docker-image)
  - [3. Start the container](#3-start-the-container)
  - [4. Create the configuration files (system.env / setting.yaml)](#4-create-the-configuration-files-systemenv--settingyaml)
  - [5. Launching the application (executed inside the container)](#5-launching-the-application-executed-inside-the-container)
  - [6. Verify operation](#6-verify-operation)
  - [7. Configuring Nginx reverse proxy (for production)](#7-configuring-nginx-reverse-proxy-for-production)
  - [8. Deploying to a closed network (Azure)](#8-deploying-to-a-closed-network-azure)
- [Setup guide](#setup-guide)
  - [Master data configuration](#master-data-configuration)
  - [RAG data configuration](#rag-data-configuration)
  - [Agent configuration](#agent-configuration)
  - [Practice configuration](#practice-configuration)
  - [Web search configuration](#web-search-configuration)
  - [Tool Plugin System (SKILL / Tool / Slash Command)](#tool-plugin-system-skill--tool--slash-command)
  - [Citation injection](#citation-injection)
  - [Auto URL fetching (as attachments)](#auto-url-fetching-as-attachments)
  - [User Memory (Hierarchical User Understanding)](#user-memory-hierarchical-user-understanding)
  - [Background job management](#background-job-management)
  - [How to launch](#how-to-launch)
- [Knowledge Explorer](#knowledge-explorer)
  - [Selecting a data source](#selecting-a-data-source)
  - [1. Overall](#1-overall)
  - [2. Trend (formerly Time-Series Analysis)](#2-trend-formerly-time-series-analysis)
  - [3. Topic (formerly Sensitivity Analysis)](#3-topic-formerly-sensitivity-analysis)
  - [4. Ask Agent](#4-ask-agent)
  - [PageIndex](#pageindex)
  - [Export / Report](#export--report)
  - [Session management](#session-management)
- [User Memory Explorer](#user-memory-explorer)
- [Performance Explorer](#performance-explorer)
  - [Data sources (precedence: PG → live folders → archives)](#data-sources-precedence-pg--live-folders--archives)
  - [Tab 1: Overview](#tab-1-overview)
  - [Tab 2: Knowledge / Book Utilization](#tab-2-knowledge--book-utilization)
  - [Integration with Chat tab Analytics Results](#integration-with-chat-tab-analytics-results)
- [Chat tab — other features](#chat-tab--other-features)
  - [Detail Information tabs](#detail-information-tabs)
  - [Session Summary (user-defined session dossier)](#session-summary-user-defined-session-dossier)
  - [Compare Agent — regression with KNOWLEDGE / BOOK exclusion](#compare-agent--regression-with-knowledge--book-exclusion)
  - [Draft input mode](#draft-input-mode)
  - [Feedback (comments on answers)](#feedback-comments-on-answers)
- [Batch Test (bulk Q&A evaluation)](#batch-test-bulk-qa-evaluation)
  - [Input Excel format](#input-excel-format)
  - [Output Excel format](#output-excel-format)
  - [Key features](#key-features)
  - [Result Analysis (instant)](#result-analysis-instant)
  - [LLM critique (on-demand)](#llm-critique-on-demand)
  - [Implementation notes](#implementation-notes)
- [Evaluation](#evaluation)
  - [Plugin architecture](#plugin-architecture)
  - [UI flow](#ui-flow)
  - [PersonalEvaluation plugin](#personalevaluation-plugin)
  - [Adding a new evaluation](#adding-a-new-evaluation)
- [API Reference](#api-reference)
  - [Endpoint list](#endpoint-list)
  - [POST /run — Send a message](#post-run--send-a-message)
  - [File attachments (`attachments` / `attachment_urls` / `/run_multipart`)](#file-attachments-attachments--attachment_urls--run_multipart)
  - [Session Summary API (`/sessions/{id}/summary` / `/session_summary_presets`)](#session-summary-api-sessionsidsummary--session_summary_presets)
  - [Execution examples](#execution-examples)
  - [LINE integration usage example](#line-integration-usage-example)

</details>

## Introduction

This program is published under the Apache 2.0 License and commercial use is permitted.
However, the developer assumes no responsibility for any user-side activities conducted using this program; please use it strictly at your own risk.

While this program has been used in business contexts, it is developed primarily for research or PoC purposes, and program updates are made at the developer's discretion.
When using it in an actual business setting, we recommend that you build and operate it in the optimal system environment, at your own judgment and responsibility, while complying with the Apache 2.0 License.

> **Before you start: API keys and usage charges**
>
> - This program calls external LLM APIs to generate answers and to load knowledge. **Chatting requires an LLM API key, including when you only try the bundled sample agents** (without a key the agents cannot answer). See "Prerequisites" under "Environment setup / installation" for the keys you need.
> - **API usage charges (per-token billing) are paid by you.** They arise mainly in these places:
>   - **Building RAG** (Update RAG Data in the WebUI): creating the embeddings that vectorize your knowledge. The first run covers every record; later runs only the records whose content changed. If you extract Graph RAG with an LLM (lane B), those LLM calls are charged too.
>   - **Chat**: every question runs the main LLM that writes the answer, plus embeddings for the knowledge search and support LLM calls such as Thinking, RAG query generation, meta search and digests. Depending on the settings, one turn calls an LLM many times. Web search, when used, adds the search API's charges.
>   - Other features that call an LLM — user memory updates, analytics, scheduled jobs — are charged each time they run.
> - The tokens a turn used are shown under Token Usage in the chat's **Detail Information**. Prices follow each provider's price list; set spending limits and manage costs in each provider's console.

Digital MATSUMOTO lab LLC

## Design principles of this program

- The main purpose is not work efficiency, but whether AI can reproduce human knowledge
- Make knowledge contributions observable
- Autonomy is not the goal. The thesis is whether humans themselves can grow while using AI
- Not dependent on any specific LLM
- Carefully crafted context design
- Avoid frameworks like LangChain or llama index (call the bare LLM API directly)
- A configuration that can run even in personal environments

## Reference documents

The ideas behind this program, and setup and authoring procedures more detailed than this README, are in the following documents.

- [Overview and architecture description(JPN)](docs/Overview_of_DigitalMATSUMOTO.pdf)
- [Feature list (conceptual level)](docs/FEATURE_LIST.en.md)
- [Knowledge graph authoring guide](docs/KNOWLEDGE_GRAPH_GUIDE.en.md) — how to write a graph for Graph RAG so the knowledge you want is actually retrieved
- [Knowledge graph skill (JPN)](docs/SKILL_KNOWLEDGE_GRAPH.md) — a skill definition that has an LLM turn text or a table into JSON (triples and node properties) that Graph RAG ingests as is
- [NGINX setup](docs/SETUP_NGINX.en.md) — a reverse proxy to publish the container over HTTPS (Let's Encrypt)
- [PostgreSQL setup (Docker)](docs/SETUP_POSTGRESQL.en.md) / [Azure PostgreSQL setup](docs/SETUP_POSTGRESQL_AZURE.en.md) — building the database for chat history and analytics from scratch
- [Migrating the Docker image to a closed network (Azure)](docs/SETUP_OFFLINE_DOCKER.en.md) — bringing a pre-built image into an environment without pip / Git / apt

Every document except the skill definition also has a Japanese version (the same name without `.en`).

## Architecture overview

This chapter explains what this program is built for (the conceptual model) and which parts realize it (the technical composition). For the role of each module see "Main modules" next, and for where files live see "Directory structure".

**How one turn is processed** (the WebUI chat and the API's `/run` take the same path):

1. **Accept** — lock the session so the same session cannot run twice at once.
2. **Thinking** (when enabled) — analyse the question and decide the execution settings: which practice (Habit), Books, Web search and SKILLs to use.
3. **BEFORE SKILLs** — tools that run before the answer, such as inserting Web search results into the input as reference material.
4. **The practice chain** — run the steps written in the practice in order. An LLM step does the following.
   - Web search (when enabled), RAG query generation and meta search (in parallel), and knowledge retrieval (Knowledge / Book; Vector, Graph, PageIndex)
   - Assemble the prompt, in this order: session summary → information about the dialogue partner (user memory) → knowledge → prompt template → user input → situation. The persona goes in the system prompt and earlier conversation is passed as memory
   - Run the main LLM, then citation injection
   - Save to the history. The conversation digest is generated in the background, and the turn is also exported to the analytics mirror when PostgreSQL is configured
5. **AFTER SKILLs** — tools that run after the answer (translation, sentiment scores, and so on). Their output is saved apart from the answer body and joined to it on display.
6. **Unlock** — release the session once the last step has been saved.

What was passed to the LLM, the knowledge referenced and the tokens of each turn can be checked in the chat's **Detail Information** and **Analytics Results**.

### Conceptual model: Original / AI / User three-way loop

The core design intent is to sustain a **loop of mutual understanding and growth among three parties**: "Original" (real Matsumoto), "Digital-twin AI" (Digital MATSUMOTO), and "User" (real Matsumoto himself, or a conversation partner). The technical architecture that follows is the machinery that implements this loop.

```
Real Matsumoto (Original)  ⇄  Digital MATSUMOTO (AI)  ⇄  Real Matsumoto (User)
```

Four directions of interaction drive the loop:

- **Original → AI**: feed the AI knowledge that is uniquely "you" (Personality / Knowledge / Habit)
- **AI → Original**: rediscover your true self through the AI (the AI as a mirror of self-understanding)
- **User → AI**: dialogue with the AI to accomplish something (work / creative co-production)
- **AI → User**: reflect on your current self through the AI (User Memory / Feedback insights)

All four flows are grounded in **Respect** (an attitude of honouring the counterpart) and sustained as a long-term loop by **Growth Management**. This is not a productivity tool — it is a co-cultivation environment where humans and AIs grow together. See [Overview and architecture description(JPN)](docs/Overview_of_DigitalMATSUMOTO.pdf) for details.

### Technical composition

```
[Streamlit UI / FastAPI / Jupyter Notebook]
          |
   DigiM_Execute.py        # Execution orchestration
          |
   DigiM_Agent.py          # Agent invocation
   DigiM_Context.py        # Context generation / RAG query
   DigiM_Session.py        # Session / chat history management
          |
   DigiM_FoundationModel.py  # LLM abstraction layer
   DigiM_Tool.py             # Tools (registered functions)
          |
[GPT / Gemini / Claude / Grok]
```

Agent settings (Personality, LLM in use, Knowledge) are managed in `user/common/agent/*.json`,
and the context is dynamically generated by combining prompt templates (`user/common/mst/prompt_templates.json`)
and RAG (ChromaDB).

## Main modules

| Module | Role |
|-----------|------|
| `DigiM_Execute.py` | Main execution engine |
| `DigiM_Session.py` | Session / chat history management |
| `DigiM_SessionStore.py` | Chat-history storage backend (`JSON` / `PostgreSQL` / `CosmosDB`, chosen by `SESSION_STORE_METHOD` in `setting.yaml`) |
| `DigiM_HistoryArchive.py` | Chat-history backup / purge / restore, and the copy of the analytics mirror to its backup tables (JSON / PostgreSQL / CosmosDB; one implementation behind the WebUI, CLI, scheduler and API) |
| `DigiM_MstStore.py` | Master-data storage backend for the ten files under `user/common/mst/` (`JSON` / `PostgreSQL`, one switch: `MST_STORE_METHOD` in `setting.yaml`) |
| `DigiM_Context.py` | Context generation / RAG processing |
| `DigiM_FoundationModel.py` | LLM abstraction (multi-LLM support) |
| `DigiM_Agent.py` | Agent settings management (template + persona override support) |
| `DigiM_AgentPersona.py` | Master of Agent Personas (Excel/RDB) |
| `DigiM_Auth.py` | Login user master (switchable JSON / RDB backend) |
| `DigiM_Roles.py` | Role master: lays each group's `Allowed` / `Defaults` / `Agent` under the user's own, and checks it |
| `DigiM_Tool.py` | Tool set (analytics, history operations, persona integration, etc.) |
| `DigiM_Util.py` | Common functions |
| `DigiM_Notion.py` | Notion API integration |
| `WebDigiMatsuAgent.py` | WebUI screen |
| `DigiM_API.py` | FastAPI endpoints |
| `DigiM_DB_Export.py` | PostgreSQL export / vectorization |
| `DigiM_VAnalytics.py` | Knowledge usage analysis |
| `DigiM_Guardrail.py` | Outbound guardrail that masks or blocks confidential data (API keys / PII) just before it reaches a web-search API |
| `DigiM_Graph.py` | GraphRAG (pure-structure knowledge graph: ingestion, entity resolution, path+neighborhood retrieval, usage analysis) |
| `DigiM_GraphDraft.py` | Knowledge Explorer's Add graph (draft nodes and edges together, draft with an LLM, show the graph code, write it on Save Graph) |
| `DigiM_GraphBuilder.py` | Knowledge-graph ingestion batch CLI (builds graph.json from mapping.json / dictionary.json) |
| `DigiM_GraphUtility.py` | Graph Utility rendering (deterministic-layout SVG, retrieval/generation views, tables) |
| `DigiM_GeneFeedback.py` | User feedback (CSV/Notion storage) |
| `DigiM_AgentMaintenance.py` | Checks, saving and backups for editing agents in the WebUI (Agent Maintenance) |
| `DigiM_UserMemory.py` | User Memory (History/Nowaday/Persona) storage abstraction (Excel/Notion/RDB) |
| `DigiM_UserMemorySetting.py` | User Memory On/Off 2-layer resolution (user master / system). Layers are stored in `Allowed["User Memory Layers"]` of `users.json` |
| `DigiM_UserMemoryBuilder.py` | "Information about the dialogue partner" context synthesis (prompt insertion before Knowledge). History uses MeCab x tag x time hybrid search |
| `DigiM_Scheduler.py` | Background scheduler (APScheduler / multi-job support / reloadable without restart) |
| `DigiM_ScheduledJobs.py` | Scheduled jobs master CRUD (read/write `user/common/mst/scheduled_jobs.json` and record execution results) |
| `DigiM_GeneUserMemory.py` | User Memory generation / diff merge / auto-approval / verification loop update / emotion/Big5 backfill for existing records (with CLI) |
| `DigiM_UserMemoryExplorer.py` | Backend of User Memory Explorer (cohort filtering / 3-layer aggregation / interest topic transitions / context synthesis for dialogue) |
| `DigiM_PerformanceExplorer.py` | Backend of the Performance Explorer User section and Agent summary (loads the analytics backup tables; keyword extraction, clustering, knowledge-utility aggregation, achievement scoring and its store, time and tokens per step) |
| `DigiM_GeneUserDialog.py` | (Deprecated) Legacy user dialog storage. Backward-compat shim to `DigiM_GeneUserMemory.py` |
| `DigiM_SupportEval.py` | Support Agent performance evaluation |
| `DigiM_Benchmark.py` | Support Agent speed / output comparison benchmark (CLI) |
| `DigiM_JobRegistry.py` | Background thread registration / cancellation (for stopping from the UI) |
| `DigiM_UrlFetch.py` | Auto-fetch of http(s) links in chat input (with subpage crawling support) |

## Directory structure

```
DigitalMATSUMOTO/
├── user/
│   ├── common/
│   │   ├── agent/                # Agent configuration JSON
│   │   ├── agent/persona_data/   # Agent persona xlsx (for multi-persona parallel execution)
│   │   ├── practice/             # Practice configuration JSON
│   │   ├── tool/                 # Tool plugins (.py, auto-loaded) — drop a .py file here to add a new tool/SKILL
│   │   ├── mst/                  # Master data (users, RAG, prompts, etc.)
│   │   ├── rag/chromadb/         # Vector DB (ChromaDB)
│   │   ├── rag/pages/            # PageIndex RAG (.md + _index.json)
│   │   ├── csv/                  # CSV data for RAG
│   │   ├── csv/pageindex/        # Excel-input PageIndex (Excel + per-page body files)
│   │   ├── analytics/knowledge_explorer/ # Saved sessions for Knowledge Explorer
│   │   ├── user_memory/          # User Memory (storage for history/nowaday/persona.xlsx, etc.)
│   │   └── temp/                 # Temp files for chat attachments / URL fetches, etc.
│   ├── session*/                 # Session data (chat history)
│   └── archive/                  # Session archive (ZIP)
├── test/                         # Benchmark / evaluation I/O (questions.xlsx, etc.)
├── setting.yaml                  # Folder paths and system settings (create by hand / gitignored)
├── setting.yaml_sample           # Its template
├── system.env                    # API keys and env vars (create by hand / gitignored)
├── system.env_sample             # Its template
├── startup.sh                    # Service launcher (create by hand / gitignored)
├── startup.sh_sample             # Its template
├── entrypoint.sh                 # Container CMD: idles and prints the setup checklist
├── requirements.txt              # Python package list
├── .dockerignore                 # Keeps config and session data out of the image
└── Dockerfile                    # Docker build definition
```

## Environment setup / installation

The program runs inside a Docker container. Steps 1–6 take you to a WebUI you can use from the browser; steps 7 and 8 are only for the environments that need them.

| Step | What | When |
|---|---|---|
| Prerequisites | Docker and an LLM API key | Required |
| 1–3 | Clone the repository, build the image, start the container | Required |
| 4 | Create the configuration files (`system.env` / `setting.yaml` / `startup.sh`) | Required; they are not in the image |
| 5–6 | Launch the application and verify it | Required |
| 7 | Nginx reverse proxy | When publishing over HTTPS / your own domain |
| 8 | Deploying to a closed network (Azure) | Environments without Internet access |

Once launched, the WebUI (Streamlit) listens on port 8501 and the API (FastAPI) on port 8899. Agents, RAG, master data and the rest are configured in the next chapter, "Setup guide".

### Prerequisites

- Docker is installed
- You have obtained an API key for one of the LLMs (OpenAI / Google Gemini / Anthropic Claude / Grok). Generating answers always needs a key, including chats with the bundled sample agents. API usage charges (per-token billing) arise each time you build RAG and each time you chat (see "Introduction")
- The embeddings used by knowledge vector search (RAG), conversation-memory similarity and analytics are made with an OpenAI embedding model (`EMBEDDING_MODEL` in `system.env`, default `text-embedding-3-large`). Even if you use an LLM other than OpenAI, prepare an OpenAI or Azure OpenAI (`EMBED_PROVIDER="azure"`) key for the embeddings

Prepare the following only for the features you use (the program starts without them).

- A Web search API key — to add Web information to answers (see "Web search configuration")
- PostgreSQL — to keep chat history or master data in a database, or to use the analytics mirror ([docs/SETUP_POSTGRESQL.en.md](docs/SETUP_POSTGRESQL.en.md))
- A Notion token — to use Notion as a RAG source or as the feedback store
- Ports 8501 (WebUI) and 8899 (API) free. To change them, change `-p` in "3. Start the container"

### 1. Clone the repository

```bash
git clone https://github.com/m07takash/DigitalMATSUMOTO.git
cd DigitalMATSUMOTO
```

### 2. Build the Docker image

```bash
docker build -t digimatsumoto .
```

The build automatically installs the following:
- Python3 and all packages listed in `requirements.txt`
- MeCab (Japanese morphological analyzer) + NEologd dictionary
- Japanese fonts (IPAex, Noto CJK)

### 3. Start the container

**The container comes up idle. No service starts on its own.**

```bash
docker run -d --name digimatsumoto \
  -p 8501:8501 \
  -p 8899:8899 \
  digimatsumoto
```

| Port | Purpose |
|-------|------|
| 8501 | Streamlit WebUI |
| 8899 | FastAPI endpoint |
| 8891 / 8895 | Spare (declared by `EXPOSE`; unused by the stock `startup.sh`) |

Note: Change the port numbers as needed.

The image deliberately contains **no `system.env`, `setting.yaml` or `startup.sh`** — `.dockerignore` keeps API keys and environment-specific paths out of it, so only the `*_sample` templates ship. The container therefore starts by reporting what is still missing and then waits.

```bash
docker logs digimatsumoto
```

```
==================================================================
 DigitalMATSUMOTO container is up. No service has been started.
==================================================================

Configuration files:
  [MISSING] system.env        <- cp system.env_sample system.env
  [MISSING] setting.yaml      <- cp setting.yaml_sample setting.yaml
  [MISSING] startup.sh        <- cp startup.sh_sample startup.sh
```

Work through the next steps until no `[MISSING]` remains. **`http://localhost:8501` will not respond yet** — nothing is listening. That is expected, not a fault.

> **To edit the files from the host**, add a volume mount. The configuration then lives outside the container and survives `docker rm`.
>
> ```bash
> docker run -d --name digimatsumoto \
>   -p 8501:8501 -p 8899:8899 \
>   -v $(pwd):/app/DigitalMATSUMOTO \
>   digimatsumoto
> ```
>
> Without a mount, the files you create in the next step exist only inside the container and **are lost on `docker rm`**.

### 4. Create the configuration files (system.env / setting.yaml)

Enter the container and create three files from their templates. All three are covered by `.gitignore` and `.dockerignore`, so **they exist neither in the repository nor in the image — you always create them yourself.**

```bash
docker exec -it digimatsumoto bash

cp system.env_sample   system.env     # API keys, DB connection (edit this; vim is in the image)
cp setting.yaml_sample setting.yaml   # folder layout, defaults (usually fine as-is)
cp startup.sh_sample   startup.sh     # launcher (copied with its executable bit)
```

`setting.yaml` is read at import time for folder paths, so **the app fails to start without it**. Copy it even when no edit is needed.

Then edit `system.env`.

**Required settings:**

| Variable | Description |
|------|------|
| `OPENAI_API_KEY` | OpenAI API key (used for GPT and Embedding models) |

> Depending on the LLM you use, also set `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, and `XAI_API_KEY`.

**Basic settings:**

| Variable | Default | Description |
|------|-----------|------|
| `TIMEZONE` | `Asia/Tokyo` | Timezone |
| `LOGIN_ENABLE_FLG` | `N` | Enable login authentication (`Y` to enable) |
| `LOGIN_AUTH_METHOD` | `JSON` | Login authentication method (older path). `JSON`: uses `USER_MST_FILE` / `RDB`: uses the PostgreSQL `digim_users` table (auto-created on first access). When `setting.yaml` sets `MST_STORE_METHOD=PostgreSQL` that takes precedence and this value is ignored |
| `DEFAULT_GROUP` | `User` | Group whose role ([role master](#role-master)) is the base for everyone; people whose groups have no role get this role too |
| `HISTORY_ARCHIVE_API_TOKEN` | (unset) | Token that enables the API's `/admin/history/*` endpoints (history backup / purge / restore). Unset means they return 403. Has no effect on the WebUI / CLI / scheduler |
| `COOKIE_SECRET` | (unset) | Key that signs the login cookie. **Always set a long random value of your own**: unset, a fallback written in the source code signs the cookie, and anyone who knows it can make one for any user. Changing it logs everybody out |
| `AGENT_PERSONA_SOURCE` | `EXCEL` | Source of Agent Personas. `EXCEL`: xlsx under `user/common/agent/persona_data/` / `RDB`: `digim_agent_personas` table / `NOTION`: the Notion DBs named in the agent's `PERSONA_NOTION_DBS` / `BOTH`: Excel and RDB merged. A comma-separated list such as `NOTION,EXCEL` merges in that order (the earlier source wins for the same persona_id) |
| `USER_MEMORY_HISTORY_BACKEND` / `NOWADAY_BACKEND` / `PERSONA_BACKEND` | `EXCEL` | Storage backend for each User Memory layer (EXCEL/NOTION/RDB). See "User Memory (Hierarchical User Understanding)" for details |
| `USER_MEMORY_DEFAULT_LAYERS` | `persona,nowaday,history` | System default enabled layers for User Memory (empty string `""` turns all off) |
| `USER_MEMORY_AUTO_APPROVE_THRESHOLD` | `0.8` | Threshold for auto-approving Persona items by confidence |
| `USER_MEMORY_PERSONA_MAX_CHARS_PER_FIELD` | `300` | Max character count retained per Persona field |
| `USER_MEMORY_HISTORY_MAX_CHARS` | `800` | Max total character count for History memory injection |
| `EMBEDDING_MODEL` | `text-embedding-3-large` | Embedding vector model (also used to select the tiktoken tokenizer) |
| `EMBED_PROVIDER` | `openai` | Embedding generation provider: `openai` or `azure`. When `azure`, used together with `AZURE_OPENAI_*` and `AZURE_OPENAI_EMBED_MODEL` |
| `TRANSCRIBE_PROVIDER` | `openai` | Speech-to-text (Whisper) provider: `openai` or `azure`. When `azure`, used together with `AZURE_OPENAI_WHISPER_MODEL` |
| `WEB_TITLE` | `Digital Twin` | Title of the WebUI |
| `WEB_DEFAULT_AGENT_FILE` | `agent_10Sample.json` | Default agent in the WebUI |
| `WEB_MAX_UPLOAD_SIZE` | `500` | File upload limit (MB) |

**Master file settings:**

| Variable | Default | Description |
|------|-----------|------|
| `USER_MST_FILE` | `sample_users.json` | User master |
| `RAG_MST_FILE` | `sample_rags.json` | RAG master |
| `PROMPT_TEMPLATE_MST_FILE` | `sample_prompt_templates.json` | Prompt templates |

**Optional settings (PostgreSQL):**

To use the analytics DB, configure the following (see `docs/SETUP_POSTGRESQL.en.md` / `docs/SETUP_POSTGRESQL_AZURE.en.md` for details).

| Variable | Description |
|------|------|
| `POSTGRES_HOST` | Host name |
| `POSTGRES_PORT` | Port number |
| `POSTGRES_DB` | Database name |
| `POSTGRES_USER` | User ID |
| `POSTGRES_PASSWORD` | Password |

**Optional settings (Notion integration):**

Configure when using Notion as the storage destination for feedback or RAG data.

| Variable | Description |
|------|------|
| `NOTION_VERSION` | Notion API version (`2022-06-28`) |
| `NOTION_TOKEN` | Notion integration token |
| `NOTION_MST_FILE` | Notion DB definition file (`sample_notion_db.json`) |

**Optional settings (Azure OpenAI Service):**

Configure when using deployments such as gpt-* / dall-e / gpt-image-* on Azure as chat/image generation engines, and when running embedding or audio transcription via Azure.

| Variable | Description |
|------|------|
| `AZURE_OPENAI_ENDPOINT` | Endpoint URL of the Azure OpenAI resource |
| `AZURE_OPENAI_API_KEY` | API key |
| `AZURE_OPENAI_API_VERSION` | API version for the chat/image engine (default `2024-12-01-preview` / required for gpt-5 series). Per-agent overrides go in `PARAMETER.api_version` |
| `AZURE_OPENAI_EMBED_MODEL` | Embedding deployment name (used when `EMBED_PROVIDER="azure"`) |
| `AZURE_OPENAI_WHISPER_MODEL` | Whisper deployment name (used when `TRANSCRIBE_PROVIDER="azure"`) |

In the agent JSON, specify `FUNC_NAME: "generate_response_T_azure_openai"` under `ENGINE.LLM`, and `"generate_image_azure_dalle"` under `ENGINE.IMAGEGEN`. In `MODEL`, put the **deployment name on Azure**. For `gpt-5*` / `o1` / `o3` / `o4` series, `max_tokens` is automatically translated to `max_completion_tokens`.

**OpenAI / Azure combination examples:**

| Mode | env settings |
|---|---|
| OpenAI only (legacy) | Nothing to change (`EMBED_PROVIDER` / `TRANSCRIBE_PROVIDER` may be omitted; only `OPENAI_API_KEY` is required) |
| Fully Azure | `EMBED_PROVIDER="azure"` / `TRANSCRIBE_PROVIDER="azure"` + the full `AZURE_OPENAI_*` set. In the agent JSON, choose the `generate_response_T_azure_openai`-family. The OpenAI WebSearch tool has no Azure equivalent and should not be used |
| Mixed | `EMBED_PROVIDER` / `TRANSCRIBE_PROVIDER` can be switched independently per subsystem (e.g., chat=OpenAI, embedding=Azure) |

### 5. Launching the application (executed inside the container)

Once the configuration files exist, **`./startup.sh` is the standard way to start** — it brings up the Streamlit WebUI and FastAPI together.

```bash
docker exec -it digimatsumoto ./startup.sh
```

If `system.env` or `setting.yaml` is missing it stops with the reason instead of failing deep inside the app:

```
[startup.sh] system.env is missing. Copy system.env_sample to system.env and edit it first.
```

**To run it detached** (`docker exec -it` ties Streamlit to that session, so it stops when you disconnect):

```bash
docker exec -d digimatsumoto ./startup.sh
```

FastAPI logs to `/var/log/digim_api.log` inside the container.

**To start only the WebUI** (for debugging):

```bash
docker exec -it digimatsumoto bash
streamlit run WebDigiMatsuAgent.py --server.port 8501 --server.address 0.0.0.0
```

> Without `--server.address 0.0.0.0`, it may not be accessible from outside the container (the host's browser).

**To stop** — press `Ctrl-C` for a foreground Streamlit, or:

```bash
docker exec digimatsumoto pkill -f "streamlit run"
docker exec digimatsumoto pkill -f gunicorn
```

> **Services do not come back after `docker restart` or a host reboot.** The container returns to its idle state, so run `./startup.sh` again — the services are no longer PID 1.
>
> For unattended operation, mount the configuration and opt into auto-start. **The mounted paths must already exist on the host** — Docker silently creates an empty *directory* for a missing source, which then breaks startup. If you created the files inside the container, copy them out first.
>
> ```bash
> # Pull the files you created inside the container back to the host
> for f in system.env setting.yaml startup.sh; do
>   docker cp digimatsumoto:/app/DigitalMATSUMOTO/$f ./$f
> done
>
> docker rm -f digimatsumoto
> docker run -d --name digimatsumoto \\
>   -p 8501:8501 -p 8899:8899 \\
>   -v $(pwd)/system.env:/app/DigitalMATSUMOTO/system.env \\
>   -v $(pwd)/setting.yaml:/app/DigitalMATSUMOTO/setting.yaml \\
>   -v $(pwd)/startup.sh:/app/DigitalMATSUMOTO/startup.sh \\
>   -v $(pwd)/user:/app/DigitalMATSUMOTO/user \\
>   -e DIGIM_AUTOSTART=true \\
>   --restart unless-stopped \\
>   digimatsumoto
> ```
>
> `user/` is mounted too: `.dockerignore` keeps `user/session*/` out of the image, so without a mount **sessions and analytics vanish when the container is removed**.
>
> `entrypoint.sh` runs `./startup.sh` only when `DIGIM_AUTOSTART=true`. **The default is `false` (start nothing).**

### 6. Verify operation

With `./startup.sh` running, open `http://localhost:8501`; the WebUI should appear.

If it does not, check the container first:

```bash
docker logs digimatsumoto          # the configuration checklist
docker exec digimatsumoto ps aux | grep -E "streamlit|gunicorn"
```

| Symptom | Cause |
|---|---|
| `docker logs` still shows `[MISSING]` | Configuration not created — go back to step 4 |
| All `[ok]` but nothing on 8501 | `./startup.sh` was never run (starting the container does not start services) |
| Stopped responding after `docker restart` | By design — run `./startup.sh` again |

### 7. Configuring Nginx reverse proxy (for production)

When using HTTPS or operating under a domain, place Nginx as a reverse proxy. The following is an example configuration with Azure VM + Let's Encrypt.

#### Global settings (`/etc/nginx/nginx.conf`)

Add the following inside the `http` block. This setting is required if you get errors (413) when uploading files (PPTX/PDF, etc.).

```nginx
http {
    client_max_body_size 500m;  # Default: 1m
    ...
}
```

#### Site settings (`/etc/nginx/sites-available/your-site`)

```nginx
# HTTP -> HTTPS redirect
server {
    listen 80;
    server_name your-domain.example.com;

    # For Let's Encrypt certificate renewal
    location /.well-known/acme-challenge/ {
        root /var/www/html;
    }

    location / {
        return 301 https://$host$request_uri;
    }
}

# HTTPS main site
server {
    listen 443 ssl;
    server_name your-domain.example.com;

    ssl_certificate     /etc/letsencrypt/live/your-domain.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.example.com/privkey.pem;

    # Streamlit WebUI
    location / {
        proxy_pass http://127.0.0.1:8501/;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
        proxy_connect_timeout 10s;

        # WebSocket support (required by Streamlit)
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # FastAPI
    location /api/ {
        proxy_pass http://127.0.0.1:8899/;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
        proxy_connect_timeout 10s;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

#### Enable and reload

```bash
# Enable the site configuration
sudo ln -s /etc/nginx/sites-available/your-site /etc/nginx/sites-enabled/

# Syntax check
sudo nginx -t

# Reload
sudo systemctl reload nginx
```

> **About WebSocket support:** Streamlit communicates over WebSocket, so the `proxy_http_version 1.1` setting and the `Upgrade` / `Connection` headers are required. Without them the WebUI does not function correctly.

> **About timeouts:** LLM execution can take tens of seconds to a few minutes, so set `proxy_read_timeout` / `proxy_send_timeout` to a sufficiently large value (300s or more).

### 8. Deploying to a closed network (Azure)

To deploy into a closed (air-gapped) Azure environment where pip / Git / apt are unavailable, carry a pre-built Docker image over in its entirety from an internet-connected environment. For the full procedure — saving and splitting the image as a tar, transferring and loading it, and switching to Azure OpenAI (changing `FUNC_NAME` in the agent definitions) — see [docs/SETUP_OFFLINE_DOCKER.en.md](docs/SETUP_OFFLINE_DOCKER.en.md).

#### One-step switch to Azure / AWS (`scripts/switch_cloud.py`)

Switches the agents' engines, embedding, transcription and web search to Azure or AWS in one go. Without options it **only shows the plan**; it writes only with `--apply`, taking a snapshot first so the switch can be undone.

```bash
python3 scripts/switch_cloud.py azure            # plan only (nothing is written)
python3 scripts/switch_cloud.py azure --apply    # switch
python3 scripts/switch_cloud.py aws --apply
python3 scripts/switch_cloud.py restore user/common/agent/_backup/cloud_switch_azure_<timestamp> --apply
python3 scripts/switch_cloud.py status           # where each agent runs now
```

| What | Azure | AWS |
|---|---|---|
| `ENGINE.LLM` of every agent | The Azure OpenAI (Azure AI Foundry) engines become `ACTIVE` and `DEFAULT`, all others `ACTIVE: false`. An agent without one gets a copy of its GPT engine as `<name>-Azure` (`MODEL` is the deployment name) | The same with Bedrock; a missing one is added as `<name>-Bedrock` (`MODEL` is the inference profile `us.openai.<model>`) |
| `ENGINE.IMAGEGEN` | Switched the same way to `generate_image_azure_dalle` | No Bedrock image engine, so left as is (and listed) |
| Embedding and transcription (`system.env`) | `EMBED_PROVIDER` / `TRANSCRIBE_PROVIDER` set to `azure` | Not supported, so left as is (and listed) |
| Web search (`setting.yaml`) | `WEB_SEARCH_DEFAULT` set to `AzureOpenAI`; the other `WEB_SEARCH_ENGINES_AVAILABLE` entries commented out | The same with `Bedrock` |

At the end it lists **the models to deploy and the agents that use them** (by default / selectable), the web search, embedding and transcription models, the `system.env` keys needed (set or not set, never the values), what cannot move into the closed network (read-aloud; on AWS also images, embedding and transcription), and persona `Engine` settings that have to be cleared. The same list is kept in the snapshot as `report.md`.

- Restart the WebUI / API / scheduler after switching (`system.env` and `setting.yaml` are read at start-up)
- A persona's `Engine` can only be an engine that is active (`ACTIVE`) in the agent. One pointing at an engine the switch turned off stops the turn with an error at the start, so nothing is called outside the closed network. Clear the listed ones (empty or `USER`) in Notion and so on
- For embedding, deploy the same model on Azure that the RAG data was made with (a different model gives vectors that do not match, and every RAG would have to be rebuilt)
- The snapshot also holds a copy of `system.env` (with API keys, so it is kept with permission 600). Delete it once it is no longer needed

---

## Setup guide

This chapter configures the agent and its knowledge on the environment launched in the previous chapter. The bundled samples (`sample_*.json`, `agent_10Sample.json` and so on) work as they are, so the quickest route is to get it running first and then read and change the sections you need. Note that the samples also call real LLM APIs, so they need an API key, and chatting and building RAG incur API usage charges. The sections are ordered as: what an agent needs to run (master data, the history store, knowledge, the agent itself, the processing flow), features that supplement answers, then operations.

| Section | What it decides |
|---|---|
| Master data configuration | The masters under `user/common/mst/`: login users and permissions, the RAG list, prompt templates and so on. Kept in JSON or PostgreSQL |
| Chat-history storage backend | Where chat history is stored (JSON / PostgreSQL / CosmosDB), the analytics mirror and history archiving |
| RAG data configuration | Preparing and ingesting the knowledge the agent holds (Vector / Graph / PageIndex) |
| Agent configuration | One JSON with the persona, the LLM, knowledge, Habits, SKILLs and so on |
| Practice configuration | In what order a turn calls LLMs and tools (the chain) |
| Web search configuration | The search engines used to add Web information to answers, and how results are injected |
| Tool Plugin System | Adding non-LLM actions (SKILL / Tool / slash commands) |
| Citation injection | The extra pass that adds `[N]` markers and References for the sources |
| Auto URL fetching | Fetching the page behind a URL in the input as an attachment |
| User Memory | Remembering the dialogue partner's traits, interests and values across sessions |
| Background job management | Listing and cancelling running jobs such as RAG updates and digest generation |
| How to launch | The commands that start the WebUI, the API and the benchmark |

### Master data configuration

Place the master data under `user/common/mst/`. Files prefixed with `sample_` are bundled as samples and work as-is, but typically you copy and customize them as follows.

| Sample file | Operational file | Purpose |
|----------------|------------|------|
| `sample_users.json` | `users.json` | User master |
| `sample_roles.json` | `roles.json` | Role master (menus, defaults and first agent per group) |
| `sample_rags.json` | `rags.json` | RAG master |
| `sample_prompt_templates.json` | `prompt_templates.json` | Prompt templates |
| `sample_category_map.json` | `category_map.json` | Category definitions |
| `sample_notion_db.json` | `notion_db.json` | Notion DB definitions |
| `sample_scheduled_jobs.json` | `scheduled_jobs.json` | Scheduled jobs (created on the Scheduler screen) |
| `sample_session_summary_presets.json` | `session_summary_presets.json` | Session summary templates |
| `sample_messages.json` | `messages.json` | Progress messages shown while a turn runs (per-service wording, skill display names) |
| `sample_services.json` | `services.json` | Per-service (`SERVICE_ID`) settings: where scheduled jobs send messages for the front end, how many per request, and the interval |
| `sample_web_search_guard.json` | `web_search_guard.json` | Web search guardrail settings |

A master whose working file does not exist is read from its `sample_` file (the working file is written the first time it is saved from the screen).

To switch to operational files, change the master file settings in `system.env`.

```env
USER_MST_FILE=users.json
RAG_MST_FILE=rags.json
PROMPT_TEMPLATE_MST_FILE=prompt_templates.json
```

#### Editing in the WebUI (Master Maintenance)

Users with `Allowed["Master Maintenance"]: true` get **Master Maintenance** in the view switcher at the top (default `false`). The ten masters are edited on one screen, in the JSON files or the `digim_mst` rows depending on `MST_STORE_METHOD` (users also covers the `digim_users` table of `LOGIN_AUTH_METHOD=RDB`).

- **Entry** edits one entry at a time (prompt templates one under `PROMPT_TEMPLATE` / `SPEAKING_STYLE` at a time, with the template body as plain text); **Whole document** edits the whole master as JSON. Entries can be added and deleted.
- The shape is checked before saving (e.g. a template outside `PROMPT_TEMPLATE`, a duplicate `job_id`, or a token written straight into a `services` `PUSH` is an error).
- **A save is refused when the master changed after it was opened** (another user, the scheduler writing `last_run`, another tab). Press **Reload** and apply the edit again.
- Before saving, the previous version is written to `user/common/mst/_backup/<master>/` (either backend; the newest 30 per master). Restore one from **Backups**.
- users' `PW` shows as `********`: leave it to keep the password, or type a new one to store its bcrypt hash.
- When a change takes effect is shown per master (users at next login, rags after Update RAG, scheduled_jobs after Reload Schedulers, ...). In PostgreSQL mode other processes see it up to `MST_STORE_CACHE_SEC` later.

#### Progress messages (`messages` master)

The one line shown while a turn runs (the WebUI's "⏳ ...", the API's `progress.message`) is worded from `user/common/mst/messages.json` (sample `sample_messages.json`). Anything not in the master keeps the previous English. Edit it from **Progress messages** in Master Maintenance.

```json
{
    "STATUS": {
        "llm_running": {"DEFAULT": "Thinking about your answer…", "LINE": "Give me a moment"},
        "chain_running": {"DEFAULT": "Agent {index} of {count} running ({type})"}
    },
    "SKILL": {
        "refine_expression": {"AFTER": "Polishing the wording", "LINE": {"AFTER": "Tidying it up"}},
        "WebSearch": {"DEFAULT": "Searching the web"}
    }
}
```

- `STATUS` is per step (`web_search_start` / `rag_query_gene_start` / `rag_start` / `llm_running` / `citations_inserting` / `digest_generating` / `thinking` / `thinking_turn` / `thinking_preview` / `thinking_turn_preview` / `personas_selecting` / `skill_before` / `skill_after` / `chain_running` / `batch_qa` / `running`). `DEFAULT` is the base wording; a `SERVICE_ID` key (`Streamlit`, `LINE`, ... — the calling service) overrides it.
- `{turn}` `{max_turns}` `{max}` `{name}` `{index}` `{count}` `{type}` `{sheet}` ... are filled with the step's values (the save-time check lists which ones a step has; an unfilled `{...}` is shown as written).
- `SKILL` holds a display name per skill (`BEFORE` / `AFTER` / `DEFAULT` for both, with per-service overrides). A skill without one keeps the previous "SKILL[AFTER]:refine_expression" line. Several rewriting skills running together read as one line joined by " / ".
- The API's `progress` also returns `message_code` / `message_params`, so a front end can word the step itself.

#### Master-data storage backend

The ten masters under `user/common/mst/` (`users` / `roles` / `rags` / `prompt_templates` / `notion_db` / `category_map` / `scheduled_jobs` / `session_summary_presets` / `services` / `messages`) switch backend **together** through **`MST_STORE_METHOD`** in `setting.yaml`. Default is **JSON** (files, as before).

| Mode | Storage | Notes |
|---|---|---|
| **JSON** (default) | `user/common/mst/*.json` | Zero extra deps. Hand-editable, diffable in git |
| **PostgreSQL** | `digim_mst` table (one row per master, JSONB) | Lets several instances share one set of masters. Reads are cached per process for `MST_STORE_CACHE_SEC` (default 10 s) |

- Flipping the setting migrates nothing by itself: `python3 DigiM_MstStore.py import` copies JSON → DB once, `export` writes DB → JSON back (`list` shows which masters have a row / a file).
- When the database is unreachable, that one call reads the JSON file and logs an error, so the app still boots.
- `LOGIN_AUTH_METHOD=RDB` (`digim_users`) is the older path and only applies while `MST_STORE_METHOD` is `JSON`; under `PostgreSQL` users live in `digim_mst` too and the old flag is ignored with a warning.
- Code reads a master through `DigiM_MstStore.load("<logical name>")`, never by opening the file path.

### Chat-history storage backend

Selected via `SESSION_STORE_METHOD` in `setting.yaml`. Default is **JSON** (the historical one-file-per-session behaviour). For sessions that reach hundreds of turns, or when multiple processes need to write concurrently, PostgreSQL / CosmosDB are recommended.

| Mode | Storage | Notes |
|---|---|---|
| **JSON** (default) | Rewrites the whole `user/<prefix><session_id>/chat_memory.json` on every turn | Zero extra deps. Fine for small sessions. Read/write cost scales with total turn count |
| **PostgreSQL** | Row per turn (JSONB payload) in the `digim_chat_history` table | Turn-level UPSERT stays fast on long sessions. Separate table from the analytics `digim_dialogs` mirror |
| **CosmosDB** | Document per turn in a SQL API container (partition key `/session_id`) | Standard enterprise chat-bot shape on Azure |

**Common rules**:
- Switching `SESSION_STORE_METHOD` never breaks existing sessions — any `chat_memory.json` still on disk keeps being read/written via the JSON path.
- Only new sessions land in the configured backend.
- Side files (`status.yaml`, `vec/*.npy`, `contents/`, `analytics/`) always stay on disk regardless of the setting.
- **When PostgreSQL / CosmosDB cannot be reached**, `SESSION_STORE_FALLBACK` (`setting.yaml`) decides. The default `"none"` fails the read or write, so the turn fails. `"file"` uses the local `chat_memory.json` for that call, but a DB session then reads as empty and the file it writes wins from then on, so once the DB is back the session shows only the outage turns (the session IDs written are logged as errors).

#### PostgreSQL backend setup

**1. Connection info in `system.env`**

```env
POSTGRES_HOST=your-host.example.com
POSTGRES_PORT=5432
POSTGRES_DB=digimatsu
POSTGRES_USER=digim_app
POSTGRES_PASSWORD=***
# Optional: SSL mode. Defaults to require (mandatory on Azure Postgres).
POSTGRES_SSLMODE=require   # or "prefer" / "disable"
```

**2. Switch `setting.yaml`**

```yaml
SESSION_STORE_METHOD: "PostgreSQL"
```

**3. Create the table** (auto-created on first write, but DBAs can pre-provision with the DDL below)

```sql
-- Runtime chat-history storage. Row per (seq, sub_seq); payload in JSONB.
-- sub_seq = 0 encodes the SETTING row, sub_seq >= 1 is a dialog turn.
CREATE TABLE IF NOT EXISTS digim_chat_history (
    session_id  TEXT      NOT NULL,
    seq         INTEGER   NOT NULL,
    sub_seq     INTEGER   NOT NULL,
    data        JSONB     NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (session_id, seq, sub_seq)
);
CREATE INDEX IF NOT EXISTS idx_digim_chat_history_session
    ON digim_chat_history (session_id);
CREATE INDEX IF NOT EXISTS idx_digim_chat_history_session_seq
    ON digim_chat_history (session_id, seq DESC);

-- Master data (users / rags / prompt_templates / notion_db / category_map /
-- scheduled_jobs / session_summary_presets / services / messages) when MST_STORE_METHOD=PostgreSQL.
-- One row per master; the payload is the whole JSON document.
CREATE TABLE IF NOT EXISTS digim_mst (
    name        TEXT PRIMARY KEY,
    data        JSONB NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- History retention (DigiM_HistoryArchive). Same shape as digim_chat_history,
-- plus when the copy was taken; updated_at is the live row's own timestamp.
CREATE TABLE IF NOT EXISTS digim_chat_history_archive (
    session_id  TEXT        NOT NULL,
    seq         INTEGER     NOT NULL,
    sub_seq     INTEGER     NOT NULL,
    data        JSONB       NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL,
    archived_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- Set when the turn was pruned out of live (kept here; restorable).
    pruned_at   TIMESTAMPTZ,
    pruned_zip  TEXT,
    PRIMARY KEY (session_id, seq, sub_seq)
);
-- One row per backed-up session: what was copied, and whether it was purged.
CREATE TABLE IF NOT EXISTS digim_chat_history_archive_sessions (
    session_id   TEXT PRIMARY KEY,
    rows         INTEGER     NOT NULL,
    content_md5  TEXT        NOT NULL,
    backed_up_at TIMESTAMPTZ NOT NULL,
    purged_at    TIMESTAMPTZ,
    zip_name     TEXT,
    restored_at  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_digim_chat_history_archive_sessions_purged
    ON digim_chat_history_archive_sessions (purged_at);
```

The indexes for the existing tables (`digim_sessions` / `digim_dialogs` / `digim_references` / `digim_user_memory_*`) are collected under "Create Indexes" in [docs/SETUP_POSTGRESQL.en.md](docs/SETUP_POSTGRESQL.en.md); all are `IF NOT EXISTS`, so re-running them on an existing database is safe. The analytics backup tables (`digim_sessions_archive` / `digim_dialogs_archive` / `digim_references_archive`) follow the mirror's columns, so they have no DDL here; the first backup creates them (keys and example queries in 4-10 of the same doc).

**Every table the PostgreSQL setup ends up with** (steps in [docs/SETUP_POSTGRESQL.en.md](docs/SETUP_POSTGRESQL.en.md); Azure in [docs/SETUP_POSTGRESQL_AZURE.en.md](docs/SETUP_POSTGRESQL_AZURE.en.md))

| Table | Purpose | Created | Guide section (Azure: 6- instead of 4-) |
|---|---|---|---|
| `digim_sessions` / `digim_dialogs` / `digim_references` | Analytics mirror (sessions, dialogs, references) | **Run the guide's DDL** (not created automatically) | 4-1 to 4-4 |
| `digim_steps` | Per turn: support agents, web search, skills, rewrites, jobs | Automatically, by the first export | 4-12 |
| `digim_chat_history` | Live chat-history store (`SESSION_STORE_METHOD=PostgreSQL`) | Automatically, by the first write | 4-13 |
| `digim_chat_history_archive` / `_sessions` | Chat-history backup and its ledger | Automatically, by the first backup | 4-9 |
| `digim_sessions_archive` / `digim_dialogs_archive` / `digim_references_archive` / `digim_steps_archive` | Analytics backup (never pruned; the Performance Explorer reads it) | Automatically, by the first backup (columns follow the mirror) | 4-10 |
| `digim_pe_scores` | Performance Explorer achievement scores | Automatically, by the first scoring | 4-11 |
| `digim_mst` | Master data (`MST_STORE_METHOD=PostgreSQL`) | Automatically, on first use | 4-8 |
| `digim_users` | Login authentication (older `LOGIN_AUTH_METHOD=RDB`) | Automatically, on first use | 4-5 |
| `digim_agent_personas` | Agent personas (`AGENT_PERSONA_SOURCE=RDB`) | Automatically, on first use | 4-6 |
| `digim_user_memory_history` / `_nowaday` / `_persona` | Hierarchical user memory (`USER_MEMORY_*_BACKEND=RDB`) | Automatically, on first use | 4-7 |

Only the three mirror tables and the `vector` extension have to be created by hand. Without the mirror, the export, the Performance Explorer and the analytics backup do not run.

**Division of labour**: `digim_chat_history` is the live R/W table for Chat; `digim_sessions` / `digim_dialogs` / `digim_references` are the **normalized analytics mirror**. The former keeps a whole turn as one JSONB blob — fast to write, useless to `SELECT` against. Point analytics queries at the latter.

#### Automatic per-turn export (`DB_EXPORT_AUTO`)

Every time a turn is saved, that session's un-exported delta (`seq > last_seq`) is mirrored into the normalized tables on a **background thread**.

```
digim_chat_history            <- runtime; turn-level UPSERT (unchanged)
        |  after the turn settles, delta-exported on its own thread
        v
digim_sessions / digim_dialogs / digim_references   <- query these for analytics
```

| Aspect | Behaviour |
|---|---|
| Enable | `DB_EXPORT_AUTO` in `system.env` (default `Y`, `N` disables). Automatically off when `POSTGRES_*` is unset |
| Timing | After the digest thread finishes (so `digest_text` is included). The chat response path is unaffected |
| Delta tracking | `db_export: {status, last_seq}` in `status.yaml` — set to `UNDO` on every save, `DONE` on success |
| On failure | Rolls back and stays `UNDO`; the next turn retries the same range. Chat never surfaces an error |
| Idempotency | Returns `skip` when already `DONE` and `last_seq >= max seq` |
| Steps | Support agents (Thinking, RAG query generation, meta search, digest), web search, skills, answer rewrites and the job that started the turn are written to `digim_steps`, one row per step (agent, model, duration, tokens, status). The table is created by the first export |
| Vectors | The input vector a turn saved while it ran (first row of `vecs/<seq>-<sub>_queries.npy`) and its answer vector (`_answer.npy`) fill `query_vec` / `response_vec` where they are empty. No embedding API call is made |
| Input text | The block a BEFORE skill injected is removed from `user_input` (turns saved earlier still carry a web search result there) |
| Archive | The exported session is then copied to the analytics backup tables (`digim_*_archive`). A failure there leaves the export successful; the next backup copies it |
| Re-read | Starts again from the last turn the mirror holds: an image generation or the next persona of a chain can be saved into that turn after it was exported. Dialog rows already there are skipped together with their references, so nothing is duplicated |

Catch-up is the sidebar Sessions → **Retry Pending Exports** button: it reads only the sessions whose status is not DONE (the auto-export retries a session only when it gets its next turn, so an idle session that failed once is picked up here). Embedding generation (`vectorize_dialogs`) is **not** automated because it incurs API cost; run it explicitly with **Vectorize Dialogs**.

The delta export only appends, so an exported turn stays as it was when exported (a later delete flag, memory exclusion, digest or rewritten answer does not reach it). To bring the mirror in line with the history, run `python3 DigiM_DB_Export.py resync` (`--dry-run` only counts, `--session <ID>` limits it, `--archive` then copies the mirror to the analytics backup tables). Dialog rows keep their id and vectors; only rows whose source text changed get their vectors cleared for `vectorize_dialogs`. A reference is attached through `dialog_id` to the dialog of its own turn (`session_id, seq, sub_seq`); `relink` repairs just those links across the whole mirror, including sessions whose history is gone.

To export a single session:

```python
import DigiM_DB_Export as dbex
dbex.export_session("20260907_012345_0")       # raises on failure
dbex.export_session_safe("20260907_012345_0")  # swallows and returns a dict (used by auto-export)
dbex.resync_session("20260907_012345_0", dry_run=True)  # count the differences from the history (False writes)
```

**Dependency**: `psycopg2-binary` (already in `requirements.txt`).

#### CosmosDB backend setup

**1. Connection info in `system.env`**

```env
COSMOS_ENDPOINT=https://your-account.documents.azure.com:443/
COSMOS_KEY=***
```

**2. Switch `setting.yaml`**

```yaml
SESSION_STORE_METHOD: "CosmosDB"
COSMOS_DATABASE: "digimatsu"      # default
COSMOS_CONTAINER: "chat_history"  # default
```

**3. Create the Database + Container** in Cosmos DB (Azure Portal or CLI)

```bash
az cosmosdb sql database create \
    --account-name <your-cosmos-account> \
    --resource-group <your-rg> \
    --name digimatsu

az cosmosdb sql container create \
    --account-name <your-cosmos-account> \
    --resource-group <your-rg> \
    --database-name digimatsu \
    --name chat_history \
    --partition-key-path "/session_id" \
    --throughput 400
```

Or click through Data Explorer → "New Container". Partition key must be `/session_id`.

**Dependency**: `azure-cosmos` (shipped in `requirements.txt`)

Images built from the current `requirements.txt` already include it. On a container built before that update, run:

```bash
pip3 install -r requirements.txt
```

If the package is missing when CosmosDB mode is selected, the store falls back to JSON with a warning log.

#### Switching between modes

- **Existing JSON sessions**: as long as `chat_memory.json` exists on disk, it is read/written via the JSON path. Overwrites go back to the same file.
- **Migrating existing sessions to PG/Cosmos**: currently manual — no automatic migration CLI is provided.
- **Rolling back**: set `SESSION_STORE_METHOD: "JSON"`. Sessions already stored in PG/Cosmos remain there and won't be visible in JSON mode, so plan an export first if you need to move back.

#### Chat-history retention (backup / purge / restore)

Old history is backed up and then deleted, either a **whole session** (purge) or **whole old turns** inside a session (prune). Nothing smaller than a turn is removed: deleting one answer of a chain would leave the later answers reading an input that is gone. The work lives in `DigiM_HistoryArchive.py`; the WebUI, CLI, scheduler and API all call the same functions.

| Store | backup (idempotent, schedulable) | purge (sessions idle for N days) |
|---|---|---|
| **JSON** | Zip the qualifying session folders (nothing deleted) | Zip → verify → delete the folder |
| **PostgreSQL** | Copy the rows of every changed session into `digim_chat_history_archive` | Copy to the archive table → compare → zip → delete live rows and the folder |
| **CosmosDB** | Copy changed documents into the archive container (`COSMOS_ARCHIVE_CONTAINER`, default `chat_history_archive`) | Same, per document |

- **The store is decided per session.** In PostgreSQL / Cosmos mode a legacy session whose folder still has `chat_memory.json` is handled as a JSON session.
- **Idle time counts from the newer of the last turn and the last write to the history.** The last turn is `last_update_date` in `status.yaml`; the last write is the rows' `updated_at` in PostgreSQL, or the mtime of `chat_memory.json` in JSON. A scheduler job that pushes into an existing session does not move `last_update_date`, which is why the write time counts too. The mtime of `status.yaml` itself is not used: export bookkeeping, locks, hiding and renames all rewrite it.
- Every store keeps the **session folder (`status.yaml` / `vecs` / `contents` / `analytics`) on disk**, so a purge removes the history *and* the folder. Removing only one leaves a session that is listed but empty, or rows nobody can reach.
- One ZIP per run in `ARCHIVE_FOLDER` (`sessions_archive_YYYYMMDD_HHMMSS.zip`): `session<ID>/…` (the folder as it was), `session<ID>/chat_memory.json` (written out for DB sessions too) and `manifest.json`. **A ZIP alone is enough to restore**, and the Agent section of the Performance Explorer keeps reading the `chat_memory.json` inside it.
- Before anything is deleted: bring the analytics mirror (`digim_dialogs` etc.) in line with the whole history (`resync_session`) → copy it to the analytics backup tables → back up (PostgreSQL compares row count and content hash) → CRC-check the ZIP. A session whose history or folder changed after it was zipped is skipped, not deleted.
- Never taken: `LOCKED` sessions (a run in progress), the session open in the WebUI window, sessions changed within the period. With the database unreachable, a folder without `chat_memory.json` is not assumed to be empty and is left alone.
- A purge never deletes the analytics mirror (`digim_sessions` / `digim_dialogs` / `digim_references`) or `digim_user_memory_*`.
- **Analytics backup**: whenever `POSTGRES_*` is set, whatever the session store, every backup and purge copies the analytics mirror to `digim_sessions_archive` / `digim_dialogs_archive` / `digim_references_archive` / `digim_steps_archive`. It also records the groups of each session's user in `digim_sessions_archive.user_groups` (written once, at the first backup, and kept: removing a user from the master or moving them to another group does not change their past sessions). Nothing is deleted from those, so the mirror's old rows can be removed while users, agents, inputs, outputs, references and vectors (`query_vec` / `response_vec`) stay available for analysis. Join dialogs and references on `(session_id, seq, sub_seq)`. Remove mirror rows by whole sessions or turns (references are kept by their position `ref_no` within the turn). Details in 4-10 of [docs/SETUP_POSTGRESQL.en.md](docs/SETUP_POSTGRESQL.en.md).
- Restore: the folder comes back from the ZIP, DB rows from the archive table (or from the ZIP's `chat_memory.json` when the table has none). A session that still exists is refused unless overwrite is asked for. A DB-archived session restored in JSON mode comes back as a file session.

**Deleting old turns (prune)**

Backs up and then removes only the turns older than N days, also from sessions still in use. It passes the same gate as a purge, in the same order: align the analytics mirror → copy it to the analytics backup tables → back up and compare → CRC-check the ZIP → delete.

- **Whole turns (seqs)** are removed, SETTING row included. Numbers are never reused: a new turn takes the highest number + 1, and the turn with that number is always kept.
- **Each session keeps its newest N turns whatever their age** (`ARCHIVE_KEEP_TURNS`, default 10, minimum 1), and always its newest active (FLG=Y) turn. The next turn builds on the newest digest, so the summary of the old conversation survives. Conversation memory can only recall the turns that are left.
- A turn's date is the newer of its prompt and response times. A turn without one is kept.
- From the folder only that turn's files go (`vecs/<seq>-<sub>_*.npy`, `analytics/<seq>-<sub>-*`, `contents/[IN]` / `[OUT]seq<seq>-<sub>_*`). Session-wide files such as `status.yaml` stay.
- The ZIP has the same place and shape as a purge ZIP; its `chat_memory.json` holds only the removed turns, and each session in `manifest.json` carries `"scope": "turns"` and `"seqs"`. Such a ZIP does not count as a backup of the session (restore without a ZIP name picks only whole-session ZIPs).
- In PostgreSQL / Cosmos the archive rows of removed turns get `pruned_at` / `pruned_zip`. Later backups neither delete nor compare them. Restoring a session that was purged afterwards brings it back as it was when purged (already pruned); restore its turns from the turns ZIP next.
- To restore, pick the turns ZIP and press **Restore Session**: the turns go back into their session (overwrite is needed if a turn with the same number exists). If the session itself is gone, restore it first.
- Analytics mirror and archive rows are not deleted. The Agent section of the Performance Explorer reads from the ZIP the turns a live session no longer has.
- The chat screen shows "Turns 1-N of this session were moved to the history archive." above the first remaining turn.

**How to run it**

| Entry point | How |
|---|---|
| WebUI | Sidebar Sessions → **History Retention** (Session Archive permission). Idle Days → **Preview** (what qualifies, and its size) → **Backup Now** → tick the confirmation → **Purge Old Sessions**. For old turns: **Old Turns** Turn Age Days / Keep Newest → **Preview Turns** → tick the confirmation → **Prune Old Turns**. Pick a ZIP → **Prepare Download** / **List Sessions in ZIP** → **Restore Session** |
| CLI | `python3 DigiM_HistoryArchive.py list --days 90` / `backup [--days N] [--dry-run]` / `purge --days 90 [--dry-run]` / `prune [--days N] [--keep K] [--session ID] [--dry-run]` / `restore --session <ID> [--zip NAME] [--overwrite]` / `archives` |
| Scheduler | Step kind `history_archive` (`action`: `backup` / `purge` / `prune`, `days`, plus `keep_turns` for prune). E.g. back up daily (`backup`, `days=0` = DB copy only), purge monthly (`purge`, `days=90`) and prune weekly (`prune`, `days=30`, `keep_turns=10`) |
| API | `/admin/history/*` (see the API reference). Enabled only when `HISTORY_ARCHIVE_API_TOKEN` is set in `system.env` |

The default period is `ARCHIVE_DAYS` (`ARCHIVE_TURN_DAYS` for prune), the turns a prune keeps `ARCHIVE_KEEP_TURNS`, and the ZIP location `ARCHIVE_FOLDER`, all in `setting.yaml`. Values given in the WebUI, CLI, scheduler or API take precedence.

> The PostgreSQL / Cosmos stores now write **only the rows that changed**. They used to rewrite the whole session on every save — 11.5 s per save for a 216-row / 29.7 MB session.

#### User master

```json
{
  "USER0001": {
    "Name": "Display Name",
    "PW": "password",
    "Group": ["User"],
    "Agent": "agent_10Sample.json",
    "Allowed": {
      "Session Archive": true,
      "RAG Management": true,
      "Exec Setting": true,
      "RAG Setting": true,
      "Feedback": true,
      "Details": true,
      "Analytics Knowledge": true,
      "Analytics Compare": true,
      "WEB Search": true,
      "Book": true,
      "Download Md": true,
      "Knowledge Explorer": true,
      "Scheduler": false,
      "Master Maintenance": false,
      "Agent Maintenance": false,
      "User Memory": true,
      "User Memory Layers": ["persona", "nowaday", "history"]
    },
    "Defaults": {
      "Streaming Mode": true,
      "Memory Use": true,
      "Language": "Japanese"
    }
  }
}
```

| Item | Description |
|------|------|
| `Name` | User name displayed in the WebUI |
| `PW` | Password (automatically converted to a bcrypt hash on first login) |
| `Group` | User groups (array; see below) |
| `Agent` | Agent file name used by default |
| `Allowed` | Controls show/hide for each feature (`true`/`false`). The Admin group gets every one as `true`; only the ones written as `false` are removed |
| `Defaults` | Initial session values applied at login (see below, optional) |

**Allowed setting items:**

| Key | Description |
|------|------|
| `Session Archive` | Session archive feature |
| `RAG Management` | RAG data management (Update RAG Data, etc.) |
| `Conversation Settings` | Gates the whole "**Conversation Settings**" expander on the Chat screen (Streaming/Memory/Web/BOOK/Personality Override/User Memory/Session Summary/Time/Situation/Skills). Default `true`.<br>Note: the legacy `Exec Setting` / `RAG Setting` keys were absorbed into this one and are ignored if present. |
| `Feedback` | Feedback feature (see "Feedback" in the "Chat tab — other features" chapter) |
| `Details` | Show detailed information |
| `Analytics Knowledge` | Knowledge usage analysis |
| `Analytics Compare` | Agent comparison analysis |
| `WEB Search` | Web search feature |
| `Book` | Book (reference information) feature |
| `Download Md` | Markdown download |
| `Knowledge Explorer` | RAG data analysis screen (see below) |
| `Scheduler` | Schedule management screen (register, edit, and immediately execute background jobs) |
| `Master Maintenance` | Master editing screen (see "Editing in the WebUI" below). Default `false` |
| `Agent Maintenance` | Agent editing screen (see "Editing in the WebUI" under "Agent configuration"). Default `false` |
| `Performance Explorer` | Cross-conversation analysis screen (the old key `Agent Performance Explorer` is still read). Default `false` |
| `Evaluation` | Evaluation test screen. Default `false` |
| `Support Eval` | Support agent test screen (Support Agent Test) |
| `Web API` | The sidebar's Web API panel (starts and stops the API server) |
| `User Memory` | View / save / verification loop for User Memory (Hierarchical User Understanding) |
| `User Memory Explorer` | User Memory analytics screen (cross-view / deep-dive + memory-grounded dialogue; see below). Default `false` |
| `User Memory Layers` | (Non-bool; array.) Subset of `["persona","nowaday","history"]` enabled for this user. If unset, falls back to `USER_MEMORY_DEFAULT_LAYERS` |

> Users in the Admin group get every menu in the table above as `true`. Write only the menus to remove, as `false` (an Admin with no `Allowed` at all can use everything). A misspelt `false` has no effect and leaves the menu shown, so Master Maintenance warns about unknown keys.

**Defaults setting items:**

`Defaults` are initial session values applied at login. Each user can pin their preferred startup state. Any key you omit falls back to the app-wide default.

Common keys: `Streaming Mode` / `Memory Use` / `Save Digest` / `Private Mode` / `RAG Query Gen` / `Meta Search` / `Magic Word` / `WEB Search` / `Web Search Guardrail` / `Include URL Subpages` / `Reference Knowledge` / `Diagrams` / `Emphasis` / `Match Input Language` / `Language` / `Speaking Style` / `Web Search Engine` / `Max Personas`.

> **Thinking is managed on the agent side.** `Thinking Mode` / `Thinking Targets` / `Max Thinking Turns` live in the agent JSON's top-level `THINKING` block, not in Defaults (this keeps per-user administration light as your user count grows). See [Agent setup → THINKING](#thinking-per-agent-thinking-mode-defaults) for details.

```json
"THINKING": {
    "MODE": true,
    "TARGETS": ["Habit", "RAG Query", "Books", "Skills"],
    "MAX_TURNS": 1
}
```

**Precedence**: `agent.THINKING.<field>` > hardcoded fallback. Re-resolved on every agent switch / session load.

> When the user toggles a checkbox in the WebUI, that runtime choice wins for the rest of the session. On the next login the session restarts from the `Defaults` values again.

**About passwords:**
- If the password is in plain text on first login, it is automatically converted to a bcrypt hash and saved
- You can change the password from the "Change Password" tab on the WebUI login screen

**About Group:**
- Array form (e.g. `["User"]`, `["Sales", "Marketing"]`) supports **multiple groups**. For backward compatibility a string is also accepted (normalized to an array internally)
- If any element of the array is `"Admin"`, the user can view all users' chat history and select all agents
- If individual group names are set, only agents whose `GROUP` matches one of those names are selectable (**OR match**: agents matching any of your groups are eligible)
- To enable login authentication, set `LOGIN_ENABLE_FLG=Y` in `system.env`
- To keep the user master in PostgreSQL, set `MST_STORE_METHOD: "PostgreSQL"` in `setting.yaml` (users go into `digim_mst` with the other masters; see [Master-data storage backend](#master-data-storage-backend)). The older `LOGIN_AUTH_METHOD=RDB` path (`digim_users` table, columns `user_id`/`name`/`pw`/`group_cd[JSONB]`/`agent`/`allowed[JSONB]`/`defaults[JSONB]`) only applies while `MST_STORE_METHOD` is `JSON`

#### Role master

The WebUI menus (`Allowed`), the login defaults (`Defaults`) and the first agent (`Agent`) can be **set per group in the role master (the `roles` master)**. The user master then only needs the items that differ for a particular person.

```json
{
    "Admin":   {"Name": "Administrators"},
    "User":    {"Name": "Users",
                "Allowed": {"RAG Management": false, "Knowledge Explorer": false},
                "Defaults": {"Streaming Mode": true}},
    "Analyst": {"Name": "Analysts",
                "Allowed": {"Performance Explorer": true, "Evaluation": true},
                "Agent": "agent_10Sample.json"}
}
```

- Keys are group names (the same names as a user's `Group` and an agent's `GROUP`). A role holds `Name` (display name) / `Allowed` / `Defaults` / `Agent`.
- It is stored like the other masters (`user/common/mst/roles.json` when `MST_STORE_METHOD` is JSON, the `roles` row of `digim_mst` when PostgreSQL). Edit and check it under **Roles** in Master Maintenance; changes take effect at each user's next login.

**How each item is decided** (the first of these that has a value)

1. **The user** — `Allowed` / `Defaults` / `Agent` in the user master. An `Agent` of `""` or `"DEFAULT"` counts as no value
2. **The roles of the user's groups** (in `Group` order) — a menu is available when any of these roles sets it `true`. The `Admin` group gets every menu as `true` except those the `Admin` role sets `false`. `Defaults` and `Agent` come from the role of the earliest group
3. **The `DEFAULT_GROUP` role** (`system.env`, default `User`) — the base for everyone, filling whatever is still undecided. A role therefore only lists the menus it adds or removes, and a person whose groups have no role is treated like an ordinary user
4. **Each menu's default** (the defaults under "Allowed keys" above)

- With an empty role master (`{}`) roles are not used and the user master alone decides.
- The `User` role in the bundled `sample_roles.json` has the same values as the menu defaults. It is read while there is no `roles.json`, and changes nobody's menus. To narrow ordinary users' menus, set those menus to `false` in the `User` role.
- `User Memory Layers` is chosen by each user and saved in the user master, so it does not go in a role (Master Maintenance warns when it does).
- The `Agent` of a role should be one the group can select (the agent's `GROUP`). Otherwise the first agent in the list is used, as before.
- With the masters in PostgreSQL, roles are not used until `digim_mst` has a `roles` row (behaviour as before). Saving under Roles in Master Maintenance creates it.

#### Prompt templates

Define prompt templates and speaking styles in `prompt_templates.json`.

- **PROMPT_TEMPLATE**: Templates of instructions to the LLM (Normal Template, Chat Template, etc.)
- **SPEAKING_STYLE**: Speaking style settings (Polite (teineigo), Honorific (keigo), Samurai style (bushigo), etc.)

#### Category map

Define category names and display colors used in feedback and analytics in `category_map.json`.

```json
{
  "Category": {
    "AI": "AI",
    "Business": "Business",
    "Unset": "Unset"
  },
  "CategoryColor": {
    "AI": "purple",
    "Business": "blue",
    "Unset": "lightgray"
  }
}
```

### RAG data configuration

Building RAG data takes three steps: "Data preparation" -> "RAG master configuration" -> "Vector DB generation".

#### Step 1: Data preparation

**For CSV (basic):**

Place CSV files under `user/common/csv/`. Create them in UTF-8 (with BOM).

| File | Main columns | Purpose |
|---------|-----------|------|
| `Sample01_Relations.csv` | name, type, aliases, domains, as_of, role, based_in, affiliation, related_event, related_topic | People / organisations / events / themes and their relations (Knowledge / **Graph**) |
| `Sample02_Experience.csv` | create_date, category, title, experience | Life and work experience (Knowledge / Vector) |
| `Sample03_Impressions.csv` | create_date, subject, place, impression | Memorable remarks and places (Knowledge / Vector) |
| `Sample04_Tweets.csv` | create_date, media, tweet | The agent's own posts and grumbles (Knowledge / Vector) |
| `Sample10_Articles.csv` | create_date, theme, publisher, title, summary | Summaries of past articles (Book / Vector) |
| `Sample00_Feedback.csv` | title, category, create_date, memo, ... | Feedback sink (not a knowledge source) |

> The date column must be named **`create_date` and formatted `YYYY/M/D`**. `get_chunk_csv` reads that exact column name; any other name silently falls back to the current time and the `DATE` condition in `META_SEARCH` stops working.

##### META_SEARCH (generalized meta-search: period / category / number / partial match bonus)

Under each KNOWLEDGE / BOOK `DATA` entry you can define `META_SEARCH.CONDITIONS[]`. The support agent `META_EXTRACT` (`agent_53MetaExtract.json`) then extracts, in a single LLM call, per-condition values from the user query; matched chunks get a BONUS multiplier applied to their distance (`BONUS < 1` boosts, `> 1` penalises; multiple hits multiply). The legacy shape `"META_SEARCH": {"CONDITION":["DATE"],"BONUS":0.5}` is auto-converted at load time — existing JSON keeps working.

```json
"META_SEARCH": {
    "CONDITIONS": [
        { "TYPE": "DATE",     "EXTRACTOR": "DATE",   "FIELD": "create_date_ts", "MATCH": "range",    "BONUS": 0.5 },
        { "TYPE": "CATEGORY", "EXTRACTOR": "PLACE",  "FIELD": "place",  "EXTRACTOR_HINT": "@auto", "MATCH": "in",       "BONUS": 0.7 },
        { "TYPE": "NUMBER",   "EXTRACTOR": "RATING", "FIELD": "rating", "EXTRACTOR_HINT": {"min":1,"max":5}, "MATCH": "range", "BONUS": 1.2 },
        { "TYPE": "TEXT",     "EXTRACTOR": "THEME",  "FIELD": "theme",  "MATCH": "contains", "BONUS": 0.7 }
    ]
}
```

| Key | Meaning |
|---|---|
| `TYPE` | Extractor semantics (`DATE` / `CATEGORY` / `NUMBER` / `TEXT`) — hints the LLM prompt |
| `EXTRACTOR` | Extraction task identifier (defaults to TYPE). Same-named extractors are consolidated into one call |
| `FIELD` | Chroma metadata column name (must be populated at chunk ingestion) |
| `EXTRACTOR_HINT` | Candidate list / range fed to the LLM. `"@auto"` reads from the sidecar generated at ingestion |
| `MATCH` | `range` / `in` / `equals` / `contains`. `contains` is post-filter (Chroma WHERE has no wildcard) |
| `BONUS` | Multiplier on similarity distance. Smaller distance = more similar, so **`BONUS < 1` boosts, `> 1` penalises**. Multiple hits compound |

- **Single sub-query**: All `range` / `in` / `equals` conditions are combined via `$or` into one WHERE-extended sub-query alongside the normal query. `contains` is applied post-filter to the sub-query results (with an expanded `n_results` when only `contains` conditions exist for the RAG)
- **`@auto` sidecar**: `save_rag_chunk_db` collects distinct values for the referenced FIELDs and writes them to `<RAG_FOLDER_DB>/_meta_field_values/<DATA_NAME>.json`. Regenerated by `UpdateRAG`; no runtime scan cost
- **When `META_EXTRACT` is absent**: An agent whose SUPPORT_AGENT lacks `META_EXTRACT` still runs the legacy `EXTRACT_DATE` path (DATE only)
- **Extraction reads the user's question only**: web search results and a previous step's output (the input of a practice's second and later chains, for example) are not passed. The dates in them were extracted as periods too, so asking about "yesterday" came back as several years. Every step of a practice extracts from the turn's original question. `Meta Extract` in `prompt_templates` tells DATE to return only the period the question is about, and to resolve relative expressions (yesterday, last week, recently) to the smallest range from the current date
- **The agent's own past is dated from its profile and knowledge**: a question that names an event of the agent's (or persona's) own life instead of a date — "when I was at university", "when I went to Portugal" — gets its DATE from the birthday (`PERSONALITY.BIRTHDAY`), character, KNOWLEDGE and BOOK passed through `META_EXTRACT`'s `INHERIT` (ages and school years are turned into years from the birthday). A date that merely appears in the knowledge does not become a period. BOOK entries (a life log, for example) are read when passed with `INHERIT.BOOK`. Example: `{"AGENT_FILE": "agent_53MetaExtract.json", "INHERIT": {"PERSONALITY": ["CHARACTER", "BIRTHDAY"], "KNOWLEDGE": ["Identity", "Experience"], "BOOK": ["History"]}}`

> The knowledge-graph source CSV can live in `user/common/csv/` too. `mapping.json` resolves `FILE` **relative to the graph folder**, so `"FILE": "../../../csv/Sample01_Relations.csv"` reaches `user/common/csv/` (this is what the sample does). Keeping it in a `source/` folder inside the graph folder works just as well.

**For Notion (optional):**

After setting the following in `system.env`, define the Notion database IDs in `notion_db.json`.

```env
NOTION_VERSION=2022-06-28
NOTION_TOKEN=Notion integration API key
NOTION_MST_FILE=notion_db.json
```

```json
{
  "DatabaseName": "Notion database ID"
}
```

#### Step 2: RAG master configuration

Define RAG data sources in `rags.json`.

**For CSV:**

```json
{
  "Sample02_Experience": {
    "active": "Y",
    "input": "csv",
    "data_type": "chromadb",
    "bucket": "Sample02_Experience",
    "data_name": "経験（幼少期からの人生と仕事）",
    "file_path": "user/common/csv/",
    "file_name": "Sample02_Experience.csv",
    "field_items": ["create_date", "category", "title", "experience"],
    "category_items": [],
    "title": ["create_date", "title"],
    "key_text": ["category", "title", "experience"],
    "value_text": ["experience"]
  }
}
```

**For Notion**

```json
{
  "NotionDB_Name": {
    "active": "Y",
    "input": "notion",
    "data_type": "chromadb",
    "bucket": "NotionDB_Name",
    "data_name": "Display name",
    "item_dict": {"PropertyName": "internal_key_name"},
    "chk_dict": {"ConfirmedChk": true},
    "date_dict": {"Timestamp": "create_date"},
    "category_dict": {"Category": "category"}
  }
}
```

| Item | Description |
|------|------|
| `active` | `Y` to enable |
| `input` | Data source (`csv` or `notion`) |
| `data_type` | Storage destination (`chromadb`) |
| `bucket` | ChromaDB collection name |
| `file_name` | CSV file name (multiple can be specified as a list) |
| `field_items` | CSV columns to use |
| `title` | Fields used for the display title |
| `key_text` | Search text (used for the embedding index) |
| `value_text` | Reference text (referenced when generating responses) |
| `category_items` | Category filter conditions (see below) |

**Private Mode (RAG data publication control):**

You can set a `private` flag on RAG data. Data with `private: true` is excluded from search targets at execution time when Private Mode is enabled.

**For Notion** — specify the property in `item_dict`:

```json
"item_dict": {
  "db": "Sample02_Experience",
  "title": {"Name": "title"},
  "private": {"Private": "chk"}
}
```

In the above, the value of Notion's "Private" checkbox property (`true`/`false`) becomes the `private` flag of the RAG data as-is.

To set a fixed value (do not mark all records as private):

```json
"private": false
```

**For CSV** — add a `"private"` column to `field_items`:

```json
"field_items": ["speaker", "situation", "quote", "private"]
```

Enter `True` / `False` in the `private` column inside the CSV.

> Data with no `private` flag set is automatically treated as `false` (public). There is no impact on existing data.

> **Notion pages are not skipped on empty properties**: when `item_dict` includes a `"select"` or `"date"`-typed property that is unset on some Notion pages, those pages are still imported with the value as `""` (previously they returned `None` and the whole page was silently skipped). Databases with optional category or date columns therefore ingest as long as the required fields are present ([DigiM_Notion.py `get_select_by_id` / `get_date_by_id`](DigiM_Notion.py)).

**Filtering data with category_items:**

Specifying `category_items` lets you filter by values of specific columns in the target CSV data. Multiple conditions are applied as AND conditions.

```json
"category_items": [
  {"RAG_Category": ["memo"]},
  {"category": ["Feedback"]}
]
```

In the above, only records where the `RAG_Category` column is `"memo"` and the `category` column is `"Feedback"` are registered to the RAG.

#### Step 3: Generating the vector DB

When you click the "**Update RAG Data**" button in the **RAG** section of the WebUI sidebar, the data is loaded and vector data is generated in ChromaDB.

> On the first run, all records are vectorized. From the second run onward, only data with changes to `title` / `key_text` / `value_text` is re-vectorized, and changes to other fields update only the metadata.

> **API usage charges:** creating embeddings incurs API usage charges (per-token billing): every record on the first run, then only the changed records. Update RAG Data goes through every active RAG, so even when you add a single item, the unrelated RAGs can take processing time and incur charges too. Graph RAG lane B (LLM extraction) sends every row to the LLM again whenever its source changes, so it also incurs LLM charges in proportion to the number of rows.

> **Using Private Mode:** Turning on the "Private Mode" checkbox near the WebUI chat input excludes RAG data with `private: true` from search targets. From the API it can be controlled via the `"private_mode": true` parameter. To migrate existing data so that `private: false` is set in bulk, run the following command:
>
> ```python
> import DigiM_Context as dmc
> dmc.migrate_add_private_flag()
> ```

#### Page index RAG (pageindex type)

Rather than vector search, this is an RAG method where the LLM selects relevant pages from a page list. It is suited for structured documents (system guides, knowledge collections, etc.).

**Example definition in rags.json (when importing from Notion):**

```json
{
  "AIUCStandard": {
    "active": "Y",
    "input": "notion",
    "data_type": "pageindex",
    "data_name": "NotionDB",
    "bucket": "AIUCStandard",
    "item_dict": {
      "book": {"BookName": "select"},
      "id": {"ID": "rich_text"},
      "title": {"Title": "rich_text"},
      "create_date": {"Timestamp": "date"},
      "category": {"Category": "select"},
      "summary": {"Summary": "rich_text"},
      "tags": {"Tags": "multi_select"},
      "url": ""
    },
    "chk_dict": {
      "ConfirmedChk": true,
      "BookName": "AI Product \"Fundamental Patterns\"",
      "RAGChk": false
    },
    "date_dict": {},
    "category_dict": {},
    "fin_flg": {
      "RAGChk": true
    }
  }
}
```

| item_dict key | Destination in `_index.json` |
|---------------|-------------------------|
| `book` | `BOOK.title` (book name) |
| `id` | `PAGES[].id` (also the file name `{id}.md`) |
| `title` | `PAGES[].title` |
| `create_date` | `PAGES[].timestamp` |
| `summary` | `PAGES[].summary` |
| `tags` (multi_select) | `PAGES[].tags` (array) |
| `category` | `PAGES[].category` |

| chk_dict value type | Filter on the Notion side |
|---------------|--------------------|
| `true` / `false` | checkbox property |
| String | select property (`equals` match) |

When "Update RAG Data" is executed, `.md` files for each page (Notion page bodies converted to Markdown-like format) and `_index.json` (page index) are auto-generated under `user/common/rag/pages/{bucket}/`.

- If an `id` is duplicated, it is overwritten
- `sort_order` is dynamically computed from `id` (e.g. `"1-0"->100`, `"1-2-3"->10203`)
- After registration completes, the Notion property specified by `fin_flg` (e.g. `RAGChk`) is updated to `true`

To place page data manually, use the following structure:

```
user/common/rag/pages/DigiMPGSystemGuide/
├── _index.json    # BOOK + PAGES list
├── 0-1.md         # Body for each page
├── 1-1.md
└── ...
```

Structure of `_index.json`:

```json
{
  "BOOK": {
    "title": "Consulting Know-how"
  },
  "PAGES": [
    {
      "id": "1-1",
      "title": "External environment analysis (PEST / 5 Forces)",
      "timestamp": "2026-04-01",
      "summary": "Technique to grasp the macro environment via PEST analysis and industry structure via 5 Forces analysis",
      "tags": ["Strategy", "PEST", "5Forces"],
      "category": "Strategic planning",
      "sort_order": 101
    }
  ]
}
```

If you set `"RETRIEVER": "PageIndex"` on the agent's BOOK, it becomes selectable from the BOOK section of the WebUI (see the BOOK section for details).

##### Generating page indexes from an Excel source

In addition to Notion, you can generate page indexes from Excel files (1 row = 1 page). You place the Excel and body text files (`.txt`/`.md`) together under `source_dir`.

```json
{
  "DigiMPGSystemGuide": {
    "active": "Y",
    "input": "excel",
    "data_type": "pageindex",
    "data_name": "DigiMPGSystemGuide",
    "bucket": "DigiMPGSystemGuide",
    "source_dir": "user/common/csv/pageindex/DigiMPGSystemGuide",
    "source_file": "DigiMPGSystemGuide.xlsx",
    "sheet": "pages",
    "item_dict": {
      "book": "BookName",
      "id": "ID",
      "title": "Title",
      "summary": "Summary",
      "tags": "Tags",
      "category": "Category",
      "body": "Body"
    }
  }
}
```

- The values in `item_dict` are **Excel column names**. Assign a column name to each of the keys `book`/`id`/`title`/`summary`/`tags`/`category`/`body`
- For the `tags` column, comma (`,`) or pipe (`|`) separated strings are converted to arrays
- **`body` cell resolution logic**:
  - If the cell value matches a `.txt`/`.md` file name present under `source_dir`, that file's body is loaded
  - If it does not match, the cell value itself is used as the body (for short text)
  - To prevent path traversal, values containing separators (`/`/`\\`/`..`) are treated inline

Folder structure example:
```
user/common/csv/pageindex/DigiMPGSystemGuide/
├── DigiMPGSystemGuide.xlsx   # Index file (1 row = 1 page)
├── 0-1.md                    # Referenced when the body column contains "0-1.md"
├── 1-1.md
├── 2-1.md
└── ...
```

When "Update RAG Data" is executed, `_index.json` and each page's `.md` are generated under `user/common/rag/pages/{bucket}/` (same output format as the Notion-derived case).

##### Local download of the page index (Page Index Export)

From the WebUI sidebar **RAG Management -> Page Index Export**, you can download an existing page index (regardless of whether it originated from Notion or Excel) as a ZIP of **Excel + individual .md files**.

- The output Excel format is import-compatible with `input: "excel"` (the `body` column references file names)
- ZIP structure: `{bucket}/{bucket}.xlsx` + `{bucket}/{id}.md`
- Useful for an offline editing workflow: edit Excel locally -> re-extract under `user/common/csv/pageindex/{bucket}/` -> re-import

#### Graph RAG (graph type)

> How to design a graph by hand — what to make a node, how to shape it so retrieval actually finds things, with examples from the sample agent Hideto Komakino — is covered in the [Knowledge Graph Authoring Guide](docs/KNOWLEDGE_GRAPH_GUIDE.en.md).
>
> A Claude Skill that turns text into graph-column JSON is included as well: [docs/SKILL_KNOWLEDGE_GRAPH.md](docs/SKILL_KNOWLEDGE_GRAPH.md) (written in Japanese). Save it as `.claude/skills/digim-knowledge-graph/SKILL.md` and Claude Code picks it up whenever you ask for a knowledge graph (on claude.ai, zip that folder and upload it under Skills).

Build a **pure-structure knowledge graph** (Entity nodes + predicate edges only, no chunk bodies) under a dedicated folder (`user/common/rag/graph/{DATA_NAME}/graph.json`) and reference it from a KNOWLEDGE / BOOK entry that sets `RETRIEVER: "Graph"`. Body-text retrieval stays on the Vector RAG (ChromaDB) side placed **alongside** the graph — the two split roles cleanly.

**rags.json example (Notion incremental build):**

```json
"Sample01_Relations_Notion": {
  "active": "Y",
  "input": "notion",
  "data_type": "graph",
  "data_name": "NotionDB",
  "bucket": "Sample01_Relations_Notion",
  "file_path": "user/common/rag/graph/sample01_relations_notion/",
  "extractor_agent": "agent_56GraphExtract.json",
  "item_dict": {
    "db": "Sample01_Relations_Notion",
    "title":       {"名前": "title"},
    "create_date": {"タイムスタンプ": "date"},
    "key_text":    [{"メモ": "rich_text"}],
    "value_text":  {"メモ": "rich_text"},
    "category":    {"カテゴリ": "select"},
    "private":     {"プライベートChk": "chk"}
  },
  "chk_dict":      { "確定Chk": true },
  "date_dict":     {},
  "category_dict": { "RAGカテゴリ": "relations" },
  "fin_flg":       {}
}
```

| Field | Description |
|------|------|
| `data_type` | `graph`. `resolve_graph_dir()` on the retriever side reads this to locate the folder |
| `file_path` | Graph folder (parent of `graph.json` / `mapping.json` / `dictionary.json` / `source/`) |
| `extractor_agent` | Support agent used by Lane B (LLM extraction). Default: `agent_56GraphExtract.json` |
| `chk_dict` | Notion pull filter. Do NOT share `RAGChk` with the sibling ChromaDB entry — whichever runs first flips it and starves the other. Use `確定Chk` only on the graph side, or add a separate Notion column (e.g. `GraphChk`) to fully isolate |
| `fin_flg` | Notion-side completion flag write-back. Graph is idempotent via `graph.json.edge.source_ids` self-dedup, so `{}` is safe |

**Step 1: Folder setup** — For Lane A (structured CSV), prepare the source CSV and describe the column → entity/relation/prop mapping in `mapping.json`. The CSV can live anywhere: `SOURCES[].FILE` resolves relative to the graph folder (the sample uses `../../../csv/Sample01_Relations.csv` to reach `user/common/csv/`). For Notion-only no CSV is needed — the rags.json entry above plus `dictionary.json` (alias / seed / prop_schema) suffices. A ready-made sample lives at `user/common/rag/graph/Sample01_Relations/`.

**Step 2: Initial build (CLI)** — for a first-time or large-scale build:

```bash
# Lane A only (no LLM required — deterministic from CSVs)
python3 DigiM_GraphBuilder.py user/common/rag/graph/{DATA_NAME}

# With Lane B (LLM extraction) + node embeddings
python3 DigiM_GraphBuilder.py user/common/rag/graph/{DATA_NAME} --use-llm --embed
```

**Step 3: Incremental sync** — the sidebar **`Update RAG data`** button performs **incremental Notion → graph upsert** for `data_type: "graph"` + `input: "notion"` entries:
- Each Notion page's `page_id` is compared against `graph.json`'s `edge.source_ids`
- **Already-ingested pages skip LLM extraction** — only new ones are extracted
- Results are appended via `upsert_node` / `upsert_edge` and saved with `save_graph_atomic`
- If `fin_flg` is populated, the flag is written back to Notion too; otherwise the source-id dedup above is authoritative

**Step 4: Deletion** — the sidebar **`Delete Graph DB`** multiselect + button removes only `graph.json` (mapping / dictionary / source are preserved for rebuild). Logical deletion (per-node/edge `active=N` flag) is available in the Knowledge Explorer's 概要・メンテ tab.

### Agent configuration

Place agent definition JSON files under `user/common/agent/`. It is recommended to copy `agent_10Sample.json` and customize it. The sample agents also call real LLM APIs. Their default engine is OpenAI's GPT, so they need `OPENAI_API_KEY` (or the key of whichever engine you pick), and every chat incurs usage charges.

##### Filename number bands

`agent_<2 digits><Name>.json`. The band is decided by two axes: **shipped vs. private**, and **a derivative is `generic + 20`**.

| Band | Role | git |
|---|---|---|
| `0X` | Main agents (`0A` = API variant) | private |
| `1X` | Samples / templates | shipped |
| `2X` | User-facing generic agents (`20Default` `21EthicalCheck` `22SenryuSensei` `23DataAnalyst` `24ArtCritic` `25CompareTexts`) | shipped |
| `4X` | **Derivatives of 2X** (`41DigiMEthicalCheck`) | private |
| `5X` | **Knowledge retrieval & interpretation (RAG pipeline)** — `50Thinking` `53MetaExtract` `54ExtractDate` `55PageIndexSearch` `56GraphExtract` `57KnowledgeInterpret` (`51`, `52`, `58`, `59` reserved)<br>**`5A` onwards is the dedicated RAG query-generator block** — `5ARAGQueryGenerator`, `5BFactQueryGenerator`, … (expected to grow one per angle, so it extends sequentially) | shipped |
| `6X` | **Dialogue / session / persona** — `60DialogDigest` `61SessionName` `62SessionSummary` `64PersonaMerge` `65PersonaSelector` `66UserMemoryPersona` `67UserMemoryNowaday` `68UserMemoryHistory` `69Evaluation` (`63` reserved) | shipped |
| `7X` | **Derivatives of 5X** (`70DigiMThinking` `74DigiMExtractDate` `77DigiMKnowledgeInterpret` `78DigiMKnowledgeUsageSelector` `7ADigiMRAGQueryGenerator`) | private |
| `8X` | **Derivatives of 6X** (`83DigiMCitationInject`) | private |
| `AX` / `RX` | Alternate personas / series agents | private |

The "private" bands are excluded by `.gitignore`, so **each user has free space there for their own derivatives**. When a band fills up, extend it with a hex suffix (`5A`, `6A`) rather than spilling into the next band — following the existing `0A` precedent. **A derivative keeps the second character and adds 2 to the first** (`50`→`70`, `5A`→`7A`, `63`→`83`).

> **Backward compatibility on rename**: renaming a support agent breaks `setting.agent_file` in saved sessions and `SUPPORT_AGENT` references in other users' private agents. Register the old → new name in `DigiM_Agent.AGENT_FILE_ALIASES`; the alias only kicks in when the requested file is genuinely absent. The 2026-08 renumbering is already registered.

#### Editing in the WebUI (Agent Maintenance)

Users with `Allowed["Agent Maintenance"]: true` get **Agent Maintenance** in the view switcher at the top (default `false`). It edits every agent file, whatever its `GROUP` or `DISPLAY`.

- **Section** edits one key at a time (`PERSONALITY`, `KNOWLEDGE`, ...), and **Part** narrows it to a single RAG entry, model or SKILL. **Whole file** edits the file as it is.
- **Only the part you save is rewritten**; the formatting (indentation, line breaks) of the other lines stays.
- Keys that are not required (`BOOK` / `THINKING` / `GROUP`, ...) can be added (**+ Add section**) and removed (**Remove section**).
- The file is checked first and not saved when there is an error: a missing required key, a key written twice, an `ENGINE` `DEFAULT` that names no model, a missing `FEEDBACK_ITEM_LIST` in `FEEDBACK`, a `PHASE` and `MERGE` that do not go together in `SKILL`, a `DISPLAY_NAME` another agent uses. A referenced file or master entry that does not exist is a warning.
- **A save is refused when the file changed after you opened it** (another user, another tab, an editor). Press **Reload** and edit again.
- The previous version is first written to `user/common/agent/_backup/<agent>/` (latest 30 per agent, not in git) and can be restored from **Backups**.
- **New agent** copies the open agent to a new file. A name that exists, or the old name of a renamed agent, cannot be used.
- **Update icons** reads the icons of the agent and of its personas again (the Notion persona list and the images are fetched again). It lists the icons now in use with where each came from (`character_icon` / `character_image` / `PERSONALITY.ICON`), and the chat avatars of everyone with the app open switch to the new icons on their next interaction, without a reload. Use it after changing an icon in Notion.
- Agents cannot be renamed or deleted here, because saved sessions, practices and other agents refer to them by file name. Turn `DISPLAY` off to hide one.
- Changes are used from the next turn. Bands `1X` / `2X` / `5X` / `6X` are distributed, so a change shows up in git (the screen says so). Text files named in `CHARACTER` and persona xlsx files are not edited on this screen.

#### PERSONALITY (personality settings)

Defines the personality of the agent. Fields with an empty / unset value are not written into the system prompt, so utility support-agents can specify only the minimum they need.

```json
"PERSONALITY": {
  "SEX": "Male",
  "BIRTHDAY": "12-May-1986",
  "IS_ALIVE": true,
  "NATIONALITY": "Japanese",
  "BLOOD_TYPE": "O",
  "RESIDENCE": "Tokyo",
  "HEIGHT": "176cm",
  "WEIGHT": "68kg",
  "FOOT_SIZE": "27cm",
  "DOMINANT_HAND": "right",
  "DOMINANT_FOOT": "left",
  "HAIRSTYLE": "Messy black hair",
  "GLASSES": "only when reporting",
  "FAMILY": ["mother Kayo Komakino", "stepfather Shingo Komakino (runs Bar Cielo)", "single"],
  "PERSONAL_COLOR": "Indigo / personal mark: a sideways 8 (∞)",
  "BIG5": {
    "Openness": 0.9,
    "Conscientiousness": 0.5,
    "Extraversion": 0.4,
    "Agreeableness": 0.6,
    "Neuroticism": 0.5
  },
  "LANGUAGE": "Japanese",
  "SPEAKING_STYLE": "Polite",
  "CHARACTER": "Sample_Eight.txt"
}
```

| Item | Type | Description |
|------|------|-------------|
| `SEX` / `BIRTHDAY` / `IS_ALIVE` / `NATIONALITY` | str / str / bool / str | Basic attributes |
| `BLOOD_TYPE` / `RESIDENCE` / `HEIGHT` / `WEIGHT` / `FOOT_SIZE` | str | Physical / residence attributes (blood type / residence / height / weight / foot size) |
| `DOMINANT_HAND` / `DOMINANT_FOOT` | str | Dominant hand / foot |
| `HAIRSTYLE` / `GLASSES` | str | Hairstyle / whether glasses are worn |
| `FAMILY` | list[str] | Family composition (e.g. `["1 wife", "2 children"]`) |
| `PERSONAL_COLOR` | str | Personal color (e.g. `"Indigo"`) |
| `BIG5` | dict | Nested `{Openness, Conscientiousness, Extraversion, Agreeableness, Neuroticism}` each in the 0.0-1.0 range |
| `LANGUAGE` | str | Language used |
| `SPEAKING_STYLE` | str | Key defined in `SPEAKING_STYLE` of the prompt template |
| `CHARACTER` | str | A `.txt` / `.md` file under `user/common/agent/character/`, or direct prose |
| `VOICE` | dict | The voice an answer is read aloud in (`VOICE_NAME` / `BY_ENGINE`). Used only when the agent has `ENGINE.TTS` (see TTS under ENGINE below) |

**WebUI runtime override — Personality Override**: In the Chat screen, an **Personality Override** expander sits directly above the User Memory expander. It lets the operator override the active agent's PERSONALITY for that chat only (the agent JSON is NOT edited). Only the fields you changed are packed into `overwrite_items["PERSONALITY"]` and applied via `update_dict`'s deep-merge, so `BIG5` / `CHARACTER` and other untouched fields keep their JSON defaults. BIG5 is packed as a full 5-value set whenever any of the 5 traits was edited (to avoid a partial-merge mix with the JSON defaults).

**WebUI runtime override — Temporary Override**: A **Temporary Override** expander sits directly below Personality Override. It flips individual `HABIT` / `KNOWLEDGE` / `BOOK` / `SKILL.TOOL_LIST` entries active/inactive for that chat only (the agent JSON is NOT edited). Each checkbox starts at the entry's JSON `ACTIVE` default (`true` when absent), so it can either silence a JSON-active entry or re-enable a JSON-inactive one. Only the diffs against the JSON default are packed into `overwrite_items` and deep-merged; the ACTIVE filter in `DigiM_Agent.set_property` applies only to the exposed views (`self.habit` / `self.knowledge` / `self.book` / `self.skill`), leaving `self.agent` intact so re-activation keeps every original field.

**JSON-level `ACTIVE` flag**: Each dict entry under `ENGINE.LLM.<engine>` / `ENGINE.IMAGEGEN.<engine>` / `HABIT.<name>` / `KNOWLEDGE[]` / `BOOK[]` may carry `"ACTIVE": false` to be permanently inactive (default `true` when absent). `SKILL.TOOL_LIST` is a list of bare strings, so use `SKILL.INACTIVE_TOOLS: [...]` as a separate blocklist. Inactive entries are hidden from HABIT magic-word matching, the RAG retriever loop, engine dropdowns, and the tool runner. `HABIT.DEFAULT` is always treated as active (a `false` on it is ignored).

**Persona inheritance**: The TheRound / Sample_personas Excel `personality` cell accepts the same JSON — when a persona is selected the whole dict replaces the agent's `PERSONALITY` (`_apply_persona` uses persona.personality wholesale).

#### ENGINE (LLM engine settings)

**LLM (text generation):**

```json
"ENGINE": {
  "LLM": {
    "DEFAULT": "GPT-4.1-mini",
    "GPT-4.1-mini": {
      "MODEL": "gpt-4.1-mini",
      "API": "OpenAI",
      "FUNC": "generate_response_T_gpt"
    }
  }
}
```

The model with the key name specified in `DEFAULT` is used. It can also be switched from the WebUI.

| API | FUNC | Supported model examples |
|-----|------|------------|
| OpenAI | `generate_response_T_gpt` | GPT-4.1, GPT-4.1-mini, etc. |
| Google | `generate_response_T_gemini` | Gemini-3.5-Flash, Gemini-3.1, etc. |
| Anthropic | `generate_response_T_claude` | Claude-Sonnet-4.5, Claude-Haiku, etc. |
| XAI | `generate_response_T_grok` | Grok-4, etc. `PARAMETER.reasoning_effort` (`low` / `medium` / `high`) sets how much the model reasons. Without it a reasoning model such as grok-4.7 can think for minutes before a long answer (the reasoning is not shown and is billed as output tokens) |
| **Azure OpenAI** | `generate_response_T_azure_openai` | gpt-* deployments on Azure OpenAI Service (deployment name in `MODEL`) |
| **Azure AI Foundry** | `generate_response_T_azure_foundry` | **Claude / Gemini / Llama etc.** deployed on Foundry (deployment name in `MODEL`) |
| **Amazon Bedrock** | `generate_response_T_bedrock_openai` | **OpenAI GPT** models on Bedrock (Responses API). `MODEL` is an inference profile or a model id |
| **Amazon Bedrock (ChatCompletions)** | `generate_response_T_bedrock_openai_chatcompletion` | **GPT OSS** on Bedrock (which has no Responses API on bedrock-runtime) |
| **OpenAI-compatible API** | `generate_response_T_openai_compatible` | Another provider's API that takes OpenAI chat completions (**Sakana AI Fugu**, **Meta Muse**, for example). The endpoint goes in `BASE_URL`, the key's env var name in `API_KEY_ENV` |

**Using Azure AI Foundry (running Claude / Gemini on Azure)**

Claude and Gemini are served by **Azure AI Foundry** (Models-as-a-Service), not by Azure OpenAI Service — a **separate resource with its own endpoint**.

```env
AZURE_AI_ENDPOINT="https://<resource>.services.ai.azure.com"
AZURE_AI_API_KEY="<API key>"
AZURE_AI_API_VERSION="2024-05-01-preview"
```

Set `FUNC_NAME` to `generate_response_T_azure_foundry` and put the **Foundry deployment name** in `MODEL`.

```json
"Claude-Sonnet-Foundry": {
    "NAME": "Claude-Sonnet-Foundry",
    "FUNC_NAME": "generate_response_T_azure_foundry",
    "MODEL": "claude-sonnet-4-5",
    "PARAMETER": {"max_tokens": 8000},
    "TOKENIZER": "tiktoken",
    "MEMORY": {"limit": 8000, "role": "both", "priority": "latest", "similarity_logic": "cosine", "digest": "Y"},
    "ACTIVE": true
}
```

Foundry exposes OpenAI-compatible chat completions at `<endpoint>/models`, so **one function covers Claude, Gemini, Llama and the rest** — no per-vendor SDK. The direct-to-vendor engines (`generate_response_T_claude`, `generate_response_T_gemini`) are **untouched and still available**, so a single agent can offer both routes side by side.

> **Notes**
> - Use `TOKENIZER: "tiktoken"`. `"gemini"` asks Google directly for a token count and cannot resolve a Foundry deployment name.
> - Image input is sent as a multimodal array only when an image is actually attached — text-only models reject that shape otherwise.
> - Streaming behaviour varies by model; set `EXECUTION_DEFAULTS.STREAM_MODE` to `false` if a model misbehaves.

**Using an OpenAI-compatible API (Sakana AI Fugu, Meta Muse and the like)**

Any API that takes OpenAI chat completions works through `generate_response_T_openai_compatible`. The endpoint and the key are written per engine, so adding a provider needs no code change.

```env
SAKANA_API_KEY="<API key>"
```

```json
"Fugu-Max-v2": {
    "NAME": "Fugu-Max-v2",
    "FUNC_NAME": "generate_response_T_openai_compatible",
    "MODEL": "fugu-max-v2.0",
    "BASE_URL": "https://api.sakana.ai/v1",
    "API_KEY_ENV": "SAKANA_API_KEY",
    "PARAMETER": {},
    "TOKENIZER": "tiktoken",
    "MEMORY": {"limit": 10000, "role": "both", "priority": "latest", "similarity_logic": "cosine", "digest": "Y"},
    "ACTIVE": true
}
```

- `BASE_URL` (required): the API's base URL; requests go to `/chat/completions` under it.
- `API_KEY_ENV`: the `system.env` entry holding the key (default `OPENAI_API_KEY`). While the process has no key, it is read again from `system.env` on every call, so a key added later works without a restart. An empty value or a placeholder such as `<APIKey>` fails with a not-set error.
- `TIMEOUT` (optional): seconds. `PARAMETER` is passed to the request as is.
- Images are sent as a multimodal array only when one is attached (as with Foundry).

> Meta's Muse (Model API) works the same way: `BASE_URL` `https://api.meta.ai/v1`, key `META_MODEL_API_KEY`, `MODEL` such as `muse-wonder-1.0` / `muse-spark-1.3` / `muse-ember-1.1` (all take `reasoning_effort`). Muse Wonder's `reasoning_effort` defaults to `max`; lowering it in `PARAMETER` (`"reasoning_effort": "medium"`, for example) answers faster.
>
> Sakana AI's Fugu answers by combining several models behind one model name, so expect its latency and token counts to vary more than a single model's. It is not offered in the EU/EEA. Check the model name to put in `MODEL` in Sakana AI's console.

**Using Azure OpenAI Service**

Set `AZURE_OPENAI_ENDPOINT` / `AZURE_OPENAI_API_KEY` / `AZURE_OPENAI_API_VERSION` (default `2024-12-01-preview`, required for gpt-5 series) in `system.env`. In the agent JSON, put the Azure deployment name in `MODEL`. You can also **override on a per-engine basis** with `PARAMETER.api_version` (e.g., use a new API version only for gpt-5 series). For `gpt-5*` / `o1` / `o3` / `o4` series, `max_tokens` is automatically translated to `max_completion_tokens`:

```json
"GPT-Azure": {
  "NAME": "GPT-Azure",
  "FUNC_NAME": "generate_response_T_azure_openai",
  "MODEL": "my-gpt5-deployment",
  "PARAMETER": {"api_version": "2025-04-01-preview"},
  "TOKENIZER": "tiktoken",
  "MEMORY": {"limit": 10000, "role": "both", ...}
}
```

For image generation, you can similarly use Azure's `gpt-image-1`/`dall-e-3` deployments via `generate_image_azure_dalle`.

**Using Amazon Bedrock (running OpenAI GPT on AWS)**

Bedrock also exposes an OpenAI-compatible endpoint, so — as with Azure Foundry — **only the base_url changes**. The key must be a **Bedrock API key**; an OpenAI key does not work here (it comes back as a 401).

```
AWS_BEARER_TOKEN_BEDROCK="<Bedrock API key>"
BEDROCK_REGION=us-east-1
BEDROCK_ENDPOINT=runtime
```

There are two endpoints, and **what they support and how `MODEL` is written differ**.

| `BEDROCK_ENDPOINT` | base_url | What goes in `MODEL` | Use for |
|---|---|---|---|
| `runtime` (recommended) | `https://bedrock-runtime.{region}.amazonaws.com/openai/v1` | an inference profile (`us.openai.gpt-5.6-sol` / `global.openai.…`) | ordinary chat; synchronous only |
| `mantle` | `https://bedrock-mantle.{region}.api.aws/v1` | a model id (`openai.gpt-5.6-sol`) | **server-side tools (Web Search)**, Responses for GPT OSS, background inference |
| `mantle-openai` | `https://bedrock-mantle.{region}.api.aws/openai/v1` | same as above | models served under `/openai/v1` on mantle |

On `runtime`, a **bare foundation-model id is rejected** (a cross-Region inference profile is required), and **server-side tools are unavailable** — so Bedrock Web Search is reached through the web-search engine below, which is pinned to mantle.

In the agent JSON, set `FUNC_NAME` to `generate_response_T_bedrock_openai`. `PARAMETER.endpoint` / `PARAMETER.region` **override the endpoint per engine** (neither is forwarded in the request body):

```json
"GPT-Bedrock": {
  "NAME": "GPT-Bedrock",
  "FUNC_NAME": "generate_response_T_bedrock_openai",
  "MODEL": "us.openai.gpt-5.6-sol",
  "PARAMETER": {"endpoint": "runtime", "max_output_tokens": 20000},
  "TOKENIZER": "tiktoken",
  "MEMORY": {"limit": 10000, "role": "both", ...}
}
```

By default the Bedrock Responses API **retains the request and the response server-side for 30 days** (`store: true`). This system keeps its own history, so `store: false` is the default here. Override it with `PARAMETER.store` only if you want server-side conversation state (`previous_response_id`).

**IMAGEGEN (image generation):**

```json
"IMAGEGEN": {
  "DEFAULT": "GPT-Image",
  "GPT-Image": {
    "NAME": "GPT-Image-1",
    "FUNC_NAME": "generate_image_dalle",
    "MODEL": "gpt-image-1",
    "PARAMETER": {"size": "1024x1024", "quality": "high"}
  },
  "nano-banana-2": {
    "NAME": "nano-banana-2",
    "FUNC_NAME": "generate_image_gemini",
    "MODEL": "gemini-3.1-flash-image-preview",
    "PARAMETER": {"aspect_ratio": "1:1"}
  },
  "GPT-Image-Azure": {
    "NAME": "GPT-Image-Azure",
    "FUNC_NAME": "generate_image_azure_dalle",
    "MODEL": "gpt-image-1",
    "PARAMETER": {"size": "1024x1024", "quality": "high"}
  }
}
```

| FUNC_NAME | Description |
|-----------|------|
| `generate_image_dalle` | Image generation by OpenAI DALL-E |
| `generate_image_gemini` | Image generation by Google Gemini |
| `generate_image_azure_dalle` | dall-e/gpt-image deployments on Azure OpenAI Service |
| `generate_image_grok` | Image generation by xAI Grok Imagine (`XAI_API_KEY`). `PARAMETER` takes `n` (1-10) / `aspect_ratio` (`1:1`, `4:3`, `16:9`, `9:16`, …) / `resolution` (`1k`, `1.5k`, `2k`) / `response_format` (`b64_json`, `url`). `size` is not supported and is ignored |
| `generate_image_openai_compatible` | Another provider's image generation that takes the OpenAI Images API (**Meta Muse Image**, for example). `BASE_URL` / `API_KEY_ENV` are written as for the LLM `generate_response_T_openai_compatible`. With attached images it edits them as references (`images.edit`; up to 10 for Muse Image 2), otherwise it generates. `PARAMETER` takes `size` (`"1024x1024"`, …) / `n` / `output_format` (default `png`). Muse Image 2 does not take `quality`. Example: `"MODEL": "muse-image-2.0"`, `"BASE_URL": "https://api.meta.ai/v1"`, `"API_KEY_ENV": "META_MODEL_API_KEY"` |

**TTS (speech synthesis, reading answers aloud):**

Reads an answer aloud in the voice of the agent or persona that gave it. Audio is made only when asked and kept in the session folder's `speech/`, so playing the same answer again costs nothing (a changed answer, voice or engine makes a new file).

```json
"TTS": {
  "DEFAULT": "Gemini-TTS",
  "Gemini-TTS": {
    "NAME": "Gemini-TTS",
    "FUNC_NAME": "generate_speech_gemini",
    "MODEL": "gemini-3.8-flash-tts",
    "PARAMETER": {}
  }
}
```

| FUNC_NAME | Description |
|-----------|------|
| `generate_speech_gemini` | Gemini TTS (`GEMINI_API_KEY`). `MODEL` is `gemini-3.8-flash-tts` / `gemini-3.8-flash-lite-tts` and so on. The voice is `PERSONALITY.VOICE.VOICE_NAME`, else `PARAMETER.voice_name`, else `Kore` |

- **The voice goes in `PERSONALITY.VOICE`** (`"VOICE": {"VOICE_NAME": "Schedar"}`). Voice names differ by provider, so to use another voice on one engine, override it with `"BY_ENGINE": {"<ENGINE.TTS key>": {"VOICE_NAME": "..."}}`.
- **A persona's voice goes in that persona's `personality`** (the personality column JSON in Notion / Excel / RDB). As in `_apply_persona`, a persona's personality replaces the agent's PERSONALITY entirely, so a persona with a personality but no `VOICE` speaks in the engine's default voice (it does not take the agent's).
- Only the answer body is read. Reference sections, citation numbers (`[1]`), diagrams and code, URLs and Markdown marks are left out. A long answer is split at sentence ends into pieces of about 400 characters, made in parallel and joined (a 1,400-character answer is about three and a half minutes of audio).
- The output is WAV (24 kHz, 16-bit, mono; about 2.9 MB a minute).
- `VOICE.STYLE` (a speaking-style instruction) is not sent to Gemini: gemini-3.8-flash-tts takes no system instruction, and a style written before the text was often read aloud with it. The field is for engines that take instructions.
- To add another provider, write `generate_speech_<provider>(text, model, voice)` in `DigiM_FoundationModel.py` returning `(audio bytes, MIME type)` (WAV or 16-bit PCM; for PCM the `rate=` in the MIME type is read). `DigiM_Speech.py` splits, joins and stores.
- **WebUI**: a **Speak** button appears under an answer bubble only when the agent has `ENGINE.TTS` and the agent or persona that answered has a voice set (`VOICE`, or `PARAMETER.voice_name` on the engine). Pressing it makes the audio and plays it there; the player stays until the page is reloaded.
- **API**: `POST /sessions/{session_id}/turns/{seq}/speech` (a stored answer) and `POST /speech` (any text). Both return WAV, with the engine, voice and length in `X-Speech-*` headers (see the API reference).

#### THINKING (per-agent Thinking Mode defaults)

Optional top-level block on the agent JSON. Holds this agent's recommended defaults for `Thinking Mode` / `Thinking Targets` / `Max Thinking Turns`. Keeps per-user administration light as your user count grows — you no longer need to touch every user's `Defaults`.

```json
"THINKING": {
    "MODE": true,
    "TARGETS": ["Habit", "RAG Query", "Books", "Skills"],
    "MAX_TURNS": 1
}
```

**Precedence**: `agent.THINKING.<field>` > hardcoded fallback (Defaults no longer holds Thinking). Re-resolved on every agent switch / session load.

**Target-option filter (UI render time)**:
- `Habit` / `RAG Query` / `Web Search`: always shown
- `Books`: only when the agent has `BOOK`
- `Skills`: only when `SKILL.TOOLS` / `SKILL.TOOL_LIST` is non-empty
- `Personas`: only when the agent has `ORG`

**Skills target**: The Thinking Agent inspects each `- name: description` entry in the SKILL list and returns SKILL names (the JSON key `tools` is kept for compat). The dispatcher then runs each selected SKILL **at the PHASE declared in `SKILL.TOOLS[name].PHASE`** (BEFORE / AFTER). The old `HABIT.TOOL_PICK` routing is retired — see the SKILL section below.

**`web_search` flag vs. `tools[]` conflict guard**: prompt-side **routing** rule that says "**once you have judged a search is needed**, and a WebSearch-shaped SKILL appears in ToolInfo, prefer `tools=[<WebSearch>]` + `web_search=false`" + code-side auto-promotion when the LLM ignores it (`reasoning` gets a `[auto-promoted: ...]` line, visible in Detail Information). Phrase that rule as "always include it" and it swallows the needed-or-not judgement, so every turn searches. When a declined WebSearch drops out of the candidates, the built-in flag path (`execution.WEB_SEARCH`) goes down with it — leave it up and the turn searches regardless of the decision.

#### EXECUTION_DEFAULTS (per-agent execution defaults)

Optional top-level block on the agent JSON. Holds this agent's defaults for the Conversation Settings toggles and selectors, taking precedence over user `Defaults`.

```json
"EXECUTION_DEFAULTS": {
    "STREAM_MODE": true,
    "MEMORY_USE": true,
    "SAVE_DIGEST": true,
    "PRIVATE_MODE": true,
    "MAGIC_WORD_USE": true,
    "RAG_QUERY_GENE": true,
    "META_SEARCH": true,
    "WEB_SEARCH_GUARDRAIL": true,
    "WEB_SEARCH_ENGINE": "",
    "WEB_SEARCH_MAX_QUERIES": 4,
    "MAX_PERSONAS": 3,
    "PERSONAS_ALL": false,
    "PERSONAS_SELECTED": "ALL",
    "PERSONAS_MODE": "INDEPENDENT",
    "DISCUSSION_MAX_ROUNDS": 2,
    "DISCUSSION_MAX_TOKENS": 0,
    "DISCUSSION_MAX_REMARKS": 6,
    "DISCUSSION_SPEAKER_BIAS": 1.0,
    "TIME_MODE": "Real Date"
}
```

`PERSONAS_SELECTED` is what starts out selected under **Personas:** in the sidebar (agents with an `ORG` only): `"ALL"` for everyone in the ORG, or a list such as `["R0002", "Vincent"]` (`persona_id` or name). Nothing is selected without it. It is applied when the agent or the ORG is switched; changes made by hand afterwards stay. With the `THINKING` auto-select on, up to `MAX_PERSONAS` **of the selected ones** are picked and answer (see "ORG / Persona" below). `PERSONAS_ALL: true` skips the pick, so everyone selected answers (the default of **Answer with all selected personas** in the sidebar). `PERSONAS_MODE` (`INDEPENDENT` / `SEE_OTHERS` / `DISCUSSION` / `FREE_TALK`) and `DISCUSSION_MAX_ROUNDS` / `DISCUSSION_MAX_REMARKS` / `DISCUSSION_MAX_TOKENS` / `DISCUSSION_SPEAKER_BIAS` / `DISCUSSION_RULES` are the defaults of **Persona mode** and its settings in the sidebar (see "How the personas answer" below).

`TIME_MODE` is the default for **Time Setting** in Conversation Settings — one of `"Real Date"` (wall clock), `"Custom Date"` (a fixed timestamp) or `"No Date"` (no date handed to the agent). With `"Real Date"`, reopening a session re-stamps the current time.

**Precedence**: `agent.EXECUTION_DEFAULTS.<field>` > `users.json Defaults.<field>` > hardcoded fallback. Re-resolved on every agent switch / session load.

`TIME_MODE` is the one exception: the mode a session was actually run with is stored on the session, so it resolves as **stored mode > `EXECUTION_DEFAULTS.TIME_MODE` > whatever is currently selected** — reopening an old session keeps the time setting it was run with.

Fields you omit fall through to the user's `Defaults`. The natural split: pure user preferences (language, speaking style, Streaming on/off) live in `Defaults`; per-agent recommendations (RAG query generation, meta search on/off) live here.

> **Settings that became SKILLs do not belong here.** Web Search / Reference Knowledge / Diagrams / Match input language moved to SKILL, so their per-agent default lives in `SKILL.TOOLS.<name>.DEFAULT`. `WEB_SEARCH` / `CITE_KNOWLEDGE` / `DIAGRAM_MODE` / `EMPHASIS_MODE` are **no longer read from EXECUTION_DEFAULTS** — writing one setting in two places lets the SKILL side win silently. `WEB_SEARCH_GUARDRAIL`, `WEB_SEARCH_ENGINE` and `WEB_SEARCH_MAX_QUERIES` stay, because those widgets still exist inside Skills (`WEB_SEARCH_MAX_QUERIES` caps the searches a broad question runs; see Web search settings).

#### HABIT (behavior switching)

When a specific trigger word (`MAGIC_WORD`) is included in the user's input, the agent switches to the corresponding Practice (processing pipeline).

```json
"HABIT": {
  "DEFAULT": {
    "MAGIC_WORD": [""],
    "PRACTICE": "practice_00Default.json"
  },
  "Chat": {
    "PURPOSE": "Reply short and concisely / casual greeting-style exchange.",
    "MAGIC_WORD": ["Answer concisely", "Reply briefly"],
    "PRACTICE": "practice_01Chat.json"
  },
  "SENRYU_SENSEI": {
    "PURPOSE": "The user wants a senryu (5-7-5 verse) or a reply in that form.",
    "MAGIC_WORD": ["Compose a senryu."],
    "PRACTICE": "practice_05Senryu.json",
    "KNOWLEDGE": [
      {
        "NAME": "Quote",
        "DATA": [{"DATA_TYPE": "DB", "DATA_NAME": "Sample04_Tweets"}],
        "TEXT_LIMITS": 1000,
        "DISTANCE_LOGIC": "Cosine"
      }
    ]
  }
}
```

- `MAGIC_WORD`: A list of trigger words (an empty string represents the default behavior)
- `PRACTICE`: The Practice file to execute
- `KNOWLEDGE`: **A HABIT-specific RAG data source can be configured**. When specified, the relevant RAG is referenced only when that HABIT fires
- `PURPOSE` (optional): **Basis for HABIT selection under Thinking Mode.** When Thinking Mode is ON and `Habit` is one of the Thinking Targets, the Thinking Agent judges "use this HABIT for this question or not" from each HABIT's `PURPOSE`. A HABIT without `PURPOSE` is judged from `MAGIC_WORD` alone. `DEFAULT` HABIT normally needs no `PURPOSE` (it is the fallback when nothing else matches). When Thinking Mode is OFF, `PURPOSE` is not consulted — HABITs fire only on `MAGIC_WORD` matches (previous behavior).

#### KNOWLEDGE (knowledge settings)

Defines the RAG data sources referenced in ordinary dialogue.

```json
"KNOWLEDGE": [
  {
    "NAME": "Experience",
    "RAG_DATA": [
      {"DATA_TYPE": "DB", "DATA_NAME": "Sample02_Experience"},
      {"DATA_TYPE": "DB", "DATA_NAME": "Sample03_Impressions"}
    ],
    "TEXT_LIMITS": 2000,
    "DISTANCE_LOGIC": "Cosine"
  }
]
```

- `RAG_DATA`: The RAG data sources to reference (corresponds to the `bucket` in the RAG master). Multiple can be specified
- `TEXT_LIMITS`: The maximum character count included in the context
- `DISTANCE_LOGIC`: Similarity calculation method (`Cosine`)

#### SKILL (auxiliary phase-driven tools)

**TOOL and SKILL are different things.**

- **TOOL** — the work itself. Plugins under `user/common/tool/` register them, and the caller is either a **SKILL** or **one chain of a HABIT (Practice)**
- **SKILL** — the slot that runs a TOOL **inside one generation**. There are only `BEFORE` and `AFTER`, and **a SKILL never becomes a turn of its own**

SKILL is **fully independent of HABIT**; HABITs never invoke SKILLs.

```json
"SKILL": {
    "TOOLS": {
        "WebSearch": {
            "PHASE": "BEFORE",
            "ACTIVE": true,
            "DEFAULT": true,
            "MERGE": "CONTEXT",
            "AS_REFERENCE": true,
            "ARGS_HINT": {}
        },
        "refine_expression": {
            "PHASE": "AFTER",
            "ACTIVE": true,
            "DEFAULT": true,
            "MERGE": "REPLACE"
        },
        "mood_score": {
            "PHASE": "AFTER",
            "ACTIVE": true,
            "DEFAULT": false,
            "MERGE": "APPEND",
            "HEADER": "## Mood Score",
            "ORDER": 10
        }
    }
}
```

| Key | Type | Meaning |
|---|---|---|
| `PHASE` | `"BEFORE"` / `"AFTER"` | Before or after the answer is generated. A legacy `"CONTEXT"` reads as `BEFORE` + `MERGE: "CONTEXT"` |
| `ACTIVE` | bool | **Whether it is available**; `false` keeps it out of the picker (Temporary Override can bring it back for one session) |
| `DEFAULT` | bool | **Whether it starts selected.** Separate from `ACTIVE`, so "available but off by default" is expressible. **Omit the key** and a flag skill follows the user's `Defaults` in `users.json` (never `EXECUTION_DEFAULTS`) while a real tool stays off. **A BEFORE skill that is on only because of its `DEFAULT` is a candidate**: where Thinking Mode makes the call, it runs only if Thinking keeps it (see the trigger stack below) |
| `MERGE` | str | **Where the tool's output goes** — see below. A legacy `REWRITE: true` reads as `MERGE: "REPLACE"` |
| `HEADER` | str | Header template used when the output is embedded; `{name}` is substituted. The block title for BEFORE/CONTEXT, the heading above the block for AFTER/APPEND (e.g. `"## Mood Score"`). Omit it for the built-in heading |
| `ORDER` | int | **Embedding / display order**, ascending (default 100, ties keep declaration order). Applied within each phase |
| `AS_REFERENCE` | bool | `MERGE: "CONTEXT"` only — expose the SKILL result in Detail Information's User query pane |
| `ARGS_HINT` | dict | Fixed arguments forwarded as the tool call's `add_info` |

**`MERGE` values**

| PHASE | MERGE | Where the output goes |
|---|---|---|
| BEFORE | `CONTEXT` (default) | Wrapped in the guardrail text as reference material and appended to the prompt |
| BEFORE | `PROMPT` | Appended to the prompt as written — an instruction, not material |
| BEFORE | `RECORD` | Nothing injected; the tool was called for its side effect (history control) |
| AFTER | `REPLACE` | **The result becomes the answer** (proofreading, citations) |
| AFTER | `APPEND` (default) | Shown after the answer under `HEADER`; kept out of `response.text` |
| AFTER | `RECORD` | Recorded only; the answer is untouched |

> **Only `REPLACE` reaches `response.text`.** An `APPEND` result is stored in `response.skills` and concatenated at display time, because folding it into the answer would make a mood score or a translation come back as the agent's own words in the next turn's memory, in the digest and in the analytics.
> What a BEFORE skill injects is likewise **kept out of the conversation**: it is stripped from `prompt.query.text` and the full block lives in `prompt.skills[<name>].wrapped`. Stored inline, a web-search dump was retrieved as the user's own message on the following turn.

> The bundled agents **state `DEFAULT` on every skill**, so what starts selected is readable from the agent file alone; none of them rely on the omitted-key fallback.

**Flag skills (the former checkboxes)**:

The output toggles that used to sit in Conversation Settings are SKILL.TOOLS entries now. They are **not registry tools**: selecting one just turns its execution flag on — nothing is invoked, and they normalize to `MERGE: "RECORD"` since they produce no text to merge. Defined in `DigiM_Agent.FLAG_SKILLS`.

| Skill | PHASE | Former checkbox | Execution flag |
|---|---|---|---|
| `diagram_mode` | BEFORE | Diagrams | `DIAGRAM_MODE` |
| `emphasis_mode` | BEFORE | Emphasis | `EMPHASIS_MODE` |
| `match_input_language` | BEFORE | Match input language (Auto) | `PERSONALITY.LANGUAGE = "__AUTO__"` |
| `cite_knowledge` | AFTER | Reference Knowledge | `CITE_KNOWLEDGE` |

Their PHASE follows what they act on (BEFORE shapes the request, AFTER edits the finished answer) and comes from `FLAG_SKILLS`, not from the agent JSON. They are hidden from the LLM — left out of `TOOL_LIST`, so the Thinking Agent cannot pick them either, because there is no function to call. Manual selection and MAGIC_WORDS do reach them.

**Phase semantics**:
- **BEFORE**: runs before the HABIT practice and merges its result into the prompt per `MERGE` (with `CONTEXT`, both the RAG query generator and the main LLM see it). **No sub_seq of its own**
- **AFTER**: runs after the HABIT produced its response, on **the saved answer** — after citation injection, so it is what the reader sees. The `## Reference Info` tail, fenced blocks and `[1]`-style markers are held out of a `REPLACE` edit and restored verbatim. **No sub_seq of its own**

Several `REPLACE` skills are handled as **one post-processing step**: the body is split, written back and recorded once, so no intermediate version is ever saved or shown. The LLM calls are still one per skill, since each tool owns its prompt; merging them into a single call needs the tools to expose their instructions, which is a contract worth designing once a second REPLACE tool exists.

**How a SKILL fires (4-tier trigger stack, priority-ordered, merged)**:
- **1. Slash command**: `/<name> <query>` — if the name resolves in `SKILL.TOOLS`, the tool fires at its declared PHASE and `<query>` becomes the HABIT's user_query
- **2. Skills picker**: Conversation Settings has a **`Skills (N)`** expander under the Thinking block holding **one multiselect per phase (BEFORE / AFTER)**, each listing its skills in `ORDER`, for the SKILLs to run this turn. It is shown whether Thinking Mode is on or off, since flag skills can only be toggled here. SKILLs disabled through Temporary Override do not appear, and the initial selection comes from each entry's `DEFAULT`. A skill you tick yourself is an order and always runs; one left on by its `DEFAULT` is a candidate (see 4).

- **3. `SKILL.TOOLS[name].MAGIC_WORDS` match**: a magic word anywhere in the query fires the skill unconditionally, the same idea as `HABIT.MAGIC_WORDS` — write the natural phrasing that asks for that skill
- **4. Thinking Mode**: with `Skills` in `Thinking Targets`, the Thinking Agent picks from the SKILL `description`s. **A BEFORE skill that is on only because of its `DEFAULT` then runs only when Thinking keeps it** — otherwise a default-on tool fires on every single turn and the judgement is decoration. Three things are never candidates: a skill the user ticked in the picker, an AFTER skill (that is output policy, and Thinking is asked what the turn needs in order to answer), and a flag skill (invisible to Thinking). If Thinking returns no decision, or `Skills` is absent from `Thinking Targets`, candidates run as they always did. The multiselect is shown either way.
- **Combined & deduped**: all four paths may select the same SKILL and it still runs **once**, in the order slash → picker → magic → thinking

**Where web search is turned on**: the old `WEB Search` checkbox is gone — selecting `WebSearch` in the Skills picker's BEFORE column is now the only entry point, and `execution.WEB_SEARCH` is derived from that selection. The engine and guardrail controls appear inside Skills only when a `WebSearch*` skill is selected, or when Thinking Mode is on (its internal search uses the same engine). Engine-specific variants (`WebSearch_Google` and friends) name their own backend, so the engine picker shows only for the generic `WebSearch`. The dedup that keeps the built-in path and the SKILL path from both firing in one turn is unchanged (recorded in `prompt.web_search.skipped_reason` / `skipped_by`), and `execution.WEB_SEARCH` from the API or the scheduler still works as before.

**Sample SKILLs on `agent_10Sample.json`** (persona-tailored for Eight, the freelance journalist):

| SKILL | PHASE | Purpose | MAGIC_WORDS |
|---|---|---|---|
| `WebSearch` | BEFORE | Web search on current events | (Thinking / slash) |
| `recall_similar_experience` | BEFORE | Recall the agent's own past similar experience from Vector KNOWLEDGE | 「過去の似た経験を思い出してください。」「似た経験を振り返ってください。」 |
| `analyze_attachment` | BEFORE | Extract logical features from attached CSV/TXT/MD | 「添付データを分析してください。」「添付ファイルの特徴を分析してください。」 |
| `mood_score` | AFTER | Score user & assistant emotions on Plutchik's 8 axes | 「感情スコアを表示してください。」「お互いの感情を分析してください。」 |
| `self_critique` | AFTER | 3-axis devil's-advocate check on the assistant's own response | 「自分の回答を批判的に検討してください。」「セルフクリティークしてください。」 |
| `translate_response` | AFTER | Translate the response into a target language (default English) | 「回答を英訳してください。」「回答を英語に翻訳してください。」 |
| `slide_deck_prompt` | AFTER | Turn the answer into a paste-ready prompt for a slide-generation AI (Gamma / Beautiful.AI / Canva Magic Studio / PowerPoint Copilot) | 「スライド構成を作成してください。」「プレゼン資料の構成を作成してください。」 |

None fires "always" — the description of each tool explicitly reads `Use ONLY when ...`, so the Thinking Agent stays selective, and MAGIC_WORDS require an explicit user hint.


**MAGIC_WORDS must be explicit imperative sentences**: fragments like 「英訳して」 or 「パワポで」 show up in ordinary conversation and make SKILLs fire constantly. Follow the HABIT convention (`エシカルチェックしてください。`) and include the full 「〜してください。」 ending. Leave fuzzy triggering to Thinking Mode.
**Retired**: `HABIT.TOOL_PICK` and `practice_55ToolPick.json` are no longer needed. Bundled agents have `HABIT.TOOL_PICK` removed. Legacy `SKILL.TOOL_LIST` + `INACTIVE_TOOLS` is auto-converted at load time (every entry lands on `BEFORE` + `MERGE: "CONTEXT"`).

#### Statistics search (`StatsSearch`) and per-persona SKILLs

**`StatsSearch`** is a BEFORE SKILL that searches outside only when the question needs statistics (`user/common/tool/stats_search.py`). Any agent can use it.

1. A small support agent (`agent_51StatsSearch.json`; an agent can swap it with `SUPPORT_AGENT.STATS_SEARCH`) decides whether figures on population, area, distance, resources, energy, food, water, climate, disasters or the economy would help. If not, nothing is added (that one call only)
2. If so, it writes up to 3 search requests (`ARGS_HINT.max_queries`) and runs them in parallel on the web-search engine (`ARGS_HINT.engine`, else `WEB_SEARCH_DEFAULT`), asking for figures with unit, year and source from public statistics and international bodies (Statistics Bureau of Japan / e-Stat, GSI, JMA, the UN, the World Bank, OECD, IMF, IEA, FAO, WHO, IPCC and so on)
3. The result goes in before the answer as reference material with sources (`MERGE: CONTEXT`)

To use it for a whole agent, add `"StatsSearch": {"PHASE": "BEFORE", "MERGE": "CONTEXT", "AS_REFERENCE": true}` to `SKILL.TOOLS`.

**Per-persona SKILLs**: SKILL names in a persona's `skills` column (comma separated; the `skills` property in Notion) run **only when that persona answers**. A leading `-` (e.g. `-WebSearch`) takes the result of a skill the turn ran out of that persona's input only.

- The turn's BEFORE SKILLs run once on the agent before the personas fan out. A persona's SKILLs then run inside that persona's execution, on the user's question
- The settings (PHASE / MERGE / HEADER / ARGS_HINT) come from the agent's `SKILL.TOOLS` when the skill is there, else it is treated as BEFORE / CONTEXT. AFTER SKILLs cannot be per persona
- The record goes into that persona's answer under `prompt.skills` (with `persona` set to its name); the other personas' records are unchanged
- The Round sets `StatsSearch` in Domon's `skills` (statistics only when the talk is about quantities and scale)

**Persistence & display**:
- BEFORE SKILL results: saved under `prompt.skills` as `{name: {phase, merge, order, header, as_reference, raw, wrapped, input, export_contents, model, prompt_token, response_token}}`, rendered as a block in Detail Information's User query pane
- AFTER SKILL results: saved under `response.skills` in the same shape (`text` for `APPEND`; `chars_in` / `chars_out` / `applied` for `REPLACE`). A `REPLACE` edit is also recorded in `response.rewrites`
- Tokens a SKILL spent on its own LLM call are kept in `prompt_token` / `response_token` and reported in Detail Information as **Skill tokens** and **Turn total tokens** (`prompt.token` / `response.token` are left alone: they are this entry's memory budget)
- **Chat bubble**: the reference-material wrap is stripped via `_strip_skill_wraps()` before rendering. **`chat_memory` keeps the wrapped `prompt.query.input` / `text`** so subsequent memory retrieval / digest still see the SKILL content
- **URLs / citations**: when a `MERGE: "CONTEXT"` BEFORE SKILL returns URLs in the tool's 4-tuple 4th slot (`export_contents`), `DigiMatsuExecute` **merges them into `web_search_log["urls"]`** — the existing `citation_inject` then treats them like built-in Web Search URLs (appends `## References` at the tail and injects `[N]` markers into the body)
- BEFORE / AFTER SKILL results: saved as separate sub_seqs with `role="skill"` and `setting.agent_name="SKILL(<name>)"`

**`MERGE: "CONTEXT"` reference-material wrap**: the LLM is told to keep specific facts (proper nouns, numbers, dates, quotes) accurate to the material, rephrase in its own voice (no verbatim paragraph copies), let the persona lead tone/vocabulary, and reuse numbered citations like `[1]` verbatim when the material contains them. Built-in Web Search wraps its output with the same rules.

**When the `Skills` option shows up in Thinking Targets**: the multiselect adds `Skills` whenever either the new `SKILL.TOOLS` (dict) or the legacy `SKILL.TOOL_LIST` (list) is non-empty (agent JSONs still saying `Tools` are normalized to `Skills` on load). `THINKING_TARGETS.tools` defaults to `True` (matches the other target flags) — a missing key means "honor Thinking's tool picks" rather than "block them".

#### FEEDBACK (feedback settings)

Sets where comments on answers are saved (CSV / Notion) and which columns are recorded. How to write it, and the recorded items (user name, service ID, user ID, agent, persona name and so on), are described under [Feedback](#feedback-comments-on-answers) in the "Chat tab — other features" chapter.

#### SUPPORT_AGENT (support agents)

Specifies Support Agents that assist the main dialogue. Each Support Agent is defined as an independent agent JSON and can be customized.

```json
"SUPPORT_AGENT": {
  "DIALOG_DIGEST": "agent_60DialogDigest.json",
  "ART_CRITICS": "agent_24ArtCritic.json",
  "EXTRACT_DATE": "agent_54ExtractDate.json",
  "RAG_QUERY_GENERATOR": "agent_5AQGenUserIntent.json",
  "THINKING": "agent_50Thinking.json",
  "KNOWLEDGE_INTERPRET": "agent_57KnowledgeInterpret.json"
}
```

| Agent name | Role |
|------|------|
| `DIALOG_DIGEST` | Generates a digest (summary) of the conversation history |
| `ART_CRITICS` | Generates explanation / critique after image generation |
| `EXTRACT_DATE` | Extracts date information from user input (used for RAG metadata search). **Legacy fallback path when `META_EXTRACT` is not registered** |
| `META_EXTRACT` | Generalized meta extractor (`DATE` / `CATEGORY` / `NUMBER` / `TEXT` in a single call). Takes precedence over `EXTRACT_DATE` when both are registered. Produces one JSON object keyed by each `EXTRACTOR` name declared in `META_SEARCH.CONDITIONS[]` |
| `RAG_QUERY_GENERATOR` | Generates auxiliary queries for RAG search from user input. **Accepts a single string, an array, or a section that sets fixed / random generators and how many to call** (see "Multiple RAG query generators" below) |
| `THINKING` | Analyzes the user's question and dynamically decides on Habit selection / Web search / RAG query generation / Book addition / **Tool invocation** (when Thinking Mode is enabled). When `Skills` is included in Thinking Targets, the Thinking Agent inspects each SKILL entry (with its description) and, when it picks any, the dispatcher auto-switches the HABIT to `TOOL_PICK` and hands the narrowed tool list to the engine-agnostic dispatcher via `in_execution["_THINKING_TOOL_LIST"]`. **Multi-turn support**: setting `Max Thinking Turns > 1` enables the B-type loop — each turn's JSON carries a `sufficient` flag; when it is `false` the pipeline runs a **preview Web search** and feeds the result into the next Thinking turn. The loop breaks on `sufficient=true` or when the turn cap is reached. The preview search is reused by the main response path via `_WEB_SEARCH_CACHE` (no double-fire).<br>**Prompt-template placeholders**: `PROMPT_TEMPLATE."Thinking Agent"` embeds `{PreviousThinking}` (last turn's decision JSON) and `{WebSearchPreview}` (preview search text) — [user/common/tool/thinking.py](user/common/tool/thinking.py) substitutes them at runtime via `.replace()`. Preserve both placeholders + the `sufficient` field in the output JSON when customizing the template (removing them would cost the loop its memory across turns) |
| `KNOWLEDGE_INTERPRET` | Invoked by the "Interpret with LLM" buttons under Analytics Results - Knowledge Utility. Reads the inventory CSV / similarity rank (+ optional scatter / bar images) and returns three sections: overall composition vs. this-query selection, contribution analysis using delta = response_sim − question_sim, and notable / improvement points. Back-data centric; images are optional for vision-capable models. |
| `CITATION_INJECT` | After the main response is generated, this agent inserts `[N]` markers at sentences grounded in web URLs or BOOK chunks and appends a `## References` section. Fires automatically whenever a web URL or a BOOK chunk was used (KNOWLEDGE entries are not cited — they are treated as the agent's internalised knowledge). Defaults to a lightweight model (Claude-Haiku-4.5 / Gemini Flash Lite / GPT-5.4-mini). On LLM failure, falls back to leaving the body untouched and appending only the References list. **If the LLM output contains neither `[N]` markers nor a `## References` section, it is treated as "no correspondence" and the original body is kept verbatim** (protects the real answer when the LLM returns an apology instead of citations). |
| `REFINE_EXPRESSION` | A proofreading pass over the finished response that fixes only its Japanese expression. Invoked by the `refine_expression` SKILL (PHASE=AFTER), it repairs just three things: (1) wording no one would actually say, (2) overblown phrasing that reads like translated English, and (3) sentences that do not connect. Facts, claims, tone and paragraph structure are left alone, and only the corrected body is returned. The criteria live in `PROMPT_TEMPLATE."Refine Expression"` as **seven named tests, T1-T7** (dangling referent / phrasing no one says / subject-predicate mismatch / needless framing of a plain fact / stating the obvious / a word stronger than its subject / no bridge to the previous sentence), so a newly noticed habit is added to the prompt rather than to the code. The model is made to **list what it found before rewriting** (`<<<CHECK>>>` / `<<<FIXED>>>`) and the tool returns only what follows the marker: naming the problems first raised detection from 4 findings to 16 on the same text, and the list goes to `logger.info` rather than into the output. On LLM failure, or when the output is under 70% of the original length, the original body is returned verbatim (a proofreading pass must never lose the response). It is registered with `REWRITE: true`, so **the result replaces the answer** rather than adding a turn. Its input is the saved final body — after citation injection — and the `## Reference Info` tail, fenced blocks and `[1]`-style citation markers are held out of the edit and restored verbatim. The edit and the original length are recorded in `response.rewrites` and shown in the Detail tab. |

##### Inheriting from the main agent into a support agent (`INHERIT`)

Each `SUPPORT_AGENT` entry accepts the plain **string** form (as before) or a **dict** form. The dict lets a support agent inherit **selected PERSONALITY fields** and **named KNOWLEDGE / BOOK entries** from the main agent.

```json
"SUPPORT_AGENT": {
    "THINKING": {
        "AGENT_FILE": "agent_50Thinking.json",
        "INHERIT": {
            "PERSONALITY": ["CHARACTER", "SPEAKING_STYLE"],
            "KNOWLEDGE": ["Identity", "Style"],
            "BOOK": ["History"]
        }
    },
    "RAG_QUERY_GENERATOR": {
        "FIXED": [
            {"AGENT_FILE": "agent_5AQGenUserIntent.json",
             "INHERIT": {"PERSONALITY": ["CHARACTER"], "KNOWLEDGE": ["Identity"]}}
        ],
        "RANDOM": {
            "MAX_CALLS": 1,
            "AGENTS": ["agent_5BQGenGeneralKeywords.json", "agent_5CQGenAgentInterest.json"]
        }
    },
    "DIALOG_DIGEST": "agent_60DialogDigest.json"
}
```

| Key | Value | Meaning |
|---|---|---|
| `AGENT_FILE` | str | The support agent to invoke |
| `INHERIT.PERSONALITY` | array of field names / `true` | Copy those fields from the main agent's PERSONALITY (**override**); `true` copies every field |
| `INHERIT.KNOWLEDGE` | array of `RAG_NAME` / `true` | **Append** the matching entries from the main agent's KNOWLEDGE (never replaces what the support agent declares) |
| `INHERIT.BOOK` | array of `RAG_NAME` / `true` | Same for BOOK |

**KNOWLEDGE / BOOK are additive, not replacing.** Whatever the support agent declares itself is kept; entries whose `RAG_NAME` already exists are skipped. Only PERSONALITY overrides the named fields (an explicit persona still wins over it).

**Inheriting KNOWLEDGE / BOOK also brings the main agent's `DEFINE_CODE`.** That way the inherited entries' `FILTER` (`DEFINE_CODE`) and Graph `SELF_FROM_DEFINE_CODE` point at the same person as the main agent (or, in a persona run, that persona). Without it they would filter by the support agent's own `DEFINE_CODE`: per-persona knowledge would search every persona's rows (Vector) or select nobody's (Graph `SCOPE_TO_SELF`). For example, when a member of The Round runs, the inherited `Value` is narrowed to that member's graph.

**Why**: previously, making a support agent use the main agent's character and knowledge meant hand-maintaining a full copy in the `7X` / `8X` derivative bands. With `INHERIT` you can point straight at the generic agent and borrow only the fields and knowledge you need — no derivative file required.

**Implementation note**: the resolved value is a `DigiM_Agent.SupportAgentRef`, a `str` subclass. It behaves as the plain filename everywhere (logging, `json.dumps`, `os.path.exists`, name comparisons) and just carries the overlay alongside. String entries stay plain `str`, so **existing agents are completely unaffected**.

**Support-agent Date inheritance**: Support agents such as `THINKING` / `RAG_QUERY_GENERATOR` / `EXTRACT_DATE` inherit the parent (main chat) agent's Date setting (Real Date / Custom Date) as-is. However, when the parent is in **No Date** mode, support agents alone **fall back to the current real clock** (so relative expressions like "recently" / "just now" and `EXTRACT_DATE` date-range resolution keep working). The user-facing main response stays No Date — roleplay and persona settings are not affected.

**Thinking Mode and web-search engine**: The Thinking Agent normally does NOT specify an engine and defers to `setting.yaml` `WEB_SEARCH_DEFAULT` (only overrides when it has a clear reason to prefer a specific engine). When the user has already turned Web Search ON in the WebUI, Thinking never weakens that choice — it can only add an engine hint on top.

##### Multiple RAG query generators (query variation × meta-search)

Register several generators in `RAG_QUERY_GENERATOR` and each one produces **one query from its own angle**; every generated query enters the vector search as its own `QUERY_SEQ`. More query variation, combined with [META_SEARCH](#meta_search-generalized-meta-search-period--category--number--partial-match-bonus) filtering, is what makes the vector search flexible and thorough.

```json
"SUPPORT_AGENT": {
    "RAG_QUERY_GENERATOR": {
        "FIXED": [
            "agent_5AQGenUserIntent.json"
        ],
        "RANDOM": {
            "MAX_CALLS": 2,
            "AGENTS": [
                "agent_5BQGenGeneralKeywords.json",
                {"AGENT_FILE": "agent_5CQGenAgentInterest.json",
                 "INHERIT": {"PERSONALITY": ["CHARACTER"]}},
                {"AGENT_FILE": "agent_5DQGenExample.json", "ACTIVE": false}
            ]
        }
    }
}
```

| Key | Meaning |
|---|---|
| `FIXED` | Generators called on every turn. **Not counted in `MAX_CALLS`** |
| `RANDOM.MAX_CALLS` | How many of `RANDOM.AGENTS` run per turn (**default `2`**; `0` runs the fixed ones only). The example runs 1 fixed + 2 random = 3 |
| `RANDOM.AGENTS` | Generators picked up to `MAX_CALLS` (how they are picked is below) |

Each entry in `FIXED` / `RANDOM.AGENTS` is a file name or a dict with these keys:

| Key | Meaning |
|---|---|
| `AGENT_FILE` | The generator agent file |
| `INHERIT` | Borrow the main agent's PERSONALITY, KNOWLEDGE and BOOK (same syntax as [INHERIT](#inheriting-from-the-main-agent-into-a-support-agent-inherit)) |
| `ACTIVE` | `false` skips the generator without removing the entry. Default `true` |
| `ADD_TO_CONTEXT` | `true` also puts the generator's output **into the main agent's context as knowledge** (below). Default `false` (search query only) |
| `RAG_NAME` | Name of that knowledge (shown in Detail Information and Knowledge Utility). Defaults to the generator's `NAME` |
| `HEADER_TEMPLATE` | Text put before the block. None by default |
| `CHUNK_TEMPLATE` | How the output is inserted. Fields: `{rag_name}` `{agent_name}` `{agent_file}` `{query}` `{response}` `{response_tokens}`. Default `"[{rag_name} / {agent_name}]\nQ: {query}\nA: {response}\n\n"` (same as AgentSearch) |
| `LOG_TEMPLATE` | The line shown under [RAG context] in Detail Information. Same default as AgentSearch |
| `TEXT_LIMITS` | Character limit of the block, header included; anything beyond it is cut off. Default `2000` |

The older forms (one string, an array, one dict) still work and are all treated as `RANDOM`, capped by the agent-root `RAG_QUERY_GENERATOR_MAX_CALLS` (default `2`). In the section form `RANDOM.MAX_CALLS` is used and the root value is ignored (Agent Maintenance warns about it). A `RANDOM` array with `MAX_CALLS` directly in the section is also read (same meaning).

**Selection order** (how `RANDOM` ones are picked):
1. **Thinking Mode** — with `RAG Query` in Thinking Targets, the Thinking Agent reads the `PURPOSE` of each `RANDOM` generator and returns a fitting combination as `rag_query_generators` (up to `MAX_CALLS`). The prompt tells it to pick complementary angles rather than near-duplicates. `FIXED` ones run regardless, so Thinking is not shown them
2. **Fallback (Thinking not used)** — a **random sample** of `MAX_CALLS` from `RANDOM`. Turns rotate through the registered angles instead of always hitting the first N in JSON order, so the same question can surface knowledge from different directions across turns

Which path was taken is recorded in the log as `selection_mode` (`thinking` / `random`, or `fixed` when no `RANDOM` one ran), visible in Detail Information; fixed generators are marked `(fixed)`.

**Adding the output to the context (`ADD_TO_CONTEXT`)**: a generator with `true` has its output used as a search query and also **added to the main agent's context as knowledge**, shaped like an AgentSearch result (after KNOWLEDGE). For example, a generator that lists the factual keywords of a question can hand them to the answer as points to cover. The output is recorded as a reference too, so it appears as one knowledge item under [RAG context] in Detail Information, in Knowledge Utility and in Reference Knowledge (and [RAG search query] shows `Added to context as: <RAG_NAME>`). Only generators called in that turn are added — a `RANDOM` one only on the turns it is picked.

**Execution**: selected generators run in parallel via `ThreadPoolExecutor`, and all responses are embedded in a single `embed_texts_batch` call. One failing generator does not abort the others (warning logged).

**Generator `PURPOSE`**: a top-level `PURPOSE` on the generator's agent JSON feeds Thinking's decision (fallback ladder `PURPOSE` → `ACT` → `DISPLAY_NAME`, same as HABIT / BOOK).

**Bundled generators**:

| Agent | Angle |
|---|---|
| `agent_5AQGenUserIntent.json` | Digs into background / motive / underlying psychology (generic) |
| `agent_5BQGenGeneralKeywords.json` | Extracts **factual search terms** — proper nouns, jargon, synonyms, period/number conditions. Pairs well with a psychology-oriented generator |
| `agent_5CQGenAgentInterest.json` | Keywords the agent itself cares about, from its own viewpoint, expertise and fixations — a persona-specific angle (works best with `INHERIT` passing the main agent's KNOWLEDGE) |

**Visualization**: Knowledge Utility / APE scatter plots colour points by `QUERY_SEQ`. `0` = the raw question (deepskyblue), `1` = question + chat history (blue), **`2`+ = generated query variations (purple family)**. With multiple generators the purple hue rotates `purple` → `darkviolet` → `mediumorchid` → `indigo` so you can tell which generator produced a hit.

**Marking the queries themselves**: the Analytics Results scatter also overlays **each query's own position** as a numbered ★ marker, coloured with the same `QUERY_SEQ` palette as the chunks — so you can see at a glance which chunks cluster around which query.

- **Projection**: PCA `transform()`s the query vectors into the space fitted on the chunks. t-SNE has no out-of-sample transform, so chunks and queries are fitted together and split afterwards (chunk coordinates shift slightly)
- **Legend**: placed **outside** the axes (right side) so it never covers the plot. Format is `[n] kind: first 20 chars of the query`, with the total in the title as `Queries (N)`. The number is also drawn inside the ★ itself, so points stay identifiable without cross-referencing the legend
- **Kinds**: `input` (raw), `input+history` (digest/situation concatenated — present only when either exists), `intent` (one per selected RAG query generator)
- **Stored data**: query vectors go to the session's `vec/<seq>-<sub_seq>_queries.npy`; the 20-char preview and kind go to `prompt.query.query_labels`. Turns recorded before this landed simply render without markers (backward compatible)
- **Japanese text**: since previews are often Japanese, matplotlib auto-selects an **installed** CJK family (`IPAexGothic` / `Noto Sans CJK JP` / …), falling back to DejaVu Sans when none is present

**Token breakdown**: Detail Information's Token Usage tab lists one row per generator (`RAG Query Gen #1`, `#2`, …).

#### BOOK (reference information)

The agent obtains information from RAG data as "books and quotes it knows" and displays it in the Book section of the WebUI.

```json
"BOOK": [
  {
    "RAG_NAME": "Quote",
    "PURPOSE": "Consult when you want to invoke a famous person's quote, close a reply with a maxim, or lean on a proverb.",
    "DATA": [{"DATA_TYPE": "DB", "DATA_NAME": "Sample10_Articles"}],
    "HEADER_TEMPLATE": "The following are quotes by famous people you appreciate.\n",
    "CHUNK_TEMPLATE": "- {speaker}: \"{value_text}\"\n\n",
    "TEXT_LIMITS": 1000,
    "DISTANCE_LOGIC": "Cosine"
  }
]
```

You can customize the display format of the RAG data with `HEADER_TEMPLATE` and `CHUNK_TEMPLATE`. RAG data values can be embedded with `{field_name}`.

**PURPOSE (basis for Book selection under Thinking Mode)**: When Thinking Mode is ON and `Books` is one of the Thinking Targets, the Thinking Agent judges "use this Book for this question or not" from each BOOK's `RAG_NAME` and its `PURPOSE`. A BOOK without `PURPOSE` is judged from `RAG_NAME` alone, which may not match your intent. When Thinking Mode is OFF, `PURPOSE` is not consulted — BOOKs selected in the UI are used as-is (previous behavior).

**PageIndex-type BOOK (page index search):**

Rather than vector search, this method has the LLM select relevant pages from a page index and inject them into the context. It is suited for structured documents (system guides, etc.).

```json
"BOOK": [
  {
    "RAG_NAME": "SystemGuide",
    "RETRIEVER": "PageIndex",
    "DATA": [
      {
        "DATA_TYPE": "PAGE_INDEX",
        "DATA_NAME": "DigiMPGSystemGuide",
        "SUPPORT_AGENT": "agent_55PageIndexSearch.json"
      }
    ],
    "HEADER_TEMPLATE": "[System Guide] The following is technical information about the system.\n",
    "LOG_TEMPLATE": "'rag':'{rag_name}', 'page_id':'{page_id}', 'title':'{title}', 'category':'{category}', 'summary':'{summary}'",
    "TEXT_LIMITS": 6000,
    "MAX_PAGES": 5,
    "DISTANCE_LOGIC": "PageIndex"
  }
]
```

| Item | Description |
|------|------|
| `RETRIEVER` | Specify `PageIndex` |
| `DATA_TYPE` | Specify `PAGE_INDEX` |
| `DATA_NAME` | Folder name under `user/common/rag/pages/` |
| `SUPPORT_AGENT` | LLM agent used for page selection |
| `LOG_TEMPLATE` | Log format displayed in Detail Information. `{rag_name}`, `{page_id}`, `{title}`, `{category}`, `{summary}` can be used |
| `MAX_PAGES` | Max number of pages selected per query |

Page data is placed under `user/common/rag/pages/{DATA_NAME}/` with `_index.json` (page listing) and a `.md` file per page. When using Notion integration with `"data_type": "pageindex"` defined in `rags.json`, "Update RAG Data" auto-generates them (see "Page index RAG (pageindex type)" for details).

**Auto breadcrumb**: Each PageIndex page selected for context gets a single line prepended to its body — `[Path] ParentTitle > ChildTitle > SelfTitle` — derived from the dash-separated id hierarchy (e.g. `id=1-1-1` → `[Path] System overview > Architecture > ChromaDB integration`). This lets the LLM understand the page's **position within the broader knowledge base**. Intermediate ids that aren't in `_index.json` are silently skipped.

**Graph-type KNOWLEDGE / BOOK (GraphRAG retrieval):**

Injects **paths between seed entities plus neighborhoods** from a *pure-structure* knowledge graph (Entity nodes + predicate edges only). The graph carries no chunk bodies — body text stays with a Vector RAG (ChromaDB) entry placed **alongside** it, keeping the roles strictly separated. Nodes and edges can carry `props` (states such as birth date / address, or role / period on an edge).

```json
"KNOWLEDGE": [
  {
    "RAG_NAME": "GovernanceGraph",
    "RETRIEVER": "Graph",
    "DATA": [ { "DATA_TYPE": "GRAPH", "DATA_NAME": "sample_governance" } ],
    "HOPS": 2,
    "EDGE_LIMIT": 30,
    "FANOUT_LIMIT": 5,
    "DOMAIN_BONUS": 1.3,
    "PROPS_LIMIT": 5
  }
]
```

| Item | Description |
|------|-------------|
| `RETRIEVER` | Set to `Graph` |
| `DATA_NAME` | Name of a rags-master entry with `data_type: "graph"` (resolved via its `file_path`); falls back to `user/common/rag/graph/{DATA_NAME}/` |
| `HOPS` | Neighborhood expansion depth from seeds (default 2) |
| `EDGE_LIMIT` | Cap on total edges injected into context (default 30). Path edges get a protected allocation |
| `FANOUT_LIMIT` | Per-node expansion cap = hub pruning (default 5) |
| `DOMAIN_BONUS` | Score multiplier for edges whose domain the query names explicitly (default 1.3) |
| `PROPS_LIMIT` | Max number of seed-node states (props) shown in context (default 5) |
| `SELF_NODES` | Node names that stand for the speaker. Answers are written in the persona's first person (私), so its own name rarely appears; Knowledge Utility's per-relation judgement treats these as always present in the answer. Defaults to the agent's `NAME` / `DISPLAY_NAME` |
| `SELF_FROM_DEFINE_CODE` | Key in `DEFINE_CODE` that holds the speaker's node name (e.g. `"USER_NAME"`). For one agent that answers as several personas (each persona swaps in its own `DEFINE_CODE`). The name becomes a seed even when the question doesn't mention it, and is added to `SELF_NODES` |
| `SCOPE_TO_SELF` | When `true`, only edges and states built from the same source rows (Notion pages) as the speaker's own edges are used. Keeps other personas' values out when concept nodes are shared between personas. Returns nothing when no speaker is resolved |

Context is injected as three blocks: `paths` (oriented chains), `relations` (edge props inlined in the predicate), and `seed-entity states`. Reference logs are recorded with `query_mode="(GRAPH:local+domain:...)"` and flow into the existing References / Detail Information pipeline.

**Data ingestion (two lanes):**

Place `mapping.json` (source definitions) and `dictionary.json` (alias normalization / seeds / prop_schema) in the graph folder (e.g. `user/common/rag/graph/Sample01_Relations/`) and run the ingestion batch to build `graph.json`.

- **Lane A (STRUCTURED)**: CSV columns / Notion properties / RDB columns convert **deterministically** through column mapping (no LLM). Supports props, relation columns with edge props, multi-value cells (`;`), and IN/OUT direction
- **Lane B (TEXT)**: free-text columns go through `agent_56GraphExtract.json` LLM extraction of triples and state candidates (predicates as concrete verbs: 評価/懸念/参画/策定 …)
- Conflict precedence: **STRUCTURED > dictionary seeds > TEXT**, ties broken by newer `AS_OF`
- A prop whose value matches an existing node name is **auto-promoted to an edge** (e.g. `居住地: 東京` → `--[居住地]--> (東京)`)

```bash
# Lane A only (no LLM / API key required)
python3 DigiM_GraphBuilder.py user/common/rag/graph/Sample01_Relations

# With Lane B (LLM extraction) + node embeddings
python3 DigiM_GraphBuilder.py user/common/rag/graph/Sample01_Relations --use-llm --embed
```

A complete sample (the 50 rows of `user/common/csv/Sample01_Relations.csv`, mapping/dictionary, prebuilt graph.json) ships under `user/common/rag/graph/Sample01_Relations/`. People, places, events and themes share one CSV, and each row grows edges over four predicates: 所属 / 拠点 / 関与 / 取材テーマ.

> For writing a graph by hand on a Notion row (the graph column) and design tips, see the [Knowledge Graph Authoring Guide](docs/KNOWLEDGE_GRAPH_GUIDE.en.md).

#### Lane A example — writing the structure directly as CSV (no LLM)

When you already know who relates to what, Lane A is exact, fast and free. **One row is one entity**; relations are columns.

```csv
name,type,aliases,domains,as_of,role,based_in,affiliation,related_event,related_topic
駒木乃英人,人物,エイト;Eight,家族;仕事,2026/5/12,フリージャーナリスト,東京,ATLAS日本版;季刊SOIL,独立,労働;気候変動
エドゥアルド・アヤラ,人物,アヤラ;祖父アヤラ,家族;ルーツ,2002/3/25,父方の祖父・タンゴダンサー,ブエノスアイレス,,,
```

`mapping.json` declares which column is the entity and which columns are relations:

```json
{
    "GRAPH_NAME": "Sample01_Relations",
    "MULTI_VALUE_SEPARATOR": ";",
    "SOURCES": [{
        "FILE": "../../../csv/Sample01_Relations.csv",
        "LANE": "STRUCTURED",
        "MAPPING": {
            "ENTITY":  {"name": "name", "type": "type", "aliases": "aliases"},
            "DOMAINS": "domains",
            "AS_OF":   "as_of",
            "PROPS":   {"役割": "role"},
            "RELATIONS": [
                {"target_col": "based_in",      "relation": "拠点",       "direction": "OUT"},
                {"target_col": "affiliation",   "relation": "所属",       "direction": "OUT"},
                {"target_col": "related_event", "relation": "関与",       "direction": "OUT"},
                {"target_col": "related_topic", "relation": "取材テーマ", "direction": "OUT"}
            ]
        }
    }]
}
```

The first row expands to:

```
(駒木乃英人) --[拠点]--> (東京)
(駒木乃英人) --[所属]--> (ATLAS日本版)
(駒木乃英人) --[所属]--> (季刊SOIL)          <- ";" splits into separate edges
(駒木乃英人) --[関与]--> (独立)
(駒木乃英人) --[取材テーマ]--> (労働)
(駒木乃英人) --[取材テーマ]--> (気候変動)
props: 役割="フリージャーナリスト"            <- PROPS become state, not edges
```

**Relation targets become nodes automatically**, so `東京` and `ATLAS日本版` need no rows of their own (they just carry no `type`). Add a row only for the entities that need a type or aliases.

`dictionary.json` normalises spelling, so the CSV can say whatever is natural:

```json
{
    "aliases": {"エイト": "駒木乃英人", "Eight": "駒木乃英人", "ATLAS": "ATLAS日本版"},
    "seeds":   [{"name": "駒木乃英人", "type": "人物", "domains": ["家族", "仕事"]}]
}
```

```bash
python3 DigiM_GraphBuilder.py user/common/rag/graph/Sample01_Relations
# => {"nodes": 57, "edges": 97}
```

57 nodes and 97 edges out of 50 CSV rows, in **a few milliseconds with zero API calls**. Node ids derive from canonical names, so re-running produces the identical `graph.json`.

**Merging several people's rows into one CSV (`SOURCE_ID`):** write `"SOURCE_ID": "<column>"` in `MAPPING` and that column's value becomes each row's source (the file name when unset, as in lane B). Point it at a persona-name column, and with `"SCOPE_TO_SELF": true` and `"SELF_FROM_DEFINE_CODE": "USER_NAME"` in the knowledge settings each persona only uses the relations built from its own rows. See `Writers_Relations` in `agent_11Sample.json` (the `persona` column of `Sample21_Relations.csv`).

#### Lane B example — letting the LLM decompose prose

With no ledger and only prose to work from, Lane B has `agent_56GraphExtract.json` pull triples out of the text.

```csv
id,create_date,category,body
c001,2026/2/20,取材メモ,ATLAS日本版の三宅慧は、ザアタリ難民キャンプの教育記事について「就学率だけでは足りない」と指摘し、五年後の再取材を提案した。
```

Add a `LANE: "TEXT"` source to `mapping.json`:

```json
{
    "FILE": "../../../csv/Sample20_Columns.csv",
    "LANE": "TEXT",
    "MAPPING": {
        "TEXT":      "body",
        "AS_OF":     "create_date",
        "DOMAINS":   "category",
        "SOURCE_ID": "id"
    }
}
```

Every Lane B MAPPING value is a **column name**, never a literal. Defaults: `TEXT`→`text`, `DOMAINS`→`category`, `AS_OF`→`create_date`, `SOURCE_ID`→the file name when unset. The `DOMAINS` column may hold several `;`-separated values, which become the edges' domains.

What the LLM returns, and the edges built from it:

```json
{"triples": [
    {"subject": "三宅慧", "subject_type": "人物", "relation": "指摘",
     "object": "就学率だけでは足りない", "object_type": "論点"},
    {"subject": "三宅慧", "subject_type": "人物", "relation": "提案",
     "object": "五年後の再取材", "object_type": "施策"}
], "node_props": []}
```

```bash
python3 DigiM_GraphBuilder.py user/common/rag/graph/Sample01_Relations --use-llm
```

The prompt pushes for concrete verbs — 指摘 / 提案 / 参画 / 策定 / 懸念 — rather than a vague 関連, because a graph of vague predicates retrieves nothing useful.

#### Choosing a lane

| | Lane A (STRUCTURED) | Lane B (TEXT) |
|---|---|---|
| Input | Ledgers, masters, anything tabular | Articles, minutes, notes — free text |
| Cost | Zero, no API key | **One LLM call per row** |
| Reproducibility | Fully deterministic | Varies run to run |
| Predicates | You choose them in `mapping.json` | The LLM chooses them |
| Use when | The structure is already known | You want to discover the structure |

**Both lanes can feed one graph.** List sources of either lane under `SOURCES` to build the skeleton from a ledger and flesh it out from prose. When the same fact arrives twice, priority is **STRUCTURED > dictionary seed > TEXT**, and within a tier the newer `AS_OF` wins — a hand-maintained ledger is never overwritten by an extraction.

Start with Lane A when in doubt. Lane B's cost scales with row count, so try a few dozen rows before widening it.

#### Skipping the rebuild (source fingerprint)

`build_graph()` rebuilds from scratch every time. That is milliseconds for Lane A, but Lane B **re-sends every row to the LLM**, so each button press bills again.

So everything a build reads — `mapping.json`, `dictionary.json`, every source CSV, the `use_llm` / `embed` flags, and Lane B's extractor agent JSON — is hashed into `graph.json`:

```json
"_build": {
    "fingerprint": "0404a1cafacd78e7...",
    "use_llm": false,
    "embed": false
}
```

`Update RAG data` compares it and skips the build on a match, logging `graph skipped (sources unchanged)`.

- **Content hash, not mtime.** `git pull` refreshes mtimes even when bytes are unchanged, and an mtime check would re-run Lane B for nothing
- **The flags are part of the hash**, so flipping `use_llm` from `false` to `true` forces a rebuild even with identical sources
- **To rebuild unconditionally**, set `"rebuild": "always"` on the rags entry. Running `DigiM_GraphBuilder.py` directly always rebuilds too
- A skipped run does not rewrite `graph.json`, so **manual edits made in the Knowledge Explorer survive** (previously the next update wiped them)


**CSV ingestion (Lane A rebuild from `Update RAG data`):**

An `input: "csv"` + `data_type: "graph"` entry in `rags.json` lets the sidebar **`Update RAG data`** button rebuild `graph.json` — the same Lane A pass as running `DigiM_GraphBuilder.py` by hand.

```json
"Sample01_Relations": {
    "active": "Y",
    "input": "csv",
    "data_type": "graph",
    "bucket": "Sample01_Relations",
    "data_name": "人物・組織・出来事・テーマの関係",
    "file_path": "user/common/rag/graph/Sample01_Relations/",
    "use_llm": false,
    "embed": false,
    "extractor_agent": "agent_56GraphExtract.json"
}
```

| Key | Meaning |
|------|------|
| `file_path` | The graph folder holding `mapping.json` / `dictionary.json` / `graph.json` |
| `use_llm` | `true` also runs Lane B (LLM extraction from free text). Defaults to `false`, so no API key is needed |
| `embed` | `true` regenerates node embeddings. Defaults to `false` |
| `extractor_agent` | Agent used by Lane B; ignored when `use_llm` is `false` |
| `rebuild` | `always` forces a rebuild every run. The default `if_changed` skips when the source fingerprint matches (see below) |

- **The source CSV is not named here** — `mapping.json`'s `SOURCES[].FILE` owns it (a path relative to the graph folder). `field_items` / `title` / `key_text` / `value_text` are not needed either
- The rebuild is **full and idempotent** (node ids derive from canonical names), so re-running always yields the same `graph.json`
- The entry produces no chunks, so nothing is written to ChromaDB
- Entries with `data_type: "graph"` and `active: "Y"` also appear in the graph selectors (Knowledge Explorer and friends)

**Notion direct ingestion (incremental via `Update RAG data`):**

Write a `rags.json` entry in the same shape as ChromaDB and the sidebar **`Update RAG data`** button syncs Notion → graph.json incrementally (no full LLM re-build).

```json
"Sample01_Relations_Notion": {
    "active": "Y",
    "input": "notion",
    "data_type": "graph",
    "data_name": "NotionDB",
    "file_path": "user/common/rag/graph/sample01_relations_notion/",
    "extractor_agent": "agent_56GraphExtract.json",
    "item_dict": { ... Notion property → chunk field map ... },
    "chk_dict": { "確定Chk": true },
    "category_dict": { "RAGカテゴリ": "relations" },
    "fin_flg": {}
}
```

- **Dedup logic**: each page's `page_id` is checked against the existing `graph.json`'s `edge.source_ids` — **already-ingested pages skip LLM extraction**; only new pages go through `agent_67GraphExtract` (`extractor_agent` overridable), get upserted into the existing graph, and are saved via `save_graph_atomic`
- **Sharing `RAGChk` with ChromaDB**: when the same Notion DB feeds both a ChromaDB entry and a Graph entry, using `fin_flg: {"RAGChk": true}` on both causes a sibling conflict (whichever runs first flips RAGChk and starves the other). Recommended: leave `fin_flg: {}` on the Graph side and rely on the source-id dedup above. If you want independent Notion-side flags, add a separate column (e.g. `GraphChk`) to Notion and point `chk_dict` / `fin_flg` at it
- **Deletion**: the sidebar **`Delete Graph DB`** button removes only `graph.json` (`mapping.json` / `dictionary.json` / `source/` CSVs are preserved so re-ingestion can rebuild)

#### AgentSearch / FunctionSearch (dynamic retrieval, KNOWLEDGE / BOOK)

Beyond vector search and PageIndex, two more retriever types can be placed in either `KNOWLEDGE` or `BOOK`: **AgentSearch** (invokes another agent) and **FunctionSearch** (invokes a registered tool function). Output is formatted via `CHUNK_TEMPLATE` and injected like any other RAG chunk.

**AgentSearch (call another agent)**

Runs a target agent (including self) through `DigiMatsuExecute_Practice` and pulls its response into the context. To prevent runaway recursion, the request-wide call counter is capped by `AGENT_SEARCH_MAX_CALLS` at the agent root (default 3); each block's `MAX_CALLS` can override.

```json
{
  "RAG_NAME": "DigitalConsultantSecondOpinion",
  "RETRIEVER": "AgentSearch",
  "DATA": [{
    "DATA_TYPE": "AGENT_SEARCH",
    "AGENT_FILE": "agent_10Sample.json",
    "MAX_CALLS": 2,
    "EXECUTION": {
      "MEMORY_USE": false,
      "MEMORY_SAVE": false,
      "SAVE_DIGEST": false,
      "STREAM_MODE": false,
      "PRIVATE_MODE": true,
      "WEB_SEARCH": false,
      "THINKING_MODE": false
    },
    "OVERWRITE_ITEMS": {},
    "ADD_KNOWLEDGE": [],
    "SITUATION": {"TIME": "", "SITUATION": ""}
  }],
  "HEADER_TEMPLATE": "[Second Opinion] The following is another consultant agent's view.\n",
  "CHUNK_TEMPLATE": "## Second opinion by {agent_name}\nQ: {query}\nA: {response}\n\n",
  "LOG_TEMPLATE": "'rag':'{rag_name}', 'agent':'{agent_name}', 'tokens':'{response_tokens}'",
  "TEXT_LIMITS": 4000
}
```

| Field | Description |
|------|------|
| `AGENT_FILE` | Target agent (self is allowed, bounded by the call cap) |
| `MAX_CALLS` | Per-block override of the request-wide `AGENT_SEARCH_MAX_CALLS` |
| `EXECUTION` | Same shape as `Execute_Practice`'s `in_execution`. **Omitted fields fall back to safe defaults** (memory off / history not persisted / no digest / PRIVATE_MODE=true → zero side effects) |
| `OVERWRITE_ITEMS` | Overrides for the child agent's `HABIT` / `PERSONALITY` / ... |
| `ADD_KNOWLEDGE` | Extra RAG blocks injected into the child's KNOWLEDGE |
| `SITUATION` | `TIME` / `SITUATION` passed to the child |
| `HABIT` | Habit the child runs; Thinking and magic words cannot switch it (e.g. `"DEFAULT"`) |
| `PERSONAS` | For an agent that answers through personas (The Round, for example): `"DEFAULT"` (the target's `EXECUTION_DEFAULTS.PERSONAS_SELECTED`), `"ALL"` (everyone in the ORG) or a list of persona_ids / names. **Without it, as before, only the target agent itself answers** |
| `ORG` | ORG the personas are taken from (default: the target's first ORG) |
| `MAX_PERSONAS` | Upper bound on how many personas the target's PersonaSelector picks, when its practice has a `PERSONAS: "THINKING"` step |
| `INSTRUCTION` | Text added after the child's question as `[追加指示]` (e.g. a 400-character limit per member). The child's knowledge search uses the question alone |
| `CHUNK_TEMPLATE` placeholders | `{rag_name} {agent_name} {agent_file} {query} {response} {response_tokens}` |
| `PERSONA_CHUNK_TEMPLATE` (outside `DATA`) | Format of one persona's answer, default `【{persona_name}】\n{response}\n\n`; all of them joined fill `{response}` |

**When personas answer**: a practice's persona step streams none of the answers (it only hands the next step a merged text), so AgentSearch takes each answer separately and lists them as `【name】statement` in `{response}`. If the practice ends with a summary step, its text follows under the target agent's name. Knowledge Utility / Reference Knowledge get one chunk per speaker, and Token Usage in Detail lists who answered. The child never releases the parent's session lock (the parent turn is still running). Examples: the BOOK `The Round Second Opinion` in `agent_01DigitalMATSUMOTO.json` (habit `DEFAULT`, `PERSONAS: "DEFAULT"`, `MAX_PERSONAS: 3`, 400 characters each) and the BOOK `Writers Second Opinion` in `agent_10Sample.json` (calls the writers of `agent_11Sample.json`; `ACTIVE: false` by default).

**The child's input/output is NOT saved to chat history** (effect of `MEMORY_SAVE: false`). Instead, it's logged into the parent turn's `prompt.agent_search` field (alongside `thinking` / `web_search`) and the text it brought back is shown in the chat's Detail Information under **[AgentSearch result]** (after the web search result), with the target, habit, instruction, question and who answered. When personas answer, each `【name】` is its own block with its own copy button. The API returns the same in `GET /sessions/{id}/turns/{seq}/detail`.

**FunctionSearch (invoke a tool function)**

Calls any function registered in `DigiM_ToolRegistry` (standard tools and the user's custom tools under `user/common/tool/local/`) and pulls its return value into the context.

```json
{
  "RAG_NAME": "CurrentTimeContext",
  "RETRIEVER": "FunctionSearch",
  "DATA": [{
    "DATA_TYPE": "FUNCTION_SEARCH",
    "FUNCTION_NAME": "current_time",
    "ARGS_TEMPLATE": "{query}"
  }],
  "HEADER_TEMPLATE": "[Function result]\n",
  "CHUNK_TEMPLATE": "[{rag_name} / {function_name}] {response}\n\n",
  "LOG_TEMPLATE": "'rag':'{rag_name}', 'function':'{function_name}'",
  "TEXT_LIMITS": 500
}
```

| Field | Description |
|------|------|
| `FUNCTION_NAME` | A function name registered in `DigiM_ToolRegistry` (see `/skills`) |
| `ARGS_TEMPLATE` | Input template (the user's query is available as `{query}`). Defaults to `"{query}"` |
| `CHUNK_TEMPLATE` placeholders | `{rag_name} {function_name} {query} {args} {response}` |

Return values can be generators / 4-tuples / 6-tuples — all are normalised. Each invocation is logged into the parent turn's `prompt.function_search` field.

**KNOWLEDGE vs BOOK**

- **In KNOWLEDGE**: retrieved every turn. Treated as the agent's internalised knowledge — excluded from citation_inject.
- **In BOOK**: retrieved only when the Thinking step requests the block by name (or always, if you put it under KNOWLEDGE). Eligible for `citation_inject` as a citation source.

**Sample**: `agent_10Sample.json` (Eight) has Graph and Vector in `KNOWLEDGE` and Vector and PageIndex in `BOOK`. For AgentSearch / FunctionSearch, see the configuration examples above.

**Analytics Result - Knowledge Utility integration**: PageIndex / AgentSearch / FunctionSearch chunks each compute `similarity_Q` (similarity to the question) and `similarity_A` (similarity to the response) internally — the same fields that Vector entries carry — so they appear in the Chat tab's **"Analytics Results - Knowledge Utility"** panel side-by-side with Vector results. This lets you compare "how much did vector search vs. other-agent referrals vs. external functions contribute to the answer". Read `knowledge_utility = similarity_Q − similarity_A`: a high value means the chunk fit the question well but wasn't fully reflected in the response → room for improvement.

For an AgentSearch RAG, the **"Context - <RAG name>"** expander after the charts shows the full text it brought back that turn (with the target, habit, instruction and question; persona answers under each `【name】`). The answer's context held only up to `TEXT_LIMITS`, and the expander says so when the text went beyond it. Knowledge added by a RAG query generator with `ADD_TO_CONTEXT` (its `RAG_NAME`) gets the same expander with the generator's full output.

#### ORG / Persona (multi-persona parallel execution)

For a single template agent, you can register **multiple personas** in PostgreSQL (`digim_agent_personas`), Excel (`user/common/agent/persona_data/`) or a Notion DB (or several of them), and switch between them via ORG to run them in parallel from the WebUI or a Practice.

**Additional items added to the agent JSON**:
```json
"ORG": [
  {"company": "書き手サロン"},
  {"company": "書き手サロン", "dept": "小説家"},
  {"company": "書き手サロン", "dept": "コラムニスト"}
],
"PERSONA_FILES": ["Sample_personas.xlsx"],
"PERSONA_SOURCE": "EXCEL"
```
- `ORG`: List of selectable org dicts (one is chosen at execution time by the WebUI / Practice)
- `PERSONA_FILES`: List of Excel file names to load from under `persona_data/` (if omitted, all xlsx are scanned. Ignored when `PERSONA_SOURCE="RDB"`)
- `PERSONA_SOURCE`: **Per-agent override of the reference source**. Choose from `"EXCEL"`/`"RDB"`/`"NOTION"`/`"BOTH"`, or a list such as `["NOTION", "EXCEL"]` (the earlier source wins for the same persona_id). **If omitted, falls back to the environment variable `AGENT_PERSONA_SOURCE`**
- `PERSONA_NOTION_DBS`: List of Notion DBs to read when `PERSONA_SOURCE` includes `NOTION`. Write `notion_db` master key names (a raw DB ID also works)

**Matching**: A match occurs if `persona.org` contains all keys of `agent.ORG` (the one element selected at execution time) with equal values (the agent is a subset of the persona). Example:
- persona: `{company:"書き手サロン", dept:"小説家"}` (Goro Shinazugawa in `Sample_personas.xlsx`)
- agent (selected): `{company:"書き手サロン"}` -> matches all six writers; `{company:"書き手サロン", dept:"小説家"}` -> Goro Shinazugawa and Kaworu Rikudo only

**Sample (`agent_11Sample.json`, Eight and 書き手サロン / the writers' salon)**: a multi-persona sample based on Eight (駒木乃英人, the same person as `agent_10Sample.json`), with six writers — a screenwriter, columnists, novelists and a speechwriter (岡崎ミカ, YON, 不死川吾郎, 六道カヲル, 波原ナナ, 弓長雄介) — registered as personas in `Sample_personas.xlsx`.
- The writers' RAG data is merged into one CSV per kind (`user/common/csv/Sample21_Relations.csv` to `Sample25_Works.csv`: relationship graph, experiences, impressions, posts and summaries of their works), with a `persona` column telling the writers apart. Vector entries use `FILTER` (matching `DEFINE_CODE.USER_NAME` against the `persona` column) and the graph uses `SCOPE_TO_SELF`, so each persona only uses its own rows. A persona's `knowledge` lists only the five `Writers_*` entries, so the writers never use Eight's own knowledge.
- When Eight answers himself (no persona selected), he uses his own knowledge (`Sample01`–`04` and his articles in `Sample10`). His `DEFINE_CODE.USER_NAME` is `駒木乃英人`, so the writers' entries return nothing for him. His articles sit in `KNOWLEDGE` rather than `BOOK`, because `BOOK` is not narrowed per persona.
- These RAG entries are `active: "N"` (not loaded) in `sample_rags.json`. To use them, set `Y` and run Update RAG Data (embedding charges apply). The relationship graph (`user/common/rag/graph/Sample21_Relations/`) ships already built, so it works without loading.
- The default practice (`HABIT.DEFAULT`) is `practice_52PersonaThinking.json`: the persona selector picks up to three writers who fit the question (`MAX_PERSONAS` / `PERSONAS_SELECTED` in `EXECUTION_DEFAULTS`), they answer, and Eight compares and sums up at the end. Eight's `WRITING` habit (outline → article) is left out so that writing requests go to the writers. 「皆の意見を聞いて」 runs `PERSONA_COMPARE`, where every selected writer answers.

**Targets of persona override (against the template)**:
- Overridden: `NAME` / `ACT` / `PERSONALITY` (including `character_text` or `character_file`) / `HABIT` (if not `["ALL"]`, filtered by a name whitelist) / `KNOWLEDGE` (if not `["ALL"]`, filtered by `RAG_NAME`) / `DEFINE_CODE`
- Immutable: `ENGINE` / `SUPPORT_AGENT` / `BOOK` / `SKILL` / `FEEDBACK`

**Parallel execution / memory control**:
- Select multiple personas in the WebUI sidebar -> on send, run in parallel via `ThreadPoolExecutor` (limit `MAX_PARALLEL_PERSONAS`)
- **But if any one of the agent's habits has a persona step (a chain `PERSONAS`), personas only run inside the practice that has it.** If Thinking (or anything else) then picks a practice without a persona step (e.g. `WRITING`), the selected personas are not used and only the agent itself answers. To have the personas answer, point `HABIT.DEFAULT` at a practice with a persona step (`practice_00Default.json`, `practice_52PersonaThinking.json` and so on), and keep habits without one only for what the agent itself should handle
- Each sub_seq run in parallel is automatically assigned `setting.memory_flg="N"`. Answers given by a chain's `PERSONAS` enter the next turn's conversation memory (`get_memory`) **labelled with the speaker's name** (see "Speakers in conversation memory" below). A turn that ran a whole practice without `PERSONAS` in parallel stays out of memory through the turn's `MEMORY_FLG="N"`. The display remains either way
- If the "Include Query" checkbox is ON, the full responses of each persona are embedded at **the head of the user input on the next turn** (no effect on RAG query generation)

**Speakers in conversation memory** (the same for several personas and for a conversation that switches agents):
- Only the answers of whoever is about to speak (rows with the same `agent_file` and `persona_id`) are passed as `assistant`. Everyone else's answers go on the user side, labelled as that person's words and not the speaker's own
- The user's words are the question as typed. Input assembled inside a chain (such as the earlier persona answers) is not treated as the user's words
- The digest is passed as a summary memo that is nobody's words
- When others have spoken, a note on the participants is added to the system prompt, which also tells a first-time speaker so
- Over the limit, whole turns are dropped. A turn that does not fit first loses the other personas' answers, keeping the question, the speaker's own answer and the summary

**Practice integration (chain.PERSONAS)**:

In each CHAIN step of a Practice, you can have **only that step** run in parallel across multiple personas -> merge the results -> proceed to the next step:
```json
"CHAINS": [
  {
    "TYPE": "LLM",
    "PERSONAS": "WEB_UI",            // "WEB_UI" / list of persona_id / "THINKING"
    "PERSONA_MERGE": "include_query", // "summary"/"concat"/"first"/"include_query"/"none"
    "PERSONA_MERGE_LEVEL": "medium", // "light"/"medium"/"heavy" or free text (only used when summary)
    "SETTING": { ... }
  },
  {
    "TYPE": "LLM",
    "SKIP_IF_SINGLE_PERSONA": true,  // dropped when at most one persona answers (end of the chain only)
    "SETTING": {
      "USER_INPUT": ["OUTPUT_1", "\n\n[Additional instruction]\nCompare and evaluate"],
      ...
    }
  }
]
```
- `PERSONAS = "WEB_UI"`: Use the personas selected in the UI / fixed list with `["P0001",...]`
- `PERSONA_MERGE = "include_query"`: Send each persona response into the next step input in the format `[Previous responses of each persona]\n- name: text\n... [Current question] ...`
- Each parallel persona sub_seq has `chain_role="persona"`, `memory_flg="N"`
- The next step references the merged result of the previous step with `OUTPUT_<starting sub_seq>`

**Samples**:
- [`practice_51PersonaCompare.json`](user/common/practice/practice_51PersonaCompare.json): chain[0] runs **WEB_UI-selected personas** in parallel -> chain[1] comparative evaluation. Triggered by the magic word **"Ask everyone's opinion"** (`皆の意見を聞いて`)
- [`practice_52PersonaThinking.json`](user/common/practice/practice_52PersonaThinking.json): chain[0] runs in parallel using personas **auto-selected by Thinking** -> chain[1] comparative evaluation. Triggered by the magic word **"Ask the appropriate person"** (`適任に聞いて`)

**Phase 7: ThinkingMode persona auto-select**:

When `chain.PERSONAS = "THINKING"`, [`agent_65PersonaSelector.json`](user/common/agent/agent_65PersonaSelector.json) is called and **up to N** optimal personas are auto-selected based on the user's question:
- **Candidate pool**: **Only the personas selected** under "Personas:"; someone left out is never picked. With one selected, that persona answers without a selection call; with none, the template agent itself answers. Only an API call that omits `personas` gets everyone in the ORG
- **Trigger condition**: Thinking Mode is ON and `Personas` is in Thinking Targets (`"Personas"` in the agent JSON's `THINKING.TARGETS`). Without it, selection is skipped and every persona picked in the UI answers
- **Upper bound N**: The "Max Personas" input under "Personas:" in the WebUI sidebar. Defaults to the agent's `EXECUTION_DEFAULTS.MAX_PERSONAS` (falling back to the user's `Max Personas` Default, then `MAX_PERSONAS=3` in `setting.yaml`). Not used by `PERSONAS = "WEB_UI"` steps, where every persona picked in the UI runs
- **Everyone answers**: with **Answer with all selected personas** (above "Max Personas") on, PersonaSelector is not called and every persona selected under "Personas:" answers; Max Personas is not used and its input is greyed out. The automatic pick leaves out personas it finds unrelated to the question, so a cap of 7 does not mean all 7 answer — use this when you want every view. Defaults to the agent's `EXECUTION_DEFAULTS.PERSONAS_ALL` (off without it). The API field is `personas_all`
- **Selection logic**: PersonaSelector reads each persona's `purpose` (when to pick it) and `act`, and picks **N personas as a rule** that are strongly related to the question and complement one another. It picks fewer only when fewer than N are related (it does not pad with unrelated personas). With Memory Use ON it also receives the conversation digest, so a follow-up such as "what about that?" is matched to the earlier topic
- **When only one is picked**: the turn answers as that persona (not as the template agent). With nothing to compare, the comparison / summary step (`SKIP_IF_SINGLE_PERSONA`) is dropped; the same goes when none is picked
- **Fallback**: Selection failure / 0 selected -> the first N of the UI multiselect selection (capped, so a failed pick does not have everyone answer when everyone is selected initially)
- **Detail Information**: The selection reasons are recorded in `_THINKING_RESULT.personas_reason`

**How the personas answer (Persona mode)**:

Chosen with **Persona mode** under "Personas:" in the sidebar (default: the agent's `EXECUTION_DEFAULTS.PERSONAS_MODE`, else `INDEPENDENT`). A summary / comparison step reads every remark in all modes.

| Mode | On screen | How it runs | What each persona reads | Answers |
|---|---|---|---|---|
| `INDEPENDENT` | Answer independently | In parallel (`MAX_PARALLEL_PERSONAS` at a time) | The conversation as it stood before the turn | One per persona |
| `SEE_OTHERS` | Answer after reading earlier answers | One by one, in the selected order | That, plus the answers already given in this turn | One per persona |
| `DISCUSSION` | Discuss in turn | In rounds, one by one in the selected order | Every remark of the discussion so far (its own marked "you") and the ground rules | Personas × rounds (capped) |
| `FREE_TALK` | Talk freely (random order) | Each next speaker is drawn at random (those closer to the theme more often) | Same as above | Up to the max remarks (some talk a lot, some not at all) |

`DISCUSSION` / `FREE_TALK` show these settings:

| Setting | For | Default | What it does |
|---|---|---|---|
| **Rounds** (`DISCUSSION_MAX_ROUNDS`) | DISCUSSION | 2 | How many rounds (1-10); everyone speaks once per round. The last round is asked for a conclusion |
| **Max remarks** (`DISCUSSION_MAX_REMARKS`) | FREE_TALK | 6 | Cap on the number of remarks (2-30). The last remark is asked for a conclusion |
| **Token limit** (`DISCUSSION_MAX_TOKENS`) | both | 0 (none) | Cap on the tokens of all remarks together. When reached, the discussion ends before the next speaker (no remark is cut off) |
| **Speaker bias** (`DISCUSSION_SPEAKER_BIAS`) | FREE_TALK | 1.0 | How uneven the speakers are (0-3). 0: everyone about equally; higher: those closest to the theme talk more, and those far from it may not speak at all |
| **Ground rules** (`DISCUSSION_RULES`) | both | Built-in rules | Rules given to every speaker; empty means none. The built-in ones: respond to the previous speaker's point, do not just agree, do not repeat, about 300 characters per remark, argue with points rather than people |

**How `FREE_TALK` picks speakers**: once, at the start, the question is compared by embedding with each persona's `purpose` (else `act`), giving each member's closeness within the group as a z-score. Each next speaker is drawn with weight `exp(bias × z)`. Nobody speaks twice in a row. Someone named in the last remark (their display name appearing in the text) speaks next 60% of the time (shared when several are named); each persona is told it may address someone by name. The odds used for each draw are kept in the remark's `prompt.discussion.odds`. A rough guide (5 personas whose closeness to the theme differs; share of the remarks):

| bias | Closest | 2nd | 3rd | 4th | Farthest |
|---|---|---|---|---|---|
| 0 | 20% | 20% | 20% | 20% | 20% |
| 1 | 40% | 30% | 15% | 10% | almost never |
| 3 | 50% | 45% | rarely | almost never | never |

- The others' remarks go into that answer's final prompt only. They are not part of the stored question, the RAG search or the meta search, so they do not come back as the user's words later. What was read is kept in the history as `prompt.turn_others` (`name#round` in `DISCUSSION`, `name@remark` in `FREE_TALK`) and `prompt.discussion`.
- Each remark is its own row in the history (a persona can appear many times). The summary step gets them numbered, such as "Jose（2巡目）" or "Domon（発言3）".
- In every mode each persona's conversation memory is **as it stood before the turn** (before, a persona that started later in parallel could read the answers of those that finished first).
- A discussion calls the LLM once per remark, so it takes time and money; Token limit keeps it in check. `FREE_TALK` also uses one embedding call at the start.
- In the API: `personas_mode` / `discussion_max_rounds` / `discussion_max_remarks` / `discussion_max_tokens` / `discussion_speaker_bias` / `discussion_rules` on `/run`, and `execution_defaults` plus `persona_modes` (modes, caps, built-in rules) in `chat_options`.

**Support agents**:
- `agent_64PersonaMerge.json`: The integration LLM called when `PERSONA_MERGE="summary"`
- The summary intensity is controlled via the `{summary_level}` placeholder in the "Persona Merge" prompt template
- Called from `DigiM_Tool.dialog_persona_merge()`

**Excel schema** (`personas` sheet, one persona per row):

| Column | Type | Description |
|---|---|---|
| `persona_id` | str | Unique ID |
| `template_agent` | str | Linked template (empty means shared across all templates) |
| `org` | JSON | `{"company":"...", "dept":"..."}` |
| `company` / `dept` / `name` / `act` | str | For display / logging |
| `purpose` | str | What PersonaSelector picks by (when to choose this persona). Same idea as `PURPOSE` on HABIT / BOOK. When empty, the head of `character_text` is passed instead |
| `personality` | JSON | Fully replaces the template's `PERSONALITY` |
| `habits` | str | `ALL` or `DEFAULT,FRIENDLY` |
| `knowledge` | str | `ALL` or `Quote,Memo` |
| `define_code` | JSON | Free schema |
| `character_text` | str | Direct description |
| `character_file` | str | File name under `character/` |
| `character_icon` | str | Image for the answer avatar in the WebUI. A path from the app root or `character/`, or a URL (a files property in Notion) |
| `character_image` | str | Portrait of the persona (same forms). Used for the avatar, cropped square from the top, when `character_icon` is empty |
| `engine` | str | The engine this persona answers with. A name from the template's `ENGINE.LLM` (e.g. `Claude-Opus-5.6`) wins over the engine picked in the WebUI or API; empty or `USER` uses the pick. A name the template lacks, or an engine it has turned off (`ACTIVE: false`), is an error (the turn stops before anyone answers) |
| `skills` | str | SKILL names run only when this persona answers (comma separated). `-Name` takes a skill the turn ran out of this persona's input (see "Statistics search and per-persona SKILLs") |
| `active` | `Y`/`N` | Logical deletion |

**Notion schema** (one page per persona):
- Property names are the Excel column names (case-insensitive). Text, title, select, multi-select, checkbox, number, date, URL, ID, formula and files properties can be read
- Without a `name` property, the title property (e.g. "Name") is used as `name`
- An empty `org` is built from `company` / `dept` (no need to type JSON into a cell)
- `habits` / `knowledge` can be multi-select, or text with `ALL` or comma-separated names
- With `active` as a checkbox, unchecked pages are excluded (without the property, every page is used)
- `personality` / `define_code` take JSON, as in Excel
- `character_icon` / `character_image` can be files properties with the image uploaded (the first file is used). The avatar is shown as a 128px square on answer bubbles, and the thumbnail is made once under `TEMP_FOLDER/icons/`. After replacing one in Notion, read it again with **Update icons** in Agent Maintenance. With neither set, `ICON` in `personality` (the same key as the agent's `PERSONALITY.ICON`) is used, and without that the default avatar
- **The page body becomes the character profile** (when `character_text` and `character_file` are empty). Headings and lists are passed as Markdown-like text
- The DB is read at most once per `PERSONA_NOTION_CACHE_SEC` in `setting.yaml` (default 60 seconds), and a page body is re-read only when the page was edited. When Notion cannot be reached, the last successful read is used
- Share the DB with your Notion integration (the same `NOTION_TOKEN` as the Notion RAG ingestion)

**RDB schema**: See the `digim_agent_personas` section of `docs/SETUP_POSTGRESQL.en.md` for details.

### Practice configuration

A Practice is a JSON file that defines the processing pipeline of an agent. Place it under `user/common/practice/`.

#### Basic structure

```json
{
  "NAME": "Default",
  "CHAIN": [
    {
      "TYPE": "LLM",
      "AGENT_FILE": "USER",
      "OVERWRITE_ITEMS": "USER",
      "ADD_KNOWLEDGE": ["USER"],
      "PROMPT_TEMPLATE": "Normal Template",
      "MEMORY_USE": true
    }
  ]
}
```

| Item | Description |
|------|------|
| `NAME` | Practice name |
| `CHAIN` | List of execution steps (executed in order) |

#### Each step in CHAIN

| Item | Description |
|------|------|
| `TYPE` | Execution type (`LLM` / `IMAGEGEN` / `FUNC`) |
| `SKIP_IF_SINGLE_PERSONA` | With `true`, this step is dropped when at most one persona answers the `PERSONAS` step (for a comparison or summary). Works **only on steps at the end** |
| `AGENT_FILE` | The agent to use (`USER` to use the caller's agent, a file name to specify a different agent) |
| `OVERWRITE_ITEMS` | Override of engine settings (`USER` to inherit user settings, `{}` for no override) |
| `ADD_KNOWLEDGE` | Additional knowledge sources (`["USER"]` to use the user agent's KNOWLEDGE) |
| `PROMPT_TEMPLATE` | Name of the prompt template to use |
| `MEMORY_USE` | Whether to include past conversation history in the context |
| `USER_INPUT` | Fixed value of the input text (used instead of user input when specified) |
| `CONTENTS` | Reference to the previous step's output (`EXPORT_1` for the output of the first step) |
| `SITUATION` | Situation information settings |
| `WEB_SEARCH` / `META_SEARCH` / `RAG_QUERY_GENE` / `INSERT_CITATIONS` | Can be **forced false per chain step**; `true` only takes effect when the parent's value is also true (AND-combined). Other toggles propagate the parent value if left unset in the setting. |

**Toggles auto-inherited by every chain step** (no need to specify in the setting): `MEMORY_USE / MEMORY_SAVE / MEMORY_SIMILARITY / MAGIC_WORD_USE / STREAM_MODE / SAVE_DIGEST / WEB_SEARCH_ENGINE / **CITE_KNOWLEDGE / DIAGRAM_MODE / EMPHASIS_MODE** / PRIVATE_MODE / THINKING_MODE`. The three formatting toggles (**Reference Knowledge / Diagrams / Emphasis**) are now propagated correctly by `DigiMatsuExecute_Practice` (a past bug silently dropped them so the toggles were no-ops inside multi-step chains — fixed).

#### Multi-step example (image generation + critique)

```json
{
  "NAME": "ImageGen",
  "CHAIN": [
    {
      "TYPE": "IMAGEGEN",
      "AGENT_FILE": "USER",
      "PROMPT_TEMPLATE": "Image Gen",
      "MEMORY_USE": true
    },
    {
      "TYPE": "LLM",
      "AGENT_FILE": "agent_24ArtCritic.json",
      "PROMPT_TEMPLATE": "Art Critic",
      "USER_INPUT": "Explain the content in about 300 characters while relating it to the conversation so far.",
      "CONTENTS": "EXPORT_1",
      "MEMORY_USE": true
    }
  ]
}
```

In this example, the first step generates an image, and the second step has a different agent (ArtCritic) critique the image. With `CONTENTS: "EXPORT_1"`, the output of the first step is set as input for the second step.

### Web search configuration

Enabling Web search lets you supplement the input to the LLM with the latest information from the Web. In the WebUI, select `WebSearch` in the BEFORE column of Skills in the chat screen's "Conversation Settings"; the engine is chosen there too.

**The search agent only gathers facts**: web search is there to collect related information objectively, nothing more. Even when the input asks for an opinion or a judgement ("what do you think?"), the engine is told not to answer it but to collect the facts a judgement would need (events, dates, figures, who said what, who announced it). It does not write its own opinions, evaluations, predictions or advice; a view found in an article is attributed to whoever holds it, and sources that disagree are both reported. This instruction is added after `*_SEARCH_SYSTEM_PROMPT` in `setting.yaml` for all six engines (`_OBJECTIVE_INSTRUCTION`, [web_search.py](user/common/tool/web_search.py)). The "conversation so far" in the search text is likewise marked as being there only to resolve terms and references, not to pass on the opinions in it. Thinking is the job of the agent that receives the result.

**How the result is injected, and the rules**: the result is not mixed into the input; it is passed inside a reference block (`[Reference material — Web search result (start)]` or `[SKILL:WebSearch BEGIN]`). After the text comes `Sources (site, date):`, **a list of sources by site name and date**. The numbers match `[1]` and so on in the text; when the text has no numbers the list is unnumbered. URLs are not passed (to save tokens; the reference links at the end of the answer are unchanged). The built-in web search and the `WebSearch` SKILL share the same rules (`WEB_SEARCH_BLOCK_RULES`, [DigiM_Tool.py](DigiM_Tool.py)).

- The material comes from a search run just now and may describe events after the model's training data; not knowing them is no reason to doubt them
- Take what the sources report as the premise and answer the question itself; do not discuss whether a link was opened or could be verified
- Raise doubt only for a concrete reason in the material (sources contradict each other, an implausible figure), once and specifically
- Keep proper nouns, figures and dates accurate; do not copy paragraphs; tone and viewpoint follow the persona
- Opinions and conclusions in the material are not your own; form your own view

**Search text and situation**: the built-in web search, Thinking's preview search and the `WebSearch` BEFORE SKILL all build their search text with the same function (`_build_web_search_text`): what to search for (Thinking's query when it made one), the original question, the conversation so far (with MEMORY_USE), the current situation (situation text and date/time), plus a date anchor ("今日の日付は YYYY年MM月DD日 です"). Engines resolve "yesterday" / "recently" against their own idea of today, so every path carries the situation's date (the real date under No Date). The `WebSearch` SKILL uses the engine selected in the UI unless its ARGS_HINT names one, and reuses Thinking's preview result when the text and engine match instead of searching twice. The text actually sent is visible as `search_text` in the web-search log under Detail Information.

**Broad questions run one overview search plus searches by theme, in parallel**: with Thinking Mode on, Thinking also judges how broad the question is. A pointed question (a date, a latest figure, a definition) still runs one search. A question that needs the whole picture — an evaluation, an overview, a trend, a comparison, a should-we — runs one **overview and recent developments** search plus **searches by theme**, in parallel (at most `WEB_SEARCH_MAX_QUERIES` in total, 4 by default). One search only gathered the best-known areas: asked to evaluate the von der Leyen Commission, it brought back nothing on digital regulation or migration.

- **How the themes are chosen**: Thinking picks one axis to cut by (an evaluation of a person or organisation: their remit; a should-we: each side's grounds; a comparison: the points compared), writes out every candidate in that axis's scope whether well known or not, then groups the candidates into themes of at most three without dropping any. Writing them out before grouping is what keeps the pick from leaning towards the famous areas. The number of themes follows the number of candidates — no theme is made to fill a slot, so a medium-sized question gets 2–3 searches.
- **The overview search**: the candidates come from the model's knowledge, so this search picks up what it does not know. It is asked to put recent developments first.
- **Each theme's search**: it gets the list of items to cover and is told not to drop any, and to keep to `WEB_SEARCH_ASPECT_CHARS` (1,200 by default). An engine that ignores the length is cut at a line break at 1.5 times that.
- **Merging**: each theme goes under a 【】 heading in one result. Numbered citations such as `[1]` are renumbered into the merged source list (a number outside that search's own list is dropped). A failed search leaves its theme out and the turn goes on.
- **Wait and size**: in parallel, the wait is the slowest single search (measured: 20–26 s for four; a single search has a median of 17 s). The result is about 2,500–3,000 characters for one search and about 6,000 for four. Thinking's longer output adds a few seconds to Thinking.
- **Changing the limit**: the WebUI's **Max searches (broad questions)** under Skills, the API's `web_search_max_queries`, the agent's `EXECUTION_DEFAULTS.WEB_SEARCH_MAX_QUERIES` (same precedence as the other fields), then `WEB_SEARCH_MAX_QUERIES` in `setting.yaml`. `1` means always one search, and Thinking is not asked for a plan. With Thinking Mode off it is always one search.
- **The instruction**: `Web Search Plan` in `prompt_templates`, inserted at `{WebSearchPlan}` and `{WebSearchPlanKeys}` in `Thinking Agent` (empty when the limit is 1). A custom Thinking template without those two placeholders keeps one search.
- **Checking it**: how the search was cut (axis, candidates, each search's characters / URLs / time, candidates no theme covered) is shown as **Web search plan** in Detail Information. All three paths (built-in web search, Thinking's preview search, the `WebSearch` skill) use the same plan, and the preview result is still reused.
- **Personas in parallel**: an agent that runs its personas through the chain's `PERSONAS` (The Round, for example) shares one turn's search among them. An agent whose personas are picked in the WebUI and run in parallel still runs Thinking and the search per persona, so the number of searches multiplies by the number of personas.

#### Outbound guardrail (confidential-data filter)

A web-search query is assembled from the user's chat input, so posting it to a third-party search API can carry confidential text out of the system. [DigiM_Guardrail.py](DigiM_Guardrail.py) intercepts it **at that egress point**.

**Scope is the web-search send only** - the main LLM call and RAG retrieval are untouched. Detection is **regex + Luhn only** (no LLM), so it runs offline and never ships the inspected text anywhere to make its decision.

| MODE | Behaviour |
|------|-----------|
| `mask` (default) | Replace matches with `[REDACTED:<rule>]` and continue searching |
| `block` | Skip the external API entirely and return what was detected |
| `off` | Disabled |

**Config**: `user/common/mst/web_search_guard.json` (falls back to `sample_web_search_guard.json`, then to the built-in defaults). List project or client names under `KEYWORDS` to have those literals redacted too.

**Built-in rules**: provider API keys (OpenAI / Anthropic / GitHub / AWS / Google / Slack), JWTs, private-key blocks, Bearer tokens, `key: value` credentials, email addresses, JP mobile/landline numbers, and credit-card numbers (**Luhn-validated**, so a plain 16-digit identifier is not a false positive). The 12-digit My Number rule is **off by default** because it over-matches; enable it in the config when needed.

**Applied at**: the head of all six engine functions (Perplexity / OpenAI / AzureOpenAI / Bedrock / Google / Claude). Each engine is also registered as its own callable tool, so the guard is wired **per engine** rather than only in the dispatcher. The `[guardrail]` log records **rule names and hit counts only** - never the matched values.

#### Supported engines

| Engine | API key | Features |
|---------|---------|------|
| **Perplexity** | `PERPLEXITY_API_KEY` | A model specialized for Web search. Responses include source URLs |
| **OpenAI** | `OPENAI_API_KEY` | Searches via GPT's `web_search_preview` tool. High accuracy |
| **Bedrock** | `AWS_BEARER_TOKEN_BEDROCK` | Amazon Bedrock's `web_search` server-side tool. Searches Amazon's own web index and returns sources as `url_citation` annotations. **bedrock-mantle only** (unavailable on `bedrock-runtime`), GPT-5.4 or later, in the supported Regions |
| **Google** | `GEMINI_API_KEY` | Gemini's Google Search Grounding. Google search based |
| **Claude** | `ANTHROPIC_API_KEY` | Anthropic's `web_search_20260209` server-side tool. Dynamic Filtering returns results efficiently |

#### setting.yaml settings

Set the default engine and parameters of each engine in `setting.yaml`.

```yaml
# Default search engine (Perplexity / OpenAI / AzureOpenAI / Bedrock / Google / Claude)
WEB_SEARCH_DEFAULT: "OpenAI"

# Searches a broad question may use (one overview + themes; 1 = always one, 6 at most), and the length each keeps to
WEB_SEARCH_MAX_QUERIES: 4
WEB_SEARCH_ASPECT_CHARS: 1200

# Perplexity
PERPLEXITY_URL: "https://api.perplexity.ai/chat/completions"
PERPLEXITY_MODEL: "sonar"
PERPLEXITY_SYSTEM_PROMPT: "Be precise and concise."
PERPLEXITY_USER_PROMPT: "Based on the following input, provide related information."
PERPLEXITY_MAX_TOKENS: 2000
PERPLEXITY_REASONING_EFFORT: "medium"

# OpenAI Web Search
OPENAI_SEARCH_MODEL: "gpt-5-mini"
OPENAI_SEARCH_SYSTEM_PROMPT: "Be precise and concise."
OPENAI_SEARCH_USER_PROMPT: "Based on the following input, provide related information."

# Amazon Bedrock Web Search (bedrock-mantle only / GPT-5.4 or later)
BEDROCK_SEARCH_MODEL: "openai.gpt-5.6-terra"
BEDROCK_SEARCH_SYSTEM_PROMPT: "Be precise and concise."
BEDROCK_SEARCH_USER_PROMPT: "Based on the following input, provide related information."
BEDROCK_SEARCH_CONTEXT_SIZE: "medium"   # low(5) / medium(11) / high(25) observations
# false = Amazon's web index + cache only (stays inside the AWS boundary)
# true  = also fetches live pages; needs the IAM action bedrock-websearch:ExternalWebAccess
BEDROCK_SEARCH_EXTERNAL_WEB_ACCESS: false
BEDROCK_SEARCH_ALLOWED_DOMAINS: []      # optional; up to 100 domains (subdomains included)

# Google Grounding Search
GOOGLE_SEARCH_MODEL: "gemini-3.5-flash"
GOOGLE_SEARCH_USER_PROMPT: "Based on the following input, provide related information."

# Claude Web Search (web_search_20260209)
CLAUDE_SEARCH_MODEL: "claude-sonnet-4-6"
CLAUDE_SEARCH_SYSTEM_PROMPT: "Be precise and concise."
CLAUDE_SEARCH_USER_PROMPT: "Based on the following input, provide related information."
CLAUDE_SEARCH_MAX_TOKENS: 4096
```

#### system.env settings

Set the API key for the engine you use.

```env
PERPLEXITY_API_KEY=Perplexity API key
OPENAI_API_KEY=OpenAI API key (shared with LLM)
GEMINI_API_KEY=Google Gemini API key (shared with LLM)
ANTHROPIC_API_KEY=Anthropic API key (shared with LLM)
```

### Tool Plugin System (SKILL / Tool / Slash Command)

All non-LLM agent capabilities (history operations, web search, analysis, etc.) flow through an **engine-agnostic tool registry**. The same tools work on GPT / Gemini / Claude / Grok with no vendor-specific changes.

#### Architecture overview

```
┌────────────────────────────────────────────────────────────────┐
│  user/common/tool/<name>.py  ← drop a .py file to add a tool       │
│      └─ dmtr.register_tool("name", description, schema, func)      │
│                              │                                  │
│                              ▼                                  │
│  DigiM_ToolRegistry.TOOL_REGISTRY ← name → {func, schema, ...}     │
│                              │                                  │
│       ┌──────────────────────┼──────────────────────┐           │
│       ▼                      ▼                      ▼           │
│  call_function_by_name   pick_tools()           __getattr__     │
│   (Practice TOOL chains)  (Thinking/SKILL)    (dmt.X back-compat)│
└────────────────────────────────────────────────────────────────┘
```

- **`DigiM_ToolRegistry.py`** — Single source of truth: `{name: {description, schema, func}}`.
- **`user/common/tool/`** — Streamlit auto-loads every `*.py` on startup (filenames starting with `_` are skipped, useful for private helpers). Each plugin self-registers by calling `dmtr.register_tool(...)` at module level.
- **`DigiM_Tool.call_function_by_name(svc, usr, name, ...)`** — Single dispatch point. Practice `TYPE:TOOL` chains, the fixed pipeline in `DigiM_Execute`, the WebUI slash command, and TOOL_PICK chains all go through here.
- **`DigiM_Tool.pick_tools(agent, query, allowed=...)`** — Engine-agnostic tool picker. `render_tools_for_prompt` advertises the tools as a JSON-Schema block in the system prompt; the LLM replies with `{"tool_calls":[{"name":..., "args":...}]}` which `parse_tool_calls` decodes. **No vendor-specific `tools=[]` parameter is used, so the exact same code works on Claude / Gemini / GPT / Grok.**
- **`__getattr__` shim** — PEP 562 fallback at the bottom of `DigiM_Tool`. Resolution order: registry → plugin module namespaces. Legacy callers like `dmt.fixed_message(...)` keep working after their functions move into plugin files.

#### Bundled tools (34 — all plugins)

| Category | Plugin file | Tools |
|---|---|---|
| History control | `history.py` | `fixed_message`, `forget_history`, `remember_history` |
| Dialog / summary | `dialog.py` | `dialog_digest`, `gene_session_name`, `dialog_persona_merge` |
| Thinking | `thinking.py` | `thinking_agent`, `RAG_query_generator`, `page_index_search` |
| Analysis | `analysis.py` | `extract_date`, `management_analysis`, `compare_texts` |
| Persona | `persona.py` | `select_personas` |
| Image critique | `art_critic.py` | `art_critics` |
| Web search | `web_search.py` | `WebSearch` (dispatcher), `WebSearch_PerplexityAI`, `WebSearch_OpenAI`, `WebSearch_AzureOpenAI`, `WebSearch_Bedrock`, `WebSearch_Google`, `WebSearch_Claude` |
| Expression refining | `refine_expression.py` | `refine_expression` |
| Knowledge Utility | `knowledge_interpret.py` | `knowledge_utility_interpret` |
| Citation injection | `citation_inject.py` | `inject_citations` |
| Utility | `current_time.py` | `current_time` |
| Persona skills | `persona_skills.py` | `analyze_attachment`, `mood_score`, `recall_similar_experience`, `self_critique`, `slide_deck_prompt`, `translate_response` |
| Evaluation / extraction | `analysis.py` | `meta_extract`, `critique_batch_results`, `eval_answer_vs_groundtruth` |

**Plugins that register nothing** — where work and prompt text live when there is no function to dispatch by name:

| File | Contents | Read as |
|---|---|---|
| `output_format.py` | The wording `diagram_mode` / `emphasis_mode` add to the main prompt, read from the `Diagram` / `Emphasis` entries of `prompt_templates` (falling back to the built-in text when absent) | `dmt.format_instruction("diagram" / "emphasis")` |
| `cite_knowledge.py` | The Reference Knowledge pipeline (build the manifest, decide which chunks were used, render the section) | `dmt.build_manifest()` / `detect_used_chunks()` / `refresh_chunk_util()` / `build_util_fallback_entries()` / `build_knowledge_section()` |

Neither calls `register_tool()`. `DigiM_Tool.__getattr__` resolves plugin module namespaces, so they are reachable as `dmt.<name>`.

> **`DigiM_Execute.py` holds no individual tool content.** Both the work and the prompt text live in `DigiM_Tool.py` or under `user/common/tool/`; what stays in the executor is *when* to call something — phase, order, dedup, status messages.
> Recently relocated: the SKILL embedding contract (`wrap_skill_context` / `wrap_skill_prompt` / `strip_skill_wraps` / `render_skill_header` → `DigiM_Tool.py`), web-search text composition (`build_web_search_text` → `web_search.py`), the Reference Info block (`build_plain_references_block` / `sanitize_reference_snippet` → `citation_inject.py`), the diagram / emphasis instructions (→ `output_format.py`) and the whole Reference Knowledge decision path (→ `cite_knowledge.py`).

#### Adding a new tool

```python
# user/common/tool/my_skill.py
import DigiM_ToolRegistry as dmtr

def my_skill(service_info, user_info, session_id, session_name, agent_file,
             input, import_contents=[], add_info={}):
    # ...do work...
    return service_info, user_info, "result text", []

dmtr.register_tool(
    "my_skill",
    description="Used by the LLM (Thinking-mode pick) and the user (/my_skill) to decide when to call it",
    schema={"type":"object","properties":{"input":{"type":"string"}},"required":["input"]},
    func=my_skill,
)
```

Drop the file and restart Streamlit — the tool is available immediately.

**Standard vs. site-local plugins**

| Location | Purpose | Git tracking |
|---|---|---|
| `user/common/tool/*.py` | Standard plugins shipped with the repo (the 10 listed in this README) | **tracked** |
| `user/common/tool/local/*.py` | Site-local / user-authored plugins | **excluded by `.gitignore`** (will never be accidentally pushed) |

The loader scans both locations, with `local/` loaded **after** the standard
plugins. So:

- New custom tools go in `user/common/tool/local/<name>.py` — automatically excluded from pushes
- To **locally override** a standard tool, drop a same-named file under `local/` and call `register_tool(...)` with the same name — the registry treats re-registration as an update, and `local/` wins by load order

`.gitignore` rule:

```
user/common/tool/local/*          # exclude everything under local/
!user/common/tool/local/.gitkeep  # …except the .gitkeep so the directory stays
```

##### Scheduled execution and delivery (`kind: "agent_run"`)

Scheduler → **Add New Job** → Kind `agent_run` covers both recurring agent runs and message delivery as one kind.

| Setting | Options |
|---|---|
| **Agent File / Engine** | Which agent runs, on which LLM. Engine is **picked from that agent's active `ENGINE.LLM` entries** (`(agent default: …)` keeps its default) |
| **Deliver to** | `new` (create N fresh sessions — **the agent actually runs and that turn is the conversation**) / `active_all` (every active session, optionally filtered by agent / user_id) / `selected` (explicit list) |
| **Owner** (`new` only) | **Whose session list** the new conversations appear in. Empty = the job owner. `service_id` is filled with what the WebUI filters on (`WEB_DEFAULT_SERVICE.SERVICE_ID`, default `Streamlit`) |
| **Message** | `generated` (hand the prompt to the agent) / `fixed` (no LLM call; the text is posted verbatim) |
| **Compose separately for each target session** | For `generated` into existing sessions. On = one call per session |
| **Keep in conversation memory** | When delivering into existing sessions. Off means the message **still renders in the chat but is not recalled** by later turns (`SETTING.MEMORY_FLG="N"`) |
| **Send to the service's front end via API** | On: also send the message written to the history to the session's service front end. Choose **Response only** / **Input and response**, and the service in **Deliver through** (below) |
| **Execution flags** | MEMORY_USE / MEMORY_SAVE / RAG_QUERY_GENE / META_SEARCH / THINKING_MODE / PRIVATE_MODE, etc. What **MEMORY_SAVE** means when delivering into existing sessions is below |

**Targets are a filter, not a stored group.** Sessions created after the job was registered are picked up automatically when they match, so there is no group CRUD to maintain. The form shows the live match count.

> **Delivering into an existing session never changes its Chat Name, User or Service.** Per-session generation runs the agent inside the target conversation so it can read that context, but the session keeps its original name and identity — the WebUI session list matches on `service_id` + `user_id`, so rewriting either hides the session from its owner.

> **Existing-session delivery and MEMORY_SAVE**: with `generated` and **MEMORY_SAVE on**, the agent runs inside each target session and **that turn is saved as an ordinary conversation turn** (prompt = the job's input; Detail Information / Analytics Results / web search and Thinking records all available; the seq's `SETTING.PUSH` carries the job). With it **off**, the text is composed in a throwaway session and only the text is posted as a `type: "PUSH"` turn (no execution details are kept).

> **Date (situation)**: scheduled runs pass **the current date/time in the job's timezone** as the situation, the same as the WebUI's Real Date (no date when the agent's `EXECUTION_DEFAULTS.TIME_MODE` is `No Date`). The main agent's situation, the date anchor on web-search queries, and Thinking / meta-search date reasoning all use it.

> **Cost guard**: per-session generation, and delivery into existing sessions with MEMORY_SAVE on, cost one LLM call per target. Above **20 sessions** the run is refused (tune with `max_generated_sessions`). Shared generation always composes exactly once; `fixed` never calls the LLM.

Each run records `last_push` on the job (`targets` / `delivered[]` / `failed[]`), shown in the job list. One failing session does not abort the rest. With MEMORY_SAVE off, messages delivered into existing sessions land as ordinary `type: "PUSH"` turns.

> The former `kind: "agent_push"` has been folded into `agent_run`. Existing jobs keep running and are normalized to `agent_run` on save.

#### Delivery to the service front end (`services` master)

A job's delivery only writes to the conversation history, so users outside the WebUI (LINE / Teams / Slack / an app built on Azure Bot Service) never see it. With **Send to the service's front end via API** on, the job also POSTs the same message to **the front end of the target session's service** after writing the history.

- The recipient is the target session's final conversation partner (`service_id` / `user_id` in `status.yaml`). `service_id` is what the API caller sends as `service_info.SERVICE_ID`.
- DigiM does not call the LINE or Teams APIs itself. Channel tokens, formats and rate limits belong to the front end; DigiM sends one JSON shape.
- Choose what to send: **Response only**, or **Input and response** (the input the job gave the agent and its answer; a fixed-text job has no input).
- Sessions whose service has no active endpoint in the `services` master are only written to the history (counted as `no endpoint`).

Per-service settings live in `user/common/mst/services.json` (sample `sample_services.json`, keyed by `SERVICE_ID`).

```json
{
    "LINE": {
        "NAME": "LINE (e.g. Azure Bot Service)",
        "ACTIVE": true,
        "PUSH": {
            "URL": "https://bot.example.com/digim/push",
            "TOKEN_ENV": "PUSH_TOKEN_LINE",
            "BATCH_SIZE": 20,
            "INTERVAL_SEC": 1,
            "TIMEOUT_SEC": 15
        }
    }
}
```

| Field | Meaning |
|---|---|
| `URL` | Where to send (the front end's receiver). Empty sends nothing |
| `TOKEN_ENV` | A `system.env` key; its value is sent as `Authorization: Bearer` (the token itself never goes in the master) |
| `BATCH_SIZE` | Sessions per request (default 20) |
| `INTERVAL_SEC` | Seconds between requests to the same service (default 1) |
| `TIMEOUT_SEC` | Seconds to wait for one request (default 15) |

What the front end receives (header `X-DigiM-Event: push`):

```json
{
  "event": "push", "service_id": "LINE", "job_id": "job_...", "job_name": "Morning greeting",
  "content": "response", "sent_at": "2026-11-16 08:00:00",
  "batch": {"no": 1, "of": 3, "size": 20},
  "messages": [
    {"session_id": "...", "session_name": "...", "user_id": "U1234...", "seq": "12",
     "agent_file": "...", "response": "answer", "response_display": "answer + reference sections ...",
     "input": "(only with Input and response)"}
  ]
}
```

- A `2xx` marks every session of that request as sent. If some users could not be reached, return `{"failed": ["<session_id>", ...]}` (or `[{"session_id": "...", "error": "..."}]`) and only those count as failed. A non-`2xx` or a timeout fails the whole request.
- Results go to the job's `last_push.api` (`sent` / `failed` / `no_endpoint` / `batches`) and show in the job list. The job errors only when every message that had an endpoint failed (the history write already succeeded, so a partial failure does not stop it).
- With `MST_STORE_METHOD=PostgreSQL`, run `python3 DigiM_MstStore.py import services` once after creating `services.json`.
- **Deliver through** (`api_delivery.service_id`) sends every message to that service's endpoint. A session's `service_id` is overwritten by the channel that ran its last turn, so a conversation used from both LINE and the WebUI would otherwise go to the WebUI (no endpoint).
- [`demo/push_receiver/line_receiver.py`](demo/push_receiver/README.md) is a sample receiver that pushes what it gets to LINE through the Messaging API (with steps to try it on your own LINE).

#### Running a SKILL explicitly from the WebUI (slash command)

Typing `/<skill_name> <input>` in the chat box executes the tool directly. **The execution is persisted to the session as a normal user/assistant turn**, so the digest pipeline, next-turn memory, and Detail Information all see it (**session continuity is preserved**).

| Input | Behavior |
|---|---|
| `/skills` or `/help` | Show the list of skills available on this agent |
| `/<skill_name> <text>` | Run the skill if it's in SKILL.TOOL_LIST; otherwise show an error |
| `/<unknown_skill>` | Show "Skill is not registered" in chat |
| Plain text | Existing LLM flow (unchanged) |

Sample agent: `agent_10Sample.json` registers `recall_similar_experience / analyze_attachment / mood_score / self_critique / translate_response / slide_deck_prompt` and more under `SKILL`, so you can list them with `/skills` or call one directly (e.g. `/mood_score`) to try it.

#### Calling tools from a Practice chain

Two chain TYPEs are available:

| TYPE | Behavior |
|---|---|
| `TOOL` | Run the tool named by `setting.FUNC_NAME` (existing — for Practice authors that hard-wire the tool) |
| `TOOL_PICK` | Engine-agnostic: send the agent's `SKILL.TOOL_LIST` to the agent's LLM, let it pick, then run the picked tool. No vendor function-calling required. |

```json
{
  "TYPE": "TOOL_PICK",
  "SETTING": {
    "AGENT_FILE": "USER",
    "USER_INPUT": "USER",
    "TOOL_LIST": ["WebSearch", "extract_date"]
  }
}
```

#### Fixed pipeline tools called from DigiM_Execute (formerly direct `dmt.X` calls)

The 7 pipeline calls `RAG_query_generator` / `extract_date` / `thinking_agent` / `dialog_digest` / `WebSearch` / `dialog_persona_merge` / `select_personas` **now all go through `call_function_by_name`**. This collapses logging and error capture into one place: failures (e.g. a `SUPPORT_AGENT` pointing at a non-existent agent file) are now captured with full tracebacks in `user/_bg_errors.log` and the per-session `user/<session>/errors.log`.

### Citation injection

After the main LLM generates its response, a lightweight LLM runs an **additional pass** that extracts citation sources from web URLs and BOOK chunks, inserts `[N]` markers at the end of relevant sentences, and appends a `## References` section. **Body wording is not rewritten.**

**Prompt-side enforcement**: The `Citation Injector` prompt ends with an explicit rule that whenever References would be 0, the tool must return the body verbatim — **no explanation, no apology, no meta commentary**. In addition, the Execute side keeps the original body whenever the LLM output contains neither `[N]` markers nor `## References` (see [DigiM_Execute.py `citation_inject` block](DigiM_Execute.py) — length + marker check). Even if the LLM ignores the prompt and returns "no correspondence found", the real answer is preserved.

#### Pipeline

```
[User input] → WebSearch → Main LLM (response generation) ──┐
                                                            │ If 1+ Web URL or
                                                            │ BOOK chunk was used
                                                            ▼
                          Citation Injector (Claude-Haiku-4.5 etc.)
                                                            │ Inserts [N] at end-of-sentence
                                                            │ Appends ## References block
                                                            ▼
                          Overwrites response.text in chat_memory.json
                                                            ▼
                          Visible in chat / digest pipeline / next-turn memory
```

#### Reference Knowledge / Diagrams (sidebar output options)

Two Chat-sidebar checkboxes control what gets appended to the answer.

| Checkbox | execution key | Behaviour |
|---|---|---|
| **Reference Knowledge** | `CITE_KNOWLEDGE` | Appends a `## 参照した知識` section listing the **KNOWLEDGE** chunks the turn actually used - a **separate section** from `## References` (web/BOOK). BOOK entries are skipped since they already appear under References |
| **Diagrams** | `DIAGRAM_MODE` | Appends an instruction to the main prompt asking for **Markdown tables** and **Mermaid diagrams** (```mermaid fences) where they clarify the explanation |
| **Emphasis** | `EMPHASIS_MODE` | Appends an instruction asking for **bold** on the points that carry the answer, with headings and bullets once the answer runs long |

**Reference Knowledge**: unlike `## References` (an extra LLM pass), this section is built **deterministically in code** from the retrieval log (`knowledge_selected`). It is therefore unaffected by citation-injector failures and still fires on turns with nothing citable. Handles both Vector chunks (dicts) and PageIndex / Graph LOG_TEMPLATE strings, de-duplicated by `(rag_name, title)`, capped at 20 entries. A Graph row shows `subject-relation→object` from `text_short` (e.g. `マツモト-好む→ポケモン`) in place of a title, since its log `ID` is two internal node ids (`ent_…->ent_…`).

**Where it is stored**: the Reference Knowledge and Reference Info sections are not written into the answer (`response.text`). They are saved in `response.ref_sections` and joined under the answer when displayed, the same way APPEND skills are. Mixed into the answer, memory, digests, analytics and the Performance Explorer would count the source lists as the agent's words. Turns saved before this carry the sections at the end of the text, and readers cut them off (`dmu.answer_body()`). In the analytics mirror the answer goes to `response_text` and the sections to `response_refs`.

**Emphasis**: marks the load-bearing wording — conclusions, figures, proper nouns — with `**bold**`, and structures longer answers with headings (##/###) and bullets. **Emphasis only reads as emphasis while it stays rare, so the instruction caps it at one or two spots per paragraph** rather than simply asking for more of it. Formatting only: the persona voice (PERSONALITY / CHARACTER) is untouched. Combines with Diagrams — both instructions are concatenated at the prompt tail.

**Diagrams**: Mermaid blocks are split out of the body by [`render_response_markdown`](WebDigiMatsuAgent.py) and rendered inside an iframe (tables pass through as plain Markdown). The Mermaid runtime is **inlined from `static/mermaid.min.js` when that file exists**, falling back to the CDN otherwise - **place `static/mermaid.min.js` for closed networks** (without it and offline, the diagram source is shown verbatim). Responses with no ```mermaid fence go straight to `st.markdown`, so existing rendering is untouched.

#### What is and isn't cited

| Kind | Meaning | Cited? |
|------|---------|----|
| **KNOWLEDGE** | The agent's **internalised intellectual essence** | Not cited |
| **BOOK (Vector search)** | **Reference information** with explicit attribution | Yes ✓ |
| **BOOK (PageIndex)** | **Reference information** with explicit attribution | Yes ✓ (LOG_TEMPLATE strings are parsed via regex) |
| **Web search** | **Reference information** with explicit attribution | Yes ✓ |

BOOK is distinguished from KNOWLEDGE by filtering on `agent.agent["BOOK"]` `RAG_NAME`s.

#### Default and control knobs

- **Default ON**: `_parse_execution_settings.insert_citations` defaults to `True`. There is no WebUI toggle — the injector fires automatically whenever there is at least one citation source (a Web URL or a BOOK chunk).
- **Explicit OFF** (API etc.): pass `execution["INSERT_CITATIONS"] = false` to disable.
- **Per-chain override in Practice**: `CHAINS[i].SETTING.INSERT_CITATIONS = false` disables the injector for one chain step only (e.g. multi-step Practice where the first chain should keep its own "参照した知識" section intact and only the last chain adds `## References` for the web sources). Unset = inherits parent ([DigiM_Execute.py:1500](DigiM_Execute.py)).
- **Engine override**: `SUPPORT_AGENT.CITATION_INJECT` selects the agent_file. Default is `agent_63CitationInject.json` (default engine GPT-5.6-Luna).

#### Graceful fallback

| Failure mode | Behaviour |
|---|---|
| 0 citation candidates | Skip (body unchanged) |
| Support agent load failure | Tool-internal fallback → body + auto-generated `## References` |
| LLM call exception | Same → body + auto-generated `## References` |
| LLM output extremely short vs. original | Same → body unchanged |
| LLM output contains neither `[N]` markers nor `## References` (apology/meta only) | Execute side rejects the output and keeps the original body (`[citation_inject] kept original (no markers or length)` logged) |
| Unexpected exception on the Execute side | Body unchanged; traceback recorded in `_bg_errors.log` / `<session>/errors.log` |

#### Output example

```markdown
... The new generator is released under Apache 2.0[1]. The core
technology is based on a 2024 paper[2]. It has also been noted that the
people who keep things running rarely get named[3], so ...

## References
[1] (web) https://example.com/news/release - Press release
[2] (web) https://arxiv.org/abs/2401.xxxxx - Original paper
[3] (book: Articles) "Nameless workers" — blog "Minami-hankyu no Kazamuki" ...
```

#### Diagnostic logs

The injector logs the following on every run — useful when citations don't appear:

```
[citation_inject] starting: web=2, book=1, book_rag_names=['Articles'],
                  book_titles=['"Nameless workers"'], agent_file='…CitationInject.json', body_len=842
[citation_inject] applied: new body_len=950, contains '[1]': True, contains '## References': True
```

- Empty `book_rag_names` → the agent has no `BOOK` config at all
- Has candidates but `book=0` → BOOK declared but chunks not retrieved (missing data / PageIndex `_index.json` absent / `page_index_search` returned 0 results)
- `book>0` but body has no `[N]` → LLM didn't follow instructions (switch to a smaller / different model)

### Auto URL fetching (as attachments)

When a `http(s)://...` link is included in the user input, `DigiM_UrlFetch` automatically fetches the page body and adds it as an attachment to the LLM's input.

- **Subpage crawling**: Toggled by the "Include URL Subpages" checkbox above the chat input field (default OFF). When ON, links within the same domain are also fetched.
- **Safety controls**: Access to private IPs / loopback / link-local is forbidden, with a size limit (`MAX_BYTES`) and rejection of dangerous extensions (`.exe`/`.dll`, etc.).

You can adjust the behavior via `URL_FETCH` in `setting.yaml`:

| Item | Description |
|------|------|
| `TIMEOUT` | HTTP timeout seconds |
| `MAX_BYTES` | Max bytes fetched per page |
| `MAX_SUBPAGES` / `MAX_DEPTH` | Upper limits for subpage crawling |
| `USER_AGENT` | UA string used in the request |
| `ALLOWED_DOMAINS` | When non-empty, switches to whitelist mode (only the listed domains are allowed) |
| `BLOCKED_DOMAINS` | Domains to reject (subdomains are recursively rejected too) |
| `BLOCKLIST_FILE` | Path to an external block list in hosts format or one domain per line (StevenBlack/hosts, UT1 blacklists, Hagezi DNS blocklists, etc.) |
| `BLOCKED_EXTENSIONS` | List of extensions to reject for fetching |

### User Memory (Hierarchical User Understanding)

A mechanism that accumulates a user's characteristics, interests, and values across sessions and automatically injects them as context into subsequent chats. It has a 3-layer structure, each with different granularity / lifespan.

| Layer | Unit | Content | Generation timing |
|----|------|------|---------------|
| **History** (`session_digest`) | 1 session = 1 record | Topic / excerpt of statements / axis tags (interest, values, constraints, tone) / Plutchik emotion list / confidence | At session end or manually |
| **Nowaday** (`period_profile`) | Period (YYYY-MM or rolling_<N>d or since_<date> or all). **Snapshot is appended (history) on every generation** | Continuing topics / new interests / waning topics / change in attitude / **Plutchik 8 basic emotions (intensity)** / **secondary emotions currently in effect** / summary paragraph | Monthly batch or manual (snapshotted each time) |
| **Persona** (`persona_profile`) | 1 user = 1 record | Role / expertise / interests / values / constraints / tone / topics to avoid (each with confidence and status) / **Big5 (5-trait scores + confidence + status)** | Diff-merged when Nowaday is updated |

#### Injection flow

`DigiM_UserMemoryBuilder.build_context_text()` synthesizes the "Information about the dialogue partner" text, which `DigiM_Execute.py` inserts at the head of the prompt **right before the Knowledge context**.

The synthesized User Memory text is **also included as input to RAG search query generation (`RAG_QUERY_GENERATOR`)** in addition to the main response prompt. When User Memory is enabled, RAG search queries are generated taking the persona profile, recent trends, and emotions into account (when disabled, behavior is unchanged). It is applied in both WebUI and API execution paths. In API execution, since `USER_MEMORY_LAYERS` is not specified explicitly, `Allowed["User Memory Layers"]` in `users.json` (or `USER_MEMORY_DEFAULT_LAYERS` if absent) is applied.

Injected structure (the actual prompt text is in Japanese since the system targets a Japanese-language LLM; an English-localized rendering is shown below for clarity):

```
# About the dialogue partner
Use the following as a reference for tone, interests, and topics to avoid in your response.

## Profile             <- Persona (approved + pending. pending is suffixed with "(tentative)". only deleted is excluded)
- Role: ...
- Expertise: ...
- Interests: machine learning, probabilistic programming (tentative) ...
- Values: ...
- Constraints: ...
- Tone / explanation preference: ...
- Topics to avoid: ...
- Big5: openness=0.85, extraversion=0.45 (tentative), ...   <- pending traits suffixed with "(tentative)"
(summary_text up to 1500 chars)

## Recent trends (period) <- Nowaday
(Summary paragraph + continuing / new / declining / shifts)
- Basic emotions: anticipation(0.7), joy(0.6), trust(0.5)   <- only basic emotions with intensity >= 0.2, in descending order
- Secondary emotions: optimism, love                         <- secondary emotions that occurred during the period

## Recent sessions      <- History (tag x time hybrid search)
- [YYYY-MM-DD][topic] excerpt (emotions: joy, optimism)  <- Plutchik emotions per session
...
```

**Emotion model (Plutchik's wheel of emotions):**

- **8 basic emotions**: `joy` / `trust` / `fear` / `surprise` / `sadness` / `disgust` / `anger` / `anticipation`
- **Secondary emotions (dyads)**: `love` (joy+trust) / `submission` (trust+fear) / `awe` (fear+surprise) / `disapproval` (surprise+sadness) / `remorse` (sadness+disgust) / `contempt` (disgust+anger) / `aggressiveness` (anger+anticipation) / `optimism` (anticipation+joy)

History.emotions is a list per session (max 4, English keys), Nowaday.basic_emotions is a fixed-8-key dict (intensity 0-1), and Nowaday.secondary_emotions is a list of currently occurring secondary emotions. History search detects emotion words (Japanese keywords) contained in the query text and adds them to the match score.

**Big5 (Persona):** The 5 traits of the Big Five (Five Factor Model) — `openness` / `conscientiousness` / `extraversion` / `agreeableness` / `neuroticism` — are retained inside the Persona. Each trait is structured as `{score: 0..1, confidence: 0..1, status: pending|approved|deleted}` and follows the same pending -> approved auto-promotion rule (`confidence >= USER_MEMORY_AUTO_APPROVE_THRESHOLD`) as list items. **Both approved and pending** are included in the context (pending is suffixed with "(暫定)" — meaning "tentative" — to indicate low confidence; only `deleted` is excluded).

In IMAGEGEN (image generation) execution steps, User Memory injection is skipped so as not to crowd out the 3000-character prompt limit.

#### Emotion/Big5 backfill for existing records

To backfill emotion/Big5 into existing records created before the schema extension, use the CLI of `DigiM_GeneUserMemory.py`. Only fields missing from each record's compressed output (topic/excerpt/summary/list) are inferred by the LLM, and records that already have values are skipped. With the Notion backend, missing properties are automatically added.

```bash
python3 DigiM_GeneUserMemory.py --backfill                        # All layers, all records (only missing fields)
python3 DigiM_GeneUserMemory.py --backfill --layer history        # Limit to a specific layer
python3 DigiM_GeneUserMemory.py --backfill --user USER0001        # Limit by user_id
python3 DigiM_GeneUserMemory.py --backfill --dry-run              # Run the LLM only, do not save
python3 DigiM_GeneUserMemory.py --backfill --no-schema            # Skip auto-adding Notion properties
```

#### Storage destinations (backends)

You can choose independently per layer from **Excel / Notion / RDB**. Specified in `system.env`:

```env
USER_MEMORY_HISTORY_BACKEND="EXCEL"   # EXCEL/NOTION/RDB
USER_MEMORY_NOWADAY_BACKEND="EXCEL"
USER_MEMORY_PERSONA_BACKEND="EXCEL"
```

- **EXCEL**: Saved to `user/common/user_memory/<layer>.xlsx`
- **NOTION**: Saved to the Notion DB specified by the `DigiM_UserMemory_History` / `_Nowaday` / `_Persona` keys of the JSON specified in `NOTION_MST_FILE`
- **RDB**: Saved to the PostgreSQL `digim_user_memory_<layer>` table (the table is auto-created on first access)

#### On/Off 2-layer hierarchy

The priority is **User > System default**.

| Hierarchy | Storage | Content |
|------|--------|------|
| System default | `USER_MEMORY_DEFAULT_LAYERS` in `system.env` | Initial value for all users (e.g., `"persona,nowaday,history"`) |
| User master | `Allowed["User Memory Layers"]` in `users.json` | List of layers enabled for this user |

Whether a user can change their own `layers` is controlled by `Allowed["User Memory"]` (true/false) in `users.json`. Only when `true`, a **User Memory** expander appears directly below BOOK on the main screen, where layers can be freely edited and saved (the save destination is the same `Allowed["User Memory Layers"]`). Users with `false` or unset see no UI; if they have `User Memory Layers`, that setting applies; otherwise the system default applies. Checkbox changes **take effect immediately in that conversation regardless of pressing Save**, and pressing Save persists them to `users.json`. Switching the chat session resets to the saved value.

Example of user master entry:

```json
"USER0001": {
  "Allowed": {
    "User Memory": true,
    "User Memory Layers": ["persona", "nowaday", "history"]
  }
}
```

#### Background scheduler (general job management)

The general-purpose scheduler is managed from the **Scheduler menu** (at the top of the WebUI, next to Chat / Knowledge Explorer / User Memory Explorer). Jobs are saved to `user/common/mst/scheduled_jobs.json`, and can be reflected via the **Reload Schedulers** button without restarting Streamlit.

**Job kinds (`kind`):**

| kind | Description |
|------|------|
| `rag_update` | Calls `DigiM_Context.generate_rag()` to re-vectorize RAG data (when `USER_MEMORY_HISTORY_AUTO_SAVE_FLG=Y`, History of unsaved sessions is also auto-saved). No session is created. |
| `user_memory_nowaday` | For all users, runs the current month's Nowaday profile update -> diff merge into Persona, in order. No session is created. |
| `agent_run` | Runs an agent on a schedule and delivers the result. Combine a **target** (new session / all active / selected) with a **message** (agent-generated or fixed text). For new sessions the run issues one as the **owner user** (service_id=`Scheduler`, session_id=`SCH<datetime>`, name=`[Scheduler] <job name>`) and the response is saved to chat history as usual. |

**Workflow (`steps`):** a job is a serial list of steps. **Add New Job** opens with a single step; **＋ Add step** appends one below, **↑ / ↓** reorder a step and **✕** removes it. Each step has its own Kind (`agent_run` / `rag_update` / `user_memory_nowaday`) and settings, so several `agent_run` steps can each use a different agent, prompt and target. "Update RAG, then have the sample agent Hideto Komakino (`agent_10Sample.json`) look back over this week's reporting notes" is a `rag_update` step followed by an `agent_run` step:

```json
"steps": [
  {"id": "st_1a2b3c4d", "kind": "rag_update", "params": {}},
  {"id": "st_5e6f7a8b", "kind": "agent_run", "params": {"agent_file": "agent_10Sample.json", "user_input": "Look back over this week's reporting notes and suggest an angle for the next article."}}
]
```

Steps run top to bottom. A failed step stops the job and marks every later step `skipped`, so nothing downstream runs on data a step failed to refresh while still reporting success. Each step's status and duration are recorded in `last_steps` and shown in the job list as `last steps: rag_update ✓ 192.4s → agent_run ✓ 48.1s`. The job's top-level `kind` / `params` mirror its last step. Existing jobs without `steps` (including the former `pre_steps` shape) are read as a list of steps on load and keep running unchanged.

**Schedule:** built from the Schedule radio in the WebUI — no need to hand-write cron.

| Mode | Stored value | Use |
|---|---|---|
| Disabled | `off` | Off |
| **Once (date & time)** | `once:YYYY-MM-DD HH:MM` | **Run exactly once**, via date/time pickers |
| Daily | `<min> <hour> * * *` | Every day at a chosen time |
| Preset | `daily` / `weekly` / `monthly` | Fixed 03:00 presets |
| Custom cron | 5-field cron | e.g. `0 9 * * 1-5` (weekdays 09:00), `*/30 * * * *` (every 30 min) |

**Timezone:** set per job (the `timezone` field). Empty means the scheduler-wide `TIMEZONE` from `system.env` (default `Asia/Tokyo`). Both the cron fields and the one-shot date/time are read as **wall-clock time in that zone**.

Whatever the mode, the stored value and a human reading of it (e.g. `once at 2026-12-24 09:00 [America/New_York]`) appear under the form and in the job list. One-shot jobs register a `DateTrigger`; **a time already past in that zone does not fire**, and the form warns with the current local time (the server clock is rarely the operator's wall clock, so the check always uses the selected zone).

**Recording of last run:** For kinds other than `agent_run`, no session is left; only `last_run` / `last_status` / `last_error` are recorded in the job row (on error, shown in the Error log expander). Only for `agent_run` is `last_session_id` also saved, so the session can be opened from the chat history to check the response. Multi-step jobs also record each step's status (`success` / `error` / `skipped`) and seconds in `last_steps`.

**Permissions:** The Scheduler menu is accessible only to users with `Allowed["Scheduler"] = true` (configured in `users.json` / `sample_users.json`). The owner user (`owner_user_id`) is auto-set to the logged-in user at save time, and is associated with the session at `agent_run` execution.

**WebUI operations:** Per job, **Edit** / **Run Now** (run once immediately) / **Enable/Disable** / **Delete**. Add jobs from **Add New Job** (a new job opens with Enabled on, so saving it makes an enabled job); after adding a job or changing cron, reflect them in the running scheduler with **Reload Schedulers**. In environments without APScheduler installed, cron triggers are skipped, but manual execution via Run Now is possible.

**The scheduler runs in one process per host.** With several WebUI processes (e.g. `WebDigiMatsuAgent.py` and `_modified`), only the one holding `TEMP_FOLDER/scheduler.lock` runs the jobs; when it ends, the next process to load the WebUI takes over. Reload Schedulers pressed in a process that does not run it makes the running one re-read within 30 s. `SCHEDULER_ENABLE=N` in `system.env` keeps a process from running it (an API-only container, a second host; nothing coordinates across hosts, so set `N` on every host but one).

#### Persona status and auto-approval

Each Persona item has 3 statuses:

| Status | Meaning | Included in context |
|---|---|---|
| **Approved** | Trustworthy (user-approved or auto-approved by `confidence >= threshold`) | Yes |
| **Pending** | Unreviewed | Yes (suffixed with "(暫定)" — meaning "tentative" — to indicate low confidence) |
| **Deleted** | Unnecessary (re-suggestions are also rejected) | No |

- On merge, `pending` items with `confidence >= USER_MEMORY_AUTO_APPROVE_THRESHOLD` (default 0.8) are auto-promoted to `approved`
- Items the user has set to `approved` in the WebUI are protected at the next merge (only confidence is updated by max value)
- `deleted` items are retained internally, and the LLM re-suggesting the same label is rejected
- Each field (expertise / recurring_interests, etc.) has a total character count cap of `USER_MEMORY_PERSONA_MAX_CHARS_PER_FIELD` (default 300). Approved is prioritized -> within the same status, items are packed in descending confidence

#### History memory selection logic (tag x time hybrid)

From the accumulated History data, items relevant to the current user input are selected and injected (no embedding vectors are used):

1. **MeCab** extracts nouns from the user input
2. Against each History record's `axis_tags` (which retains tag full text), "matching tags" are determined by partial match against the query nouns
3. **Matched group**: Ranked by match-tag ratio x (1 - alpha) + time score x alpha (alpha = `USER_MEMORY_HISTORY_RECENCY_WEIGHT`)
4. **Unmatched group**: Time score only (exponential decay, half-life = `USER_MEMORY_HISTORY_RECENCY_HALF_LIFE_DAYS`)
5. Matched group is prioritized -> remainder filled with the unmatched group -> packed up to a total of `USER_MEMORY_HISTORY_MAX_CHARS` (default 800 chars)

Tags themselves are retained as semantic units (e.g. a tag meaning "the relation between compensation and responsibility" is kept as one phrase, not broken down into the individual nouns), so the meaning of compound words is not lost.

#### WebUI operations

**Main screen > User Memory expander (`Allowed.User Memory: true` users)**
- Placed directly below BOOK, collapsed by default
- Displays the current enabled layers
- **Layer On/Off** (3-column horizontal checkboxes for persona/nowaday/history)
  - Changing the check takes effect immediately in that conversation **regardless of pressing Save**
  - Pressing **Save Layer Setting** persists to `Allowed["User Memory Layers"]` in `users.json`
  - Switching the chat session resets to the user master saved value
- Confirmation / modification of memory content (Persona/Nowaday/History) has been moved to the **"My Memory" tab of User Memory Explorer** (the Chat User Memory expander is dedicated to layer On/Off)

**Sidebar > RAG Management > User Memory (`RAG Management` and `User Memory` permissions)**
- Display of each layer's backend
- **Target User IDs**: multiselect from the user master (none selected = all users)
- **Period**: When checkbox ON, specify a start date in the calendar. Aggregates only History on/after the specified date. When OFF, the entire period (`period="all"`)
- **Update User Memory (History -> Nowaday -> Persona)**: Run the pipeline with a single button
  1. Generate History from unsaved sessions of the target users
  2. Filter History by period and **append Nowaday as a snapshot** (re-creating the same period does not overwrite past data; it accumulates as history. For incremental generation, the latest snapshot of the same period is referenced as the existing value)
  3. Diff-merge into Persona from the latest Nowaday (`generated_at` latest among `active='Y'`) (auto-approval also applies)

> Context injection, User Memory Explorer analytics, and Persona merging all use a single Nowaday snapshot with the latest `generated_at`. Past snapshots can be selected and viewed per period@generation time on the "My Memory" tab of Explorer.

#### Effect log and Detail Information

- The IDs of the layers injected at LLM call time are recorded in each session's conversation history `response.reference.user_memory`
- The full injected context is saved in `prompt.user_memory_context`
- They can be checked in the `[User Memory]` section of **Detail Information** in the WebUI

#### History memory generation input

When extracting History memory with the LLM, the following are taken into account:
- The session's conversation history (`role=user`/`role=assistant`)
- **User feedback** (appended at the end as `role=feedback`) — treated as the strongest expression of the user's intent
- **Excluded**: seq with SETTING.FLG="N" (deleted) / MEMORY_FLG="N" (excluded from memory reference), and sub_seq with setting.memory_flg="N"

#### Related environment variables (system.env)

| Variable | Default | Description |
|------|----------|------|
| `USER_MEMORY_HISTORY_BACKEND` | `EXCEL` | Storage destination of History (EXCEL/NOTION/RDB) |
| `USER_MEMORY_NOWADAY_BACKEND` | `EXCEL` | Storage destination of Nowaday |
| `USER_MEMORY_PERSONA_BACKEND` | `EXCEL` | Storage destination of Persona |
| `USER_MEMORY_DEFAULT_LAYERS` | `persona,nowaday,history` | System default enabled layers (set to empty string `""` to turn all off) |
| `USER_MEMORY_HISTORY_AUTO_SAVE_FLG` | `N` | `Y` to enable History auto-update tied to `Update RAG Data` |
| `USER_MEMORY_NOWADAY_MAX_CHARS` | `50000` | Max total character count of history_records passed to the LLM at Nowaday generation. Excess is truncated from the oldest History, and the count is reported as `truncated_older_count` |
| `USER_MEMORY_PERSONA_TOKEN_LIMIT` | `3000` | Upper token limit at Persona injection |
| `USER_MEMORY_AUTO_APPROVE_THRESHOLD` | `0.8` | Pending items with at least this confidence are auto-promoted to approved |
| `USER_MEMORY_PERSONA_MAX_CHARS_PER_FIELD` | `300` | Max total label character count per Persona field |
| `USER_MEMORY_HISTORY_MAX_CHARS` | `800` | Max total character count when inserting History context |
| `USER_MEMORY_HISTORY_RECENCY_WEIGHT` | `0.3` | Weight allocated to the time score in History scoring (match ratio = 1 - this value) |
| `USER_MEMORY_HISTORY_RECENCY_HALF_LIFE_DAYS` | `30` | Half-life of the History time score (days) |

### Background job management

Background threads running on Streamlit (RAG update, knowledge usage analysis, agent comparison, conversation digest generation, etc.) are tracked by `DigiM_JobRegistry`, and from the sidebar **Sessions -> Background Jobs**, you can list running jobs and cancel selected ones.

- **Displayed items**: Job kind / related session ID / message / elapsed seconds / cancellation request status
- **Scope**: Regular users see only jobs of their own `user_id`; Admins see all jobs
- **Cancellation method**: `cancel_requested` flag + `SystemExit` injection via `PyThreadState_SetAsyncExc`

**Limitations**:
- For C-extension I/O (e.g., during HTTP reception), the exception does not fire until the syscall returns (LLM streams return to Python every chunk, so they stop within seconds)
- Workers inside `ThreadPoolExecutor` are not registered as targets
- As an emergency hammer, resource leaks such as locks can occur. Use it to clear stuck jobs

### How to launch

```bash
# Standard: WebUI + API together (inside the container)
./startup.sh

# Individually
streamlit run WebDigiMatsuAgent.py --server.port 8501 --server.address 0.0.0.0
python DigiM_API.py

# Benchmark (speed / output comparison of Support Agents)
# Input:  test/questions.xlsx (write questions in the `question` column)
# Output: test/questions_result_YYYYMMDD_HHMMSS.xlsx
python3 DigiM_SupportEval.py questions.xlsx                  # RAG query generation + meta search
python3 DigiM_SupportEval.py questions.xlsx --target intent  # RAG query generation only
python3 DigiM_SupportEval.py questions.xlsx --target meta    # meta search only
```

---

## Knowledge Explorer

Knowledge Explorer is the analytics screen for RAG data. Access it by switching from the sidebar radio button (Chat / Knowledge Explorer).

> **Access control:** Setting `"Knowledge Explorer": true` in the `Allowed` of the user master (`users.json`) makes it available. Users in the Admin group can always access it.

The screen consists of four sections stacked vertically: **Overall -> Trend -> Topic -> Ask Agent** (when the data source is Collection/VectorDB).

### Selecting a data source

Switch between **Collection (VectorDB)** / **Graph** / **PageIndex** via radio button. The list of collections is filtered based on the KNOWLEDGE and BOOK settings of the selected agent. When PageIndex is selected, it becomes a dedicated screen for tree-structure display / page sensitivity analysis.

> **Graph (knowledge-graph browser):** A 2-tab view of the graph's **static state**:
>
> - **概要・メンテ (Overview & Maintenance) tab**: totals, per-type / per-domain / hub / predicate distributions, **data-quality** checks (isolated nodes / missing type or domain / duplicate-name candidates / predicate variants), and **Node / Edge editing** via `st.data_editor` (inline edit of name / type / domains / aliases / **active** — the `active=Y/N` logical-delete flag), plus **Add-new node / Add-new edge** forms, a **Show deleted** toggle for restoring `active=N` rows, and **Bulk Excel update** (download all rows → edit locally → upload to apply Create/Update/Delete in one shot. Blank `id` = create / `active=N` = logical delete / rows missing from Excel = logical delete. A preview of `create N / update M / delete K` is shown before Apply). Edits are persisted atomically via `save_graph_atomic`; retrieval afterwards filters `active=N` out via `filter_active`
> - **Add graph** (inside node / edge editing): draft nodes and edges together and write them all with **Save Graph** — nothing goes into `graph.json` before that. Three tables: **Edges** (subject / type / relation / object / type / props, props as `key=value; key=value`), **Node props** (numbers, dates, titles) and **Node settings** (type, aliases, domains; optional), plus **Domains / As of / Source ID** for the whole draft (they become the edges' and props' `domains`, `create_date` / `as_of` and `source_ids`). As you edit it shows what Save Graph will do (new / existing / renamed to a dictionary canonical name / restored from deleted / dropped self-loops), warnings (vague or new relations, number- or date-only nodes, aliases of 2 characters or fewer) and the **graph code** — the `{"triples":[…],"node_props":[…]}` Update RAG reads from a graph column — with a copy button and an optional Notion paste form. Saving runs the same steps as Update RAG's ingestion (dictionary canonical names, lane STRUCTURED). **Draft from text with LLM** drafts it from a text (the graph's `extractor_agent`, told the known nodes, relations and dictionary aliases). The existing nodes, relations and `dictionary.json` can be browsed in the same place. A rebuild from changed sources does not keep it, so paste the graph code into the source (e.g. the Notion knowledge-graph column) to keep it
> - **ナレッジグラフ (Knowledge Graph) tab**: node multiselect (empty = whole graph) + hops + label top-N hubs + color-by-type, wrapped in an `st.form` so the screen only re-renders on the **「検索」button** click (avoids expensive redraws on every widget change). The selected nodes' ego networks are unioned using BFS-traversal edges only (excludes induced back-edges — no "phantom" lines missing from the adjacency list); picked nodes get a skyblue ring highlight; **hovering a node** dims all edges except those incident to it (blue) and reveals its label. Legend is rendered as external HTML chips above the SVG
>
> Per-turn retrieval/generation overlays moved to the Chat sidebar's **Analytics Results - Knowledge Utility** button (see below).

> **Persona filtering:** When a Persona is selected in the sidebar, that persona's `define_code` is used to narrow chunks according to the **per-DATA `FILTER` (mapping in `DEFINE_CODE.CODES`)** of each KNOWLEDGE entry (same logic as the runtime RAG path `_build_where_limitation`). When multiple personas are selected, results are the **union** (e.g., `user_name in [Reika, Mone]`). If DATA has no `FILTER` or no persona is selected, no narrowing is applied (all chunks).

> **Explanation agent persona:** In Clustering / Trend / Topic explanations, if the selected explanation agent has `PERSONA_FILES`, `PERSONA_SOURCE` or `PERSONA_NOTION_DBS`, a **Persona selector (optional / single)** appears and the explanation is generated under that persona (`(none)` skips). Multiple runs are recorded in the history as "Agent · persona / engine" and can be switched in the dropdown.

All analyses are fixedly displayed for **Total and per RAG NAME**. Heavy figures (scatter plot, bar chart, word cloud, etc.) are generated and rasterized once at analysis execution time, and are not recomputed on subsequent redraws (operability improvement).

> **Future date allowance:** All date inputs in Knowledge Explorer (Overall's `Date From/To`, the additional Period filter in Trend/Topic, and the Bonus Period in Topic) accept **future dates up to `2099-12-31`**. `Highlight Period` / `Cluster Period` are constrained inside `Date From-To`, so extending Date To into the future lets them extend along with it.

### 1. Overall

This section integrates initial data search and scatter plot generation.

| Element | Description |
|------|------|
| Filter | Column filter (multi-select), wildcard (`*`) text search, date range, Private exclusion |
| Scatter plot options | Dimensionality reduction (PCA / t-SNE), Color By, Marker By, Dot Size (Uniform / Newer=Larger / Highlight Period = enlarge only dots within a further period inside Date From-To) |
| **Search & Plot** | Run search and scatter plot generation with one button. **The scatter plot outputs Total + per RAG NAME**. Display order is **scatter plot -> data list (coordinates are based on Total) -> CSV** |
| Clustering | Clustering of the data narrowed by the search using **only Total** (K-Means / DBSCAN (eps auto-estimated) / Hierarchical). `Cluster Period From/To` further narrows within Date From-To. Each RAG NAME **applies the same cluster assignment / color defined for Total as-is** (no per-RAG re-clustering). Per-RAG NAME scatter plots are arranged in 2 columns |
| Clustering explanation | First explains the features of the clusters defined for Total, then explains based on which clusters each RAG NAME contains. The explanation agent and LLM engine can be selected and run multiple times. **One item can be selected from the history via dropdown**. The version on display is what gets exported in the report |

### 2. Trend (formerly Time-Series Analysis)

Available when `create_date` exists. Displayed fixedly for **Total / each RAG NAME** (View Mode selection has been removed).

- **Additional filters**: Period / RAG NAME / Collection (further narrow within Overall's range. Independent of Topic)
- **Period units**: Month (initial) / Quarter / Year, TF-IDF keyword extraction (nouns only, with stopword exclusion)
- **Category Column**: Changes only the breakdown of the stacked bar chart
- **Display per group (Total / each RAG NAME)**: Composition trend (stacked bar chart) -> keywords per period -> word cloud
- **Word cloud**: 4 horizontal columns, uniform size, arranged in **descending order of Period** (also displayed for Total)
- For RAG data with no period information (`create_date`), the RAG data name and "no time information" are shown
- **Trend explanation**: Does not output a "topic chronology"; rather, **Wikipedia-summary-like narrative text** weaving overall trends and notable changes (Total and each RAG NAME). Future topic predictions are **bulleted with rationale**. Uses the dedicated template `Trend Analyst`. Agent/engine selection, multiple runs, dropdown history switching
- **Explanation target period** (optional): When `Focus Period From/To` is specified, **the [Overview] focuses on the specified period's characteristics** with the whole-period data as background, and the [Future topic prediction] is presented as an outlook for after the target period. If unspecified, it uses the whole period as before + future topic predictions

### 3. Topic (formerly Sensitivity Analysis)

Analyzes which knowledge chunks react strongly to the query text (clustering is not included). Displayed fixedly for **Total / each RAG NAME**.

- **Additional filters**: Period / RAG NAME / Collection (within Overall's range, an independent filter separate from Trend)
- **Query input / Top N / Date Bonus**: The target period of Date Bonus is specified with **Bonus Period From/To**, **separately** from the filter's Period From/To
- **Overall chart**: Horizontal axis **Period** (initial value: month). Count (bar) + similarity score sum / average / max (lines) on dual axes, displayed per Total / each RAG NAME
- **Scatter plot**: For each of Total / each RAG NAME, the population (gray) is shown, and the selected items within it are shown with score shading
- **Data list**: With X1/X2 coordinates on the scatter plot
- **Topic explanation**: Content that intuitively describes the features / trends of knowledge likely to react to the input, for each of Total and each RAG NAME. Agent/engine selection, multiple runs, dropdown history switching

### 4. Ask Agent

You can ask the agent questions using the same pipeline as Chat (DigiMatsuExecute). The currently-displayed explanations of Overall/Trend/Topic are passed as context.

| Item | Description |
|------|------|
| Web Search | Enable Web search |
| Private Mode | Exclude Private data |
| Thinking Mode | AI thinking mode |
| Books | Enable Book reference |
| Conversation History | Retain conversation history within the session |
| Detail Information | Display execution detail information |
| Analytics Results | Knowledge usage analysis / agent comparison |

### PageIndex

Choosing **PageIndex** as the data source opens a dedicated screen for checking a Book (a document split into pages) through its table of contents. A PageIndex has no vectors, so instead of scatter plots and clusters it shows the page tree and a page-selection simulation. The screen has, from top to bottom:

- **Page Tree / Page Content** — the tree of pages by category on the left and the body of the selected page on the right. Category, timestamp and tags appear above the body.
- **Data List** — ID, title, summary, tags and category of every page.
- **Page Sensitivity** — enter a question and the maximum number of pages to pick (Max Pages, 1–10, default 5) and press **Analyze**; the default agent the chat uses to search a PageIndex (`agent_55PageIndexSearch.json`) picks the pages. Picked pages get `▶` in the tree and are listed below. If the Book sets another agent in `SUPPORT_AGENT`, the chat may pick differently.
- **Ask Agent** — ask an agent with the page list (ID, title, category, summary) and, if run, the Page Sensitivity result as context.

The LLM picks pages from **the title, summary and tags only** (it does not read the body). When a page you expect is not picked, check its summary and tags first.

### Export / Report

The **Generate Report** button saves the analysis session and lets you download a `.md` file with embedded graphs. Each section's explanation is exported as **the version on display in the dropdown**.

- **For a Collection** the report holds: the target data and counts, the Overall scatter plots and clustering, the Trend bar charts and word clouds, the Topic charts and scatter plots, each explanation, and the Ask Agent answer on display. Sections not yet run are left out.
- **For a PageIndex** the report holds: the page tree (ID, title and summary by category), the Page Sensitivity question and picked pages, and the Ask Agent question-and-answer history.
- Images are embedded in the `.md`, so a single file carries everything (and the file grows accordingly).
- The same content is also kept as `report.md` in the saved analysis session's folder.

### Session management

| Item | Description |
|------|------|
| Storage destination | `user/common/analytics/knowledge_explorer/analyticsYYYYMMDD_HHMMSS/` |
| State saving | Full state saved in pickle format |
| Loading | Restored by selecting from the session list in the sidebar |

- An analysis session is saved only when you press **Generate Report**. The folder holds `meta.json` (the target data and creation time), `state.pkl` (the whole screen state) and `report.md`.
- The sidebar lists the 10 most recent, newest first, as "creation date + target data". Pressing one brings back the results and explanations as saved, without rerunning the analysis (and without calling the LLM). You do not need to select the data source again.
- They cannot be deleted from the screen; delete the folder when you no longer need one.

---

## User Memory Explorer

A screen for analyzing User Memory (Persona/Nowaday/History) from a "user understanding" perspective. Switched via the sidebar radio button (Chat / Knowledge Explorer / **User Memory Explorer** / Scheduler). The backend is `DigiM_UserMemoryExplorer.py`.

> **Access control:** Available only to users with `Allowed["User Memory Explorer"]` set to `true` in `users.json` (default `false`). The Admin group always has access. This is independent of the `User Memory` (memory save) permission.

A 3-tab layout from the left: **"My Memory" / "User Understanding (Individual)" / "Group Understanding"**. "User Understanding (Individual)" / "Group Understanding" are read-only analytics + dialogue (`Clear Dialogue` clears the dialogue history) — the Individual tab is **User Memory + LLM-only** Chat with this User Twin, and the Group tab is the group's system prompt (LLM-generated, manually editable) + statistics block + LLM-only Chat with this Group Twin. "My Memory" is for confirming / modifying the logged-in user's own memory.

**My Memory (only your own memory)** — if you have `Allowed["User Memory Explorer"]`, you can edit your own 3 layers (other users cannot edit yours):
- Persona: role / summary_text / each list item (label override + status approved/pending/deleted) / Big5 (score 0-1 + status)
  - **Summary draft regeneration**: Calls `merge_persona(..., save=False)` with the latest Nowaday to regenerate a draft `summary_text` into the text area. **Nothing is saved until you press "Save Persona"**
- Nowaday: snapshot selection (period @ generation time, latest on top) -> summary_text / continuing / new / waning / change (one item per line) / 8 basic emotion intensities / secondary emotions
  - **New snapshot generation**: Choose a period mode (`YYYY-MM` / `since_YYYY-MM-DD` / `rolling_<N>d` / `all`) and generate a **new snapshot** (existing snapshots are not overwritten — history style)
- History: session selection -> topic / excerpt / emotion / confidence / active (when off, excluded from list / context)
- Each layer's Save button does `DigiM_UserMemory.upsert` only for that record (key items are preserved)

**User Understanding (Individual)** — select one user:
- Persona: role / summary / Big5 radar + a "trait / score" table on the right (status hidden) / items requiring review (pending)
- **Persona 6-attribute treemap + data table**: Visualizes `expertise / recurring_interests / values_principles / constraints / communication_style / avoid_topics` as a treemap (rows = field / area = confidence ratio / color = field) plus a data table (field = colored / confidence = progress bar / status = colored). Filterable by **Status** (default approved+pending)
- Nowaday: **snapshot selection (period @ generation time, latest on top)** -> period summary / basic emotion radar + an "emotion / score" table on the right / secondary emotions / continuing / new / waning / change
- History emotion trajectory: with a specified period (default = today through past 1 month), stacks Plutchik emotions of each session by date + per-session log
- **User × Agent relationship (button-driven)**: Pick an agent and press "Run analysis" to scan dialog history and render 7 panels (cached):
  - **(1) Basic summary** (5 KPI metrics): session count / turn count / total chars / average turns per session / last contact date
  - **(2) Activity trend**: with **Period (From-To)** + **granularity (Month/Week/Day)** selectors. Bar (sessions) + line (turns) on dual axes
  - **(3) Communication features**: averages of query chars / response chars / ratio + **seq-unit** query × response scatter (color = month)
  - **(4) Emotional tone**: basic-emotion radar from `history.emotions` (max-normalized) + top secondary emotions (derivation noted in caption)
  - **(5) Compatibility score (6-axis radar)**: Continuity / Frequency / Focus / Richness / Engagement / Knowledge use + auto "relationship label" (e.g., "Long-term / High-frequency / Theme-focused / Verbose response / High knowledge reliance")
  - **(6) Theme overlap**: top-10 of `axis_tags.interests/values/constraints` in 3 columns
  - **(7) Knowledge references (scatter + list)**: Scatter (X = avg similarity_Q / Y = avg knowledge_utility (sQ−sA) / color = category linked with `category_map.json` / size = reference count) + list (Bucket / Title / Category / CreateDate / refs / knowledge utility {sum, avg, median, max, min, variance})
- **Chat with this User Twin**: Dialogue with an AI (= a digital twin) that has only the selected user's memories. The agent is not selected; **only the LLM engine of the sidebar-selected agent** is selectable. Responds using only the context synthesized from Persona/Nowaday/History via the User Memory injection method (History is scored by question keywords) + LLM-only (the sidebar agent's personality / knowledge / system prompt are not used). The AI acts as the user themself, by their name

**Group Understanding** — select target users with multiselect (default = everyone, no filter):
- Persona: Big5 radar (max / mean / min, 3 series) + max/mean/min table, Persona word cloud, clustering (specify cluster count -> embedding -> PCA -> K-Means; table = user / cluster / coordinates / Big5) + cluster explanation (same as Knowledge Explorer)
- Nowaday: 8 basic emotion radar (max / mean / min) + table, secondary emotion ranking (total), 5 word clouds for summary / continuing / new / waning / change, clustering + cluster explanation
- History emotion trajectory (total): For all History of the target users, the Plutchik emotions are totaled and shown as bars
- **Chat with this Group Twin**: From the target group's Persona/Nowaday, generate a system prompt via LLM (manually editable) + attach a statistics block of Big5 / basic emotion averages / Top 5 secondary emotions. Select only the LLM engine of the sidebar-selected agent and dialogue with LLM-only

**Export Report / saved sessions** (same mechanism as Knowledge Explorer):
- **Generate Report** button: Aggregates the current state of the 3 tabs (deep-dive + User Twin dialogue, Group Understanding + Group Twin dialogue) into Markdown and saves to `user/common/analytics/user_memory_explorer/analyticsYYYYMMDD_HHMMSS/` as `meta.json` / `state.pkl` / `report.md`
- **Download (.md)**: Download the generated report
- **Sidebar**: While User Memory Explorer is displayed, restore from the list of saved sessions (latest 10)

| Item | Description |
|------|------|
| Group profile | Not a juxtaposition of individual summaries, but a synthesis of Big5 averages / emotion averages / top-N interests / representative History excerpts (with a character cap) |
| Storage destination | `user/common/analytics/user_memory_explorer/analyticsYYYYMMDD_HHMMSS/` |
| State saving | Pickle format saves the analysis cache / selection / dialogue history. `report.md` is output simultaneously |
| Data source | The 3 layers from `DigiM_UserMemory.load_all`. Formatting reuses `DigiM_UserMemoryBuilder` |

---

## Performance Explorer

The **Performance Explorer** sidebar option analyses the accumulated conversations. A switch at the top selects the **User** section or the **Agent** section. Requires `Allowed["Performance Explorer"] = true` (the pre-rename key `Allowed["Agent Performance Explorer"]` is still read).

- **User** — pick a period, groups / users and agents, and follow "user input → the agent's answers to it → the knowledge those answers used". Backend: `DigiM_PerformanceExplorer.py`.
- **Agent** — switches between **Summary** (pick a period and agents, and compare output, habits, knowledge, skills, support agents and feedback signals; see "Summary of the Agent section" below) and **Knowledge map** (the cross-session performance of one agent; backend `DigiM_AgentPerformanceExplorer.py`). "Data sources", "Tab 1" and "Tab 2" in this chapter describe the Knowledge map.
- **Private Mode** — in every view's conditions, on by default. As in the chat's Private Mode, knowledge chunks flagged private (vector Knowledge / Book) are left out: the references (rankings, Knowledge Utility, RAG summary, Achievement KU) and the points of the knowledge maps. The results header says how many were left out. Graph and PageIndex have no private flag and stay; references to a collection that no longer exists cannot be checked, stay, and are named. User / Summary take the setting at Run analysis, and a saved analysis keeps it (one saved before this setting includes private chunks).
- **Saving an analysis, and HTML** — in every view, **Save Analytics** above the results saves the view's results and conditions (period, filters, Top N and so on) as an analysis session in `user/common/analytics/performance_explorer/`, and at the same time writes what the view shows at that moment (every tab and expander, tables, charts, word clouds, LLM explanations, and the cluster or theme picked) into one HTML file. As in Knowledge Explorer, the sidebar lists the 10 latest saved analyses: click one to load it, **Del** to delete it. Loading brings the conditions back, and the saved HTML is ready for **Download HTML**. Press Save Analytics again after changing the view. The dialogs (Example / Knowledge Reference) opened during the analysis are added at the end of the HTML, one folded section each, in the order they were opened (not every row: about 1 MB each, and making them all would take the save past ten minutes). Tables and text read offline; charts load the Vega libraries from cdn.jsdelivr.net when the file is opened. `DigiM_PEReport.py` does the recording, and only on the rerun the button asks for.

#### What the User section reads

Only the PostgreSQL analytics backup tables (`digim_sessions_archive` / `digim_dialogs_archive` / `digim_references_archive`). A session stored as JSON is out of scope until it has been exported to the mirror and copied by **History Retention → Backup Now**.

- **The period goes down to the minute** and is read in `TIMEZONE` (default `Asia/Tokyo`). History timestamps are stored in the server's local clock, so they are converted when loaded.
- **One turn = one user input.** When a chain or a parallel persona run answers one input several times, the input is the one on the first answer row and the answers are every row of the turn. PUSH / SKILL / TOOL rows and deleted rows (`flg = 'N'`) are left out.
- **Only what a user typed is analysed.** Turns a scheduled job started (their input is the job's registered prompt) and sessions of the system services (Scheduler / Benchmark / SupportEval) are left out, and the block a BEFORE skill injected into an input (web search results, for instance) is removed. The counts are shown under the conditions.
- **Groups are the ones recorded on the session at backup time (`digim_sessions_archive.user_groups`).** A session without a record yet is looked up in the user master (`Group` in `users`) at analysis time. A turn of a user in several groups counts in each of them. A user found in neither is `(no group)`.
- Choose the **axis** (Group / User) and the group, user and agent filters (all multi-select), then press **Run analysis**. The result is kept until the next Run analysis.

#### The four tabs of the User section

| Tab | Content | LLM |
|---|---|---|
| **1. Usage** | Weekday × hour heatmaps (overall and per group / user, each cell showing its turns), turns per period as a **bar chart stacked by group** (the groups shown can be picked), and a per group / user table (turns, sessions, active days, input and answer length, seconds to answer, tokens, references) ending with a **Total** row | Not used |
| **2. Interests / Topics** | Ranking of the keywords in user inputs (30 shown by default), **overall and per group / user**, with turns, share, users, the **period where it peaked**, the trend, and in one column the **Top N keywords of the agent's answers** to the inputs with that keyword (`keyword:count(share%)`). A word cloud of the user inputs follows each table. Select a row and press **Example** for, from the peak period, the input whose answers carry the most of those answer keywords, with the Knowledge Utility of its answers | Only on **Explain Topics** |
| **3. Diversity / Homogeneity** | Cluster analysis of the user inputs (their vectors). Scatter plots **coloured by cluster**, overall first and then per group / user, one under the other (same coordinates throughout). Under each: per cluster its separation (mean silhouette), inputs, size (distance from the centre to the farthest input), density (within-cluster sum of squares), Top N input keywords and Top N answer keywords. Select a row for **Knowledge Reference** (the knowledge its answers referenced, per Knowledge / Book) or **Example** (the input closest to the centre, its answers and their Knowledge Utility). An expander holds the cluster mix per group | Only on **Explain Diversity** |
| **4. Achievement** | An LLM scores, 0-100, how far the user inputs achieve each theme you set (several allowed). Score bands, a ranking by group / user, and per band the answer keywords and the **Knowledge Utility per Knowledge / Book** | On **Score** |

- **Keywords** are compound nouns extracted with MeCab (no LLM). `Exclude words` removes instruction words such as "作成" or "文章". Answer keywords are ordered by count weighted by how rare the term is across all answers, so words every answer uses do not come first.
- **Clustering** is K-means (2-10 clusters) on the first 256 dimensions of the input vectors (`query_vec`). The vectors are the ones a turn computes and saves while it runs (the input for retrieval, the answer for Knowledge Utility); the export brings them to the mirror, so **new turns are covered with no extra embedding**. Earlier turns (before inputs were kept on 2026-08-29, and before this update for answers) were never embedded; **Embed these N rows once** fills them in one go (it calls the embedding API and stores the vectors in the backup table). An answer without a vector only leaves `Answer spread` empty; it does not affect the clustering.
- **Diversity figures**: `Evenness` (spread over the clusters; 1 = even, 0 = all in one), `Input spread` (mean cosine distance between inputs), `Distance from all` (difference from the overall cluster mix). A group with few turns looks more homogeneous than it is, so read them with the turn count.
- **Answer consistency**: `Answer / input` (answer spread ÷ input spread). Above 1, the answers vary more than the inputs they answer.
- **Cluster names** come from the LLM at the start of the **Explain Diversity** explanation (as in Knowledge Explorer). Until then clusters are numbered (`C1`, ...); afterwards the legends and tables read `C1 name`. Clustering again goes back to numbers.
- **Cluster figures** are measured in the space K-means worked in (Euclidean over unit vectors). A group / user table keeps the overall clusters and counts only that group's inputs.
- **Knowledge Utility per Knowledge / Book**: as Chat's Analytics Results - Knowledge Utility, the top 20 knowledge by references, a picture of where they sit (the knowledge graph for Graph, for Vector the whole collection on two maps of one size side by side, coloured by references and by category (the groups and colours of `category_map`), the table of contents for PageIndex), and the cumulative utility (Q and A in the order of the top 20, then the knowledge in the top 20 by cumulative utility but not by references, by utility). Graph references have no distances, so they have no cumulative bars.
- `st.dataframe` cannot hold buttons, so a row's buttons work by **selecting the row, then pressing the button under the table**. The dialogs opened are added at the end of the HTML on Save Analytics.
- **Knowledge utility** is the figure Chat's Analytics Results - Knowledge Utility shows (Norm(All)), computed per answer and summed. Above 0 the answer moved toward the knowledge; below 0 it was retrieved but the answer moved away. Graph references have no utility, so only their count is shown.
- **The scoring unit** is Session (the user's inputs of one session in the period, scored together; default) or Input (each input on its own). When there are more units than `Max scored per theme`, the ones whose vectors are closest to the theme are scored. Scores are stored in `digim_pe_scores`, so **the same theme, text and model is never scored twice**. The themes offered at first come from `PERFORMANCE_EXPLORER_THEMES` in `setting.yaml` (a list of strings; `{NAME, CRITERIA}` also states what counts as achieving it).
- The explanation and scoring prompts are `Topic Analyst PE` / `Diversity Analyst PE` / `Achievement Scorer PE` in `prompt_templates.json`. The agent and the engine are chosen on the screen.

#### Summary of the Agent section

Pick a period (down to the minute) and agents (multi-select), then press **Run analysis**. It reads the same backup tables as the User section, from the side of the agents that answered. No LLM is used.

| Tab | Content |
|---|---|
| **1. Output** | Per agent: answers, turns, sessions, users, answer length, seconds to answer, seconds of the main LLM call, tokens, references per answer, models used. Trend per period, a per-model comparison, and the word cloud and Top N keywords of the answers |
| **2. Habit** | Practices that ran, with counts, share and trend. The habits the Thinking agent chose (a practice missing there was started by a command or a fixed setting) |
| **3. Knowledge** | Per knowledge base (Books included): references, distinct knowledge, share of answers that used it, knowledge utility. Then, **for each Knowledge and then each Book in the order the agent lists them**: the Top N knowledge, a bar chart of the distance to the question and to the answer, and a scatter plot of the whole collection (placed as in Analytics Results - Knowledge Utility, with the referenced knowledge highlighted). Books the Thinking agent chose |
| **4. Skill** | Per skill: runs, run time, tokens the skill itself consumed, errors, runs that were not applied. Answers rewritten afterwards |
| **5. Support agents** | Per support agent and model: runs, run time, tokens. Seconds per answer by step (Thinking, RAG query generation, meta search, web search, digest, main LLM) |
| **6. Feedback signals** | Deleted answers, answers kept out of memory, rewritten answers, with rates. The share of inputs that nearly repeat the one before (Compute compares the input vectors) |

- **Skill, support-agent and rewrite records come from `digim_steps` (`digim_steps_archive` on the backup side).** They exist only for sessions whose history was still there, so check `Answers with step data` at the top. A skill's run time is recorded for turns run after this update.
- **When the backup tables are behind the mirror, the top of the screen says what is missing and offers "Copy to the archive now".** It makes the same copy as History Retention > Backup Now (nothing is deleted). The per-turn export also copies its session to the backup tables, so normally the notice does not appear.
- **Written feedback is too rare to analyse, so what users did to the answers stands in for it.** Even at the default threshold (similarity 0.93), "nearly the same input again" also catches a reused instruction with different content. Look at Show examples before reading the rate as dissatisfaction.
- The seconds by step can add up to more than the user waited, because query generation and the meta search run in parallel. The digest runs after the answer is shown.

### Data sources (precedence: PG → live folders → archives)

| # | Source | Purpose |
|---|------|------|
| 1 | **PostgreSQL** (`digim_dialogs / digim_references / digim_sessions`) | Warehouse populated by the per-turn auto-export (catch-up: Retry Pending Exports). Indexed and fast |
| 2 | **Live session folders** (`user/session2*/chat_memory.json`) | Sessions not yet Export-DB'd |
| 3 | **Archived ZIPs** (`user/archive/sessions_archive_*.zip`) | ZIPs written by History Retention's Purge / Backup / Prune (PostgreSQL sessions are included as `chat_memory.json`; a Prune ZIP holds only the removed turns) |

De-duplicated by session_id with PG winning. Between live folders and ZIPs it is per turn, so turns a Prune removed from a live session are read from the ZIP. The union gives the full history including archived sessions and not-yet-exported sessions.

### Tab 1: Overview

Pick an agent (one with chat history; the default is the agent selected in the sidebar) and a period (by date; the default is from one year ago to today) and press **Run analysis** to get two tabs, Overview and Knowledge / Book Utilization. Overview shows how much the agent was used, with these items.

| Item | How it is counted |
|---|---|
| Sessions | Sessions that contain an answer by the agent |
| Turns | Answers by the agent. When a chain or parallel personas give several answers to one input, each answer counts |
| Users | Users (`user_id`) who used the agent |
| Total chars | Characters of the inputs and answers combined |
| Avg turns / session | Turns ÷ Sessions (one decimal place) |
| Period (data) | Dates of the first and last answer actually found (not the period you set) |
| Monthly activity | Bar chart of answers per month |
| Top users | The 20 users with the most answers |

- Deleted (`flg = 'N'`) answers are counted too.
- Dates and months are cut on the time stored in the history. That is the server's local clock (UTC by default in Docker), so the first hours of a month in Japan time fall into the previous month.

### Tab 2: Knowledge / Book Utilization

Cumulative reference profile per KNOWLEDGE / BOOK / PageIndex entry:

- **Per-RAG summary**: Unique chunks / Total refs / Σ utility / Max utility
- **Value selector**: `count` / `Σ similarity_Q` / `Σ similarity_A` / `Σ utility`
- **Scatter (Vector RAG)**: every chunk in the backing collection as a gray background dot; referenced chunks overlaid
  - **Color**: by **sign** of the selected value — 🔵 blue (+) / 🔴 red (−) / ⚫ gray (0)
  - **Size**: scales with `|value|` by default; **Uniform size** checkbox flattens all referenced dots to a constant size
- **Page Tree (PageIndex RAG)**: same shape as Knowledge Explorer's PageIndex view. Referenced pages rendered in **blue** with `>>>` marker + `(N refs)` suffix; unreferenced ones in muted gray
- **Top chunks table**: by `ref_count` / by `Σ knowledge_utility` (top 10)

### Integration with Chat tab Analytics Results

The Chat tab's **"Analytics Results - Knowledge Utility"** button also renders a **Page Tree** when the referenced RAGs include any PageIndex (referenced pages in blue with ref counts). Both surfaces share the same `_render_ape_pageindex_tree` helper.

The Knowledge Utility scatter's **background dots** ("all chunks") are now scoped to the **persona-accessible subset** of the Chroma collection — the `where` filter is built from the persona's `define_code` at chat time so each persona sees its own knowledge space.

**All-DB score summary (top of the expander)**: A single row of scores across every RAG in the KNOWLEDGE + BOOK declaration order:
- **Vector**: the existing `similarity_utility` (`similarity_Q - similarity_A` family)
- **Graph**: the relation utilization from **Relation utility** below (the share of the injected, judgeable relations the answer used). N/A for turns analysed before relation utility existed and for turns with no judgeable relation

**`{title}_KUtilRanking.txt` is Vector-only**: The ranking file written by `analytics_knowledge` (also reused by Insight Analytics) drops rows where `DB=Graph` because Graph refs have hardcoded `similarity_Q/A = 0` — mixing them in would fill the top of the "lowest similarity" ranking with zeros. Filtered at [DigiM_VAnalytics.py:496-502](DigiM_VAnalytics.py#L496-L502). Graph is tracked separately via the Recall and the relation utility below.

**Additional GraphRAG per-turn analysis (when the turn's refs include Graph):** on button click, the button inspects the turn's `knowledge_rag` refs for `'DB': 'Graph'` and, when present, renders a **unified Graph view** inside the same expander:

- **Score line**: `① NodeRecall = X (a/b) ＋ ② EdgeRecall = Y (c/d) = ③ combined = Z` per-RAG. ① / ② are the recall of "of the nodes / edges the LLM's output actually mentioned, how many were retrieved". ③ is their **sum** (N/A on either side counted as 0)
- **Unified SVG** (single figure replacing the older two-view split, [DigiM_GraphUtility.render_unified_svg](DigiM_GraphUtility.py)):
  - skyblue = used in output (high-frequency) / blue = used in output (low-frequency)
  - **half-alpha blue (opacity=0.5) = retrieved but NOT used in the output** (new state)
  - red = in the output but not retrieved (coverage gap) / grey = untouched
  - **Seeds** are underlined on the graph labels + listed as a horizontal chip row below the figure
- **📥 PNG download** button below the graph — matplotlib emits the same coloring as raw PNG bytes
- **Relation utility: question vs answer** (below the graph): each relation actually injected this turn (the log's `ID` and `relation`) is judged on its own and plotted with x = cos to the closest sentence of the question and y = cos to the closest sentence of the answer ([DigiM_Graph.analyze_edge_utility](DigiM_Graph.py)). Above the diagonal = closer to the answer than to the question
  - **Used**: the non-speaker end's node name appears in the answer. A common word (found in 15% or more of answers, such as "AI" or "仕事") counts only when an answer sentence reaches cos 0.45. Ends missing from the question are colored as "not in the question"
  - **Paraphrase candidate**: not named, but an answer sentence reaches cos 0.50 (not counted in the rate)
  - **Relation utilization** = used ÷ judged relations. Relations whose both ends are the speaker (`SELF_NODES`) are not judged. The cos of the whole injected block as one text (Q / A / Δ) is shown for reference; measured as one block it barely moves, since only a few of dozens of relations are used
  - Costs one embedding call (relation sentences are cached in-process), no LLM. The judged list is in the "Scored relations" expander. Thresholds are provisional, set on 20 real turns in 2026-11 (`DigiM_Graph.EU_*`)
- **HTML node / edge tables** (each in an expander): entity names and edge triples colored by state + bold (seeds get underline too)
- The analysis is `DigiM_Graph.analyze_graph_usage(query, response, rag)` — on-demand replay from the session log's (query, response), no runtime recording. `link_output` uses **exact-substring lexical matching** against node.name / node.aliases / dictionary.json aliases, so response wording variations (e.g. "松本" for a node named "松本敬史") need to be captured either in `dictionary.json` `aliases` or in the per-node `aliases` field (editable via the 概要・メンテ tab)

**Ordered by the agent JSON's KNOWLEDGE array**: both Vector and Graph sections render in the order defined by the running agent's `KNOWLEDGE` (+ `BOOK`) list — not alphabetical.

**Insight Analytics integration**: [VAnalyticsArticle.py `analytics_insights`](VAnalyticsArticle.py) reuses the same Graph analysis pipeline and writes `_Graph_unified.svg` / `_Graph_unified.png` / `_Graph_relation_utility.svg` / `_Graph_relation_utility.png` (relation utility, with the legend and summary drawn in; the injected relations come from the Graph refs in the page's リファレンス field, or, when there are none, a replay from the input alone) / `_Graph_SeedTrace.txt` under `user/common/analytics/insight/`. Graph scores are merged into the Notion **知識活用性** field as `{"kind": "Graph", "score": "relation_utilization", "relation_utilization": <float>, "relations_used": ..., "relations_judged": ..., "relations_novel": ..., "paraphrase_candidates": ..., "recall": ..., "node_recall": ..., ...}` alongside the Vector `similarity_utility` in the same dict. The headline is the key `score` names (relation utilization); the recall stays for reference. Monthly Analytics (`VAnalyticsMonthlyInsight`) tabulates `relation_utilization` from Graph entries, and leaves pages analysed before it existed (their headline is a recall, another scale) blank (NaN) instead of mixing them in. Re-run the analysis of those pages to bring them into the monthly figures. The answer read is 考察_Draft (考察_確定版 when it is empty): the references belong to the turn that wrote the draft, and the final is often rewritten by hand to the point of naming none of the graph's entities (every relation then read "unused" and the unified view went all grey). The unified view's "retrieved" set is also taken from the page's Graph refs (what the turn actually injected) instead of a replay, with labels on the coloured part only.

---

## Chat tab — other features

Besides asking questions and reading answers, the chat screen has features for checking why an answer came out the way it did, and aids for carrying on. This chapter covers:

- **Detail Information** — under each turn; check what was passed to the LLM, the tokens and the SKILLs used
- **Session Summary** — keep summarizing the session's state in a format the user defines, and put it into the next turn's prompt
- **Compare Agent exclusion** — rerun the same question with particular Knowledge / Books left out and compare how the answer changes
- **Draft input mode** — write the next message while a turn is running and send it when it finishes
- **Activate Sessions** — bring hidden sessions back to the sidebar
- **Feedback** — save comments on answers to CSV / Notion together with the user, agent and persona

How much an answer used its knowledge (Knowledge Utility in Analytics Results) is described in "Integration with Chat tab Analytics Results" in the Performance Explorer chapter, and running and scoring a batch of questions in the next chapter, "Batch Test".

### Detail Information tabs

The "**Detail Information**" expander under each turn is split into four tabs:

1. **LLM Input** — the actual LLM input recovered for this turn
   - **System Prompt** — reconstructed with the chat-time persona override
   - **Conversation Memories Loaded** — what was actually pulled from history
   - **Session Summary (context block)** — when session summary is enabled, the injected context block (see [Session Summary](#session-summary-user-defined-session-dossier))
   - **Final Assembled Prompt** — the full user-message string (newlines preserved, wrapped `<pre>` block so the whole thing is visible top-to-bottom)
   - **Components Breakdown** — User Memory / RAG / Prompt Template Code / Situation / Web Context / AgentSearch / FunctionSearch
2. **Token Usage** — per-role table of consumed tokens
   - **Main LLM / Thinking / RAG Query Gen / Meta Search / Dialog Digest** — real token counts
   - **SKILL[BEFORE]:<name> / SKILL[AFTER]:<name>** — real counts for the support agent a SKILL called itself, with its MERGE in `Note` (context / replace / append …). Listed in execution order: BEFORE above Main LLM, AFTER at the bottom. A SKILL that calls no LLM gets no row
   - **Web Search / Embedding** — estimated via `dmu.count_token` (`Note: estimated`)
   - **AgentSearch / FunctionSearch** — chunk count + response tokens
   - TOTAL row + a **Per-Model Summary** when multiple models were used

   > SKILLs are rows, so they **count toward TOTAL**. A proofreading or translating SKILL runs a support agent per turn — cost that used to appear nowhere.
   > In history they live under `prompt.skills[<name>]` / `response.skills[<name>]` as `prompt_token` / `response_token`. They are deliberately NOT folded into `prompt.token` / `response.token`, which are the **memory budget** for this entry's text: inflating those desynchronises the budget from the text actually injected.
3. **Detail** — the previous text-block view (per-section Copy buttons)
   - **`[Skills]`** — the SKILLs this turn actually used, in phase order (BEFORE → AFTER → flag skills), each as `name (PHASE/MERGE) <output size> <tokens>`; a `REPLACE` shows `before -> after` characters and a flag skill shows the execution key it set
     - CONTEXT: its `as_reference` setting and the size of the raw output that was injected
     - BEFORE / AFTER: the sub_seq they saved themselves plus the output size (read from the raw turn, so the collapsed view shows them too)
     - Flag skills: the execution flag they turned on (e.g. `diagram_mode (BEFORE, flag) -> DIAGRAM_MODE`)
     - The selection is recorded in `prompt.skills_selected`; turns saved before that existed are reconstructed from what actually ran (`prompt.skills` and the SKILL sub_seqs)
4. **Session Summary** — the current session-scoped user-defined dossier (see below)

### Session Summary (user-defined session dossier)

**Distinct from memory digest** — a **user-formatted session state document** that gets updated by a lightweight LLM (default: `agent_62SessionSummary.json` → Gemini-3.5-Flash) after each turn in the background, and injected into subsequent prompts as a `[Current Session Summary]` block.

**Example use cases**:
- **Customer meeting**: Accumulate "Company / Contact / Issue / Next action" across turns → after a few exchanges the agent naturally holds the whole picture
- **Issue triage**: Fill in "Current state / Root cause / Solutions / Constraints" through dialogue
- **Task tracking**: Keep an explicit "High / Mid / Low / Done" TODO list

**Configured via the "Session Summary Setting" expander in the Chat screen** (placed directly under the User Memory expander):

- ☑ **Enable session summary** — turn on per-turn auto-update + prompt injection (default OFF)
- **Preset** — choose from [`user/common/mst/session_summary_presets.json`](user/common/mst/session_summary_presets.json):
  - Customer Interview / Issue Triage / Progress Tracking / Task Tracking / Meeting Notes / Research Log / None (freeform)
- **Template (Markdown)** — free-edit; the `## ...` headers survive LLM updates
- Press **Save summary settings** to persist to `status.yaml`

> All UI labels and logs are in English (`Session Summary Setting` / `Enable session summary` / `Preset` / `Template (Markdown)` / `Save summary settings` / `Latest summary (updated: ...)` / `Active template`).

**Detail Information → Session Summary tab** shows the latest body. The block that was actually injected into the prompt is visible under the **LLM Input** tab's **Session Summary (context block)** section.

**Parallel execution with Memory Digest**:

Summary updates and digest generation run in **completely separate background threads** (both `threading.Thread(daemon=True).start()`) — neither blocks the chat response. Concurrent writes to `status.yaml` are protected by the per-file lock in [`DigiM_Util.save_yaml_file`](DigiM_Util.py) (`_yaml_file_locks`), so no field is lost.

**Lightweight agent override**:

By default `agent_62SessionSummary.json` (Gemini-3.5-Flash) is picked up as a global fallback, so **every chat agent gets lightweight summary updates without extra configuration**. To use a different model for a specific agent, add to its `SUPPORT_AGENT`:

```json
"SUPPORT_AGENT": {
    ...
    "SESSION_SUMMARY": "agent_62SessionSummary.json"
}
```

(`agent_10Sample.json` and `agent_11Sample.json` already have this wired up.) To switch models globally, change the `DEFAULT` engine inside `agent_62SessionSummary.json` (e.g. `GPT-5.4-nano`, `Claude-Haiku-4.5`).

**Prompt injection order**:

When `session_summary_enabled=True` and `session_summary_content` is non-empty, [`DigiMatsuExecute_Practice`](DigiM_Execute.py) builds the query as:

```
[Current Session Summary]
(Confirmed facts about this session so far. Prefer these values ...)

{session_summary_content}
---

{user_memory_context}
{knowledge_context}
{prompt_template}
{user_query}
{situation_prompt}
```

Summary is placed at the top because "facts confirmed inside this session" should take priority over generic memory / RAG retrieval.

### Compare Agent — regression with KNOWLEDGE / BOOK exclusion

After picking a compare agent in "Analytics Results - Compare Agents", two multiselects (`Exclude KNOWLEDGE (regression):` / `Exclude BOOK (regression):`) let you **remove specific RAG_NAME entries** before re-running the same question.

Example use: "What changes if I drop the `Comment` Knowledge? What about `SystemGuide` Book?" Multiple ablations stack in one session and their labels carry an `[-K:Comment,Diary]` style suffix. Available on both the Chat tab and Knowledge Explorer side.

### Draft input mode

The chat input is **always editable** even while a previous turn is running. On Enter:

- **Idle** → runs immediately as usual
- **Busy** → stashed into `draft_input`, a `📝 下書き:` banner appears above the chat input

The banner has `Send draft` / `Discard` buttons. Send becomes enabled once the previous turn finishes. Re-submitting overwrites the draft; slash commands (`/skill_name …`) are preserved verbatim.

### Activate Sessions selector (sidebar)

A multiselect for restoring previously hidden sessions (`Del` toggles `active=N`). Labels show the **session name** (not the id) and the list is **sorted by `last_update_date` descending** (via `get_session_list_inactive_visible`; the multiselect value stays the session id internally so same-named sessions are still uniquely selectable). Non-admin users see only their own sessions. Selection + **`Activate`** button reactivates them in bulk.

### Feedback (comments on answers)

Saves a reader's comment to CSV or Notion together with **whose answer it is about and which one**. The saved data can be reviewed as it is, or ingested as RAG knowledge (see the category filter under "RAG data configuration" for ingesting the CSV).

#### How to use it

1. Under an answer, tick the items you want in "Feedback" (`memo` / `comment`, ...).
2. Write the comment and choose a category (the choices come from the `category_map` master).
3. Press **`Feedback`**. It is saved to the chat history and to the agent's `SAVE_DB`.

- It is shown when the user's `Feedback` permission is on and the answering agent's `FEEDBACK.ACTIVE` is `Y`. The items shown are the ones configured when the turn ran; the destination and columns follow the agent's current settings.
- Only items whose comment changed since the last save are saved. Unticking an item does not remove a saved row.
- **When one turn has several answers** (personas of THE ORG, a practice chain), set "History Detail Visible" to `ALL` to comment on each answer. In `SUMMARY` the comment goes to the turn's last answer (the summary, for example).
- From the API use `POST /feedback` (pick the answer with `session_id` / `seq` / `sub_seq`; see "Examples"). What is saved is the same as from the WebUI.

#### Recorded items

Each `key` in `FIELD_MAP` becomes one column (one property in Notion). These keys are available:

| `key` | Item | Notion property (default) | Content |
|------|------|------|------|
| `title` | Title | page title | First 20 characters of the session name + `-` + first 20 characters of the comment, with the persona name in between for a persona's answer. **A row with the same title is replaced** |
| `RAG_Category` | Item name | `RAGカテゴリ` | The ticked item (`memo` / `comment`, ...) |
| `category` | Category | `カテゴリ` | The chosen category, or `DEFAULT_CATEGORY` |
| `create_date` | Date | `タイムスタンプ` | The turn's situation date/time (not when the comment was written) |
| `memo` | Comment | `メモ` | The comment itself |
| `service_id` | Service ID | `サービスID` | ID of the service that ran the turn (`service_info.SERVICE_ID`): the configured service for the WebUI, the caller's value for the API |
| `user_id` | User ID | `ユーザーID` | ID of the user who **ran** the turn (`user_info.USER_ID`, the login ID), even when someone else wrote the comment |
| `user_name` | User name | `ユーザー名` | Display name of `user_id`: `Name` in the users master, or `user_info.NAME` in the history for an ID the master does not have (empty when neither exists) |
| `agent_file` | Agent | `エージェント` | File name of the agent that gave the answer (e.g. `agent_R3TheRound.json`). In a chain that switches agents, the one that gave this answer |
| `persona_name` | Persona name | `ペルソナ` | Name of the persona that gave the answer (e.g. `Vincent`). Empty for answers without a persona and for old history that has no persona field |
| `session_name` | Session name | `セッション` | Name of the chat session |
| `seq` / `sub_seq` | Turn / answer number | `seq` / `sub_seq` | Position in the conversation; `sub_seq` is which answer within the turn |
| `query` | Input | `クエリ` | The user's input, followed by the situation text on a new line if there is one |
| `response` | Answer | `レスポンス` | The answer body (without the reference list) |

In CSV, line breaks in comments, inputs and answers are removed. **Adding a column does not fill rows that are already saved** (they stay empty).

#### Settings (the agent's `FEEDBACK`)

The destination and the columns are set in the agent JSON.

```json
"FEEDBACK": {
  "ACTIVE": "Y",
  "SAVE_MODE": "CSV",
  "SAVE_DB": "Sample00_Feedback",
  "DEFAULT_CATEGORY": "Unset",
  "FEEDBACK_ITEM_LIST": ["memo", "comment"],
  "FIELD_MAP": [
    {"key": "title",      "name": "title",      "type": "title"},
    {"key": "category",   "name": "category",   "type": "category"},
    {"key": "memo",       "name": "memo",       "type": "text"},
    {"key": "seq",        "name": "seq",        "type": "number"},
    {"key": "create_date","name": "create_date", "type": "date"},
    {"key": "service_id",  "name": "service_id",   "type": "text"},
    {"key": "user_id",     "name": "user_id",      "type": "text"},
    {"key": "user_name",   "name": "user_name",    "type": "text"},
    {"key": "agent_file",  "name": "agent_file",   "type": "text"},
    {"key": "persona_name","name": "persona_name", "type": "text"}
  ]
}
```

| Item | Description |
|------|------|
| `ACTIVE` | `Y` to enable the feedback feature |
| `SAVE_MODE` | Storage destination (`CSV` or `Notion`) |
| `SAVE_DB` | CSV file name / key name for the Notion database ID |
| `DEFAULT_CATEGORY` | Default value for the WebUI category selection |
| `FEEDBACK_ITEM_LIST` | List of feedback items |
| `FIELD_MAP` | Definition of save fields (`key`: internal key, `name`: CSV column name, `type`: data type) |

**FIELD_MAP data types:**

| type | CSV | Notion |
|------|-----|--------|
| `title` | First column | Page title |
| `text` | String | `update_notion_rich_text_content` |
| `number` | String | `update_notion_num` |
| `date` | Date conversion (YYYY/MM/DD) | `update_notion_date` |
| `category` | String | `update_notion_select` |
| `checkbox` | String | `update_notion_chk` |

When saving to Notion, you can specify the property name individually via `notion_name`. Also, specifying `default` lets you set a fixed value that is independent of the data.

```json
{"key": "input_class", "name": "input_class", "notion_name": "Input Class", "type": "category", "default": "Feedback"},
{"key": "confirmed",   "name": "confirmed",   "notion_name": "ConfirmedChk",  "type": "checkbox", "default": true}
```

An agent without `FIELD_MAP` saves every item in the table above under its default name.

#### Adding a column

- **CSV**: add it at the **end** of `FIELD_MAP`. An existing CSV keeps its column positions and gets the new column on the right (RAG reads the CSV by position, so one inserted in the middle shifts the rest). Agents may share a `SAVE_DB` with different `FIELD_MAP`s.
- **Notion**: create the property in the database first (`ユーザー名` / `エージェント` / `ペルソナ` are "Text"); set `notion_name` to use another name. A missing property is skipped, the other items are saved, and the log shows the warning `Feedback property '…' was not saved`.
- To drop a column, remove its entry from `FIELD_MAP`.

---

## Batch Test (bulk Q&A evaluation)

The `Batch Test (upload Q&A xlsx)` expander at the bottom of the Chat screen runs a spreadsheet of questions through **the current session with the current chat settings**, and — when a Ground Truth column is present — auto-scores each answer with LLM + deterministic metrics.

### Input Excel format

| Column | Required | Description |
|------|------|------|
| `Question` | ✓ (normal mode) | The question text (not needed in Eval-only mode) |
| `Question Style` / `QuestionStyle` | – | When present, prepended to the query (`Question Style\nQuestion` sent to the agent). Both spaced and camelCase variants are accepted |
| `No` | – | Row identifier. Referenced by `Memory No` to pin specific prior rows for history |
| `Memory No` / `MemoryNo` | – | Per-row history access control (see below). Both spaced and camelCase variants are accepted |
| `Ground Truth` | – | Expected answer. Triggers evaluation when present |
| `Answer` | – | Filled in by the run |
| `Baseline` | – | Benchmark model's answer. **Preserved verbatim, never overwritten**. Consumed by Personal Evaluation for "Answer(AI) ↔ Baseline" / "Ground Truth ↔ Baseline" Cos/MAE/Diff scoring |
| `BaselineModel` | – | The model name that produced the Baseline (metadata). **Also preserved verbatim** |
| Any other column | – | Preserved verbatim in the output |

**`Memory No` semantics**

| Cell value | Effect |
|------|------|
| `All` | Full history (MEMORY_USE=True) |
| `1, 3` / `1,3` / `1; 3` / `1 3` | Load history ONLY from the rows whose `No` is 1 or 3 (others get `MEMORY_FLG=N` for the duration of this row, then restored) |
| Empty cell | No history (MEMORY_USE=False) |
| `Memory No` column absent | All rows: no history |

When a `Memory No` column is present, `MEMORY_SAVE` is auto-promoted to True so the seq map stays populated. Separators: comma / semicolon / whitespace. Excel's `1.0` auto-coercion is normalised back to `1`.

- **Multi-sheet xlsx** is supported: every sheet that has a `Question` column is auto-detected; a dropdown lets you target one sheet or run them all. Each input sheet is written back to a same-named output sheet.
- **Sheet name is arbitrary** (no need to be called `Test`).
- Sample: grab it from `Download sample (.xlsx)` in the Batch Test expander (the `_Columns` sheet documents each column).

### Output Excel format

Input columns are preserved as-is; the following are appended (overwritten if already present):

| Column | Content |
|------|------|
| `Persona` | Persona name for the run (multi-persona only). Empty for 0/1 persona |
| `Answer` | The agent's response |
| `Verdict` | LLM verdict (○ / △ / ✕) |
| `Score` | 0-100 (LLM-judged against `Ground Truth`) |
| `Match` | `Y` / `N` — exact match after normalisation |
| `Seq Ratio` | `difflib.SequenceMatcher` ratio (0-1) |
| `Token F1` | Token-overlap F1 over word + CJK-char tokens (0-1) |
| `Eval` | One-line LLM comment |

### Key features

- **Per-row history is fully driven by the `Memory No` column**: the previous `Memory Use (BatchTest only)` checkbox has been removed in favour of `No` + `Memory No` columns, which let you express "this row sees rows 1 & 3" / "this row sees nothing" at row granularity rather than one toggle for the whole run.
- **`Save Digest (BatchTest only)` checkbox**: independent toggle to suppress digest generation. OFF saves cost / time on large runs. Independent from the chat header `Save Digest`.
- **`Eval only` checkbox**: skip the agent invocation entirely and just re-run `eval_answer_vs_groundtruth` on the existing `Answer` + `Ground Truth` columns. Overwrites Verdict / Score / Match / Seq Ratio / Token F1 / Eval. **The `Question` column is used as evaluation context when present but isn't required.** Fast/cheap way to refresh evaluation metrics without a fresh LLM generation pass.
- **`Baseline` / `BaselineModel` columns are never overwritten**: if present in the input, they carry through to the output unchanged. Downstream evaluators (e.g. Personal Evaluation) consume them in aggregate.
- **Format-preserving output**: the result xlsx is produced by openpyxl **overlaying** cell values onto a byte-for-byte copy of the source file. Column widths / cell fills / fonts / freeze panes / untouched sheets survive intact. Falls back to a fresh pandas write only when row counts change (e.g. multi-persona expansion).
- **Honors the sidebar persona selection**: when 2+ persona ids are selected, each question is run in **multi-persona parallel mode** and the result xlsx is written in **long format** (one row per question × persona).
- **Progress display**: the sidebar bg-task message shows `(N/N) Running batch Q&A...` (or `Re-evaluating Answer vs GT...` in Eval-only mode) in near-real-time (counter ticks per persona completion).
- **Result file picker**: a dropdown switches between past `batch_results_*.xlsx` / `batch_results_evalonly_*.xlsx` files for download / analysis.

### Result Analysis (instant)

Reads the result xlsx from the session folder and renders a cross-sheet summary plus per-sheet panels:

- Verdict (○/△/✕) distribution bar chart
- Score histogram (0-100, 10-wide bins)
- Count / Score avg / ○ ratio / Exact-match count
- Worst-5 rows table

### LLM critique (on-demand)

"LLM評価を生成" sends the summary + worst rows (up to 5 per sheet) to the LLM and produces a Markdown critique cached to `batch_results_<TS>.critique.md`:

- **Overall** (2-3 lines)
- **Failure patterns** (pattern name / example / hypothesised cause)
- **Improvements** (concrete actions on Agent JSON / KNOWLEDGE / prompts / etc., ordered by priority)

### Implementation notes

- Multi-persona mode auto-sets `MEMORY_SAVE=True` (the parallel path only streams `[STATUS]` chunks; per-persona responses are read from chat_memory's sub_seqs of the latest seq).
- Evaluation uses `dmt.eval_answer_vs_groundtruth` in `user/common/tool/analysis.py`. Default LLM agent for the verdict step is `agent_25CompareTexts.json`.
- LLM critique uses `dmt.critique_batch_results` (same file).

---

## Evaluation

Sidebar → **Evaluation**: a plugin host for evaluation tests. Requires `Allowed["Evaluation"] = true`. Backend: [DigiM_Evaluation.py](DigiM_Evaluation.py).

### Plugin architecture

Drop a `Plugin` class under `user/common/evaluation/<name>/main.py` and it shows up in the picker automatically. **Plugin contract**:

```python
class Plugin:
    name         = "<internal id>"
    display_name = "<UI label>"
    description  = "<short blurb>"

    @staticmethod
    def sample_path() -> str | None:
        "Path to a sample input (used as the downloadable template)."

    @staticmethod
    def run(input_path: str) -> dict:
        "Heavy lifting. Returns a dict consumed by render & report below."

    @staticmethod
    def render(result: dict) -> None:
        "Streamlit render (st.pyplot / st.dataframe / ...)."

    @staticmethod
    def report_md(result: dict) -> str:
        "Markdown for `Generate Report`."
```

LLM critique is provided by the generic `DigiM_Evaluation.llm_evaluate()` helper — it formats `report_md` and asks a chosen agent to write a critique. Default template has 4 sections (全体評価 / 強み / 弱み / 改善提案). When the **Question (optional)** text area is filled in the UI, the helper switches to **Q&A mode** and answers that specific question grounded in the analysis report (target length 300–800 chars). Plugins may override by exposing their own `llm_evaluate(...)`.

### Optional plugin hooks

Adding any of these to your `Plugin` class unlocks matching UI behaviour:

| Hook | Purpose |
|---|---|
| `default_agent() -> str` | Dedicated agent file name used by the **Run analysis** structured-scoring pipeline. When set, the UI pins this agent instead of showing an agent picker at the top — reproducibility over flexibility. |
| `list_categories() -> list[str]` | Pre-run category checkbox filter. Only the selected categories are analysed / rendered / included in the report / persisted. |
| `llm_augment(result, agent_file, service_info, user_info, categories=None) -> dict` | Fires automatically inside Run analysis. Runs per-category structured LLM extraction (e.g. Identity narrative rubric, Goals structural extraction) **in parallel** and returns `{session_state_key: cache_entry}` for the WebUI to inject. Per-category exceptions are captured under the `_llm_augment_errors` key so one broken category doesn't sink the whole pass. |
| `render_tools(service_info, user_info) -> None` | Draws the plugin's own tools above the upload (e.g. 3×3 Persona Test's test-set generator) |

### UI flow

1. Pick a plugin from the dropdown
2. **📎 Sample input: `<filename>`** — only the filename is shown (the absolute server path is hidden for safety). **Download template (.xlsx)** streams the source xlsx byte-for-byte (all formatting preserved)
3. **Upload input (.xlsx)** — the filled-in spreadsheet
4. **🔒 Evaluation agent** — when the plugin exposes `default_agent()`, that dedicated agent (e.g. `agent_69Evaluation.json`) is pinned. Otherwise falls back to the first registered agent
5. **Category checkboxes** — narrow the scope when the plugin exposes `list_categories()`
6. **Run analysis** → plugin's `run()` executes → `llm_augment` (if defined) runs per-category LLM extractions **in parallel** → `render()` displays the result
7. **LLM Evaluation** —
   - **Agent for commentary**: writer agent for the commentary (a separate selector from the pinned Run-analysis agent — defaults to the same but can be swapped for a stronger writer)
   - **Question (optional)**: free-form question grounded in the analysis. Empty → default critique template; filled → Q&A mode
   - **`Evaluate with LLM (定型講評)` / `この質問に回答`**: the button label reflects the current mode
8. **Generate Report** → Markdown export including the LLM critique + auto-saves the session
9. **Sidebar saved sessions** — each session's Load button has a **`Del`** button stacked directly beneath it (same pattern as Chat), for individual pruning

### PersonalEvaluation plugin

Scores 7 personality theories at once: Big Five / Schwartz Value Theory / Self-Determination / Personal Strivings / Narrative Identity / Social Identity / Attachment. Template ships in the plugin folder itself (`user/common/evaluation/PersonalEvaluation/PersonalTestQA.xlsx`) — grab it from the `Download template (.xlsx)` button.

**Input Excel** — 2 sheets:
- `Category`: 7 rows of theory metadata
- `PersonalTest`: Q/A rows (`No / Category / Question Style / Question / Memory No / Memo / Answer / Ground Truth / Baseline / BaselineModel / Compare`)

**Baseline column**: distinct from `Answer(AI)` (the agent under evaluation) and `Ground Truth` (the human subject), the `Baseline` column carries a **generic model's answer** (identified by `BaselineModel`). When populated the following extras appear:

- Summary tiles: half-size lines for "Answer(AI) ↔ Baseline Cos/MAE" and "Ground Truth ↔ Baseline Cos/MAE" below the primary A↔GT row
- Summary radar: split into two panels (Cos / MAE) × 3 traces (A↔GT = blue, A↔B = orange, GT↔B = brown)
- Each category (Traits / Values / Motivations / Sociability / Attachment): score tables include Baseline + Diff(A-B) + Diff(GT-B) columns; radars overlay a third Baseline trace (orange dashed)
- **Identity / Goals do NOT participate in Baseline scoring** (they compare episodes)

**Scoring (Likert-shaped)**:
- The `Memo` column is parsed into `(axis_label, reverse_flag)` — e.g. "神経症傾向の逆（Emotional Stability）" → axis=`Emotional Stability`, reverse=True.
- Answer keywords → 0–1 scores: `はい/Agree`→1.0, `どちらでもない/Neutral`→0.5, `いいえ/Disagree`→0.0; bare `1-5` / `1-7` scales are auto-normalised.
- Answer(AI) AND Ground Truth are scored in parallel — the render surfaces Cos similarity + MAE + Diff.

**Per-category rendering**:

| Category | Theory | Render |
|---|---|---|
| Traits | Big Five (OCEAN) | OCEAN-ordered radar + Score / Baseline / Diff table |
| Values | Schwartz Value Theory | 10-value radar + 4-group aggregation (Openness to change / Self-enhancement / Conservation / Self-transcendence) |
| Motivations | SDT (BPNSFS + MWMS) | Two side-by-side radars (BPNSFS 3-axis + MWMS 6-axis) |
| **Goals** | Personal Strivings | **2×2 matrix (common / not-common × Answer(AI) / GT) + manual reclassification (common↔individual, N:N pairs supported) + weighted F1 / Precision / Recall** — details below |
| **Identity** | Narrative Identity | LLM 4-axis rubric with **continuous 0–1 scoring** (narrative coherence / agency vs communion / redemption vs contamination / autobiographical reasoning). **Per-axis Answer / GT / Comparison commentary (100–200 chars each)** + per-axis score table (A / GT / Diff) |
| Sociability | Leach Hierarchical Multicomponent Model | 5-axis radar + 2-group aggregation (Self-Definition / Self-Investment) |
| Attachment | ECR (Brennan/Clark/Shaver) | Raw 1–7 table for the 2 axes (Avoidance / Anxiety) + Baseline row + Bartholomew 4-style classification (Secure / Preoccupied / Dismissing-avoidant / Fearful-avoidant) with inline SVG illustrations |

**Goals category — weighted F1/P/R scoring**:

- **Weight per goal** = mean of 4 axes (Importance / Commitment / Feasibility / Achievement) coded as H=1.0 / M=0.5 / L=0.0
- **Precision** = Σ(common goals' GT weight) / Σ(all GT goals' weight)  — GT-referenced
- **Recall** = Σ(common goals' Answer weight) / Σ(all Answer goals' weight)  — Answer-referenced
- **F1** = 2·P·R / (P + R)
- **Relations F1 / P / R** = Precision / Recall / F1 on (from, to, kind) edge sets (reference indicator; synergy/tradeoff breakdown included)
- **Deterministic G3 parser**: when the LLM returns empty `edges_answer` / `edges_gt`, a regex parser extracts `X と Y: シナジー` / `X と Y: トレードオフ` patterns from the raw G3 text and merges them in (fills the LLM's blind spots)
- **N:N support**: an Answer#a can be manually paired with a GT-common goal (`_shared_gt_with_common`). GT weight is deduplicated so double-counting doesn't inflate Precision

**Manual goal reclassification** (correct the LLM's decisions after the fact):

- **✏️ Edit common goals** (collapsible expander): each LLM common goal exposes a `Not common` checkbox (split), each existing manual pair exposes a `Not common` checkbox (unpair)
- **✏️ Edit non-common goals** (collapsible expander): each Answer-only goal exposes a `Classification` selectbox (`Not common (leave as-is)` / `GT-only#j` / `GT-common#i`) — picking a GT-common creates an N:N cross-pair. Split-generated entries expose a `Revert to common` button
- **✓ Apply changes** commits every pending widget state in a single rerun (per-widget click doesn't trigger reruns). **F1 / P / R, summary tile extras, and top metric strip all recompute together**
- **🔄 Reset classifications** wipes every manual override
- Both sides deduplicate the display (LLM's N:M mappings that repeat the same Answer or GT sentence are collapsed to a single row; counts reflect unique goals)

#### 3×3 Persona Test plugin

Checks whether an agent (or one of its personas) comes across as the persona it is meant to be. Nine questions, one per cell of a 3x3 grid: **what the question is about (the persona itself / others / the world) × what kind of situation (stable / changing / fictional)**.

| | The persona itself | Others | The world |
|---|---|---|---|
| Stable | Q1 its own settled everyday life | Q4 someone or something else, settled | Q7 something of the world, settled |
| Changing | Q2 a big change in its own life | Q5 a big change around someone or something else | Q8 a big change in something of the world |
| Fictional | Q3 itself in an unreal, imagined world | Q6 someone or something else in an imagined world | Q9 something of the world in an imagined world |

1. **Make a test set** ("1. Generate a test set" on the screen): choose the target agent and persona (a theme hint is optional) and press **Generate test set**. The dedicated agent (`agent_69Evaluation.json`) writes the nine questions from the persona's settings (character text and personality fields), with **evaluation points** and an **example answer** in each `Ground Truth`, as an xlsx Chat's Batch Test runs as it is (`No / Quadrant / Subject / Situation / Question Style / Question / Memory No / Ground Truth / Target Agent / Target Persona`). `Memory No` is empty, so every question is answered without the history
   - **Neutral by default** (Target agent "(neutral — no target)"): nine questions any agent or persona can answer, assuming no particular person. The evaluation points fit anyone (e.g. "the reaction to the change shows the order of the persona's values") and there is no example answer. `Target Agent` / `Target Persona` are left empty
   - Choosing an agent tailors the nine questions, evaluation points and example answers to that agent (and persona)
2. **Run it in Batch Test**: in Chat choose the target agent (and only that persona) and give Batch Test the xlsx. With `Ground Truth` present, Batch's own automatic evaluation (Verdict / Score) is added too
3. **Score it**: upload the batch result and press **Run analysis**. The dedicated agent scores each answer out of 100 against an **abstract rubric** — not text similarity. The example answer is only one example: different wording or topics alone are not marked down
   - A neutral set does not say who answered: choose the agent in **Agent that answered** on the screen (the persona comes from the batch result's `Persona` column). Without it the answers are scored on the evaluation points alone, without the persona's settings, and the screen says so

| Criterion (20 points each) | What it looks at |
|---|---|
| Consistency of character and values | Thinking and conclusions follow the persona's values, beliefs and habits of judgement |
| Voice | First person, tone, vocabulary and emotional expression as set |
| Answering the cell | Faces the asked subject and situation, and stays in character in it |
| Specificity | Rooted in this persona's own experience, interests and knowledge (generalities score low) |
| Fidelity to the settings | No contradiction; invented background, breaking character or speaking as an AI are marked down |

The result shows the 3x3 table (coloured), the average, the average per criterion and each question's breakdown and comment. A batch result with several personas gets a tab per persona and an overview table. The judge also reads the persona's settings (its system prompt as that persona), found from the `Target Agent` / `Persona` columns.

### Adding a new evaluation

Drop a `<name>/main.py` under `user/common/evaluation/` that defines the `Plugin` class — the picker auto-discovers it on next page load. No restart, no registration step. Existing PersonalEvaluation / AnimalFortune are reference implementations.

The smallest form looks like this (an example that only averages the first column of the uploaded xlsx).

```python
from pathlib import Path
import pandas as pd
import streamlit as st

_DIR = Path(__file__).parent

class Plugin:
    name         = "MyEvaluation"
    display_name = "My Evaluation"
    description  = "Fill in the template, upload it, then run the analysis."

    @staticmethod
    def sample_path():
        return str(_DIR / "MyEvaluationTemplate.xlsx")

    @staticmethod
    def run(input_path):
        df = pd.read_excel(input_path)
        return {"rows": len(df), "mean": float(df.iloc[:, 0].mean())}

    @staticmethod
    def render(result):
        st.metric("Rows", result["rows"])
        st.metric("Mean", f"{result['mean']:.2f}")

    @staticmethod
    def report_md(result):
        return f"# My Evaluation\n\n- Rows: {result['rows']}\n- Mean: {result['mean']:.2f}\n"
```

- Folders whose name starts with `_` or `.`, and folders without `main.py`, are not read. A plugin whose `main.py` raises while loading is logged as a warning and left out of the list (other plugins are unaffected).
- Put the input template in the plugin folder and return it from `sample_path()` to hand it out via **Download template (.xlsx)**. Uploads are `.xlsx`; `run()` receives the path of the copy saved in the temp folder.
- What `run()` returns is pickled (`state.pkl`) into `user/common/analytics/evaluation/` on Generate Report. Return dicts, lists, numbers and strings, and build charts inside `render()`.
- The LLM critique is written from the text of `report_md()`; put any number you want the critique to mention into `report_md()`.
- To add category selection, a dedicated agent or LLM-structured analysis, use the "Optional plugin hooks" above.

---

## API Reference

When FastAPI is launched, you can execute the agent via REST API. It also supports calls from external services such as LINE / Slack.

- **Launch** — `./startup.sh` starts it together with the WebUI, under gunicorn (2 workers) on port 8899 (log: `/var/log/digim_api.log`). To try it on its own, `python DigiM_API.py` listens on `API_PORT` from `system.env` (one process).
- **Check** — it is up when `GET /health` returns `{"status": "ok"}`. Open `http://<host>:8899/docs` for FastAPI's standard page, where you can see each endpoint's input and output and try it.
- **Execution path** — `/run` and `/run_async` go through the same processing as the WebUI chat. The same agent with the same settings behaves the same, and sessions are created in the same store.
- **Long runs** — the synchronous `/run` does not return until the answer is finished (gunicorn's timeout is 600 seconds). When a run may take long, take a `job_id` from `/run_async` and check `/jobs/{job_id}`.
- **Authentication** — this API has none (only `/admin/history/*` requires `HISTORY_ARCHIVE_API_TOKEN`), and CORS allows every origin. When publishing it, put authentication in front (Nginx or similar) and narrow who can reach it.
- Operations that rewrite turns of a running (LOCKED) session (delete, Memory Off, rename) return `409`.

### Endpoint list

| Method | Path | Description |
|---------|------|------|
| `POST` | `/run` | Send a message and get the agent's response (synchronous). Files can be attached inline via JSON `attachments` (base64) / `attachment_urls` |
| `POST` | `/run_multipart` | `multipart/form-data` variant of `/run`. Ships JSON metadata (`data`) and binary files (`files`) in one request |
| `POST` | `/run_async` | Run the same input as `/run` in the background and return a `job_id` at once (what the WebUI chat does) |
| `POST` | `/run_async_multipart` | `multipart/form-data` variant of `/run_async` |
| `GET` | `/jobs/{job_id}` | State of a background run (`running` / `done` / `error`). While running: the progress message and the answer so far; when done: a `result` shaped like the `/run` response |
| `GET` | `/agents` | Get the list of available agents |
| `GET` | `/agents/{agent_file}/engines` | Get the list of engines available for the agent (LLM / IMAGEGEN / TTS) |
| `GET` | `/agents/{agent_file}/chat_options` | Everything the WebUI chat sidebar offers (engines, SKILLs, BOOKs, ORGs and personas, Thinking, personality, the execution toggles a turn starts from) |
| `GET` | `/agents/{agent_file}/feedback` | Get the agent's feedback settings |
| `GET` | `/web_search_engines` | Get the list of available Web search engines |
| `POST` | `/speech` | Read any text aloud in an agent's or persona's voice (WAV; `{"agent_file": "...", "text": "...", "persona_id": "", "engine": ""}`) |
| `POST` | `/feedback` | Send feedback (saved to CSV/Notion) |
| `GET` | `/sessions` | Get the session list (newest first; filter with `?user_id=` / `?service_id=` / `?active=Y\|N`) |
| `GET` | `/sessions/{session_id}` | Get the conversation history of a session (as stored) |
| `GET` | `/sessions/{session_id}/turns` | The conversation shaped like the chat pane (`?view=summary\|all`, `?last=N`, `?include_refs=false`). Deleted turns are left out |
| `GET` | `/sessions/{session_id}/status` | Whether a turn is running (`LOCKED`), with its progress message and the answer so far |
| `GET` | `/sessions/{session_id}/turns/{seq}/detail` | A turn's Detail Information (`?sub_seq=`) |
| `POST` | `/sessions/{session_id}/turns/{seq}/delete` | Delete a turn (hidden, as in the WebUI) |
| `POST` | `/sessions/{session_id}/turns/{seq}/memory` | Memory Off / On (`{"enabled": false}`) |
| `POST` | `/sessions/{session_id}/turns/{seq}/speech` | Read an answer aloud in the voice of the agent or persona that gave it (WAV; `{"sub_seq": "", "engine": ""}`, by default the turn's last answer and the default engine). Asking again returns the stored audio |
| `POST` | `/sessions/{session_id}/rename` | Rename the session (`{"name": "..."}`) |
| `POST` | `/sessions/{session_id}/hide` | Hide the session from the list (the WebUI sidebar's Del) |
| `POST` | `/sessions/{session_id}/activate` | Show a hidden session again |
| `GET` | `/sessions/{session_id}/contents/{file_name}` | An attachment or generated image (the `url` in turns) |
| `GET` | `/sessions/{session_id}/export` | The conversation as Markdown (`?view=`; `?images=true` embeds images) |
| `GET` | `/sessions/{session_id}/summary` | Get the session summary state (`enabled` / `template` / `content` / `updated_at`) |
| `POST` | `/sessions/{session_id}/summary` | Update the session summary `enabled` / `template` (either field is optional) |
| `GET` | `/session_summary_presets` | List preset templates for session summaries |
| `GET` | `/health` | Health check |
| `GET` | `/admin/history/sessions` | Retention state of every session (`?days=N` marks what a purge would take). All `/admin/history/*` endpoints answer only when `HISTORY_ARCHIVE_API_TOKEN` is set and sent as the `X-Admin-Token` header (403 otherwise) |
| `GET` | `/admin/history/archives` | Archive ZIPs and the sessions each holds |
| `POST` | `/admin/history/backup` | Back up (`{"days": null, "session_ids": null, "dry_run": false}`) |
| `POST` | `/admin/history/purge` | Back up, then delete (`days` required; `dry_run` only reports) |
| `GET` | `/admin/history/turns` | Turns a prune would take (`?days=N&keep_turns=K`; defaults `ARCHIVE_TURN_DAYS` / `ARCHIVE_KEEP_TURNS`) |
| `POST` | `/admin/history/prune` | Back up, then delete old turns (`{"days": null, "keep_turns": null, "session_ids": null, "dry_run": false}`) |
| `POST` | `/admin/history/restore` | Restore from the ZIP / archive table (`{"session_id": "...", "zip_name": null, "overwrite": false}`) |

> The API server's listen port is read from `system.env`'s `API_PORT` (default 8899). Changing it makes the "Web API" menu in the WebUI start uvicorn on that port automatically.

#### How the WebUI chat maps to the API

| WebUI chat | API |
|------------|-----|
| Sidebar choices (engines, SKILLs, BOOK, ORG / Personas, Thinking, Language, ...) | List them with `GET /agents/{file}/chat_options`, send the picks as `/run`'s `skills` / `books` / `org` / `personas` / `thinking_targets` / `personality` ... |
| Send and wait while watching the progress | `POST /run_async`, then read `GET /jobs/{job_id}` every few seconds (`progress.message` / `progress.partial_response`) |
| Several personas in parallel, Include Query | Two or more ids in `personas`; `include_query: true` on the next turn |
| Sidebar session list, Del, Activate, Change Session Name | `GET /sessions?active=Y`, `/hide`, `/activate`, `/rename` |
| The conversation (reference sections and SKILL output appended, images, attachments) | `GET /sessions/{id}/turns` (`response_display`, `images[].url`, `contents[].url`) |
| Per-answer Detail Information, delete, Memory Off, Feedback | `/turns/{seq}/detail`, `/turns/{seq}/delete`, `/turns/{seq}/memory`, `POST /feedback` |
| Markdown download | `GET /sessions/{id}/export` |
| Reading an answer aloud (Speak) | `POST /sessions/{id}/turns/{seq}/speech` |

- Runs go through `DigiMatsuExecute_MultiPersona`, as in the WebUI (with zero or one persona it is `DigiMatsuExecute_Practice` as before).
- In the SUMMARY view (`view=summary`) a turn is its question and its last answer. Send feedback to each entry's `sub_seq` and `answer_agent_file` (in a chain the last answer can come from another agent). Read Detail with `detail_sub_seq`.
- Deleting a turn, Memory Off and renaming return `409` while the session is running a turn (digest writing included): the running turn saves its own copy of the history over the change.
- The analytics (Compare Agents, Knowledge Utility and its interpretation), saving user-memory layers, the background-job list and Batch Test are not in the API.
- The API has no authentication, and it can rename and hide sessions and delete turns. Put authentication in front of it before exposing it.

#### Background runs (`/run_async` and `/jobs/{job_id}`)

`/run` holds one request open until the answer is ready. A Thinking or multi-persona turn can take minutes, and once it passes the proxy's limit in front (about 230 s on Azure App Service) the caller gets a `504` although the run carries on. `/run_async` returns at once and the run continues inside the server.

```bash
curl -s -X POST http://localhost:8899/run_async -H "Content-Type: application/json" \
  -d '{"service_info":{"SERVICE_ID":"DEMO"},"user_info":{"USER_ID":"U1"},"user_input":"Hello"}'
# → {"job_id": "540f67f1...", "session_id": "API20261115_121943_0", "state": "running", ...}

curl -s http://localhost:8899/jobs/540f67f1...
# running: {"state": "running", "elapsed_sec": 4,
#           "progress": {"status": "LOCKED", "message": "Running LLM", "message_code": "llm_running",
#                        "message_params": {}, "partial_response": "...", "error": ""}}
# done:    {"state": "done", "result": { same as the /run response }, ...}
```

- The session is locked when the request is accepted. Another request for the same session gets `429` (`/run` waits up to 60 s; `/run_async` does not wait).
- The job state is written to `TEMP_FOLDER/api/jobs/<job_id>.json`, not kept in process memory, so any gunicorn worker can answer the poll. Progress comes from the session's `status.yaml` (the same source the WebUI chat reads).
- The per-request folder holding attachments (`TEMP_FOLDER/api/<id>/`) is removed when the turn ends. Job files and left-over folders older than `API_JOB_RETENTION_HOURS` (`system.env`, default 24 h, 0 keeps them) are removed when the next job starts.
- Restarting the API process stops running jobs and leaves them `running`. A job still `running` after `progress.status` turned `UNLOCKED` has stopped.
- `progress.status` can stay `LOCKED` for a while after `done`: the digest is being written in the background.

### POST /run — Send a message

A single HTTP request completes one LLM execution and returns the response directly. The conversation continues when the same `session_id` is specified. For long turns, or to show progress, send the same input to `POST /run_async`.

If the same session is in execution (LOCKED), it waits up to 60 seconds and runs after release. On timeout, it returns `429`. Checking and writing LOCKED happen in one step under an OS file lock, so two requests for one session arriving together (two gunicorn workers, the WebUI and the API, ...) never both run (within one host; several hosts need a database lock on top). A LOCKED left by a process that died is taken over by the next turn once `status.yaml` has not changed for `SESSION_LOCK_STALE_SEC` (`setting.yaml`, default 3600 s, 0 disables).

**Request:**

```json
{
  "service_info": {"SERVICE_ID": "ServiceName", "SERVICE_DATA": {}},
  "user_info": {"USER_ID": "UserID", "USER_DATA": {}},
  "session_id": "SessionID",
  "session_name": "SessionName",
  "user_input": "Message body",
  "situation": {"TIME": "", "SITUATION": ""},
  "agent_file": "AgentFileName",
  "engine": "EngineName",
  "imagegen_engine": "ImageEngineName",
  "personas": ["E0001", "E0002"],
  "books": ["Digital MATSUMOTO System Guide"],
  "personality": {"LANGUAGE": "English", "SPEAKING_STYLE": "polite"},
  "stream_mode": true,
  "save_digest": true,
  "memory_use": true,
  "magic_word_use": false,
  "meta_search": true,
  "rag_query_gene": true,
  "web_search": false,
  "web_search_engine": "OpenAI",
  "web_search_guardrail": true,
  "thinking_mode": false,
  "max_thinking_turns": 1,
  "insert_citations": true,
  "cite_knowledge": false,
  "diagram_mode": false,
  "emphasis_mode": false,
  "user_memory": true,
  "user_memory_layers": ["persona", "nowaday", "history"],
  "session_summary_enabled": true,
  "session_summary_template": "## Customer\n- Company:\n- Contact:\n\n## Issues\n-\n\n## Next actions\n-",
  "attachments": [
    {"filename": "report.pdf", "content_base64": "JVBERi0x...", "content_type": "application/pdf"}
  ],
  "attachment_urls": ["https://example.com/spec.html"],
  "fetch_urls_from_input": false
}
```

**Basic parameters:**

| Parameter | Required | Default | Description |
|-----------|------|-----------|------|
| `service_info` | Yes | | Service identification (`SERVICE_ID` distinguishes services) |
| `user_info` | Yes | | User identification (`USER_ID` distinguishes users) |
| `user_input` | Yes | | The user's input message |
| `session_id` | | Auto-issued | Session ID. For LINE integration, specifying the LINE user ID continues the conversation |
| `session_name` | | Auto-generated | Session name. Left out, only a new session is named, from its first input (later turns keep the current name) |
| `agent_file` | | `API_AGENT_FILE` | The agent to use (e.g., `agent_10Sample.json`) |
| `engine` | | Agent's DEFAULT | LLM engine name (e.g., `Gemini-3.5-Flash`). Specify a name defined in the agent's ENGINE.LLM |
| `imagegen_engine` | | Agent's DEFAULT | Image-generation engine name (a name in ENGINE.IMAGEGEN) |
| `situation` | | `{"TIME":"","SITUATION":""}` | Date/time / situation settings. If `TIME` is empty, executes without date/time |

**Execution settings (Exec Setting):**

API default values are used for omitted parameters. When the agent has `EXECUTION_DEFAULTS`, those values win over the API defaults (as in the WebUI). These correspond to the WebUI's Exec Setting.

| Parameter | API default | Description |
|-----------|-------------|------|
| `stream_mode` | `true` | Streaming mode |
| `save_digest` | `true` | Save the conversation digest |
| `memory_use` | `true` | Reference the conversation history |
| `memory_save` | `true` | Save this turn to the history |
| `memory_similarity` | `false` | Pick conversation history by similarity (the WebUI's Memory Similarity) |
| `magic_word_use` | `false` | Habit switching by MAGIC_WORD |
| `meta_search` | `true` | Metadata search (date extraction) |
| `rag_query_gene` | `true` | Query generation for RAG search |
| `web_search` | `false` | Web search (when `true`, searches with the engine specified by `web_search_engine`) |
| `web_search_engine` | `WEB_SEARCH_DEFAULT` in `setting.yaml` | Web search engine (`Perplexity` / `OpenAI` / `Google`, ...). An engine not in `WEB_SEARCH_ENGINES_AVAILABLE` is replaced by the default (as in the WebUI). Not used when `web_search` is `false` |
| `web_search_guardrail` | `true` | Wrap web-search results in a "reference material" instruction that keeps the LLM's persona and conversation context in charge. Set `false` to pass the raw snippet through unwrapped |
| `web_search_max_queries` | the agent's `EXECUTION_DEFAULTS`, then `WEB_SEARCH_MAX_QUERIES` in `setting.yaml` (4) | Searches a broad question may use: one overview plus searches by theme, in parallel (1–6). `1` = always one search. Only with Thinking Mode on. The limit is `web_search.max_queries_limit` in `chat_options` |
| `private_mode` | `false` | Private Mode. When `true`, RAG data with `private: true` is excluded from search |
| `personas` | (unset) | Persona ids (from `chat_options`' `orgs[].personas`). Two or more run in parallel and the turn holds one answer per persona. Ids not found come back in `personas_ignored`. The agent's initial selection (`EXECUTION_DEFAULTS.PERSONAS_SELECTED`) is in `chat_options`' `orgs[].initial_persona_ids`; it is not applied when `personas` is omitted, and everyone in the ORG is then a candidate for the auto-select. When given, only those personas are candidates |
| `org` | The agent's first ORG | The ORG to find the personas in (`chat_options`' `orgs[].org`). Left out, the agent's ORGs are searched in order |
| `books` | (unset) | `RAG_NAME`s of BOOKs to add to this turn (the WebUI's BOOK). Inactive or unknown names come back in `books_ignored` |
| `include_query` | `false` | When the previous turn ran several personas, put their answers ahead of the input (RAG still searches with the bare question). The WebUI's Include Query |
| `personality` | (unset) | `PERSONALITY` overrides (`LANGUAGE` / `SPEAKING_STYLE` / `CHARACTER` / `BIG5`, ...), merged onto the agent JSON |
| `overwrite_items` | `{}` | Any other agent-setting override (HABIT / KNOWLEDGE ... given directly) |
| `skills` | (unset) | SKILL names to run this turn. **Left unset, the agent's own `SKILL.TOOLS.<name>.DEFAULT: true` entries apply** — the same set the WebUI's Skills picker opens with. Passing it replaces that selection for the turn (`[]` runs none). Unknown names do not run and come back in `skills_ignored`. As in the WebUI, picking a flag SKILL (`cite_knowledge` / `diagram_mode` / `emphasis_mode` / `match_input_language`) sets its flag and picking a `WebSearch` skill turns web search on (an explicit flag field of the same name wins) |
| `skill` | (unset) | One extra SKILL to run on top, the API form of the WebUI's `/<name>`. It adds to `skills` rather than replacing it |
| `thinking_mode` | the agent's `THINKING.MODE` | Thinking Mode. When `true`, the AI analyzes the question and dynamically decides Habit / Web search / RAG query generation / Book addition / SKILLs |
| `thinking_targets` | the agent's `THINKING.TARGETS` | Labels for what Thinking may decide (`Habit` / `Web Search` / `RAG Query` / `Books` / `Skills` / `Personas`). With `Skills` included, a BEFORE skill that is on only because of its `DEFAULT` runs only when Thinking keeps it |
| `max_thinking_turns` | the agent's `THINKING.MAX_TURNS` | Upper bound on Thinking iterations (auto-clamped to 1–5). With 2+ turns, if Thinking returns `sufficient=false` a reserve web search runs and feeds the next Thinking turn. Only meaningful when `thinking_mode=true` |
| `max_personas` | (unset) | Cap for PersonaSelector (only meaningful when the practice uses `PERSONAS="THINKING"`) |
| `personas_all` | the agent's `EXECUTION_DEFAULTS.PERSONAS_ALL` (`false` without it) | `true` skips the automatic pick: every persona in `personas` (the whole ORG when omitted) answers. `max_personas` is not used |
| `personas_mode` | The agent's `EXECUTION_DEFAULTS.PERSONAS_MODE` (else `INDEPENDENT`) | How the personas answer: `INDEPENDENT` (parallel, none sees the others) / `SEE_OTHERS` (one by one, reading earlier answers) / `DISCUSSION` (in rounds) / `FREE_TALK` (speaker drawn each time). `discussion_max_rounds` (DISCUSSION, default 2, 1-10) / `discussion_max_remarks` (FREE_TALK, default 6, 2-30) / `discussion_speaker_bias` (FREE_TALK, default 1.0, 0-3) / `discussion_max_tokens` (default 0 = none) / `discussion_rules` (omitted: built-in rules, `""`: none) apply only to discussions |
| `match_input_language` | (unset) | Reply in the language the user wrote in, overriding `PERSONALITY.LANGUAGE`. Selecting the same-named flag skill through `skills` has the same effect |
| `insert_citations` | `true` | Insert `[N]` citation markers into the response body and append a `## Reference Info` section listing Web / Book sources |
| `cite_knowledge` | `false` | After the response, a dedicated selector agent (`agent_58KnowledgeUsageSelector.json`) decides which KNOWLEDGE chunks were actually referenced and appends a `## Reference Knowledge` section (Knowledge Utility scores included) |
| `diagram_mode` | `false` | Ask the LLM to use Markdown tables and Mermaid diagrams (```mermaid) inside the explanation |
| `emphasis_mode` | `false` | Ask the LLM to emphasise key points in **bold** and organise long answers with headings and bullet lists |
| `user_memory` | (unspecified) | Whether to use User Memory (information about the dialogue partner). `true` = all layers ON / `false` = all Off / unspecified = follows `Allowed["User Memory Layers"]` in `users.json` (or `USER_MEMORY_DEFAULT_LAYERS` if absent) |
| `user_memory_layers` | (unspecified) | Explicitly specify enabled layers (subset of `["persona","nowaday","history"]`, `[]` to turn all off). When specified, takes priority over `user_memory`. Invalid layer names are ignored |
| `session_summary_enabled` | (unspecified) | Toggle the session summary feature inline. When set, the value is written to `status.yaml` and takes effect starting on the same turn. Unspecified = keep whatever the session already has |
| `session_summary_template` | (unspecified) | Session summary template (Markdown). When set, written to `status.yaml`. Fetch presets from `GET /session_summary_presets` |

> User Memory injection is enabled only when `memory_use=true` (the API default) and at LLM execution time (even if `user_memory` is specified, it is not injected if `memory_use=false`). When enabled, the User Memory text is also included as input to RAG search query generation.

**Response:**

```json
{
  "session_id": "API_TEST_001",
  "session_name": "(User:TestUser) Question about AI",
  "seq": "3",
  "sub_seq": "1",
  "response": "Agent response text",
  "response_display": "Agent response text\n\n## Reference Info\n...\n\n## Mood Score\n\n...",
  "ref_sections": "## Reference Info\n...",
  "skills": {
    "refine_expression": {"phase": "AFTER", "merge": "REPLACE", "order": 20,
                           "text": "...", "model": "...", "prompt_token": 820, "response_token": 310},
    "mood_score": {"phase": "AFTER", "merge": "APPEND", "order": 10,
                    "header": "## Mood Score", "text": "..."}
  },
  "attachments_processed": [
    {"filename": "report.pdf", "size_bytes": 128432, "content_type": "application/pdf", "source": "base64"}
  ],
  "references": {
    "knowledge": [
      {"title": "AI Ethics Guide", "rag_name": "ethics_docs", "chunk_id": "ethics_001",
       "category": "AI", "snippet": "...", "similarity_prompt": 0.82, "similarity_response": 0.91}
    ],
    "page_index": [
      {"title": "Ch.1", "rag_name": "guide_pages", "page_id": "p001",
       "summary": "Intro to system", "category": "Manual"}
    ],
    "web": {
      "engine": "OpenAI", "model": "gpt-4.1-mini",
      "search_text": "AI ethics 2026", "duration_sec": 2.3,
      "urls": [{"title": "NYT: AI Ethics", "url": "https://...", "date": "2026-03-01"}]
    },
    "user_memory": [{"log": "...", "similarity_response": 0.62}]
  }
}
```

> `response` is the **saved answer of record**. The AFTER phase runs once the stream has already been
> drained, so the reply is read back from the stored turn: that is what carries the body a
> `MERGE: "REPLACE"` skill (`refine_expression` and friends) rewrote, and the injected citation markers.
>
> `MERGE: "APPEND"` output never enters `response.text` — it arrives under `skills`, so memory, digests
> and analytics do not mistake it for the agent's own words. Use `response_display` for the same text the
> WebUI shows.
>
> The reference sections shown under an answer (`## Reference Info` / `## Reference Knowledge`) stay out of
> `response` for the same reason and arrive in `ref_sections` (empty when there are none). Only the inline
> citation markers such as `[1]` remain in `response`. `response_display` is the answer, then the reference
> sections, then APPEND skill output.
>
> An unknown name passed in `skills` / `skill` comes back in `skills_ignored` (the key is absent when none were). `personas` / `books` likewise come back in `personas_ignored` / `books_ignored`.
>
> `seq` / `sub_seq` are where the answer of record was saved (`null` with `memory_save=false`); use them with `POST /feedback` and `/sessions/{id}/turns/{seq}/...`. `answers` holds every answer of the turn (several with multiple personas or a chain; each with `sub_seq` / `name` / `persona_name` / `response` / `response_display` / `images`).

> `attachments_processed` is an empty array (`[]`) when the request has no attachments.
>
> `references` groups everything the agent touched on this turn. When the agent didn't hit any RAG source, the arrays / objects come back empty. Items carrying `similarity_response` power the demo UI's References drawer, which colours them by rank (strong / medium / mild).

### File attachments (`attachments` / `attachment_urls` / `/run_multipart`)

Files can be passed as context to the LLM via the same path the WebUI uses (forwarded as `in_contents=` to `DigiMatsuExecute_Practice`). Three intake channels are supported and can be mixed in a single request.

| Channel | Endpoint | Format | Use case |
|---------|----------|--------|----------|
| `attachments` | `POST /run` | Base64-encoded inside JSON | Small–medium files (<25 MB each), simple JSON clients |
| `files` (UploadFile) | `POST /run_multipart` | `multipart/form-data` | Larger files, form-based clients, when base64 overhead is unwelcome |
| `attachment_urls` | `POST /run` / `POST /run_multipart` | List of URLs | Server-side fetch (via `DigiM_UrlFetch`) |

**Shared behavior**:

- Up to **20 files per request, 25 MB per file** on the JSON path
- Filenames are normalised to their basename to block path traversal (`../evil/../etc/passwd` → `passwd`)
- Same-request name collisions get an auto-suffix: `report (1).pdf`, `(2)…`
- Staging path: `TEMP_FOLDER/api/<uuid-16>/` — one per request, kept separate from the WebUI's temp folder
- The response's `attachments_processed` lists what the server accepted with filename, byte size, and source (`base64` / `multipart` / `url` / `user_input_url`)
- Readable formats are the same as WebUI attachments: text (txt / md / csv / json / vtt), HTML (only the body text and tables are kept), PDF / docx / pptx / xlsx, images, mp3, and source / config files (py / js / ts / java / go / sql / yaml, etc.; passed as code blocks, with only the cells kept from ipynb; the list is `DigiM_Util.CODE_FILE_EXTS`)

**`fetch_urls_from_input` (WebUI parity)**:

When `true`, `http(s)://…` URLs found inside `user_input` are automatically fetched and attached — same behavior as the WebUI's [Auto URL fetching (as attachments)](#auto-url-fetching-as-attachments) flow.

**Per-attachment schema (`attachments[]`)**:

| Field | Required | Description |
|-------|----------|-------------|
| `filename` | Yes | Display / on-disk name. Only the basename is kept (path separators stripped) |
| `content_base64` | Yes | Standard base64 of the file bytes (no `data:` prefix) |
| `content_type` | | Informational; downstream code infers type from the filename extension |

### Session Summary API (`/sessions/{id}/summary` / `/session_summary_presets`)

WebUI and API share the same `status.yaml`, so summary state is transparent across both. See [Session Summary](#session-summary-user-defined-session-dossier) for the feature description.

**GET `/sessions/{session_id}/summary` — read current state**

```bash
curl -s http://localhost:8899/sessions/API20260702_XXX/summary
```

Response:
```json
{
  "session_id": "API20260702_XXX",
  "enabled":    true,
  "template":   "## Customer\n- Company:\n- Contact:\n\n## Issues\n-",
  "content":    "## Customer\n- Company: ABC Corp\n- Contact: Ms. Tanaka\n\n## Issues\n- Efficiency",
  "updated_at": "2026-07-02 14:32:11"
}
```

- `enabled` — feature toggle
- `template` — currently stored template
- `content` — most recent LLM-generated summary body
- `updated_at` — last content update time

**POST `/sessions/{session_id}/summary` — change settings**

Both `enabled` and `template` are `Optional`; sending only one preserves the other.

```bash
# Apply the "Customer Interview" preset and enable
curl -X POST http://localhost:8899/sessions/API20260702_XXX/summary \
  -H "Content-Type: application/json" \
  -d '{
    "enabled": true,
    "template": "## Customer info\n- Company:\n- Contact:\n\n## Issues\n-\n\n## Next actions\n-"
  }'

# Temporarily disable (template is preserved)
curl -X POST http://localhost:8899/sessions/API20260702_XXX/summary \
  -H "Content-Type: application/json" \
  -d '{"enabled": false}'
```

> `content` cannot be set here (owned by the background updater). Changing the template regenerates the body on the next turn.

**GET `/session_summary_presets` — list preset templates**

```bash
curl -s http://localhost:8899/session_summary_presets
```

Response:
```json
{
  "presets": [
    {"name": "None",         "description": "Empty template...",      "template": ""},
    {"name": "顧客ヒアリング",  "description": "Customer interview...", "template": "..."},
    {"name": "課題整理",       "description": "Issue triage...",       "template": "..."},
    {"name": "進捗管理",       "description": "Progress tracking...", "template": "..."},
    {"name": "タスク管理",     "description": "Task tracking...",     "template": "..."},
    {"name": "会議メモ",       "description": "Meeting notes...",     "template": "..."},
    {"name": "研究ログ",       "description": "Research log...",      "template": "..."}
  ]
}
```

Add or edit presets in [`user/common/mst/session_summary_presets.json`](user/common/mst/session_summary_presets.json) — no server restart required; changes are picked up on the next API call.

**Inline usage (one-shot enable via `/run`)**

Include `session_summary_enabled` / `session_summary_template` in the `/run` payload to activate the feature on the very same turn — handy for stateless clients (LINE bot etc.):

```bash
curl -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "DEMO"},
    "user_info":    {"USER_ID": "DemoUser"},
    "user_input":   "Meeting with Ms. Tanaka at ABC Corp. Budget: 1M JPY.",
    "agent_file":   "agent_10Sample.json",
    "session_summary_enabled": true,
    "session_summary_template": "## Customer\n- Company:\n- Contact:\n\n## Budget\n-"
  }'
```

The first call writes to `status.yaml`; subsequent turns get auto-injection and auto-update.

### Execution examples

```bash
# Health check
curl -s http://localhost:8899/health

# List agents
curl -s http://localhost:8899/agents | python3 -m json.tool --no-ensure-ascii

# Send message (new session)
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_001",
    "user_input": "Hello, please introduce yourself.",
    "agent_file": "agent_10Sample.json"
  }' | python3 -m json.tool --no-ensure-ascii

# Continue the conversation in the same session
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_001",
    "user_input": "Tell me about the future of AI",
    "agent_file": "agent_10Sample.json"
  }' | python3 -m json.tool --no-ensure-ascii

# Run with a specific engine
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_002",
    "user_input": "Tell me about quantum computers",
    "agent_file": "agent_10Sample.json",
    "engine": "Gemini-3.5-Flash"
  }' | python3 -m json.tool --no-ensure-ascii

# Run with all parameters explicitly set to defaults
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_001",
    "user_input": "Hello",
    "agent_file": "agent_10Sample.json",
    "engine": "",
    "situation": {"TIME": "", "SITUATION": ""},
    "stream_mode": true,
    "save_digest": true,
    "memory_use": true,
    "magic_word_use": false,
    "meta_search": true,
    "rag_query_gene": true,
    "web_search": false,
    "web_search_engine": "OpenAI",
    "web_search_guardrail": true,
    "thinking_mode": false,
    "max_thinking_turns": 1,
    "insert_citations": true,
    "cite_knowledge": false,
    "diagram_mode": false,
    "emphasis_mode": false
  }' | python3 -m json.tool --no-ensure-ascii

# Lightweight execution (RAG query generation OFF + meta search OFF)
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_003",
    "user_input": "Hello",
    "agent_file": "agent_10Sample.json",
    "rag_query_gene": false,
    "meta_search": false
  }' | python3 -m json.tool --no-ensure-ascii

# Without conversation history (one-shot question mode)
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "user_input": "Please introduce yourself",
    "agent_file": "agent_10Sample.json",
    "memory_use": false,
    "save_digest": false
  }' | python3 -m json.tool --no-ensure-ascii

# Explicitly enable User Memory (example using only Persona + History)
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "USER0001", "USER_DATA": {}},
    "user_input": "Make a suggestion taking my recent interests into account",
    "agent_file": "agent_10Sample.json",
    "user_memory_layers": ["persona", "history"]
  }' | python3 -m json.tool --no-ensure-ascii

# Explicitly disable User Memory (user_memory=false turns everything off)
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "USER0001", "USER_DATA": {}},
    "user_input": "Explain from a general perspective",
    "agent_file": "agent_10Sample.json",
    "user_memory": false
  }' | python3 -m json.tool --no-ensure-ascii

# Session list (filtered by user)
curl -s "http://localhost:8899/sessions?user_id=TestUser" | python3 -m json.tool --no-ensure-ascii

# Session history
curl -s http://localhost:8899/sessions/API_TEST_001 | python3 -m json.tool --no-ensure-ascii

# Session summary state
curl -s http://localhost:8899/sessions/API_TEST_001/summary | python3 -m json.tool --no-ensure-ascii

# Session summary presets
curl -s http://localhost:8899/session_summary_presets | python3 -m json.tool --no-ensure-ascii

# Enable session summary + set template
curl -s -X POST http://localhost:8899/sessions/API_TEST_001/summary \
  -H "Content-Type: application/json" \
  -d '{
    "enabled": true,
    "template": "## Customer info\n- Company:\n- Contact:\n\n## Issues\n-\n\n## Next actions\n-"
  }' | python3 -m json.tool --no-ensure-ascii

# Inline enable + chat (first call persists to status.yaml)
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "user_input": "Meeting with Ms. Tanaka at ABC Corp. Budget: 1M JPY.",
    "agent_file": "agent_10Sample.json",
    "session_summary_enabled": true,
    "session_summary_template": "## Customer\n- Company:\n- Contact:\n\n## Budget\n-"
  }' | python3 -m json.tool --no-ensure-ascii

# Engine list (LLM / IMAGEGEN engines selectable by an agent)
curl -s http://localhost:8899/agents/agent_10Sample.json/engines | python3 -m json.tool --no-ensure-ascii

# Web search engine list
curl -s http://localhost:8899/web_search_engines | python3 -m json.tool --no-ensure-ascii

# Verify feedback settings (feedback items / categories accepted by the agent)
curl -s http://localhost:8899/agents/agent_10Sample.json/feedback | python3 -m json.tool --no-ensure-ascii

# Submit feedback (feedback against the seq=1, sub_seq=1 turn)
curl -s -X POST http://localhost:8899/feedback \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "API_TEST_001",
    "agent_file": "agent_10Sample.json",
    "seq": "1",
    "sub_seq": "1",
    "feedbacks": {
      "name": "Feedback",
      "memo": {"visible": true, "flg": true, "memo": "Helpful", "category": "AI"}
    }
  }' | python3 -m json.tool --no-ensure-ascii

# Run with an attachment (base64-encoded inside the JSON body → POST /run)
B64=$(base64 -w0 report.pdf)
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_ATTACH_001",
    "user_input": "Please summarize this report",
    "agent_file": "agent_10Sample.json",
    "attachments": [
      {"filename": "report.pdf", "content_base64": "'"$B64"'", "content_type": "application/pdf"}
    ]
  }' | python3 -m json.tool --no-ensure-ascii

# Run with attachments (multipart/form-data → POST /run_multipart)
curl -s -X POST http://localhost:8899/run_multipart \
  -F 'data={"service_info":{"SERVICE_ID":"API_TEST","SERVICE_DATA":{}},"user_info":{"USER_ID":"TestUser","USER_DATA":{}},"session_id":"API_TEST_ATTACH_002","user_input":"Compare these two files","agent_file":"agent_10Sample.json"};type=application/json' \
  -F 'files=@report.pdf' \
  -F 'files=@sales.csv' | python3 -m json.tool --no-ensure-ascii

# Attachment URLs (server-side fetch → passed as attachments)
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_ATTACH_003",
    "user_input": "Give me the gist of this page",
    "agent_file": "agent_10Sample.json",
    "attachment_urls": ["https://example.com/spec.html"]
  }' | python3 -m json.tool --no-ensure-ascii

# Auto-fetch URLs found inside user_input (WebUI parity)
curl -s -X POST http://localhost:8899/run \
  -H "Content-Type: application/json" \
  -d '{
    "service_info": {"SERVICE_ID": "API_TEST", "SERVICE_DATA": {}},
    "user_info": {"USER_ID": "TestUser", "USER_DATA": {}},
    "session_id": "API_TEST_ATTACH_004",
    "user_input": "Read https://example.com/blog and list the key points",
    "agent_file": "agent_10Sample.json",
    "fetch_urls_from_input": true
  }' | python3 -m json.tool --no-ensure-ascii
```

> In HTTPS environments, read `http://localhost:8899` as `https://your-domain.com/api`. LLM execution takes 10-30 seconds, so beware of timeouts.

### LINE integration usage example

Image of a call from a LINE Messaging API webhook.

```python
# LINE Webhook -> FastAPI call example
import requests

def handle_line_message(line_user_id, message_text):
    response = requests.post("https://your-domain.com/api/run", json={
        "service_info": {"SERVICE_ID": "LINE", "SERVICE_DATA": {}},
        "user_info": {"USER_ID": line_user_id, "USER_DATA": {}},
        "session_id": line_user_id,  # Use the LINE user ID as the session ID
        "user_input": message_text,
        "agent_file": "agent_10Sample.json"
    }, timeout=120)
    return response.json()["response"]
```
