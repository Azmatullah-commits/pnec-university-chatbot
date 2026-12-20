<<<<<<< HEAD
# AskNUST — PNEC University Information Chatbot

AskNUST is a retrieval-based campus assistant for **Pakistan Navy Engineering College (NUST PNEC), Karachi**. It answers student questions from a verified FAQ and document corpus, with optional Google Gemini polishing and PDF/image explanation.

General FAQ answers work **offline**. Gemini is optional for nicer wording and required only for attached-document analysis.

> Course project for **CS-250 (DSA)** and **CS-272 (AI)** — see [EXPLANATION.md](EXPLANATION.md) for a file-by-file walkthrough of every DSA and AI concept used and why.

## Features

- Search the FAQ CSV and PNEC document chunks with hybrid ranking (TF-IDF, BM25, character n-grams)
- Normalize campus acronyms, word forms, and conservative typo variants before indexing and search
- Reject low-confidence / out-of-domain questions instead of returning an unrelated FAQ
- Prefix autocomplete suggestions via a Trie as the student types
- Optional Gemini response polishing grounded only in retrieved context
- Explain an attached PDF, JPEG, PNG, or WebP with Gemini
- Browser-only chat history; attachments are not saved on disk
- Source excerpts, scores, and links shown in the web UI

## Architecture (short)

```
Browser (index.html)
    │  /api/chat  /api/suggest  /api/health
    ▼
app.py  (ThreadingHTTPServer)
    ▼
chatbot.py  →  inverted index + TF-IDF/BM25 + Trie + LRU cache
    │                 │
    │                 ▼
    │           train_model.py  (Multinomial Naive Bayes categories)
    ▼
ai_response.py  (optional Gemini polish / document analysis)
```

1. `clean_chunks.py` merges and sanitizes CSV/JSONL sources into `data/processed/pnec_knowledge.jsonl`.
2. `chatbot.py` builds retrieval indexes at import time and ranks candidates.
3. `ai_response.py` optionally rewrites the answer with Gemini using **only** retrieved facts.
4. `app.py` serves the branded UI and JSON APIs on port **8501**.

## Quick start (Windows)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python clean_chunks.py
python train_model.py
python -m unittest -v test_clean_chunks.py test_chatbot_retrieval.py test_app.py
python app.py
```

Open [http://127.0.0.1:8501](http://127.0.0.1:8501).

| Command | Purpose |
|---|---|
| `python app.py` | Web UI + API (default host `127.0.0.1`, port `8501`) |
| `python main.py` | Terminal chatbot |
| `python clean_chunks.py` | Rebuild sanitized knowledge corpus |
| `python train_model.py` | Train / smoke-test the Naive Bayes category model |

## Gemini setup (optional)

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set your own `GEMINI_API_KEY`. Never commit `.env`.

- FAQ answers still work without a key (local retrieved text is returned).
- Document attachments **require** a valid key.
- Optional: set `GEMINI_MODEL` (default `gemini-3.5-flash-lite`).

If a key was ever committed or shared, revoke it and create a new one.

## Data pipeline

| Path | Role |
|---|---|
| `data/pnec_dataset_updated (2).csv` | FAQ rows (question / answer / category / source) |
| `data/merit_positions.csv` | Merit / selection-list rows |
| `data/chunks.jsonl` | Document chunks from PNEC materials |
| `data/processed/pnec_knowledge.jsonl` | Generated sanitized corpus (**gitignored**, rebuild locally) |

```powershell
python clean_chunks.py --cutoff-date 2026-12-20
```

Raw sources are never overwritten. Generated output and `clean_report.json` are ignored by Git.

## DSA & AI concepts used

| Concept | Where | Why |
|---|---|---|
| Trie autocomplete | `chatbot.py` | O(L) prefix suggestions as the user types |
| Hash-table inverted index | `chatbot.py` | Fast candidate recall without scoring every document |
| TF-IDF + cosine similarity | `chatbot.py` | Rank FAQ/content by term importance |
| BM25-style scoring | `chatbot.py` | Length-aware term ranking for longer chunks |
| Min-heap top-k (`heapq.nlargest`) | `chatbot.py` | Efficiently keep the best *k* results |
| LRU cache (`OrderedDict`) | `chatbot.py` | O(1) repeat-query answers |
| Multinomial Naive Bayes | `train_model.py` | Lightweight category signal for ranking |
| Corpus dedup / redaction | `clean_chunks.py` | Clean, safe training and retrieval data |
| RAG + LLM grounding | `ai_response.py` | Fluent answers without inventing campus facts |

Full explanations: **[EXPLANATION.md](EXPLANATION.md)**.

## Evaluation

The unit suite covers cleaning, retrieval, autocomplete, cache behavior, classification, offline fallback, and out-of-domain rejection. A 38-query benchmark (32 in-corpus + 6 negative) reports Hit@1, Hit@3, MRR, rejection rate, and latency.

Recent development-machine results: Hit@1 **1.000**, Hit@3 **1.000**, MRR **1.000**, negative rejection **1.000**, mean query ~**101 ms**, cache-hit ~**4 ms**.

## Project layout

```
pnec-university-chatbot/
├── app.py                 # HTTP server + API
├── main.py                # CLI chatbot
├── chatbot.py             # Retrieval engine (DSA core)
├── ai_response.py         # Gemini polish / document analysis
├── train_model.py         # Multinomial Naive Bayes
├── text_normalization.py  # Shared query/index normalization
├── clean_chunks.py        # Corpus sanitation pipeline
├── index.html             # Branded web UI
├── requirements.txt
├── LICENSE
├── EXPLANATION.md         # File guide + DSA/AI concept notes
├── assets/                # Logos
└── data/                  # Raw + processed knowledge sources
```

## Team

=======
# PNEC University Information Chatbot

## Introduction
The PNEC University Information Chatbot is a student project developed to help students find information about Pakistan Navy Engineering College (PNEC). It will provide answers to common questions related to departments, academic programmes, admissions, contacts and student facilities.

The project uses Python, Artificial Intelligence and Data Structures and Algorithms (DSA) to build a simple and useful chatbot.

## Problem Statement
Students sometimes face difficulty finding university information because it is available across different pages and documents. This chatbot aims to make finding common information easier through a single platform.

## Main Features
- Answer common questions about PNEC.
- Search information from a stored dataset.
- Identify the category of a user's question.
- Display relevant answers.
- Handle questions that are not available in the dataset.
- Upload a document image and get simple explanations of visible form fields.

### Document image helper
In the Streamlit app, upload a clear JPEG, PNG, or WebP image (up to 10 MB)
and select **Explain this document**. Gemini reads the visible fields and
explains what information each one asks for, using simple language and
generic examples where helpful. Blurry or unclear text should be checked
with the relevant PNEC office.

The image is sent to Google's Gemini API for analysis. Avoid uploading
documents containing private information unless you have permission.

## Technologies Used
- Python
- Pandas
- Scikit-learn
- Streamlit
- CSV Dataset
- Visual Studio Code
- Git and GitHub

## AI and DSA Concepts
**Artificial Intelligence:**
- Naive Bayes Classification
- Question Category Prediction

**Data Structures and Algorithms:**
- Lists and Arrays
- Dictionaries
- Searching
- Sorting

## Dataset
The project uses a CSV file containing questions, answers, categories and source links related to PNEC.

## Team Members
>>>>>>> 386ca8b4d279ec544875f6daaba40461e361b16b
| Name | Roll Number |
|---|---|
| Azmatullah | 546014 |
| Saim Iqbal | 573559 |
| Muhammad Umar | 545034 |

<<<<<<< HEAD
## License

This project is released under the [MIT License](LICENSE).
=======
## How to Run the Project
1. Clone this repository.
2. Install the required Python libraries.
3. Run the Streamlit app:

```bash
streamlit run app.py
```

To use the terminal chatbot instead, run `python main.py`.

## Project Status
Currently under development. More features will be added as the project progresses.
>>>>>>> 386ca8b4d279ec544875f6daaba40461e361b16b
