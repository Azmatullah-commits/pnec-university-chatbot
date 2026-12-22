import base64
import io
import json
import unittest
from unittest.mock import patch

import app


class FakeRequest:
    def __init__(self, body=b"", content_type="application/json", path="/api/chat"):
        self.path = path
        self.headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(body)),
        }
        self.rfile = io.BytesIO(body)
        self.responses = []

    def _send_json(self, status, payload):
        self.responses.append((status, payload))

    def address_string(self):
        return "127.0.0.1"


class AppHandlerTests(unittest.TestCase):
    def test_hostel_roster_chat_returns_every_section_without_gemini(self):
        body = json.dumps({
            "message": "List all the students living in nust pnec boys hostel?",
            "history": [],
        }).encode("utf-8")
        request = FakeRequest(body)

        with patch("chatbot.generate_ai_response") as generate_response:
            app.AskNUSTHandler.do_POST(request)

        status, payload = request.responses[0]
        self.assertEqual(status, 200)
        roster_sources = [
            source["question"]
            for source in payload["sources"]
            if "students are listed in rooms" in source["question"].casefold()
        ]
        self.assertEqual(len(roster_sources), 4)
        room_lines = [
            line
            for line in payload["reply"].splitlines()
            if line.startswith("Room ")
        ]
        self.assertEqual(len(room_lines), 80)
        self.assertEqual(payload["metadata"]["mode"], "Local FAQ")
        generate_response.assert_not_called()

    def test_empty_request_body_returns_bad_request(self):
        request = FakeRequest()

        app.AskNUSTHandler.do_POST(request)

        self.assertEqual(request.responses[0][0], 400)
        self.assertEqual(request.responses[0][1]["error"], "Request body is empty.")

    def test_missing_content_length_returns_length_required(self):
        request = FakeRequest()
        del request.headers["Content-Length"]

        app.AskNUSTHandler.do_POST(request)

        self.assertEqual(request.responses[0][0], 411)

    def test_oversized_request_body_returns_payload_too_large(self):
        request = FakeRequest()
        request.headers["Content-Length"] = str(app.MAX_REQUEST_BYTES + 1)

        app.AskNUSTHandler.do_POST(request)

        self.assertEqual(request.responses[0][0], 413)

    def test_document_service_unavailable_returns_service_unavailable(self):
        body = json.dumps({
            "attachment": {
                "mimeType": "application/pdf",
                "data": base64.b64encode(b"pdf").decode("ascii"),
            }
        }).encode("utf-8")
        request = FakeRequest(body)

        with patch(
            "app.analyze_form_document",
            side_effect=RuntimeError("AI service is not configured."),
        ):
            app.AskNUSTHandler.do_POST(request)

        self.assertEqual(request.responses[0][0], 503)

    def test_unexpected_document_failure_is_logged_and_returns_server_error(self):
        body = json.dumps({
            "attachment": {
                "mimeType": "application/pdf",
                "data": base64.b64encode(b"pdf").decode("ascii"),
            }
        }).encode("utf-8")
        request = FakeRequest(body)

        with patch(
            "app.analyze_form_document",
            side_effect=OSError("upstream connection failed"),
        ), self.assertLogs("app", level="ERROR") as captured:
            app.AskNUSTHandler.do_POST(request)

        self.assertEqual(request.responses[0][0], 500)
        self.assertIn("Unexpected failure while analyzing an attachment", captured.output[0])

    def test_autocomplete_query_is_not_written_to_request_logs(self):
        request = FakeRequest(path="/api/suggest?q=private+student+question")

        with self.assertLogs("app", level="INFO") as captured:
            app.AskNUSTHandler.log_message(
                request,
                '"%s" %s %s',
                "GET /api/suggest?q=private+student+question HTTP/1.1",
                "200",
                "2",
            )

        self.assertIn("/api/suggest", captured.output[0])
        self.assertNotIn("private+student+question", captured.output[0])

    def test_logging_handles_malformed_requests_without_a_path(self):
        request = FakeRequest()
        del request.path

        with self.assertLogs("app", level="INFO") as captured:
            app.AskNUSTHandler.log_message(
                request,
                format="Malformed request",
            )

        self.assertIn("Malformed request", captured.output[0])


if __name__ == "__main__":
    unittest.main()
