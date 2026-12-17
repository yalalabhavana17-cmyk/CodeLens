import unittest

from graph_builder import build_function_graph


class TestFunctionGraphBuilder(unittest.TestCase):

    def test_builds_forward_and_reverse_edges_with_evidence(self):
        dependencies = {
            "definitions": {
                "calculate": [
                    {
                        "name": "calculate",
                        "qualified_name": "PriceCalculator.calculate",
                        "file": "pricing.py",
                        "line": 4,
                        "end_line": 6,
                        "class_name": "PriceCalculator",
                        "type": "function",
                        "parameters": ["amount"],
                    },
                    {
                        "name": "checkout",
                        "qualified_name": "checkout",
                        "file": "service.py",
                        "line": 10,
                        "end_line": 13,
                        "class_name": None,
                        "type": "function",
                        "parameters": [],
                    },
                ]
            },
            "function_calls": [
                {
                    "caller_file": "service.py",
                    "caller_function": {
                        "name": "checkout",
                        "qualified_name": "checkout",
                        "line": 10,
                    },
                    "definition_file": "pricing.py",
                    "definition_line": 4,
                    "called_name": "calculate",
                    "call_line": 12,
                    "resolution_reason": "class_or_receiver",
                }
            ],
            "unresolved_calls": [{"called_name": "dynamic_call"}],
        }

        graph = build_function_graph(dependencies)

        self.assertEqual(graph["statistics"]["node_count"], 2)
        self.assertEqual(graph["statistics"]["resolved_call_edge_count"], 1)
        self.assertEqual(graph["statistics"]["unresolved_call_count"], 1)

        forward = graph["call_edges"][0]
        reverse = graph["reverse_edges"][0]
        self.assertEqual(forward["edge_type"], "calls")
        self.assertEqual(reverse["edge_type"], "called_by")
        self.assertEqual(forward["source"], reverse["target"])
        self.assertEqual(forward["target"], reverse["source"])
        self.assertEqual(forward["evidence"]["call_line"], 12)

    def test_duplicate_method_names_get_distinct_node_ids(self):
        dependencies = {
            "definitions": {
                "run": [
                    {
                        "name": "run",
                        "qualified_name": "First.run",
                        "file": "app.py",
                        "line": 2,
                        "type": "function",
                    },
                    {
                        "name": "run",
                        "qualified_name": "Second.run",
                        "file": "app.py",
                        "line": 8,
                        "type": "function",
                    },
                ]
            },
            "function_calls": [],
            "unresolved_calls": [],
        }

        graph = build_function_graph(dependencies)
        ids = [node["id"] for node in graph["nodes"]]

        self.assertEqual(len(ids), 2)
        self.assertEqual(len(set(ids)), 2)

    def test_module_level_calls_are_not_function_nodes(self):
        dependencies = {
            "definitions": {
                "target": [{
                    "name": "target",
                    "qualified_name": "target",
                    "file": "app.py",
                    "line": 1,
                    "type": "function",
                }]
            },
            "function_calls": [{
                "caller_file": "app.py",
                "caller_function": None,
                "definition_file": "app.py",
                "definition_line": 1,
                "call_line": 5,
            }],
            "unresolved_calls": [],
        }

        graph = build_function_graph(dependencies)

        self.assertEqual(graph["statistics"]["module_level_call_count"], 1)
        self.assertEqual(graph["call_edges"], [])


if __name__ == "__main__":
    unittest.main()
