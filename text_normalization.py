import re
from difflib import get_close_matches


TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+(?:[-/][A-Za-z0-9]+)*")
FUZZY_MATCH_CUTOFF = 0.82

ACRONYM_MAP = {
    "lyb": "library",
    "lib": "library",
    "acad": "academic",
    "admin": "administration",
    "reg": "registration",
    "dept": "department",
    "ee": "electrical engineering",
    "me": "mechanical engineering",
    "cs": "computer science",
    "im": "industrial and manufacturing engineering",
    "bba": "business administration",
    "qalam": "qalam portal",
    "lms": "lms portal",
    "examcell": "exam cell",
    "cafe": "cafeteria",
    "host": "hostel",
    "cms": "campus management system",
    "gcr": "girls common room",
    "pdc": "professional development center",
    "csa": "civilian student adviser",
    "epe": "electronics and power engineering",
    "na": "naval architecture",
    "rds": "robotics and dynamic systems",
    "ndt": "non destructive testing",
    "psrl": "power systems research lab",
    "c3a": "center for counselling and career advisor",
    "caimsp": "certified artificial intelligence management system professional",
    "opac": "online public access catalog",
    "erp": "enterprise resource planning",
    "ilo": "industrial liaison officer",
    "bscs": "bs computer science",
    "hssc": "higher secondary school certificate",
    "ssc": "secondary school certificate",
    "ug": "undergraduate",
    "pg": "postgraduate",
    "hod": "head of department",
    "fyp": "final year project",
    "cr": "class representative",
    "cgpa": "cumulative grade point average",
    "gpa": "grade point average",
    "dsa": "data structures and algorithms",
    "cn": "computer network",
    "ai": "artificial intelligence",
    "os": "operating system",
    "pnec": "pnec",
    "nust": "nust",
    "beruni": "beruni",
    "jauhar": "pns jauhar",
    "h12": "h-12 islamabad",
    "h-12": "h-12 islamabad",
    "seecs": "seecs school of electrical engineering and computer science",
    "smme": "smme school of mechanical and manufacturing engineering",
    "scee": "scee school of civil and environmental engineering",
    "scme": "scme school of chemical and materials engineering",
    "nice": "nice nust institute of civil engineering",
    "igis": "igis institute of geographical information systems",
    "sns": "sns school of natural sciences",
    "asab": "asab atta ur rahman school of applied biosciences",
    "nbs": "nbs nust business school",
    "s3h": "s3h school of social sciences and humanities",
    "sada": "sada school of art design and architecture",
    "jsppl": "jsppl school of politics and policy leadership",
    "uspcase": "uspcas-e us pakistan center for advanced studies in energy",
    "uspcas-e": "uspcas-e us pakistan center for advanced studies in energy",
    "rcms": "rcms research center for modeling and simulation",
    "nshs": "nshs nust school of health sciences",
    "ceme": "ceme college of electrical and mechanical engineering rawalpindi",
    "eme": "ceme college of electrical and mechanical engineering rawalpindi",
    "mcs": "mcs military college of signals rawalpindi",
    "mce": "mce military college of engineering risalpur",
    "cae": "cae college of aeronautical engineering risalpur",
    "nbc": "nbc nust balochistan campus quetta",
    "bsai": "bs artificial intelligence",
    "bsds": "bs data science",
    "bsse": "bs software engineering",
    "bese": "be software engineering",
    "bsee": "be electrical engineering",
    "beee": "be electrical engineering",
    "bsme": "be mechanical engineering",
    "beme": "be mechanical engineering",
    "bece": "be computer engineering",
    "infosec": "information security",
    "cybr": "cyber security",
    "acf": "accounting and finance",
    "dbms": "database management systems",
    "oop": "object oriented programming",
    "pf": "programming fundamentals",
    "coal": "computer organization and assembly language",
    "cutoff": "closing merit",
    "cut-off": "closing merit",
    "requirement": "eligibility",
    "requirements": "eligibility",
    "wifi": "wireless internet",
    "id": "identification",
}

_AMBIGUOUS_ACRONYMS = {
    "me": {"block", "degree", "department", "dept", "engineering", "program"},
    "im": {"degree", "department", "dept", "engineering", "manufacturing", "program"},
}

_UPPERCASE_ONLY_ACRONYMS = {"cr", "cn", "ai", "os", "id"}

_UNSTEMMABLE_WORDS = {
    "analysis",
    "basis",
    "crisis",
    "does",
    "goes",
    "has",
    "his",
    "news",
    "series",
    "species",
    "thesis",
    "this",
    "was",
    "yes",
}

_ES_SUFFIXES = ("ches", "shes", "sses", "xes", "zes")


def simple_stem(word):
    word = str(word).lower()
    if len(word) <= 3 or not word.isalpha() or word in _UNSTEMMABLE_WORDS:
        return word

    while True:
        if word.endswith("ies") and len(word) > 4:
            word = word[:-3] + "y"
            break
        if word.endswith("ing") and len(word) > 5 and len(word) - 3 >= 3:
            word = word[:-3]
            continue
        if word.endswith("ed") and len(word) > 4 and len(word) - 2 >= 3:
            word = word[:-2]
            continue
        if (
            word.endswith(_ES_SUFFIXES)
            and len(word) > 4
            and len(word) - 2 >= 3
        ):
            word = word[:-2]
            continue
        if (
            word.endswith("s")
            and not word.endswith("ss")
            and len(word) > 3
            and len(word) - 1 >= 3
        ):
            word = word[:-1]
            continue
        break

    return word


def _is_exact_code(token):
    return any(character.isdigit() for character in token) or "-" in token or "/" in token


def _should_expand_acronym(token, original_token, tokens, index):
    if token in _UPPERCASE_ONLY_ACRONYMS and not original_token.isupper():
        return False
    if token not in _AMBIGUOUS_ACRONYMS:
        return True
    if original_token.isupper():
        return True

    neighbors = set()
    if index > 0:
        neighbors.add(tokens[index - 1].lower())
    if index + 1 < len(tokens):
        neighbors.add(tokens[index + 1].lower())
    return bool(neighbors.intersection(_AMBIGUOUS_ACRONYMS[token]))


def _expand_tokens(tokens):
    expanded = []
    index = 0
    while index < len(tokens):
        original_token = tokens[index]
        token = original_token.lower()
        replacement = ACRONYM_MAP.get(token)
        if replacement and _should_expand_acronym(
            token,
            original_token,
            tokens,
            index,
        ):
            replacement_tokens = TOKEN_PATTERN.findall(replacement.lower())
            expanded.extend(replacement_tokens)
            if (
                replacement_tokens
                and replacement_tokens[-1] == "portal"
                and index + 1 < len(tokens)
                and tokens[index + 1].lower() == "portal"
            ):
                index += 1
        else:
            expanded.append(token)
        index += 1
    return expanded


_PHRASE_ALIASES = (
    (re.compile(r"\bb\.?s\.?\s+c\.?s\.?\b", re.IGNORECASE), "bs computer science"),
    (re.compile(r"\bb\.?s\.?\s+computer\s+science\b", re.IGNORECASE), "bs computer science"),
    (re.compile(r"\bm\.?s\.?\s+c\.?s\.?\b", re.IGNORECASE), "ms computer science"),
    (re.compile(r"\bb\.?s\.?\s+a\.?i\.?\b", re.IGNORECASE), "bs artificial intelligence"),
    (re.compile(r"\bm\.?s\.?\s+a\.?i\.?\b", re.IGNORECASE), "ms artificial intelligence"),
    (re.compile(r"\bb\.?s\.?\s+d\.?s\.?\b", re.IGNORECASE), "bs data science"),
    (re.compile(r"\bb\.?s\.?\s+s\.?e\.?\b", re.IGNORECASE), "bs software engineering"),
    (re.compile(r"\bb\.?e\.?\s+s\.?e\.?\b", re.IGNORECASE), "be software engineering"),
    (re.compile(r"\bb\.?e\.?\s+e\.?e\.?\b", re.IGNORECASE), "be electrical engineering"),
    (re.compile(r"\bb\.?e\.?\s+m\.?e\.?\b", re.IGNORECASE), "be mechanical engineering"),
    (re.compile(r"\bb\.?e\.?\s+c\.?e\.?\b", re.IGNORECASE), "be computer engineering"),
    (re.compile(r"\bcut[\s-]+off\b", re.IGNORECASE), "closing merit"),
    (re.compile(r"\b(?:closing\s+rank|closing\s+positions?|merit\s+rank|last\s+merit)\b", re.IGNORECASE), "closing merit"),
    (re.compile(r"\b(?:admission\s+requirements?|entry\s+requirements?|admission\s+criteria)\b", re.IGNORECASE), "admission eligibility"),
)


def _apply_phrase_aliases(text):
    value = str(text)
    for pattern, replacement in _PHRASE_ALIASES:
        value = pattern.sub(replacement, value)
    return value


def _normalize_tokens(text, vocab=None, correct_typos=False):
    original_tokens = TOKEN_PATTERN.findall(_apply_phrase_aliases(text))
    expanded_tokens = _expand_tokens(original_tokens)
    vocabulary = set(vocab or ())
    vocabulary_list = sorted(vocabulary) if correct_typos else ()
    normalized_tokens = []

    for token in expanded_tokens:
        if _is_exact_code(token):
            normalized_tokens.append(token)
            continue

        normalized = simple_stem(token) if token.isalpha() else token
        if (
            correct_typos
            and normalized.isalpha()
            and len(normalized) >= 4
            and normalized not in vocabulary
        ):
            matches = get_close_matches(
                normalized,
                vocabulary_list,
                n=1,
                cutoff=FUZZY_MATCH_CUTOFF,
            )
            if matches:
                normalized = matches[0]
        normalized_tokens.append(normalized)

    return normalized_tokens


def normalize_query(text, vocab):
    tokens = _normalize_tokens(text, vocab, correct_typos=True)
    if {"last", "merit", "list"}.issubset(tokens):
        tokens.extend(("final", "12th"))
    return " ".join(tokens)


def normalize_index_text(text):
    return " ".join(_normalize_tokens(text))


def build_vocabulary(texts):
    vocabulary = set()
    for text in texts:
        vocabulary.update(_normalize_tokens(text))
    return vocabulary
