
from gemini_client import (
    GeminiError,
    generate_content_with_retry,
    get_model_name,
    sanitize_error_text,
)

try:
    response = generate_content_with_retry(
        model_name=get_model_name(),
        contents=(
            "You are helping with CodeLens, a Python codebase "
            "analysis project. Explain what a Python function "
            "does in one simple sentence."
        ),
    )

    print("\nGemini response:")
    print(response.text)

except GeminiError as error:
    print("\nGemini request failed.")
    print("Error:", error.user_message)
except Exception as error:
    print("\nGemini request failed.")
    print("Error:", sanitize_error_text(error))