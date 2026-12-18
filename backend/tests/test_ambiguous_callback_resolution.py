import unittest

from dependency_analyzer import analyze_dependencies


class TestAmbiguousCallbackResolution(unittest.TestCase):
    def test_different_callback_targets_remain_unresolved(self):
        sources = {
            "first.py": "def first_handler():\\n    return 'first'\\n",
            "second.py": "def second_handler():\\n    return 'second'\\n",
            "runner.py": (
                "def execute(callback):\\n    return callback()\\n\\n"
                "def start():\\n"
                "    execute(first_handler)\\n"
                "    execute(second_handler)\\n"
            ),
        }
        dependencies = analyze_dependencies(sources)
        callback_edges = [
            edge for edge in dependencies["function_calls"]
            if edge.get("resolution_reason") == "callback_argument"
        ]
        unresolved_callbacks = [
            call for call in dependencies["unresolved_calls"]
            if call.get("called_name") == "callback"
        ]
        self.assertEqual(callback_edges, [])
        self.assertEqual(len(unresolved_callbacks), 1)


if __name__ == "__main__":
    unittest.main()
