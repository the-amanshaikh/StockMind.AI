<div align="center">

# 🚀 StockMind.AI

### *Natural Language-Driven Algorithmic Trading Simulator & Financial Intelligence Suite*

[![Next.js](https://img.shields.io/badge/Next.js-16.1-black?style=for-the-badge&logo=next.js&logoColor=white)](https://nextjs.org/)
[![React](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-v4-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![Groq AI](https://img.shields.io/badge/Groq_LLM-GPT_OSS_120B-f05023?style=for-the-badge&logo=openai&logoColor=white)](https://groq.com/)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-Vector_Store-3b82f6?style=for-the-badge)](https://www.trychroma.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](https://opensource.org/licenses/MIT)

**[Explore Features](#-key-features) • [System Architecture](#-system-architecture) • [Quick Start](#-quick-start) • [API Specs](#-api-specifications) • [Financial RAG](#-financial-rag-subsystem-financial-research-assistant)**

---

</div>

## 📌 Overview

**StockMind.AI** is a full-stack quantitative financial intelligence application combining **natural language algorithmic backtesting** with a **grounded Financial Retrieval-Augmented Generation (RAG) Research Assistant**.

By pairing **Large Language Models (LLMs)** with high-resolution historical stock market data and persistent semantic document retrieval, StockMind.AI lets you both simulate trading strategies in plain English—such as *"Buy Reliance every Monday and sell on Friday over the last year"* or *"Buy Tata Motors when it drops 5% and sell when it rises 5%"*—and upload annual reports, financial statements, and investor presentations to ask strictly cited research questions.

In addition to strategy execution and document Q&A, StockMind.AI includes side-by-side strategy comparison, historical stock news search, and an Indian Stock Market Tax & Fee Calculator adjusted for updated tax regimes (STCG 20%, LTCG 12.5%, STT, GST, and broker charges).

---

## 🔥 Key Features

### 1. 🤖 Natural Language AI Backtesting Router
* **Zero-Shot Parameter Extraction**: Powered by **Groq (`openai/gpt-oss-120b` & `openai/gpt-oss-20b`)**, converting conversational queries into strict JSON trading configurations.
* **Intelligent Clarification Prompts**: Automatically prompts users if key inputs (like stock ticker, timeframe, or capital) are missing or ambiguous.
* **Weekend & Market Schedule Aware**: Detects invalid trading inputs (e.g. attempting to execute trades on Saturdays or Sundays) and provides contextual guidance for NSE/BSE market schedules.

### 2. 📈 Multi-Schema Backtesting Engine
Supports three core quantitative strategy paradigms:
* **Recurring Weekly Strategies**: Test systematic weekly rebalancing (e.g. Buy on Monday, Sell on Friday).
* **One-Time Historical Execution**: Test single-period buy-and-hold returns between exact historical calendar dates.
* **Percentage Swing / Buy-the-Dip**: Dynamic drop & rise triggers (e.g., Buy on 5% pullbacks from peaks, Sell on 5% profit targets).

### 3. ⚔️ Strategy Comparison Studio
* Compare two distinct trading strategies side-by-side in real time.
* Contrast key metrics: Total Returns, Win Rate %, Executed Trades, Final Portfolio Value, and Equity Curve progression.

### 4. 📰 Historical Stock News Search
* Retrieve contextual financial headlines and press releases around specific historical trade dates.
* Search powered by key-less Google News RSS integration to correlate price swings with real-world catalysts.

### 5. 💰 Indian Stock Market Tax & Charge Calculator
* Calculates exact gross vs net profits for Indian equities (NSE/BSE Delivery).
* Includes automatic deductions based on updated Budget tax guidelines:
  * **STCG (Short Term Capital Gains)**: 20% (< 365 days)
  * **LTCG (Long Term Capital Gains)**: 12.5% (>= 365 days)
  * **STT (Securities Transaction Tax)**: 0.1% on buy & sell turnover
  * **Exchange Charges (NSE)**: 0.00297%
  * **SEBI Charges**: ₹10 per Crore
  * **GST**: 18% on fees & exchange charges
  * **Stamp Duty**: 0.015% on buy side

### 6. 🛡️ Prompt Logging & Admin Dashboard
* Embedded SQLite logging tracks incoming natural language queries for model performance audit and strategy analysis.

### 7. 📚 Financial Research Assistant (End-to-End RAG)
* **PDF Ingestion Pipeline**: Upload annual reports, financial statements, investor presentations, financial announcements, and earnings transcripts with PyMuPDF extraction, text cleaning, SHA-256 duplicate detection, and scanned/encrypted PDF guards.
* **Semantic Retrieval**: Persistent ChromaDB vector store with `BAAI/bge-small-en-v1.5` embeddings, Top-K search, company/ticker/FY/document-type filtering, similarity thresholds, and insufficient-context detection.
* **Grounded Citations & Safety**: Reuses Groq/Gemini LLMs with prompt-injection sandboxing (`<retrieved_evidence>`), verified page-level `[1]` citations, multi-document comparison support, and a non-investment-advice disclaimer.
* **Reproducible Evaluation**: Built-in retrieval & generation evaluation suite (`Precision@K`, `Recall@K`, `Hit Rate@K`, `MRR`, `Context Relevance`, `Faithfulness`, `Answer Relevance`, `Citation Correctness`, plus optional RAGAS hook).

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    UI["Next.js 16 Frontend<br/>(Backtest • Compare • News • Tax • Financial Research)"]
    API["FastAPI Backend<br/>(Uvicorn + Pydantic v2)"]

    UI -->|"REST /api/chat, /api/calculator, /api/prompts"| API
    UI -->|"REST /api/rag/*"| API

    subgraph BT["Quantitative Backtesting & Market Intelligence"]
        direction TB
        PARSER["Strategy Parser<br/>(Groq LLM)"]
        YF["Yahoo Finance<br/>(yfinance 730d 1h OHLC)"]
        NEWS["Google News RSS"]
        ENGINE["Pandas Backtest & Tax Engine"]
        PROMPTSDB[("SQLite<br/>(prompts.db)")]
        PARSER --> ENGINE
        YF --> ENGINE
    end

    subgraph RAG["Financial RAG Subsystem (backend/rag/)"]
        direction TB
        INGEST["Ingestion Pipeline<br/>SHA-256 Dedup • PyMuPDF • Chunking"]
        EMB["Sentence Transformers<br/>(BAAI/bge-small-en-v1.5)"]
        CHROMA[("Persistent ChromaDB<br/>(cosine similarity)")]
        METADB[("SQLite Registry<br/>(rag_metadata.db)")]
        RET["FinancialRetriever<br/>(Metadata Filters • Threshold • RRF/Rerank Hooks)"]
        GEN["GroundedAnswerGenerator<br/>(&lt;retrieved_evidence&gt; Sandbox • Citation Verifier)"]
        LLM["Groq / Gemini LLM Provider"]

        INGEST --> EMB --> CHROMA
        INGEST --> METADB
        RET --> CHROMA
        RET --> GEN
        LLM --> GEN
    end

    API --> PARSER
    API --> YF
    API --> NEWS
    API --> PROMPTSDB
    API --> INGEST
    API --> RET
```

---

## ⚡ Tech Stack

| Domain | Technologies |
| :--- | :--- |
| **Frontend Core** | Next.js 16 (App Router), React 19, TypeScript |
| **UI & Styling** | Tailwind CSS v4, Framer Motion, Lucide Icons |
| **Data Visualization** | Chart.js, react-chartjs-2, Recharts |
| **Backend Framework** | Python 3.12+, FastAPI, Uvicorn, Pydantic v2 |
| **AI / LLM Layer** | Groq API (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`), Google Gemini AI |
| **PDF & Text Processing** | PyMuPDF (`pymupdf`), page-scoped recursive chunker |
| **Embeddings & Vector DB** | Sentence Transformers (`BAAI/bge-small-en-v1.5`), persistent ChromaDB |
| **Financial Engine** | Pandas, NumPy, `yfinance` (High-resolution 1h OHLC data) |
| **Databases** | SQLite3 (`prompts.db` for query audits, `rag_metadata.db` for RAG document registry) |
| **Testing & Evaluation** | `pytest`, `pytest-asyncio`, custom retrieval/generation eval suite, optional RAGAS |

---

## 🚀 Quick Start

### Prerequisites
* **Node.js**: v18.x or higher
* **Python**: v3.10 or higher
* **Groq API Key**: Get a free API key from [Groq Console](https://console.groq.com/)

---

### 1. Clone the Repository
```bash
git clone https://github.com/the-amanshaikh/StockMind.AI.git
cd StockMind.AI
```

---

### 2. Backend Setup
```bash
# Navigate to backend directory
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# Install Python dependencies
pip install -r requirements.txt

# Create .env file
echo GROQ_API_KEY=your_groq_api_key_here > .env

# Start FastAPI dev server
python main.py
```
The FastAPI server will launch at `http://localhost:8000`. You can test the interactive API docs at `http://localhost:8000/docs`.

---

### 3. Frontend Setup
```bash
# In a new terminal tab, navigate to frontend directory
cd frontend

# Install Node dependencies
npm install

# Start Next.js development server
npm run dev
```
The Web Application will launch at `http://localhost:3000`.

---

## 💡 Supported Strategy Schemas & Prompts

Try entering these natural language prompts in the chat interface:

| Strategy Type | Sample Natural Language Prompt |
| :--- | :--- |
| **Recurring Weekly** | *"Buy Reliance every Monday and sell on Friday from Jan 2025 to March 2026 with 50,000 capital."* |
| **Historical Single Trade** | *"Invest 100,000 in Sun Pharma on Jan 10 2025 and sell on March 20 2026."* |
| **Percentage Swing** | *"Buy Tata Motors when it drops 5% and sell when it rises 5% with 100,000 capital."* |
| **Historical Stock News** | *"Get me news headlines for Tata Motors on Jan 15 2026."* |

---

## 📡 API Specifications

### `POST /api/chat`
Translates user natural language query into strategy parameters and returns backtest results.

**Request Payload:**
```json
{
  "text": "Buy RELIANCE.NS every Monday and sell on Friday from 2025-01-01 to 2026-03-20 with 100000 capital"
}
```

**Response Payload:**
```json
{
  "text_response": "Executed 52 recurring weekly trades on RELIANCE.NS. Turned an initial investment of ₹100,000.00 into ₹118,450.00 with a win rate of 61.5%.",
  "win_rate": 61.5,
  "buys": 52,
  "sells": 52,
  "total_invested": 100000.0,
  "final_value": 118450.0,
  "profit": 18450.0,
  "return_percentage": 18.45,
  "transactions": [
    {
      "date": "2025-01-06 09:15",
      "action": "BUY",
      "price": 1240.50,
      "shares": 80.6126,
      "value": 100000.0
    }
  ],
  "equity_curve_dates": ["2025-01-10", "2025-01-17"],
  "equity_curve_values": [101200.0, 102500.0]
}
```

### `POST /api/calculator`
Calculates stock tax and fee breakdowns for Indian trades.

**Request Payload:**
```json
{
  "ticker": "TATAMOTORS.NS",
  "buy_date": "2024-01-15",
  "sell_date": "2025-02-20",
  "shares": 100
}
```

### `GET /api/prompts`
Retrieves logged history of natural language prompts.

---

## 📚 Financial RAG Subsystem (Financial Research Assistant)

StockMind.AI includes a complete, modular, persistent **Financial Retrieval-Augmented Generation (RAG)** system that lets you upload financial PDFs (annual reports, financial statements, investor presentations, financial announcements, and earnings transcripts) and ask strictly grounded questions with verifiable page-level citations.

### Core Stack
* **PDF Extraction & Cleaning**: PyMuPDF (`pymupdf`) with page-level tracking, hyphen repair, header/footer boilerplate stripping, and graceful detection of scanned/image-only, encrypted, empty, and corrupt PDFs.
* **Chunking**: Configurable paragraph-aware chunker (`RAG_CHUNK_SIZE`, `RAG_CHUNK_OVERLAP`) with exact page provenance.
* **Embeddings**: Sentence Transformers using `BAAI/bge-small-en-v1.5` (384-dim, normalized, BGE query instruction prefix, lazy-loaded).
* **Vector Storage**: Persistent **ChromaDB** (`cosine` similarity) paired with a SQLite metadata registry (`rag_metadata.db`) supporting SHA-256 duplicate detection, metadata updates, and full deletion.
* **Retrieval (Independent of Generation)**: Top-K semantic search, case-insensitive metadata filtering (`company`, `ticker`, `financial_year`, `doc_type`, `document_ids`), similarity thresholding, insufficient-context detection, and extension interfaces (`BaseSparseRetriever`, `BaseReranker`, `reciprocal_rank_fusion`) ready for future hybrid BM25 + dense search and cross-encoder reranking.
* **Grounded Generation**: Reuses StockMind's existing **Groq / Google Gemini** LLM configuration (`GROQ_API_KEY` or `GEMINI_API_KEY`), treats retrieved excerpts as untrusted data inside `<retrieved_evidence>` delimiters, enforces verified `[1]` citations mapped to retrieved pages, distinguishes facts from interpretation, handles multi-document comparisons, and appends a non-investment-advice disclaimer.

### Financial RAG Architecture Diagram

```text
                       ┌───────────────────────────────────────────────┐
                       │    Next.js Frontend (/financial-research)     │
                       │  Chat • Citations • Upload • Library • Filters│
                       └───────────────────────┬───────────────────────┘
                                               │ REST (/api/rag/*)
                                               ▼
                       ┌───────────────────────────────────────────────┐
                       │           FastAPI Router (rag/router.py)      │
                       │  Upload Security • Pydantic v2 • Error Map    │
                       └───────────┬───────────────────────┬───────────┘
                                   │ Ingestion             │ Query
                                   ▼                       ▼
  ┌─────────────────────────────────────────┐   ┌─────────────────────────────────┐
  │       Document Ingestion Pipeline       │   │       FinancialRetriever        │
  │  SHA-256 Dedup → PyMuPDF → Text Clean   │   │  Query Embed (BGE prefix)       │
  │  → Page-Scoped Chunking w/ Overlap      │   │  → Metadata Filter & Top-K      │
  │  → SentenceTransformers (bge-small)     │   │  → Threshold & Sufficiency Gate │
  └──────────────┬──────────────┬───────────┘   │  → [Hook: RRF Hybrid / Rerank]  │
                 │              │               └────────┬──────────────┬─────────┘
                 ▼              ▼                        │              │
   ┌──────────────────┐  ┌──────────────────┐            │              │
   │ SQLite Registry  │  │ Persistent       │◄───────────┘              │
   │ (rag_metadata.db)│  │ ChromaDB (cosine)│                           │
   └──────────────────┘  └──────────────────┘                           ▼
                                                       ┌─────────────────────────────────┐
                                                       │    GroundedAnswerGenerator      │
                                                       │  <retrieved_evidence> Sandbox   │
                                                       │  Groq / Gemini LLM Provider     │
                                                       │  Citation Verification + Notice │
                                                       └─────────────────────────────────┘
```

### Financial RAG API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/rag/upload` | Upload & index a PDF (multipart form: `file`, `company`, `financial_year`, `doc_type`, optional `title`, `ticker`, `source_url`, `replace_existing`, `chunk_size`, `chunk_overlap`). |
| `POST` | `/api/rag/chat` | Ask a grounded question with optional filters (`company`, `ticker`, `financial_year`, `doc_type`, `document_ids`, `top_k`, `similarity_threshold`, `conversation_history`). |
| `GET` | `/api/rag/documents` | List indexed documents and facet values (`companies`, `financial_years`, `doc_types`) with optional query filters. |
| `GET` | `/api/rag/documents/{document_id}` | Fetch document metadata and a preview of indexed chunks. |
| `PATCH` | `/api/rag/documents/{document_id}` | Update document metadata in both SQLite and ChromaDB. |
| `DELETE` | `/api/rag/documents/{document_id}` | Remove document vectors, metadata record, and stored PDF file. |
| `GET` | `/api/rag/health` | Check vector store, metadata DB, embedding model status, LLM configuration, and counts. |

### Environment Variables

Copy `backend/.env.example` to `backend/.env` and `frontend/.env.example` to `frontend/.env.local`. Never commit real API keys.

Key backend variables:
* `GROQ_API_KEY` / `GROQ_MODEL`: Primary LLM provider (reused for backtesting router & RAG generation).
* `GEMINI_API_KEY` / `GEMINI_MODEL`: Optional fallback LLM provider.
* `RAG_LLM_PROVIDER`: `auto` (default), `groq`, or `gemini`.
* `RAG_EMBEDDING_MODEL`: Default `BAAI/bge-small-en-v1.5`.
* `RAG_DATA_DIR`, `RAG_CHROMA_PERSIST_DIR`, `RAG_METADATA_DB_PATH`, `RAG_UPLOAD_DIR`: Persistent storage locations.
* `RAG_CHUNK_SIZE` (`1000`), `RAG_CHUNK_OVERLAP` (`200`), `RAG_TOP_K` (`5`), `RAG_SIMILARITY_THRESHOLD` (`0.25`).
* `RAG_MAX_UPLOAD_SIZE_MB` (`25`).

### Standalone RAG CLI

The RAG subsystem can run independently of FastAPI:

```bash
cd backend
python -m rag.cli health
python -m rag.cli ingest report.pdf --company "TCS" --ticker "TCS.NS" --fy "FY2025" --type annual_report
python -m rag.cli list
python -m rag.cli retrieve "What was FY2025 revenue?" --company "TCS"
python -m rag.cli ask "Compare FY2025 revenue and margins" --fy "FY2025"
python -m rag.cli delete <document_id>
```

### RAG Evaluation

Run the reproducible evaluation suite using the synthetic financial dataset in `backend/rag/evaluation/`:

```bash
cd backend

# Retrieval evaluation (Precision@K, Recall@K, Hit@K, MRR, Context Relevance, Insufficient-Context Accuracy)
python -m rag.evaluation.run_eval --top-k 3 --threshold 0.35 --output eval_report.json

# Include grounded generation metrics (requires GROQ_API_KEY or GEMINI_API_KEY)
python -m rag.evaluation.run_eval --top-k 3 --threshold 0.35 --with-generation --output eval_report.json

# Optional: install RAGAS dependencies
pip install -r requirements-eval.txt
```

Generation metrics are never fabricated — they are explicitly marked `skipped` when `--with-generation` is omitted or no LLM API key is configured.

#### Sample Evaluation Results (Synthetic Demo Dataset)
Measured with `BAAI/bge-small-en-v1.5`, persistent ChromaDB, and Groq `openai/gpt-oss-120b` (`top_k=3`, `threshold=0.55`, 7 queries / 6 answerable):

| Metric | Score |
| :--- | :--- |
| `Recall@3` | `1.0000` |
| `Hit Rate@3` | `1.0000` |
| `MRR` | `0.8333` |
| `Context Relevance` | `0.7118` |
| `Precision@3` | `0.3889` |
| `Insufficient-Context Accuracy` | `0.8571` |
| `Faithfulness` (custom) | `0.7572` |
| `Answer Relevance` (custom) | `0.6951` |
| `Citation Correctness` | `1.0000` |
| `RAGAS` | `skipped` (optional `requirements-eval.txt`) |

### Running Tests

```bash
cd backend
pytest -v

cd ../frontend
npm run lint
npm run build
```

---

## 🙏 Acknowledgements

Built upon the original [StockMind.AI](https://github.com/the-amanshaikh/StockMind.AI) project by [Aman Shaikh](https://github.com/the-amanshaikh), with his permission, and substantially extended with the Financial RAG subsystem, retrieval and generation evaluation suite, and Financial Research Assistant interface.

---

## 🤝 Contributing

Contributions are welcome! If you'd like to improve StockMind.AI, please follow these steps:
1. Fork the Repository.
2. Create a Feature Branch (`git checkout -b feature/AmazingFeature`).
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`).
4. Push to the Branch (`git push origin feature/AmazingFeature`).
5. Open a Pull Request.

---

## 📜 License

Distributed under the MIT License. See `LICENSE` for details.

---

<div align="center">
  <sub>Original StockMind.AI by <a href="https://github.com/the-amanshaikh">Aman Shaikh</a> • Financial RAG &amp; Research extensions by <a href="https://github.com/SanketHMadane">Sanket H. Madane</a></sub>
</div>
