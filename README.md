# NetAssist — Enterprise Hybrid Intelligence Platform

> **Built during my AI Engineering Internship at NETSOL Technologies (Jul–Aug 2026)**  
> A production-grade enterprise AI copilot combining **LangGraph** multi-intent orchestration, **ChromaDB** semantic vector search, **self-correcting Text-to-SQL** with AST security guardrails, automated **Playwright SHA-256 delta-sync crawling**, multi-format document Q&A, and automated sales lead capture.

---

## Architecture Overview

```
User Query / File Upload (.pdf, .docx, .txt)
                    │
                    ▼
        ┌───────────────────────┐
        │   FastAPI REST Layer  │  /api/v1/chat · /api/v1/chat/file
        └───────────┬───────────┘
                    ▼
        ┌───────────────────────┐
        │   1. intentRouter     │  Classifies: SQL | VECTOR | HYBRID | FILE | OUT_OF_DOMAIN
        └───────────┬───────────┘
        ┌───────────┼──────────────────┐
        ▼           ▼                  ▼
  [SQL / HYBRID]  [VECTOR]       [FILE / OOD]
        │           │                  │
        ▼           │                  │
 2. semanticMapper  │                  │
  ("HR" → "HC")     │                  │
        │           ▼                  │
        │    3. vectorRetriever        │
        │     (ChromaDB Cosine)        │
        ▼           │                  │
 4. sqlGenerator ◄──┘ (HYBRID merges)  │
        │                              │
        ▼                              │
 5. sqlExecutor                        │
  • SQLGlot AST SELECT-only check      │
  • Read-only SQLite URI (?mode=ro)    │
  • Auto self-correction retry loop    │
        │                              │
        └───────────┬──────────────────┘
                    ▼
        ┌───────────────────────┐
        │ 6. responseSynthesizer│  + Per-call token & cost telemetry (LLMUsageLog)
        └───────────┬───────────┘  + Lead capture routing (Resend API / SMTP)
                    ▼
            Branded Web UI
```

*(Full file-by-file technical breakdown available in [`PROJECT_ARCHITECTURE_AND_PIPELINE.md`](./PROJECT_ARCHITECTURE_AND_PIPELINE.md).)*

---

## Key Engineering Highlights
- **6-Node LangGraph State Machine:** Dynamically classifies and routes user prompts across 5 intents (`SQL`, `VECTOR`, `HYBRID`, `FILE`, `OUT_OF_DOMAIN`) with automatic SQL self-correction loops on execution errors.
- **Defense-in-Depth Text-to-SQL Security:** Validates every generated query via **`sqlglot` AST parsing** (strictly enforcing read-only `SELECT` statements; blocking `DROP`/`DELETE`/`UPDATE`/`INSERT`) and executes against a **read-only SQLite URI connection** (`?mode=ro`).
- **Semantic Entity Resolution:** Maps natural-language business aliases to canonical internal department/role labels (e.g., resolving `"HR"` → NETSOL's `"HC"` department) across **514 normalized employee profiles** (`EmployeeProfiles`, `EmployeeSkills`, `DesignationHistory`).
- **SHA-256 Delta-Sync Web Crawler:** Headless **Playwright** Chromium crawler with auto-scrolling and JS accordion/tab expansion across 50 corporate pages, scheduled every 12 hours via **APScheduler**—compares SHA-256 page hashes against SQLite to skip unchanged pages and avoid redundant Gemini embedding costs.
- **Observability, Resilience & Business Integration:** Exponential-backoff retry handling for rate limits, per-call token and USD cost logging (`LLMUsageLog`), multi-format file upload Q&A (`.pdf`, `.docx`, `.doc`, `.txt`, `.md`), and automated prospect lead routing via **Resend API / SMTP**.

---

## Tech Stack
- **Orchestration & LLM:** `LangGraph`, `LangChain Core`, `Google Gemini 2.5 Flash`, `gemini-embedding-001`
- **Backend & Scraping:** `FastAPI`, `Uvicorn`, `Playwright`, `BeautifulSoup4`, `APScheduler`, `HTTPX`
- **Storage & Security:** `ChromaDB` (HNSW Cosine), `SQLite` (read-only URI isolation), `SQLGlot` (AST validation)
- **Document Parsing & UI:** `pypdf`, `python-docx`, Embedded HTML/CSS/JS Frontend, `Streamlit` host wrapper

---

## Quickstart
```bash
git clone https://github.com/KabeerKabeerKabeer/NetAssist.git
cd NetAssist
pip install -r requirements.txt
playwright install chromium

# Configure .env (GEMINI_API_KEY, optional RESEND_API_KEY / SMTP settings)
uvicorn main:app --host 0.0.0.0 --port 8000
```
