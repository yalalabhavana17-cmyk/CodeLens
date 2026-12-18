import unittest

from feature_extractor import FEATURE_NAMES, _is_api_endpoint, extract_node_features
from graph_builder import build_function_graph


class TestNodeFeatureExtraction(unittest.TestCase):

    def _graph(self):
        sources = {
            "pricing.py": """
class Calculator:
    def calculate(self, amount, tax=0):
        if amount > 0 and tax:
            try:
                return amount + tax
            except ValueError:
                return 0
        return amount
""",
            "service.py": """
from pricing import Calculator

def checkout(value):
    calculator = Calculator()
    return calculator.calculate(value)
""",
        }
        from dependency_analyzer import analyze_dependencies
        dependencies = analyze_dependencies(sources)
        graph = build_function_graph(dependencies)
        return graph, sources

    def test_extracts_fixed_numeric_features(self):
        graph, sources = self._graph()
        result = extract_node_features(graph, sources)

        self.assertEqual(result["statistics"]["feature_count"], 12)
        self.assertEqual(len(result["nodes"]), len(graph["nodes"]))
        for row in result["nodes"]:
            self.assertEqual(len(row["values"]), len(FEATURE_NAMES))
            self.assertTrue(all(isinstance(value, (int, float)) for value in row["values"]))
            self.assertEqual(row["source_available"], 1)

    def test_metrics_for_method_are_counted(self):
        graph, sources = self._graph()
        extract_node_features(graph, sources)

        method = next(
            node for node in graph["nodes"]
            if node["qualified_name"] == "Calculator.calculate"
        )
        features = method["features"]

        self.assertEqual(features["is_method"], 1)
        self.assertEqual(features["parameter_count"], 2)
        self.assertEqual(features["return_count"], 3)
        self.assertEqual(features["exception_handler_count"], 1)
        self.assertEqual(features["cyclomatic_complexity"], 4)

    def test_missing_source_is_marked_without_crashing(self):
        graph, _ = self._graph()
        result = extract_node_features(graph, {})

        self.assertEqual(result["statistics"]["nodes_without_source"], len(graph["nodes"]))
        self.assertTrue(
            all(row["source_available"] == 0 for row in result["nodes"])
        )

    def test_recognizes_lowercase_route_decorator(self):
        import ast
        node = ast.parse('@app.get("/items")\\ndef list_items():\\n    return []\\n').body[0]
        self.assertEqual(_is_api_endpoint(node), 1)


if __name__ == "__main__":
    unittest.main()
