"""Normalize and sanitize the project's CSV and JSON/JSONL knowledge sources."""

import argparse
import csv
import hashlib
import html
import json
import re
import unicodedata
from collections import Counter
from datetime import date, datetime
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_INPUTS = (
    PROJECT_DIR / "data" / "pnec_dataset_updated (2).csv",
    PROJECT_DIR / "data" / "pnec_dataset_updated.csv",
    PROJECT_DIR / "data" / "merit_positions.csv",
    PROJECT_DIR / "data" / "chunks.jsonl",
)
DEFAULT_OUTPUT = PROJECT_DIR / "data" / "processed" / "pnec_knowledge.jsonl"
DEFAULT_REPORT = PROJECT_DIR / "clean_report.json"

_FIELD_ALIASES = {
    "id": ("id", "chunk_id", "faq_id"),
    "question": ("question", "title", "query", "prompt"),
    "answer": ("answer", "text", "content", "response", "body"),
    "category": ("category", "type", "intent", "topic"),
    "source": ("source", "source_note", "document", "filename"),
    "url": ("url", "source_url", "link"),
    "date": ("date", "year", "published_at", "timestamp"),
    "keywords": ("keywords", "keyword", "tags"),
}
_SECRET_PATTERNS = (
    re.compile(
        r"(?i)\b(?:api[_ -]?key|password|passwd|secret|access[_ -]?token)"
        r"\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|[^\s,;<>]+)"
    ),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{16,}"),
    re.compile(
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----.*?"
        r"-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        re.DOTALL,
    ),
)
_PRIVATE_IPV4 = re.compile(
    r"(?<![\d.])(?:"
    r"10\.(?:\d{1,3}\.){2}\d{1,3}"
    r"|192\.168\.(?:\d{1,3}\.)\d{1,3}"
    r"|172\.(?:1[6-9]|2\d|3[01])\.(?:\d{1,3}\.)\d{1,3}"
    r")(?![\d.])"
)
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE = re.compile(r"\s+")
_DATE_PATTERN = re.compile(r"\b(?:19|20)\d{2}(?:[-/]\d{1,2}(?:[-/]\d{1,2})?)?\b")


def _clean_text(value):
    text = unicodedata.normalize("NFKC", html.unescape(str(value or "")))
    text = _CONTROL_CHARS.sub(" ", text)
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = _WHITESPACE.sub(" ", text).strip()
    redactions = 0
    private_ips = 0

    for pattern in _SECRET_PATTERNS:
        text, count = pattern.subn("[REDACTED CREDENTIAL]", text)
        redactions += count

    text, private_ips = _PRIVATE_IPV4.subn("[REDACTED INTERNAL IP]", text)
    return text, redactions, private_ips


def _normalized_key(key):
    return re.sub(r"[^a-z0-9]+", "", str(key).casefold())


def _first_value(row, field):
    aliases = {_normalized_key(alias) for alias in _FIELD_ALIASES[field]}
    for key, value in row.items():
        if _normalized_key(key) in aliases and value not in (None, ""):
            return value
    return ""


def _as_keywords(value):
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [part.strip() for part in re.split(r"[,;|]", value) if part.strip()]
    return []


def _iter_source_rows(path):
    suffix = path.suffix.casefold()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            yield from csv.DictReader(source)
        return

    if suffix == ".jsonl":
        with path.open("r", encoding="utf-8-sig") as source:
            for line_number, line in enumerate(source, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as error:
                    raise ValueError(
                        f"Invalid JSON in {path} at line {line_number}."
                    ) from error
                if not isinstance(row, dict):
                    raise ValueError(
                        f"Expected an object in {path} at line {line_number}."
                    )
                yield row
        return

    if suffix == ".json":
        with path.open("r", encoding="utf-8-sig") as source:
            payload = json.load(source)
        if isinstance(payload, dict):
            payload = payload.get(
                "records",
                payload.get("data", payload.get("chunks", [payload])),
            )
        if not isinstance(payload, list) or any(
            not isinstance(row, dict) for row in payload
        ):
            raise ValueError(f"Expected a list of objects in {path}.")
        yield from payload
        return

    raise ValueError(f"Unsupported input format: {path.suffix}")


def _make_record(raw, path, source_index):
    question = _first_value(raw, "question")
    answer = _first_value(raw, "answer")
    category = _first_value(raw, "category")
    source = _first_value(raw, "source") or path.name
    url = _first_value(raw, "url")
    record_date = _first_value(raw, "date")
    keywords = _as_keywords(_first_value(raw, "keywords"))
    raw_id = _first_value(raw, "id")

    cleaned = {}
    redactions = 0
    private_ips = 0
    for key, value in (
        ("question", question),
        ("answer", answer),
        ("category", category),
        ("source", source),
        ("url", url),
        ("date", record_date),
    ):
        cleaned[key], found_secrets, found_ips = _clean_text(value)
        redactions += found_secrets
        private_ips += found_ips
    cleaned_keywords = []
    for keyword in keywords:
        clean_keyword, found_secrets, found_ips = _clean_text(keyword)
        if clean_keyword:
            cleaned_keywords.append(clean_keyword)
        redactions += found_secrets
        private_ips += found_ips

    cleaned["question"] = cleaned["question"] or (
        cleaned["answer"].split(". ", 1)[0][:160]
    )
    cleaned["category"] = cleaned["category"] or "General"
    cleaned["keywords"] = cleaned_keywords
    source_id, found_secrets, found_ips = _clean_text(
        raw_id if raw_id not in (None, "") else source_index
    )
    redactions += found_secrets
    private_ips += found_ips
    cleaned["id"] = f"{path.stem}:{source_id}"

    temporal_flag = raw.get("timebound", False)
    if isinstance(temporal_flag, str):
        temporal_flag = temporal_flag.strip().casefold() in {"true", "yes", "1"}
    cleaned["_timebound"] = bool(temporal_flag)
    cleaned["_source_type"] = str(_first_value(raw, "category")).casefold()
    cleaned["_redactions"] = redactions
    cleaned["_private_ips"] = private_ips
    return cleaned


def _record_is_expired(record, cutoff_date):
    category = record["_source_type"]
    is_timed = record["_timebound"] or category in {
        "news",
        "event",
        "in-the-spotlight",
    }
    if not is_timed:
        return False

    date_value = record["date"].strip()
    if not date_value:
        return False
    match = _DATE_PATTERN.search(date_value)
    if not match:
        return False

    value = match.group(0).replace("/", "-")
    parts = value.split("-")
    try:
        if len(parts) == 1:
            return int(parts[0]) < cutoff_date.year
        if len(parts) == 2:
            return date(int(parts[0]), int(parts[1]), 1) < cutoff_date.replace(day=1)
        return datetime.strptime(value, "%Y-%m-%d").date() < cutoff_date
    except ValueError:
        return False


def _dedup_key(record):
    searchable = f"{record['question']} {record['answer']}".casefold()
    searchable = _WHITESPACE.sub(" ", searchable).strip()
    return hashlib.sha256(searchable.encode("utf-8")).hexdigest()


def clean_sources(input_paths=None, cutoff_date=None):
    """Return sanitized records and aggregate counts without changing source files."""
    paths = [
        Path(path).resolve()
        for path in (input_paths if input_paths is not None else DEFAULT_INPUTS)
    ]
    if input_paths is not None:
        missing = [path for path in paths if not path.is_file()]
        if missing:
            raise FileNotFoundError(
                "Input file not found: " + ", ".join(str(path) for path in missing)
            )
    else:
        paths = [path for path in paths if path.is_file()]
    if not paths and DEFAULT_OUTPUT.is_file():
        paths = [DEFAULT_OUTPUT]
    cutoff_date = cutoff_date or date.today()
    seen = set()
    records = []
    report = {
        "cutoff_date": cutoff_date.isoformat(),
        "input_total": 0,
        "kept": 0,
        "duplicates_dropped": 0,
        "expired_dropped": 0,
        "unusable_dropped": 0,
        "redactions_performed": 0,
        "internal_ips_flagged": 0,
        "sources": {},
    }

    for path in paths:
        if not path.is_file():
            continue
        source_report = Counter()
        for source_index, raw in enumerate(_iter_source_rows(path), 1):
            report["input_total"] += 1
            source_report["input_total"] += 1
            record = _make_record(raw, path, source_index)
            report["redactions_performed"] += record.pop("_redactions")
            report["internal_ips_flagged"] += record.pop("_private_ips")
            source_type = record.pop("_source_type")
            timebound = record.pop("_timebound")

            if len(record["question"]) < 3 or len(record["answer"]) < 8:
                report["unusable_dropped"] += 1
                source_report["unusable_dropped"] += 1
                continue
            if _record_is_expired(
                {"_source_type": source_type, "_timebound": timebound,
                 "date": record["date"]},
                cutoff_date,
            ):
                report["expired_dropped"] += 1
                source_report["expired_dropped"] += 1
                continue

            dedup_key = _dedup_key(record)
            if dedup_key in seen:
                report["duplicates_dropped"] += 1
                source_report["duplicates_dropped"] += 1
                continue
            seen.add(dedup_key)
            records.append(record)
            report["kept"] += 1
            source_report["kept"] += 1
        report["sources"][path.name] = dict(source_report)

    if not paths:
        raise FileNotFoundError(
            "No input records found. Expected a CSV, JSON, or JSONL source."
        )
    if not report["input_total"]:
        raise ValueError("The input files contain no usable data rows.")
    return records, report


def load_knowledge_records(cutoff_date=None):
    """Load the sanitized corpus used by both the classifier and retriever."""
    records, _ = clean_sources(cutoff_date=cutoff_date)
    return records


def main():
    parser = argparse.ArgumentParser(
        description="Sanitize FAQ CSV and document JSON/JSONL sources."
    )
    parser.add_argument(
        "--input",
        action="append",
        dest="inputs",
        help="Input file (CSV, JSON, or JSONL); repeat to combine sources.",
    )
    parser.add_argument(
        "--cutoff-date",
        type=date.fromisoformat,
        default=date.today(),
        help="Drop expired time-bound content before this ISO date.",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()

    records, report = clean_sources(args.inputs, args.cutoff_date)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="\n") as output:
        for record in records:
            output.write(json.dumps(record, ensure_ascii=False) + "\n")
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Cleaned {report['kept']} of {report['input_total']} records; "
        f"dropped {report['duplicates_dropped']} duplicates, "
        f"{report['expired_dropped']} expired records, and "
        f"{report['unusable_dropped']} unusable records; "
        f"redacted {report['redactions_performed']} credentials and "
        f"{report['internal_ips_flagged']} private IP references."
    )
    print(f"Output: {args.output}")
    print(f"Report: {args.report}")


if __name__ == "__main__":
    main()
