import os
from dotenv import load_dotenv
from google import genai

# Load API key from .env
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    print("API key not found. Please check your .env file.")
else:
    try:
        client = genai.Client(api_key=api_key)

        response = client.models.generate_content(
           model="gemini-3.5-flash-lite",
            contents="Introduce yourself as the AI assistant of PNEC University in 2 sentences."
        )

        print("\nGemini Response:")
        print(response.text)

    except Exception as e:
        print("Connection failed:")
        print(e)