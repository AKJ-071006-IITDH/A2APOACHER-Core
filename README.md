# TalentVector (A2APOACHER)

**AI-Powered GitHub Talent Sourcing Agent** — built on the **A2A (Agent-to-Agent) Protocol**.

Give it a job description in plain English. It searches GitHub for matching developers, scores their open-source footprint using a log-normalized multi-metric formula, and returns the top N candidates (you choose how many) — all via a single API call.

Built by **Team Banana Bullies**: Aayush Kumar Jha, Aditya Raj Singh Digari, Kunal Phulwani & Vikas Rav.

---

## Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [How It Works — The 3-Phase Pipeline](#how-it-works--the-3-phase-pipeline)
- [Intent Classification (Conversational AI)](#intent-classification-conversational-ai)
- [Scoring Mechanism](#scoring-mechanism)
- [Getting Started](#getting-started)
- [Usage](#usage)
- [Docker Deployment](#docker-deployment)
- [A2A Agent Card](#a2a-agent-card)
- [Environment Variables](#environment-variables)
- [Tech Stack](#tech-stack)

---

## Features

- **Natural-language input** — paste an entire JD or just describe what you need.
- **LLM-powered JD parsing** — GPT-4o extracts role titles, mandatory skills, experience, and location via structured output.
- **Live GitHub sourcing** — searches the GitHub Users API by language and location.
- **Log-normalized scoring** — evaluates candidates on 5 metrics (stars, forks, top repo, OSS contributions, activity) with diminishing-returns scaling.
- **Dynamic candidate count** — specify how many top candidates you want in your prompt (e.g. "find top 5…"); defaults to 10 if not mentioned.
- **Intent classification** — distinguishes conversational messages (greetings, questions about the agent) from actual sourcing requests, so the agent responds naturally without hallucinating fake candidate results.
- **Creator awareness** — knows it was built by Team Banana Bullies and responds appropriately when asked about its creators.
- **A2A Protocol compliant** — exposes a JSON-RPC 2.0 `message/send` endpoint conforming to the A2A spec (v0.2.9).
- **CLI mode** — run the full pipeline from the command line without starting a server.
- **Docker-ready** — includes `Dockerfile` and `docker-compose.yml` for containerised deployment.

---

## Architecture

```
User Message
     │
     ▼
┌──────────────────────┐
│  Intent Classifier    │  ← LLM decides: SOURCING or CONVERSATION
│  (GPT-4o)            │
└──────┬───────────────┘
       │
  CONVERSATION?──► Friendly chat response (no pipeline, no fake data)
       │
   SOURCING ▼
┌──────────────────────┐
│  Phase 1: Extract JD │  ← LLM structured output → JobProfile
└──────┬───────────────┘
       ▼
┌──────────────────────┐
│  Phase 2: GitHub     │  ← GitHub Search API → raw candidate list
│  Sourcer (Agent 1)   │
└──────┬───────────────┘
       ▼
┌──────────────────────┐
│  Phase 3: GitHub     │  ← GitHub Repos API → scored & ranked top N
│  Evaluator (Agent 2) │
└──────────────────────┘
       │
       ▼
   Top N Candidates (formatted response)
```

Built as a **LangGraph StateGraph** with three sequential nodes.

---

## Project Structure

```
├── AgentCard.json          # A2A protocol agent card (capabilities, skills, metadata)
├── docker-compose.yml      # Docker Compose config
├── Dockerfile              # Container image definition
├── requirements.txt        # Python dependencies
├── README.md               # This file
└── src/
    ├── __init__.py
    ├── __main__.py          # Entry point: FastAPI A2A server + CLI mode
    ├── agent.py             # LangGraph workflow, intent classifier, run_workflow()
    ├── models.py            # Pydantic models: JobProfile, Candidate, WorkflowState
    └── tools.py             # LangChain tools: GitHub search + scoring engine
```

---

## How It Works — The 3-Phase Pipeline

### Phase 1: JD Extraction (`agent.py → phase_1_extract_jd`)

The LLM (GPT-4o) parses the raw JD text into a structured `JobProfile`:

| Field | Type | Description |
|-------|------|-------------|
| `role_titles` | `List[str]` | Primary title and equivalent roles |
| `mandatory_skills` | `List[str]` | Required hard skills / languages |
| `min_experience` | `int` | Minimum years of experience |
| `location` | `str` | Target country or city |

### Phase 2: GitHub Sourcing (`tools.py → search_github_candidates`)

Queries the **GitHub Search Users API** using the first mandatory skill as the language filter and the target location:

```
GET https://api.github.com/search/users?q=language:{skill} location:{location}&per_page=15
```

For each result, fetches the detailed user profile to extract their real name and company.

### Phase 3: GitHub Evaluation (`tools.py → calculate_github_score`)

For each candidate, fetches up to 100 repositories and computes a **capability score (0–100)** using five weighted components with logarithmic normalization. The pipeline then returns the **top N** candidates (where N is extracted from the user's prompt, defaulting to 10). See [Scoring Mechanism](#scoring-mechanism) below.

> **Upper-cap limit:** The GitHub Search API returns a maximum of **100 users per query**, and the fetch size is controlled by the `MAX_CANDIDATES` environment variable (default: **15**). This means:
> - The effective upper limit on candidates you can request is **100** (GitHub API hard cap).
> - To support larger requests, set `MAX_CANDIDATES=100` in your `.env` file.
> - Each candidate requires 1–2 additional API calls for evaluation (profile + repos), so requesting 100 candidates will be noticeably slower than the default 15.
> - GitHub's authenticated rate limit is **5,000 requests/hour**; 100 candidates ≈ 200 requests, well within the limit but worth noting for repeated runs.

---

## Intent Classification (Conversational AI)

Before running the sourcing pipeline, every incoming message passes through an **LLM-based intent classifier** that categorises it as:

| Intent | Triggers Pipeline? | Examples |
|--------|-------------------|----------|
| **SOURCING** | Yes | *"Find top 5 ML engineers in India"*, *"Source 20 React developers in London"* |
| **CONVERSATION** | No | *"Hello"*, *"How do you score candidates?"*, *"Who created you?"* |

**CONVERSATION** messages receive a natural, helpful response from the LLM — without fabricating any GitHub profiles or candidate data.

Classification rules:
- **SOURCING** requires an explicit request to *find/search/recruit* candidates, containing a JD, skill list, or hiring instruction.
- **CONVERSATION** covers everything else: greetings, questions about the agent, general knowledge, follow-ups, small talk.
- Questions *about* candidates or scoring (not requesting a new search) are classified as CONVERSATION.
- Questions about the agent's creators/owners are classified as CONVERSATION and answered with Team Banana Bullies' details.

---

## Scoring Mechanism

### Components (total: 100 points)

| Component | Raw Metric | Reference (R) | Max Points (M) | Weight |
|-----------|-----------|---------------|----------------|--------|
| **Star Score** | Total stars across all repos | 10,000 | 30 | 30% |
| **Fork Score** | Total forks across all repos | 5,000 | 20 | 20% |
| **Top Repo Score** | Stars on the single highest-starred repo | 5,000 | 20 | 20% |
| **OSS Score** | Number of forked repos (proxy for OSS contributions) | 50 | 15 | 15% |
| **Activity Score** | Total public repository count | 100 | 15 | 15% |

### Log Normalization Formula

Each component is scored using a logarithmic diminishing-returns formula:

```
                    ln(1 + v)
score(v, R, M) = min( ────────── × M,  M )
                    ln(1 + R)
```

Where:
- **v** = raw metric value (e.g. total stars)
- **R** = reference value — the "soft ceiling" for that component
- **M** = maximum points for that component

If **v ≤ 0**, the score is **0**.

**Properties:**
- **Diminishing returns** — logarithmic scaling means going from 0→100 stars gains far more points than going from 9,900→10,000.
- **Soft cap** — the `min(…, M)` clamp ensures no component exceeds its budget.
- **Final score** = sum of all five components, clamped to **[0, 100]**.

### Example Calculation

For a user with **500 total stars** (component: Star Score, R=10000, M=30):

```
star_score = ln(501) / ln(10001) × 30
           = 6.216 / 9.211 × 30
           ≈ 20.25 out of 30
```

---

## Getting Started

### Prerequisites

- Python 3.10+
- An **OpenAI API key** (for GPT-4o)
- A **GitHub Personal Access Token**

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment

Create a `.env` file in the project root:

```env
OPENAI_API_KEY=sk-...
GITHUB_TOKEN=ghp_...
LLM_MODEL=gpt-4o          # optional, defaults to gpt-4o
MAX_CANDIDATES=15          # optional, defaults to 15
```

### 3. Run the Server

```bash
python -m src --host 0.0.0.0 --port 5000
```

---

## Usage

### A2A Server (JSON-RPC 2.0)

**Sourcing request (with custom candidate count):**

```bash
curl -X POST http://localhost:5000/ \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "message/send",
    "params": {
      "message": {
        "role": "user",
        "parts": [
          {"kind": "text", "text": "Find top 5 senior Python developers in Germany with ML experience"}
        ]
      }
    }
  }'
```

**Conversational message (no sourcing triggered):**

```bash
curl -X POST http://localhost:5000/ \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": "2",
    "method": "message/send",
    "params": {
      "message": {
        "role": "user",
        "parts": [
          {"kind": "text", "text": "Hi! How do you score candidates?"}
        ]
      }
    }
  }'
```

This returns a friendly explanation instead of running the pipeline.

**Health check:**

```bash
curl http://localhost:5000/
# → {"status": "ok", "agent": "A2APOACHER Sourcing Agent"}
```

### CLI Mode

```bash
python -m src --cli -j "Senior Python developer, 5+ years ML experience" -l "India"
```

With custom candidate count:

```bash
python -m src --cli -j "Senior Python developer, 5+ years ML experience" -l "India" -n 5
```

Or from a file:

```bash
python -m src --cli -f job_description.txt -l "Germany"
```

> **Note:** CLI mode runs the pipeline directly and does not include intent classification.

---

## Docker Deployment

### Build & Run

```bash
docker build -t my-awesome-agent .
```

Set your API keys and run the container:

```bash
export OPENAI_API_KEY=your_openai_api_key_here
export GITHUB_TOKEN=your_github_token_here
docker run -p 5000:5000 -e OPENAI_API_KEY=$OPENAI_API_KEY -e GITHUB_TOKEN=$GITHUB_TOKEN my-awesome-agent
```

Alternatively, pass all environment variables from your `.env` file in one go:

```bash
docker run -p 5000:5000 --env-file .env my-awesome-agent
```

### Test with curl

**Conversational message (no sourcing triggered):**

```bash
curl -X POST http://localhost:5000/ \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": "test-1",
    "method": "message/send",
    "params": {
      "message": {
        "role": "user",
        "parts": [{"kind": "text", "text": "Hello, can you help me?"}]
      }
    }
  }'
```

**Sourcing request:**

```bash
curl -X POST http://localhost:5000/ \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": "test-2",
    "method": "message/send",
    "params": {
      "message": {
        "role": "user",
        "parts": [{"kind": "text", "text": "Find senior Python developers in Germany with ML experience"}]
      }
    }
  }'
```

### Docker Compose

```bash
# Create the external network first (if not already created)
docker network create agents-net

docker-compose up --build
```

The `docker-compose.yml` automatically passes through all environment variables from your `.env` file and connects to an `agents-net` Docker network for multi-agent communication.

---

## A2A Agent Card

The agent exposes an `AgentCard.json` compliant with A2A protocol v0.2.9:

| Field | Value |
|-------|-------|
| Name | A2APOACHER Sourcing Agent |
| Version | 1.0.0 |
| Transport | JSON-RPC 2.0 |
| Streaming | No |
| Push Notifications | No |
| Input/Output | `text/plain` |
| Skill | `source-candidates` — extract skills from JD, search GitHub, return scored candidates |

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `OPENAI_API_KEY` | Yes | — | OpenAI API key for GPT-4o |
| `GITHUB_TOKEN` | Yes | — | GitHub personal access token |
| `LLM_MODEL` | No | `gpt-4o` | LLM model name |
| `MAX_CANDIDATES` | No | `15` | Max candidates to fetch from GitHub search |

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Orchestration | **LangGraph** (StateGraph) |
| LLM | **OpenAI GPT-4o** via LangChain |
| Data Models | **Pydantic v2** |
| API Server | **FastAPI** + **Uvicorn** |
| GitHub Integration | **GitHub REST API v3** |
| Protocol | **A2A (Agent-to-Agent) JSON-RPC 2.0** |
| Containerisation | **Docker** + **Docker Compose** |
