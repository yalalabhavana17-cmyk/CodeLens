import unittest

from dependency_analyzer import analyze_dependencies


class TestModuleImportResolution(unittest.TestCase):

    def test_from_import_resolves_to_the_imported_module_when_names_are_duplicated(self):
        sources = {
            "sample_project/alpha.py": """
def calculate_total(price, quantity):
    return price * quantity
""",
            "sample_project/beta.py": """
def calculate_total(price, quantity):
    return price + quantity
""",
            "sample_project/client.py": """
from alpha import calculate_total

def checkout():
    return calculate_total(10, 2)
""",
        }

        dependencies = analyze_dependencies(sources)

        matching_calls = [
            edge
            for edge in dependencies["function_calls"]
            if (
                edge["caller_file"] == "sample_project/client.py"
                and edge["called_name"] == "calculate_total"
            )
        ]

        self.assertEqual(len(matching_calls), 1)
        self.assertEqual(
            matching_calls[0]["definition_file"],
            "sample_project/alpha.py",
        )
        self.assertEqual(
            matching_calls[0]["resolution_reason"],
            "from_import",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
