import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from clean_chunks import clean_sources


class CleanChunksTests(unittest.TestCase):
    def test_combines_aliases_redacts_sensitive_values_and_preserves_raw_files(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            csv_path = root / "faqs.csv"
            jsonl_path = root / "chunks.jsonl"

            with csv_path.open("w", encoding="utf-8", newline="") as source:
                writer = csv.DictWriter(
                    source,
                    fieldnames=("id", "category", "question", "answer", "source_url"),
                )
                writer.writeheader()
                writer.writerow({
                    "id": "faq-1",
                    "category": "Admissions",
                    "question": "How do I submit a form?",
                    "answer": "Use the portal. API_KEY=placeholder",
                    "source_url": "https://example.test/form",
                })

            chunk = {
                "id": "chunk-1",
                "type": "pages",
                "title": "Campus network",
                "url": "https://example.test/network",
                "year": "2026",
                "timebound": False,
                "text": "The campus network details are documented. 10.1.2.3",
            }
            duplicate = {
                "id": "chunk-2",
                "type": "pages",
                "title": "How do I submit a form?",
                "url": "https://example.test/form",
                "year": "",
                "text": "Use the portal. API_KEY=placeholder",
            }
            expired = {
                "id": "event-1",
                "type": "event",
                "title": "Past campus event",
                "year": "2020",
                "timebound": True,
                "text": "This event has already passed.",
            }
            jsonl_path.write_text(
                "\n".join(json.dumps(item) for item in (chunk, duplicate, expired)),
                encoding="utf-8",
            )
            originals = (csv_path.read_bytes(), jsonl_path.read_bytes())

            records, report = clean_sources(
                [csv_path, jsonl_path],
                cutoff_date=date(2026, 12, 20),
            )
            raw_unchanged = (
                csv_path.read_bytes() == originals[0]
                and jsonl_path.read_bytes() == originals[1]
            )

        self.assertEqual(len(records), 2)
        self.assertEqual(report["input_total"], 4)
        self.assertEqual(report["duplicates_dropped"], 1)
        self.assertEqual(report["expired_dropped"], 1)
        self.assertEqual(report["redactions_performed"], 2)
        self.assertEqual(report["internal_ips_flagged"], 1)
        self.assertNotIn("API_KEY=placeholder", json.dumps(records))
        self.assertIn("[REDACTED CREDENTIAL]", json.dumps(records))
        self.assertNotIn("10.1.2.3", json.dumps(records))
        self.assertTrue(raw_unchanged)

    def test_empty_or_malformed_jsonl_fails_with_location(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            source = Path(temporary_directory) / "broken.jsonl"
            source.write_text("{invalid}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "line 1"):
                clean_sources([source], cutoff_date=date(2026, 1, 1))


if __name__ == "__main__":
    unittest.main()
