
from dependency_analyzer import analyze_dependencies

files = {
    "calculator.py": """
def calculate_total(a, b):
    return a + b
""",
    "other_calculator.py": """
def calculate_total(a, b):
    return a * b
""",
    "checkout.py": """
import calculator as calc

def checkout():
    return calc.calculate_total(10, 20)
""",
}

dependencies = analyze_dependencies(files)

print("Resolved calls:")
for call in dependencies["function_calls"]:
    print(call)
