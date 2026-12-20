# AskNUST — Project Explanation

This document explains **every important file**, what it does, and the **DSA (CS-250)** and **AI (CS-272)** concepts behind the design — including **why** each concept was chosen.

---

## 1. What the system does

AskNUST answers questions about NUST PNEC using a **local knowledge base** first, then optionally asks **Google Gemini** to rewrite the answer in clear student-friendly language.

That pattern is called **Retrieval-Augmented Generation (RAG)**:

1. **Retrieve** the most relevant FAQ / document passages with classical IR + DSA structures.
2. **Generate** (optional) a polished reply that may use **only** those passages as facts.
3. If Gemini is unavailable, return the best local FAQ answer unchanged.

This keeps answers grounded in official campus material and still works offline for normal FAQ questions.

---

## 2. End-to-end flow

```
User question
    → text_normalization.py     (acronyms, typos, stemming-like cleanup)
    → chatbot.py                (inverted index → score → heap top-k → confidence gate)
    → train_model.py            (category hint via Naive Bayes / rules)
    → ai_response.py            (optional Gemini polish, or local answer)
    → app.py / main.py / UI     (deliver reply + sources)
```

Data preparation runs separately:

```
CSV + JSONL sources
    → clean_chunks.py
    → data/processed/pnec_knowledge.jsonl
    → loaded by chatbot.py / train_model.py at startup
```

---

## 3. File-by-file guide

### `app.py` — Web server and API

**Use:** Serves `index.html`, logo assets, and JSON endpoints on port `8501` using Python’s `ThreadingHTTPServer`.

| Endpoint | Purpose |
|---|---|
| `GET /` | Branded chat UI |
| `GET /api/health` | Liveness check |
| `GET /api/suggest` | Trie-based question suggestions |
| `POST /api/chat` | Answer a question (optional attachment) |

**Concepts involved**

- **Request validation / size limits** — Cap body size, history length, and attachment MIME types so the server stays safe under bad or huge uploads.
- **Threading** — Concurrent HTTP handlers so multiple browser tabs can query at once while the retrieval cache stays protected with a lock inside `chatbot.py`.

**Why this design:** A small stdlib HTTP server keeps the project easy to run for demos and viva without forcing Streamlit or a heavy web framework. The UI remains a single branded HTML page.

---

### `main.py` — Terminal chatbot

**Use:** Interactive CLI loop that calls `find_answer()` and keeps a short rolling chat history (last 10 messages).

**Concepts involved**

- **Conversation memory (bounded list)** — Follow-up questions like “what about fees?” need prior context; truncating history avoids unbounded memory growth.

**Why:** Useful for offline testing and viva demos without opening a browser.

---

### `chatbot.py` — Retrieval engine (DSA + IR core)

**Use:** Loads the sanitized corpus, builds indexes, ranks candidates, gates low-confidence answers, caches results, and drives suggestions.

This is the heart of the DSA coursework.

#### Structures and algorithms inside `chatbot.py`

| Structure / algorithm | Implementation | Complexity (typical) | Why we used it |
|---|---|---|---|
| **Trie (prefix tree)** | `Trie`, `_TrieNode` | Insert/search **O(L)** per token (`L` = token length) | Autocomplete must return matching FAQ questions as the user types a prefix. A Trie finds all questions under a prefix without scanning the full FAQ list. |
| **Hash table / inverted index** | `defaultdict(set)` → `inverted_index[term]` | Build **O(T)**; query only scans postings for query terms | Avoid scoring all ~2.6k documents on every query. Only documents that share at least one meaningful term become **candidates**. |
| **TF-IDF + cosine similarity** | `TfidfVectorizer` + `cosine_similarity` (word 1–2 grams and char 3–5 grams) | Sparse vector multiply over indexed docs | Classic IR ranking: rare informative terms weigh more than common words. Character n-grams help with typos and spelling variants. |
| **BM25-style term scoring** | Manual IDF + TF / length normalization on count matrices | Worst case **O(N·Q)** over candidates’ terms | BM25 rewards term matches while penalizing very long documents, which matters for handbook-style chunks that are longer than short FAQs. |
| **Weighted hybrid score** | `0.35·Q + 0.30·content + 0.10·char + 0.25·BM25` (+ phrase/category/year bonuses) | Linear in candidate count | No single signal is enough. Hybrid ranking recovers both short FAQ matches and longer document passages. |
| **Min-heap top-k** | `heapq.nlargest` | **O(C log k)** for `C` candidates and small `k` | Students only need the best few sources in the UI. A heap selects top-k without fully sorting every candidate. |
| **LRU cache** | `OrderedDict` + `RLock`, max 256 entries | Lookup / eviction **O(1)** average | Repeated questions (demo, refresh, autocomplete→send) should be instant. LRU keeps recent queries and drops the oldest when full. |
| **Confidence gating** | Score threshold + lexical token overlap | O(tokens) | Prevents returning a “closest but wrong” FAQ for out-of-domain questions (e.g. cooking recipes). Better to refuse than hallucinate campus facts. |
| **Follow-up resolution** | History-aware query rewrite heuristics | O(history size) | Short replies like “and the hostel?” need the previous topic to retrieve correctly. |

**Retrieval pipeline (DSA view)**

1. Normalize the query.
2. Look up each query term in the **inverted index** → candidate document IDs (set union).
3. Score candidates with **TF-IDF cosine** and **BM25**.
4. Apply small bonuses (exact phrase, category, year, merit).
5. Drop results that fail the **confidence gate**.
6. Take **top-k** with a heap.
7. Store the result in the **LRU cache**.

---

### `train_model.py` — Multinomial Naive Bayes classifier

**Use:** Trains a pure-Python **Multinomial Naive Bayes** model on FAQ questions → categories, then exposes `predict_category()`.

**AI concepts**

| Idea | Detail | Why |
|---|---|---|
| **Multinomial Naive Bayes** | Models `P(category \| tokens)` using token counts and class priors | Fast, interpretable baseline classifier for text; no GPU needed; fits a course AI module. |
| **Laplace (add-α) smoothing** | `alpha=1.0` | Avoids zero probability for unseen tokens in a category. |
| **Log-space scoring** | Sum of `log prior + count · log P(token\|class)` | Prevents underflow when multiplying many small probabilities. |
| **Feature = bag of words** | Tokens from normalized questions | Simple and effective for short FAQ text. |

**Complexity:** Train **O(T + C·V)**; predict **O(Q·C)** (`T` tokens, `C` classes, `V` vocabulary, `Q` query tokens).

**Why Naive Bayes here:** Category prediction is a light **AI signal** that can bias retrieval toward the right topic (admissions vs library vs hostel). It complements the heavier IR stack without requiring neural embeddings for the course project.

---

### `text_normalization.py` — Shared text preprocessing

**Use:** Shared by indexing and query time so both sides speak the same “language.”

**Concepts**

| Technique | Why |
|---|---|
| **Acronym / campus slang map** (`ACRONYM_MAP`) | Students type `lyb`, `qalam`, `bscs`; the corpus often uses full forms. Mapping improves recall. |
| **Vocabulary-aware fuzzy correction** (`difflib.get_close_matches`) | Conservative typo fixing against the corpus vocabulary without inventing unrelated words. |
| **Tokenization regex** | Stable tokens for indexes and the Trie. |
| **NFKC / casing / punctuation cleanup** (with `clean_chunks`) | Reduces duplicate keys caused by unicode lookalikes or messy whitespace. |

**Why a shared module:** If index text and query text were normalized differently, TF-IDF and the inverted index would miss obvious matches (classic IR failure mode).

---

### `clean_chunks.py` — Corpus sanitation pipeline

**Use:** Reads CSV/JSON/JSONL sources, maps fields into one schema, drops junk/duplicates/expired time-bound rows, redacts secrets and private IPs, writes `data/processed/pnec_knowledge.jsonl` + `clean_report.json`.

**DSA / engineering concepts**

| Concept | Why |
|---|---|
| **Hashing for deduplication** (`hashlib`) | Detect near-identical records in average **O(1)** per key instead of pairwise **O(R²)** compares. |
| **Schema normalization / field aliases** | FAQ CSV and document JSONL use different column names; one schema lets retrieval treat them uniformly. |
| **Streaming / line-oriented JSONL** | Large corpora stay easy to append and process without loading a giant nested JSON tree. |
| **Regex redaction** | Strip API keys, tokens, and private IPv4 ranges before any packaging or demos. |
| **Cutoff filtering for time-bound news** | Old events should not answer “what’s happening this week?” style questions after they expire. |

**Why:** Garbage in → garbage out. Cleaning is part of the AI pipeline even though it is not a model: it improves precision, safety, and viva reproducibility.

---

### `ai_response.py` — Gemini layer (optional generative AI)

**Use:**

- Load `GEMINI_API_KEY` from `.env` or the environment.
- Optionally **normalize** awkward queries with Gemini.
- **Polish** retrieved FAQ answers into clear plain text.
- **Analyze** uploaded PDF/image attachments (requires API key).

**AI concepts**

| Concept | Why |
|---|---|
| **Large Language Model (LLM)** | Fluent natural-language answers and document explanation. |
| **Grounded prompting / RAG** | System instructions forbid inventing fees, dates, or contacts; only retrieved context is factual evidence. |
| **Graceful degradation** | If the client or key is missing, return local retrieved text so FAQ still works offline. |
| **Attachment multimodal input** | Students can ask about a form/screenshot without the team OCR-ing every document by hand. |

**Why Gemini is optional:** The project must demonstrate **DSA retrieval** and **classical AI (Naive Bayes)** even without cloud APIs. The LLM is a quality layer, not the sole source of truth.

---

### `index.html` — Frontend UI

**Use:** Branded AskNUST single-page chat: message list, suggestion chips, attachment upload, source cards, localStorage history.

**Concepts:** Client–server JSON API, browser `localStorage` for privacy-preserving history, progressive enhancement of suggestions via `/api/suggest`.

---

### `requirements.txt` — Dependencies

Pinned packages used by the project:

| Package | Role |
|---|---|
| `pandas`, `numpy` | Corpus tables and numeric scoring |
| `scikit-learn` | TF-IDF vectorizers and cosine similarity |
| `google-genai` | Gemini API client |
| `python-dotenv` | Load `.env` safely |

---

### Tests

| File | Purpose |
|---|---|
| `test_clean_chunks.py` | Cleaning, redaction, schema, cutoff behavior |
| `test_chatbot_retrieval.py` | Retrieval quality, Trie, cache, confidence, ranking metrics (Hit@1/3, MRR) |
| `test_app.py` | HTTP request validation, error responses, and privacy-safe request logging |
| `test_gemini.py` | Live Gemini smoke test (needs a real key; not part of the offline suite) |

**Why tests matter:** They prove the DSA structures behave correctly and give measurable IR metrics for the AI/viva evaluation section.

---

### Data and assets

| Path | Use |
|---|---|
| `data/pnec_dataset_updated (2).csv` | Curated FAQ knowledge |
| `data/merit_positions.csv` | Merit / closing-position style rows |
| `data/chunks.jsonl` | Chunked handbook / web document text |
| `data/processed/pnec_knowledge.jsonl` | Generated clean corpus (rebuild with `clean_chunks.py`; gitignored) |
| `assets/*.webp` | AskNUST / NUST branding for the UI |
| `clean_report.json` | Aggregate cleaning stats (gitignored) |

---

### Config, docs, and tooling

| File | Use |
|---|---|
| `.env.example` | Placeholder for `GEMINI_API_KEY` / `GEMINI_MODEL` (safe to commit) |
| `.env` | Real secrets (gitignored — never commit) |
| `.gitignore` | Keeps secrets, venvs, caches, and generated data out of the repo |
| `LICENSE` | MIT license for open distribution |
| `README.md` | Setup, architecture, and team overview |
| `EXPLANATION.md` | This file — concepts and file roles |
| `PROJECT_CONTEXT.md` | Large bundled source/context dump for offline review (optional for graders) |
| `package_safe.ps1` | Builds a submission zip after cleaning; scans for accidental secrets |

---

## 4. DSA concepts — deeper “why”

### 4.1 Trie vs scanning a list

Autocomplete could loop over every FAQ and call `startswith`. That is **O(N·L)** per keystroke. A Trie walks only the typed characters and then collects stored questions under that node — **O(L + output)**. For interactive UI suggestions, that difference matters as the FAQ grows.

### 4.2 Inverted index vs scoring everything

Brute-force cosine against all documents works for tiny demos but wastes work. An inverted index is the same idea search engines use: **term → postings list**. Union of postings for query terms yields a small candidate set; heavy scoring runs only there.

### 4.3 Heaps for top-k

Fully sorting all candidate scores is **O(C log C)**. For UI cards we need a handful of sources (`k ≈ 5`). `heapq.nlargest` is **O(C log k)**, which is the right tool when `k ≪ C`.

### 4.4 LRU cache

Without a cache, every identical demo question rebuilds vectors and scores. An `OrderedDict` gives hash-map lookup plus order tracking: on hit, move to end; on overflow, `popitem(last=False)` drops the least recently used key. That is textbook LRU with **O(1)** operations.

### 4.5 Sets and hash maps elsewhere

- Candidate accumulation uses **sets** (union of postings).
- Stop-word filters and acronym maps are **hash maps / sets** for average O(1) membership.
- Dedup in cleaning uses **hashes** as keys.

These are not decorative — they are how the system stays interactive on ordinary student laptops.

---

## 5. AI concepts — deeper “why”

### 5.1 Information retrieval before generation

The project deliberately separates **finding facts** (IR + DSA) from **wording them** (LLM). That teaches a production-safe AI pattern: models should not be the database of campus fees.

### 5.2 Multinomial Naive Bayes as classical ML

Naive Bayes assumes token independence given the class. That assumption is imperfect but works surprisingly well for short labeled FAQs, trains instantly, and is easy to explain in a viva (priors, likelihoods, Laplace smoothing, argmax over classes).

### 5.3 TF-IDF and BM25 as ranking models

These are classical **AI / IR ranking** methods:

- **TF-IDF** down-weights words that appear everywhere (“student”, “campus”).
- **BM25** adds document-length normalization so long handbook chunks do not dominate simply by containing more words.

Together they act as the project’s main “intelligence” for matching questions to answers without neural embeddings.

### 5.4 Confidence thresholds and out-of-domain rejection

A system that always returns *something* looks smart until it invents a wrong fee. Dual gates (similarity score + lexical overlap) implement a simple **reject option**, which is an important AI safety / UX idea.

### 5.5 RAG with Gemini

When Gemini is enabled:

1. Retrieval selects evidence.
2. The prompt instructs the model to use only that evidence.
3. The model produces readable plain text (and can explain an attached form).

If Gemini fails, the pipeline falls back to the retrieved FAQ answer — **availability over flashy generation**.

---

## 6. How the pieces map to course outcomes

| Course theme | Project evidence |
|---|---|
| **DSA: trees** | Trie for autocomplete |
| **DSA: hashing** | Inverted index, caches, dedup keys, acronym maps |
| **DSA: heaps / priority** | Top-k result selection |
| **DSA: complexity awareness** | Documented O(…) trade-offs in README / this file |
| **AI: classical ML** | Multinomial Naive Bayes category model |
| **AI: NLP / IR** | Normalization, TF-IDF, BM25, hybrid ranking |
| **AI: generative + grounding** | Optional Gemini with retrieval-only facts |
| **Engineering** | Cleaning pipeline, tests, metrics, secret hygiene |

---

## 7. Suggested viva talking points

1. **Why Trie, not a SQL `LIKE` query?** Prefix search complexity and in-memory interactivity.
2. **Why inverted index before TF-IDF?** Candidate pruning.
3. **Why both TF-IDF and BM25?** Short FAQ vs long chunk behavior.
4. **Why LRU?** Demo latency and repeated queries.
5. **Why Naive Bayes instead of a neural classifier?** Speed, explainability, course fit.
6. **Why not ask Gemini first?** Hallucination risk; offline requirement; DSA demonstration.
7. **How do you know it works?** Unit tests + Hit@1 / Hit@3 / MRR / rejection rate.

---

## 8. Rebuild checklist after clone

```powershell
python -m pip install -r requirements.txt
python clean_chunks.py
python train_model.py
python -m unittest -v test_clean_chunks.py test_chatbot_retrieval.py
python app.py
```

Optional Gemini:

```powershell
Copy-Item .env.example .env
# edit .env with your own key
```
