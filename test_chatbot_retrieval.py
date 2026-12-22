import unittest
import time
from unittest.mock import Mock, patch

import ai_response
import chatbot
import train_model
from text_normalization import normalize_index_text, normalize_query


class ChatbotRetrievalTests(unittest.TestCase):
    def retrieve(self, question):
        return chatbot.retrieve_context(
            question,
            categories=chatbot.get_category(question),
            top_k=5,
        )

    def test_answer_terms_can_find_qalam_entry(self):
        results = self.retrieve(
            "Which portal is used to check attendance and grades?"
        )

        self.assertTrue(
            any(
                "qalam" in result["answer"].casefold()
                and "gradebook" in result["answer"].casefold()
                for result in results
            )
        )

    def test_library_slang_and_combined_typo_find_location(self):
        for question in ("where is the lyb", "wher is the lyb"):
            with self.subTest(question=question):
                results = self.retrieve(question)

                self.assertTrue(results)
                self.assertIn("where is the library located", results[0]["question"].casefold())

    def test_library_abbreviation_and_typo_find_hours_faq(self):
        target = "what are the library opening and closing timings"
        for question in ("lib timings", "librry timings"):
            with self.subTest(question=question):
                results = self.retrieve(question)

                self.assertTrue(
                    any(target in result["question"].casefold() for result in results)
                )

    def test_cs_department_abbreviation_finds_real_department_faq(self):
        results = self.retrieve("cs dept")

        self.assertTrue(
            any(
                "computer science department" in result["question"].casefold()
                for result in results
            )
        )

    def test_hostel_roster_question_returns_all_room_sections_locally(self):
        question = "List all the students living in nust pnec boys hostel?"

        with patch("chatbot.generate_ai_response") as generate_response:
            result = chatbot.find_answer(
                question,
                include_metadata=True,
                use_gemini=True,
            )

        roster_questions = [
            source["question"]
            for source in result["sources"]
            if "students are listed in rooms" in source["question"].casefold()
        ]
        self.assertEqual(len(roster_questions), 4)
        for room_range in (
            "01 to 20",
            "21 to 40",
            "41 to 60",
            "61 to 80",
        ):
            self.assertTrue(
                any(room_range in question for question in roster_questions)
            )

        room_lines = [
            line
            for line in result["reply"].splitlines()
            if line.startswith("Room ")
        ]
        self.assertEqual(len(room_lines), 80)
        self.assertFalse(any("; " in line for line in room_lines))
        self.assertEqual(result["metadata"]["mode"], "Local FAQ")
        generate_response.assert_not_called()

        scoped_results = self.retrieve(
            "Which students are listed in Rooms 01 to 20 of the "
            "NUST PNEC Boys Hostel?"
        )
        scoped_rosters = [
            item["question"]
            for item in scoped_results
            if "students are listed in rooms" in item["question"].casefold()
        ]
        self.assertEqual(len(scoped_rosters), 1)
        self.assertIn("01 to 20", scoped_rosters[0])
        self.assertFalse(
            chatbot._is_hostel_roster_query(
                "Which students are eligible for hostel accommodation?"
            )
        )

    def test_hostel_total_question_uses_supplied_count_locally(self):
        question = "total number of students living in nust pnec boys hostel?"

        with patch("chatbot.generate_ai_response") as generate_response:
            result = chatbot.find_answer(
                question,
                include_metadata=True,
                use_gemini=True,
            )

        self.assertEqual(result["metadata"]["mode"], "Local FAQ")
        self.assertIn("96 residents", result["reply"])
        self.assertIn("94 NUST students", result["reply"])
        self.assertIn("not live occupancy", result["reply"])
        self.assertEqual(
            result["sources"][0]["question"],
            "How many students are listed in the NUST PNEC Boys Hostel?",
        )
        generate_response.assert_not_called()
        self.assertFalse(
            chatbot._is_hostel_count_query(
                "How many students live in hostel room 03?"
            )
        )

    def test_dataset_gcr_abbreviation_finds_campus_map_entry(self):
        results = self.retrieve("GCR")

        self.assertTrue(
            any("campus map" in result["question"].casefold() for result in results)
        )

    def test_ambiguous_me_expands_only_in_department_context(self):
        self.assertIn(
            "mechanical engineer department",
            normalize_query("me dept", chatbot.vocab),
        )
        self.assertIn(
            "me",
            normalize_query("tell me about the library", chatbot.vocab).split(),
        )

    def test_admission_and_scholarship_typos_are_corrected(self):
        admission_results = self.retrieve("admision fee")
        scholarship_results = self.retrieve("scholrship")

        self.assertIn("admission fee", admission_results[0]["question"].casefold())
        self.assertTrue(
            any(
                "scholarship" in result["question"].casefold()
                or "scholarship" in result["answer"].casefold()
                for result in scholarship_results
            )
        )

    def test_net_2027_tentative_series_schedules_are_retrievable(self):
        schedules = (
            (
                "When are NET 2027 Series 2 tests in Karachi?",
                "Series 2",
                "13 - 16 Mar 2027",
            ),
            (
                "When is the NET 2027 Series 4 test in Quetta?",
                "Series 4",
                "Jul 2027",
            ),
        )
        for question, series, date in schedules:
            with self.subTest(question=question):
                results = self.retrieve(question)

                self.assertTrue(
                    any(
                        series.casefold() in result["question"].casefold()
                        and date in result["answer"]
                        for result in results
                    )
                )

    def test_last_merit_list_paraphrase_finds_2025_pnec_cs_positions(self):
        questions = (
            "What were the closing merit positions across Merit Lists 1 to 12 "
            "(Final) for BS Computer Science at PNEC, Karachi in NUST UG "
            "Admissions 2025?",
            "merit position of BS CS at nust pnec in 2025 in the last merit list",
            "merit position of BSCS at nust pnec in 2025 in the last merit list"
        )
        for question in questions:
            with self.subTest(question=question):
                results = self.retrieve(question)

                self.assertEqual(chatbot.get_category(question), ["Admissions"])
                self.assertTrue(results)
                self.assertIn(
                    "closing merit positions across merit lists",
                    results[0]["question"].casefold(),
                )
                self.assertIn("12th (Final): 4419", results[0]["answer"])
                self.assertIn("unofficial third-party", results[0]["answer"].casefold())

    @patch("chatbot.generate_ai_response")
    def test_last_merit_list_answer_does_not_depend_on_gemini(self, generate_response):
        answer = chatbot.find_answer(
            "merit position of BS CS at nust pnec in 2025 in the last merit list",
            chat_history=[],
        )

        generate_response.assert_not_called()
        self.assertIn("Final merit list 12: 4419", answer)
        self.assertNotIn("Merit list 1: 622", answer)
        self.assertTrue(answer.splitlines()[-1].startswith("Note:"))

    @patch("chatbot.generate_ai_response")
    def test_full_merit_list_answer_uses_one_line_per_position(
        self,
        generate_response,
    ):
        question = (
            "What were the closing merit positions across Merit Lists 1 to 12 "
            "(Final) for BS Computer Science at PNEC, Karachi in NUST UG "
            "Admissions 2025?"
        )
        answer = chatbot.find_answer(question, chat_history=[])
        merit_lines = [
            line for line in answer.splitlines()
            if line.startswith("Merit list ")
        ]

        generate_response.assert_not_called()
        self.assertEqual(len(merit_lines), 12)
        self.assertEqual(merit_lines[0], "Merit list 1: 622")
        self.assertEqual(merit_lines[-1], "Merit list 12: 4419")
        self.assertNotIn(";", answer)
        self.assertNotIn("—", answer)
        self.assertTrue(answer.splitlines()[-1].startswith("Note:"))

    def test_plural_and_gerund_forms_match_library_faqs(self):
        library_results = self.retrieve("libraries")
        borrowing_results = self.retrieve("borrowing books")

        self.assertTrue(library_results)
        self.assertEqual(library_results[0]["category"], "Library")
        self.assertIn("borrow books", borrowing_results[0]["question"].casefold())
        self.assertEqual(
            normalize_query("timing", chatbot.vocab),
            normalize_query("timings", chatbot.vocab),
        )

    def test_paraphrased_meal_timing_question(self):
        results = self.retrieve("When is lunch on Friday?")

        self.assertTrue(results)
        self.assertIn("friday lunch", results[0]["question"].casefold())
        self.assertIn("13:00", results[0]["answer"])

    def test_academic_blocks_paraphrase_finds_campus_map_entry(self):
        questions = [
            "tell me about academic blocks at nust pnec",
            "What are the main academic blocks and key landmarks on the NUST-PNEC campus map?",
        ]
        for question in questions:
            with self.subTest(question=question):
                results = self.retrieve(question)

                self.assertEqual(chatbot.get_category(question), ["Student Life"])
                self.assertTrue(results)
                self.assertIn("campus map", results[0]["question"].casefold())

    def test_exact_course_code_matches_curriculum_entry(self):
        results = self.retrieve("What is CS-250?")

        self.assertTrue(results)
        self.assertIn("cs-250", results[0]["answer"].casefold())
        self.assertIn(
            "cs-250",
            normalize_query("What is CS-250?", chatbot.vocab),
        )

    def test_clean_query_is_not_changed_by_fuzzy_correction(self):
        question = "Does PNEC offer BS Computer Science?"

        self.assertEqual(
            normalize_query(question, chatbot.vocab),
            "does pnec offer bs computer science",
        )
        self.assertEqual(
            self.retrieve(question)[0]["question"],
            question,
        )

    def test_classifier_and_retriever_share_normalized_training_text(self):
        self.assertEqual(chatbot.vocab, train_model.vocab)
        self.assertEqual(
            train_model.normalized_questions,
            [
                normalize_index_text(question)
                for question in chatbot.data["question"]
            ],
        )

    def test_chunks_jsonl_records_are_indexed(self):
        self.assertTrue(
            any(record.get("source") == "chunks.jsonl" for record in chatbot.data.to_dict("records"))
        )

    def test_out_of_domain_query_is_low_confidence(self):
        for question in (
            "How can I build a spaceship?",
            "What is the weather on Mars?",
            "Explain quantum entanglement in detail.",
            "Where can I buy car insurance?",
            "How do I cook biryani?",
            "What is the stock price of Tesla?",
        ):
            with self.subTest(question=question):
                result = chatbot.retrieve_with_metadata(
                    question,
                    categories=chatbot.get_category(question),
                )
                self.assertFalse(result["confident"])
                self.assertEqual(result["context"], [])

    def test_trie_autocomplete_returns_faq_questions(self):
        suggestions = chatbot.suggest_questions("where is the libr")

        self.assertTrue(suggestions)
        self.assertTrue(
            any("where is the library located" in question.casefold()
                for question in suggestions)
        )

    def test_retrieval_cache_reports_hits_and_stays_bounded(self):
        chatbot.clear_retrieval_cache()
        question = "Where is the library located?"
        first = chatbot.retrieve_with_metadata(question)
        second = chatbot.retrieve_with_metadata(question)

        self.assertFalse(first["cache_hit"])
        self.assertTrue(second["cache_hit"])
        for index in range(300):
            chatbot.retrieve_with_metadata(f"unmatchedtoken{index}")
        cache_info = chatbot.get_retrieval_cache_info()
        self.assertLessEqual(cache_info["size"], cache_info["max_size"])

    def test_naive_bayes_classifier_predicts_a_category(self):
        self.assertEqual(
            train_model.predict_category("Does PNEC offer BS Computer Science?"),
            "Computer Science",
        )

    def test_normalization_expands_short_forms_without_rewriting_unrelated_words(self):
        query = normalize_query("FYP and CGPA at PNEC", chatbot.vocab)

        self.assertIn("final year project", query)
        self.assertIn("cumulative grade point average", query)
        self.assertIn("pnec", query.split())
        self.assertEqual(
            normalize_query("black", chatbot.vocab),
            "black",
        )

    def test_retrieval_benchmark_reports_rank_and_rejection_metrics(self):
        chatbot.clear_retrieval_cache()
        positives = [
            (str(row["question"]), str(row["question"]))
            for _, row in chatbot.data.head(32).iterrows()
        ]
        negatives = (
            "How can I build a spaceship?",
            "What is the weather on Mars?",
            "Explain quantum entanglement in detail.",
            "Where can I buy car insurance?",
            "How do I cook biryani?",
            "What is the stock price of Tesla?",
        )

        reciprocal_ranks = []
        hits_at_1 = 0
        hits_at_3 = 0
        latencies = []
        for query, expected_question in positives:
            started = time.perf_counter()
            results = chatbot.retrieve_context(query, top_k=5)
            latencies.append((time.perf_counter() - started) * 1000)
            ranked_questions = [
                result["question"].casefold()
                for result in results
            ]
            expected = expected_question.casefold()
            rank = next(
                (index + 1 for index, value in enumerate(ranked_questions)
                 if value == expected),
                None,
            )
            hits_at_1 += rank == 1
            hits_at_3 += rank is not None and rank <= 3
            reciprocal_ranks.append(1 / rank if rank else 0.0)

        rejected = sum(
            not chatbot.retrieve_with_metadata(question)["confident"]
            for question in negatives
        )
        chatbot.clear_retrieval_cache()
        repeated_question = positives[0][0]
        chatbot.retrieve_with_metadata(repeated_question)
        cache_started = time.perf_counter()
        chatbot.retrieve_with_metadata(repeated_question)
        cache_hit_latency = (time.perf_counter() - cache_started) * 1000

        query_count = len(positives)
        hit_at_1 = hits_at_1 / query_count
        hit_at_3 = hits_at_3 / query_count
        mrr = sum(reciprocal_ranks) / query_count
        rejection_rate = rejected / len(negatives)
        average_latency = sum(latencies) / len(latencies)
        print(
            "Retrieval benchmark: "
            f"Hit@1={hit_at_1:.3f}, Hit@3={hit_at_3:.3f}, MRR={mrr:.3f}, "
            f"OOD rejection={rejection_rate:.3f}, "
            f"avg latency={average_latency:.2f} ms, "
            f"cache-hit latency={cache_hit_latency:.3f} ms"
        )

        self.assertGreaterEqual(hit_at_3, 0.90)
        self.assertGreaterEqual(rejection_rate, 0.83)

    def test_local_answer_fallback_remains_available(self):
        context = self.retrieve("where is the lyb")
        with patch.object(ai_response, "client", None):
            answer = ai_response.generate_ai_response(
                "where is the lyb",
                context,
            )

        self.assertEqual(answer, context[0]["answer"])

    def test_gemini_error_uses_local_faq_fallback(self):
        context = self.retrieve("where is the lyb")
        unavailable_client = Mock()
        unavailable_client.models.generate_content.side_effect = RuntimeError(
            "Gemini unavailable"
        )

        with patch.object(ai_response, "client", unavailable_client):
            with patch("builtins.print"):
                answer = ai_response.generate_ai_response(
                    "where is the lyb",
                    context,
                )

        self.assertEqual(answer, context[0]["answer"])

    def test_gemini_prompt_includes_asknust_style_and_accuracy_rules(self):
        context = [{
            "category": "Library",
            "question": "What are the library opening and closing timings?",
            "answer": "The library is open from 7:00 AM to 8:00 PM.",
        }]
        client = Mock()
        client.models.generate_content.return_value = Mock(
            text="  The library is open from 7:00 AM to 8:00 PM.  "
        )

        with patch.object(ai_response, "client", client):
            answer = ai_response.generate_ai_response(
                "When is the library open?",
                context,
                chat_history=[
                    {
                        "role": "user",
                        "content": "Does PNEC provide hostel accommodation?",
                    },
                    {
                        "role": "assistant",
                        "content": "PNEC provides hostel accommodation.",
                    },
                ],
            )

        prompt = client.models.generate_content.call_args.kwargs["contents"]
        self.assertIn("You are AskNUST", prompt)
        self.assertIn("Start with the direct answer", prompt)
        self.assertIn("Never invent or infer dates, fees, policies", prompt)
        self.assertIn('beginning with "Note:"', prompt)
        self.assertIn("Never use tables, the | symbol, bold or italics", prompt)
        self.assertIn("short plain title of 2-4 words", prompt)
        self.assertIn("Group one-time fees and recurring fees", prompt)
        self.assertIn(
            "one or two items, write one or two short sentences without list markers",
            prompt,
        )
        self.assertIn("Do not mix", prompt)
        self.assertIn(
            "Student: Does PNEC provide hostel accommodation?",
            prompt,
        )
        self.assertIn(
            "Assistant: PNEC provides hostel accommodation.",
            prompt,
        )
        self.assertIn(
            "When an answer contains three or more numbers, dates or items",
            prompt,
        )
        self.assertIn("item on its own line", prompt)
        self.assertIn("Include middle items only", prompt)
        self.assertIn("full-list request", prompt)
        self.assertEqual(answer, "The library is open from 7:00 AM to 8:00 PM.")

    def test_document_prompt_uses_general_chat_plain_text_format(self):
        client = Mock()
        client.models.generate_content.return_value = Mock(
            text=(
                "This document is a PNEC form.\n\n"
                "Student Details\n\n"
                "Student Name: Enter the student's full name.\n"
                "Note: Verify unclear requirements with PNEC."
            )
        )

        with patch.object(ai_response, "client", client):
            answer = ai_response.analyze_form_document(
                b"%PDF-1.4 test",
                "application/pdf",
                "Explain the fields.",
            )

        prompt = client.models.generate_content.call_args.kwargs["contents"][0]
        self.assertIn("Match the AskNUST general-chat plain-text format", prompt)
        self.assertIn("Never use Markdown", prompt)
        self.assertIn("never place", prompt)
        self.assertIn("3. One item per line", prompt)
        self.assertIn("at most one line beginning with \"Note:\"", prompt)
        self.assertIn("Add middle items only", prompt)
        self.assertIn("Never mix different years", prompt)
        self.assertIn("Printed Field Label:", prompt)
        self.assertIn("one line beginning with \"Note:\"", prompt)
        self.assertIn("Student Details", answer)

    def test_document_output_removes_hash_and_asterisk_markers(self):
        client = Mock()
        client.models.generate_content.return_value = Mock(
            text=(
                "Here is an explanation.\n\n"
                "---\n"
                "### **Page 1**\n\n"
                "* **Student Name:** Enter your full name.\n"
                "### Personal Information\n"
                "- Father Name: Enter your father's name."
            )
        )

        with patch.object(ai_response, "client", client):
            answer = ai_response.analyze_form_document(
                b"%PDF-1.4 test",
                "application/pdf",
                "Explain the fields.",
            )

        self.assertNotIn("#", answer)
        self.assertNotIn("*", answer)
        self.assertNotIn("---", answer)
        self.assertIn("Here is an explanation.\n\nPage 1", answer)
        self.assertIn("Student Name: Enter your full name.", answer)
        self.assertIn("Personal Information", answer)
        self.assertIn("Father Name: Enter your father's name.", answer)

    def test_verified_pool_fact_is_not_rejected(self):
        results = self.retrieve("Does PNEC have a swimming pool?")

        self.assertTrue(results)
        self.assertIn("swimming pool", results[0]["answer"].casefold())

    def test_verified_stationery_shop_fact_is_retrievable(self):
        results = self.retrieve("Is there a stationery shop on campus?")

        self.assertTrue(results)
        self.assertIn("stationery shop", results[0]["question"].casefold())

    def test_follow_up_is_resolved_before_search(self):
        question = chatbot.resolve_follow_up(
            "What about Saturday?",
            [{
                "role": "user",
                "content": (
                    "Are breakfast, lunch and dinner timings fixed in the mess?"
                ),
            }],
        )
        results = self.retrieve(question)

        self.assertTrue(results)
        self.assertIn("breakfast, lunch and dinner", results[0]["question"].casefold())

    @patch("chatbot.generate_ai_response", return_value="stub")
    def test_follow_up_with_explicit_fee_keeps_previous_hostel_context(
        self,
        generate_response,
    ):
        history = [
            {
                "role": "user",
                "content": "Does PNEC provide hostel accommodation?",
            },
            {
                "role": "assistant",
                "content": "PNEC provides hostel accommodation.",
            },
        ]

        answer = chatbot.find_answer("What is its fee?", history)

        self.assertEqual(answer, "stub")
        context = generate_response.call_args.args[1]
        self.assertTrue(
            any(
                "hostel" in f"{item['question']} {item['answer']}".casefold()
                and "fee" in f"{item['question']} {item['answer']}".casefold()
                for item in context
            )
        )
        history.extend([
            {"role": "user", "content": "What is its fee?"},
            {"role": "assistant", "content": "Hostel charges are separate."},
        ])
        self.assertEqual(
            chatbot.resolve_follow_up("How much is it?", history),
            "hostel fee at PNEC",
        )

    @patch("chatbot.generate_ai_response", return_value="stub")
    def test_follow_up_with_hours_keeps_previous_library_context(
        self,
        generate_response,
    ):
        history = [
            {"role": "user", "content": "Where is the library located?"},
            {"role": "assistant", "content": "The library is on campus."},
        ]

        answer = chatbot.find_answer("What are its opening hours?", history)

        self.assertEqual(answer, "stub")
        context = generate_response.call_args.args[1]
        self.assertIn(
            "what are the library opening and closing timings",
            context[0]["question"].casefold(),
        )

    def test_find_answer_uses_hybrid_retriever(self):
        with patch("chatbot.generate_ai_response", return_value="stub") as generate:
            answer = chatbot.find_answer("When is lunch on Friday?")

        self.assertEqual(answer, "stub")
        context = generate.call_args.args[1]
        self.assertIn("friday lunch", context[0]["question"].casefold())

    def test_unrelated_question_returns_no_context(self):
        self.assertEqual(
            chatbot.retrieve_context("How can I build a spaceship?"),
            [],
        )

    def test_unanswered_question_refers_to_official_pnec_office(self):
        answer = chatbot.find_answer("How can I build a spaceship?")

        self.assertIn("official NUST PNEC office", answer)

    def test_offline_mode_and_metadata_fields(self):
        result = chatbot.find_answer(
            "Where is the PNEC library?",
            include_metadata=True,
            top_k=3,
            use_gemini=False,
        )
        self.assertEqual(result["metadata"]["mode"], "Offline FAQ")
        self.assertIn("intent", result["metadata"])
        self.assertIn("normalized_query", result["metadata"])
        self.assertLessEqual(len(result["sources"]), 3)
        self.assertTrue(result["reply"])

    def test_gemini_query_normalizer_falls_back_when_offline(self):
        with patch.object(ai_response, "client", None):
            rewritten = ai_response.normalize_query_with_gemini(
                "where is lyb", {"lyb": "library"}
            )
        self.assertEqual(rewritten, "where is lyb")

    def test_school_and_campus_abbreviation_paraphrase_retrieval(self):
        ctx = chatbot.retrieve_context("SEECS MS CS cutoff 2026")
        self.assertTrue(ctx, "Expected SEECS MS CS cutoff query to retrieve context")
        combined = f"{ctx[0]['question']} {ctx[0]['answer']}".casefold()
        self.assertIn("seecs", combined)
        self.assertIn("computer science", combined)

    def test_bscs_pnec_2025_merit_position_query_ranks_merit_record_first(self):
        ctx = chatbot.retrieve_context(
            "merit positions of bscs(computer science) at nust pnec in 2025?"
        )
        self.assertTrue(ctx)
        self.assertEqual(ctx[0]["category"], "Merit Positions")
        self.assertIn("2025", ctx[0]["question"])
        self.assertIn("computer science", ctx[0]["question"].casefold())

    def test_semantic_equivalence_for_bscs_variants_and_merit_paraphrases(self):
        variants = (
            "BSCS closing merit at PNEC 2025",
            "BS CS cutoff PNEC 2025",
            "BS Computer Science last merit PNEC 2025",
            "Computer Science closing rank at PNEC 2025",
        )
        for query in variants:
            with self.subTest(query=query):
                ctx = chatbot.retrieve_context(query)
                self.assertTrue(ctx, f"Expected match for: {query}")
                self.assertEqual(ctx[0]["category"], "Merit Positions")
                self.assertIn("computer science", ctx[0]["question"].casefold())
                self.assertIn("2025", ctx[0]["question"])


if __name__ == "__main__":
    unittest.main()
