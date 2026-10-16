
from dependency_analyzer import analyze_dependencies

file_sources = {
    "app.py": """
from utils import calculate_total

def main():
    print(calculate_total(100, 2))
""",
    "utils.py": """
def calculate_total(price, quantity):
    return price * quantity
""",
}

result = analyze_dependencies(file_sources)

print("IMPORT DEPENDENCIES:")
for dependency in result["import_dependencies"]:
    print(dependency)

print("\nFUNCTION CALLS:")
for call in result["function_calls"]:
    print(call)