
import os

from dotenv import load_dotenv
from google import genai

# Load the API key from the .env file.
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError(
        "GEMINI_API_KEY not found. Check your backend/.env file."
    )

# Create the Gemini client.
client = genai.Client(api_key=api_key)

try:
    response = client.models.generate_content(
        model="gemini-flash-latest",
        contents=(
            "You are helping with CodeLens, a Python codebase "
            "analysis project. Explain what a Python function "
            "does in one simple sentence."
        ),
    )

    print("\nGemini response:")
    print(response.text)

except Exception as error:
    print("\nGemini request failed.")
    print("Error:", error)