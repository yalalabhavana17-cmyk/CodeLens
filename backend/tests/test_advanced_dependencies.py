
import unittest

from dependency_analyzer import analyze_dependencies
from impact_analyzer import analyze_change_impact


class TestAdvancedDependencies(unittest.TestCase):

    def test_nested_function_impact_chain(self):
        sources = {
            "app.py": """
def target():
    return 10

def outer():
    def inner():
        return target()
    return inner()

def entry():
    return outer()
"""
        }

        dependencies = analyze_dependencies(sources)
        result = analyze_change_impact(dependencies, "target")

        affected = {
            item["qualified_name"]
            for item in result["affected_components"]
        }

        self.assertTrue(result["found"])
        self.assertIn("outer.inner", affected)
        self.assertIn("outer", affected)
        self.assertIn("entry", affected)

    def test_class_method_resolution(self):
        sources = {
            "app.py": """
class PriceCalculator:
    def calculate(self, amount):
        return amount * 2

class TaxCalculator:
    def calculate(self, amount):
        return amount * 3

def calculate_total():
    calculator = PriceCalculator()
    return calculator.calculate(100)

def generate_report():
    calculator = TaxCalculator()
    return calculator.calculate(100)
"""
        }

        dependencies = analyze_dependencies(sources)
        result = analyze_change_impact(
            dependencies,
            "PriceCalculator.calculate",
        )

        affected = {
            item["function"]
            for item in result["affected_components"]
        }

        self.assertTrue(result["found"])
        self.assertIn("calculate_total", affected)
        self.assertNotIn("generate_report", affected)

    def test_unresolved_dynamic_call_is_reported(self):
        sources = {
            "app.py": """
def process():
    return 1

def run(obj):
    return obj.unknown_operation()
"""
        }

        dependencies = analyze_dependencies(sources)

        self.assertTrue(
            any(
                item["called_name"] == "unknown_operation"
                for item in dependencies["unresolved_calls"]
            )
        )


if __name__ == "__main__":
    unittest.main()
