# PlacementPulse — RAG-Based Placement Drive Chatbot
> **Team:** Antigravity &nbsp;|&nbsp; **Stack:** Gemini Flash · ChromaDB · LangChain · FastAPI · Streamlit

[![Python](https://img.shields.io/badge/Python-3.10+-blue)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green)](https://fastapi.tiangolo.com)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.45-red)](https://streamlit.io)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-0.6-purple)](https://chromadb.com)

A zero-hallucination chatbot that answers student questions about placement drives by retrieving grounded answers from real interview experiences stored in a ChromaDB vector database.

---

## 🎯 Live Demo
| Component | URL |
|-----------|-----|
| **Streamlit Frontend** | *(Deploy to Streamlit Cloud — update this URL)* |
| **FastAPI Backend** | *(Deploy to Render — update this URL)* |
| **API Docs (Swagger)** | `{backend_url}/docs` |

---

## 🏗️ Architecture

```
Student Question
       │
       ▼
┌─────────────────┐     POST /chat      ┌──────────────────────────────────────┐
│  Streamlit UI   │ ─────────────────►  │         FastAPI Backend              │
│  (frontend/)    │                     │  ┌─────────────────────────────────┐ │
│                 │ ◄─────────────────  │  │        RAG Pipeline             │ │
│  - Filters      │     JSON response   │  │  1. Embed Query (MiniLM-L6-v2)  │ │
│  - Chat bubbles │                     │  │  2. ChromaDB search (top-5)     │ │
│  - Source badge │                     │  │  3. Confidence threshold ≤ 0.3  │ │
│  - Fallback msg │                     │  │  4. Fallback if empty           │ │
│  - Submit form  │                     │  │  5. Gemini 1.5 Flash prompt     │ │
└─────────────────┘                     │  │  6. Source citation append      │ │
                                        │  └─────────────────────────────────┘ │
                                        │                 │                     │
                                        │         ┌───────▼──────┐             │
                                        │         │   ChromaDB   │             │
                                        │         │  (vectordb/) │             │
                                        │         └──────────────┘             │
                                        └──────────────────────────────────────┘
                                                          ▲
                                        ┌─────────────────┴──────────────────┐
                                        │   Daily Scheduler (midnight)       │
                                        │   scraper.py → chunk_embed.py      │
                                        │   + deduplication (MD5 hash)       │
                                        └────────────────────────────────────┘
```

---

## 📁 Project Structure

```
placement-rag/
├── data/
│   └── experiences.json        # 25+ interview experiences
├── ingestion/
│   ├── chunk_embed.py          # Chunk → Embed → ChromaDB upsert
│   └── deduplication.py        # MD5 hash-based dedup
├── backend/
│   ├── main.py                 # FastAPI app (/chat, /submit, /companies)
│   ├── rag_pipeline.py         # Core RAG: retrieve → threshold → Gemini
│   └── memory.py               # Multi-turn ConversationMemory
├── frontend/
│   └── app.py                  # Streamlit UI
├── scheduler/
│   ├── scraper.py              # GFG + CSV scraper
│   └── scheduler.py            # Daily midnight schedule
├── evaluation/
│   ├── ragas_eval.py           # RAGAS evaluation pipeline
│   ├── test_questions.json     # 10 gold Q&A pairs
│   └── eval_results.txt        # RAGAS scores (auto-generated)
├── vectordb/                   # ChromaDB persistent storage (auto-created)
├── .env                        # GEMINI_API_KEY=your_key
├── requirements.txt
├── Procfile                    # Render deployment
└── README.md
```

---

## ⚡ Quick Start

### 1. Clone & Setup
```bash
git clone https://github.com/your-username/placement-rag.git
cd placement-rag
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure API Key
```bash
# Edit .env file
GEMINI_API_KEY=your_actual_key_from_aistudio.google.com
```
Get your free key at: https://aistudio.google.com/apikey

### 4. Test Gemini API
```bash
python test_api.py
# Expected: ✅ Gemini API test: Gemini API working!
```

### 5. Ingest Interview Data
```bash
cd placement-rag
python ingestion/chunk_embed.py
# Expected output:
# [chunk_embed] Found 25 experiences in JSON
# [chunk_embed] New entries ingested : 25
# [chunk_embed] Total chunks in DB   : ~200
```

### 6. Start Backend
```bash
# From placement-rag/ directory
uvicorn backend.main:app --reload --port 8000
# Visit: http://localhost:8000/docs
```

### 7. Start Frontend
```bash
# In a new terminal
streamlit run frontend/app.py
# Visit: http://localhost:8501
```

---

## 🔧 Key Features & Design Decisions

### F01 — Core RAG Pipeline
**Why RAG over pure LLM?** RAG grounds every answer in stored data, preventing hallucination. Students need accurate, verifiable information about placement processes.

### F02 — Recursive Chunking
- **chunk_size=500, chunk_overlap=50**
- Why RecursiveCharacterTextSplitter? It tries to split on paragraph breaks (→ newlines → sentences → words), preserving semantic coherence better than fixed-size chunking.
- The 50-token overlap prevents losing context at chunk boundaries.

### F03 — Metadata Filtering
Every chunk carries `{company, role, year, source_id}`. When the user selects "TCS" in the UI, ChromaDB uses a `where={"company": "TCS"}` filter — reducing noise and improving precision.

### F04 — Confidence Threshold
- ChromaDB cosine distance ≤ 0.3 ≡ similarity ≥ 0.7
- This threshold was chosen empirically: anything above 0.3 distance typically returns irrelevant chunks.

### F05 — Fallback Response
If no chunks pass the threshold, **Gemini is never called**. The chatbot returns a fixed message. This is the zero-hallucination guarantee.

### F06 — Deduplication
MD5 hash of `company + role + year + experience[:100]`. Running ingestion twice on the same data produces **zero new insertions** — verified in QA.

### F07 — Multi-turn Memory
`ConversationMemory` stores last 3 Q+A pairs per `session_id`. History is prepended to every Gemini prompt, enabling natural follow-up questions like "Tell me more about that."

### F08 — Auto Scraper
BeautifulSoup4 scrapes GFG interview experience articles. Text is cleaned (HTML stripped, whitespace normalised, special chars removed). Google Form CSV export is also supported.

### F09 — Daily Scheduler
`schedule.every().day.at("00:00").do(scrape_and_ingest)` with a `while True` + `time.sleep(60)` loop. Logs each run to `scheduler.log` in append mode.

### F10 — RAGAS Evaluation
Four metrics on 10 gold Q+A pairs:
| Metric | Target | Description |
|--------|--------|-------------|
| Faithfulness | > 0.80 | Answer supported by retrieved context |
| Answer Relevancy | > 0.70 | Answer relevant to the question |
| Context Precision | — | Retrieved context is precise |
| Context Recall | — | All relevant context is retrieved |

**RAGAS Scores (latest run):**
> *(Run `python evaluation/ragas_eval.py` and paste scores here)*
- Faithfulness: TBD
- Answer Relevancy: TBD
- Context Precision: TBD
- Context Recall: TBD

### F11 — Source Citation
Every valid answer shows: `Source: TCS · Software Engineer · 2024`
Extracted from the top-ranked chunk's metadata.

### F12 — Company Not Found
When no chunks pass the threshold, the UI shows a yellow warning box:
> "No experiences found for this query. Use the form below to submit yours!"
The submission form is always visible at the bottom of the page.

---

## 🚀 Deployment

### Backend → Render
1. Push to GitHub: `git push origin main`
2. Create new Web Service on [render.com](https://render.com)
3. Set build command: `pip install -r requirements.txt`
4. Set start command: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
5. Add environment variable: `GEMINI_API_KEY=your_key`
6. Deploy — note the live URL

### Frontend → Streamlit Cloud
1. Push to GitHub
2. Go to [share.streamlit.io](https://share.streamlit.io)
3. Connect repository → select `frontend/app.py` as the main file
4. Add secret: `GEMINI_API_KEY = "your_key"`
5. Add secret: `API_BASE_URL = "https://your-render-backend.onrender.com"`
6. Deploy

---

## 📊 Tech Stack Decision Log

| Component | Choice | Why |
|-----------|--------|-----|
| LLM | Gemini 1.5 Flash | Free tier, fast response (<3s), 1M token context |
| vs GPT-4 | - | Paid, slower, no free tier |
| vs Ollama | - | Local hardware required, 8GB+ RAM needed |
| vs Claude | - | Paid at scale, API access more restricted |
| Vector DB | ChromaDB | Local, zero setup, free, persistent, cosine similarity built-in |
| Embedding | all-MiniLM-L6-v2 | Fast, small (22M params), great semantic similarity for English text |
| Backend | FastAPI | Async, automatic OpenAPI docs, Pydantic validation |
| Frontend | Streamlit | Rapid prototyping, Python-native, easy deployment |

---

## 🌐 Scaling to 10,000 Users

For production scale, the current architecture would evolve to:
1. **ChromaDB → Pinecone/Weaviate** — managed, distributed vector store with replicas
2. **FastAPI → Multiple uvicorn workers** + load balancer (Nginx / AWS ALB)
3. **Memory → Redis** — shared session store across workers
4. **Gemini → Response caching** — cache identical query+filter combinations with Redis TTL
5. **Scraper → Celery + Redis** — distributed task queue instead of single-process scheduler
6. **Monitoring** — Prometheus + Grafana for latency/throughput dashboards

---

## 👥 Team
**Antigravity** — Placement Drive RAG Chatbot Project

---

## 📝 License
MIT
