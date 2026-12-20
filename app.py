"""Serve the AskNUST index.html web interface and its local PNEC FAQ API."""

import argparse
import base64
import binascii
import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from google.genai.errors import ClientError

from ai_response import analyze_form_document
from chatbot import find_answer, suggest_questions

PROJECT_DIR = Path(__file__).resolve().parent
LOGGER = logging.getLogger(__name__)

MAX_REQUEST_BYTES = 12 * 1024 * 1024
MAX_ATTACHMENT_BYTES = 8 * 1024 * 1024
MAX_MESSAGE_LENGTH = 2000
MAX_HISTORY_MESSAGES = 10
MAX_HISTORY_MESSAGE_LENGTH = 4000
SUPPORTED_ATTACHMENT_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
}

STATIC_FILES = {
    "/": (PROJECT_DIR / "index.html", "text/html; charset=utf-8"),
    "/index.html": (PROJECT_DIR / "index.html", "text/html; charset=utf-8"),
    "/assets/asknust-logo.webp": (
        PROJECT_DIR / "assets" / "asknust-logo.webp",
        "image/webp",
    ),
    "/assets/nust-emblem.webp": (
        PROJECT_DIR / "assets" / "nust-emblem.webp",
        "image/webp",
    ),
    "/assets/pnec-jauhar-emblem.webp": (
        PROJECT_DIR / "assets" / "pnec-jauhar-emblem.webp",
        "image/webp",
    ),
}


def _validate_history(raw_history):
    if not isinstance(raw_history, list):
        return []
    cleaned = []
    for item in raw_history[-MAX_HISTORY_MESSAGES:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str):
            text = content.strip()
            if text:
                cleaned.append({
                    "role": role,
                    "content": text[:MAX_HISTORY_MESSAGE_LENGTH],
                })
    return cleaned


class AskNUSTHandler(BaseHTTPRequestHandler):
    server_version = "AskNUST"
    sys_version = ""

    def log_message(self, format: str, *args: object) -> None:
        message = format % args
        request_target = getattr(self, "path", "")
        request_path = urlsplit(request_target).path
        if request_target:
            message = message.replace(request_target, request_path)
        LOGGER.info("%s - %s", self.address_string(), message)

    def _send(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, "application/json; charset=utf-8", body)

    def do_GET(self):
        parsed_path = urlsplit(self.path)
        request_path = parsed_path.path
        if request_path == "/api/health":
            self._send_json(200, {"status": "ok"})
            return
        if request_path == "/api/suggest":
            query = parse_qs(parsed_path.query).get("q", [""])[0].strip()
            if len(query) > MAX_MESSAGE_LENGTH:
                self._send_json(413, {"error": "The question is too long."})
                return
            self._send_json(
                200,
                {"suggestions": suggest_questions(query, limit=6)},
            )
            return

        static_file = STATIC_FILES.get(request_path)
        if static_file is None:
            self._send_json(404, {"error": "Not found."})
            return

        file_path, content_type = static_file
        try:
            body = file_path.read_bytes()
        except FileNotFoundError:
            self._send_json(404, {"error": "Not found."})
            return
        except OSError:
            LOGGER.exception("Failed to read static file %s", request_path)
            self._send_json(500, {"error": "Could not read the requested page."})
            return

        self._send(200, content_type, body)

    def do_POST(self):
        if urlsplit(self.path).path != "/api/chat":
            self._send_json(404, {"error": "Not found."})
            return

        content_type_header = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if content_type_header != "application/json":
            self._send_json(415, {"error": "Send a JSON request."})
            return

        content_length = self.headers.get("Content-Length")
        if content_length is None:
            self._send_json(411, {"error": "Content-Length is required."})
            return
        try:
            request_size = int(content_length)
        except ValueError:
            self._send_json(400, {"error": "Invalid request body."})
            return

        if request_size < 1:
            self._send_json(400, {"error": "Request body is empty."})
            return
        if request_size > MAX_REQUEST_BYTES:
            self._send_json(413, {"error": "Request body is too large."})
            return

        raw_body = self.rfile.read(request_size)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Invalid JSON payload."})
            return

        if not isinstance(payload, dict):
            self._send_json(400, {"error": "Invalid JSON object."})
            return

        message = payload.get("message")
        message_text = message.strip() if isinstance(message, str) else ""
        if len(message_text) > MAX_MESSAGE_LENGTH:
            self._send_json(413, {"error": "The question is too long."})
            return

        history = _validate_history(payload.get("history"))
        attachment = payload.get("attachment")

        if attachment is not None:
            if not isinstance(attachment, dict):
                self._send_json(400, {"error": "Invalid attachment payload."})
                return
            mime_type = str(attachment.get("mimeType", "")).strip().lower()
            encoded_data = attachment.get("data", "")
            if mime_type not in SUPPORTED_ATTACHMENT_TYPES:
                self._send_json(
                    415,
                    {"error": "Please upload a PDF, JPEG, PNG, or WebP document."},
                )
                return
            if not isinstance(encoded_data, str) or not encoded_data:
                self._send_json(400, {"error": "Missing attachment data."})
                return
            try:
                document_bytes = base64.b64decode(encoded_data, validate=True)
            except (binascii.Error, ValueError):
                self._send_json(400, {"error": "Invalid base64 attachment data."})
                return
            if not document_bytes or len(document_bytes) > MAX_ATTACHMENT_BYTES:
                self._send_json(413, {"error": "Attachment is empty or exceeds 8 MB."})
                return

            try:
                reply = analyze_form_document(
                    document_bytes,
                    mime_type,
                    user_question=message_text or None,
                )
            except ValueError as error:
                self._send_json(400, {"error": str(error)})
                return
            except RuntimeError as error:
                LOGGER.warning("Document analysis is unavailable: %s", error)
                self._send_json(503, {"error": str(error)})
                return
            except ClientError:
                LOGGER.exception("Gemini rejected the document analysis request")
                self._send_json(
                    502,
                    {"error": "The AI service rejected the document request. Check your Gemini API key and try again."},
                )
                return
            except Exception:
                LOGGER.exception("Unexpected failure while analyzing an attachment")
                self._send_json(
                    500,
                    {"error": "Could not analyze this document right now."},
                )
                return

            self._send_json(
                200,
                {
                    "reply": reply,
                    "sources": [],
                    "metadata": {
                        "mode": "document",
                        "category": "Document",
                        "intent": "Document",
                        "score": 1.0,
                        "cache_hit": False,
                    },
                },
            )
            return

        if not message_text:
            self._send_json(400, {"error": "Please enter a question."})
            return

        try:
            result = find_answer(
                message_text,
                history,
                include_metadata=True,
            )
        except Exception:
            LOGGER.exception("Unexpected failure while searching the PNEC knowledge base")
            self._send_json(
                500,
                {"error": "Something went wrong while searching the PNEC knowledge base."},
            )
            return

        self._send_json(200, result)


def main():
    parser = argparse.ArgumentParser(description="Run the AskNUST web server.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8501, help="Bind port (default: 8501)")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), AskNUSTHandler)
    print(f"AskNUST server running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down AskNUST server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
