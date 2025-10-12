# ContractLens

[![Python](https://img.shields.io/badge/python-3.12%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Legal document assistant with RAG (Retrieval-Augmented Generation) built with Streamlit, PostgreSQL + pgvector, and LLM integrations (Groq online + Ollama offline).

Repository: https://github.com/pranav-582/ContractLens

---

## TL;DR

- Upload legal PDFs; the app tokenizes and creates embeddings, stores them in PostgreSQL (pgvector) and lets you chat with the documents using an LLM.
- Supports both an offline model (Ollama) and an online model (Groq).
- Authenticated users, per-session documents, and vector search scoped to the current session.

---

## Features

- PDF ingestion and chunking
- Embedding generation (SentenceTransformers BAAI/bge-base-en-v1.5)
- Vector search using `pgvector` (cosine similarity/HNSW index optional)
- Dual LLM support: offline (Ollama) and online (Groq)
- Per-user sessions with persistent storage of messages, documents, and chunks
- Duplicate detection to avoid repeated embeddings
- Streamlit-based web UI for quick interaction

---

## Quick start

1. Clone the repository:

```bash
git clone https://github.com/pranav-582/ContractLens.git
cd ContractLens
```

2. Follow the full setup guide in `SETUP.md` (PostgreSQL, pgvector, venv, .env, Ollama, Groq API key).

3. Create and activate a virtual environment, install dependencies, and run the app:

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

Then open http://localhost:8501 in your browser.

---

## Architecture Overview

ContractLens is a RAG pipeline with these main stages:

1. PDF upload & classification (Groq)
2. Tokenization into overlapping chunks
3. Embedding generation and storage in PostgreSQL/pgvector
4. Vector retrieval (session-scoped) via pgvector
5. LLM prompt construction and answer generation (Ollama or Groq)
6. Messages and metadata saved in PostgreSQL

Data model (high-level): User → ChatSession → Document → DocumentChunk, Message

---

### Architecture Diagram

The following diagram shows the high-level workflow for document processing and chat Q&A. Place the `docs/architecture.png` file in the `docs/` folder to display the diagram here.

![Architecture Diagram](docs/architecture.png)

---

## Environment variables

Create a `.env` file at the project root. See `SETUP.md` for full details. Minimum required keys:

```
DATABASE_URL=postgresql://contractlens_user:your_password@localhost:5432/LegalDocs
GROQ_API_KEY=gsk_your_groq_key
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:1.7b
ENCRYPTION_KEY=your_random_encryption_key
```

---

## Development notes

- Python: 3.12 (tested)
- Main files:
	- `app.py` - Streamlit application
	- `db_manager.py` - PostgreSQL + pgvector operations
	- `tokenizer.py` - PDF extraction and chunking
	- `embedder.py` - Embedding model usage
	- `retriever.py` - Query -> Results (now uses pgvector)
	- `offline_llm.py` / `online_llm.py` - LLM integrations

---

## Testing and verification

- Upload a legal PDF and process it. Confirm the app shows "Stored new document".
- Upload the same PDF again in the same session — app should skip re-processing.
- Switch to another session and upload the same PDF — app will link to existing chunks (no re-embedding).
- Ask queries and confirm responses appear and messages are stored in the database.

---

## Contributing

Contributions are welcome:

- Fork the repo
- Create a feature branch
- Open a pull request

Please open issues for bugs and feature requests.

---

## License

This project is released under the MIT License. See `LICENSE` for details.

---

If you'd like, I can add badges, screenshots, or expand sections (deployment, Docker, systemd, CI). What would you like next?