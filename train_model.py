<<<<<<< HEAD
"""Train the lightweight category classifier from the sanitized corpus."""

import math
from collections import Counter, defaultdict

import pandas as pd

from clean_chunks import load_knowledge_records
from text_normalization import (
    build_vocabulary,
    normalize_index_text,
    normalize_query,
)


data = pd.DataFrame(load_knowledge_records()).fillna("")
data = data[
    (data["question"].astype(str).str.strip() != "")
    & (data["answer"].astype(str).str.strip() != "")
].reset_index(drop=True)

for column in ("category", "question", "answer"):
    data[column] = data[column].astype(str)

questions = data["question"].tolist()
categories = data["category"].tolist()
vocab = build_vocabulary(
    value
    for column in ("category", "question", "answer", "keywords")
    for value in data[column]
)
normalized_questions = [
    normalize_index_text(question)
    for question in questions
]


class MultinomialNaiveBayes:
    """Multinomial Naive Bayes with Laplace smoothing.

    Training costs O(T + C*V), where T is the training-token count,
    C is the number of categories, and V is the vocabulary size. Prediction
    costs O(Q*C), where Q is the number of query tokens.
    """

    def __init__(self, alpha=1.0):
        self.alpha = alpha
        self.class_log_prior = {}
        self.token_log_probability = {}
        self.vocabulary_size = 0

    def fit(self, texts, labels):
        if len(texts) != len(labels) or not texts:
            raise ValueError("Classifier training data must be non-empty and aligned.")

        class_documents = Counter(labels)
        class_tokens = defaultdict(Counter)
        vocabulary = set()
        for text, label in zip(texts, labels):
            tokens = str(text).split()
            class_tokens[label].update(tokens)
            vocabulary.update(tokens)

        if not vocabulary:
            raise ValueError("Classifier training vocabulary is empty.")

        self.vocabulary_size = len(vocabulary)
        document_count = len(labels)
        self.class_log_prior = {
            label: math.log(count / document_count)
            for label, count in class_documents.items()
        }
        self.token_log_probability = {}
        for label in class_documents:
            token_counts = class_tokens[label]
            denominator = sum(token_counts.values()) + self.alpha * self.vocabulary_size
            self.token_log_probability[label] = {
                token: math.log(
                    (token_counts[token] + self.alpha) / denominator
                )
                for token in vocabulary
            }
        return self

    def predict(self, texts):
        predictions = []
        for text in texts:
            token_counts = Counter(str(text).split())
            class_scores = {}
            for label, prior in self.class_log_prior.items():
                probabilities = self.token_log_probability[label]
                class_scores[label] = prior + sum(
                    count * probabilities[token]
                    for token, count in token_counts.items()
                    if token in probabilities
                )
            predictions.append(max(class_scores, key=class_scores.get))
        return predictions


model = MultinomialNaiveBayes(alpha=1.0).fit(normalized_questions, categories)


def predict_category(user_question):
    question = normalize_query(user_question, vocab)
    return model.predict([question])[0]


if __name__ == "__main__":
    print("AI model trained successfully.")
    question = "Does PNEC offer BS Computer Science?"
    print("Predicted category:", predict_category(question))
    print(f"Training records: {len(data)}")
=======
import pandas as pd

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB

# Load dataset
data = pd.read_csv("data/pnec_dataset.csv")

# Get questions and categories
questions = data["question"]
categories = data["category"]

# Convert text into numbers
vectorizer = TfidfVectorizer()
X = vectorizer.fit_transform(questions)

# Train Naive Bayes model
model = MultinomialNB()
model.fit(X, categories)


# Function to predict category
def predict_category(user_question):

    question_vector = vectorizer.transform([user_question])

    prediction = model.predict(question_vector)

    return prediction[0]


# Test the model when this file is run directly
if __name__ == "__main__":

    print("AI Model trained successfully!")

    question = "Does PNEC offer BS Computer Science?"

    category = predict_category(question)

    print("Predicted Category:", category)
>>>>>>> 386ca8b4d279ec544875f6daaba40461e361b16b
