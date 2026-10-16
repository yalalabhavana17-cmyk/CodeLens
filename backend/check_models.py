
import os

from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError(
        "GEMINI_API_KEY not found. Check your backend/.env file."
    )

client = genai.Client(api_key=api_key)

print("Checking Gemini models available to your API key...\n")

try:
    for model in client.models.list():
        name = getattr(model, "name", None)
        actions = getattr(model, "supported_actions", None)

        if name and "gemini" in name.lower():
            print(f"Model: {name}")
            if actions:
                print(f"Supported actions: {actions}")
            print("-" * 50)

except Exception as error:
    print(f"Could not list models: {type(error).__name__}: {error}")
