import os
from dotenv import load_dotenv
from google import genai

# Load API key
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

# Connect to Gemini
client = genai.Client(api_key=api_key) if api_key else None

MODEL_NAME = "gemini-3.5-flash-lite"


def generate_ai_response(user_question, retrieved_context, chat_history=None):

    if client is None:
        return "AI service is not configured. Please check the API key."

    # Prepare retrieved PNEC information
    if isinstance(retrieved_context, list):
        context_text = ""

        for item in retrieved_context:
            context_text += (
                f"\nQuestion: {item['question']}\n"
                f"Information: {item['answer']}\n"
            )
    else:
        context_text = str(retrieved_context)

    # Prepare conversation history
    history_text = ""

    if chat_history:
        for message in chat_history[-8:]:
            role = message.get("role", "user")
            content = message.get("content", "")

            if role == "user":
                history_text += f"Student: {content}\n"
            elif role == "assistant":
                history_text += f"Assistant: {content}\n"

    prompt = f"""
You are PNEC AI, a friendly and intelligent university assistant.

Your job is to help students with information about
Pakistan Navy Engineering College (PNEC), NUST Karachi.

Use the retrieved PNEC information as your factual source.

IMPORTANT RULES:

1. Understand what the student is actually asking.
2. Give natural, friendly and helpful conversational answers.
3. Do not simply copy the retrieved answer word for word.
4. Explain information clearly and provide useful details.
5. Use conversation history to understand follow-up questions.
6. Never invent university facilities, locations, fees, timings,
   contact details or policies.
7. If the retrieved information does not answer the question,
   honestly say that verified information is unavailable.
8. Do not treat conversation history as verified factual evidence.
9. Keep answers relevant and avoid unnecessary long explanations.
10. Never mention internal datasets, similarity scores or retrieval.
11. Never add details that are not present in retrieved information.
12. If the source only confirms that a facility is on campus,
    do not claim it is in the main campus or a particular building.
    Clearly explain when its exact internal location is unknown.

Previous conversation:
{history_text if history_text else "No previous conversation."}

Student's current question:
{user_question}

Retrieved PNEC information:
{context_text}

Now provide a helpful conversational answer.
"""

    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt
        )

        if response.text:
            return response.text.strip()

        return retrieved_context[0]["answer"] if isinstance(
            retrieved_context, list
        ) else str(retrieved_context)

    except Exception as error:
        print("Gemini API Error:", error)

        # Safe fallback if Gemini is unavailable
        if isinstance(retrieved_context, list) and retrieved_context:
            return retrieved_context[0]["answer"]

        return str(retrieved_context)