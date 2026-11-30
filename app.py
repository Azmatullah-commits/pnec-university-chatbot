
import streamlit as st
import pandas as pd
from chatbot import find_answer


# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="PNEC AI | University Assistant",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==========================================
# CUSTOM CSS
# ==========================================

st.html("""
<style>

.stApp {
    background:
        radial-gradient(
            ellipse at 10% 5%,
            rgba(23, 37, 84, 0.65),
            transparent 40%
        ),
        radial-gradient(
            ellipse at 90% 90%,
            rgba(49, 46, 129, 0.45),
            transparent 38%
        ),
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

h1, h2, h3 {
    color: #f8fafc !important;
}

p, label {
    color: #cbd5e1;
}

[data-testid="stSidebar"] {
    background: #0d1528;
    border-right: 1px solid #243452;
}

[data-testid="stChatMessage"] {
    background: rgba(30, 41, 59, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 18px;
    padding: 17px;
    margin-bottom: 12px;
}

.stChatInput textarea {
    background: #111c33 !important;
    color: white !important;
    border-radius: 14px !important;
}

.stChatInput textarea::placeholder {
    color: #94a3b8 !important;
}

.stButton > button {
    width: 100%;
    min-height: 48px;
    border-radius: 12px;
    border: 1px solid #334b7a;
    background: rgba(30, 58, 138, 0.28);
    color: #dbeafe;
    transition: 0.2s ease;
}

.stButton > button:hover {
    border-color: #60a5fa;
    background: rgba(37, 99, 235, 0.35);
    color: white;
}

[data-testid="stMetric"] {
    background: rgba(30, 41, 59, 0.65);
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 15px;
    padding: 16px;
}

[data-testid="stMetricValue"] {
    color: #93c5fd;
}

hr {
    border-color: #253451;
}

</style>
""")


# ==========================================
# LOAD DATASET
# ==========================================

try:
    dataset_count = len(
        pd.read_csv("data/pnec_dataset.csv")
    )
except Exception:
    dataset_count = 0


# ==========================================
# SESSION STATE
# ==========================================

if "messages" not in st.session_state:
    st.session_state.messages = []

if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def set_prompt(question):
    st.session_state.pending_prompt = question


def clear_conversation():
    st.session_state.messages = []
    st.session_state.pending_prompt = None


# ==========================================
# SIDEBAR
# ==========================================

with st.sidebar:

    st.title("🎓 PNEC AI")

    st.caption("UNIVERSITY KNOWLEDGE ASSISTANT")

    st.divider()

    st.subheader("Explore Topics")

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

    st.subheader("About This Project")

    st.write(
        "An AI-powered conversational university "
        "assistant developed for PNEC students."
    )

    st.caption(
        "Python • Pandas • Scikit-learn • TF-IDF • Gemini AI"
    )

    st.divider()

    st.button(
        "🗑️ Clear Conversation",
        use_container_width=True,
        on_click=clear_conversation
    )


# ==========================================
# MAIN HEADER
# ==========================================

st.caption(
    "NUST  •  PAKISTAN NAVY ENGINEERING COLLEGE"
)

st.title("Meet Your PNEC AI Assistant")

st.write(
    "Your intelligent university companion. "
    "Ask questions about admissions, academics, "
    "campus facilities, student life and more."
)

st.success("● PNEC AI Assistant is ready")


# ==========================================
# PROJECT STATISTICS
# ==========================================

st.divider()

col1, col2, col3 = st.columns(3)

with col1:
    st.metric(
        label="Knowledge Records",
        value=dataset_count
    )

with col2:
    st.metric(
        label="AI Engine",
        value="Gemini AI"
    )

with col3:
    st.metric(
        label="Search Technology",
        value="TF-IDF"
    )


# ==========================================
# QUICK QUESTIONS
# ==========================================

if not st.session_state.messages:

    st.divider()

    st.subheader("Explore PNEC")

    st.caption(
        "Try one of these questions to get started."
    )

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
            st.button(
                question,
                key=f"quick_{i}",
                use_container_width=True,
                on_click=set_prompt,
                args=(question,)
            )


# ==========================================
# CHAT HISTORY
# ==========================================

st.divider()

st.subheader("Your Conversation")

for message in st.session_state.messages:

    with st.chat_message(message["role"]):

        st.markdown(message["content"])


# ==========================================
# CHAT INPUT
# ==========================================

user_prompt = st.chat_input(
    "Ask anything about PNEC..."
)

pending_prompt = st.session_state.pending_prompt
st.session_state.pending_prompt = None

prompt = user_prompt or pending_prompt


# ==========================================
# CHATBOT RESPONSE
# ==========================================

if prompt:

    # Keep previous conversation for context
    previous_history = (
        st.session_state.messages.copy()
    )

    # Save current question
    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })

    try:

        with st.spinner(
            "PNEC AI is thinking..."
        ):

            answer = find_answer(
                prompt,
                previous_history
            )

    except Exception as error:

        print("Chatbot Error:", error)

        answer = (
            "Sorry, something went wrong while "
            "processing your question. Please try again."
        )

    # Save AI response
    st.session_state.messages.append({
        "role": "assistant",
        "content": answer
    })

    # Keep recent conversation
    st.session_state.messages = (
        st.session_state.messages[-20:]
    )

    # Refresh interface
    st.rerun()


# ==========================================
# FOOTER
# ==========================================

st.divider()

st.caption(
    "PNEC AI UNIVERSITY ASSISTANT | "
    "Developed as an AI and Data Structures project | "
    "NUST Pakistan Navy Engineering College"
)
