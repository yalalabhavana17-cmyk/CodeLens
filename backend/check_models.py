
from gemini_client import GeminiError, get_gemini_client, sanitize_error_text

print("Checking Gemini models available to your API key...\n")

try:
    client = get_gemini_client()
    for model in client.models.list():
        name = getattr(model, "name", None)
        actions = getattr(model, "supported_actions", None)

        if name and "gemini" in name.lower():
            print(f"Model: {name}")
            if actions:
                print(f"Supported actions: {actions}")
            print("-" * 50)

except GeminiError as error:
    print(error.user_message)
except Exception as error:
    print(f"Could not list models: {type(error).__name__}: {sanitize_error_text(error)}")
