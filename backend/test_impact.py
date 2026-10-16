
from dependency_analyzer import analyze_dependencies
from impact_analyzer import analyze_change_impact

file_sources = {
    "app.py": """
from utils import calculate_total

class ShoppingCart:
    def checkout(self, price, quantity):
        return calculate_total(price, quantity)

def main():
    cart = ShoppingCart()
    print(cart.checkout(100, 2))
""",
    "utils.py": """
def calculate_total(price, quantity):
    return price * quantity
""",
}

dependencies = analyze_dependencies(file_sources)

result = analyze_change_impact(
    dependencies,
    "calculate_total",
)

print("CHANGE IMPACT REPORT")
print("=" * 40)
print(result)