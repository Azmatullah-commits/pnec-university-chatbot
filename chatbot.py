import heapq
import math
import re
from collections import defaultdict, OrderedDict
from threading import RLock

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import (
    ENGLISH_STOP_WORDS,
    CountVectorizer,
    TfidfVectorizer,
)
from sklearn.metrics.pairwise import linear_kernel

from clean_chunks import load_knowledge_records
from text_normalization import (
    ACRONYM_MAP,
    build_vocabulary,
    normalize_index_text,
    normalize_query,
)
from train_model import predict_category
from ai_response import (
    client as gemini_client,
    generate_ai_response,
    normalize_query_with_gemini,
)


data = pd.DataFrame(load_knowledge_records()).fillna("")
data = data[
    (data["question"].astype(str).str.strip() != "")
    & (data["answer"].astype(str).str.strip() != "")
].reset_index(drop=True)

DATASET_COUNT = len(data)
ALL_CATEGORIES = sorted({str(c).strip() for c in data["category"] if str(c).strip()})

vocab = build_vocabulary(
    value
    for column in ("category", "question", "answer", "keywords")
    for value in data[column]
)


# Clean text
def clean_text(text):
    text = str(text).lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# Prepare retrieval indexes.
questions = data["question"].astype(str).tolist()
normalized_questions = [normalize_index_text(question) for question in questions]
search_documents = [
    f"{category} {question} {question} {answer} {' '.join(keywords)}"
    for category, question, answer, keywords in zip(
        data["category"],
        data["question"],
        data["answer"],
        data["keywords"],
    )
]
normalized_search_documents = [
    normalize_index_text(document)
    for document in search_documents
]

TOKEN_PATTERN = r"(?u)\b[a-zA-Z0-9]+(?:[-/][a-zA-Z0-9]+)*\b"
RETRIEVAL_STOP_WORDS = sorted(
    set(ENGLISH_STOP_WORDS)
    - {"no", "not", "when", "where"}
)
question_vectorizer = TfidfVectorizer(
    norm="l2",
    ngram_range=(1, 2),
    stop_words=RETRIEVAL_STOP_WORDS,
    token_pattern=TOKEN_PATTERN,
    sublinear_tf=True,
)
question_vectors = question_vectorizer.fit_transform(normalized_questions)

content_vectorizer = TfidfVectorizer(
    norm="l2",
    ngram_range=(1, 2),
    stop_words=RETRIEVAL_STOP_WORDS,
    token_pattern=TOKEN_PATTERN,
    sublinear_tf=True,
)
content_vectors = content_vectorizer.fit_transform(normalized_search_documents)

character_vectorizer = TfidfVectorizer(
    norm="l2",
    analyzer="char_wb",
    ngram_range=(3, 5),
    sublinear_tf=True,
)
character_vectors = character_vectorizer.fit_transform(search_documents)

bm25_vectorizer = CountVectorizer(
    ngram_range=(1, 2),
    stop_words=RETRIEVAL_STOP_WORDS,
    token_pattern=TOKEN_PATTERN,
)
# BM25 reads term columns on every query. Store them contiguously.
bm25_vectors = bm25_vectorizer.fit_transform(search_documents).tocsc()
bm25_document_lengths = np.asarray(bm25_vectors.sum(axis=1)).ravel()
bm25_average_document_length = max(float(bm25_document_lengths.mean()), 1.0)
bm25_document_frequencies = np.asarray(bm25_vectors.getnnz(axis=0)).ravel()
bm25_analyzer = bm25_vectorizer.build_analyzer()
_retrieval_stop_words = set(RETRIEVAL_STOP_WORDS)
inverted_index = defaultdict(set)
for document_index, document in enumerate(normalized_search_documents):
    for term in set(document.split()) - _retrieval_stop_words:
        inverted_index[term].add(document_index)


# A general degree query should not be dominated by historical cutoffs.
_MERIT_HINTS = frozenset({
    "merit", "cutoff", "list", "rank", "selection", "position", "aggregate",
    "closing", "select", "score", "mark",
})
_MERIT_ROWS = data["category"].str.casefold().eq("merit positions").to_numpy()
_MERIT_BY_YEAR = defaultdict(set)
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
for _idx in np.flatnonzero(_MERIT_ROWS):
    _year = _YEAR.search(str(data.at[_idx, "date"]))
    if _year:
        _MERIT_BY_YEAR[_year.group()].add(int(_idx))

_HOSTEL_ROOM_RANGE = re.compile(
    r"\bRooms?\s+(\d+)\s+to\s+(\d+)\s+\(([^)]+)\)",
    re.IGNORECASE,
)
_HOSTEL_QUERY_ROOM_RANGE = re.compile(
    r"\bRooms?\s+(\d+)\s+to\s+(\d+)\b",
    re.IGNORECASE,
)
_HOSTEL_COUNT_QUESTION = (
    "How many students are listed in the NUST PNEC Boys Hostel?"
)
_HOSTEL_COUNT_ROW = next(
    (
        row
        for _, row in data.iterrows()
        if str(row["question"]).casefold() == _HOSTEL_COUNT_QUESTION.casefold()
    ),
    None,
)
_HOSTEL_ROSTER_ROWS = []
for _, _row in data.iterrows():
    _question = str(_row["question"])
    _room_range = _HOSTEL_ROOM_RANGE.search(_question)
    if (
        _room_range
        and "pnec" in _question.casefold()
        and "boys hostel" in _question.casefold()
        and "students are listed" in _question.casefold()
    ):
        _HOSTEL_ROSTER_ROWS.append(
            (int(_room_range.group(1)), _row)
        )
_HOSTEL_ROSTER_ROWS.sort(key=lambda item: item[0])


def _is_hostel_count_query(question):
    cleaned_question = clean_text(question)
    terms = set(cleaned_question.split())
    asks_for_count = bool(
        terms
        & {
            "count", "many", "number", "occupancy", "occupant",
            "occupants", "resident", "residents", "total",
        }
    )
    asks_about_people = bool(
        terms & {"student", "students", "people", "resident", "residents"}
    )
    return (
        "hostel" in terms
        and asks_for_count
        and asks_about_people
        and not re.search(r"\brooms?\s+\d+\b", cleaned_question)
    )


def _hostel_count_context():
    if _HOSTEL_COUNT_ROW is None:
        return []
    item = {
        "category": _HOSTEL_COUNT_ROW["category"],
        "question": _HOSTEL_COUNT_ROW["question"],
        "answer": _HOSTEL_COUNT_ROW["answer"],
        "score": 1.0,
    }
    if _HOSTEL_COUNT_ROW.get("url", ""):
        item["source_url"] = _HOSTEL_COUNT_ROW["url"]
    if _HOSTEL_COUNT_ROW.get("source", ""):
        item["source"] = _HOSTEL_COUNT_ROW["source"]
    return [item]


def _is_hostel_roster_query(question):
    cleaned_question = clean_text(question)
    has_room_range = _HOSTEL_QUERY_ROOM_RANGE.search(cleaned_question)
    if re.search(r"\brooms?\s+\d+\b", cleaned_question) and not has_room_range:
        return False
    terms = set(cleaned_question.split())
    list_terms = {
        "list", "listed", "name", "names", "occupant", "occupants",
        "resident", "residents", "roster",
    }
    residence_terms = {"live", "living", "reside", "residing", "stay", "staying"}
    asks_who_lives_there = (
        bool(terms & {"who", "which"})
        and bool(terms & residence_terms)
    )
    asks_for_roster = bool(terms & list_terms) or asks_who_lives_there
    asks_about_eligibility = bool(
        terms & {"eligible", "eligibility", "qualify", "qualification", "criteria"}
    )
    return (
        "hostel" in terms
        and bool(terms & {"student", "students"})
        and asks_for_roster
        and not asks_about_eligibility
    )


def _hostel_roster_context(question):
    context = []
    requested_range = _HOSTEL_QUERY_ROOM_RANGE.search(question)
    for _, row in _HOSTEL_ROSTER_ROWS:
        room_range = _HOSTEL_ROOM_RANGE.search(str(row["question"]))
        if requested_range and (
            not room_range
            or int(room_range.group(1)) != int(requested_range.group(1))
            or int(room_range.group(2)) != int(requested_range.group(2))
        ):
            continue
        item = {
            "category": row["category"],
            "question": row["question"],
            "answer": row["answer"],
            "score": 1.0,
        }
        if row.get("url", ""):
            item["source_url"] = row["url"]
        if row.get("source", ""):
            item["source"] = row["source"]
        context.append(item)
    return context


def _format_hostel_roster_answer(context):
    parts = [
        "The posted NUST PNEC Boys Hostel board lists students by room.",
        "",
    ]
    source_urls = []
    has_faint_digits = False

    for item in context:
        question = str(item.get("question", ""))
        room_range = _HOSTEL_ROOM_RANGE.search(question)
        answer = str(item.get("answer", "")).strip()
        first_room = re.search(r"\bRoom\s+\d{1,2}\s*:", answer, re.IGNORECASE)
        if not room_range or not first_room:
            continue

        parts.append(
            f"Rooms {room_range.group(1)} to {room_range.group(2)} "
            f"({room_range.group(3)})"
        )
        entries = re.split(
            r";\s*(?=Room\s+\d{1,2}\s*:)",
            answer[first_room.start():],
            flags=re.IGNORECASE,
        )
        parts.extend(
            entry.strip().replace(";", ",")
            for entry in entries
            if entry.strip()
        )

        source_url = item.get("source_url", "")
        if source_url and source_url not in source_urls:
            source_urls.append(source_url)
        source_text = f"{item.get('source', '')} {answer}".casefold()
        has_faint_digits = has_faint_digits or "faint" in source_text

    note_parts = []
    if has_faint_digits:
        note_parts.append("Some roll-number digits are faint in the source board.")
    if source_urls:
        note_parts.append("Source: " + ", ".join(source_urls))
    if note_parts:
        parts.extend(["", "Note: " + " ".join(note_parts)])

    return "\n".join(parts).strip()


def _requested_merit_years(query):
    """Constrain dated cutoff/list lookups, leaving formula questions alone."""
    years = frozenset(_YEAR.findall(query))
    if not years:
        return frozenset()
    text = clean_text(query)
    if re.search(
        r"\b(?:cut\s*off|closing (?:merit|rank|position)|last merit|"
        r"merit (?:positions?|lists?|rank|cutoff)|selection lists?)\b",
        text,
    ):
        return years
    # A short prompt like "PNEC BSCS merit 2026" usually asks about a list.
    if re.search(r"\bmerit\b", text) and not re.search(
        r"\b(?:weight\w*|calculat\w*|formula|eligibility|scholarships?|"
        r"financial aid|criteria|policy|policies|based)\b", text,
    ):
        return years
    return frozenset()


class _TrieNode:
    def __init__(self):
        self.children = {}
        self.questions = set()


class Trie:
    """Prefix index for FAQ suggestions: O(L) insert/search, L = token length."""

    def __init__(self):
        self.root = _TrieNode()

    def insert(self, token, question):
        node = self.root
        for character in token:
            node = node.children.setdefault(character, _TrieNode())
            node.questions.add(question)

    def autocomplete(self, prefix, limit=6):
        node = self.root
        for character in prefix:
            node = node.children.get(character)
            if node is None:
                return []
        return sorted(node.questions)[:max(1, limit)]


trie = Trie()
for question, keywords in zip(data["question"], data["keywords"]):
    for token in set(normalize_index_text(question).split()):
        trie.insert(token, question)
    if isinstance(keywords, list):
        for keyword in keywords:
            for token in set(normalize_index_text(keyword).split()):
                trie.insert(token, question)

_RETRIEVAL_CACHE_MAX_SIZE = 256
_retrieval_cache = OrderedDict()
_retrieval_cache_hits = 0
_retrieval_cache_misses = 0
_retrieval_cache_lock = RLock()


# Identify question category
def get_category(question):

    q = normalize_query(question, vocab)

    # Library
    if any(word in q for word in [
        "library", "book", "books", "printing",
        "thesis", "periodical"
    ]):
        return ["Library"]

    # Campus map and facilities
    if (
        any(phrase in q for phrase in [
            "campus map", "academic block", "landmark",
        ])
        or (
            "campus" in q
            and any(word in q for word in ["block", "building", "map"])
        )
    ):
        return ["Student Life"]

    # Student life and food
    if any(word in q for word in [
        "sport", "sports", "gym", "gymnasium",
        "badminton", "cricket", "tennis", "squash",
        "basketball", "volleyball", "futsal",
        "snooker", "football", "society", "societies",
        "club", "counselling", "counseling",
        "cafe", "cafeteria", "canteen", "snacks",
        "food", "eat", "meal", "restaurant", "dining",
        "refreshments"
    ]):
        return ["Student Life"]

    # Hostel
    if any(word in q for word in [
        "hostel", "accommodation", "dormitory"
    ]):
        return ["Student Life", "Admissions"]

    # Transport
    if any(word in q for word in [
        "transport", "bus", "route", "pickup", "drop"
    ]):
        return ["Transport"]

    if "merit" in q.split() or "selection list" in q or "closing merit" in q:
        return ["Admissions"]

    # Computer Science
    if any(word in q for word in [
        "computer science", "cs department", "bscs",
        "programming", "data science", "cyber security",
        "artificial intelligence"
    ]):
        return ["Computer Science"]

    # Departments
    if any(word in q for word in [
        "department", "departments", "hod"
    ]):
        return ["Departments"]

    # Admissions
    if any(word in q for word in [
        "admission", "apply", "eligibility", "joining",
        "scholarship", "financial aid", "fee", "fees",
        "tuition", "net", "merit", "entry test",
        "matric", "intermediate", "percentage",
        "sat", "act", "loan", "installment"
    ]):
        return ["Admissions"]

    # General contact
    if any(word in q for word in [
        "phone", "number", "email", "contact",
        "registrar", "address", "telephone"
    ]):
        return ["Contact"]

    # General PNEC questions
    if any(phrase in q for phrase in [
        "what is pnec",
        "tell me about pnec",
        "about pnec",
        "what does pnec stand for",
        "where is pnec located"
    ]):
        return ["General"]

    # Naive Bayes category prediction
    try:
        category = predict_category(question)

        if isinstance(category, list):
            return category

        return [category]

    except Exception as error:
        print("Category prediction error:", error)
        return ["General"]


_CONTEXT_REFERENCE_WORDS = frozenset({
    "it", "its", "they", "their", "that", "this", "them", "these", "those",
})
_FOLLOW_UP_TOPIC_PHRASES = (
    "industrial and manufacturing engineering",
    "electrical engineering",
    "mechanical engineering",
    "computer science",
    "data science",
    "artificial intelligence",
    "naval architecture",
    "academic calendar",
    "financial aid",
    "swimming pool",
    "library",
    "hostel",
    "transport",
    "scholarship",
    "mess",
    "cafeteria",
    "canteen",
    "qalam portal",
    "lms portal",
    "department",
)
_FOLLOW_UP_INTENTS = (
    (
        "fee",
        {"fee", "fees", "tuition", "cost", "charge", "charges", "much"},
    ),
    (
        "opening timings",
        {
            "hour", "hours", "time", "timing", "timings",
            "open", "opening", "close", "closing",
        },
    ),
    ("location", {"where", "location", "located", "find"}),
    ("contact number", {"phone", "number", "email", "contact", "call", "reach"}),
    ("availability", {"available", "availability", "vacancy", "vacancies"}),
)


def _contextual_follow_up_query(user_question, previous_question):
    normalized_previous = normalize_query(previous_question, vocab)
    normalized_follow_up = normalize_query(user_question, vocab)
    follow_up_terms = set(normalized_follow_up.split())

    topic = next(
        (
            normalize_query(topic_phrase, vocab)
            for topic_phrase in _FOLLOW_UP_TOPIC_PHRASES
            if normalize_query(topic_phrase, vocab) in normalized_previous
        ),
        None,
    )
    if not topic:
        return None

    intent = next(
        (
            phrase
            for phrase, terms in _FOLLOW_UP_INTENTS
            if follow_up_terms.intersection(terms)
        ),
        None,
    )
    if not intent:
        return None

    identifiers = re.findall(
        r"\b(?:[A-Za-z]{2,}-\d[\w-]*|\d{4})\b",
        f"{previous_question} {user_question}",
    )
    scope = " ".join(dict.fromkeys(identifiers))
    return f"{topic} {intent} at PNEC {scope}".strip()


# Resolve follow-up questions
def is_follow_up_question(question, prior_question=False):
    q = normalize_query(question, vocab)
    prefixes = (
        "what about",
        "and what",
        "how about",
        "and on",
        "and for",
        "what if",
    )
    if q.startswith(prefixes):
        return True

    words = q.split()
    pronouns = {
        "it", "its", "they", "their", "there", "that", "this",
        "them", "these", "those", "also", "more", "then",
    }
    short_follow_up_words = {
        "and", "contact", "exact", "hours", "location", "number",
        "phone", "timings", "when", "where", "how", "why",
        "monday", "tuesday", "wednesday", "thursday", "friday",
        "saturday", "sunday",
    }
    if prior_question:
        return (
            any(word in _CONTEXT_REFERENCE_WORDS for word in words)
            or (
                len(words) <= 3
                and any(
                    word in short_follow_up_words or word in pronouns
                    for word in words
                )
            )
        )
    return (
        any(word in pronouns for word in words)
        or (len(words) <= 3 and any(word in short_follow_up_words for word in words))
    )


def resolve_follow_up(user_question, chat_history):
    q = normalize_query(user_question, vocab)
    if not chat_history or not is_follow_up_question(user_question):
        return user_question

    explicit_topic_terms = [
        "admission", "apply", "eligibility", "scholarship",
        "financial aid", "fee", "fees", "tuition",
        "transport", "bus", "route", "pickup", "drop",
        "calendar", "academic calendar", "department",
        "computer science", "bscs", "programming",
        "library", "book", "cafeteria", "cafe", "canteen",
        "hostel", "sports", "gym", "mess", "meal", "lunch",
        "breakfast", "dinner", "sehri", "iftar", "pool",
        "shop", "qalam", "lms",
    ]
    is_continuation = q.startswith((
        "what about", "and what", "how about", "and on", "and for", "what if"
    ))
    has_context_reference = any(
        word in _CONTEXT_REFERENCE_WORDS for word in q.split()
    )
    if (
        not is_continuation
        and not has_context_reference
        and any(term in q for term in explicit_topic_terms)
    ):
        return user_question

    for message in reversed(chat_history):
        if message.get("role") != "user":
            continue
        previous_question = str(message.get("content", "")).strip()
        if not previous_question or is_follow_up_question(
            previous_question,
            prior_question=True,
        ):
            continue
        previous_clean = normalize_query(previous_question, vocab)

        if "library" in previous_clean:
            if any(word in q for word in ["contact", "phone", "number", "call", "email"]):
                return "What is the PNEC library phone number?"
            if any(word in q for word in ["location", "where", "reach", "direction"]):
                return "Where is the PNEC library located?"

        if has_context_reference:
            contextual_question = _contextual_follow_up_query(
                user_question,
                previous_question,
            )
            if contextual_question:
                return contextual_question

        return f"{previous_question}. Follow-up: {user_question}"

    return user_question


def _copy_retrieval_metadata(metadata, cache_hit=None):
    return {
        **metadata,
        "context": [dict(item) for item in metadata["context"]],
        "cache_hit": metadata["cache_hit"] if cache_hit is None else cache_hit,
    }


def get_retrieval_cache_info():
    with _retrieval_cache_lock:
        return {
            "hits": _retrieval_cache_hits,
            "misses": _retrieval_cache_misses,
            "size": len(_retrieval_cache),
            "max_size": _RETRIEVAL_CACHE_MAX_SIZE,
        }


def clear_retrieval_cache():
    global _retrieval_cache_hits, _retrieval_cache_misses
    with _retrieval_cache_lock:
        _retrieval_cache.clear()
        _retrieval_cache_hits = 0
        _retrieval_cache_misses = 0


def suggest_questions(user_query, limit=6):
    """Return FAQ question suggestions for a typed prefix using the Trie."""
    normalized_query = normalize_query(user_query, vocab)
    tokens = normalized_query.split()
    if not tokens or len(tokens[-1]) < 2:
        return []

    preceding_terms = set(tokens[:-1])
    suggestions = trie.autocomplete(tokens[-1], limit=max(100, limit * 10))
    filtered = [
        question for question in suggestions
        if preceding_terms.issubset(set(normalize_index_text(question).split()))
    ]
    return filtered[:max(1, limit)]


def retrieve_with_metadata(user_question, categories=None, top_k=5):
    global _retrieval_cache_hits, _retrieval_cache_misses
    query = str(user_question).strip()
    if not query:
        return {
            "context": [],
            "normalized_query": "",
            "score": 0.0,
            "lexical_overlap": 0.0,
            "confident": False,
            "cache_hit": False,
        }

    normalized_query = normalize_query(query, vocab)
    category_key = tuple(
        sorted(str(category).casefold() for category in (categories or []))
    )
    requested_years = _requested_merit_years(query)
    # Character n-grams depend on the typed spelling, even for equivalent stems.
    cache_key = (max(1, top_k), normalized_query, category_key, clean_text(query))
    with _retrieval_cache_lock:
        cached = _retrieval_cache.get(cache_key)
        if cached is not None:
            _retrieval_cache_hits += 1
            _retrieval_cache.move_to_end(cache_key)
            return _copy_retrieval_metadata(cached, cache_hit=True)
        _retrieval_cache_misses += 1

    if _is_hostel_count_query(query) and _HOSTEL_COUNT_ROW is not None:
        result = {
            "context": _hostel_count_context(),
            "normalized_query": normalized_query,
            "score": 1.0,
            "lexical_overlap": 1.0,
            "confident": True,
            "cache_hit": False,
        }
        _store_retrieval_cache(cache_key, result)
        return _copy_retrieval_metadata(result)

    if _is_hostel_roster_query(query) and _HOSTEL_ROSTER_ROWS:
        roster_context = _hostel_roster_context(query)
        result = {
            "context": roster_context,
            "normalized_query": normalized_query,
            "score": 1.0 if roster_context else 0.0,
            "lexical_overlap": 1.0 if roster_context else 0.0,
            "confident": bool(roster_context),
            "cache_hit": False,
        }
        _store_retrieval_cache(cache_key, result)
        return _copy_retrieval_metadata(result)

    query_terms = set(normalized_query.split()) - _retrieval_stop_words
    candidate_indices = set()
    for term in query_terms:
        candidate_indices.update(inverted_index.get(term, ()))
    if requested_years:
        # Ask for one year at a time. Never substitute a different year's list.
        if len(requested_years) != 1:
            candidate_indices.clear()
        else:
            year = next(iter(requested_years))
            candidate_indices.intersection_update(_MERIT_BY_YEAR.get(year, ()))
    if not candidate_indices:
        result = {
            "context": [],
            "normalized_query": normalized_query,
            "score": 0.0,
            "lexical_overlap": 0.0,
            "confident": False,
            "cache_hit": False,
        }
        _store_retrieval_cache(cache_key, result)
        return _copy_retrieval_metadata(result)

    # Dot products equal cosine similarity for the L2-normalized TF-IDF rows.
    question_score = linear_kernel(
        question_vectorizer.transform([normalized_query]),
        question_vectors,
    )[0]
    content_score = linear_kernel(
        content_vectorizer.transform([normalized_query]),
        content_vectors,
    )[0]
    character_score = linear_kernel(
        character_vectorizer.transform([clean_text(query)]),
        character_vectors,
    )[0]

    bm25_score = np.zeros(len(data), dtype=float)
    analyzed_query_terms = set(bm25_analyzer(normalized_query))
    document_count = len(data)
    for term in analyzed_query_terms:
        term_index = bm25_vectorizer.vocabulary_.get(term)
        if term_index is None:
            continue

        frequencies = bm25_vectors.getcol(term_index).toarray().ravel()
        document_frequency = bm25_document_frequencies[term_index]
        inverse_document_frequency = math.log(
            1 + (document_count - document_frequency + 0.5)
            / (document_frequency + 0.5)
        )
        length_normalization = (
            1 - 0.75
            + 0.75 * bm25_document_lengths / bm25_average_document_length
        )
        bm25_score += (
            inverse_document_frequency
            * frequencies
            * 2.5
            / (frequencies + 1.5 * length_normalization + 1e-12)
        )

    maximum_bm25_score = float(bm25_score.max())
    if maximum_bm25_score > 0:
        bm25_score /= maximum_bm25_score

    scores = (
        0.35 * question_score
        + 0.30 * content_score
        + 0.10 * character_score
        + 0.25 * bm25_score
    )

    # Prefer a record that contains the user's complete meaningful phrase over
    # a broad category page that happens to score higher for one keyword. For
    # example, "academic calendar" should select a handbook passage containing
    # that phrase instead of a generic "Academics" page. The bonus is limited
    # to two or more non-stop words, so it cannot make unrelated one-word
    # questions appear confident.
    meaningful_phrase_terms = [
        term for term in normalized_query.split()
        if term not in _retrieval_stop_words
    ]
    if len(meaningful_phrase_terms) >= 2:
        meaningful_phrase = " ".join(meaningful_phrase_terms)
        phrase_matches = np.fromiter(
            (meaningful_phrase in document for document in normalized_search_documents),
            dtype=bool,
            count=len(normalized_search_documents),
        )
        scores += np.where(phrase_matches & (scores > 0), 0.20, 0)

    if categories:
        category_names = {str(category).casefold() for category in categories}
        if "admissions" in category_names:
            category_names.add("merit positions")
        category_matches = data["category"].str.casefold().isin(category_names).to_numpy()
        scores += np.where(category_matches & (scores > 0), 0.05, 0)

    if {"merit", "selection", "closing", "cutoff"} & query_terms:
        scores += np.where(_MERIT_ROWS & (scores > 0), 0.25, 0)

    query_years = [term for term in query_terms if term.isdigit() and len(term) == 4]
    if query_years:
        year_pattern = r"\b(?:" + "|".join(re.escape(y) for y in query_years) + r")\b"
        year_matches = data["question"].str.contains(year_pattern, regex=True).to_numpy()
        scores += np.where(year_matches & (scores > 0), 0.15, 0)

    if not requested_years and query_terms.isdisjoint(_MERIT_HINTS):
        scores[_MERIT_ROWS] *= 0.30

    best_index = max(candidate_indices, key=lambda index: scores[index])
    best_score = float(scores[best_index])
    document_terms = set(normalized_search_documents[best_index].split())
    confidence_terms = query_terms - set(ENGLISH_STOP_WORDS)
    if not confidence_terms:
        confidence_terms = query_terms
    overlap_count = len(confidence_terms.intersection(document_terms))
    lexical_overlap = overlap_count / max(1, len(confidence_terms))
    minimum_overlap = 1 if len(confidence_terms) == 1 else 2
    if (
        best_score < 0.10
        or overlap_count < minimum_overlap
        or lexical_overlap < 0.20
    ):
        result = {
            "context": [],
            "normalized_query": normalized_query,
            "score": best_score,
            "lexical_overlap": lexical_overlap,
            "confident": False,
            "cache_hit": False,
        }
        _store_retrieval_cache(cache_key, result)
        return _copy_retrieval_metadata(result)

    minimum_score = max(0.06, best_score * 0.40)
    results = []
    ranked_indices = heapq.nlargest(
        max(1, top_k),
        (
            (float(scores[index]), -index)
            for index in candidate_indices
            if scores[index] >= minimum_score
        ),
    )
    for score, negated_index in ranked_indices:
        index = -negated_index
        row = data.iloc[index]
        result = {
            "category": row["category"],
            "question": row["question"],
            "answer": row["answer"],
            "score": score,
        }
        source_url = row.get("url", "")
        if source_url:
            result["source_url"] = source_url
        source = row.get("source", "")
        if source:
            result["source"] = source
        results.append(result)

    result = {
        "context": results,
        "normalized_query": normalized_query,
        "score": best_score,
        "lexical_overlap": lexical_overlap,
        "confident": bool(results),
        "cache_hit": False,
    }
    _store_retrieval_cache(cache_key, result)
    return _copy_retrieval_metadata(result)


def _store_retrieval_cache(key, value):
    with _retrieval_cache_lock:
        _retrieval_cache[key] = _copy_retrieval_metadata(value)
        _retrieval_cache.move_to_end(key)
        if len(_retrieval_cache) > _RETRIEVAL_CACHE_MAX_SIZE:
            _retrieval_cache.popitem(last=False)


def retrieve_context(user_question, categories=None, top_k=5):
    return retrieve_with_metadata(
        user_question,
        categories=categories,
        top_k=top_k,
    )["context"]


def _format_merit_list_answer(user_question, faq):
    answer = str(faq["answer"])
    positions = [
        (int(match.group("list_number")), int(match.group("position")))
        for match in re.finditer(
            r"\b(?P<list_number>\d+)(?:st|nd|rd|th)"
            r"(?:\s*\(Final\))?\s*:\s*(?P<position>[\d,]+)",
            answer,
            flags=re.IGNORECASE,
        )
    ]
    if len(positions) < 3 or positions[-1][0] != 12:
        return None

    question = str(faq["question"])
    details = re.search(
        r"\bfor (?P<program>.+?) at (?P<campus>[^,]+),\s*"
        r"(?P<city>.+?) in NUST UG Admissions (?P<year>\d{4})\b",
        question,
        flags=re.IGNORECASE,
    )
    if not details:
        return None

    program = details.group("program").strip()
    campus = details.group("campus").strip()
    city = details.group("city").strip()
    year = details.group("year")
    normalized_query = normalize_query(user_question, vocab)
    query_terms = set(normalized_query.split())
    full_list_requested = (
        bool(re.search(r"\bmerit list 1 to \d+\b", normalized_query))
        or "full list" in normalized_query
        or {"all", "merit", "list"}.issubset(query_terms)
    )
    first_and_last_requested = (
        "first" in query_terms
        and bool({"last", "final"}.intersection(clean_text(user_question).split()))
    )
    first_requested = "first" in query_terms

    if full_list_requested:
        selected_positions = positions
        first_sentence = (
            f"Here are the full closing merit positions for {program} at "
            f"{campus}, {city} in {year}."
        )
        item_lines = [
            f"Merit list {list_number}: {position}"
            for list_number, position in selected_positions
        ]
    elif first_and_last_requested:
        first_sentence = (
            f"The first and final closing merit positions for {program} at "
            f"{campus}, {city} in {year} are listed below."
        )
        item_lines = [
            f"First merit list: {positions[0][1]}",
            f"Final merit list: {positions[-1][1]}",
        ]
    elif first_requested:
        first_sentence = (
            f"The first closing merit position for {program} at {campus}, "
            f"{city} in {year} was {positions[0][1]}."
        )
        item_lines = [f"First merit list: {positions[0][1]}"]
    else:
        first_sentence = (
            f"The final closing merit position for {program} at {campus}, "
            f"{city} in {year} was {positions[-1][1]}."
        )
        item_lines = [
            f"Final merit list {positions[-1][0]}: {positions[-1][1]}"
        ]

    title = f"{program} closing merit positions"
    summary = f"Final closing position: {positions[-1][1]}"
    source_url = faq.get("source_url")
    source_label = (
        f"Official reference: {source_url}. " if source_url else ""
    )
    note = (
        "Note: "
        f"{source_label}These positions are based on unofficial "
        "third-party compilations. Confirm official merits with "
        "NUST Admissions."
    )
    return (
        f"{first_sentence}\n\n{title}\n"
        + "\n".join(item_lines)
        + f"\n\n{summary}\n\n{note}"
    )


# Main chatbot function
def find_answer(
    user_question,
    chat_history=None,
    include_metadata=False,
    top_k=5,
    use_gemini=True,
    use_llm_normalization=False,
):
    def finish(reply, retrieval=None, categories=None, mode_override=None):
        if not include_metadata:
            return reply
        retrieval = retrieval or {
            "context": [],
            "normalized_query": normalize_query(user_question, vocab),
            "score": 0.0,
            "lexical_overlap": 0.0,
            "confident": False,
            "cache_hit": False,
        }
        sources = [
            {
                "category": item.get("category", ""),
                "question": item.get("question", ""),
                "answer": item.get("answer", "")[:320],
                "url": item.get("source_url", ""),
                "score": round(float(item.get("score", 0.0)), 4),
            }
            for item in retrieval["context"]
        ]
        if retrieval["confident"]:
            mode = mode_override or (
                "Gemini + FAQ"
                if (use_gemini and gemini_client is not None)
                else "Offline FAQ"
            )
        else:
            mode = "Low Confidence"
        intent = (categories or ["General"])[0]
        return {
            "reply": reply,
            "sources": sources,
            "metadata": {
                "mode": mode,
                "category": intent,
                "intent": intent,
                "score": round(float(retrieval["score"]), 4),
                "cache_hit": retrieval["cache_hit"],
                "normalized_query": retrieval["normalized_query"],
                "confident": retrieval["confident"],
                "suggested_categories": categories or [],
            },
        }

    cleaned_input = clean_text(user_question)

    if not cleaned_input:
        return finish("Please enter a valid question.")

    # Greeting handling
    if cleaned_input in [
        "hi", "hello", "hey", "salam",
        "assalamualaikum", "assalamu alaikum",
        "good morning", "good afternoon",
        "good evening"
    ]:
        return finish(
            "Hello! Welcome to PNEC AI. "
            "How can I help you with university life, "
            "academics, admissions or campus facilities?"
        )

    # Thank you handling
    if cleaned_input in [
        "thankyou", "thank you", "thanks",
        "thnakyou", "thnkyou", "thx",
        "shukriya", "jazakallah"
    ]:
        return finish(
            "You're most welcome! 😊 "
            "Feel free to ask me anything about PNEC. "
            "I'm here to help!"
        )

    # General administration contact
    admin_words = [
        "administration", "admin office",
        "administrative office", "information desk"
    ]

    contact_words = [
        "contact", "phone", "number",
        "email", "call", "reach"
    ]

    if (
        any(word in cleaned_input for word in admin_words)
        and any(word in cleaned_input for word in contact_words)
    ):
        context = [{
            "question": "General PNEC Information Desk contact",
            "answer": (
                "Phone: +92-21-48503029. "
                "Email: csa@pnec.nust.edu.pk. "
                "These details should be verified through "
                "the official PNEC website."
            )
        }]

        return finish(
            generate_ai_response(
                user_question, context, chat_history, use_gemini=use_gemini
            )
        )

    # Resolve follow-up question
    retrieval_question = resolve_follow_up(
        user_question, chat_history
    )
    if use_llm_normalization:
        retrieval_question = normalize_query_with_gemini(
            retrieval_question, ACRONYM_MAP
        )

    # Detect category
    categories = get_category(retrieval_question)

    # Hostel availability protection
    if "hostel" in cleaned_input and any(word in cleaned_input for word in [
        "available", "availability", "vacancy",
        "vacancies", "room allocation", "can i stay"
    ]):
        context = [{
            "question": "Hostel availability",
            "answer": (
                "Current hostel availability and room allocation "
                "cannot be confirmed. Students should contact "
                "PNEC administration for current information."
            )
        }]

        return finish(
            generate_ai_response(
                user_question, context, chat_history, use_gemini=use_gemini
            )
        )

    retrieval = retrieve_with_metadata(
        retrieval_question,
        categories=categories,
        top_k=max(1, int(top_k)),
    )
    retrieved_context = retrieval["context"]

    if _is_hostel_count_query(retrieval_question) and retrieved_context:
        return finish(
            retrieved_context[0]["answer"],
            retrieval,
            categories,
            mode_override="Local FAQ",
        )

    if _is_hostel_roster_query(retrieval_question) and retrieved_context:
        return finish(
            _format_hostel_roster_answer(retrieved_context),
            retrieval,
            categories,
            mode_override="Local FAQ",
        )

    if not retrieved_context:
        years = _requested_merit_years(retrieval_question)
        if years:
            if len(years) > 1:
                reply = "Please ask for one merit year at a time."
            else:
                year = next(iter(years))
                reply = (
                    f"I couldn't verify a matching merit list for {year}. "
                    "Please check with NUST Admissions."
                )
            return finish(reply, retrieval, categories)
        suggested = ", ".join(categories) if categories else "Admissions, Academics, Library, Transport"
        return finish(
            "I couldn't find enough verified information to answer "
            "confidently. Try asking about "
            f"{suggested}, or confirm with the relevant official "
            "NUST PNEC office (Qalam / LMS / Department).",
            retrieval,
            categories,
        )

    normalized_retrieval_question = set(
        normalize_query(retrieval_question, vocab).split()
    )
    if (
        {"merit", "list"}.issubset(normalized_retrieval_question)
        and re.search(
            r"\b12th\s+\(final\)\s*:",
            retrieved_context[0]["answer"],
            flags=re.IGNORECASE,
        )
    ):
        formatted_answer = _format_merit_list_answer(
            retrieval_question,
            retrieved_context[0],
        )
        if formatted_answer:
            return finish(formatted_answer, retrieval, categories)

    return finish(
        generate_ai_response(
            user_question,
            retrieved_context,
            chat_history,
            use_gemini=use_gemini,
        ),
        retrieval,
        categories,
    )
