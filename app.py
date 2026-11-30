
import streamlit as st
from chatbot import find_answer
import pandas as pd


# ----------------------------------
# PAGE CONFIGURATION
# ----------------------------------

st.set_page_config(
    page_title="PNEC AI | University Assistant",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ----------------------------------
# LOAD DATASET COUNT
# ----------------------------------

try:
    dataset_count = len(pd.read_csv("data/pnec_dataset.csv"))
except Exception:
    dataset_count = 529


# ----------------------------------
# CUSTOM DESIGN
# ----------------------------------

st.markdown("""
<style>

@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

.stApp {
    background:
        radial-gradient(ellipse at 10% 5%, #172554 0%, transparent 38%),
        radial-gradient(ellipse at 90% 90%, #312e81 0%, transparent 35%),
        #080d1b;
    color: #f8fafc;
}

header[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    max-width: 1150px;
    padding-top: 2rem;
    padding-bottom: 3rem;
}

.hero {
    padding: 38px;
    border: 1px solid rgba(148,163,184,.22);
    border-radius: 25px;
    background: linear-gradient(
        135deg,
        rgba(30,41,90,.92),
        rgba(15,23,42,.88)
    );
    box-shadow: 0 15px 50px rgba(0,0,0,.25);
    margin-bottom: 25px;
}

.eyebrow {
    color: #93c5fd;
    font-size: 12px;
    letter-spacing: 3px;
    font-weight: 800;
}

.hero h1 {
    font-size: clamp(32px, 5vw, 49px);
    font-weight: 800;
    margin: 12px 0;
    color: white;
}

.hero p {
    color: #cbd5e1;
    font-size: 15px;
    line-height: 1.7;
}

.status {
    display: inline-block;
    padding: 7px 13px;
    border-radius: 30px;
    color: #86efac;
    background: rgba(34,197,94,.12);
    border: 1px solid rgba(34,197,94,.25);
    font-size: 12px;
    font-weight: 600;
}

.section-title {
    color: #dbeafe;
    font-size: 19px;
    font-weight: 700;
    margin: 25px 0 12px;
}

div[data-testid="stChatMessage"] {
    background: rgba(30,41,59,.68);
    border: 1px solid rgba(148,163,184,.18);
    border-radius: 18px;
    padding: 16px;
    margin-bottom: 13px;
}

.stChatInput textarea {
    background: #111c33 !important;
    color: white !important;
}

div.stButton > button {
    border-radius: 13px;
    border: 1px solid #334b7a;
    background: rgba(30,58,138,.28);
    color: #dbeafe;
    min-height: 52px;
    transition: .2s ease;
}

div.stButton > button:hover {
    border-color: #60a5fa;
    background: rgba(37,99,235,.35);
    color: white;
    transform: translateY(-2px);
}

[data-testid="stSidebar"] {
    background: #0d1528;
    border-right: 1px solid #243452;
}

.footer {
    text-align: center;
    color: #64748b;
    font-size: 12px;
    padding-top: 35px;
}

.metric-card {
    background: rgba(30,41,59,.65);
    border: 1px solid rgba(148,163,184,.16);
    border-radius: 16px;
    padding: 18px;
    text-align: center;
}

.metric-number {
    color: #93c5fd;
    font-size: 24px;
    font-weight: 800;
}

.metric-label {
    color: #94a3b8;
    font-size: 12px;
}

</style>
""", unsafe_allow_html=True)


# ----------------------------------
# SESSION STATE / CONVERSATION MEMORY
# ----------------------------------

if "messages" not in st.session_state:
    st.session_state.messages = []

if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None


# Save quick question before rerun
pending_prompt = st.session_state.pending_prompt
st.session_state.pending_prompt = None


# ----------------------------------
# SIDEBAR
# ----------------------------------

with st.sidebar:

    st.markdown("# 🎓 PNEC AI")

    st.caption("UNIVERSITY KNOWLEDGE ASSISTANT")

    st.divider()

    st.markdown("### Explore topics")

    st.markdown("""
    🎓 Admissions

    💻 Computer Science

    🏛️ Departments

    📚 Library

    🏏 Student Life

    🚌 Transport

    💰 Scholarships
    """)

    st.divider()

    st.markdown("### About this project")

    st.write(
        "An AI-powered conversational university "
        "assistant designed to help PNEC students."
    )

    st.caption(
        "Python • Pandas • Scikit-learn • TF-IDF • Gemini AI"
    )

    st.divider()

    if st.button("🗑️ Clear conversation", use_container_width=True):

        st.session_state.messages = []
        st.session_state.pending_prompt = None

        st.rerun()


# ----------------------------------
# HERO SECTION
# ----------------------------------

st.markdown("""
<div class="hero">

    <div class="eyebrow">
        NUST • PAKISTAN NAVY ENGINEERING COLLEGE
    </div>

    <h1>Meet Your PNEC AI Assistant.</h1>

    <p>
        Your intelligent university companion.
        Ask questions about admissions, academics,
        campus facilities, student life and more.
        Get helpful answers through natural conversation.
    </p>

    <div class="status">
        ● AI ASSISTANT READY
    </div>

</div>
""", unsafe_allow_html=True)


# ----------------------------------
# PROJECT STATISTICS
# ----------------------------------

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-number">{dataset_count}</div>
        <div class="metric-label">KNOWLEDGE RECORDS</div>
    </div>
    """, unsafe_allow_html=True)

with col2:
    st.markdown("""
    <div class="metric-card">
        <div class="metric-number">AI</div>
        <div class="metric-label">GEMINI POWERED</div>
    </div>
    """, unsafe_allow_html=True)

with col3:
    st.markdown("""
    <div class="metric-card">
        <div class="metric-number">24/7</div>
        <div class="metric-label">CONVERSATIONAL ASSISTANCE</div>
    </div>
    """, unsafe_allow_html=True)


# ----------------------------------
# QUICK QUESTIONS
# ----------------------------------

st.markdown(
    '<div class="section-title">Explore PNEC</div>',
    unsafe_allow_html=True
)

if not st.session_state.messages:

    questions = [
        "Where is the PNEC library?",
        "Does PNEC have a cafeteria?",
        "Tell me about hostel facilities.",
        "Can I study Computer Science?"
    ]

    col1, col2 = st.columns(2)

    for i, question in enumerate(questions):

        target_col = col1 if i % 2 == 0 else col2

        with target_col:

            if st.button(
                question,
                key=f"quick_{i}",
                use_container_width=True
            ):

                st.session_state.pending_prompt = question
                st.rerun()


# ----------------------------------
# DISPLAY CHAT HISTORY
# ----------------------------------

st.markdown(
    '<div class="section-title">Your Conversation</div>',
    unsafe_allow_html=True
)

for message in st.session_state.messages:

    with st.chat_message(message["role"]):

        st.markdown(message["content"])


# ----------------------------------
# CHAT INPUT
# ----------------------------------

user_prompt = st.chat_input(
    "Ask anything about PNEC..."
)


# Use typed question or quick question
prompt = user_prompt or pending_prompt


# ----------------------------------
# GEMINI CHATBOT RESPONSE
# ----------------------------------

if prompt:

    # IMPORTANT:
    # Previous messages are passed BEFORE
    # saving the current question.

    try:

        with st.spinner("PNEC AI is thinking..."):

            answer = find_answer(
                prompt,
                st.session_state.messages
            )

    except Exception as error:

        print("Chatbot Error:", error)

        answer = (
            "Sorry, something went wrong while processing "
            "your question. Please try again."
        )

    # Save current user message
    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })

    # Save assistant response
    st.session_state.messages.append({
        "role": "assistant",
        "content": answer
    })

    # Keep recent conversation
    st.session_state.messages = (
        st.session_state.messages[-20:]
    )

    # Refresh UI
    st.rerun()


# ----------------------------------
# FOOTER
# ----------------------------------

st.markdown("""
<div class="footer">

    PNEC AI UNIVERSITY ASSISTANT

    <br><br>

    Developed as an AI and Data Structures project.

    <br>

    NUST Pakistan Navy Engineering College

</div>
""", unsafe_allow_html=True)
