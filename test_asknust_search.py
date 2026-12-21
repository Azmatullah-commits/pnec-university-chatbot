"""Offline regression checks for the AskNUST FAQ and merit CSVs."""
import unittest
from unittest.mock import patch

import chatbot as bot


class SearchChecks(unittest.TestCase):
    def setUp(self):
        bot.clear_retrieval_cache()

    def ask(self, question):
        return bot.find_answer(question, include_metadata=True, use_gemini=False)

    def test_degree_question(self):
        result = self.ask("Can I take a BS in CS here at PNEC?")
        self.assertIn("BS Computer Science", result["reply"])
        self.assertNotEqual(result["sources"][0]["category"], "Merit Positions")

    def test_masters_question(self):
        result = self.ask("Can I pursue an MS in cyber security at PNEC?")
        self.assertIn("MS Cyber Security", result["reply"])
        self.assertNotEqual(result["sources"][0]["category"], "Merit Positions")

    def test_no_wrong_year_even_on_cache_hit(self):
        q = "What is the closing merit for PNEC BSCS in 2031?"
        with patch.dict(bot._MERIT_BY_YEAR, {"2031": set()}):
            for hit in (False, True):
                result = self.ask(q)
                self.assertFalse(result["metadata"]["confident"])
                self.assertEqual(result["metadata"]["cache_hit"], hit)
                self.assertEqual(result["sources"], [])
                self.assertIn("2031", result["reply"])

    def test_short_merit_query_is_also_year_specific(self):
        with patch.dict(bot._MERIT_BY_YEAR, {"2031": set()}):
            result = self.ask("What is the 2031 merit for PNEC BSCS?")
        self.assertEqual(result["sources"], [])
        self.assertIn("2031", result["reply"])

    def test_only_requested_merit_year(self):
        for year in ("2025", "2026"):
            result = self.ask(f"BSCS cutoff PNEC {year}")
            self.assertTrue(result["sources"])
            for source in result["sources"]:
                self.assertIn(year, source["question"])
                self.assertEqual(source["category"], "Merit Positions")

    def test_multiple_years(self):
        result = self.ask("Compare PNEC BSCS merit lists for 2025 and 2026")
        self.assertFalse(result["sources"])
        self.assertIn("one merit year", result["reply"])

    def test_first_and_last(self):
        result = self.ask("First and last merit list positions for BSCS at PNEC in 2025?")
        self.assertIn("First merit list: 622", result["reply"])
        self.assertIn("Final merit list: 4419", result["reply"])

    def test_merit_formula_is_not_a_cutoff(self):
        self.assertFalse(bot._requested_merit_years("How is merit calculated in 2025?"))


if __name__ == "__main__":
    unittest.main()
