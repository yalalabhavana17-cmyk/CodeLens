
from rag_retriever import retrieve_relevant_code

sample_files = {
    "sample_project/app.py": """
from sample_project.utils import calculate_total

def checkout(price, quantity):
    total = calculate_total(price, quantity)
    return total

def main():
    return checkout(100, 2)
""",
    "sample_project/utils.py": """
def calculate_total(price, quantity):
    return price * quantity
""",
}

question = "What does checkout do and which function does it call?"

results = retrieve_relevant_code(
    sample_files,
    question,
    top_k=3,
)

print("\nRetrieved code chunks:\n")

for result in results:
    print("=" * 60)
    print("File:", result["file"])
    print("Name:", result["name"])
    print("Lines:", result["start_line"], "-", result["end_line"])
    print("Relevance:", result["relevance_score"])
    print(result["code"])