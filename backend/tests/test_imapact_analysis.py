
import unittest

from dependency_analyzer import analyze_dependencies
from impact_analyzer import analyze_change_impact
from impact_ai import _collect_static_evidence


SAMPLE_FILES = {
    "sample_project/utils.py": """
def calculate_total(price, quantity):
    return price * quantity
""",
    "sample_project/app.py": """
from utils import calculate_total

class ShoppingCart:
    def checkout(self, price, quantity):
        return calculate_total(price, quantity)

def main():
    cart = ShoppingCart()
    print(cart.checkout(100, 2))
""",
}


class TestCodeLensImpactAnalysis(unittest.TestCase):

    def setUp(self):
        self.dependencies = analyze_dependencies(SAMPLE_FILES)

    def test_target_function_is_found(self):
        report = analyze_change_impact(
            self.dependencies,
            "calculate_total",
        )

        self.assertTrue(report["found"])
        self.assertTrue(
            any(
                item["file"] == "sample_project/utils.py"
                and item["line"] == 2
                for item in report["target_definitions"]
            )
        )

    def test_direct_and_indirect_callers(self):
        report = analyze_change_impact(
            self.dependencies,
            "calculate_total",
        )

        affected = report["affected_components"]

        direct_callers = [
            item for item in affected
            if item["relationship"] == "direct_caller"
        ]

        indirect_callers = [
            item for item in affected
            if item["relationship"] == "indirect_caller"
        ]

        self.assertTrue(
            any(item["function"] == "checkout" for item in direct_callers)
        )
        self.assertTrue(
            any(item["function"] == "main" for item in indirect_callers)
        )
        self.assertEqual(report["affected_count"], 2)

    
    def test_missing_target_function(self):
        report = analyze_change_impact(
            self.dependencies,
            "function_that_does_not_exist",
        )

        self.assertFalse(report["found"])

        # A missing target should not identify any affected components.
        self.assertEqual(
            report.get("affected_components", []),
            [],
        )

        # affected_count may be omitted by the current implementation.
        self.assertEqual(
            report.get("affected_count", 0),
            0,
        )

    def test_source_evidence_contains_affected_functions(self):
        report = analyze_change_impact(
            self.dependencies,
            "calculate_total",
        )

        evidence = _collect_static_evidence(
            SAMPLE_FILES,
            {
                **report,
                "target_function": "calculate_total",
            },
        )

        definitions = evidence["definitions"]

        found_names = {
            item["name"]
            for item in definitions
            if item["found"]
        }

        self.assertIn("calculate_total", found_names)
        self.assertIn("checkout", found_names)
        self.assertIn("main", found_names)

    def test_source_evidence_contains_call_sites(self):
        report = analyze_change_impact(
            self.dependencies,
            "calculate_total",
        )

        evidence = _collect_static_evidence(
            SAMPLE_FILES,
            {
                **report,
                "target_function": "calculate_total",
            },
        )

        call_sites = evidence["call_sites"]

        self.assertTrue(
            any(
                item["relationship"] == "direct_caller"
                and "calculate_total" in (item["code"] or "")
                for item in call_sites
            )
        )

        self.assertTrue(
            any(
                item["relationship"] == "indirect_caller"
                and "checkout" in (item["code"] or "")
                for item in call_sites
            )
        )
    
    def test_malformed_python_file_is_skipped(self):
        files = {
            "valid.py": """
def calculate_total(price, quantity):
    return price * quantity
""",
            "malformed.py": """
def broken_function(
    return 10
""",
        }

        dependencies = analyze_dependencies(files)

        # The valid function should still be detected.
        self.assertIn(
            "calculate_total",
            dependencies["definitions"],
        )

        # The malformed function should not be detected.
        self.assertNotIn(
            "broken_function",
            dependencies["definitions"],
        )

    def test_duplicate_function_names_are_detected(self):
        files = {
            "first.py": """
def calculate_total(price, quantity):
    return price * quantity
""",
            "second.py": """
def calculate_total(price, quantity):
    return price + quantity
""",
        }

        dependencies = analyze_dependencies(files)

        # Both definitions should be recorded.
        definitions = dependencies["definitions"]["calculate_total"]

        self.assertEqual(len(definitions), 2)

        files_with_definition = {
            item["file"] for item in definitions
        }

        self.assertEqual(
            files_with_definition,
            {"first.py", "second.py"},
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
