
from chatbot import find_answer

print("\n======================================")
print("       PNEC AI UNIVERSITY ASSISTANT")
print("======================================")
print("Your conversational AI assistant is ready!")
print("Ask about academics, admissions, library, hostel and campus life.")
print("Type 'exit' to end the conversation.\n")

# Conversation memory
chat_history = []

while True:

    question = input("You: ").strip()

    if not question:
        continue

    if question.lower() in ["exit", "quit", "bye"]:
        print("\nPNEC AI: Goodbye! Have a great day!")
        break

    # Send question AND conversation history
    answer = find_answer(question, chat_history)

    print("\nPNEC AI:", answer)

    # Save both messages
    chat_history.append({
        "role": "user",
        "content": question
    })

    chat_history.append({
        "role": "assistant",
        "content": answer
    })

    # Keep recent conversation only
    chat_history = chat_history[-10:]

    print()
