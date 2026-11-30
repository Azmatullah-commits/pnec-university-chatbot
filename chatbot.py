import pandas as pd
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from train_model import predict_category
from ai_response import generate_ai_response


# Load PNEC dataset
data = pd.read_csv("data/pnec_dataset.csv").fillna("")

# Check required columns
required_columns = ["question", "answer", "category"]

for column in required_columns:
    if column not in data.columns:
        raise ValueError(
            f"Missing required column: {column}"
        )

# Remove empty questions
data["question"] = data["question"].astype(str)
data["answer"] = data["answer"].astype(str)
data["category"] = data["category"].astype(str)

data = data[
    (data["question"].str.strip() != "") &
    (data["answer"].str.strip() != "")
].reset_index(drop=True)


# Clean text
def clean_text(text):
    text = str(text).lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# Prepare dataset questions
questions = data["question"].astype(str).tolist()
cleaned_questions = [clean_text(q) for q in questions]


# TF-IDF
vectorizer = TfidfVectorizer(
    ngram_range=(1, 2),
    stop_words="english"
)

question_vectors = vectorizer.fit_transform(cleaned_questions)


# Identify question category
def get_category(question):

    q = clean_text(question)

    # Library
    if any(word in q for word in [
        "library", "book", "books", "printing",
        "thesis", "periodical"
    ]):
        return ["Library"]

    # Student life and food
    if any(word in q for word in [
        "sport", "sports", "gym", "gymnasium",
        "badminton", "cricket", "tennis", "squash",
        "basketball", "volleyball", "futsal",
        "snooker", "football", "society", "societies",
        "club", "counselling", "counseling",
        "cafe", "cafeteria", "canteen", "snacks",
        "food", "eat", "meal", "restaurant", "dining",
        "refreshments"
    ]):
        return ["Student Life"]

    # Hostel
    if any(word in q for word in [
        "hostel", "accommodation", "dormitory"
    ]):
        return ["Student Life", "Admissions"]

    # Transport
    if any(word in q for word in [
        "transport", "bus", "route", "pickup", "drop"
    ]):
        return ["Transport"]

    # Computer Science
    if any(word in q for word in [
        "computer science", "cs department", "bscs",
        "programming", "data science", "cyber security",
        "artificial intelligence"
    ]):
        return ["Computer Science"]

    # Departments
    if any(word in q for word in [
        "department", "departments", "hod"
    ]):
        return ["Departments"]

    # Admissions
    if any(word in q for word in [
        "admission", "apply", "eligibility", "joining",
        "scholarship", "financial aid", "fee", "fees",
        "tuition", "net", "merit", "entry test",
        "matric", "intermediate", "percentage",
        "sat", "act", "loan", "installment"
    ]):
        return ["Admissions"]

    # General contact
    if any(word in q for word in [
        "phone", "number", "email", "contact",
        "registrar", "address", "telephone"
    ]):
        return ["Contact"]

    # General PNEC questions
    if any(phrase in q for phrase in [
        "what is pnec",
        "tell me about pnec",
        "about pnec",
        "what does pnec stand for",
        "where is pnec located"
    ]):
        return ["General"]

    # Naive Bayes category prediction
    try:
        category = predict_category(question)

        if isinstance(category, list):
            return category

        return [category]

    except Exception as error:
        print("Category prediction error:", error)
        return ["General"]


# Resolve follow-up questions
def resolve_follow_up(user_question, chat_history):

    q = clean_text(user_question)

    if not chat_history:
        return user_question

    follow_up_words = [
        "it", "its", "they", "their", "there",
        "that", "this", "them", "also", "more",
        "number", "contact", "phone", "timings",
        "hours", "location", "exact"
    ]

    is_follow_up = (
        any(word in q.split() for word in follow_up_words)
        or q.startswith(("what about", "and what", "how about"))
    )

    if not is_follow_up:
        return user_question

    # Find the latest topic from previous user messages
    topics = {
        "library": [
            "library", "book", "books"
        ],
        "cafeteria": [
            "cafeteria", "cafe", "canteen",
            "food", "snacks"
        ],
        "hostel": [
            "hostel", "dormitory", "accommodation"
        ],
        "computer science": [
            "computer science", "bscs", "programming"
        ]
    }

    topic = None

    for message in reversed(chat_history):

        if message.get("role") != "user":
            continue

        previous = clean_text(message.get("content", ""))

        for name, keywords in topics.items():

            if any(word in previous for word in keywords):
                topic = name
                break

        if topic:
            break

    if not topic:
        return user_question

    # Expand follow-up using the remembered topic
    if topic == "library":

        if any(word in q for word in [
            "contact", "phone", "number", "call", "email"
        ]):
            return "What is the PNEC library phone number?"

        if any(word in q for word in [
            "location", "where", "reach", "direction"
        ]):
            return "Where is the PNEC library located?"

    return "PNEC " + topic + " " + user_question


# Main chatbot function
def find_answer(user_question, chat_history=None):

    cleaned_input = clean_text(user_question)

    if not cleaned_input:
        return "Please enter a valid question."

    # Greeting handling
    if cleaned_input in [
        "hi", "hello", "hey", "salam",
        "assalamualaikum", "assalamu alaikum",
        "good morning", "good afternoon",
        "good evening"
    ]:
        return (
            "Hello! Welcome to PNEC AI. "
            "How can I help you with university life, "
            "academics, admissions or campus facilities?"
        )

    # Thank you handling
    if cleaned_input in [
        "thankyou", "thank you", "thanks",
        "thnakyou", "thnkyou", "thx",
        "shukriya", "jazakallah"
    ]:
        return (
            "You're most welcome! 😊 "
            "Feel free to ask me anything about PNEC. "
            "I'm here to help!"
        )

    # Unverified shop information
    if "shop" in cleaned_input:
        return (
            "I'm not sure whether PNEC has a student shop. "
            "I don't have verified information about it yet. "
            "You can confirm this with the campus reception "
            "or Student Affairs."
        )

    # Unknown facility protection
    if "pool" in cleaned_input:
        return (
            "I don't have verified information about "
            "a swimming pool at PNEC. You can confirm "
            "available facilities with Student Affairs."
        )

    # General administration contact
    admin_words = [
        "administration", "admin office",
        "administrative office", "information desk"
    ]

    contact_words = [
        "contact", "phone", "number",
        "email", "call", "reach"
    ]

    if (
        any(word in cleaned_input for word in admin_words)
        and any(word in cleaned_input for word in contact_words)
    ):
        context = [{
            "question": "General PNEC Information Desk contact",
            "answer": (
                "Phone: +92-21-48503029. "
                "Email: csa@pnec.nust.edu.pk. "
                "These details should be verified through "
                "the official PNEC website."
            )
        }]

        return generate_ai_response(
            user_question, context, chat_history
        )

    # Resolve follow-up question
    retrieval_question = resolve_follow_up(
        user_question, chat_history
    )

    # Detect category
    categories = get_category(retrieval_question)

    # Hostel availability protection
    if "hostel" in cleaned_input and any(word in cleaned_input for word in [
        "available", "availability", "vacancy",
        "vacancies", "room allocation", "can i stay"
    ]):
        context = [{
            "question": "Hostel availability",
            "answer": (
                "Current hostel availability and room allocation "
                "cannot be confirmed. Students should contact "
                "PNEC administration for current information."
            )
        }]

        return generate_ai_response(
            user_question, context, chat_history
        )

    # Retrieve category records
    candidate_indices = data[
        data["category"].isin(categories)
    ].index.tolist()

    # Avoid unrelated hostel records
    if "hostel" not in cleaned_input:
        candidate_indices = [
            i for i in candidate_indices
            if "hostel" not in cleaned_questions[i]
        ]

    # Special handling for library location questions
    location_words = [
        "where", "find", "located", "location",
        "reach", "direction", "directions"
    ]

    if (
        "library" in cleaned_input
        and any(word in cleaned_input.split() for word in location_words)
        and "book" not in cleaned_input
    ):
        location_indices = [
            i for i in candidate_indices
            if any(word in cleaned_questions[i].split()
                   for word in location_words)
            and "book" not in cleaned_questions[i]
            and not any(word in cleaned_questions[i].split()
                        for word in ["phone", "contact", "number", "email"])
        ]

        if location_indices:
            candidate_indices = location_indices

    if not candidate_indices:
        return (
            "I couldn't find verified information for this "
            "question in my PNEC knowledge base."
        )

    # Expand food-related queries
    search_input = clean_text(retrieval_question)

    food_words = [
        "food", "eat", "meal", "restaurant",
        "dining", "cafe", "cafeteria",
        "canteen", "snack", "refreshment"
    ]

    if any(word in cleaned_input for word in food_words):
        search_input += (
            " cafe cafeteria canteen snacks refreshments food"
        )

    # Calculate similarity
    user_vector = vectorizer.transform([search_input])

    similarity_scores = cosine_similarity(
        user_vector,
        question_vectors[candidate_indices]
    )[0]

    # Rank the most relevant records
    ranked_results = sorted(
        zip(candidate_indices, similarity_scores),
        key=lambda item: item[1],
        reverse=True
    )

    best_score = ranked_results[0][1]

    print("\n--- Chatbot Retrieval ---")
    print("Predicted Category:", categories)
    print("Best Similarity:", round(best_score, 3))
    print("Matched Question:", data.iloc[ranked_results[0][0]]["question"])

    # Reject unrelated questions
    if best_score < 0.20:
        return (
            "I couldn't find enough verified PNEC information "
            "to answer that question confidently."
        )

    # Get up to 3 relevant records
    retrieved_context = []

    for index, score in ranked_results[:3]:

        if score >= max(0.12, best_score * 0.55):

            retrieved_context.append({
                "question": data.iloc[index]["question"],
                "answer": data.iloc[index]["answer"]
            })

    # Generate natural conversational response
    if not retrieved_context:
        return (
            "I couldn't find enough verified information "
            "to answer your question confidently."
        )

    return generate_ai_response(
        user_question,
        retrieved_context,
        chat_history
    )