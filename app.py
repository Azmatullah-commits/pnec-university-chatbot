<<<<<<< HEAD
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
=======
"""
PNEC AI — University Knowledge Assistant
=========================================

A professional, chat-first Streamlit interface for the PNEC AI chatbot
(TF-IDF retrieval via Scikit-learn, responses via Gemini AI).

Run with:
    streamlit run app.py

Expected project layout:
    app.py
    chatbot.py              -> exposes find_answer(question, history)
    data/pnec_dataset.csv   -> knowledge base
"""

from urllib.parse import quote

import pandas as pd
import streamlit as st

from chatbot import find_answer
from ai_response import analyze_form_image


# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="PNEC AI | University Assistant",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ==========================================
# CONTENT CONSTANTS
# ==========================================

DATASET_PATH = "data/pnec_dataset.csv"
CONTEXT_TURNS = 10          # exchanges the assistant remembers
MAX_HISTORY = CONTEXT_TURNS * 2

QUICK_QUESTIONS = [
    "Where is the PNEC library?",
    "Does PNEC have a cafeteria?",
    "Tell me about hostel facilities.",
    "Can I study Computer Science?",
]

TOPICS = {
    "Admissions": "How does the admission process work at PNEC?",
    "Computer Science": "Can I study Computer Science at PNEC?",
    "Departments": "Which departments and degree programmes does PNEC offer?",
    "Library": "Where is the PNEC library?",
    "Student Life": "What is student life like at PNEC?",
    "Transport": "Does PNEC provide transport facilities for students?",
    "Scholarships": "What scholarships and financial aid are available at PNEC?",
}


# ==========================================
# UI ASSETS (avatars & icons)
# ==========================================

def _svg_data_uri(svg: str) -> str:
    """Encode an inline SVG string as a data URI usable for avatars."""
    return "data:image/svg+xml;utf8," + quote(svg, safe="")


AVATAR_AI = _svg_data_uri(
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'>"
    "<rect width='64' height='64' rx='16' fill='#101c36'/>"
    "<path d='M32 12l5 11.4L48.4 28 37 32.6 32 44l-5-11.4L15.6 28 27 23.4z' fill='#5ea0fb'/>"
    "<circle cx='46.5' cy='17.5' r='3.2' fill='#8b7bf6'/>"
    "</svg>"
)

AVATAR_USER = _svg_data_uri(
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'>"
    "<rect width='64' height='64' rx='32' fill='#1d2942'/>"
    "<circle cx='32' cy='25' r='10.5' fill='#93b3e6'/>"
    "<path d='M13.5 53.5c2.5-10 10.5-14.5 18.5-14.5s16 4.5 18.5 14.5z' fill='#93b3e6'/>"
    "</svg>"
)

ICONS = {
    "records": (
        "<svg viewBox='0 0 24 24' width='20' height='20' fill='none' stroke='currentColor' "
        "stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'>"
        "<ellipse cx='12' cy='5.5' rx='8' ry='3'/>"
        "<path d='M4 5.5v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6'/>"
        "<path d='M4 11.5v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6'/></svg>"
    ),
    "engine": (
        "<svg viewBox='0 0 24 24' width='20' height='20' fill='none' stroke='currentColor' "
        "stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'>"
        "<rect x='6' y='6' width='12' height='12' rx='2.5'/>"
        "<rect x='10' y='10' width='4' height='4' rx='1'/>"
        "<path d='M9 2.5v3M15 2.5v3M9 18.5v3M15 18.5v3M2.5 9h3M2.5 15h3M18.5 9h3M18.5 15h3'/></svg>"
    ),
    "search": (
        "<svg viewBox='0 0 24 24' width='20' height='20' fill='none' stroke='currentColor' "
        "stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'>"
        "<circle cx='11' cy='11' r='7'/><path d='M20.5 20.5 16.6 16.6'/></svg>"
    ),
    "memory": (
        "<svg viewBox='0 0 24 24' width='20' height='20' fill='none' stroke='currentColor' "
        "stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'>"
        "<path d='M21 14.5a2 2 0 0 1-2 2H8l-4 4V5.5a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2z'/></svg>"
    ),
    "grad_cap": (
        "<svg viewBox='0 0 24 24' width='22' height='22' fill='none' stroke='#ffffff' "
        "stroke-width='1.9' stroke-linecap='round' stroke-linejoin='round'>"
        "<path d='M22 9.5 12 4.5l-10 5 10 5 10-5z'/>"
        "<path d='M6.5 11.8v4.4c0 1.5 2.5 2.8 5.5 2.8s5.5-1.3 5.5-2.8v-4.4'/>"
        "<path d='M22 9.5v5'/></svg>"
>>>>>>> 386ca8b4d279ec544875f6daaba40461e361b16b
    ),
}


<<<<<<< HEAD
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
=======
# ==========================================
# CUSTOM CSS — DESIGN SYSTEM
# ==========================================

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Sora:wght@600;700;800&display=swap');

:root {
    --bg-deep: #070b16;
    --bg-sidebar: #0b1222;
    --bg-card: rgba(19, 29, 52, 0.62);
    --bg-card-hover: rgba(28, 42, 72, 0.85);
    --border-soft: rgba(122, 148, 195, 0.16);
    --border-strong: rgba(122, 148, 195, 0.34);
    --text-bright: #f2f6fd;
    --text-body: #c4cfdf;
    --text-muted: #8598b8;
    --accent: #4f8df9;
    --accent-strong: #61a0fa;
    --accent-soft: rgba(79, 141, 249, 0.13);
    --violet: #8b7bf6;
    --success: #34d399;
    --danger: #f87171;
    --font-display: 'Sora', 'Inter', -apple-system, 'Segoe UI', sans-serif;
    --font-body: 'Inter', -apple-system, 'Segoe UI', sans-serif;
}

/* ---------- app shell ---------- */

.stApp {
    background:
        radial-gradient(ellipse 950px 540px at 6% -6%, rgba(38, 76, 160, 0.40), transparent 62%),
        radial-gradient(ellipse 820px 520px at 104% 106%, rgba(96, 66, 218, 0.26), transparent 58%),
        var(--bg-deep);
    color: var(--text-body);
    font-family: var(--font-body);
    -webkit-font-smoothing: antialiased;
}

.stApp::before {
    content: "";
    position: fixed;
    inset: 0;
    background-image:
        linear-gradient(rgba(148, 163, 184, 0.045) 1px, transparent 1px),
        linear-gradient(90deg, rgba(148, 163, 184, 0.045) 1px, transparent 1px);
    background-size: 46px 46px;
    -webkit-mask-image: radial-gradient(ellipse 90% 60% at 50% 0%, black 0%, transparent 100%);
    mask-image: radial-gradient(ellipse 90% 60% at 50% 0%, black 0%, transparent 100%);
    pointer-events: none;
    z-index: 0;
}

header[data-testid="stHeader"] {
    background: transparent;
    border-bottom: none;
}

.block-container {
    max-width: 1180px;
    padding-top: 2.4rem;
    padding-bottom: 6rem;
    position: relative;
    z-index: 1;
}

[data-testid="stVerticalBlock"] { gap: 0.95rem; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 0.6rem; }

::selection { background: rgba(79, 141, 249, 0.35); color: #ffffff; }

::-webkit-scrollbar { width: 9px; height: 9px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb {
    background: rgba(104, 130, 176, 0.30);
    border-radius: 999px;
    border: 2px solid transparent;
    background-clip: padding-box;
}
::-webkit-scrollbar-thumb:hover {
    background: rgba(104, 130, 176, 0.55);
    border: 2px solid transparent;
    background-clip: padding-box;
}

/* ---------- typography ---------- */

h1, h2, h3 {
    color: var(--text-bright) !important;
    font-family: var(--font-display);
    letter-spacing: -0.015em;
}

h2, h3 {
    position: relative;
    padding-left: 15px;
    margin-bottom: 0.15rem !important;
}

h2::before,
h3::before {
    content: "";
    position: absolute;
    left: 0;
    top: 7px;
    bottom: 7px;
    width: 4px;
    border-radius: 4px;
    background: linear-gradient(180deg, var(--accent-strong), var(--violet));
}

p, label { color: var(--text-body); }

[data-testid="stCaptionContainer"] p { color: var(--text-muted); }

hr {
    border: none;
    height: 1px;
    background: linear-gradient(90deg, transparent, rgba(122, 148, 195, 0.28), transparent);
}
[data-testid="stSidebar"] hr { margin: 0.85rem 0; }

/* ---------- hero ---------- */

.hero {
    position: relative;
    overflow: hidden;
    padding: 30px 34px 26px;
    border-radius: 22px;
    border: 1px solid var(--border-soft);
    background:
        radial-gradient(ellipse 480px 220px at 88% -18%, rgba(79, 141, 249, 0.16), transparent 70%),
        linear-gradient(145deg, rgba(24, 38, 74, 0.60), rgba(12, 19, 38, 0.72));
    box-shadow: 0 20px 50px rgba(2, 6, 18, 0.42);
}

.hero-badge {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 11.5px;
    font-weight: 600;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: #9db4d8;
    background: rgba(79, 141, 249, 0.10);
    border: 1px solid rgba(79, 141, 249, 0.28);
    padding: 7px 14px;
    border-radius: 999px;
    margin-bottom: 18px;
}

.hero-title {
    font-family: var(--font-display);
    font-size: 2.55rem;
    line-height: 1.12;
    font-weight: 800;
    letter-spacing: -0.02em;
    color: var(--text-bright);
    margin: 0 0 12px 0;
}

.hero-title span {
    background: linear-gradient(90deg, #5ea0fb, #8b7bf6);
    -webkit-background-clip: text;
    background-clip: text;
    color: transparent;
}

.hero-sub {
    max-width: 700px;
    font-size: 1.02rem;
    line-height: 1.65;
    color: #aebdd6;
    margin: 0 0 18px 0;
}

.status-pill {
    display: inline-flex;
    align-items: center;
    gap: 9px;
    padding: 8px 15px;
    border-radius: 999px;
    font-size: 12.5px;
    font-weight: 600;
    color: #6ee7b7;
    background: rgba(52, 211, 153, 0.08);
    border: 1px solid rgba(52, 211, 153, 0.28);
}

.status-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--success);
    animation: pulse 2.2s infinite;
}

@keyframes pulse {
    0%   { box-shadow: 0 0 0 0 rgba(52, 211, 153, 0.45); }
    70%  { box-shadow: 0 0 0 8px rgba(52, 211, 153, 0); }
    100% { box-shadow: 0 0 0 0 rgba(52, 211, 153, 0); }
}

/* ---------- stat cards ---------- */

.stat-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
}

.stat-card {
    position: relative;
    overflow: hidden;
    background: var(--bg-card);
    border: 1px solid var(--border-soft);
    border-radius: 18px;
    padding: 20px 22px;
    height: 100%;
    transition: transform 0.18s ease, border-color 0.18s ease, background 0.18s ease;
}

.stat-card::before {
    content: "";
    position: absolute;
    left: 0;
    top: 0;
    right: 0;
    height: 3px;
    background: linear-gradient(90deg, var(--accent-strong), transparent 80%);
    opacity: 0.85;
}

.stat-card:hover {
    transform: translateY(-3px);
    border-color: var(--border-strong);
    background: var(--bg-card-hover);
}

.stat-icon {
    width: 38px;
    height: 38px;
    border-radius: 11px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--accent-soft);
    color: var(--accent-strong);
    margin-bottom: 14px;
}

.stat-value {
    font-family: var(--font-display);
    font-size: 1.7rem;
    font-weight: 800;
    color: var(--text-bright);
    line-height: 1;
    margin-bottom: 7px;
}

.stat-label {
    font-size: 11.5px;
    font-weight: 600;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--text-muted);
}

/* ---------- buttons: suggestion chips ---------- */

.stButton > button {
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    min-height: 52px;
    padding: 12px 18px;
    border-radius: 14px;
    border: 1px solid var(--border-soft);
    background: linear-gradient(145deg, rgba(23, 37, 74, 0.5), rgba(15, 23, 42, 0.6));
    color: #d6e2f5 !important;
    font-family: var(--font-body);
    font-size: 0.93rem;
    font-weight: 500;
    box-shadow: 0 4px 14px rgba(2, 6, 18, 0.25);
    transition: all 0.18s ease;
}

.stButton > button p {
    flex: 1;
    text-align: left !important;
    margin: 0;
    color: inherit !important;
    font-size: inherit;
    font-weight: inherit;
}

.stButton > button > div {
    flex: 1 1 auto;
    width: 100%;
    display: block;
    text-align: left !important;
}

.stButton > button > div > span {
    display: block;
    width: 100%;
    text-align: left !important;
}

.stButton > button [data-testid="stMarkdownContainer"] {
    width: 100% !important;
    text-align: left !important;
}

.stButton > button::after {
    content: "\\2192";
    font-size: 1.05rem;
    opacity: 0.4;
    transition: transform 0.18s ease, opacity 0.18s ease;
}

.stButton > button:hover {
    border-color: rgba(79, 141, 249, 0.55);
    background: linear-gradient(145deg, rgba(30, 52, 102, 0.75), rgba(18, 30, 58, 0.8));
    color: #ffffff !important;
    transform: translateY(-1px);
    box-shadow: 0 8px 22px rgba(20, 60, 140, 0.30);
}

.stButton > button:hover::after {
    transform: translateX(3px);
    opacity: 0.95;
}

.stButton > button:focus-visible {
    outline: none;
    box-shadow: 0 0 0 2px rgba(79, 141, 249, 0.35);
}

/* ---------- sidebar ---------- */

[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0b1222 0%, #0a101f 100%);
    border-right: 1px solid var(--border-soft);
}

.sidebar-brand {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 4px 2px;
}

.sidebar-logo {
    width: 42px;
    height: 42px;
    border-radius: 12px;
    flex-shrink: 0;
    background: linear-gradient(135deg, #2f6ae0, #7c5cf0);
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 8px 22px rgba(47, 106, 224, 0.35);
}

.sidebar-name {
    font-family: var(--font-display);
    font-weight: 800;
    font-size: 1.18rem;
    color: var(--text-bright);
    line-height: 1.1;
}

.sidebar-tagline {
    font-size: 9.5px;
    font-weight: 700;
    letter-spacing: 0.16em;
    color: var(--text-muted);
    text-transform: uppercase;
    margin-top: 3px;
}

.side-section-label {
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.16em;
    text-transform: uppercase;
    color: #7487a8;
    margin: 8px 0 4px 2px;
}

.about-card {
    background: rgba(17, 26, 46, 0.7);
    border: 1px solid var(--border-soft);
    border-radius: 14px;
    padding: 16px;
    font-size: 0.88rem;
    line-height: 1.6;
    color: #a9b8d2;
}

.stack-badges {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 12px;
}

.stack-badge {
    font-size: 10.5px;
    font-weight: 600;
    letter-spacing: 0.04em;
    color: #9fb4d8;
    background: rgba(79, 141, 249, 0.08);
    border: 1px solid rgba(79, 141, 249, 0.22);
    padding: 4px 10px;
    border-radius: 999px;
}

/* sidebar nav items override the chip style */

[data-testid="stSidebar"] .stButton > button {
    min-height: 40px;
    padding: 8px 12px;
    border-radius: 10px;
    background: transparent;
    border: 1px solid transparent;
    box-shadow: none;
    color: #b7c6de !important;
    font-size: 0.9rem;
    transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}

[data-testid="stSidebar"] .stButton > button:hover {
    background: rgba(79, 141, 249, 0.09);
    border-color: rgba(79, 141, 249, 0.28);
    color: #eaf2ff !important;
    transform: none;
    box-shadow: none;
}

[data-testid="stSidebar"] .stButton > button::after { content: none; }

[data-testid="stSidebar"] .stButton > button p {
    flex: 0 1 auto;
    text-align: left !important;
}

/* danger action (clear conversation) */

[data-testid="stSidebar"] button[kind="primary"],
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] {
    background: rgba(248, 113, 113, 0.10) !important;
    border: 1px solid rgba(248, 113, 113, 0.35) !important;
    color: #fca5a5 !important;
}

[data-testid="stSidebar"] button[kind="primary"]:hover,
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"]:hover {
    background: rgba(248, 113, 113, 0.18) !important;
    border-color: rgba(248, 113, 113, 0.60) !important;
    color: #fee2e2 !important;
}

/* ---------- chat area ---------- */

[data-testid="stChatMessage"] {
    background: linear-gradient(150deg, rgba(24, 36, 62, 0.62), rgba(13, 21, 39, 0.72));
    border: 1px solid var(--border-soft);
    border-radius: 18px;
    padding: 15px 18px;
    margin-bottom: 6px;
    box-shadow: 0 10px 26px rgba(2, 6, 18, 0.30);
}

[data-testid="stChatMessageAvatarContainer"] img {
    border-radius: 12px;
}

[data-testid="stChatMessageContent"] {
    font-size: 0.95rem;
    line-height: 1.6;
}

.name-tag {
    display: inline-flex;
    align-items: center;
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    padding: 3px 10px;
    border-radius: 999px;
    margin-bottom: 7px;
}

.name-tag.ai {
    color: #7fb2fb;
    background: rgba(79, 141, 249, 0.10);
    border: 1px solid rgba(79, 141, 249, 0.30);
}

.name-tag.you {
    color: #a5b4fc;
    background: rgba(139, 123, 246, 0.10);
    border: 1px solid rgba(139, 123, 246, 0.30);
}

/* ---------- chat input dock ---------- */

[data-testid="stBottom"] {
    background: linear-gradient(180deg, rgba(7, 11, 22, 0.00) 0%, rgba(7, 11, 22, 0.88) 42%, rgba(7, 11, 22, 0.98) 100%) !important;
    border-top: 1px solid var(--border-soft);
    backdrop-filter: blur(10px);
}

[data-testid="stBottom"] > div { background: transparent !important; }

.stChatInput textarea,
[data-testid="stChatInput"] textarea {
    background: #0f1930 !important;
    color: #eef4ff !important;
    caret-color: var(--accent-strong);
    border: 1px solid rgba(97, 138, 200, 0.30) !important;
    border-radius: 16px !important;
    font-family: var(--font-body);
    font-size: 0.97rem !important;
    box-shadow: 0 12px 32px rgba(2, 6, 18, 0.45);
    transition: border-color 0.18s ease, box-shadow 0.18s ease;
}

.stChatInput textarea::placeholder,
[data-testid="stChatInput"] textarea::placeholder { color: #7d8fb2 !important; }

.stChatInput textarea:focus,
[data-testid="stChatInput"] textarea:focus {
    border-color: rgba(79, 141, 249, 0.65) !important;
    box-shadow: 0 0 0 3px rgba(79, 141, 249, 0.16), 0 12px 32px rgba(2, 6, 18, 0.45) !important;
}

[data-testid="stChatInput"] button,
[data-testid="stChatInputSubmitButton"] {
    background: var(--accent-soft) !important;
    color: var(--accent-strong) !important;
    border-radius: 12px !important;
}

[data-testid="stChatInput"] button:hover,
[data-testid="stChatInputSubmitButton"]:hover {
    background: rgba(79, 141, 249, 0.28) !important;
}

/* ---------- footer ---------- */

.app-footer {
    text-align: center;
    padding: 16px 10px 2px;
    color: #7487a8;
    font-size: 12px;
    letter-spacing: 0.05em;
}

.app-footer .footer-strong { color: #9fb2d0; font-weight: 600; }
.app-footer .sep { margin: 0 10px; opacity: 0.5; }

.disclaimer {
    text-align: center;
    font-size: 11px;
    color: #5c6e8f;
    margin-top: 8px;
}

/* ---------- responsive ---------- */

@media (max-width: 880px) {
    .stat-grid { grid-template-columns: repeat(2, 1fr); }
    .hero-title { font-size: 2rem; }
    .hero { padding: 22px; }
}

@media (max-width: 520px) {
    .stat-grid { grid-template-columns: 1fr; }
}
</style>
"""


# ==========================================
# HTML BLOCKS
# ==========================================

HERO_HTML = """
<div class="hero">
    <div class="hero-badge">NUST &nbsp;&middot;&nbsp; PAKISTAN NAVY ENGINEERING COLLEGE</div>
    <h1 class="hero-title">Meet your <span>PNEC AI</span> Assistant</h1>
    <p class="hero-sub">
        Your intelligent university companion. Ask about admissions, academics,
        campus facilities, student life, scholarships and more &mdash; answers are
        retrieved from the curated PNEC knowledge base in seconds.
    </p>
    <div class="status-pill"><span class="status-dot"></span> Assistant online &middot; ready to answer</div>
</div>
"""

TAG_AI = "<span class='name-tag ai'>PNEC AI</span>"
TAG_USER = "<span class='name-tag you'>You</span>"

ABOUT_HTML = """
<div class="about-card">
    An AI-powered conversational assistant built for PNEC students. Questions are
    matched against a curated knowledge base with TF-IDF retrieval, and answers are
    composed by the Gemini model with full conversation context.
    <div class="stack-badges">
        <span class="stack-badge">Python</span>
        <span class="stack-badge">Pandas</span>
        <span class="stack-badge">Scikit-learn</span>
        <span class="stack-badge">TF-IDF</span>
        <span class="stack-badge">Gemini AI</span>
    </div>
</div>
"""

FOOTER_HTML = """
<div class="app-footer">
    <span class="footer-strong">PNEC AI UNIVERSITY ASSISTANT</span>
    <span class="sep">&middot;</span> AI &amp; Data Structures Project
    <span class="sep">&middot;</span> NUST Pakistan Navy Engineering College
</div>
<div class="disclaimer">
    Responses are AI-generated &mdash; please verify important information with official PNEC sources.
</div>
"""


# ==========================================
# DATA LOADING
# ==========================================

@st.cache_data(show_spinner=False)
def load_dataset_count(path: str = DATASET_PATH) -> int:
    """Return the number of records in the knowledge base (0 if unavailable)."""
    try:
        return len(pd.read_csv(path))
    except Exception:
        return 0


# ==========================================
# SESSION STATE
# ==========================================

if "messages" not in st.session_state:
    st.session_state.messages = []

if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None

if "document_analysis" not in st.session_state:
    st.session_state.document_analysis = None


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def html(markup: str) -> None:
    """Render raw HTML (inline SVG included) without sanitization."""
    st.markdown(markup, unsafe_allow_html=True)


def set_prompt(question: str) -> None:
    """Queue a question so it is submitted on the next script run."""
    st.session_state.pending_prompt = question


def clear_conversation() -> None:
    """Reset chat history and any queued prompt."""
    st.session_state.messages = []
    st.session_state.pending_prompt = None
    st.toast("Conversation cleared")


def clear_document_analysis():
    st.session_state.document_analysis = None


def render_stats(dataset_count: int) -> None:
    """Render the project statistics as a card grid."""
    stats_html = f"""
    <div class="stat-grid">
        <div class="stat-card">
            <div class="stat-icon">{ICONS['records']}</div>
            <div class="stat-value">{dataset_count:,}</div>
            <div class="stat-label">Knowledge Records</div>
        </div>
        <div class="stat-card">
            <div class="stat-icon">{ICONS['engine']}</div>
            <div class="stat-value">Gemini AI</div>
            <div class="stat-label">Response Engine</div>
        </div>
        <div class="stat-card">
            <div class="stat-icon">{ICONS['search']}</div>
            <div class="stat-value">TF-IDF</div>
            <div class="stat-label">Search Technology</div>
        </div>
        <div class="stat-card">
            <div class="stat-icon">{ICONS['memory']}</div>
            <div class="stat-value">{CONTEXT_TURNS} turns</div>
            <div class="stat-label">Context Memory</div>
        </div>
    </div>
    """
    html(stats_html)


def render_conversation() -> None:
    """Render the chat history with role tags and custom avatars."""
    for message in st.session_state.messages:
        is_user = message["role"] == "user"
        with st.chat_message(
            "user" if is_user else "assistant",
            avatar=AVATAR_USER if is_user else AVATAR_AI,
        ):
            st.markdown(TAG_USER if is_user else TAG_AI, unsafe_allow_html=True)
            st.markdown(message["content"])


# ==========================================
# SIDEBAR
# ==========================================

with st.sidebar:

    html(
        "<div class='sidebar-brand'>"
        f"<div class='sidebar-logo'>{ICONS['grad_cap']}</div>"
        "<div>"
        "<div class='sidebar-name'>PNEC AI</div>"
        "<div class='sidebar-tagline'>University Knowledge Assistant</div>"
        "</div></div>"
    )

    html("<div class='side-section-label'>Explore topics</div>")

    for topic, sample_question in TOPICS.items():
        st.button(
            topic,
            key=f"topic_{topic.lower().replace(' ', '_')}",
            use_container_width=True,
            on_click=set_prompt,
            args=(sample_question,),
        )

    st.divider()

    html("<div class='side-section-label'>About this project</div>")
    html(ABOUT_HTML)

    st.divider()

    st.button(
        "Clear conversation",
        key="clear_chat",
        type="primary",
        use_container_width=True,
        on_click=clear_conversation,
    )

    st.caption("PNEC AI v2.0 · Built with Streamlit")


# ==========================================
# MAIN CONTENT
# ==========================================

html(CUSTOM_CSS)

html(HERO_HTML)

dataset_count = load_dataset_count()

render_stats(dataset_count)

# Quick questions — only shown before the first message
if not st.session_state.messages:

    st.subheader("Explore PNEC")
    st.caption("Start with one of these questions — or type your own below.")

    left_col, right_col = st.columns(2)

    for i, question in enumerate(QUICK_QUESTIONS):
        target_col = left_col if i % 2 == 0 else right_col
        with target_col:
            st.button(
                question,
                key=f"quick_{i}",
                use_container_width=True,
                on_click=set_prompt,
                args=(question,),
            )

# Conversation — only shown once it exists
if st.session_state.messages:

    st.subheader("Conversation")
    st.caption("Ask follow-up questions — PNEC AI remembers the recent context of this chat.")

    render_conversation()


# ==========================================
# DOCUMENT HELPER
# ==========================================

st.divider()

st.subheader("Understand a PNEC Document")
st.write(
    "Upload a clear picture of a form to get a simple explanation "
    "of each field and what information it asks you to write."
)
st.caption(
    "JPEG, PNG, or WebP; maximum 10 MB. The image is sent to Google's "
    "Gemini API for analysis. Avoid uploading documents with private "
    "information unless you have permission."
)

uploaded_document = st.file_uploader(
    "Choose a document image",
    type=["jpg", "jpeg", "png", "webp"],
    accept_multiple_files=False,
    key="document_upload",
    on_change=clear_document_analysis
)

if uploaded_document is not None:
    if uploaded_document.size > 10 * 1024 * 1024:
        st.error("This image is larger than the 10 MB limit.")
    elif st.button("Explain this document", key="analyze_document"):
        try:
            with st.spinner("Reading the document..."):
                st.session_state.document_analysis = analyze_form_image(
                    uploaded_document.getvalue(),
                    uploaded_document.type
                )
        except Exception as error:
            print("Document analysis error:", error)
            if isinstance(error, (RuntimeError, ValueError)):
                st.error(str(error))
            else:
                st.error(
                    "Could not analyze this image. Please check your Gemini "
                    "API configuration and connection, then try a clearer image."
                )

if st.session_state.document_analysis:
    st.markdown("#### What the fields mean")
    st.markdown(st.session_state.document_analysis)



# ==========================================
# CHAT INPUT
# ==========================================

user_prompt = st.chat_input("Ask about admissions, hostel, library, scholarships…")

pending_prompt = st.session_state.pending_prompt
st.session_state.pending_prompt = None

prompt = user_prompt or pending_prompt


# ==========================================
# CHATBOT RESPONSE
# ==========================================

if prompt:

    # Keep previous conversation for context
    previous_history = st.session_state.messages.copy()

    # Save current question
    st.session_state.messages.append({
        "role": "user",
        "content": prompt,
    })

    try:
        with st.spinner("Searching the PNEC knowledge base…"):
            answer = find_answer(prompt, previous_history)
    except Exception as error:
        print("Chatbot Error:", error)
        answer = (
            "Sorry — something went wrong while processing your question. "
            "Please try again in a moment."
        )

    # Save AI response
    st.session_state.messages.append({
        "role": "assistant",
        "content": answer,
    })

    # Keep recent conversation
    st.session_state.messages = st.session_state.messages[-MAX_HISTORY:]

    # Refresh interface
    st.rerun()


# ==========================================
# FOOTER
# ==========================================

st.divider()

html(FOOTER_HTML)
>>>>>>> 386ca8b4d279ec544875f6daaba40461e361b16b
