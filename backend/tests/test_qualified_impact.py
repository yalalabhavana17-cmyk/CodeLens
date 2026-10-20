
import unittest

from impact_analyzer import analyze_change_impact


class TestQualifiedImpactAnalysis(unittest.TestCase):

    def test_qualified_target_selects_correct_method(self):
        dependencies = {
            "definitions": {
                "calculate": [
                    {
                        "name": "calculate",
                        "qualified_name": "PriceCalculator.calculate",
                        "class_name": "PriceCalculator",
                        "file": "calculator.py",
                        "line": 2,
                        "type": "function",
                    },
                    {
                        "name": "calculate",
                        "qualified_name": "TaxCalculator.calculate",
                        "class_name": "TaxCalculator",
                        "file": "calculator.py",
                        "line": 6,
                        "type": "function",
                    },
                ]
            },
            "function_calls": [
                {
                    "definition_file": "calculator.py",
                    "definition_line": 2,
                    "definition_qualified_name":
                        "PriceCalculator.calculate",
                    "caller_file": "checkout.py",
                    "caller_function": {
                        "name": "calculate_total",
                        "qualified_name": "calculate_total",
                        "class_name": None,
                        "file": "checkout.py",
                        "line": 9,
                    },
                    "call_line": 10,
                },
                {
                    "definition_file": "calculator.py",
                    "definition_line": 6,
                    "definition_qualified_name":
                        "TaxCalculator.calculate",
                    "caller_file": "tax_report.py",
                    "caller_function": {
                        "name": "generate_report",
                        "qualified_name": "generate_report",
                        "class_name": None,
                        "file": "tax_report.py",
                        "line": 12,
                    },
                    "call_line": 13,
                },
            ],
        }

        result = analyze_change_impact(
            dependencies,
            "PriceCalculator.calculate",
        )

        self.assertTrue(result["found"])
        self.assertEqual(result["affected_count"], 1)
        self.assertEqual(
            result["affected_components"][0]["function"],
            "calculate_total",
        )


if __name__ == "__main__":
    unittest.main()
